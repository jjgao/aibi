"""Ids from source names, as the importers assign them (SPEC §5.1, D191, D226).

The rules one by one are in ``tests/core/schema/test_ids.py``; these are the cases the file
importer adds, and the properties every assignment has."""

import itertools
import random
from collections.abc import Iterator, Sequence
from functools import cache
from types import SimpleNamespace
from typing import Any, Literal, NamedTuple, cast, get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import TypeAdapter
from tests.core.importers import older

from aibi.core.importers.run import previous_names
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.ids import Rows, is_identifier, kept_ids, normalise, normalise_names
from aibi.core.schema.limits import MAX_IDENTIFIER
from aibi.core.store.manifest import Manifest

_DESCRIPTOR: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)


def test_compatibility_forms_are_folded_first() -> None:
    assert normalise_names(["\ufb01le", "\uff33\uff49\uff5a\uff45"], "column") == ["file", "size"]


def test_a_suffix_after_a_cut_never_makes_a_double_underscore() -> None:
    long = "a" * 61 + "_b_c"
    first, second = normalise_names([long, long], "column")
    assert first == "a" * 61 + "_b"  # cut to 64, then the trailing _ removed
    assert second == "a" * 61 + "_2"
    assert "__" not in second


def test_repeated_and_empty_names_keep_their_ids_on_re_import() -> None:
    before = ["", "Name", "name", ""]
    first = normalise_names(before, "column")
    assert first == ["c_1", "name", "name_2", "c_4"]
    previous = list(zip(before, first, strict=True))
    again = normalise_names(["name", "", "Extra", "", "Name"], "column", previous)
    assert again == ["name_2", "c_1", "extra", "c_4", "name"]


@given(st.lists(st.text(max_size=80), max_size=12), st.sampled_from(["table", "column"]))
def test_every_assignment_gives_distinct_identifiers(names: list[str], kind: str) -> None:
    ids = normalise_names(names, "table" if kind == "table" else "column")
    assert len(set(ids)) == len(ids) == len(names)
    assert all(is_identifier(found) and len(found) <= MAX_IDENTIFIER for found in ids)
    if kind == "table":
        assert "dataset" not in ids


def _tables(names: list[str], ids: list[str]) -> list[Descriptor]:
    """Tables as an importer writes them, their ``/label`` inferred as their source name."""
    entry = {"status": "imported", "by": "importer:test@1", "at": "2026-01-01T00:00:00Z"}
    return [
        _DESCRIPTOR.validate_python(
            {
                "kind": "table",
                "id": identifier,
                "version": 1,
                "label": name or identifier,
                "fields": {},
                "curation": {"/label": {**entry, "inferred": name}},
            }
        )
        for name, identifier in zip(names, ids, strict=True)
    ]


_NO_TABLES = cast(Manifest, SimpleNamespace(tables=(), sources=()))


def test_repeated_long_table_names_keep_their_ids_on_re_import() -> None:
    long = "a" * 70
    ids = normalise_names([long, long], "table")
    assert ids == ["a" * 64, "a" * 62 + "_2"]
    previous = previous_names(list(reversed(_tables([long, long], ids))), _NO_TABLES)
    assert previous.tables == ((long, "a" * 64), (long, "a" * 62 + "_2"))
    assert normalise_names([long, long], "table", previous.tables) == ids


def test_suffixes_are_ordered_as_numbers_within_one_name() -> None:
    names = ["x_5"] * 3 + ["a"] * 11
    ids = normalise_names(names, "table")
    assert ids[:3] == ["x_5", "x_5_2", "x_5_3"]
    previous = previous_names(_tables(names, ids)[::-1], _NO_TABLES)
    assert [identifier for _, identifier in previous.tables] == [
        "a",
        *(f"a_{n}" for n in range(2, 12)),
        "x_5",
        "x_5_2",
        "x_5_3",
    ]
    assert normalise_names(names, "table", previous.tables) == ids


@given(
    st.lists(
        st.sampled_from(["a", "A", "a_2", "Dataset", "x" * 70, "x" * 63 + "_2", "1a"]),
        max_size=12,
    ),
    st.randoms(use_true_random=False),
)
def test_every_table_keeps_its_id_on_an_unchanged_re_import(names: list[str], order: Any) -> None:
    ids = normalise_names(names, "table")
    tables = _tables(names, ids)
    order.shuffle(tables)
    previous = previous_names(tables, _NO_TABLES)
    assert normalise_names(names, "table", previous.tables) == ids


# --- Chains of imports (D238) --------------------------------------------------------------------
#
# A source here is a list of names; what the k-th occurrence of a name holds is followed from source
# to source by the mark (name, k), as §5.1 promises. The oracle is that a mark in two sources that
# follow each other has one id in both. It reads no order of ids; it shares with the rule only that
# promise. Between two imports nothing is kept but what a release has: its tables' descriptors, by
# id, and its manifest's columns.

_CUT = "k" * 62
FAMILIES: dict[str, tuple[str, ...]] = {
    # Equal, by case alone, by punctuation alone, and a name that is another's suffixed id.
    "alike": ("x", "X!", "x_2", "x_3"),
    # Equal for 64 characters, and a real name that is the suffixed id of the cut one.
    "cut": ("k" * 64 + " one", "k" * 64 + " two", _CUT + "_2", _CUT + "_3"),
    # 64 characters that end as a suffix does.
    "cut to a suffix": (_CUT + "_3", _CUT + "_3!", _CUT + "_2", "k" * 70),
    # Without an ASCII letter or digit, empty, and names that are position ids.
    "nameless": ("\u60a3", "", "{0}_4", "{0} 3 2"),
    # The reserved table id, a digit first, and one that the prefix makes end in ``_`` where cut.
    "prefixed": ("dataset", "1a", "{0}_1a", "1" + "b" * 60 + " c"),
}
"""Names that reach each branch of ``normalise_names``; ``{0}`` is the kind's prefix."""

Kind = older.Kind


def _family(name: str, kind: Kind) -> tuple[str, ...]:
    return tuple(member.format(kind[0]) for member in FAMILIES[name])


def _sources(family: Sequence[str], longest: int) -> Iterator[tuple[str, ...]]:
    for length in range(1, longest + 1):
        yield from itertools.product(family, repeat=length)


_SOURCE = SimpleNamespace(name="t", kind="text", hash="0" * 64)


@cache
def _table(name: str, identifier: str) -> Descriptor:
    return _tables([name], [identifier])[0]


def _previous(names: Sequence[str], ids: Sequence[str], kind: Kind) -> Sequence[tuple[str, str]]:
    """What the next import is told of a release whose source had ``names``."""
    if kind == "table":
        by_id = sorted(zip(ids, names, strict=True))
        return previous_names([_table(name, found) for found, name in by_id], _NO_TABLES).tables
    columns = [SimpleNamespace(name=name, id=found) for name, found in zip(names, ids, strict=True)]
    manifest = SimpleNamespace(
        tables=[SimpleNamespace(id="t", source="t", columns=columns)], sources=[_SOURCE]
    )
    return previous_names([], cast(Manifest, manifest)).columns["t"]


def _chain(sources: Sequence[Sequence[str]], kind: Kind) -> list[list[str]]:
    """The ids of each source, imported one after the other as one dataset."""
    releases = [normalise_names(sources[0], kind)]
    for before, names in itertools.pairwise(sources):
        releases.append(normalise_names(names, kind, _previous(before, releases[-1], kind)))
    return releases


def _moved(sources: Sequence[Sequence[str]], releases: Sequence[list[str]]) -> list[Any]:
    """The marks whose id changed from a source to the next."""
    held = [
        dict(zip(older.marks(n), i, strict=True)) for n, i in zip(sources, releases, strict=True)
    ]
    return [
        (mark, before[mark], after[mark])
        for before, after in itertools.pairwise(held)
        for mark in before.keys() & after.keys()
        if before[mark] != after[mark]
    ]


def _assert_smallest_after(
    names: Sequence[str], ids: Sequence[str], previous: Sequence[tuple[str, str]]
) -> None:
    """A further table of a name that keeps an id has a number that is greater than all those of the
    name's, and the smallest such that is free."""
    held = {name: [found for other, found in previous if other == name] for name in names}
    for at, (name, found) in enumerate(zip(names, ids, strict=True)):
        if not held[name] or normalise(name) or found in held[name]:
            continue
        kept = [i for i, other in zip(ids, names, strict=True) if other == name and i in held[name]]
        earlier = [i for i, other in zip(ids[:at], names, strict=False) if other == name]
        number = older.by_suffix(name, found)
        most = max(older.by_suffix(name, other) for other in {*kept, *earlier})
        assert number > most, (names, ids, previous)
        if found != f"t_{at + 1}":
            between = {f"{found.rpartition('_')[0]}_{n}" for n in range(max(2, most + 1), number)}
            assert between <= {*kept, *ids[:at], *ids}, (names, ids, previous)


@pytest.mark.parametrize("kind", ["table", "column"])
@pytest.mark.parametrize("family", FAMILIES)
def test_every_occurrence_keeps_its_id_over_three_imports(family: str, kind: Kind) -> None:
    """Every first source of one to four names of a family (three, of the cut ones), every changed
    source of one to three, and that one again: 340 by 84 chains, or 84 by 84. A first import gives
    the smallest free ids; a changed one gives a name with a letter or digit others only where the
    smallest free ones would not hold at the changed source sent again, and one without the
    smallest after the name's."""
    names = _family(family, kind)
    longest = 3 if family.startswith("cut") else 4
    chains = 0
    for first in _sources(names, longest):
        start = normalise_names(first, kind)
        assert start == older.smallest_free(first, kind), first
        previous = _previous(first, start, kind)
        for changed in _sources(names, 3):
            chains += 1
            sources = (first, changed, changed)
            second = normalise_names(changed, kind, previous)
            again = normalise_names(changed, kind, _previous(changed, second, kind))
            releases = [start, second, again]
            assert _moved(sources, releases) == [], sources
            assert len(set(second)) == len(second), sources
            assert all(map(is_identifier, second)), sources
            assert kind == "column" or "dataset" not in second, sources
            smallest = older.smallest_free(changed, kind, previous)
            if kind == "table" and family == "nameless":
                _assert_smallest_after(changed, second, previous)
            elif second != smallest:
                read = _previous(changed, smallest, kind)
                assert normalise_names(changed, kind, read) != smallest, sources
    assert chains == (84 if longest == 3 else 340) * 84


@pytest.mark.parametrize("kind", ["table", "column"])
def test_every_occurrence_keeps_its_id_over_longer_chains(kind: Kind) -> None:
    """5,000 chains of two to five sources of up to eight names, each chain's from up to four
    names of all the families."""
    pool = sorted({name for family in FAMILIES for name in _family(family, kind)})
    draw = random.Random(238)
    for _ in range(5_000):
        few = draw.sample(pool, draw.randint(1, 4))
        sources = [draw.choices(few, k=draw.randint(1, 8)) for _ in range(draw.randint(2, 5))]
        assert _moved(sources, _chain(sources, kind)) == [], sources


# --- Releases of either code, and what their files say -------------------------------------------
#
# A table is a name, what its file holds, and a header. A release is made by this code, or by the
# one before D238 was amended, whose rule and whose reading are both written out in ``older``. The
# oracle knows which file each id had, and reads no order of ids.


class File(NamedTuple):
    name: str
    holds: str
    header: str = "h"


Files = tuple[File, ...]


def _names(files: Files) -> list[str]:
    return [file.name for file in files]


def _rows(file: File) -> Rows:
    return Rows("text", file.holds, (file.header,))


def _next(files: Files, ids: Sequence[str], now: Files) -> list[str]:
    """The ids that this code gives ``now``, over a release of ``files``."""
    previous = _previous(_names(files), ids, "table")
    held = {found: _rows(file) for found, file in zip(ids, files, strict=True)}
    kept = kept_ids(_names(now), previous, held, lambda index: _rows(now[index]))
    return normalise_names(_names(now), "table", kept=kept)


def _older(files: Files, ids: Sequence[str], now: Files) -> list[str]:
    return older.smallest_free(_names(now), "table", older.told(_names(files), ids))


def _wrong(files: Files, ids: Sequence[str], now: Files, found: Sequence[str]) -> list[str]:
    """What is wrong with ``found``, the ids of ``now`` over a release of ``files``: a table whose
    file is in both, once under its name, has another id than it had; or, where no more than one
    file has changed, any id has gone to other rows."""
    was = dict(zip(ids, files, strict=True))
    wrong: list[str] = []
    for file, got in zip(now, found, strict=True):
        before = [i for i, earlier in was.items() if earlier == file]
        if len(before) == 1 and now.count(file) == 1 and got != before[0]:
            wrong.append(f"{file} had {before[0]}, has {got}")
    changed = [at for at, pair in enumerate(zip(files, now, strict=False)) if pair[0] != pair[1]]
    if _names(files) == _names(now) and len(changed) <= 1:
        stays = dict(zip(ids, now, strict=True))
        for at, got in enumerate(found):
            # Files that are equal, before or now, can have each other's ids.
            if got not in stays or (stays[got] != now[at] and was[got] != files[at]):
                wrong.append(
                    f"{now[at]} is in the place of {files[at]}, has the id of {was.get(got)}"
                )
    if len(set(found)) != len(found) or not all(map(is_identifier, found)):
        wrong.append("not ids")
    return wrong


def _published(family: Sequence[str]) -> Iterator[tuple[Files, list[str]]]:
    """Every release that the older code made of one source, or of one and then another."""
    seen: set[tuple[Files, tuple[str, ...]]] = set()
    for first in _sources(family, 3):
        start = tuple(map(File, first, "abc"))
        ids = older.smallest_free(first, "table")
        for release in [(start, ids)] + [
            (now, _older(start, ids, now))
            for source in _sources(family, 3)
            for now in [tuple(map(File, source, "pqr"))]
        ]:
            if (key := (release[0], tuple(release[1]))) not in seen:
                seen.add(key)
                yield release


def _edits(files: Files, family: Sequence[str]) -> Iterator[Files]:
    """The same source, and each with one file changed, gone, added, or put in another's place."""
    yield files
    for at, file in enumerate(files):
        yield (*files[:at], file._replace(holds="z"), *files[at + 1 :])
        yield (*files[:at], *files[at + 1 :])
        for name in family:
            yield (*files[:at], File(name, "z"), *files[at:])
        for to in range(at):
            yield (*files[:to], file, *files[to + 1 : at], files[to], *files[at + 1 :])


@pytest.mark.parametrize("family", FAMILIES)
def test_a_file_keeps_its_id_over_every_release_of_the_older_code(family: str) -> None:
    names = _family(family, "table")
    releases = 0
    for files, ids in _published(names):
        releases += 1
        for now in _edits(files, names):
            found = _next(files, ids, now)
            assert _wrong(files, ids, now, found) == [], (files, ids, now, found)
    assert releases >= 360


def _edited(draw: random.Random, files: Files, pool: Sequence[str], new: Iterator[str]) -> Files:
    """``files`` with one to three things done to it."""
    now = list(files)

    def one(name: str) -> File:
        # Now and then the file of another table again.
        if now and draw.random() < 0.1:
            return draw.choice(now)._replace(name=name)
        return File(name, next(new), draw.choice("hi"))

    for _ in range(draw.choice([1, 1, 2, 3])):
        at = draw.randrange(len(now)) if now else 0
        match draw.choice(["changed", "changed", "gone", "added", "exchanged", "renamed", "all"]):
            case "changed" if now:
                now[at] = one(now[at].name)
            case "gone" if len(now) > 1:
                del now[at]
            case "exchanged" if now:
                other = draw.randrange(len(now))
                now[at], now[other] = now[other], now[at]
            case "renamed" if now:
                now[at] = now[at]._replace(name=draw.choice(pool))
            case "all" if now:
                now = [file._replace(holds=next(new)) for file in now]
            case _:
                now.insert(draw.randint(0, len(now)), one(draw.choice(pool)))
    return tuple(now)


def test_a_file_keeps_its_id_over_random_histories() -> None:
    """10,000 histories of up to four imports by either code, then this one: the same source, one
    file changed, and one to three edits, each once more. The names of a history are few, so that
    tables share them."""
    pool = sorted({name for family in FAMILIES for name in _family(family, "table")})
    draw = random.Random(238)
    new = map(str, itertools.count())
    for _ in range(10_000):
        few = draw.sample(pool, draw.randint(1, 3))
        files: Files = ()
        ids: list[str] = []
        for _ in range(draw.randint(1, 4)):
            now = _edited(draw, files or _edited(draw, (), few, new), few, new)
            ids = (_older if draw.random() < 0.6 else _next)(files, ids, now)
            files = now
        at = draw.randrange(len(files))
        for now in (
            files,
            (*files[:at], files[at]._replace(holds=next(new)), *files[at + 1 :]),
            _edited(draw, files, few, new),
        ):
            found = _next(files, ids, now)
            assert _wrong(files, ids, now, found) == [], (files, ids, now, found)
            assert _wrong(now, found, now, _next(now, found, now)) == [], (files, ids, now, found)


Change = Literal["same", "changed", "another header", "gone"]


def _changed(files: Files, changes: Sequence[Change], headers: str) -> list[File | None]:
    """What each file is now, in the files' order, or ``None`` where it is gone."""
    now: list[File | None] = []
    for file, change in zip(files, changes, strict=True):
        other = headers[(headers.index(file.header) + 1) % len(headers)]
        new = file._replace(holds=file.holds.upper())
        now.append(
            {"same": file, "changed": new, "gone": None}.get(change, new._replace(header=other))
        )
    return now


@pytest.mark.parametrize("name", ["a", "\u60a3"])
@pytest.mark.parametrize("count", [2, 3])
def test_only_equal_rows_and_then_the_order_decide(name: str, count: int) -> None:
    """Every release of two or three tables of one name over three headers, with their ids in every
    order: each file the same, changed, changed with another header, or gone, and those left in
    every order. A file that is the same keeps its id, and the headers change nothing."""
    headers = "hij"
    ascending = {"a": ["a", "a_2", "a_3"], "\u60a3": ["t_3", "t_3_2", "t_4"]}[name][:count]
    worse: set[tuple[bool, bool]] = set()
    """Whether the ids come as the files did, and the files as they were."""
    for ids in itertools.permutations(ascending):
        for changes in itertools.product(get_args(Change), repeat=count):
            found: dict[tuple[int, ...], list[str]] = {}
            for told in itertools.product(headers, repeat=count):
                files = tuple(File(name, *pair) for pair in zip("pqr", told, strict=False))
                after = _changed(files, changes, headers)
                left = [at for at, file in enumerate(after) if file is not None]
                # The headers change nothing, so the orders are tried with one set of them.
                for order in itertools.permutations(left) if len(set(told)) == 1 else [left]:
                    now = tuple(file for at in order if (file := after[at]) is not None)
                    got = _next(files, ids, now)
                    assert found.setdefault(tuple(order), got) == got, (files, ids, now)
                    old = _older(files, ids, now)
                    for at, new, before in zip(order, got, old, strict=True):
                        if changes[at] == "same":
                            assert new == ids[at], (files, ids, now)
                        elif before == ids[at] != new:
                            worse.add((list(ids) == ascending, list(order) == left))
    # Where the older code leaves a changed file its id and this code does not, one of these holds:
    # the ids do not come as the files did, the files have changed places, or the name has no letter
    # or digit, whose ids the older code read in another order. Rows decide none of them.
    plain = (True, True)
    every = set(itertools.product([True, False], repeat=2))
    assert (
        worse
        == {
            ("a", 2): set[tuple[bool, bool]](),
            ("a", 3): every - {plain},
            ("\u60a3", 2): every - {(False, False)},
            ("\u60a3", 3): every,
        }[name, count]
    )


def _files(*held: str, name: str = "\u60a3") -> Files:
    """Tables of one name, each by what it holds and its header, if not ``h``."""
    return tuple(File(name, *part.split()) for part in held)


@pytest.mark.parametrize(
    ("files", "ids", "now", "expected"),
    [
        # Every file has changed: the order of the ids, whatever the headers are.
        (("a", "b i"), ["t_1", "t_2"], ("x i", "y"), ["t_1", "t_2"]),
        (("a", "b i"), ["t_3_2", "t_3"], ("x", "y i"), ["t_3", "t_3_2"]),
        # One has gone and one is new, or it has changed and moved: it takes the id left.
        (("a", "b i"), ["t_1", "t_2"], ("x", "a"), ["t_2", "t_1"]),
        (("a", "b"), ["t_1", "t_2"], ("b", "x"), ["t_2", "t_1"]),
        # One more, before the one that has not changed.
        (("a", "b"), ["t_1", "t_2"], ("x", "y", "b"), ["t_1", "t_2_3", "t_2"]),
        # Two files have changed, and the third's place shows the order of the suffixes.
        (("a", "b", "c"), ["t_5_2", "t_3", "t_4"], ("x", "b", "y"), ["t_5_2", "t_3", "t_4"]),
        # The same, and equal suffixes came by id then, ``t_10_2`` before ``t_9_2``.
        (
            ("a", "b", "c"),
            ["t_10_2", "t_11_2", "t_9_2"],
            ("x", "b", "y"),
            ["t_10_2", "t_11_2", "t_9_2"],
        ),
        # The same with the third in its place by both, or in none: the order of the ids.
        (("a", "b", "c"), ["t_3_2", "t_3", "t_9"], ("x", "y", "c"), ["t_3", "t_3_2", "t_9"]),
        (("a", "b"), ["t_3_2", "t_3"], ("x", "y"), ["t_3", "t_3_2"]),
        # Equal files, of which none is known from the other, and one that has changed.
        (("a", "a", "b"), ["t_1", "t_2", "t_3"], ("a", "a", "x"), ["t_1", "t_2", "t_3"]),
        (("a", "a", "b"), ["t_1", "t_2", "t_3"], ("b", "a", "a"), ["t_3", "t_1", "t_2"]),
        (("a", "a"), ["t_3_2", "t_3"], ("a", "x"), ["t_3", "t_3_2"]),
        (("a", "a"), ["t_3_2", "t_3"], ("a", "a"), ["t_3", "t_3_2"]),
        # Fewer of them than there were show nothing, and the one left can lose both their ids.
        (("c", "a", "a", "b"), ["t_1", "t_2", "t_3", "t_4"], ("b", "a"), ["t_4", "t_1"]),
    ],
)
def test_what_decides_a_name_s_ids(
    files: tuple[str, ...], ids: list[str], now: tuple[str, ...], expected: list[str]
) -> None:
    assert _next(_files(*files), ids, _files(*now)) == expected


def test_the_kind_and_the_columns_are_part_of_what_a_table_is_read_from() -> None:
    previous = [("x", "x"), ("x", "x_2")]
    text = Rows("text", "0", ("a", "b"))
    for other in (
        Rows("rows", "0", ("a", "b")),
        Rows("text", "1", ("a", "b")),
        Rows("text", "0", ("a", "c")),
        Rows("text", "0", ("b", "a")),
    ):
        now = [other, text]
        assert kept_ids(["x", "x"], previous, {"x": text, "x_2": other}, now.__getitem__) == [
            "x_2",
            "x",
        ]


def test_a_name_with_one_table_or_no_id_asks_for_no_rows() -> None:
    def rows(_: int) -> Rows:
        raise AssertionError

    names = ["b", "a", "c", "c"]
    kept = ["b", "a", None, None]
    assert kept_ids(names, [("a", "a"), ("b", "b"), ("d", "d")], {}, rows) == kept


def test_a_further_table_comes_after_in_both_orders() -> None:
    """One more table of a name has a greater suffix than the others too, so that neither order puts
    it before them."""
    files = (File("t_5", "s"), *_files("p", "q"))
    now = (File("t_5", "s"), File("a", "o"), *_files("p", "q", "r"))
    found = _next(files, ["t_5", "t_3_2", "t_3"], now)
    assert found == ["t_5", "a", "t_3_2", "t_3", "t_5_4"]
    assert _next(now, found, now) == found


@pytest.mark.parametrize(
    ("kept", "position", "further"),
    [
        # Its own position, where that is after both the last position and the last suffix.
        (["t_5", "t_4_9"], 10, "t_10"),
        (["t_5", "t_4_9"], 9, "t_9_10"),
        (["t_5", "t_4_9"], 7, "t_7_10"),
        # A position before the last one, whichever of the earlier tables has that.
        (["t_7_2", "t_5"], 6, "t_7_6"),
        (["t_3_2", "t_3"], 3, "t_3_4"),
        # The greatest suffix, whichever has that.
        (["t_5", "t_4_2"], 4, "t_5_6"),
    ],
)
def test_a_further_table_after_two_orders(kept: list[str], position: int, further: str) -> None:
    fillers = [f"f{n}" for n in range(position - 3)]
    names = ["\u60a3", "\u60a3", *fillers, "\u60a3"]
    ids = normalise_names(names, "table", [("\u60a3", found) for found in kept])
    assert ids == [*kept, *fillers, further]
    # And one more, at its own position, with a greater suffix again.
    names += ["last", "\u60a3"]
    ids = normalise_names(names, "table", [("\u60a3", found) for found in kept])
    assert older.by_suffix("\u60a3", ids[-1]) > older.by_suffix("\u60a3", further)
    assert ids[-2] == "last"


@pytest.mark.parametrize(
    ("sources", "ids"),
    [
        # A name that was x_2 has gone: the third x does not go before the second.
        ([["x", "x_2", "x"], ["x", "x", "x"]], ["x", "x_3", "x_4"]),
        # The first x of a changed source keeps x_2, and x is free: the second goes after.
        ([["X", "x"], ["x", "x"]], ["x_2", "x_3"]),
        # The same, where the next suffix gives back the name's own 64 characters.
        ([[_CUT + "_3!", _CUT + "_3"], [_CUT + "_3"] * 2], [_CUT + "_2", _CUT + "_4"]),
        # Without a letter or digit: a suffix is not a position, first import and the same again.
        ([["t_5", "a", "\u60a3", "b", "\u60a3"]] * 2, ["t_5", "a", "t_3", "b", "t_5_2"]),
        # A further one at a smaller position than an earlier one's id has goes after it, there.
        ([["a", "b", "\u60a3"], ["\u60a3", "\u60a3"]], ["t_3", "t_3_4"]),
        # And at a larger position it takes its own.
        ([["\u60a3"], ["\u60a3", "a", "\u60a3"]], ["t_1", "a", "t_3"]),
        # Positions are numbers.
        ([["\u60a3"] * 11] * 2, [f"t_{n}" for n in range(1, 12)]),
    ],
)
def test_a_further_table_of_a_name_goes_after_its_earlier_ones(
    sources: list[list[str]], ids: list[str]
) -> None:
    releases = _chain([*sources, sources[-1]], "table")
    assert releases[1:] == [ids] * len(releases[1:])


def test_ids_of_a_pack_s_own_keep_the_order_they_had() -> None:
    """A pack's importer may name its tables as it likes: the number an id ends in orders it, as
    before, and a further table of the name goes after it."""
    ids = ["birds", "birds_north_2", "birds_10"]
    before = previous_names(_tables(["Birds"] * 3, ids)[::-1], _NO_TABLES)
    assert before.tables == tuple(("Birds", found) for found in ids)
    assert list(before.tables) == older.told(["Birds"] * 3, ids)
    assert normalise_names(["Birds"] * 4, "table", before.tables) == [*ids, "birds_11"]
    plain = previous_names(_tables(["Birds"] * 2, ["avian", "birds"]), _NO_TABLES)
    found = normalise_names(["Birds"] * 3, "table", plain.tables)
    assert found == ["avian", "birds", "birds_2"]


@pytest.mark.parametrize("digits", [10, 57, 62])
def test_a_number_that_leaves_no_room_is_not_counted_on(digits: int) -> None:
    for name, kept, further in (
        ("x", "x_" + "9" * digits, "x_2"),
        ("\u60a3", "x_" + "9" * digits, "t_2"),
        ("\u60a3", "t_" + "9" * digits, "t_2"),
    ):
        before = previous_names(_tables([name], [kept]), _NO_TABLES)
        ids = normalise_names([name, name], "table", before.tables)
        assert ids == [kept, further]
        assert is_identifier(ids[1])
        again = previous_names(_tables([name] * 2, ids)[::-1], _NO_TABLES)
        assert normalise_names([name, name], "table", again.tables) == ids


def test_the_greatest_number_that_is_read_leaves_an_identifier() -> None:
    """One more than it is not read, but it is an id, and is found without counting up to it."""
    most = "9" * 9
    assert normalise_names(["x"] * 2, "table", [("x", f"x_{most}")]) == [
        f"x_{most}",
        "x_1000000000",
    ]
    kept = [("\u60a3", "t_3"), ("\u60a3", f"survey_{most}")]
    ids = normalise_names(["\u60a3"] * 3, "table", kept)
    assert ids == ["t_3", f"survey_{most}", "t_3_1000000000"]
