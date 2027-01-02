"""A release withdrawn over HTTP and by ``aibi withdraw`` (SPEC §11.2, §12.3; D490): what the
preview shows is what the withdrawal then does, a browser's names the ``state`` it was shown, and
what follows the commit is never answered as a refusal of what is done. The store's own tests hold
the preview to the labels, the state to every move and the tables to the files
(``tests/core/store/test_withdraw_preview.py``); ``tests/core/catalog/test_withdraw_words.py`` holds
the sentences.

Mutants: a browser's withdrawal without the state; the manifest as the request named it; the place
left out; a refusal of the sweep, or of a hook, raised, for either caller; each member left out of
the command line's text; a sentence said where it is not so; an answer of another release printed.
"""

import json
import logging
import shlex
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.types import Receive, Scope, Send
from tests.core.operator.harness import AIBI, Cli
from tests.core.operator.test_accept_preview import busy
from tests.core.operator.test_browser_discard import OWN, browser, codes

from aibi.core.api.errors import install
from aibi.core.classify import CLASSIFIED_KEY, Classified
from aibi.core.operator import cli, router
from aibi.core.operator.auth import OPERATOR_KEY
from aibi.core.operator.client import Answer, OperatorClient
from aibi.core.operator.router import operator_router
from aibi.core.schema.operator import (
    CellCountChange,
    DisclosureChange,
    IdentifiersChange,
    MembershipsChange,
    ReadOutChange,
    RowIdsChange,
    ServedRelease,
    TablesChange,
    WithdrawPreview,
    WithheldChange,
)
from aibi.core.schema.refusals import RefusalCode
from aibi.core.store import store as store_module
from aibi.core.store.store import StoreRefused

Server = Any
Json = dict[str, Any]
D = "/operator/datasets/d"
WITHDRAW, PREVIEW = f"{D}/withdraw", f"{D}/withdrawal"
RELABEL = {"op": "set", "descriptor": "sites", "pointer": "/label", "value": "Field sites"}
OTHER = "sha256:" + "0" * 64
WORDS: dict[str, str] = json.loads(
    (Path(__file__).parents[4] / "web/tests/fixtures/disclosure-words.json").read_text("utf-8")
)


def labels(server: Server) -> list[Json]:
    found: list[Json] = server.get(D).json()["labels"]
    return found


def preview(server: Server, manifest: str) -> Any:
    return server.get(PREVIEW, params={"release": manifest})


@pytest.fixture
def two(server: Server, sites: Path) -> list[str]:
    """The sites, and a release after it with another label; the manifests."""
    server.import_("d", sites)
    server.curate("d", RELABEL)
    return [label["manifest"] for label in labels(server)]


# --- The state that a browser was shown -----------------------------------------------------------


def test_a_browsers_withdrawal_names_the_state_it_was_shown(server: Server, two: list[str]) -> None:
    before = labels(server)
    own = browser(server)
    metadata = {"Sec-Fetch-Site": "same-origin", "Aibi-CSRF": own["Aibi-CSRF"]}
    given = {"release": two[1]}
    for headers in (own, metadata):
        for body in (given, {**given, "state": None}, {"release": OTHER}):
            refused = server.post(WITHDRAW, body, headers=headers)
            assert (refused.status_code, codes(refused)) == (422, ["INVALID_VALUE"])
        # Before the store is asked whether there is such a dataset.
        nowhere = server.post("/operator/datasets/e/withdraw", given, headers=headers)
        assert codes(nowhere) == ["INVALID_VALUE"]
    for release in (two[1], OTHER):
        stale = server.post(WITHDRAW, {"release": release, "state": OTHER}, headers=own)
        assert (stale.status_code, codes(stale)) == (409, ["CONFLICT"])
    assert labels(server) == before
    state = preview(server, two[1]).json()["state"]
    done = server.post(WITHDRAW, {**given, "state": state}, headers=own)
    assert done.status_code == 200, done.text
    assert done.json() == {"dataset": "d", "manifest": two[1], "labels": [2]}
    assert [label["status"] for label in labels(server)] == ["published", "withdrawn"]
    # The second of two with one state: the releases are others, though the first did it.
    again = server.post(WITHDRAW, {**given, "state": state}, headers=own)
    assert (again.status_code, codes(again)) == (409, ["CONFLICT"])


@pytest.mark.parametrize("named", [True, False], ids=["state", "no-state"])
def test_a_client_that_is_not_a_browser_may_leave_it_out(
    server: Server, two: list[str], named: bool
) -> None:
    given = {"release": 2, **({"state": preview(server, two[1]).json()["state"]} if named else {})}
    done = server.post(WITHDRAW, given)
    assert done.json() == {"dataset": "d", "manifest": two[1], "labels": [2]}


def test_a_record_that_says_not_a_browser_is_dropped_before_a_withdrawal(
    server: Server, two: list[str]
) -> None:
    headers = {**server.headers(), **browser(server)}

    async def claiming(scope: Scope, receive: Receive, send: Send) -> None:
        record = Classified(kind="operator", root="", browser=False)
        await server.app({**scope, CLASSIFIED_KEY: record}, receive, send)

    with TestClient(claiming, base_url=OWN) as client:
        refused = client.post(WITHDRAW, json={"release": two[1]}, headers=headers)
        assert refused.status_code == 422, refused.text
    assert labels(server)[1]["status"] == "published"


def test_a_withdrawal_without_the_protection_record_is_taken_for_a_browsers(
    server: Server, two: list[str]
) -> None:
    app = FastAPI()
    install(app)
    app.include_router(operator_router(server.services))

    async def attributed(scope: Scope, receive: Receive, send: Send) -> None:
        await app({**scope, OPERATOR_KEY: "operator:Ada"}, receive, send)

    with TestClient(attributed, base_url=OWN) as client:
        refused = client.post(WITHDRAW, json={"release": two[1]})
        assert (refused.status_code, codes(refused)) == (422, ["INVALID_VALUE"])
    assert labels(server)[1]["status"] == "published"


def test_a_withdrawal_leaves_the_uploads(server: Server, two: list[str]) -> None:
    """As the sentence ``withdraw-erases-none`` says, and as an erasure does not."""
    upload = server.services.uploads.put("d", [b"k\n1\n"], "csv", limit=100)
    for release in two:
        assert server.post(WITHDRAW, {"release": release}).status_code == 200
    assert upload.exists()


# --- The preview ----------------------------------------------------------------------------------


def test_a_re_import_of_an_earlier_file_gives_one_release_two_labels(
    server: Server, sites: Path
) -> None:
    """Taking back a bad import so makes the good one's release the latest again: both its labels
    are shown before, and go."""
    source = {"source": {"path": str(sites)}}
    whole = (sites / "visits.csv").read_bytes()
    server.import_("d", sites)
    (sites / "visits.csv").write_bytes(whole.removesuffix(b"v4,s3,2\n"))
    assert server.post(f"{D}/reimport", source).status_code == 200
    (sites / "visits.csv").write_bytes(whole)
    assert server.post(f"{D}/reimport", source).status_code == 200
    first, short, again = (label["manifest"] for label in labels(server))
    assert first == again != short
    found = preview(server, first).json()
    assert found["labels"] == [1, 3]
    assert found["latest"] == {"label": 3, "manifest": first}
    assert found["next"] == {"label": 2, "manifest": short}
    assert found["tables"] == {"on": [], "off": [], "otherwise": ["visits"]}
    done = server.post(WITHDRAW, {"release": 3, "state": found["state"]})
    assert done.json() == {"dataset": "d", "manifest": first, "labels": [1, 3]}
    assert [one["status"] for one in labels(server)] == ["withdrawn", "published", "withdrawn"]


def test_what_a_preview_refuses_and_in_which_order(
    server: Server, two: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A malformed name; then the place; the dataset; a session; the release."""
    entered, leave = threading.Event(), threading.Event()
    real = router.withdraw_preview

    def waiting(*given: Any) -> Any:
        entered.set()
        assert leave.wait(20)
        return real(*given)

    first: list[Any] = []
    with monkeypatch.context() as patch:
        patch.setattr(router, "withdraw_preview", waiting)
        thread = threading.Thread(target=lambda: first.append(preview(server, two[1])))
        thread.start()
        try:
            assert entered.wait(20)
            for malformed in ("1", "draft", two[1][:-1], two[1].upper()):
                assert preview(server, malformed).status_code == 422
            assert server.get(PREVIEW).status_code == 422
            busy(preview(server, two[1]))
            nowhere = "/operator/datasets/e/withdrawal"
            busy(server.get(nowhere, params={"release": OTHER}))
            # The place is the previews', and a withdrawal needs none.
            busy(server.get(f"{D}/session/proposals/1", params={"draft": OTHER}))
        finally:
            leave.set()
            thread.join(20)
    assert first[0].status_code == 200
    nowhere = server.get("/operator/datasets/e/withdrawal", params={"release": OTHER})
    assert (nowhere.status_code, codes(nowhere)) == (404, ["UNKNOWN_DATASET"])
    unknown = preview(server, OTHER)
    assert (unknown.status_code, codes(unknown)) == (404, ["UNKNOWN_RELEASE"])
    opened = server.open("d")
    for manifest in (*two, OTHER):
        refused = preview(server, manifest)
        assert (refused.status_code, codes(refused)) == (409, ["DATASET_BUSY"])
    server.end("d", opened, opened["draft"], "discard")
    assert server.post(WITHDRAW, {"release": 1}).status_code == 200
    gone = preview(server, two[0])
    assert (gone.status_code, codes(gone)) == (409, ["RELEASE_WITHDRAWN"])
    assert preview(server, two[1]).json()["next"] is None


# --- After the commit -----------------------------------------------------------------------------

MARKER = "the words of a refusal"
ERRORS: tuple[Exception, ...] = (
    StoreRefused(RefusalCode.LIMIT_EXCEEDED, MARKER),
    RuntimeError(MARKER),
)


def raising(error: Exception) -> Callable[..., Any]:
    def call(*_: Any) -> Any:
        raise error

    return call


@pytest.mark.parametrize("error", ERRORS, ids=lambda error: type(error).__name__)
@pytest.mark.parametrize("step", ["a hook", "the sweep"])
@pytest.mark.parametrize("caller", ["withdraw", "erase"])
def test_no_step_after_the_commit_is_answered_as_a_refusal(
    server: Server,
    sites: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    caller: str,
    step: str,
    error: Exception,
) -> None:
    server.import_("d", sites)
    (sites / "sites.csv").write_bytes(b"site_id,name\ns1,North\ns2,South\n")
    (sites / "visits.csv").write_bytes(b"visit_id,site_id,count\nv1,s1,3\n")
    server.post(f"{D}/reimport", {"source": {"path": str(sites)}})
    upload = server.services.uploads.put("d", [b"k\n1\n"], "csv", limit=100)
    first = labels(server)[0]["manifest"]
    body = {"release": 1} if caller == "withdraw" else {"table": "sites", "key": ["s3"]}
    hooked: list[str] = []
    client = server.with_client(raise_server_exceptions=False)
    with monkeypatch.context() as patch, caplog.at_level(logging.WARNING):
        if step == "a hook":
            server.store.on_withdraw(raising(error))
        else:
            patch.setattr(server.store, "sweep", raising(error))
        server.store.on_withdraw(hooked.append)
        answer = client.post(f"{D}/{caller}", json=body, headers=server.headers())
    assert [label["status"] for label in labels(server)] == ["withdrawn", "published"]
    if isinstance(error, StoreRefused):
        assert answer.status_code == 200, answer.text
        assert hooked == [first], "a step that is refused stops no other"
        found = answer.json()
        if caller == "erase":
            assert (found["withdrawn"], found["uploads_pending"]) == ([1], False)
            assert found["redacted"]
            assert not upload.exists()
        else:
            assert (found["manifest"], found["labels"]) == (first, [1])
        written = [r.getMessage() for r in caplog.records if r.name == store_module.__name__]
        assert written == ["a step after a withdrawal was refused: LIMIT_EXCEEDED"]
        assert MARKER not in caplog.text, "the refusal's words are not logged"
    else:
        assert (answer.status_code, codes(answer)) == (500, ["INTERNAL_ERROR"])


# --- The command line -----------------------------------------------------------------------------


def test_the_cli_previews_a_withdrawal_and_ends_with_the_command_that_does_it(
    server: Server, two: list[str], run_cli: Cli
) -> None:
    before = labels(server)
    shown = run_cli("withdraw", "d", "2", "--preview")
    assert shown.code == 0, shown.err
    assert run_cli("withdraw", "d", two[1], "--preview").out == shown.out
    state = preview(server, two[1]).json()["state"]
    last = shown.out.splitlines()[-1]
    assert last == f"    {AIBI} withdraw d {two[1]} --state {state}"
    answer = json.loads(run_cli("--json", "withdraw", "d", "2", "--preview").out)
    assert answer == preview(server, two[1]).json()
    assert labels(server) == before
    again = shlex.split(last)[1:]
    done = run_cli(*again)
    assert (done.code, done.out) == (0, "Withdrew @2 of d\n")
    assert [label["status"] for label in labels(server)] == ["published", "withdrawn"]
    refused = run_cli(*again)
    assert refused.code == 1
    assert "CONFLICT" in refused.err


def test_what_the_cli_s_preview_refuses(server: Server, two: list[str], run_cli: Cli) -> None:
    both = run_cli("withdraw", "d", "2", "--preview", "--state", OTHER)
    assert (both.code, both.out) == (2, "")
    unknown = run_cli("withdraw", "d", "7", "--preview")
    assert (unknown.code, unknown.out) == (1, "")
    assert "@7" in unknown.err
    assert run_cli("withdraw", "d", "1").code == 0
    gone = run_cli("withdraw", "d", "1", "--preview")
    assert gone.code == 1
    assert "RELEASE_WITHDRAWN" in gone.err


@pytest.mark.parametrize("said", ["another manifest", "no such label"])
def test_the_cli_takes_no_answer_of_another_release(
    server: Server, two: list[str], run_cli: Cli, monkeypatch: pytest.MonkeyPatch, said: str
) -> None:
    """Its facts are not those of the release asked about, nor is the command it would end with."""
    asked = OperatorClient.withdrawal
    other = {"manifest": two[0]} if said == "another manifest" else {"labels": [1]}

    def answered(self: OperatorClient, dataset: str, release: str) -> Answer[WithdrawPreview]:
        answer = asked(self, dataset, release)
        return replace(answer, value=answer.value.model_copy(update=other))

    monkeypatch.setattr(OperatorClient, "withdrawal", answered)
    shown = run_cli("withdraw", "d", "2", "--preview")
    assert (shown.code, shown.out) == (3, "")
    assert "another release" in shown.err


def test_a_release_whose_next_cannot_be_read_is_withdrawn_without_a_preview(
    server: Server, two: list[str], run_cli: Cli
) -> None:
    """What the page says beside a failure of the server's: the command line can still ask."""
    store = server.store
    store.blobs.path(store.manifest(two[0]).descriptors).unlink()
    client = server.with_client(raise_server_exceptions=False)
    failed = client.get(PREVIEW, params={"release": two[1]}, headers=server.headers())
    assert (failed.status_code, codes(failed)) == (500, ["INTERNAL_ERROR"])
    assert [label["status"] for label in labels(server)] == ["published"] * 2
    done = run_cli("withdraw", "d", two[1])
    assert (done.code, done.out) == (0, "Withdrew @2 of d\n")


NOTHING = DisclosureChange(
    min_cell_count=CellCountChange(before=5, after=5),
    allow_row_ids=RowIdsChange(before=True, after=True),
    withheld=WithheldChange(on=[], off=[]),
    identifiers=IdentifiersChange(on=[], off=[]),
    memberships=MembershipsChange(on=[], off=[]),
    read_out=ReadOutChange(on=[], off=[]),
    counting=["trees"],
)
SHAS = [f"sha256:{digit * 64}" for digit in "1234"]
FOUND = WithdrawPreview(
    dataset="d",
    manifest=SHAS[0],
    labels=[1, 3],
    latest=ServedRelease(label=3, manifest=SHAS[0]),
    next=ServedRelease(label=2, manifest=SHAS[1]),
    disclosure=NOTHING,
    tables=TablesChange(on=["twins"], off=["plots"], otherwise=["trees"]),
    described=["harvests", "trees.height"],
    notes=True,
    state=SHAS[2],
)
EMPTY: Json = {"disclosure": None, "tables": None, "described": None, "notes": None}
ALWAYS = ("withdraws", "withdraw-final", "withdraw-erases-none")
STANDS = {
    "latest, one left": (
        FOUND,
        {
            *("withdraw-sides", "withdraw-tables-on", "withdraw-tables-off"),
            *("withdraw-tables-otherwise", "withdraw-words", "withdraw-notes"),
            *("withdraw-others", "withdraw-next"),
        },
    ),
    "latest, none left": (FOUND.model_copy(update={**EMPTY, "next": None}), {"withdraw-none"}),
    "not the latest": (
        FOUND.model_copy(update={**EMPTY, "latest": FOUND.next}),
        {"withdraw-others", "withdraw-next"},
    ),
}


def printed(found: WithdrawPreview) -> list[str]:
    return cli._withdrawal(found)  # pyright: ignore[reportPrivateUsage]


def spoken(word: str) -> str:
    """The sentence, with its commands as the command line writes them."""
    said = WORDS[word]
    for command in ("aibi import", "aibi erase"):
        said = said.replace(command, f"{command} d")
    return said


@pytest.mark.parametrize("case", STANDS)
def test_which_sentence_of_a_withdrawal_stands_when(case: str) -> None:
    found, words = STANDS[case]
    text = "\n".join(printed(found))
    every = {word for word in WORDS if word.startswith("withdraw")}
    assert {word for word in every if spoken(word) in text} == words | {*ALWAYS}
    assert ("counted otherwise" in text) == (case == "latest, one left")
    assert "already go on serving" not in text, "of a publish, and not so of this release"


def test_every_member_of_the_preview_changes_the_text_when_it_changes() -> None:
    tables = FOUND.tables
    assert tables is not None
    others: dict[str, list[Any]] = {
        "dataset": ["e"],
        "manifest": [SHAS[3]],
        "labels": [[1], [1, 4]],
        "latest": [ServedRelease(label=4, manifest=SHAS[0]), FOUND.next],
        "next": [None, ServedRelease(label=1, manifest=SHAS[1])],
        "disclosure": [
            None,
            NOTHING.model_copy(update={"min_cell_count": CellCountChange(before=5, after=None)}),
        ],
        "tables": [
            None,
            *(tables.model_copy(update={side: []}) for side in TablesChange.model_fields),
            TablesChange(on=tables.off, off=tables.on, otherwise=tables.otherwise),
        ],
        "described": [None, [], ["harvests"]],
        "notes": [False],
        "state": [SHAS[3]],
    }
    assert others.keys() == WithdrawPreview.model_fields.keys()
    written = printed(FOUND)
    for name, values in others.items():
        for value in values:
            assert printed(FOUND.model_copy(update={name: value})) != written, (name, value)


@pytest.mark.parametrize(("before", "after", "word"), [(5, None, "off"), (None, 5, "on")])
def test_a_count_that_comes_or_goes_is_said_as_of_two_releases(
    before: int | None, after: int | None, word: str
) -> None:
    """No other release's count applies to a published one (§8.4), as it does to a draft."""
    change = NOTHING.model_copy(
        update={"min_cell_count": CellCountChange(before=before, after=after)}
    )
    text = "\n".join(printed(FOUND.model_copy(update={"disclosure": change})))
    assert WORDS[f"publish-count-{word}"] in text
    assert WORDS[f"count-{word}"] not in text


@pytest.mark.parametrize(("before", "after"), [(3, 5), (5, 3), (1, 2)])
def test_a_count_that_moves_is_said_as_of_any_two(before: int, after: int) -> None:
    change = NOTHING.model_copy(
        update={"min_cell_count": CellCountChange(before=before, after=after)}
    )
    text = "\n".join(printed(FOUND.model_copy(update={"disclosure": change})))
    assert WORDS["count-moves"] in text
    assert f"min_cell_count is {before} before and {after} after" in text
