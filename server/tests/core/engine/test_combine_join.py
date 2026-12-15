"""``combine`` joins combinators of up to ``sql.JOINED_OPERANDS`` operands on ``rid``, up to
``sql.JOIN_BUDGET`` joins a compiler (SPEC D461; ``test_combine_join_rule.py`` holds which).

Two things hold it:

- the compiler agrees with the evaluator on combinators of two to 24 operands with the bound at
  1 (the stacked aggregate everywhere), far above with no budget to speak of (the join
  everywhere) and at the shipped bound of two with a budget of three (joins and aggregates in one
  statement), with flag words of 63 bits and of one, by both of D449's grouped paths: the
  aggregate is tested as the join is;
- the join's invariant, that every operand relation a combinator receives has exactly one row, with
  no NULL cell, for each row of its table, checked in SQL on random releases, for cohorts and for
  materialised variables."""

from typing import Any

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from sqlglot import exp, parse_one
from tests.core.engine.conftest import release_blobs
from tests.core.engine.test_sql import (
    EXAMPLES,
    FEWER,
    GROUPED,
    _agrees,
    _resolved,
    city_data,
    clauses,
    leaves,
    variables,
)

from aibi.core.engine import sql as compiler
from aibi.core.engine.sql import compile_cohort, compile_materialised


def wide(scoped: bool, size: int = 24) -> st.SearchStrategy[Any]:
    """Combinators of two to 24 members, so both sides of ``JOINED_OPERANDS`` are reached."""
    return st.recursive(
        leaves(scoped),
        lambda inner: st.one_of(
            st.lists(inner, min_size=2, max_size=24).map(lambda members: {"all": members}),
            st.lists(inner, min_size=2, max_size=24).map(lambda members: {"any": members}),
            inner.map(lambda member: {"not": member}),
            inner.map(lambda member: {"known": member}),
        ),
        max_leaves=size,
    )


@FEWER
@pytest.mark.usefixtures("grouped_path")
@pytest.mark.parametrize(("bound", "budget"), [(1, 10_000), (10_000, 10_000), (2, 3)])
@pytest.mark.parametrize("bits", [63, 1])
@given(data=city_data(), extra=st.data())
def test_wide_combinators_agree_with_the_evaluator_on_either_side_of_the_bound(
    run: Any,
    city: Any,
    doc: Any,
    sql: Any,
    data: Any,
    extra: st.DataObject,
    bound: int,
    budget: int,
    bits: int,
) -> None:
    rows, options = data
    release = city(rows, **options)
    scoped = options["violations"].get("parents") is GROUPED
    written = extra.draw(st.lists(wide(scoped), min_size=1, max_size=6))
    result = _resolved(run, doc, release, written)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(compiler, "JOINED_OPERANDS", bound)
        patch.setattr(compiler, "JOIN_BUDGET", budget)
        patch.setattr(compiler, "MARK_BITS", bits)
        for name, cohort in result.resolution.cohorts.items():
            _agrees(sql(cohort), result.results[name])


SEEN: list[tuple[str, str]] = []
CTES: list[Any] = []
MERGED: dict[str, Any] = {}


def _probe_class(base: type) -> type:
    class Probe(base):  # type: ignore[misc, valid-type]
        def combine(self, kind: Any, relations: Any, table: str) -> str:
            for relation in relations:
                SEEN.append((relation, self.base(table).name))
            return super().combine(kind, relations, table)

        def with_ctes(self, select: Any, ctes: Any) -> Any:
            for cte in ctes:
                MERGED[cte.alias] = cte
            CTES[:] = [list(MERGED.values())]
            return super().with_ctes(select, ctes)

    return Probe


def nulls(ctes: Any, relation: str) -> str:
    """SQL for the NULL cells of a relation's every column (``rid``, ``v``, ``r`` and the flag
    words): none may be, which is what lets ``joined`` read reasons and words as they are."""
    [cte] = [one for one in ctes if one.alias == relation]
    names = [column.alias_or_name for column in cte.this.expressions]
    assert {"rid", "v", "r"} <= set(names), names
    return " + ".join(f'(SELECT count(*) - count("{name}") FROM {relation})' for name in names)


def _check(sessions: Any, paths: Any, parameters: Any) -> None:
    """Each operand a combinator was given: one row for each row of its table's base relation, no
    ``rid`` twice, none missing, no NULL cell."""
    assert SEEN, "the statement holds no combinator"
    assert CTES
    ctes = CTES[0]
    defined = {cte.alias for cte in ctes}
    parts = []
    for relation, base in dict.fromkeys(SEEN):
        assert relation in defined
        assert base in defined
        parts.append(
            f"SELECT (SELECT count(*) FROM {relation}) - (SELECT count(*) FROM {base}) AS extra, "
            f"(SELECT count(*) - count(DISTINCT rid) FROM {relation}) AS dup, "
            f"(SELECT count(*) FROM {base} b WHERE NOT EXISTS "
            f"(SELECT 1 FROM {relation} r WHERE r.rid = b.rid)) AS missing, "
            f"({nulls(ctes, relation)}) AS nulls"
        )
    body = parse_one(" UNION ALL ".join(parts), dialect="duckdb")
    body.set("with_", exp.With(expressions=[cte.copy() for cte in ctes]))
    [(_, rows)] = sessions.run(paths, [(body.sql(dialect="duckdb"), parameters)])
    assert all(row == (0, 0, 0, 0) for row in rows), rows


@EXAMPLES
@pytest.mark.usefixtures("grouped_path")
@given(data=city_data(), extra=st.data())
def test_every_operand_of_a_combinator_has_one_row_for_each_row_of_its_table(
    run: Any, city: Any, doc: Any, sessions: Any, tmp_path_factory: Any, data: Any, extra: Any
) -> None:
    rows, options = data
    release = city(rows, **options)
    scoped = options["violations"].get("parents") is GROUPED
    strategy = wide(scoped, 16) if extra.draw(st.booleans()) else clauses(scoped)
    written = extra.draw(st.lists(strategy, min_size=1, max_size=4))
    result = _resolved(run, doc, release, written)
    directory = tmp_path_factory.mktemp("operands")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(compiler, "_Compiler", _probe_class(compiler._Compiler))
        for cohort in result.resolution.cohorts.values():
            SEEN.clear()
            MERGED.clear()
            CTES.clear()
            compiled = compile_cohort(cohort, release_blobs(cohort.release, directory))
            if SEEN:
                _check(sessions, compiled.paths, compiled.parameters)


@FEWER
@pytest.mark.usefixtures("grouped_path")
@given(data=city_data(), extra=st.data())
def test_every_operand_in_a_materialisation_has_one_row_for_each_row_of_its_table(
    city: Any,
    doc: Any,
    variables_of: Any,
    sessions: Any,
    tmp_path_factory: Any,
    data: Any,
    extra: Any,
) -> None:
    rows, options = data
    release = city(rows, **options)
    scoped = options["violations"].get("parents") is GROUPED
    written = {
        f"c{index}": extra.draw(st.lists(clauses(scoped, 3), min_size=0, max_size=2))
        for index in range(extra.draw(st.integers(min_value=1, max_value=2)))
    }
    chosen = extra.draw(st.lists(variables(scoped), min_size=1, max_size=3))
    resolution = variables_of(doc(written), release, chosen)
    limits = {refusal.limit.name for refusal in resolution.refusals if refusal.limit}
    assume(not limits & {"clause_depth", "leaves_per_cohort"})
    assert resolution.refusals == [], resolution.refusals
    cohorts = [resolution.cohorts[name] for name in written]
    found = [resolution.variables[f"0/{index}"] for index in range(len(chosen))]
    directory = tmp_path_factory.mktemp("operands")
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(compiler, "_Compiler", _probe_class(compiler._Compiler))
        SEEN.clear()
        MERGED.clear()
        CTES.clear()
        compiled = compile_materialised(cohorts, found, release_blobs(release, directory))
        if SEEN:
            _check(sessions, compiled.paths, compiled.parameters)
