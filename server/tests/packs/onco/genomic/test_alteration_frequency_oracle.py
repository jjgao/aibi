"""D459's table of formulas on every study it is held on (SPEC D459, M4.4-a; CI's ``genomic``
job, D340).

``test_alteration_frequency.py`` holds the table (``FORMS``): the four forms of the
altered-percentage comparison as functions of a unit's answers to the alteration leaf and the
profiled leaf, the independent predictor's, opened where a patient has no sample. Here every
entry the predictor answers on ``b``, ``f``, ``i``, ``m``, ``n`` and on the default run's ``w`` and
``v``, at both units and *k* None, runs through ``run_analysis`` and is held to the table
(numerator, denominator, excluded map), its ``lift_differs`` to the reference evaluator's, and the
crossing's counts by both of D449's SQL paths (main's and the one-group path, forced as
``tests/core/engine/forcing.py`` forces them) to the table, each path asserted taken. The *k*
sweep is the default run's, on ``w``.
"""

import functools
import importlib.util
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from aibi.core.schema.pack_api import PackRegistry

pytestmark = pytest.mark.genomic
"""The table's brute force, run by CI's ``genomic`` job and deselected by ``addopts`` (D340,
D459); D438's state guards wrap each test (``conftest.py`` here)."""

HERE = Path(__file__).resolve().parents[1]


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def table() -> ModuleType:
    return _load("alteration_frequency_table", HERE / "test_alteration_frequency.py")


@functools.cache
def forcing() -> ModuleType:
    return _load("forcing_alteration_frequency", HERE.parents[1] / "core" / "engine" / "forcing.py")


@dataclass(frozen=True)
class Planned:
    """A document of the brute force: its cohorts and views; for each view, each predicate's
    form, entry, position cohort and predicate cohort (the evaluator's); the predicates as
    cohorts."""

    cohorts: dict[str, Any]
    views: list[dict[str, Any]]
    asked: list[list[tuple[Any, Any, str, str]]]
    predicates: dict[str, Any]


def planned(study: Any, unit: str, chunk: Sequence[Any]) -> Planned:
    """Forms 1 to 3 of ``chunk``'s entries as the predicates of one view over the whole unit
    table (*k* None shows them all), and form 4 of each as a view of its own over its restricted
    cohort."""
    t = table()
    cohorts: dict[str, Any] = {"x": t.keyed(unit, t.ids_of(study, unit))}
    predicates: dict[str, Any] = {}
    first: list[Any] = []
    asked0: list[tuple[Any, Any, str, str]] = []
    views: list[dict[str, Any]] = []
    asked: list[list[tuple[Any, Any, str, str]]] = []
    for index, entry in enumerate(chunk):
        profiled = None if entry.profiled_q is None else t.leaf(entry.profiled_q)
        for form in t.FORMS:
            if form.profiled and profiled is None:
                continue
            predicate = form.predicate(t.leaf(entry.alteration_q), profiled)
            name = f"p{index}f{form.number}"
            predicates[name] = {"all": [predicate]}
            if form.restricted:
                cohorts[f"r{index}"] = t.restricted("x", entry.profiled_q)
                views.append(t.view([f"r{index}"], [predicate]))
                asked.append([(form, entry, f"r{index}", name)])
            else:
                first.append(predicate)
                asked0.append((form, entry, "x", name))
    return Planned(cohorts, [t.view(["x"], first), *views], [asked0, *asked], predicates)


def chunks(found: Sequence[Any]) -> Iterator[list[Any]]:
    """Entries in groups whose forms fit one document: at most 16 predicates in the first view
    and 5 views of form 4 (a document names at most 6 cohorts)."""
    chunk: list[Any] = []
    for entry in found:
        grown = [*chunk, entry]
        width = sum(3 if e.profiled_q else 1 for e in grown)
        restricted = sum(1 for e in grown if e.profiled_q)
        if chunk and (width > 16 or restricted > 5):
            yield chunk
            chunk = []
        chunk.append(entry)
    if chunk:
        yield chunk


def test_every_form_is_its_formula_on_every_study(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every form of every entry of every study at both units, at *k* None: the engine's
    numerator, denominator and excluded map equal to the table, ``lift_differs`` to the
    evaluator's, and the crossing's counts by both of D449's SQL paths to the table, the
    one-group path admitting a grouped coverage and main's none."""
    from aibi.core.engine import sql
    from aibi.core.engine.queries import run_crossed

    t = table()
    engine = t.Engine(world, registry)
    seen = Counter[str]()
    admitted: dict[str, list[frozenset[str]]] = {"main": [], "one_group": []}
    for name, study in t.studies().items():
        release = t.publish(world, registry, study)
        sources = {release.manifest: world.store.sources(release.manifest)}
        for unit in t.UNITS:
            for chunk in chunks(t.entries(study)):
                plan = planned(study, unit, chunk)
                got = engine.run(name, unit, plan.cohorts, plan.views, None)
                cohorts = t.resolved(release, unit, {**plan.cohorts, **plan.predicates}, registry)
                crossings: list[tuple[list[Any], list[Any]]] = []
                wants: list[tuple[Any, int]] = []
                for at, asked in enumerate(plan.asked):
                    crossings.append(([cohorts[asked[0][2]]], [cohorts[a[3]] for a in asked]))
                    for j, (form, entry, position, predicate) in enumerate(asked):
                        given = t.answers(study, entry, unit)
                        found = t.cell(form, given, list(given))
                        lift = t.lift_differs(cohorts[position], cohorts[predicate])
                        want = {**t.shown(found, None), "lift": lift}
                        assert got[at][0][j] == want, (name, unit, form.name, entry)
                        wants.append((found, lift))
                        seen[f"{form.number}/{unit}"] += 1
                        seen["lift>0"] += lift > 0
                for path, chosen in admitted.items():

                    class Recording(forcing().forced_compiler(path)):  # type: ignore[misc]
                        def admit(self, given: frozenset[str], into: Any = chosen) -> None:
                            into.append(given)
                            super().admit(given)

                    with monkeypatch.context() as patch:
                        patch.setattr(sql, "_Compiler", Recording)
                        _, ran = run_crossed([], crossings, sources, engine.workers)
                    splits = [s for r in ran for s in r.crossing.cohorts[0].splits]
                    for split, (found, lift) in zip(splits, wants, strict=True):
                        reasons = {str(r): c for r, c in split.unknown_by_reason.items() if c}
                        assert (split.true, split.false, split.unknown) == found.split, path
                        assert reasons == found.reasons, path
                        assert split.lift_differs == lift, path
                        seen[path] += 1
    assert admitted["main"]
    assert all(chosen == frozenset() for chosen in admitted["main"])
    assert any(chosen for chosen in admitted["one_group"])
    for form in t.FORMS:
        for unit in t.UNITS:
            assert seen[f"{form.number}/{unit}"] > 0, (form.name, unit)
    assert seen["lift>0"] > 0
    print(f"alteration frequency oracle: {dict(seen)}, runs {engine.runs}")
