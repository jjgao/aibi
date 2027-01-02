"""What is said of a change of disclosure, held to what the server serves (D467, D468, D479, D481).

The web's confirmations of an accept, of an edit and of a publish and the operator's command line
have one list of fixed sentences for the moves of a setting and the lists of names,
``web/tests/fixtures/disclosure-words.json``; ``OWN`` has those that are of some writes and not of
others. The page's test holds the page to it and ``test_changes.py`` the command line; this file
holds the sentences.

**No sentence promises that something is hidden** from every answer. A setting hides from some, and
two lists of what it leaves were each found short, so the class is closed by what a sentence may
say:

1. ``test_what_is_newly_shown_is_said``: where a write brings a number into any answer, a sentence
   that is said there says that something may be shown. The oracle reads answers alone.
2. ``CLAIMS``: all that a sentence says *may* be so, each with a **stage** where it is, of each
   write that says it.
3. ``test_no_sentence_promises_that_something_is_hidden``: no sentence has another word that rules
   something out (``ABSOLUTE``), but in the phrases of ``ALLOWED``, each with its reason; and what
   is left of it then is ``REST``, word for word.

A stage is a real store: an orchard with small cells, a release, a session whose draft is changed,
and a proposal that is accepted, under a floor of the server's or none. The draft before the accept
and after it is asked the same ``QUESTIONS`` of ``describe_dataset``, ``describe_column``,
``count_cohort``, ``run_analysis`` and ``list_analyses``, and an answer is taken apart into the
numbers it shows, each at its place; what is suppressed, pooled or refused is not there. Each
stage is published too, from a release that holds what the draft held before the accept, and there
it is the reader who names no release who is asked, before the publish and after it.

Mutants: the false sentences of the readings, each in the file, in the page and in the command line;
each claim left out of its sentence; a false statement with none of those words added to a sentence;
a list or a move that no longer says what may be shown.
"""

import json
import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import batched
from pathlib import Path
from typing import Any, Literal

import pytest
from tests.core.catalog.test_disclosure_fields import (
    BASE,
    COHORTS,
    DIRECT,
    MEMBERSHIPS,
    REGISTRY,
    RUNS,
    SEASONS,
    VARIETY,
    Json,
    Kept,
    covered,
    curated,
    dist,
    files,
    graded,
    put,
    set_,
    values,
)
from tests.core.catalog.world import ADA, World, ticking_clock

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.schema.curation import ChangeRequest, ProposalInput
from aibi.core.schema.limits import MAX_COHORTS
from aibi.core.schema.operator import DisclosureChange, DraftChange, EditsPreviewRequest
from aibi.core.store import sessions
from aibi.core.store.changes import accept_preview, draft_changes, edits_preview, withdraw_preview
from aibi.core.store.proposals import propose_descriptor
from aibi.core.store.store import Store

Write = Literal["accept", "edit", "publish", "withdraw"]
WRITES: tuple[Write, ...] = ("accept", "edit", "publish", "withdraw")

FIXTURE = Path(__file__).parents[4] / "web" / "tests" / "fixtures" / "disclosure-words.json"
WORDS: dict[str, str] = json.loads(FIXTURE.read_text(encoding="utf-8"))

# --- The questions --------------------------------------------------------------------------------


def at_least(height: int) -> Json:
    return {"kind": "value", "column": "trees.height", "range": {"gte": height}}


COLUMNS = "trees.variety", "trees.height", "harvests.season"
KEYS = "keys"
"""Stands for the keys of five trees, which are written with the dataset's name."""
COUNTS: dict[str, tuple[str, Any]] = {
    "apples": ("trees", VARIETY["apple"]),
    "plums": ("trees", VARIETY["plum"]),
    "of three trees": ("trees", at_least(12)),
    "of keys": ("trees", KEYS),
    "of a sort": ("trees", {"kind": "value", "column": "trees.sort", "values": ["pear"]}),
    "trees of grade a": ("trees", graded("a")),
    "trees of grade c": ("trees", graded("c")),
    "covered in x1": (
        "trees",
        {"kind": "covered", "table": "harvests", "scope": {"season": ["x1"]}},
    ),
    "harvests": ("harvests", {"all": []}),
}
VIEWS: dict[str, tuple[str, Json]] = {
    **{
        name: RUNS[name]
        for name in (
            MEMBERSHIPS,
            "varieties",
            "existence",
            "columns",
            "members",
        )
    },
    "sorts": dist("trees.sort"),
}
QUESTIONS = {"tables", "available", *COLUMNS, *COUNTS, *VIEWS}

READ: Any = {
    **dict.fromkeys(("disclosure", "tables", "statistics", "counts"), True),
    "applicable": {"__all__": {"analysis", "status"}},
    "results": {"__all__": {"values"}},
}
"""The members of the answers that are read."""

Place = tuple[str, ...]
Shown = dict[Place, float]


@dataclass(frozen=True)
class Served:
    """What the tools answer of one draft or release: the numbers shown, by the question and the
    place in its answer, and the count that applied, as the answers state it."""

    shown: Shown
    counts: frozenset[int | None]

    def has(self, question: str) -> bool:
        assert question in QUESTIONS
        return any(place[0] == question for place in self.shown)


def listed(found: Json, name: str) -> list[Any]:
    """The items of a list, which a suppressed answer leaves out."""
    return found.get(name) or []


def column_numbers(found: Json) -> Iterator[tuple[Place, Any]]:
    """What one column of an analysis shows. A pool of categories is what hides them."""
    for one in listed(found, "categories"):
        if not one.get("other_values") and len(one["values"]) == 1:
            yield ("category", str(one["values"][0]["data"])), one["proportion"].get("numerator")
    for one in listed(found.get("histogram") or {}, "bins"):
        yield ("bin", str(one["low"]), str(one["high"])), one.get("count")
    for name in ("mean", "min", "max"):
        if name in found:
            yield ("value", name), found[name]


def view_numbers(result: Json) -> Iterator[tuple[Place, Any]]:
    for number, position in enumerate(listed(result, "positions")):
        yield ("keys",), len(listed(position, "keys")) or None
        for one in listed(position, "columns"):
            yield from (((str(number), *at), n) for at, n in column_numbers(one))
        for order, one in enumerate(listed(position, "predicates")):
            yield (str(number), str(order)), one["proportion"].get("numerator")


def described(found: Json) -> Iterator[tuple[Place, Any]]:
    spread = found["statistics"]["distribution"]
    for one in listed(spread, "categories"):
        yield ("category", one["value"]["data"]), one.get("count")
    for one in listed(spread, "bins"):
        yield ("bin", str(one.get("low")), str(one.get("high"))), one.get("count")


def served(
    store: Store,
    dataset: str,
    workers: Kept,
    floor: int | None,
    release: int | Literal["draft"] | None = None,
) -> Served:
    catalog = Catalog(store, workers=workers, registry=REGISTRY, floor=floor)
    of = dataset if release is None else f"{dataset}@{release}"
    pinned = {"dataset": dataset, **({} if release is None else {"release": release})}
    found, counts = Shown(), set[int | None]()

    def ask(tool: str, body: Json) -> Any:
        """The answer, or the paths of what it refuses."""
        answer = call(catalog, BY_NAME[tool], json.dumps(body).encode())
        if isinstance(answer, list):
            return [str(refusal.path) for refusal in answer]
        # What is not read here takes most of the time to write.
        read = json.loads(answer.model_dump_json(exclude_none=True, include=READ))
        if "disclosure" in read:
            counts.add(read["disclosure"].get("min_cell_count"))
        return read

    def keep(question: str, numbers: Iterator[tuple[Place, Any]]) -> None:
        for place, value in numbers:
            if value is not None:
                found[(question, *place)] = value

    def together(tool: str, unit: str, names: list[str]) -> None:
        """The questions of one unit in one document, and again without those that are refused."""
        while names:
            document: Json = {"aibi": "1", "dataset": of, "unit": unit}
            if tool == "count_cohort":
                keys = {"kind": "ids", "ids": [f"{dataset}:tree{n}" for n in range(1, 6)]}
                asked = {name: COUNTS[name][1] for name in names}
                document["cohorts"] = {
                    f"c{n}": {"all": [keys if clause == KEYS else clause]}
                    for n, clause in enumerate(asked.values())
                }
                uses = [{f"/cohorts/c{n}/"} for n in range(len(names))]
            else:
                views = [VIEWS[name][1] for name in names]
                document["views"] = views
                document["cohorts"] = {one: COHORTS[one] for v in views for one in v["cohorts"]}
                uses = [
                    {f"/views/{n}/", *(f"/cohorts/{one}/" for one in v["cohorts"])}
                    for n, v in enumerate(views)
                ]
            answer = ask(tool, {"document": document})
            if isinstance(answer, list):
                refused = [f"{path}/".replace("/document/", "/") for path in answer]
                left = [
                    name
                    for name, paths in zip(names, uses, strict=True)
                    if not any(at.startswith(path) for at in refused for path in paths)
                ]
                # A refusal of the unit is of every question.
                names = [] if any(at.startswith("/unit/") for at in refused) else left
                assert len(left) < len(uses) or not names, answer
                continue
            for n, name in enumerate(names):
                if tool == "count_cohort":
                    keep(
                        name, iter([((), answer["counts"][n]["count"]["population"].get("n_true"))])
                    )
                else:
                    keep(name, view_numbers(answer["results"][n]["values"]))
            return

    tables = ask("describe_dataset", dict(pinned))["tables"]
    keep("tables", (((table["id"],), table["rows"].get("count")) for table in tables))
    applicable = ask("list_analyses", dict(pinned))["applicable"]
    keep(
        "available",
        (((one["analysis"],), one["status"] != "unavailable" or None) for one in applicable),
    )
    for column in COLUMNS:
        keep(column, described(ask("describe_column", {**pinned, "column": column})))
    for tool, questions in (("count_cohort", COUNTS), ("run_analysis", VIEWS)):
        for unit in dict.fromkeys(unit for unit, _ in questions.values()):
            names = [name for name, (its, _) in questions.items() if its == unit]
            for some in batched(names, MAX_COHORTS):
                together(tool, unit, list(some))
    return Served(found, frozenset(counts))


# --- The stages -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Setting:
    name: str
    draft: tuple[Json, ...]
    """What the session changed before the accept."""
    accept: Json
    floor: int | None = None
    latest: int | None = None
    """What the latest release declares: nothing else of the release differs between stages."""
    published: bool = False
    """Whether the readers of the release are asked too, and the session is then published."""


def declared(k: int | None = None, *, rows: bool = True) -> Json:
    return set_("dataset", "disclosure", {"min_cell_count": k, "allow_row_ids": rows})


def replace_(edit: Json, value: Any) -> Json:
    return {**edit, "value": value}


def flagged(on: bool = True) -> Json:
    return set_("harvests", "withhold_under_k", on)


def naming(on: bool = True) -> Json:
    return set_("trees.variety", "identifier", on)


ONE_A_TREE = set_("harvests", "primary_key", ["tree_id"])
"""With it a tree has one harvest at most, which bounds the memberships (D383)."""
GRADE_IN_KEY = set_("harvests", "primary_key", ["harvest_id", "grade"])
HARVESTS_NAMED = set_("harvests.harvest_id", "identifier", True)
"""With it any number of harvests can have one grade, whatever the key holds (D484)."""
MANY_A_TREE = set_("harvests", "primary_key", ["harvest_id"])
THREE = set_("trees.variety", "permissible_values", values("apple", "pear", "plum"))
ASSUMED = set_("trees.variety", "assumed", {"value": "plum", "tokens": ["quince"]})
"""With it three trees are plums, and two without."""
SORT = put("column", "trees.sort", datatype="category", permissible_values=values("apple", "pear"))
SORT["descriptor"]["fields"]["derived"] = {
    "op": "value_map",
    "input": "variety",
    "map": {"apple": "apple", "pear": "pear", "plum": "pear", "quince": "pear"},
}
"""A column made of the varieties."""
SCOPED = covered(parents={**DIRECT, "scope_columns": {"season": "season"}})
"""The harvests' coverage, by the seasons of the audits."""
NAMED = naming(), set_("harvests.season", "identifier", True)

SETTINGS = [
    Setting("4 to 3", (declared(4),), declared(3)),
    Setting("3 to 2", (declared(3),), declared(2)),
    Setting("2 to 3", (declared(2),), declared(3)),
    Setting("none to 3", (), declared(3), published=True),
    Setting("none to 3 under a floor", (), declared(3), floor=2),
    Setting("none to 3 under the release's", (declared(),), declared(3), latest=2),
    Setting("3 to none", (declared(3), flagged(), ONE_A_TREE), declared()),
    Setting("3 to none under the release's", (declared(3),), declared(), latest=2),
    Setting("row ids", (declared(3, rows=False), *NAMED), declared(3)),
    Setting("row ids and no count", (declared(3, rows=False), *NAMED), declared()),
    Setting("no row ids", NAMED, declared(3, rows=False)),
    Setting("harvests withheld", (declared(3),), flagged()),
    Setting("harvests no longer", (declared(3), flagged()), flagged(False)),
    Setting("an identifier, no count", (), naming()),
    Setting("an identifier under a floor", (), naming(), floor=2),
    Setting("no identifier", (declared(3), naming()), naming(False)),
    Setting("a mark in a key", (declared(3), GRADE_IN_KEY), HARVESTS_NAMED),
    Setting("bounded", (declared(3),), ONE_A_TREE),
    Setting("bounded no longer", (declared(3), ONE_A_TREE), MANY_A_TREE),
    Setting("a range", (declared(3),), set_("trees.height", "range", {"min": 0, "max": 20})),
    Setting("an assumption", (declared(3),), ASSUMED),
    Setting("a role", (declared(3),), set_("twins", "role", "coverage")),
    Setting("a label", (declared(3),), set_("trees", "/label", "Another label")),
]


PUBLISHED = [
    *(one for one in SETTINGS if one.latest is None),
    Setting("3 to none under a floor", (declared(3),), declared(), floor=2),
]
"""The stages that are published. No count of another release applies to a release (§8.4)."""

PICKED = set_("harvests.season", "identifier", True)
UPTO: Json = {"min": 0, "max": 99}
REPLANTED = [
    Setting("a row less, and no identifier", (declared(3), PICKED), replace_(PICKED, False)),
    Setting("a row less, and an identifier", (declared(3),), PICKED),
    Setting("a row less, and no flag", (declared(3), flagged()), flagged(False)),
    Setting("a row less, and a flag", (declared(3),), flagged()),
    Setting(
        "a row less, and a range",
        (declared(3),),
        set_("harvests.kg", "range", UPTO),
    ),
]
"""Releases withdrawn, each after a re-import without two harvests of the second grade and a session
that moves another setting of the same table: of whose rows nothing else says that they differ."""


@dataclass(frozen=True)
class Stage:
    setting: Setting
    told: DisclosureChange
    """What the accept's preview says, or the listing of the draft that is published."""
    before: Served
    after: Served
    labels: tuple[Any, Any]
    """The dataset's releases before the accept and after it."""
    readers: tuple[Served, ...] = ()
    """What a reader who names no release is served after the accept and once the session is
    published; and then what is served of the release from before. Of a publish, this last alone."""
    write: Write = "accept"
    """An edit's are an accept's: ``staged`` holds the two to change the same."""

    @property
    def name(self) -> str:
        return self.setting.name

    def k(self, side: Literal["before", "after"]) -> int | None:
        """The count that applies to the draft (§8.4, D275)."""
        own = getattr(self.told.min_cell_count, side)
        given = [k for k in (self.setting.floor, self.setting.latest, own) if k is not None]
        return max(given, default=None)

    @property
    def more(self) -> set[Place]:
        """Where a number is shown after, and was not before."""
        return self.after.shown.keys() - self.before.shown.keys()

    @property
    def less(self) -> set[Place]:
        return self.before.shown.keys() - self.after.shown.keys()


def values_of(changes: Sequence[DraftChange]) -> list[tuple[str, str, Json]]:
    """What is changed, without who stated it and why, which are in no answer that is read here."""
    given: Json = {"before": {"value"}, "after": {"value"}}
    return [(one.descriptor, one.pointer, one.model_dump(include=given)) for one in changes]


Known = dict[tuple[int | None, int | None, str], Served]
"""What was asked of a draft already, by the floor, the latest release's count and what the draft's
descriptors say: the rows are the same everywhere, and the times and names of who wrote a descriptor
are in no answer that is read here."""


def staged(store: Store, dataset: str, workers: Kept, setting: Setting, known: Known) -> Stage:
    opened = sessions.open_session(store, dataset, ADA)
    given = (store, dataset, opened.handle)
    draft = opened.draft
    latest = store.latest(dataset)
    assert latest is not None

    def ask(release: int | Literal["draft"] | None = None) -> Served:
        if release != "draft":
            return served(store, dataset, workers, setting.floor, release)
        content = [
            each.model_dump_json(exclude={"curation", "version", "provenance"})
            for each in store.descriptors(store.resolve(dataset, release).manifest)
        ]
        key = setting.floor, setting.latest, json.dumps(content)
        if key not in known:
            known[key] = served(store, dataset, workers, setting.floor, release)
        return known[key]

    def change(draft: str, *edits: Json) -> str:
        request = ChangeRequest.model_validate({"edits": list(edits)})
        return sessions.change(*given, draft, request, ADA, registry=REGISTRY)

    ended = False
    try:
        if setting.draft:
            draft = change(draft, *setting.draft)
        before = ask("draft")
        readers: list[Served] = []
        labels = store.labels(dataset)
        proposed = {name: value for name, value in setting.accept.items() if name != "op"}
        wanted = ProposalInput.model_validate(proposed)
        number = propose_descriptor(store, dataset, wanted, "agent:helper", registry=REGISTRY)
        shown = accept_preview(store, dataset, draft, number, ADA, registry=REGISTRY)
        told = shown.disclosure
        asked = {"draft": draft, "edits": [setting.accept]}
        edits = EditsPreviewRequest.model_validate(asked).edits
        edited = edits_preview(store, dataset, draft, edits, ADA, registry=REGISTRY)
        assert edited.disclosure == told
        assert values_of(edited.changes) == values_of(shown.changes)
        draft = change(draft, {"op": "accept", "proposal": number})
        after, now = ask("draft"), store.labels(dataset)
        if setting.published:
            readers.append(ask())
            sessions.publish(*given, draft, ADA, registry=REGISTRY)
            ended = True
            readers += [ask(), ask(latest.label)]
        return Stage(setting, told, before, after, (labels, now), tuple(readers))
    finally:
        if not ended:
            sessions.discard(*given, draft, ADA)


def withdrawn(store: Store, dataset: str, workers: Kept, setting: Setting, was: Served) -> Stage:
    """The latest release withdrawn, of which ``was`` is what it serves."""
    latest = store.latest(dataset)
    assert latest is not None
    told = withdraw_preview(store, dataset, latest.manifest).disclosure
    assert told is not None
    labels = store.labels(dataset)
    store.withdraw(dataset, latest.manifest, ADA)
    now = served(store, dataset, workers, setting.floor)
    return Stage(setting, told, was, now, (labels, store.labels(dataset)), (), "withdraw")


def published(store: Store, dataset: str, workers: Kept, setting: Setting) -> Stage:
    """The setting's draft as the latest release, and its accept as the change of a session that is
    published. Only readers are asked: who names no release, and who names the one from before."""
    first = store.latest(dataset)
    assert first is not None
    before = served(store, dataset, workers, setting.floor)
    opened = sessions.open_session(store, dataset, ADA)
    given = (store, dataset, opened.handle)
    request = ChangeRequest.model_validate({"edits": [setting.accept]})
    draft = sessions.change(*given, opened.draft, request, ADA, registry=REGISTRY)
    told = draft_changes(store, dataset, draft).disclosure
    assert told is not None
    labels = store.labels(dataset)
    sessions.publish(*given, draft, ADA, registry=REGISTRY)
    now = store.labels(dataset)
    after = served(store, dataset, workers, setting.floor)
    kept = served(store, dataset, workers, setting.floor, first.label)
    return Stage(setting, told, before, after, (labels, now), (kept,), "publish")


@pytest.fixture(scope="module")
def stages(tmp_path_factory: pytest.TempPathFactory) -> Iterator[list[Stage]]:
    root = tmp_path_factory.mktemp("words")
    (root / "imports").mkdir()
    store = Store(root / "data", clock=ticking_clock())
    world, workers = World(root, store), Kept()
    known: Known = {}
    kept: dict[int | None, str] = {}
    found: list[Stage] = []
    try:
        # The stage that publishes is the last of its dataset.
        for setting in sorted(SETTINGS, key=lambda one: one.published):
            if setting.latest not in kept:
                dataset = kept[setting.latest] = f"orchard{len(kept)}"
                world.publish(dataset, files())
                unset = flagged(False), naming(False)
                first = [*BASE, *SEASONS, THREE, SORT, SCOPED, *unset, declared(setting.latest)]
                curated(store, dataset, first)
            stage = staged(store, kept[setting.latest], workers, setting, known)
            found += [stage, replace(stage, write="edit")]
        for number, setting in enumerate(PUBLISHED):
            dataset = f"plantation{number}"
            world.publish(dataset, files())
            unset = flagged(False), naming(False)
            first = [*BASE, *SEASONS, THREE, SORT, SCOPED, *unset, declared()]
            curated(store, dataset, first)
            if setting.draft:
                curated(store, dataset, setting.draft)
            stage = published(store, dataset, workers, setting)
            found += [stage, withdrawn(store, dataset, workers, setting, stage.after)]
        for number, setting in enumerate(REPLANTED):
            dataset = f"replanted{number}"
            world.publish(dataset, files())
            unset = flagged(False), naming(False), replace_(PICKED, False)
            curated(store, dataset, [*BASE, *SEASONS, THREE, SORT, SCOPED, *unset])
            curated(store, dataset, setting.draft)
            first = store.latest(dataset)
            assert first is not None
            fewer = files()
            kept_ = [
                line
                for line in fewer["harvests.csv"].decode().splitlines()
                if not line.startswith(("h6,", "h7,"))
            ]
            world.reimport(
                dataset,
                {**fewer, "harvests.csv": ("\n".join(kept_) + "\n").encode()},
                registry=REGISTRY,
            )
            second = store.latest(dataset)
            assert second is not None
            curated(store, dataset, [setting.accept])
            store.withdraw(dataset, second.manifest, ADA)
            was = served(store, dataset, workers, setting.floor)
            found.append(withdrawn(store, dataset, workers, setting, was))
        yield found
    finally:
        workers.stop()
        store.close()


# --- What is said ---------------------------------------------------------------------------------


OWN = {
    "accept": {"accept-sides", "accept-serves", "count-on", "count-off"},
    "edit": {"edit-sides", "edit-serves", "count-on", "count-off"},
    "publish": {"publish-sides", "publish-serves", "publish-count-on", "publish-count-off"},
    "withdraw": {
        *(word for word in WORDS if word.startswith("withdraw")),
        *("publish-count-on", "publish-count-off"),
    },
}
"""The sentences of a write that another does not say: what is before and after, who is served, and
what else can bind where a count is declared on one side alone, of a draft the latest release's
too (D275)."""


def words_of(write: Write) -> dict[str, str]:
    others = {word for one in WRITES for word in OWN[one]} - OWN[write]
    return {word: sentence for word, sentence in WORDS.items() if word not in others}


def of(stages: list[Stage], write: Write) -> list[Stage]:
    return [stage for stage in stages if stage.write == write]


def said(told: DisclosureChange, write: Write = "accept") -> list[str]:
    """The sentences that are said of a change, in no order; the page's own oracle and the command
    line's test hold each of the two to print them, over every combination of the members."""
    its = "publish-" if write in ("publish", "withdraw") else ""
    k, rows = told.min_cell_count, told.allow_row_ids
    words = [
        f"{what.replace('_', '-')}-{side}"
        for what in ("withheld", "identifiers", "memberships", "read_out")
        for side in ("on", "off")
        if getattr(getattr(told, what), side)
    ]
    if told.counting:
        words.append("counted-otherwise")
    if k.before != k.after:
        off, on = k.after is None, k.before is None
        words.append(f"{its}count-off" if off else f"{its}count-on" if on else "count-moves")
    if rows.before != rows.after:
        words.append("row-ids-on" if rows.after else "row-ids-off")
    if not words:
        return ["hides-same"]
    return [*words, *(["count-none"] if k.before is k.after is None else [])]


MAY_BE_SHOWN = re.compile(r"\bmay be shown\b(?! \(min_cell_count\))")
"""A sentence's claim, and not its name for the count, which is the smallest that may be shown."""


@pytest.mark.parametrize("write", WRITES)
def test_what_is_newly_shown_is_said(stages: list[Stage], write: Write) -> None:
    met: set[str] = set()
    for stage in of(stages, write):
        if stage.more:
            words = {word for word in said(stage.told, write) if MAY_BE_SHOWN.search(WORDS[word])}
            assert words, (stage.name, sorted(stage.more)[:4])
            met |= words
    held = words_of(write).items()
    assert met == {word for word, sentence in held if MAY_BE_SHOWN.search(sentence)}


Check = Callable[[Stage], bool]


def shows(question: str, *place: str) -> Check:
    """An answer to the question, or this of it, is newly shown."""
    return lambda stage: any(at[0] == question and {*place} <= {*at[1:]} for at in stage.more)


def loses(question: str) -> Check:
    return lambda stage: any(at[0] == question for at in stage.less)


def still(changed: str, *questions: str) -> Check:
    """``changed`` is answered no longer, and others made of the same rows or values are."""
    return lambda stage: (
        loses(changed)(stage)
        and all(stage.before.has(one) and stage.after.has(one) for one in questions)
    )


def at(name: str, check: Check) -> Check:
    assert name in {setting.name for setting in (*SETTINGS, *PUBLISHED)}
    return lambda stage: stage.name == name and check(stage)


FLOOR, RELEASE = "none to 3 under a floor", "none to 3 under the release's"
OFF, OFF_RELEASE = "3 to none", "3 to none under the release's"
OFF_FLOOR = "3 to none under a floor"
VARIETIES, HEIGHTS, SEASON = COLUMNS
CLAIMS: dict[str, dict[str, Sequence[Check]]] = {
    "count-moves": {
        "some numbers that are hidden before may be shown": [
            at("4 to 3", shows("of three trees")),
            at("2 to 3", shows(VARIETIES, "category")),
        ],
        "some that are shown may be hidden": [
            at("2 to 3", loses("plums")),
            at("3 to 2", loses(VARIETIES)),
        ],
    },
    "count-on": {
        "Some numbers that are shown before may be hidden": [at("none to 3", loses("plums"))],
        "Where the server's floor or the latest release's count hid some already, some of those "
        "may be shown": [
            at(FLOOR, shows(VARIETIES, "category")),
            at(RELEASE, shows(VARIETIES, "category")),
        ],
    },
    "count-off": {
        "Whatever that one alone hid may be shown": [
            at(OFF, shows("trees of grade c")),
            at(OFF, shows("members", "keys")),
            at(OFF_RELEASE, shows("plums")),
        ],
        "withheld tables and refused memberships among it": [
            at(OFF, shows("harvests")),
            at(OFF, shows(MEMBERSHIPS)),
        ],
        "Where the server's floor or the latest release's count applies, some numbers that are "
        "shown may be hidden": [at(OFF_RELEASE, loses(VARIETIES))],
    },
    "publish-count-on": {
        "Some numbers that are shown before may be hidden": [at("none to 3", loses("plums"))],
        "Where the server's floor hid some already, some of those may be shown": [
            at(FLOOR, shows(VARIETIES, "category")),
        ],
    },
    "publish-count-off": {
        "Whatever that one alone hid may be shown": [
            at(OFF, shows("trees of grade c")),
            at(OFF, shows("members", "keys")),
            at(OFF_FLOOR, shows("plums")),
        ],
        "withheld tables and refused memberships among it": [
            at(OFF, shows("harvests")),
            at(OFF, shows(MEMBERSHIPS)),
        ],
        "Where the server's floor applies, some numbers that are shown may be hidden": [
            at(OFF_FLOOR, loses(VARIETIES)),
        ],
    },
    "count-none": {
        "unless the server has a floor of its own": [
            at(
                "an identifier under a floor",
                lambda stage: not stage.after.has("trees of grade c"),
            ),
        ],
    },
    "row-ids-on": {
        "Units' keys and the values of identifier columns may be shown": [
            at("row ids and no count", shows("members", "keys")),
            # Under a count no distribution reads them out, whatever is allowed (D484), so only
            # without one is this seen. The sentence is said under a count too: it says more may be
            # shown than is, which errs on the side that a confirmation should.
            at("row ids and no count", shows("varieties", "category")),
        ],
        "and used to pick units": [
            at("row ids", shows("of keys")),
            at("row ids", shows("apples")),
        ],
    },
    "row-ids-off": {
        "Fewer answers may show or use units' keys and the values of identifier columns": [
            loses("members"),
            loses("of keys"),
            loses("varieties"),
        ],
        "this does not hide them from every answer": [
            # By a condition on a column that is made of an identifier's values, which no
            # distribution reads out under the count that this needs (D40, D484), and by a
            # coverage's scope.
            still("varieties", "of a sort"),
            still("apples", "covered in x1"),
        ],
    },
    "withheld-off": {
        "What that hides of them may be shown": [
            shows("tables", "harvests"),
            shows("harvests"),
            shows(SEASON),
        ],
    },
    "withheld-on": {
        "Fewer answers may show or use their rows": [
            loses("tables"),
            loses("harvests"),
            loses(SEASON),
        ],
        "this does not hide them from every answer": [
            still("harvests", "trees of grade a", MEMBERSHIPS)
        ],
    },
    "identifiers-off": {
        "The values of each one that is still there may be shown": [shows(VARIETIES)],
    },
    "identifiers-on": {
        "Fewer answers may show their values": [loses(VARIETIES)],
        "this does not hide them from every answer": [still(VARIETIES, "varieties", "sorts")],
    },
    "memberships-off": {
        "It may be shown over each one that is still there": [shows(MEMBERSHIPS)],
    },
    "memberships-on": {
        "may be refused after": [loses(MEMBERSHIPS)],
        "Fewer answers may show it": [loses(MEMBERSHIPS)],
        "this does not hide it from every answer": [still(MEMBERSHIPS, "trees of grade a")],
    },
    "read-out-on": {
        "They may be shown": [
            at("a mark in a key", shows(MEMBERSHIPS)),
            at("no identifier", shows("varieties")),
            at("no identifier", shows("sorts")),
        ],
    },
    "read-out-off": {
        "Fewer answers may show them": [loses("varieties"), loses("sorts")],
        "this does not hide them from every answer": [still("varieties", "apples", "of a sort")],
    },
    "counted-otherwise": {
        "a count, a bin or a category that is hidden before may be shown": [
            shows("plums"),
            shows(HEIGHTS, "bin"),
            shows("varieties", "category"),
        ],
        "this does not say that one is shown": [lambda stage: not stage.more],
    },
}
"""What each sentence says may be so, with checks that each hold at a stage where it is said, of an
accept, of an edit and of a publish where each says it."""


@pytest.mark.parametrize(
    ("word", "write"),
    [
        (word, write)
        for word in CLAIMS
        for write in WRITES
        # A withdrawal is between two releases, as a publish is, and has the publish's sentences.
        if word in words_of(write) and write != "withdraw"
    ],
)
def test_what_is_said_to_be_so_somewhere_is(stages: list[Stage], word: str, write: Write) -> None:
    where = [stage for stage in of(stages, write) if word in said(stage.told, write)]
    for phrase, checks in CLAIMS[word].items():
        assert WORDS[word].count(phrase) == 1, phrase
        for number, check in enumerate(checks):
            assert any(check(stage) for stage in where), (phrase, number)


ABSOLUTE = re.compile(
    r"\b(no|not|never|cannot|can|could|none|nothing|nobody|neither|nor|only|without|whole|wholly|"
    r"refuse[ds]?|withh[eo]ld\w*|hides?|hid|hidden|every|all|any|always|may|must|will|stays?|"
    r"keeps?|gone)\b",
    re.IGNORECASE,
)
"""The words that rule something out, or say that something may be so."""

OF_A_WITHDRAWAL = "held by test_withdraw_words.py"
SMALLEST = "smallest count besides 0 that may be shown (min_cell_count)"
ALLOWED: dict[str, dict[str, str]] = {
    "accept-sides": {"The accept publishes nothing": "of publishing, as tested"},
    "accept-serves": {
        "under no smaller min_cell_count than the latest published release's": "D275, as tested",
        "Readers who do not ask for it": "who, not what",
        "only if the session is published": "of publishing, as tested",
    },
    "edit-sides": {"The change publishes nothing": "of publishing, as tested"},
    "edit-serves": {
        "under no smaller min_cell_count than the latest published release's": "D275, as tested",
        "Readers who do not ask for it": "who, not what",
        "only if the session is published": "of publishing, as tested",
    },
    "publish-sides": {},
    "publish-serves": {"readers who name no release": "who, not what"},
    "count-moves": {
        SMALLEST: "what the setting is",
        "Small counts may be pooled otherwise": "why the claims are so",
    },
    "count-on": {
        SMALLEST: "what the setting is",
        "none before": "a setting",
        "since small counts may be pooled otherwise": "why the claim is so",
    },
    "count-off": {f"declares no {SMALLEST}": "a setting"},
    "publish-count-on": {
        SMALLEST: "what the setting is",
        "none before": "a setting",
        "since small counts may be pooled otherwise": "why the claim is so",
    },
    "publish-count-off": {f"declares no {SMALLEST}": "a setting"},
    "count-none": {
        "No min_cell_count is declared": "a setting",
        "Without one, a published release hides nothing for a small count": "as tested",
    },
    "row-ids-on": {"and not before": "a setting"},
    "row-ids-off": {"Row ids are not allowed after": "a setting"},
    "withheld-off": {
        "set to be withheld (withhold_under_k) before, and not after": "a setting",
    },
    "withheld-on": {
        "set to be withheld (withhold_under_k) after, and not before": "a setting",
    },
    "identifiers-off": {"and not after": "a setting"},
    "identifiers-on": {"and not before": "a setting"},
    "memberships-off": {"may be refused before, and not after": "of the rule that binds them"},
    "memberships-on": {"and not before": "of the rule that binds them"},
    "read-out-on": {
        "withholds the values of these columns before": "of the rule that binds them",
        "may tell records apart": "why it does",
        "and not after": "of the rule that binds them",
    },
    "read-out-off": {
        "withholds the values of these columns after": "of the rule that binds them",
        "may tell records apart": "why it does",
        "and not before": "of the rule that binds them",
    },
    "counted-otherwise": {"These may be counted otherwise after": "why the claim is so"},
    "hides-same": {
        "Neither setting changes": "a setting",
        "nothing is named beside them that could show what is hidden before": "as tested",
    },
    "withdraw-sides": {"readers who name no release": "who, not what"},
    "withdraw-others": {
        "keep their data and their settings": OF_A_WITHDRAWAL,
        "a table is withheld": "a setting",
        "may list fewer notes": OF_A_WITHDRAWAL,
    },
    "withdraw-tables-on": {},
    "withdraw-tables-off": {"are served no longer": "of tables, as tested"},
    "withdraw-tables-otherwise": {
        "may have rows, columns or values that this one has not": "of tables, as tested",
    },
    "withdraw-words": {},
    "withdraw-notes": {
        "may list some that it does not list for this one": OF_A_WITHDRAWAL,
        "may give the name of a source that was skipped": OF_A_WITHDRAWAL,
    },
    "withdraws": {
        "Every label of this release is withdrawn": "of labels, as tested",
        "is refused": OF_A_WITHDRAWAL,
    },
    "withdraw-final": {
        "cannot be undone, and this release is never published again": OF_A_WITHDRAWAL,
        "is refused": OF_A_WITHDRAWAL,
        "stays read": "of what was read",
    },
    "withdraw-erases-none": {
        "This erases nobody: uploads, proposals and the log stay": OF_A_WITHDRAWAL,
        "do not withdraw first": "advice",
        "is refused while the latest one holds them": OF_A_WITHDRAWAL,
        "re-import from a source without them before it": OF_A_WITHDRAWAL,
        "only the key that is given can be looked for (aibi erase --redact-only)": OF_A_WITHDRAWAL,
    },
    "withdraw-next": {},
    "withdraw-none": {
        "No release is left": "of labels, as tested",
        "without the curation and the settings of the releases before": OF_A_WITHDRAWAL,
    },
}
"""The other phrases of a sentence that have such a word, each with why it promises no hiding."""

REST = {
    "accept-sides": "Before is the draft as it is now, and after is the draft with this accepted. "
    "….",
    "accept-serves": "Once this is accepted, whoever asks for the draft is served by what holds "
    "after, but …. … are served by it …. Releases that are published already go on serving what "
    "they serve now.",
    "edit-sides": "Before is the draft as it is now, and after is the draft with this change. ….",
    "edit-serves": "Once this change is made, whoever asks for the draft is served by what holds "
    "after, but …. … are served by it …. Releases that are published already go on serving what "
    "they serve now.",
    "publish-sides": "Before is the latest published release, which the session was opened from. "
    "After is the draft, as the next release.",
    "publish-serves": "Once this is published, … are served by what holds after. Releases that are "
    "published already go on serving what they serve now.",
    "count-moves": "The dataset's own … changes. …, so …, and ….",
    "count-on": "The dataset declares a … after, and …. …. …, ….",
    "count-off": "The dataset … after, and one before. …, …. ….",
    "publish-count-on": "The dataset declares a … after, and …. …. …, ….",
    "publish-count-off": "The dataset … after, and one before. …, …. ….",
    "count-none": "… before or after. …, ….",
    "row-ids-on": "Row ids are allowed after, … (allow_row_ids). …, ….",
    "row-ids-off": "…, and are before (allow_row_ids). …; ….",
    "withheld-off": "These tables are …. …:",
    "withheld-on": "These tables are …. …; …:",
    "identifiers-off": "These columns are identifiers before, …. …:",
    "identifiers-on": "These columns are identifiers after, …. …; …:",
    "memberships-off": "Under a smallest count, how units spread over the categories of these "
    "relationships' rows …. …:",
    "memberships-on": "Under a smallest count, how units spread over the categories of these "
    "relationships' rows …, …. …; …:",
    "read-out-on": "Under a smallest count, a distribution or a comparison …, because they …, …. "
    "…:",
    "read-out-off": "Under a smallest count, a distribution or a comparison …, because they …, …. "
    "…; …:",
    "counted-otherwise": "…, so …. Each is named whatever its rows hold: …:",
    "hides-same": "…, and ….",
    "withdraw-sides": "Before is this release, the latest published one. After is the one served "
    "next, which … are then served.",
    "withdraw-others": "The other published releases …. Where …, a later one … of its import.",
    "withdraw-tables-on": "These tables are served again:",
    "withdraw-tables-off": "These tables …:",
    "withdraw-tables-otherwise": "The rows of these tables are stored otherwise; the release "
    "served next …:",
    "withdraw-words": "What is said of these differs, or one of the two releases alone has them: a "
    "label, a definition, a description, terms of use, a type or another field, a setting named "
    "above, or who stated a thing and whether it is confirmed. Readers are then served what the "
    "release served next says, also where that was corrected or taken out since:",
    "withdraw-notes": "The curation queue then takes its notes of the import from the release "
    "served next, and …. A note …, or a name that a table or a column had in it.",
    "withdraws": "…. Whoever names it then …, and its data is deleted, but for what "
    "another published release has too.",
    "withdraw-final": "This …: a re-import that would give the same one …. What was read before ….",
    "withdraw-erases-none": "…. If somebody is to be erased, …: an erasure (aibi erase) finds "
    "their rows, and what else names them, in the releases that are published, and withdraws those "
    "that hold them. It …: …. Of a release withdrawn before, ….",
    "withdraw-next": "The next session starts from the release served next, and a re-import "
    "carries over what that one says.",
    "withdraw-none": "…. An import under this id starts anew, …, from the command line alone "
    "(aibi import --after-withdrawal).",
}
"""What is left of each sentence, written by hand, with … where a claim or an allowed phrase stood.
A word list cannot know every way to say something false, so all else that a sentence says is
here."""


def test_no_sentence_promises_that_something_is_hidden() -> None:
    """What a sentence rules out is a setting, a publish or a thing that is tested, and all
    else that it says may be so is a claim with a stage. The rest is ``REST``, word for word."""
    assert {*ALLOWED} == {*REST} == {*WORDS}
    for word, sentence in WORDS.items():
        for phrase in (*CLAIMS.get(word, ()), *ALLOWED[word]):
            assert sentence.count(phrase) == 1, (word, phrase)
            sentence = sentence.replace(phrase, "…")
        assert not ABSOLUTE.search(sentence), (word, sentence)
        assert sentence == REST[word], word


def test_who_is_served_what_is_as_it_is_said(stages: list[Stage]) -> None:
    """What the phrases of ``ALLOWED`` that are tested say."""
    met: set[str] = set()
    for stage in of(stages, "accept"):
        assert stage.labels[0] == stage.labels[1], stage.name
        assert stage.before.counts == {stage.k("before")}, stage.name
        assert stage.after.counts == {stage.k("after")}, stage.name
        if stage.k("after") is None:
            # A small count, a withheld table and a bounded relationship are all served.
            assert stage.after.has("trees of grade c"), stage.name
            assert stage.after.has("harvests"), stage.name
            assert stage.after.has(MEMBERSHIPS), stage.name
            met.add("no count")
        if said(stage.told) == ["hides-same"]:
            assert stage.before == stage.after
            met.add("the same")
        if stage.readers:
            accepted, published, first = stage.readers
            assert accepted == first != published == stage.after
            met.add("published")
        if stage.setting.latest is not None and stage.told.min_cell_count.after is None:
            assert stage.k("after") == stage.setting.latest
            met.add("the release's count")
    assert met == {"no count", "the same", "published", "the release's count"}


def test_who_is_served_what_once_a_draft_is_published_is_as_it_is_said(stages: list[Stage]) -> None:
    """Before is the release the session was opened from and after the next one, which is served to
    who names none; the one from before serves what it did, to the number."""
    met: set[str] = set()
    for stage in of(stages, "publish"):
        was, now = stage.labels
        assert now[:-1] == was, stage.name
        assert stage.before.counts == {stage.k("before")}, stage.name
        assert stage.after.counts == {stage.k("after")}, stage.name
        assert stage.readers == (stage.before,), stage.name
        if stage.k("after") is None:
            assert stage.after.has("trees of grade c"), stage.name
            assert stage.after.has("harvests"), stage.name
            assert stage.after.has(MEMBERSHIPS), stage.name
            met.add("no count")
        if said(stage.told, "publish") == ["hides-same"]:
            assert stage.before == stage.after
            met.add("the same")
        if stage.more or stage.less:
            met.add("another")
    assert met == {"no count", "the same", "another"}


def test_a_withdrawal_serves_again_what_was_served_before_the_publish(
    stages: list[Stage],
) -> None:
    """Of every stage that was published: question for question, and by what the preview says is
    the publish's change turned round."""
    before = {stage.name: stage for stage in of(stages, "publish")}
    undone = [stage for stage in of(stages, "withdraw") if stage.name in before]
    assert len(undone) == len(before)
    for stage in undone:
        assert stage.after == before[stage.name].before, stage.name
        was, now = stage.labels
        assert now[:-1] == was[:-1], stage.name
        assert now[-1].withdrawn
        assert not was[-1].withdrawn
        given, taken = before[stage.name].told, stage.told
        assert taken.min_cell_count.before == given.min_cell_count.after
        assert taken.withheld.on == given.withheld.off
        assert {*taken.counting} >= {*given.counting}


def test_rows_that_come_back_are_said_to_whatever_else_is_named_of_their_table(
    stages: list[Stage],
) -> None:
    replanted = [s for s in of(stages, "withdraw") if s.setting in REPLANTED]
    assert len(replanted) == len(REPLANTED)
    for stage in replanted:
        assert "harvests" in stage.told.counting, stage.name
    # A count that two harvests less had hidden.
    assert sum(any("b" in place for place in stage.more) for stage in replanted) >= 2
