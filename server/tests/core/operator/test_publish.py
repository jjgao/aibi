"""What a publish over HTTP asks for, and what it answers (SPEC D468, D415, D463, D465, D249).

- A browser's publish names the state its changes were listed at, as its discard does, and a
  take-over the session it was shown: each by the four records a request can have, and no other
  route takes such a body.
- The answer names the session and the release that were published, as the store's own tables have
  them, whatever happens before it is given; and the release that the proposers read, which another
  publish or a withdrawal can have moved.
- Every step after the commit, made to raise each kind of error: nothing after it is answered as a
  refusal of the publish.
- A dataset's state is read as of one moment, whatever another operator does between two reads.

Mutants: the state asked of the discard alone; the state asked for after the store; the session,
the label or the manifest read again after the commit; ``release`` the one published and not the
one read; a step after the commit unguarded; the sweep's or the proposers' error raised as it is;
the state's session, or its latest release, read outside the lock.
"""

import json
import logging
import secrets
import threading
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import Receive, Scope, Send
from tests.core.operator.harness import AIBI, surveys_registry

from aibi.core.api.errors import install
from aibi.core.classify import CLASSIFIED_KEY, Classified
from aibi.core.operator import router
from aibi.core.operator.auth import OPERATOR_KEY
from aibi.core.operator.router import OPERATOR_BODIES, operator_router
from aibi.core.schema.operator import SessionEnd
from aibi.core.schema.pack_api import Proposal, ReleaseView
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store import proposals, sessions
from aibi.core.store.build import BuildRefused
from aibi.core.store.edits import EditRefused
from aibi.core.store.store import StoreRefused

Server = Any
MakeServer = Any
Cli = Any
Json = dict[str, Any]
OWN = "http://127.0.0.1:8000"
DATASET = "/operator/datasets/d"
RELABEL = {"op": "set", "descriptor": "sites", "pointer": "/label", "value": "Field sites"}
OTHER = "sha256:" + "0" * 64


def codes(response: Any) -> list[str]:
    return [refusal["code"] for refusal in response.json()["refusals"]]


def state(server: Server) -> Json:
    found: Json = server.get(DATASET).json()
    return found


def drafted(server: Server) -> Json:
    """An open session of one change: what an end of it names."""
    held = server.open("d")
    draft = server.change("d", held, RELABEL).json()["draft"]
    listed = server.get(f"{DATASET}/session/changes", params={"draft": draft}).json()
    return {"handle": held["handle"], "expected": draft, "state": listed["state"]}


# --- What a browser must name ---------------------------------------------------------------------

Send_ = Callable[[Server, str, Json], Any]


def csrf(server: Server) -> dict[str, str]:
    value = server.get("/operator/csrf", headers={"Origin": OWN}).json()["csrf"]
    return {"Origin": OWN, "Aibi-CSRF": value}


def a_browser(server: Server, path: str, body: Json) -> Any:
    return server.post(path, body, headers=csrf(server))


def a_client(server: Server, path: str, body: Json) -> Any:
    return server.post(path, body)


def a_forged_record(server: Server, path: str, body: Json) -> Any:
    """A browser's request, with an attempt id as each has (D477), whose scope says already that
    no browser sent it."""
    headers = {**server.headers(), **csrf(server), "Aibi-Attempt": secrets.token_urlsafe(32)}

    async def claiming(scope: Scope, receive: Receive, send: Send) -> None:
        record = Classified(kind="operator", root="", browser=False)
        await server.app({**scope, CLASSIFIED_KEY: record}, receive, send)

    with TestClient(claiming, base_url=OWN) as client:
        return client.post(path, json=body, headers=headers)


def no_record(server: Server, path: str, body: Json) -> Any:
    app = FastAPI()
    install(app)
    app.include_router(operator_router(server.services))

    async def attributed(scope: Scope, receive: Receive, send: Send) -> None:
        await app({**scope, OPERATOR_KEY: "operator:Ada"}, receive, send)

    with TestClient(attributed, base_url=OWN) as client:
        return client.post(path, json=body)


RECORDS: dict[str, tuple[Send_, bool]] = {
    "a browser's": (a_browser, True),
    "a client's": (a_client, False),
    "a forged one": (a_forged_record, True),
    "none": (no_record, True),
}
"""How each request is recorded, and whether it is taken for a browser's."""


class Unasked:
    """A store that notes whatever it is asked for, and gives nothing."""

    def __init__(self, asked: list[str]) -> None:
        self._asked = asked

    def __getattr__(self, name: str) -> Any:
        self._asked.append(name)
        raise AssertionError(f"the store was asked for {name}")


@pytest.mark.parametrize("record", RECORDS)
@pytest.mark.parametrize("action", ["publish", "discard", "take-over"])
def test_what_a_browser_sends_of_an_open_session_names_what_it_was_shown(
    server: Server, sites: Path, monkeypatch: pytest.MonkeyPatch, action: str, record: str
) -> None:
    server.import_("d", sites)
    named = drafted(server)
    before = state(server)
    path = f"{DATASET}/session/{action}"
    if action == "take-over":
        session = before["session"]
        named = {"session": session["session"], "expected": session["draft"]}
        without: Json = {}
    else:
        without = {name: value for name, value in named.items() if name != "state"}
    send, browser = RECORDS[record]
    asked: list[str] = []
    with monkeypatch.context() as patch:
        if browser:
            # Whatever the store or its database would be asked for, by any name.
            patch.setitem(vars(server.services), "store", Unasked(asked))
        answer = send(server, path, without)
    if browser:
        assert (answer.status_code, codes(answer)) == (422, ["INVALID_VALUE"])
        assert not asked, "a refusal that the store was asked for"
        assert before == state(server)
        assert named.get("handle", "ses_") not in answer.text
        answer = send(server, path, named)
    assert answer.status_code == 200, answer.text
    if action == "publish":
        labels = [label["label"] for label in state(server)["labels"]]
        assert (labels, state(server)["session"]) == ([1, 2], None)
    elif action == "discard":
        assert (len(state(server)["labels"]), state(server)["session"]) == (1, None)


def test_a_browser_s_publish_of_another_state_publishes_nothing(
    server: Server, sites: Path
) -> None:
    server.import_("d", sites)
    named = drafted(server)
    before = state(server)
    stale = a_browser(server, f"{DATASET}/session/publish", {**named, "state": OTHER})
    assert (stale.status_code, codes(stale)) == (409, ["CONFLICT"])
    absent = a_browser(server, f"{DATASET}/session/publish", {**named, "state": None})
    assert (absent.status_code, codes(absent)) == (422, ["INVALID_VALUE"])
    assert state(server) == before


def test_no_other_route_takes_a_state_to_end_a_session_at() -> None:
    """One that did would have to ask a browser for it too. A change takes one, where it accepts
    what a preview showed (D466), and a withdrawal one of the releases (D490): neither ends a
    session."""
    ending = {body.operation for body in OPERATOR_BODIES if issubclass(body.model, SessionEnd)}
    assert ending == {"publish", "discard"}
    stated = {body.operation for body in OPERATOR_BODIES if "state" in body.model.model_fields}
    assert stated == ending | {"change", "withdraw"}


# --- What the answer names ------------------------------------------------------------------------


def surveyed(make_server: MakeServer, *proposer: Any, name: str = "server") -> Server:
    """A server whose dataset ``d`` lists a pack with a proposer: the harness's own, or the one
    given, ``None`` for a pack without one."""
    server = make_server(registry=surveys_registry(*proposer), name=name)
    (server.imports / "sites.csv").write_bytes(b"site_id,name\ns1,North\n")
    source = {"source": {"path": str(server.imports / "sites.csv")}, "pack": "surveys"}
    response = server.post(f"{DATASET}/import", source)
    assert response.status_code == 200, response.text
    return server


def published(server: Server) -> tuple[int, int, str]:
    """The first publish of a session as the store's own tables have it."""
    query = server.store.db.connection.execute
    [row] = query("SELECT label, manifest FROM labels WHERE dataset = 'd' AND label = 2").fetchall()
    session = query("SELECT min(id) FROM sessions WHERE outcome = 'published'").fetchone()
    return session[0], row[0], row[1]


@pytest.mark.parametrize("gap", ["nothing", "a withdrawal", "a publish"])
def test_the_answer_names_what_was_published_and_what_the_proposers_read(
    make_server: MakeServer, monkeypatch: pytest.MonkeyPatch, gap: str
) -> None:
    server = surveyed(make_server)
    store = server.store
    run = proposals.run_proposers

    def after(*given: Any) -> Any:
        with monkeypatch.context() as patch:
            patch.setattr(sessions, "run_proposers", run)
            if gap == "a withdrawal":
                store.withdraw("d", 2, "operator:bea")
            elif gap == "a publish":
                server.curate("d", {**RELABEL, "value": "Else"})
        return run(*given)

    named = drafted(server)
    monkeypatch.setattr(sessions, "run_proposers", after)
    answer = server.post(f"{DATASET}/session/publish", named)
    assert answer.status_code == 200, answer.text
    found = answer.json()
    assert (found["session"], found["label"], found["manifest"]) == published(server)
    assert found["manifest"] == named["expected"]
    labels = {label["label"]: label["manifest"] for label in state(server)["labels"]}
    read = {"nothing": 2, "a withdrawal": 1, "a publish": 3}[gap]
    assert found["proposers"]["release"] == labels[read]


@pytest.mark.parametrize("gap", ["a withdrawal", "a publish"])
def test_the_proposals_are_of_the_latest_release_of_their_own_moment(
    make_server: MakeServer, gap: str
) -> None:
    """Why no text says that they are of ``release``."""
    during: list[Callable[[], None]] = []

    def proposer(release: ReleaseView) -> Sequence[Proposal]:
        while during:
            during.pop()()
        return [Proposal("sites", "/definition", "The sites")]

    server = surveyed(make_server, proposer)
    before = {p["id"] for p in server.get(f"{DATASET}/queue").json()["proposals"]}
    named = drafted(server)
    during.append(
        (lambda: server.store.withdraw("d", 2, "operator:bea") and None)
        if gap == "a withdrawal"
        else (lambda: server.curate("d", {**RELABEL, "value": "Else"}) and None)
    )
    ran = server.post(f"{DATASET}/session/publish", named).json()["proposers"]
    labels = {label["label"]: label["manifest"] for label in state(server)["labels"]}
    assert ran["release"] == labels[2]
    [number] = ran["proposals"]
    listed = {p["id"]: p["release"] for p in server.get(f"{DATASET}/queue").json()["proposals"]}
    now = labels[1 if gap == "a withdrawal" else 3]
    assert number in before or listed[number] == now
    assert listed[number] != ran["release"]


def test_no_release_is_named_where_no_proposer_ran(
    make_server: MakeServer, sites_only: Callable[[Server], None]
) -> None:
    server = make_server(registry=surveys_registry())
    sites_only(server)
    named = drafted(server)
    answer = server.post(f"{DATASET}/session/publish", named).json()
    assert answer["proposers"] == {"release": None, "proposals": [], "skipped": []}
    listed = surveyed(make_server, None, name="listed")
    answer = listed.post(f"{DATASET}/session/publish", drafted(listed)).json()
    assert answer["proposers"] == {"release": None, "proposals": [], "skipped": []}
    without = make_server(name="without")
    sites_only(without)
    ended = without.post(f"{DATASET}/session/publish", drafted(without)).json()
    assert ended.keys() == {"dataset", "session", "label", "manifest"}


@pytest.fixture
def sites_only() -> Callable[[Server], None]:
    def import_(server: Server) -> None:
        (server.imports / "sites.csv").write_bytes(b"site_id,name\ns1,North\n")
        server.import_("d", server.imports / "sites.csv")

    return import_


def test_the_cli_says_what_was_published_and_what_the_proposers_read(
    make_server: MakeServer, make_cli: Any, tmp_path: Path
) -> None:
    server = surveyed(make_server)
    run = make_cli(server, tmp_path / "state")
    assert run("session", "open", "d").code == 0
    assert run("session", "set", "d", "sites", "/label", "--text", "S").code == 0
    ran = run("session", "publish", "d")
    assert ran.code == 0, ran.err
    session, label, manifest = published(server)
    assert ran.out.splitlines()[:2] == [
        f"Published d @{label} ({manifest}), session {session}",
        f"  the curation proposers read {manifest}",
    ]


def test_the_cli_says_that_what_the_proposers_did_is_not_known(
    make_server: MakeServer, make_cli: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = surveyed(make_server)
    run = make_cli(server, tmp_path / "state")
    assert run("session", "open", "d").code == 0
    assert run("session", "set", "d", "sites", "/label", "--text", "S").code == 0
    monkeypatch.setattr(sessions, "run_proposers", raising(REFUSALS[0]))
    ran = run("session", "publish", "d")
    assert ran.code == 0, ran.err
    session, label, manifest = published(server)
    assert ran.out.splitlines() == [
        f"Published d @{label} ({manifest}), session {session}",
        f"  what the curation proposers did is not known: `{AIBI} queue d` lists the proposals",
    ]


# --- After the commit -----------------------------------------------------------------------------


def raising(error: Exception) -> Callable[..., Any]:
    def step(*_: Any, **__: Any) -> Any:
        raise error

    return step


MARKER = "ses_" + "s" * 43
"""What a refusal's words hold in these tests, and no log may."""


def refusal(code: RefusalCode) -> Refusal:
    return StoreRefused(code, f"busy with {MARKER}").refusal


REFUSALS = [
    StoreRefused(RefusalCode.DATASET_BUSY, f"busy with {MARKER}"),
    EditRefused([refusal(RefusalCode.CONFLICT), refusal(RefusalCode.INVALID_VALUE)]),
    BuildRefused([refusal(RefusalCode.CONFLICT)]),
]
ERRORS = [*REFUSALS, OSError("disk"), ValueError("value"), KeyError("key"), RuntimeError("none")]
STEPS = {
    "the sweep": ("store", "sweep"),
    "the run": (sessions, "run_proposers"),
    "its descriptors": (proposals, "_run_proposers"),
    "the packs": (proposals, "packs_of"),
}


@pytest.mark.parametrize("error", ERRORS, ids=lambda error: type(error).__name__)
@pytest.mark.parametrize("step", STEPS)
def test_no_step_after_the_commit_is_answered_as_a_refusal_of_the_publish(
    make_server: MakeServer,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    step: str,
    error: Exception,
) -> None:
    server = surveyed(make_server)
    named = drafted(server)
    owner, name = STEPS[step]
    client = server.with_client(raise_server_exceptions=False)
    with monkeypatch.context() as patch, caplog.at_level(logging.WARNING):
        patch.setattr(server.store if owner == "store" else owner, name, raising(error))
        answer = client.post(f"{DATASET}/session/publish", json=named, headers=server.headers())
    now = state(server)
    assert ([label["label"] for label in now["labels"]], now["session"]) == ([1, 2], None)
    assert now["latest"] == 2
    if error in REFUSALS:
        assert answer.status_code == 200, answer.text
        found = answer.json()
        assert (found["session"], found["label"], found["manifest"]) == published(server)
        assert ("proposers" in found) == (step == "the sweep")
        [logged] = [r for r in caplog.records if r.name == sessions.__name__]
        written = logging.Formatter().format(logged)
        assert isinstance(error, StoreRefused | EditRefused | BuildRefused)
        refused = [error.refusal] if isinstance(error, StoreRefused) else error.refusals
        listed = ", ".join(sorted(str(each.code) for each in refused))
        assert written == f"a step after a session's publish was refused: {listed}"
        assert MARKER not in caplog.text, "the refusal's words are not logged"
    else:
        assert (answer.status_code, codes(answer)) == (500, ["INTERNAL_ERROR"])


# --- A dataset's state, read as of one moment -----------------------------------------------------

MOVES: dict[str, tuple[bool, Callable[[Server, Json], Any]]] = {
    "a publish": (True, lambda s, held: s.post(f"{DATASET}/session/publish", held)),
    "a discard": (True, lambda s, held: s.post(f"{DATASET}/session/discard", held)),
    "a withdrawal": (False, lambda s, _: s.post(f"{DATASET}/withdraw", {"release": 2})),
    "a session opened": (False, lambda s, _: s.post(f"{DATASET}/session/open")),
}


@pytest.mark.parametrize("point", range(4))
@pytest.mark.parametrize("move", MOVES)
def test_a_dataset_s_state_is_of_one_moment(
    server: Server, sites: Path, monkeypatch: pytest.MonkeyPatch, move: str, point: int
) -> None:
    """At each read that the state is made of, another operator moves the dataset, as far as the
    server lets them: the answer is the whole state before, or the whole state after."""
    server.import_("d", sites)
    server.curate("d", {**RELABEL, "value": "Before"})
    opened, moving = MOVES[move]
    held = drafted(server) if opened else {}
    before = state(server)
    store = server.store
    reads: list[str] = []
    others: list[threading.Thread] = []
    answered: list[Any] = []
    mine = threading.local()

    def at_each(owner: Any, name: str) -> None:
        asked = getattr(owner, name)

        def read(*given: Any) -> Any:
            if getattr(mine, "reading", False):
                reads.append(name)
                if len(reads) == point + 1:
                    other = threading.Thread(target=lambda: answered.append(moving(server, held)))
                    others.append(other)
                    other.start()
                    # It ends here where nothing keeps it out, and after the read where a lock does.
                    other.join(timeout=0.5)
            return asked(*given)

        monkeypatch.setattr(owner, name, read)

    at_each(store, "labels")
    at_each(store, "latest")
    at_each(store.db, "open_session_of")
    mine.reading = True
    found = json.loads(router._state(store, "d").model_dump_json())  # pyright: ignore[reportPrivateUsage]
    mine.reading = False
    if not others:
        assert len(reads) == point == 3, "a read that no other operator was let in before"
        assert found == before
        return
    others[0].join()
    assert answered[0].status_code == 200, answered[0].text
    after = state(server)
    assert before != after
    assert found in (before, after)
