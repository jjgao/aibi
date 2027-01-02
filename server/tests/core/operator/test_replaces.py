"""``GET …/replaces``: what a re-import would replace (SPEC D472, D239, D470).

- **The name**, by doing it: ``STATES`` are the states that a dataset's label and its
  ``/fields/name`` can be in, and each pair of them is met with the inferences equal and different.
  The dataset is re-imported with the ``name`` that was given, from the same file and from one of
  another name: both fields and both entries are the base's, byte for byte. Where none was given,
  no one of the texts the release holds or inferred keeps both.
- **What is counted and named** is counted again in the test, from the descriptors' own JSON.
- **One moment**: at each read that the answer is made of, another operator moves the dataset.
- **The bounds**, at the real limits: the longest prefix whose own JSON array fits, by the bytes
  that the test writes out by hand.

Mutants: the label given where the inference differs; an entry's value taken for its inference; a
tombstone not looked at; the label and the name not compared; a removed field with no inference
taken as kept by any name; a secret given back; a *k* in effect taken for the one declared; a
confirmed or proposed entry counted; a column's entries left out or counted twice; the tables in
the release's own order; the latest release read twice, or its descriptors unpinned.
"""

import hashlib
import itertools
import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from tests.core.operator.test_command_lines import HOSTILE, SHELLS, read_by
from tests.core.operator.test_published_bounds import written

import aibi
from aibi.core.importers.files import FileImporter
from aibi.core.operator import router
from aibi.core.schema.descriptors import DatasetDescriptor, Descriptor
from aibi.core.schema.limits import MAX_QUEUE_ITEMS, REPLACES_TABLES_BYTES
from aibi.core.schema.operator import HeldText, ReplacedTable
from aibi.core.schema.pack_api import (
    ConfinedPath,
    ImportOptions,
    ImportResult,
    Pack,
    PackManifest,
    PackRegistry,
)
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.protection import Replaced, replaced
from aibi.core.store.store import Pin, StoreRefused
from aibi.core.store.tombstones import Tombstone

Server = Any
MakeServer = Any
Json = dict[str, Any]
READ = "/operator/datasets/d/replaces"
REIMPORT = "/operator/datasets/d/reimport"
FIELDS = ("/label", "/fields/name")


def codes(response: Any) -> list[tuple[str, str | None]]:
    return [(refusal["code"], refusal["path"]) for refusal in response.json()["refusals"]]


def set_(descriptor: str, pointer: str, value: Any) -> Json:
    return {"op": "set", "descriptor": descriptor, "pointer": pointer, "value": value}


# --- The name that keeps both --------------------------------------------------------------------


@dataclass
class Named:
    """The core's file importer, but for the dataset's name: another than its label (``other``),
    or none (``none``)."""

    how: str = "same"

    def import_source(self, source: ConfinedPath, options: ImportOptions) -> ImportResult:
        result = FileImporter().import_source(source, options)
        return replace(result, descriptors=[self.told(each) for each in result.descriptors])

    def told(self, descriptor: Descriptor) -> Descriptor:
        if not isinstance(descriptor, DatasetDescriptor):
            return descriptor
        written: Json = descriptor.model_dump(mode="json", exclude_unset=True)
        fields, curation = written["fields"], written["curation"]
        for name in list(fields):
            curation[f"/fields/{name}"]["by"] = "importer:names@1.0.0"
        curation["/label"]["by"] = "importer:names@1.0.0"
        fields["packs"] = ["names"]
        curation["/fields/packs"] = {**curation["/label"], "inferred": ["names"]}
        if self.how == "other":
            fields["name"] = curation["/fields/name"]["inferred"] = "Another name"
        elif self.how == "none":
            del fields["name"], curation["/fields/name"]
        return DatasetDescriptor.model_validate(written)

    def validate_source(self, source: Any, result: ImportResult) -> list[Refusal]:
        return []


STATES: dict[str, tuple[Json, ...]] = {
    "as inferred": (),
    "asserted": ({"op": "set", "value": "Chosen"},),
    "confirmed": ({"op": "confirm"},),
    "removed": ({"op": "remove"},),
}
"""What an operator did to a field that the importer inferred. A label is never removed."""
KEPT: dict[tuple[str, str], str | None] = {
    # (the inference of the name, the state of the name): what ``name`` is, by hand from D239,
    # where the dataset was imported as "Field survey"
    ("same", "as inferred"): "Field survey",
    ("same", "asserted"): "Field survey",
    ("same", "confirmed"): "Field survey",
    ("same", "removed"): "Field survey",
    ("other", "as inferred"): None,
    ("other", "asserted"): None,
    ("other", "confirmed"): None,
    ("other", "removed"): None,
    ("none", "as inferred"): None,  # no value and no inference: any name would bring one
    ("none", "asserted"): "Field survey",  # the operator's own, which stays under any name
}


def edits(pointer: str, state: str) -> list[Json]:
    made: list[Json] = []
    for edit in STATES[state]:
        where = {"pointers": [pointer]} if edit["op"] == "confirm" else {"pointer": pointer}
        made.append({**edit, "descriptor": "dataset", **where})
    return made


def named(server: Server) -> Json:
    """The dataset's label and name in the latest release, each with its entry."""
    found = server.get("/operator/datasets/d/descriptors/dataset").json()["descriptor"]
    values = {"/label": found["label"], "/fields/name": found["fields"].get("name", "absent")}
    return {at: (values[at], found["curation"].get(at)) for at in FIELDS}


@pytest.mark.parametrize("label", [state for state in STATES if state != "removed"])
@pytest.mark.parametrize(("how", "name"), KEPT, ids=lambda each: str(each))
def test_the_name_given_keeps_the_label_and_the_name_as_they_are(
    make_server: MakeServer, how: str, name: str, label: str
) -> None:
    importer = Named(how)
    pack = Pack(
        manifest=PackManifest(
            id="names", version="1.0.0", results_version=1, requires_core=">=0.0.1"
        ),
        importer=importer,
    )
    server = make_server(registry=PackRegistry([pack], core_version=aibi.__version__))
    same, renamed = server.imports / "sites.csv", server.imports / "sites (1).csv"

    def body(path: Path, rows: int, given: str) -> Json:
        path.write_text("site_id,plots\n" + "".join(f"s{n},{n}\n" for n in range(rows)))
        return {"source": {"path": str(path)}, "pack": "names", "name": given}

    first = server.post("/operator/datasets/d/import", body(same, 3, "Field survey"))
    assert first.status_code == 200, first.text
    # The re-imports are the core's own importers': both fields from the one name.
    importer.how = "same"
    made = [*edits("/label", label), *edits("/fields/name", name)]
    if made:
        server.curate("d", *made)
    answer = server.get(READ).json()
    base = named(server)
    assert answer["label_held"] == {
        "value": base["/label"][0],
        "status": base["/label"][1]["status"],
    }
    value, entry = base["/fields/name"]
    assert answer["name_held"] == (
        {"value": None, "status": None}
        if value == "absent"
        else {"value": value, "status": entry["status"]}
    )
    assert answer["name"] == KEPT[how, name]
    told = json.dumps(server.get("/operator/datasets/d/descriptors/dataset").json())
    texts = ["Field survey", "Another name", "Chosen"]
    held = [text for text in texts if text in told]
    tried = [answer["name"]] if answer["name"] is not None else held
    kept: list[bool] = []
    for rows, (given, path) in enumerate(((g, p) for g in tried for p in (same, renamed)), 4):
        published = server.post(REIMPORT, body(path, rows, given))
        assert published.status_code == 200, published.text
        kept.append(named(server) == base)
        # The base is the latest again.
        withdrawal = {"release": published.json()["label"]}
        assert server.post("/operator/datasets/d/withdraw", withdrawal).status_code == 200
        assert named(server) == base
    assert kept == [answer["name"] is not None] * len(tried) * 2


def dataset(label: Any, name: Any) -> DatasetDescriptor:
    """The dataset with ``(value, inferred)`` for each field; ``...`` where it has none."""
    entry = {"status": "imported", "by": "importer:names@1.0.0", "at": "2026-01-01T00:00:00Z"}
    curation: Json = {}
    fields: Json = {}
    for at, (value, inferred) in (("/label", label), ("/fields/name", name)):
        if value is ...:
            continue
        curation[at] = entry if inferred is ... else {**entry, "inferred": inferred}
        if at == "/fields/name":
            fields["name"] = value
    return DatasetDescriptor.model_validate(
        {
            "kind": "dataset",
            "id": "dataset",
            "version": 1,
            "label": label[0],
            "fields": fields,
            "curation": curation,
        }
    )


class _Store:
    """One published release of one descriptor."""

    lock = threading.RLock()

    def __init__(self, held: Descriptor, *tombstones: Tombstone) -> None:
        self.held, self.gone = held, list(tombstones)

    def pin(self) -> Any:
        return self

    def __enter__(self) -> Any:
        return self

    def __exit__(self, *_: object) -> None: ...

    def manifest(self, _: str) -> None: ...

    def latest(self, _: str) -> Any:
        return type("Latest", (), {"label": 1, "manifest": "sha256:" + "0" * 64})

    def descriptors(self, _: str) -> list[Descriptor]:
        return [self.held]

    def tombstones(self, _: str) -> list[Tombstone]:
        return self.gone


HANDLE = "ses_" + "a" * 43
TOKEN = "aibi_" + "Zq" * 21 + "z"
AS_IT_IS: list[tuple[str, Any, Any, tuple[Tombstone, ...], str | None]] = [
    ("neither has an inference", ("A", ...), ("B", ...), (), "A"),
    ("the label has none", ("A", ...), ("B", "C"), (), "C"),
    ("the name has none", ("A", "C"), ("B", ...), (), "C"),
    ("no text", ("A", 3), ("B", 3), (), None),
    ("null", ("A", None), ("B", None), (), None),
    ("no label: empty", ("A", ""), ("B", ""), (), None),
    ("no label: too long", ("A", "a" * 5000), ("B", "a" * 5000), (), None),
    ("a handle's shape", ("A", HANDLE), ("B", HANDLE), (), None),
    ("the curator token", ("A", f"x_{TOKEN}_y"), ("B", f"x_{TOKEN}_y"), (), None),
    (
        "another field's tombstone",
        ("A", "C"),
        (..., ...),
        (
            Tombstone("dataset", "/fields/population", "C", 1),
            Tombstone("sites", "/fields/name", "C", 1),
        ),
        None,
    ),
    (
        "its own tombstone",
        ("A", ...),
        (..., ...),
        (Tombstone("dataset", "/fields/name", "C", 1),),
        "C",
    ),
]


@pytest.mark.parametrize("case", AS_IT_IS, ids=lambda case: case[0])
def test_the_name_of_a_release_that_no_core_importer_makes(case: Any) -> None:
    _, label, name, tombstones, expected = case
    store: Any = _Store(dataset(label, name), *tombstones)
    assert (
        replaced(store, "d", token_digest=hashlib.sha256(TOKEN.encode()).digest()).name == expected
    )


# --- What it counts and names --------------------------------------------------------------------


def test_what_an_operator_asserted_is_counted_by_table_and_beside_the_tables(
    server: Server, library: Path
) -> None:
    server.import_("lib", library)
    server.curate(
        "lib",
        set_("members", "/label", "Members"),
        set_("members", "/fields/withhold_under_k", True),
        set_("members.age", "/label", "Age"),
        {"op": "confirm", "descriptor": "members.age", "pointers": ["/fields/datatype"]},
        set_("books.title", "/definition", "The title on the cover"),
        set_("dataset", "/definition", "A lending library"),
        set_("dataset", "/fields/disclosure", {"min_cell_count": 7, "allow_row_ids": False}),
    )
    release = server.store.descriptors(server.store.latest("lib").manifest)
    relation = next(found.id for found in release if found.kind == "relationship")
    server.curate("lib", {"op": "confirm", "descriptor": relation})
    answer = server.get("/operator/datasets/lib/replaces").json()
    # Counted again, from each descriptor's JSON as the operator's own route gives it.
    route = "/operator/datasets/lib/descriptors/"
    raw = [server.get(route + found.id).json()["descriptor"] for found in release]
    by_table: dict[str, int] = {found["id"]: 0 for found in raw if found["kind"] == "table"}
    beside = 0
    for found in raw:
        count = sum(entry["status"] == "asserted" for entry in found["curation"].values())
        if found["kind"] in ("table", "column"):
            by_table[found["id"].split(".")[0]] += count
        elif found["kind"] != "dataset":
            beside += count
    assert {table["id"]: table["curated"] for table in answer["tables"]} == by_table
    assert (by_table["members"], by_table["books"]) == (4, 1)
    assert answer["curated"] == beside > 0
    assert [table["id"] for table in answer["tables"]] == sorted(by_table)
    assert [table["id"] for table in answer["tables"] if table["withheld"]] == ["members"]
    assert "tables_truncated" not in answer
    latest = server.store.latest("lib")
    assert (answer["dataset"], answer["label"], answer["release"]) == (
        "lib",
        latest.label,
        latest.manifest,
    )
    assert (answer["min_cell_count"], answer["allow_row_ids"]) == (7, False)
    assert answer["importers"] == ["aibi.files"]
    sources = {found["id"]: found["fields"]["source"] for found in raw if found["kind"] == "table"}
    labels = {found["id"]: found["label"] for found in raw}
    names = {found["id"]: found["curation"].get("/label", {}).get("inferred") for found in raw}
    for table in answer["tables"]:
        source = sources[table["id"]]
        assert (table["kind"], table["original_name"]) == (source["kind"], source["original_name"])
        assert table["label"] == labels[table["id"]]
        assert table["name"] == names[table["id"]]
    assert (names["books"], names["loans_loans"]) == ("books", "loans Loans")
    assert {table["id"]: table["label"] for table in answer["tables"]}["members"] == "Members"


def test_a_table_is_withheld_whether_or_not_a_count_applies(server: Server, sites: Path) -> None:
    server.import_("d", sites)
    server.curate("d", set_("visits", "/fields/withhold_under_k", True))
    answer = server.get(READ).json()
    assert answer["min_cell_count"] is None
    assert [(table["id"], table["withheld"]) for table in answer["tables"]] == [
        ("sites", False),
        ("visits", True),
    ]


def test_the_route_gives_the_token_s_digest_to_hold_the_name_against(
    server: Server, sites: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    given: list[Any] = []

    def read(*args: Any, **named: Any) -> Replaced:
        given.append(named)
        return replaced(*args, **named)

    server.import_("d", sites)
    monkeypatch.setattr(router, "replaced", read)
    assert server.get(READ).status_code == 200
    digest = hashlib.sha256(server.token.encode()).digest()
    assert given == [{"token_digest": digest}]


def test_what_is_read_is_the_dataset_s_own_and_not_the_deployment_s_floor(
    make_server: MakeServer,
) -> None:
    server = make_server(disclosure={"min_cell_count_floor": 5})
    (server.imports / "sites.csv").write_bytes(b"site_id\ns1\n")
    server.import_("d", server.imports)
    answer = server.get(READ).json()
    assert (answer["min_cell_count"], answer["allow_row_ids"]) == (None, True)
    assert answer["curated"] == 0
    assert answer["importers"] == ["aibi.files"]


def test_the_importers_are_each_named_once_and_never_in_part() -> None:
    def entries(count: int) -> Any:
        """A dataset with ``count`` importers, each of two versions, and an operator of a like
        name; an extension holds 64 members at most."""
        written = dataset(("A", "A"), ("A", "A")).model_dump(mode="json", exclude_unset=True)
        entry = {"status": "imported", "at": "2026-01-01T00:00:00Z"}
        operator = {**entry, "status": "asserted", "by": "operator:importer"}
        written["curation"] = {"/label": operator, "/fields/name": operator}
        written["extensions"] = {}
        for n in range(2 * count):
            pack, by = f"e{n // 50}", f"importer:p{n % count:03}@{n}.0.0"
            written["extensions"].setdefault(pack, {})[f"m{n}"] = 1
            written["curation"][f"/extensions/{pack}/m{n}"] = {**entry, "by": by}
        return _Store(DatasetDescriptor.model_validate(written))

    assert replaced(entries(100), "d").importers == tuple(f"p{n:03}" for n in range(100))
    with pytest.raises(StoreRefused) as refused:
        replaced(entries(101), "d")
    refusal = refused.value.refusal
    assert refusal.code == RefusalCode.LIMIT_EXCEEDED
    assert refusal.limit is not None
    assert (refusal.limit.name, refusal.limit.max) == ("importers", 100)


# --- Where there is nothing to replace -----------------------------------------------------------


def test_a_dataset_without_a_published_release_has_nothing_to_replace(
    server: Server, sites: Path
) -> None:
    unknown = server.get(READ)
    assert (unknown.status_code, codes(unknown)) == (404, [("UNKNOWN_DATASET", None)])
    server.import_("d", sites)
    assert server.get(READ).status_code == 200
    server.open("d")
    assert server.get(READ).status_code == 200, "an open session does not keep it from being read"
    server.import_("e", sites)
    assert server.post("/operator/datasets/e/withdraw", {"release": 1}).status_code == 200
    none = server.get("/operator/datasets/e/replaces")
    assert (none.status_code, codes(none)) == (404, [("UNKNOWN_RELEASE", None)])


# --- One moment ----------------------------------------------------------------------------------


def moved_on(server: Server, sites: Path) -> Json:
    (sites / "crews.csv").write_bytes(b"crew_id,size\nc1,2\n")
    return {"source": {"path": str(sites)}}


MOVES: dict[str, Callable[[Server, Path], Any]] = {
    "a re-import": lambda s, sites: s.post(REIMPORT, moved_on(s, sites)),
    "a withdrawal": lambda s, _: s.post("/operator/datasets/d/withdraw", {"release": 2}),
    "a publish": lambda s, _: s.curate("d", set_("visits", "/label", "Else")) and None,
}
POINTS = ("latest", "manifest", "descriptors", "tombstones")
"""Each read of the store, and the pin that keeps what they read."""


@pytest.mark.parametrize("point", range(len(POINTS)))
@pytest.mark.parametrize("move", MOVES)
def test_what_would_be_replaced_is_of_one_moment(
    server: Server, sites: Path, monkeypatch: pytest.MonkeyPatch, move: str, point: int
) -> None:
    """The answer is the whole of the release before, though its blobs may be swept meanwhile."""
    server.import_("d", sites)
    server.curate(
        "d",
        {"op": "remove", "descriptor": "dataset", "pointer": "/fields/name"},
        set_("visits", "/fields/withhold_under_k", True),
    )
    before = server.get(READ).json()
    store = server.store
    reads: list[str] = []
    others: list[threading.Thread] = []
    mine = threading.local()

    def act() -> None:
        MOVES[move](server, sites)
        store.sweep()

    def at_each(owner: Any, name: str) -> None:
        asked = getattr(owner, name)

        def read(*given: Any) -> Any:
            if getattr(mine, "reading", False):
                reads.append(name)
                if len(reads) == point + 1:
                    others.append(threading.Thread(target=act))
                    others[0].start()
                    others[0].join(timeout=1.5)
            return asked(*given)

        monkeypatch.setattr(owner, name, read)

    for name in POINTS:
        at_each(Pin if name == "manifest" else store, name)
    mine.reading = True
    found = json.loads(router._replaces("d", replaced(store, "d")).model_dump_json())  # pyright: ignore[reportPrivateUsage]
    mine.reading = False
    others[0].join()
    assert reads == list(POINTS), "each part is read once"
    after = server.get(READ).json()
    assert after != before
    # Moved before the first read outside the lock, it is the release after; from then on, before.
    assert found in ((before, after) if point == 0 else (before,))


# --- The bounds ----------------------------------------------------------------------------------


def one(number: int, given: str) -> ReplacedTable:
    return ReplacedTable(
        id=f"t{number:05}",
        label=given,
        kind="file",
        original_name=given,
        name=given,
        withheld=False,
        curated=0,
    )


def by_hand(number: int, given: str) -> Json:
    return {
        "id": f"t{number:05}",
        "label": given,
        "kind": "file",
        "original_name": given,
        "name": given,
        "withheld": False,
        "curated": 0,
    }


@pytest.mark.parametrize("size", [0, 1, 300, MAX_QUEUE_ITEMS, MAX_QUEUE_ITEMS + 3])
@pytest.mark.parametrize(
    "given",
    ["t", "é" * 100, "\U0001f333" * 4096, "\x00" * 4096],
    ids=["small", "two hundred bytes", "four bytes a character", "six bytes a character"],
)
def test_the_tables_are_the_longest_prefix_that_fits_and_the_rest_is_counted(
    given: str, size: int
) -> None:
    """At the real limits; the whole answer is under what a browser reads (8 MiB)."""
    if len(given) > 100 and size > 300:
        size = 400
    said = [by_hand(number, given) for number in range(size)]
    ends = itertools.accumulate(written([each]) - 1 for each in said)
    # Each item with the comma or the bracket after it, and the opening bracket: the array's bytes,
    # which pass the bound by the last bracket alone.
    fits = [end + 1 <= REPLACES_TABLES_BYTES + 1 for end in ends]
    expected = min(fits.index(False) if False in fits else size, MAX_QUEUE_ITEMS)
    held = HeldText(value=given, status="asserted")
    found = Replaced(
        label=1,
        release="sha256:" + "0" * 64,
        label_held=held,
        name_held=held,
        name=None,
        min_cell_count=5,
        allow_row_ids=False,
        importers=tuple(f"{n:0128}" for n in range(100)),
        curated=0,
        tables=tuple(one(number, given) for number in range(size)),
    )
    body = bytes(router._json(router._replaces("d", found)).body)  # pyright: ignore[reportPrivateUsage]
    answer = json.loads(body)
    assert answer["tables"] == said[:expected]
    assert answer.get("tables_truncated", "none") == (size - expected or "none")
    assert expected + answer.get("tables_truncated", 0) == size
    assert written(answer["tables"]) <= REPLACES_TABLES_BYTES + 1
    assert len(body) < 5 * 2**20
    if size > 300:
        assert 0 < expected < size or size == MAX_QUEUE_ITEMS


# --- The CLI -------------------------------------------------------------------------------------


def test_the_cli_prints_what_would_be_replaced(server: Server, sites: Path, run_cli: Any) -> None:
    (sites / "visits.csv").rename(sites / "visits \u202e.csv")
    server.import_("d", sites)
    release = server.store.descriptors(server.store.latest("d").manifest)
    [relation] = [found.id for found in release if found.kind == "relationship"]
    entries = next(len(found.curation) for found in release if found.id == relation)
    server.curate(
        "d",
        set_("dataset", "/fields/name", "Our sites"),
        set_("dataset", "/fields/disclosure", {"min_cell_count": 5, "allow_row_ids": False}),
        set_("visits", "/fields/withhold_under_k", True),
        {"op": "confirm", "descriptor": relation},
    )
    manifest = server.store.latest("d").manifest
    ran = run_cli("replaces", "d")
    assert (ran.code, ran.err) == (0, "")
    assert ran.out.splitlines() == [
        f"A re-import of d replaces @2 ({manifest})",
        "  label sites (imported)",
        '  name "Our sites" (asserted)',
        "  keeps both as they are: --name=sites",
        "  min_cell_count 5",
        "  allow_row_ids false",
        "  importers: aibi.files",
        f"  {entries} asserted on relationships, coverages and endpoints",
        "  tables: 2",
        "    sites  file sites.csv  found again as sites  0 asserted",
        '    visits  file "visits \\u202e.csv"  found again as "visits \\u202e"'
        "  withheld whole under any min_cell_count  1 asserted",
    ]
    raw = run_cli("--json", "replaces", "d")
    assert json.loads(raw.out) == server.get(READ).json()
    refused = run_cli("replaces", "e")
    assert (refused.code, refused.out) == (1, "")
    assert refused.err.startswith("refused: UNKNOWN_DATASET")


@pytest.mark.parametrize("value", [*HOSTILE, "it's; $(x) `y`", "courses_" + "a" * 44, ""])
def test_the_name_that_keeps_both_is_an_option_that_a_shell_takes(
    value: str, tmp_path: Path
) -> None:
    from aibi.core.operator import cli

    line = cli._keeping(value)  # pyright: ignore[reportPrivateUsage]
    said = line.removeprefix("  keeps both as they are: ")
    assert said != line
    assert SHELLS
    for shell in SHELLS:
        assert read_by(shell, f"aibi {said}", tmp_path) == [f"--name={value}"]


@pytest.mark.parametrize("value", ["a\nb", "a\u202eb"])
def test_a_name_that_is_not_printed_as_it_is_is_no_option(value: str) -> None:
    from aibi.core.operator import cli

    line = cli._keeping(value)  # pyright: ignore[reportPrivateUsage]
    said = cli._text(value)  # pyright: ignore[reportPrivateUsage]
    assert line == f"  the name in a request that keeps both as they are: {said}"
    assert "--name" not in line
    assert value not in line


def test_the_cli_says_where_no_name_keeps_both_and_what_is_left_out() -> None:
    from aibi.core.operator import cli
    from aibi.core.schema.operator import Replaces

    nothing = HeldText(value=None, status=None)
    table = one(1, "").model_copy(update={"kind": None, "original_name": None, "name": None})
    lines = cli._replaces(  # pyright: ignore[reportPrivateUsage]
        Replaces(
            dataset="d",
            label=1,
            release="sha256:" + "0" * 64,
            label_held=HeldText(value="", status="asserted"),
            name_held=nothing,
            name=None,
            min_cell_count=None,
            allow_row_ids=True,
            importers=[],
            curated=0,
            tables=[table],
            tables_truncated=3,
        )
    )
    assert lines[1:] == [
        '  label "" (asserted)',
        "  name none",
        "  no one name in a request keeps both the label and the name as they are",
        "  min_cell_count none",
        "  allow_row_ids true",
        "  importers: none",
        "  0 asserted on relationships, coverages and endpoints",
        "  tables: 4",
        "    t00001  no source  0 asserted",
        "  … the server's answer leaves out 3 of them",
    ]
