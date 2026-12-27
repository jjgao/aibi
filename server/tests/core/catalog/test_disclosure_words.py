"""What is said of a change of disclosure, held to what the server serves (SPEC D467, D468).

An accept's confirmation in the web and the operator's command line have one list of fixed sentences
for the moves of a setting and the lists of names, ``web/tests/fixtures/disclosure-words.json``. The
page's test holds the page to it and ``test_changes.py`` the command line; this file holds the
sentences.

**No sentence promises that something is hidden** from every answer. A setting hides from some, and
two lists of what it leaves were each found short, so the class is closed by what a sentence may
say:

1. ``test_what_is_newly_shown_is_said``: where an accept brings a number into any answer, a sentence
   that is said there says that something may be shown. The oracle reads answers alone.
2. ``CLAIMS``: all that a sentence says *may* be so, each with a **stage** where it is.
3. ``test_no_sentence_promises_that_something_is_hidden``: no sentence has another word that rules
   something out (``ABSOLUTE``), but in the phrases of ``ALLOWED``, each with its reason; and what
   is left of it then is ``REST``, word for word.

A stage is a real store: an orchard with small cells, a release, a session whose draft is changed,
and a proposal that is accepted, under a floor of the server's or none. The draft before the accept
and after it is asked the same ``QUESTIONS`` of ``describe_dataset``, ``describe_column``,
``count_cohort``, ``run_analysis`` and ``list_analyses``, and an answer is taken apart into the
numbers it shows, each at its place; what is suppressed, pooled or refused is not there.

Mutants: the false sentences of the readings, each in the file, in the page and in the command line;
each claim left out of its sentence; a false statement with none of those words added to a sentence;
a list or a move that no longer says what may be shown.
"""

import json
import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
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
from aibi.core.schema.operator import DisclosureChange
from aibi.core.store import sessions
from aibi.core.store.changes import accept_preview
from aibi.core.store.proposals import propose_descriptor
from aibi.core.store.store import Store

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


def flagged(on: bool = True) -> Json:
    return set_("harvests", "withhold_under_k", on)


def naming(on: bool = True) -> Json:
    return set_("trees.variety", "identifier", on)


ONE_A_TREE = set_("harvests", "primary_key", ["tree_id"])
"""With it a tree has one harvest at most, which bounds the memberships (D383)."""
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
    Setting("bounded", (declared(3),), ONE_A_TREE),
    Setting("bounded no longer", (declared(3), ONE_A_TREE), MANY_A_TREE),
    Setting("a range", (declared(3),), set_("trees.height", "range", {"min": 0, "max": 20})),
    Setting("an assumption", (declared(3),), ASSUMED),
    Setting("a role", (declared(3),), set_("twins", "role", "coverage")),
    Setting("a label", (declared(3),), set_("trees", "/label", "Another label")),
]


@dataclass(frozen=True)
class Stage:
    setting: Setting
    told: DisclosureChange
    """What the accept's preview says."""
    before: Served
    after: Served
    labels: tuple[Any, Any]
    """The dataset's releases before the accept and after it."""
    readers: tuple[Served, ...] = ()
    """What a reader who names no release is served after the accept and once the session is
    published; and then what is served of the release from before."""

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
        told = accept_preview(store, dataset, draft, number, ADA, registry=REGISTRY).disclosure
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
            found.append(staged(store, kept[setting.latest], workers, setting, known))
        yield found
    finally:
        workers.stop()
        store.close()


# --- What is said ---------------------------------------------------------------------------------


def said(told: DisclosureChange) -> list[str]:
    """The sentences that are said of a change, in no order; the page's own oracle and the command
    line's test hold each of the two to print them, over every combination of the members."""
    k, rows = told.min_cell_count, told.allow_row_ids
    words = [
        f"{what}-{side}"
        for what in ("withheld", "identifiers", "memberships")
        for side in ("on", "off")
        if getattr(getattr(told, what), side)
    ]
    if told.counting:
        words.append("counted-otherwise")
    if k.before != k.after:
        off, on = k.after is None, k.before is None
        words.append("count-off" if off else "count-on" if on else "count-moves")
    if rows.before != rows.after:
        words.append("row-ids-on" if rows.after else "row-ids-off")
    if not words:
        return ["hides-same"]
    return [*words, *(["count-none"] if k.before is k.after is None else [])]


MAY_BE_SHOWN = re.compile(r"\bmay be shown\b(?! \(min_cell_count\))")
"""A sentence's claim, and not its name for the count, which is the smallest that may be shown."""


def test_what_is_newly_shown_is_said(stages: list[Stage]) -> None:
    met: set[str] = set()
    for stage in stages:
        if stage.more:
            words = {word for word in said(stage.told) if MAY_BE_SHOWN.search(WORDS[word])}
            assert words, (stage.name, sorted(stage.more)[:4])
            met |= words
    assert met == {word for word, sentence in WORDS.items() if MAY_BE_SHOWN.search(sentence)}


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
    assert name in {setting.name for setting in SETTINGS}
    return lambda stage: stage.name == name and check(stage)


FLOOR, RELEASE = "none to 3 under a floor", "none to 3 under the release's"
OFF, OFF_RELEASE = "3 to none", "3 to none under the release's"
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
            at("row ids", shows("varieties", "category")),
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
            # By a column that is made of an identifier's values, and by a coverage's scope.
            still("varieties", "sorts"),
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
    "counted-otherwise": {
        "a count, a bin or a category that is hidden before may be shown": [
            shows("plums"),
            shows(HEIGHTS, "bin"),
            shows("varieties", "category"),
        ],
        "this does not say that one is shown": [lambda stage: not stage.more],
    },
}
"""What each sentence says may be so, with checks that each hold at a stage where it is said."""


@pytest.mark.parametrize("word", CLAIMS)
def test_what_is_said_to_be_so_somewhere_is(stages: list[Stage], word: str) -> None:
    where = [stage for stage in stages if word in said(stage.told)]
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

SMALLEST = "smallest count besides 0 that may be shown (min_cell_count)"
ALLOWED: dict[str, dict[str, str]] = {
    "accept-sides": {"The accept publishes nothing": "of publishing, as tested"},
    "accept-serves": {
        "under no smaller min_cell_count than the latest published release's": "D275, as tested",
        "Readers who do not ask for it": "who, not what",
        "only if the session is published": "of publishing, as tested",
    },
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
    "counted-otherwise": {"These may be counted otherwise after": "why the claim is so"},
    "hides-same": {
        "Neither setting changes": "a setting",
        "nothing is named beside them that could show what is hidden before": "as tested",
    },
}
"""The other phrases of a sentence that have such a word, each with why it promises no hiding."""

REST = {
    "accept-sides": "Before is the draft as it is now, and after is the draft with this accepted. "
    "….",
    "accept-serves": "Once this is accepted, whoever asks for the draft is served by what holds "
    "after, but …. … are served by it …. Releases that are published already go on serving what "
    "they serve now.",
    "count-moves": "The dataset's own … changes. …, so …, and ….",
    "count-on": "The dataset declares a … after, and …. …. …, ….",
    "count-off": "The dataset … after, and one before. …, …. ….",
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
    "counted-otherwise": "…, so …. Each is named whatever its rows hold: …:",
    "hides-same": "…, and ….",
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
    for stage in stages:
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
