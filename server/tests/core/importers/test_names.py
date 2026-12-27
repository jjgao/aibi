"""Ids from source names, as the importers assign them (SPEC §5.1, D191, D226).

The rules one by one are in ``tests/core/schema/test_ids.py``; these are the cases the file
importer adds, and the properties every assignment has."""

import itertools
import random
from collections.abc import Iterator, Sequence
from functools import cache
from types import SimpleNamespace
from typing import Any, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import TypeAdapter
from tests.core.importers import older

from aibi.core.importers.run import previous_names
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.ids import Rows, is_identifier, normalise_names, settled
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
    # The reserved table id, and a digit first.
    "prefixed": ("Dataset", "dataset", "1a", "{0}_1a"),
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


@pytest.mark.parametrize("kind", ["table", "column"])
@pytest.mark.parametrize("family", FAMILIES)
def test_every_occurrence_keeps_its_id_over_three_imports(family: str, kind: Kind) -> None:
    """Every first source of one to four names of a family, every changed source of one to three,
    and that one again: 340 by 84 chains for each family and kind. And the ids are another than
    the smallest free ones only where those would not hold at the changed source sent again."""
    names = _family(family, kind)
    chains = 0
    for first in _sources(names, 4):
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
            if second != smallest:
                read = _previous(changed, smallest, kind)
                assert normalise_names(changed, kind, read) != smallest, sources
    assert chains == 340 * 84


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


# --- Releases from before D238 was amended -------------------------------------------------------
#
# A table is a name and what its file holds. The releases are made by the old rule and the old
# reading, both written out in ``older``; the new code is then given the same source, or one with
# one file changed, added or gone. The oracle knows which file each id had, and what the old code
# would have done.

Files = tuple[tuple[str, str], ...]
"""A source: each table's name and the content of its file."""


def _names(files: Files) -> list[str]:
    return [name for name, _ in files]


def _next(files: Files, ids: Sequence[str], now: Files, *, guarded: bool = True) -> list[str]:
    """The ids that the new code gives ``now``, over a release of ``files``."""
    previous = _previous(_names(files), ids, "table")
    if guarded:
        held: dict[str, Rows] = {i: (content,) for i, (_, content) in zip(ids, files, strict=True)}
        previous = settled(previous, _names(now), held, lambda index: (now[index][1],))
    return normalise_names(_names(now), "table", previous)


def _older(files: Files, ids: Sequence[str], now: Files) -> list[str]:
    return older.smallest_free(_names(now), "table", older.told(_names(files), ids))


def _published(family: Sequence[str]) -> Iterator[tuple[Files, list[str]]]:
    """Every release that the old code made of one source, or of one and then another."""
    seen: set[tuple[Files, tuple[str, ...]]] = set()
    for first in _sources(family, 4):
        ids = older.smallest_free(first, "table")
        start = tuple(zip(first, "abcd", strict=False))
        for release in [(start, ids)] + [
            (now, _older(start, ids, now))
            for source in _sources(family, 3)
            for now in [tuple(zip(source, "pqr", strict=False))]
        ]:
            if (key := (release[0], tuple(release[1]))) not in seen:
                seen.add(key)
                yield release


def _edits(files: Files, family: Sequence[str]) -> Iterator[tuple[str, Files]]:
    yield "same", files
    for at, (name, _) in enumerate(files):
        yield "changed", (*files[:at], (name, "z"), *files[at + 1 :])
        if len(files) > 1:
            yield "gone", (*files[:at], *files[at + 1 :])
    for at in range(len(files) + 1):
        for name in family:
            yield "added", (*files[:at], (name, "z"), *files[at:])


@pytest.mark.parametrize("family", FAMILIES)
def test_what_the_old_code_kept_in_place_stays(family: str) -> None:
    names = _family(family, "table")
    guarded = moving = 0
    for files, ids in _published(names):
        was = {content: identifier for (_, content), identifier in zip(files, ids, strict=True)}
        for edit, now in _edits(files, names):
            case = (files, ids, edit, now)
            found = _next(files, ids, now)
            old = _older(files, ids, now)
            plain = _next(files, ids, now, guarded=False)
            assert len(set(found)) == len(found), case
            # Each file that is as it was, and that the old code left where it was, stays there.
            stays = [k for k, (_, content) in enumerate(now) if was.get(content) == old[k]]
            assert all(found[k] == old[k] for k in stays), case
            # Where one of them shows the old order, a changed file of the name stays too.
            shown = {now[k][0] for k in stays if plain[k] != old[k]}
            guarded += bool(shown)
            if edit == "changed":
                [at] = [k for k, (_, content) in enumerate(now) if content == "z"]
                if now[at][0] in shown and old[at] == ids[at]:
                    assert found[at] == old[at], case
            # Where the old order moves a file and the new one none, the new one is taken.
            if edit == "same" and plain == ids:
                assert found == ids, case
            moving += found != plain
            # And so at each later re-import, of the same source and of one with a file changed.
            assert _next(now, found, now) == found, case
            for at, (name, _) in enumerate(now):
                later = (*now[:at], (name, "y"), *now[at + 1 :])
                assert _next(now, found, later) == found, (case, later)
    # Only a name without a letter or digit has two readings.
    assert (guarded > 0) == (moving > 0) == (family == "nameless")


def test_without_a_file_that_is_as_it_was_the_ids_order_is_taken() -> None:
    """Limit 1 of D238: nothing shows how the release was made, so its tables can move, once."""
    files = (("\u60a3", "p"), ("\u60a3", "q"))
    ids = ["t_3_2", "t_3"]
    now = (("\u60a3", "x"), ("\u60a3", "y"))
    assert _older(files, ids, now) == ids
    assert _next(files, ids, now) == ["t_3", "t_3_2"]
    assert _next(now, ["t_3", "t_3_2"], now) == ["t_3", "t_3_2"]


def test_a_further_table_comes_after_in_both_orders() -> None:
    """Where a name's tables come in the order of their suffixes, one more has a greater suffix
    too, so that neither order puts it before them."""
    files = (("t_5", "s"), ("\u60a3", "p"), ("\u60a3", "q"))
    now = (("t_5", "s"), ("a", "o"), ("\u60a3", "p"), ("\u60a3", "q"), ("\u60a3", "r"))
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
    ],
)
def test_a_further_table_after_two_orders(kept: list[str], position: int, further: str) -> None:
    fillers = [f"f{n}" for n in range(position - 3)]
    names = ["\u60a3", "\u60a3", *fillers, "\u60a3"]
    ids = normalise_names(names, "table", [("\u60a3", found) for found in kept])
    assert ids == [*kept, *fillers, further]


def test_the_old_order_of_equal_suffixes_was_by_id() -> None:
    files = (("\u60a3", "p"), ("\u60a3", "q"))
    ids = ["t_10_2", "t_9_2"]
    assert _older(files, ids, files) == _next(files, ids, files) == ids


def test_equal_files_show_no_order() -> None:
    files = (("\u60a3", "p"), ("\u60a3", "p"))
    assert _next(files, ["t_3_2", "t_3"], files) == ["t_3", "t_3_2"]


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
        ([["a", "b", "\u60a3"], ["\u60a3", "\u60a3"]], ["t_3", "t_3_2"]),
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
