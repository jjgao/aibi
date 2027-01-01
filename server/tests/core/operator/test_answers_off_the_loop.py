"""Every answer of the operator router is made in a worker thread, whatever its size, never on the
event loop (SPEC §11.2, D471), and so are the large refusals of its routes. The routes are the
router's own, each asked for something it answers, so a new one fails here until it is asked too.
That each handler of errors runs in a thread is held by ``tests/core/mcp/test_event_loop.py``
(D478).

A spy on the writing says on which thread it was done: of a model as JSON, of any response, the
framework's own of a model that a route returned too, and of what is blanked. It sees what is
written for the requests made here and nothing of a log. Nothing is timed."""

import asyncio
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.routing import APIRoute
from pydantic import BaseModel
from starlette.responses import Response
from tests.core.operator.harness import Server, surveys_registry
from tests.core.operator.test_accept_preview import codes, propose
from tests.core.store.desk import set_

from aibi.core.importers.errors import ImportRefused
from aibi.core.operator import router
from aibi.core.operator.router import operator_router
from aibi.core.schema import refusals
from aibi.core.schema.operator import AcceptPreview, EditsPreview
from aibi.core.schema.output import data
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.carry import CarryRefused
from aibi.core.store.derivations import IssuanceRecord
from aibi.core.store.store import StoreRefused

MakeServer = Callable[..., Server]
D = "/operator/datasets/d"
LABEL = set_("sites", "/label", "Places")
EXEMPT: dict[str, str] = {}
"""The operations whose answer may be written on the loop, each with the reason: none."""
ISSUANCE = "iss:" + "0" * 26


def on_the_loop() -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


@pytest.fixture
def written(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, bool]]:
    """What is written as JSON or made a response of, in order, and whether on the event loop."""
    found: list[tuple[str, bool]] = []
    dump, make = BaseModel.model_dump_json, Response.__init__

    def dumped(self: BaseModel, *given: Any, **named: Any) -> str:
        found.append((type(self).__name__, on_the_loop()))
        return dump(self, *given, **named)

    def made(self: Response, *given: Any, **named: Any) -> None:
        make(self, *given, **named)
        if self.body:  # FastAPI makes an empty one of its own for the headers
            found.append(("a response", on_the_loop()))

    monkeypatch.setattr(BaseModel, "model_dump_json", dumped)
    monkeypatch.setattr(Response, "__init__", made)
    return found


# --- The answers ----------------------------------------------------------------------------------


def asked(server: Server, sites: Path) -> dict[str, Any]:
    """The answer to one request of each operation, in an order in which each has one."""
    held: dict[str, Any] = {}
    get, post = server.get, server.post

    def session(action: str, **given: Any) -> Any:
        body = {"handle": held["handle"], "expected": held["draft"], **given}
        return post(f"{D}/session/{action}", body)

    def opened(answer: Any) -> Any:
        held.update(answer.json())
        return answer

    def drafted(answer: Any) -> Any:
        held["draft"] = answer.json()["draft"]
        return answer

    def at() -> dict[str, str]:
        return {"draft": held["draft"]}

    source: dict[str, Any] = {"source": {"path": str(sites)}}
    found = {"csrf": get("/operator/csrf"), "import_dataset": post(f"{D}/import", source)}
    numbers = [propose(server, name, value="P") for name in ("sites", "visits", "sites.name")]
    found |= {
        "datasets": get("/operator/datasets"),
        "dataset_state": get(D),
        "queue": get(f"{D}/queue"),
        "replaces": get(f"{D}/replaces"),
        "descriptor": get(f"{D}/descriptors/sites"),
        "upload": server.client.post(
            f"{D}/uploads",
            params={"extension": "csv"},
            content=b"a\n1\n",
            headers={**server.headers(), "Content-Type": "application/octet-stream"},
        ),
        "open_session": opened(post(f"{D}/session/open")),
        "change": drafted(session("change", edits=[LABEL])),
        "session_changes": get(f"{D}/session/changes", params=at()),
        "session_descriptors": get(f"{D}/session/descriptors", params=at()),
        "session_descriptor": get(f"{D}/session/descriptors/sites", params=at()),
        "accept_preview": get(f"{D}/session/proposals/{numbers[0]}", params=at()),
        "edits_preview": post(f"{D}/session/preview", {**at(), "edits": [LABEL]}),
        "reject": post(f"{D}/proposals/{numbers[1]}/reject"),
        "reject_all": post(f"{D}/proposals/reject", {"kind": "agent"}),
        "take_over": opened(post(f"{D}/session/take-over")),
        "discard": session("discard"),
    }
    server.open("d")
    opened(post(f"{D}/session/take-over"))
    drafted(session("change", edits=[LABEL]))
    # A release without a site, for a re-import to publish and an erasure to be of.
    (sites / "sites.csv").write_bytes(b"site_id,name\ns1,North\ns2,South\n")
    (sites / "visits.csv").write_bytes(b"visit_id,site_id,count\nv1,s1,3\nv2,s2,5\nv3,s1,1\n")
    found |= {
        "publish": session("publish"),
        "proposers": post(f"{D}/proposers"),
        "reimport": post(f"{D}/reimport", source),
        "issuance": post("/operator/log/issuance", {"id": ISSUANCE}),
        "prune": post("/operator/log/prune"),
        "erase_dataset": post(f"{D}/erase", {"table": "sites", "key": ["s3"]}),
        "withdraw_preview": get(
            f"{D}/withdrawal", params={"release": get(D).json()["labels"][2]["manifest"]}
        ),
        "withdraw": post(f"{D}/withdraw", {"release": 3}),
    }
    return found


def test_no_operator_answer_is_written_on_the_event_loop(
    make_server: MakeServer,
    sites: Path,
    written: list[tuple[str, bool]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = make_server(name="surveyed", registry=surveys_registry())
    own = server.imports / "sites"
    shutil.copytree(sites, own)
    drv, engine, at = "drv:" + "0" * 64, "aibi 0.0.1", "2026-01-01T00:00:00Z"
    logged = IssuanceRecord(ISSUANCE, drv, "count_cohort", {}, {}, None, ISSUANCE, engine, {}, at)
    monkeypatch.setattr(server.store.derivations, "issuance", lambda given: logged)
    on: dict[str, list[tuple[str, bool]]] = {}
    send = server.client.send

    def sent(request: Any, **given: Any) -> Any:
        written.clear()
        answer = send(request, **given)
        on[str(id(answer))] = list(written)
        return answer

    monkeypatch.setattr(server.client, "send", sent)
    answers = asked(server, own)
    routes = [r for r in operator_router(server.services).routes if isinstance(r, APIRoute)]
    operations = {str(route.operation_id): route.response_model for route in routes}
    assert len(operations) == len(operator_router(server.services).routes)
    assert answers.keys() == operations.keys(), "ask each operation for an answer in `asked`"
    assert EXEMPT.keys() <= operations.keys()
    for operation, answer in answers.items():
        assert answer.status_code == 200, (operation, answer.text)
        seen = on[str(id(answer))]
        assert operations[operation].__name__ in {name for name, _ in seen}, (operation, seen)
        assert "a response" in {name for name, _ in seen}, operation
        if operation not in EXEMPT:
            assert not [name for name, on_loop in seen if on_loop], (operation, seen)


# --- The refusals ---------------------------------------------------------------------------------

LITTLE = 1_000
"""The characters that may be blanked or written on the loop: a refusal of the server's words."""
FILLER = "% " * 1_000
GIVEN_REFUSALS = [
    Refusal(code=RefusalCode.INVALID_VALUE, path=f"/{FILLER}{n}", message=[data("Not so")])
    for n in range(200)
]
NONE = "sha256:" + "0" * 64


@pytest.fixture
def characters(monkeypatch: pytest.MonkeyPatch) -> dict[bool, int]:
    """The characters blanked, dumped and made a response of, by whether on the loop."""
    count = {True: 0, False: 0}
    dump, blank, make = BaseModel.model_dump_json, refusals.blank, Response.__init__

    def dumped(self: BaseModel, *given: Any, **named: Any) -> str:
        found = dump(self, *given, **named)
        count[on_the_loop()] += len(found)
        return found

    def blanked(value: str) -> str:
        count[on_the_loop()] += len(value)
        return blank(value)

    def made(self: Response, *given: Any, **named: Any) -> None:
        make(self, *given, **named)
        count[on_the_loop()] += len(self.body)

    monkeypatch.setattr(BaseModel, "model_dump_json", dumped)
    monkeypatch.setattr(refusals, "blank", blanked)
    monkeypatch.setattr(Response, "__init__", made)
    return count


def raising(error: Exception) -> Callable[..., Any]:
    def raises(*given: Any, **named: Any) -> Any:
        raise error

    return raises


def edited(server: Server, action: str, edits: list[dict[str, Any]]) -> Any:
    opened = server.open("d")
    if action == "change":
        return server.change("d", opened, *edits)
    given: dict[str, Any] = {"draft": opened["draft"], "edits": edits}
    return server.post(f"{D}/session/preview", given)


BY_THE_EDITS = [
    set_("sites.name", "/fields/missing_codes", {f"{FILLER}{n}": "BAD" for n in range(200)}),
]
"""An edit that the edits' checks refuse."""
BY_THE_BUILD = [
    {
        "op": "put",
        "descriptor": {
            "kind": "column",
            "id": f"sites.{'c' * 50}{n}",
            "label": "New",
            "fields": {"datatype": "string"},
        },
    }
    for n in range(250)
]
"""Columns that the source has not, which the build refuses."""


def refused_store(server: Server, patch: pytest.MonkeyPatch) -> Any:
    error = StoreRefused(RefusalCode.INVALID_VALUE, "No")
    error.refusal = Refusal(
        code=RefusalCode.INVALID_VALUE, path=None, message=[data(FILLER)] * 1_200
    )
    patch.setattr(router, "draft_changes", raising(error))
    return server.get(f"{D}/session/changes", params={"draft": NONE})


def importing(error: Exception) -> Callable[[Server, pytest.MonkeyPatch], Any]:
    def ask(server: Server, patch: pytest.MonkeyPatch) -> Any:
        patch.setattr(router, "import_dataset", raising(error))
        source: dict[str, Any] = {"source": {"path": str(server.imports / "sites")}}
        return server.post("/operator/datasets/other/import", source)

    return ask


REFUSED: dict[str, Callable[[Server, pytest.MonkeyPatch], Any]] = {
    "a preview, by the edits": lambda server, _: edited(server, "preview", BY_THE_EDITS),
    "a change, by the edits": lambda server, _: edited(server, "change", BY_THE_EDITS),
    "a preview, by the build": lambda server, _: edited(server, "preview", BY_THE_BUILD),
    "a change, by the build": lambda server, _: edited(server, "change", BY_THE_BUILD),
    "a body": lambda server, _: server.post(
        f"{D}/session/preview", {f"{FILLER}{n}": 1 for n in range(200)}
    ),
    "what the store refuses": refused_store,
    "what an import refuses": importing(ImportRefused(GIVEN_REFUSALS)),
    "what a carry refuses": importing(CarryRefused(GIVEN_REFUSALS)),
}


@pytest.mark.parametrize("name", REFUSED)
def test_no_refusal_is_written_on_the_event_loop(
    server: Server,
    sites: Path,
    characters: dict[bool, int],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    server.import_("d", sites)
    characters.update({True: 0, False: 0})
    answer = REFUSED[name](server, monkeypatch)
    assert answer.status_code == 422, answer.text[:500]
    least = 20_000 if "build" in name else 200_000  # an id has its bound
    assert len(answer.content) >= least, answer.text[:500]
    assert characters[False] >= len(answer.content)
    assert characters[True] <= LITTLE, characters


def test_an_error_that_nobody_expected_is_answered_in_the_server_s_own_words(
    server: Server, sites: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server.import_("d", sites)
    monkeypatch.setattr(router, "draft_changes", raising(RuntimeError(FILLER)))
    other = server.with_client(raise_server_exceptions=False)
    path = f"{D}/session/changes"
    answer = other.get(path, params={"draft": NONE}, headers=server.headers())
    assert (answer.status_code, codes(answer)) == (500, ["INTERNAL_ERROR"])
    assert "% %" not in answer.text


def test_nor_is_the_refusal_of_a_body(
    server: Server, sites: Path, written: list[tuple[str, bool]]
) -> None:
    server.import_("d", sites)
    bodies: list[dict[str, Any]] = [
        {"draft": "x"},
        {"draft": "sha256:" + "0" * 64, "edits": [set_("a", "/b", "ses_" + "a" * 43)]},
    ]
    for body in bodies:
        written.clear()
        answer = server.post(f"{D}/session/preview", body)
        assert answer.status_code == 422
        assert ("Refusals", False) in written
        assert ("Refusals", True) not in written


def test_a_preview_keeps_its_place_until_its_answer_is_written(
    server: Server, sites: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """So no two answers are written at once: while one is, another preview is refused."""
    server.import_("d", sites)
    number = propose(server, "sites", value="P")
    params = {"draft": server.open("d")["draft"]}
    accept = f"{D}/session/proposals/{number}"
    edits: dict[str, Any] = {**params, "edits": [LABEL]}
    asks: list[tuple[type[BaseModel], Callable[[], Any]]] = [
        (AcceptPreview, lambda: server.get(accept, params=params)),
        (EditsPreview, lambda: server.post(f"{D}/session/preview", edits)),
    ]
    dump = BaseModel.model_dump_json
    for model, ask in asks:
        meanwhile: list[Any] = []

        def dumped(self: BaseModel, *given: Any, **named: Any) -> str:
            # The router writes the answer last, after the store has measured it.
            said = dump(self, *given, **named)
            if type(self) is model:  # noqa: B023 - asked in this turn of the loop
                assert not on_the_loop()
                with monkeypatch.context() as patched:
                    patched.setattr(BaseModel, "model_dump_json", dump)
                    meanwhile.extend(other() for _, other in asks)  # noqa: B023
            return said

        with monkeypatch.context() as patched:
            patched.setattr(BaseModel, "model_dump_json", dumped)
            answer = ask()
        assert answer.status_code == 200, answer.text
        assert len(meanwhile) == 4, "measured once by the store and written once by the router"
        for refused in meanwhile:
            assert (refused.status_code, codes(refused)) == (503, ["LIMIT_EXCEEDED"])
        for _, again in asks:
            assert again().status_code == 200
