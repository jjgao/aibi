"""What the analyses say of the columns of a published release under a smallest count (SPEC D485),
found by asking ``run_analysis`` for each: every column, for every table as the unit, over a
shortest path there, in the forms of §9.2 that give a value: as it is where each unit has one, and
else by ``each`` and by ``max``, with a ``where`` on the scope columns of the last step's coverage
where it has them. (``min`` and ``mean`` are refused where ``max`` is of the numbers here, and
``count: "rows"`` under every smallest count, D379.) It reads no rule of the resolver's.

The rows are one a table: what is refused here is refused by the descriptors, whatever the rows
(``distribution.withheld_under_k``)."""

import itertools
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from tests.core.store.desk import ADA
from tests.core.store.test_disclosure_steps import PARSE

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine import build
from aibi.core.schema.descriptors import ColumnDescriptor, Descriptor
from aibi.core.store.build import Layout
from aibi.core.store.sources import TextSource
from aibi.core.store.store import Store

FIRST = {"integer": "0", "time_offset": "0", "date": "2024-01-01", "boolean": "true"}
"""A table's one row, by datatype: a value that every list of ``test_naming_links`` has."""
Ask = dict[str, Any]
EACH: Ask = {"each": "category"}
FORMS: Sequence[Ask] = ({}, EACH, {"aggregate": "max"})
ASKED = "/views/0/params/columns/0"
"""Where a document has the one variable that it asks for."""
SYNTAX = {"format": "delimited", "delimiter": ";"}
ORDER = {"values": [{"value": "v0"}, {"value": "v1"}], "ordered": True}


def line(ways: Sequence[str], scoped: int | None = None) -> tuple[list[Descriptor], list[Ask]]:
    """Tables ``t0``, ``t1`` and so on, each joined to the next by a step ``up`` or ``down``, and
    the path along them: ``t0`` alone has a key. The coverage of the step at ``scoped`` has a scope
    column."""
    made: list[Descriptor] = [build.dataset()]
    path: list[Ask] = []
    for n in range(len(ways) + 1):
        made += [
            build.table(f"t{n}", None if n else ["k"]),
            build.column(f"t{n}.k", "string"),
            build.column(f"t{n}.p", "string"),
            build.column(f"t{n}.s", "category"),
            build.column(f"t{n}.n", "integer"),
            build.column(f"t{n}.o", "category", permissible_values=ORDER),
            build.column(f"t{n}.l", "list<category>", list_syntax=SYNTAX),
        ]
    for n, way in enumerate(ways):
        child, parent = (n + 1, n) if way == "down" else (n, n + 1)
        made.append(build.relationship(f"t{child}", ["p"], f"t{parent}", ["k"], role=f"r{n}"))
        path.append({"rel": f"rel:t{child}.r{n}", "dir": way})
        if n == scoped:
            listed = {"table": "asked", "parent_columns": {"p": "k"}, "scope_columns": {"s": "s"}}
            made += [
                build.table("asked", ["p", "s"], role="coverage"),
                build.column("asked.p", "string"),
                build.column("asked.s", "category"),
                build.coverage(path[-1]["rel"], listed),
            ]
    return made, path


def scope_of(descriptors: Sequence[Descriptor], link: str) -> list[Ask]:
    """The conditions that list a value of each scope column of a relationship's coverage: none
    where it has no scope columns."""
    for found in descriptors:
        if found.kind == "coverage" and found.fields.relationship == link:
            columns = getattr(found.fields.parents, "scope_columns", None) or {}
            child = link.removeprefix("rel:").split(".")[0]
            return [
                {"kind": "value", "column": f"{child}.{name}", "values": ["v0"]}
                for name in columns.values()
            ]
    return []


def publish(store: Store, name: str, descriptors: Sequence[Descriptor]) -> None:
    """The descriptors as the dataset ``name``, with one row a table."""
    columns: dict[str, list[ColumnDescriptor]] = {}
    made: list[Descriptor] = []
    for found in descriptors:
        if found.kind == "column" and found.fields.derived is None:
            columns.setdefault(found.id.split(".")[0], []).append(found)
        if found.kind == "table":
            source = {"kind": "file", "name": found.id, "original_name": "t.csv", "parse": PARSE}
            more: dict[str, Any] = {"role": found.fields.role}
            more |= {"withhold_under_k": True} if found.fields.withhold_under_k else {}
            found = build.table(found.id, found.fields.primary_key, source=source, **more)
        made.append(found)
    texts: dict[str, TextSource] = {}
    layouts: dict[str, Layout] = {}
    for table, given in columns.items():
        names = [found.id.split(".")[1] for found in given]
        row = [FIRST.get(found.fields.datatype or "", "v0") for found in given]
        texts[table] = TextSource(f"{','.join(names)}\n{','.join(row)}\n".encode())
        layouts[table] = Layout(table, tuple((one, one) for one in names))
    with store.pin() as pin:
        built = store.import_release(pin, name, made, texts, layouts)
        store.publish(name, built.manifest.hash, ADA)


def _paths(descriptors: Sequence[Descriptor], unit: str) -> dict[str, list[Ask]]:
    """The tables that ``unit`` reaches, each with a shortest path to it: by up steps alone where
    those reach it, since a column has one value for the unit over those."""
    links = [found for found in descriptors if found.kind == "relationship"]
    paths: dict[str, list[Ask]] = {unit: []}
    for ways in (("up",), ("up", "down")):
        pending = [*paths]
        for at in pending:
            for link, way in itertools.product(links, ways):
                ends = (link.fields.child_table, link.fields.parent_table)
                start, end = ends if way == "up" else ends[::-1]
                if start == at and end not in paths:
                    paths[end] = [*paths[at], {"rel": link.id, "dir": way}]
                    pending.append(end)
    return paths


@dataclass(frozen=True)
class Answers:
    """What ``run_analysis`` says of a release's columns, by id. One that no form over the paths
    asked reaches (its table is no unit's, its step's scope is open) is in none of the three."""

    withheld: frozenset[str]
    """Refused for what the values tell: ``WITHHELD_UNDER_K`` (D484) or ``ROW_IDS_NOT_ALLOWED`` at
    the variable's ``column``."""
    bounded: frozenset[str]
    """Refused at ``each`` alone, for the rows that a unit reaches (D383)."""
    read: frozenset[str]
    """Answered."""


def answers(catalog: Catalog, name: str, descriptors: Sequence[Descriptor]) -> Answers:
    """What is said of each column of the published ``descriptors``."""
    columns: dict[str, list[ColumnDescriptor]] = {}
    for found in descriptors:
        if found.kind == "column":
            columns.setdefault(found.id.split(".")[0], []).append(found)
    said: dict[str, str] = {}
    for unit in (found.id for found in descriptors if found.kind == "table"):
        for table, path in _paths(descriptors, unit).items():
            for column, form in itertools.product(columns.get(table, ()), FORMS):
                if said.get(column.id) in ("withheld", "read") or not _gives(column, path, form):
                    continue
                asked = {"column": column.id, **({"via": path} if path else {}), **form}
                if "aggregate" in form and path and path[-1]["dir"] == "down":
                    where = scope_of(descriptors, path[-1]["rel"])
                    asked |= {"where": where} if where else {}
                if form != EACH and column.fields.datatype in ("integer", "time_offset"):
                    asked["bins"] = [0, 1]
                if (one := _said(catalog, name, unit, asked)) is not None:
                    said[column.id] = one
    return Answers(
        *(
            frozenset(column for column, one in said.items() if one == what)
            for what in ("withheld", "bounded", "read")
        )
    )


def _gives(column: ColumnDescriptor, path: Sequence[Ask], form: Ask) -> bool:
    """Whether the form gives values of the column over the path, by §9.2."""
    if column.fields.datatype == "list<category>":
        return form == EACH
    return (form == {}) == all(step["dir"] == "up" for step in path)


def _said(catalog: Catalog, name: str, unit: str, asked: Ask) -> str | None:
    view = {
        "analysis": "summary.distribution",
        "cohorts": ["every"],
        "params": {"columns": [asked]},
    }
    document = {
        "aibi": "1",
        "dataset": name,
        "unit": unit,
        "cohorts": {"every": {"all": []}},
        "views": [view],
    }
    body = json.dumps({"document": document}).encode()
    found = call(catalog, BY_NAME["run_analysis"], body)
    if not isinstance(found, list):
        return "read"
    # The whole path: a column in a ``where`` is refused at ``column`` too, and is another one.
    refused = {(str(one.code), one.path) for one in found}
    if refused & {
        (code, f"{ASKED}/column") for code in ("WITHHELD_UNDER_K", "ROW_IDS_NOT_ALLOWED")
    }:
        return "withheld"
    return "bounded" if ("WITHHELD_UNDER_K", f"{ASKED}/each") in refused else None
