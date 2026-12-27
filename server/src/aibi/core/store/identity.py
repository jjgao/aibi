"""Whether a table of a re-import is still the table that had its id (SPEC §12.3, D472).

A re-import carries what is set on a table by the table's id (D239), and gives the id by the
table's name and its position among the source's tables of that name (D238). So an id can pass to
another table, and the names need not be equal: the id of a name that is gone is free for any other
that normalises to it (``Patients`` for ``patients``, a second ``visits`` for ``visits 2``, any name
without a Latin letter at that position), and where a name has more than one table, one that is
added or gone moves the others' ids.

``known`` says of each id that two releases both have whether it is known to be of the same table.
It compares the two holders of one id, never a holder with a set of others: two files that exchange
their contents each have rows that the release had, and neither is what its id was. It rests on what
a release records and what the importer said of the new source, and on no setting:

- the **name** (the ``/label`` inference, which is what D238 matches by, and never the label) and
  the **kind** of the source are equal, and the name occurs once on each side;
- or the names are equal, and so are the **places**, both recorded; but not where the rows are
  those that another table of the release had;
- or the **rows** are the same: both were read from a raw snapshot of the same hash, with the same
  column names.

What it does not see: rows that change under an unchanged name, since nothing compares contents
that differ. Rows are the same here only byte for byte: a copy with a row more, other line ends or
in another format has rows of its own. An id that only one of the two has is not in the answer.
"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from aibi.core.schema.descriptors import DatasetDescriptor, Descriptor, TableDescriptor
from aibi.core.store.manifest import Manifest

Kind = Literal["file", "sheet", "database", "pack"]
_KINDS: tuple[Kind, ...] = ("file", "sheet", "database", "pack")

Place = tuple[str, ...]
"""Where a table is in its source: a file's path in it, and of a workbook its sheet's name."""


@dataclass(frozen=True)
class Held:
    """One of the two releases compared: its descriptors, and its manifest, which has the hash of
    what each table was read from."""

    descriptors: Sequence[Descriptor]
    manifest: Manifest
    empty: Callable[[str], bool] = lambda table: False
    """Whether a table of it has no row. That reads the table's file, so it is asked only where the
    answer matters."""


@dataclass(frozen=True)
class Traits:
    """What tells a table of a release from another, each ``None`` where the release has none. All
    of it is what an importer inferred or read, and none of it what an operator wrote over that."""

    name: str | None
    """The name that a re-import finds the table by (D238): its ``/label`` inference."""
    kind: str | None
    """The kind of its source: a file, a sheet, a database's table or a pack's."""
    place: Place | None
    rows: tuple[str, ...] | None
    """What its rows were read from: the kind and the hash of its raw snapshot, which a pack can
    read several tables from, and the names of its own columns there."""


@dataclass(frozen=True)
class Came:
    """What a table came from, as its importer inferred it."""

    kind: Kind
    original_name: str


def traits(held: Held, places: Mapping[str, Place] | None = None) -> dict[str, Traits]:
    """The traits of each table of a release, by id; ``places`` is what the importer says of
    where each was, which goes before what the release records."""
    at = {**_recorded(held.descriptors), **(places or {})}
    sources = {source.name: (source.kind, source.hash) for source in held.manifest.sources}
    rows = {
        table.id: (*sources[table.source], *(column.name for column in table.columns))
        for table in held.manifest.tables
    }
    return {
        item.id: Traits(
            name=name_of(item),
            kind=None if (came := source_of(item)) is None else came.kind,
            place=at.get(item.id),
            rows=rows.get(item.id),
        )
        for item in held.descriptors
        if isinstance(item, TableDescriptor)
    }


def known(before: Mapping[str, Traits], after: Mapping[str, Traits]) -> dict[str, bool]:
    """Of each id that both releases have, whether it is known to be of the same table."""
    were, are = (Counter(each.name for each in side.values()) for side in (before, after))
    held = {each.rows for each in before.values() if each.rows is not None}

    def same(was: Traits, now: Traits) -> bool:
        if was.rows is not None and was.rows == now.rows:
            return True
        if was.name is None or was.name != now.name:
            return False
        if was.kind == now.kind and were[was.name] == are[was.name] == 1:
            return True
        return was.place is not None and was.place == now.place and now.rows not in held

    return {table: same(was, after[table]) for table, was in before.items() if table in after}


def name_of(table: TableDescriptor) -> str | None:
    """The name that a re-import finds the table by (D238): its ``/label`` inference."""
    entry = table.curation.get("/label")
    return entry.inferred if entry is not None and isinstance(entry.inferred, str) else None


def source_of(table: TableDescriptor) -> Came | None:
    """What the table came from: its ``/fields/source`` inference, which an operator's edit of the
    field leaves as it was."""
    entry = table.curation.get("/fields/source")
    inferred = None if entry is None else entry.inferred
    if not isinstance(inferred, dict):
        return None
    kind: Kind | None = next((each for each in _KINDS if each == inferred.get("kind")), None)
    name = inferred.get("original_name")
    return Came(kind, name) if kind is not None and isinstance(name, str) else None


def _recorded(descriptors: Sequence[Descriptor]) -> dict[str, Place]:
    """Where each table was read in its source, by id, as far as the release records it: the
    file's name, where the source was a file or a folder, which is read flat. An archive's folders
    and a workbook's extension are recorded nowhere, and a pack's name for its source is no
    place."""
    origin = next(
        (
            item.curation.get("/fields/source")
            for item in descriptors
            if isinstance(item, DatasetDescriptor)
        ),
        None,
    )
    inferred = None if origin is None else origin.inferred
    location = inferred.get("location") if isinstance(inferred, dict) else None
    if (
        not isinstance(inferred, dict)
        or inferred.get("kind") != "files"
        or not isinstance(location, str)
        or location.lower().endswith(".zip")
    ):
        return {}
    files = {
        item.id: came.original_name
        for item in descriptors
        if isinstance(item, TableDescriptor)
        and (came := source_of(item)) is not None
        and came.kind == "file"
    }
    times = Counter(files.values())
    return {table: (name,) for table, name in files.items() if times[name] == 1}


__all__ = ["Came", "Held", "Place", "Traits", "known", "name_of", "source_of", "traits"]
