"""What a re-import would lose of what keeps small counts hidden, and what it would replace
(SPEC §12.3, D472).

Three declarations of a release keep small counts hidden (§8.4): a table's ``withhold_under_k``
(D451), the dataset's ``min_cell_count``, and its ``allow_row_ids`` where that is ``false``. A
re-import can lose each: a table that comes under another name is a table of another id, without
the flag, and a pack's importer that infers the dataset's ``disclosure`` replaces it (D239). An
import after every release was withdrawn starts without all of them (D237).

The flag is carried by id, and an id can pass to another table (``identity``), so that the rows it
hid come under an id that nobody flagged. A flagged id is accounted for only where its table is
known to be the same and is withheld still. Where one is not, ``_shown_now`` names each table of the
release built that is not withheld, but for one that the release replaced showed already: known to
be the same as an unflagged one, or with the rows of one. That takes in an ordinary new table, since
nothing tells which has the rows. Whatever else holds, a table that is not withheld and was read
from the same bytes as a withheld one, as this was or as it is now, is named, under any name, unless
they were shown already, or it is known to be the same as one that was shown and had the withheld
one's rows before too, as a pack's equal tables have, and there were any: two tables without a row
are no copies of one another. A table that is withheld from this release on hid nothing before, and
has no copies here. And a withheld table whose rows are there as they were is at home only where its
place is too: elsewhere, or where no place is recorded, each table of its name that is new or not
known is named, since it may be that table as it is now, beside a copy of its old rows
(``identity.beside``, D476). Nothing compares the content of a table whose name is what it was, nor
finds a copy that differs: with a row more, with other line ends or in another format it is a new
table like any other.

``lost`` is the one rule of what is lost, from ``changes.disclosure_between`` (D468) of the release
replaced and the release *built*, after the carry and the gate. It reads the flag whether or not a
*k* is in effect, since one can be set later, and whoever set it, a pack included. A flag that is
new, a higher ``min_cell_count`` and row ids that are no longer allowed are no loss. An identifier
column that is one no more is none here either: the re-import's changes list it.

``unsaid`` holds what is lost to what the request gives up (``GivesUp``): each loss that is not
named is ``PROTECTION_LOST``, at the place of the field in the release replaced, and each name that
loses nothing is ``INVALID_VALUE``, at its place in the request. ``impossible`` finds, from the
release replaced alone, the names that can lose nothing whatever is read, so that such a request is
refused before its source is. A lost table's refusal first says the name under which its source
keeps the table: a copy that a browser saved as ``patients (1).csv`` is the usual cause, and naming
the table instead would publish its rows without the flag. A name is a table's ``/label`` inference
throughout, which is what a re-import matches by, never its label.

``replaced`` reads what a re-import would replace, for whoever is to send one: the release, the
``name`` that keeps the dataset's label and name, both settings, the importers that the entries
name, and each table with the name its source had. It is read under one pin, taken while the
release is the latest, so all of it is of one release. It gives no row and no count of one.
"""

from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Self

from pydantic import JsonValue, TypeAdapter, ValidationError

from aibi.core.engine.data import dataset_disclosure, withheld_tables
from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CurationStatus,
    DatasetDescriptor,
    Descriptor,
    Label,
    TableDescriptor,
)
from aibi.core.schema.limits import IMPORTERS, MAX_REPLACED_IMPORTERS
from aibi.core.schema.operator import DisclosureChange, GivesUp, HeldText, ReplacedTable
from aibi.core.schema.output import Segment, data, text
from aibi.core.schema.refusals import (
    Limit,
    Refusal,
    RefusalCode,
    holds_secret,
    holds_token_of,
)
from aibi.core.store.changes import disclosure_between
from aibi.core.store.identity import (
    Came,
    Held,
    Place,
    Traits,
    beside,
    known,
    name_of,
    source_of,
    traits,
    where,
)
from aibi.core.store.store import Store, StoreRefused
from aibi.core.store.tombstones import Tombstone

_LABEL: TypeAdapter[str] = TypeAdapter(Label)
_FLAG = "withhold_under_k"
_NOTHING = "Nothing was published"


@dataclass(frozen=True)
class Lost:
    """What a release loses of what the one it replaces declares."""

    tables: tuple[str, ...]
    """Those that declared ``withhold_under_k`` and are gone or no longer declare it, by id."""
    min_cell_count: bool
    allow_row_ids: bool

    @property
    def disclosure(self) -> bool:
        """Whether one of the dataset's two settings is lost, which a request gives up together."""
        return self.min_cell_count or self.allow_row_ids


def lost(change: DisclosureChange) -> Lost:
    """What ``change``, from the release replaced to the one built, loses."""
    k, rows = change.min_cell_count, change.allow_row_ids
    return Lost(
        tables=tuple(change.withheld.off),
        min_cell_count=k.before is not None and (k.after is None or k.after < k.before),
        allow_row_ids=rows.after and not rows.before,
    )


def _refusal(code: RefusalCode, path: str, *message: Segment) -> Refusal:
    return Refusal(code=code, path=path, message=list(message))


def _not_lost(found: Lost, given: GivesUp, shown: frozenset[str] = frozenset()) -> list[Refusal]:
    """A refusal for each name of ``given`` that ``found`` does not lose, nor ``shown`` holds."""
    tables = shown.union(found.tables)
    refusals = [
        _refusal(
            RefusalCode.INVALID_VALUE,
            f"/gives_up/tables/{index}",
            text(f"The re-import does not lose the table's {_FLAG}: "),
            data(table),
            text(f". Name only what is given up. {_NOTHING}"),
        )
        for index, table in enumerate(given.tables)
        if table not in tables
    ]
    if given.disclosure and not found.disclosure:
        refusals.append(
            _refusal(
                RefusalCode.INVALID_VALUE,
                "/gives_up/disclosure",
                text(
                    "The re-import neither lowers the dataset's min_cell_count nor allows its row "
                    f"ids. Name only what is given up. {_NOTHING}"
                ),
            )
        )
    return refusals


def impossible(before: Sequence[Descriptor], given: GivesUp) -> list[Refusal]:
    """The names of ``given`` that a re-import of the release that holds ``before`` cannot lose,
    whatever it reads: those that a release that declares nothing would not lose. Where a table
    is withheld, its rows may come under any id, so that no table can be told yet."""
    if given == GivesUp():
        return []
    if withheld_tables(before, under_k=True):
        given = given.model_copy(update={"tables": []})
    return _not_lost(lost(disclosure_between(before, ())), given)


def unsaid(
    before: Held,
    built: Held,
    given: GivesUp,
    places: Mapping[str, Place],
    moved: frozenset[str] = frozenset(),
) -> list[Refusal]:
    """Why the release ``built`` may not replace the one that is ``before``: each loss that
    ``given`` does not name, and each name of it that is not lost. ``places`` is where in the
    source each table built was read, as far as the importer says it. ``moved`` are the withheld
    ids that ``given`` may name because their setting would go to another table (``moves``, D476):
    that loses nothing by itself, and a table that may show the rows is asked for all the same."""
    change = disclosure_between(before.descriptors, built.descriptors)
    found = lost(change)
    named = set(given.tables)
    compared = _Compared.of(before, built, places)
    shown = _shown_now(compared, frozenset(found.tables))
    refusals = _not_lost(found, given, moved.union(shown))
    refusals += [_table_lost(table, compared) for table in found.tables if table not in named]
    refusals += [
        _moved(table, flagged, compared) for table, flagged in shown.items() if table not in named
    ]
    if not given.disclosure:
        if found.min_cell_count:
            k = change.min_cell_count
            would = (
                [text(" in the release this replaces and would not be set. ")]
                if k.after is None
                else [
                    text(" in the release this replaces and would be "),
                    data(str(k.after)),
                    text(". "),
                ]
            )
            refusals.append(
                _refusal(
                    RefusalCode.PROTECTION_LOST,
                    "/descriptors/dataset/fields/disclosure/min_cell_count",
                    text("The dataset's min_cell_count is "),
                    data(str(k.before)),
                    *would,
                    text(_TO_LOWER),
                )
            )
        if found.allow_row_ids:
            refusals.append(
                _refusal(
                    RefusalCode.PROTECTION_LOST,
                    "/descriptors/dataset/fields/disclosure/allow_row_ids",
                    text(
                        "The release this replaces does not allow row ids, and this one would. "
                        f"{_TO_LOWER}"
                    ),
                )
            )
    return refusals


_TO_LOWER = f"To publish so, give gives_up.disclosure. {_NOTHING}"
_TO_LOSE = f"To publish without it, name it in gives_up.tables. {_NOTHING}"
_WITHHELD = "The release this replaces withholds the table "
_WHOLE = " whole under a disclosure setting, and "
_FOUND = "A table is found again by its name"
_KEEP = "to keep the table and its setting. "
_ORDER = "are told by their rows, and those with other rows take their ids in the order"


# --- Where the rows of a withheld table can be --------------------------------------------------


@dataclass(frozen=True)
class _Compared:
    """The tables of the two releases, by id, with what tells them apart."""

    before: dict[str, TableDescriptor]
    built: dict[str, TableDescriptor]
    was: dict[str, Traits]
    now: dict[str, Traits]
    same: dict[str, bool]
    hid: frozenset[str]
    """The tables withheld in the release replaced."""
    hides: frozenset[str]
    """Those withheld in the release built."""
    olds: dict[str | None, list[str]]
    """By name, the ids that its tables had in the release replaced."""
    news: dict[str | None, list[str]]
    """And those that they have in the release built."""
    read: frozenset[Came | None]
    """What the tables of the release built came from."""
    empty: Callable[[str], bool]
    """Whether a table of the release replaced had no row."""
    later: dict[str, str]
    """By id, each table that may be a withheld one as it is now, whose old rows are there too, with
    that one's id (``identity.beside``)."""

    @classmethod
    def of(cls, before: Held, built: Held, places: Mapping[str, Place]) -> Self:
        was, now = traits(before), traits(built, places)
        hid = frozenset(withheld_tables(before.descriptors, under_k=True))
        copies = beside(was, now)
        return cls(
            _tables(before),
            _tables(built),
            was,
            now,
            known(was, now),
            hid,
            frozenset(withheld_tables(built.descriptors, under_k=True)),
            _alike(was),
            _alike(now),
            frozenset(map(source_of, _tables(built).values())),
            before.empty,
            {table: each for each in sorted(hid, reverse=True) for table in copies.get(each, ())},
        )


def _alike(side: Mapping[str, Traits]) -> dict[str | None, list[str]]:
    """The ids of the tables of each name."""
    found: dict[str | None, list[str]] = {}
    for table, each in side.items():
        found.setdefault(each.name, []).append(table)
    return found


def _tables(held: Held) -> dict[str, TableDescriptor]:
    found = (item for item in held.descriptors if isinstance(item, TableDescriptor))
    return {item.id: item for item in sorted(found, key=lambda item: item.id)}


def _shown_now(compared: _Compared, lost_here: frozenset[str]) -> dict[str, str]:
    """By id in the release built, each table that may show what a flag hid (the module's
    docstring), with the withheld table that it is about: the one whose rows it has, as that was or
    as it is now, else one that is not accounted for, of its own name if there is one. One of
    ``lost_here`` is refused as that already."""
    was, now, hid = compared.was, compared.now, compared.hid
    unaccounted = [
        table for table in sorted(hid) if not (compared.same.get(table) and table in compared.hides)
    ]
    public = {each.rows for table, each in was.items() if table not in hid} - {None}
    hidden = {was[table].rows: table for table in sorted(hid, reverse=True)}
    # By the rows that withheld tables have now, those tables by the rows that they had.
    hiding: dict[tuple[str, ...], dict[tuple[str, ...] | None, str]] = {}
    for table in sorted(hid & compared.hides):
        if (rows := now[table].rows) is not None:
            hiding.setdefault(rows, {}).setdefault(was[table].rows, table)
    alike = {was[table].name: table for table in reversed(unaccounted)}
    found: dict[str, str] = {}
    for table in compared.built:
        if table in compared.hides or table in lost_here:
            continue
        rows = now[table].rows
        if rows in public:
            continue
        had = was[table].rows if compared.same.get(table) else None
        copied = next(
            (
                each
                for before, each in (() if rows is None else hiding.get(rows, {}).items())
                if had is None or before != had or compared.empty(each)
            ),
            None,
        )
        if rows is not None and rows in hidden:
            found[table] = hidden[rows]
        elif copied is not None:
            found[table] = copied
        elif unaccounted and not compared.same.get(table):
            found[table] = alike.get(now[table].name, unaccounted[0])
        elif table in compared.later:
            found[table] = compared.later[table]
    return found


# --- What a refusal says of a table --------------------------------------------------------------


def _table_lost(table: str, compared: _Compared) -> Refusal:
    """The refusal of a flag that is lost: of a table that is there, or of one that is gone, with
    how its source keeps it."""
    path = f"/descriptors/{table}/fields/{_FLAG}"
    if table in compared.built:
        return _refusal(
            RefusalCode.PROTECTION_LOST,
            path,
            text(_WITHHELD),
            data(table),
            text(
                f"{_WHOLE}the re-import's does not declare it. An operator sets it in a curation "
                f"session. {_TO_LOSE}"
            ),
        )
    return _refusal(
        RefusalCode.PROTECTION_LOST,
        path,
        text(_WITHHELD),
        data(table),
        text(f"{_WHOLE}the re-import has no table of that id. "),
        *_kept_by(table, compared),
        text(f"A table that comes under another name is not withheld. {_TO_LOSE}"),
    )


def _moved(table: str, flagged: str, compared: _Compared) -> Refusal:
    """The refusal of a table that is not withheld and may show what ``flagged`` hid."""
    now, there = compared.now, flagged in compared.built
    rows = now[table].rows
    at = [
        *where(compared.built[table], now[table]),
        text(", which would have the id "),
        data(table),
        text(" and is not withheld. "),
    ]
    copied = True
    if rows is not None and rows == compared.was[flagged].rows:
        why = [text("the re-import reads the same rows from "), *at]
    elif rows is not None and flagged in compared.hides and rows == now[flagged].rows:
        why = [
            text("the re-import reads the rows that it would have now from another place too, "),
            *at,
        ]
    else:
        copied = False
        if not there:
            holder = [text("the re-import has no table of that id. ")]
        elif compared.same[flagged]:
            holder = [text("the re-import's does not declare it. ")]
        else:
            holder = [
                *where(compared.built[flagged], now[flagged]),
                text(" would have that id, which is not known to be the same table. "),
            ]
        why = [
            *holder,
            text("So any table that was not shown before may have its rows, here "),
            *at,
        ]
    if table in compared.later and there and compared.same[flagged]:
        why = [
            text("the re-import has its rows as they were, from "),
            *where(compared.built[flagged], now[flagged]),
            text(", and another table of its name with other rows, "),
            *at,
        ]
        way = _later(table, flagged, compared)
    elif there and compared.same[flagged]:
        way = [text("To keep them hidden, leave this one out, or send it with other rows. ")]
    else:
        # With other rows it would be asked for as any table that was not shown before.
        way = [
            *([text("To keep them hidden, leave this one out. ")] if copied else ()),
            *_kept_by(flagged, compared),
            *_shown_alike(table, flagged, compared, copied=copied),
        ]
    return _refusal(
        RefusalCode.PROTECTION_LOST,
        f"/descriptors/{table}/fields/{_FLAG}",
        text(_WITHHELD),
        data(flagged),
        text(_WHOLE),
        *why,
        *way,
        text("A table that comes under a new name is not withheld. To publish "),
        data(table),
        text(f" without the setting, name it in gives_up.tables. {_NOTHING}"),
    )


def _later(table: str, flagged: str, compared: _Compared) -> list[Segment]:
    """What to do of a table that may be the withheld one as it is now, or another one."""
    moved = compared.was[flagged].place is not None
    return [
        text(
            "The withheld table is not where it was"
            if moved
            else "The latest release does not record which folder of an archive, or which "
            "workbook, a table came from"
        ),
        text(
            ", so this one may be that table as it is now, and the rows as they were a copy. If it "
            "is, leave that copy out to keep the table's setting on it. If it is another table"
        ),
        text(
            ", set the setting on it in a curation session to hide it too, or publish it without. "
            if table in compared.before
            else ", publish it without the setting. "
        ),
    ]


def _kept_by(table: str, compared: _Compared) -> list[Segment]:
    """How a table is kept whose id is gone or went to another: by the name that it had in its
    source, and where others had that name too, by its position among them."""
    source, name = source_of(compared.before[table]), compared.was[table].name
    if source is None:
        return []
    if name is not None and len(compared.olds[name]) > 1:
        return _kept_among(name, compared)
    if source.kind in ("file", "pack") and source in compared.read and name not in compared.news:
        # It is there under the name it had: a pack gives it another label than before.
        return []
    came = data(source.original_name)
    if source.kind == "pack":
        return [
            text(f"{_FOUND}, and this one came from "),
            came,
            text(f" of what a pack read: give it that name there {_KEEP}"),
        ]
    if name is None:
        return []
    others = (
        [text("Give any other table of that name in the source another one. ")]
        if len(compared.news.get(name, ())) > 1
        else []
    )
    found = [text(f"{_FOUND}, here "), data(name)]
    if source.kind == "file":
        return [
            *found,
            text(", which is that of its file, "),
            came,
            text(f", without the extension: give the file that name {_KEEP}"),
            *others,
        ]
    if source.kind == "database":
        return [*found, text(f", which it has in the database: give it that name there {_KEEP}")]
    if name == source.original_name:
        return [
            *found,
            text(
                ", which is its sheet's, in a workbook that is the whole source: send the workbook "
                f"alone, with that name for the sheet, {_KEEP}"
            ),
        ]
    return [
        *found,
        text(
            ", which is its workbook's name without the extension, and then its sheet's, in a "
            "source of more than one file. The sheet was "
        ),
        came,
        text(f": give both the names they had, and send the workbook with another file, {_KEEP}"),
        *others,
    ]


def _kept_among(name: str, compared: _Compared) -> list[Segment]:
    """How one of several tables of a name is kept: each where it was, unless that may be what was
    sent, as far as is recorded; then only the setting on each of them keeps it."""
    first = [text("Tables of one name, here "), data(name), text(f", {_ORDER} of the source. ")]
    olds = compared.olds[name]
    if not _as_before(olds, compared.news.get(name, ()), compared):
        return [
            *first,
            text(
                "To keep the table and its setting, send the tables of that name that the latest "
                "release had, each where it was, and give any other one a name of its own. "
            ),
        ]
    if any(compared.was[each].place is None for each in olds):
        first.append(
            text(
                "The latest release does not record which folder of an archive, or which workbook, "
                "a table came from, so one that is where it was is not known to be. "
            )
        )
    others = not compared.hid.issuperset(olds)
    if others:
        first.append(
            text(
                "To keep the setting on its rows, set it in a curation session on the other tables "
                "of that name in the latest release too. "
            )
        )
    if any(len(each) > len(compared.olds.get(new, ())) for new, each in compared.news.items()):
        first.append(
            text(
                "Send the tables that the latest release had, and what is new in a re-import "
                "after. "
            )
        )
    elif others:
        first.append(text("Then send the source again. "))
    return first


def _shown_alike(table: str, flagged: str, compared: _Compared, *, copied: bool) -> list[Segment]:
    """What to do of a table whose own name, another than the withheld one's, the latest release
    had too, where the setting on every table of the withheld one's name does not tell its rows
    from others: this one was shown, or may not have been. One that is ``copied`` has the withheld
    rows, so that there is no question whether it has."""
    name, hidden = compared.now[table].name, compared.was[flagged].name
    olds, news = compared.olds.get(name, ()), compared.news[name]
    alike = compared.olds[hidden]
    if name is None or name == hidden or not olds or len(alike) == 1:
        return []
    if not _as_before(alike, compared.news.get(hidden, ()), compared):
        return []
    if len(news) != len(olds):
        found = [
            text("The latest release had another number of tables of the name "),
            data(name),
            text(
                ", so this one is not known to be one of them: send those, and what is new under "
                "a name of its own in a re-import after"
            ),
        ]
    else:
        found = [
            text("The latest release had a table of the name "),
            data(name),
            text(
                " too, and this one is not known to be the same: set the setting on each table of "
                "that name as well"
            ),
        ]
    return [
        *found,
        text(
            ". "
            if copied
            else "; or, where this one has none of the withheld rows, publish it without the "
            "setting. "
        ),
    ]


def _as_before(olds: Sequence[str], news: Sequence[str], compared: _Compared) -> bool:
    """Whether the new source may have the tables of a name each where it was, and no other of
    it: by their places and rows where all are recorded, else by how many there are."""
    if len(olds) != len(news):
        return False
    were = {compared.was[each].place: compared.was[each].rows for each in olds}
    if None in were:
        return True
    are = {compared.now[each].place: compared.now[each].rows for each in news}
    exchanged = any(
        rows != were.get(place) and rows in were.values() for place, rows in are.items()
    )
    return set(were) == set(are) and not exchanged


# --- What a re-import would replace --------------------------------------------------------------


@dataclass(frozen=True)
class Replaced:
    """The latest published release as a re-import would replace it, every table of it; the
    router's answer (``Replaces``) says what each member is."""

    label: int
    release: str
    label_held: HeldText
    name_held: HeldText
    name: str | None
    min_cell_count: int | None
    allow_row_ids: bool
    importers: tuple[str, ...]
    curated: int
    tables: tuple[ReplacedTable, ...]


def replaced(store: Store, dataset: str, *, token_digest: bytes | None = None) -> Replaced:
    """What a re-import of ``dataset`` would replace now. ``token_digest`` is the configured
    curator token's, which no request's ``name`` may hold. Raises ``StoreRefused``: no published
    release (``UNKNOWN_RELEASE``), or more importers than are listed (``LIMIT_EXCEEDED``)."""
    with store.pin() as pin:
        with store.lock:
            latest = store.latest(dataset)
            if latest is None:
                raise StoreRefused(
                    RefusalCode.UNKNOWN_RELEASE,
                    "The dataset has no published release to re-import",
                )
            pin.manifest(latest.manifest)
        descriptors = store.descriptors(latest.manifest)
        tombstones = store.tombstones(latest.manifest)
    [held] = [item for item in descriptors if isinstance(item, DatasetDescriptor)]
    importers = _importers(descriptors)
    if len(importers) > MAX_REPLACED_IMPORTERS:
        raise StoreRefused(
            RefusalCode.LIMIT_EXCEEDED,
            f"The release's entries name more than {MAX_REPLACED_IMPORTERS} importers, and a "
            "list of them is never given in part",
            limit=Limit(name=IMPORTERS, max=MAX_REPLACED_IMPORTERS),
        )
    withheld = withheld_tables(descriptors, under_k=True)
    settings = dataset_disclosure(descriptors)
    asserted: Counter[str] = Counter()
    others = 0
    for item in descriptors:
        count = sum(entry.status == "asserted" for entry in item.curation.values())
        if isinstance(item, TableDescriptor):
            asserted[item.id] += count
        elif isinstance(item, ColumnDescriptor):
            asserted[item.id.partition(".")[0]] += count
        elif not isinstance(item, DatasetDescriptor):
            others += count
    return Replaced(
        label=latest.label,
        release=latest.manifest,
        label_held=_held(held.label, held.curation.get("/label")),
        name_held=_held(held.fields.name, held.curation.get("/fields/name")),
        name=_name(held, tombstones, token_digest),
        min_cell_count=settings.min_cell_count,
        allow_row_ids=settings.allow_row_ids,
        importers=importers,
        curated=others,
        tables=tuple(
            _replaced_table(item, item.id in withheld, asserted[item.id])
            for item in sorted(descriptors, key=lambda item: item.id)
            if isinstance(item, TableDescriptor)
        ),
    )


def _held(value: str | None, entry: CurationStatus | None) -> HeldText:
    return HeldText(value=value, status=None if entry is None else entry.status)


def _replaced_table(table: TableDescriptor, withheld: bool, curated: int) -> ReplacedTable:
    source = source_of(table)
    return ReplacedTable(
        id=table.id,
        label=table.label,
        kind=None if source is None else source.kind,
        original_name=None if source is None else source.original_name,
        name=name_of(table),
        withheld=withheld,
        curated=curated,
    )


def _importers(descriptors: Sequence[Descriptor]) -> tuple[str, ...]:
    """The importers that an entry of the release names (``importer:<name>@<version>``)."""
    found = {
        name.partition("@")[0]
        for descriptor in descriptors
        for entry in descriptor.curation.values()
        for kind, _, name in (entry.by.partition(":"),)
        if kind == "importer"
    }
    return tuple(sorted(found))


def _name(
    dataset: DatasetDescriptor, tombstones: Sequence[Tombstone], digest: bytes | None
) -> str | None:
    """The one ``name`` that leaves both the dataset's label and its name as they are at a
    re-import by the core's importers, which infer both from it, or ``None``.

    A field stays where the inference is the one before, its entry's or its tombstone's (D239);
    one with a value and no inference is an operator's and stays under any name; one with neither
    takes any. So it is the inference, where the fields that have one have the same, and the label
    where none has one."""
    removed = {
        found.pointer: found.inferred for found in tombstones if found.descriptor == dataset.id
    }
    names: list[JsonValue] = []
    for pointer, value in (("/label", dataset.label), ("/fields/name", dataset.fields.name)):
        entry = dataset.curation.get(pointer)
        if entry is not None and "inferred" in entry.model_fields_set:
            names.append(entry.inferred)
        elif value is None and pointer in removed:
            names.append(removed[pointer])
        elif value is None:
            return None
    name, *others = names or [dataset.label]
    if any(other != name for other in others):
        return None
    try:
        kept = _LABEL.validate_python(name, strict=True)
    except ValidationError:
        return None
    if holds_secret(kept) or (digest is not None and holds_token_of(kept, digest)):
        return None
    return kept


__all__ = ["Lost", "Replaced", "impossible", "lost", "replaced", "unsaid"]
