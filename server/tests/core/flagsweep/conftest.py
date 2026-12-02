"""The flagsweep job's fixture (SPEC D451): the catalogue's ``world`` (a store in ``tmp_path``),
for the sweep through the tools of a journal whose entries are withheld under *k*. Every module
here carries the ``flagsweep`` marker, which ``addopts`` deselects: CI's ``flagsweep`` job runs
them."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.core.catalog.world import World, ticking_clock

from aibi.core.store.store import Store


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    (tmp_path / "imports").mkdir()
    found = World(tmp_path, Store(tmp_path / "data", clock=ticking_clock()))
    yield found
    found.store.close()
