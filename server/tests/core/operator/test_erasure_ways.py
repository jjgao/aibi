"""The way on after an erasure whose uploads could not be deleted (D223, D408): the CLI says to
erase again with ``--redact-only``, and that call, through the router, deletes the files and the
record whatever the releases have become, and says what became of them.

The domain is enumerated: what the dataset's releases are by then (fifteen: six, and the live
release damaged in one of its manifest, a table and its descriptors, in one of three ways),
whether the erasure's redaction still waits or has run (two), and whether the file is still held at
the first call of the way on (two): 60 states. Which of them refuse, how, and which fail is written
here as a closed form over the state, not read from the erasure's code."""

import itertools
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from tests.core.store import cover_fixtures as fx

from aibi.core.engine import build
from aibi.core.store.manifest import hex_of
from aibi.core.store.sources import TypedSource

Server = Any

ALL = ["m-1", "m-17"]
HELD = fx.enrol(ALL, [(1, "m-1"), (2, "m-17")], ALL)
WITHOUT = fx.enrol(["m-1"], [(1, "m-1")], ["m-1"])
BODY = {"table": "members", "key": ["m-17"]}
AGAIN = {**BODY, "redact_only": True}


def _no_members_table() -> fx.Release:
    descriptors = [
        build.dataset(),
        build.table("books", ["book_id"], source=fx.src("books")),
        build.column("books.book_id", "string"),
    ]
    sources = {"books": TypedSource(("book_id",), (("b-1",),))}
    return descriptors, sources, fx.lay_of(sources)


def _publishing(release: fx.Release) -> Callable[[Server], None]:
    def change(server: Server) -> None:
        fx.publish(server.store, release)

    return change


def _withdrawing_all(server: Server) -> None:
    server.store.withdraw("lib", 2, fx.ADA)


def _damaging(blob: str, how: str) -> Callable[[Server], None]:
    """Damage one blob of the live release, and drop what the store keeps of it in memory."""

    def change(server: Server) -> None:
        store = server.store
        live = store.latest("lib").manifest
        found = store.manifest(live)
        digest = {
            "manifest": hex_of(live),
            "table": found.tables[0].hash,
            "descriptors": found.descriptors,
        }[blob]
        path = store.blobs.path(digest)
        path.unlink()
        if how == "corrupt":
            path.write_bytes(b"damaged")
        elif how == "a directory":
            path.mkdir()
        store._manifests.clear()  # pyright: ignore[reportPrivateUsage]
        store._descriptors.clear()  # pyright: ignore[reportPrivateUsage]

    return change


DAMAGED = {
    f"the live release's {blob} is {how}": _damaging(blob, how)
    for blob in ("manifest", "table", "descriptors")
    for how in ("corrupt", "a directory", "missing")
}

RELEASES: dict[str, Callable[[Server], None]] = {
    "live": lambda server: None,
    "all withdrawn": _withdrawing_all,
    "the latest types the key otherwise": _publishing(fx.ints([1, 2], [1, 2])),
    "the latest has no such table": _publishing(_no_members_table()),
    "the latest names the key in a coverage table": _publishing(
        fx.enrol(["m-1"], [(1, "m-1")], ALL, declare=False)
    ),
    "the latest holds the row again": _publishing(
        fx.enrol([*ALL, "z"], [(1, "m-1"), (2, "m-17")], [*ALL, "z"])
    ),
    **DAMAGED,
}


def _refusal_of(releases: str, waiting: bool) -> str | None:
    if releases in (
        "the latest names the key in a coverage table",
        "the latest holds the row again",
    ):
        return "ERASURE_BLOCKED"
    # A waiting redaction is recognised by the key; once run, the key is typed by the latest.
    if releases == "the latest types the key otherwise" and not waiting:
        return "INVALID_KEY"
    return None


def _holding(monkeypatch: pytest.MonkeyPatch, held: set[str]) -> None:
    unlink = os.unlink

    def deny(path: Any, **given: Any) -> None:
        if Path(path).name in held:
            raise PermissionError("the file is held")
        unlink(path, **given)

    monkeypatch.setattr("os.unlink", deny)


def _erased_with_a_held_file(server: Server, held: set[str], waiting: bool) -> Path:
    """Release 1 holds m-17, release 2 does not; the erasure leaves an upload to delete."""
    kept: Path = server.services.uploads.put("lib", [b"member_id\nm-17\n"], "csv", limit=100)
    first = fx.publish(server.store, HELD)
    fx.publish(server.store, WITHOUT)
    if waiting:
        server.store.pin().manifest(first)  # a reader, held until the server closes
    held.add(kept.name)
    erased = server.post("/operator/datasets/lib/erase", BODY)
    assert erased.status_code == 200, erased.text
    assert erased.json()["uploads_pending"] is True
    return kept


def _way_on(server: Server, releases: str, waiting: bool, kept: Path, held: bool) -> None:
    response = server.post("/operator/datasets/lib/erase", AGAIN)
    if releases in DAMAGED:
        assert response.status_code == 500, response.text
        assert [found["code"] for found in response.json()["refusals"]] == ["INTERNAL_ERROR"]
        assert (kept.exists(), server.store.db.upload_pending("lib")) == (held, held)
        return
    refusal = _refusal_of(releases, waiting)
    if refusal is None:
        assert response.status_code == 200, response.text
        assert response.json()["uploads_pending"] is held
    else:
        [found] = response.json()["refusals"]
        said = "".join(part.get("text", part.get("data", "")) for part in found["message"])
        words = (
            "the upload area is still to delete"
            if held
            else "every upload of the dataset is deleted, later ones included"
        )
        whole = releases == "the latest names the key in a coverage table"  # ends as a sentence
        became = f"only. {words[0].upper()}{words[1:]}." if whole else f"; {words}"
        assert (found["code"], said.endswith(became)) == (refusal, True), said
        if not held:
            # The coverage hit runs a waiting redaction's steps, the hook among them, and says
            # so though nothing is recorded as still to delete.
            says_again = whole and waiting
            _as_without_a_record(server, found["message"], refusal, says_again)
    assert (kept.exists(), server.store.db.upload_pending("lib")) == (held, held)


def _as_without_a_record(
    server: Server, said: list[dict[str, str]], refusal: str, says_again: bool
) -> None:
    """The same call again, nothing now recorded as still to delete, gives the same segments but
    the last, or, where it deletes the uploads again (``says_again``), every segment: what is data
    stays data."""
    again = server.post("/operator/datasets/lib/erase", AGAIN)
    [found] = again.json()["refusals"]
    assert found["message"] == (said if says_again else said[:-1])
    if refusal == "INVALID_KEY":
        assert any("data" in part for part in found["message"])


@pytest.mark.parametrize(
    ("releases", "waiting", "stays_held"),
    list(itertools.product(RELEASES, [True, False], [True, False])),
)
def test_the_way_on_leaves_neither_file_nor_record(
    server: Server,
    monkeypatch: pytest.MonkeyPatch,
    releases: str,
    waiting: bool,
    stays_held: bool,
) -> None:
    held: set[str] = set()
    _holding(monkeypatch, held)
    kept = _erased_with_a_held_file(server, held, waiting)
    RELEASES[releases](server)
    assert len(server.store.waiting_redactions("lib")) == int(waiting)
    if stays_held:
        _way_on(server, releases, waiting, kept, True)
    held.clear()
    # A first call that was not refused committed a redaction or ran the waiting one; the
    # redaction waits after it only as it did, or if it is a new one a reader holds off.
    _way_on(server, releases, bool(server.store.waiting_redactions("lib")), kept, False)


@pytest.mark.parametrize("releases", list(RELEASES))
def test_without_redact_only_a_refused_call_deletes_nothing(
    server: Server, monkeypatch: pytest.MonkeyPatch, releases: str
) -> None:
    held: set[str] = set()
    _holding(monkeypatch, held)
    kept = _erased_with_a_held_file(server, held, waiting=False)
    RELEASES[releases](server)
    held.clear()
    response = server.post("/operator/datasets/lib/erase", {"table": "members", "key": ["m-99"]})
    assert response.status_code != 200
    assert "; the upload" not in response.text
    assert "are deleted" not in response.text
    assert (kept.exists(), server.store.db.upload_pending("lib")) == (True, True)


def test_an_open_session_refuses_before_the_uploads_are_deleted(
    server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    held: set[str] = set()
    _holding(monkeypatch, held)
    kept = _erased_with_a_held_file(server, held, waiting=False)
    held.clear()
    server.open("lib")
    response = server.post("/operator/datasets/lib/erase", AGAIN)
    [found] = response.json()["refusals"]
    assert found["code"] == "ERASURE_BLOCKED"
    assert "nothing is erased until it has ended" in response.text
    assert "delet" not in response.text
    assert (kept.exists(), server.store.db.upload_pending("lib")) == (True, True)


def test_a_release_whose_links_cannot_be_read_is_refused_after_the_uploads_are_deleted(
    server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    held: set[str] = set()
    _holding(monkeypatch, held)
    kept = _erased_with_a_held_file(server, held, waiting=False)
    held.clear()
    live = server.store.latest("lib").manifest
    monkeypatch.setattr(server.store.db, "links_pending", lambda dataset=None: [(live, "lib")])
    response = server.post("/operator/datasets/lib/erase", AGAIN)
    [found] = response.json()["refusals"]
    assert found["code"] == "ERASURE_BLOCKED"
    assert "link registry is incomplete" in response.text
    assert "every upload of the dataset is deleted, later ones included" in response.text
    assert (kept.exists(), server.store.db.upload_pending("lib")) == (False, False)


def test_redact_only_answers_over_a_withdrawn_release_with_a_damaged_manifest(
    server: Server,
) -> None:
    """The release was damaged while live, then withdrawn; no redaction waits."""
    fx.publish(server.store, WITHOUT)
    damaged = fx.publish(server.store, HELD)
    blob = server.store.blobs.path(hex_of(damaged))
    blob.chmod(0o644)
    blob.write_bytes(b"damaged")
    server.store.withdraw("lib", 2, fx.ADA)
    server.store._manifests.clear()  # pyright: ignore[reportPrivateUsage]
    response = server.post("/operator/datasets/lib/erase", AGAIN)
    assert response.status_code == 200, response.text
    assert response.json()["redacted"] is True


DELETED = " Every upload of the dataset is deleted, later ones included."
STILL = " The upload area is still to delete."


@pytest.mark.parametrize("held", [False, True], ids=["free", "held"])
@pytest.mark.parametrize(
    ("waiting", "recorded", "key"),
    [
        (True, True, "m-17"),
        (True, False, "m-17"),
        (False, True, "z"),
        (False, False, "z"),
    ],
    ids=["waits, recorded", "waits, unrecorded", "another's key", "nothing unfinished"],
)
def test_a_coverage_refusal_without_redact_only_says_what_it_deleted(
    server: Server,
    monkeypatch: pytest.MonkeyPatch,
    waiting: bool,
    recorded: bool,
    key: str,
    held: bool,
) -> None:
    """Without ``redact_only`` a refused call deletes only where the coverage hit runs what an
    erasure left unfinished (D408), and then it says so."""
    denied: set[str] = set()
    _holding(monkeypatch, denied)
    area = server.services.uploads
    first = fx.publish(
        server.store,
        fx.enrol([*ALL, "z"], [(1, "m-1"), (2, "m-17")], [*ALL, "z"]),
    )
    fx.publish(server.store, fx.enrol(["m-1", "z"], [(1, "m-1")], ["m-1", "z"]))
    if waiting:
        server.store.pin().manifest(first)
    old = area.put("lib", [b"member_id\nm-17\n"], "csv", limit=100)
    if recorded:
        denied.add(old.name)
    erased = server.post("/operator/datasets/lib/erase", BODY)
    assert erased.json()["uploads_pending"] is recorded
    denied.clear()
    fx.publish(
        server.store,
        fx.enrol(["m-1"], [(1, "m-1")], ["m-1", "m-17", "z"], declare=False),
    )
    new = area.put("lib", [b"member_id\nm-1\n"], "csv", limit=100)
    if held:
        denied.add(new.name)
    response = server.post("/operator/datasets/lib/erase", {"table": "members", "key": [key]})
    [found] = response.json()["refusals"]
    assert found["code"] == "ERASURE_BLOCKED"
    said = "".join(part.get("text", part.get("data", "")) for part in found["message"])
    ran = (waiting and key == "m-17") or recorded
    if ran:
        assert said.endswith(STILL if held else DELETED), said
        assert new.exists() is held
    else:
        assert "upload" not in said, said
        assert new.exists()
