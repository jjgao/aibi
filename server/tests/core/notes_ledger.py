"""A ledger whose invoices are withheld under *k*: the non-biomedical world of the queue's class
test (SPEC D451, D453), imported by a test-only pack, ``notesledger``, an extended copy of
``tests.core.ledger``'s.

Accounts, their invoices (flagged ``withhold_under_k`` by the pack, as a pack declares it), and a
grouped coverage of the invoices: an account is assigned to an audit plan (``audits``), and each
plan lists the channels it audits (``plans``). The invoices also carry an ``integer`` amount (a
cell that does not parse makes an ``unparsed`` note), days to settle and an outcome, an endpoint
over them (a negative time makes an ``invalid_endpoint_rows`` gap), and a ``paid`` category that
declares an assumption (an ``assumed`` note, written whatever its total). A channel no plan lists,
or an account no plan audits, makes an ``outside_coverage`` gap. The pack's key of the invoices is
written with the status the test gives (``proposed``: duplicate ids drop it, a ``dropped`` note),
and the pack writes one note of each kind an importer may (``not_proposed``, ``renamed``,
``skipped_source``, the last two counted, so that each has a reference after any hole), fixed,
and, as the mutant of a pack that breaks D451's duty, a
``not_proposed`` note only when some invoice's amount does not parse (``noisy``).

Only the invoices' rows vary from world to world (``Ledger.invoices``); every other byte, the
descriptors included, is the same, so whatever two worlds are served differently is the rows'.
``write`` gives the source (``ledger.json``) for ``World.publish`` / ``World.reimport``.
"""

import csv
import io
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import JsonValue, TypeAdapter

import aibi
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.output import text
from aibi.core.schema.pack_api import (
    ConfinedPath,
    ImportNote,
    ImportOptions,
    ImportResult,
    Pack,
    PackManifest,
    PackRegistry,
)
from aibi.core.store.build import Layout
from aibi.core.store.sources import TextSource

BY = "importer:notesledger@1.0.0"
_DESCRIPTORS: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)

Invoice = tuple[str, str, str, str, str, str, str]
"""An invoice's id, account, channel, ``paid``, amount, days to settle and outcome, as text."""


def invoice(
    n: int,
    *,
    account: str = "",
    channel: str = "web",
    paid: str = "yes",
    amount: str = "",
    days: str = "",
    outcome: str = "settled",
    id: str = "",
) -> Invoice:
    """The ``n``-th invoice: of account ``a1`` to ``a3`` (all audited by a plan that lists
    ``web`` and ``post``), an amount and days that parse, unless given."""
    return (
        id or f"i{n:02d}",
        account or f"a{1 + n % 3}",
        channel,
        paid,
        amount or str(10 + n),
        days or str(1 + n % 9),
        outcome,
    )


@dataclass(frozen=True)
class Ledger:
    invoices: Sequence[Invoice] = ()
    flag: bool = True
    """Whether the pack flags the invoices (``False``: the control)."""
    key_status: str = "imported"
    """The status of the invoices' ``primary_key`` (``proposed``: the gate may drop it)."""
    noisy: bool = False
    """Whether the pack writes a note whose existence the invoices' rows decide (the mutant of
    a pack that breaks D451's duty)."""
    notes: bool = True
    """Whether the pack writes its fixed notes (one of each kind an importer may)."""

    def write(self) -> dict[str, bytes]:
        given = {
            "invoices": [list(row) for row in self.invoices],
            "flag": self.flag,
            "key_status": self.key_status,
            "noisy": self.noisy,
            "notes": self.notes,
        }
        return {"ledger.json": json.dumps(given).encode()}


def _csv(rows: Sequence[Sequence[str]]) -> bytes:
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue().encode()


def _declared(
    kind: str,
    id: str,
    fields: dict[str, JsonValue],
    at: str,
    statuses: dict[str, str] | None = None,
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


COLUMNS = ["invoice_id", "account_id", "channel", "paid", "amount", "days", "outcome"]
TABLES: dict[str, tuple[list[str], list[str] | None, str]] = {
    "accounts": (["account_id", "tier"], ["account_id"], "entity"),
    "invoices": (COLUMNS, ["invoice_id"], "event"),
    "audits": (["acct", "plan"], None, "coverage"),
    "plans": (["plan", "channel", "every"], None, "coverage"),
}
DATATYPES = {
    "tier": "category",
    "channel": "category",
    "every": "boolean",
    "paid": "category",
    "amount": "integer",
    "days": "time_offset",
    "outcome": "category",
}
FIXED: dict[str, list[list[str]]] = {
    "accounts": [[f"a{n}", ("gold", "silver")[n % 2]] for n in range(1, 7)],
    "audits": [["a1", "p1"], ["a2", "p1"], ["a3", "p1"], ["a4", "p2"]],
    "plans": [["p1", "web", "false"], ["p1", "post", "false"], ["p2", "web", "false"]],
}
"""The tables whose rows no world changes: accounts ``a5`` and ``a6`` are audited by no plan, and
plan ``p2`` lists ``web`` alone."""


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


class NotesLedgerImporter:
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
        rows = {**FIXED, "invoices": given["invoices"]}
        for table, (columns, key, role) in TABLES.items():
            fields: dict[str, JsonValue] = {"role": role, "source": _source(table)}
            statuses: dict[str, str] = {}
            if key is not None:
                fields["primary_key"] = list(key)
            if table == "invoices":
                statuses["primary_key"] = given["key_status"]
                if given["flag"]:
                    fields["withhold_under_k"] = True
            descriptors.append(_declared("table", table, fields, at, statuses))
            for column in columns:
                found: dict[str, JsonValue] = {"datatype": DATATYPES.get(column, "string")}
                if (table, column) == ("invoices", "paid"):
                    found["assumed"] = {"value": "no", "tokens": [""]}
                if (table, column) == ("invoices", "days"):
                    found["units"] = "d"
                descriptors.append(_declared("column", f"{table}.{column}", found, at))
            sources[table] = TextSource(_csv([columns, *rows[table]]))
            layouts[table] = Layout(table, tuple((c, c) for c in columns))
        relationship: dict[str, JsonValue] = {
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
        descriptors.append(_declared("coverage", "cov:invoices.account_id", coverage, at))
        endpoint: dict[str, JsonValue] = {
            "table": "invoices",
            "time_column": "days",
            "status_column": "outcome",
            "event_coding": {"event": ["settled"], "censored": ["open"]},
            "entry": "at_origin",
        }
        descriptors.append(_declared("endpoint", "ep:settle", endpoint, at))
        notes: list[ImportNote] = []
        if given["notes"]:
            notes += [
                ImportNote("not_proposed", "accounts.tier", [text("Nothing proposed")]),
                ImportNote("renamed", "accounts", [text("A name was changed")], count=2),
                ImportNote("skipped_source", None, [text("A source was skipped")], count=1),
            ]
        if given["noisy"]:
            bad = sum(1 for row in given["invoices"] if not row[4].lstrip("-").isdigit())
            if bad:
                notes.append(ImportNote("not_proposed", None, [text("odd amounts")], count=bad))
        return ImportResult(sources, layouts, descriptors, notes)


PACK = Pack(
    manifest=PackManifest(
        id="notesledger", version="1.0.0", results_version=1, requires_core=">=0.0.1"
    ),
    importer=NotesLedgerImporter(),
)
REGISTRY = PackRegistry([PACK], core_version=aibi.__version__)

__all__ = ["PACK", "REGISTRY", "Invoice", "Ledger", "invoice"]
