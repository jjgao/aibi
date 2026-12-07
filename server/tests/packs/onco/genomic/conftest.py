"""The ``genomic`` job's tests (D455, D340): D438's state guards around each of them."""

import pytest


@pytest.fixture(autouse=True)
def _guarded(leaf_state_guard: None) -> None:
    """``leaf_state_guard`` (the pack's ``conftest.py``) around every test here."""
