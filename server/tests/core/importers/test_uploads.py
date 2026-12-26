"""The upload area (SPEC §12.2, §14, D234): paths of hashes and identifiers only, written whole,
and deleted by an erasure."""

import contextlib
import hashlib
import io
import logging
import os
import re
import signal
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import aibi
from aibi.core.api.config import BASE, ServerConfig
from aibi.core.api.serve import run
from aibi.core.importers.confine import Confinement
from aibi.core.importers.errors import ImportRefused
from aibi.core.importers.uploads import TEMPORARY, UPLOADS, LeftoversError, UploadArea
from aibi.core.operator.auth import hash_token, new_token
from aibi.core.store.erasure import erase
from aibi.core.store.store import Store

Importing = Any


def test_an_upload_is_kept_under_its_hash_and_confined(tmp_path: Path) -> None:
    area = UploadArea(tmp_path)
    kept = area.put("lib", [b"id,", b"name\n1,a\n"], ".CSV", limit=100)
    digest = hashlib.sha256(b"id,name\n1,a\n").hexdigest()
    assert kept == area.path("lib", digest, "csv").resolve()
    assert re.fullmatch(r"[0-9a-f]{64}\.csv", kept.name)
    assert kept.parent.name == "lib"
    confinement = Confinement.of(area.root)
    assert confinement.read(confinement.confine(kept), 100) == b"id,name\n1,a\n"
    assert area.put("lib", [b"id,name\n1,a\n"], "csv", limit=100) == kept


def test_a_digest_is_64_lowercase_hex_digits(tmp_path: Path) -> None:
    area = UploadArea(tmp_path)
    for digest in ("g" * 64, "A" * 64, "a" * 63, "a" * 65, "../" + "a" * 61):
        with pytest.raises(ImportRefused) as refused:
            area.path("lib", digest, "csv")
        assert refused.value.refusals[0].code == "INVALID_VALUE"
    assert area.path("lib", "a" * 64, "csv").name == "a" * 64 + ".csv"


def test_a_dataset_that_is_no_identifier_is_refused(tmp_path: Path) -> None:
    area = UploadArea(tmp_path)
    for dataset in ("../x", "Lib", "a__b", ""):
        with pytest.raises(ImportRefused) as refused:
            area.put(dataset, [b"x"], "csv", limit=100)
        assert refused.value.refusals[0].code == "INVALID_VALUE"


def test_only_the_extensions_read_are_kept(tmp_path: Path) -> None:
    area = UploadArea(tmp_path)
    with pytest.raises(ImportRefused) as xls:
        area.put("lib", [b"x"], "xls", limit=100)
    assert xls.value.refusals[0].code == "UNSUPPORTED_FORMAT"
    with pytest.raises(ImportRefused) as refused:
        area.put("lib", [b"x"], "exe", limit=100)
    [refusal] = refused.value.refusals
    assert refusal.code == "UNSUPPORTED_FORMAT"
    assert {"data": "exe"} in [segment.model_dump() for segment in refusal.message]
    assert [segment.model_dump()["text"] for segment in refusal.alternatives][:2] == [
        ".csv",
        ".tsv",
    ]


def test_an_upload_over_the_cap_leaves_nothing(tmp_path: Path) -> None:
    area = UploadArea(tmp_path)
    assert area.put("lib", [b"x" * 100], "csv", limit=100).stat().st_size == 100
    area.delete_dataset("lib")
    with pytest.raises(ImportRefused) as refused:
        area.put("lib", [b"x" * 60, b"x" * 60], "csv", limit=100)
    [refusal] = refused.value.refusals
    assert refusal.limit is not None
    assert refusal.limit.name == "import_bytes"
    assert not (area.root / "lib").exists()
    assert list((tmp_path / TEMPORARY).iterdir()) == []


def test_a_file_being_written_is_inside_no_import_root(tmp_path: Path) -> None:
    area = UploadArea(tmp_path)
    seen: list[list[Path]] = []

    def chunks() -> Iterator[bytes]:
        yield b"id\n"
        seen.append(list((tmp_path / TEMPORARY).iterdir()))
        yield b"1\n"

    area.put("lib", chunks(), "csv", limit=100)
    [[writing]] = seen
    assert not writing.resolve().is_relative_to(area.root.resolve())
    assert list(area.root.iterdir()) == [area.root / "lib"]


def test_deleting_a_dataset_deletes_its_uploads_only(tmp_path: Path) -> None:
    area = UploadArea(tmp_path)
    area.put("lib", [b"a\n"], "csv", limit=100)
    other = area.put("zoo", [b"b\n"], "csv", limit=100)
    area.delete_dataset("lib")
    assert not (area.root / "lib").exists()
    assert other.exists()
    area.delete_dataset("lib")


KILLED = """
import os, signal, sys
from pathlib import Path
from aibi.core.importers.uploads import UploadArea

def chunks():
    yield b"member_id\\nm-17\\n" * 100_000
    os.kill(os.getpid(), signal.SIGKILL)

UploadArea(Path(sys.argv[1])).put("lib", chunks(), "csv", limit=10_000_000)
"""


def _hold(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """Every deletion of a file of this name fails."""
    unlink = os.unlink

    def held(path: Any, **given: Any) -> None:
        if Path(path).name == name:
            raise OSError("the file is held")
        unlink(path, **given)

    monkeypatch.setattr("os.unlink", held)


def test_what_a_cut_off_upload_left_is_deleted_when_the_area_is_made(tmp_path: Path) -> None:
    source = str(Path(aibi.__file__).parents[1])
    child = subprocess.run(
        [sys.executable, "-c", KILLED, str(tmp_path)],
        env={**os.environ, "PYTHONPATH": source},
        check=False,
        timeout=60,
    )
    assert child.returncode == -signal.SIGKILL
    temporary = tmp_path / TEMPORARY
    [cut_off] = temporary.iterdir()
    assert b"m-17" in cut_off.read_bytes()
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "kept").write_bytes(b"kept")
    (temporary / "plain").write_bytes(b"left")
    (temporary / "to-a-file").symlink_to(outside / "kept")
    (temporary / "to-a-directory").symlink_to(outside)
    (temporary / "to-nothing").symlink_to(tmp_path / "absent")
    (temporary / "directory" / "below").mkdir(parents=True)
    (temporary / "directory" / "below" / "file").write_bytes(b"left")
    (temporary / "directory" / "link").symlink_to(outside)
    UploadArea(tmp_path)
    assert list(temporary.iterdir()) == []
    assert (outside / "kept").read_bytes() == b"kept"


def test_a_leftover_that_cannot_be_deleted_is_raised_once_the_others_are_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    temporary = tmp_path / TEMPORARY
    temporary.mkdir()
    for name in "abcdef":
        (temporary / name).write_bytes(b"left")
    with os.scandir(temporary) as entries:
        held = next(iter(entries)).name  # the first one tried
    with monkeypatch.context() as patched:
        _hold(patched, held)
        with pytest.raises(LeftoversError) as raised:
            UploadArea(tmp_path)
    assert str(raised.value) == "OSError"
    assert [path.name for path in temporary.iterdir()] == [held]


def test_a_temporary_directory_that_is_a_symlink_is_not_emptied(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "kept").write_bytes(b"kept")
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / TEMPORARY).symlink_to(outside)
    with pytest.raises(LeftoversError):
        UploadArea(tmp_path / "data")
    assert (outside / "kept").exists()


def test_the_server_does_not_start_over_a_leftover_it_cannot_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    written = {
        "curator": {"token_hash": hash_token(new_token())},
        "storage": {"data": "data", "imports": []},
    }
    config = ServerConfig.model_validate(written, context={BASE: tmp_path})
    temporary = tmp_path / "data" / TEMPORARY
    temporary.mkdir(parents=True)
    (temporary / "m-17").write_bytes(b"left")
    _hold(monkeypatch, "m-17")
    monkeypatch.setattr("uvicorn.Server.run", lambda self: pytest.fail("the server started"))
    err = io.StringIO()
    with caplog.at_level(logging.DEBUG):
        assert run(config, stderr=err) == 1
    assert "cannot be deleted (OSError)" in err.getvalue()
    for shown in (err.getvalue(), caplog.text):
        assert str(tmp_path) not in shown
        assert "m-17" not in shown


def _run_config(tmp_path: Path) -> ServerConfig:
    written = {
        "curator": {"token_hash": hash_token(new_token())},
        "storage": {"data": "data", "imports": []},
    }
    return ServerConfig.model_validate(written, context={BASE: tmp_path})


@pytest.mark.parametrize("name", [UPLOADS, TEMPORARY])
@pytest.mark.parametrize("wrong", ["a file", "a dangling symlink", "not writable"])
def test_the_server_does_not_start_over_an_upload_area_it_cannot_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, wrong: str
) -> None:
    config = _run_config(tmp_path)
    broken = tmp_path / "data" / name
    broken.parent.mkdir()
    if wrong == "a file":
        broken.write_bytes(b"in the way")
    elif wrong == "a dangling symlink":
        broken.symlink_to(tmp_path / "absent")
    else:
        access = os.access
        monkeypatch.setattr(
            "os.access",
            lambda path, mode: Path(path) != broken and access(path, mode),
        )
    monkeypatch.setattr("uvicorn.Server.run", lambda self: pytest.fail("the server started"))
    err = io.StringIO()
    assert run(config, stderr=err) == 1
    assert "cannot be used" in err.getvalue()
    assert str(tmp_path) not in err.getvalue()


def test_the_temporary_directory_is_left_alone_while_another_server_has_the_store(
    tmp_path: Path,
) -> None:
    """The store's lock is taken before anything is emptied."""
    config = _run_config(tmp_path)
    with contextlib.closing(Store(config.storage.data)):
        UploadArea(config.storage.data)
        writing = config.storage.data / TEMPORARY / "being-written"
        writing.write_bytes(b"half")
        err = io.StringIO()
        assert run(config, stderr=err) == 1
        assert "another server" in err.getvalue()
        assert writing.read_bytes() == b"half"


def test_a_held_file_in_a_directory_keeps_no_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    below = tmp_path / TEMPORARY / "directory"
    below.mkdir(parents=True)
    for name in "abcdef":
        (below / name).write_bytes(b"left")
    with os.scandir(below) as entries:
        held = next(iter(entries)).name  # the first one tried
    with monkeypatch.context() as patched:
        _hold(patched, held)
        with pytest.raises(LeftoversError):
            UploadArea(tmp_path)
    assert [path.name for path in below.iterdir()] == [held]


@pytest.mark.parametrize("name", [f"{TEMPORARY}/directory", f"{UPLOADS}/lib"])
def test_a_file_gone_meanwhile_is_no_failure_and_keeps_no_other(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    area = UploadArea(tmp_path)
    directory = tmp_path / name
    directory.mkdir()
    for file in "abcdef":
        (directory / file).write_bytes(b"left")
    with os.scandir(directory) as entries:
        first = next(iter(entries)).name
    unlink = os.unlink

    def gone(path: Any, **given: Any) -> None:
        unlink(path, **given)
        if Path(path).name == first:
            raise FileNotFoundError("deleted by something else")

    monkeypatch.setattr("os.unlink", gone)
    if name.startswith(TEMPORARY):
        area = UploadArea(tmp_path)
    else:
        area.delete_dataset("lib")
    assert not directory.exists()


def test_a_dataset_directory_that_is_a_symlink_is_not_followed(tmp_path: Path) -> None:
    area = UploadArea(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "kept").write_bytes(b"kept")
    (area.root / "lib").symlink_to(outside)
    with pytest.raises(OSError, match="uploads/lib"):
        area.delete_dataset("lib")
    assert (outside / "kept").exists()
    assert (area.root / "lib").is_symlink()


def test_one_held_file_keeps_no_other_and_the_erasure_says_it_is_still_to_delete(
    store: Store, importing: Importing, roots: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    area = UploadArea(roots.stores)
    members = b"member_id,name\nm1,Ada\nm2,Grace\n"
    kept = area.put("d", [members], "csv", limit=1000)
    for number in range(5):
        area.put("d", [b"%d" % number], "csv", limit=1000)
    roots.confinement = Confinement.of(roots.inside, area.root)
    importing(kept, original_name="members.csv")
    importing(roots.write("members.csv", b"member_id,name\nm1,Ada\n"))
    with os.scandir(area.root / "d") as entries:
        held = next(iter(entries)).name  # the first one tried

    with monkeypatch.context() as patched:
        _hold(patched, held)
        erased = erase(store, "d", "members", ["m2"], "operator:ada", uploads=area.delete_dataset)
    assert (erased.withdrawn, erased.redacted, erased.uploads_pending) == ((1,), True, True)
    assert [path.name for path in (area.root / "d").iterdir()] == [held]
    again = erase(
        store,
        "d",
        "members",
        ["m2"],
        "operator:ada",
        uploads=area.delete_dataset,
        redact_only=True,
    )
    assert (again.redacted, again.uploads_pending) == (True, False)
    assert not (area.root / "d").exists()
    assert not store.db.upload_pending("d")


def test_an_erasure_deletes_the_dataset_uploads(
    store: Store, importing: Importing, roots: Any
) -> None:
    area = UploadArea(roots.stores)
    members = b"member_id,name\nm1,Ada\nm2,Grace\n"
    kept = area.put("d", [members], "csv", limit=1000)
    roots.confinement = Confinement.of(roots.inside, area.root)
    importing(kept, original_name="members.csv")
    without = roots.write("members.csv", b"member_id,name\nm1,Ada\n")
    importing(without)
    erased = erase(store, "d", "members", ["m2"], "operator:ada", uploads=area.delete_dataset)
    assert erased.withdrawn == (1,)
    assert not kept.exists()
