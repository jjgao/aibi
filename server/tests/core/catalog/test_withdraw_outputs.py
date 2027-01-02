"""Everything public before a withdrawal and after it, against what its preview says (SPEC D490).

A withdrawal serves again what an older release says, and a preview that is silent about a part of
it was found three times, one part at a time. Here the parts are read from the models: every public
tool of the registry (``TOOLS``) is asked before and after, whole, and ``PARTS`` has for each part
of each answer what of the preview answers for it where it differs: a member, or a sentence. A tool,
a field of an answer, a page or a request of the MCP transport without a place fails, and so does a
part that differs where nothing that answers for it says so.

**The histories** are random, of two datasets. The orchard is read from files: re-imports change
rows, tables, columns and their names in the source, cells that do not parse and files that are
skipped; sessions change every field and word (``EVERY``, ``alone``). The ledger is built with notes
of every kind, about any subject. Both have settings, flags, proposals, withdrawals of any release
and erasures between, under a floor of the server's or none.

The oracle reads answers, and nothing of what ``withdraw_preview`` compares. ``about`` is strict
where an answer is about one thing: a descriptor has to be in ``described`` by its own id, a count
of a table's rows by the table's, and a note by ``notes`` or by a setting that hides notes.

Mutants: each member left out or emptied; ``notes`` from the reports alone, which is silent where a
release withdrawn between the two hid notes; from the releases between alone.
"""

import inspect
import json
import random
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, get_args

from pydantic import BaseModel
from starlette.routing import Route
from tests.core import notes_ledger as nl
from tests.core.catalog.test_disclosure_fields import (
    BASE,
    EVERY,
    REGISTRY,
    Json,
    Kept,
    curated,
    files,
    models_in,
    set_,
)
from tests.core.catalog.test_withdraw_words import alone
from tests.core.catalog.world import ADA, World, ticking_clock

from aibi.core.api.page import page_router
from aibi.core.api.routes import api_router
from aibi.core.catalog.notes import NOTE_READS
from aibi.core.catalog.service import RESOURCE_TEMPLATES, Catalog
from aibi.core.catalog.tools import BY_NAME, TOOLS, call
from aibi.core.importers.confine import Confinement
from aibi.core.importers.errors import ImportRefused
from aibi.core.mcp.server import REQUESTS
from aibi.core.schema.curation import ProposalInput
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.operator import WithdrawPreview
from aibi.core.schema.output import data, text
from aibi.core.schema.pack_api import ImportNote, ImportOptions, NoteKind, PackRegistry
from aibi.core.store import sessions
from aibi.core.store.build import BuildRefused
from aibi.core.store.changes import withdraw_preview
from aibi.core.store.edits import EditRefused
from aibi.core.store.erasure import erase
from aibi.core.store.proposals import propose_descriptor
from aibi.core.store.store import Store, StoreRefused

# --- What answers for which part ------------------------------------------------------------------

Says = Callable[[WithdrawPreview, frozenset[str]], bool]
"""Whether the preview says that something about these ids may be served otherwise; of no id, that
anything may."""


def listed(read: Callable[[WithdrawPreview], list[str]]) -> Says:
    return lambda found, about: bool({*read(found)} & about if about else read(found))


def _settings(found: WithdrawPreview) -> list[str]:
    told = found.disclosure
    if told is None:
        return []
    lists = (told.withheld, told.identifiers, told.memberships, told.read_out)
    return [one for each in lists for one in (*each.on, *each.off)]


def _counting(found: WithdrawPreview) -> list[str]:
    return [] if found.disclosure is None else found.disclosure.counting


def _count(found: WithdrawPreview, about: frozenset[str]) -> bool:
    told = found.disclosure
    return told is not None and told.min_cell_count.before != told.min_cell_count.after


def _withheld(found: WithdrawPreview, about: frozenset[str]) -> bool:
    """A table withheld hides notes about others too (D453)."""
    told = found.disclosure
    return told is not None and bool(told.withheld.on or told.withheld.off)


def _fewer(found: WithdrawPreview, about: frozenset[str]) -> bool:
    """``withdraw-others``, of the notes that go: a later release has fewer."""
    return found.next is not None and any(label < found.next.label for label in found.labels)


def _next(found: WithdrawPreview, about: frozenset[str]) -> bool:
    return found.next is not None and found.next != found.latest


SAYS: dict[str, Says] = {
    "next": _next,
    "described": listed(lambda found: found.described or []),
    "settings": listed(_settings),
    "counting": listed(_counting),
    "count": _count,
    "withheld": _withheld,
    "notes": lambda found, about: found.notes is True,
    "fewer": _fewer,
}
OF_ROWS = {"settings", "counting"}
"""Those that may say it of a column by its table."""

SAME: tuple[str, ...] = ()
"""Of a part that no release changes."""
ASKING = ("asking",)
"""Of a part that follows from what was asked before, or is made anew by each request."""
NEXT = ("next",)
WORDS = ("described",)
NUMBERS = ("count", "settings", "counting")
BOTH = (*NUMBERS, *WORDS)

PARTS: dict[str, dict[str, tuple[str, ...]]] = {
    "search_catalog": {
        "hits.dataset": SAME,
        "hits.release": NEXT,
        "hits.disclosure": ("count",),
        **{f"hits.{one}": WORDS for one in ("label", "name", "description", "domain_tags")},
        **{f"hits.{one}": WORDS for one in ("data_use", "packs", "concepts", "facets")},
        **{f"hits.tables.{one}": WORDS for one in ("id", "label", "grain", "role")},
        "hits.tables.rows": NUMBERS,
        "hits.tables_left_out": WORDS,
        "total": SAME,
        "next_offset": SAME,
        "caveats": BOTH,
    },
    "describe_dataset": {
        "dataset": SAME,
        "release": NEXT,
        "disclosure": ("count",),
        "descriptor": WORDS,
        **{f"tables.{one}": WORDS for one in ("id", "label", "descriptor")},
        "tables.rows": NUMBERS,
        **{f"tables.columns.{one}": WORDS for one in ("id", "label", "datatype")},
        "tables.columns.identifier": (*WORDS, "settings"),
        **dict.fromkeys(("relationships", "coverage", "endpoints"), WORDS),
        "graph.tables": WORDS,
        "graph.edges": WORDS,
        "applicable_analyses": BOTH,
        "caveats": BOTH,
        "columns_total": WORDS,
        "columns_next": SAME,
    },
    "describe_column": {
        "dataset": SAME,
        **dict.fromkeys(("column", "label", "table", "descriptor"), WORDS),
        "release": NEXT,
        "disclosure": ("count",),
        "identifier": (*WORDS, "settings"),
        "statistics": NUMBERS,
        "caveats": BOTH,
    },
    "curation_queue": {
        "queue.dataset": SAME,
        "queue.release": NEXT,
        "queue.label": NEXT,
        "queue.fields": WORDS,
        "queue.undeclared": WORDS,
        # Made against the latest release, or not.
        "queue.proposals.stale": NEXT,
        "queue.proposals.evidence": ("count",),
        **{
            f"queue.proposals.{one}": SAME
            for one in ("id", "descriptor", "pointer", "value", "remove", "proposer", "at")
        },
        "queue.proposals.release": SAME,
        "queue.proposals.accepted_in_draft": SAME,
        "queue.notes": ("notes", "count", "withheld", "fewer"),
        "queue.truncated": SAME,
        "disclosure": ("count",),
        "caveats": ("notes", "count", "withheld"),
    },
    "propose_descriptor": {
        "dataset": SAME,
        "proposal": ASKING,
        "release": NEXT,
        "label": NEXT,
        "by": SAME,
    },
    "validate_document": {
        "valid": BOTH,
        "refusals": BOTH,
        "translation": SAME,
        "cohorts.cohort": BOTH,
        **{f"cohorts.{one}": NEXT for one in ("id", "computation_id", "release")},
        "cohorts.status": ASKING,
        "cohorts.form": (*WORDS, *NEXT),
        "cohorts.unit": BOTH,
        "cohorts.disclosure": BOTH,
        **{f"cohorts.{one}": BOTH for one in ("packs", "leaves", "readback", "caveats")},
        "views.position": BOTH,
        "views.analysis": BOTH,
        "views.id": NEXT,
        "views.computation_id": NEXT,
        "views.status": ASKING,
        "views.form": (*WORDS, *NEXT),
        "views.readback": BOTH,
        "views.caveats": BOTH,
        "params": SAME,
    },
    "count_cohort": {
        "counts.cohort": SAME,
        **{f"counts.count.{one}": NEXT for one in ("id", "digest", "releases")},
        "counts.count.issuance": ASKING,
        "counts.count.population": NUMBERS,
        "counts.count.size": NUMBERS,
        "counts.count.disclosure": ("count",),
        "counts.count.readback": BOTH,
        "counts.count.caveats": BOTH,
        "counts.leaves": BOTH,
        "views": SAME,
        "params": SAME,
    },
    "explain": {
        "id": SAME,
        # Of an id that was issued over the release: it resolves to withdrawn.
        "status": NEXT,
        "derivation": SAME,
        "issuance": SAME,
    },
    "list_analyses": {
        "analyses": SAME,
        "dataset": SAME,
        "release": NEXT,
        "unit": BOTH,
        "applicable": BOTH,
    },
    "list_leaf_kinds": {"kinds": SAME},
    "run_analysis": {
        "results.derivation": NEXT,
        "results.issuance": ASKING,
        "results.source": (*WORDS, *NEXT),
        "results.digest": NEXT,
        "results.cohorts": NEXT,
        **{f"results.{one}": NUMBERS for one in ("population", "analysed", "values", "charts")},
        "results.caveats": BOTH,
        "results.readback": BOTH,
        "results.labels": BOTH,
        "params": SAME,
    },
}
"""Of each public tool, each part of its answer, by its path in the model: what of the preview says
that it may differ. One of them has to, about what the part is about."""
REFUSED = "refused"
"""The part of an answer that one of the two releases refuses, or both with other words."""


def places(model: type[BaseModel], table: Mapping[str, Any], at: str = "") -> dict[str, bool]:
    """The paths of a model's fields down to the parts, and whether each has a place."""
    found: dict[str, bool] = {}
    for name, one in model.model_fields.items():
        path = f"{at}{name}"
        inner = models_in(one.annotation)
        if path in table:
            found[path] = True
        elif any(place.startswith(f"{path}.") for place in table):
            for each in inner:
                found |= places(each, table, f"{path}.")
        else:
            found[path] = False
    return found


def test_every_part_of_every_public_answer_has_a_place() -> None:
    """A tool, a part, a page, a request or a resource that is added fails until it has one."""
    assert set(PARTS) == set(ASKS) == set(BY_NAME) == {tool.name for tool in TOOLS}
    for tool in TOOLS:
        table = PARTS[tool.name]
        found = places(tool.output, table)
        assert found == dict.fromkeys(table, True), tool.name
        assert {name for says in table.values() for name in says} <= {*SAYS, *ASKING}
    # A page is drawn from the answer of one of two tools, and from no other.
    drawn = inspect.getsource(page_router)
    asked_for = {tool.name for tool in TOOLS if f'"{tool.name}"' in drawn}
    assert asked_for == {"search_catalog", "describe_dataset"}
    pages = {route.path: route for route in page_router(None).routes if isinstance(route, Route)}  # pyright: ignore[reportArgumentType]
    assert set(pages) == {"/", "/datasets/{dataset}"}
    assert {route.path for route in api_router().routes if isinstance(route, Route)} == {HEALTH}
    # Of the transport, the tools are above, and the list and the reading of resources below.
    fixed = {"initialize", "ping", "tools/list", "resources/templates/list"}
    assert {*REQUESTS} == fixed | {"tools/call", "resources/list", "resources/read"}
    assert [name for _, name in RESOURCE_TEMPLATES] == [
        "descriptor",
        "concept",
        "analysis",
        "model",
    ]


HEALTH = "/api/health"

# --- What is asked --------------------------------------------------------------------------------


@dataclass(frozen=True)
class Sort:
    """A sort of dataset: what its documents ask."""

    name: str
    registry: PackRegistry
    units: Mapping[str, Mapping[str, Json]]
    """Cohorts, by the unit they are of."""
    views: tuple[tuple[str, Json], ...]
    text: str


def _all(*clauses: Json) -> Json:
    return {"all": [*clauses]}


def _view(analysis: str, *cohorts: str, **params: Any) -> Json:
    return {"analysis": analysis, "cohorts": [*cohorts], "params": params}


ORCHARD = Sort(
    "orchard",
    REGISTRY,
    {
        "trees": {
            "every": _all(),
            "apple": _all({"kind": "value", "column": "trees.variety", "values": ["apple"]}),
            "harvested": _all({"kind": "exists", "table": "harvests"}),
            "unharvested": _all({"not": {"kind": "exists", "table": "harvests"}}),
        },
        "harvests": {"every": _all()},
    },
    (
        ("trees", _view("summary.distribution", "every", column="trees.variety")),
        ("trees", _view("summary.distribution", "every", column="trees.height")),
        ("harvests", _view("summary.distribution", "every", column="harvests.grade")),
        ("trees", _view("summary.members", "every")),
    ),
    "trees",
)
LEDGER = Sort(
    "ledger",
    nl.REGISTRY,
    {
        "accounts": {
            "every": _all(),
            "invoiced": _all({"kind": "exists", "table": "invoices"}),
            "uninvoiced": _all({"not": {"kind": "exists", "table": "invoices"}}),
        },
        "invoices": {"every": _all()},
    },
    (
        ("accounts", _view("summary.distribution", "every", column="accounts.tier")),
        ("invoices", _view("summary.distribution", "every", column="invoices.amount")),
    ),
    "ledger",
)


@dataclass(frozen=True)
class Asking:
    """What a question needs: the dataset, the release it names if any, and the ids to ask of."""

    sort: Sort
    dataset: str
    release: int | None
    columns: tuple[str, ...]
    issued: tuple[str, ...]

    def of(self, **given: Any) -> Json:
        pinned = {} if self.release is None else {"release": self.release}
        return {"dataset": self.dataset, **pinned, **given}

    def documents(self, *, views: bool) -> Iterator[tuple[str, Json]]:
        """Each cohort by itself, or each view, since a refusal is of a whole document."""
        named = self.dataset if self.release is None else f"{self.dataset}@{self.release}"
        for unit, cohorts in self.sort.units.items():
            base = {"aibi": "1", "dataset": named, "unit": unit}
            if not views:
                for name, cohort in cohorts.items():
                    yield f"{unit} {name}", {"document": {**base, "cohorts": {name: cohort}}}
                continue
            for number, (of, view) in enumerate(self.sort.views):
                if of == unit:
                    asked = {name: cohorts[name] for name in view["cohorts"]}
                    document = {**base, "cohorts": asked, "views": [view]}
                    yield f"{unit} {number}", {"document": document}


Asks = Callable[[Asking], list[tuple[str, Json]]]
ASKS: dict[str, Asks] = {
    "search_catalog": lambda a: [("", {"text": a.sort.text})],
    "describe_dataset": lambda a: [("", a.of(columns_limit=500))],
    "describe_column": lambda a: [(one, a.of(column=one)) for one in a.columns],
    "curation_queue": lambda a: [("", a.of())],
    "propose_descriptor": lambda a: [
        ("", {"dataset": a.dataset, "agent": "helper", **PROPOSED, "evidence": "As it is called"})
    ],
    "validate_document": lambda a: [*a.documents(views=False), *a.documents(views=True)],
    "count_cohort": lambda a: [*a.documents(views=False)],
    "explain": lambda a: [(one, {"id": one}) for one in a.issued],
    "list_analyses": lambda a: [(a.sort.text, a.of())],
    "list_leaf_kinds": lambda a: [("", {})],
    "run_analysis": lambda a: [*a.documents(views=True)],
}
PROPOSED = {"descriptor": "dataset", "pointer": "/label", "value": "Another label"}
OF_THE_LATEST = {"search_catalog", "propose_descriptor"}
"""Those that no release can be named to."""
NAMING = ("id", "column", "descriptor", "relationship", "subject")
DOCUMENTS = {"validate_document", "count_cohort", "explain", "run_analysis"}
OF_THE_DATASET = {
    f"hits.{one}" for one in ("label", "name", "description", "domain_tags", "data_use", "packs")
}

Part = tuple[str, str, frozenset[str], str]
"""A question, a part of its answer, what that is about, and what is served there."""


EVIDENCE = ", its evidence"
"""Of a part, apart: a smallest count hides it wherever it stands (D271)."""


def bare(served: Any) -> Any:
    """Without what says which release it is of: the references of its counts, and a
    descriptor's version, which counts its edits (D490); and without evidence."""
    if isinstance(served, list):
        return [bare(one) for one in served]
    if not isinstance(served, dict):
        return served
    dropped = {"reference", "evidence", *(("version",) if "curation" in served else ())}
    return {name: bare(one) for name, one in served.items() if name not in dropped}


def evidence(served: Any) -> list[Any]:
    """All that it has of evidence, each with what it is of."""
    if isinstance(served, list):
        return [found for one in served for found in evidence(one)]
    if not isinstance(served, dict):
        return []
    its = [[bare(served), served["evidence"]]] if served.get("evidence") is not None else []
    return [*its, *(found for one in served.values() for found in evidence(one))]


def about(tool: str, path: str, holder: Json, value: Any) -> frozenset[str]:
    if tool in DOCUMENTS:
        return frozenset()
    if path in OF_THE_DATASET:
        return frozenset({"dataset"})
    if path == "graph.tables":
        return frozenset({value})
    for one in (value, holder):
        if isinstance(one, dict):
            for name in NAMING:
                if isinstance(one.get(name), str):
                    named = one[name]
                    if path == "queue.undeclared" and named.startswith("cov:"):
                        # No coverage of a relationship: of either.
                        return frozenset({named, "rel:" + named.removeprefix("cov:")})
                    return frozenset({named})
    return frozenset()


def parts(tool: str, question: str, answer: Json) -> Iterator[Part]:
    table = PARTS[tool]

    def walk(value: Any, path: str, holder: Json) -> Iterator[Part]:
        if path in table:
            for one in value if isinstance(value, list) else [value]:
                told = about(tool, path, holder, one)
                yield question, path, told, json.dumps(bare(one), sort_keys=True)
                if proofs := evidence(one):
                    yield question, path + EVIDENCE, told, json.dumps(proofs, sort_keys=True)
        elif isinstance(value, list):
            for one in value:
                yield from walk(one, path, holder)
        elif value is not None:
            for name, one in value.items():
                yield from walk(one, f"{path}.{name}".lstrip("."), value)

    yield from walk(answer, "", {})


@dataclass
class Answers:
    parts: dict[str, Counter[Part]] = field(default_factory=dict[str, Counter[Part]])
    refused: dict[tuple[str, str], str] = field(default_factory=dict[tuple[str, str], str])
    issued: set[str] = field(default_factory=set[str])
    resources: dict[str, str] = field(default_factory=dict[str, str])
    listed: list[str] = field(default_factory=list[str])


def asked(catalog: Catalog, asking: Asking, tools: Iterator[str] | list[str]) -> Answers:
    found = Answers()
    for tool in tools:
        found.parts[tool] = Counter()
        for question, body in ASKS[tool](asking):
            answer = call(catalog, BY_NAME[tool], json.dumps(body).encode())
            if isinstance(answer, list):
                told = [refusal.model_dump(mode="json") for refusal in answer]
                found.refused[tool, question] = json.dumps(told, sort_keys=True)
                continue
            read = json.loads(answer.model_dump_json())
            found.parts[tool].update(parts(tool, question, read))
            if tool == "count_cohort":
                found.issued |= {one["count"]["id"] for one in read["counts"]}
                found.issued |= {one["count"]["issuance"]["id"] for one in read["counts"]}
            if tool == "run_analysis":
                found.issued |= {one["derivation"]["id"] for one in read["results"]}
    return found


def resources(catalog: Catalog, asking: Asking, label: int) -> tuple[dict[str, str], list[str]]:
    """Every descriptor of the release, as a resource gives it, and what is listed of the
    dataset."""
    store = catalog.store
    uri = f"aibi://dataset/{asking.dataset}@{label}/"
    held = store.descriptors(store.resolve(asking.dataset, label).manifest)
    read = {one.id: json.loads(catalog.read_resource(uri + one.id)) for one in held}
    written = {name: json.dumps(bare(one), sort_keys=True) for name, one in read.items()}
    proofs = {name + EVIDENCE: json.dumps(evidence(one)) for name, one in read.items()}
    return written | proofs, [one for one, name in catalog.resources() if name == asking.dataset]


# --- What has to be said --------------------------------------------------------------------------


@dataclass
class Met:
    """What the histories came to."""

    steps: int = 0
    needed: Counter[str] = field(default_factory=Counter[str])
    """What alone said that a part differs."""
    differed: set[tuple[str, str]] = field(default_factory=set[tuple[str, str]])
    kinds: set[str] = field(default_factory=set[str])
    """The kinds of the notes that came back."""
    ways: Counter[str] = field(default_factory=Counter[str])
    unsaid: list[str] = field(default_factory=list[str])


def said(
    found: WithdrawPreview, says: tuple[str, ...], told: frozenset[str], *, lost: bool
) -> list[str]:
    """Those of ``says`` that say it, of what the part is about."""
    rows = told | {one.partition(".")[0] for one in told}
    return [
        name
        for name in says
        if (name != "fewer" or lost) and SAYS[name](found, rows if name in OF_ROWS else told)
    ]


def compared(found: WithdrawPreview, was: Answers, now: Answers, met: Met, where: str) -> None:
    """Every part that one side serves and the other does not is said by what answers for it."""

    def check(tool: str, path: str, says: tuple[str, ...], part: Part, *, lost: bool) -> None:
        if says == ASKING:
            return
        met.differed.add((tool, path))
        by = said(found, says, part[2], lost=lost)
        if len(by) == 1:
            met.needed[by[0]] += 1
        if not by:
            met.unsaid.append(f"{where}: {tool} {path} {part} of {says}, lost: {lost}")

    for tool, table in PARTS.items():
        one, two = was.parts[tool], now.parts[tool]
        questions = {name for of, name in {**was.refused, **now.refused} if of == tool}
        for question in questions:
            if was.refused.get((tool, question)) != now.refused.get((tool, question)):
                told = frozenset({question} if tool == "describe_column" else ())
                says = WORDS if told else (*BOTH, *NEXT) if tool == "explain" else BOTH
                check(tool, REFUSED, says, (question, REFUSED, told, ""), lost=False)
        for part, lost in [*((p, True) for p in one - two), *((p, False) for p in two - one)]:
            if part[0] not in questions:
                path = part[1].removesuffix(EVIDENCE)
                says = table[path] if path == part[1] else (*table[path], "count")
                check(tool, path, says, part, lost=lost)
                if part[1] == "queue.notes" and not lost:
                    met.kinds.add(json.loads(part[3])["kind"])
    for name in was.resources.keys() | now.resources.keys():
        if was.resources.get(name) != now.resources.get(name):
            its = name.removesuffix(EVIDENCE)
            says = WORDS if its == name else (*WORDS, "count")
            part = ("", "resource", frozenset({its}), "")
            check("resources/read", "resource", says, part, lost=False)
    if was.listed != now.listed:
        check("resources/list", "uri", NEXT, ("", "uri", frozenset(), ""), lost=False)


def withdrawn_and_compared(
    store: Store, sort: Sort, dataset: str, workers: Kept, floor: int | None, met: Met, where: str
) -> None:
    """A release withdrawn, and every public answer before and after: of who names none, and of
    who names each of the others."""
    catalog = Catalog(store, workers=workers, registry=sort.registry, floor=floor)
    latest = store.latest(dataset)
    assert latest is not None
    labels = [label for label in store.labels(dataset) if not label.withdrawn]
    random_ = random.Random(where)
    goes = latest if random_.random() < 0.8 else random_.choice(labels)
    manifests = {label.manifest for label in labels}
    columns = sorted({d.id for m in manifests for d in store.descriptors(m) if d.kind == "column"})
    # Of those that are left, the last two and another.
    left = [label.label for label in labels if label.manifest != goes.manifest]
    left = [*{*left[-2:], *random_.sample(left, min(1, len(left)))}]

    def of(release: int | None, issued: set[str]) -> Asking:
        return Asking(sort, dataset, release, tuple(columns), tuple(sorted(issued)))

    def others() -> dict[int, Answers]:
        named = [tool for tool in PARTS if tool not in OF_THE_LATEST and tool != "explain"]
        found: dict[int, Answers] = {}
        for label in left:
            found[label] = asked(catalog, of(label, set()), named)
            found[label].resources, _ = resources(catalog, of(label, set()), label)
        return found

    first = [tool for tool in PARTS if tool not in ("propose_descriptor", "explain")]
    proposed = asked(catalog, of(None, set()), ["propose_descriptor"])
    was = asked(catalog, of(None, set()), first)
    was.parts |= proposed.parts
    was.resources, was.listed = resources(catalog, of(None, set()), latest.label)
    beside = others()
    its = was.issued
    theirs = {one for each in beside.values() for one in each.issued} - its
    explained = asked(catalog, of(None, its), ["explain"]).parts["explain"]
    kept = asked(catalog, of(None, theirs), ["explain"]).parts["explain"]

    found = withdraw_preview(store, dataset, goes.manifest)
    store.withdraw(dataset, goes.manifest, ADA, state=found.state)
    met.steps += 1

    after = store.latest(dataset)
    for label, answers in others().items():
        one = beside[label]
        assert answers.resources == one.resources, where
        assert answers.refused == one.refused, where
        for tool, table in PARTS.items():
            if tool not in one.parts:
                continue
            for part, lost in [
                *((p, True) for p in one.parts[tool] - answers.parts[tool]),
                *((p, False) for p in answers.parts[tool] - one.parts[tool]),
            ]:
                path = part[1]
                if table[path] == ASKING:
                    continue
                if path == "queue.proposals.stale":
                    assert _next(found, frozenset()), where
                    continue
                # ``withdraw-others``: a later one may list fewer notes.
                assert path == "queue.notes", (where, label, part)
                assert lost, (where, label, part)
                assert min(found.labels) < label, (where, label, part)
                met.ways["another lists fewer notes"] += 1
    assert asked(catalog, of(None, theirs), ["explain"]).parts["explain"] == kept, where

    if after is None:
        assert found.next is None
        met.ways["none is left"] += 1
        now = asked(catalog, of(None, its), [t for t in PARTS if t != "propose_descriptor"])
        said_of = {
            code
            for (tool, _), told in now.refused.items()
            for refusal in json.loads(told)
            for code in [refusal["code"]]
            if tool != "explain"
        }
        assert said_of == {"UNKNOWN_RELEASE"}, (where, said_of)
        answered = {tool for tool, each in now.parts.items() if each}
        # A document is validated to what it is refused for.
        assert ("valid", "false") in {(part[1], part[3]) for part in now.parts["validate_document"]}
        nothing = {"search_catalog", "explain", "list_leaf_kinds", "validate_document"}
        assert answered <= nothing, (where, answered)
        assert not any(part[1].startswith("hits") for part in now.parts["search_catalog"])
        return
    assert found.next is not None
    assert (found.next.label, found.next.manifest) == (after.label, after.manifest), where
    now = asked(catalog, of(None, set()), first)
    now.resources, now.listed = resources(catalog, of(None, set()), after.label)
    now.parts |= asked(catalog, of(None, set()), ["propose_descriptor"]).parts
    was.parts["explain"] = explained
    now.parts["explain"] = asked(catalog, of(None, its), ["explain"]).parts["explain"]
    if found.next == found.latest:
        met.ways["an older one"] += 1
        # Nothing for who names none, but that the latest may list fewer notes.
        assert (found.disclosure, found.tables, found.described, found.notes) == (None,) * 4
    else:
        met.ways["the latest"] += 1
    compared(found, was, now, met, where)


# --- The histories --------------------------------------------------------------------------------

CASES = [*EVERY, *alone()]
SUBJECTS = (
    *(None, "accounts", "accounts.tier", "invoices", "invoices.amount", "gone"),
    *("rel:invoices.account_id", "cov:invoices.account_id", "ep:settle"),
)


def settings(k: int | None, row_ids: bool) -> Json:
    return set_("dataset", "disclosure", {"min_cell_count": k, "allow_row_ids": row_ids})


def varied(random_: random.Random, erased: set[str]) -> dict[str, bytes]:
    """The orchard's files, with a few things otherwise, without the trees that were erased."""
    found = {name: content.decode().splitlines() for name, content in files().items()}
    for _ in range(random_.randrange(2, 7)):
        name = random_.choice([*found])
        rows = found[name]
        at = random_.randrange(len(rows))
        match random_.randrange(8):
            case 0 if at and len(rows) > 4:
                del rows[at]
            case 1 if at and name == "trees.csv":
                cells = rows[at].split(",")
                cells[random_.choice([1, 2, 4, 7])] = random_.choice(["", "NA", "apple", "3"])
                rows[at] = ",".join(cells)
            case 2 if at and name == "harvests.csv":
                cells = rows[at].split(",")
                cells[5], cells[6] = random_.choice("abcd"), random_.choice(["3", "heavy"])
                rows[at] = ",".join(cells)
            case 3 if "Extra" not in rows[0]:
                rows[:] = [f"{rows[0]},Extra {random_.randrange(3)}", *(f"{r},1" for r in rows[1:])]
            case 4 if name in ("twins.csv", "plans.csv"):
                del found[name]
            case 5:
                found[f"Notes of {random_.choice(['Ada', 'Ben'])}.docx"] = ["x"]
            case _:
                pass
    return {
        name: ("\n".join(r for r in rows if not erased & {*r.split(",")}) + "\n").encode()
        for name, rows in found.items()
    }


def noted(random_: random.Random) -> list[ImportNote]:
    """Notes of any kind about anything."""
    return [
        ImportNote(
            kind,
            random_.choice(SUBJECTS),
            [text("Of "), data(random_.choice(["one", "two"]))],
            count=random_.choice([None, 1, 2, 7]),
        )
        for kind in random_.sample(get_args(NoteKind), random_.randrange(4))
    ]


def ledger_of(random_: random.Random) -> nl.Ledger:
    """Invoices of which a few do not parse, are outside the coverage or end before they begin."""
    odd: list[Json] = [{}, {"amount": "odd"}, {"channel": "fax"}, {"account": "a6"}, {"days": "-1"}]
    rows = [nl.invoice(n, **random_.choice([{}, {}, {}, *odd])) for n in range(1, 13)]
    return nl.Ledger(rows[: random_.randrange(6, 13)], flag=random_.random() < 0.6)


def rebuilt(
    world: World, dataset: str, random_: random.Random, notes: list[ImportNote] | None = None
) -> None:
    """A release of the ledger's rows as they are now, with what the latest says, and these notes
    or any."""
    store = world.store
    directory = world.write(dataset, ledger_of(random_).write())
    reader = Confinement.of(world.root / "imports")
    options = ImportOptions(dataset=dataset, reader=reader, limits=ImportLimits(), at=store.now())
    result = nl.NotesLedgerImporter().import_source(reader.confine(directory), options)
    given = noted(random_) if notes is None else notes
    with store.pin() as pin:
        before = store.descriptors(store.resolve(dataset).manifest)
        built = store.import_release(
            pin, dataset, before, result.sources, result.layouts, notes=given
        )
        store.publish(dataset, built.manifest.hash, ADA)


REFUSALS = (StoreRefused, ImportRefused, EditRefused, BuildRefused)


def moved(world: World, sort: Sort, dataset: str, random_: random.Random, erased: set[str]) -> str:
    """One step of a history."""
    store = world.store
    orchard = sort is ORCHARD
    tables = [*(("harvests", "plots", "trees") if orchard else ("invoices", "accounts", "audits"))]
    step = random_.choice(
        [
            "import",
            "import",
            "edit",
            "edit",
            "words",
            "count",
            "row ids",
            "flag",
            "withdraw",
            "propose",
        ]
        + (["erase"] if orchard else [])
    )
    if step == "import":
        if orchard:
            world.reimport(dataset, varied(random_, erased), registry=REGISTRY)
        else:
            rebuilt(world, dataset, random_)
    elif step == "edit" and orchard:
        case = random_.choice(CASES)
        step += f" {case.name}"
        curated(store, dataset, [*case.first, *case.edits])
    elif step in ("edit", "words"):
        edit = set_(random_.choice(["dataset", *tables]), "/label", f"Named {random_.random()}")
        curated(store, dataset, [edit])
    elif step == "count":
        curated(store, dataset, [settings(random_.choice([None, 2, 3, 4, 5]), True)])
    elif step == "row ids":
        curated(store, dataset, [settings(2, random_.random() < 0.5)])
    elif step == "flag":
        flag = set_(random_.choice(tables), "withhold_under_k", random_.random() < 0.7)
        curated(store, dataset, [flag])
    elif step == "withdraw":
        labels = [label.label for label in store.labels(dataset) if not label.withdrawn]
        if len(labels) > 1:
            store.withdraw(dataset, random_.choice(labels[1:]), ADA)
    elif step == "propose":
        asks = {"descriptor": tables[0], "pointer": "/label", "value": f"No {random_.random()}"}
        proposal = ProposalInput.model_validate({**asks, "evidence": "4 of 9"})
        propose_descriptor(store, dataset, proposal, "agent:another", registry=sort.registry)
    else:
        tree = random_.choice(["tree13", "tree9"])
        erased.add(tree)
        world.reimport(dataset, varied(random_, erased), registry=REGISTRY)
        erase(store, dataset, "trees", [tree], ADA)
    return step


def hidden(world: World, dataset: str, random_: random.Random) -> None:
    """Two releases of the ledger with one import's notes, a table withheld, and one withdrawn
    between them, for which the queue of the later leaves out notes that the earlier's has (D453).
    """
    store = world.store
    about = [subject for subject in SUBJECTS if subject is not None and ":" in subject]
    rebuilt(world, dataset, random_, [ImportNote("gap", one, [text("Of it")]) for one in about])
    flags = [set_(one, "withhold_under_k", one == "audits") for one in ("audits", "invoices")]
    curated(store, dataset, [settings(3, True), *flags])
    for name in ("One", "Another"):
        curated(store, dataset, [set_("audits", "/label", name)])
    store.withdraw(dataset, store.labels(dataset)[-2].label, ADA)


def walked(root: Path, seed: int, workers: Kept, met: Met, *, hides: bool = False) -> None:
    """A history, and then its releases withdrawn one after the other, until none is left."""
    random_ = random.Random(seed)
    sort = LEDGER if seed % 2 else ORCHARD
    (root / "imports").mkdir(parents=True)
    store = Store(root / "data", clock=ticking_clock())
    world = World(root, store)
    dataset = sort.name
    floor = random_.choice([None, None, 2, 3, 4, 5])
    story = [f"seed {seed}", sort.name, f"floor {floor}"]
    erased: set[str] = set()
    begun = met.steps
    try:
        if sort is ORCHARD:
            world.publish(dataset, files())
            curated(store, dataset, BASE)
        else:
            given = ledger_of(random_).write()
            world.publish(dataset, given, registry=nl.REGISTRY, pack="notesledger")
        k = random_.choice([None, 2, 3, 4, 5])
        curated(store, dataset, [settings(k, True)])
        story.append(f"count {k}")
        if hides:
            hidden(world, dataset, random_)
            story.append("hides")
        for _ in range(random_.randrange(2, 7)):
            try:
                story.append(moved(world, sort, dataset, random_, erased))
            except REFUSALS as refused:
                story.append(f"refused {type(refused).__name__}")
                met.ways["a step is refused"] += 1
                if store.db.open_session_of(dataset) is not None:
                    opened = sessions.take_over(store, dataset, ADA)
                    sessions.discard(store, dataset, opened.handle, opened.draft, ADA)
        while store.latest(dataset) is not None:
            where = f"{', '.join(story)}, {len(store.labels(dataset))} labels, {met.steps - begun}"
            withdrawn_and_compared(store, sort, dataset, workers, floor, met, where)
    finally:
        store.close()


SEEDS = (101, 106, 118, 123, 131, 140, 183, 209)
"""Few that meet every case asserted below. A hundred (100 to 199) were walked when this
was written."""

HIDES = (209,)
"""Those that begin with what random steps seldom come to (``hidden``)."""


def test_whatever_a_withdrawal_changes_in_any_answer_is_said_before_it(tmp_path: Path) -> None:
    met = Met()
    workers = Kept()
    try:
        for seed in SEEDS:
            walked(tmp_path / str(seed), seed, workers, met, hides=seed in HIDES)
            assert not met.unsaid, met.unsaid
    finally:
        workers.stop()
    assert {*met.ways} == {
        *("the latest", "an older one", "none is left", "a step is refused"),
        "another lists fewer notes",
    }
    assert met.kinds == {*NOTE_READS}
    # Each of them is the only one to say of some part that it differs.
    assert {*met.needed} == {*SAYS}, met.needed
