"""No re-import shows more than a plain import of its files would, unasked: histories that are
written out, by tables' names that are words of ids as well, and random ones (SPEC D482,
``release_histories.py``). The default run has a part of these; the ``flagsweep`` job has the rest
(``tests/core/flagsweep/test_keep_hiding_wide.py``).

Mutants: each part of the comparison of the two releases left out (``keeping.Settings.shows``); an
inference that is taken by what is kept in silence; ids that are compared by a prefix."""

from collections.abc import Mapping, Sequence
from typing import Any

import pytest
from tests.core.operator.release_histories import NAMES, ROWS, Histories, Tables

Json = dict[str, Any]
Columns = dict[str, list[str]]


def of(*values: str) -> list[str]:
    return [values[row % len(values)] for row in range(ROWS)]


def each(mark: str, start: int = 0) -> list[str]:
    return [f"{mark}{start + 7 * row}" for row in range(ROWS)]


def confirm(descriptor: str, *names: str) -> Json:
    pointers = {"pointers": [f"/fields/{name}" for name in names]} if names else {}
    return {"op": "confirm", "descriptor": descriptor, **pointers}


def two(parent: Columns, name: str, cells: Sequence[str]) -> Tables:
    """A table and one whose column of that name has the first's cells, a few of them."""
    return {"one": parent, "two": {"vid": each("v"), name: of(*cells[:5])}}


KEYS, DIGITS, AB = each("k"), each("", 700), of("a", "b")
SSN = [f"{100 + row}-45-{6000 + row}" for row in range(ROWS)]
NAMED = [*of("yes", "no")[:-1], "John Smith"]
IN_DIGITS = two({"pid": DIGITS, "w": AB}, "pid", DIGITS)
RELATED = two({"pid": KEYS, "w": AB}, "pid", KEYS)
CODED = {"op": "set", "descriptor": "one.code", "pointer": "/fields/identifier", "value": True}
TYPED = [confirm("one", "primary_key"), confirm("one.w", "datatype")]
PAIRED = {
    **RELATED,
    "two": {**RELATED["two"], "code": [str(row // 5) for row in range(ROWS)]},
}
"""``pid`` and ``code`` tell the rows of the second apart, and neither does alone."""
HISTORIES: Mapping[str, tuple[list[Json], list[Tables], list[bool]]] = {
    "a parent's type": ([confirm("one.pid", "datatype")], [RELATED, IN_DIGITS], [True]),
    "a parent whole": ([confirm("one.pid"), confirm("one")], [RELATED, IN_DIGITS], [True]),
    "a parent's type, beside what is set on the child": (
        [
            confirm("one.pid", "datatype"),
            {"op": "set", "descriptor": "two.pid", "pointer": "/fields/identifier", "value": False},
        ],
        [RELATED, IN_DIGITS],
        [True],
    ),
    "a type, and a relationship that is new": (
        [confirm("one.pid", "datatype")],
        [two({"pid": KEYS, "w": AB}, "pid", ["x", "y", "z"] * 2), IN_DIGITS],
        [True],
    ),
    "a parent's key, and another's code": (
        [confirm("one", "primary_key"), CODED],
        [
            two({"id": KEYS, "code": of(*DIGITS[:20])}, "code", DIGITS),
            two({"code": DIGITS, "id": KEYS}, "code", DIGITS),
        ],
        [True],
    ),
    "a key of two columns, one of which is a key then": (
        [
            {
                "op": "set",
                "descriptor": "two",
                "pointer": "/fields/primary_key",
                "value": ["pid", "code"],
            }
        ],
        [PAIRED, {**PAIRED, "two": {"code": DIGITS, **RELATED["two"]}}],
        [True],
    ),
    "a relationship to a key that is kept, and is none then": (
        [confirm("one", "primary_key"), confirm("rel:two.pid")],
        [RELATED, {**RELATED, "one": {"id": each("i"), **RELATED["one"]}}],
        [True],
    ),
    "a relationship of tables without a row, and then with": (
        [confirm("one", "primary_key"), confirm("rel:two.pid")],
        [
            RELATED,
            {table: {name: [] for name in columns} for table, columns in RELATED.items()},
            {**RELATED, "one": {"id": each("i"), **RELATED["one"]}},
        ],
        [False, True],
    ),
    "a relationship that is removed": (
        [{"op": "remove_descriptor", "descriptor": "rel:two.pid"}],
        [
            IN_DIGITS,
            {"one": IN_DIGITS["one"], "two": {"vid": each("v"), "pid": DIGITS[::-1]}},
        ],
        [True],
    ),
    "a key, over two files": (
        [confirm("one", "primary_key")],
        [
            {"one": {"id": KEYS, "code": AB}},
            {"one": {"ssn": SSN, "id": KEYS, "code": AB}},
            {"one": {"ssn": DIGITS, "id": KEYS, "code": AB}},
        ],
        [False, True],
    ),
    "a name among booleans": (
        [confirm("one.code", "datatype")],
        [
            {"one": {"id": KEYS, "code": of("yes", "no", "so")}},
            {"one": {"id": KEYS, "code": NAMED}},
        ],
        [True],
    ),
    "a name among booleans, after none": (
        [confirm("one.code", "datatype")],
        [
            {"one": {"id": KEYS, "code": of("yes", "no", "so")}},
            {"one": {"id": KEYS, "code": of("")}},
            {"one": {"id": KEYS, "code": NAMED}},
        ],
        [False, True],
    ),
    "a type and a key": (
        TYPED,
        [
            {"one": {"id": KEYS, "w": AB}},
            {"one": {"id": of(*KEYS[:30]), "w": of("10115", "10117", "10119")}},
        ],
        [True],
    ),
}
"""By name: what is set over the first files, the files, and whether each of the others is asked
about. The tables are ``one`` and ``two``."""


def check_written(
    server: Any, name: str, tables: tuple[str, str], analyses: Any = (None, 3)
) -> None:
    edits, files, asked = HISTORIES[name]
    called: dict[str, str] = dict(zip(("one", "two"), tables, strict=True))
    assert Histories(server, analyses).follow("d", called, edits, *files) == asked


def check_random(server: Any, seeds: range, analyses: Any = ()) -> None:
    histories = Histories(server, analyses)
    for seed in seeds:
        histories.run(seed)
    # Not by asking for all, or by excusing all.
    assert 0 < histories.asked < histories.steps // 2
    assert histories.excused < 10 * histories.steps


@pytest.mark.parametrize("name", HISTORIES)
def test_what_a_plain_import_hides_is_hidden_or_asked_for(server: Any, name: str) -> None:
    check_written(server, name, NAMES[0])


@pytest.mark.parametrize("tables", NAMES[1:])
def test_so_it_is_by_any_name(server: Any, tables: tuple[str, str]) -> None:
    check_written(server, "a type and a key", tables, ())


@pytest.mark.parametrize("first", [0, 15])
def test_so_it_is_of_what_nobody_wrote_out(server: Any, first: int) -> None:
    check_random(server, range(first, first + 15))
