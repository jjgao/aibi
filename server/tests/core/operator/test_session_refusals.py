"""What a refusal says of a curation session that is open and may be a colleague's (D479).

The server's own words reach a person in a notice of the page and on the command line. Where a
write meets a session that is not known to be the asker's, they say whose it is and since when,
and never to take it over, to publish it or to discard it: that would take a colleague's session
from under them.

The class is read from the code, three ways, none of which is a list of the refusals written here:

- **every write of the operator's router**, by its routes, is sent by Ada while Bea's session is
  open, its draft holding a proposal: with no session of Ada's, with one that Bea took over, and
  with one that has ended. Each refusal is held to the rule, and Bea's session is as it was after
  each;
- **every refusal raised where the store has found a session open** (``open_session_of`` and the
  helpers that call it, by the syntax tree) says ``Store.whose``, or is one that only the holder
  of its handle, or an asker with no session to speak of, can get, and is named here as that
  (``SETTLED``);
- **every string of the server's source** that tells to take over, publish, discard or end a
  session, or names the command that does, is named here with where it stands and why (``WAYS``),
  so that a new one anywhere fails until it is thought about.

``web/tests/fixtures/session-refusals.json`` is what the first gives for the writes a page sends;
``fate-orders.test.ts`` reads each beside the notice that shows it. ``AIBI_WRITE_GOLDEN=1`` writes
it.

Mutants: the old words of the opening, the import, the erasure and the rejection; ``whose``
without who, without since when or without who took it over last; a refusal that names the commands
`session take-over` and `session discard`, in the erasure or in a module that looked for no session.
"""

import ast
import json
import os
import re
import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import APIRoute
from tests.core.operator.harness import ADA, BASE_URL, Cli, Server

from aibi.core.operator import router
from aibi.core.schema.curation import ProposalInput
from aibi.core.store.proposals import propose_descriptor

SOURCE = Path(router.__file__).parents[2]
FIXTURE = Path(__file__).parents[4] / "web" / "tests" / "fixtures" / "session-refusals.json"
BEA = "Bea Example"

TELLS = re.compile(
    r"\btak(?:e|es|ing) (?:(?:it|that|this|one|them|the|an?|open|curation|session|draft)\b ?)*"
    r"over\b"
    r"|\b(?:publish|discard|end|close|finish)\b (?:it|them|one|that|this|the (?:open |curation )?"
    r"(?:session|draft))\b"
    r"|\b(?:publish|discard) or (?:publish|discard)\b"
    r"|\b(?:change|edit) the draft\b"
    r"|\btake-over\b|\bsession (?:publish|discard)\b",
    re.IGNORECASE,
)
"""Words that tell of taking a session over, or of ending it or changing its draft, the commands
that do so among them, with ``aibi`` before them or not."""


# --- Every write, by the router's routes ----------------------------------------------------------

ZERO = "sha256:" + "0" * 64
HANDLE = "ses_" + "A" * 43
LABEL = {"op": "set", "descriptor": "sites", "pointer": "/label", "value": "Field sites"}
PAGE = {
    "import_dataset": "import_dataset",
    "reimport": "reimport",
    "open_session": "open",
    "accept": "accept",
    "confirm": "confirm",
    "remove": "remove",
    "remove_descriptor": "remove_descriptor",
    "set": "set",
    "reject": "reject",
    "take_over": "take_over",
    "publish": "publish",
    "discard": "discard",
}
"""The writes that a page sends, by the route's operation, as the page names them; its changes by
the edit of each (``EDITS``)."""
EDITS = {
    "accept": {"op": "accept", "proposal": 1},
    "confirm": {"op": "confirm", "descriptor": "sites", "pointers": ["/label"]},
    "remove": {"op": "remove", "descriptor": "sites", "pointer": "/definition"},
    "remove_descriptor": {"op": "remove_descriptor", "descriptor": "sites.north"},
    "set": LABEL,
}
"""The changes that a page sends, each of one edit (D467, D481, D483, D487)."""
AFTER = {"import_dataset", "reimport", "withdraw", "erase_dataset", "open_session", "reject"}
"""The operations that Bea's session refuses to one who names no session of their own."""
BY_HANDLE = {"change", *EDITS, "publish", "discard", "take_over"}
"""Those that name a session: refused, since the one Ada names is not open or not Ada's."""
LEFT = {"proposers", "reject_all", "issuance", "prune", "edits_preview", router.UPLOAD_OPERATION}
"""Those that no open session stops, and that end or take none."""


def _writes(server: Server) -> dict[str, str]:
    """Every route that is not a read, by its operation: its path."""
    found = {
        route.operation_id or "": route.path
        for route in router.operator_router(server.services).routes
        if isinstance(route, APIRoute) and not set(route.methods or ()) <= {"GET", "HEAD"}
    }
    assert "" not in found
    return found


def _bodies(sites: Path, held: dict[str, Any], theirs: dict[str, Any]) -> dict[str, Any]:
    source = {"source": {"path": str(sites)}}
    named = {"handle": held["handle"], "expected": held["draft"]}
    return {
        "import_dataset": source,
        "reimport": source,
        "withdraw": {"release": 1},
        "erase_dataset": {"table": "sites", "key": ["s1"]},
        "proposers": {},
        "reject": {},
        "reject_all": {"kind": "agent"},
        "issuance": {"id": "iss_" + "A" * 43},
        "prune": {},
        "open_session": {},
        "change": {**named, "edits": [LABEL]},
        "edits_preview": {"draft": theirs["draft"], "edits": [LABEL]},
        "publish": named,
        "discard": named,
        "take_over": {"session": held["session"], "expected": held["draft"]},
    }


def _plain(refusals: list[Any]) -> str:
    return " ".join(
        str(part.get("text", part.get("data"))) for each in refusals for part in each["message"]
    )


def _of_bea(server: Server) -> dict[str, Any]:
    held = server.open("d", operator=BEA)
    accept = {"op": "accept", "proposal": 1}
    body = {"handle": held["handle"], "expected": held["draft"], "edits": [accept]}
    changed = server.post("/operator/datasets/d/session/change", body, operator=BEA)
    assert changed.status_code == 200, changed.text
    return {**held, "draft": changed.json()["draft"]}


def _none(server: Server) -> tuple[dict[str, Any], dict[str, Any]]:
    """Ada holds nothing, and names a session that never was."""
    return {"session": 99, "handle": HANDLE, "draft": ZERO}, _of_bea(server)


def _taken(server: Server) -> tuple[dict[str, Any], dict[str, Any]]:
    """Ada's session, which Bea took over and went on with."""
    held = server.open("d")
    taken = server.post("/operator/datasets/d/session/take-over", operator=BEA).json()
    accept = {"op": "accept", "proposal": 1}
    body = {"handle": taken["handle"], "expected": taken["draft"], "edits": [accept]}
    changed = server.post("/operator/datasets/d/session/change", body, operator=BEA)
    assert changed.status_code == 200, changed.text
    return held, {**taken, "draft": changed.json()["draft"]}


def _ended(server: Server) -> tuple[dict[str, Any], dict[str, Any]]:
    """Ada's session, which has ended, and Bea's, opened since."""
    held = server.open("d")
    assert server.end("d", held, held["draft"], "discard").status_code == 200
    return held, _of_bea(server)


WORLDS = {"none": _none, "taken over": _taken, "ended": _ended}
Asked = dict[str, tuple[int, list[Any]]]


def _asked(server: Server, sites: Path, world: str) -> Asked:
    """What the server answers to each write of Ada's, with Bea's session open throughout."""
    server.import_("d", sites)
    given = ProposalInput(
        descriptor="sites", pointer="/definition", value="Where visits are made", evidence="Read"
    )
    assert propose_descriptor(server.store, "d", given, "agent:reader") == 1
    held, theirs = WORLDS[world](server)
    before = server.get("/operator/datasets/d").json()["session"]
    assert before["draft"] == theirs["draft"]
    bodies = _bodies(sites, held, theirs)
    writes = _writes(server)
    assert writes.keys() == bodies.keys() | {router.UPLOAD_OPERATION}, "a write has no request here"
    found: Asked = {}
    for operation, path in writes.items():
        url = path.format(dataset="d", proposal=1)
        if operation == router.UPLOAD_OPERATION:
            headers = {**server.headers(), "Content-Type": "application/octet-stream"}
            answer = server.client.post(url, content=b"site_id\ns1\n", headers=headers)
        else:
            answer = server.post(url, bodies[operation])
        refused = answer.status_code >= 400
        found[operation] = (answer.status_code, answer.json()["refusals"] if refused else [])
        assert server.get("/operator/datasets/d").json()["session"] == before, operation
    for name, edit in EDITS.items():
        body = {**bodies["change"], "edits": [edit]}
        answer = server.post(writes["change"].format(dataset="d"), body)
        found[name] = (answer.status_code, answer.json()["refusals"])
        assert server.get("/operator/datasets/d").json()["session"] == before, name
    return found


@pytest.fixture(params=WORLDS)
def world(request: pytest.FixtureRequest) -> str:
    return str(request.param)


def test_no_refusal_of_a_write_sends_anyone_to_anothers_session(
    server: Server, sites: Path, world: str
) -> None:
    asked = _asked(server, sites, world)
    assert asked.keys() == AFTER | BY_HANDLE | LEFT
    refused = {operation for operation, (_, refusals) in asked.items() if refusals}
    assert refused >= AFTER | BY_HANDLE
    for operation, (_, refusals) in asked.items():
        said = _plain(refusals)
        assert TELLS.search(said) is None, (operation, said)
        if operation not in AFTER | BY_HANDLE:
            assert "session" not in said, (operation, said)
            continue
        who = ADA if world == "taken over" else BEA
        assert re.search(rf"session \d+ is open on the dataset, opened by\s+operator:{who}", said)
        assert re.search(r"at\s+2026-01-01T00:0\d:\d\d(\.\d+)?Z", said), (operation, said)
        assert ("last taken over by  operator:" + BEA in said) == (world == "taken over"), said
        assert "It may be a colleague's, with work in it that is not published." in said
        assert HANDLE not in said


def test_the_page_is_tested_with_the_servers_words(
    make_server: Callable[..., Server], sites: Path
) -> None:
    """The fixture that the page's tests read: each refusal of a write it sends, in each world."""
    found: dict[str, dict[str, Any]] = {}
    for number, world in enumerate(WORLDS):
        server = make_server(name=f"server{number}")
        own = Path(shutil.copytree(sites, server.imports / "sites"))
        for operation, (status, refusals) in _asked(server, own, world).items():
            if operation in PAGE:
                said = json.loads(
                    re.sub(r"2026-01-01T[0-9:.]+Z", "2026-12-27T09:00:00Z", json.dumps(refusals))
                )
                found.setdefault(PAGE[operation], {})[world] = {"status": status, "refusals": said}
    written = json.dumps(found, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if os.environ.get("AIBI_WRITE_GOLDEN") == "1":
        FIXTURE.write_text(written, encoding="utf-8")
    assert FIXTURE.read_text(encoding="utf-8") == written


def test_whose_it_is_is_the_last_who_took_this_session_over(server: Server, sites: Path) -> None:
    server.import_("d", sites)

    def said() -> str:
        refused = server.post("/operator/datasets/d/session/open")
        return _plain(refused.json()["refusals"])

    server.open("d")
    assert "taken over" not in said()
    for name in (BEA, "Cyd Example", BEA, "Dee Example"):
        taken = server.post("/operator/datasets/d/session/take-over", operator=name).json()
        assert said().startswith(
            f"Curation session 1 is open on the dataset, opened by  operator:{ADA}"
        )
        assert re.findall(r"last taken over by  operator:([\w ]+?)  at ", said()) == [name]
    assert server.end("d", taken, taken["draft"], "discard").status_code == 200
    # Of the next session nobody has taken over, nothing of the one before is said.
    server.open("d", operator="Cyd Example")
    assert "Curation session 2 is open on the dataset, opened by  operator:Cyd Example" in said()
    assert "taken over" not in said()


def test_the_command_lines_hint_shows_whose_session_is_open(
    server: Server, sites: Path, run_cli: Cli
) -> None:
    server.import_("d", sites)
    assert run_cli("session", "open", "d").code == 0
    taken = server.post("/operator/datasets/d/session/take-over", operator=BEA).json()
    for argv in (("session", "open", "d"), ("session", "discard", "d")):
        ran = run_cli(*argv)
        assert ran.code == 1
        assert f"last taken over by operator:{BEA} at " in ran.err.replace('"', "")
        assert TELLS.search(ran.err) is None, ran.err
    hint = f"`aibi --server {BASE_URL} --operator '{ADA}' status d` shows who opened it"
    assert hint in ran.err
    assert server.get("/operator/datasets/d").json()["session"]["session"] == taken["session"]


# --- Every refusal of the source ------------------------------------------------------------------

FINDS = {"open_session_of", "sessions", "_open"}
"""What finds the open session, anywhere in the core: the two queries, and the helpers of that name
around them."""
CHECKED = "_checked"
"""``sessions._checked``: what comes after it is for one who gave the open session's handle."""

NOBODYS = "no session is open, or none is spoken of"
SHOWN = "says that what was shown has moved, and nothing of what to do"
HOLDS = "only for one who gave the handle of the session that is open"
SETTLED = {
    "No curation session is open on the dataset": NOBODYS,
    "No session is open": NOBODYS,
    "Another operation ({}) is running on the dataset; try again once it ends": NOBODYS,
    "Rejecting a proposal is an operator's: operator:<name>": NOBODYS,
    "No open proposal of the dataset has the id {}": NOBODYS,
    "Name one proposer (agent:<name>, model:<identifier> or importer:<name>@<version>), or one "
    "kind of proposer (agent, model or importer), not both": NOBODYS,
    "The dataset has no published release": NOBODYS,
    "The dataset has no release": NOBODYS,
    "The dataset has no release @{}": NOBODYS,
    "No release of the dataset has that hash": NOBODYS,
    "Release @{} was withdrawn": NOBODYS,
    "Not a release pin": NOBODYS,
    "The latest published release is not the one shown: another was published, or it was "
    "withdrawn": NOBODYS,
    "The draft is not at the state named: another change came first": SHOWN,
    "The start is past the last item of the draft's changes": SHOWN,
    "A page after the first names the state and the start that the page before gave in next: "
    "both or neither": SHOWN,
    "The draft holds no descriptor of the id the page starts after: name the one that the page "
    "before gave as next": SHOWN,
    "The draft holds no descriptor of that id: it was removed in this session, or was never "
    "there": SHOWN,
    "The draft is not at the state expected: another change came first": HOLDS,
    "A proposal the change accepts was decided meanwhile": HOLDS,
    "The release the session was opened from is no longer the latest published one": HOLDS,
    "The draft equals the latest published release": HOLDS,
}
"""The refusals of the functions that look for the open session which do not say whose it is, and
why they need not: a new one fails until it stands here or says it."""

CLI, CLIENT, ROUTER = (f"core/operator/{name}.py" for name in ("cli", "client", "router"))
WAYS: dict[str, tuple[tuple[str, ...], str]] = {
    "  the draft is a release that was withdrawn, which is never published again: whoever holds "
    "the session can change the draft, or discard it": (
        (f"{CLI}:_changes",),
        "`aibi changes`: a fact, of who holds it",
    ),
    "A browser's publish or discard names the state the draft's changes were listed at (GET "
    "/operator/datasets/<dataset>/session/changes)": (
        (f"{ROUTER}:_listed_to_a_browser",),
        "what a request holds, for who sends one",
    ),
    "A take-over names the session and the draft it was shown (GET /operator/datasets/<dataset>), "
    "both or neither, and a browser's names both": (
        (f"{ROUTER}:take_over",),
        "what a request holds, for who sends one",
    ),
    "/datasets/{dataset}/session/take-over": ((f"{ROUTER}:take_over",), "the route"),
    "take-over": (
        (f"{CLI}:_parser", f"{CLI}:session", f"{CLIENT}:take_over"),
        "the command's name where it is declared and dispatched, and the route's last part",
    ),
    "publish the draft": ((f"{CLI}:_parser",), "the help of `aibi session publish`"),
    "discard the draft": ((f"{CLI}:_parser",), "the help of `aibi session discard`"),
    "take the session over with a new handle": (
        (f"{CLI}:_parser",),
        "the help of `aibi session take-over`",
    ),
    "publish or discard": (
        (f"{CLI}:_changes",),
        "`aibi changes`, before the commands for each, which need its handle",
    ),
    "; or, where this one has none of the withheld rows, publish it without the setting. ": (
        ("core/store/protection.py:_shown_alike",),
        "a re-import's refusal: the table, not a session",
    ),
    ", publish it without the setting. ": (
        ("core/store/protection.py:_later",),
        "a re-import's refusal: the table, not a session",
    ),
    ", set the setting on it in a curation session to hide it too, or publish it without. ": (
        ("core/store/protection.py:_later",),
        "a re-import's refusal: the table, whose setting one's own session gives it",
    ),
}
"""Every other string of the server that has the words of ``TELLS``: each function that holds it,
once for each time, and why it may. A command's name put into a hint by another function, or a
second time by one of these, is not among them."""


def _said(node: ast.AST) -> str | None:
    """A string as it is written, with ``{}`` for what is put into it."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return "".join(_said(value) or "{}" for value in node.values)
    return None


def _written(tree: ast.AST) -> dict[int, str]:
    """Every string but the docstrings and those that stand alone, as a comment does, by the id of
    its node."""
    left = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    left |= {
        id(part)
        for node in ast.walk(tree)
        if isinstance(node, ast.JoinedStr)
        for part in node.values
    }
    found = {id(node): _said(node) for node in ast.walk(tree) if id(node) not in left}
    return {at: said for at, said in found.items() if said is not None}


def _strings(tree: ast.AST) -> Iterator[str]:
    yield from _written(tree).values()


def _called(node: ast.AST) -> str:
    if not isinstance(node, ast.Call):
        return ""
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return node.func.id if isinstance(node.func, ast.Name) else ""


def _modules(*parts: str) -> Iterator[tuple[str, ast.Module]]:
    for path in sorted(SOURCE.joinpath(*parts).rglob("*.py")):
        yield str(path.relative_to(SOURCE)), ast.parse(path.read_text(encoding="utf-8"))


def _refusals_of_a_session() -> Iterator[tuple[str, bool, tuple[str, ...]]]:
    """Each refusal of a function that finds the open session, or that is given it by
    ``_checked``: where, whether it says ``whose``, and its strings."""
    for module, tree in _modules("core"):
        for function in ast.walk(tree):
            if not isinstance(function, ast.FunctionDef | ast.AsyncFunctionDef):
                continue
            calls = {_called(node) for node in ast.walk(function)}
            of_sessions = module == "core/store/sessions.py" and CHECKED in calls
            if not (calls & FINDS or of_sessions):
                continue
            for node in ast.walk(function):
                if isinstance(node, ast.Raise) and node.exc is not None:
                    whose = any(_called(part) == "whose" for part in ast.walk(node.exc))
                    yield f"{module}:{function.name}", whose, tuple(_strings(node.exc))


def test_every_refusal_that_an_open_session_causes_says_whose_it_is() -> None:
    found = list(_refusals_of_a_session())
    saying = sorted(where.removeprefix("core/store/") for where, whose, _ in found if whose)
    assert saying == [
        "erasure.py:_erase",
        "proposals.py:reject_proposal",
        "sessions.py:_checked",
        "sessions.py:open_session",
        "sessions.py:take_over",
        "sessions.py:take_over",
        "store.py:exclusive",
    ]
    others = {
        said: where
        for where, whose, strings in found
        if not whose
        for said in strings
        if " " in said
    }
    assert others.keys() == SETTLED.keys(), others


def _placed(tree: ast.AST, name: str = "") -> Iterator[tuple[str, ast.AST]]:
    """Every node, with the name of the innermost function that holds it."""
    for node in ast.iter_child_nodes(tree):
        inner = node.name if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) else name
        yield inner, node
        yield from _placed(node, inner)


def test_every_sentence_that_tells_of_ending_or_taking_a_session_is_known() -> None:
    found: dict[str, list[str]] = {}
    for module, tree in _modules():
        written = _written(tree)
        for name, node in _placed(tree):
            said = written.get(id(node))
            if said is not None and TELLS.search(said) is not None:
                found.setdefault(said, []).append(f"{module}:{name}")
    assert {said: tuple(sorted(at)) for said, at in found.items()} == {
        said: at for said, (at, _) in WAYS.items()
    }


@pytest.mark.parametrize(
    "said",
    [
        "A curation session is open on the dataset: take it over, publish or discard it",
        "Curation session 3 is open on the dataset; publish or discard it first",
        "its draft may hold the row; end it first",
        "discard the session, or change the draft away from the proposal, first",
        "hint: the session was taken over, or changed elsewhere; `aibi changes d` lists its "
        "current draft, and `aibi session take-over d` continues from it",
        "Its draft may hold the row: run `aibi session take-over`, then `aibi session discard`",
        "session take-over",
        "Run aibi session publish",
        "give session discard",
        "Take over the open session",
    ],
)
def test_the_words_that_send_a_person_on_are_met(said: str) -> None:
    assert TELLS.search(said) is not None
