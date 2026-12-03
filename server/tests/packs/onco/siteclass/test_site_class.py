"""The site table's class test (SPEC D452, D451's pack duty; review r3 minor 1): through the real
core and the real importer, every whole served surface under *k* = 2 to 5 serves alike any two
studies a site-less build (pack 0.11.0's) serves alike; the table built without its flag (the
control) and a note that depends on its rows (mutant ``D``) do not. About two minutes, so every
module here carries the ``siteclass`` marker, which ``addopts`` deselects: CI's ``siteclass`` job
runs them (``uv run pytest tests/packs/onco/siteclass -m siteclass``)."""

import importlib
import importlib.util
import itertools
import json
import random
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

import aibi
from aibi.core.importers.confine import Confinement
from aibi.core.importers.run import import_dataset
from aibi.core.schema.descriptors import ColumnDescriptor
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.output import text
from aibi.core.schema.pack_api import ImportNote, ImportOptions, ImportResult, PackRegistry
from aibi.core.store.sources import TypedSource
from aibi.core.store.store import Store

pytestmark = pytest.mark.siteclass

HERE = Path(__file__).resolve().parent


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SITE_TESTS = _load(HERE.parent / "test_structural_sites.py", "structural_sites_tests")
"""The site table's other tests, for their corpus, their study writer and their emulator of pack
0.11.0."""
SITES = SITE_TESTS.SITES
SAMPLES = SITE_TESTS.SAMPLES
NULL = SITE_TESTS.NULL
corpus = SITE_TESTS.corpus
put = SITE_TESTS.put
as_pack_0110 = SITE_TESTS.as_pack_0110


# --- The class test (review r3 minor 1; the reviewer's probe P1) ---------------------------------

WORLD_GENES = (("EML4", "ALK"), ("EML4", "NA"), ("NA", "ALK"), ("EML4", "EML4"), ("", "ALK"))
WORLD_STATUSES = ("SOMATIC", "GERMLINE", "NA", "")


def world_rows(rng: random.Random, events: int) -> list[dict[str, str]]:
    c = corpus()
    out = []
    for _ in range(events):
        first, second = rng.choice(WORLD_GENES)
        out.append(
            c.row(
                Sample_Id=rng.choice(sorted(SAMPLES)),
                SV_Status=rng.choice(WORLD_STATUSES),
                Site1_Hugo_Symbol=first,
                Site2_Hugo_Symbol=second,
                Site1_Entrez_Gene_Id="27436" if first not in ("", "NA") else "",
                Site2_Entrez_Gene_Id="238" if second not in ("", "NA") else "",
            )
        )
    return out


class _Variant:
    """The pack's importer, its result changed: ``N`` as it is, ``C`` the site table without its
    flag (the control), ``D`` a dataset note written only when a site row has a missing gene or
    status (a note that depends on the rows)."""

    def __init__(self, variant: str, inner: Any) -> None:
        self.variant = variant
        self.inner = inner

    def import_source(self, source: Any, options: ImportOptions) -> ImportResult:
        result = self.inner.import_source(source, options)
        if self.variant == "C":
            descriptors = []
            for descriptor in result.descriptors:
                if descriptor.id == SITES:
                    written = descriptor.model_dump(mode="json", exclude_none=True)
                    del written["fields"]["withhold_under_k"]
                    del written["curation"]["/fields/withhold_under_k"]
                    descriptor = type(descriptor).model_validate(written)
                descriptors.append(descriptor)
            return replace(result, descriptors=descriptors)
        if self.variant == "D":
            raw = result.sources.get(SITES)
            assert isinstance(raw, TypedSource)
            count = sum(1 for row in raw.rows if row[2] in NULL or row[3] in NULL)
            if count:
                note = ImportNote(
                    "not_proposed", None, [text("site rows with no value")], count=count
                )
                return replace(result, notes=[*result.notes, note])
        return result


def _mask(found: str, dataset: str) -> str:
    found = found.replace(dataset, "<ds>")
    found = re.sub(r"[0-9a-f]{64}", "<h>", found)
    return re.sub(r"\d{4}-\d\d-\d\dT[0-9:.]+(Z|\+00:00)", "<at>", found)


def surfaces(store: Store, registry: PackRegistry, dataset: str, k: int) -> dict[str, str]:
    """Every whole served surface of the dataset under the floor ``k``, masked of its name, its
    hashes and its times."""
    from aibi.core.api.page import catalogue_page, dataset_page
    from aibi.core.catalog.service import Catalog
    from aibi.core.schema.catalog import (
        DescribeColumn,
        DescribeDataset,
        ListAnalyses,
        QueueRequest,
        SearchCatalog,
    )

    catalog = Catalog(store, floor=k, registry=registry)
    out: dict[str, Any] = {}
    described = catalog.describe_dataset(
        DescribeDataset.model_validate({"dataset": dataset, "columns_limit": 500})
    )
    out["describe_dataset"] = described.model_dump(mode="json")
    out["dataset_page"] = dataset_page("", described, 0).decode()
    hits = catalog.search_catalog(SearchCatalog.model_validate({"text": dataset}))
    out["search_catalog"] = hits.model_dump(mode="json")
    out["catalogue_page"] = catalogue_page("", hits, 0).decode()
    latest = store.latest(dataset)
    assert latest is not None
    for descriptor in store.descriptors(latest.manifest):
        if isinstance(descriptor, ColumnDescriptor):
            column = DescribeColumn.model_validate({"dataset": dataset, "column": descriptor.id})
            out["column " + descriptor.id] = catalog.describe_column(column).model_dump(mode="json")
        resource = f"aibi://dataset/{dataset}@{latest.label}/{descriptor.id}"
        out["resource " + descriptor.id] = catalog.read_resource(resource)
    queue = catalog.curation_queue(QueueRequest.model_validate({"dataset": dataset}))
    out["curation_queue"] = json.loads(queue.model_dump_json())
    listed = catalog.list_analyses(ListAnalyses.model_validate({"dataset": dataset}))
    out["list_analyses"] = listed.model_dump(mode="json")
    return {key: _mask(json.dumps(value, sort_keys=True), dataset) for key, value in out.items()}


def _clock() -> Callable[[], datetime]:
    ticks = itertools.count()
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return lambda: start + timedelta(seconds=next(ticks))


def split(
    groups: Sequence[Sequence[str]], served: Mapping[str, Mapping[str, str]]
) -> dict[str, int]:
    """The surfaces that serve two worlds of a group differently, with how often."""
    broken: dict[str, int] = {}
    for group in groups:
        first = served[group[0]]
        for other in group[1:]:
            for key in set(first) | set(served[other]):
                if first.get(key) != served[other].get(key):
                    broken[key] = broken.get(key, 0) + 1
    return broken


def test_no_surface_under_k_splits_what_a_site_less_build_serves_alike(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The class (D451's pack duty, D452): 29 studies of 0 to 60 events, genes and statuses
    missing or not, crossing D228's thresholds, imported through ``import_dataset`` by the pack
    as 0.11.0 (``O``, no site table), as it is (``N``), without the flag (``C``) and with a note
    that depends on the rows (``D``). Under each floor *k* from 2 to 5, worlds ``O`` serves alike
    (every whole surface: ``describe_dataset`` and its page, ``search_catalog`` and its page,
    ``describe_column`` of every column, ``read_resource`` of every descriptor, the whole
    ``curation_queue``, ``list_analyses``) are served alike by ``N``; ``C`` and ``D`` split
    groups, so the test can see a leak."""
    onco = importlib.import_module("aibi.packs.onco")
    rng = random.Random(7)
    worlds: list[list[dict[str, str]]] = [[]]
    for events in (1, 2, 3, 4):
        worlds.extend(world_rows(rng, events) for _ in range(6))
    worlds.extend(world_rows(rng, events) for events in (19, 20, 26, 60))
    variants = ("O", "N", "C", "D")
    stores = {v: Store(tmp_path / v / "data", clock=_clock()) for v in variants}
    registries = {
        v: PackRegistry(
            [replace(onco.PACK, importer=_Variant(v, onco.PACK.importer))],
            core_version=aibi.__version__,
        )
        for v in variants
    }
    names = [f"world{index:03d}" for index in range(len(worlds))]
    c = corpus()
    try:
        for variant in variants:
            with monkeypatch.context() as patched:
                if variant == "O":
                    as_pack_0110(patched)
                for name, rows in zip(names, worlds, strict=True):
                    directory = put(tmp_path / variant / name, c.data(c.sv(rows)))
                    confinement = Confinement.of(directory.parent)
                    options = ImportOptions(
                        dataset=name,
                        reader=confinement,
                        limits=ImportLimits(),
                        at=stores[variant].now(),
                    )
                    import_dataset(
                        stores[variant],
                        confinement.confine(directory),
                        options,
                        "operator:Ada",
                        registry=registries[variant],
                        pack="onco",
                    )
        for k in (2, 3, 4, 5):
            served = {
                v: {name: surfaces(stores[v], registries[v], name, k) for name in names}
                for v in variants
            }
            alike: dict[str, list[str]] = {}
            for name in names:
                key = json.dumps(served["O"][name], sort_keys=True)
                alike.setdefault(key, []).append(name)
            groups = [group for group in alike.values() if len(group) > 1]
            assert sum(len(group) for group in groups) >= 10, k
            assert split(groups, served["N"]) == {}, k
            control = split(groups, served["C"])
            assert any(key.startswith(f"column {SITES}.") for key in control), (k, control)
            assert "curation_queue" in split(groups, served["D"]), k
            assert any(SITES in json.dumps(served["N"][name]) for name in names)
    finally:
        for store in stores.values():
            store.close()
