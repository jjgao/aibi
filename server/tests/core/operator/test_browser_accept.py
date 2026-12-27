"""Opening a session and accepting a proposal over HTTP (SPEC §11.2; D415, D466, D467): a browser's
opening names the ``release`` it was shown as the latest, and each accept of its change the
``content`` it was shown and the session's ``state`` it was shown at
(``GET …/session/proposals/{proposal}``), as request protection's record of the request says; one
without them opens and changes nothing. A client that is not a browser may leave each out. Also:
what the page says of a draft's readers, asked of a public tool."""

import re
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import Receive, Scope, Send
from tests.core.operator.harness import BASE_URL
from tests.core.operator.test_browser_discard import browser, codes, open_session

from aibi.core.api.app import create_app
from aibi.core.api.errors import install
from aibi.core.api.protection import Policy
from aibi.core.api.serve import tools_of
from aibi.core.operator.auth import OPERATOR_KEY
from aibi.core.operator.router import operator_router
from aibi.core.schema.curation import ProposalInput
from aibi.core.store.proposals import propose_descriptor

Server = Any
OPEN = "/operator/datasets/d/session/open"
CHANGE = "/operator/datasets/d/session/change"
OTHER = "sha256:" + "0" * 64
RELABEL = {"op": "set", "descriptor": "sites", "pointer": "/label", "value": "Field sites"}


def latest(server: Server) -> str:
    [label] = server.get("/operator/datasets/d").json()["labels"]
    manifest: str = label["manifest"]
    return manifest


def propose(server: Server, value: str = "Every visit") -> int:
    proposal = ProposalInput(descriptor="visits", pointer="/definition", value=value)
    return propose_descriptor(server.store, "d", proposal, "agent:helper")


def preview(server: Server, number: int, draft: str) -> dict[str, Any]:
    at = f"/operator/datasets/d/session/proposals/{number}"
    shown: dict[str, Any] = server.get(at, params={"draft": draft}).json()
    return shown


def test_a_browsers_opening_names_the_release_it_was_shown(server: Server, sites: Path) -> None:
    server.import_("d", sites)
    own = browser(server)
    metadata = {"Sec-Fetch-Site": "same-origin", "Aibi-CSRF": own["Aibi-CSRF"]}
    for headers in (own, metadata):
        for body in ({}, {"release": None}):
            refused = server.post(OPEN, body, headers=headers)
            assert (refused.status_code, codes(refused)) == (422, ["INVALID_VALUE"]), refused.text
    stale = server.post(OPEN, {"release": OTHER}, headers=own)
    assert (stale.status_code, codes(stale)) == (409, ["CONFLICT"])
    assert open_session(server) is None
    opened = server.post(OPEN, {"release": latest(server)}, headers=own)
    assert opened.status_code == 200, opened.text
    # What the page holds an answer to: the draft of a new session is the release it was opened on.
    assert opened.json()["base"] == opened.json()["draft"] == latest(server)


def test_a_browsers_accept_names_what_it_was_shown(server: Server, sites: Path) -> None:
    """Every accept of a change that names no content is refused, each at its own place, and so is
    a change with an accept that names no state; nothing of the change is made, and an edit that is
    no accept needs neither."""
    server.import_("d", sites)
    first, second = propose(server), propose(server, "One visit")
    own = browser(server)
    held = server.open("d")
    shown = [preview(server, number, held["draft"]) for number in (first, second)]
    contents = [found["content"] for found in shown]
    stateless = {"handle": held["handle"], "expected": held["draft"]}
    body = {**stateless, "state": shown[0]["state"]}
    bare = [{"op": "accept", "proposal": number} for number in (first, second)]
    named = [{**edit, "content": content} for edit, content in zip(bare, contents, strict=True)]
    before = open_session(server)
    for edits, places in (
        ([bare[0]], [0]),
        ([{**bare[0], "content": None}], [0]),
        ([RELABEL, bare[0]], [1]),
        ([named[0], bare[1]], [1]),
        (bare, [0, 1]),
    ):
        refused = server.post(CHANGE, {**body, "edits": edits}, headers=own)
        assert refused.status_code == 422, refused.text
        assert [(found["code"], found["path"]) for found in refused.json()["refusals"]] == [
            ("INVALID_VALUE", f"/edits/{at}/content") for at in places
        ]
        assert held["handle"] not in refused.text
    for given, edits, places in (
        (stateless, [named[0]], ["/state"]),
        ({**body, "state": None}, [RELABEL, named[0]], ["/state"]),
        (stateless, bare, ["/edits/0/content", "/edits/1/content", "/state"]),
    ):
        refused = server.post(CHANGE, {**given, "edits": edits}, headers=own)
        assert refused.status_code == 422, refused.text
        assert [found["path"] for found in refused.json()["refusals"]] == places
    for stale in (
        {**body, "edits": [{**bare[0], "content": OTHER}]},
        {**body, "state": OTHER, "edits": [named[0]]},
    ):
        moved = server.post(CHANGE, stale, headers=own)
        assert (moved.status_code, codes(moved)) == (409, ["CONFLICT"])
    assert open_session(server) == before, "a refused accept moved the draft"
    accepted = server.post(CHANGE, {**body, "edits": [named[0]]}, headers=own)
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["accepted"] == [first]
    relabelled = {**stateless, "expected": accepted.json()["draft"], "edits": [RELABEL]}
    assert server.post(CHANGE, relabelled, headers=own).status_code == 200


def test_a_client_that_is_not_a_browser_may_leave_each_out(server: Server, sites: Path) -> None:
    server.import_("d", sites)
    number = propose(server)
    held = server.post(OPEN)
    assert held.status_code == 200, held.text
    changed = server.change("d", held.json(), {"op": "accept", "proposal": number})
    assert changed.status_code == 200, changed.text


@pytest.mark.parametrize("operation", ["open", "accept"])
def test_without_the_protection_record_it_is_taken_for_a_browsers(
    server: Server, sites: Path, operation: str
) -> None:
    """The router fails closed, as for a take-over and a discard (D415, D465)."""
    server.import_("d", sites)
    number = propose(server)
    app = FastAPI()
    install(app)
    app.include_router(operator_router(server.services))

    async def attributed(scope: Scope, receive: Receive, send: Send) -> None:
        await app({**scope, OPERATOR_KEY: "operator:Ada"}, receive, send)

    body: dict[str, Any] = {}
    if operation == "accept":
        held = server.open("d")
        edit = {"op": "accept", "proposal": number}
        body = {"handle": held["handle"], "expected": held["draft"], "edits": [edit]}
    before = open_session(server)
    with TestClient(attributed, base_url=BASE_URL) as client:
        refused = client.post(OPEN if operation == "open" else CHANGE, json=body)
    missing = ["INVALID_VALUE"] * (1 if operation == "open" else 2)
    assert (refused.status_code, codes(refused)) == (422, missing), refused.text
    assert open_session(server) == before


def test_who_reads_a_draft_an_accept_wrote(server: Server, sites: Path) -> None:
    """The page says that readers see the draft only if they ask for it, as ``@draft`` or by its
    hash, until the session ends: a public tool, which takes no token, gives the accepted text for
    both, nothing of it for the release, and nothing once the session has ended."""
    server.import_("d", sites)
    number = propose(server, "Every visit of a site")
    own = browser(server)
    held = server.post(OPEN, {"release": latest(server)}, headers=own).json()
    shown = preview(server, number, held["draft"])
    edits = [{"op": "accept", "proposal": number, "content": shown["content"]}]
    given = {"handle": held["handle"], "expected": held["draft"], "state": shown["state"]}
    given["edits"] = edits
    draft = server.post(CHANGE, given, headers=own).json()["draft"]
    policy = Policy.of(server.config, csrf_key=b"k" * 32)
    tools = create_app(policy, server.services, tools=tools_of(server.config, server.store, None))

    def read(release: Any) -> tuple[int, bool]:
        asked = {"dataset": "d"} if release is None else {"dataset": "d", "release": release}
        found = public.post("/api/tools/describe_dataset", json=asked)
        return found.status_code, re.search("Every visit of a site", found.text) is not None

    with TestClient(tools, base_url=BASE_URL) as public:
        assert read(None) == (200, False)
        assert read("draft") == (200, True)
        assert read(draft) == (200, True)
        state = server.get("/operator/datasets/d/session/changes", params={"draft": draft}).json()[
            "state"
        ]
        ended = {"handle": held["handle"], "expected": draft, "state": state}
        gone = server.post("/operator/datasets/d/session/discard", ended, headers=own)
        assert gone.status_code == 200, gone.text
        assert read(None) == (200, False)
        for release in ("draft", draft):
            status, shown = read(release)
            assert (status >= 400, shown) == (True, False), release
