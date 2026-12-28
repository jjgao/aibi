"""What is set on a table or a column that a re-import would give to another one (SPEC D476, D238,
D239, D472): the pure rule, over an enumerated domain of names and of what became of each table, and
what counts as set. ``tests/core/operator/test_curation_moved.py`` has it through the router.

**The domain.** A release is one to three tables of two names, ``NAMES``, whose pairs reach each way
in which ``ids.normalise_names`` gives an id: equal names, one that is the other with a suffix,
case, signs, a cut at 64 characters, a leading digit, and names without a letter from a to z, whose
id is their position, the empty one among them. In the source of the re-import each of the tables is
gone, or there unchanged or changed, with or without a copy of its rows as they were, at any
position, under either name, and up to two stand there with any that are new: every such pair, in an
archive and in a folder, and for tables that all had the same rows. Up to three stand there in
``tests/core/flagsweep/test_moves_wide.py``, which a job of its own runs.
``test_over_random_histories`` adds releases that are made by one to five imports, by the rule of
D238 as it is and as it was before it was amended, with files of two sets of headers, and of each:
the source again, one file changed, any edit, every file refreshed under its headers, and that with
an edit. Of a table's columns there are the same pairs of lists of headers.

**The oracle** is a mark: each table and each column is somebody's, and the rule does not see whose.
Everything is set, one id at a time. Where the id would go to another mark, or the mark comes under
the name it had with another id, it has to be asked for, there or at the id that the mark may have
now; and where a table is gone and its rows, as they were, come under an id that had not got them,
there. It lets pass what D476 states: a name that occurs once on each side, a place that is
recorded, rows that are the same, where no other table of the name can be the one as it is now, and
columns whose headers are the same list (``unseen``, which shares that with the rule). Nothing may
be asked for where every table is there as it was.

**The way out**, for every one of them, all of it set: the release's tables each under the name and
at the place it had, one of them changed at a time, then what is gone left out, and then every other
table under a name of its own. At no step is anything asked for that is not true to say, and at the
end each mark has the id it had, but where its rows were those of another too (what was set on it is
then asked for as lost). So nobody has to say what is not true.

Mutants: a gone table's rows not looked for, found where they were before as well, or asked for at
the id that has its name; the rows or the name held to a set and not to the one of the id; names
compared after normalising; an id that is gone not asked for; equal tables, of which one is gone,
taken for known; a repeated header known; the lists compared with the headers that the other lacks;
a column of a table that has moved left out; each thing that is set, and each thing that it names,
left out."""

import itertools
import random
from collections import Counter
from collections.abc import Iterator, Sequence
from typing import NamedTuple

import pytest
from tests.core.importers.older import smallest_free, told

from aibi.core.schema.ids import Rows, assignment_order, kept_ids, normalise_names
from aibi.core.store.identity import Traits, columns_elsewhere
from aibi.core.store.moves import passing

LONG = "v" * 64
NAMES = {
    "a suffix": ("visits", "visits 2"),
    "case": ("Visits", "visits"),
    "signs": ("visits!", "visits"),
    "a cut": (f"{LONG}a", f"{LONG}b"),
    "a digit": ("2 visits", "t 2 visits"),
    "no letter": ("\u60a3", "\u60a3\u8005"),
    "empty": ("", "!"),
}


class File(NamedTuple):
    """A table in a source: its name, whose it is, and the version of its rows."""

    name: str
    mark: int
    version: str
    header: str = "h"


Files = tuple[File, ...]


class Release(NamedTuple):
    files: Files
    ids: tuple[str, ...]


def imported(base: Release | None, new: Files, *, older: bool = False) -> Release:
    """``new`` over ``base``, with the ids that the importer gives."""
    names = [each.name for each in new]
    if base is None:
        return Release(new, tuple(normalise_names(names, "table")))
    pairs = [each.name for each in base.files], base.ids
    if older:
        return Release(new, tuple(smallest_free(names, "table", told(*pairs))))
    previous = sorted(sorted(zip(*pairs, strict=True), key=lambda pair: pair[1]), key=_order)
    held = {i: _rows(each) for i, each in zip(base.ids, base.files, strict=True)}
    kept = kept_ids(names, previous, held, lambda index: _rows(new[index]))
    return Release(new, tuple(normalise_names(names, "table", kept=kept)))


def _order(pair: tuple[str, str]) -> tuple[str, tuple[int, int]]:
    return pair[0], assignment_order(pair[0], pair[1], "table")


def _rows(each: File) -> Rows:
    return Rows("text", each.version, (each.header,))


def _path(files: Files, index: int) -> str:
    """The file's path in a folder: its name, and an extension where another has the name."""
    each = files[index]
    before = sum(other.name == each.name for other in files[:index])
    return each.name + (".csv", ".tsv", ".txt")[before]


def _traits(release: Release, *, folder: bool) -> dict[str, Traits]:
    return {
        i: Traits(
            each.name,
            "file",
            (_path(release.files, at),) if folder else None,
            ("text", each.version, each.header),
        )
        for at, (i, each) in enumerate(zip(release.ids, release.files, strict=True))
    }


def asked(base: Release, new: Release, *, folder: bool = False) -> dict[str, set[str]]:
    """By each id of the release, the ids that are asked for where something is set on it."""
    moved, gone, renamed = passing(
        _traits(base, folder=folder), _traits(new, folder=folder), ({}, {})
    )
    moved |= renamed.keys()
    return {i: ({i} & moved) | {*gone.get(i, ())} for i in base.ids}


# --- The oracle ----------------------------------------------------------------------------------


def unseen(base: Release, new: Release, table: str, *, folder: bool) -> bool:
    """Whether D476 says that ``table`` is known although its rows are others: its name occurs once
    on each side; or its place is recorded, and its rows are none that another table had; and the
    rows that it had have come under no other id."""
    was, now = base.ids.index(table), new.ids.index(table)
    if under_another(base, new, table):
        return False
    name = base.files[was].name
    if new.files[now].name != name:
        return False
    if all(sum(each.name == name for each in side.files) == 1 for side in (base, new)):
        return True
    versions = [each.version for each in base.files]
    return (
        folder
        and _path(base.files, was) == _path(new.files, now)
        and new.files[now].version not in versions
    )


def strays(base: Release, new: Release, table: str, *, folder: bool) -> bool:
    """Whether what is set on ``table`` would leave the one it is set on."""
    at = base.ids.index(table)
    was = base.files[at]
    mine = next((n for n, each in enumerate(new.files) if each.mark == was.mark), None)
    # In a folder a file is what its path is.
    here = (
        mine is not None
        and new.files[mine].name == was.name
        and not (folder and _path(new.files, mine) != _path(base.files, at))
    )
    if table not in new.ids:
        return here or under_another(base, new, table)
    holder = new.files[new.ids.index(table)]
    if holder.mark == was.mark or unseen(base, new, table, folder=folder):
        return False
    if holder.version != was.version:
        return True
    # The rows that the id had, and another has them: no matter which, but where the one that it was
    # on is there with others.
    return here and mine is not None and new.files[mine].version != was.version


def under_another(base: Release, new: Release, table: str) -> bool:
    """Whether the rows of ``table`` come as they were under an id that had not got them."""
    had = {i: each.version for i, each in zip(base.ids, base.files, strict=True)}
    return any(
        each.version == had[table] != had.get(i) for i, each in zip(new.ids, new.files, strict=True)
    )


def true(base: Release, new: Release, table: str) -> bool:
    """Whether it is true to say that ``table`` is the same table still. Of tables that had the same
    rows either is."""
    was, now = base.files[base.ids.index(table)], new.files[new.ids.index(table)]
    return was.mark == now.mark or was.version in {
        each.version for each in base.files if each.mark == now.mark
    }


def wrong(base: Release, new: Release, *, folder: bool = False) -> Iterator[str]:
    found = asked(base, new, folder=folder)
    for table, ids in found.items():
        if not ids and strays(base, new, table, folder=folder):
            yield f"what is set on {table} goes to another, and nobody is asked"
        if table not in new.ids and (table in ids) is not under_another(base, new, table):
            yield f"{table} is gone, and its rows are not, or they are and it is asked for"
        if table not in new.ids and table in ids:
            if len(ids) > 1:
                yield f"the rows say where {table} is, and another is asked about"
            continue
        if not ids <= {*base.ids} & {*new.ids}:
            yield "an id is asked for that one of the two does not have"
        name = base.files[base.ids.index(table)].name
        if table not in new.ids and any(new.files[new.ids.index(i)].name != name for i in ids):
            yield f"{table} is gone, and is looked for in a table of another name"
    if _as_it_was(base, new, folder=folder) and any(found.values()):
        yield "every table is there as it was, and somebody is asked"
    yield from way_out(base, new.files, folder=folder)


def _as_it_was(base: Release, new: Release, *, folder: bool) -> bool:
    """Whether every table is there as it was, and what is new has another name, or the place of the
    one that had the name before says which that is."""
    left = Counter(new.files)
    if any(left[each] < count for each, count in Counter(base.files).items()):
        return False
    added = {each.name for each, count in left.items() if count > base.files.count(each)}
    return all(
        each.name not in added
        or (
            folder
            and _path(base.files, at)
            in {_path(new.files, n) for n, other in enumerate(new.files) if other == each}
        )
        for at, each in enumerate(base.files)
    )


def way_out(base: Release, new: Files, *, folder: bool) -> Iterator[str]:
    """What is amiss with doing what a refusal says, until the source is ``new``."""
    after = {each.mark: each for each in new}
    stay = {
        each.mark
        for each in base.files
        if each.mark in after and after[each.mark].name == each.name
    }
    release = base

    def step(files: Files) -> Iterator[str]:
        nonlocal release
        found = imported(release, files)
        for ids in asked(release, found, folder=folder).values():
            if any(table not in found.ids or not true(release, found, table) for table in ids):
                yield f"only what is not true to say is a way forward: {release} {found}"
        release = found

    for at, each in enumerate(base.files):
        if each.mark in stay and after[each.mark] != each:
            files = list(release.files)
            files[at] = after[each.mark]
            yield from step(tuple(files))
    for each in base.files:
        if each.mark not in stay and len(release.files) > 1:
            yield from step(tuple(one for one in release.files if one.mark != each.mark))
    if stay:
        own = tuple(each._replace(name=f"own{each.mark}") for each in new if each.mark not in stay)
        yield from step(release.files + own)
        ids = {each.mark: i for each, i in zip(release.files, release.ids, strict=True)}
        for each, table in zip(base.files, base.ids, strict=True):
            alone = sum(one.version == each.version for one in base.files) == 1
            if each.mark in stay and alone and ids[each.mark] != table:
                yield f"{table} is not where it was"


# --- Over every pair of sources ------------------------------------------------------------------


def _bases(names: Sequence[str], *, equal: bool, longest: int = 3) -> Iterator[Files]:
    for count in range(1, longest + 1):
        for given in itertools.product(names, repeat=count):
            yield tuple(
                File(name, mark, "same" if equal else f"{mark}") for mark, name in enumerate(given)
            )


COPY = 10
"""What is added to a table's mark for a copy of its rows as they were, which is another table."""


def _sources(base: Files, names: Sequence[str], longest: int = 3) -> Iterator[Files]:
    of = [(each.mark, version) for each in base for version in (each.version, f"{each.mark}*")]
    copies = {(COPY + each.mark, each.version) for each in base}
    of += [(9, "new"), (8, "new too"), *sorted(copies)]
    for count in range(1, longest + 1):
        for given in itertools.product(of, repeat=count):
            marks = {mark for mark, _ in given}
            if len(marks) < count or (8 in marks and max(marks) >= COPY):
                continue
            for called in itertools.product(names, repeat=count):
                yield tuple(
                    File(name, mark, version)
                    for name, (mark, version) in zip(called, given, strict=True)
                )


@pytest.mark.parametrize("equal", [False, True], ids=["rows of their own", "the same rows"])
@pytest.mark.parametrize("names", NAMES)
def test_nothing_that_is_set_goes_to_another_unless_somebody_is_asked(
    names: str, equal: bool
) -> None:
    check_names(names, equal=equal, longest=2)


def check_names(names: str, *, equal: bool, longest: int) -> None:
    """One or two tables, and sources of up to ``longest``, in an archive and in a folder."""
    pair = NAMES[names]
    count = asks = 0
    for files in _bases(pair, equal=equal, longest=2):
        base = imported(None, files)
        for source in _sources(files, pair, longest):
            new = imported(base, source)
            for folder in (False, True):
                assert not (amiss := [*wrong(base, new, folder=folder)]), (base, new, folder, amiss)
                count += 1
                asks += any(asked(base, new, folder=folder).values())
    assert 0 < asks < count


def test_rows_that_two_tables_had_do_not_tell_which_of_them_is_left() -> None:
    """Whatever their names: ``A`` has the id of ``a``, and is either under a new name; one that
    has its own name still is told by it."""
    a, b, left = File("a", 0, "0"), File("b", 1, "0"), File("A", 1, "0")
    base = imported(None, (a, b))
    for folder in (False, True):
        assert asked(base, imported(base, (left,)), folder=folder)["a"] == {"a"}
        assert asked(base, imported(base, (left, b)), folder=folder)["a"] == set()
        assert asked(base, imported(base, (a,)), folder=folder)["a"] == set()


def test_nor_do_as_many_in_all_where_fewer_have_the_name() -> None:
    """One of two equal files of a name has another name now, and either may be the one."""
    base = imported(None, (File("a", 0, "0"), File("a", 1, "0")))
    new = imported(base, (File("a", 1, "0"), File("b", 0, "0")))
    assert (base.ids, new.ids) == (("a", "a_2"), ("a", "b"))
    assert "a" in asked(base, new)["a"]


def test_a_file_that_changes_at_its_place_beside_an_equal_one_that_does_not_is_known() -> None:
    """The rows that it had are where they were as well, so nothing says that it went there."""
    a, b = File("a", 0, "0"), File("a", 1, "0")
    base = imported(None, (a, b))
    new = imported(base, (a._replace(version="1"), b))
    assert asked(base, new, folder=True) == {"a": set(), "a_2": set()}
    assert asked(base, new) == {"a": {"a"}, "a_2": {"a_2"}}


def test_a_table_whose_rows_come_under_another_name_is_asked_for_there_alone() -> None:
    """Not at the id of the one that has its name now: the rows say where it is."""
    base = imported(None, (File("a", 0, "0"), File("a", 1, "1")))
    new = imported(base, (File("a", 1, "2"), File("b", 11, "1")))
    assert (base.ids, new.ids) == (("a", "a_2"), ("a", "b"))
    for folder in (False, True):
        assert asked(base, new, folder=folder)["a_2"] == {"a_2"}


def test_nor_of_three_tables_of_one_name() -> None:
    """Of three, one or two can be told and the others not: with one name, of rows of their own, of
    which two or all three are the same."""
    for versions in THREE:
        check_three("visits", versions, longest=2)


THREE = ("012", "001", "010", "000")
"""The rows of three tables of one name."""


def check_three(name: str, versions: str, *, longest: int) -> None:
    files = tuple(File(name, mark, version) for mark, version in enumerate(versions))
    base = imported(None, files)
    for source in _sources(files, (name, "visits 2"), longest):
        new = imported(base, source)
        assert not (amiss := [*wrong(base, new)]), (base, new, amiss)


# --- Over random histories -----------------------------------------------------------------------

POOL = ("\u60a3", "\u60a3", "\u60a3", "\u8840", "", "x", "t 3", "t_5", "t 4 2", "t_2", "b", "y")


class History:
    """A random source, and random edits of it: a file is changed, goes, or comes at any place, two
    of a name change places, or all do."""

    def __init__(self, seed: int) -> None:
        self.draw = random.Random(seed)
        self.marks = itertools.count()
        self.versions = itertools.count()

    def file(self, mark: int | None = None, name: str | None = None, header: str = "") -> File:
        shared = mark is None and self.draw.random() < 0.1
        return File(
            self.draw.choice(POOL) if name is None else name,
            next(self.marks) if mark is None else mark,
            "shared" if shared else f"{next(self.versions)}",
            header or self.draw.choice("hhi"),
        )

    def source(self) -> Files:
        return tuple(self.file() for _ in range(self.draw.randint(1, 7)))

    def changed(self, each: File) -> File:
        return each._replace(version=f"{next(self.versions)}")

    def edited(self, files: Files) -> Files:
        now = list(files)
        for _ in range(self.draw.randint(1, 3)):
            what, at = self.draw.choice("cccgaasp"), self.draw.randrange(len(now))
            if what == "c":
                now[at] = self.file(now[at].mark, now[at].name)
            elif what == "g" and len(now) > 1:
                del now[at]
            elif what == "a":
                now.insert(self.draw.randint(0, len(now)), self.file())
            elif what == "s":
                alike = [n for n, each in enumerate(now) if each.name == now[at].name]
                other = self.draw.choice(alike)
                now[at], now[other] = now[other], now[at]
            elif what == "p" and self.draw.random() < 0.2:
                self.draw.shuffle(now)
        return tuple(now)


def test_over_random_histories() -> None:
    check_histories(range(500))


def check_histories(seeds: range) -> None:
    others = 0
    for seed in seeds:
        history = History(seed)
        base = imported(None, history.source())
        for _ in range(history.draw.randint(0, 4)):
            older = history.draw.random() < 0.5
            base = imported(base, history.edited(base.files), older=older)
        at = history.draw.randrange(len(base.files))
        one = (*base.files[:at], history.changed(base.files[at]), *base.files[at + 1 :])
        refreshed = tuple(history.changed(each) for each in base.files)
        for source in (
            base.files,
            one,
            history.edited(base.files),
            refreshed,
            history.edited(refreshed),
        ):
            new = imported(base, source)
            assert not (amiss := [*wrong(base, new)]), (seed, base, new, amiss)
        new = imported(base, refreshed)
        others += sum(a != b for a, b in zip(base.ids, new.ids, strict=True))
    # What the order alone cannot tell is there, so that this is about something.
    assert others > len(seeds) // 50


# --- Columns ------------------------------------------------------------------------------------

HEADERS = {
    **{name: pair for name, pair in NAMES.items() if name != "a digit"},
    "a digit": ("2 a", "c 2 a"),
    "positions": ("\u57ce\u5e02", "\u90ae\u7f16"),
}
Column = tuple[str, int]
"""A column's header, and whose it is."""


def _columns(
    given: Sequence[Column], previous: Sequence[tuple[str, str]] | None = None
) -> list[tuple[str, str]]:
    headers = [header for header, _ in given]
    return [*zip(headers, normalise_names(headers, "column", previous), strict=True)]


def _known_lists(was: Sequence[Column], now: Sequence[Column], header: str) -> bool:
    """What D476 says of a header that both have: it occurs once on each side, or the headers that
    both have are one list, a repeated one as often on each."""
    old, new = ([each for each, _ in side] for side in (was, now))
    return old.count(header) == new.count(header) == 1 or [h for h in old if h in new] == [
        h for h in new if h in old
    ]


@pytest.mark.parametrize("headers", HEADERS)
def test_nothing_that_is_set_goes_to_another_column_unless_somebody_is_asked(headers: str) -> None:
    pair = HEADERS[headers]
    table = {"t": Traits("t", "file", None, None)}
    asks = unseen_swaps = 0
    for count in range(1, 4):
        for given in itertools.product(pair, repeat=count):
            was: list[Column] = [(header, mark) for mark, header in enumerate(given)]
            base = _columns(was)
            for now in _lists(count, pair):
                new = _columns(now, base)
                moved, gone, _ = passing(table, table, ({"t": base}, {"t": new}))
                had = {header for header, _ in base}, {column for _, column in base}
                fresh = columns_elsewhere(base, new)
                assert fresh == [c for h, c in new if h not in had[0] or c not in had[1]]
                holders = {column: at for at, (_, column) in enumerate(new)}
                alone = {
                    f"t.{column}"
                    for header, column in base
                    if [h for h, _ in was].count(header) == [h for h, _ in now].count(header) == 1
                }
                assert not alone & moved, (was, now, base, new)
                for (header, mark), (_, column) in zip(was, base, strict=True):
                    here = [each for each, whose in now if whose == mark]
                    if column in holders:
                        found = {f"t.{column}"} & moved
                        stray = now[holders[column]][1] != mark
                        known = now[holders[column]][0] == header and _known_lists(was, now, header)
                    else:
                        # Its values are there, under the header that it had or under another. One
                        # that is under a header, and an id, that the table had, nobody sees.
                        found = {*gone[f"t.{column}"], *fresh}
                        stray = bool(here)
                        known = stray and here != [header] and not fresh
                    unseen_swaps += stray and known
                    assert not stray or found or known, (was, now, base, new, column)
                    asks += bool(found)
                left = [each for each in was if each in now]
                shared = {header for header, _ in was} & {header for header, _ in now}
                if [each for each in (*was, *now) if each[0] in shared] == [*left, *left]:
                    still = {
                        f"t.{column}"
                        for each, (_, column) in zip(was, base, strict=True)
                        if each in left
                    }
                    assert not still & moved, (was, now, base, new)
    assert asks > 0 < unseen_swaps


def _lists(count: int, pair: Sequence[str]) -> Iterator[list[Column]]:
    for length in range(1, 4):
        for marks in itertools.permutations([*range(count), 8, 9], length):
            for given in itertools.product(pair, repeat=length):
                yield [*zip(given, marks, strict=True)]


@pytest.mark.parametrize("headers", HEADERS)
def test_columns_sent_as_the_refusal_says_keep_what_is_set_on_them(headers: str) -> None:
    """Every column that the release has under its header and in its order, an empty one for one
    that is gone, and any other under a header of its own, at any place: nothing is asked for."""
    table = {"t": Traits("t", "file", None, None)}
    for count in range(1, 4):
        for given in itertools.product(HEADERS[headers], repeat=count):
            base = _columns([(header, mark) for mark, header in enumerate(given)])
            for places in itertools.combinations_with_replacement(range(count + 1), 2):
                now = [*given]
                for n, at in enumerate(reversed(places)):
                    now.insert(at, f"own {n}")
                new = _columns([(header, 0) for header in now], base)
                assert passing(table, table, ({"t": base}, {"t": new}))[0] == set()
                assert [pair for pair in new if not pair[0].startswith("own")] == base
