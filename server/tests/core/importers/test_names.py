"""Ids from source names, as the importers assign them (SPEC §5.1, D191, D226).

The rules one by one are in ``tests/core/schema/test_ids.py``; these are the cases the file
importer adds, and the properties every assignment has."""

import itertools
import random
from collections.abc import Iterator, Sequence
from functools import cache
from types import SimpleNamespace
from typing import Any, Literal, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import TypeAdapter

from aibi.core.importers.run import previous_names
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.ids import is_identifier, normalise, normalise_names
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


_NO_TABLES = cast(Manifest, SimpleNamespace(tables=()))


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

Kind = Literal["table", "column"]


def _family(name: str, kind: Kind) -> tuple[str, ...]:
    return tuple(member.format(kind[0]) for member in FAMILIES[name])


def _sources(family: Sequence[str], longest: int) -> Iterator[tuple[str, ...]]:
    for length in range(1, longest + 1):
        yield from itertools.product(family, repeat=length)


def _marks(names: Sequence[str]) -> list[tuple[str, int]]:
    return [(name, names[:at].count(name)) for at, name in enumerate(names)]


@cache
def _table(name: str, identifier: str) -> Descriptor:
    return _tables([name], [identifier])[0]


def _previous(names: Sequence[str], ids: Sequence[str], kind: Kind) -> Sequence[tuple[str, str]]:
    """What the next import is told of a release whose source had ``names``."""
    if kind == "table":
        by_id = sorted(zip(ids, names, strict=True))
        return previous_names([_table(name, found) for found, name in by_id], _NO_TABLES).tables
    columns = [SimpleNamespace(name=name, id=found) for name, found in zip(names, ids, strict=True)]
    manifest = SimpleNamespace(tables=[SimpleNamespace(id="t", columns=columns)])
    return previous_names([], cast(Manifest, manifest)).columns["t"]


def _chain(sources: Sequence[Sequence[str]], kind: Kind) -> list[list[str]]:
    """The ids of each source, imported one after the other as one dataset."""
    releases = [normalise_names(sources[0], kind)]
    for before, names in itertools.pairwise(sources):
        releases.append(normalise_names(names, kind, _previous(before, releases[-1], kind)))
    return releases


def _moved(sources: Sequence[Sequence[str]], releases: Sequence[list[str]]) -> list[Any]:
    """The marks whose id changed from a source to the next."""
    held = [dict(zip(_marks(n), i, strict=True)) for n, i in zip(sources, releases, strict=True)]
    return [
        (mark, before[mark], after[mark])
        for before, after in itertools.pairwise(held)
        for mark in before.keys() & after.keys()
        if before[mark] != after[mark]
    ]


def _smallest_free(
    names: Sequence[str], kind: Kind, previous: Sequence[tuple[str, str]] = ()
) -> list[str]:
    """The ids before D238 was amended, written here: always the smallest free one."""
    before: dict[tuple[str, int], str] = {}
    for mark, (_, found) in zip(_marks([n for n, _ in previous]), previous, strict=True):
        before[mark] = found
    taken = {before[mark] for mark in _marks(names) if mark in before}
    if kind == "table":
        taken.add("dataset")
    ids: list[str] = []
    for position, mark in enumerate(_marks(names), start=1):
        if mark in before:
            ids.append(before[mark])
            continue
        base = normalise(mark[0]) or f"{kind[0]}_{position}"
        base = f"{kind[0]}_{base}"[:64] if base[0].isdigit() else base
        numbered = (base[: 63 - len(str(n))].rstrip("_") + f"_{n}" for n in itertools.count(2))
        ids.append(next(found for found in itertools.chain([base], numbered) if found not in taken))
        taken.add(ids[-1])
    return ids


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
        assert start == _smallest_free(first, kind), first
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
            smallest = _smallest_free(changed, kind, previous)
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


@pytest.mark.parametrize("family", FAMILIES)
def test_a_release_published_with_another_order_moves_at_most_once(family: str) -> None:
    """A release from before D238 was amended can hold a name's ids in an order that they do not
    say. The next import reads them in the order they say; from then on each keeps its id."""
    names = _family(family, "table")
    moved = 0
    for first in _sources(names, 3):
        before = _previous(first, _smallest_free(first, "table"), "table")
        for changed in _sources(names, 3):
            old = _smallest_free(changed, "table", before)
            releases = [old]
            for _ in range(3):
                told = _previous(changed, releases[-1], "table")
                releases.append(normalise_names(changed, "table", told))
            assert releases[1] == releases[2] == releases[3], (first, changed)
            assert sorted(releases[1]) == sorted(old), (first, changed)
            moved += releases[1] != old
    assert moved, "no chain of the old rule gave another order"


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


def test_an_id_the_rule_did_not_give_comes_before_a_new_one() -> None:
    """A pack's importer may name its tables as it likes: its id keeps its place, whatever number
    it ends in, and a further table of the name goes after it."""
    before = previous_names(_tables(["Birds"], ["survey_" + "9" * 57]), _NO_TABLES)
    ids = normalise_names(["Birds", "Birds"], "table", before.tables)
    assert ids == ["survey_" + "9" * 57, "birds"]
    assert previous_names(_tables(["Birds"] * 2, ids)[::-1], _NO_TABLES).tables == tuple(
        zip(["Birds"] * 2, ids, strict=True)
    )
    numbered = previous_names(_tables(["Birds"] * 2, ["survey_10", "survey_2"]), _NO_TABLES)
    assert numbered.tables == (("Birds", "survey_2"), ("Birds", "survey_10"))
