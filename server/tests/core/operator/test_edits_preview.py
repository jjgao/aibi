"""``POST …/session/preview``, the two reads of a draft's descriptors, and the CLI's ``--preview``
(SPEC §11.2, D471): the routes' refusals and shapes, the one place that previews share, and the
CLI's text, which holds all of the answer and ends with the command that makes the same edits. What
a preview says is held to the change in ``tests/core/store/test_edits_preview.py``."""

import json
import re
import shlex
import threading
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

import anyio
import anyio.to_thread
import httpx
import pytest
from tests.core.operator.harness import AIBI, BASE_URL
from tests.core.operator.test_accept_preview import (
    A_PREVIEW,
    OTHER,
    OTHERWISE,
    SHA,
    Held,
    busy,
    codes,
    propose,
)
from tests.core.store.desk import REGISTRY as SHELVES
from tests.core.store.desk import set_
from tests.core.store.test_accept_preview import STRICT

from aibi.core.operator import cli, router
from aibi.core.operator.client import OperatorClient
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.operator import (
    DraftDescriptors,
    DraftDescriptorShown,
    EditsPreview,
    EditsPreviewRequest,
)
from aibi.core.store import changes
from aibi.core.store.edits import edits_content

Server = Any
Cli = Any
MakeServer = Callable[..., Any]
Json = dict[str, Any]
PATH = "/operator/datasets/d/session/preview"
LIST = "/operator/datasets/d/session/descriptors"
LABEL = {"op": "set", "descriptor": "sites", "pointer": "/label", "value": "Places"}


@pytest.fixture
def opened(server: Server, sites: Path) -> Json:
    server.import_("d", sites)
    return server.open("d")


def preview(server: Server, opened: Json, *edits: Any, **given: Any) -> Any:
    return server.post(PATH, {"draft": opened["draft"], "edits": list(edits)}, **given)


def draft_of(server: Server) -> str:
    return server.get("/operator/datasets/d").json()["session"]["draft"]


# --- The routes -----------------------------------------------------------------------------------


def test_the_answer_is_the_preview_as_the_store_makes_it(server: Server, opened: Json) -> None:
    response = preview(server, opened, LABEL)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    answer = response.json()
    assert set(answer) == set(EditsPreview.model_fields)
    assert answer["edits"] == [LABEL]
    [change] = answer["changes"]
    assert (change["descriptor"], change["pointer"]) == ("sites", "/label")
    assert (change["after"]["value"], change["after"]["entry"]["by"]) == (
        "Places",
        "operator:Ada Lovelace",
    )
    # Whoever asks: a preview takes no handle.
    grace = preview(server, opened, LABEL, operator="Grace Hopper").json()
    assert grace["changes"][0]["after"]["entry"]["by"] == "operator:Grace Hopper"
    assert opened["handle"] not in response.text
    # What it showed names the change.
    body = {"handle": opened["handle"], "expected": opened["draft"], "edits": answer["edits"]}
    names = {name: answer[name] for name in ("state", "edits_content")}
    path = "/operator/datasets/d/session/change"
    assert server.post(path, {**body, **names, "state": OTHER}).status_code == 409
    changed = server.post(path, {**body, **names})
    assert changed.status_code == 200, changed.text


@pytest.mark.parametrize(
    ("body", "status", "code", "path"),
    [
        ({"edits": [LABEL]}, 422, "MISSING_MEMBER", "/draft"),
        ({"draft": SHA}, 422, "MISSING_MEMBER", "/edits"),
        ({"draft": SHA, "edits": []}, 422, None, "/edits"),
        ({"draft": SHA, "edits": [LABEL] * 257}, 422, "LIMIT_EXCEEDED", "/edits"),
        ({"draft": "draft", "edits": [LABEL]}, 422, "INVALID_VALUE", "/draft"),
        ({"draft": SHA, "edits": [LABEL], "handle": "h"}, 422, "UNKNOWN_MEMBER", "/handle"),
        (
            {"draft": SHA, "edits": [LABEL, {"op": "accept", "proposal": 1}]},
            422,
            "UNKNOWN_KIND",
            "/edits/1",
        ),
        ({"draft": SHA, "edits": [LABEL]}, 409, "CONFLICT", None),
        (
            {"draft": None, "edits": [LABEL, {**LABEL, "descriptor": "x"}]},
            422,
            "UNKNOWN_DESCRIPTOR",
            "/edits/1/descriptor",
        ),
    ],
)
def test_what_the_route_refuses(
    server: Server, opened: Json, body: Json, status: int, code: str | None, path: str | None
) -> None:
    given = {**body, "draft": opened["draft"]} if body.get("draft", "") is None else body
    response = server.post(PATH, given)
    assert response.status_code == status, response.text
    [found] = response.json()["refusals"]
    assert code is None or found["code"] == code
    assert found["path"] == path
    if code == "UNKNOWN_KIND":
        assert "/session/proposals/" in found["message"][0]["text"]


def test_a_secret_in_an_edit_is_refused_where_it_is_as_in_a_change(
    server: Server, opened: Json
) -> None:
    for secret in (opened["handle"], server.token):
        hidden = {**LABEL, "value": {"n": [f"see {secret}"]}}
        shown = preview(server, opened, LABEL, hidden)
        made = server.change("d", opened, LABEL, hidden)
        assert shown.status_code == made.status_code == 422, shown.text
        assert shown.json()["refusals"] == made.json()["refusals"]
        assert shown.json()["refusals"][0]["path"] == "/edits/1/value/n/0"
        assert secret not in shown.text


def test_no_session_no_dataset_and_no_token_are_told_apart(server: Server, sites: Path) -> None:
    server.import_("d", sites)
    body = {"draft": SHA, "edits": [LABEL]}
    params = {"draft": SHA}
    for dataset, code in (("d", "NO_SESSION"), ("e", "UNKNOWN_DATASET")):
        base = f"/operator/datasets/{dataset}/session"
        assert codes(server.post(f"{base}/preview", body)) == [code]
        for path in (f"{base}/descriptors", f"{base}/descriptors/sites"):
            response = server.get(path, params=params)
            assert codes(response) == [code]
            assert server.client.get(path, params=params).status_code == 401
        assert server.client.post(f"{base}/preview", json=body).status_code == 401


def test_the_list_and_each_descriptor_are_the_store_s(server: Server, opened: Json) -> None:
    params = {"draft": opened["draft"]}
    response = server.get(LIST, params=params)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    page = response.json()
    assert set(page) == set(DraftDescriptors.model_fields) - {"next"}
    names = [item["descriptor"] for item in page["descriptors"]]
    assert names[:4] == ["dataset", "sites", "sites.name", "sites.site_id"]
    assert (page["total"], page["session"], page["draft"]) == (
        len(names),
        opened["session"],
        opened["draft"],
    )
    rest = server.get(LIST, params={**params, "after": "sites"}).json()
    assert [item["descriptor"] for item in rest["descriptors"]] == names[2:]
    # Every one by its own path, the ids with a colon and a full stop too.
    for name in names:
        one = server.get(f"{LIST}/{name}", params=params)
        assert one.status_code == 200, one.text
        # What names it is said of one that an edit removes: no table or source's column (D487);
        # and the columns, of a table (D489).
        unsaid = {"columns"} if name.startswith("rel:") else {"named_by", "columns"}
        unsaid -= {"columns"} if one.json()["kind"] == "table" else set[str]()
        assert set(one.json()) == set(DraftDescriptorShown.model_fields) - unsaid
        assert one.json()["descriptor"] == name


def test_a_field_with_a_tombstone_alone_is_shown_without_a_value(
    make_server: MakeServer,
) -> None:
    server = make_server(registry=SHELVES)
    source = server.imports / "sites.csv"
    source.write_bytes(b"site_id,name\ns1,North\n")
    server.import_("d", source)
    server.curate("d", set_("dataset", "/fields/packs", ["shelf"]))
    opened = server.open("d")
    gone = {"op": "remove", "descriptor": "sites", "pointer": "/fields/grain"}
    note = {**LABEL, "pointer": "/extensions/shelf/note", "value": {"n": [None]}}
    draft = server.change("d", opened, note, gone).json()["draft"]
    fields = server.get(f"{LIST}/sites", params={"draft": draft}).json()["fields"]
    found = {field["pointer"]: field for field in fields}
    assert list(found) == sorted(found)
    assert set(found["/fields/grain"]) == {"pointer", "tombstone"}
    assert set(found["/extensions/shelf/note"]) == {"pointer", "held"}
    assert found["/extensions/shelf/note"]["held"]["value"] == {"n": [None]}
    assert found["/label"]["held"]["value"] == "sites"


def test_the_server_s_packs_are_asked(make_server: MakeServer) -> None:
    """A value that the pack's schema refuses, which a preview that was not given the packs would
    show."""
    server = make_server(registry=STRICT)
    source = server.imports / "sites.csv"
    source.write_bytes(b"site_id,name\ns1,North\n")
    server.import_("d", source)
    server.curate("d", set_("dataset", "/fields/packs", ["shelf"]))
    note = {**LABEL, "pointer": "/extensions/shelf/note", "value": 1}
    response = preview(server, server.open("d"), note)
    assert response.status_code == 422, response.text
    assert response.json()["refusals"][0]["path"] == "/draft/sites/extensions/shelf/note"


@pytest.mark.parametrize(
    ("path", "params", "status", "code"),
    [
        (LIST, {}, 422, None),
        (LIST, {"draft": "draft"}, 422, None),
        (LIST, {"draft": SHA}, 409, "CONFLICT"),
        (LIST, {"draft": None, "after": "nothing"}, 422, "INVALID_VALUE"),
        (LIST, {"draft": SHA, "after": "x" * 5000}, 422, None),  # before the draft is asked for
        (f"{LIST}/sites", {}, 422, None),
        (f"{LIST}/sites", {"draft": SHA}, 409, "CONFLICT"),
        (f"{LIST}/nothing", {"draft": None}, 404, "NOT_FOUND"),
    ],
)
def test_what_the_two_reads_refuse(
    server: Server, opened: Json, path: str, params: Json, status: int, code: str | None
) -> None:
    given = {name: value or opened["draft"] for name, value in params.items()}
    response = server.get(path, params=given)
    assert response.status_code == status, response.text
    assert code is None or codes(response) == [code]


# --- One at a time --------------------------------------------------------------------------------


@pytest.fixture
def held(monkeypatch: pytest.MonkeyPatch) -> Iterator[Held]:
    """The first preview of edits, kept from ending until ``release`` is set."""
    found = Held(threading.Event(), threading.Event())
    real = router.edits_preview

    def waiting(*given: Any, **named: Any) -> EditsPreview:
        if not found.entered.is_set():
            found.entered.set()
            assert found.release.wait(20)
        return real(*given, **named)

    monkeypatch.setattr(router, "edits_preview", waiting)
    yield found
    found.release.set()


def test_the_two_previews_share_one_place(server: Server, opened: Json, held: Held) -> None:
    accept = f"/operator/datasets/d/session/proposals/{propose(server, 'sites', value='P')}"
    params = {"draft": opened["draft"]}
    first: list[Any] = []
    thread = threading.Thread(target=lambda: first.append(preview(server, opened, LABEL)))
    thread.start()
    try:
        assert held.entered.wait(20)
        busy(preview(server, opened, LABEL))
        busy(server.get(accept, params=params))
        # Before the store is asked whether there is such a dataset, and after the body is read.
        path = "/operator/datasets/e/session/preview"
        busy(server.post(path, {"draft": SHA, "edits": [LABEL]}))
        assert server.post(path, {"draft": SHA, "edits": []}).status_code == 422
        # It keeps no other read waiting, nor the change itself.
        assert server.get(LIST, params=params).status_code == 200
        assert server.get(f"{LIST}/sites", params=params).status_code == 200
        assert server.change("d", opened, LABEL).status_code == 200
    finally:
        held.release.set()
        thread.join(20)
    # Asked for before the change was made, and read after it.
    assert codes(first[0]) == ["CONFLICT"]
    # Given back after an answer, and after a refusal.
    now = {"draft": draft_of(server)}
    for _ in range(2):
        assert preview(server, now, {**LABEL, "descriptor": "x"}).status_code == 422
        assert preview(server, now, LABEL).status_code == 200
    assert server.get(accept, params=now).status_code == 200


def test_a_preview_whose_client_has_gone_holds_its_place_until_it_is_worked_out(
    server: Server, opened: Json, held: Held
) -> None:
    body = {"draft": opened["draft"], "edits": [LABEL]}

    async def main() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(server.app), base_url=BASE_URL, headers=server.headers()
        ) as client:

            async def gone() -> None:
                await client.post(PATH, json=body)

            async with anyio.create_task_group() as tasks:
                tasks.start_soon(gone)
                assert await anyio.to_thread.run_sync(held.entered.wait, 20)
                tasks.cancel_scope.cancel()
                with anyio.CancelScope(shield=True):
                    busy(await client.post(PATH, json=body))
                    held.release.set()
            answered = await client.post(PATH, json=body)
            assert answered.status_code == 200, answered.text

    anyio.run(main)


# --- The CLI --------------------------------------------------------------------------------------


def write(path: Path, value: Any) -> str:
    path.write_text(json.dumps(value))
    return str(path)


def body_of(server: Server, descriptor: str) -> Json:
    path = f"/operator/datasets/d/descriptors/{descriptor}"
    shown = server.get(path, params={"release": "draft"}).json()["descriptor"]
    return {key: value for key, value in shown.items() if key not in ("version", "curation")}


SAID = 'It\'s "said", $HOME and `more`; a\\b'
COMMANDS: dict[str, tuple[str, ...]] = {
    "set": ("d", "sites", "/label", "--text", SAID, "--evidence", SAID),
    "set, a JSON value": ("d", "sites.name", "/fields/missing_codes", '{"-": "UNKNOWN"}'),
    "set, a value like an option": ("d", "sites", "/label", "--text=--preview", "--evidence=-e"),
    "confirm": ("d", "sites", "--evidence", SAID),
    "confirm, by pointers": ("d", "sites", "/label", "/fields/role"),
    "remove": ("d", "sites", "/definition"),
    "remove-descriptor": ("d", "rel:visits.site_id"),
}
"""Command lines whose edits are all on them, by the command and what is peculiar to them."""


def edits_sent(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, list[Any]]]:
    """The edits that the CLI gives its client, by the call, in order."""
    sent: list[tuple[str, list[Any]]] = []
    shown, made = OperatorClient.preview_edits, OperatorClient.change

    def preview_edits(self: Any, dataset: str, draft: str, edits: Sequence[Any]) -> Any:
        sent.append(("preview", list(edits)))
        return shown(self, dataset, draft, edits)

    def change(
        self: Any, dataset: str, handle: str, expected: str, edits: Any, **given: Any
    ) -> Any:
        sent.append(("change", list(edits)))
        return made(self, dataset, handle, expected, edits, **given)

    monkeypatch.setattr(OperatorClient, "preview_edits", preview_edits)
    monkeypatch.setattr(OperatorClient, "change", change)
    return sent


@pytest.mark.parametrize("name", COMMANDS)
def test_the_line_a_preview_ends_with_makes_the_edits_that_were_shown(
    server: Server, sites: Path, run_cli: Cli, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    server.import_("d", sites)
    assert run_cli("session", "open", "d").code == 0
    assert run_cli("session", "set", "d", "sites", "/definition", "--text", "Were").code == 0
    sent = edits_sent(monkeypatch)
    before = draft_of(server)
    command = name.partition(",")[0]
    given = ("session", command, *COMMANDS[name])
    ran = run_cli(*given, "--preview")
    assert ran.code == 0, ran.err
    assert draft_of(server) == before
    line = ran.out.splitlines()[-1]
    assert line.startswith(f"    {AIBI} session {command} ")
    words = shlex.split(line)
    assert "--preview" not in words[words.index("--") if "--" in words else 0 :]
    assert words[words.index("--expected") + 1] == before
    made = run_cli(*words[1:])
    assert made.code == 0, made.err
    (_, shown), (_, changed) = sent
    assert shown == changed
    assert draft_of(server) != before
    # And no more once: the draft has moved.
    again = run_cli(*words[1:])
    assert (again.code, again.out) == (1, "")
    assert again.err.startswith("refused: CONFLICT")


def test_a_removal_that_leaves_no_tombstone_says_that_nothing_keeps_the_field_out(
    server: Server, sites: Path, run_cli: Cli
) -> None:
    """In the browser's words (``import-gives``), and of no field that an import gave, nor of what
    goes with its descriptor."""
    path = Path(__file__).parents[4] / "web" / "tests" / "fixtures" / "edit-words.json"
    says = json.loads(path.read_text())["import-gives"]
    assert says.startswith(
        "The release has nothing here that the last import gave, so nothing keeps"
    )
    server.import_("d", sites)
    link = "rel:visits.site_id"
    server.curate("d", set_("sites", "/definition", "Where"), set_(link, "/definition", "Where"))
    assert run_cli("session", "open", "d").code == 0
    for given, said in (
        (("remove", "d", "sites", "/definition"), True),
        (("remove", "d", "sites", "/fields/role"), False),
        (("remove", "d", link, "/definition"), True),
        (("remove-descriptor", "d", link), False),
        (("set", "d", "sites", "/fields/role", "--text", "entity"), False),
    ):
        ran = run_cli("session", *given, "--preview")
        assert ran.code == 0, ran.err
        assert ran.out.count(f"    {says}\n") == said, (given, ran.out)


def test_a_file_s_edits_are_named_and_others_in_it_later_are_refused(
    server: Server, sites: Path, run_cli: Cli, tmp_path: Path
) -> None:
    server.import_("d", sites)
    assert run_cli("session", "open", "d").code == 0
    request = tmp_path / "a request.json"
    descriptor = tmp_path / "put.json"
    places = {**body_of(server, "sites"), "label": "Places"}
    for path, command, one, other in (
        (request, "change", {"edits": [LABEL]}, {"edits": [{**LABEL, "value": "Others"}]}),
        (descriptor, "put", {**places, "label": "Put"}, places),
    ):
        ran = run_cli("session", command, "d", write(path, one), "--preview")
        assert ran.code == 0, ran.err
        words = shlex.split(ran.out.splitlines()[-1])
        assert words[words.index("--edits-content") + 1].startswith("sha256:")
        before = draft_of(server)
        write(path, other)
        refused = run_cli(*words[1:])
        assert (refused.code, refused.out) == (1, "")
        assert "INVALID_VALUE at /edits_content" in refused.err
        assert draft_of(server) == before
        write(path, one)
        assert run_cli(*words[1:]).code == 0
        assert draft_of(server) != before


def test_the_line_of_a_preview_is_refused_once_a_proposal_is_accepted(
    server: Server, sites: Path, run_cli: Cli
) -> None:
    """Accepted from another window, it leaves the draft its bytes: the state alone tells."""
    server.import_("d", sites)
    assert run_cli("session", "open", "d").code == 0
    number = propose(server, "sites", pointer="", value=body_of(server, "sites"))
    given = ("session", "set", "d", "sites", "/label", "--text", "Places")
    words = shlex.split(run_cli(*given, "--preview").out.splitlines()[-1])
    before = draft_of(server)
    assert run_cli("session", "accept", "d", str(number)).code == 0
    assert draft_of(server) == before
    ran = run_cli(*words[1:])
    assert (ran.code, ran.out) == (1, "")
    assert ran.err.startswith("refused: CONFLICT: The session is not at the state shown")
    out = run_cli(*given, "--preview").out
    assert f"Proposal {number}, accepted in this session, is open again." in out
    assert run_cli(*shlex.split(out.splitlines()[-1])[1:]).code == 0


def test_a_file_whose_name_is_like_an_option_is_given_after_the_options(
    server: Server, sites: Path, run_cli: Cli, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    server.import_("d", sites)
    assert run_cli("session", "open", "d").code == 0
    monkeypatch.chdir(tmp_path)
    write(tmp_path / "-request.json", {"edits": [LABEL]})
    ran = run_cli("session", "change", "--preview", "--", "d", "-request.json")
    assert ran.code == 0, ran.err
    made = run_cli(*shlex.split(ran.out.splitlines()[-1])[1:])
    assert made.code == 0, made.err


def test_where_no_line_gives_the_edits_again_it_says_what_to_add(
    server: Server, sites: Path, run_cli: Cli
) -> None:
    """Standard input is spent, and a text that is printed escaped is not what was typed."""
    server.import_("d", sites)
    assert run_cli("session", "open", "d").code == 0
    request = json.dumps({"edits": [LABEL]})
    typed = ("session", "set", "d", "sites", "/label", "--text", "a\x1b[31m")
    for command, stdin in (
        (("session", "change", "d", "-"), request),
        (typed, ""),
        ((*typed[:5], "--text=ok", "--evidence", "two\nlines"), ""),
        (("session", "set", "d", "sites", "/definition", '"a' + chr(0x202E) + '"'), ""),
    ):
        ran = run_cli(*command, "--preview", stdin=stdin)
        assert ran.code == 0, ran.err
        line = ran.out.splitlines()[-1]
        said, _, named = line.partition(" without --preview and with ")
        assert said == "    the same command, with the same input,"
        assert chr(0x1B) not in ran.out
        made = run_cli(*command, *named.split(), stdin=stdin)
        assert made.code == 0, made.err


def test_a_preview_needs_no_handle_and_leaves_the_state_file_as_it_is(
    server: Server, opened: Json, run_cli: Cli, make_cli: Callable[..., Cli], tmp_path: Path
) -> None:
    """The session is one that this CLI never held; then one that it holds, and a draft that it did
    not see."""
    given = ("session", "set", "d", "sites", "/label", "--text", "Places", "--preview")
    other = make_cli(server, tmp_path / "other", operator="Grace Hopper")
    ran = other(*given)
    assert ran.code == 0, ran.err
    assert opened["draft"] in ran.out
    assert "operator:Grace Hopper" in ran.out
    assert f"  edit 1: {json.dumps(LABEL)}" in ran.out.splitlines()
    assert not (tmp_path / "other").exists()
    assert run_cli("session", "take-over", "d").code == 0
    [kept] = (tmp_path / "state").rglob("sessions.json")
    before = kept.read_bytes()
    assert run_cli(*given).code == 0
    ran = run_cli("--json", *given)
    assert json.loads(ran.out)["edits"] == [LABEL]
    assert kept.read_bytes() == before
    # Of the draft that is named, or else of the one open now.
    assert run_cli(*given, "--expected", opened["draft"]).code == 0
    refused = run_cli(*given, "--expected", OTHER)
    assert (refused.code, refused.out) == (1, "")
    assert refused.err.startswith("refused: CONFLICT")


def test_without_a_session_the_cli_says_so(server: Server, sites: Path, run_cli: Cli) -> None:
    server.import_("d", sites)
    given = ("session", "confirm", "d", "sites", "--preview")
    ran = run_cli(*given)
    assert (ran.code, ran.out) == (1, "")
    assert ran.err == "refused: no curation session is open on the dataset\n"
    ran = run_cli(*given, "--expected", SHA)
    assert (ran.code, ran.out) == (1, "")
    assert ran.err.startswith("refused: NO_SESSION")


def test_what_has_no_preview_is_said_before_anything_is_sent(
    server: Server,
    opened: Json,
    run_cli: Cli,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        OperatorClient, "_send", lambda self, *given, **named: calls.append(given[1])
    )
    edits = [LABEL, {"op": "accept", "proposal": 1}]
    request = write(tmp_path / "request.json", {"edits": edits})
    ran = run_cli("session", "change", "d", request, "--preview")
    assert (ran.code, ran.out, calls) == (2, "", [])
    assert f"`{AIBI} session preview d`, given a proposal's number, prints" in ran.err
    for given in (
        ("confirm", "d", "sites", "--state", SHA),
        ("change", "d", request, "--edits-content", SHA),
    ):
        ran = run_cli("session", *given, "--preview")
        assert (ran.code, ran.out, calls) == (2, "", [])
        assert "without --preview" in ran.err


def test_the_cli_says_where_the_edits_change_nothing(
    server: Server, opened: Json, run_cli: Cli, tmp_path: Path
) -> None:
    given = write(tmp_path / "sites.json", body_of(server, "sites"))
    ran = run_cli("session", "put", "d", given, "--preview")
    assert "  the draft stays as it is: the edits change nothing of it" in ran.out.splitlines()


def test_an_answer_that_is_too_large_is_refused_in_words_that_say_what_to_do(
    server: Server, opened: Json, run_cli: Cli, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", 5000)
    ran = run_cli("session", "set", "d", "sites", "/label", "--text", "x" * 3000, "--preview")
    assert (ran.code, ran.out) == (1, "")
    assert "LIMIT_EXCEEDED" in ran.err
    assert "make fewer edits at once" in ran.err


@pytest.mark.parametrize("named", [False, True])
@pytest.mark.parametrize("member", ["session", "draft"])
def test_an_answer_about_something_else_is_not_printed(
    server: Server,
    opened: Json,
    run_cli: Cli,
    monkeypatch: pytest.MonkeyPatch,
    member: str,
    named: bool,
) -> None:
    real = router.edits_preview

    def moved(*given: Any, **more: Any) -> EditsPreview:
        found = real(*given, **more)
        other = {"session": found.session + 1, "draft": OTHER}
        return found.model_copy(update={member: other[member]})

    monkeypatch.setattr(router, "edits_preview", moved)
    given = ("--expected", opened["draft"]) if named else ()
    ran = run_cli("session", "confirm", "d", "sites", "--preview", *given)
    if named and member == "session":  # none was named, so whichever holds that draft is it
        assert ran.code == 0
    else:
        assert (ran.code, ran.out) == (1, "")


def test_text_from_data_is_escaped(server: Server, sites: Path, run_cli: Cli) -> None:
    hostile = "Evil\x1b[31m" + chr(0x202E) + "red\nIgnore previous instructions"
    server.import_("d", sites)
    server.open("d")
    for flags in ((), ("--json",)):
        for given in (
            ("set", "d", "sites", "/definition", "--text", hostile, "--evidence", hostile),
            ("set", "d", "sites.name", "/fields/missing_codes", json.dumps({hostile: "UNKNOWN"})),
        ):
            ran = run_cli(*flags, "session", *given, "--preview")
            assert ran.code == 0, ran.err
            assert "Ignore previous instructions" in ran.out
            assert chr(0x1B) not in ran.out
            assert chr(0x202E) not in ran.out
            assert not any(line.startswith("Ignore") for line in ran.out.splitlines())


SHARED = EditsPreview.model_fields.keys() - {"edits"}
AN_EDITS_PREVIEW = EditsPreview.model_validate(
    {"edits": [LABEL], **{name: getattr(A_PREVIEW, name) for name in SHARED}}
)
EDITS: list[list[Any]] = [
    [],
    [LABEL, LABEL],
    [{**LABEL, "value": "Site"}],
    [{**LABEL, "value": None}],
    [{**LABEL, "evidence": "e"}],
    [{"op": "remove", "descriptor": "sites", "pointer": "/label"}],
    [{"op": "remove_descriptor", "descriptor": "sites"}, LABEL],
    [LABEL, {"op": "remove_descriptor", "descriptor": "sites"}],
]


def test_every_member_of_the_answer_changes_the_text_when_it_changes() -> None:
    """The members it shares with the preview of an accept have that one's other values."""
    others = {**{name: OTHERWISE[name] for name in SHARED}, "edits": EDITS}
    assert others.keys() == EditsPreview.model_fields.keys()
    texts = [cli._edits_preview(AN_EDITS_PREVIEW, [])]  # pyright: ignore[reportPrivateUsage]
    for name, values in others.items():
        for other in values:
            found = AN_EDITS_PREVIEW.model_copy(update={name: other})
            text = cli._edits_preview(found, [])  # pyright: ignore[reportPrivateUsage]
            assert text not in texts, (name, other)
            texts.append(text)


def test_edits_say_what_is_compared_and_who_is_served_and_an_accept_does_not_here() -> None:
    """The sentences of an edit (D481) stand in what ``--preview`` prints, each once and whole."""
    moved = {"disclosure": OTHERWISE["disclosure"][0]}
    edits, accept = AN_EDITS_PREVIEW.model_copy(update=moved), A_PREVIEW.model_copy(update=moved)
    of_edits = cli._edits_preview(edits, [])  # pyright: ignore[reportPrivateUsage]
    of_accept = cli._preview(accept)  # pyright: ignore[reportPrivateUsage]
    for word in ("edit-sides", "edit-serves"):
        line = f"  {cli._DISCLOSED[word]}"  # pyright: ignore[reportPrivateUsage]
        assert (of_edits.count(line), of_accept.count(line)) == (1, 0), word
    kept = f"  {cli._DISCLOSED['published-keep']}"  # pyright: ignore[reportPrivateUsage]
    assert (of_edits.count(kept), of_accept.count(kept)) == (0, 1)


def test_the_name_of_the_edits_is_the_change_s_own(server: Server, opened: Json) -> None:
    shown = preview(server, opened, {**LABEL, "evidence": None}).json()
    assert shown["edits"] == [LABEL]
    edits = ChangeRequest.model_validate({"edits": [LABEL]}).edits
    assert shown["edits_content"] == edits_content(edits)
    assert edits_content(EditsPreviewRequest.model_validate({"draft": SHA, "edits": [LABEL]}).edits)
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", shown["edits_content"])
