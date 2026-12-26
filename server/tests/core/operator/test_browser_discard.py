"""Discarding a session over HTTP (SPEC §11.2; D415, D463, D465): a browser's discard names the
``state`` the draft's changes were listed at (``GET …/session/changes``), as request protection's
record of the request says, and one without it ends nothing; a client that is not a browser may
leave it out. Also: what the server refuses while a session is open, asked of the server."""

from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import Receive, Scope, Send

from aibi.core.api.errors import install
from aibi.core.classify import CLASSIFIED_KEY, Classified
from aibi.core.operator.auth import OPERATOR_KEY
from aibi.core.operator.router import operator_router
from aibi.core.schema.curation import ProposalInput
from aibi.core.store.proposals import propose_descriptor

Server = Any
OWN = "http://127.0.0.1:8000"
RELABEL = {"op": "set", "descriptor": "sites", "pointer": "/label", "value": "Field sites"}
DISCARD = "/operator/datasets/d/session/discard"
OTHER = "sha256:" + "0" * 64


def codes(response: Any) -> list[str]:
    return [refusal["code"] for refusal in response.json()["refusals"]]


def browser(server: Server) -> dict[str, str]:
    csrf = server.get("/operator/csrf", headers={"Origin": OWN}).json()["csrf"]
    return {"Origin": OWN, "Aibi-CSRF": csrf}


def open_session(server: Server) -> dict[str, Any] | None:
    session: dict[str, Any] | None = server.get("/operator/datasets/d").json()["session"]
    return session


@pytest.fixture
def changed(server: Server, sites: Path) -> dict[str, str]:
    """The sites with an open session of one change: what a discard of it names, and its state."""
    server.import_("d", sites)
    held = server.open("d")
    draft = server.change("d", held, RELABEL).json()["draft"]
    listed = server.get("/operator/datasets/d/session/changes", params={"draft": draft})
    return {"handle": held["handle"], "expected": draft, "state": listed.json()["state"]}


def without_state(discard: dict[str, str]) -> dict[str, str]:
    return {name: value for name, value in discard.items() if name != "state"}


def test_a_browsers_discard_names_the_state_its_changes_were_listed_at(
    server: Server, changed: dict[str, str]
) -> None:
    before = open_session(server)
    own = browser(server)
    metadata = {"Sec-Fetch-Site": "same-origin", "Aibi-CSRF": own["Aibi-CSRF"]}
    for headers in (own, metadata):
        for body in (without_state(changed), {**changed, "state": None}):
            refused = server.post(DISCARD, body, headers=headers)
            assert refused.status_code == 422, refused.text
            assert codes(refused) == ["INVALID_VALUE"]
            assert changed["handle"] not in refused.text
    stale = server.post(DISCARD, {**changed, "state": OTHER}, headers=own)
    assert (stale.status_code, codes(stale)) == (409, ["CONFLICT"])
    assert before is not None
    assert open_session(server) == before, "a refused discard ended or moved the session"
    ended = server.post(DISCARD, changed, headers=own)
    assert ended.status_code == 200, ended.text
    assert ended.json() == {"dataset": "d", "outcome": "discarded"}
    assert open_session(server) is None


@pytest.mark.parametrize("named", [True, False], ids=["state", "no-state"])
def test_a_client_that_is_not_a_browser_may_discard_without_it(
    server: Server, changed: dict[str, str], named: bool
) -> None:
    ended = server.post(DISCARD, changed if named else without_state(changed))
    assert ended.status_code == 200, ended.text
    assert open_session(server) is None


def test_a_record_that_says_not_a_browser_is_dropped_before_a_discard(
    server: Server, changed: dict[str, str]
) -> None:
    headers = browser(server)

    async def claiming(scope: Scope, receive: Receive, send: Send) -> None:
        record = Classified(kind="operator", root="", browser=False)
        await server.app({**scope, CLASSIFIED_KEY: record}, receive, send)

    with TestClient(claiming, base_url=OWN) as client:
        refused = client.post(
            DISCARD, json=without_state(changed), headers={**server.headers(), **headers}
        )
        assert refused.status_code == 422, refused.text
    assert open_session(server) is not None


def test_a_discard_without_the_protection_record_is_taken_for_a_browsers(
    server: Server, changed: dict[str, str]
) -> None:
    """The router fails closed, as for a take-over (D415): no record, no claim that the caller is
    not a browser."""
    app = FastAPI()
    install(app)
    app.include_router(operator_router(server.services))

    async def attributed(scope: Scope, receive: Receive, send: Send) -> None:
        await app({**scope, OPERATOR_KEY: "operator:Ada"}, receive, send)

    with TestClient(attributed, base_url=OWN) as client:
        refused = client.post(DISCARD, json=without_state(changed))
        assert refused.status_code == 422, refused.text
        assert codes(refused) == ["INVALID_VALUE"]
    assert open_session(server) is not None


def test_what_waits_while_a_session_is_open(
    server: Server, sites: Path, changed: dict[str, str]
) -> None:
    """What a screen says of an open session: an import, a re-import and a withdrawal of the
    dataset are refused until it ends, and an erasure too, with a code of its own."""
    source = {"source": {"path": str(sites)}}
    label = server.get("/operator/datasets/d").json()["labels"][0]["label"]
    for route, body, code in (
        ("import", source, "DATASET_BUSY"),
        ("reimport", source, "DATASET_BUSY"),
        ("withdraw", {"release": label}, "DATASET_BUSY"),
        ("erase", {"table": "sites", "key": ["s1"]}, "ERASURE_BLOCKED"),
    ):
        refused = server.post(f"/operator/datasets/d/{route}", body)
        assert (refused.status_code, codes(refused)) == (409, [code]), (route, refused.text)
    assert open_session(server) is not None


def test_what_a_browsers_discard_leaves(server: Server, sites: Path) -> None:
    """What the page says a discard does: the draft is never published and its contents are
    deleted, the audit trail keeps that it was changed, and where, and a proposal accepted in it
    stays open."""
    server.import_("d", sites)
    proposal = ProposalInput(descriptor="visits", pointer="/label", value="Every visit")
    number = propose_descriptor(server.store, "d", proposal, "agent:helper")
    held = server.open("d")
    changed = server.change("d", held, RELABEL, {"op": "accept", "proposal": number})
    draft = changed.json()["draft"]
    store = server.store
    own = store.manifest(draft).blobs() - store.manifest(held["base"]).blobs()
    assert own
    assert all(store.blobs.exists(blob) for blob in own)
    [before] = server.get("/operator/datasets/d/queue").json()["proposals"]
    assert before["accepted_in_draft"] is True
    listed = server.get("/operator/datasets/d/session/changes", params={"draft": draft}).json()
    discard = {"handle": held["handle"], "expected": draft, "state": listed["state"]}
    assert server.post(DISCARD, discard, headers=browser(server)).status_code == 200
    assert not any(store.blobs.exists(blob) for blob in own)
    [after] = server.get("/operator/datasets/d/queue").json()["proposals"]
    assert (after["id"], after["accepted_in_draft"]) == (number, False)
    state = server.get("/operator/datasets/d").json()
    assert (state["session"], len(state["labels"])) == (None, 1)
    trail = store.db.connection.execute("SELECT action, detail FROM audit ORDER BY id").fetchall()
    [edited] = [detail for action, detail in trail if action == "change"]
    assert "sites" in edited
    assert "/label" in edited
    assert trail[-1][0] == "discard"
