"""The SV site table's coverage under the class test (SPEC D454, D452, D451's pack duty): through
the real core and the real importer, studies with a MAF, a gene panel matrix whose ``mutations``
and ``structural_variants`` columns differ, gene panel definitions and an SV file (or none), so
that the coverage, its two tables, its notes and the core's gap note on it exist. Under *k* = 2 to
5, every whole served surface serves alike any two studies a site-less build (pack 0.11.0's, which
builds neither the site table nor its coverage) serves alike; a coverage whose row-kind filter is
the site rows' statuses (mutant ``F``, which D454 does not build) and a note of a kept kind that
follows the site genes (mutant ``G``) do not, so the test can see a leak. It carries the
``siteclass`` marker, which ``addopts`` deselects: CI's ``siteclass`` job runs it."""

import importlib
import importlib.util
import itertools
import json
import random
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from tests.core.surfaces import split, surfaces

import aibi
from aibi.core.importers.confine import Confinement
from aibi.core.importers.run import import_dataset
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


SITE_TESTS = _load(HERE.parent / "test_structural_sites.py", "structural_sites_tests_svcov")
COVERAGE_TESTS = _load(HERE.parent / "test_sv_coverage.py", "sv_coverage_tests_class")
SITES = "structural_variant_sites"
COVERAGE = "cov:structural_variant_sites.sample_id"
NULL = SITE_TESTS.NULL
put = SITE_TESTS.put
as_pack_0110 = SITE_TESTS.as_pack_0110
study = COVERAGE_TESTS.study
events = COVERAGE_TESTS.events
DEFINED = frozenset(g for genes in COVERAGE_TESTS.DEFINITIONS.values() for g in genes)

GENES = (
    ("EML4", "ALK"),
    ("RET", "KIF5B"),
    ("ALK", "ALK"),
    ("NA", "ALK"),
    ("", "EML4"),
    ("TP53", "Unknown"),
    ("KIF5B", "0"),
)
"""Site pairs: on the panels, off them, one gene at both sites, a site spelled as no value."""
STATUSES = ("SOMATIC", "GERMLINE", "NA", "")
SAMPLE_IDS = ("S1", "S2", "S3")
"""S1 and S2 are SV-assigned, S3 is not (its ``structural_variants`` cell is ``NA``)."""
MATRIX = (("S1", "P1", "P2"), ("S2", "P2", "P1"), ("S3", "P1", "NA"))


def world_rows(rng: random.Random, count: int) -> list[dict[str, str]]:
    out = []
    for _ in range(count):
        first, second = rng.choice(GENES)
        out.append(
            {
                "Sample_Id": rng.choice(SAMPLE_IDS),
                "SV_Status": rng.choice(STATUSES),
                "Site1_Hugo_Symbol": first,
                "Site2_Hugo_Symbol": second,
                "Site1_Entrez_Gene_Id": "27436",
                "Site2_Entrez_Gene_Id": "238",
            }
        )
    return out


class _Variant:
    """The pack's importer, its result changed: ``N`` as it is, ``F`` the coverage with a
    row-kind filter of the site rows' present statuses (a filter from the rows), ``G`` a
    ``skipped_source`` note, a kind the public queue keeps under *k*, written only when a site's
    gene is no defined gene (a note that follows the rows)."""

    def __init__(self, variant: str, inner: Any) -> None:
        self.variant = variant
        self.inner = inner

    def import_source(self, source: Any, options: ImportOptions) -> ImportResult:
        result = self.inner.import_source(source, options)
        raw = result.sources.get(SITES)
        if raw is None or self.variant in ("O", "N"):
            return result
        assert isinstance(raw, TypedSource)
        if self.variant == "F":
            statuses = sorted({str(row[3]) for row in raw.rows if row[3] not in NULL})
            if not statuses:
                return result
            descriptors = []
            for descriptor in result.descriptors:
                if descriptor.id == COVERAGE:
                    written = descriptor.model_dump(mode="json", exclude_none=True)
                    written["fields"]["record_filter"] = {"sv_status": statuses}
                    entry = dict(written["curation"]["/fields/parents"])
                    written["curation"]["/fields/record_filter"] = {**entry, "inferred": statuses}
                    descriptor = type(descriptor).model_validate(written)
                descriptors.append(descriptor)
            return replace(result, descriptors=descriptors)
        count = sum(1 for row in raw.rows if row[2] not in NULL and row[2] not in DEFINED)
        if not count:
            return result
        note = ImportNote("skipped_source", None, [text("sites off every panel")], count=count)
        return replace(result, notes=[*result.notes, note])


def _clock() -> Callable[[], datetime]:
    ticks = itertools.count()
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return lambda: start + timedelta(seconds=next(ticks))


def test_no_surface_under_k_splits_what_a_coverage_less_build_serves_alike(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The class (D451's pack duty, D452, D454): 26 studies with the coverage built (0 to 30
    events: sites on and off the panels, in assigned and unassigned samples, genes and statuses
    spelled as no value) and two without an SV file, imported as 0.11.0 imported them (``O``: no
    site table, no coverage), as the pack is (``N``), with a filter from the rows (``F``) and with
    a kept note that follows the site genes (``G``). Under each floor *k* from 2 to 5, worlds
    ``O`` serves alike on every whole surface (as ``tests.core.surfaces`` serves them) are served
    alike by ``N``; ``F`` and ``G`` split groups."""
    onco = importlib.import_module("aibi.packs.onco")
    rng = random.Random(11)
    worlds: list[list[dict[str, str]] | None] = [None, None, []]
    for count in (1, 2, 3, 4):
        worlds.extend(world_rows(rng, count) for _ in range(5))
    worlds.extend(world_rows(rng, count) for count in (12, 13, 20, 30, 30))
    variants = ("O", "N", "F", "G")
    stores = {v: Store(tmp_path / v / "data", clock=_clock()) for v in variants}
    registries = {
        v: PackRegistry(
            [replace(onco.PACK, importer=_Variant(v, onco.PACK.importer))],
            core_version=aibi.__version__,
        )
        for v in variants
    }
    names = [f"world{index:03d}" for index in range(len(worlds))]
    try:
        for variant in variants:
            with monkeypatch.context() as patched:
                if variant == "O":
                    as_pack_0110(patched)
                for name, rows in zip(names, worlds, strict=True):
                    if rows is None:
                        narrow = [row[:2] for row in MATRIX]
                        files = study(header=("SAMPLE_ID", "mutations"), rows=narrow)
                        files = {k: v for k, v in files.items() if "_sv" not in k}
                    else:
                        files = study(sv=events(*rows), rows=MATRIX)
                    directory = put(tmp_path / variant / name, files)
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
        built = [
            name
            for name in names
            if COVERAGE
            in {d.id for d in stores["N"].descriptors(stores["N"].latest(name).manifest)}  # pyright: ignore[reportOptionalMemberAccess]
        ]
        assert len(built) == len(names) - 2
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
            assert "describe_dataset" in split(groups, served["F"]), k
            assert "curation_queue" in split(groups, served["G"]), k
            assert any(COVERAGE in json.dumps(served["N"][name]) for name in names)
    finally:
        for store in stores.values():
            store.close()
