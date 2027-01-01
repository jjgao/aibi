"""What the browser says of a key that is chosen for a table, or of its having none (SPEC D489),
held to the server as ``test_edit_words.py`` holds a text's: each sentence is, whole, the claims of
``CLAIMS``, and each claim is met on a store, before the edit beside after it. What the edit changes
of what is hidden is held by ``tests/core/store/test_keys.py``, and what a re-import makes of a key
by ``test_edit_imports.py``.
"""

from collections.abc import Callable, Mapping
from functools import partial
from typing import Any

import pytest
from tests.core.catalog.test_cohorts import answer, catalog_of
from tests.core.catalog.test_edit_words import OF_KEYS, WORDS, Json, Scene, set_
from tests.core.catalog.world import ADA, World, orchard_files, ticking_clock

from aibi.core.schema.operator import EditsPreviewRequest
from aibi.core.schema.refusals import RefusalCode
from aibi.core.store import sessions
from aibi.core.store.changes import edits_preview
from aibi.core.store.edits import EditRefused
from aibi.core.store.erasure import erase
from aibi.core.store.store import Store, StoreRefused

CROPS, KEY = "harvests", "/fields/primary_key"
GIVEN, OTHER = ["harvest_id"], ["kg", "tree_id"]
ROW: Mapping[str, list[Any]] = {"given": ["h1"], "other": [11, "tree2"]}
"""The first harvest, by each of the two keys."""
Claim = Callable[[World], None]


def both(*claims: Claim) -> Claim:
    def claim(world: World) -> None:
        for n, one in enumerate(claims):
            root = world.root / f"claim{n}"
            inner = World(root, Store(root / "store", clock=ticking_clock()))
            try:
                one(inner)
            finally:
                inner.store.close()

    return claim


def keyed(value: list[str] | None) -> Json:
    """The edit that the page sends."""
    return set_(CROPS, KEY, value)


def scene_of(world: World) -> Scene:
    scene = Scene(world, orchard_files())
    assert scene.published(CROPS, KEY)[0] == GIVEN
    return scene


def given(*values: list[str] | None) -> Claim:
    """Over another key and over none, in the order of the edit, as stated by whoever gives it."""

    def claim(world: World) -> None:
        scene = scene_of(world)
        for value in values:
            for before in ([*reversed(OTHER)], None):
                scene.open()
                scene.change(keyed(before))
                scene.change(keyed(value))
                held = scene.held(CROPS, KEY)
                assert held is not None
                assert held.entry is not None
                assert (held.value, held.entry.status, held.entry.by) == (value, "asserted", ADA)
                scene.publish()
                assert scene.published(CROPS, KEY) == (value, "asserted")

    return claim


def previewed(scene: Scene, value: list[str] | None) -> list[Any]:
    asked = EditsPreviewRequest.model_validate({"draft": scene.draft, "edits": [keyed(value)]})
    told = edits_preview(scene.store, "orchard", scene.draft, asked.edits, ADA)
    return [one.descriptor for one in told.changes]


def read_when_sent(world: World) -> None:
    """The preview of a key that no rows have, or two have, names the change as any other's does,
    and the change itself is refused."""
    scene = scene_of(world)
    scene.open()
    for value in (["grade"], ["tree_id"], OTHER):
        assert previewed(scene, value) == [CROPS]
    with pytest.raises(EditRefused):
        scene.change(keyed(["grade"]))
    scene.change(keyed(OTHER))


def refused_for_its_rows(world: World) -> None:
    """A tree's height is missing, and its tags are a list; two harvests have one grade."""
    scene = scene_of(world)
    for table, key, code in (
        ("trees", ["height_m"], RefusalCode.KEY_NULL),
        ("trees", ["tags"], RefusalCode.KEY_NULL),
        (CROPS, ["grade"], RefusalCode.KEY_NOT_UNIQUE),
    ):
        scene.open()
        if table == "trees":
            scene.change({"op": "remove_descriptor", "descriptor": "rel:harvests.tree_id"})
        with pytest.raises(EditRefused) as refused:
            scene.change(set_(table, KEY, key))
        assert [one.code for one in refused.value.refusals] == [code]
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


Asked = Callable[..., Any]


def kept_open(world: World, scene: Scene, k: int | None) -> Asked:
    """A session whose draft has this smallest count, and what asks it."""
    scene.open()
    if k is not None:
        scene.change(set_("dataset", "/fields/disclosure", {"min_cell_count": k}))

    def asked(tool: str, unit: str, **column: Any) -> Any:
        params = {"columns": [column]}
        view = {"analysis": "summary.distribution", "cohorts": ["c"], "params": params}
        document: Json = {"aibi": "1", "dataset": "orchard@draft", "unit": unit}
        document |= {"cohorts": {"c": {"all": []}}} | ({"views": [view]} if column else {})
        found = answer(catalog_of(world), tool, {"document": document})
        return [str(one.code) for one in found] if isinstance(found, list) else "answered"

    return asked


def a_unit_while_it_has_a_key(world: World) -> None:
    """Counted, with one key or another; not without one, also where a smallest count applies, and
    again once it is given one."""
    scene = scene_of(world)
    for k in (None, 2):
        asked = kept_open(world, scene, k)
        for value in (GIVEN, OTHER, None, GIVEN):
            scene.change(keyed(value))
            said = ["INVALID_UNIT"] if value is None else "answered"
            assert asked("count_cohort", CROPS) == said
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


def read_from_its_parent(world: World) -> None:
    """Of each tree, with a key or none: how many harvests, the heaviest, and their grades."""
    scene = scene_of(world)
    down = [{"rel": "rel:harvests.tree_id", "dir": "down"}]
    forms: list[Json] = [
        {"column": "harvests.kg", "via": down, "count": "rows"},
        {"column": "harvests.kg", "via": down, "aggregate": "max"},
        {"column": "harvests.grade", "via": down, "each": "category"},
    ]
    asked = kept_open(world, scene, None)
    for value in (GIVEN, None):
        scene.change(keyed(value))
        assert [asked("run_analysis", "trees", **form) for form in forms] == ["answered"] * 3


def within_reach_with_a_key(world: World) -> None:
    """A column of each sort, refused for the unit alone while there is no key, and answered with
    one, but for what the smallest count keeps back: the key's own."""
    scene = scene_of(world)
    columns: list[Json] = [
        {"column": "harvests.kg", "bins": [10, 13, 16, 20]},
        {"column": "harvests.grade"},
        {"column": "harvests.harvest_id"},
    ]
    for k in (None, 2, 5):
        asked = kept_open(world, scene, k)
        scene.change(set_("harvests.harvest_id", "/fields/datatype", "category"))
        scene.change(keyed(None))
        assert [asked("run_analysis", CROPS, **one) for one in columns] == [["INVALID_UNIT"]] * 3
        scene.change(keyed(GIVEN))
        last = "answered" if k is None else ["WITHHELD_UNDER_K"]
        said = [asked("run_analysis", CROPS, **one) for one in columns]
        assert said == ["answered", "answered", last]
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)


def a_unit_unless_barred(world: World) -> None:
    """Given a key, whether it can be counted: not withheld under a smallest count, the draft's or
    the published one's, nor of the role ``coverage``."""
    scene = scene_of(world)
    withheld = set_(CROPS, "/fields/withhold_under_k", True)
    alone = {"op": "remove_descriptor", "descriptor": "rel:harvests.tree_id"}
    coverage = set_(CROPS, "/fields/role", "coverage")
    for k, more, said in (
        (None, [], "answered"),
        (2, [], "answered"),
        (None, [withheld], "answered"),
        (2, [withheld], ["INVALID_UNIT"]),
        (None, [alone], "answered"),
        (None, [alone, coverage], ["INVALID_UNIT"]),
    ):
        asked = kept_open(world, scene, k)
        for one in (*more, keyed(None)):
            scene.change(one)
        assert asked("count_cohort", CROPS) == ["INVALID_UNIT"]
        scene.change(keyed(GIVEN))
        assert asked("count_cohort", CROPS) == said, (k, more)
        sessions.discard(scene.store, "orchard", scene.session.handle, scene.draft, ADA)
    # The draft's own count is none: that of the release still holds of it, and no answer to the
    # page says so.
    scene.curate(set_("dataset", "/fields/disclosure", {"min_cell_count": 2}))
    asked = kept_open(world, scene, None)
    scene.change(set_("dataset", "/fields/disclosure", {"allow_row_ids": True}))
    for one in (withheld, keyed(None), keyed(GIVEN)):
        scene.change(one)
    assert asked("count_cohort", CROPS) == ["INVALID_UNIT"]


def a_category_of_its_parent(world: World) -> None:
    """Two trees of forty are of one species, and have ten harvests each. By trees it is pooled
    with another; by harvests, once they have a key, it is shown by itself. What the server says of
    the edit names the harvests, and not the trees or their species."""
    names = ["rare"] * 2 + ["oak"] * 18 + ["elm"] * 20
    trees = ["tree_id,species", *(f"t{n},{name}" for n, name in enumerate(names))]
    of = [n for n in range(40) for _ in range(10 if n < 2 else 2)]
    crops = ["tree_id,harvest_id", *(f"t{tree},h{n}" for n, tree in enumerate(of))]
    files = {"trees.csv": trees, "harvests.csv": crops}
    scene = Scene(world, {name: "\n".join([*rows, ""]).encode() for name, rows in files.items()})
    scene.open()
    values = {"values": [{"value": name} for name in ("rare", "oak", "elm")], "ordered": False}
    for one in (
        set_("dataset", "/fields/disclosure", {"min_cell_count": 5}),
        set_("trees.species", "/fields/permissible_values", values),
        keyed(None),
    ):
        scene.change(one)

    def shown(unit: str, **more: Any) -> Any:
        """The categories of each bar, and how many rows it has."""
        view = {"analysis": "summary.distribution", "cohorts": ["c"]}
        view |= {"params": {"columns": [{"column": "trees.species", **more}]}}
        document: Json = {"aibi": "1", "dataset": "orchard@draft", "unit": unit, "views": [view]}
        document |= {"cohorts": {"c": {"all": []}}}
        found = answer(catalog_of(world), "run_analysis", {"document": document})
        if isinstance(found, list):
            return [str(one.code) for one in found]
        [result] = found.model_dump(mode="json")["results"]
        [column] = result["values"]["positions"][0]["columns"]
        return [
            ([value["data"] for value in bar["values"]], bar["proportion"]["numerator"])
            for bar in column["categories"]
            if bar["values"]
        ]

    by_harvest = partial(shown, CROPS, via=[{"rel": "rel:harvests.tree_id", "dir": "up"}])
    assert shown("trees") == [(["rare", "oak"], 20), (["elm"], 20)]
    assert by_harvest() == ["INVALID_UNIT"]
    asked = EditsPreviewRequest.model_validate({"draft": scene.draft, "edits": [keyed(GIVEN)]})
    told = edits_preview(scene.store, "orchard", scene.draft, asked.edits, ADA).disclosure
    assert (told.counting, told.read_out.on, told.identifiers.off) == ([CROPS], [], [])
    scene.change(keyed(GIVEN))
    assert by_harvest() == [(["rare"], 20), (["oak"], 36), (["elm"], 40)]


def grain_as_it_was(world: World) -> None:
    """What the importer wrote from the key that it inferred is published as it was."""
    scene = scene_of(world)
    before = scene.published(CROPS, "/fields/grain")
    assert before[0] == "One row per harvest_id"
    for value in (OTHER, None):
        scene.curate(keyed(value))
        assert scene.published(CROPS, "/fields/grain") == before


def erased(scene: Scene, row: str) -> tuple[int, ...] | str:
    """The releases that an erasure of the first harvest withdrew, or why it did not begin."""
    try:
        return erase(scene.store, "orchard", CROPS, ROW[row], ADA).withdrawn
    except StoreRefused as refused:
        return str(refused.refusal.code)


def holds_it(scene: Scene, release: int) -> bool:
    """Whether a release has the first harvest, which weighs 11 at the second tree."""
    first = [{"kind": "value", "column": "harvests.harvest_id", "values": ["h1"]}]
    with_it = {"all": [{"kind": "exists", "table": CROPS, "where": first}]}
    document = {
        "aibi": "1",
        "dataset": f"orchard@{release}",
        "unit": "trees",
        "cohorts": {"c": with_it},
    }
    [found] = scene.asked("count_cohort", {"document": document})["counts"]
    return found["count"]["size"]["numerator"] == 1


def by_the_key_of_each(world: World) -> None:
    """The latest release holds the row, so an erasure is refused by the key that finds it there,
    and by no other."""
    scene = scene_of(world)
    assert (erased(scene, "given"), erased(scene, "other")) == ("ERASURE_BLOCKED", "INVALID_KEY")
    scene.curate(keyed(OTHER))
    assert erased(scene, "other") == "ERASURE_BLOCKED"


def left_in_the_others(world: World) -> None:
    """By the key before the edit, the release after it keeps the row, the latest at that; and by
    the key after it, once the latest has no such row, the release before. Each is done and says
    what it withdrew alone. Under one key it is refused, or withdraws each release that has the
    row."""
    for n, (key, leaves, row, withdrew, kept) in enumerate(
        (
            (OTHER, False, "given", (1,), 2),
            (None, False, "given", (1,), 2),
            (OTHER, True, "other", (2,), 1),
            (GIVEN, False, "given", "ERASURE_BLOCKED", None),
            (GIVEN, True, "given", (1, 2), None),
        )
    ):
        inner = World(world.root / f"each{n}", Store(world.root / f"s{n}", clock=ticking_clock()))
        try:
            scene = scene_of(inner)
            scene.curate(keyed(key))
            if leaves:
                files = orchard_files()
                lines = files["harvests.csv"].splitlines()
                files["harvests.csv"] = b"\n".join(x for x in lines if not x.startswith(b"h1,"))
                scene.reimport(files)
            assert erased(scene, row) == withdrew
            if kept is not None:
                assert holds_it(scene, kept)
        finally:
            inner.store.close()


def in_another_order(world: World) -> None:
    """The second release has the key (a, b), and the third and the fourth (b, a). An erasure of
    the row (ann, bob) leaves it in the fourth, the latest; and where no release ever had it, it
    withdraws the third for the row (bob, ann)."""
    fill = [f"x{n},y{n},{n}" for n in range(30)]
    ann, bob = "ann,bob,1", "bob,ann,2"

    def files(*rows: str) -> dict[str, bytes]:
        lines = "\n".join(["a,b,kg", *rows, *fill]) + "\n"
        return {"harvests.csv": lines.encode()}

    for n, (then, later, withdrew) in enumerate(
        (
            ((ann, bob), (ann,), (2, 3)),
            ((bob,), (), (3,)),
        )
    ):
        inner = World(world.root / f"turn{n}", Store(world.root / f"t{n}", clock=ticking_clock()))
        try:
            scene = Scene(inner, files(*then))
            scene.curate(keyed(["a", "b"]))
            scene.curate(keyed(["b", "a"]))
            scene.reimport(files(*later))
            key = ["ann", "bob"]
            assert erase(scene.store, "orchard", CROPS, key, ADA).withdrawn == withdrew
            assert scene.published(CROPS, KEY)[0] == ["b", "a"]
            if later:
                first = [{"kind": "value", "column": "harvests.b", "values": ["bob"]}]
                document = {"aibi": "1", "dataset": "orchard@4", "unit": CROPS}
                document |= {"cohorts": {"c": {"all": first}}}
                [found] = scene.asked("count_cohort", {"document": document})["counts"]
                assert found["count"]["size"]["numerator"] == 1
        finally:
            inner.store.close()


CLAIMS: Mapping[str, Mapping[str, Claim]] = {
    "sets-key": {
        "it is given this key, its columns in this order, in place of any that it has now:": (
            given(OTHER, GIVEN)
        ),
    },
    "sets-no-key": {
        "it is said to have no key, in place of any that it has now": given(None),
    },
    "key-rows": {
        "The rows are read only when this is sent.": read_when_sent,
        "It is refused then where a row has no value, or a list, in a column of the key, or where "
        "two rows have the same key.": refused_for_its_rows,
    },
    "key-unit": {
        "The table can be what a question counts only while it has a key.": (
            a_unit_while_it_has_a_key
        ),
        "Without one, its rows are still read in questions about a table that it leads to.": (
            read_from_its_parent
        ),
    },
    "new-unit": {
        "This table has no key now.": given(OTHER, GIVEN),
        "With one, a question can count its rows, unless it is withheld under a smallest count or "
        "is a coverage table.": a_unit_unless_barred,
        "Each of its columns, and of those of the tables that it leads to, can then be asked about "
        "by its rows, and its values shown as far as a smallest count allows: a category that is "
        "hidden now, too.": both(within_reach_with_a_key, a_category_of_its_parent),
    },
    "grain-stays": {
        "What the table says that one of its rows is, its grain, does not change. Read it again: "
        "it may name the key before.": grain_as_it_was,
    },
    "erasure-by-key": {
        "An erasure finds a row by the key that its table has in each release.": by_the_key_of_each,
        "Where the releases have different keys for this table, the same columns in another order "
        "too, or some have none, an erasure by one key can leave the row in those that have "
        "another or none, or take another row for it, and nothing says so.": both(
            left_in_the_others, in_another_order
        ),
    },
}


@pytest.mark.parametrize(
    ("word", "claim"), [(word, claim) for word, claims in CLAIMS.items() for claim in claims]
)
def test_each_claim_is_so(world: World, word: str, claim: str) -> None:
    CLAIMS[word][claim](world)


def test_each_sentence_is_its_claims() -> None:
    assert {word: " ".join(claims) for word, claims in CLAIMS.items()} == {
        word: WORDS[word] for word in OF_KEYS
    }
