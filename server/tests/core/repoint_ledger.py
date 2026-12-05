"""A ledger whose coverage, relationship and endpoint an operator repoints after the import: the
world of the public queue's repointing brute force (SPEC D453), imported by a test-only pack,
``repointledger``.

Every table-bearing field of a coverage (direct: ``parents.table``; grouped:
``assignment.table`` and ``groups.table``), of a relationship (its parent: its child is in its
id, as a coverage's relationship is in its) and of an endpoint (``table``) has two tables it may
name, ``T`` and ``T2``, with the same columns: ``books``/``books2`` (a direct listing of
accounts), ``audits``/``audits2`` (accounts assigned to plans), ``plans``/``plans2`` (the
channels each plan lists), ``accounts``/``accounts2`` (the invoices' parent) and
``invoices``/``invoices2`` (the endpoint's table; the invoices are the coverage's child). The
test gives which each field names (``point``), the coverage's form, which tables are flagged
``withhold_under_k`` and the rows of any table (``rows``); every other table holds its default
rows, under which nothing is outside the coverage and no endpoint row is invalid. ``VARIANTS``
gives each table two row sets of the same size, ``ok`` and ``gap``, of which ``gap`` makes a gap
note while the table is the one its field names (a listing, an assignment or a plan that leaves
an invoice outside, an invoice outside its plan's channels with a negative time; the accounts'
``gap`` changes tiers alone, since a parent's rows decide no gap).
"""

import csv
import io
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pydantic import JsonValue, TypeAdapter

import aibi
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.pack_api import (
    ConfinedPath,
    ImportOptions,
    ImportResult,
    Pack,
    PackManifest,
    PackRegistry,
)
from aibi.core.store.build import Layout
from aibi.core.store.sources import TextSource

BY = "importer:repointledger@1.0.0"
_DESCRIPTORS: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)

INVOICE_COLUMNS = ["invoice_id", "account_id", "channel", "days", "outcome"]
TABLES: dict[str, tuple[list[str], list[str] | None, str]] = {
    "accounts": (["account_id", "tier"], ["account_id"], "entity"),
    "accounts2": (["account_id", "tier"], ["account_id"], "entity"),
    "invoices": (INVOICE_COLUMNS, ["invoice_id"], "event"),
    "invoices2": (INVOICE_COLUMNS, ["invoice_id"], "event"),
    "books": (["acct", "note"], None, "coverage"),
    "books2": (["acct", "note"], None, "coverage"),
    "audits": (["acct", "plan"], None, "coverage"),
    "audits2": (["acct", "plan"], None, "coverage"),
    "plans": (["plan", "channel", "every"], None, "coverage"),
    "plans2": (["plan", "channel", "every"], None, "coverage"),
}
DATATYPES = {
    "tier": "category",
    "channel": "category",
    "every": "boolean",
    "days": "time_offset",
    "outcome": "category",
}
ACCOUNTS = [f"a{n}" for n in range(1, 7)]
INVOICES = [[f"i{n}", f"a{n}", ("web", "post")[n % 2], str(n), "settled"] for n in range(1, 7)]
VARIANTS: dict[str, dict[str, list[list[str]]]] = {
    "accounts": {
        "ok": [[a, ("gold", "silver")[n % 2]] for n, a in enumerate(ACCOUNTS)],
        "gap": [[a, "gold"] for a in ACCOUNTS],
    },
    "invoices": {
        "ok": INVOICES,
        "gap": [*INVOICES[:4], ["i5", "a5", "fax", "-3", "settled"], INVOICES[5]],
    },
    "books": {
        "ok": [[a, "x"] for a in [*ACCOUNTS, "a1"]],
        "gap": [[a, "x"] for a in ["a1", "a2", "a3", "a4", "a6", "a1", "a2"]],
    },
    "audits": {
        "ok": [[a, "p1"] for a in ACCOUNTS],
        "gap": [[a, "p2" if a == "a5" else "p1"] for a in ACCOUNTS],
    },
    "plans": {
        "ok": [["p1", "web", "false"], ["p1", "post", "false"], ["p2", "fax", "false"]],
        "gap": [["p1", "web", "false"], ["p1", "fax", "false"], ["p2", "fax", "false"]],
    },
}
"""Each table's ``ok`` and ``gap`` rows, of the same size (``T2`` shares ``T``'s)."""

POINTED = {
    "parents": ("books", "books2"),
    "assignment": ("audits", "audits2"),
    "groups": ("plans", "plans2"),
    "parent": ("accounts", "accounts2"),
    "endpoint": ("invoices", "invoices2"),
}
"""Each repointable field and the two tables it may name."""


def family(table: str) -> str:
    return table.removesuffix("2")


@dataclass(frozen=True)
class Repoint:
    form: str = "direct"
    """``direct`` (``parents``) or ``grouped`` (``assignment`` and ``groups``)."""
    point: Mapping[str, str] = field(default_factory=dict[str, str])
    """The table each field of ``POINTED`` names, its first unless given."""
    flags: Sequence[str] = ()
    rows: Mapping[str, str] = field(default_factory=dict[str, str])
    """The variant of a table's rows (``VARIANTS``), ``ok`` unless given."""
    name: str = "Repoint"
    """The dataset's name, which no surface masks: a test that damages a blob gives each history
    its own, so that no other dataset's descriptors share the blob."""

    def pointed(self) -> dict[str, str]:
        return {name: self.point.get(name, tables[0]) for name, tables in POINTED.items()}

    def write(self) -> dict[str, bytes]:
        given = {
            "form": self.form,
            "point": self.pointed(),
            "flags": sorted(self.flags),
            "rows": dict(self.rows),
            "name": self.name,
        }
        return {"ledger.json": json.dumps(given).encode()}


def coverage(form: str, point: Mapping[str, str]) -> dict[str, JsonValue]:
    """The coverage's fields for ``form`` and the tables ``point`` names."""
    if form == "direct":
        parents: dict[str, JsonValue] = {
            "table": point["parents"],
            "parent_columns": {"acct": "account_id"},
        }
    else:
        parents = {
            "assignment": {
                "table": point["assignment"],
                "parent_columns": {"acct": "account_id"},
                "group_column": "plan",
            },
            "groups": {
                "table": point["groups"],
                "group_column": "plan",
                "scope_columns": {"channel": "channel"},
                "covers_all_column": "every",
            },
        }
    return {"relationship": "rel:invoices.account_id", "parents": parents}


def relationship(point: Mapping[str, str]) -> dict[str, JsonValue]:
    return {
        "child_table": "invoices",
        "child_columns": ["account_id"],
        "parent_table": point["parent"],
        "parent_columns": ["account_id"],
        "cardinality": "many-to-one",
    }


def endpoint(point: Mapping[str, str]) -> dict[str, JsonValue]:
    return {
        "table": point["endpoint"],
        "time_column": "days",
        "status_column": "outcome",
        "event_coding": {"event": ["settled"], "censored": ["open"]},
        "entry": "at_origin",
    }


def put(kind: str, id: str, fields: dict[str, JsonValue]) -> dict[str, Any]:
    """The operator's edit that puts the descriptor with ``fields``."""
    return {"op": "put", "descriptor": {"kind": kind, "id": id, "label": id, "fields": fields}}


def repointed(form: str, point: Mapping[str, str], name: str) -> dict[str, Any]:
    """The operator's edit that makes ``name`` (a field of ``POINTED``) name ``point[name]``."""
    if name in ("parents", "assignment", "groups"):
        return put("coverage", "cov:invoices.account_id", coverage(form, point))
    if name == "parent":
        return put("relationship", "rel:invoices.account_id", relationship(point))
    return put("endpoint", "ep:settle", endpoint(point))


def _csv(rows: Sequence[Sequence[str]]) -> bytes:
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue().encode()


def _declared(kind: str, id: str, fields: dict[str, JsonValue], at: str) -> Descriptor:
    entry: dict[str, JsonValue] = {"status": "imported", "by": BY, "at": at}
    curation: dict[str, JsonValue] = {"/label": dict(entry)}
    for name, value in fields.items():
        curation[f"/fields/{name}"] = {**entry, "inferred": value}
    written = {
        "kind": kind,
        "id": id,
        "version": 1,
        "label": id,
        "fields": dict(fields),
        "curation": curation,
    }
    return _DESCRIPTORS.validate_python(written)


def _source(table: str) -> dict[str, JsonValue]:
    parse: dict[str, JsonValue] = {
        "format": "csv",
        "delimiter": ",",
        "quote": '"',
        "header_row": 0,
        "skip_rows": 0,
        "encoding": "utf-8",
    }
    return {"kind": "file", "name": table, "original_name": f"{table}.csv", "parse": parse}


class RepointLedgerImporter:
    def import_source(self, source: ConfinedPath, options: ImportOptions) -> ImportResult:
        [entry] = [e for e in options.reader.files(source) if e.name == "ledger.json"]
        assert entry.path is not None
        given: dict[str, Any] = json.loads(
            options.reader.read(entry.path, options.limits.import_bytes)
        )
        at = options.at
        point: dict[str, str] = given["point"]
        descriptors = [_declared("dataset", "dataset", {"name": given["name"]}, at)]
        sources: dict[str, TextSource] = {}
        layouts: dict[str, Layout] = {}
        for table, (columns, key, role) in TABLES.items():
            fields: dict[str, JsonValue] = {"role": role, "source": _source(table)}
            if key is not None:
                fields["primary_key"] = list(key)
            if table in given["flags"]:
                fields["withhold_under_k"] = True
            descriptors.append(_declared("table", table, fields, at))
            for column in columns:
                found: dict[str, JsonValue] = {"datatype": DATATYPES.get(column, "string")}
                if column == "days":
                    found["units"] = "d"
                descriptors.append(_declared("column", f"{table}.{column}", found, at))
            rows = VARIANTS[family(table)][given["rows"].get(table, "ok")]
            sources[table] = TextSource(_csv([columns, *rows]))
            layouts[table] = Layout(table, tuple((c, c) for c in columns))
        descriptors.append(
            _declared("relationship", "rel:invoices.account_id", relationship(point), at)
        )
        descriptors.append(
            _declared("coverage", "cov:invoices.account_id", coverage(given["form"], point), at)
        )
        descriptors.append(_declared("endpoint", "ep:settle", endpoint(point), at))
        return ImportResult(sources, layouts, descriptors, [])


PACK = Pack(
    manifest=PackManifest(
        id="repointledger", version="1.0.0", results_version=1, requires_core=">=0.0.1"
    ),
    importer=RepointLedgerImporter(),
)
REGISTRY = PackRegistry([PACK], core_version=aibi.__version__)

__all__ = [
    "PACK",
    "POINTED",
    "REGISTRY",
    "VARIANTS",
    "Repoint",
    "coverage",
    "endpoint",
    "family",
    "relationship",
    "repointed",
]
