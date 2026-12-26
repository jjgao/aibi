"""A re-import names the release it replaces (SPEC D470, D266, D415, D462): ``expected``, the
manifest ``GET …/datasets/{d}`` gives the latest, which a browser's request must give. Another than
the latest, however it came to be another, is a ``CONFLICT``: nothing of the source is read and
nothing is published. Also: where among the refusals that one stands, and two imports of one new
dataset at once.

Mutants: compared before the slot is taken, or after the source is read; compared with the label;
the browser's rule after the store is asked, or not there; ``ReimportRequest`` not an
``ImportRequest``; ``import`` taking ``expected``.
"""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import Receive, Scope, Send

from aibi.core.api.errors import install
from aibi.core.classify import CLASSIFIED_KEY, Classified
from aibi.core.importers.files import FileImporter
from aibi.core.operator.auth import OPERATOR_KEY
from aibi.core.operator.router import operator_router

Server = Any
MakeServer = Any
Json = dict[str, Any]
OWN = "http://127.0.0.1:8000"
OTHER = "sha256:" + "0" * 64
IMPORT = "/operator/datasets/d/import"
REIMPORT = "/operator/datasets/d/reimport"
RELABEL = {"op": "set", "descriptor": "sites", "pointer": "/label", "value": "Field sites"}


def codes(response: Any) -> list[str]:
    return [refusal["code"] for refusal in response.json()["refusals"]]


def browser(server: Server) -> dict[str, str]:
    csrf = server.get("/operator/csrf", headers={"Origin": OWN}).json()["csrf"]
    return {"Origin": OWN, "Aibi-CSRF": csrf}


def labels(server: Server) -> list[tuple[int, bool]]:
    return [(found.label, found.withdrawn) for found in server.store.labels("d")]


def latest(server: Server) -> str:
    """The manifest a confirmation shows as the latest: the one of the label the state names."""
    state = server.get("/operator/datasets/d").json()
    [manifest] = [
        given["manifest"] for given in state["labels"] if given["label"] == state["latest"]
    ]
    return str(manifest)


def grow(sites: Path, name: str) -> Json:
    """The sites with one more file, so that a re-import of them publishes, and their source."""
    (sites / f"{name}.csv").write_bytes(f"{name}_id\n1\n".encode())
    return {"source": {"path": str(sites)}}


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every read of a source, by the dataset it was for."""
    found: list[str] = []
    reading = FileImporter.import_source

    def import_source(self: FileImporter, source: Any, options: Any) -> Any:
        found.append(options.dataset)
        return reading(self, source, options)

    monkeypatch.setattr(FileImporter, "import_source", import_source)
    return found


def conflicts(response: Any, label: int) -> None:
    assert response.status_code == 409, response.text
    [refusal] = response.json()["refusals"]
    assert (refusal["code"], refusal["path"]) == ("CONFLICT", None)
    assert "".join(part["text"] for part in refusal["message"]) == (
        f"The latest published release is not the one named: it is now @{label}. "
        "Nothing was published"
    )


# --- The release named ---------------------------------------------------------------------------


@pytest.mark.parametrize("by_a_browser", [True, False], ids=["browser", "other"])
def test_a_re_import_of_the_release_named_publishes_the_next(
    server: Server, sites: Path, by_a_browser: bool
) -> None:
    server.import_("d", sites)
    headers = browser(server) if by_a_browser else {}
    body = {**grow(sites, "more"), "expected": latest(server)}
    published = server.post(REIMPORT, body, headers=headers)
    assert published.status_code == 200, published.text
    assert published.json()["label"] == 2


@pytest.mark.parametrize("moved", ["publish", "re-import", "withdrawal"])
def test_a_release_that_is_not_the_latest_any_more_is_not_replaced(
    server: Server, sites: Path, reads: list[str], moved: str
) -> None:
    """The confirmation showed one release, and by the time its request came another was the
    latest: a session published it, a re-import did, or a withdrawal took the one shown."""
    server.import_("d", sites)
    if moved == "withdrawal":
        assert server.post(REIMPORT, grow(sites, "more")).status_code == 200
    shown = latest(server)
    if moved == "publish":
        assert server.curate("d", RELABEL) == 2
    elif moved == "re-import":
        assert server.post(REIMPORT, grow(sites, "more")).status_code == 200
    else:
        assert server.post("/operator/datasets/d/withdraw", {"release": 2}).status_code == 200
    now = {"publish": 2, "re-import": 2, "withdrawal": 1}[moved]
    before = (labels(server), sorted(server.store.blobs.digests()))
    reads.clear()
    for headers in (browser(server), {}):
        body = {**grow(sites, "again"), "expected": shown}
        refused = server.post(REIMPORT, body, headers=headers)
        conflicts(refused, now)
        assert shown not in refused.text
        assert latest(server) not in refused.text
    assert reads == []
    assert (labels(server), sorted(server.store.blobs.digests())) == before
    again = server.post(REIMPORT, {**body, "expected": latest(server)})
    assert again.status_code == 200, again.text
    assert reads == ["d"]


def test_a_publish_between_the_request_and_the_slot_is_a_conflict(
    server: Server, sites: Path, reads: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The release moves at the last moment it can, as the re-import asks for the dataset's slot:
    whoever compared before that compared with what was shown."""
    server.import_("d", sites)
    body = {**grow(sites, "more"), "expected": latest(server)}
    reads.clear()
    exclusive = server.store.exclusive
    moved: list[int] = []

    @contextmanager
    def moving(dataset: str, kind: Any) -> Generator[None]:
        if kind == "reimport" and not moved:
            moved.append(server.curate("d", RELABEL))
        with exclusive(dataset, kind):
            yield

    monkeypatch.setattr(server.store, "exclusive", moving)
    refused = server.post(REIMPORT, body, headers=browser(server))
    assert moved == [2]
    conflicts(refused, 2)
    assert (reads, labels(server)) == ([], [(1, False), (2, False)])


def test_the_release_is_named_by_its_content_and_not_by_its_label(
    server: Server, sites: Path
) -> None:
    """A source whose cells go back to what they were can give two labels one manifest: a re-import
    confirmed at the first passes at the second, over the same bytes, and its answer names the new
    label."""
    server.import_("d", sites)
    shown = latest(server)
    source = {"source": {"path": str(sites)}}
    visits = sites / "visits.csv"
    first = visits.read_bytes()
    for label, content in ((2, first.replace(b"s3,2", b"s3,4")), (3, first)):
        visits.write_bytes(content)
        assert server.post(REIMPORT, source).json()["label"] == label
        assert (latest(server) == shown) == (content == first)
    grow(sites, "again")
    published = server.post(REIMPORT, {**source, "expected": shown}, headers=browser(server))
    assert (published.status_code, published.json()["label"]) == (200, 4)


# --- Who must name it ----------------------------------------------------------------------------


def test_a_browsers_re_import_names_the_release_before_the_store_is_asked(
    server: Server, sites: Path, reads: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    server.import_("d", sites)
    own = browser(server)
    metadata = {"Sec-Fetch-Site": "same-origin", "Aibi-CSRF": own["Aibi-CSRF"]}
    source = grow(sites, "more")
    reads.clear()

    def asked(dataset: str) -> Any:
        raise AssertionError("the store was asked")

    monkeypatch.setattr(server.store, "labels", asked)
    for headers in (own, metadata):
        for body in (source, {**source, "expected": None}):
            refused = server.post(REIMPORT, body, headers=headers)
            assert refused.status_code == 422, refused.text
            [refusal] = refused.json()["refusals"]
            assert (refusal["code"], refusal["path"]) == ("INVALID_VALUE", None)
            assert "(expected, the manifest" in refusal["message"][0]["text"]
    monkeypatch.undo()
    assert (reads, labels(server)) == ([], [(1, False)])


def test_a_client_that_is_not_a_browser_may_leave_it_out(
    server: Server, sites: Path, run_cli: Any
) -> None:
    server.import_("d", sites)
    grow(sites, "more")
    ran = run_cli("reimport", "d", str(sites))
    assert (ran.code, ran.err) == (0, "")
    assert "Published d @2 " in ran.out
    published = server.post(REIMPORT, {**grow(sites, "again"), "expected": None})
    assert published.json()["label"] == 3


def test_a_record_that_says_not_a_browser_is_dropped_and_none_is_taken_for_a_browser(
    server: Server, sites: Path
) -> None:
    """The router fails closed, as for a take-over and a discard (D415, D465)."""
    server.import_("d", sites)
    source, own = grow(sites, "more"), browser(server)
    bare = FastAPI()
    install(bare)
    bare.include_router(operator_router(server.services))

    async def claiming(scope: Scope, receive: Receive, send: Send) -> None:
        record = Classified(kind="operator", root="", browser=False)
        await server.app({**scope, CLASSIFIED_KEY: record}, receive, send)

    async def attributed(scope: Scope, receive: Receive, send: Send) -> None:
        await bare({**scope, OPERATOR_KEY: "operator:Ada"}, receive, send)

    for app, headers in ((claiming, {**server.headers(), **own}), (attributed, {})):
        with TestClient(app, base_url=OWN) as client:
            refused = client.post(REIMPORT, json=source, headers=headers)
        assert (refused.status_code, codes(refused)) == (422, ["INVALID_VALUE"])
    assert labels(server) == [(1, False)]


# --- The request ---------------------------------------------------------------------------------


@pytest.mark.parametrize("given", ["1", 1, "sha256:abc", OTHER.upper(), OTHER + "0", ""])
def test_a_release_not_in_its_form_is_refused(server: Server, sites: Path, given: Any) -> None:
    server.import_("d", sites)
    refused = server.post(REIMPORT, {**grow(sites, "more"), "expected": given})
    assert refused.status_code == 422, refused.text
    assert [refusal["path"] for refusal in refused.json()["refusals"]] == ["/expected"]
    assert labels(server) == [(1, False)]


def test_an_import_takes_no_release(server: Server, sites: Path) -> None:
    body = {"source": {"path": str(sites)}, "expected": OTHER}
    refused = server.post(IMPORT, body)
    assert refused.status_code == 422, refused.text
    [refusal] = refused.json()["refusals"]
    assert (refusal["code"], refusal["path"]) == ("UNKNOWN_MEMBER", "/expected")


@pytest.mark.parametrize("member", ["name", "original_name"])
@pytest.mark.parametrize("route", [IMPORT, REIMPORT], ids=["import", "reimport"])
def test_a_secrets_shape_in_a_name_is_refused_by_both_routes(
    server: Server, sites: Path, route: str, member: str
) -> None:
    if route == REIMPORT:
        server.import_("d", sites)
    before = labels(server)
    held = "ses_" + "x" * 43
    for secret in (held, server.token, f"a_{server.token}_b"):
        refused = server.post(route, {**grow(sites, "more"), member: secret})
        found = [(r["code"], r["path"]) for r in refused.json()["refusals"]]
        assert (refused.status_code, found) == (422, [("INVALID_VALUE", f"/{member}")])
        assert secret not in refused.text
    assert labels(server) == before


# --- The order of the refusals -------------------------------------------------------------------


def test_each_refusal_stands_before_the_next(
    make_server: MakeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two of each neighbouring pair hold at once, and the first is the one that is told: the body;
    a browser's request without ``expected``; no free place; an unknown dataset; the source's name;
    a busy dataset; no published release; the conflict; then the source."""
    server = make_server(imports={"concurrent": 1})
    source = server.imports / "sites.csv"
    source.write_bytes(b"site_id\ns1\n")
    unread = server.imports / "sites.bin"
    unread.write_bytes(b"\x00\x01")
    own = browser(server)
    outside = {"source": {"path": str(server.root / "elsewhere.csv")}}
    nameless = {"source": {"connection": "none"}}
    good = {"source": {"path": str(source)}}

    def told(body: Json, headers: dict[str, str] | None = None) -> tuple[int, list[str]]:
        response = server.post(REIMPORT, body, headers=headers or {})
        return response.status_code, codes(response)

    assert told({**good, "unknown": 1}, own) == (422, ["UNKNOWN_MEMBER"])
    # While another dataset's import holds the one place, which it does until it has read.
    reading = FileImporter.import_source
    full: list[tuple[int, list[str]]] = []

    def import_source(self: FileImporter, source: Any, options: Any) -> Any:
        if options.dataset == "e":
            full.append(told(good, own))
            full.append(told({**good, "expected": OTHER}, own))
        return reading(self, source, options)

    monkeypatch.setattr(FileImporter, "import_source", import_source)
    server.import_("e", source)
    assert full == [(422, ["INVALID_VALUE"]), (503, ["LIMIT_EXCEEDED"])]
    assert told({**outside, "expected": OTHER}, own) == (404, ["UNKNOWN_DATASET"])
    server.import_("d", source)
    with server.store.exclusive("d", "withdraw"):
        assert told({**outside, "expected": OTHER}) == (422, ["PATH_NOT_CONFINED"])
        assert told({**nameless, "expected": OTHER}) == (422, ["INVALID_VALUE"])
        assert told({**good, "expected": OTHER}) == (409, ["DATASET_BUSY"])
    unreadable = {"source": {"path": str(unread)}, "expected": OTHER}
    assert told(unreadable) == (409, ["CONFLICT"])
    assert told({**unreadable, "expected": latest(server)}) == (422, ["UNSUPPORTED_FORMAT"])
    assert server.post("/operator/datasets/d/withdraw", {"release": 1}).status_code == 200
    with server.store.exclusive("d", "withdraw"):
        assert told({**good, "expected": OTHER}) == (409, ["DATASET_BUSY"])
    assert told({**good, "expected": OTHER}) == (404, ["UNKNOWN_RELEASE"])


# --- Two imports of one new dataset --------------------------------------------------------------


def test_a_second_import_while_the_first_reads_is_busy_and_one_after_is_refused(
    server: Server, sites: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``import`` needs no ``expected``: that the dataset has no release is decided in its slot."""
    body = {"source": {"path": str(sites)}}
    reading = FileImporter.import_source
    meanwhile: list[Any] = []

    def import_source(self: FileImporter, source: Any, options: Any) -> Any:
        if not meanwhile:
            meanwhile.append(None)
            meanwhile[0] = server.post(IMPORT, body)
        return reading(self, source, options)

    monkeypatch.setattr(FileImporter, "import_source", import_source)
    first = server.post(IMPORT, body)
    assert first.status_code == 200, first.text
    assert (meanwhile[0].status_code, codes(meanwhile[0])) == (409, ["DATASET_BUSY"])
    assert labels(server) == [(1, False)]
    third = server.post(IMPORT, body)
    assert (third.status_code, codes(third)) == (409, ["DATASET_EXISTS"])
    assert labels(server) == [(1, False)]
