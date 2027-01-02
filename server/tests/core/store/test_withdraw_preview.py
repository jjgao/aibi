"""What withdrawing a release would change (SPEC §12.3, D490): ``withdraw_preview``, and the
``state`` that a withdrawal given it is held to.

**The labels** are every table of up to ``MOST`` labels over up to three releases, each withdrawn
or not, and every release of each is asked about. The oracle is the store once the release *is*
withdrawn: what it then gives as the latest, and which labels are withdrawn.

**The state** is held over a walk of publishes, withdrawals of either end, re-imports, erasures that
withdraw and sessions, between the preview and the withdrawal that is given it: with no session
open it is refused if and only if the labels are others, by a list of them that the test keeps.

**One moment:** another operator moves the dataset at each read that the preview makes, and a
release that is withdrawn and swept meanwhile is read to the end.

**The tables** are held to the files of the two imports, over every pair of them.

Mutants: the next release by its number alone; one label of a release that has two; the state
compared after the release is resolved, before the slot is taken or before the transaction; the
sides swapped; a table of one side alone left out; a table whose cells differ and that the session's
rule takes for named; no pin, or one of the two; the hooks of the first release alone, or after the
sweep; a table whose statistics alone differ left out; an open session not refused; the order of the
refusals.
"""

import hashlib
import itertools
import json
import random
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.core.catalog.world import ADA, World, ticking_clock

from aibi.core.engine import build
from aibi.core.schema.refusals import Refusal
from aibi.core.store import changes, sessions
from aibi.core.store.build import Layout
from aibi.core.store.changes import withdraw_preview
from aibi.core.store.erasure import erase
from aibi.core.store.manifest import Manifest
from aibi.core.store.sources import TextSource
from aibi.core.store.store import Pin, Store, StoreRefused

MOST = 4
SETTINGS = {
    "format": "csv",
    "delimiter": ",",
    "quote": '"',
    "header_row": 0,
    "skip_rows": 0,
    "encoding": "utf-8",
}
SOURCE = {"kind": "file", "name": "books", "original_name": "books.csv", "parse": SETTINGS}
BOOKS = (
    build.dataset(),
    build.table("books", ["book_id"], source=SOURCE),
    build.column("books.book_id", "string"),
)
LAYOUTS = {"books": Layout("books", (("book_id", "book_id"),))}
OTHER = "sha256:" + "0" * 64
Files = dict[str, bytes]


def refused(asked: Callable[..., Any], *given: Any, **named: Any) -> Refusal:
    with pytest.raises(StoreRefused) as error:
        asked(*given, **named)
    return error.value.refusal


Listed = list[tuple[int, str, bool]]


def listed(store: Store, dataset: str) -> Listed:
    return [(each.label, each.manifest, each.withdrawn) for each in store.labels(dataset)]


def digest(labels: Listed) -> str:
    """What D490 says names them, written without the product's own functions."""
    written = [
        {"label": n, "manifest": manifest, "status": "withdrawn" if gone else "published"}
        for n, manifest, gone in labels
    ]
    text = json.dumps(written, sort_keys=True, separators=(",", ":"))
    return f"sha256:{hashlib.sha256(text.encode()).hexdigest()}"


@pytest.fixture
def world(tmp_path: Path) -> Iterator[World]:
    (tmp_path / "imports").mkdir()
    made = Store(tmp_path / "data", clock=ticking_clock())
    yield World(tmp_path, made)
    made.close()


def trees(rows: int = 3, height: int = 0) -> Files:
    lines = "".join(f"t{n},{n + height}\n" for n in range(1, rows + 1))
    return {"trees.csv": f"tree_id,height\n{lines}".encode()}


# --- Every table of labels ------------------------------------------------------------------------


def label_tables() -> Iterator[tuple[tuple[int, ...], frozenset[int]]]:
    """The releases that the labels have, each numbered as it is first met, and those withdrawn."""
    for length in range(1, MOST + 1):
        for of in itertools.product(range(3), repeat=length):
            if all(n <= len({*of[:at]}) for at, n in enumerate(of)):
                for count in range(len({*of}) + 1):
                    for gone in itertools.combinations(sorted({*of}), count):
                        yield of, frozenset(gone)


def made(store: Store, dataset: str, of: tuple[int, ...]) -> list[str]:
    """The labels' releases: of one book, two or three. Returns each release's manifest."""
    manifests: list[str] = []
    with store.pin() as pin:
        for n in range(len({*of})):
            rows = "".join(f"b{m}\n" for m in range(n + 1))
            sources = {"books": TextSource(f"book_id\n{rows}".encode())}
            built = store.import_release(pin, dataset, BOOKS, sources, LAYOUTS)
            manifests.append(built.manifest.hash)
        for n in of:
            store.publish(dataset, manifests[n], ADA)
    return manifests


def test_every_table_of_labels_is_told_as_the_withdrawal_leaves_it(store: Store) -> None:
    met: set[str] = set()
    number = 0
    for of, gone in label_tables():
        for asked in range(len({*of})):
            dataset = f"d{number}"
            number += 1
            manifests = made(store, dataset, of)
            for n in gone:
                store.withdraw(dataset, manifests[n], ADA)
            before = listed(store, dataset)
            if asked in gone:
                told = refused(withdraw_preview, store, dataset, manifests[asked])
                assert told.code == "RELEASE_WITHDRAWN"
                continue
            was = store.latest(dataset)
            found = withdraw_preview(store, dataset, manifests[asked])
            assert listed(store, dataset) == before, "a preview writes nothing"
            done = store.withdraw(dataset, manifests[asked], ADA, state=found.state)
            now, left = store.latest(dataset), listed(store, dataset)
            went = [n for (n, _, one), (_, _, two) in zip(before, left, strict=True) if one != two]
            assert was is not None
            assert found.model_dump(exclude={"disclosure", "tables", "described", "notes"}) == {
                "dataset": dataset,
                "manifest": manifests[asked],
                "labels": went,
                "latest": {"label": was.label, "manifest": was.manifest},
                "next": now and {"label": now.label, "manifest": now.manifest},
                "state": digest(before),
            }, (of, gone, asked)
            assert (done.manifest, [*done.labels]) == (found.manifest, found.labels)
            if now is None or now.manifest == was.manifest:
                assert found.disclosure is found.tables is found.described is found.notes is None
                met.add("none left" if now is None else "the same")
            else:
                assert found.disclosure is not None
                assert found.tables is not None
                assert found.disclosure.counting == found.tables.otherwise == ["books"]
                assert found.notes is False
                met.add("another")
            met |= {"two labels"} if len(went) > 1 else set()
    assert met == {"none left", "another", "the same", "two labels"}
    assert number == 264, "each release of each of the 108 tables"


# --- What it refuses ------------------------------------------------------------------------------


def test_a_preview_and_a_withdrawal_refuse_the_same_in_the_same_words_and_order(
    world: World,
) -> None:
    """A session first, then whether the release is one, then whether it is withdrawn."""
    store = world.store
    first = world.publish("orchard", trees()).manifest
    second = world.reimport("orchard", trees(4)).manifest
    opened = world.open("orchard")
    edit = {"op": "set", "descriptor": "trees", "pointer": "/label", "value": "Trees"}
    draft = world.change("orchard", opened, opened.draft, edit)

    def both(manifest: str) -> str:
        told = refused(withdraw_preview, store, "orchard", manifest)
        state = digest(listed(store, "orchard"))
        assert told == refused(store.withdraw, "orchard", manifest, ADA, state=state)
        return str(told.code)

    every = (first, second, draft, OTHER)
    assert {both(manifest) for manifest in every} == {"DATASET_BUSY"}
    sessions.discard(store, "orchard", opened.handle, draft, ADA)
    store.withdraw("orchard", first, ADA)
    assert [both(one) for one in (first, draft, OTHER)] == [
        "RELEASE_WITHDRAWN", "UNKNOWN_RELEASE", "UNKNOWN_RELEASE",
    ]  # fmt: skip
    opened = world.open("orchard")
    assert both(first) == "DATASET_BUSY"
    sessions.discard(store, "orchard", opened.handle, opened.draft, ADA)
    assert withdraw_preview(store, "orchard", second).next is None


@pytest.mark.parametrize("kind", ["import", "reimport", "erase", "withdraw"])
def test_an_operation_that_runs_refuses_the_withdrawal_and_not_its_preview(
    store: Store, kind: Any
) -> None:
    [one] = made(store, "lib", (0,))
    with store.exclusive("lib", kind):
        found = withdraw_preview(store, "lib", one)
        assert refused(store.withdraw, "lib", one, ADA).code == "DATASET_BUSY"
    assert store.withdraw("lib", one, ADA, state=found.state).labels == (1,)


def test_an_answer_over_the_bound_is_refused_whole(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    one, two = made(store, "lib", (0, 1))
    size = len(withdraw_preview(store, "lib", two).model_dump_json().encode())
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", size)
    assert withdraw_preview(store, "lib", two).next is not None
    monkeypatch.setattr(changes, "MAX_CHANGES_BYTES", size - 1)
    found = refused(withdraw_preview, store, "lib", two)
    assert (found.code, found.limit and found.limit.name) == ("LIMIT_EXCEEDED", "changes_bytes")
    assert withdraw_preview(store, "lib", one).tables is None


# --- The state ------------------------------------------------------------------------------------


class Walk:
    """A dataset, moved at random, and the labels as the test has them."""

    def __init__(self, world: World, seed: int) -> None:
        self.world, self.store, self.rng = world, world.store, random.Random(seed)
        self.labels: Listed = []
        self.opened: sessions.Opened | None = None
        self.draft = ""
        self.writes = 0
        self.with_t3: set[str] = set()
        self.published(world.publish("orchard", trees()).manifest, True)

    def published(self, manifest: str, t3: bool) -> None:
        self.labels.append((len(self.labels) + 1, manifest, False))
        self.with_t3 |= {manifest} if t3 else set()

    def live(self) -> list[str]:
        return [manifest for _, manifest, gone in self.labels if not gone]

    def gone(self, *manifests: str) -> None:
        self.labels = [(n, one, gone or one in manifests) for n, one, gone in self.labels]

    def reimport(self, rows: int = 3) -> None:
        self.writes += 1
        manifest = self.world.reimport("orchard", trees(rows, self.writes)).manifest
        self.published(manifest, rows == 3)

    def withdraw(self) -> None:
        manifest = self.rng.choice([self.live()[0], self.live()[-1]])
        self.store.withdraw("orchard", manifest, ADA)
        self.gone(manifest)

    def erase(self) -> None:
        """Of a tree that the latest release has not, and that each release withdrawn has."""
        if self.with_t3 & {*self.live()}:
            self.reimport(2)
            erase(self.store, "orchard", "trees", ["t3"], ADA)
            self.gone(*self.with_t3)

    def session(self) -> None:
        self.opened = self.world.open("orchard")
        self.draft = self.opened.draft

    def take_over(self) -> None:
        self.opened = sessions.take_over(self.store, "orchard", ADA)

    def edit(self) -> None:
        assert self.opened is not None
        self.writes += 1
        edit = {"op": "set", "descriptor": "trees", "pointer": "/label", "value": f"{self.writes}"}
        self.draft = self.world.change("orchard", self.opened, self.draft, edit)

    def discard(self) -> None:
        assert self.opened is not None
        sessions.discard(self.store, "orchard", self.opened.handle, self.draft, ADA)
        self.opened = None

    def publish(self) -> None:
        self.edit()
        assert self.opened is not None
        sessions.publish(self.store, "orchard", self.opened.handle, self.draft, ADA)
        self.published(self.draft, self.opened.base in self.with_t3)
        self.opened = None

    def move(self) -> None:
        if self.opened is not None:
            self.rng.choice([self.edit, self.take_over, self.discard, self.publish])()
        elif self.live():
            moves = [self.reimport, self.withdraw, self.session, self.session, self.erase]
            self.rng.choice(moves)()


def test_a_state_is_refused_exactly_where_the_labels_are_others(tmp_path: Path) -> None:
    met: dict[str, int] = {}
    for seed in range(60):
        root = tmp_path / str(seed)
        (root / "imports").mkdir(parents=True)
        store = Store(root / "data", clock=ticking_clock())
        walk = Walk(World(root, store), seed)
        for _ in range(6):
            if walk.opened is not None:
                walk.publish()
            if not walk.live():
                break
            asked = walk.rng.choice(walk.live())
            state, labels = withdraw_preview(store, "orchard", asked).state, list(walk.labels)
            assert state == digest(labels)
            for _ in range(walk.rng.randrange(4)):
                walk.move()
            assert listed(store, "orchard") == walk.labels
            given = (store.withdraw, "orchard", asked, ADA)
            if walk.opened is not None:
                what = "open"
                assert refused(*given, state=state).code == "DATASET_BUSY"
            elif walk.labels != labels:
                what = "moved" if asked in walk.live() else "withdrawn since"
                assert refused(*given, state=state).code == "CONFLICT"
            else:
                what = "done"
                assert store.withdraw("orchard", asked, ADA, state=state).manifest == asked
                walk.gone(asked)
            met[what] = met.get(what, 0) + 1
            assert listed(store, "orchard") == walk.labels
        store.close()
    assert met.keys() == {"open", "moved", "withdrawn since", "done"}
    assert min(met.values()) >= 10, met


@pytest.mark.parametrize("step", ["the slot", "the transaction"])
def test_the_state_is_compared_once_nobody_else_can_move_the_labels(
    store: Store, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    """Another withdrawal ends just before this one has the dataset's slot; or the store's own
    publish, which takes no slot, just before its transaction."""
    one, two, _ = made(store, "lib", (0, 1, 2))
    state = withdraw_preview(store, "lib", two).state
    owner, name = (store, "exclusive") if step == "the slot" else (store.db, "transaction")
    taking = getattr(owner, name)

    def after_another(*given: Any) -> Any:
        monkeypatch.undo()
        if step == "the slot":
            store.withdraw("lib", one, ADA)
        else:
            store.publish("lib", one, ADA)
        return taking(*given)

    monkeypatch.setattr(owner, name, after_another)
    assert refused(store.withdraw, "lib", two, ADA, state=state).code == "CONFLICT"
    left = [gone for *_, gone in listed(store, "lib")]
    assert left == ([True, False, False] if step == "the slot" else [False] * 4)


# --- One moment -----------------------------------------------------------------------------------


@pytest.mark.parametrize("point", range(8))
@pytest.mark.parametrize(
    "move", ["a publish", "the next withdrawn", "the latest withdrawn", "a session opened"]
)
def test_a_preview_is_of_one_moment(
    store: Store, monkeypatch: pytest.MonkeyPatch, move: str, point: int
) -> None:
    """At each read that the preview makes, another operator moves the dataset, as far as the store
    lets them: the answer is the whole preview before."""
    one, two = made(store, "lib", (0, 1))
    moves: dict[str, Callable[[], Any]] = {
        "a publish": lambda: store.publish("lib", one, ADA),
        "the next withdrawn": lambda: store.withdraw("lib", one, ADA),
        "the latest withdrawn": lambda: store.withdraw("lib", two, ADA),
        "a session opened": lambda: sessions.open_session(store, "lib", ADA),
    }
    before = withdraw_preview(store, "lib", two)
    reads: list[str] = []
    others: list[threading.Thread] = []
    mine = threading.get_ident()

    def at_each(owner: Any, name: str) -> None:
        asked = getattr(owner, name)

        def read(*given: Any) -> Any:
            if threading.get_ident() == mine:
                reads.append(name)
                if len(reads) == point + 1:
                    other = threading.Thread(target=moves[move])
                    others.append(other)
                    other.start()
                    # It ends here where nothing keeps it out, and later where a lock does.
                    other.join(timeout=0.3)
            return asked(*given)

        monkeypatch.setattr(owner, name, read)

    at_each(store.db, "open_session_of")
    for name in ("labels", "manifest", "descriptors"):
        at_each(store, name)
    at_each(store.blobs, "read")
    found = withdraw_preview(store, "lib", two)
    assert reads[:3] == ["open_session_of", "labels", "labels"]
    assert len(reads) > point
    [other] = others
    other.join()
    assert found == before
    assert listed(store, "lib") != [(1, one, False), (2, two, False)] or move == "a session opened"


# --- After the commit -----------------------------------------------------------------------------


@pytest.mark.parametrize("caller", ["a withdrawal", "an erasure of two"])
def test_every_hook_is_called_of_every_release_and_then_the_sweep_runs(
    world: World, monkeypatch: pytest.MonkeyPatch, caller: str
) -> None:
    store = world.store
    plants = (trees(3), trees(3, 1), trees(2))
    first, second = world.publish("grove", plants[0]), world.reimport("grove", plants[1])
    world.reimport("grove", plants[2])
    calls: list[tuple[str, str]] = []
    for name in ("one", "another"):
        store.on_withdraw(lambda manifest, name=name: calls.append((name, manifest)))
    sweep = store.sweep

    def swept() -> list[str]:
        calls.append(("sweep", ""))
        return sweep()

    monkeypatch.setattr(store, "sweep", swept)
    if caller == "a withdrawal":
        store.withdraw("grove", 1, ADA)
        gone = [first.manifest]
    else:
        assert erase(store, "grove", "trees", ["t3"], ADA).withdrawn == (1, 2)
        gone = [first.manifest, second.manifest]
    hooked = [(name, manifest) for manifest in gone for name in ("one", "another")]
    assert sorted(calls[: len(hooked)]) == sorted(hooked)
    assert {name for name, _ in calls[len(hooked) :]} == {"sweep"}


# --- What may be counted otherwise ----------------------------------------------------------------


def test_a_table_whose_statistics_alone_differ_is_counted_otherwise(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """By a range, from which the catalogue has the bins of the same cells; and where the release
    served next is from before the catalogue kept statistics (D270), when a word alone differs."""
    store = world.store
    world.publish("grove", {**trees(), "picks.csv": b"pick_id\np1\n"})

    def after(pointer: str, value: Any) -> list[str]:
        edit = {"op": "set", "descriptor": "trees.height", "pointer": pointer, "value": value}
        world.curate("grove", edit)
        latest = store.latest("grove")
        assert latest is not None
        found = withdraw_preview(store, "grove", latest.manifest)
        assert found.tables is not None
        assert found.tables.model_dump() == {"on": [], "off": [], "otherwise": []}
        assert found.disclosure is not None
        assert found.described == ["trees.height"]
        return found.disclosure.counting

    assert after("/fields/range", {"min": 0, "max": 9}) == ["trees", "trees.height"]
    assert after("/label", "Height") == []
    pinned, ranged = Pin.manifest, listed(store, "grove")[-1][1]

    def uncounted(self: Pin, manifest: str) -> Manifest:
        found = pinned(self, manifest)
        return found.model_copy(update={"statistics": None}) if manifest == ranged else found

    monkeypatch.setattr(Pin, "manifest", uncounted)
    assert after("/definition", "From the ground") == ["picks", "trees"]


# --- The tables whose cells are another's ---------------------------------------------------------


def plantings() -> list[Files]:
    """Imports over a small grid: a row, a column and a table, there or not, and a cell."""
    found: list[Files] = []
    for rows, grade, picked in itertools.product((1, 2), (False, True), (None, 1, 2)):
        lines = ["tree_id,height" + (",grade" if grade else "")]
        lines += [f"t{n},{n}" + (",a" if grade else "") for n in range(1, rows + 1)]
        files = {"trees.csv": ("\n".join(lines) + "\n").encode()}
        if picked is not None:
            files["picks.csv"] = f"pick_id,tree_id\np{picked},t1\n".encode()
        found.append(files)
    return found


def test_the_tables_are_those_whose_files_are_others(world: World) -> None:
    """Every pair, the first re-imported as the second, which is then asked about."""
    met: set[str] = set()
    for number, (after, before) in enumerate(itertools.permutations(plantings(), 2)):
        dataset = f"grove{number}"
        world.publish(dataset, after)
        found = withdraw_preview(world.store, dataset, world.reimport(dataset, before).manifest)
        sides: dict[str, list[str]] = {"on": [], "off": [], "otherwise": []}
        for name in sorted(after.keys() | before.keys()):
            one, two = before.get(name), after.get(name)
            if one != two:
                side = "on" if one is None else "off" if two is None else "otherwise"
                sides[side].append(name.removesuffix(".csv"))
        assert found.tables is not None
        assert found.tables.model_dump() == sides
        assert found.disclosure is not None
        assert {name for side in sides.values() for name in side} <= {*found.disclosure.counting}
        met |= {side for side, names in sides.items() if names}
    assert met == {"on", "off", "otherwise"}
