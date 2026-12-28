"""Whose rows an id has after a re-import, and what a flag that goes by the id asks for (SPEC D472,
D226, D238, D239, D451): the pure rule, over an enumerated domain of names and of what became of the
rows. ``tests/core/operator/test_protection_names.py`` has the same through the router.

**The domain.** A source is one to three tables, each at a place of its own. ``FAMILIES`` are the
places: their names reach each way in which ``ids.normalise_names`` gives an id (equal names; names
that differ in case, in punctuation or in Unicode's normal form, or after 64 characters; a name
that is another's with its suffix; names without a Latin letter, whose id is their position; the
empty name, once and twice), in a folder, where a release records the place, in an archive, where it
does not, and beside a table of another kind. The release has one to three of them, any one or two
withheld. In the new source the withheld rows are gone, or at any one place, or at two, of which
none, one or both are changed, and both alike; those of a shown table are gone, or at any place or
at two alike, changed or not; and any other table has rows of its own. So tables are renamed,
copied, edited, added, removed and exchanged at each position. ``CHAINED`` has a second re-import
after each first one that is published, with what it is asked for given up: rows changed once more,
or twice, or as they were, over releases where a withheld table has a shown copy.

**The oracle** is the bytes: a mark and how often its rows were changed, neither of which the rule
sees. Whatever is not withheld, and has the bytes that a withheld table had or those that one has
now, has to be asked for. It lets three things pass: bytes that the release showed; a table that is
the same as before and had the withheld one's bytes then, shown, as it has them now; and bytes that
no withheld table has on either side, once every withheld table is accounted for, among them those
of a release before the latest; but for a table of its name, where the withheld one's bytes are not
known to be where they were (``later``). The last is the limit that D472 states. The ids are the
importer's own (``previous_names``, ``kept_ids``, ``normalise_names``). ``at_home`` says by the
places, from the sentence of D472, when changed rows are taken for the same table: that is what the
rule cannot see, and the only thing that the two share.

Mutants: a table held to the set of what the release had and not to the one of its id; names
compared after normalising; a name that occurs twice known; the empty one too; a file for a sheet
of its name; the place in an archive; a place whose rows are another table's; the flag of a table
that is gone, or gone to another, taken for accounted for; a copy of the withheld rows left out,
under another name or beside the withheld table, as it was or changed as that is; a copy that was
shown asked for at each re-import; an ordinary new table left out; what was shown asked for again.
"""

import functools
import itertools
import json
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any, Literal

import pytest

from aibi.core.importers.run import previous_names
from aibi.core.schema.descriptors import CurationStatus, DatasetDescriptor, TableDescriptor
from aibi.core.schema.ids import Rows, kept_ids, normalise_names
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.output import DataSegment
from aibi.core.schema.pack_api import Previous
from aibi.core.schema.refusals import Refusal
from aibi.core.store.identity import (
    Cells,
    Held,
    Traits,
    beside,
    cells,
    columns_elsewhere,
    known,
    told_by_values,
    traits,
)
from aibi.core.store.manifest import Manifest, SourceColumn, SourceEntry, TableEntry
from aibi.core.store.moves import moves
from aibi.core.store.protection import unsaid
from aibi.core.store.sources import Parsed

Kind = Literal["file", "sheet"]
ENTRY = {"status": "imported", "by": "importer:files@1.0.0", "at": "2026-01-01T00:00:00Z"}


@dataclass(frozen=True)
class Slot:
    """A place in a source, and the name and the kind of the table there."""

    path: str
    name: str
    kind: Kind = "file"


@dataclass(frozen=True)
class Table:
    slot: Slot
    mark: str
    """Whose rows it has: ``a`` withheld, ``b`` shown or withheld, ``c`` shown, or its own."""
    edited: int = 0
    """How often its rows were changed."""


@dataclass(frozen=True)
class Family:
    archive: bool
    slots: tuple[Slot, ...]


LONG = "v" * 64
FAMILIES: dict[str, Family] = {
    "one name in an archive": Family(
        True,
        (
            Slot("a/visits.csv", "visits"),
            Slot("b/visits.csv", "visits"),
            Slot("b/visits.tsv", "visits"),
            Slot("c/Visits.csv", "Visits"),
            Slot("visits 2.csv", "visits 2"),
        ),
    ),
    "a folder": Family(
        False,
        (
            Slot("Visits.csv", "Visits"),
            Slot("visits!.csv", "visits!"),
            Slot("visits.csv", "visits"),
            Slot("visits.tsv", "visits"),
            Slot("visits.xlsx", "visits", "sheet"),
        ),
    ),
    "without a Latin letter": Family(
        False,
        (
            Slot("Cafe\u0301.csv", "Cafe\u0301"),
            Slot("Caf\u00e9.csv", "Caf\u00e9"),
            Slot("\u4f1a\u54e1.csv", "\u4f1a\u54e1"),
            Slot("\u60a3\u8005.csv", "\u60a3\u8005"),
            Slot("\u75c5\u4eba.csv", "\u75c5\u4eba"),
        ),
    ),
    "cut and empty": Family(
        True,
        (
            Slot("0", ""),
            Slot("1", ""),
            Slot(f"{LONG}a.csv", f"{LONG}a"),
            Slot(f"{LONG}b.csv", f"{LONG}b"),
            Slot(f"{LONG}.csv", LONG),
        ),
    ),
}
Source = tuple[Table, ...]
FLAG = "/fields/withhold_under_k"
OPERATOR = CurationStatus.model_validate(
    {"status": "asserted", "by": "operator:Ada", "at": "2026-01-02T00:00:00Z"}
)


# --- Two releases, as the importer and the carry make them ---------------------------------------


@functools.cache
def described(table: str, slot: Slot, withheld: bool) -> TableDescriptor:
    source = {"kind": slot.kind, "name": "s", "original_name": slot.path.rpartition("/")[2]}
    fields: dict[str, Any] = {"source": source}
    if withheld:
        fields["withhold_under_k"] = True
    curation: dict[str, Any] = {"/label": {**ENTRY, "inferred": slot.name}}
    curation |= {f"/fields/{name}": ENTRY for name in fields}
    curation["/fields/source"] = {**ENTRY, "inferred": source}
    written = {"kind": "table", "id": table, "version": 1, "label": "t"}
    return TableDescriptor.model_validate({**written, "fields": fields, "curation": curation})


@functools.cache
def dataset(archive: bool) -> DatasetDescriptor:
    source = {"kind": "files", "location": "in/study.zip" if archive else "in/study"}
    return DatasetDescriptor.model_validate(
        {
            "kind": "dataset",
            "id": "dataset",
            "version": 1,
            "label": "d",
            "fields": {"source": source},
            "curation": {"/label": ENTRY, "/fields/source": {**ENTRY, "inferred": source}},
        }
    )


COLUMNS = (SourceColumn.model_construct(id="n", name="n"),)


@functools.cache
def entry(table: str, slot: Slot) -> TableEntry:
    return TableEntry.model_construct(id=table, hash="0", source=slot.path, columns=COLUMNS)


@functools.cache
def read(slot: Slot, mark: str, edited: int) -> SourceEntry:
    return SourceEntry.model_construct(name=slot.path, kind="text", hash=f"{mark}{edited}")


def release(archive: bool, ids: Sequence[str], source: Source, withheld: frozenset[str]) -> Held:
    tables = [described(i, each.slot, i in withheld) for i, each in zip(ids, source, strict=True)]
    manifest = Manifest.model_construct(
        dataset="d",
        descriptors="0",
        sources=tuple(read(each.slot, each.mark, each.edited) for each in source),
        tables=tuple(entry(i, each.slot) for i, each in zip(ids, source, strict=True)),
    )
    return Held([dataset(archive), *tables], manifest)


@dataclass(frozen=True)
class Step:
    """A re-import: the release it replaces, the source, and what comes of them."""

    archive: bool
    base: Source
    new: Source
    were: tuple[str, ...]
    ids: tuple[str, ...]
    withheld: frozenset[str]
    before: Held
    built: Held
    refusals: tuple[Refusal, ...]

    @property
    def named(self) -> set[str]:
        return {str(refusal.path).split("/")[2] for refusal in self.refusals}


@functools.lru_cache(maxsize=4)
def based(
    archive: bool, base: Source, marks: frozenset[str]
) -> tuple[Held, tuple[str, ...], frozenset[str], Previous]:
    """The release, its ids, those of the tables of ``marks``, withheld, and what an importer is
    told of its names."""
    ids = tuple(normalise_names([each.slot.name for each in base], "table"))
    withheld = frozenset(i for i, each in zip(ids, base, strict=True) if each.mark in marks)
    held = release(archive, ids, base, withheld)
    return held, ids, withheld, previous_names(held.descriptors, held.manifest)


def step(archive: bool, base: Source, new: Source, marks: frozenset[str]) -> Step:
    """``new`` over ``base``, whose tables of ``marks`` are withheld."""
    before, were, withheld, previous = based(archive, base, marks)
    return _over(archive, base, new, (before, were, withheld, previous))


def then(found: Step, new: Source) -> Step:
    """``new`` over the release of ``found``, whatever it asked for given up."""
    return _over(found.archive, found.new, new, _published(found))


def _published(
    found: Step,
) -> tuple[Held, tuple[str, ...], frozenset[str], Previous]:
    previous = previous_names(found.built.descriptors, found.built.manifest)
    return found.built, found.ids, found.withheld.intersection(found.ids), previous


def _over(
    archive: bool,
    base: Source,
    new: Source,
    of: tuple[Held, tuple[str, ...], frozenset[str], Previous],
) -> Step:
    """An id that both releases have keeps its flag (D239)."""
    before, were, withheld, previous = of
    names = [each.slot.name for each in new]
    rows = [Rows("text", f"{each.mark}{each.edited}", ("n",)) for each in new]
    kept = kept_ids(names, previous.tables, previous.rows, rows.__getitem__)
    ids = tuple(normalise_names(names, "table", kept=kept))
    built = release(archive, ids, new, withheld)
    refusals = tuple(unsaid(before, built, GivesUp(), _places(ids, new)))
    return Step(archive, base, new, were, ids, withheld, before, built, refusals)


def _places(ids: Sequence[str], source: Source) -> dict[str, tuple[str, ...]]:
    """What the importer says of where each table is."""
    return {
        i: (each.slot.path,) if each.slot.kind == "file" else (each.slot.path, each.slot.name)
        for i, each in zip(ids, source, strict=True)
    }


# --- The oracle ----------------------------------------------------------------------------------


def rows_of(now: Table, was: Table) -> bool:
    return (now.mark, now.edited) == (was.mark, was.edited)


def at_home(found: Step, was: Table, now: Table) -> bool:
    """Whether changed rows at ``now`` are taken for the table that ``was``: under its name, which
    no other has on either side, or at its place where the release records that, unless these are
    the rows of another of the release's tables."""
    if now.slot.name != was.slot.name:
        return False
    sides = [[each.slot.name for each in side] for side in (found.base, found.new)]
    if now.slot.kind == was.slot.kind and all(side.count(was.slot.name) == 1 for side in sides):
        return True
    recorded = not found.archive and was.slot.kind == "file" and now.slot == was.slot
    return recorded and not any(rows_of(now, each) for each in found.base)


def same(found: Step, table: str) -> bool:
    """Whether an id that both have is taken for one table."""
    was = found.base[found.were.index(table)]
    now = found.new[found.ids.index(table)]
    return rows_of(now, was) or at_home(found, was, now)


def at_place(found: Step, table: str) -> bool:
    """Whether a table that has its rows is where it was, by a place that the release records."""
    was, now = found.base[found.were.index(table)], found.new[found.ids.index(table)]
    return not found.archive and was.slot.kind == "file" and now.slot == was.slot


def later(found: Step) -> set[str]:
    """The tables that may be a withheld one as it is now, whose old rows are there too: under its
    name, new or changed, where nothing says that the one with the old rows is where it was."""
    held = [
        found.base[found.were.index(table)].slot.name
        for table in found.withheld.intersection(found.ids)
        if rows_of(found.new[found.ids.index(table)], found.base[found.were.index(table)])
        and not at_place(found, table)
    ]
    return {
        table
        for table, each in zip(found.ids, found.new, strict=True)
        if table not in found.withheld
        and each.slot.name in held
        and not any(rows_of(each, one) for one in found.base)
        and not (table in found.were and same(found, table))
    }


def wrong(found: Step) -> Iterator[str]:
    """What is amiss with a re-import, by whose rows each table has."""
    base = dict(zip(found.were, found.base, strict=True))
    new = dict(zip(found.ids, found.new, strict=True))
    was, now = traits(found.before), traits(found.built, _places(found.ids, found.new))
    if known(was, now) != {table: same(found, table) for table in base if table in new}:
        yield "known"
    hidden = [base[table] for table in found.withheld]
    shown = [each for table, each in base.items() if table not in found.withheld]
    marks = {each.mark for each in hidden}
    accounted = all(table in new and same(found, table) for table in found.withheld)
    copies = {
        table
        for table, each in new.items()
        if table not in found.withheld
        and not any(rows_of(each, one) for one in shown)
        and (any(rows_of(each, one) for one in hidden) or _changed_alike(found, table, base, new))
    }
    if not copies <= found.named:
        yield "the bytes of a withheld table are shown, and nobody was asked"
    for table, each in new.items():
        if table in found.withheld or table in found.named or each.mark not in marks:
            continue
        if any(rows_of(each, one) for one in shown):
            continue
        if not accounted and not (table in base and same(found, table)):
            yield "they are shown, changed, and nobody was asked"
    if not {table for table in found.withheld if table not in new} <= found.named:
        yield "a withheld table is gone and nobody was asked"
    may_be = later(found)
    if any(new[table].mark in marks and table not in found.named for table in may_be):
        yield "a withheld table was changed, and is shown beside a copy, and nobody was asked"
    if accounted and found.named != copies | may_be:
        yield "an ordinary re-import is refused"
    if any(table in new and table in found.withheld for table in found.named):
        yield "a table that is withheld is asked for"
    asked = found.named.intersection(new) - copies
    if any(rows_of(new[table], each) for table in asked for each in shown):
        yield "a table is asked for whose rows were shown"
    if any(table in base and same(found, table) for table in asked):
        yield "a table is asked for that was shown, and has changed"
    for refusal in found.refusals:
        about = base[next(part.data for part in refusal.message if isinstance(part, DataSegment))]
        before, after = (
            {each.slot: each for each in side if each.slot.name == about.slot.name}
            for side in (found.base, found.new)
        )
        where_it_was = {(at, each.mark) for at, each in before.items()} == {
            (at, each.mark) for at, each in after.items()
        } and not any(
            rows_of(each, other) and not rows_of(each, before[at])
            for at, each in after.items()
            for other in before.values()
        )
        if "each where it was" in said(refusal) and where_it_was:
            yield "the refusal asks for what was sent"


def _changed_alike(
    found: Step, table: str, base: Mapping[str, Table], new: Mapping[str, Table]
) -> bool:
    """Whether the table has the bytes that a withheld one has now, but for one that is the same as
    before and had those of that one then."""
    return any(
        rows_of(new[table], new[one])
        and not (table in base and same(found, table) and rows_of(base[table], base[one]))
        for one in found.withheld.intersection(new)
    )


def said(refusal: Refusal) -> str:
    return "".join(
        f"[{part.data}]" if isinstance(part, DataSegment) else part.text for part in refusal.message
    )


# --- The domain ----------------------------------------------------------------------------------


def bases(family: Family) -> Iterator[tuple[Source, frozenset[str]]]:
    """Each release, and the marks whose tables are withheld."""
    for size in (1, 2, 3):
        for slots in itertools.combinations(family.slots, size):
            for marks in sorted({"".join(each) for each in itertools.permutations("abc"[:size])}):
                if size == 3 and marks.index("b") > marks.index("c"):
                    continue
                base = tuple(Table(slot, mark) for slot, mark in zip(slots, marks, strict=True))
                yield base, frozenset("a")
                if size == 2 and marks == "ab":
                    yield base, frozenset("ab")


def sources(family: Family, base: Source) -> Iterator[Source]:
    """Each new source of one to three tables: where the rows of ``a`` are, once or twice, and
    those of ``b``, once, or twice alike beside no third; those of ``c`` where they were or gone;
    and other rows. Of three tables, ``b`` is where one of the release's was, and over three more
    they are at the same places: a table that comes, goes or is renamed is in the smaller ones."""
    held = [each.slot for each in base]
    for size in (1, 2, 3):
        for slots in itertools.combinations(family.slots, size):
            if size == len(base) == 3 and list(slots) != held:
                continue
            fresh = [Table(slot, f"new{number}") for number, slot in enumerate(slots)]
            for put in _put(fresh, "a", twice=True):
                for both in _put(put, "b", twice=size == 2) if len(base) > 1 else [put]:
                    if size == 3 and any(t.mark == "b" and t.slot not in held for t in both):
                        continue
                    yield tuple(both)
                    for number, each in enumerate(both):
                        if len(base) > 2 and Table(each.slot, "c") in base and _free(each):
                            yield (*both[:number], Table(each.slot, "c"), *both[number + 1 :])


def _free(each: Table) -> bool:
    return each.mark.startswith("new")


def _put(source: Sequence[Table], mark: str, *, twice: bool) -> Iterator[list[Table]]:
    """The source with the rows of ``mark`` in none of its free places, in one, or in two: neither
    changed, one of them, or both alike."""
    yield list(source)
    free = [number for number, each in enumerate(source) if _free(each)]
    for edited in (0, 1):
        for number in free:
            yield _with(source, {number: Table(source[number].slot, mark, edited)})
    for one, two in itertools.permutations(free, 2) if twice else ():
        for first, second in ((0, 0), (0, 1), (1, 1)):
            if first != second or one < two:
                at = {
                    one: Table(source[one].slot, mark, first),
                    two: Table(source[two].slot, mark, second),
                }
                yield _with(source, at)


def _with(source: Sequence[Table], put: Mapping[int, Table]) -> list[Table]:
    return [put.get(number, each) for number, each in enumerate(source)]


@pytest.mark.parametrize("family", FAMILIES)
def test_no_rows_that_a_flag_hid_are_shown_unless_somebody_is_asked(family: str) -> None:
    given = FAMILIES[family]
    seen: set[str] = set()
    walked = 0
    for base, marks in bases(given):
        for new in sources(given, base):
            found = step(given.archive, base, new, marks)
            assert list(wrong(found)) == [], (base, new, found.were, found.ids, found.named)
            walked += 1
            seen |= {_outcome(found)}
    assert walked > 10_000
    assert seen == {"nothing asked", "a copy", "another took the id", "gone"}


CHAINED = ("one name in an archive", "a folder")


@pytest.mark.parametrize("family", CHAINED)
def test_nor_by_the_re_import_after_that(family: str) -> None:
    """Over each release that a first re-import of one or two tables leaves, whatever it asked for
    given up: one or two tables of the withheld rows, as they were, as they are or changed once
    more, or one of others."""
    given = FAMILIES[family]
    seen: set[tuple[Source, tuple[str, ...], frozenset[str]]] = set()
    refreshed = walked = 0
    for slots in itertools.chain.from_iterable(
        itertools.combinations(given.slots, size) for size in (1, 2)
    ):
        base = tuple(Table(slot, mark) for slot, mark in zip(slots, "ab", strict=False))
        for new in _small(given, base):
            first = step(given.archive, base, new, frozenset("a"))
            at = first.new, first.ids, first.withheld.intersection(first.ids)
            if at in seen or not at[2]:
                continue
            seen.add(at)
            for source in _after(given):
                found = then(first, source)
                assert list(wrong(found)) == [], (base, new, source, found.ids, found.named)
                walked += 1
                refreshed += _refreshed(found)
    assert walked > 10_000
    assert refreshed


def test_a_copy_of_one_withheld_table_is_named_for_another_that_comes_to_have_its_rows() -> None:
    """A shown copy of one of two withheld tables, given up once, is asked for where the second
    has the rows of both from now on: it did not have that one's before."""
    slots = [Slot(f"{name}.csv", name) for name in ("first", "second", "third")]
    base = tuple(Table(slot, mark) for slot, mark in zip(slots, "ab", strict=False))
    published = step(False, base, (*base, Table(slots[2], "a")), frozenset("ab"))
    assert published.named == {"third"}
    alone = then(published, (Table(slots[0], "x"), base[1], Table(slots[2], "x")))
    assert alone.named == set()
    both = then(published, tuple(Table(slot, "x") for slot in slots))
    assert both.named == {"third"}


def test_a_table_whose_flag_is_off_has_no_copies_to_name() -> None:
    """No re-import takes a flag off today: that loss is asked for, and a known table that comes to
    have the same rows, once those are given up, is not."""
    slots = [Slot(f"{name}.csv", name) for name in ("first", "second")]
    base = tuple(Table(slot, mark) for slot, mark in zip(slots, "ab", strict=True))
    before, ids, withheld, _ = based(False, base, frozenset("a"))
    built = release(False, ids, tuple(Table(slot, "x") for slot in slots), frozenset())
    assert withheld == {"first"}
    [refusal] = unsaid(before, built, GivesUp(), {})
    assert refusal.path == "/descriptors/first/fields/withhold_under_k"


def test_a_table_that_is_newly_withheld_has_no_copies_to_name() -> None:
    """A pack withholds from this release on what the last one showed, and a shown table comes to
    have the same rows: nothing was hidden, so nothing is lost."""
    slots = [Slot(f"{name}.csv", name) for name in ("first", "second")]
    base = tuple(Table(slot, mark) for slot, mark in zip(slots, "ab", strict=True))
    before, ids, _, _ = based(False, base, frozenset())
    new = tuple(Table(slot, "x") for slot in slots)
    built = release(False, ids, new, frozenset({"first"}))
    assert unsaid(before, built, GivesUp(), _places(ids, new)) == []


def _small(family: Family, base: Source) -> Iterator[Source]:
    return (new for new in sources(family, base) if len(new) < 3)


def _after(family: Family) -> Iterator[Source]:
    """One table, of the withheld rows at one of three times or of others, or two of those."""
    for slot in family.slots:
        yield (Table(slot, "other"),)
    for size in (1, 2):
        for slots in itertools.combinations(family.slots, size):
            for times in itertools.product(range(3), repeat=size):
                yield tuple(Table(slot, "a", at) for slot, at in zip(slots, times, strict=True))


def _refreshed(found: Step) -> bool:
    """Whether a withheld table and its shown copy are both changed, alike, and nobody is asked."""
    return (
        not found.named
        and len({(each.mark, each.edited) for each in found.new}) == 1 < len(found.new)
        and len(found.withheld.intersection(found.ids)) == 1
        and found.new[0].edited != found.base[0].edited
    )


def _outcome(found: Step) -> str:
    if not found.refusals:
        return "nothing asked"
    if not found.withheld <= set(found.ids):
        return "gone"
    return (
        "a copy" if all(same(found, table) for table in found.withheld) else "another took the id"
    )


def test_the_names_reach_each_way_in_which_an_id_is_given() -> None:
    """A second name takes the id of a first that is gone, in each family, or the first's and the
    second's are one name."""
    freed: dict[str, list[tuple[str, str]]] = {}
    for family, given in FAMILIES.items():
        for one, two in itertools.permutations(given.slots, 2):
            before, _, _, previous = based(given.archive, (Table(one, "a"),), frozenset("a"))
            [table] = normalise_names([two.name], "table", previous.tables)
            if table == before.descriptors[1].id and one.name != two.name:
                freed.setdefault(family, []).append((one.name, two.name))
    assert ("visits", "Visits") in freed["one name in an archive"]
    assert ("Visits", "visits!") in freed["a folder"]
    assert ("Caf\u00e9", "Cafe\u0301") in freed["without a Latin letter"]
    assert ("\u60a3\u8005", "\u75c5\u4eba") in freed["without a Latin letter"]
    assert (f"{LONG}a", f"{LONG}b") in freed["cut and empty"]


# --- An update beside a copy of the old rows ------------------------------------------------------

BESIDE: dict[str, Family] = {
    "an archive": Family(True, tuple(Slot(f"{at}/t.csv", "t") for at in "01234")),
    "a folder": Family(False, tuple(Slot(f"t.{at}", "t") for at in ("a", "b", "c", "d", "e"))),
    "workbooks": Family(False, tuple(Slot(f"t.{at}", "t", "sheet") for at in ("a", "b", "c", "d"))),
    "workbooks in an archive": Family(
        True, tuple(Slot(f"{at}/t.xlsx", "t p", "sheet") for at in "01234")
    ),
}


def besides(family: Family) -> Iterator[tuple[Source, frozenset[str], Source]]:
    """Two or three tables of a name, one or two of them withheld; and in the new source each as it
    was, changed or gone, with or without a copy of one's rows as they were and a new file, before
    all others or after them."""
    first, *middle, last = family.slots
    for size in (2, 3) if len(middle) > 2 else (2,):
        base = tuple(Table(slot, mark) for slot, mark in zip(middle, "abc"[:size], strict=False))
        for hidden in ("a", "b", "ab"):
            for became in itertools.product((0, 1, None), repeat=size):
                stay = [
                    Table(each.slot, each.mark, edited)
                    for each, edited in zip(base, became, strict=True)
                    if edited is not None
                ]
                for one, two in itertools.product((None, "a", "b", "new"), repeat=2):
                    new = [
                        *([Table(first, one)] if one else ()),
                        *stay,
                        *([Table(last, two)] if two else ()),
                    ]
                    if new:
                        yield base, frozenset(hidden), tuple(new)


def unasked(found: Step, marks: frozenset[str]) -> set[str]:
    """The tables with a withheld one's rows, as they were or as they are at its own place, that are
    shown with nobody asked: ``D472`` alone, and no matter which other table has the id."""
    return {
        table
        for table, each in zip(found.ids, found.new, strict=True)
        if each.mark in marks and table not in found.withheld and table not in found.named
    }


@pytest.mark.parametrize("source", BESIDE)
def test_a_setting_on_every_table_of_a_name_is_not_asked_for_and_hides_as_much(source: str) -> None:
    """D476 asks for a withheld table's id where another has it, but not where every table of the
    name was withheld, whoever set it: here a pack set the one and an operator the other. The number
    of tables grows, shrinks and stays; each that is shown without a word has no withheld rows."""
    family = BESIDE[source]
    asked = every = 0
    for base, marks, new in besides(family):
        found = step(family.archive, base, new, marks)
        first = min(found.withheld)
        given = [
            item
            if item.id == first or item.id not in found.withheld
            else item.model_copy(update={"curation": {**item.curation, FLAG: OPERATOR}})
            for item in found.before.descriptors
        ]
        before = replace(found.before, descriptors=given)
        ids = {*moves(before, found.built, _places(found.ids, new), [], []).asked}
        if len(marks) == len(base):
            every += 1
            assert not ids, (base, new, marks)
        else:
            assert ids == {i for i in found.withheld if i in found.ids and not same(found, i)}
        asked += bool(ids)
        if not ids and not found.named:
            assert not unasked(found, marks)
    assert asked > 0 < every


@pytest.mark.parametrize("source", BESIDE)
def test_an_update_is_never_shown_beside_a_copy_of_the_rows_it_had(source: str) -> None:
    family = BESIDE[source]
    asked = 0
    for base, marks, new in besides(family):
        found = step(family.archive, base, new, marks)
        assert not unasked(found, marks), (found.base, found.new, found.ids, marks)
        asked += bool(found.named)
        # The words of such a refusal: without the copies, what is hidden stays so, or is asked for.
        without = tuple(each for each in new if each.edited or each.slot in {b.slot for b in base})
        if without and without != new:
            then_ = step(family.archive, base, without, marks)
            assert not unasked(then_, marks), (found.base, without, then_.ids, marks)
    assert asked


# --- What a refusal says to do -------------------------------------------------------------------


@pytest.mark.parametrize("family", FAMILIES)
def test_what_the_refusals_say_keeps_the_rows_hidden(family: str) -> None:
    """The withheld table under its name, and where it was, with every other table of the source
    under a name of its own, the rows of all changed; or, of several of a name in an archive, the
    setting on each of them first, and what is new in a re-import after that."""
    given = FAMILIES[family]
    own = [Slot(f"own{number}.csv", f"own{number}") for number in range(2)]
    others = tuple(Table(slot, f"new{number}") for number, slot in enumerate(own))
    for base, marks in bases(given):
        changed = tuple(replace(each, edited=1) for each in base)
        among = [
            [other for other in base if other.slot.name == each.slot.name]
            for each in base
            if each.mark in marks
        ]
        if given.archive or any(each.slot.kind == "sheet" for each in base if each.mark in marks):
            shared = {other.mark for each in among if len(each) > 1 for other in each}
        else:
            shared = set[str]()
        first = step(given.archive, base, changed, marks | shared)
        assert first.refusals == (), base
        assert {each.mark for each in _hidden(first)} == marks | shared
        if shared:
            then = step(given.archive, changed, (*changed, *others), marks | shared)
        else:
            then = step(given.archive, base, (*changed, *others), marks)
        assert then.refusals == (), base
        assert {each.mark for each in _hidden(then)} == marks | shared


def _hidden(found: Step) -> list[Table]:
    return [t for i, t in zip(found.ids, found.new, strict=True) if i in found.withheld]


# --- What a release records ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "location", "files", "recorded"),
    [
        ("files", "in/study", ("b.csv", "c.csv"), ("b.csv", "c.csv")),
        ("files", "in/study.ZIP", ("b.csv", "c.csv"), (None, None)),
        ("database", "study", ("b.csv", "c.csv"), (None, None)),
        ("files", "in/study", ("b.csv", "b.csv"), (None, None)),
        ("files", "in/study", ("b.csv", None), ("b.csv", None)),
    ],
    ids=["a folder", "an archive", "no files", "a name twice", "a sheet"],
)
def test_a_place_is_what_a_release_records_unless_the_importer_says(
    kind: str,
    location: str,
    files: tuple[str, str | None],
    recorded: tuple[str | None, str | None],
) -> None:
    """A file of a folder by its name, and nothing of an archive, of a name that is there twice,
    as a pack may read it, or of a workbook."""
    source = {"kind": kind, "location": location}
    written = dataset(False).model_dump(mode="json", exclude_unset=True)
    written["fields"]["source"] = source
    written["curation"]["/fields/source"]["inferred"] = source
    slots = [Slot(file or "b.xlsx", "b", "file" if file else "sheet") for file in files]
    tables = [described(f"t_{number}", slot, False) for number, slot in enumerate(slots)]
    held = Held(
        [DatasetDescriptor.model_validate(written), *tables],
        Manifest(dataset="d", descriptors="0" * 64),
    )
    was = traits(held)
    assert [was[f"t_{number}"].place for number in (0, 1)] == [
        None if each is None else (each,) for each in recorded
    ]
    told = traits(held, {"t_1": ("in/b.xlsx", "b")})
    assert (told["t_0"], told["t_1"].place) == (was["t_0"], ("in/b.xlsx", "b"))


def test_a_table_without_a_name_is_known_by_its_rows_alone() -> None:
    """No release that an importer made has one: each of its entries has an inference."""
    was = {"t": Traits(None, "file", ("t.csv",), ("1", "n"))}
    assert known(was, {"t": Traits(None, "file", ("t.csv",), ("2", "n"))}) == {"t": False}
    assert known(was, {"t": Traits("t", "file", None, ("1", "n"))}) == {"t": True}
    assert known(was, {"u": was["t"]}) == {}


@pytest.mark.parametrize("b", ["b", "A"])
def test_a_name_that_is_there_under_another_id_makes_no_id_known(b: str) -> None:
    """The core's importer gives a name its id back (D238), and a pack's may not: two that
    exchange their names, their rows changed, are neither of them what their ids were."""
    was = {"t": Traits("a", "file", ("x",), ("1",)), "u": Traits(b, "file", ("y",), ("2",))}
    now = {"t": Traits(b, "file", ("x",), ("3",)), "u": Traits("a", "file", ("y",), ("4",))}
    assert known(was, now) == {"t": False, "u": False}


def test_only_a_table_that_may_be_the_one_that_moved_is_beside_it() -> None:
    """Of an id that has its rows and not its place: another name's table, one whose place says that
    it is the same, and a copy of what the release had are not it as it is now."""

    def at(name: str, place: str | None, rows: str) -> Traits:
        return Traits(name, "file", None if place is None else (place,), ("text", rows, "h"))

    before = {"a": at("a", "1/a", "ash"), "a_2": at("a", "2/a", "oak"), "b": at("b", "b", "elm")}
    moved = {"a": at("a", "3/a", "ash")}
    for others, found in (
        ({"a_2": at("a", "2/a", "yew")}, {}),
        ({"a_2": at("a", "4/a", "yew")}, {"a": ["a_2"]}),
        ({"a_3": at("a", "1/a", "yew")}, {"a": ["a_3"]}),
        ({"a_3": at("a", "1/a", "oak")}, {}),
        ({"c": at("c", "1/c", "yew")}, {}),
        ({"b": at("b", "b", "yew")}, {}),
    ):
        assert beside(before, moved | others) == found, others
        assert beside(before, {"a": before["a"], **others}) == {}, others
    nowhere = {"a": at("a", None, "ash")}
    assert beside(nowhere, {**nowhere, "a_2": at("a", None, "yew")}) == {"a": ["a_2"]}


def test_two_places_that_nobody_recorded_are_not_one() -> None:
    """Two tables of a name in an archive that a pack read, which says no place."""
    was, now = (
        {each: Traits("a", "file", None, (each, turn)) for each in ("t", "u")} for turn in "12"
    )
    assert known(was, now) == {"t": False, "u": False}


def test_two_tables_of_one_snapshot_are_told_apart_by_their_columns() -> None:
    """A pack can read several tables from one source."""
    was = {"t": Traits("a", "pack", None, ("text", "1", "n", "m"))}
    now = {"t": Traits("b", "pack", None, ("text", "1", "n", "k"))}
    assert (known(was, now), known(was, was)) == ({"t": False}, {"t": True})
    entries = [
        {"id": each, "hash": "1" * 64, "source": "log", "columns": [{"id": "n", "name": column}]}
        for each, column in (("t", "patient"), ("u", "site"))
    ]
    written = {
        "dataset": "d",
        "descriptors": "0" * 64,
        "sources": [{"name": "log", "kind": "text", "hash": "2" * 64}],
        "tables": entries,
    }
    tables = [described(each, Slot(each, each), False) for each in ("t", "u")]
    found = traits(Held(tables, Manifest.model_validate_json(json.dumps(written))))
    assert (found["t"].rows, found["u"].rows) == (
        ("text", "2" * 64, "patient"),
        ("text", "2" * 64, "site"),
    )
    assert known({"t": Traits("a", None, None, None)}, {"t": Traits("b", None, None, None)}) == {
        "t": False
    }


Sheet = tuple[str, list[tuple[Any, ...]]]
"""Headers, and rows."""


def test_the_values_of_a_column_tell_where_it_is_and_the_others_whether_the_rows_are_kept() -> None:
    """By cell and by row, in a workbook as in a text file; a column that comes twice is the same
    only where both are."""
    was: Sheet = ("id a a gone", [(1, "x", "y", 2.5), (2, "x", "z", None), (3, "", "z", "n")])

    def told(now: Sheet, before: Sheet = was, of: str = "gone") -> tuple[bool, list[str] | None]:
        def side(sheet: Sheet) -> Cells:
            names = sheet[0].split()
            columns = [(name, f"{name}{at}") for at, name in enumerate(names)]
            return cells(columns, Parsed(tuple(names), sheet[1]))

        gone = f"{of}{before[0].split().index(of)}"
        found = told_by_values(side(before), side(now), [gone])
        return found.kept, found.holders.get(gone)

    text = [("1", "x", "y", "2.5"), ("2", "x", "z", None), ("3", "", "z", "n")]
    assert told(("id a a new", text)) == (True, ["new3"])
    more = [(*row, row[3]) for row in text]
    assert told(("id a a new own", more)) == (True, ["new3", "own4"])
    assert told(("id a a new", [(*row[:3], "2.5") for row in text])) == (True, [])
    # Another column's cells, and another order of the two of one header.
    assert told(("id a a new", [("9", *row[1:]) for row in text])) == (False, ["new3"])
    assert told(("id a a new", [(a, c, b, d) for a, b, c, d in text])) == (False, ["new3"])
    # An edit in the first of one header alone.
    assert told(("id a a new", [(a, "q", c, d) for a, _, c, d in text])) == (False, ["new3"])
    assert told(("id a new", [(a, b, d) for a, b, _, d in text])) == (False, ["new2"])
    # Fewer rows, and another order of them.
    assert told(("id a a new", text[:2])) == (False, [])
    assert told(("id a a new", text[::-1])) == (False, [])
    # No header is there still, so that nothing says that the rows are the same ones.
    assert told(("new", [("x",)]), ("gone", [("x",)])) == (False, ["new0"])
    # Without a value nothing is told, and one that had the same values is not where they went.
    assert told(("id new", [("1", ""), ("2", None)]), ("id gone", [(1, None), (2, "")])) == (
        True,
        None,
    )
    # Where one cell ends and the next begins, and an empty cell and none, are told apart.
    ends: Sheet = ("id gone", [("1", "ab"), ("2", "c")])
    assert told(("id new", [("1", "a"), ("2", "bc")]), ends) == (True, [])
    assert told(("id new", [("1", "ab"), ("2", "c")]), ends) == (True, ["new1"])
    none: Sheet = ("id gone", [("1", "x"), ("2", None)])
    assert told(("id new", [("1", "x"), ("2", "")]), none) == (True, [])
    twice: Sheet = ("id too gone", [("1", "x", "x")])
    assert told(("id too new", [("1", "x", "x")]), twice) == (True, ["new2"])
    assert told(("id too", [("1", "x")]), twice) == (True, [])
    # One that is there still has its own values, or they are elsewhere.
    assert told(("id a a new", text), of="id") == (True, ["id0"])
    swapped = [("7", *row[1:3], row[0]) for row in text]
    assert told(("id a a new", swapped), of="id") == (False, ["new3"])


def test_a_column_is_new_by_its_header_or_by_its_id() -> None:
    before = [("key", "key"), ("zip", "zip")]
    assert columns_elsewhere(before, before) == []
    # Another header that gives an id that was there, and the old header under another id.
    assert columns_elsewhere(before, [("key", "key"), ("Zip", "zip")]) == ["zip"]
    assert columns_elsewhere(before, [("zip", "zip"), ("zip", "zip_2")]) == ["zip_2"]
