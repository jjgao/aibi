"""A ledger: the non-biomedical dataset of a declared assumption (SPEC P8, §5.4, D450), imported
by a test-only pack, ``ledger``, which infers ``assumed`` as a pack's importer would.

Accounts, their invoices, and a grouped coverage of the invoices: an account is assigned to an
audit plan (``audits``), and each plan lists the channels it audits (``plans``), so an invoice's
account is closed for the channels its plan lists (§6.5). An invoice's ``paid`` is a category whose
raw cells the test gives (``Ledger.paid``); the pack declares on it the assumption, missing codes
and permissible values the test gives, each ``imported`` with its inference, and a record filter on
it in the coverage, which lists ``no`` and ``yes``. ``paid_flag`` is derived from ``paid`` (an
operator's ``put`` in the core's world; the pack declares it here, as curation would), and, with
``chain``, ``paid_label`` from ``paid_flag``.

``write`` gives the source (``ledger.json``) for ``World.publish`` / ``reimport_dataset``; the
importer reads it back. A library, as ``tests.core.catalog.world`` is.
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

BY = "importer:ledger@1.0.0"
ASSUMED: dict[str, JsonValue] = {"value": "no", "tokens": ["", "n.a."]}
ACCOUNTS = 6
_DESCRIPTORS: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)
PAID = ("yes", "no", "", "n.a.", "yes", "NA", "no", "", "yes", "n.a.", "no", "yes")
"""Twelve invoices: 3 ``no``, 4 ``yes``, 2 blank, 2 ``n.a.``, 1 ``NA`` (a missing code)."""


@dataclass(frozen=True)
class Ledger:
    paid: Sequence[str] = PAID
    assumed: Mapping[str, JsonValue] | None = field(default_factory=lambda: dict(ASSUMED))
    missing_codes: Mapping[str, str] | None = field(default_factory=lambda: {"NA": "UNKNOWN"})
    permissible: Sequence[str] | None = ("no", "yes")
    record_filter: Sequence[str] | None = ("no", "yes")
    derived: bool = True
    drop: Sequence[str] = ()
    """Accounts left out, with their invoices and audits (a re-import before an erasure)."""
    status: str = "imported"
    """The status the importer gives ``assumed`` (``imported``, ``imported_default`` or
    ``proposed``)."""
    datatype: str = "category"
    identifier: bool = False
    """``paid``'s datatype, and whether the importer declares it an identifier."""
    chain: bool = False
    """Whether ``paid_label`` is declared too, derived from ``paid_flag``: two derivation hops
    from ``paid``."""

    def write(self) -> dict[str, bytes]:
        given = {
            "paid": list(self.paid),
            "assumed": None if self.assumed is None else dict(self.assumed),
            "missing_codes": None if self.missing_codes is None else dict(self.missing_codes),
            "permissible": None if self.permissible is None else list(self.permissible),
            "record_filter": None if self.record_filter is None else list(self.record_filter),
            "derived": self.derived,
            "drop": list(self.drop),
            "status": self.status,
            "datatype": self.datatype,
            "identifier": self.identifier,
            "chain": self.chain,
        }
        return {"ledger.json": json.dumps(given).encode()}

    def substituted(self) -> "Ledger":
        """The same ledger with its assumed tokens written as the value, and no assumption: the
        metamorphic twin (D450)."""
        if self.assumed is None:
            return self
        tokens = set(self.assumed["tokens"])  # type: ignore[arg-type]
        value = str(self.assumed["value"])
        return Ledger(
            [value if cell in tokens else cell for cell in self.paid],
            None,
            self.missing_codes,
            self.permissible,
            self.record_filter,
            self.derived,
            self.drop,
            self.status,
            self.datatype,
            self.identifier,
            self.chain,
        )


def _csv(rows: Sequence[Sequence[str]]) -> bytes:
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue().encode()


def _declared(
    kind: str,
    id: str,
    fields: Mapping[str, JsonValue],
    at: str,
    statuses: Mapping[str, str] | None = None,
) -> Descriptor:
    entry: dict[str, JsonValue] = {"status": "imported", "by": BY, "at": at}
    curation: dict[str, JsonValue] = {"/label": dict(entry)}
    for name, value in fields.items():
        status = (statuses or {}).get(name, "imported")
        curation[f"/fields/{name}"] = {**entry, "status": status, "inferred": value}
    written = {
        "kind": kind,
        "id": id,
        "version": 1,
        "label": id,
        "fields": dict(fields),
        "curation": curation,
    }
    return _DESCRIPTORS.validate_python(written)


TABLES: dict[str, tuple[list[str], list[str] | None, str]] = {
    "accounts": (["account_id", "tier"], ["account_id"], "entity"),
    "invoices": (["invoice_id", "account_id", "channel", "paid"], ["invoice_id"], "event"),
    "audits": (["acct", "plan"], None, "coverage"),
    "plans": (["plan", "channel", "every"], None, "coverage"),
}
DATATYPES = {"tier": "category", "channel": "category", "every": "boolean"}


def rows(paid: Sequence[str], drop: Sequence[str] = ()) -> dict[str, list[list[str]]]:
    found = {
        "accounts": [[f"a{n}", ("gold", "silver")[n % 2]] for n in range(1, ACCOUNTS + 1)],
        "invoices": [
            [f"i{n:02d}", f"a{1 + n % ACCOUNTS}", ("web", "post")[n % 2], cell]
            for n, cell in enumerate(paid)
        ],
        "audits": [["a1", "p1"], ["a2", "p1"], ["a3", "p1"], ["a4", "p2"], ["a5", "p2"]],
        "plans": [["p1", "web", "false"], ["p1", "post", "false"], ["p2", "web", "false"]],
    }
    gone = set(drop)
    return {
        "accounts": [row for row in found["accounts"] if row[0] not in gone],
        "invoices": [row for row in found["invoices"] if row[1] not in gone],
        "audits": [row for row in found["audits"] if row[0] not in gone],
        "plans": found["plans"],
    }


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


class LedgerImporter:
    def import_source(self, source: ConfinedPath, options: ImportOptions) -> ImportResult:
        [entry] = [e for e in options.reader.files(source) if e.name == "ledger.json"]
        assert entry.path is not None
        given: dict[str, Any] = json.loads(
            options.reader.read(entry.path, options.limits.import_bytes)
        )
        at = options.at
        descriptors = [_declared("dataset", "dataset", {"name": "Ledger"}, at)]
        sources: dict[str, TextSource] = {}
        layouts: dict[str, Layout] = {}
        for table, (columns, key, role) in TABLES.items():
            fields: dict[str, JsonValue] = {"role": role, "source": _source(table)}
            if key is not None:
                fields["primary_key"] = list(key)
            descriptors.append(_declared("table", table, fields, at))
            for column in columns:
                found: dict[str, JsonValue] = {"datatype": DATATYPES.get(column, "string")}
                if (table, column) == ("invoices", "paid"):
                    found["datatype"] = given.get("datatype", "category")
                    if given.get("identifier"):
                        found["identifier"] = True
                    if given["permissible"] is not None:
                        found["permissible_values"] = {
                            "values": [{"value": value} for value in given["permissible"]]
                        }
                    if given["missing_codes"] is not None:
                        found["missing_codes"] = given["missing_codes"]
                    if given["assumed"] is not None:
                        found["assumed"] = given["assumed"]
                statuses = {"assumed": given.get("status", "imported")}
                descriptors.append(_declared("column", f"{table}.{column}", found, at, statuses))
            sources[table] = TextSource(
                _csv([columns, *rows(given["paid"], given.get("drop", ()))[table]])
            )
            layouts[table] = Layout(table, tuple((c, c) for c in columns))
        if given["derived"]:
            mapping = {"no": "false", "yes": "true"}
            derived = {"op": "value_map", "input": "paid", "map": mapping}
            descriptors.append(
                _declared(
                    "column",
                    "invoices.paid_flag",
                    {"datatype": "category", "derived": derived},
                    at,
                )
            )
        if given.get("chain"):
            mapping = {"false": "open", "true": "closed"}
            chained = {"op": "value_map", "input": "paid_flag", "map": mapping}
            descriptors.append(
                _declared(
                    "column",
                    "invoices.paid_label",
                    {"datatype": "category", "derived": chained},
                    at,
                )
            )
        relationship = {
            "child_table": "invoices",
            "child_columns": ["account_id"],
            "parent_table": "accounts",
            "parent_columns": ["account_id"],
            "cardinality": "many-to-one",
        }
        descriptors.append(_declared("relationship", "rel:invoices.account_id", relationship, at))
        coverage: dict[str, JsonValue] = {
            "relationship": "rel:invoices.account_id",
            "parents": {
                "assignment": {
                    "table": "audits",
                    "parent_columns": {"acct": "account_id"},
                    "group_column": "plan",
                },
                "groups": {
                    "table": "plans",
                    "group_column": "plan",
                    "scope_columns": {"channel": "channel"},
                    "covers_all_column": "every",
                },
            },
        }
        if given["record_filter"] is not None:
            coverage["record_filter"] = {"paid": given["record_filter"]}
        descriptors.append(_declared("coverage", "cov:invoices.account_id", coverage, at))
        return ImportResult(sources, layouts, descriptors)


PACK = Pack(
    manifest=PackManifest(id="ledger", version="1.0.0", results_version=1, requires_core=">=0.0.1"),
    importer=LedgerImporter(),
)
REGISTRY = PackRegistry([PACK], core_version=aibi.__version__)
