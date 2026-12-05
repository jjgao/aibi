"""The repointing brute force at full width (SPEC D453,
``tests/core/catalog/test_repointed_notes.py``), on a runner of its own: every scenario with the
flag on every table it names, *k* 2 to 5 where the flagged table decided a note (2 and 5
elsewhere), the mutants at *k* 2 and 5.

The ``domain`` marker deselects it from the default run: CI's ``domain`` job runs it."""

import pytest
from tests.core.catalog.test_repointed_notes import SCENARIOS, check_repoints, publish_groups
from tests.core.catalog.world import World

pytestmark = pytest.mark.domain


def test_repointing_decides_no_served_note_for_any_role(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    groups = publish_groups(world, SCENARIOS, flags="all")
    assert len(groups) >= 60, len(groups)
    check_repoints(world, monkeypatch, groups, (2, 3, 4, 5), (2, 5), other_ks=(2, 5))
