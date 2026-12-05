"""The histories job's fixture (SPEC D453): the catalogue's ``world`` (a store in ``tmp_path``),
whose histories each take a store of their own beneath it. Every module here carries the
``histories`` marker, which ``addopts`` deselects: CI's ``histories`` job runs them."""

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
