"""What an accept's confirmation says of what is hidden, held to what the server serves (SPEC D467,
D468).

The confirmation has a fixed sentence for each move of a setting, each list of names and who is
served. ``web/tests/fixtures/disclosure-words.json`` has them: the web's test holds what the page
renders to that file, and this one holds the file to the server. ``CLAIMS`` takes each sentence
apart into what it claims, and the parts together are the sentence, so that no word of it changes
without its claim. The command line's lines make the same claims in their own words
(``cli._DISCLOSED``), and are held by the same checks.

Each **stage** is a real store: an orchard with small cells, a release, a session whose draft is
changed, and a proposal that is accepted, under a floor of the server's or none. The draft before
the accept and after it is asked the same questions (``QUESTIONS``) of ``describe_dataset``,
``describe_column``, ``count_cohort``, ``run_analysis`` (each disclosed analysis, and one that a
count refuses) and ``list_analyses``. An answer is taken apart into the numbers it shows, each at
its place; what is suppressed, pooled or refused is not there.

A claim has two sides, either or both. ``always`` must hold at every stage where the sentence is
said: "the catalogue shows no distribution". ``once`` must hold at one of them at least, since the
sentence says that something **may** be: "may be shown", "may still count". And
``test_what_is_shown_that_was_hidden_is_said`` holds what is left out: where a number is shown
after and was not before, one of the sentences that are said there says that it may be.

The oracle's own reading of the rule is ``k_of`` (§8.4, D275): the largest of the floor, what the
side declares and what the latest release does. When a word is said is ``SAID``, which the web's
own test holds for the page over every combination.

Mutants: every sentence of round 4's review as it stood (an ``on`` list that hides all; a higher
count, or a first one, that only hides; row ids that open nothing of the identifier columns), each
claim turned round, and the server's rules left out one by one.
"""

import json
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast

import pytest
from tests.core.catalog.test_disclosure_fields import (
    BASE,
    COHORTS,
    LINK,
    MEMBERSHIPS,
    REGISTRY,
    RUNS,
    SEASONS,
    VARIETY,
    Json,
    Kept,
    curated,
    files,
    graded,
    set_,
    values,
)
from tests.core.catalog.world import ADA, World, ticking_clock

from aibi.core.catalog.service import Catalog
from aibi.core.catalog.tools import BY_NAME, call
from aibi.core.operator import cli
from aibi.core.schema.curation import ChangeRequest, ProposalInput
from aibi.core.schema.operator import DisclosureChange
from aibi.core.store import sessions
from aibi.core.store.changes import accept_preview
from aibi.core.store.proposals import propose_descriptor
from aibi.core.store.store import Store

FIXTURE = Path(__file__).parents[4] / "web" / "tests" / "fixtures" / "disclosure-words.json"
WORDS: dict[str, str] = json.loads(FIXTURE.read_text(encoding="utf-8"))
SAID_BY_THE_CLI: Mapping[str, str] = cli._DISCLOSED  # pyright: ignore[reportPrivateUsage]

# --- The questions --------------------------------------------------------------------------------

VARIETIES, SEASON, HEIGHTS = "column trees.variety", "column harvests.season", "column trees.height"


def at_least(height: int) -> Json:
    return {"kind": "value", "column": "trees.height", "range": {"gte": height}}


QUESTIONS: dict[str, tuple[str, Any]] = {
    "tables": ("describe_dataset", None),
    VARIETIES: ("describe_column", "trees.variety"),
    SEASON: ("describe_column", "harvests.season"),
    HEIGHTS: ("describe_column", "trees.height"),
    "available": ("list_analyses", None),
    "apples": ("count_cohort", ("trees", VARIETY["apple"])),
    "plums": ("count_cohort", ("trees", VARIETY["plum"])),
    "of three trees": ("count_cohort", ("trees", at_least(12))),
    "of no tree": ("count_cohort", ("trees", at_least(99))),
    "of keys": ("count_cohort", ("trees", "keys")),
    "trees of grade a": ("count_cohort", ("trees", graded("a"))),
    "trees of grade c": ("count_cohort", ("trees", graded("c"))),
    "covered": ("count_cohort", ("trees", {"kind": "covered", "table": "harvests"})),
    "harvests": ("count_cohort", ("harvests", None)),
    **{
        name: ("run_analysis", RUNS[name])
        for name in (
            MEMBERSHIPS,
            "varieties",
            "grades of harvests",
            "heights in bins",
            "existence",
            "columns",
            "members",
        )
    },
}
IDENTIFYING = "varieties", "apples", "plums", "existence", "columns"
"""The questions that show or test the varieties, which some stages make an identifier column."""

Place = tuple[str, ...]
Shown = dict[Place, float]


@dataclass(frozen=True)
class Served:
    """What the tools answer of one draft or release: the numbers shown, by the question and the
    place in its answer; the code of each refusal, or why a column has no distribution; and the
    count that applied, as each answer states it."""

    shown: Shown
    refused: dict[str, str]
    counts: frozenset[int | None]

    def has(self, question: str) -> bool:
        return any(place[0] == question for place in self.shown)

    def of(self, question: str) -> Shown:
        return {place: value for place, value in self.shown.items() if place[0] == question}


def category(values_: Sequence[Json]) -> str:
    return " ".join(str(value["data"]) for value in values_)


def column_numbers(found: Json) -> Iterator[tuple[Place, Any]]:
    """What one column of an analysis shows. A pool of categories is what hides them."""
    for one in found.get("categories", ()):
        if not one.get("other_values") and len(one["values"]) == 1:
            yield ("category", category(one["values"])), one["proportion"]["numerator"]
    for one in found.get("histogram", {}).get("bins", ()):
        yield ("bin", str(one["low"]), str(one["high"])), one["count"]
    for name in ("mean", "min", "max"):
        if name in found:
            yield ("value", name), found[name]


def numbers(tool: str, found: Json) -> Iterator[tuple[Place, Any]]:
    """The numbers of an answer at their places, ``None`` where one is suppressed."""
    if tool == "describe_dataset":
        for table in found["tables"]:
            yield (table["id"],), table["rows"]["count"]
    elif tool == "describe_column":
        spread = found["statistics"]["distribution"]
        for one in spread.get("categories", ()):
            yield ("category", one["value"]["data"]), one["count"]
        for one in spread.get("bins", ()):
            yield ("bin", str(one.get("low")), str(one.get("high"))), one["count"]
    elif tool == "list_analyses":
        for one in found["applicable"]:
            yield (one["analysis"],), None if one["status"] == "unavailable" else 1
    elif tool == "count_cohort":
        yield (), found["counts"][0]["count"]["population"]["n_true"]
    else:
        result = found["results"][0]["values"]
        yield ("keys",), len(result["positions"][0].get("keys", ())) or None
        for number, position in enumerate(result.get("positions", ())):
            for one in position.get("columns", ()):
                yield from ((((str(number), *at)), n) for at, n in column_numbers(one))
            for order, one in enumerate(position.get("predicates", ())):
                yield (str(number), str(order)), one["proportion"]["numerator"]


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
    found, refused, counts = Shown(), dict[str, str](), set[int | None]()
    for question, (tool, given) in QUESTIONS.items():
        body: Json = dict(pinned)
        if tool == "describe_column":
            body["column"] = given
        elif tool == "count_cohort":
            unit, clause = given
            if clause == "keys":
                clause = {"kind": "ids", "ids": [f"{dataset}:tree{n}" for n in range(1, 6)]}
            cohort = {"all": [] if clause is None else [clause]}
            body = {"aibi": "1", "dataset": of, "unit": unit, "cohorts": {"one": cohort}}
        elif tool == "run_analysis":
            unit, view = given
            cohorts = {name: COHORTS[name] for name in view["cohorts"]}
            body = {"aibi": "1", "dataset": of, "unit": unit, "cohorts": cohorts, "views": [view]}
        if "aibi" in body:
            body = {"document": body}
        answer = call(catalog, BY_NAME[tool], json.dumps(body).encode())
        if isinstance(answer, list):
            refused[question] = str(answer[0].code)
            continue
        read = json.loads(answer.model_dump_json())
        if "disclosure" in read:
            counts.add(read["disclosure"]["min_cell_count"])
        if tool == "describe_column" and read["statistics"]["distribution"]["kind"] == "none":
            refused[question] = read["statistics"]["distribution"]["reason"]
        for place, value in numbers(tool, read):
            if value is not None:
                found[(question, *place)] = value
    return Served(found, refused, frozenset(counts))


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


def flagged(table: str, on: bool = True) -> Json:
    return set_(table, "withhold_under_k", on)


def naming(on: bool = True) -> Json:
    return set_("trees.variety", "identifier", on)


ONE_A_TREE = set_("harvests", "primary_key", ["tree_id"])
"""With it a tree has one harvest at most, which bounds the memberships (D383)."""
MANY_A_TREE = set_("harvests", "primary_key", ["harvest_id"])
RANGED = set_("trees.height", "range", {"min": 0, "max": 20})
THREE = set_("trees.variety", "permissible_values", values("apple", "pear", "plum"))
TWO = set_("trees.variety", "permissible_values", values("apple", "pear"))
ASSUMED = set_("trees.variety", "assumed", {"value": "plum", "tokens": ["quince"]})
"""With it three trees are plums, and two without."""

SETTINGS = [
    Setting("4 to 3", (declared(4),), declared(3)),
    Setting("4 to 3 under a floor", (declared(4),), declared(3), floor=5),
    Setting("4 to 3 under the release's", (), declared(3), latest=4, published=True),
    Setting("3 to none", (declared(3), flagged("harvests")), declared(), published=True),
    Setting("3 to none, bounded", (declared(3), ONE_A_TREE), declared()),
    Setting("3 to none under a floor", (declared(3), flagged("harvests")), declared(), floor=3),
    Setting("3 to none under the release's", (), declared(), latest=3),
    Setting("2 to 3", (declared(2),), declared(3)),
    Setting("3 to 4", (declared(3),), declared(4), published=True),
    Setting("none to 3", (), declared(3), published=True),
    Setting("none to 3 under a floor", (), declared(3), floor=2),
    Setting("none to 3 under the release's", (declared(),), declared(3), latest=2),
    Setting("row ids", (declared(3, rows=False), naming()), declared(3)),
    Setting("row ids and no count", (declared(3, rows=False), naming()), declared()),
    Setting("row ids under a floor", (declared(3, rows=False), naming()), declared(), floor=2),
    Setting("no row ids", (declared(3), naming()), declared(3, rows=False)),
    Setting("no row ids, first count", (naming(),), declared(3, rows=False)),
    Setting("harvests withheld", (declared(3),), flagged("harvests")),
    Setting("harvests withheld, no count", (), flagged("harvests")),
    Setting("harvests withheld under a floor", (), flagged("harvests"), floor=3),
    Setting("trees withheld", (declared(3),), flagged("trees")),
    Setting("harvests no longer", (declared(3), flagged("harvests")), flagged("harvests", False)),
    Setting("harvests no longer, no count", (flagged("harvests"),), flagged("harvests", False)),
    Setting("an identifier", (declared(3),), naming()),
    Setting("an identifier, no count", (), naming()),
    Setting("an identifier, no row ids", (declared(3, rows=False),), naming()),
    Setting("no identifier", (declared(3), naming()), naming(False)),
    Setting("no identifier, no row ids", (declared(3, rows=False), naming()), naming(False)),
    Setting("bounded", (declared(3),), ONE_A_TREE),
    Setting("bounded, no count", (), ONE_A_TREE),
    Setting("bounded under a floor", (), ONE_A_TREE, floor=3),
    Setting("bounded no longer", (declared(3), ONE_A_TREE), MANY_A_TREE),
    Setting("bounded no longer, no count", (ONE_A_TREE,), MANY_A_TREE),
    Setting("a range", (declared(3),), RANGED),
    Setting("a value", (declared(3),), TWO),
    Setting("an assumption", (declared(3),), ASSUMED),
    Setting("a role", (declared(3),), set_("twins", "role", "coverage")),
    Setting("a label", (declared(3),), set_("trees", "/label", "Another label")),
    Setting("a label, no count", (), set_("trees", "/label", "Another label")),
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
    """What a reader who names no release is served before the accept, after it and once the session
    is published; and then of the first release."""

    @property
    def name(self) -> str:
        return self.setting.name

    def k(self, side: Literal["before", "after"]) -> int | None:
        """The count that applies to the draft (§8.4, D275)."""
        own = getattr(self.told.min_cell_count, side)
        return max(
            (one for one in (self.setting.floor, self.setting.latest, own) if one is not None),
            default=None,
        )

    @property
    def more(self) -> set[Place]:
        """Where a number is shown after, and was not before."""
        return self.after.shown.keys() - self.before.shown.keys()

    @property
    def less(self) -> set[Place]:
        return self.before.shown.keys() - self.after.shown.keys()


Known = dict[tuple[int | None, int | None, str], Served]


def staged(store: Store, dataset: str, workers: Kept, setting: Setting, known: Known) -> Stage:
    def ask(release: int | Literal["draft"] | None = None) -> Served:
        return served(store, dataset, workers, setting.floor, release)

    opened = sessions.open_session(store, dataset, ADA)
    given = (store, dataset, opened.handle)
    draft = opened.draft
    latest = store.latest(dataset)
    assert latest is not None

    def change(draft: str, *edits: Json) -> str:
        request = ChangeRequest.model_validate({"edits": list(edits)})
        return sessions.change(*given, draft, request, ADA, registry=REGISTRY)

    ended = False
    try:
        if setting.draft:
            draft = change(draft, *setting.draft)
        # The same edits of the same release: another session's draft differs in its times alone.
        start = (setting.floor, setting.latest, json.dumps(setting.draft))
        before = known[start] = known.get(start) or ask("draft")
        readers = [ask()] if setting.published else []
        labels = store.labels(dataset)
        proposed = {name: value for name, value in setting.accept.items() if name != "op"}
        number = propose_descriptor(
            store,
            dataset,
            ProposalInput.model_validate(proposed),
            "agent:helper",
            registry=REGISTRY,
        )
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
    kept: dict[int | None, str] = {}
    known: Known = {}
    found: list[Stage] = []
    try:
        for number, setting in enumerate(SETTINGS):
            # A stage that publishes has a dataset of its own; the others leave theirs as it was.
            dataset = None if setting.published else kept.get(setting.latest)
            if dataset is None:
                dataset = f"orchard{number:02d}"
                world.publish(dataset, files())
                curated(store, dataset, [*BASE, *SEASONS, THREE, declared(setting.latest)])
                if not setting.published:
                    kept[setting.latest] = dataset
            found.append(staged(store, dataset, workers, setting, known))
        yield found
    finally:
        workers.stop()
        store.close()


# --- The claims -----------------------------------------------------------------------------------

Check = Callable[[Stage], bool]


@dataclass(frozen=True)
class Claim:
    text: str
    """Of the page's sentence."""
    always: Check | None = None
    once: Sequence[Check] = ()


def counted(place: Place) -> bool:
    return QUESTIONS[place[0]][0] == "count_cohort"


def of_kind(kind: str) -> Callable[[Place], bool]:
    return lambda place: kind in place[1:]


def some(places: str, holds: Callable[[Place], bool]) -> Check:
    return lambda stage: any(holds(place) for place in getattr(stage, places))


def from_(question: str) -> Callable[[Place], bool]:
    return lambda place: place[0] == question


def moves(before: bool, after: bool) -> Check:
    """Whether a count is declared before, and after."""
    return lambda stage: (
        (
            stage.told.min_cell_count.before is not None,
            stage.told.min_cell_count.after is not None,
        )
        == (before, after)
    )


def smallest(stage: Stage) -> bool:
    """No count from 1 to under the one that applies is shown, on either side; and 0 is."""
    sides = (stage.k("before"), stage.before), (stage.k("after"), stage.after)
    return all(
        found.shown[("of no tree",)] == 0
        and not any(
            0 < value < (k or 1)
            for place, value in found.shown.items()
            if place[0] != "available" and "value" not in place
        )
        for k, found in sides
    )


def floored(stage: Stage) -> bool:
    """What the floor hides stays hidden: where it is the count on both sides nothing differs."""
    floor, was = stage.setting.floor, stage.told.min_cell_count.before
    return floor is None or was is None or floor < was or not (stage.more or stage.less)


def everything(stage: Stage) -> bool:
    """Nothing is hidden for a small count where none applies: no number is missing, no table is
    withheld and no question refused for a count."""
    if stage.k("after") is not None:
        return True
    return hides_nothing(stage.after)


def hides_nothing(found: Served) -> bool:
    rows = {place for place in found.shown if place[0] == "tables"}
    counted_ = {name for name, (tool, _) in QUESTIONS.items() if tool == "count_cohort"}
    return (
        len(rows) == 6
        and all(found.has(name) or found.refused.get(name) == ROW_IDS for name in counted_)
        and not {"WITHHELD_UNDER_K", "INVALID_UNIT"} & {*found.refused.values()}
    )


ROW_IDS = "ROW_IDS_NOT_ALLOWED"


def shut(found: Served) -> bool:
    asked = *IDENTIFYING, "of keys", "members"
    return all(found.refused.get(question) == ROW_IDS for question in asked)


def marked(found: Served) -> bool:
    """Whether the catalogue calls the varieties an identifier column's."""
    return found.refused.get(VARIETIES) == "identifier"


def listed_only_without_a_count(stage: Stage) -> bool:
    return stage.after.has("members") == (stage.k("after") is None)


def withheld(found: Served, table: str) -> bool:
    """Nothing in the catalogue of the table or its columns, and it is no unit."""
    column, unit = {
        "harvests": (SEASON, "harvests"),
        "trees": (VARIETIES, "apples"),
    }[table]
    return (
        ("tables", table) not in found.shown
        and not found.has(column)
        and found.refused.get(unit) == "INVALID_UNIT"
    )


def where_a_count_applies(side: Literal["on", "off"], what: str) -> Check:
    """Withheld on the side that is said, exactly where a count applies there."""

    def holds(stage: Stage) -> bool:
        ids = getattr(getattr(stage.told, what), side)
        mine, other = (stage.after, stage.before) if side == "on" else (stage.before, stage.after)
        k = stage.k("after" if side == "on" else "before")
        if what == "withheld":
            return all(withheld(mine, one) == (k is not None) for one in ids) and not any(
                withheld(other, one) for one in ids
            )
        assert ids == [LINK]
        return (mine.refused.get(MEMBERSHIPS) == "WITHHELD_UNDER_K") == (k is not None) and (
            MEMBERSHIPS not in other.refused
        )

    return holds


def without_a_count(stage: Stage) -> bool:
    return stage.k("before") is not None or stage.k("after") is not None or not stage.more


def by_the_released(stage: Stage) -> bool:
    """The answers of the draft state the count that applies, the latest release's at least."""
    return stage.before.counts == {stage.k("before")} and stage.after.counts == {stage.k("after")}


def only_once_published(stage: Stage) -> bool:
    if not stage.readers:
        return True
    was, still, then, _ = stage.readers
    # A release that is published is under its own count, no longer that of the one before.
    own = stage.told.min_cell_count.after == stage.k("after")
    return was == still and (not own or then == stage.after)


POOLED = (
    "Counts and values that are shown before may be hidden, and some that are hidden may be shown, "
    "since small counts are pooled otherwise."
)
POOLS = Claim(
    POOLED,
    once=[
        some("less", counted),
        some("less", of_kind("category")),
        some("more", of_kind("category")),
    ],
)
CLAIMS: dict[str, list[Claim]] = {
    "accept-sides": [
        Claim(
            "Before is the draft as it is now, and after is the draft with this accepted.",
            always=by_the_released,
        ),
        Claim("The accept publishes nothing.", always=lambda s: s.labels[0] == s.labels[1]),
    ],
    "accept-serves": [
        Claim(
            "Once this is accepted, whoever asks for the draft is served by what holds after, but "
            "under no smaller min_cell_count than the latest published release's.",
            always=by_the_released,
            once=[
                lambda s: bool(s.more),
                lambda s: s.setting.latest == s.k("after") != s.told.min_cell_count.after,
            ],
        ),
        Claim(
            "Readers who do not ask for it are served by it only if the session is published.",
            always=only_once_published,
            once=[lambda s: bool(s.readers) and s.readers[1] != s.readers[2] == s.after],
        ),
        Claim(
            "Releases that are published already go on serving what they serve now.",
            always=lambda s: not s.readers or s.readers[3] == s.readers[0],
            once=[lambda s: bool(s.readers) and s.readers[2] != s.readers[3]],
        ),
    ],
    "count-lower": [
        Claim(
            "The smallest count that is shown, besides 0 (min_cell_count), is lower after.",
            always=smallest,
            once=[lambda s: cast(int, s.k("after")) < cast(int, s.k("before"))],
        ),
        Claim(
            "Counts and values that are hidden before may be shown, but for what the server's own "
            "floor hides.",
            always=floored,
            once=[some("more", counted), some("more", of_kind("category"))],
        ),
    ],
    "count-off": [
        Claim(
            "No smallest count that is shown (min_cell_count) is declared after, and one is "
            "before.",
            always=moves(True, False),
        ),
        Claim(
            "Whatever that one hides may be shown,",
            always=everything,
            once=[
                some("more", from_("trees of grade c")),
                some("more", from_(MEMBERSHIPS)),
                some("more", from_("members")),
                some("more", of_kind("value")),
            ],
        ),
        Claim(
            "withheld tables among it,",
            once=[lambda s: withheld(s.before, "harvests") and s.after.has(SEASON)],
        ),
        Claim(
            "but for what the server's own floor hides.",
            always=floored,
            once=[lambda s: withheld(s.after, "harvests")],
        ),
    ],
    "count-higher": [
        Claim(
            "The smallest count that is shown, besides 0 (min_cell_count), is higher after.",
            always=smallest,
            once=[lambda s: cast(int, s.k("after")) > cast(int, s.k("before"))],
        ),
        POOLS,
    ],
    "count-on": [
        Claim(
            "A smallest count that is shown, besides 0 (min_cell_count), is declared after, and "
            "none is before.",
            always=lambda s: moves(False, True)(s) and smallest(s),
        ),
        POOLS,
    ],
    "count-none": [
        Claim("No min_cell_count is declared before or after.", always=moves(False, False)),
        Claim(
            "Without one, a published release hides nothing for a small count,",
            always=everything,
            once=[lambda s: s.k("after") is None],
        ),
        Claim(
            "unless the server has a floor of its own.",
            once=[lambda s: s.setting.floor is not None and not hides_nothing(s.after)],
        ),
    ],
    "row-ids-on": [
        Claim(
            "Row ids are allowed after, and not before (allow_row_ids).",
            always=lambda s: shut(s.before),
        ),
        Claim(
            "Units may be picked by their keys, and the values of identifier columns shown and "
            "tested.",
            always=lambda s: ROW_IDS not in s.after.refused.values(),
            once=[some("more", from_(one)) for one in ("of keys", "varieties", "apples")],
        ),
        Claim(
            "Units are listed only where neither a min_cell_count nor the server's own floor "
            "applies.",
            always=listed_only_without_a_count,
            once=[some("more", from_("members")), lambda s: not s.after.has("members")],
        ),
    ],
    "row-ids-off": [
        Claim(
            "Row ids are not allowed after, and are before (allow_row_ids).",
            always=lambda s: ROW_IDS not in s.before.refused.values(),
        ),
        Claim(
            "Units may be neither picked by their keys nor listed, and no question may show or "
            "test the values of identifier columns.",
            always=lambda s: shut(s.after) and not s.after.has(VARIETIES),
            once=[some("less", from_(one)) for one in ("of keys", "varieties", "members")],
        ),
    ],
    "withheld-off": [
        Claim(
            "These tables are withheld before, wherever a min_cell_count or the server's own floor "
            "applies, and not after.",
            always=where_a_count_applies("off", "withheld"),
        ),
        Claim(
            "What is hidden of them may be shown:",
            always=without_a_count,
            once=[some("more", from_(one)) for one in ("tables", SEASON, "grades of harvests")],
        ),
    ],
    "withheld-on": [
        Claim(
            "These tables are withheld after, wherever a min_cell_count or the server's own floor "
            "applies, and not before.",
            always=where_a_count_applies("on", "withheld"),
        ),
        Claim(
            "The catalogue shows no statistics of them, and their rows cannot be the units,",
            always=where_a_count_applies("on", "withheld"),
            once=[some("less", from_(one)) for one in ("tables", SEASON, "grades of harvests")],
        ),
        Claim(
            "but other answers may still count these rows:",
            once=[
                lambda s: withheld(s.after, "harvests") and s.after.has("trees of grade a"),
                lambda s: withheld(s.after, "harvests") and s.after.has(MEMBERSHIPS),
            ],
        ),
    ],
    "identifiers-off": [
        Claim(
            "These columns are identifiers before, and not after.",
            always=lambda s: (
                "trees.variety" not in s.told.identifiers.off
                or (marked(s.before) and not marked(s.after))
            ),
        ),
        Claim(
            "The values of each one that is still there may be shown:",
            once=[some("more", from_(VARIETIES)), some("more", from_("varieties"))],
        ),
    ],
    "identifiers-on": [
        Claim(
            "These columns are identifiers after, and not before.",
            always=lambda s: (
                "trees.variety" not in s.told.identifiers.on
                or (marked(s.after) and not marked(s.before))
            ),
        ),
        Claim(
            "The catalogue shows no distribution of their values,",
            always=lambda s: (
                "trees.variety" not in s.told.identifiers.on or not s.after.has(VARIETIES)
            ),
            once=[some("less", from_(VARIETIES))],
        ),
        Claim(
            "but an analysis may,",
            once=[
                lambda s: (
                    not s.after.has(VARIETIES)
                    and s.after.of("varieties").get(("varieties", "0", "category", "apple")) == 7
                )
            ],
        ),
        Claim(
            "unless row ids are not allowed:",
            always=lambda s: s.told.allow_row_ids.after or shut(s.after),
            once=[lambda s: not s.told.allow_row_ids.after],
        ),
    ],
    "memberships-off": [
        Claim(
            "Over these relationships, the distribution of units over the categories of their rows "
            "is refused before, wherever a min_cell_count or the server's own floor applies, and "
            "not after.",
            always=where_a_count_applies("off", "memberships"),
        ),
        Claim(
            "It may be shown over each one that is still there:",
            always=without_a_count,
            once=[some("more", from_(MEMBERSHIPS))],
        ),
    ],
    "memberships-on": [
        Claim(
            "Over these relationships, the distribution of units over the categories of their rows "
            "is refused after, wherever a min_cell_count or the server's own floor applies, and "
            "not before.",
            always=where_a_count_applies("on", "memberships"),
            once=[some("less", from_(MEMBERSHIPS))],
        ),
        Claim(
            "Units with a row of a given category may still be counted:",
            once=[lambda s: MEMBERSHIPS in s.after.refused and s.after.has("trees of grade a")],
        ),
    ],
    "counted-otherwise": [
        Claim(
            "These may be counted otherwise after, so a count, a bin or a category that is hidden "
            "before may be shown.",
            always=lambda s: s.setting.accept["descriptor"] in s.told.counting,
            once=[
                some("more", counted),
                some("more", of_kind("bin")),
                some("more", of_kind("category")),
            ],
        ),
        Claim(
            "Each is named whatever its rows hold: this does not say that one is shown:",
            once=[lambda s: not s.more],
        ),
    ],
    "hides-same": [
        Claim(
            "Neither setting changes, and nothing is named here that could show what is hidden "
            "before.",
            always=lambda s: s.before == s.after,
            once=[lambda s: s.k("before") is not None],
        ),
    ],
}


def said(told: DisclosureChange) -> list[str]:
    """The words that are said of a change, in no order."""
    k, rows = told.min_cell_count, told.allow_row_ids
    lists = [
        f"{what}-{side}"
        for what in ("withheld", "identifiers", "memberships")
        for side in ("on", "off")
        if getattr(getattr(told, what), side)
    ]
    if told.counting:
        lists.append("counted-otherwise")
    if k.before == k.after and rows.before == rows.after and not lists:
        return ["accept-sides", "hides-same"]
    count = {
        (True, True): "count-higher" if (k.after or 0) > (k.before or 0) else "count-lower",
        (True, False): "count-off",
        (False, True): "count-on",
        (False, False): "count-none",
    }[k.before is not None, k.after is not None]
    settings = [count] if k.before != k.after or count == "count-none" else []
    if rows.before != rows.after:
        settings.append("row-ids-on" if rows.after else "row-ids-off")
    return ["accept-sides", "accept-serves", *settings, *lists]


MORE = {
    "count-lower",
    "count-off",
    "count-higher",
    "count-on",
    "row-ids-on",
    "withheld-off",
    "identifiers-off",
    "memberships-off",
    "counted-otherwise",
}
"""The words that say that something hidden may be shown: those the page has first."""


def test_the_claims_are_the_sentences() -> None:
    assert {word: " ".join(claim.text for claim in claims) for word, claims in CLAIMS.items()} == (
        WORDS
    )
    for word, claims in CLAIMS.items():
        assert all(claim.always or claim.once for claim in claims), word
        assert (word in MORE) == ("may be shown" in WORDS[word] or word == "row-ids-on"), word


@pytest.mark.parametrize("word", CLAIMS)
def test_each_sentence_is_true_wherever_it_is_said(stages: list[Stage], word: str) -> None:
    where = [stage for stage in stages if word in said(stage.told)]
    assert where, "no stage says it"
    for claim in CLAIMS[word]:
        if claim.always is not None:
            assert [stage.name for stage in where if not claim.always(stage)] == [], claim.text
        for number, check in enumerate(claim.once):
            assert any(check(stage) for stage in where), (claim.text, number)


def test_what_is_shown_that_was_hidden_is_said(stages: list[Stage]) -> None:
    met: set[str] = set()
    for stage in stages:
        if stage.more:
            words = MORE & {*said(stage.told)}
            assert words, (stage.name, sorted(stage.more)[:4])
            met |= words
    assert met == MORE


CLI_WORDS = {
    "count-lower": "count-lower",
    "count-off": "count-lower",
    "count-higher": "count-higher",
    "count-on": "count-higher",
    "accept-serves": "serves",
}
"""Whose claims a line of the command line makes, where its word is not the page's."""


def test_the_command_line_says_the_same_things_at_each_stage(stages: list[Stage]) -> None:
    met: set[str] = set()
    for stage in stages:
        lines = cli._disclosure(stage.told)  # pyright: ignore[reportPrivateUsage]
        expected = {
            CLI_WORDS.get(word, word) for word in said(stage.told) if word != "accept-sides"
        }
        spoken = {
            word
            for word, words in SAID_BY_THE_CLI.items()
            if any(line.removeprefix("  ").startswith(words) for line in lines)
        }
        assert spoken == expected, stage.name
        assert len(lines) == 2 + len(spoken), stage.name
        met |= spoken
    assert met == {*SAID_BY_THE_CLI}
