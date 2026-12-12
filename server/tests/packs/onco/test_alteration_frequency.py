"""The altered-percentage comparison is ``compare.existence`` over ``onco.genomic`` predicates
(SPEC D459, M4.4-a): ``onco.alteration_frequency`` is retired, a reserved identifier.

The module holds one **table of formulas** (``FORMS``), one per form of the comparison, each a
function of a unit's answers to the alteration leaf and to the profiled leaf. The answers are the
independent predictor's (``genomic_predictor.py``, unchanged), opened where a patient has no
sample, which the predictor does not model: the release then declares no patient coverage
(D457), and ``opened_alteration`` and ``opened_profiled`` state the engine's rule there. A
form's counts at a cohort (``cell``) give its numerator, denominator and excluded map; what a
view shows under *k* (``shown``, ``gated_shown``) applies D297 to the cohort's population and
D320 or D424 to the predicate's split, through the core's ``suppression.suppressed``, which the
core's own brute force holds. D459's sentences are this table's (``FORMS``, ``CLAIMS``,
``rules``): ``test_d459_states_the_table`` reads each from D459, its figures computed here.

In the default run, on this module's study ``w`` (flag true, copy-number and structural variant
files, patients whose samples are on different panels for both data types, TRUEs outside a
sample's panel, ``NO_INFORMATION`` rows, ``-1.5`` cells asserted before ``HOMDEL`` is read;
45 samples and 30 patients, every count of the four forms of the named genes, TP53, EML4, KRAS
and the copy-number genes, 0 or at least 5: the ``BRAF`` filler rows are not named) and its
variant ``v`` (five patients with no sample):

- the four forms against the engine, through ``run_analysis``, at *k* None (``lift_differs``
  held to the reference evaluator: the predictor computes only the ``assessed`` answer) and, on
  ``w``, at every *k* from 2 to 5, with counters per form, unit and *k* (a numerator, a
  denominator, a non-zero excluded map where one is reachable, a withheld view);
- the boundary cohorts (1, 3 and 4 units, *k* − 1 and *k*), the complement cells (*k* − 1 and
  *k* units outside the cohort), pinned by value as well as by the table, and sub-cohorts that
  D320's split rule and the map rule decide (*k* − 1 units of one answer beside many others),
  counted per form, unit and *k*;
- every claim D459 makes, an asserted property of the table over every study, unit and entry
  (the gene sets' over the gene sets), with a witness where it names one, and each claim broken
  by at least one named mutant of the table (``MUTANTS``), each rule of the withholding by
  turning it off; the refusals; the limits; the gate of a view of several predicates and the BH
  family per view; the withheld site table's unit counts; the worked document, read from D459 and
  run; D459's text and the M4.5 exit's; that no pack takes the retired name.

``genomic/test_alteration_frequency_oracle.py`` (CI's ``genomic`` job) holds the table on every
entry of the predictor's ``b``, ``f``, ``i``, ``m``, ``n`` and of ``w`` and ``v`` at *k* None,
with the crossing's counts by both of D449's SQL paths, each asserted taken.
"""

import functools
import importlib.util
import json
import re
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from aibi.core.schema.pack_api import PackRegistry

pytestmark = pytest.mark.usefixtures("leaf_state_guard")
"""D438's state guards around every test that calls the leaf (``conftest.leaf_state_guard``)."""

HERE = Path(__file__).resolve().parent
SPEC = Path(__file__).resolve().parents[4] / "SPEC.md"
NO_INFO = "NO_INFORMATION"
NOT_COVERED = "NOT_COVERED"
UNITS = ("samples", "patients")
KEY = {"samples": "samples.sample_id", "patients": "patients.patient_id"}
KS = (2, 3, 4, 5)


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def predictor() -> ModuleType:
    return _load("genomic_predictor_frequency", HERE / "genomic_predictor.py")


@functools.cache
def oracle() -> ModuleType:
    return _load("genomic_oracle_frequency", HERE / "genomic" / "test_genomic_oracle.py")


# --- The studies ----------------------------------------------------------------------------------

BOTH_P1 = ("P1", "P1")
BOTH_P2 = ("P2", "P2")
ALTERED = ("TP53", "Missense_Mutation", "Somatic")
UNREAD = ("TP53", "Missense_Mutation", "Unknown")
FUSED = ("EML4", "ALK", "SOMATIC")
OUTSIDE = ("EML4", "BRAF", "SOMATIC")
NULL_SITE = ("", "KRAS", "SOMATIC")
Sample = tuple[tuple[str, str], tuple[Any, ...], tuple[Any, ...], tuple[str, str]]
GROUPS: dict[str, tuple[Sample, ...]] = {
    "A": ((BOTH_P1, (ALTERED,), (FUSED,), ("2", "-2")),),
    "B": ((BOTH_P1, (), (), ("0", "0")), (BOTH_P2, (ALTERED,), (OUTSIDE,), ("2", "-1.5"))),
    "C": ((BOTH_P1, (), (), ("NA", "2")), (BOTH_P2, (UNREAD,), (NULL_SITE,), ("NA", "NA"))),
    "D": ((BOTH_P1, (UNREAD,), (NULL_SITE,), ("-2", "NA")),),
    "E": ((BOTH_P2, (), (), ("-1.5", "1")),),
    "F": ((BOTH_P1, (), (), ("-1", "-1")), (BOTH_P2, (), (), ("1", "2"))),
}
"""Study ``w``'s six kinds of patient, five of each: each sample's (mutations, structural
variants) matrix cells, MAF rows, SV events and (ERBB2, CDKN2A) copy-number cells. TP53, EML4,
ERBB2 and CDKN2A are on ``P1`` alone, KRAS and ALK on both panels. ``A``: altered on the panel.
``B``: a profiled sample and an unprofiled sibling that holds a TRUE outside its panel, for both
data types. ``C``: a profiled sample and an unprofiled sibling with a ``NO_INFORMATION`` row and
event. ``D``: a ``NO_INFORMATION`` row and event on the panel. ``E``: never profiled. ``F``: wild
type on the panel, beside an unprofiled sibling with nothing."""
SAMPLE_LESS = 5


def w_study() -> Any:
    """Study ``w`` (``GROUPS``): 45 samples, 30 patients, both flags true."""
    p = predictor()
    patients: dict[str, list[str]] = {}
    rows: dict[str, list[Any]] = {}
    events: dict[str, list[Any]] = {}
    matrix: dict[str, tuple[str, str]] = {}
    cna: dict[str, dict[str, str]] = {"ERBB2": {}, "CDKN2A": {}}
    for group, samples in GROUPS.items():
        for n in range(1, 6):
            patient = f"{group}{n}"
            patients[patient] = []
            for index, (cells, maf, sv, calls) in enumerate(samples):
                sample = f"{patient}{'ab'[index]}"
                patients[patient].append(sample)
                rows[sample] = list(maf)
                events[sample] = list(sv)
                matrix[sample] = cells
                cna["ERBB2"][sample], cna["CDKN2A"][sample] = calls
    return p.Study("w", rows, patients, p.DEFINITIONS, matrix, True, fillers=20, cna=cna, sv=events)


def v_study() -> Any:
    """``w`` with five patients that have no sample (``v``): the release declares no patient
    coverage (D457)."""
    w = w_study()
    extra: dict[str, list[str]] = {f"N{n}": [] for n in range(1, SAMPLE_LESS + 1)}
    return replace(w, name="v", patients={**w.patients, **extra})


@functools.cache
def studies() -> dict[str, Any]:
    """Every study the table is held on, by name; ``w`` and ``v`` as they are once ``ASSERT``
    asserts their copy-number value map."""
    p = predictor()
    found = {name: p.STUDIES[name] for name in ("b", "f", "i", "m", "n")}
    found["w"] = replace(w_study(), asserted=True)
    found["v"] = replace(v_study(), asserted=True)
    return found


# --- The table of formulas ------------------------------------------------------------------------


def _not(value: Any) -> Any:
    p = predictor()
    if value.t == p.T:
        return p.of(p.F)
    if value.t == p.F:
        return p.of(p.T)
    return p.of(p.U, value.r)


def opened_alteration(value: Any) -> Any:
    """An alteration leaf at a patient of a release with no patient coverage (D457): a TRUE stays
    TRUE, any other answer is UNKNOWN with ``NO_INFORMATION`` added to its reasons."""
    p = predictor()
    return value if value.t == p.T else p.of(p.U, value.r | {NO_INFO})


def opened_profiled(value: Any) -> Any:
    """A profiled leaf at a patient of a release with no patient coverage (D458): every answer is
    UNKNOWN with ``NO_INFORMATION`` added (a patient with no sample keeps its ``NOT_COVERED``)."""
    p = predictor()
    return p.of(p.U, value.r | {NO_INFO})


@dataclass(frozen=True)
class Form:
    """One form of the comparison: its predicate's answer from a unit's alteration and profiled
    answers, whether it reads a profiled term, whether its cohort is restricted to the profiled
    units, and D459's sentence."""

    number: int
    name: str
    profiled: bool
    restricted: bool
    answer: Callable[[Any, Any], Any]
    sentence: str

    def predicate(self, alteration: Any, profiled: Any) -> Any:
        """The view's predicate, from the two leaves."""
        if self.number == 1:
            return alteration
        if self.number == 2:
            return profiled
        if self.number == 3:
            return {"all": [profiled, {"not": alteration}]}
        return {"not": alteration}


FORMS = (
    Form(
        1,
        "altered",
        False,
        False,
        lambda a, _q: a,
        "**Form 1, altered** (`TP53: MUT`; a copy-number or `FUSION` leaf alike): the numerator "
        "is the units for which the leaf is TRUE and the denominator those for which it is known, "
        "so a `NO_INFORMATION` unit is excluded as an unprofiled one is (`NOT_COVERED`), not "
        "cBioPortal's profiled set",
    ),
    Form(
        2,
        "profiled",
        True,
        False,
        lambda _a, q: q,
        "**Form 2, profiled** (`TP53: MUT_PROFILED`, `EML4: SV_PROFILED`): the units profiled "
        "for the gene over the whole cohort",
    ),
    Form(
        3,
        "wild type",
        True,
        False,
        lambda a, q: predictor().conj(q, _not(a)),
        '**Form 3, wild type** (`{"all": [<TP53: MUT_PROFILED>, {"not": <TP53: MUT>}]}`, '
        "and `SV_PROFILED` with `FUSION` alike): FALSE for an unprofiled unit, so its "
        "denominator is the cohort's units less those for which it is UNKNOWN",
    ),
    Form(
        4,
        "wild type among profiled",
        True,
        True,
        lambda a, _q: _not(a),
        "**Form 4, wild type among profiled**: the cohort restricted to the profiled units, "
        '`{"all": [<cohort>, <TP53: MUT_PROFILED>]}`, with the predicate `{"not": <TP53: '
        "MUT>}`",
    ),
)
"""D459's four forms, each sentence D459's (``test_d459_states_the_table``)."""
WITHHOLDING = (
    "**Withholding**, every form alike: a view of one predicate at one cohort applies D297 to the "
    "cohort's population over the unit table (its units, `n_true`, are withheld where they or "
    "the units outside the cohort are from 1 to *k* − 1, and with them every count of the view) "
    "and D320 to the predicate's split of the cohort's units (TRUE, FALSE and UNKNOWN; a cohort "
    "of fewer than `max(k, 4)` units, `TINY`, shows none), and the map of reasons is withheld "
    "where a reason's count is from 1 to *k* − 1 or where the UNKNOWN units are; "
    "form 4's units outside the cohort are "
    "the unprofiled ones and those outside the base cohort, so a restricted cohort is withheld "
    "where they are from 1 to *k* − 1 though the base cohort is shown; a view of several "
    "predicates or cohorts is gated (D424): shown whole where no pass hides anything of it, else "
    "withheld whole, its maps of reasons never shown under *k*"
)


@dataclass(frozen=True)
class Entry:
    """A view's terms: the alteration leaf's ``q``, and the profiled leaf's where one is read."""

    alteration_q: str
    profiled_q: str | None


def _genes(study: Any) -> list[str]:
    found: set[str] = set()
    for genes in (study.definitions or {}).values():
        found |= set(genes)
    for found_rows in study.rows.values():
        found |= {gene for gene, _, _ in found_rows}
    for found_events in (study.sv or {}).values():
        for first, second, _ in found_events:
            found |= {first, second} - {""}
    return sorted(found)


def entries(study: Any) -> list[Entry]:
    """Every gene's entries the study answers (the predictor's refusals left out): the mutation
    and structural variant terms, each with its profiled term where that is answered, and on
    ``w`` and ``v`` the copy-number terms and a leaf over two tables."""
    p = predictor()
    found: list[Entry] = []
    for gene in _genes(study):
        for alteration, profiled in (("MUT", "MUT_PROFILED"), ("FUSION", "SV_PROFILED")):
            if p.refused(study, p.case(f"{gene}: {alteration}")) is not None:
                continue
            answered = p.refused(study, p.case(f"{gene}: {profiled}")) is None
            found.append(
                Entry(f"{gene}: {alteration}", f"{gene}: {profiled}" if answered else None)
            )
    if study.name in ("w", "v"):
        for gene in ("ERBB2", "CDKN2A"):
            for term in ("AMP", "HOMDEL", "MUT AMP"):
                found.append(Entry(f"{gene}: {term}", None))
    return found


GENE_SETS = (
    Entry("TP53: MUT; EGFR: MUT", "TP53: MUT_PROFILED; EGFR: MUT_PROFILED"),
    Entry("TP53: MUT; TERT: MUT", "TP53: MUT_PROFILED; TERT: MUT_PROFILED"),
    Entry("EML4: FUSION; ALK: FUSION", "EML4: SV_PROFILED; ALK: SV_PROFILED"),
)
"""The gene sets the table is held on, in ``w`` alone: TP53 and EGFR are on complementary panels
there, and EGFR holds no row; TP53 and TERT share ``P1``, so the units on ``P2`` are profiled for
neither; ``EML4: FUSION; ALK: FUSION`` is a set of the structural variant data type, EML4 on ``P1``
alone and ALK on both."""


def sample_less(study: Any) -> bool:
    return any(not found for found in study.patients.values())


def ids_of(study: Any, unit: str) -> list[str]:
    return list(study.samples) if unit == "samples" else list(study.patients)


def answers(study: Any, entry: Entry, unit: str) -> dict[str, tuple[Any, Any]]:
    """Each unit's (alteration, profiled) answers: the predictor's, opened where the release
    declares no patient coverage (``opened_alteration``, ``opened_profiled``)."""
    p = predictor()
    alteration = p.case(entry.alteration_q)
    profiled = None if entry.profiled_q is None else p.case(entry.profiled_q)
    opened = unit == "patients" and sample_less(study)
    found: dict[str, tuple[Any, Any]] = {}
    for uid in ids_of(study, unit):
        a = p.answer(study, alteration, unit, uid)
        q = None if profiled is None else p.answer(study, profiled, unit, uid)
        if opened:
            a = opened_alteration(a)
            q = None if q is None else opened_profiled(q)
        found[uid] = (a, q)
    return found


@dataclass(frozen=True)
class Cell:
    """A form's counts at one cohort: the cohort's population over the unit table (TRUE, FALSE,
    UNKNOWN), its predicate's split of the cohort's units, and the UNKNOWN ones by reason."""

    population: tuple[int, int, int]
    split: tuple[int, int, int]
    reasons: Mapping[str, int]

    @property
    def figure(self) -> str:
        return f"{self.split[0]}/{self.split[0] + self.split[1]}"


def cell(form: Form, given: Mapping[str, tuple[Any, Any]], cohort: Sequence[str]) -> Cell:
    """The table's counts for ``form`` at ``cohort``, a set of the unit table's ids."""
    p = predictor()
    chosen = set(cohort)
    population = Counter[str]()
    split = Counter[str]()
    reasons = Counter[str]()
    for uid, (a, q) in given.items():
        member = p.of(p.T if uid in chosen else p.F)
        if form.restricted:
            member = p.conj(member, q)
        population[member.t] += 1
        if member.t != p.T:
            continue
        value = form.answer(a, q)
        split[value.t] += 1
        if value.t == p.U:
            reasons.update(value.r)
    return Cell(
        (population[p.T], population[p.F], population[p.U]),
        (split[p.T], split[p.F], split[p.U]),
        dict(reasons),
    )


RULES_OF_WITHHOLDING = ("population", "split", "map")
"""``WITHHOLDING``'s three rules, each of which ``shown`` can leave off (``test_each_rule``)."""


def shown(found: Cell, k: int | None, off: str | None = None) -> dict[str, Any]:
    """What a view of one predicate at one position shows of ``found`` under ``k``
    (``WITHHOLDING``): nothing where D297 withholds the cohort's units (``population``), the
    numerator with the split's TRUE units and the denominator with its UNKNOWN units (``split``,
    D320), the map with them and where no reason's count is from 1 to *k* − 1 (``map``); ``off``
    leaves one of these rules off, a mutant of the table."""
    from aibi.core.engine.suppression import suppressed

    t, f, u = found.split
    whole = {"n": t, "d": t + f, "ex": dict(found.reasons)}
    if k is None:
        return whole
    if off != "population" and "n_true" in suppressed(*found.population, k):
        return {"n": None, "d": None, "ex": None}
    hidden = frozenset() if off == "split" else suppressed(t, f, u, k)
    small = off != "map" and any(1 <= count <= k - 1 for count in found.reasons.values())
    return {
        "n": None if "n_true" in hidden else t,
        "d": None if "n_unknown" in hidden else t + f,
        "ex": None if "n_unknown" in hidden or small else whole["ex"],
    }


def decided_by(found: Cell, k: int) -> str | None:
    """The rule that withholds what a view shows of ``found`` under ``k``, the first that does:
    D297's pass over the cohort's units, D320's over the predicate's split, or the map's own."""
    from aibi.core.engine.suppression import suppressed

    if "n_true" in suppressed(*found.population, k):
        return "population"
    seen = shown(found, k)
    if seen["n"] is None or seen["d"] is None:
        return "split"
    return "map" if seen["ex"] is None else None


def gated_shown(found: Sequence[Cell], k: int | None) -> list[dict[str, Any]]:
    """What a view of several predicates at one cohort shows (D424): every count where no pass
    hides anything of the scope, else nothing; a map only of zero UNKNOWN units."""
    from aibi.core.engine.suppression import suppressed

    whole = [{"n": c.split[0], "d": c.split[0] + c.split[1], "ex": dict(c.reasons)} for c in found]
    if k is None:
        return whole
    open_ = "n_true" not in suppressed(*found[0].population, k) and not any(
        suppressed(*c.split, k) for c in found
    )
    if not open_:
        return [{"n": None, "d": None, "ex": None} for _ in found]
    return [{**w, "ex": {} if c.split[2] == 0 else None} for w, c in zip(whole, found, strict=True)]


# --- The claims -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Case:
    """One study, unit and entry of the domain, with each unit's answers and each form's cell
    over the whole unit table."""

    study: Any
    unit: str
    entry: Entry
    given: Mapping[str, tuple[Any, Any]]
    cells: Mapping[int, Cell]

    @property
    def covered(self) -> bool:
        """Whether the release declares the patient coverage the unit reads."""
        return self.unit == "samples" or not sample_less(self.study)

    @property
    def gene_set(self) -> bool:
        """Whether the entry is a ``;`` gene set (``GENE_SETS``), which the other claims, of one
        gene's leaves, are not held on."""
        return ";" in self.entry.alteration_q


def domain() -> Iterator[Case]:
    for study in studies().values():
        for unit in UNITS:
            for entry in [*entries(study), *(GENE_SETS if study.name == "w" else ())]:
                given = answers(study, entry, unit)
                cells = {
                    form.number: cell(form, given, list(given))
                    for form in FORMS
                    if entry.profiled_q is not None or not form.profiled
                }
                yield Case(study, unit, entry, given, cells)


def _sample_answers(case: Case, uid: str) -> list[Any]:
    """The answers of a unit's samples to the alteration leaf (a sample, its own)."""
    p = predictor()
    found = p.case(case.entry.alteration_q)
    samples = [uid] if case.unit == "samples" else case.study.patients[uid]
    return [p.answer(case.study, found, "samples", s) for s in samples]


def _off_panel(case: Case, sample: str) -> bool:
    """Whether a sample is not profiled for the entry's gene in its data type."""
    p = predictor()
    if case.entry.profiled_q is None:
        return False
    return p.answer(case.study, p.case(case.entry.profiled_q), "samples", sample).t == p.F


def _two_tables(case: Case) -> list[Any]:
    """Each member's answer at each sample, for a leaf over two tables."""
    p = predictor()
    found = p.case(case.entry.alteration_q)
    members = p.members(found.entries)
    if len(members) < 2 or case.unit != "samples":
        return []
    regime = p.regime(case.study, found)
    return [
        [p.member_sample(case.study, member, s, regime) for member in members]
        for s in case.study.samples
    ]


@dataclass(frozen=True)
class Claim:
    """A claim D459 makes of the table: its sentence, the property every case holds, and the
    witness some case must hold (``None``: no witness is named)."""

    sentence: str
    holds: Callable[[Case], bool]
    witness: Callable[[Case], bool] | None
    gene_set: bool = False

    def cases(self, found: Sequence[Case]) -> list[Case]:
        """The cases the claim is held on: the gene sets', or the other entries'."""
        return [case for case in found if case.gene_set == self.gene_set]


def _true_outside(case: Case) -> bool:
    p = predictor()
    return case.unit == "samples" and any(
        a.t == p.T and _off_panel(case, uid) for uid, (a, _q) in case.given.items()
    )


def _counts_in_both(case: Case) -> bool:
    p = predictor()
    one = case.cells[1]
    trues = sum(a.t == p.T for a, _q in case.given.values())
    known = sum(a.t != p.U for a, _q in case.given.values())
    return one.split[0] == trues and one.split[0] + one.split[1] == known


def _one_table_only(case: Case) -> bool:
    p = predictor()
    return any(
        any(m.t == p.F for m in found) and any(m.t == p.U for m in found)
        for found in _two_tables(case)
    )


def _dropped_for_one(case: Case) -> bool:
    """A sample UNKNOWN for a leaf over two tables where no member is TRUE is UNKNOWN as a whole,
    and form 1's cell over it counts it in neither numerator nor denominator."""
    p = predictor()
    for uid, found in zip(case.study.samples, _two_tables(case), strict=False):
        one_table_only = any(m.t == p.U for m in found) and not any(m.t == p.T for m in found)
        if one_table_only and (
            p.disj(*found).t == p.F or cell(FORMS[0], case.given, [uid]).split[:2] != (0, 0)
        ):
            return False
    return True


def _two_valued(case: Case) -> bool:
    if 2 not in case.cells or not case.covered:
        return True
    two = case.cells[2]
    return two.split[2] == 0 and two.split[0] + two.split[1] == len(case.given)


def _unprofiled_false(case: Case) -> bool:
    """Form 3's cell over the units not profiled for the gene holds only FALSE ones."""
    p = predictor()
    if 3 not in case.cells or not case.covered:
        return True
    unprofiled = [uid for uid, (_a, q) in case.given.items() if q.t == p.F]
    return cell(FORMS[2], case.given, unprofiled).split == (0, len(unprofiled), 0)


def _wild_reasons(case: Case) -> bool:
    if 3 not in case.cells or not case.covered:
        return True
    allowed = {NO_INFO} if case.unit == "samples" else {NO_INFO, NOT_COVERED}
    return set(case.cells[3].reasons) <= allowed and set(case.cells[4].reasons) <= allowed


def _wild_not_covered(case: Case) -> bool:
    return (
        3 in case.cells
        and case.unit == "patients"
        and case.covered
        and (NOT_COVERED in case.cells[3].reasons and NOT_COVERED in case.cells[4].reasons)
    )


def _no_sum(case: Case) -> bool:
    """Where forms 1 and 3 have a known unit each, the cells sum to one only where form 3 has no
    TRUE unit or every unit not profiled for the gene holds a TRUE (form 3's denominator is
    form 1's plus each such unit that holds no TRUE: an unprofiled unit is FALSE there)."""
    p = predictor()
    if 3 not in case.cells or not case.covered:
        return True
    (t1, f1, _u1), (t3, f3, _u3) = case.cells[1].split, case.cells[3].split
    if 0 in (t1 + f1, t3 + f3):
        return True
    sums = t1 * (t3 + f3) + t3 * (t1 + f1) == (t1 + f1) * (t3 + f3)
    bare = any(q.t == p.F and a.t != p.T for a, q in case.given.values())
    return not sums or t3 == 0 or not bare


def _differ(case: Case) -> bool:
    """Witness: forms 1 and 3 do not sum to one."""
    if 3 not in case.cells or not case.covered:
        return False
    (t1, f1, _u1), (t3, f3, _u3) = case.cells[1].split, case.cells[3].split
    if 0 in (t1 + f1, t3 + f3):
        return False
    return t1 * (t3 + f3) + t3 * (t1 + f1) != (t1 + f1) * (t3 + f3)


def _restricted_drops(case: Case) -> bool:
    """At the samples form 4's cohort holds the units profiled for the gene and none of those
    with a TRUE outside the sample's panel."""
    p = predictor()
    if 4 not in case.cells or case.unit != "samples":
        return True
    profiled = sum(q.t == p.T for _a, q in case.given.values())
    outside = [uid for uid, (a, _q) in case.given.items() if a.t == p.T and _off_panel(case, uid)]
    return (
        case.cells[4].population[0] == profiled
        and cell(FORMS[3], case.given, outside).population[0] == 0
    )


def _sibling_only(case: Case) -> list[str]:
    """The patients with a profiled sample whose every TRUE is on an unprofiled sibling."""
    p = predictor()
    found: list[str] = []
    for uid, samples in case.study.patients.items():
        trues = [s for s, v in zip(samples, _sample_answers(case, uid), strict=True) if v.t == p.T]
        if (
            any(not _off_panel(case, s) for s in samples)
            and trues
            and all(_off_panel(case, s) for s in trues)
        ):
            found.append(uid)
    return found


def _sibling_counted(case: Case) -> bool:
    """Each patient with a profiled sample whose only TRUE is on an unprofiled sibling has the
    TRUE answer to the alteration leaf and the profiled leaf, and form 4's cell over it is one
    patient in the cohort counted FALSE."""
    p = predictor()
    if 4 not in case.cells or case.unit != "patients" or not case.covered:
        return True
    for uid in _sibling_only(case):
        a, q = case.given[uid]
        one = cell(FORMS[3], case.given, [uid])
        if (a.t, q.t) != (p.T, p.T) or one.population[0] != 1 or one.split != (0, 1, 0):
            return False
    return True


def _sibling_kept(case: Case) -> bool:
    """Witness: a patient of the restricted cohort counted altered by a TRUE outside its sample's
    panel alone, a sibling profiled."""
    return (
        case.unit == "patients" and case.covered and 4 in case.cells and bool(_sibling_only(case))
    )


def _opened(case: Case) -> bool:
    """Without the patient coverage: the altered form's FALSE answers are UNKNOWN, the profiled
    form is UNKNOWN for every patient, the wild-type forms have no TRUE."""
    p = predictor()
    if case.covered:
        return True
    if any(a.t == p.F for a, _q in case.given.values()):
        return False
    if 2 not in case.cells:
        return True
    two, three, four = case.cells[2], case.cells[3], case.cells[4]
    return two.split[2] == len(case.given) and three.split[0] == 0 and four.population[0] == 0


def _opened_witness(case: Case) -> bool:
    p = predictor()
    return (
        not case.covered
        and 2 in case.cells
        and case.cells[1].split[0] > 0
        and any(a.t == p.U and NO_INFO in a.r for a, _q in case.given.values())
    )


def _alone(case: Case) -> tuple[list[str], list[str]]:
    """A gene set's units profiled for one of its genes alone, and those among them for which a
    gene of the set is TRUE: its profiled gene, or the other's outside the unit's panel (a TRUE
    outside the panel counts). Each gene's alteration and profiled terms are the entry's own
    ``;`` parts, so the set may be of either data type."""
    p = predictor()
    assert case.entry.profiled_q is not None
    parts = [
        (p.case(alteration.strip()), p.case(profiled.strip()))
        for alteration, profiled in zip(
            case.entry.alteration_q.split(";"), case.entry.profiled_q.split(";"), strict=True
        )
    ]
    alone: list[str] = []
    altered: list[str] = []
    for uid in case.given:
        on = [
            wanted for _f, wanted in parts if p.answer(case.study, wanted, case.unit, uid).t == p.T
        ]
        if len(on) == 1:
            alone.append(uid)
            if any(p.answer(case.study, found, case.unit, uid).t == p.T for found, _w in parts):
                altered.append(uid)
    return alone, altered


def _gene_set_formula(case: Case) -> bool:
    """A unit profiled for one gene of a set alone is in form 4's cohort, FALSE where a gene of
    the set is altered for it and else UNKNOWN with ``NOT_COVERED`` (the cell over such units:
    none TRUE, the altered ones FALSE, the rest UNKNOWN, each with ``NOT_COVERED``), and form 4's
    cohort is the units profiled for any gene."""
    p = predictor()
    if 4 not in case.cells or not case.covered:
        return True
    alone, altered = _alone(case)
    one = cell(FORMS[3], case.given, alone)
    wild = len(alone) - len(altered)
    anywhere = sum(q.t == p.T for _a, q in case.given.values())
    return (
        one.population[0] == len(alone)
        and one.split == (0, len(altered), wild)
        and one.reasons.get(NOT_COVERED, 0) == wild
        and case.cells[4].population[0] == anywhere
    )


def _gene_set_witness(case: Case) -> bool:
    """Witness: units profiled for one gene alone, some altered and some wild type."""
    alone, altered = _alone(case)
    return case.covered and 0 < len(altered) < len(alone)


CLAIMS = (
    Claim(
        "a TRUE on a gene outside the sample's panel counts in form 1's numerator and denominator",
        _counts_in_both,
        _true_outside,
    ),
    Claim(
        "a leaf over two tables (`ERBB2: MUT AMP`) is UNKNOWN for a sample profiled for one of "
        "them only where it is not TRUE, so form 1 drops it (D457)",
        _dropped_for_one,
        _one_table_only,
    ),
    Claim(
        "form 2 is two-valued wherever the patient coverage is declared: its denominator is the "
        "whole cohort and its excluded map all zeros",
        _two_valued,
        None,
    ),
    Claim(
        "form 3 is FALSE for a unit not profiled for the gene",
        _unprofiled_false,
        None,
    ),
    Claim(
        "the UNKNOWN units of forms 3 and 4 carry `NO_INFORMATION` alone at the samples, and also "
        "`NOT_COVERED` at the patients, from an unprofiled sibling with a `NO_INFORMATION` row",
        _wild_reasons,
        _wild_not_covered,
    ),
    Claim(
        "forms 1 and 3 do not sum to one: they do only where form 3 has no TRUE unit or every "
        "unit not profiled for the gene holds a TRUE",
        _no_sum,
        _differ,
    ),
    Claim(
        "at the samples form 4's cohort holds no TRUE outside the sample's panel",
        _restricted_drops,
        _true_outside,
    ),
    Claim(
        "at the patients a patient with a profiled sample is in form 4's cohort and counted "
        "altered (FALSE) where its only TRUE is on an unprofiled sibling",
        _sibling_counted,
        _sibling_kept,
    ),
    Claim(
        "where a patient has no sample the release declares no patient coverage (D457), and at "
        "the patients every form changes: an alteration leaf is TRUE or UNKNOWN, with "
        "`NO_INFORMATION` added to the reasons of every other answer, so form 1's denominator "
        "holds only its TRUE units; a profiled leaf is UNKNOWN for every patient (D458), so form "
        "2 has no unit known, form 3 none TRUE and form 4's cohort none",
        _opened,
        _opened_witness,
    ),
    Claim(
        "a unit profiled for one gene of the set alone is in form 4's cohort and is "
        "FALSE where a gene of the set is altered for it (its profiled gene, or the other's "
        "outside the unit's panel), else UNKNOWN with `NOT_COVERED` (and its own reasons), so "
        "form 4's denominator keeps the altered such units and drops the wild-type ones",
        _gene_set_formula,
        _gene_set_witness,
        gene_set=True,
    ),
)
"""D459's claims of the table, each an asserted property (``test_every_claim_holds``)."""


# --- The engine -----------------------------------------------------------------------------------


def leaf(q: str) -> dict[str, Any]:
    return {"kind": "onco.genomic", "q": q}


def cohort_of(name: str) -> dict[str, Any]:
    return {"kind": "cohort", "cohort": name}


def keyed(unit: str, ids: Sequence[str]) -> dict[str, Any]:
    return {"all": [{"kind": "value", "column": KEY[unit], "values": list(ids)}]}


def restricted(base: str, profiled_q: str) -> dict[str, Any]:
    return {"all": [cohort_of(base), leaf(profiled_q)]}


def view(cohorts: Sequence[str], predicates: Sequence[Any], **more: Any) -> dict[str, Any]:
    found: dict[str, Any] = {"analysis": "compare.existence", "cohorts": list(cohorts)}
    found["params"] = {"predicates": list(predicates)}
    return {**found, **more}


def form_view(form: Form, entry: Entry, position: str) -> dict[str, Any]:
    """``form``'s view of ``entry`` at the cohort ``position`` (form 4's: a restricted one)."""
    profiled = None if entry.profiled_q is None else leaf(entry.profiled_q)
    return view([position], [form.predicate(leaf(entry.alteration_q), profiled)])


class Engine:
    """``run_analysis`` through the real tools, one catalogue per *k*."""

    def __init__(self, world: Any, registry: PackRegistry) -> None:
        from aibi.core.engine.worker import Workers
        from aibi.core.schema.limits import QueryLimits

        self.world = world
        self.registry = registry
        self.workers = Workers(QueryLimits())
        self.runs = 0

    def raw(
        self,
        dataset: str,
        unit: str,
        cohorts: Mapping[str, Any],
        views: Sequence[Any],
        k: int | None,
    ) -> Any:
        from aibi.core.catalog.service import Catalog

        catalog = Catalog(self.world.store, workers=self.workers, floor=k, registry=self.registry)
        body = {"aibi": "1", "dataset": dataset, "unit": unit, "cohorts": dict(cohorts)}
        body["views"] = list(views)
        return self.document(catalog, body)

    def document(self, catalog: Any, body: Mapping[str, Any]) -> Any:
        from aibi.core.catalog.tools import BY_NAME, call

        self.runs += 1
        found = call(catalog, BY_NAME["run_analysis"], json.dumps({"document": body}).encode())
        if isinstance(found, list):
            return [r.model_dump(mode="json") for r in found]
        return found.model_dump(mode="json")

    def run(
        self,
        dataset: str,
        unit: str,
        cohorts: Mapping[str, Any],
        views: Sequence[Any],
        k: int | None,
    ) -> list[list[list[dict[str, Any]]]]:
        """Each view's positions' predicates: numerator, denominator, the excluded map's non-zero
        reasons (``None`` where withheld), ``lift_differs``."""
        return values(self.raw(dataset, unit, cohorts, views, k))

    def refusals(
        self, dataset: str, unit: str, cohorts: Mapping[str, Any], views: Sequence[Any]
    ) -> list[tuple[str, str | None]]:
        found = self.raw(dataset, unit, cohorts, views, None)
        assert isinstance(found, list), "answered where a refusal was expected"
        return [(r["code"], r.get("path")) for r in found]


def values(found: Any) -> list[list[list[dict[str, Any]]]]:
    """A ``run_analysis`` answer's predicates by view and position (``Engine.run``)."""
    assert not isinstance(found, list), found
    out: list[list[list[dict[str, Any]]]] = []
    for result in found["results"]:
        positions: list[list[dict[str, Any]]] = []
        for position in result["values"]["positions"]:
            row: list[dict[str, Any]] = []
            for predicate in position["predicates"]:
                proportion = predicate["proportion"]
                excluded = proportion["excluded"]
                row.append(
                    {
                        "n": proportion["numerator"],
                        "d": proportion["denominator"],
                        "ex": None
                        if excluded is None
                        else {r: c for r, c in excluded.items() if c},
                        "lift": predicate["lift_differs"],
                    }
                )
            positions.append(row)
        out.append(positions)
    return out


def bare(found: Mapping[str, Any]) -> dict[str, Any]:
    return {key: found[key] for key in ("n", "d", "ex")}


def publish(world: Any, registry: PackRegistry, study: Any) -> Any:
    """``study`` imported through the real pack, its copy-number value map asserted where the
    study says so (``ASSERT``); the release."""
    o = oracle()
    directory = o.write(world, study.name, o.study_files(study))
    world.publish(study.name, directory, registry, pack="onco")
    if study.asserted:
        world.curate(study.name, registry, o.ASSERT)
    latest = world.store.latest(study.name)
    assert latest is not None
    return world.store.load(latest.manifest)


def resolved(
    release: Any, unit: str, cohorts: Mapping[str, Any], registry: PackRegistry
) -> dict[str, Any]:
    """Cohorts resolved for the reference evaluator, by name, six to a document."""
    from aibi.core.engine.resolve import resolve
    from aibi.core.schema.loading import load_document

    found: dict[str, Any] = {}
    names = list(cohorts)
    for start in range(0, len(names), 6):
        part = {n: cohorts[n] for n in names[start : start + 6]}
        written = {"aibi": "1", "dataset": "d", "unit": unit, "cohorts": part}
        loaded = load_document(json.dumps(written))
        assert loaded.document is not None, loaded.refusals
        done = resolve(loaded.document, {"d": release}, loaded.positions, registry=registry)
        assert not done.refusals, done.refusals
        found.update(done.cohorts)
    return found


def lift_differs(position: Any, predicate: Any) -> int:
    """The evaluator's ``lift_differs`` of ``predicate`` at ``position``: the position's units
    whose answer the other lift rule changes (§6.6)."""
    from aibi.core.engine.evaluate import evaluate
    from aibi.core.engine.resolved import flipped

    members = evaluate(position).members
    answered = evaluate(predicate).values
    other = evaluate(replace(predicate, clauses=tuple(flipped(c) for c in predicate.clauses)))
    return sum(answered[row].value is not other.values[row].value for row in members)


# --- The forms on w and v -------------------------------------------------------------------------

NAMED = (
    Entry("TP53: MUT", "TP53: MUT_PROFILED"),
    Entry("EML4: FUSION", "EML4: SV_PROFILED"),
    Entry("KRAS: MUT", "KRAS: MUT_PROFILED"),
)
COPY_NUMBER = (
    Entry("ERBB2: AMP", None),
    Entry("CDKN2A: HOMDEL", None),
    Entry("ERBB2: MUT AMP", None),
)


@dataclass(frozen=True)
class Asked:
    """A view of a sweep document: the form, the entry, the base cohort's ids and its name, the
    position's cohort name."""

    form: Form
    entry: Entry
    base: tuple[str, ...]
    position: str


def subcohort(study: Any, form: Form, unit: str, k: int, kind: str) -> list[str] | None:
    """A cohort of ``study``'s unit table, TP53's ``form`` over it decided by the rule ``kind``
    (``decided_by``) at ``k``, or ``None`` where none is: ``split``, *k* − 1 units whose answer is
    TRUE with every unit whose answer is FALSE, so D320's pass withholds the numerator beside a
    population D297 leaves alone; ``map``, every unit but those whose answer carries one reason
    beyond *k* − 1 of them (and, to leave *k* units outside, some FALSE ones), so that the map of
    that reason withholds and the counts are shown. At the samples forms 3 and 4 have one reason
    alone, which is the UNKNOWN units' count: the map is never the rule that decides there."""
    p = predictor()
    given = answers(study, NAMED[0], unit)
    ids = list(given)
    answered = {}
    for uid, (a, q) in given.items():
        member = p.of(p.T)
        if form.restricted:
            member = p.conj(member, q)
        answered[uid] = (member.t == p.T, form.answer(a, q))
    inside = [uid for uid in ids if answered[uid][0]]
    true = [uid for uid in inside if answered[uid][1].t == p.T]
    false = [uid for uid in inside if answered[uid][1].t == p.F]
    if kind == "split":
        return true[: k - 1] + false
    for reason in cell(form, given, ids).reasons:
        carrying = [
            uid for uid in inside if answered[uid][1].t == p.U and reason in answered[uid][1].r
        ]
        drop = set(carrying[k - 1 :])
        spare = [uid for uid in false if uid not in drop]
        while 1 <= len(drop) < k and len(false) - len(drop & set(false)) > k and spare:
            drop.add(spare.pop())
        cohort = [uid for uid in ids if uid not in drop]
        if decided_by(cell(form, given, cohort), k) == "map":
            return cohort
    return None


def sweep(study: Any, unit: str, k: int | None) -> list[tuple[dict[str, Any], list[Asked]]]:
    """The documents of the sweep at ``k``: the four forms of TP53 and EML4 over the whole unit
    table; KRAS's forms 1 and 2 there and form 4 over it and over the base cohort less *k* − 1 and
    *k* units (every unit is profiled for KRAS, so these are form 4's complement cells); KRAS's
    form 3 and, at *k* None and 5, the copy-number forms; TP53's forms 1 to 3 over the base
    cohort less *k* − 1 units (withheld by D297 at every *k*); and, under *k*, TP53's forms 1, 3
    and 4 over the sub-cohorts that D320's split rule and the map rule decide (``subcohort``)."""
    ids = ids_of(study, unit)
    j = 1 if k is None else k - 1
    every = tuple(ids)
    less = tuple(ids[j:])
    less_k = tuple(ids[j + 1 :])
    docs: list[tuple[dict[str, Any], list[Asked]]] = []
    first: dict[str, Any] = {
        "x": keyed(unit, every),
        "r0": restricted("x", "TP53: MUT_PROFILED"),
        "r1": restricted("x", "EML4: SV_PROFILED"),
    }
    asked = [
        Asked(form, entry, every, f"r{index}" if form.restricted else "x")
        for index, entry in enumerate(NAMED[:2])
        for form in FORMS
    ]
    docs.append((first, asked))
    second: dict[str, Any] = {
        "x": keyed(unit, every),
        "rk": restricted("x", "KRAS: MUT_PROFILED"),
        "y": keyed(unit, less),
        "ry": restricted("y", "KRAS: MUT_PROFILED"),
        "z": keyed(unit, less_k),
        "rz": restricted("z", "KRAS: MUT_PROFILED"),
    }
    kras = NAMED[2]
    asked = [
        Asked(FORMS[0], kras, every, "x"),
        Asked(FORMS[1], kras, every, "x"),
        Asked(FORMS[3], kras, every, "rk"),
        Asked(FORMS[3], kras, less, "ry"),
        Asked(FORMS[3], kras, less_k, "rz"),
        *(Asked(FORMS[n], NAMED[0], less, "y") for n in range(3)),
    ]
    docs.append((second, asked))
    asked = [Asked(FORMS[2], kras, every, "x")]
    if k in (None, 5):
        asked += [Asked(FORMS[0], e, every, "x") for e in COPY_NUMBER]
    docs.append(({"x": keyed(unit, every)}, asked))
    if k is not None:
        cohorts: dict[str, Any] = {}
        asked = []
        for form in (FORMS[0], FORMS[2], FORMS[3]):
            for kind in ("split", "map"):
                found = subcohort(study, form, unit, k, kind)
                if found is None:
                    continue
                name = f"{kind}{form.number}"
                cohorts[name] = keyed(unit, found)
                if form.restricted:
                    cohorts[name] = {
                        "all": [*cohorts[name]["all"], leaf(NAMED[0].profiled_q or "")]
                    }
                asked.append(Asked(form, NAMED[0], tuple(found), name))
        docs.append((cohorts, asked))
    return docs


def _views(asked: Sequence[Asked]) -> list[dict[str, Any]]:
    return [form_view(a.form, a.entry, a.position) for a in asked]


def test_the_forms_on_w_and_v_are_the_table_s(world: Any, registry: PackRegistry) -> None:
    """The four forms of TP53, EML4 and KRAS and the copy-number forms on ``w`` and ``v`` at
    both units, at *k* None (``lift_differs`` the evaluator's) and on ``w`` at every *k* from 2
    to 5, equal to the table; counters per form, unit and *k*: a numerator, a denominator and a
    non-zero excluded map shown (form 2's is only zeros where the patient coverage is declared),
    and a withheld view; the complement cells at *k* − 1 (withheld) and *k* (shown); and per
    form 1, 3 and 4, unit and *k* a view that D320's split rule withholds beside a population
    D297 shows, and (form 1 at both units, forms 3 and 4 at the patients, where the map has two
    reasons) one whose map alone is withheld with its counts shown."""
    engine = Engine(world, registry)
    seen = Counter[tuple[str, ...]]()
    for name in ("w", "v"):
        study = studies()[name]
        release = publish(world, registry, study)
        for unit in UNITS:
            for k in (None, *KS) if name == "w" else (None,):
                for cohorts, asked in sweep(study, unit, k):
                    got = engine.run(name, unit, cohorts, _views(asked), k)
                    lifts: list[int | None] = [None] * len(asked)
                    if k is None:
                        predicates = {
                            f"p{i}": {"all": [v["params"]["predicates"][0]]}
                            for i, v in enumerate(_views(asked))
                        }
                        found = resolved(release, unit, {**cohorts, **predicates}, registry)
                        lifts = [
                            lift_differs(found[a.position], found[f"p{i}"])
                            for i, a in enumerate(asked)
                        ]
                    for i, a in enumerate(asked):
                        given = answers(study, a.entry, unit)
                        want = shown(cell(a.form, given, a.base), k)
                        where = (name, unit, k, a.form.name, a.entry, len(a.base))
                        assert bare(got[i][0][0]) == want, where
                        if k is None:
                            assert got[i][0][0]["lift"] == lifts[i], where
                            seen["lift>0", name] += bool(lifts[i])
                        else:
                            assert got[i][0][0]["lift"] is None, where
                        tag = (name, str(a.form.number), unit, str(k))
                        seen[(*tag, "n")] += want["n"] is not None
                        seen[(*tag, "d")] += want["d"] is not None
                        seen[(*tag, "ex")] += bool(want["ex"])
                        seen[(*tag, "withheld")] += want == {"n": None, "d": None, "ex": None}
                        if k is not None:
                            rule = decided_by(cell(a.form, given, a.base), k)
                            seen[(*tag, "decided", str(rule))] += 1
                        if a.form.restricted and a.entry == NAMED[2] and k is not None:
                            outside = len(ids_of(study, unit)) - len(a.base)
                            withheld = want["n"] is None
                            assert withheld == (1 <= outside <= k - 1), where
                            seen["complement", str(outside == k)] += 1
    for form in FORMS:
        for unit in UNITS:
            for k in KS:
                tag = ("w", str(form.number), unit, str(k))
                assert seen[(*tag, "n")], tag
                assert seen[(*tag, "d")], tag
                assert seen[(*tag, "withheld")], tag
                assert form.number == 2 or seen[(*tag, "ex")], tag
                if form.number != 2:
                    assert seen[(*tag, "decided", "split")], tag
                    if form.number == 1 or unit == "patients":
                        assert seen[(*tag, "decided", "map")], tag
    for number in ("1", "2", "3"):
        assert seen[("v", number, "patients", "None", "ex")], number
    assert seen["complement", "True"]
    assert seen["complement", "False"]
    assert seen["lift>0", "w"]
    assert seen["lift>0", "v"]
    print(f"alteration frequency sweep: {engine.runs} runs")


def test_the_boundary_cohorts(world: Any, registry: PackRegistry) -> None:
    """Cohorts of 1, 3, 4, *k* − 1 and *k* units of ``w``'s samples, each asked a predicate that
    holds for all of them (``KRAS: MUT_PROFILED``): shown, n/n, exactly where the cohort has at
    least ``max(k, 4)`` units (pinned by value, and equal to the table), so a cohort of 3 units
    shows nothing at any *k* (``TINY``) and one of 4 is shown to *k* 4."""
    engine = Engine(world, registry)
    study = studies()["w"]
    publish(world, registry, study)
    entry = NAMED[2]
    given = answers(study, entry, "samples")
    for k in KS:
        sizes = sorted({1, 3, 4, k - 1, k})
        cohorts = {f"s{n}": keyed("samples", study.samples[:n]) for n in sizes}
        views = [view([f"s{n}"], [leaf(entry.profiled_q or "")]) for n in sizes]
        got = engine.run("w", "samples", cohorts, views, k)
        for n, found in zip(sizes, got, strict=True):
            want = shown(cell(FORMS[1], given, study.samples[:n]), k)
            assert bare(found[0][0]) == want, (k, n)
            open_ = n >= max(k, 4)
            pinned = {"n": n, "d": n, "ex": {}} if open_ else {"n": None, "d": None, "ex": None}
            assert bare(found[0][0]) == pinned, (k, n)


def test_the_named_genes_of_w_are_shown_at_every_k() -> None:
    """On ``w`` every count of the four forms of the named genes (TP53, EML4, KRAS and the
    copy-number genes: the ``BRAF`` filler rows are not named) is 0 or at least 5, in the cohort's
    population, the split and each reason, so each form is shown, numerator, denominator and map,
    at every *k* from 2 to 5 at both units; the ``BRAF`` filler is not (one altered sample)."""
    study = studies()["w"]
    for unit in UNITS:
        for entry in (*NAMED, *COPY_NUMBER):
            given = answers(study, entry, unit)
            for form in FORMS:
                if form.profiled and entry.profiled_q is None:
                    continue
                found = cell(form, given, list(given))
                counts = [*found.population, *found.split, *found.reasons.values()]
                assert all(c == 0 or c >= 5 for c in counts), (unit, entry, form.name, counts)
                for k in KS:
                    shown_at = shown(found, k)
                    assert shown_at == shown(found, None), (unit, entry, form.name, k)
        filler = cell(FORMS[0], answers(study, Entry("BRAF: MUT", None), unit), ids_of(study, unit))
        assert filler.split[0] == 1, unit


def test_each_rule_of_the_withholding_is_one_the_sweep_holds() -> None:
    """``WITHHOLDING``'s three rules (D297's population pass, D320's split pass and the map's)
    each change what ``shown`` gives for some cell of the sweep at some *k* (``shown`` leaves one
    off), so the engine comparison of the sweep holds each, and the pair of the split and the map
    rules is told apart by the sub-cohorts (``decided_by``)."""
    study = studies()["w"]
    changed = Counter[str]()
    for unit in UNITS:
        for k in KS:
            for _cohorts, asked in sweep(study, unit, k):
                for a in asked:
                    found = cell(a.form, answers(study, a.entry, unit), a.base)
                    for rule in RULES_OF_WITHHOLDING:
                        changed[rule] += shown(found, k, off=rule) != shown(found, k)
    assert all(changed[rule] for rule in RULES_OF_WITHHOLDING), changed


def test_no_pack_takes_the_retired_name(registry: PackRegistry) -> None:
    """``onco.alteration_frequency``, retired by D459, is a reserved identifier: neither the
    core's registry nor the oncology pack (the one pack installed) registers an analysis of that
    id, so none runs with other semantics."""
    from aibi.core.analyses.registry import CORE, Analyses

    name = "onco.alteration_frequency"
    assert name not in CORE
    assert registry.analysis(name) is None
    assert name not in [found for found, _version in registry.analysis_versions()]
    assert name not in [entry.id for entry in registry.analysis_entries()]
    assert Analyses(registry).get(name) is None


def test_a_gene_set_is_profiled_for_any_gene(world: Any, registry: PackRegistry) -> None:
    """A ``;`` gene set in the profiled leaf is an ``any`` ("profiled for any gene", not the
    portal's "for every gene"): on ``w``, with TP53 and EGFR on complementary panels, ``TP53:
    MUT_PROFILED; EGFR: MUT_PROFILED`` takes every unit into form 4's cohort, and its formula,
    the gene sets' claim, is held at both units, with units profiled for one gene alone both
    altered and wild type; of a set on a shared panel (TP53 and TERT) the cohort is the units on
    that panel alone, and of a structural variant set (EML4 and ALK) the claim is the same. An
    ``all`` of one profiled leaf per gene is the cohort profiled for every gene (no sample, the
    patients with a sample on each panel). The table's counts, and the engine's."""
    p = predictor()
    engine = Engine(world, registry)
    study = studies()["w"]
    publish(world, registry, study)
    (claim,) = [c for c in CLAIMS if c.gene_set]
    seen: dict[tuple[Entry, str], tuple[int, int]] = {}
    for entry in GENE_SETS:
        assert entry.profiled_q is not None
        parts = [part.strip() for part in entry.profiled_q.split(";")]
        profiled = [p.case(part) for part in parts]
        for unit in UNITS:
            (case,) = [
                c
                for c in claim.cases(list(domain()))
                if c.unit == unit and c.study is study and c.entry == entry
            ]
            assert claim.holds(case), (entry, unit)
            given = case.given
            ids = ids_of(study, unit)
            found = case.cells[4]
            anywhere = sum(q.t == p.T for _a, q in given.values())
            either = {
                uid: (a, p.conj(*(p.answer(study, one, unit, uid) for one in profiled)))
                for uid, (a, _q) in given.items()
            }
            both = cell(FORMS[3], either, ids)
            cohorts = {
                "x": keyed(unit, ids),
                "r": restricted("x", entry.profiled_q),
                "both": {"all": [cohort_of("x"), *(leaf(part) for part in parts)]},
            }
            predicate = {"not": leaf(entry.alteration_q)}
            views = [view(["r"], [predicate]), view(["both"], [predicate])]
            got = engine.run("w", unit, cohorts, views, None)
            assert bare(got[0][0][0]) == shown(found, None), (entry, unit)
            assert bare(got[1][0][0]) == shown(both, None), (entry, unit)
            assert found.population[0] == anywhere, (entry, unit)
            assert got[0][0][0]["n"] + got[0][0][0]["d"] > 0, (entry, unit)
            seen[entry, unit] = (found.population[0], both.population[0])
            if entry == GENE_SETS[0]:
                assert claim.witness is not None
                assert claim.witness(case), unit
    assert seen == {
        (GENE_SETS[0], "samples"): (45, 0),
        (GENE_SETS[0], "patients"): (30, 15),
        (GENE_SETS[1], "samples"): (25, 25),
        (GENE_SETS[1], "patients"): (25, 25),
        (GENE_SETS[2], "samples"): (45, 25),
        (GENE_SETS[2], "patients"): (30, 25),
    }


# --- The claims -----------------------------------------------------------------------------------


def test_every_claim_holds() -> None:
    """Each of D459's claims holds for every study, unit and entry of the table (the gene sets'
    for the gene sets), and each that names a witness has one."""
    cases = list(domain())
    assert {c.study.name for c in cases} == set(studies())
    for claim in CLAIMS:
        held = claim.cases(cases)
        assert held, claim.sentence
        failed = [(c.study.name, c.unit, c.entry) for c in held if not claim.holds(c)]
        assert failed == [], (claim.sentence, failed[:5])
        if claim.witness is not None:
            assert any(claim.witness(c) for c in held), claim.sentence


def _samples(study: Any, unit: str, uid: str) -> list[str]:
    return [uid] if unit == "samples" else list(study.patients[uid])


def _s_profiled(study: Any, entry: Entry, sample: str) -> bool:
    p = predictor()
    return p.answer(study, p.case(entry.profiled_q or ""), "samples", sample).t == p.T


def _drop(value: Any) -> Any:
    p = predictor()
    return value if value.t != p.U else p.of(p.U, value.r - {NOT_COVERED} or {NO_INFO})


def _every_sample_profiled(study: Any, entry: Entry, unit: str) -> dict[str, tuple[Any, Any]]:
    """The mutant's answers: a unit is profiled only if every sample of it is."""
    p = predictor()
    given = _ANSWERS(study, entry, unit)
    if entry.profiled_q is None:
        return given
    return {
        uid: (
            a,
            p.of(p.T)
            if all(_s_profiled(study, entry, s) for s in _samples(study, unit, uid))
            else p.of(p.F),
        )
        for uid, (a, _q) in given.items()
    }


def _with(number: int, **changed: Any) -> tuple[Form, ...]:
    return tuple(replace(form, **changed) if form.number == number else form for form in FORMS)


def _unknown_as_false(a: Any, _q: Any) -> Any:
    p = predictor()
    return a if a.t != p.U else p.of(p.F)


def _unprofiled_unknown(_a: Any, q: Any) -> Any:
    p = predictor()
    return q if q.t == p.T else p.of(p.U, {NOT_COVERED})


def _plus_not_covered(value: Any) -> Any:
    p = predictor()
    return value if value.t != p.U else p.of(p.U, value.r | {NOT_COVERED})


_ANSWERS = answers
MUTANTS: dict[str, Callable[[], dict[str, Any]]] = {
    "form 4's cohort not restricted to the profiled units": lambda: {
        "FORMS": _with(4, restricted=False)
    },
    "form 4 without the not": lambda: {"FORMS": _with(4, answer=lambda a, _q: a)},
    "form 3 without the profiled leaf": lambda: {"FORMS": _with(3, answer=lambda a, _q: _not(a))},
    "NOT_COVERED dropped from the wild-type forms": lambda: {
        "FORMS": tuple(
            replace(f, answer=lambda a, q, g=f: _drop(g.answer(a, q))) if f.number in (3, 4) else f
            for f in FORMS
        )
    },
    "NOT_COVERED added to the wild-type forms' UNKNOWN units": lambda: {
        "FORMS": tuple(
            replace(f, answer=lambda a, q, g=f: _plus_not_covered(g.answer(a, q)))
            if f.number in (3, 4)
            else f
            for f in FORMS
        )
    },
    "form 1 reads UNKNOWN as FALSE": lambda: {"FORMS": _with(1, answer=_unknown_as_false)},
    "form 2 UNKNOWN for an unprofiled unit": lambda: {
        "FORMS": _with(2, answer=_unprofiled_unknown)
    },
    "a unit profiled only if every sample is": lambda: {"answers": _every_sample_profiled},
    "no opening of the alteration leaf": lambda: {"opened_alteration": lambda value: value},
    "no opening of the profiled leaf": lambda: {"opened_profiled": lambda value: value},
}
"""Named mutants of the table, each the replacements of some of this module's names."""


def test_every_claim_can_be_broken(monkeypatch: pytest.MonkeyPatch) -> None:
    """No claim is vacuous: for each of D459's claims at least one named mutant of the table
    (``MUTANTS``: the cohort's restriction, the opening of a release with no patient coverage,
    the ``not``, a reason, a unit's profiling) makes its ``holds`` fail on some case, and each
    mutant fails some claim (a mutant no claim sees is one the table's claims do not cover)."""
    broken: dict[str, set[str]] = {claim.sentence: set() for claim in CLAIMS}
    changed: dict[str, set[str]] = {name: set() for name in MUTANTS}
    for name, make in MUTANTS.items():
        with monkeypatch.context() as patch:
            for key, value in make().items():
                patch.setitem(globals(), key, value)
            cases = list(domain())
            for claim in CLAIMS:
                if any(not claim.holds(case) for case in claim.cases(cases)):
                    broken[claim.sentence].add(name)
                    changed[name].add(claim.sentence)
    assert all(broken.values()), {k[:50]: v for k, v in broken.items() if not v}
    assert all(changed.values()), [name for name, found in changed.items() if not found]


# --- Refusals, limits, the gate and the family ----------------------------------------------------


def _demo(world: Any, registry: PackRegistry) -> None:
    import shutil

    directory = world.root / "imports" / "demo"
    shutil.copytree(SPEC.parent / "fixtures" / "onco" / "demo_study", directory)
    world.publish("demo", directory, registry, pack="onco")


def test_the_refusals(world: Any, registry: PackRegistry) -> None:
    """What the comparison refuses, each code at its pointer, and the predictor's code where it
    models the case: 17 predicates; ``CNA_PROFILED``; a ``lift`` on the pack's leaf; a leaf mixing
    profiled and alteration terms; a profiled term where the flag is false (``n``, the demo
    study) or the coverage absent (``e``); ``HOMDEL`` where ``-1.5`` is unasserted (``w`` before
    ``ASSERT``); a copy-number term with no copy-number file (``m``); a structural variant form
    with no SV file (``b``)."""
    p = predictor()
    engine = Engine(world, registry)
    w = studies()["w"]
    publish(world, registry, w)
    publish(world, registry, replace(w_study(), name="wu"))
    for name in ("n", "e", "m", "b"):
        publish(world, registry, p.STUDIES[name])
    _demo(world, registry)

    def x_and_r(study: str, unit: str, profiled: dict[str, Any]) -> dict[str, Any]:
        ids = ids_of(studies().get(study) or p.STUDIES.get(study) or w, unit)
        return {"x": keyed(unit, ids), "r": {"all": [cohort_of("x"), profiled]}}

    genes = ["TP53", "KRAS", "EGFR", "ALK", "EML4", "ERBB2", "CDKN2A", "TERT", "PTEN", "BRAF"]
    many = [leaf(f"{g}: MUT") for g in genes] + [leaf(f"{g}: FUSION") for g in genes[:7]]
    predicate = "/views/0/params/predicates/0/q"
    cases: list[tuple[str, dict[str, Any], list[Any], str, str | None, str | None]] = [
        (
            "w",
            {"x": keyed("samples", w.samples)},
            [view(["x"], many)],
            "LIMIT_EXCEEDED",
            "/views/0/params/predicates",
            None,
        ),
        (
            "w",
            {"x": keyed("samples", w.samples)},
            [view(["x"], [leaf("TP53: CNA_PROFILED")])],
            "onco.GENOMIC_CNA_PROFILED",
            predicate,
            "TP53: CNA_PROFILED",
        ),
        (
            "w",
            x_and_r("w", "samples", {**leaf("TP53: MUT_PROFILED"), "lift": "assessed"}),
            [view(["r"], [{"not": leaf("TP53: MUT")}])],
            "INVALID_VALUE",
            "/cohorts/r/all/1",
            None,
        ),
        (
            "w",
            {"x": keyed("samples", w.samples)},
            [view(["x"], [leaf("TP53: MUT MUT_PROFILED")])],
            "onco.GENOMIC_MIXED_PROFILED",
            predicate,
            "TP53: MUT MUT_PROFILED",
        ),
        (
            "n",
            x_and_r("n", "samples", leaf("TP53: MUT_PROFILED")),
            [view(["r"], [{"not": leaf("TP53: MUT")}])],
            "onco.GENOMIC_NOT_ASSESSED",
            "/cohorts/r/all/1/q",
            "TP53: MUT_PROFILED",
        ),
        (
            "e",
            x_and_r("e", "samples", leaf("TP53: MUT_PROFILED")),
            [view(["r"], [{"not": leaf("TP53: MUT")}])],
            "onco.GENOMIC_NO_COVERAGE",
            "/cohorts/r/all/1/q",
            "TP53: MUT_PROFILED",
        ),
        (
            "wu",
            {"x": keyed("samples", w.samples)},
            [view(["x"], [leaf("CDKN2A: HOMDEL")])],
            "onco.GENOMIC_CNA_UNASSERTED",
            predicate,
            "CDKN2A: HOMDEL",
        ),
        (
            "m",
            {"x": keyed("samples", p.STUDIES["m"].samples)},
            [view(["x"], [leaf("ERBB2: AMP")])],
            "onco.GENOMIC_NO_TABLE",
            predicate,
            "ERBB2: AMP",
        ),
        (
            "b",
            {"x": keyed("samples", p.STUDIES["b"].samples)},
            [view(["x"], [{"all": [leaf("ALK: SV_PROFILED"), {"not": leaf("ALK: FUSION")}]}])],
            "onco.GENOMIC_NO_TABLE",
            None,
            "ALK: SV_PROFILED",
        ),
    ]
    for dataset, cohorts, views, code, path, q in cases:
        got = engine.refusals(dataset, "samples", cohorts, views)
        assert [c for c, _ in got] == [code], (dataset, code, got)
        if path is not None:
            assert got[0][1] == path, (dataset, code, got)
        if q is not None:
            study = (
                (studies().get(dataset) or p.STUDIES.get(dataset)) if dataset != "wu" else w_study()
            )
            assert p.refused(study, p.case(q)) == code, (dataset, q)
    demo = engine.raw(
        "demo",
        "samples",
        {"x": {"all": [leaf("TP53: MUT_PROFILED")]}},
        [view(["x"], [{"not": leaf("TP53: MUT")}])],
        None,
    )
    assert isinstance(demo, list)
    assert [r["code"] for r in demo] == ["onco.GENOMIC_NOT_ASSESSED"], demo


def test_a_view_of_several_predicates_is_gated(world: Any, registry: PackRegistry) -> None:
    """D424 over the forms: on ``w``'s samples a view of TP53's and EML4's altered forms and
    BRAF's (one sample, from the filler rows) is withheld whole at every *k* from 2 to 5, each of
    TP53 and EML4 alone is shown, and the two together are shown with no map of reasons; the
    table's ``gated_shown`` and pinned values."""
    engine = Engine(world, registry)
    study = studies()["w"]
    publish(world, registry, study)
    ids = list(study.samples)
    named = [Entry("TP53: MUT", None), Entry("EML4: FUSION", None), Entry("BRAF: MUT", None)]
    cells = [cell(FORMS[0], answers(study, e, "samples"), ids) for e in named]
    assert cells[2].split[0] == 1
    cohorts = {"x": keyed("samples", ids)}
    leaves = [leaf(e.alteration_q) for e in named]
    views = [view(["x"], leaves), view(["x"], leaves[:2]), view(["x"], leaves[:1])]
    for k in (None, *KS):
        got = engine.run("w", "samples", cohorts, views, k)
        three = [bare(found) for found in got[0][0]]
        two = [bare(found) for found in got[1][0]]
        assert three == gated_shown(cells, k), k
        assert two == gated_shown(cells[:2], k), k
        assert bare(got[2][0][0]) == shown(cells[0], k), k
        if k is not None:
            assert three == [{"n": None, "d": None, "ex": None}] * 3, k
            assert two == [{"n": 10, "d": 25, "ex": None}, {"n": 10, "d": 25, "ex": None}], k
            assert bare(got[2][0][0]) == {"n": 10, "d": 25, "ex": {NO_INFO: 10, NOT_COVERED: 15}}


def test_the_family_is_the_view_s(world: Any, registry: PackRegistry) -> None:
    """The BH family is per view: three predicates over two cohorts of ``w``'s samples in one
    view get BH's q-values of their three p-values; the same predicates in three views get
    q = p each (a family of one)."""
    from aibi.core.analyses.stats import benjamini_hochberg

    engine = Engine(world, registry)
    study = studies()["w"]
    publish(world, registry, study)
    half = [s for s in study.samples if s[0] in "ABC"]
    rest = [s for s in study.samples if s[0] not in "ABC"]
    cohorts = {"x1": keyed("samples", half), "x2": keyed("samples", rest)}
    leaves = [leaf("TP53: MUT"), leaf("EML4: FUSION"), leaf("KRAS: FUSION")]
    views = [view(["x1", "x2"], leaves), *(view(["x1", "x2"], [leaf]) for leaf in leaves)]
    found = engine.raw("w", "samples", cohorts, views, None)
    tests = [[c["test"] for c in r["values"]["view"]["predicates"]] for r in found["results"]]
    p_values = [t["p"] for t in tests[0]]
    assert [t["q"] for t in tests[0]] == pytest.approx(benjamini_hochberg(p_values))
    assert any(t["q"] != t["p"] for t in tests[0])
    for alone, joint in zip(tests[1:], tests[0], strict=True):
        assert alone[0]["p"] == joint["p"]
        assert alone[0]["q"] == alone[0]["p"]


def test_the_limits(world: Any, registry: PackRegistry) -> None:
    """D459's limits on study ``a``'s samples: a view takes 16 predicates, a document 8 views and
    6 cohorts; one predicate, an ``any`` of leaves, holds 16 genes of ``MUT`` and 21 of ``AMP``
    within ``MAX_LEAVES`` (64 leaves of its canonical form), the next refused
    ``LIMIT_EXCEEDED``; 16 predicates of 21 ``AMP`` genes each (336) are accepted."""
    from aibi.core.schema.limits import MAX_COHORTS, MAX_LEAVES, MAX_PREDICATES, MAX_VIEWS

    assert (MAX_PREDICATES, MAX_VIEWS, MAX_COHORTS, MAX_LEAVES) == (16, 8, 6, 64)
    p = predictor()
    engine = Engine(world, registry)
    publish(world, registry, p.STUDIES["a"])
    cohorts = {"x": keyed("samples", ["S1"])}
    genes = [f"G{n}" for n in range(40)]

    def gene_set(n: int, term: str) -> dict[str, Any]:
        found = [
            leaf("; ".join(f"{g}: {term}" for g in genes[i : min(i + 4, n)]))
            for i in range(0, n, 4)
        ]
        return {"any": found} if len(found) > 1 else found[0]

    for term, most in (("MUT", 16), ("AMP", 21)):
        ok = engine.raw("a", "samples", cohorts, [view(["x"], [gene_set(most, term)])], None)
        assert not isinstance(ok, list), (term, ok)
        refused = engine.refusals(
            "a", "samples", cohorts, [view(["x"], [gene_set(most + 1, term)])]
        )
        assert [c for c, _ in refused] == ["LIMIT_EXCEEDED"], (term, refused)
    wide = engine.raw("a", "samples", cohorts, [view(["x"], [gene_set(21, "AMP")] * 16)], None)
    assert not isinstance(wide, list), wide
    nine = [view(["x"], [leaf("TP53: MUT")])] * 9
    assert [c for c, _ in engine.refusals("a", "samples", cohorts, nine)] == ["LIMIT_EXCEEDED"]
    seven = {f"c{n}": keyed("samples", ["S1"]) for n in range(7)}
    one = [view(["c0"], [leaf("TP53: MUT")])]
    assert [c for c, _ in engine.refusals("a", "samples", seven, one)] == ["LIMIT_EXCEEDED"]


def test_the_withheld_site_table_gives_unit_counts_only(world: Any, registry: PackRegistry) -> None:
    """Study ``a``'s ``ALK: FUSION`` over its samples reads the site table, withheld under *k*
    (D452): the view gives unit counts through the predicate, as D451's per-unit guarantee
    allows, 4/16 at *k* 2 to 4 and its numerator withheld at 5, equal to the table."""
    p = predictor()
    engine = Engine(world, registry)
    study = p.STUDIES["a"]
    publish(world, registry, study)
    entry = Entry("ALK: FUSION", None)
    given = answers(study, entry, "samples")
    found = cell(FORMS[0], given, study.samples)
    assert found.figure == "4/16"
    cohorts = {"x": keyed("samples", study.samples)}
    for k in (None, *KS):
        got = engine.run("a", "samples", cohorts, [form_view(FORMS[0], entry, "x")], k)
        assert bare(got[0][0][0]) == shown(found, k), k
        assert (got[0][0][0]["n"] == 4) == (k is None or k <= 4), k


# --- D459's text ----------------------------------------------------------------------------------

RETIRED = (
    "`onco.alteration_frequency`, an item of the M4 plan (a pack analysis), is retired: the "
    "altered-percentage comparison is `compare.existence` (§9.5, D319) whose predicates are "
    "`onco.genomic` leaves, and the name is a reserved identifier that no later pack analysis may "
    "take with other semantics"
)


def gene_set() -> str:
    """D459's gene-set sentence, its figures from the table (``GENE_SETS``), with the gene sets'
    claim as it is stated in ``CLAIMS``."""
    study = studies()["w"]
    (claim,) = [c for c in CLAIMS if c.gene_set]

    def found(entry: Entry) -> dict[str, Cell]:
        return {
            unit: cell(FORMS[3], answers(study, entry, unit), ids_of(study, unit)) for unit in UNITS
        }

    def held(entry: Entry) -> str:
        cells = found(entry)
        return " and ".join(
            f"{cells[u].population[0]} of the {len(ids_of(study, u))} {u}" for u in UNITS
        )

    def gives(entry: Entry) -> str:
        cells = found(entry)
        s, q = (cells[unit].figure for unit in UNITS)
        return f"form 4 gives {s} at the samples and {q} at the patients"

    def alone(entry: Entry) -> str:
        counts = []
        for unit in UNITS:
            given = answers(study, entry, unit)
            case = Case(study, unit, entry, given, {})
            counts.append(len(_alone(case)[0]))
        return f"{counts[0]} samples and {counts[1]} patients"

    first, shared, sv = GENE_SETS
    return (
        "**A gene set.** A `;` in the profiled leaf is an `any`, profiled for any gene, not the "
        f"portal's profiled for every gene, and the table asserts of `{first.alteration_q}` over "
        f"`{first.profiled_q}` on `w`, where TP53 is on one panel and EGFR on the other, that "
        f"form 4's cohort holds {held(first)}, and that {claim.sentence} ({gives(first)}); it "
        f"asserts the same claim of `{shared.alteration_q}` over `{shared.profiled_q}`, whose "
        f"genes share a panel, so that form 4's cohort holds {held(shared)}, the units on the "
        f"other panel being profiled for neither ({gives(shared)}; no unit is profiled for one "
        f"gene alone there, so only the cohort is decided), and of the structural variant set "
        f"`{sv.alteration_q}` over `{sv.profiled_q}`, EML4 on one panel and ALK on both, where "
        f"form 4's cohort holds {held(sv)} and {alone(sv)} are profiled for one gene alone "
        f"({gives(sv)}); the cohort profiled for every gene is an `all` of one profiled leaf per "
        "gene, and the worked document writes one gene per entry"
    )


LIMITS = (
    "**Limits.** A view takes at most 16 predicates (`MAX_PREDICATES`), one proportion each, and "
    "a document 8 views (`MAX_VIEWS`) and 6 cohorts (`MAX_COHORTS`), so form 4 of more than five "
    "genes takes more than one document; one predicate may be an `any` of leaves, bounded by "
    "`MAX_LEAVES`, 64 leaves of the predicate's canonical form (on study `a`'s samples one "
    "predicate holds 16 genes of `MUT` or 21 of `AMP`, the next refused `LIMIT_EXCEEDED`, and 16 "
    "predicates of 21 `AMP` genes each, 336, are accepted); there is no ranked per-gene table"
)
SEVERAL = (
    "**Several predicates.** A view of several predicates or cohorts is one scope (D424): one "
    "predicate's small split withholds the whole view (on `w`'s samples, BRAF's one altered "
    "sample withholds TP53's and EML4's altered forms beside it at every *k* from 2 to 5, each "
    "shown alone) and its maps of reasons are never shown under *k*; the Benjamini–Hochberg "
    "family is the view's tests, so a gene list split across views gets other q-values than one "
    "view"
)
THREAT = (
    "**Threat model.** Untrusted: the client's document (its `q`, `skip`, cohorts and up to 16 "
    "predicates a view) and the study's cells. Must not happen: a count from 1 to *k* − 1 shown, "
    "a gated scope shown in part, a count of a `withhold_under_k` table "
    "(`structural_variant_sites`, D452) given back. The rules are §8.4's *Predicates of a result*, "
    "D297, D320 and D424, and nothing new: through a predicate the site table gives unit counts "
    "only, as D451's per-unit guarantee allows (study `a`'s `ALK: FUSION` over its samples, 4/16 "
    "at *k* 2 to 4, its numerator withheld at 5), never a row or a count of the table. Residuals, "
    "D424's: views of one call (#112), and *k* = 2, where D424 claims nothing"
)


def rules() -> tuple[str, ...]:
    """D459's sentences beside the forms and the claims, each held by a test above (the gene
    set's is a claim of the table, its figures computed)."""
    return (RETIRED, gene_set(), LIMITS, SEVERAL, THREAT, WITHHOLDING)


def figures() -> str:
    """D459's figures, from the table (which the engine equals): TP53's four forms on ``w`` at
    both units (EML4's are the same) and on ``v`` at the patients."""
    w, v = studies()["w"], studies()["v"]

    def four(study: Any, entry: Entry, unit: str) -> list[str]:
        given = answers(study, entry, unit)
        return [cell(form, given, list(given)).figure for form in FORMS]

    for unit in UNITS:
        assert four(w, NAMED[0], unit) == four(w, NAMED[1], unit), unit
    s, q, o = (
        four(w, NAMED[0], "samples"),
        four(w, NAMED[0], "patients"),
        four(v, NAMED[0], "patients"),
    )
    return (
        f"on study `w`, TP53's forms 1 to 4 give {s[0]}, {s[1]}, {s[2]} and {s[3]} at the samples "
        f"and {q[0]}, {q[1]}, {q[2]} and {q[3]} at the patients (EML4's the same), so forms 1 and "
        f"3 do not sum to one; on `v`, `w` with {SAMPLE_LESS} patients that have no sample, "
        f"{o[0]}, {o[1]}, {o[2]} and {o[3]} at the patients"
    )


def _row(text: str, key: str) -> str:
    (row,) = [line for line in text.splitlines() if line.startswith(f"| {key} |")]
    return row


WORKED = re.compile(r"\*\*The worked document\*\*[^`]*`(\{.*?\})`")


def test_the_worked_document_runs(world: Any, registry: PackRegistry) -> None:
    """D459's worked document, read from the SPEC, runs on ``w`` at *k* None and 3 and gives the
    table's forms 1, 2 and 4 of TP53 at the patients; it writes one gene per entry and no
    ``lift``."""
    engine = Engine(world, registry)
    study = studies()["w"]
    publish(world, registry, study)
    (literal,) = WORKED.findall(_row(SPEC.read_text(encoding="utf-8"), "D459"))
    document = json.loads(literal)
    assert document["dataset"] == "w"
    assert "lift" not in literal
    assert all(";" not in q for q in re.findall(r'"q": "([^"]*)"', literal))
    given = answers(study, NAMED[0], "patients")
    for k in (None, 3):
        from aibi.core.catalog.service import Catalog

        catalog = Catalog(world.store, workers=engine.workers, floor=k, registry=registry)
        got = values(engine.document(catalog, document))
        for at, form in enumerate((FORMS[0], FORMS[1], FORMS[3])):
            assert bare(got[at][0][0]) == shown(cell(form, given, list(given)), k), (k, form.name)


def test_d459_states_the_table() -> None:
    """D459 holds each form's sentence, each claim's, each rule's and the figures, as the table
    gives them; the changelog's v0.8.124 line names D459."""
    text = SPEC.read_text(encoding="utf-8")
    row = _row(text, "D459")
    for form in FORMS:
        assert form.sentence in row, form.name
    for claim in CLAIMS:
        assert claim.sentence in row, claim.sentence
    for rule in rules():
        assert rule in row, rule[:60]
    assert figures() in row
    (log,) = [line for line in text.splitlines() if line.startswith("- **v0.8.124**")]
    assert "D459" in log
    assert "**Status:** Draft v0.8.124" in text


def test_the_exit_is_reworded_and_no_stale_text_is_left() -> None:
    """The M4 row drops the cbio-lab translator and the analysis's name and states the exit
    against the portal's own numbers, quoting none; D70, D407, D455, D458 and Q1 no longer wait
    for a translator in M4; every line that names ``onco.alteration_frequency`` names D459;
    CLAUDE.md and the README say so."""
    text = SPEC.read_text(encoding="utf-8")
    lines = text.splitlines()
    (m4,) = [line for line in lines if line.startswith("| **M4** |")]
    for gone in (
        "cbio-lab document translator",
        "From cbio-lab example 1",
        "docs/cbio-lab-differences.md",
        "an unknown M4.5 carries",
    ):
        assert gone not in m4, gone
    for kept in (
        "`compare.existence` over `onco.genomic` predicates (M4.4-a, D459",
        "against the portal's own numbers, read through the cBioPortal MCP",
        "the altered-percentage comparison, the survival view and a mutation-only wild-type "
        "comparison written with `MUT_PROFILED`",
        "fixed in M4.5's plan",
        "`docs/cbioportal-differences.md`",
        "quotes no portal figure",
    ):
        assert kept in m4, kept
    assert "v1-feasible cbio-lab views" not in _row(text, "D70")
    assert "M4.4's translator" not in _row(text, "D407")
    assert "the translator wait for slice 2" not in _row(text, "D455")
    assert "an unknown M4.5 carries" not in _row(text, "D458")
    assert "ship the translator" not in _row(text, "Q1")
    assert "decide when cbio-lab's text is available" in _row(text, "Q1")
    named = [line for line in lines if "alteration_frequency" in line]
    assert len(named) >= 3
    for line in named:
        assert "D459" in line, line[:80]
    root = SPEC.parent
    for document in ("CLAUDE.md", "README.md"):
        said = (root / document).read_text(encoding="utf-8")
        assert "D459" in said, document
        assert "test_alteration_frequency.py" in said or document == "README.md", document
