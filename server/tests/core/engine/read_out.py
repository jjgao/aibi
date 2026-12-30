"""The columns whose values the analyses read out of a published release under a smallest count
(SPEC D485), found by asking ``run_analysis`` for each: every column, for every table as the unit,
over a shortest path there, in the forms of §9.2 that give a value: as it is where each
unit has one, and else by ``each`` and by ``max``. (``min`` and ``mean`` are refused where ``max``
is of the numbers here, and ``count: "rows"`` under every smallest count, D379.) It reads no rule
of the resolver's: a column is read out where some form of it is answered.

The rows are one a table, which every release of ``test_naming_links`` takes: what is refused here
is refused by the descriptors, whatever the rows (``distribution.withheld_under_k``)."""

import itertools
import json
from collections.abc import Sequence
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

FIRST = {"integer": "0", "date": "2024-01-01", "boolean": "true"}
"""A table's one row, by datatype: a value that every list of ``test_naming_links`` has."""
Ask = dict[str, Any]
EACH: Ask = {"each": "category"}
FORMS: Sequence[Ask] = ({}, EACH, {"aggregate": "max"})


def publish(store: Store, name: str, descriptors: Sequence[Descriptor]) -> None:
    """The descriptors as the dataset ``name``, with one row a table."""
    columns: dict[str, list[ColumnDescriptor]] = {}
    made: list[Descriptor] = []
    for found in descriptors:
        if found.kind == "column" and found.fields.derived is None:
            columns.setdefault(found.id.split(".")[0], []).append(found)
        if found.kind == "table":
            source = {"kind": "file", "name": found.id, "original_name": "t.csv", "parse": PARSE}
            more: dict[str, Any] = (
                {"withhold_under_k": True} if found.fields.withhold_under_k else {}
            )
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


def read_out(catalog: Catalog, name: str, descriptors: Sequence[Descriptor]) -> set[str]:
    """The columns of the published ``descriptors`` of which some form is answered."""
    columns: dict[str, list[ColumnDescriptor]] = {}
    for found in descriptors:
        if found.kind == "column":
            columns.setdefault(found.id.split(".")[0], []).append(found)
    read: set[str] = set()
    for unit in (found.id for found in descriptors if found.kind == "table"):
        for table, path in _paths(descriptors, unit).items():
            for column, form in itertools.product(columns.get(table, ()), FORMS):
                if column.id not in read and _gives(column, path, form):
                    asked = {"column": column.id, **({"via": path} if path else {}), **form}
                    read |= {column.id} if _answered(catalog, name, unit, asked) else set()
    return read


def _gives(column: ColumnDescriptor, path: Sequence[Ask], form: Ask) -> bool:
    """Whether the form gives values of the column over the path, by §9.2."""
    if column.fields.datatype == "list<category>":
        return form == EACH
    return (form == {}) == all(step["dir"] == "up" for step in path)


def _answered(catalog: Catalog, name: str, unit: str, asked: Ask) -> bool:
    document = {
        "aibi": "1",
        "dataset": name,
        "unit": unit,
        "cohorts": {"every": {"all": []}},
        "views": [
            {
                "analysis": "summary.distribution",
                "cohorts": ["every"],
                "params": {"columns": [asked]},
            }
        ],
    }
    body = json.dumps({"document": document}).encode()
    return not isinstance(call(catalog, BY_NAME["run_analysis"], body), list)
