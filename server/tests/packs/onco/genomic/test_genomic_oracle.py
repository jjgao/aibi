"""The ``onco.genomic`` leaf held to an independent predictor (SPEC D455, M4.3 slice 1).

The studies' truth is written in ``genomic_predictor.py``, which imports nothing of ``aibi``: a
study with MAF spellings and a legal row-kind filter, every table and ``-1.5`` cells (``a``, and
``a_asserted`` once a curator asserts the copy-number value map), one with cBioPortal's lower-case
spellings and upper-case statuses and no ``-1.5`` (``b``), and the no-filter studies: ``a``
without ``gene_panels/`` (``c``), ``a`` with cells that withhold the filter (``d``), a string class
column (``e``); and ``b`` without ``Mutation_Status`` (``f``, a class-only filter). This module
writes each as a cBioPortal study, imports it through the real pack and holds, on every case of the
predictor (D456 adds the studies whose mutation meta lists a ``variant_classification_filter``:
``g`` to ``k``, each regime of the effective skip set at both units and by both of D449's paths;
D458 adds the profiled terms, compiled to ``covered``, and the studies ``m`` and ``n``, every sample
assigned a defined panel for both data types, and for the SV variants alone):

- the evaluator's answer, its reasons and flags, unit by unit, at the samples and the patients, to
  the predictor's, and a refusal's code to the predictor's;
- the SQL compiler's to the evaluator's by both of D449's paths (main's and the one-group path,
  forced as ``tests/core/engine/forcing.py`` forces them), through the server's worker;
- that the coverages the importer builds and its ``all_assessed`` flags are the ones the predictor
  states;
- the predictor module's imports (none of ``aibi``).

*k* is not an axis: a per-unit answer does not depend on it (D453's per-unit statement).
"""

import functools
import importlib
import importlib.util
import itertools
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from aibi.core.schema.pack_api import PackRegistry

pytestmark = pytest.mark.genomic
"""The leaf's brute forces, run by CI's ``genomic`` job and deselected by ``addopts`` (D455, D340);
D438's state guards wrap each test (``conftest.py`` here, ``leaf_state_guard``)."""

HERE = Path(__file__).resolve().parents[1]
"""The pack's test directory, which holds the predictor and the corpora."""
BATCH = 120


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def predictor() -> ModuleType:
    return _load("genomic_predictor_oracle", HERE / "genomic_predictor.py")


@functools.cache
def maf_corpus() -> ModuleType:
    return _load("mutation_corpus_genomic_oracle", HERE / "mutation_corpus.py")


@functools.cache
def sv_corpus() -> ModuleType:
    return _load("structural_corpus_genomic_oracle", HERE / "structural_corpus.py")


@functools.cache
def cna_corpus() -> ModuleType:
    return _load("cna_corpus_genomic_oracle", HERE / "cna_corpus.py")


@functools.cache
def forcing() -> ModuleType:
    return _load("forcing_genomic", HERE.parents[1] / "core" / "engine" / "forcing.py")


def study_files(study: Any) -> dict[str, Any]:
    """A predictor study as a cBioPortal study's files."""
    p = predictor()
    c = maf_corpus()
    samples = "#Patient\tSample\n#p\ts\n#STRING\tSTRING\n#1\t1\nPATIENT_ID\tSAMPLE_ID\n" + "".join(
        f"{q}\t{s}\n" for q, found in study.patients.items() for s in found
    )
    patients = "#Patient\tSex\n#p\ts\n#STRING\tSTRING\n#1\t1\nPATIENT_ID\tSEX\n" + "".join(
        f"{q}\tF\n" for q in study.patients
    )
    rows: list[dict[str, str]] = []
    position = 1000
    for sample in study.samples:
        for gene, value, status in study.all_rows(sample):
            position += 1
            rows.append(
                c.row(
                    Tumor_Sample_Barcode=sample,
                    Hugo_Symbol=gene,
                    Entrez_Gene_Id=p.ENTREZ[gene],
                    Variant_Classification=value,
                    Mutation_Status=status,
                    Start_Position=str(position),
                    End_Position=str(position),
                )
            )
    columns = c.COLUMNS if study.status else tuple(x for x in c.COLUMNS if x != "Mutation_Status")
    if study.sv is not None:
        matrix = "SAMPLE_ID\tmutations\tstructural_variants\n" + "".join(
            f"{sample}\t{cells[0]}\t{cells[1]}\n" for sample, cells in study.matrix.items()
        )
    else:
        matrix = "SAMPLE_ID\tmutations\n" + "".join(
            f"{sample}\t{cells[0]}\n" for sample, cells in study.matrix.items()
        )
    files: dict[str, Any] = {
        "data_clinical_sample_DOT_txt": samples.encode(),
        "data_clinical_patient_DOT_txt": patients.encode(),
        "data_mutations_DOT_txt": c.maf(rows, columns),
        "case_lists__cases_sequenced_DOT_txt": c.case_list("sequenced", study.samples),
        "meta_gene_panel_matrix_DOT_txt": (
            f"cancer_study_identifier: {c.SID}\ngenetic_alteration_type: GENE_PANEL_MATRIX\n"
            "datatype: GENE_PANEL_MATRIX\ndata_filename: data_gene_panel_matrix.txt\n"
        ).encode(),
        "data_gene_panel_matrix_DOT_txt": matrix.encode(),
    }
    if study.filter is not None:
        listed = "variant_classification_filter: " + ", ".join(study.filter) + "\n"
        files["meta_mutations_DOT_txt"] = (c.META + listed).encode()
    for panel, genes in (study.definitions or {}).items():
        body = f"stable_id: {panel}\ndescription: a panel\ngene_list: " + "\t".join(genes) + "\n"
        files[f"gene_panels__data_gene_panel_{panel}_DOT_txt"] = body.encode()
    if study.cna is not None:
        n = cna_corpus()
        header: tuple[str, ...] = ("Hugo_Symbol", *study.cna_samples())
        lines = [header] + [
            (gene, *(cells.get(s, "NA") for s in study.cna_samples()))
            for gene, cells in study.cna.items()
        ]
        if study.cna_rows is not None:
            header = ("Hugo_Symbol", "Entrez_Gene_Id", *study.cna_samples())
            lines = [header] + [
                (gene, entrez, *(cells.get(s, "NA") for s in study.cna_samples()))
                for gene, entrez, cells in study.cna_rows
            ]
        files["meta_cna_DOT_txt"] = n.meta()
        files["data_cna_DOT_txt"] = n.tsv(lines)
        files["case_lists__cases_cna_DOT_txt"] = n.cna_list(study.cna_samples())
    if study.sv is not None:
        s = sv_corpus()

        def entrez(symbol: str) -> str:
            return p.ENTREZ["EML4"] if symbol in p.SITE_NULL else p.ENTREZ[symbol]

        events = [
            s.row(
                Sample_Id=sample,
                SV_Status=status,
                Site1_Hugo_Symbol=first,
                Site1_Entrez_Gene_Id=entrez(first),
                Site2_Hugo_Symbol=second,
                Site2_Entrez_Gene_Id=entrez(second),
            )
            for sample, found in study.sv.items()
            for first, second, status in found
        ]
        files["meta_sv_DOT_txt"] = s.META.encode()
        files["data_sv_DOT_txt"] = s.sv(events)
    return c.study(**files)


def write(world: Any, name: str, files: Mapping[str, Any]) -> Path:
    directory = world.root / "imports" / name
    for path, content in files.items():
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content if isinstance(content, bytes) else content.encode())
    return directory


ASSERT = {"op": "confirm", "descriptor": "cna_calls.cna", "pointers": ["/fields/maps_to"]}


def releases(world: Any, registry: PackRegistry) -> dict[str, str]:
    """Each predictor study imported (``a_asserted``: ``a`` once the value map is asserted), by
    name, to its manifest."""
    p = predictor()
    found: dict[str, str] = {}
    for name, study in p.STUDIES.items():
        if study.asserted:
            continue
        published = world.publish(
            name, write(world, name, study_files(study)), registry, pack="onco"
        )
        found[name] = published.manifest
    world.curate("a", registry, ASSERT)
    latest = world.store.latest("a")
    assert latest is not None
    found["a_asserted"] = latest.manifest
    return found


def rendered(value: Any) -> str:
    p = predictor()
    truth = {"TRUE": p.T, "FALSE": p.F, "UNKNOWN": p.U}[value.value.value]
    reasons = frozenset(str(r.value) for r in value.reasons)
    flags = frozenset(str(f.value) for f in value.flags)
    return p.render(p.V(truth, reasons, flags))


def resolved(release: Any, clause: Mapping[str, Any], unit: str, registry: PackRegistry) -> Any:
    from aibi.core.engine.resolve import resolve
    from aibi.core.schema.loading import load_document

    written = {"aibi": "1", "dataset": "d", "unit": unit, "cohorts": {"c": {"all": [clause]}}}
    loaded = load_document(json.dumps(written))
    assert loaded.document is not None, loaded.refusals
    found = resolve(loaded.document, {"d": release}, loaded.positions, registry=registry)
    if found.refusals:
        return ",".join(sorted({str(r.code) for r in found.refusals}))
    return found.cohorts["c"]


def sql_values(
    cohorts: Sequence[Any], sources: Mapping[str, Any], path: str, monkeypatch: pytest.MonkeyPatch
) -> list[Any]:
    from aibi.core.engine import sql
    from aibi.core.engine.queries import run_cohorts
    from aibi.core.engine.worker import Workers
    from aibi.core.schema.limits import QueryLimits

    workers = Workers(QueryLimits())
    found: list[Any] = []
    with monkeypatch.context() as patch:
        patch.setattr(sql, "_Compiler", forcing().forced_compiler(path))
        for start in range(0, len(cohorts), BATCH):
            counted = run_cohorts(cohorts[start : start + BATCH], sources, workers, values=True)
            found.extend(c.values for c in counted)
    return found


def leaf(case: Any) -> dict[str, Any]:
    found: dict[str, Any] = {"kind": "onco.genomic", "q": case.q}
    if case.skip is not None:
        found["skip"] = list(case.skip)
    return found


def test_the_engine_is_the_predictor_s(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every case on every study it names, at both units: the evaluator equal to the predictor
    (answer, reasons, flags; refusal codes), and the SQL compiler equal to the evaluator by both
    paths, through the worker."""
    from aibi.core.engine.evaluate import evaluate

    p = predictor()
    manifests = releases(world, registry)
    totals = {"cases": 0, "refused": 0, "answers": 0, "false": 0, "unknown": 0, "true": 0}
    totals["profiled"] = 0
    for name, study in p.STUDIES.items():
        manifest = manifests[name]
        release = world.store.load(manifest)
        ids = {d.id for d in release.descriptors}
        assert ("cov:mutations.tumor_sample_barcode" in ids) == study.maf_coverage, name
        (table,) = [d for d in release.descriptors if d.id == "mutations"]
        member = table.extensions["onco"]["variant_classification_filter"]
        want_member = (
            {"default": True} if study.filter is None else {"listed": sorted(set(study.filter))}
        )
        assert member == want_member, name
        assert ("cov:structural_variant_sites.sample_id" in ids) == p.sv_coverage(study), name
        flags = {
            d.id: d.extensions["onco"].get("all_assessed")
            for d in release.descriptors
            if d.id in ("mutations", "structural_variant_sites")
        }
        assert flags.get("mutations") == p.mut_flag(study), name
        assert flags.get("structural_variant_sites") == p.sv_flag(study), name
        sources = {manifest: world.store.sources(manifest)}
        cohorts: list[Any] = []
        expected: list[tuple[Any, ...]] = []
        for case in p.cases(study):
            for unit in ("samples", "patients"):
                totals["cases"] += 1
                found = resolved(release, leaf(case), unit, registry)
                want_refused = p.refused(study, case)
                if isinstance(found, str) or want_refused is not None:
                    assert found == want_refused, (name, case.q, case.skip, unit, found)
                    totals["refused"] += 1
                    continue
                values = evaluate(found).values
                table = release.rows(unit)
                key = "sample_id" if unit == "samples" else "patient_id"
                for row, value in enumerate(values):
                    uid = str(table.cell(row, key).value)
                    want = p.render(p.answer(study, case, unit, uid))
                    assert rendered(value) == want, (name, case.q, case.skip, unit, uid)
                    totals["answers"] += 1
                    totals["false"] += want.startswith("FALSE")
                    totals["true"] += want.startswith("TRUE")
                    totals["unknown"] += want.startswith("U(")
                totals["profiled"] += "_PROFILED" in case.q
                cohorts.append(found)
                expected.append(tuple(values))
        for path in ("main", "one_group"):
            got = sql_values(cohorts, sources, path, monkeypatch)
            mismatched = [
                i for i, (a, b) in enumerate(zip(got, expected, strict=True)) if tuple(a) != b
            ]
            assert mismatched == [], (name, path, len(mismatched))
    assert totals["refused"] > 0
    assert totals["false"] > 0
    assert totals["profiled"] > 0
    print(f"genomic oracle: {totals}")


def _codes(found: Any) -> set[str]:
    return {str(r.code) for r in found.refusals}


def _resolve(release: Any, clauses: Mapping[str, Any], unit: str, registry: PackRegistry) -> Any:
    from aibi.core.engine.resolve import resolve
    from aibi.core.schema.loading import load_document

    written = {
        "aibi": "1",
        "dataset": "d",
        "unit": unit,
        "cohorts": {name: {"all": [clause]} for name, clause in clauses.items()},
    }
    loaded = load_document(json.dumps(written))
    assert loaded.document is not None, loaded.refusals
    return resolve(loaded.document, {"d": release}, loaded.positions, registry=registry)


def test_no_compile_gives_a_shape_the_coverage_refuses(world: Any, registry: PackRegistry) -> None:
    """Over every term and every pair of terms, on three genes and several skip sets, at the
    samples and the patients of a study with the coverages and one without: no expansion is
    refused ``SCOPE_COLUMN_MENTION`` or ``FILTER_COLUMN_MENTION`` (or ``PACK_FAILED``); any
    refusal is the pack's own."""
    genomic = importlib.import_module("aibi.packs.onco.genomic")
    manifests = releases(world, registry)
    released = {name: world.store.load(manifests[name]) for name in ("a", "b", "c")}
    pairs = [" ".join(p) for p in itertools.combinations(genomic.TERMS, 2)]
    singles = list(genomic.TERMS)
    seen: set[str] = set()
    for name in ("a", "b", "c"):
        for unit in ("samples", "patients"):
            clauses: dict[str, Any] = {}
            for gene, terms in itertools.product(("TP53", "TERT", "KRAS"), singles + pairs):
                for skip in (None, [], ["silent", "Missense_Mutation"]):
                    leaf: dict[str, Any] = {"kind": "onco.genomic", "q": f"{gene}: {terms}"}
                    if skip is not None:
                        leaf["skip"] = skip
                    clauses[f"c{len(clauses)}"] = leaf
            for start in range(0, len(clauses), 6):
                chunk = dict(list(clauses.items())[start : start + 6])
                found = _resolve(released[name], chunk, unit, registry)
                codes = _codes(found)
                seen |= codes
                assert not codes & {"SCOPE_COLUMN_MENTION", "FILTER_COLUMN_MENTION", "PACK_FAILED"}
                assert all(c.startswith("onco.GENOMIC_") for c in codes), codes
    assert {
        "onco.GENOMIC_EMPTY_CLASS",
        "onco.GENOMIC_CNA_UNASSERTED",
        "onco.GENOMIC_NO_TABLE",
    } <= seen
