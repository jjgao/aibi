"""The lineage's brute force over label histories at full width (SPEC D453,
``tests/core/catalog/test_lineage_histories.py``), on a runner of its own: every history of
``full_grid`` at *k* 2 to 5, every label served with ``release=`` and the latest also without.

The ``histories`` marker deselects it from the default run: CI's ``histories`` job runs it."""

import pytest
from tests.core.catalog.test_lineage_histories import check_histories, full_grid
from tests.core.catalog.world import World

pytestmark = pytest.mark.histories


def test_no_label_history_splits_a_served_surface(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    grid = full_grid()
    told = check_histories(world, monkeypatch, grid, (2, 3, 4, 5))
    assert told["histories"] + told["refused"] == len(grid), told
    assert told["refused"] == 0, told
    assert told["k None"] >= 100, told
