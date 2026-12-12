"""Survival over cohorts an ``onco.genomic`` predicate defines (M4.5, SPEC §15 M4 exit).

The exit's survival view: ``survival.km`` and ``survival.cox`` at the patients, an altered arm
(``TP53: MUT``) beside the wild type among the profiled (``TP53: MUT_PROFILED`` and not
``TP53: MUT``, D459's form 3 as a cohort), over ``ep:os``, accepted from the pack's proposer
(the endpoint flow of ``test_endpoints``). The study is ``test_alteration_frequency``'s ``w``
(patients whose samples are on different panels, ``NO_INFORMATION`` rows, an unprofiled
sibling with a TRUE outside its panel) with an overall survival pair in its patient file.

Each arm's units, events, excluded map and Kaplan–Meier steps are held to an independent count:
the arms' members from the stdlib predictor (``genomic_predictor.py``), the events, the missing
cells by reason and the curve's steps (a time, the units at risk, its events and censored, the
product-limit value) computed with the standard library from the rows this module writes. A
patient the predicate leaves UNKNOWN is in neither arm, and a member of an arm whose survival
pair is missing is counted by the reason of each missing cell, never dropped silently."""

import functools
import importlib.util
import json
from collections import Counter
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine.worker import Workers
from aibi.core.schema.limits import QueryLimits
from aibi.core.schema.pack_api import PackRegistry

pytestmark = pytest.mark.usefixtures("leaf_state_guard")
"""D438's state guards around every test that calls the leaf (``conftest.leaf_state_guard``)."""

HERE = Path(__file__).resolve().parent
ALTERED = "TP53: MUT"
PROFILED = "TP53: MUT_PROFILED"


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def frequency() -> ModuleType:
    return _load("alteration_frequency_survival", HERE / "test_alteration_frequency.py")


@functools.cache
def oracle() -> ModuleType:
    return _load("genomic_oracle_survival", HERE / "genomic" / "test_genomic_oracle.py")


NOT_AVAILABLE = "[Not Available]"
NOT_APPLICABLE = "[Not Applicable]"


def survival(patient: str, index: int) -> tuple[str, str]:
    """A patient's (``OS_STATUS``, ``OS_MONTHS``): an event every third patient; in each of the
    groups ``A`` (altered) and ``F`` (wild type), ``4``'s time is empty and ``5``'s status is
    ``[Not Available]``; in ``A`` alone ``2``'s status is ``[Not Applicable]`` and ``3``'s status
    is ``[Not Applicable]`` and its time empty (two cells, two reasons, one unit)."""
    if patient == "A2":
        return NOT_APPLICABLE, f"{index}.5"
    if patient == "A3":
        return NOT_APPLICABLE, ""
    if patient in {"A4", "F4"}:
        return "1:DECEASED", ""
    if patient in {"A5", "F5"}:
        return NOT_AVAILABLE, f"{index}.5"
    status = "1:DECEASED" if index % 3 == 0 else "0:LIVING"
    return status, f"{(index * 7) % 40 + 1}.5"


def cell_reasons(status: str, months: str) -> set[str]:
    """The reasons the rows this module writes give a patient's missing cells: a ``[Not
    Applicable]`` cell ``NOT_APPLICABLE``, any other missing cell ``NO_INFORMATION``."""
    reasons = set()
    if status == NOT_APPLICABLE:
        reasons.add("NOT_APPLICABLE")
    elif status == NOT_AVAILABLE:
        reasons.add("NO_INFORMATION")
    if not months:
        reasons.add("NO_INFORMATION")
    return reasons


def patient_file(patients: list[str]) -> bytes:
    head = (
        "#Patient Identifier\tSex\tOverall Survival Status\tOverall Survival (Months)\n"
        "#Identifier.\tSex.\tThe OS status.\tThe OS time in months.\n"
        "#STRING\tSTRING\tSTRING\tNUMBER\n#1\t1\t1\t1\n"
        "PATIENT_ID\tSEX\tOS_STATUS\tOS_MONTHS\n"
    )
    rows = "".join(
        f"{patient}\tF\t" + "\t".join(survival(patient, index)) + "\n"
        for index, patient in enumerate(patients, start=1)
    )
    return (head + rows).encode()


def leaf(q: str) -> dict[str, Any]:
    return {"kind": "onco.genomic", "q": q}


def document(analysis: str) -> dict[str, Any]:
    return {
        "aibi": "1",
        "dataset": "w",
        "unit": "patients",
        "cohorts": {
            "altered": {"all": [leaf(ALTERED)]},
            "wild": {"all": [leaf(PROFILED), {"not": leaf(ALTERED)}]},
        },
        "views": [
            {"analysis": analysis, "cohorts": ["altered", "wild"], "params": {"endpoint": "ep:os"}}
        ],
    }


def membership(study: Any) -> dict[str, dict[str, Any]]:
    """Each patient's membership of each arm, the predictor's answer: ``altered`` is
    ``TP53: MUT``, ``wild`` is ``TP53: MUT_PROFILED`` and not ``TP53: MUT``."""
    f = frequency()
    p = f.predictor()
    altered, profiled = p.case(ALTERED), p.case(PROFILED)
    found: dict[str, dict[str, Any]] = {"altered": {}, "wild": {}}
    for patient in study.patients:
        a = p.answer(study, altered, "patients", patient)
        found["altered"][patient] = a
        found["wild"][patient] = p.conj(p.answer(study, profiled, "patients", patient), f._not(a))
    return found


def product_limit(follow_up: list[tuple[float, bool]]) -> list[dict[str, Any]]:
    """The Kaplan–Meier steps of (time, event) pairs: at each distinct time the units at risk
    (those whose follow-up ends then or later), the events and the censored there, and the
    product-limit value after them."""
    steps = []
    survived = 1.0
    for when in sorted({time for time, _ in follow_up}):
        at_risk = sum(time >= when for time, _ in follow_up)
        events = sum(time == when and event for time, event in follow_up)
        censored = sum(time == when and not event for time, event in follow_up)
        if events:
            survived *= (at_risk - events) / at_risk
        steps.append(
            {
                "time": when,
                "at_risk": at_risk,
                "events": events,
                "censored": censored,
                "survival": survived,
            }
        )
    return steps


def expected(study: Any) -> dict[str, dict[str, Any]]:
    """Each arm's population (TRUE, FALSE, UNKNOWN and the UNKNOWN units by reason) and its
    members' survival (analysed, events, excluded by reason and units, curve), counted from the
    predictor and the rows this module writes alone."""
    p = frequency().predictor()
    order = list(study.patients)
    found: dict[str, dict[str, Any]] = {}
    for arm, answers in membership(study).items():
        counts = Counter(v.t for v in answers.values())
        reasons = Counter(r for v in answers.values() if v.t == p.U for r in v.r)
        excluded: Counter[str] = Counter()
        units = 0
        follow_up: list[tuple[float, bool]] = []
        for patient, v in answers.items():
            if v.t != p.T:
                continue
            status, months = survival(patient, order.index(patient) + 1)
            given = cell_reasons(status, months)
            if given:
                units += 1
                excluded.update(given)
                continue
            follow_up.append((float(months), status == "1:DECEASED"))
        found[arm] = {
            "population": (counts[p.T], counts[p.F], counts[p.U], dict(reasons)),
            "analysed": len(follow_up),
            "events": sum(event for _, event in follow_up),
            "excluded": dict(excluded),
            "excluded_units": units,
            "steps": product_limit(follow_up),
        }
    return found


def published(world: Any, registry: PackRegistry) -> Any:
    """``w`` with the survival pair imported through the real pack, the copy-number map
    asserted and every proposal (``ep:os`` alone) accepted in one session."""
    study = frequency().w_study()
    o = oracle()
    files = o.study_files(study)
    files["data_clinical_patient.txt"] = patient_file(list(study.patients))
    world.publish("w", o.write(world, "w", files), registry, pack="onco")
    proposals = world.store.db.proposals("w")
    assert [p.descriptor for p in proposals] == ["ep:os"]
    world.curate("w", registry, o.ASSERT, *({"op": "accept", "proposal": p.id} for p in proposals))
    return study


def run(world: Any, registry: PackRegistry, body: Mapping[str, Any]) -> Any:
    catalog = Catalog(world.store, workers=Workers(QueryLimits()), registry=registry)
    answer = call(catalog, BY_NAME["run_analysis"], json.dumps({"document": body}).encode())
    assert not isinstance(answer, list), [r.model_dump(mode="json") for r in answer]
    return answer.model_dump(mode="json")


def nonzero(counts: Mapping[str, int]) -> dict[str, int]:
    return {reason: n for reason, n in counts.items() if n}


def test_survival_over_genomic_cohorts_is_the_independent_count(
    world: Any, registry: PackRegistry
) -> None:
    """``survival.km`` and ``survival.cox`` over the two arms: each arm's population (its
    UNKNOWN patients counted by reason, in neither arm), its analysed patients, its events, its
    excluded map (a missing cell by its reason) and the units it excludes are the independent
    count; the Kaplan–Meier curve's steps are the product-limit steps of the rows; the
    ``UNKNOWN_EXCLUDED`` caveat names the analysed units, so it comes from the endpoint's cells as
    well as the cohorts' UNKNOWN members."""
    study = published(world, registry)
    want = expected(study)
    assert [want[arm]["population"] for arm in ("altered", "wild")] == [
        (10, 5, 15, {"NOT_COVERED": 10, "NO_INFORMATION": 10}),
        (5, 15, 10, {"NOT_COVERED": 5, "NO_INFORMATION": 10}),
    ]
    assert [want[arm]["excluded"] for arm in ("altered", "wild")] == [
        {"NOT_APPLICABLE": 2, "NO_INFORMATION": 3},
        {"NO_INFORMATION": 2},
    ]
    assert [want[arm]["excluded_units"] for arm in ("altered", "wild")] == [4, 2]
    assert [(want[arm]["analysed"], want[arm]["events"]) for arm in ("altered", "wild")] == [
        (6, 2),
        (3, 1),
    ]
    for analysis in ("survival.km", "survival.cox"):
        [result] = run(world, registry, document(analysis))["results"]
        for position, arm in enumerate(("altered", "wild")):
            population = result["population"][position]
            assert (
                population["n_true"],
                population["n_false"],
                population["n_unknown"],
                nonzero(population["unknown_by_reason"]),
            ) == want[arm]["population"], (analysis, arm)
            analysed = result["analysed"][position]
            assert analysed["n"] == want[arm]["analysed"], (analysis, arm)
            assert nonzero(analysed["excluded"]) == want[arm]["excluded"], (analysis, arm)
            assert analysed["excluded_units"] == want[arm]["excluded_units"], (analysis, arm)
            values = result["values"]["positions"][position]
            assert values["events"] == want[arm]["events"], (analysis, arm)
            if analysis == "survival.km":
                steps = values["curve"]["steps"]
                assert values["curve"]["times_from"] == "data"
                assert [{key: step[key] for key in want[arm]["steps"][0]} for step in steps] == [
                    {**step, "survival": pytest.approx(step["survival"])}
                    for step in want[arm]["steps"]
                ], arm
        [unknown] = [c for c in result["caveats"] if c["code"] == "UNKNOWN_EXCLUDED"]
        assert unknown["affects"] == ["/analysed", "/population"], analysis
