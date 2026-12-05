"""The SV site table's coverage held to an independent predictor (SPEC D454, M4.2b-2c-2).

The study's truth is written in ``sv_coverage_predictor.py``, which imports nothing of ``aibi``:
each sample's two gene panel matrix cells (``mutations`` and ``structural_variants``, which differ
for most samples), the definitions, each event's two site symbols and its status (the four
spellings of no value, an Entrez-only site, an event with one gene at both sites, off-panel
genes, a sample the matrix does not list), the patients. This module writes that truth as a
cBioPortal study, imports it through the real pack as it is and as 0.12.0 imported it (the site
table, no coverage), and holds on every case of the predictor's grammar, before and after the
coverage:

- the evaluator's answer, its reasons and flags, unit by unit, to the predictor's (and its
  refusal codes);
- after the coverage, the SQL compiler's to the evaluator's by both of D449's paths (main's and
  the one-group path, forced as ``tests/core/engine/forcing.py`` forces them), through the
  server's worker (``run_cohorts``), in batches;
- the predictor module's imports (none of ``aibi``).

*k* is not an axis: a per-unit answer does not depend on it (D453's per-unit statement).
"""

import ast
import functools
import importlib
import importlib.util
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from aibi.core.schema.pack_api import PackRegistry

HERE = Path(__file__).resolve().parent
BATCH = 120
"""The cohorts of one worker run."""


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def predictor() -> ModuleType:
    return _load("sv_coverage_predictor_oracle", HERE / "sv_coverage_predictor.py")


@functools.cache
def maf_corpus() -> ModuleType:
    return _load("mutation_corpus_sv_oracle", HERE / "mutation_corpus.py")


@functools.cache
def sv_corpus() -> ModuleType:
    return _load("structural_corpus_sv_oracle", HERE / "structural_corpus.py")


@functools.cache
def forcing() -> ModuleType:
    return _load("forcing_sv_coverage", HERE.parents[1] / "core" / "engine" / "forcing.py")


def study_files() -> dict[str, bytes]:
    """The predictor's truth as a cBioPortal study: the samples, the patients, a MAF of two rows,
    the ``_sequenced`` list, the SV file, the matrix with both columns and one file a definition
    in ``gene_panels/``."""
    p = predictor()
    c = maf_corpus()
    s = sv_corpus()
    samples = "#Patient\tSample\n#p\ts\n#STRING\tSTRING\n#1\t1\nPATIENT_ID\tSAMPLE_ID\n" + "".join(
        f"{q}\t{sample}\n" for q, found in p.PATIENT.items() for sample in found
    )
    patients = "#Patient\tSex\n#p\ts\n#STRING\tSTRING\n#1\t1\nPATIENT_ID\tSEX\n" + "".join(
        f"{q}\tF\n" for q in p.PATIENT
    )
    maf = c.maf([c.row(Tumor_Sample_Barcode="S1"), c.row(Tumor_Sample_Barcode="S2")])

    def entrez(symbol: str) -> str:
        return p.ENTREZ_ONLY if symbol in p.NULL else p.ENTREZ[symbol]

    events = [
        s.row(
            Sample_Id=sample,
            SV_Status=status,
            Site1_Hugo_Symbol=first,
            Site1_Entrez_Gene_Id=entrez(first),
            Site2_Hugo_Symbol=second,
            Site2_Entrez_Gene_Id=entrez(second),
        )
        for sample, found in p.EVENTS.items()
        for first, second, status in found
    ]
    matrix = "SAMPLE_ID\tmutations\tstructural_variants\n" + "".join(
        f"{sample}\t{cells[0]}\t{cells[1]}\n" for sample, cells in p.MATRIX.items()
    )
    files: dict[str, Any] = {
        "data_clinical_sample_DOT_txt": samples.encode(),
        "data_clinical_patient_DOT_txt": patients.encode(),
        "data_mutations_DOT_txt": maf,
        "case_lists__cases_sequenced_DOT_txt": c.case_list("sequenced", list(p.EVENTS)),
        "meta_sv_DOT_txt": s.META.encode(),
        "data_sv_DOT_txt": s.sv(events),
        "meta_gene_panel_matrix_DOT_txt": (
            f"cancer_study_identifier: {c.SID}\ngenetic_alteration_type: GENE_PANEL_MATRIX\n"
            "datatype: GENE_PANEL_MATRIX\ndata_filename: data_gene_panel_matrix.txt\n"
        ).encode(),
        "data_gene_panel_matrix_DOT_txt": matrix.encode(),
    }
    for panel, genes in p.DEFINITIONS.items():
        body = f"stable_id: {panel}\ndescription: a panel\ngene_list: " + "\t".join(genes) + "\n"
        files[f"gene_panels__data_gene_panel_{panel}_DOT_txt"] = body.encode()
    return c.study(**files)


def write(world: Any, name: str, files: Mapping[str, Any]) -> Path:
    directory = world.root / "imports" / name
    for path, content in files.items():
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content if isinstance(content, bytes) else content.encode())
    return directory


def as_pack_0120(monkeypatch: pytest.MonkeyPatch) -> None:
    """The pack as 0.12.0 imported a study: the site table and no coverage of it."""
    genepanels = importlib.import_module("aibi.packs.onco.genepanels")
    monkeypatch.setattr(genepanels, "sv_coverage", lambda *args: None)


def published(
    world: Any, registry: PackRegistry, name: str, after: bool, monkeypatch: pytest.MonkeyPatch
) -> str:
    with monkeypatch.context() as patched:
        if not after:
            as_pack_0120(patched)
        found = world.publish(name, write(world, name, study_files()), registry, pack="onco")
    return found.manifest


def rendered(value: Any) -> str:
    """An engine truth value as the predictor renders its answers."""
    p = predictor()
    truth = {"TRUE": p.T, "FALSE": p.F, "UNKNOWN": p.U}[value.value.value]
    reasons = frozenset(str(r.value) for r in value.reasons)
    flags = frozenset(str(f.value) for f in value.flags)
    return p.render(p.V(truth, reasons, flags))


def resolved(release: Any, clause: Mapping[str, Any], unit: str, registry: PackRegistry) -> Any:
    """The case's one cohort, resolved, or its refusal codes, comma-joined."""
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
    """Each cohort's truth values by the SQL compiler taking ``path``, through the worker."""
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


def test_the_predictor_imports_nothing_of_aibi() -> None:
    """The predictor imports the standard library alone (no ``aibi``, no test module)."""
    tree = ast.parse((HERE / "sv_coverage_predictor.py").read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "a relative import"
            assert node.module is not None
            names.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in ("__import__", "exec", "eval"), node.func.id
    assert names == {"itertools", "collections", "dataclasses", "typing"}, names


def test_the_truth_is_what_the_plan_asks() -> None:
    """The fixture holds what makes the oracle able to fail (review m1, D454): the two matrix
    cells differ for most samples, in both directions of ``NA``; every spelling of no value as a
    symbol and as a status; an Entrez-only site; an event with one gene at both sites; a site off
    its sample's panel; a sample the matrix does not list; each D7 kind of SV cell."""
    p = predictor()
    differing = [s for s, (mutations, sv) in p.MATRIX.items() if mutations != sv]
    assert len(differing) >= len(p.MATRIX) - 1
    assert any(m == "NA" and p.assigned(s) for s, (m, _) in p.MATRIX.items())
    assert any(m in p.DEFINITIONS and sv == "NA" for s, (m, sv) in p.MATRIX.items())
    symbols = {g for found in p.EVENTS.values() for e in found for g in e[:2]}
    statuses = {e[2] for found in p.EVENTS.values() for e in found}
    assert symbols >= p.NULL
    assert statuses >= p.NULL
    assert any(a == b and a not in p.NULL for found in p.EVENTS.values() for a, b, _ in found)
    assert {"NA", "WGS", "WXS/WGS", "p1", "P9"} <= {sv for _, sv in p.MATRIX.values()}
    assert p.NOT_IN_MATRIX
    off = [
        (s, g)
        for s in p.EVENTS
        for g, _, _ in p.rows(s)
        if p.assigned(s) and g not in p.NULL and g not in p.DEFINITIONS[p.assigned(s)]
    ]
    assert off


def test_the_engine_is_the_predictor_s(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every case of the grammar, before and after the coverage: the evaluator equal to the
    predictor (answer, reasons, flags; refusal codes), and after the coverage the SQL compiler
    equal to the evaluator by both paths, through the worker."""
    from aibi.core.engine.evaluate import evaluate

    p = predictor()
    totals = {"cases": 0, "refused": 0, "answers": 0, "false": 0}
    for after in (False, True):
        manifest = published(world, registry, "after" if after else "before", after, monkeypatch)
        release = world.store.load(manifest)
        ids = {d.id for d in release.descriptors}
        assert ("cov:structural_variant_sites.sample_id" in ids) == after
        sources = {manifest: world.store.sources(manifest)}
        cohorts: list[Any] = []
        expected: list[tuple[Any, ...]] = []
        for case in p.cases(after):
            totals["cases"] += 1
            found = resolved(release, case.clause, case.unit, registry)
            if isinstance(found, str) or case.refused is not None:
                assert found == case.refused, (case.shape, case.unit, found)
                totals["refused"] += 1
                continue
            values = evaluate(found).values
            table = release.rows(case.unit)
            key = "sample_id" if case.unit == "samples" else "patient_id"
            for row, value in enumerate(values):
                uid = str(table.cell(row, key).value)
                want = p.render(case.answer(uid))
                assert rendered(value) == want, (case.shape, case.unit, uid)
                totals["answers"] += 1
                totals["false"] += want.startswith("FALSE")
            cohorts.append(found)
            expected.append(tuple(values))
        for path in ("main", "one_group") if after else ():
            got = sql_values(cohorts, sources, path, monkeypatch)
            mismatched = [
                i for i, (a, b) in enumerate(zip(got, expected, strict=True)) if tuple(a) != b
            ]
            assert mismatched == [], (path, len(mismatched))
    assert totals["refused"] > 0
    assert totals["false"] > 0
    print(f"sv coverage oracle: {totals}")
