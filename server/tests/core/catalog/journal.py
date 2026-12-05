"""A double-entry journal: the non-biomedical dataset of a table withheld under *k* (SPEC P8,
§5.3, D451), imported by a test-only pack, ``journal``, which declares ``withhold_under_k`` on
its entries as a pack's importer would.

Each transaction is posted as ``m`` entries (a debit and a credit, and with ``m = 3`` a fee),
each copying its transaction's status, so the entries' rows and status counts are ``m`` times
the transactions': without the flag, the entries' statistics give back any transaction count
the disclosure pass hides. ``Journal.write`` gives the source (``journal.json``) for
``World.publish`` and ``reimport_dataset``; the importer reads it back. A library, as
``tests.core.catalog.world`` is.
"""

import csv
import io
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import JsonValue, TypeAdapter

import aibi
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.limits import MAX_COHORTS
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

BY = "importer:journal@1.0.0"
SIDES = ("debit", "credit", "fee")
_DESCRIPTORS: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)
TABLES: dict[str, tuple[list[str], list[str]]] = {
    "transactions": (["txn_id", "status"], ["txn_id"]),
    "entries": (["entry_id", "txn_id", "side", "status"], ["entry_id"]),
}
CATEGORIES = {"status", "side"}
SETTING_POINTER = "/fields/disclosure"
FLAG = "/fields/withhold_under_k"


@dataclass(frozen=True)
class Journal:
    statuses: Sequence[str]
    """Each transaction's status: ``open``, ``closed`` or ``""`` (no value, UNKNOWN)."""
    m: int = 2
    """The entries each transaction is posted as."""
    flag: bool | None = True
    """The ``withhold_under_k`` the importer infers on ``entries``; ``None`` infers none."""

    def rows(self) -> dict[str, list[list[str]]]:
        transactions = [[f"t{n:02d}", status] for n, status in enumerate(self.statuses)]
        entries = [
            [f"t{n:02d}-{side}", f"t{n:02d}", side, status]
            for n, status in enumerate(self.statuses)
            for side in SIDES[: self.m]
        ]
        return {"transactions": transactions, "entries": entries}

    def write(self) -> dict[str, bytes]:
        given = {"rows": self.rows(), "flag": self.flag}
        return {"journal.json": json.dumps(given).encode()}


def _csv(rows: Sequence[Sequence[str]]) -> bytes:
    out = io.StringIO()
    csv.writer(out, lineterminator="\n").writerows(rows)
    return out.getvalue().encode()


def _declared(kind: str, id: str, fields: Mapping[str, JsonValue], at: str) -> Descriptor:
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


class JournalImporter:
    def import_source(self, source: ConfinedPath, options: ImportOptions) -> ImportResult:
        [entry] = [e for e in options.reader.files(source) if e.name == "journal.json"]
        assert entry.path is not None
        given: dict[str, Any] = json.loads(
            options.reader.read(entry.path, options.limits.import_bytes)
        )
        at = options.at
        descriptors = [_declared("dataset", "dataset", {"name": "Journal"}, at)]
        sources: dict[str, TextSource] = {}
        layouts: dict[str, Layout] = {}
        for table, (columns, key) in TABLES.items():
            fields: dict[str, JsonValue] = {
                "role": "entity" if table == "transactions" else "event",
                "source": _source(table),
                "primary_key": list(key),
            }
            if table == "entries" and given["flag"] is not None:
                fields["withhold_under_k"] = given["flag"]
            descriptors.append(_declared("table", table, fields, at))
            for column in columns:
                datatype = "category" if column in CATEGORIES else "string"
                descriptors.append(
                    _declared("column", f"{table}.{column}", {"datatype": datatype}, at)
                )
            sources[table] = TextSource(_csv([columns, *given["rows"][table]]))
            layouts[table] = Layout(table, tuple((c, c) for c in columns))
        relationship = {
            "child_table": "entries",
            "child_columns": ["txn_id"],
            "parent_table": "transactions",
            "parent_columns": ["txn_id"],
            "cardinality": "many-to-one",
        }
        descriptors.append(_declared("relationship", "rel:entries.txn_id", relationship, at))
        return ImportResult(sources, layouts, descriptors)


PACK = Pack(
    manifest=PackManifest(
        id="journal", version="1.0.0", results_version=1, requires_core=">=0.0.1"
    ),
    importer=JournalImporter(),
)
REGISTRY = PackRegistry([PACK], core_version=aibi.__version__)


def setting(k: int) -> dict[str, JsonValue]:
    """The operator's edit that sets the dataset's ``min_cell_count`` to ``k``."""
    return {
        "op": "set",
        "descriptor": "dataset",
        "pointer": SETTING_POINTER,
        "value": {"min_cell_count": k, "allow_row_ids": True},
    }


def flag_edit(table: str, value: bool) -> dict[str, JsonValue]:
    """The operator's edit that sets ``withhold_under_k`` on ``table``."""
    return {"op": "set", "descriptor": table, "pointer": FLAG, "value": value}


# --- The world-level sweep (D451's brute force over the tools) ---------------------------------

STATUS = "transactions.status"
DROP = {
    "digest",
    "reference",
    "manifest",
    "at",
    "releases",
    "release",
    "dataset",
    "issuance",
    "derivation",
    "values_from",
    "label",
    "next_offset",
}
"""Members that name a release, a call or a time, never a count: left out of an observation
(ids are kept: their hashes are masked)."""
HEX = re.compile(r"[0-9a-f]{64}")
STATES = ("open", "closed", "")


def statuses_of(size: int) -> list[tuple[str, ...]]:
    """Every transaction table of ``size`` rows, by its counts of open, closed and no status."""
    found: list[tuple[str, ...]] = []
    for opened in range(size + 1):
        for closed in range(size - opened + 1):
            found.append(
                ("open",) * opened + ("closed",) * closed + ("",) * (size - opened - closed)
            )
    return found


def counts_of(statuses: Sequence[str]) -> tuple[int, ...]:
    """A journal's hidden counts: its transactions of each status (``STATES``)."""
    return tuple(sum(1 for one in statuses if one == state) for state in STATES)


def _value(column: str, value: str) -> dict[str, Any]:
    return {"kind": "value", "column": column, "values": [value]}


def _exists(value: str, **extra: Any) -> dict[str, Any]:
    return {
        "kind": "exists",
        "table": "entries",
        "where": [_value("entries.status", value)],
        **extra,
    }


def _document(
    dataset: str, unit: str, clauses: Sequence[Any], views: Sequence[Any] = ()
) -> dict[str, Any]:
    written: dict[str, Any] = {
        "aibi": "1",
        "dataset": dataset,
        "unit": unit,
        "cohorts": {"c": {"all": list(clauses)}},
    }
    if views:
        written["views"] = list(views)
    return written


def _distribution(columns: Sequence[Any]) -> list[Any]:
    return [
        {"analysis": "summary.distribution", "cohorts": ["c"], "params": {"columns": list(columns)}}
    ]


def normal(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: normal(v) for k, v in sorted(value.items()) if k not in DROP}
    if isinstance(value, list):
        return [normal(v) for v in value]
    if isinstance(value, str):
        return HEX.sub("H", value)
    return value


def observed(catalog: Any, dataset: str) -> dict[str, str]:
    """What the tools give of a published journal under the catalogue's floor, in four groups:

    - ``S``, the transactions alone: their statistics and rows, and, for each status, the
      cohorts ``X``, ``known X``, ``unknown X`` and the two-valued collapses ``all: [X, known X]``
      and ``any: [X, unknown X]`` (§8.4's Limits, D297), and their distribution;
    - ``V``, documents with the transactions as the unit that read the entries: ``exists`` (some,
      ``min_count`` 2, ``every``, a lift), a value clause through them, ``compare.existence``,
      ``summary.distribution`` of an aggregate count (with and without a ``where``) and an
      ``each`` and ``count: "rows"`` over their status;
    - ``D``, the entries' statistics, rows and search row, and the queue;
    - ``U``, documents with the entries as the unit.

    Every ``V`` output is a count of transactions, which D297 discloses per question. Without
    coverage an ``exists`` over the entries is UNKNOWN, not false, for a closed transaction, so it
    splits (n_x, 0, N - n_x): the two-valued collapse §8.4's Limits and D297 state, which ``S``
    asks of the transactions alone, so it pins nothing ``S`` does not (a pure brute force over
    D297's pass, every split of up to 12 units at *k* 2 to 6: +90, +144, +75 and +12 pins for
    *k* 2 to 5 against ``S`` without the collapses, 0 with them, with or without the flag). This
    holds of a journal without a coverage over its entries; with one, a FALSE is reachable and
    the guarantee is per unit (D451, D453: every served member is D297's pass over per-unit
    answers, independent of the flag), held by ``test_unit_answers.py``'s calibration and pure
    brute force rather than by this sweep, whose worlds have no coverage."""
    from aibi.core.catalog.tools import BY_NAME, call

    def tool(name: str, body: Any) -> Any:
        out = call(catalog, BY_NAME[name], json.dumps(body).encode())
        if isinstance(out, list):
            return normal({"refused": [r.model_dump(mode="json") for r in out]})
        return normal(out.model_dump(mode="json"))

    def counted(cohorts: Mapping[str, Sequence[Any]], unit: str = "transactions") -> Any:
        """The cohorts' counts, in documents of at most ``MAX_COHORTS`` cohorts each."""
        names = list(cohorts)
        found = []
        for start in range(0, len(names), MAX_COHORTS):
            written = {
                "aibi": "1",
                "dataset": dataset,
                "unit": unit,
                "cohorts": {
                    n: {"all": list(cohorts[n])} for n in names[start : start + MAX_COHORTS]
                },
            }
            found.append(tool("count_cohort", {"document": written}))
        return found

    def ran(views: Sequence[Any], unit: str = "transactions") -> Any:
        return tool("run_analysis", {"document": _document(dataset, unit, [], views)})

    found: dict[str, dict[str, Any]] = {"S": {}, "V": {}, "D": {}, "U": {}}
    described = tool("describe_dataset", {"dataset": dataset})
    tables = {t["id"]: t for t in described["tables"]}
    found["S"]["rows"] = tables["transactions"]["rows"]
    found["D"]["table"] = tables["entries"]
    found["D"]["caveats"] = described["caveats"]
    for name in ("status", "txn_id"):
        column = f"transactions.{name}"
        found["S"][name] = tool("describe_column", {"dataset": dataset, "column": column})
    for name in ("entry_id", "side", "status", "txn_id"):
        column = f"entries.{name}"
        found["D"][name] = tool("describe_column", {"dataset": dataset, "column": column})
    hits = tool("search_catalog", {"text": dataset})
    for hit in hits["hits"]:
        for table in hit["tables"]:
            found["D" if table["id"] == "entries" else "S"]["hit " + table["id"]] = table["rows"]
    found["D"]["queue"] = tool("curation_queue", {"dataset": dataset})
    own: dict[str, list[Any]] = {}
    through: dict[str, list[Any]] = {"any": [{"kind": "exists", "table": "entries"}]}
    views: list[Any] = []
    aggregate = {"column": "entries.entry_id", "aggregate": "count", "bins": [0, 1, 2, 3, 4]}
    for x in ("open", "closed"):
        mine = _value(STATUS, x)
        own |= {
            f"x_{x}": [mine],
            f"known_{x}": [{"known": mine}],
            f"unknown_{x}": [{"unknown": mine}],
            f"collapsed_{x}": [mine, {"known": mine}],
            f"widened_{x}": [{"any": [mine, {"unknown": mine}]}],
        }
        through |= {
            f"exists_{x}": [_exists(x)],
            f"two_{x}": [_exists(x, min_count=2)],
            f"every_{x}": [_exists(x, quantifier="every")],
            f"lifted_{x}": [_exists(x, lift="assessed")],
            f"through_{x}": [_value("entries.status", x)],
        }
        views += [
            {
                "analysis": "compare.existence",
                "cohorts": ["c"],
                "params": {"predicates": [_exists(x)]},
            },
            *_distribution([{**aggregate, "where": [_value("entries.status", x)]}]),
        ]
    found["S"]["cohorts"] = counted(own)
    found["S"]["distribution"] = ran(_distribution([{"column": STATUS}]))
    found["V"]["cohorts"] = counted(through)
    found["V"]["views"] = ran([*views, *_distribution([aggregate])])
    found["V"]["each"] = ran(_distribution([{"column": "entries.status", "each": "category"}]))
    found["V"]["rows"] = ran(_distribution([{"column": "entries.status", "count": "rows"}]))
    found["U"]["cohorts"] = counted(
        {"all": [], **{f"x_{x}": [_value("entries.status", x)] for x in ("open", "closed")}},
        unit="entries",
    )
    return {
        group: json.dumps(value, sort_keys=True).replace(dataset, "<dataset>")
        for group, value in found.items()
    }


Record = tuple[tuple[int, ...], dict[str, str]]


def sweep(
    world: Any,
    worlds: Sequence[Sequence[str]],
    m: int,
    flag: bool,
    ks: Sequence[int],
    prefix: str = "j",
) -> dict[int, list[Record]]:
    """For each *k* of ``ks`` (the deployment's floor), each journal's hidden counts and what
    the tools give of it (``observed``), over every journal of ``worlds``, each published once
    with the flag (or without it, the control), as a dataset whose name starts with ``prefix``
    (one per sweep of a store)."""
    from aibi.core.catalog.service import Catalog
    from aibi.core.engine.worker import Workers
    from aibi.core.schema.limits import QueryLimits

    workers = Workers(QueryLimits())
    found: dict[int, list[Record]] = {k: [] for k in ks}
    for number, statuses in enumerate(worlds):
        dataset = f"{prefix}{m}{flag:d}x{number}"
        given = Journal(statuses, m=m, flag=True if flag else None)
        world.publish(dataset, given.write(), registry=REGISTRY, pack="journal")
        for k in ks:
            catalog = Catalog(world.store, workers=workers, floor=k, registry=REGISTRY)
            found[k].append((counts_of(statuses), observed(catalog, dataset)))
    return found


QUANTITIES: dict[str, tuple[int, ...]] = {
    "open": (0,),
    "closed": (1,),
    "unknown": (2,),
    "N": (0, 1, 2),
    "known": (0, 1),
    "open+unknown": (0, 2),
    "closed+unknown": (1, 2),
}
"""The hidden quantities a pin may reveal: each count of ``STATES`` (by index), the total and
each sum of two (as a two-valued collapse would read them)."""


def pins(
    records: Sequence[Record], k: int, groups: Sequence[str]
) -> set[tuple[tuple[int, ...], str]]:
    """The hidden quantities (``QUANTITIES``: a journal's count of one status, its total or a sum
    of two, from 1 to *k* - 1) that what ``groups`` show pins: every journal they cannot tell
    apart has the same quantity."""
    by: dict[str, list[tuple[int, ...]]] = {}
    for counts, seen in records:
        by.setdefault("|".join(seen[group] for group in groups), []).append(counts)
    pinned: set[tuple[tuple[int, ...], str]] = set()
    for alike in by.values():
        for name, indices in QUANTITIES.items():
            values = [sum(counts[i] for i in indices) for counts in alike]
            if len(set(values)) == 1:
                pinned |= {(c, name) for c, v in zip(alike, values, strict=True) if 1 <= v <= k - 1}
    return pinned


def beyond(records: Sequence[Record], k: int) -> set[tuple[tuple[int, ...], str]]:
    """The pins what the tools give of the entries adds to the transactions' own (D297's
    Limits: none may be added)."""
    return pins(records, k, ("S", "V", "D", "U")) - pins(records, k, ("S",))
