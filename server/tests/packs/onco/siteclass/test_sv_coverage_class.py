"""The SV site table's coverage under the class test (SPEC D454, D452, D451's pack duty): through
the real core and the real importer, studies with a MAF, a gene panel matrix whose ``mutations``
and ``structural_variants`` columns differ, gene panel definitions and an SV file (or none), so
that the coverage, its two tables, its notes and the core's gap note on it exist. Under *k* = 2 to
5, every whole served surface serves alike any two studies a site-less build (pack 0.11.0's, which
builds neither the site table nor its coverage) serves alike; a coverage whose row-kind filter is
the site rows' statuses (mutant ``F``, which D454 does not build) and a note of a kept kind that
follows the site genes (mutant ``G``) do not, so the test can see a leak. The table's
``all_assessed`` flag (D458) under the same class: with every sample SV-assigned (the flag true)
and with one not (false), the pack's flag and its ``SV_PROFILED`` counts at both units serve alike
what the site-less build serves alike, and a flag read from the site rows (mutant ``A``) does not.
It carries the ``siteclass`` marker, which ``addopts`` deselects: CI's ``siteclass`` job runs
it."""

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


ASSESSED = "all_assessed"
MATRIX_ALL = (("S1", "P1", "P2"), ("S2", "P2", "P1"), ("S3", "P1", "P1"))
"""Every sample SV-assigned: the site table's ``all_assessed`` is true (D458)."""
PROFILED = ("ALK: SV_PROFILED", "EML4: SV_PROFILED")
"""A gene on both panels and one on ``P1`` alone."""


class _Variant:
    """The pack's importer, its result changed: ``N`` as it is, ``A`` the site table's
    ``all_assessed`` read from its rows (true iff no sample of ``unassigned``, those the matrix
    leaves out, has a site row: the looser rule D458 rejects), ``F`` the coverage
    with a
    row-kind filter of the site rows' present statuses (a filter from the rows), ``G`` a
    ``skipped_source`` note, a kind the public queue keeps under *k*, written only when a site's
    gene is no defined gene (a note that follows the rows)."""

    def __init__(self, variant: str, inner: Any, unassigned: frozenset[str] = frozenset()) -> None:
        self.variant = variant
        self.inner = inner
        self.unassigned = unassigned

    def import_source(self, source: Any, options: ImportOptions) -> ImportResult:
        result = self.inner.import_source(source, options)
        raw = result.sources.get(SITES)
        if raw is None or self.variant in ("O", "N"):
            return result
        assert isinstance(raw, TypedSource)
        if self.variant == "A":
            # The looser rule D458 rejects: no left-out sample has a site row.
            flag = not any(str(row[0]) in self.unassigned for row in raw.rows)
            descriptors = []
            for descriptor in result.descriptors:
                if descriptor.id == SITES:
                    written = descriptor.model_dump(mode="json", exclude_none=True)
                    written["extensions"]["onco"][ASSESSED] = flag
                    descriptor = type(descriptor).model_validate(written)
                descriptors.append(descriptor)
            return replace(result, descriptors=descriptors)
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


@pytest.mark.usefixtures("leaf_state_guard")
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


def _without_issuance(found: Any) -> Any:
    """``found`` without its issuance ids, which each call has its own of (D297)."""
    if isinstance(found, dict):
        return {k: _without_issuance(v) for k, v in found.items() if k != "issuance"}
    if isinstance(found, list):
        return [_without_issuance(v) for v in found]
    return found


def _first_split(groups: list[list[str]], served: dict[str, dict[str, str]]) -> str:
    """The first surface two worlds of a group serve differently, both texts, for a failure."""
    for group in groups:
        for other in group[1:]:
            for key, value in served[group[0]].items():
                if served[other].get(key) != value:
                    return f"{key}: {value[:1500]} != {served[other].get(key, '')[:1500]}"
    return ""


def _counted(store: Store, registry: PackRegistry, name: str, k: int) -> dict[str, str]:
    """``count_cohort`` of each of ``PROFILED`` at both units under the floor ``k``, masked as the
    other surfaces are (a refusal is served too: the site-less build refuses every one alike)."""
    from tests.core.surfaces import mask

    from aibi.core.catalog.service import Catalog
    from aibi.core.catalog.tools import BY_NAME, call
    from aibi.core.engine.worker import Workers
    from aibi.core.schema.limits import QueryLimits

    catalog = Catalog(store, workers=Workers(QueryLimits()), floor=k, registry=registry)
    out: dict[str, str] = {}
    for q, unit in itertools.product(PROFILED, ("samples", "patients")):
        leaf = {"kind": "onco.genomic", "q": q}
        document = {"aibi": "1", "dataset": name, "unit": unit, "cohorts": {"c": {"all": [leaf]}}}
        found = call(catalog, BY_NAME["count_cohort"], json.dumps({"document": document}).encode())
        dumped = _without_issuance(
            [r.model_dump(mode="json") for r in found]
            if isinstance(found, list)
            else found.model_dump(mode="json")
        )
        written = json.dumps(dumped, sort_keys=True)
        out[f"count_cohort {q} {unit}"] = mask(written, name)
    return out


@pytest.mark.usefixtures("leaf_state_guard")
def test_the_flag_and_sv_profiled_serve_no_site_row_under_k(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The class for the site table's flag (D451's pack duty, D458): for each matrix (every sample
    SV-assigned, and ``S3`` not), 19 studies of 0 to 20 events imported as 0.11.0 imported them
    (``O``), as the pack is (``N``) and with the flag read from the rows (``A``). Under each floor
    *k* from 2 to 5, worlds ``O`` serves alike on every whole surface are served alike by ``N``,
    ``SV_PROFILED``'s counts at both units among the surfaces (not ``A``'s, whose split is in the
    catalogue's surfaces); ``A`` splits a group where a sample is
    left out (where none is, its rule and the pack's agree). ``N``'s flag
    is the matrix's whatever the rows (true, then false), and ``SV_PROFILED`` is answered where it
    is true and refused where it is false."""
    onco = importlib.import_module("aibi.packs.onco")
    variants = ("O", "N", "A")
    rng = random.Random(458)
    worlds: list[list[dict[str, str]]] = [[]]
    for count in (1, 2, 3, 4):
        worlds.extend(world_rows(rng, count) for _ in range(4))
    worlds.extend(world_rows(rng, count) for count in (8, 20))
    cases = (
        ("all", MATRIX_ALL, True, frozenset[str]()),
        ("some", MATRIX, False, frozenset({"S3"})),
    )
    for label, rows_of_matrix, flag, unassigned in cases:
        stores = {v: Store(tmp_path / label / v / "data", clock=_clock()) for v in variants}
        registries = {
            v: PackRegistry(
                [replace(onco.PACK, importer=_Variant(v, onco.PACK.importer, unassigned))],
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
                        files = study(sv=events(*rows), rows=rows_of_matrix)
                        directory = put(tmp_path / label / variant / name, files)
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
            for name in names:
                latest = stores["N"].latest(name)
                assert latest is not None
                (sites,) = [d for d in stores["N"].descriptors(latest.manifest) if d.id == SITES]
                assert sites.extensions["onco"][ASSESSED] is flag, (label, name)
            for k in (2, 3, 4, 5):
                served = {
                    v: {
                        name: surfaces(stores[v], registries[v], name, k)
                        | ({} if v == "A" else _counted(stores[v], registries[v], name, k))
                        for name in names
                    }
                    for v in variants
                }
                alike: dict[str, list[str]] = {}
                for name in names:
                    key = json.dumps(served["O"][name], sort_keys=True)
                    alike.setdefault(key, []).append(name)
                groups = [group for group in alike.values() if len(group) > 1]
                assert sum(len(group) for group in groups) >= 4, (label, k)
                assert split(groups, served["N"]) == {}, (
                    label,
                    k,
                    _first_split(groups, served["N"]),
                )
                # The looser rule reads the rows only where a sample is left out.
                assert ("describe_dataset" in split(groups, served["A"])) is not flag, (label, k)
                counts = [
                    v for name in names for key, v in served["N"][name].items() if "SV_PROF" in key
                ]
                refused = ["GENOMIC_NOT_ASSESSED" in v for v in counts]
                assert all(refused) if not flag else not any(refused), (label, k)
        finally:
            for store in stores.values():
                store.close()
