"""What a genomic leaf counts after a re-import of a copy-number study is what it counts of a plain
import of the same file, or the re-import asks (SPEC D482, D455).

The leaf reads the level column's ``maps_to``, which no tool of the core shows: by a map that was
confirmed where the file had no ``-1.5``, a sample at ``-1.5`` is no deep deletion. The domain:
every curated field of the level column, its table, its relationships and their coverage, confirmed
or removed, and the column confirmed whole; over the file with a ``-1.5`` cell and the one without,
either first; what is asked for given up, or kept. The oracle: the counts of each level's query on
a plain import of the second file, with the same edit made there where nothing was asked for it, or
it was kept.

Mutants: a move of ``maps_to`` not asked for (the counts are then wrong, and nothing says so)."""

import functools
import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from tests.core.importers.asking import answers, ends, keeping

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine.worker import Workers
from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.limits import QueryLimits
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.pack_api import PackRegistry
from aibi.core.store.build import BuildRefused
from aibi.core.store.edits import EditRefused
from aibi.core.store.store import StoreRefused

pytestmark = pytest.mark.usefixtures("leaf_state_guard")

LEVEL, TABLE = "cna_calls.cna", "cna_calls"
QUERIES = ("AMP", "GAIN", "HETLOSS", "HOMDEL")
Json = dict[str, Any]


@functools.cache
def _cna() -> ModuleType:
    """``test_cna``, whose studies these are; there is no package to import it from."""
    spec = importlib.util.spec_from_file_location(
        "_keep_hiding_cna", Path(__file__).resolve().parent / "test_cna.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _file(world: Any, name: str, half: bool) -> Path:
    cna = _cna()
    corpus = cna.corpus()
    without = {"data_cna_DOT_txt": corpus.tsv([corpus.HEADER, corpus.R1, cna.NO_HALF])}
    return cna.write(world, name, corpus.study(**({} if half else without)))


def _counts(world: Any, registry: PackRegistry, dataset: str) -> dict[str, Any]:
    catalog = Catalog(world.store, workers=Workers(QueryLimits()), registry=registry)
    found: dict[str, Any] = {}
    for level in QUERIES:
        leaf = {"kind": "onco.genomic", "q": f"EGFR: {level}"}
        cohorts = {"c": {"all": [leaf]}}
        asked = {"aibi": "1", "dataset": dataset, "unit": "samples", "cohorts": cohorts}
        said: Any = call(catalog, BY_NAME["count_cohort"], json.dumps({"document": asked}).encode())
        if isinstance(said, list):
            found[level] = sorted(str(each.code) for each in said)
            continue
        population = said.counts[0].count.model_dump(mode="json")["population"]
        found[level] = [population[name] for name in ("n_true", "n_false", "n_unknown")]
    return found


def _edits(world: Any, dataset: str) -> dict[str, Json]:
    release = world.store.descriptors(world.store.latest(dataset).manifest)
    near = [
        each
        for each in release
        if each.id in (LEVEL, TABLE)
        or (each.kind == "relationship" and each.fields.child_table == TABLE)
        or (each.kind == "coverage" and each.id.startswith(f"cov:{TABLE}."))
    ]
    assert {each.kind for each in near} == {"column", "table", "relationship", "coverage"}
    found: dict[str, Json] = {"all": {"op": "confirm", "descriptor": LEVEL}}
    for each in near:
        for pointer in each.curation:
            if pointer.startswith("/fields/") and pointer != "/fields/source":
                at = {"descriptor": each.id}
                found[f"confirm {each.id}{pointer}"] = {
                    "op": "confirm",
                    **at,
                    "pointers": [pointer],
                }
                found[f"remove {each.id}{pointer}"] = {"op": "remove", **at, "pointer": pointer}
        if each.kind in ("relationship", "coverage"):
            found[f"remove {each.id}"] = {"op": "remove_descriptor", "descriptor": each.id}
    return found


def _taken(world: Any, registry: PackRegistry, dataset: str, edit: Json) -> bool:
    """Whether a session takes the edit: a field that a descriptor needs can't be removed."""
    try:
        world.curate(dataset, registry, edit)
    except (EditRefused, BuildRefused, StoreRefused):
        return False
    return True


def _answered(world: Any, dataset: str, send: Any, refused: ImportRefused, keeps: bool) -> bool:
    """Whether all that is asked for could be kept. What is kept, and does not hold with the new
    levels, is asked for once more, and given up."""
    latest = world.store.latest(dataset).manifest
    for turn in range(2):
        [refusal] = refused.refusals
        assert (str(refusal.code), refusal.path) == ("CURATION_MOVED", f"/descriptors/{LEVEL}")
        wire = refusal.model_dump(mode="json")
        kept = keeping([wire]) if keeps else {}
        left = [each for each in ends(refusal) if each not in answers(wire).get("keeps", ())]
        assert bool(left) is (turn > 0)
        given = {**kept, "expected": latest}
        if left or not keeps:
            given["gives_up"] = GivesUp(settings={LEVEL: left or ends(refusal)})
        try:
            send(**given)
        except ImportRefused as again:
            refused = again
            continue
        return turn == 0 and keeps
    raise AssertionError(refused.refusals)


@pytest.mark.parametrize("half", [True, False], ids=["then with -1.5", "then without"])
def test_a_leaf_counts_what_a_plain_import_does_or_is_asked_for(
    world: Any, registry: PackRegistry, half: bool
) -> None:
    first, second = _file(world, "first", not half), _file(world, "second", half)
    world.publish("plain", second, registry, pack="onco")
    plainly = _counts(world, registry, "plain")
    world.publish("before", first, registry, pack="onco")
    asked: set[str] = set()
    for at, (name, edit) in enumerate(_edits(world, "before").items()):
        alone = f"alone{at}"
        for keeps in (False, True):
            dataset = f"d{at}{keeps:d}"
            world.publish(dataset, first, registry, pack="onco")
            if not _taken(world, registry, dataset, edit):
                break
            send = functools.partial(world.reimport, dataset, second, registry, pack="onco")
            stays = True
            try:
                send()
            except ImportRefused as refused:
                asked.add(name)
                stays = _answered(world, dataset, send, refused, keeps)
            theirs = plainly
            if stays:
                if world.store.latest(alone) is None:
                    world.publish(alone, second, registry, pack="onco")
                    world.curate(alone, registry, edit)
                theirs = _counts(world, registry, alone)
            if name in asked and keeps and edit["op"] == "confirm":
                continue  # The operator's own map, over levels that it does not have.
            assert _counts(world, registry, dataset) == theirs, (name, keeps, theirs)
    maps, listed = (f"{LEVEL}/fields/{each}" for each in ("maps_to", "permissible_values"))
    # What the importer infers by whether the file has a -1.5; a list is not removed (D401).
    assert asked == {"all", f"confirm {maps}", f"confirm {listed}", f"remove {maps}"}


def test_a_map_that_was_confirmed_is_not_kept_in_silence(
    world: Any, registry: PackRegistry
) -> None:
    """Round 3's blocker, written out: of the three samples two have a deep deletion, one of them
    by ``-1.5``. By the map of the file before, one has."""
    cna = _cna()
    world.publish("d", _file(world, "first", False), registry, pack="onco")
    world.curate("d", registry, cna.CONFIRM_MAP)
    second = _file(world, "second", True)
    with pytest.raises(ImportRefused) as raised:
        world.reimport("d", second, registry, pack="onco")
    [refusal] = raised.value.refusals
    assert (str(refusal.code), refusal.path) == ("CURATION_MOVED", f"/descriptors/{LEVEL}")
    assert ends(refusal) == ["/fields/maps_to"]
    said = "".join(str(getattr(part, "text", "")) for part in refusal.message)
    assert "-1.5" not in said
    gives_up = GivesUp(settings={LEVEL: ends(refusal)})
    latest = world.store.latest("d").manifest
    world.reimport("d", second, registry, pack="onco", gives_up=gives_up, expected=latest)
    assert _counts(world, registry, "d")["HOMDEL"] == ["onco.GENOMIC_CNA_UNASSERTED"]
    world.curate("d", registry, cna.CONFIRM_MAP)
    assert _counts(world, registry, "d")["HOMDEL"] == [2, 1, 0]
