"""The domain job's fixtures (SPEC D449, D451): the engine tests' helpers, which resolve and
evaluate a document and run its SQL in a helper process (``tests/core/engine/conftest.py``), for
the derived domain of grouped coverage and the cost cells of the one-group path; and the
catalogue's ``world`` (a store in ``tmp_path``), for the statements' brute force of a table
withheld under *k*. Every module here carries the ``domain`` marker, which ``addopts``
deselects: CI's ``domain`` job runs them."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from tests.core.catalog.world import World, ticking_clock
from tests.core.engine.conftest import (
    blobs,
    doc,
    force,
    materialised,
    run,
    sessions,
    variables_of,
)

from aibi.core.store.store import Store


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    (tmp_path / "imports").mkdir()
    found = World(tmp_path, Store(tmp_path / "data", clock=ticking_clock()))
    yield found
    found.store.close()


__all__ = ["blobs", "doc", "force", "materialised", "run", "sessions", "variables_of", "world"]
