"""The pack's patient coverage and the leaf's lift (SPEC D457, M4.3 slice 2b).

The importer declares ``cov:samples.<patient id>`` with ``parents: "all"`` beside the relationship
from the samples to the patients (every patient of the patient file has a sample in the sample
file), with the relationship's status, so that the gate drops it with a dangling relationship, and
not at all where a patient lacks a sample; and every clause the ``onco.genomic`` leaf emits is
lifted ``assessed``. This module holds:

- the descriptor as built (fields, statuses, evidence), proposed and dropped with a dangling
  relationship, not declared where a patient has no sample (the note counts them: the class test
  over patient files of 1 to 4 patients, every subset of them with a sample, with and without a
  dangling sample), absent without a patient file; an operator's coverage on such a release carried
  by a re-import that writes the note again;
- a release without the coverage keeping its truth values at the patients and losing ``NOT_COVERED``
  from their reasons, with ``LIFT_DIFFERS`` raised under *k*;
- a release of pack 0.15.0 (no patient coverage) re-imported by 0.16.0 gains it, an operator's
  removal of it is carried by a re-import, a release whose relationship an operator removed is
  re-imported without both, and the patients' answers follow (TRUE or UNKNOWN only without it,
  FALSE with it);
- the samples' clauses and answers unchanged by the lift with ``results_version`` held fixed (the
  resolved clause and every unit's answer are those of the unlifted expansion);
- the golden counts at the patients over the demo release, a clinical sample question among them,
  and ``LIFT_DIFFERS`` reported at *k* 2 to 5;
- the rule per table (a patient FALSE while each of its samples is UNKNOWN for the whole question);
- the category memberships at the patients disclosed as without the coverage (a ``parents:
  "all"`` coverage adds no gate check, D383, D384);
- the summary's conditional sentence.

The answers at the patients are held to the independent predictors in ``test_coverage_oracle``,
``test_sv_coverage_oracle`` and ``genomic/test_genomic_oracle``.
"""

import functools
import importlib
import importlib.util
import json
import shutil
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from pydantic import JsonValue

from aibi.core.importers.confine import Confinement
from aibi.core.schema.descriptors import CoverageDescriptor, Descriptor
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.pack_api import ImportOptions, PackRegistry

pytestmark = pytest.mark.usefixtures("leaf_state_guard")
"""D438's state guards around every test that calls the leaf (``conftest.leaf_state_guard``)."""

HERE = Path(__file__).resolve().parent
DEMO = HERE.parents[3] / "fixtures" / "onco" / "demo_study"
MODULE = "aibi.packs.onco.genomic"
COVERAGE = "cov:samples.patient_id"
RELATIONSHIP = "rel:samples.patient_id"
BY = "importer:onco@0.17.0"
CLAIM = "Every patient of the patient file has a sample in the sample file (D457)"


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def predictor() -> ModuleType:
    return _load("genomic_predictor_patients", HERE / "genomic_predictor.py")


@functools.cache
def oracle() -> ModuleType:
    return _load("genomic_oracle_patients", HERE / "genomic" / "test_genomic_oracle.py")


def _descriptors(world: Any, manifest: str) -> dict[str, Descriptor]:
    return {d.id: d for d in world.store.descriptors(manifest)}


def _latest(world: Any, dataset: str) -> dict[str, Descriptor]:
    found = world.store.latest(dataset)
    assert found is not None
    return _descriptors(world, found.manifest)


def _demo(world: Any, name: str = "demo") -> Path:
    target = world.root / "imports" / name
    shutil.copytree(DEMO, target)
    return target


def _clinical(sample_rows: list[str], patient_rows: list[str] | None) -> dict[str, bytes]:
    files = {
        "meta_study.txt": (DEMO / "meta_study.txt").read_bytes(),
        "meta_clinical_sample.txt": (DEMO / "meta_clinical_sample.txt").read_bytes(),
        "data_clinical_sample.txt": (
            "#Patient\tSample\n#P\tS\n#STRING\tSTRING\n#1\t1\nPATIENT_ID\tSAMPLE_ID\n"
            + "".join(row + "\n" for row in sample_rows)
        ).encode(),
    }
    if patient_rows is not None:
        files["meta_clinical_patient.txt"] = (DEMO / "meta_clinical_patient.txt").read_bytes()
        files["data_clinical_patient.txt"] = (
            "#Patient\tSex\n#P\tS\n#STRING\tSTRING\n#1\t1\nPATIENT_ID\tSEX\n"
            + "".join(row + "\n" for row in patient_rows)
        ).encode()
    return files


def _import_result(onco: ModuleType, directory: Path) -> Any:
    """The importer's result before the gate."""
    confinement = Confinement.of(directory.parent)
    options = ImportOptions(
        dataset="d", reader=confinement, limits=ImportLimits(), at="2026-01-01T00:00:00Z"
    )
    return onco.PACK.importer.import_source(confinement.confine(directory), options)


def _imported(onco: ModuleType, directory: Path) -> dict[str, Descriptor]:
    """The importer's descriptors before the gate."""
    return {d.id: d for d in _import_result(onco, directory).descriptors}


# --- The descriptor -------------------------------------------------------------------------------


def test_the_patient_coverage_is_declared_beside_the_relationship(
    world: Any, registry: PackRegistry
) -> None:
    """``cov:samples.patient_id``: the relationship and ``parents: "all"``, both ``imported`` with
    the claim as their evidence, no ``parent_scope`` and no record filter; its label the pack's."""
    published = world.publish("demo", _demo(world), registry, pack="onco")
    found = _descriptors(world, published.manifest)
    coverage = found[COVERAGE]
    assert isinstance(coverage, CoverageDescriptor)
    assert coverage.model_dump(mode="json", exclude={"curation"}) == {
        "kind": "coverage",
        "id": COVERAGE,
        "version": 1,
        "label": "samples.patient_id coverage",
        "fields": {"relationship": RELATIONSHIP, "parents": "all"},
    }
    entries = {
        pointer: (entry.status, entry.by, entry.evidence)
        for pointer, entry in coverage.curation.items()
    }
    assert entries == {
        "/label": ("imported_default", BY, None),
        "/fields/relationship": ("imported", BY, CLAIM),
        "/fields/parents": ("imported", BY, CLAIM),
    }
    assert RELATIONSHIP in found
    build = importlib.import_module("aibi.packs.onco.build")
    assert build.PATIENT_COVERAGE == CLAIM


def test_a_dangling_sample_proposes_the_coverage_and_the_gate_drops_both(
    world: Any, registry: PackRegistry, onco: ModuleType
) -> None:
    """Where a sample's patient has no row the importer proposes the relationship and the coverage
    alike; the gate drops both, each with a note; closed again, both are imported."""
    dangling = _clinical(["P1\tS1", "P2\tS3", "P9\tS2"], ["P1\tF", "P2\tM"])
    directory = world.write("s", dangling)
    before = _imported(onco, directory)
    statuses = {pointer: entry.status for pointer, entry in before[COVERAGE].curation.items()}
    assert statuses == {
        "/label": "imported_default",
        "/fields/relationship": "proposed",
        "/fields/parents": "proposed",
    }
    relationship = before[RELATIONSHIP].curation
    assert {e.status for p, e in relationship.items() if p != "/label"} == {"proposed"}
    published = world.publish("s", directory, registry, pack="onco")
    found = _descriptors(world, published.manifest)
    assert not {RELATIONSHIP, COVERAGE} & set(found)
    said = [n.kind + " " + str(n.subject) for n in published.notes]
    assert f"dropped {COVERAGE}" in said
    assert f"dropped {RELATIONSHIP}" in said
    (note,) = [n for n in published.notes if n.kind == "not_proposed" and n.subject == RELATIONSHIP]
    words = "".join(getattr(segment, "text", "") for segment in note.message)
    assert "the relationship and the patient coverage are proposed and the gate drops them" in words
    assert "If an operator removed either in a session" in words
    closed = world.write("c", _clinical(["P1\tS1", "P2\tS2"], ["P1\tF", "P2\tM"]))
    statuses = {p: e.status for p, e in _imported(onco, closed)[COVERAGE].curation.items()}
    assert set(statuses.values()) == {"imported", "imported_default"}


def test_a_patient_with_no_sample_prevents_the_coverage(
    world: Any, registry: PackRegistry, onco: ModuleType
) -> None:
    """Where the patient file lists a patient the sample file has no row for, the importer does
    not declare the coverage (a proposed one that holds survives the gate, so a proposal would
    not drop it): the relationship is imported, the import's note counts such patients, never
    names them (``not_proposed`` is a kind the public queue leaves out wherever a table is
    withheld, D453), and the patients answer TRUE or UNKNOWN only (D457 iii)."""
    from aibi.core.catalog.notes import NOTE_READS

    rows = ["P1\tF", "P2\tM", "P3\tM", "P4\tF"]
    directory = world.write("s", _clinical(["P1\tS1", "P2\tS2"], rows))
    before = _imported(onco, directory)
    assert COVERAGE not in before
    assert {e.status for p, e in before[RELATIONSHIP].curation.items() if p != "/label"} == {
        "imported"
    }
    published = world.publish("s", directory, registry, pack="onco")
    found = _descriptors(world, published.manifest)
    assert RELATIONSHIP in found
    assert COVERAGE not in found
    (note,) = [n for n in published.notes if n.kind == "not_proposed" and n.subject == RELATIONSHIP]
    assert note.count == 2
    words = "".join(getattr(segment, "text", "") for segment in note.message)
    assert "patients that have no sample in the sample file" in words
    assert "P3" not in words
    assert "P4" not in words
    assert NOTE_READS["not_proposed"] == "any"
    release = world.store.load(published.manifest)
    clause = {"kind": "exists", "table": "samples", "where": []}
    answers = list(_answers(release, clause, "patients", registry).values())
    assert any(a.startswith("TRUE") for a in answers), answers
    assert not any(a.startswith("FALSE") for a in answers), answers
    complete = world.write("c", _clinical(["P1\tS1", "P2\tS2"], rows[:2]))
    statuses = {p: e.status for p, e in _imported(onco, complete)[COVERAGE].curation.items()}
    assert set(statuses.values()) == {"imported", "imported_default"}
    both = world.write("b", _clinical(["P1\tS1", "P9\tS2"], rows[:3]))
    result = _import_result(onco, both)
    imported = {d.id: d for d in result.descriptors}
    assert COVERAGE not in imported
    assert {e.status for p, e in imported[RELATIONSHIP].curation.items() if p != "/label"} == {
        "proposed"
    }
    (said,) = [
        "".join(getattr(segment, "text", "") for segment in n.message)
        for n in result.notes
        if n.kind == "not_proposed"
        and n.subject == RELATIONSHIP
        and "samples whose patient has no row" in "".join(getattr(g, "text", "") for g in n.message)
    ]
    assert "the relationship is proposed and the gate drops it" in said
    assert "coverage" not in said


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_the_coverage_is_declared_exactly_when_every_patient_has_a_sample(
    world: Any, registry: PackRegistry, onco: ModuleType, n: int
) -> None:
    """The class test of D457 (iii): patient files of 1 to 4 patients, every subset of them with a
    sample (the sample file holds one row each, and is not empty), with and without a sample of a
    patient the file does not list. The importer declares the coverage exactly when no patient
    lacks a sample (with a dangling sample it is proposed, and the gate drops it with the
    relationship); the ``not_proposed`` note on the relationship that counts patients with no
    sample is present exactly when that count is not 0 and carries it; and where the relationship
    stays and the coverage is not declared, no patient answers FALSE to ``exists samples``: a
    patient with no sample is UNKNOWN for ``NO_INFORMATION`` alone, without ``NOT_COVERED`` (D457
    iii)."""
    patients = [f"P{i}\tF" for i in range(n)]
    clause = {"kind": "exists", "table": "samples", "where": []}
    cases = 0
    for mask in range(2**n):
        sampled = [i for i in range(n) if mask >> i & 1]
        for dangling in (False, True):
            rows = [f"P{i}\tS{i}" for i in sampled] + (["P9\tS9"] if dangling else [])
            if not rows:
                continue
            name = f"c{n}_{mask}_{int(dangling)}"
            directory = world.write(name, _clinical(rows, patients))
            result = _import_result(onco, directory)
            unsampled = n - len(sampled)
            assert (COVERAGE in {d.id for d in result.descriptors}) == (unsampled == 0), name
            said = [
                note
                for note in result.notes
                if note.kind == "not_proposed"
                and note.subject == RELATIONSHIP
                and "patients that have no sample in the sample file"
                in "".join(getattr(segment, "text", "") for segment in note.message)
            ]
            assert [note.count for note in said] == ([unsampled] if unsampled else []), name
            cases += 1
            if dangling:
                (lost,) = [
                    "".join(getattr(segment, "text", "") for segment in note.message)
                    for note in result.notes
                    if note.kind == "not_proposed"
                    and note.subject == RELATIONSHIP
                    and "samples whose patient has no row"
                    in "".join(getattr(segment, "text", "") for segment in note.message)
                ]
                assert ("the patient coverage are proposed" in lost) == (unsampled == 0), name
                assert ("the relationship is proposed and the gate drops it" in lost) == (
                    unsampled != 0
                ), name
                continue
            published = world.publish(name, directory, registry, pack="onco")
            assert (COVERAGE in _descriptors(world, published.manifest)) == (unsampled == 0), name
            release = world.store.load(published.manifest)
            answers = _answers(release, clause, "patients", registry)
            assert set(answers) == {f"P{i}" for i in range(n)}, name
            for i in range(n):
                want = "TRUE" if i in sampled else "U(NO_INFORMATION)"
                assert answers[f"P{i}"] == want, (name, i, answers)
    assert cases == 2 ** (n + 1) - 1


def test_an_operators_coverage_is_carried_where_a_re_import_notes_the_unsampled(
    world: Any, registry: PackRegistry
) -> None:
    """An operator who declares the coverage in a session on a release with a patient that has no
    sample keeps it through a re-import, which writes the note of such patients again: the note
    says what the importer did (it does not declare the coverage), not what the release holds, and
    the patient with no sample then answers FALSE (D457 iii, v)."""
    rows = ["P1\tF", "P2\tM", "P3\tM"]
    directory = world.write("s", _clinical(["P1\tS1", "P2\tS2"], rows))
    world.publish("s", directory, registry, pack="onco")
    assert COVERAGE not in _latest(world, "s")
    coverage: JsonValue = {
        "op": "put",
        "descriptor": {
            "kind": "coverage",
            "id": COVERAGE,
            "label": "samples.patient_id coverage",
            "fields": {"relationship": RELATIONSHIP, "parents": "all"},
        },
    }
    world.curate("s", registry, coverage)  # type: ignore[arg-type]
    assert COVERAGE in _latest(world, "s")
    patients = directory / "data_clinical_patient.txt"
    patients.write_bytes(patients.read_bytes().replace(b"P1\tF", b"P1\tM"))
    published = world.reimport("s", directory, registry, pack="onco")
    assert COVERAGE in _descriptors(world, published.manifest)
    (note,) = [n for n in published.notes if n.kind == "not_proposed" and n.subject == RELATIONSHIP]
    assert note.count == 1
    words = "".join(getattr(segment, "text", "") for segment in note.message)
    assert "the patient coverage is not declared by the importer" in words
    assert "unless an operator declares it in a session" in words
    assert "is not declared, so" not in words
    release = world.store.load(published.manifest)
    clause = {"kind": "exists", "table": "samples", "where": []}
    answers = _answers(release, clause, "patients", registry)
    assert answers == {"P1": "TRUE", "P2": "TRUE", "P3": "FALSE"}


def test_a_study_without_a_patient_file_declares_no_patient_coverage(
    world: Any, registry: PackRegistry
) -> None:
    published = world.publish(
        "s", world.write("s", _clinical(["P1\tS1"], None)), registry, pack="onco"
    )
    found = _descriptors(world, published.manifest)
    assert not any(isinstance(d, CoverageDescriptor) for d in found.values())


# --- The answers at the patients ------------------------------------------------------------------


def _counted(
    world: Any,
    registry: PackRegistry,
    dataset: str,
    clause: Any,
    unit: str,
    k: int | None = None,
) -> dict[str, Any]:
    from aibi.core.catalog.service import Catalog
    from aibi.core.catalog.tools import BY_NAME, call
    from aibi.core.engine.worker import Workers
    from aibi.core.schema.cohorts import CohortCounts
    from aibi.core.schema.limits import QueryLimits

    catalog = Catalog(world.store, workers=Workers(QueryLimits()), floor=k, registry=registry)
    document = {"aibi": "1", "dataset": dataset, "unit": unit, "cohorts": {"c": {"all": [clause]}}}
    found = call(catalog, BY_NAME["count_cohort"], json.dumps({"document": document}).encode())
    assert isinstance(found, CohortCounts), found
    (named,) = found.counts
    dumped = named.count.model_dump(mode="json")
    return dict(dumped["population"], caveats=dumped.get("caveats", []))


def _resolved(release: Any, clause: Mapping[str, Any], unit: str, registry: PackRegistry) -> Any:
    from aibi.core.engine.resolve import resolve
    from aibi.core.schema.loading import load_document

    written = {"aibi": "1", "dataset": "d", "unit": unit, "cohorts": {"c": {"all": [clause]}}}
    loaded = load_document(json.dumps(written))
    assert loaded.document is not None, loaded.refusals
    found = resolve(loaded.document, {"d": release}, loaded.positions, registry=registry)
    assert found.refusals == [], found.refusals
    return found.cohorts["c"]


def _answers(release: Any, clause: Mapping[str, Any], unit: str, registry: PackRegistry) -> Any:
    """Each unit's rendered answer (truth, reasons, flags), by its key."""
    from aibi.core.engine.evaluate import evaluate

    table = release.rows(unit)
    key = "sample_id" if unit == "samples" else "patient_id"
    o = oracle()
    return {
        str(table.cell(row, key).value): o.rendered(value)
        for row, value in enumerate(evaluate(_resolved(release, clause, unit, registry)).values)
    }


LEAF = {"kind": "onco.genomic", "q": "TP53: MUT"}
GOLDEN: list[tuple[str, Any, str, dict[str, Any]]] = [
    (
        "TP53: MUT",
        LEAF,
        "patients",
        {"n_true": 1, "n_false": 1, "n_unknown": 6, "lift_differs": 1},
    ),
    (
        "not TP53: MUT",
        {"not": LEAF},
        "patients",
        {"n_true": 1, "n_false": 1, "n_unknown": 6, "lift_differs": 1},
    ),
    (
        "KRAS: MUT",
        {"kind": "onco.genomic", "q": "KRAS: MUT"},
        "patients",
        {"n_true": 1, "n_false": 1, "n_unknown": 6, "lift_differs": 0},
    ),
    (
        "TP53: MUT",
        LEAF,
        "samples",
        {"n_true": 1, "n_false": 1, "n_unknown": 8, "lift_differs": 0},
    ),
    (
        "a metastasis",
        {
            "kind": "exists",
            "table": "samples",
            "where": [{"kind": "value", "column": "samples.sample_type", "values": ["Metastasis"]}],
        },
        "patients",
        {"n_true": 3, "n_false": 5, "n_unknown": 0, "lift_differs": 0},
    ),
    (
        "no metastasis",
        {
            "not": {
                "kind": "exists",
                "table": "samples",
                "where": [
                    {"kind": "value", "column": "samples.sample_type", "values": ["Metastasis"]}
                ],
            }
        },
        "patients",
        {"n_true": 5, "n_false": 3, "n_unknown": 0, "lift_differs": 0},
    ),
]
"""The demo study (``fixtures/onco/demo_study``): P01 holds S01 (IMPACT468, a TP53 row), P02 S02
(IMPACT341, a KRAS row) and S03 (no mutations panel), P03 to P07 one sample each with no
mutations panel, P08 S09 (an ``NA`` row of the matrix) and S10 (no row of it); the metastases are
S02, S07 and S10. ``TP53: MUT`` at the patients: P01 TRUE, P02 FALSE (S03 dropped by the lift),
the rest UNKNOWN(NOT_COVERED); P02 is UNKNOWN under ``strict``, so ``lift_differs`` is 1;
``KRAS: MUT``: P02 TRUE by S02 under either lift, P01 FALSE (S01's panel lists KRAS). The
clinical question is FALSE for the five patients with no metastasis (UNKNOWN before D457)."""


@pytest.mark.parametrize(
    ("name", "clause", "unit", "want"), GOLDEN, ids=[g[0] + " " + g[2] for g in GOLDEN]
)
def test_the_golden_counts_over_the_demo_release(
    world: Any, registry: PackRegistry, name: str, clause: Any, unit: str, want: dict[str, Any]
) -> None:
    world.publish("demo", _demo(world), registry, pack="onco")
    found = _counted(world, registry, "demo", clause, unit)
    assert {key: found[key] for key in want} == want, name
    reasons = found["unknown_by_reason"]
    if found["n_unknown"]:
        assert reasons["NOT_COVERED"] == found["n_unknown"], reasons
    codes = {caveat["code"] for caveat in found["caveats"]}
    assert ("LIFT_DIFFERS" in codes) == (want["lift_differs"] > 0), codes


def test_lift_differs_at_the_patients_under_k(world: Any, registry: PackRegistry) -> None:
    """``LIFT_DIFFERS`` on a patient result (§6.6): the oracle's study ``a`` (two samples of a
    patient on different panels, fillers) at *k* None and 2 to 5: the count is the evaluator's
    count of patients whose answer the strict expansion changes, or suppressed (``null``), and
    the caveat is raised either way (§8.4's count rules, the core's)."""
    p, o = predictor(), oracle()
    files = o.study_files(p.STUDIES["a"])
    manifest = world.publish("a", o.write(world, "a", files), registry, pack="onco").manifest
    release = world.store.load(manifest)
    genomic = importlib.import_module(MODULE)
    from aibi.core.engine.resolve import PackView
    from aibi.core.schema.document import PackLeaf

    (compiled,) = genomic.GenomicLeaf().compile(
        PackLeaf.model_validate(LEAF), PackView.of(release), "0.16.0"
    )
    assessed = compiled.model_dump(mode="json", by_alias=True, exclude_defaults=True)
    strict = dict(assessed, lift="strict")
    one = _answers(release, assessed, "patients", registry)
    other = _answers(release, strict, "patients", registry)
    differ = sum(
        one[q].split("+")[0].split("(")[0] != other[q].split("+")[0].split("(")[0] for q in one
    )
    assert differ > 0
    for k in (None, 2, 3, 4, 5):
        found = _counted(world, registry, "a", LEAF, "patients", k)
        assert found["lift_differs"] == (differ if k is None else None), (k, found["lift_differs"])
        codes = {caveat["code"] for caveat in found["caveats"]}
        assert "LIFT_DIFFERS" in codes, (k, codes)


def test_the_rule_is_per_table_not_per_sample(world: Any, registry: PackRegistry) -> None:
    """The lift is on each ``exists`` by itself (D457): in the oracle's study ``a``, ``TP53:
    MISSENSE; TP53: AMP`` is FALSE at patient Q9 while both of its samples are UNKNOWN(NOT_COVERED)
    for the whole leaf: S13 is assessed for mutations (FALSE) and not for copy number, S14 for
    copy number (FALSE) and not for mutations; each table's patient answer is FALSE, and the
    entries are joined by OR. cBioPortal calls a sample profiled for mutations alone profiled and
    unaltered for ``MUT AMP``; here it is UNKNOWN."""
    p, o = predictor(), oracle()
    study = p.STUDIES["a"]
    files = o.study_files(study)
    release = world.store.load(
        world.publish("a", o.write(world, "a", files), registry, pack="onco").manifest
    )
    (case,) = [c for c in p.cases(study) if c.q == "TP53: MISSENSE; TP53: AMP"]
    leaf = o.leaf(case)
    assert study.patients["Q9"] == ["S13", "S14"]
    patients = _answers(release, leaf, "patients", registry)
    samples = _answers(release, leaf, "samples", registry)
    assert patients["Q9"] == "FALSE"
    assert (samples["S13"], samples["S14"]) == ("U(NOT_COVERED)", "U(NOT_COVERED)")


# --- The samples are unchanged --------------------------------------------------------------------


def test_the_lift_changes_no_sample_and_every_patient_key(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With ``results_version`` held fixed, the leaf's expansion with and without its lift: at the
    samples the resolved clause (its canonical document, so its key) and every sample's answer are
    the same, on every answered case of the predictor on studies ``a``, ``b`` and ``c``; at the
    patients the resolved clauses differ (the lift is in the key of an intermediate question); and
    every ``exists`` and ``covered`` of the expansion (D458), each member of an ``any`` among them,
    is lifted."""
    from aibi.core.engine.resolve import PackView
    from aibi.core.engine.resolved import document
    from aibi.core.schema.document import PackLeaf

    genomic = importlib.import_module(MODULE)
    p, o = predictor(), oracle()
    lifted = genomic._exists
    lifted_covered = genomic._covered

    def unlifted(table: str, where: list[dict[str, JsonValue]]) -> dict[str, JsonValue]:
        found = dict(lifted(table, where))
        assert found.pop("lift") == "assessed"
        return found

    def unlifted_covered(table: str, column: str, gene: str) -> dict[str, JsonValue]:
        found = dict(lifted_covered(table, column, gene))
        assert found.pop("lift") == "assessed"
        return found

    checked = 0
    for name in ("a", "b", "c"):
        study = p.STUDIES[name]
        files = o.study_files(study)
        release = world.store.load(
            world.publish(name, o.write(world, name, files), registry, pack="onco").manifest
        )
        for case in p.cases(study):
            if p.refused(study, case) is not None:
                continue
            leaf = o.leaf(case)
            sample = _resolved(release, leaf, "samples", registry)
            patient = _resolved(release, leaf, "patients", registry)
            answers = _answers(release, leaf, "samples", registry)
            monkeypatch.setattr(genomic, "_exists", unlifted)
            monkeypatch.setattr(genomic, "_covered", unlifted_covered)
            try:
                bare_sample = _resolved(release, leaf, "samples", registry)
                bare_patient = _resolved(release, leaf, "patients", registry)
                bare_answers = _answers(release, leaf, "samples", registry)
            finally:
                monkeypatch.setattr(genomic, "_exists", lifted)
                monkeypatch.setattr(genomic, "_covered", lifted_covered)
            assert [document(c) for c in sample.clauses] == [
                document(c) for c in bare_sample.clauses
            ], (name, case.q)
            assert answers == bare_answers, (name, case.q)
            compiled = genomic.GenomicLeaf().compile(
                PackLeaf.model_validate(leaf), PackView.of(release), "0.17.0"
            )
            (written,) = [
                c.model_dump(mode="json", by_alias=True, exclude_defaults=True) for c in compiled
            ]
            for member in written.get("any", [written]):
                assert member["lift"] == "assessed", (name, case.q, member)
            assert [document(c) for c in patient.clauses] != [
                document(c) for c in bare_patient.clauses
            ], (name, case.q)
            checked += 1
    assert checked > 50


# --- A release without the coverage ---------------------------------------------------------------


def test_a_0_15_0_release_gains_the_coverage_at_a_re_import(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A release imported by pack 0.15.0 (no patient coverage: simulated by the importer's
    descriptors without it and its ``by``) answers TRUE or UNKNOWN at the patients; a re-import
    of the same bytes by 0.16.0 declares the coverage and FALSE appears; an operator's removal of
    the coverage is carried by a re-import (its tombstone holds the same inference), and the
    patients are TRUE or UNKNOWN again; the relationship stays throughout (D457, D239, D241)."""
    importer = importlib.import_module("aibi.packs.onco.importer")
    p, o = predictor(), oracle()
    files = o.study_files(p.STUDIES["a"])
    directory = o.write(world, "a", files)
    describe = importer.describe

    def before(*args: Any, **kwargs: Any) -> Any:
        found = describe(*args, **dict(kwargs, by="importer:onco@0.15.0"))
        found.descriptors[:] = [d for d in found.descriptors if d.id != COVERAGE]
        return found

    monkeypatch.setattr(importer, "describe", before)
    world.publish("a", directory, registry, pack="onco")
    monkeypatch.setattr(importer, "describe", describe)
    found = _latest(world, "a")
    assert RELATIONSHIP in found
    assert COVERAGE not in found

    def truths() -> set[str]:
        release = world.store.load(world.store.latest("a").manifest)
        found = _answers(release, LEAF, "patients", registry).values()
        return {"UNKNOWN" if a.startswith("U(") else a.split("+")[0] for a in found}

    assert truths() == {"TRUE", "UNKNOWN"}
    world.reimport("a", directory, registry, pack="onco")
    found = _latest(world, "a")
    assert {entry.by for entry in found[COVERAGE].curation.values()} == {BY}
    assert truths() == {"TRUE", "FALSE", "UNKNOWN"}
    world.curate("a", registry, {"op": "remove_descriptor", "descriptor": COVERAGE})
    assert COVERAGE not in _latest(world, "a")
    assert truths() == {"TRUE", "UNKNOWN"}
    patients = directory / "data_clinical_patient.txt"
    patients.write_bytes(patients.read_bytes().replace(b"\tF\n", b"\tM\n", 1))
    world.reimport("a", directory, registry, pack="onco")
    found = _latest(world, "a")
    assert RELATIONSHIP in found
    assert COVERAGE not in found
    assert truths() == {"TRUE", "UNKNOWN"}


def test_a_release_without_the_coverage_keeps_its_truth_values_and_loses_not_covered(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """On a release without the patient coverage (D457 iii): the lifted leaf's truth value at every
    patient equals the unlifted expansion's (0.15.0's); the reasons of a patient's UNKNOWN lose
    ``NOT_COVERED`` where one of its samples was assessed (pinned on the oracle's study ``a``);
    and under *k* ``LIFT_DIFFERS`` is raised, its count suppressed (at *k* None the count is 0 and
    the caveat absent)."""
    importer = importlib.import_module("aibi.packs.onco.importer")
    genomic = importlib.import_module(MODULE)
    p, o = predictor(), oracle()
    directory = o.write(world, "a", o.study_files(p.STUDIES["a"]))
    describe = importer.describe

    def before(*args: Any, **kwargs: Any) -> Any:
        found = describe(*args, **dict(kwargs, by="importer:onco@0.15.0"))
        found.descriptors[:] = [d for d in found.descriptors if d.id != COVERAGE]
        return found

    monkeypatch.setattr(importer, "describe", before)
    world.publish("a", directory, registry, pack="onco")
    monkeypatch.setattr(importer, "describe", describe)
    assert COVERAGE not in _latest(world, "a")
    release = world.store.load(world.store.latest("a").manifest)
    lifted = genomic._exists

    def unlifted(table: str, where: list[dict[str, JsonValue]]) -> dict[str, JsonValue]:
        found = dict(lifted(table, where))
        assert found.pop("lift") == "assessed"
        return found

    one = _answers(release, LEAF, "patients", registry)
    monkeypatch.setattr(genomic, "_exists", unlifted)
    try:
        other = _answers(release, LEAF, "patients", registry)
    finally:
        monkeypatch.setattr(genomic, "_exists", lifted)

    def truth(answer: str) -> str:
        return "UNKNOWN" if answer.startswith("U(") else answer.split("+")[0]

    assert {q: truth(a) for q, a in one.items()} == {q: truth(a) for q, a in other.items()}
    assert "FALSE" not in {truth(a) for a in one.values()}
    for q in ("Q5", "Q10"):
        assert one[q] == "U(NO_INFORMATION)", q
        assert other[q] == "U(NOT_COVERED,NO_INFORMATION)", q
    assert one["Q11"] == other["Q11"] == "U(NOT_COVERED,NO_INFORMATION)"
    found = _counted(world, registry, "a", LEAF, "patients")
    assert found["lift_differs"] == 0
    assert "LIFT_DIFFERS" not in {caveat["code"] for caveat in found["caveats"]}
    for k in (2, 5):
        found = _counted(world, registry, "a", LEAF, "patients", k)
        assert found["lift_differs"] is None, k
        assert "LIFT_DIFFERS" in {caveat["code"] for caveat in found["caveats"]}, k


def test_a_0_15_0_release_without_the_relationship_is_re_imported_without_the_coverage(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A 0.15.0 release whose relationship an operator removed, re-imported by 0.16.0: the
    relationship's removal stands and the coverage, which names it, is dropped with a
    ``reimported`` note; the release is published (D457 v)."""
    importer = importlib.import_module("aibi.packs.onco.importer")
    p, o = predictor(), oracle()
    directory = o.write(world, "a", o.study_files(p.STUDIES["a"]))
    describe = importer.describe

    def before(*args: Any, **kwargs: Any) -> Any:
        found = describe(*args, **dict(kwargs, by="importer:onco@0.15.0"))
        found.descriptors[:] = [d for d in found.descriptors if d.id != COVERAGE]
        return found

    monkeypatch.setattr(importer, "describe", before)
    world.publish("a", directory, registry, pack="onco")
    monkeypatch.setattr(importer, "describe", describe)
    world.curate("a", registry, {"op": "remove_descriptor", "descriptor": RELATIONSHIP})
    assert RELATIONSHIP not in _latest(world, "a")
    published = world.reimport("a", directory, registry, pack="onco")
    found = _descriptors(world, published.manifest)
    assert RELATIONSHIP not in found
    assert COVERAGE not in found
    said = [n.kind + " " + str(n.subject) for n in published.notes]
    assert f"reimported {COVERAGE}" in said, said


# --- Disclosure -----------------------------------------------------------------------------------


def test_the_memberships_at_the_patients_are_disclosed_as_without_the_coverage(
    world: Any, registry: PackRegistry
) -> None:
    """A ``parents: "all"`` coverage adds no gate check (``resolve.open_step`` and ``_restricted``
    read only a record filter): the step from the patients to the samples is open, the rows
    unbounded, the listing not closed, and the memberships of a sample column at the patients
    list the same categories, with the coverage and with it removed in a session (D383, D384)."""
    from aibi.core.engine import memberships
    from aibi.core.engine.graph import Step
    from aibi.core.engine.resolve import ViewVariable, open_path, resolve
    from aibi.core.schema.analyses import Variable
    from aibi.core.schema.loading import load_document

    world.publish("demo", _demo(world), registry, pack="onco")

    def disclosed() -> tuple[Any, ...]:
        release = world.store.load(world.store.latest("demo").manifest)
        opened = open_path(release, (Step(RELATIONSHIP, "down"),))
        written = {"aibi": "1", "dataset": "d", "unit": "patients", "cohorts": {"c": {"all": []}}}
        loaded = load_document(json.dumps(written))
        assert loaded.document is not None
        asked = {"column": "samples.sample_type", "each": "category"}
        given = [
            ViewVariable(
                "0/0", "d", ("views", 0, "params", "columns", 0), Variable.model_validate(asked)
            )
        ]
        resolution = resolve(
            loaded.document, {"d": release}, loaded.positions, registry=registry, variables=given
        )
        assert resolution.refusals == []
        variable = resolution.variables["0/0"]
        return (
            opened,
            memberships.bounded_rows(variable),
            memberships.closed_listing(variable),
            memberships.fixed(variable),
            memberships.template(variable).allowed,
        )

    assert COVERAGE in _latest(world, "demo")
    with_coverage = disclosed()
    world.curate("demo", registry, {"op": "remove_descriptor", "descriptor": COVERAGE})
    assert COVERAGE not in _latest(world, "demo")
    assert disclosed() == with_coverage
    assert with_coverage[:3] == (True, False, False)


# --- The summary ----------------------------------------------------------------------------------


def test_the_summary_states_the_patients_conditionally(onco: ModuleType) -> None:
    """The patients' sentence (the summary's last but one, the profiled terms' after it, D458):
    TRUE if a sample is; FALSE only where the release declares the
    patient coverage; TRUE or UNKNOWN only on a release without it (D457 iv)."""
    genomic = importlib.import_module(MODULE)
    sentence = genomic.SUMMARY[-2]
    assert sentence.startswith("At the patients")
    assert "where the release declares the patient coverage, FALSE" in sentence
    assert "each term is read by its table" in sentence
    assert "the terms are joined by OR" in sentence
    assert "on a release without that coverage it is TRUE or UNKNOWN only" in sentence
    assert "stays UNKNOWN" not in "".join(genomic.SUMMARY)
