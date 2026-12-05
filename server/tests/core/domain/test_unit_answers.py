"""Per-unit derivability over a coverage of a withheld child at full width (SPEC D451, D453,
``tests/core/catalog/test_unit_answers.py``), on a runner of its own.

- Calibration, a hard gate: ``WORLDS`` (the reviewer's five row-bearing vectors, every
  row-bearing type alone beside units without entries, and a seeded sample of vectors of 4 to 6
  units over all twelve types), each with 1 and 2 entries a unit, under the coverage settings in
  turn (direct or one group, scoped or not, proposed or not), the three flag settings and *k*
  None and 2 to 6: every member held to the model and D297's pass over it, the flag settings
  alike.
- The pure brute force to 12 units, with and without the coverage table's rows among the
  transactions' own outputs: the catalogue of accepted pins (§8.4's Limits).

The ``domain`` marker deselects them from the default run: CI's ``domain`` job runs them."""

import itertools
import random

import pytest
from tests.core.catalog.test_unit_answers import (
    SETTINGS,
    TYPES,
    Setting,
    Vector,
    check,
    pins_beyond,
)
from tests.core.catalog.world import World

pytestmark = pytest.mark.domain


def _padded(six: tuple[int, ...]) -> Vector:
    return (*six, 0, 0, 0, 0, 0, 0)


def _worlds() -> list[Vector]:
    found: list[Vector] = [
        _padded(v)
        for v in (
            (1, 1, 1, 1, 1, 1),
            (2, 1, 0, 1, 0, 0),
            (1, 2, 0, 0, 1, 1),
            (0, 0, 1, 2, 1, 1),
            (2, 2, 1, 1, 0, 0),
        )
    ]
    for index in range(6):
        alone = [0] * len(TYPES)
        alone[index] = 3
        alone[6 + (index % 6)] = 1
        alone[9 + (index % 3)] += 1
        found.append(tuple(alone))
    rng = random.Random(453)
    while len(found) < 24:
        size = rng.choice((4, 5, 6))
        vector = [0] * len(TYPES)
        for _ in range(size):
            vector[rng.randrange(len(TYPES))] += 1
        if tuple(vector) not in found:
            found.append(tuple(vector))
    return found


WORLDS: list[tuple[Vector, int, Setting]] = [
    (vector, m, SETTINGS[index % len(SETTINGS)])
    for index, (vector, m) in enumerate(itertools.product(_worlds(), (1, 2)))
]


def test_calibration_every_world(world: World) -> None:
    check(world, WORLDS)


def test_calibration_covers_every_setting_and_type() -> None:
    assert {setting for _, _, setting in WORLDS} == set(SETTINGS)
    assert all(any(vector[i] for vector, _, _ in WORLDS) for i in range(len(TYPES)))


FULL: dict[tuple[int, bool], list[int]] = {
    (8, True): [17046, 18990, 4431, 1888, 912],
    (12, False): [68228, 85048, 55153, 15985, 5248],
    (12, True): [75610, 124610, 100974, 39914, 11418],
}
"""The catalogue of accepted pins to 12 units, at *k* 2 to 6 (the core suite pins 8 units
without the coverage table's rows)."""


@pytest.mark.parametrize(("n", "books"), list(FULL))
def test_the_pure_model_to_twelve_units(n: int, books: bool) -> None:
    assert [pins_beyond(n, k, books) for k in range(2, 7)] == FULL[n, books]
