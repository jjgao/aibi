"""What an operator set that a re-import would give to another table or column (SPEC §12.3, D476).

A re-import carries what is set on a table or a column by its id (D239), and an id can pass to
another one (``identity``). What an operator said of the one is then said of the other, and the one
it was said of comes without it: an ``identifier`` asserted on a column of postcodes goes to another
column, and the postcodes are served.

An id that both releases have and that is not known to be of the same table or column has *moved*
(``identity.settled``, ``columns_settled``; a column of a table that has moved is judged by its
header alone, and goes with its table); or it is of a column with the same header and other values,
while its own are under one that is new. ``moves`` finds the moved ids that something set is about
(``curated``, which says what is set, and about what), and those whose holder has the name, or the
header, of an id that is **gone** and that something set was about: that one may be it.

What is set on an id that is gone is lost, and what it hid can be served, now or later, under any
other name. So **nothing that hides leaves with its id unless the request says so**: a setting that
hides is asked for at the id that is gone, of the table or of the column, whatever the source has
now. That is D472's rule for ``withhold_under_k``, which ``protection`` holds, since what shows a
withheld table's rows is asked for there too. Everything hides but a short, closed list
(``curated.ALIKE``). A relationship hides the columns at both its ends, and goes with either. The
values and the rows decide nothing here. They only say, where they can, where the column or the
table is now.

What is on that list would be lost as well, and is asked for by evidence, where it may be there
under another id:

- a table whose rows come, as they were, under an id that had not got them (``identity.elsewhere``):
  it has been given another name;
- a column that no moved one has the header of. Where another column has the values that it had, it
  is that; where none has and the rows are as they were, it is not there; and else it may be any
  that is new (``_by_values``, ``identity.told_by_values``).

``same`` cannot say so. ``gives_up.settings`` names such an id: whatever is set on it, or names it,
is left behind, and of a table whatever is set on its columns. A ``/label`` does not count, since
it hides nothing. A relationship, a coverage or an endpoint is answered for by the table or the
column that it names.

``unanswered`` is why a request may not publish so. ``same`` says of moved ids that they are of the
same table or column still, and the curation is carried as it always is. A ``withhold_under_k`` is
asked for where its id went to a table that is not ``known`` to be the one it was on, but not where
the release withheld every table of the name that the holder has: whichever of them it is had it,
and what is new is hidden and not shown. ``gives_up.tables`` may name such an id: that answers for
its ``withhold_under_k`` alone, and shows no table's rows, which D472 asks for by the id of the
table that would (``protection``). Nobody has to say what is not true: where the tables are not the
same, the source says so, by the names in it, and each refusal says how. ``same`` and
``gives_up.settings`` are of one release, which each refusal names and the request gives as
``expected``; and ``same`` of one source, whose digest the refusal names as ``read`` (D488).

What is set on what is there still, and does not hold with the new data, is ``keeping``'s to ask
for (D482). What is not seen here: a column or a table that is there still under its id, while its
values, or a copy of them, come under another; content that changes under an unchanged name or
header; proposals that are open, which name an id until they are accepted; and an id in a pack's
extension.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from aibi.core.engine.data import withheld_tables
from aibi.core.schema.descriptors import Descriptor, TableDescriptor
from aibi.core.schema.jsonio import escape_token
from aibi.core.schema.operator import ALL, STALE, GivesUp
from aibi.core.schema.output import Segment, data, text
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.curated import KEY, KINDS, Set, set_in
from aibi.core.store.identity import (
    Cells,
    Column,
    Held,
    Place,
    Told,
    Traits,
    beside,
    cells,
    columns_elsewhere,
    columns_settled,
    elsewhere,
    known,
    settled,
    told_by_values,
    traits,
    where,
)
from aibi.core.store.statistics import identifiers
from aibi.core.store.tombstones import Tombstone

_LISTED = 5
"""How many of the things set a refusal lists; it says how many more there are."""


@dataclass
class Moved:
    """A moved id, with what is set that would go with it, and what would go with ids that are gone
    and may be it."""

    carried: list[Set] = field(default_factory=list[Set])
    lost: list[Set] = field(default_factory=list[Set])

    @property
    def withheld(self) -> bool:
        return any(each.withholds for each in self.carried)

    def left(self, given_up: bool) -> bool:
        """Whether anything of it is unanswered where the request gives up its setting, or not."""
        return bool(self.lost) or any(not (each.withholds and given_up) for each in self.carried)


@dataclass
class Gone:
    """A table or a column that is gone, with what would be lost with it."""

    under: list[str]
    """The ids, of tables and of columns, that it may be under."""
    found: bool
    """Whether each of them has its rows, or its values, as they were."""
    lost: list[Set] = field(default_factory=list[Set])
    bared: set[str] = field(default_factory=set[str])
    """The columns that are there, and were identifiers by what is lost alone."""


# --- What moves ----------------------------------------------------------------------------------


Headers = Mapping[str, Sequence[Column]]
"""The source columns of each table, by its id, in the order of the source."""


@dataclass(frozen=True)
class Moves:
    """The moved ids that something set is about, with what a refusal says of each."""

    asked: Mapping[str, Moved]
    gone: Mapping[str, Gone]
    """By the id of a table or a column that is gone and may be there under another id."""
    taken: Mapping[str, list[str]]
    """By the id of a column whose header is there over other values: the ids that its own are
    under."""
    was: Mapping[str, Traits]
    now: Mapping[str, Traits]
    before: Mapping[str, TableDescriptor]
    built: Mapping[str, TableDescriptor]
    headers: tuple[Headers, Headers]
    release: str
    """The manifest of the release that is replaced, of which the answers are."""

    def withheld(self, same: Iterable[str]) -> frozenset[str]:
        """The moved tables whose ``withhold_under_k`` ``gives_up`` may name: one that is said to be
        the same keeps its setting."""
        said = set(same)
        return frozenset(
            each for each, moved in self.asked.items() if moved.withheld and each not in said
        )


def passing(
    was: Mapping[str, Traits], now: Mapping[str, Traits], headers: tuple[Headers, Headers]
) -> tuple[set[str], dict[str, list[str]], dict[str, list[str]]]:
    """The ids of tables and columns that both releases have and that have moved; for each id that
    is gone, those of them whose holders have the name, or the header, that it had; and for each
    table that is gone and whose rows are there, the ids that they come under."""
    under_others = elsewhere(was, now)
    moved = {table for table, same in settled(was, now).items() if not same}
    named: dict[str | None, list[str]] = {}
    for table in sorted(moved):
        named.setdefault(now[table].name, []).append(table)
    gone = {
        table: named.get(each.name, [])
        for table, each in was.items()
        if table not in now and table not in under_others and each.name is not None
    }
    for table in headers[0].keys() & headers[1].keys():
        old, new = (side[table] for side in headers)
        same = columns_settled(old, new)
        others = {column for column, known in same.items() if not known}
        moved |= {f"{table}.{column}" for column in others}
        under: dict[str, list[str]] = {}
        for header, column in new:
            if column in others:
                under.setdefault(header, []).append(f"{table}.{column}")
        gone |= {
            f"{table}.{column}": under.get(header, [])
            for header, column in old
            if column not in same
        }
    return moved, gone, under_others


def _headers(held: Held) -> dict[str, list[Column]]:
    return {
        table.id: [(column.name, column.id) for column in table.columns]
        for table in held.manifest.tables
    }


def moves(
    before: Held,
    built: Held,
    places: Mapping[str, Place],
    tombstones: Sequence[Tombstone],
    imported: Sequence[Descriptor],
    same: Collection[str] = (),
) -> Moves:
    """The moved ids that something set in the release ``before`` is about, by id. ``same``, what
    the request says of them, decides nothing but in which words a refusal says where what is gone
    may be."""
    was, now = traits(before), traits(built, places)
    tables = [
        {item.id: item for item in side.descriptors if isinstance(item, TableDescriptor)}
        for side in (before, built)
    ]
    headers = (_headers(before), _headers(built))
    moved, gone, others = passing(was, now, headers)
    held = known(was, now)
    # Where the release withheld every table of a name, the setting is of whichever this is.
    hid = withheld_tables(before.descriptors, under_k=True)
    shown = {each.name for table, each in was.items() if table not in hid}

    def stays(flag: Set) -> bool:
        [table] = flag.about
        name = was[table].name
        every = name is not None and name not in shown
        return bool(held.get(table)) or (table in now and every and name == now[table].name)

    found = [
        each
        for each in set_in(before.descriptors, tombstones, imported)
        if not (each.withholds and stays(each))
    ]
    lost = {*(was.keys() - now.keys()), *(each for each in gone if "." in each)}
    hidden = {name for each in found if each.hides for name in each.about & lost}
    named = {name for each in found if not each.withholds for name in each.about}
    values = _Values((before, built), headers)
    columns, taken = _by_values(values, headers, gone, named, hidden)
    under = {**{table: (ids, True) for table, ids in others.items()}, **columns}
    under |= _anywhere(values, was, now, headers, hidden - under.keys(), same)
    marked = [_identifiers(side.descriptors) for side in (before, built)]
    bared = {each for each in marked[0] - marked[1] if each.partition(".")[0] in now} - lost
    moved |= taken.keys()
    asked: dict[str, Moved] = {}
    left: dict[str, Gone] = {}
    for each in found:
        for name in sorted(each.about & moved):
            asked.setdefault(name, Moved()).carried.append(each)
        if each.withholds:
            continue  # Of a table that is gone it is D472's to ask for, which always does.
        # What is asked for at an id that is gone is not asked for at one that may be it.
        ids = each.about & gone.keys() - hidden
        for name in sorted({other for one in ids for other in gone[one]} - each.about):
            asked.setdefault(name, Moved()).lost.append(each)
        # A label hides nothing.
        if each.at.partition("/")[2] != "label":
            for name in sorted(each.about & under.keys()):
                one = left.setdefault(name, Gone(*under[name]))
                one.lost.append(each)
                one.bared |= each.about & bared
    return Moves(asked, left, taken, was, now, tables[0], tables[1], headers, before.manifest.hash)


def _identifiers(descriptors: Sequence[Descriptor]) -> set[str]:
    """The identifier columns of a release, by id."""
    found = identifiers(descriptors)
    return {f"{table}.{column}" for table, columns in found.items() for column in columns}


def _fresh(
    was: Mapping[str, Traits],
    now: Mapping[str, Traits],
    headers: tuple[Headers, Headers],
    same: Collection[str],
) -> dict[str, list[str]]:
    """What the release built has that the one replaced had not, as far as is known, by its table:
    the columns that are new of one that is known to be the same, or that the request says is; and
    of any other the table itself. What is gone may be under any of them."""
    stayed = settled(was, now)
    found: dict[str, list[str]] = {}
    for table in sorted(now):
        if not stayed.get(table) and table not in same:
            found[table] = [table]
        elif table in headers[0] and table in headers[1]:
            columns = columns_elsewhere(*(side[table] for side in headers))
            found |= {table: [f"{table}.{column}" for column in columns]} if columns else {}
    return found


def _ids(table: str, columns: Sequence[Column]) -> list[Column]:
    return [(header, f"{table}.{column}") for header, column in columns]


class _Values:
    """The values of the columns of two releases: the source of each table is read when they are
    first asked for, and never again."""

    def __init__(self, sides: tuple[Held, Held], headers: tuple[Headers, Headers]) -> None:
        self.sides, self.headers = sides, headers
        self.read: tuple[dict[str, Cells], dict[str, Cells]] = ({}, {})

    def of(self, side: Literal[0, 1], table: str) -> Cells | None:
        """What a table has in one of the releases; ``None`` where either cannot be read."""
        rows = self.sides[side].rows
        if rows is None or self.sides[1 - side].rows is None:
            return None
        if table not in self.read[side]:
            columns = _ids(table, self.headers[side].get(table, ()))
            self.read[side][table] = cells(columns, rows(table))
        return self.read[side][table]


def _anywhere(
    values: _Values,
    was: Mapping[str, Traits],
    now: Mapping[str, Traits],
    headers: tuple[Headers, Headers],
    hidden: Collection[str],
    same: Collection[str],
) -> dict[str, tuple[list[str], bool]]:
    """Where each table and column that is gone and hid something may be, for the refusal alone: a
    column under those of other tables that have, cell by cell, the values that it had; and where
    none has, or of a table, under whatever is new, of its own table first."""
    under: dict[str, tuple[list[str], bool]] = {}
    fresh = _fresh(was, now, headers, same) if hidden else {}
    # An id that both have, now of rows that the release had, is of nothing that is new.
    had = {each.rows for each in was.values()}
    new = {
        table: ids
        for table, ids in fresh.items()
        if ids != [table] or table not in was or now[table].rows not in had
    }
    of: dict[str, list[str]] = {}
    for name in sorted(hidden):
        of.setdefault(name.partition(".")[0], []).append(name)
    for table, names in of.items():
        columns = [each for each in names if "." in each]
        holders: dict[str, list[str]] = {}
        for other, ids in fresh.items() if columns else ():
            old, there = values.of(0, table), values.of(1, other)
            if old is None or there is None:
                break
            for column, found in told_by_values(old, there, columns).holders.items():
                found = [each for each in found if each in ids or ids == [other]]
                holders.setdefault(column, []).extend(found)
        maybe = [*new.get(table, ()), *(e for t, ids in new.items() if t != table for e in ids)]
        for name in names:
            found = holders.get(name)
            under[name] = (found, True) if found else (maybe, False)
    return under


def _by_values(
    values: _Values,
    headers: tuple[Headers, Headers],
    gone: Mapping[str, Sequence[str]],
    named: Collection[str],
    hidden: Collection[str],
) -> tuple[dict[str, tuple[list[str], bool]], dict[str, list[str]]]:
    """What the values tell of the columns that something set names (``named``): where one that is
    gone may be, unless a moved one has its header and nothing hid it (``hidden``); and of one that
    is there over other values, while its own are under a header that is new, the ids that they are
    under.

    One that is gone is under those that have its values. Where none has, and its table's rows are
    as they were, it is not there; where the rows are others, or it had no value, or none can be
    read, it may be any column that is new. The sources are read again only for a table that has
    such a column."""
    under: dict[str, tuple[list[str], bool]] = {}
    taken: dict[str, list[str]] = {}
    for table in sorted(headers[0].keys() & headers[1].keys()):
        old, new = (_ids(table, side[table]) for side in headers)
        fresh = columns_elsewhere(old, new)
        new_ids = {*fresh}
        asks = [
            column
            for _, column in old
            if column in named and (column in hidden or not gone.get(column))
            if column in gone or fresh
        ]
        told = Told(False, {})
        if asks:
            had, have = values.of(0, table), values.of(1, table)
            if had is not None and have is not None:
                told = told_by_values(had, have, asks)
        for column in asks:
            holders = told.holders.get(column)
            if column in gone:
                if holders:
                    under[column] = holders, True
                elif column not in hidden and fresh and (holders is None or not told.kept):
                    under[column] = fresh, False
            elif holders and column not in holders and (others := new_ids & {*holders}):
                taken[column] = sorted(others)
    return under, taken


def unanswered(
    found: Moves,
    same: Sequence[str],
    given: GivesUp,
    lost: Collection[str] = (),
    stands: Collection[str] = (),
    read: str = "",
    stale: bool = False,
) -> list[Refusal]:
    """Why a request that says ``same`` and gives up ``given`` may not publish: each moved id that
    ``same`` does not answer for, each that is gone and that ``gives_up.settings`` does not, and
    each id of either that it is not asked for. ``lost`` are the ids that ``keeping`` asks for, and
    ``stands`` those whose settings the release that was built has. ``read`` is the digest of the
    source, and ``stale`` whether the request was of another, which each question says first."""
    said, given_up = set(same), set(given.tables)
    told = [text(STALE)] if stale else []
    left = {each for each, ended in given.settings.items() if ALL in ended}
    refusals = [
        Refusal(
            code=RefusalCode.INVALID_VALUE,
            path=f"/same/{index}",
            message=[
                text("The re-import does not ask whether this id is of the same table or column: "),
                data(each),
                text(f". Name only what it asks for. {_NOTHING}"),
            ],
        )
        for index, each in enumerate(same)
        if each not in found.asked
    ]
    refusals += unasked(given, {*found.gone, *lost}, stands)
    open_: set[str] = set()
    for each, moved in sorted(found.asked.items()):
        if each not in said and moved.left(each in given_up):
            open_.add(each)
            if each in given_up:
                moved = Moved([one for one in moved.carried if not one.withholds], moved.lost)
            message = _column(each, moved, found) if "." in each else _table(each, moved, found)
            refusals.append(
                Refusal(
                    code=RefusalCode.CURATION_MOVED,
                    path=f"/descriptors/{each}",
                    message=[*told, *message],
                    alternatives=[text(SAME), text(READ), data(read)],
                )
            )
    refusals += [
        Refusal(
            code=RefusalCode.CURATION_MOVED,
            path=f"/descriptors/{each}",
            message=told + (_renamed_column(each, found) if "." in each else _renamed(each, found)),
            alternatives=[text(SETTINGS), data(ALL)],
        )
        for each in sorted(found.gone.keys() - left)
        # Of a table that is asked for, the columns are asked for once that is answered.
        if each.partition(".")[0] not in open_
    ]
    return refusals


def unasked(given: GivesUp, asked: Collection[str], stands: Collection[str] = ()) -> list[Refusal]:
    """The refusals of what is given up of ids not ``asked`` for, whether it ``stands`` or not."""
    return [
        Refusal(
            code=RefusalCode.INVALID_VALUE,
            path=f"/gives_up/settings/{escape_token(each)}",
            message=[
                text(
                    "The release holds with what is set on this id, so leave it out: "
                    if each in stands
                    else "The re-import does not ask whether what is set on this id ends: "
                ),
                data(each),
                text(f". Name only what it asks for. {_NOTHING}"),
            ],
        )
        for each in given.settings
        if each not in asked
    ]


# --- What a refusal says -------------------------------------------------------------------------

SAME, READ = "same", "read"
SETTINGS = "gives_up.settings"
"""The members of a request that answer a refusal, as its ``alternatives`` name them."""
_NOTHING = "Nothing was published"
_KEEP = (
    "To keep it where it is, send the tables that the latest release has, each under the name and "
    "at the place it had, and change no more than one of a name in one re-import. Give every other "
    "table a name of its own, whose id the latest release does not have: it comes without anything "
    "set here. "
)


_IN_SAME = " in same, with read as alternatives does, since it is of this source alone"
_ALONE = (
    "What is set stays with that id alone then: the same values, where they come under another id "
    "too, are shown as the importer reads them. "
)
"""What ``same`` leaves open, which hides nothing but at the ids that it names."""


_SHOWN: Mapping[str, Segment] = {
    "column": text("the values of a column that were not listed, or were read in another way"),
    "table": text("the table's rows counted, and joined to others, as the importer reads it"),
    "relationship": text("counts over tables that were not joined, or were joined in another way"),
    "coverage": text("a missing record counted as none, or as not known, where it was not"),
    "endpoint": text("an endpoint as the importer reads it"),
    "words": text("a definition as the importer gives it"),
}
"""By the kind of what something is set on, what can be shown once it is left behind."""


def _table(table: str, moved: Moved, found: Moves) -> list[Segment]:
    was, now = found.was[table], found.now[table]
    many = [sum(each.name == was.name for each in side.values()) for side in (found.was, found.now)]
    at, there = where(found.before[table], was), where(found.built[table], now)
    message = [
        text("In the release this replaces, the id "),
        data(table),
        text(" is of the table "),
        *at,
        *(
            [text(", and here it would be of other rows from there. ")]
            if at == there
            else [text(", and here it would be of "), *there, text(". ")]
        ),
    ]
    others = beside(found.was, found.now).get(table)
    if others:
        message += [
            text("Its rows are as they were, and "),
            *where(found.built[others[0]], found.now[others[0]]),
            text(
                " has that name and other rows, and is not known: the one may be a copy of the old "
                "rows, and the other the table as it is now. If so, leave that copy out. "
            ),
        ]
    elif was.name is not None and was.name == now.name and was.rows == now.rows:
        message.append(
            text(
                "Other tables of that name had the same rows, and fewer have them now, so it is "
                "not known which of them this is. "
            )
        )
    elif was.name is not None and was.name == now.name and max(many) > 1:
        message += [
            text("That release has "),
            data(str(many[0])),
            text(" of the name "),
            data(was.name),
            text(" and this source "),
            data(str(many[1])),
            text(", and neither the rows nor the place tells that it is the same one. "),
        ]
    elif was.name is not None and was.name == now.name and was.kind == now.kind:
        holder = next(
            each
            for each, now_ in found.now.items()
            if now_.rows == was.rows and (each not in found.was or found.was[each].rows != was.rows)
        )
        message += [
            text("The rows that it had come from "),
            *where(found.built[holder], found.now[holder]),
            text(" here, which would have the id "),
            data(holder),
            text(", so which of the two is the table is not known. "),
        ]
    else:
        message.append(text("Nothing tells that it is the same table. "))
    message += _what(moved)
    message.append(text(_KEEP))
    if moved.withheld:
        message += [
            text("To let the setting withhold_under_k alone go to the other table, name "),
            data(table),
            text(" in gives_up.tables. "),
        ]
    message += [text("If it is the same table, name "), data(table), text(_IN_SAME)]
    return [*message, *_bound(found), text(_ALONE), text(_NOTHING)]


def _bound(found: Moves) -> list[Segment]:
    """The rest of an answer, which release it is of: the last thing from data that a refusal has,
    by which the CLI finds it."""
    return [text(", and as expected "), data(found.release), text(". ")]


def _renamed(table: str, found: Moves) -> list[Segment]:
    gone = found.gone[table]
    said = [
        text("The release this replaces has the table "),
        data(table),
        text(", from "),
        *where(found.before[table], found.was[table]),
        text(", and the re-import has none of that id. "),
    ]
    if gone.found:
        under = gone.under[0]
        said += [
            text("The same rows come from "),
            *where(found.built[under], found.now[under]),
            text(", which would have the id "),
            data(under),
            text(". "),
        ]
    else:
        said += _maybe(table, gone, found)
    return [
        *said,
        text("What is set on it or its columns, or names them, would be left behind: "),
        *_list(gone.lost),
        *_bared(gone),
        text(_KEEP),
        *_leave(table, gone, found),
        text(_NOTHING),
    ]


def _renamed_column(column: str, found: Moves) -> list[Segment]:
    gone = found.gone[column]
    table, _, name = column.partition(".")
    was = next(header for header, each in found.headers[0][table] if each == name)
    return [
        text("In the release this replaces, the id "),
        data(column),
        text(" is of the column "),
        *_header(was),
        text(", and the re-import has none of that id. "),
        *(
            [
                text("The values that it had come under "),
                *_places(gone.under, table, found),
                text(". "),
            ]
            if gone.found
            else _maybe(table, gone, found)
        ),
        text("What is set on it, or names it, would be left behind: "),
        *_list(gone.lost),
        *_bared(gone),
        text(
            "To keep it where it is, send the columns that the latest release has, each under the "
            "header it had. "
        ),
        *_leave(column, gone, found),
        text(_NOTHING),
    ]


def _maybe(table: str, gone: Gone, found: Moves) -> list[Segment]:
    """Where what is gone may be, for all that is known."""
    if not gone.under:
        return [text("The source has no table or column that is new. ")]
    return [
        text("It may be there under what the latest release had not: "),
        *_places(gone.under, table, found),
        text(". "),
    ]


def _bared(gone: Gone) -> list[Segment]:
    """The columns that are there and would be identifiers no more."""
    if not gone.bared:
        return []
    return [
        text("By that alone these columns, which are there, are identifiers, and not listed: "),
        *_some([[data(each)] for each in sorted(gone.bared)]),
        text(". "),
    ]


def _leave(identifier: str, gone: Gone, found: Moves) -> list[Segment]:
    """How it is published without what is set, and what can be shown then."""
    kinds = {"words" if each.at.endswith("/definition") else _kind(each.at) for each in gone.lost}
    # A key, a relationship and a coverage make identifiers of the columns that they name.
    kinds |= {
        "column"
        for each in gone.lost
        if not each.removed
        if each.at.endswith(KEY) or _kind(each.at) in ("relationship", "coverage")
    }
    shown = [[each] for kind, each in _SHOWN.items() if kind in kinds]
    return [
        text("To publish without what is set, name "),
        data(identifier),
        text(f" in {SETTINGS} with {ALL}"),
        *_bound(found),
        text("What can be shown then, wherever it is now or comes back later, under any name: "),
        *_parted(shown, "; "),
        text(". "),
    ]


def _kind(at: str) -> str:
    """The kind of the descriptor that something is set on."""
    prefix, colon, _ = (identifier := at.partition("/")[0]).partition(":")
    return KINDS[prefix] if colon else "column" if "." in identifier else "table"


def _column(column: str, moved: Moved, found: Moves) -> list[Segment]:
    table, _, name = column.partition(".")
    was, now = (
        next(header for header, each in side[table] if each == name) for side in found.headers
    )
    message = [
        text("In the release this replaces, the id "),
        data(column),
        text(" is of the column "),
        *_header(was),
        text(", and here it would be of "),
        *_one(now),
        text(". "),
        *_why(column, was == now, found),
        *_what(moved),
        text(
            "To keep it where it is, send the columns that the latest release has, each under the "
            "header and in the order it had, with an empty one for one that is gone, and give "
            "every other column a header of its own, whose id the latest release does not have: it "
            "comes without anything set here. If it is the same column, name "
        ),
        data(column),
        text(_IN_SAME),
        *_bound(found),
        text(_ALONE),
        text(_NOTHING),
    ]
    return message


def _why(column: str, one_header: bool, found: Moves) -> list[Segment]:
    if column in found.taken:
        return [
            text("The values that it had come under "),
            *_places(found.taken[column], column.partition(".")[0], found),
            text(" here, so which of them is the column is not known. "),
        ]
    if one_header:
        return [
            text(
                "Columns of one header are told apart by their order alone, and their number or "
                "their order among the columns that both have is another. "
            )
        ]
    return [text("Nothing tells that it is the same column. ")]


def _places(ids: Sequence[str], table: str, found: Moves) -> list[Segment]:
    """Tables, and columns by their headers, those of other tables than ``table`` with where these
    are: the first of them, and how many more there are."""

    def one(each: str) -> list[Segment]:
        owner, _, name = each.partition(".")
        at = where(found.built[owner], found.now[owner])
        if not name:
            return at
        header = next(header for header, column in found.headers[1][owner] if column == name)
        return [*_one(header), *([] if owner == table else [text(" of "), *at])]

    return _some([one(each) for each in ids[:_LISTED]], len(ids))


def _some(items: Sequence[Sequence[Segment]], count: int | None = None) -> list[Segment]:
    """The first of ``items``, and how many more there are of ``count``."""
    more = (len(items) if count is None else count) - _LISTED
    rest = [text(" and "), data(str(more)), text(" more")] if more > 0 else []
    return [*_parted(items[:_LISTED], ", "), *rest]


def _parted(items: Sequence[Sequence[Segment]], between: str) -> list[Segment]:
    return [
        part
        for index, each in enumerate(items)
        for part in (*([text(between)] if index else ()), *each)
    ]


def _header(header: str) -> list[Segment]:
    return [data(header)] if header else [text("without a header")]


def _one(header: str) -> list[Segment]:
    return [data(header)] if header else [text("one without a header")]


def _what(moved: Moved) -> list[Segment]:
    """What is set, in words: the first of each list, and how many more there are."""
    found: list[Segment] = []
    if moved.carried:
        found += [text("What is set on it would go with the id: "), *_list(moved.carried)]
    if moved.lost:
        found += [
            text("What is set on what had this one's name and is gone would be lost: "),
            *_list(moved.lost),
        ]
    return found


def _list(each: Sequence[Set]) -> list[Segment]:
    """What is set, by its place; a relationship, a coverage or an endpoint once, by its id."""
    names: dict[str, bool] = {}
    for one in each:
        identifier = one.at.partition("/")[0]
        name = identifier if ":" in identifier else one.at
        names[name] = names.get(name, True) and one.removed
    items = [
        [data(name), *([text(" (removed)")] if removed else ())] for name, removed in names.items()
    ]
    return [*_some(items), text(". ")]


__all__ = [
    "SAME",
    "SETTINGS",
    "Gone",
    "Moved",
    "Moves",
    "Set",
    "moves",
    "passing",
    "set_in",
    "unanswered",
    "unasked",
]
