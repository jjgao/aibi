"""What names come from others, in every command of ``aibi`` that prints them (SPEC D268, D312,
D463): who set a field, who proposed one and who holds a session, which hold characters that are
not drawn, and pointers, whose last part an extension's writer chose. The server's own answers are
used, each such member replaced on its way."""

import json
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any, get_args

import httpx
import pytest
from pydantic import BaseModel

from aibi.core.operator import cli
from aibi.core.schema import curation, operator
from aibi.core.schema.curation import ProposalInput
from aibi.core.schema.descriptors import By
from aibi.core.schema.operator import ProposersRan
from aibi.core.schema.output import DataSegment
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.schema.visible import unsafe
from aibi.core.store import changes
from aibi.core.store.proposals import curation_queue, propose_descriptor

Server = Any
Cli = Any
Json = Any
FALSE = "  proposal 99: sites /label by importer:onco@1.0"
ENDS = {
    "not drawn": ("\u200b\u202e\U000e0041x", "\\u200b\\u202e\\udb40\\udc41x"),
    "a mark": (" (accepted in the draft)", " (accepted in the draft)"),
    "another item": (" " * 40 + FALSE, " " * 40 + FALSE),
    "a quote": ('": draft', '\\": draft'),
}
"""What a name may end in, and the same within JSON text."""
NAMES = {
    "opened_by": "operator:Opener",
    "by": "operator:Setter",
    "proposer": "agent:Proposer",
}
"""By the member of an answer that says who did something, a name to put there."""


def replaced(value: Json, given: Mapping[str, str], met: Counter[str]) -> Json:
    if isinstance(value, list):
        listed: list[Json] = value
        return [replaced(item, given, met) for item in listed]
    if not isinstance(value, dict):
        return value
    members: dict[str, Json] = value
    met.update(name for name in members.keys() & given.keys() if isinstance(members[name], str))
    return {
        name: given[name]
        if name in given and isinstance(member, str)
        else replaced(member, given, met)
        for name, member in members.items()
    }


class Rewriting:
    """The server, with some members of its answers replaced; ``met`` counts those that were."""

    def __init__(self, server: Server, given: Mapping[str, str]) -> None:
        self.server = server
        self.given = given
        self.met: Counter[str] = Counter()

    def client(self) -> httpx.Client:
        transport = httpx.MockTransport(self._answer)
        return httpx.Client(transport=transport, base_url="http://127.0.0.1:8000")

    def _answer(self, request: httpx.Request) -> httpx.Response:
        sent = {k: v for k, v in request.headers.items() if k != "content-length"}
        path = request.url.raw_path.decode()
        content = request.read()
        answer = self.server.client.request(request.method, path, content=content, headers=sent)
        body = replaced(answer.json(), self.given, self.met)
        return httpx.Response(answer.status_code, json=body)


COMMANDS: list[tuple[str, tuple[str, ...], set[str]]] = [
    ("status", (), {"opened_by"}),
    ("status", ("d",), {"opened_by"}),
    ("queue", ("d",), {"by", "proposer"}),
    ("show", ("d", "sites"), {"by"}),
    ("changes", ("d",), {"by", "opened_by"}),
    ("proposers", ("d",), set()),
    ("reject", ("d", "2"), set()),
    ("reject-all", ("d", "--proposer", "agent:helper"), set()),
    ("withdraw", ("d", "1"), set()),
]
"""Commands, and the attributions their answers hold."""


@pytest.fixture
def curated(server: Server, sites: Path) -> None:
    server.import_("d", sites)
    for descriptor in ("sites", "visits"):
        given = ProposalInput(descriptor=descriptor, pointer="/definition", value="Places")
        propose_descriptor(server.store, "d", given, "agent:helper")
    opened = server.open("d")
    edit = {"op": "set", "descriptor": "sites", "pointer": "/label", "value": "Places"}
    assert server.change("d", opened, edit).status_code == 200


def attributed(*modules: Any) -> set[str]:
    """The members of the answers' models that hold an attribution."""
    pattern = get_args(By)[2]
    return {
        name
        for module in modules
        for model in vars(module).values()
        if isinstance(model, type) and issubclass(model, BaseModel)
        for name, field in model.model_fields.items()
        if pattern in field.metadata
        or any(pattern in get_args(inner) for inner in get_args(field.annotation))
    }


def test_each_member_of_an_answer_that_holds_a_name_is_replaced_below() -> None:
    assert attributed(operator, curation) == NAMES.keys()
    assert set().union(*(held for _, _, held in COMMANDS)) == NAMES.keys()


@pytest.mark.usefixtures("curated")
@pytest.mark.parametrize("as_json", [False, True], ids=["text", "json"])
@pytest.mark.parametrize("command", COMMANDS, ids=lambda given: " ".join((given[0], *given[1])))
@pytest.mark.parametrize("end", ENDS)
def test_a_name_passes_for_nothing_else_in_any_command(
    server: Server,
    run_cli: Cli,
    command: tuple[str, tuple[str, ...], set[str]],
    as_json: bool,
    end: str,
) -> None:
    """What is not drawn is written out, and the name is quoted, so that its words are not read as
    the line's: the queue's marks among them."""
    raw, written = ENDS[end]
    name, rest, held = command
    if name == "withdraw":
        # Refused while the session is open, in words that quote nobody.
        assert run_cli(name, *rest).code == 1
        return
    rewriting = Rewriting(server, {key: who + raw for key, who in NAMES.items()})
    with rewriting.client() as client:
        ran = run_cli(*(["--json"] if as_json else []), name, *rest, client=client)
    assert ran.code == 0, ran.err
    assert rewriting.met.keys() == held
    assert not [character for character in ran.out if character != "\n" and unsafe(character)]
    for key in held - ({"opened_by"} if name == "changes" else set()):
        # (`changes` reads who opened the session, as it reads the dataset first, and prints none.)
        assert ran.out.count(f'"{NAMES[key]}{written}"') == rewriting.met[key]
    if name == "queue" and not as_json:
        unquoted = re.sub(r'"(?:[^"\\]|\\.)*"', "", ran.out)
        assert not re.search(r"accepted|\b99\b", unquoted)


@pytest.mark.usefixtures("curated")
def test_the_queue_s_marks_come_before_the_name(server: Server, run_cli: Cli) -> None:
    lines = run_cli("queue", "d").out.splitlines()
    assert "  proposal 1: sites /definition by agent:helper" in lines
    queue = curation_queue(server.store, "d")
    marked = {"accepted_in_draft": True, "stale": True}
    items = [item.model_copy(update=marked) for item in queue.proposals]
    lines = cli._queue(  # pyright: ignore[reportPrivateUsage]
        queue.model_copy(update={"proposals": items})
    )
    line = "  proposal 1 (accepted in the draft) (stale): sites /definition by agent:helper"
    assert line in lines


# --- Pointers -------------------------------------------------------------------------------------

STATE = "sha256:" + "0" * 64
N = "/extensions/shelf/n"
POINTERS = {
    N: N,
    "/fields/a~1b[0]{}": "/fields/a~1b[0]{}",
    N + "\u200b": f'"{N}\\u200b"',
    N + "\\u200b": f'"{N}\\\\u200b"',
    N + "é": f'"{N}é"',
    N + "\x7f": f'"{N}\\u007f"',
    N + '"': f'"{N}\\""',
    N + " (the descriptor)" + " " * 60 + f"  at state {STATE}; to publish": (
        f'"{N} (the descriptor)' + " " * 60 + f'  at state {STATE}; to publish"'
    ),
    N + "\n  at state": f'"{N}\\n  at state"',
}
"""Pointers, and each as it is printed: as it is where that says what it is, and as JSON text."""


def printed(
    server: Server, run_cli: Cli, monkeypatch: pytest.MonkeyPatch, pointer: str
) -> Iterator[tuple[str, int]]:
    """What each command prints of a pointer, and how many times it is to be there."""
    for argv, bound in ((("changes", "d"), None), (("queue", "d"), None), (("changes", "d"), 1)):
        if bound is not None:
            # Every change is too large to show, and named once more for it.
            monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", bound)
        rewriting = Rewriting(server, {"pointer": pointer})
        with rewriting.client() as client:
            ran = run_cli(*argv, client=client)
        assert ran.code == 0, ran.err
        assert rewriting.met.keys() == {"pointer"}
        again = 0 if bound is None else ran.out.count("    not shown: ")
        assert (again > 0) == (bound is not None)
        yield ran.out, rewriting.met["pointer"] + again
    skipped = {"pack": "shelf", "descriptor": "sites", "pointer": pointer, "codes": ["X"]}
    ran_ = ProposersRan.model_validate(
        {"release": None, "proposals": [], "skipped": [skipped], "truncated": 0}
    )
    yield "\n".join(cli._proposers(ran_)), 1  # pyright: ignore[reportPrivateUsage]
    refusal = Refusal(
        code=RefusalCode.INVALID_VALUE, message=[DataSegment(data="No")], path=pointer
    )
    yield "\n".join(cli._refusal(refusal)), 1  # pyright: ignore[reportPrivateUsage]


@pytest.mark.usefixtures("curated")
@pytest.mark.parametrize("pointer", POINTERS, ids=lambda given: ascii(given)[:40])
def test_every_command_prints_a_pointer_so_that_no_other_is_printed_alike(
    server: Server, run_cli: Cli, monkeypatch: pytest.MonkeyPatch, pointer: str
) -> None:
    written = POINTERS[pointer]
    if written != pointer:
        assert json.loads(written) == pointer
    others = [text for text in POINTERS.values() if text != written and text not in written]
    for text, times in printed(server, run_cli, monkeypatch, pointer):
        assert text.count(f" {written}") == times
        for line in text.splitlines():
            assert not any(f" {other}" in line for other in others if written not in line)
            assert not (line.startswith("  at state") and STATE in line and written not in line)


def test_the_pointers_are_each_printed_as_no_other_is() -> None:
    assert len(set(POINTERS.values())) == len(POINTERS)
