"""Whether a table or a column of a re-import is still the one that had its id (SPEC §12.3, D472,
D476).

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

``beside`` finds what the rows alone do not tell. A table's old rows are there, and so is another
table of its name that is new, or not known: the one can be a copy of the old rows, and the other
the table as it is now. Only the place says no, and an archive's is not recorded.

``settled`` is stricter than ``known`` by that, and by two cases more. Of equal tables not all are
there any more: each id is of equal rows still, but which of the tables it was on is not known. And
a table has other rows than before while its old ones come under an id that had not got them: a file
can be changed, with a copy of the old one beside it, or be replaced by another one, with its own
rows under another name.

``columns_settled`` says the same of the source columns of a table, by their **headers**: a header
occurs once on each side; or equally often on both, and the two lists of headers are the same once
each has lost those that the other does not have. Columns of one header are told apart by their
order alone, so that two of them that change places are not seen.
"""

import hashlib
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from aibi.core.schema.descriptors import DatasetDescriptor, Descriptor, TableDescriptor
from aibi.core.schema.output import Segment, data, text
from aibi.core.store.manifest import Manifest
from aibi.core.store.sources import Parsed, canonical_string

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
    rows: Callable[[str], Parsed] | None = None
    """A table's source as it was read, by the table's id, its columns in the manifest's order; also
    asked only where the answer matters. ``None`` where it cannot be read."""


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


def beside(before: Mapping[str, Traits], after: Mapping[str, Traits]) -> dict[str, list[str]]:
    """By the id of a table that has its rows and is not known to be where it was: the tables of its
    name that are new, or not known, and whose rows the release had not. Each may be that table as
    it is now, and the one with its rows a copy of the old ones: an update beside a backup."""
    same = known(before, after)
    held = {each.rows for each in before.values()} - {None}
    others: dict[str | None, list[str]] = {}
    for table, each in after.items():
        if not same.get(table) and each.rows not in held:
            others.setdefault(each.name, []).append(table)
    return {
        table: others[was.name]
        for table, was in before.items()
        if was.name is not None
        and was.name in others
        and table in after
        and was.rows is not None
        and was.rows == after[table].rows
        and (was.place is None or was.place != after[table].place)
    }


def settled(before: Mapping[str, Traits], after: Mapping[str, Traits]) -> dict[str, bool]:
    """``known``, but for a table whose rows alone tell it, where the release had others with these
    rows and there are not as many with them now, of its name or of any; for one whose rows have
    changed and come under an id that had others; and for one that is ``beside`` another."""
    found = known(before, after)
    copies = beside(before, after)
    alone = known(_without_rows(before), _without_rows(after))
    sides = (before.values(), after.values())
    had, have = (Counter(each.rows for each in side) for side in sides)
    called, call = (Counter((each.name, each.rows) for each in side) for side in sides)

    def all_there(was: Traits) -> bool:
        named = called[was.name, was.rows]
        return had[was.rows] <= have[was.rows] and (named == 1 or named <= call[was.name, was.rows])

    came = {
        each.rows
        for table, each in after.items()
        if table not in before or before[table].rows != each.rows
    } - {None}

    def stays(table: str) -> bool:
        was = before[table]
        if table in copies:
            return False
        if was.rows != after[table].rows and was.rows in came:
            return False
        return alone[table] or all_there(was)

    return {table: same and stays(table) for table, same in found.items()}


def _without_rows(side: Mapping[str, Traits]) -> dict[str, Traits]:
    return {table: replace(each, rows=None) for table, each in side.items()}


Column = tuple[str, str]
"""A source column's header and its id."""


def elsewhere(before: Mapping[str, Traits], after: Mapping[str, Traits]) -> dict[str, list[str]]:
    """By the id of a table that is gone: the tables that have its rows now and had not before. It
    is one of these, under another name or as one more of a name, or they are copies of it."""
    came: dict[tuple[str, ...], list[str]] = {}
    for table, each in after.items():
        if each.rows is not None and (table not in before or before[table].rows != each.rows):
            came.setdefault(each.rows, []).append(table)
    return {
        table: came[was.rows]
        for table, was in before.items()
        if table not in after and was.rows is not None and was.rows in came
    }


def columns_settled(before: Sequence[Column], after: Sequence[Column]) -> dict[str, bool]:
    """Of each id that both lists of a table's source columns have, whether it is known to be of the
    same column, where the table is known to be the same."""
    were, are = (Counter(header for header, _ in side) for side in (before, after))
    in_order = [header for header, _ in before if header in are] == [
        header for header, _ in after if header in were
    ]
    now = {column: header for header, column in after}
    return {
        column: now[column] == header and (were[header] == are[header] == 1 or in_order)
        for header, column in before
        if column in now
    }


def columns_elsewhere(before: Sequence[Column], after: Sequence[Column]) -> list[str]:
    """The columns that have a header that the table had not, or an id that it had not. One that is
    gone may be one of these, under another header."""
    headers, ids = {header for header, _ in before}, {column for _, column in before}
    return [column for header, column in after if header not in headers or column not in ids]


@dataclass(frozen=True)
class Told:
    """What the values of a table's columns tell."""

    kept: bool
    """Whether its rows are as they were: the headers that both have, of which there is one at
    least, stand over the same values in the same order."""
    holders: Mapping[str, list[str]]
    """By the id of a column that had a value: the columns that have, cell by cell, the values that
    it had, but for others that had them as well."""


Cells = Mapping[Column, tuple[bytes, bool]]
"""By column, what its cells are known by, one for equal ones, and whether any holds a value."""


def cells(columns: Sequence[Column], source: Parsed) -> Cells:
    """The cells of each of a table's columns: each as the string that missing codes are matched
    against, so that a workbook's compare with a text file's."""
    found: dict[Column, tuple[bytes, bool]] = {}
    for at, column in enumerate(columns):
        digest, some = hashlib.sha256(), False
        for row in source.rows:
            cell = canonical_string(row[at])
            some = some or bool(cell)
            written = b"" if cell is None else cell.encode("utf-8", "surrogatepass")
            digest.update(b"-" if cell is None else b"%d:" % len(written))
            digest.update(written)
        found[column] = digest.digest(), some
    return found


def told_by_values(old: Cells, new: Cells, columns: Sequence[str]) -> Told:
    """What the values tell of ``columns``, ids of the table's columns in ``old``."""
    shared = {header for header, _ in old} & {header for header, _ in new}

    def under(side: Cells) -> dict[str, list[bytes]]:
        found: dict[str, list[bytes]] = {}
        for (header, _), (known_by, _) in side.items():
            if header in shared:
                found.setdefault(header, []).append(known_by)
        return found

    had = {column: known_by for (_, column), (known_by, _) in old.items()}
    valued = {column for (_, column), (_, some) in old.items() if some}
    have: dict[bytes, list[str]] = {}
    for (_, column), (known_by, _) in new.items():
        have.setdefault(known_by, []).append(column)
    return Told(
        kept=bool(shared) and under(old) == under(new),
        holders={
            column: [
                each
                for each in have.get(had[column], ())
                if each == column or had.get(each) != had[column]
            ]
            for column in columns
            if column in valued
        },
    )


def where(table: TableDescriptor, each: Traits) -> list[Segment]:
    """Where a table is in its source, in words."""
    came = source_of(table)
    at = each.place or (table.id if came is None else came.original_name,)
    found: list[Segment] = [data(at[0])]
    for sheet in at[1:]:
        found += [text(", sheet "), data(sheet)]
    return found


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


__all__ = [
    "Came",
    "Cells",
    "Column",
    "Held",
    "Place",
    "Told",
    "Traits",
    "beside",
    "cells",
    "columns_elsewhere",
    "columns_settled",
    "known",
    "name_of",
    "settled",
    "source_of",
    "told_by_values",
    "traits",
    "where",
]
