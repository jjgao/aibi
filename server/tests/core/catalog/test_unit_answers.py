"""Per-unit derivability over a coverage of a withheld child (SPEC D451, D453, D297, §8.4's
Limits).

A coverage over a flagged child makes ``exists`` over it three-valued: a unit's answer is FALSE
where the coverage lists it and none of its rows matches. D451 withholds a flagged table's row
counts and statistics; it does not withhold what §8.4 discloses per question. The guarantee is
stated per unit: every served member of a cohort's count (``n_true``, ``n_false``,
``n_unknown``, ``unknown_by_reason``, ``unknown_by_leaf``, and the caveats whose presence follows
the units' answers, ``UNKNOWN_EXCLUDED``, ``SCOPE_PARTIAL`` and ``COVERAGE_PROPOSED``) is D297's
pass over the units' answers, and a unit's answer is a function of its own rows, the coverage's
tables and the child summarised for the unit, whatever the number of units and whatever the
flag.

- **The model** (``answer``): a unit is a transaction of a status (open, closed or none),
  posted or not (listed by the coverage), with ``m`` entries copying its status or none. For
  ``exists entries where status = X``: a unit with an entry of status ``X`` is TRUE, posted or not
  (a row found needs no coverage); a posted unit whose entries are all of the other status, or
  that has none, is FALSE; a posted unit of no status is UNKNOWN (``NO_INFORMATION``); an
  unposted unit is UNKNOWN (``NOT_COVERED``, and ``NO_INFORMATION`` too when its entries have
  no status: the reasons overlap). ``exists entries`` is TRUE with an entry, FALSE posted
  without, UNKNOWN (``NOT_COVERED``) otherwise. A FALSE carries ``SCOPE_PARTIAL`` under a scoped
  coverage, and a FALSE or a ``NOT_COVERED`` UNKNOWN carries ``COVERAGE_PROPOSED`` under a
  proposed one (§6.3 step 7).
- **Calibration, a hard gate**: worlds built from type vectors (1 and 2 entries a unit, units
  without entries), a direct coverage and a grouped one of one group (where the flag of its
  tables flips D449's path choice), scoped or not, proposed or not, with no flag, the child
  flagged, and the child and the coverage's tables flagged, are counted through ``count_cohort``
  under *k* None and 2 to 6; every member is held to the model and to D297's pass over it, and
  the three flag settings serve the same. Any mismatch fails. Mutants: round 2's model (an
  unposted unit with a matching row UNKNOWN, the reasons disjoint) and an answer that depends on
  the flag, each caught. The core suite runs a sample; the ``domain`` job every world.
- **The pure brute force**: the model over every vector of the six row-bearing types of up to
  8 units (12 in the ``domain`` job), all 63 subset sums, *k* 2 to 6: the counts the served
  answers pin beyond the transactions' own questions (S1, and S2 with the coverage table's rows)
  are cross-question differencing over the status-by-posted partition, independent of the flag
  (the flag is no input of the pass), which §8.4's Limits disclaim and the owner accepts with
  D297 for per-question counts over a flagged child (D451). The test pins that catalogue.
"""

import itertools
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import pytest
from pydantic import JsonValue, TypeAdapter
from tests.core.catalog.world import World

import aibi
from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.engine.suppression import suppressed
from aibi.core.engine.worker import Workers
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.limits import QueryLimits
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
from aibi.core.store.store import Store

WORKERS = Workers(QueryLimits())
KS: tuple[int | None, ...] = (None, 2, 3, 4, 5, 6)

# --- The model --------------------------------------------------------------------------------

STATUSES = ("open", "closed", "")


@dataclass(frozen=True)
class Kind:
    """A unit's type: its status, whether the coverage lists it, whether it has entries."""

    status: str
    posted: bool
    rows: bool


TYPES = tuple(
    Kind(status, posted, rows)
    for rows in (True, False)
    for posted in (True, False)
    for status in STATUSES
)
"""The twelve types; the first six bear rows (the pure brute force's)."""

Answer = tuple[str, frozenset[str], frozenset[str]]
"""A unit's truth value, its UNKNOWN reasons and its flags."""

QUESTIONS: dict[str, str | None] = {"open": "open", "closed": "closed", "any": None}
"""The cohorts counted: ``exists entries where status = X`` for each status, and ``exists
entries``."""


def answer(kind: Kind, wanted: str | None, scoped: bool, proposed: bool) -> Answer:
    """The model's answer of a unit of ``kind`` (module docstring)."""
    partial = frozenset({"SCOPE_PARTIAL"} if scoped else set()) | frozenset(
        {"COVERAGE_PROPOSED"} if proposed else set()
    )
    flagged = frozenset({"COVERAGE_PROPOSED"} if proposed else set())
    if kind.rows and (wanted is None or kind.status == wanted):
        return ("true", frozenset(), frozenset())
    unknown_rows = kind.rows and kind.status == "" and wanted is not None
    if kind.posted:
        if unknown_rows:
            return ("unknown", frozenset({"NO_INFORMATION"}), frozenset())
        return ("false", frozenset(), partial)
    reasons = {"NOT_COVERED", *(("NO_INFORMATION",) if unknown_rows else ())}
    return ("unknown", frozenset(reasons), flagged)


def round_two(kind: Kind, wanted: str | None, scoped: bool, proposed: bool) -> Answer:
    """Round 2's model, which calibration must reject: an unposted unit is UNKNOWN whatever its
    rows, and its reasons are ``NOT_COVERED`` alone."""
    if not kind.posted:
        return ("unknown", frozenset({"NOT_COVERED"}), frozenset())
    return answer(kind, wanted, scoped, proposed)


Model = Callable[[Kind, str | None, bool, bool], Answer]

Members = dict[str, Any]


def members_of(answers: Sequence[Answer]) -> Members:
    """A cohort's members at *k* None from its units' answers."""
    values = [value for value, _, _ in answers]
    unknown = [reasons for value, reasons, _ in answers if value == "unknown"]
    by_reason = {
        reason: sum(reason in r for r in unknown) for reason in ("NOT_COVERED", "NO_INFORMATION")
    }
    marks = set().union(*(flags for _, _, flags in answers)) if answers else set()
    codes = set(marks) | ({"UNKNOWN_EXCLUDED"} if unknown else set())
    return {
        "n_true": values.count("true"),
        "n_false": values.count("false"),
        "n_unknown": len(unknown),
        "by_reason": {r: c for r, c in by_reason.items() if c},
        "by_leaf": [len(unknown)],
        "codes": codes,
    }


def disclosed(given: Members, k: int | None) -> Members:
    """``given`` as D297's pass serves it under ``k`` (``suppression.suppressed`` and the
    breakdowns' rule), the caveats that follow the answers as they are."""
    if k is None:
        return given
    hidden = suppressed(given["n_true"], given["n_false"], given["n_unknown"], k)

    def small(values: Any) -> bool:
        return any(1 <= v <= k - 1 for v in values)

    return {
        **{
            name: None if name in hidden else given[name]
            for name in ("n_true", "n_false", "n_unknown")
        },
        "by_reason": None
        if "n_unknown" in hidden or small(given["by_reason"].values())
        else given["by_reason"],
        "by_leaf": None if "n_unknown" in hidden or small(given["by_leaf"]) else given["by_leaf"],
        "codes": given["codes"] | ({"UNKNOWN_EXCLUDED"} if "n_unknown" in hidden else set()),
    }


# --- The worlds -------------------------------------------------------------------------------

BY = "importer:unitledger@1.0.0"
_DESCRIPTORS: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)


@dataclass(frozen=True)
class Setting:
    """A calibration world's coverage: ``direct`` or ``grouped`` (one group), scoped by the
    entries' side or not, its status ``proposed`` or ``imported``."""

    form: str
    scoped: bool
    proposed: bool


FLAGS: dict[str, tuple[str, ...]] = {
    "none": (),
    "child": ("entries",),
    "all": ("entries", "books", "audits", "plans"),
}
"""The flag settings: none, the child, the child and every coverage table (a grouped coverage's
tables flagged take main's path under *k*, D449)."""


def _declared(
    kind: str, id: str, fields: Mapping[str, JsonValue], at: str, status: str
) -> Descriptor:
    entry: dict[str, JsonValue] = {"status": "imported", "by": BY, "at": at}
    curation: dict[str, JsonValue] = {"/label": dict(entry)}
    for name, value in fields.items():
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


def _csv(rows: Sequence[Sequence[str]]) -> bytes:
    return "".join(",".join(row) + "\n" for row in rows).encode()


class UnitLedgerImporter:
    """Transactions, their entries (``m`` each, copying the status, or none), and a coverage of
    the entries over the transactions: ``books`` (direct) or ``audits``/``plans`` (one group),
    listing the posted transactions, for the entries' side ``debit`` when scoped."""

    def import_source(self, source: ConfinedPath, options: ImportOptions) -> ImportResult:
        [entry] = [e for e in options.reader.files(source) if e.name == "ledger.json"]
        assert entry.path is not None
        given: dict[str, Any] = json.loads(
            options.reader.read(entry.path, options.limits.import_bytes)
        )
        at = options.at
        units: list[list[Any]] = given["units"]
        flagged = set(given["flagged"])
        rows: dict[str, list[list[str]]] = {
            "transactions": [[f"t{n}", status] for n, (status, _, _) in enumerate(units)],
            "entries": [
                [f"e{n}x{j}", f"t{n}", status, "debit"]
                for n, (status, _, count) in enumerate(units)
                for j in range(count)
            ],
            "books": [[f"t{n}", "debit"] for n, (_, posted, _) in enumerate(units) if posted],
            "audits": [[f"t{n}", "g1"] for n, (_, posted, _) in enumerate(units) if posted],
            "plans": [["g1", "debit"]],
        }
        tables: dict[str, tuple[list[str], list[str] | None, str]] = {
            "transactions": (["txn_id", "status"], ["txn_id"], "entity"),
            "entries": (["entry_id", "txn_id", "status", "side"], ["entry_id"], "event"),
            "books": (["txn_ref", "side"], None, "coverage"),
            "audits": (["txn_ref", "plan"], None, "coverage"),
            "plans": (["plan", "side"], None, "coverage"),
        }
        used = {
            "transactions",
            "entries",
            *(("books",) if given["form"] == "direct" else ("audits", "plans")),
        }
        descriptors = [_declared("dataset", "dataset", {"name": "Units"}, at, "imported")]
        sources: dict[str, TextSource] = {}
        layouts: dict[str, Layout] = {}
        for table, (columns, key, role) in tables.items():
            if table not in used:
                continue
            fields: dict[str, JsonValue] = {"role": role, "source": _source(table)}
            if key is not None:
                fields["primary_key"] = list(key)
            if table in flagged:
                fields["withhold_under_k"] = True
            descriptors.append(_declared("table", table, fields, at, "imported"))
            for column in columns:
                datatype = "category" if column in ("status", "side", "plan") else "string"
                descriptors.append(
                    _declared("column", f"{table}.{column}", {"datatype": datatype}, at, "imported")
                )
            sources[table] = TextSource(_csv([columns, *rows[table]]))
            layouts[table] = Layout(table, tuple((c, c) for c in columns))
        relationship: dict[str, JsonValue] = {
            "child_table": "entries",
            "child_columns": ["txn_id"],
            "parent_table": "transactions",
            "parent_columns": ["txn_id"],
            "cardinality": "many-to-one",
        }
        descriptors.append(
            _declared("relationship", "rel:entries.txn_id", relationship, at, "imported")
        )
        scope: dict[str, JsonValue] = {"side": "side"} if given["scoped"] else {}
        if given["form"] == "direct":
            parents: dict[str, JsonValue] = {
                "table": "books",
                "parent_columns": {"txn_ref": "txn_id"},
            }
            if scope:
                parents["scope_columns"] = scope
        else:
            groups: dict[str, JsonValue] = {"table": "plans", "group_column": "plan"}
            if scope:
                groups["scope_columns"] = scope
            parents = {
                "assignment": {
                    "table": "audits",
                    "parent_columns": {"txn_ref": "txn_id"},
                    "group_column": "plan",
                },
                "groups": groups,
            }
        status = "proposed" if given["proposed"] else "imported"
        coverage: dict[str, JsonValue] = {"relationship": "rel:entries.txn_id", "parents": parents}
        descriptors.append(_declared("coverage", "cov:entries.txn_id", coverage, at, status))
        return ImportResult(sources, layouts, descriptors)


PACK = Pack(
    manifest=PackManifest(
        id="unitledger", version="1.0.0", results_version=1, requires_core=">=0.0.1"
    ),
    importer=UnitLedgerImporter(),
)
REGISTRY = PackRegistry([PACK], core_version=aibi.__version__)

Vector = tuple[int, ...]
"""How many units of each of ``TYPES``."""


def units_of(vector: Vector, m: int) -> list[tuple[str, bool, int]]:
    return [
        (kind.status, kind.posted, m if kind.rows else 0)
        for kind, count in zip(TYPES, vector, strict=True)
        for _ in range(count)
    ]


def _document(dataset: str) -> dict[str, Any]:
    def exists(wanted: str | None) -> dict[str, Any]:
        clause: dict[str, Any] = {"kind": "exists", "table": "entries"}
        if wanted is not None:
            clause["where"] = [{"kind": "value", "column": "entries.status", "values": [wanted]}]
        return {"all": [clause]}

    return {
        "aibi": "1",
        "dataset": dataset,
        "unit": "transactions",
        "cohorts": {name: exists(wanted) for name, wanted in QUESTIONS.items()},
    }


def served(store: Store, dataset: str, k: int | None) -> dict[str, Any]:
    """Each question's count as ``count_cohort`` serves it under the floor ``k``, whole (for
    the flags' comparison) and as members (for the model's)."""
    catalog = Catalog(store, workers=WORKERS, floor=k, registry=REGISTRY, cache=False)
    out = call(
        catalog, BY_NAME["count_cohort"], json.dumps({"document": _document(dataset)}).encode()
    )
    assert not isinstance(out, list), out
    found = json.loads(out.model_dump_json())
    result: dict[str, Any] = {}
    for counted in found["counts"]:
        count = counted["count"]
        population = count["population"]
        by_reason = population["unknown_by_reason"]
        by_leaf = population["unknown_by_leaf"]
        codes = {caveat["code"] for caveat in count["caveats"]}
        result[counted["cohort"]["data"]] = {
            "whole": {key: count[key] for key in ("population", "size", "disclosure", "caveats")},
            "members": {
                "n_true": population["n_true"],
                "n_false": population["n_false"],
                "n_unknown": population["n_unknown"],
                "by_reason": None
                if by_reason is None
                else {r: c for r, c in by_reason.items() if c},
                "by_leaf": None if by_leaf is None else sorted(by_leaf.values()),
                "codes": codes & {"UNKNOWN_EXCLUDED", "SCOPE_PARTIAL", "COVERAGE_PROPOSED"},
            },
        }
    return result


@dataclass
class Calibrated:
    """What one world's calibration found: each mismatch with the model, and each difference
    between flag settings."""

    model: list[tuple[Any, ...]]
    flags: list[tuple[Any, ...]]


def calibrate(
    world: World, name: str, vector: Vector, m: int, setting: Setting, model: Model = answer
) -> Calibrated:
    """Publish the world under each flag setting and compare every question's members under
    each *k* with the model's, and the whole counts across the flag settings."""
    units = units_of(vector, m)
    seen: dict[str, dict[int | None, dict[str, Any]]] = {}
    for flag, tables in FLAGS.items():
        dataset = f"{name}{flag}"
        given = {
            "units": units,
            "flagged": [
                t for t in tables if t in ("entries", "books") or setting.form == "grouped"
            ],
            "form": setting.form,
            "scoped": setting.scoped,
            "proposed": setting.proposed,
        }
        world.publish(
            dataset,
            {"ledger.json": json.dumps(given).encode()},
            registry=REGISTRY,
            pack="unitledger",
        )
        seen[flag] = {k: served(world.store, dataset, k) for k in KS}
    found = Calibrated([], [])
    for question, wanted in QUESTIONS.items():
        answers = [
            model(kind, wanted, setting.scoped, setting.proposed)
            for kind, count in zip(TYPES, vector, strict=True)
            for _ in range(count)
        ]
        expected = members_of(answers)
        for k in KS:
            want = disclosed(expected, k)
            for flag in FLAGS:
                got = seen[flag][k][question]["members"]
                if got != want:
                    found.model.append((name, question, k, flag, got, want))
                if seen[flag][k][question]["whole"] != seen["none"][k][question]["whole"]:
                    found.flags.append((name, question, k, flag))
    return found


SETTINGS = [
    Setting(form, scoped, proposed)
    for form in ("direct", "grouped")
    for scoped in (False, True)
    for proposed in (False, True)
]

SAMPLE: list[tuple[Vector, int, Setting]] = [
    ((1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0), 1, Setting("grouped", True, True)),
    ((1, 1, 0, 1, 0, 1, 1, 0, 0, 0, 1, 0), 2, Setting("direct", False, True)),
    ((2, 0, 0, 1, 0, 0, 0, 0, 0, 2, 0, 0), 1, Setting("grouped", False, True)),
]
"""The core suite's sample: every row-bearing type once (the reviewer's world, where round 2's
model fails); units without entries, two entries a unit, beside units the proposed coverage does
not post; and a world where no unit is FALSE for ``exists entries``, so only the units the
proposed coverage does not post carry ``COVERAGE_PROPOSED``."""


def check(world: World, worlds: Sequence[tuple[Vector, int, Setting]]) -> None:
    for index, (vector, m, setting) in enumerate(worlds):
        found = calibrate(world, f"cal{index:03d}", vector, m, setting)
        assert found.model == [], found.model[:3]
        assert found.flags == [], found.flags[:3]


def test_calibration_sample(world: World) -> None:
    check(world, SAMPLE)


def test_calibration_rejects_round_twos_model(world: World) -> None:
    vector, m, setting = SAMPLE[0]
    found = calibrate(world, "r2m", vector, m, setting, model=round_two)
    assert found.model != []
    assert found.flags == []


def test_calibration_catches_an_answer_that_depends_on_the_flag(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A mutant that answers one question with another's units when a table is withheld:
    the flags' comparison and the model both see it."""
    from aibi.core.catalog import cohorts, tools
    from aibi.core.engine import data
    from aibi.core.schema.catalog import CohortCounts

    original = cohorts.count_cohort

    def mutated(catalog: Catalog, request: Any) -> CohortCounts:
        document = request.document
        latest = catalog.store.latest(document["dataset"])
        assert latest is not None
        descriptors = catalog.store.descriptors(latest.manifest)
        if data.withheld_tables(descriptors, under_k=catalog.floor is not None):
            cohorts_given = dict(document["cohorts"])
            cohorts_given["open"], cohorts_given["closed"] = (
                cohorts_given["closed"],
                cohorts_given["open"],
            )
            request = request.model_copy(
                update={"document": {**document, "cohorts": cohorts_given}}
            )
        return original(catalog, request)

    monkeypatch.setattr(tools, "count_cohort", mutated)
    vector = (4, 2, 0, 3, 1, 0, 0, 0, 0, 0, 2, 0)
    found = calibrate(world, "flagdep", vector, 1, Setting("direct", False, False))
    assert found.flags != []
    assert found.model != []


# --- The pure brute force ---------------------------------------------------------------------

ROW_TYPES = TYPES[:6]
SUBSETS = [s for r in range(1, 7) for s in itertools.combinations(range(6), r)]


def _show(t: int, f: int, u: int, k: int) -> tuple[int | None, ...]:
    hidden = suppressed(t, f, u, k)
    return tuple(
        None if name in hidden else value
        for name, value in (("n_true", t), ("n_false", f), ("n_unknown", u))
    )


def observed(vector: Vector, k: int, books: bool) -> tuple[tuple[Any, ...], tuple[Any, ...]]:
    """What the transactions' own questions serve (S: each status, its known and unknown
    collapses and the two two-valued ones, and with ``books`` the coverage table's rows) and
    what the questions over the entries serve (V: the model through D297's pass, with its
    reasons), for a vector of the six row-bearing types."""
    counts = dict(zip(ROW_TYPES, vector, strict=True))

    def of(status: str | None = None, posted: bool | None = None) -> int:
        return sum(
            c
            for kind, c in counts.items()
            if (status is None or kind.status == status)
            and (posted is None or kind.posted == posted)
        )

    total = sum(vector)
    unknown = of("")
    own: list[Any] = []
    for x, other in (("open", "closed"), ("closed", "open")):
        n_x, n_o = of(x), of(other)
        own += [
            _show(n_x, n_o, unknown, k),
            _show(n_x + n_o, unknown, 0, k),
            _show(unknown, n_x + n_o, 0, k),
            _show(n_x, total - n_x, 0, k),
            _show(n_x + unknown, n_o, 0, k),
        ]
    if books:
        posted = of(posted=True)
        own.append(None if 1 <= posted <= k - 1 else posted)
    entries: list[Any] = []
    for x in ("open", "closed"):
        answers = [answer(kind, x, False, False) for kind, c in counts.items() for _ in range(c)]
        shown = disclosed(members_of(answers), k)
        entries.append(
            (
                shown["n_true"],
                shown["n_false"],
                shown["n_unknown"],
                json.dumps(shown["by_reason"], sort_keys=True),
            )
        )
    return tuple(own), tuple(entries)


def pins_beyond(n: int, k: int, books: bool) -> int:
    """How many (vector, subset sum) pairs the entries' answers pin to one value from 1 to
    k - 1 beyond what the transactions' own questions pin, over every vector of up to ``n``
    units of the six row-bearing types."""
    vectors = [v for v in itertools.product(range(n + 1), repeat=6) if sum(v) <= n]
    records = [(v, *observed(v, k, books)) for v in vectors]

    def pinned(with_entries: bool) -> set[tuple[Vector, tuple[int, ...]]]:
        groups: dict[Any, list[Vector]] = {}
        for vector, own, entries in records:
            groups.setdefault((own, entries) if with_entries else own, []).append(vector)
        found: set[tuple[Vector, tuple[int, ...]]] = set()
        for alike in groups.values():
            for subset in SUBSETS:
                sums = {sum(v[i] for i in subset) for v in alike}
                if len(sums) == 1 and 1 <= next(iter(sums)) <= k - 1:
                    found |= {(v, subset) for v in alike}
        return found

    return len(pinned(True) - pinned(False))


CATALOGUE: dict[tuple[int, bool], list[int]] = {
    (8, False): [14370, 10038, 1854, 1072, 448],
}
"""The pins beyond the transactions' own outputs, by (units, with the coverage table's rows),
at *k* 2 to 6: the accepted cross-question differencing (§8.4's Limits), the same with the flag
or without, since the flag is no input of D297's pass."""


def test_the_pure_model_pins_only_the_catalogued_differencing() -> None:
    for (n, books), expected in CATALOGUE.items():
        assert [pins_beyond(n, k, books) for k in range(2, 7)] == expected, (n, books)
