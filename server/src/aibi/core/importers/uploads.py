"""The upload area (SPEC §12.2, §14, D234).

Uploaded files are kept at ``<data root>/uploads/<dataset id>/<sha256 hex>.<extension>``: the
path is built only from a validated identifier, a hash and an extension from the allow-list, and
the file's original name travels in the import's options instead. A file is written to a
temporary name in ``<data root>/uploads.tmp``, outside the upload area and so inside no import
root, and renamed into place once its bytes are on disk, so it appears whole or not at all, and
never beyond ``import_bytes``. A server that stopped in the middle of a write leaves the
temporary file, so ``UploadArea`` empties ``uploads.tmp`` when it is made: the server makes one
only while it holds the store's lock, so no other server is writing there. The upload area is
always one of the roots an import may read below. ``delete_dataset`` deletes a dataset's files, as
an erasure does (§12.2, Erasure).
"""

import hashlib
import os
import secrets
import shutil
from collections.abc import Iterable
from pathlib import Path

from aibi.core.importers.errors import refused
from aibi.core.schema.ids import is_identifier
from aibi.core.schema.limits import IMPORT_BYTES
from aibi.core.schema.output import data
from aibi.core.schema.pack_api import ConfinedPath
from aibi.core.schema.refusals import RefusalCode

UPLOADS = "uploads"
EXTENSIONS = ("csv", "tsv", "txt", "xlsx", "xlsm", "ods", "parquet", "zip")
"""The extensions an upload may have, which are those the file importer reads."""
TEMPORARY = "uploads.tmp"
"""Beside the upload area, on the same file system, so that a file being written is inside no
import root."""


class LeftoversError(OSError):
    """The upload area cannot be used: one of its two directories cannot be made or written, or
    what is in the temporary one cannot be deleted. Its message is the failure's type alone, never
    a path (D234)."""


class UploadArea:
    def __init__(self, data_root: Path) -> None:
        self._root = data_root / UPLOADS
        self._temporary = data_root / TEMPORARY
        try:
            self._root.mkdir(parents=True, exist_ok=True)
            self._temporary.mkdir(exist_ok=True)
            for directory in (self._root, self._temporary):
                if not os.access(directory, os.R_OK | os.W_OK | os.X_OK):
                    raise PermissionError
        except OSError as error:
            raise LeftoversError(type(error).__name__) from None
        _empty(self._temporary)

    @property
    def root(self) -> Path:
        """The directory the uploads are kept in, a root of every import's confinement."""
        return self._root

    def _dataset(self, dataset: str) -> Path:
        if not is_identifier(dataset):
            raise refused(
                RefusalCode.INVALID_VALUE, "A dataset id is an identifier: ", data(dataset)
            )
        return self._root / dataset

    def path(self, dataset: str, digest: str, extension: str) -> Path:
        """Where an upload with this hash and extension is kept, whether or not it exists."""
        if len(digest) != 64 or not all(c in "0123456789abcdef" for c in digest):
            raise refused(RefusalCode.INVALID_VALUE, "Not a SHA-256 digest: ", data(digest))
        return self._dataset(dataset) / f"{digest}.{_extension(extension)}"

    def put(
        self, dataset: str, chunks: Iterable[bytes], extension: str, *, limit: int
    ) -> ConfinedPath:
        """Keep an uploaded file, given in pieces; refused beyond ``limit`` bytes."""
        extension = _extension(extension)
        directory = self._dataset(dataset)
        temporary = self._temporary / secrets.token_hex(16)
        hasher = hashlib.sha256()
        size = 0
        try:
            with open(temporary, "xb") as file:
                for chunk in chunks:
                    size += len(chunk)
                    if size > limit:
                        raise refused(
                            RefusalCode.LIMIT_EXCEEDED,
                            f"The upload has more than {limit} bytes",
                            limit=(IMPORT_BYTES, limit),
                        )
                    hasher.update(chunk)
                    file.write(chunk)
                file.flush()
                os.fsync(file.fileno())
            directory.mkdir(exist_ok=True)
            final = directory / f"{hasher.hexdigest()}.{extension}"
            os.replace(temporary, final)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
        return ConfinedPath(final.resolve(strict=True))

    def delete_dataset(self, dataset: str) -> None:
        """Delete every file uploaded for the dataset: the erasure hook (§12.2). It deletes all
        it can, then raises the first ``OSError`` met, so that the erasure never takes a file that
        is left for one deleted. What is not there is no failure; a directory of the dataset's
        that is a symlink is not followed, and raises."""
        errors = _delete_tree(self._dataset(dataset))
        if errors:
            raise errors[0]


def _delete_tree(directory: Path | str) -> list[BaseException]:
    """Delete the directory and all in it that can go, a symlink never followed, and give the
    failures, what is not there being none."""
    errors: list[BaseException] = []

    def failed(function: object, path: object, error: BaseException) -> None:
        if not isinstance(error, FileNotFoundError):
            errors.append(error)

    shutil.rmtree(directory, onexc=failed)
    return errors


def _empty(directory: Path) -> None:
    """Delete everything in the directory, a symlink unlinked and never followed; raises
    ``LeftoversError`` once all that can go is gone, or if the directory is itself a symlink."""
    errors: list[BaseException] = []
    try:
        if directory.is_symlink():
            raise OSError("a symlink is not followed")
        with os.scandir(directory) as found:
            entries = list(found)
        for entry in entries:
            try:
                if entry.is_dir(follow_symlinks=False):
                    errors.extend(_delete_tree(entry.path))
                else:
                    os.unlink(entry.path)
            except FileNotFoundError:
                continue
            except OSError as error:
                errors.append(error)
    except OSError as error:
        errors.append(error)
    if errors:
        raise LeftoversError(type(errors[0]).__name__) from None


def _extension(extension: str) -> str:
    lowered = extension.lower().removeprefix(".")
    if lowered not in EXTENSIONS:
        raise refused(
            RefusalCode.UNSUPPORTED_FORMAT,
            "Files of this kind are not imported: ",
            data(extension),
            alternatives=[f".{known}" for known in EXTENSIONS],
        )
    return lowered


__all__ = ["EXTENSIONS", "TEMPORARY", "UPLOADS", "LeftoversError", "UploadArea"]
