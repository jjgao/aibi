"""The answer of an import, a re-import, a session's publish and a run of the proposers is bounded,
and says what it leaves out (SPEC D470, D249, D266, D268).

A browser reads 8 MiB of an answer and must then say that nothing is known of a release that was
published, and the CLI once read an answer of more than 200,000 JSON values as none.

- Every size of each list against each bound, its limits made small: the oracle takes the whole
  list, written out by hand as the answer gives it, and finds the longest prefix whose own JSON
  array fits. It reads neither ``_prefix`` nor what the models say of a size.
- At the real limits, the fullest answer there is.
- Each route that answers with the proposers' part, and a re-import of 4,000 columns whose headers
  were all changed, through the route and the CLI.

Mutants: characters counted for bytes; no comma counted; ``<`` for ``<=`` at each limit; an item
that fits taken after one that did not; a count of 0 where nothing was left out; the run's own
``truncated`` dropped; a route without the bound; the CLI counting the cut list as the whole.
"""

import json
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, get_args

import httpx
import pytest
from tests.core._segments import validated
from tests.core.operator.harness import AIBI, surveys_registry

from aibi.core.importers.run import Published
from aibi.core.operator import cli, router
from aibi.core.operator.client import unbounded_json
from aibi.core.schema import limits
from aibi.core.schema.curation import CurationQueue
from aibi.core.schema.ids import MAX_SAFE_INTEGER
from aibi.core.schema.jsonio import JsonError, parse_json
from aibi.core.schema.limits import MAX_IDENTIFIER, MAX_PUBLISHED_BYTES, MAX_QUEUE_ITEMS, MAX_VALUES
from aibi.core.schema.operator import ImportPublished, SessionPublishedOut
from aibi.core.schema.output import Output, data, text
from aibi.core.schema.pack_api import ImportNote, Proposal, ReleaseView
from aibi.core.store.carry import Change, Happened
from aibi.core.store.proposals import ProposersRun, Skipped

Server = Any
MakeServer = Any
MakeCli = Any
Json = dict[str, Any]
SHA = "sha256:" + "a" * 64
OTHER = "sha256:" + "b" * 64
CLIENT = Path(__file__).resolve().parents[4] / "web/src/api/client.ts"

# --- Every size of each list ---------------------------------------------------------------------

LISTS = ("notes", "changes", "skipped")
SHARES = {
    "notes": "PUBLISHED_NOTES_BYTES",
    "changes": "PUBLISHED_CHANGES_BYTES",
    "skipped": "PUBLISHED_SKIPPED_BYTES",
}


CODES = ["INVALID_VALUE", "UNKNOWN_FIELD"]
"""A skipped item's codes: two, so that an item given with the first alone is seen."""


def made(member: str, given: str) -> tuple[Any, Json]:
    """An item of the list, as the server holds it and, by hand, as the answer gives it: one more
    character of an ASCII ``given`` is one more byte of the item."""
    if member == "notes":
        said = {"kind": "gap", "subject": given, "message": [{"text": "No"}], "rows": [1, 2]}
        return ImportNote("gap", given, [text("No")], rows=(1, 2)), said
    if member == "changes":
        pointer = "/extensions/shelf/" + given
        said = {"descriptor": "t.a", "pointer": pointer, "happened": "added"}
        return Change("t.a", pointer, "added"), said
    said = {"pack": "shelf", "descriptor": "t", "pointer": given, "codes": CODES}
    return Skipped("shelf", "t", given, tuple(CODES)), said


def written(items: Sequence[Json]) -> int:
    """The bytes of the items' own JSON array."""
    return len(json.dumps(items, ensure_ascii=False, separators=(",", ":")).encode())


def fitting(items: Sequence[Json], most_items: int, most_bytes: int) -> int:
    """How many of the items the answer gives: the longest prefix of at most ``most_items`` whose
    array is at most ``most_bytes`` and the byte by which its brackets pass its last comma."""
    return max(
        count
        for count in range(min(len(items), most_items) + 1)
        if count == 0 or written(items[:count]) <= most_bytes + 1
    )


def answered(member: str, items: Sequence[Any], truncated: int = 0) -> tuple[list[Json], Any]:
    """The list as the answer gives it, and its count of what it leaves out, ``"absent"`` where the
    answer has no such member."""
    skipped = tuple(items) if member == "skipped" else ()
    published = Published(
        label=1,
        manifest=SHA,
        notes=tuple(items) if member == "notes" else (),
        changes=tuple(items) if member == "changes" else (),
        proposers=ProposersRun((), skipped, truncated),
    )
    body = json.loads(bytes(router._json(router._published("d", published)).body))  # pyright: ignore[reportPrivateUsage]
    held = body["proposers"] if member == "skipped" else body
    name = "truncated" if member == "skipped" else f"{member}_truncated"
    return held[member], held.get(name, "absent")


TEXTS = {
    "ascii": ["plain"],
    "control": ['\x00\x1b\n"\\'],
    "two bytes": ["é"],
    "four bytes": ["\U0001f333"],
    "mixed": ["a", "\x00" * 9, "é" * 5, "", "\U0001f333" * 3, "\\"],
    "one too large, then small ones": ["a", "b", "x" * 2000, "", ""],
}


@pytest.mark.parametrize("texts", TEXTS.values(), ids=TEXTS)
@pytest.mark.parametrize("member", LISTS)
def test_a_list_is_the_longest_prefix_that_fits_and_counts_the_rest(
    monkeypatch: pytest.MonkeyPatch, member: str, texts: list[str]
) -> None:
    pairs = [made(member, texts[index % len(texts)]) for index in range(60)]
    items, said = [item for item, _ in pairs], [item for _, item in pairs]
    met: set[tuple[bool, bool]] = set()
    # Each share that a prefix fills to the byte, one byte less and one more, and none at all.
    shares = {written(said[:count]) - 1 + by for count in (1, 2, 5, 9) for by in (-1, 0, 1)}
    for share in sorted({0, *shares}):
        for most_items in (0, 1, 5, 1000):
            monkeypatch.setattr(router, SHARES[member], share)
            monkeypatch.setattr(router, "MAX_QUEUE_ITEMS", most_items)
            most = fitting(said, most_items, share)
            for size in sorted({0, 1, most, most + 1, 60}):
                expected = fitting(said[:size], most_items, share)
                listed, left_out = answered(member, items[:size])
                assert listed == said[:expected]
                assert left_out == (size - expected or "absent"), (share, most_items, size)
                met.add((expected < min(size, most_items), expected == most_items < size))
    assert met >= {(True, False), (False, True), (False, False)}


def test_what_the_run_left_out_and_what_the_bytes_did_are_counted_together(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    items = [made("skipped", "x")[0] for _ in range(5)]
    assert answered("skipped", items, 7) == ([made("skipped", "x")[1]] * 5, 7)
    monkeypatch.setattr(router, "PUBLISHED_SKIPPED_BYTES", written([made("skipped", "x")[1]] * 2))
    assert answered("skipped", items, 7) == ([made("skipped", "x")[1]] * 2, 7 + 3)


@pytest.mark.parametrize("most", [0, 1, 4])
def test_the_ids_are_the_first_of_them_and_the_rest_are_counted(
    monkeypatch: pytest.MonkeyPatch, most: int
) -> None:
    monkeypatch.setattr(router, "MAX_QUEUE_ITEMS", most)
    for size in sorted({0, 1, most, most + 1, 5 * most + 3}):
        ids = tuple(range(9, 9 + size))
        ran = router._ran(ProposersRun(ids, ()))  # pyright: ignore[reportPrivateUsage]
        assert ran is not None
        said = json.loads(ran.model_dump_json())
        assert said["proposals"] == list(ids[:most])
        assert said.get("proposals_truncated", "absent") == (max(size - most, 0) or "absent")
        assert "truncated" not in said


MAKERS = {"notes": "_note", "changes": "_change", "skipped": "_skipped"}


@pytest.mark.parametrize("member", LISTS)
def test_no_item_after_the_first_left_out_is_made(
    monkeypatch: pytest.MonkeyPatch, member: str
) -> None:
    items = [made(member, "x")[0] for _ in range(50)]
    making: Callable[[Any], Any] = getattr(router, MAKERS[member])
    count = 0

    def counted(item: Any) -> Any:
        nonlocal count
        count += 1
        return making(item)

    monkeypatch.setattr(router, MAKERS[member], counted)
    monkeypatch.setattr(router, SHARES[member], written([made(member, "x")[1]] * 3) - 1)
    assert (len(answered(member, items)[0]), count) == (3, 4)
    monkeypatch.setattr(router, "MAX_QUEUE_ITEMS", 2)
    count = 0
    assert (len(answered(member, items)[0]), count) == (2, 2)


# --- At the real limits --------------------------------------------------------------------------


def full(member: str, share: int) -> list[Any]:
    """Items of the list that fill ``share`` to the byte, and one more."""
    one = written([made(member, "x" * 400)[1]]) - 1
    count, rest = divmod(share, one)
    items = [made(member, "x" * 400)] * (count - 1) + [made(member, "x" * (400 + rest))]
    assert written([said for _, said in items]) == share + 1
    return [item for item, _ in [*items, items[0]]]


LONGEST = "\x01" * 4096
"""The longest name of a pack's, each of its characters six bytes in JSON."""


@pytest.mark.parametrize("filling", ["to the byte", "the longest items", "the most items"])
def test_the_fullest_answer_is_within_its_bound_and_what_a_browser_reads(filling: str) -> None:
    lists: dict[str, list[Any]] = {}
    for member in LISTS:
        share: int = getattr(limits, SHARES[member])
        if filling == "to the byte":
            lists[member] = full(member, share)
        elif filling == "the longest items":
            name = LONGEST[:4000]
            longest = {
                "notes": ImportNote("gap", LONGEST, [data(LONGEST[:200])] * 40),
                "changes": made("changes", name)[0],
                "skipped": Skipped("shelf", LONGEST, LONGEST, ("INVALID_VALUE",)),
            }
            lists[member] = [longest[member]] * 1000
        else:
            lists[member] = [made(member, "")[0]] * (MAX_QUEUE_ITEMS + 1)
    ids = (MAX_SAFE_INTEGER,) * (MAX_QUEUE_ITEMS + 1)
    run = ProposersRun(ids, tuple(lists["skipped"]), MAX_SAFE_INTEGER - 10_000, SHA)
    published = Published(
        MAX_SAFE_INTEGER, SHA, tuple(lists["notes"]), tuple(lists["changes"]), run
    )
    answer = router._published("d" * MAX_IDENTIFIER, published)  # pyright: ignore[reportPrivateUsage]
    body = bytes(router._json(answer).body)  # pyright: ignore[reportPrivateUsage]
    assert answer.proposers is not None
    left_out = (answer.notes_truncated, answer.changes_truncated, answer.proposers.truncated)
    assert all(count is not None and count > 0 for count in left_out)
    assert answer.proposers.proposals_truncated == 1
    if filling == "to the byte":
        assert left_out[:2] == (1, 1)
        assert len(body) > 5 * 2**20
    assert len(body) <= MAX_PUBLISHED_BYTES
    # A session's publish has the same proposers' part and fixed members beside it (D468).
    session = SessionPublishedOut(
        dataset="d" * MAX_IDENTIFIER,
        session=MAX_SAFE_INTEGER,
        label=MAX_SAFE_INTEGER,
        manifest=SHA,
        proposers=answer.proposers,
    )
    assert set(session.model_dump(mode="json")) == set(SessionPublishedOut.model_fields)
    ended = bytes(router._json(session).body)  # pyright: ignore[reportPrivateUsage]
    assert len(answer.proposers.model_dump_json()) < len(ended) <= MAX_PUBLISHED_BYTES
    [cap] = re.findall(
        r"^export const RESPONSE_CAP_BYTES = (\d+) \* 1024 \* 1024;$",
        CLIENT.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    assert int(cap) * 2**20 > MAX_PUBLISHED_BYTES


def test_the_shares_the_ids_and_the_fixed_members_add_up_to_less_than_the_bound() -> None:
    largest = MAX_SAFE_INTEGER
    empty = {
        "dataset": "d" * MAX_IDENTIFIER,
        "label": largest,
        "manifest": SHA,
        "notes": [],
        "notes_truncated": largest,
        "changes": [],
        "changes_truncated": largest,
        "proposers": {
            "release": SHA,
            "proposals": [],
            "proposals_truncated": largest,
            "skipped": [],
            "truncated": largest,
        },
    }
    answer = router.ImportPublished.model_validate(empty)
    assert json.loads(answer.model_dump_json()) == empty
    assert set(empty) == set(router.ImportPublished.model_fields)
    assert set(empty["proposers"]) == set(router.ProposersRan.model_fields)
    fixed = len(answer.model_dump_json().encode())
    assert fixed < 1024
    ids = MAX_QUEUE_ITEMS * len(f"{largest},")
    shares = sum(getattr(limits, name) for name in SHARES.values())
    assert shares + ids + fixed <= MAX_PUBLISHED_BYTES


# --- The routes ----------------------------------------------------------------------------------


def many(release: ReleaseView) -> list[Proposal]:
    """Four proposals that are recorded, and five that are skipped, by names of their own."""
    recorded = [
        Proposal(table, pointer, f"The {table}")
        for table in ("sites", "visits")
        for pointer in ("/label", "/definition")
    ]
    return [*recorded, *(Proposal("sites", f"/none{n}", "x") for n in range(5))]


def test_every_route_that_answers_with_the_proposers_part_bounds_it(
    make_server: MakeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = make_server(registry=surveys_registry(many))
    directory = server.imports / "sites"
    directory.mkdir()
    (directory / "sites.csv").write_bytes(b"site_id,name\ns1,North\ns2,South\n")
    (directory / "visits.csv").write_bytes(b"visit_id,site_id\nv1,s1\nv2,s2\n")
    source = {"source": {"path": str(directory)}, "pack": "surveys"}
    dataset = "/operator/datasets/d"
    relabel = {"op": "set", "descriptor": "sites", "pointer": "/definition", "value": "By hand"}

    def answers() -> list[tuple[str, Json]]:
        found: list[tuple[str, Json]] = []
        for route, body in (("import", source), ("reimport", source)):
            if route == "reimport":
                (directory / "more.csv").write_bytes(b"more_id\nm1\n")
            response = server.post(f"{dataset}/{route}", body)
            assert response.status_code == 200, response.text
            found.append((route, response.json()["proposers"]))
        opened = server.open("d")
        draft = server.change("d", opened, relabel).json()["draft"]
        found.append(("publish", server.end("d", opened, draft, "publish").json()["proposers"]))
        found.append(("proposers", server.post(f"{dataset}/proposers").json()))
        return found

    with monkeypatch.context() as small:
        small.setattr(router, "MAX_QUEUE_ITEMS", 3)
        said = {"pack": "surveys", "descriptor": "sites", "pointer": "/none0"}
        one = written([{**said, "codes": ["UNKNOWN_FIELD"]}])
        small.setattr(router, "PUBLISHED_SKIPPED_BYTES", 2 * one)
        cut = answers()
    for route, ran in cut:
        assert (len(ran["proposals"]), ran["proposals_truncated"]) == (3, 1), route
        assert (len(ran["skipped"]), ran["truncated"]) == (2, 3), route
        assert [item["pointer"] for item in ran["skipped"]] == ["/none0", "/none1"], route
    whole = server.post(f"{dataset}/proposers").json()
    assert (len(whole["proposals"]), len(whole["skipped"])) == (4, 5)
    assert not {"proposals_truncated", "truncated"} & whole.keys()


COLUMNS = 4_000


def wide(prefix: str, columns: int = COLUMNS) -> bytes:
    header = ",".join(f"Reading {prefix}{n}" for n in range(columns))
    rows = (",".join(str(row * n % 97) for n in range(columns)) for row in (1, 2, 3))
    return "\n".join([header, *rows, ""]).encode()


def values(given: Any) -> int:
    """The JSON values a document of ``given`` would count (``jsonio``): each, and each it holds."""
    if isinstance(given, dict):
        return 1 + sum(map(values, given.values()))
    return 1 + sum(map(values, given)) if isinstance(given, list) else 1


def test_a_wide_file_re_imported_with_other_headers_is_told_as_published(
    server: Server, run_cli: Any
) -> None:
    file = server.imports / "wide.csv"
    file.write_bytes(wide("a"))
    done = run_cli("import", "d", str(file))
    assert (done.code, done.err) == (0, "")
    assert "Published d @1 " in done.out
    file.write_bytes(wide("b"))
    response = server.post("/operator/datasets/d/reimport", {"source": {"path": str(file)}})
    assert response.status_code == 200, response.text
    published = response.json()
    assert len(response.content) <= MAX_PUBLISHED_BYTES
    report = server.store.manifest(published["manifest"]).report
    stored = json.loads(server.store.blobs.read(report))["notes"]
    assert len(stored) > MAX_QUEUE_ITEMS
    assert len(published["notes"]) + published["notes_truncated"] == len(stored)
    changed = 2 * (COLUMNS + 1)
    assert len(published["changes"]) + published.get("changes_truncated", 0) == changed
    file.write_bytes(wide("c"))
    ran = run_cli("reimport", "d", str(file))
    assert (ran.code, ran.err) == (0, "")
    lines = ran.out.splitlines()
    assert lines[0].startswith("Published d @3 (sha256:")
    assert lines[1] == f"  {changed} changes carried or made by the re-import"
    listed = [each["descriptor"] for each in published["changes"] if each["happened"] == "added"]
    least = "at least " if "changes_truncated" in published else ""
    assert "whatever was set on them: wide/fields/grain, wide/fields/primary_key (" in lines[2]
    assert lines[3].startswith(f"  {least}{len(listed)} new columns in tables that were there, ")
    assert lines[4] == notes_line(len(stored), 3)
    assert lines[5] == left_out(published["notes_truncated"])


def notes_line(count: int, label: int, aibi: str = AIBI) -> str:
    return (
        f"  {count} notes in the import report (`{aibi} queue d --release {label}` lists them as "
        "far as its own bound allows)"
    )


def left_out(count: int) -> str:
    return f"  … the server's answer leaves out {count} of them"


def test_a_whole_answer_does_not_say_that_the_queue_has_every_note(
    server: Server, run_cli: Any
) -> None:
    """The queue lists every unconfirmed field first, so it is short where the answer is whole."""
    file = server.imports / "wide.csv"
    for prefix in ("a", "b"):
        file.write_bytes(wide(prefix, 3_000))
        ran = run_cli("import" if prefix == "a" else "reimport", "d", str(file))
        assert (ran.code, ran.err) == (0, "")
    manifest = server.get("/operator/datasets/d").json()["labels"][-1]["manifest"]
    stored = json.loads(server.store.blobs.read(server.store.manifest(manifest).report))["notes"]
    assert len(stored) <= MAX_QUEUE_ITEMS
    queue = server.get("/operator/datasets/d/queue?release=2").json()
    assert len(queue["notes"]) + queue["truncated"] == len(stored)
    assert queue["truncated"] > 0
    assert ran.out.splitlines()[4:] == [notes_line(len(stored), 2)]


ROWS = (1, 2, 3, 4, 5)


def many_valued(name: str) -> tuple[tuple[str, ...], bytes]:
    """A command, and an answer to it of more JSON values than a document may hold: a queue's of
    its most items, or a re-import's as the server cuts it."""
    said = [data("a"), text("b"), data("c"), text("d"), data("e")]
    note = ImportNote("unparsed", "t.a", said, 9, ROWS)
    answer: Output
    if name == "queue":
        made_ = [router._note(note)] * MAX_QUEUE_ITEMS  # pyright: ignore[reportPrivateUsage]
        given: Json = {"fields": [], "undeclared": [], "proposals": [], "notes": made_}
        answer = CurationQueue(dataset="d", release=SHA, label=2, truncated=0, **given)
        command = ("queue", "d")
    else:
        changes = (made("changes", "x")[0],) * (MAX_QUEUE_ITEMS + 1)
        published = Published(2, SHA, (note,) * (MAX_QUEUE_ITEMS + 1), changes)
        answer = router._published("d", published)  # pyright: ignore[reportPrivateUsage]
        command = ("reimport", "d", "/x.csv")
    return command, bytes(router._json(answer).body)  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize(
    ("body", "read"),
    [
        (b'{"a": 1, "a": 2}', {"a": 2}),
        (b"[1e999]", [float("inf")]),
        (b"[-Infinity]", [float("-inf")]),
        (b"[9007199254740993]", [9007199254740993]),
        (b'["\\ud800"]', ["\ud800"]),
        (b'["\\uffff"]', ["\uffff"]),
        (b"\xef\xbb\xbf[1]", [1]),
        ("[1]".encode("utf-16"), [1]),
        ("[1]".encode("utf-32"), [1]),
    ],
)
def test_the_client_takes_what_else_the_document_parser_refuses(body: bytes, read: Any) -> None:
    """The forms D470 and ``unbounded_json`` name (``NaN``, which equals nothing, by its kin)."""
    with pytest.raises(JsonError):
        parse_json(body)
    assert unbounded_json(body) == read


@pytest.mark.parametrize("name", ["reimport", "queue"])
def test_the_cli_reads_an_answer_of_more_values_than_a_document_may_hold(
    run_cli: Any, name: str
) -> None:
    command, body = many_valued(name)
    assert values(json.loads(body)) > MAX_VALUES
    with pytest.raises(JsonError):
        parse_json(body)
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=body))
    with httpx.Client(transport=transport, base_url="http://127.0.0.1:8000") as client:
        plain = run_cli(*command, client=client)
        whole = run_cli("--json", *command, client=client)
    assert (plain.code, plain.err, whole.code, whole.err) == (0, "", 0, "")
    assert "@2" in plain.out.splitlines()[0]
    assert json.loads(whole.out) == json.loads(body)


def test_the_cli_says_what_a_cut_answer_leaves_out_and_nothing_of_a_whole_one() -> None:
    """Every line the CLI prints of an answer, cut in each list and in none. A count is of the whole
    list, never of the part the answer gives."""
    notes = [{"kind": "gap", "message": [{"text": "No"}]}] * 2
    changes = [{"descriptor": f"t.{name}", "pointer": "", "happened": "added"} for name in "abc"]
    skipped = [{"pack": "shelf", "descriptor": "t", "pointer": "/x", "codes": ["X"]}]
    whole: Json = {"dataset": "d", "label": 7, "manifest": SHA, "notes": notes, "changes": changes}
    whole["proposers"] = {"release": OTHER, "proposals": [4, 5], "skipped": skipped}
    cut = {**whole, "notes_truncated": 10, "changes_truncated": 20}
    cut["proposers"] = {**whole["proposers"], "proposals_truncated": 30, "truncated": 40}

    def lines(answer: Json) -> list[str]:
        return cli._imported(validated(ImportPublished, answer))  # pyright: ignore[reportPrivateUsage]

    def beside(count: str) -> str:
        return (
            f"  {count} new columns in tables that were there, with nothing set on them: "
            "t.a, t.b, t.c (`aibi queue d --release 7`)"
        )

    read = f"  the curation proposers read {OTHER}"
    ran = ["  proposals: 4, 5", "  skipped from shelf: t /x (X)"]
    assert lines(whole) == [
        f"Published d @7 ({SHA})",
        "  3 changes carried or made by the re-import",
        beside("3"),
        notes_line(2, 7, "aibi"),
        read,
        *ran,
    ]
    assert lines(cut) == [
        f"Published d @7 ({SHA})",
        "  23 changes carried or made by the re-import",
        left_out(20),
        beside("at least 3"),
        notes_line(12, 7, "aibi"),
        left_out(10),
        read,
        ran[0],
        "  … and 30 more proposals",
        ran[1],
        "  … and 40 more skipped",
    ]
    # An answer that gives none of them, as where one item is larger than its share.
    none = {**cut, "notes": [], "changes": [], "proposers": None}
    del none["proposers"]
    assert [line.split()[0] for line in lines(none)[1:]] == ["20", "…", "10", "…"]
    assert lines({**none, "notes_truncated": 0, "changes_truncated": 0}) == lines(whole)[:1]


def test_the_cli_says_which_changes_end_what_was_set_or_keep_it() -> None:
    """Each thing that can have happened to a field, to a table, to a column, to what names them and
    to the dataset: a table or a column that is gone was asked for, and what is set on the dataset
    is said before."""
    at = [("t.a", "/fields/units"), ("t", ""), ("t.b", ""), ("cov:t.c", ""), ("dataset", "/label")]
    found: dict[str, list[str]] = {}
    for happened in get_args(Happened):
        changes = [
            {"descriptor": each, "pointer": pointer, "happened": happened}
            for each, pointer in at
            if (pointer == "") == (happened in ("added", "gone"))
        ]
        answer = {"dataset": "d", "label": 7, "manifest": SHA, "notes": [], "changes": changes}
        printed = cli._imported(validated(ImportPublished, answer))  # pyright: ignore[reportPrivateUsage]
        found[happened] = printed[2:]

    def ended(what: str) -> list[str]:
        said = "ended or read anew by the importer, whatever was set on it"
        return [f"  1 {said}: {what} (`aibi queue d --release 7`)"]

    field = ended("t.a/fields/units")
    kept = "1 kept as set, though the importer reads the new data otherwise"
    assert found == {
        **dict.fromkeys(("proposed", "removed", "returned"), field),
        **{each: [] for each in ("added", "dropped")},
        "kept": [f"  {kept}: t.a/fields/units (`aibi queue d --release 7`)"],
        "gone": ended("cov:t.c"),
    }
    # Five of them are named, and the others counted.
    for count, named in ((5, "t.a, t.b, t.c, t.d, t.e"), (7, "t.a, t.b, t.c, t.d, t.e and 2 more")):
        new = [
            {"descriptor": f"t.{n}", "pointer": "", "happened": "added"} for n in "abcdefg"[:count]
        ]
        answer = {"dataset": "d", "label": 7, "manifest": SHA, "notes": [], "changes": new}
        printed = cli._imported(validated(ImportPublished, answer))  # pyright: ignore[reportPrivateUsage]
        assert printed[2:] == [
            f"  {count} new columns in tables that were there, with nothing set on them: {named} "
            "(`aibi queue d --release 7`)"
        ]


@pytest.mark.parametrize("more", [False, True])
@pytest.mark.parametrize("count", [1, 2])
def test_the_cli_counts_one_as_one(count: int, more: bool) -> None:
    """And never where the answer holds only the first of them, whose number is not known."""
    names = ["t.a", "t.b"][:count]
    changes = [
        {"descriptor": name, "pointer": pointer, "happened": happened}
        for name in names
        for pointer, happened in (("", "added"), ("/fields/units", "proposed"))
    ]
    answer = {"dataset": "d", "label": 7, "manifest": SHA, "notes": [], "changes": changes}
    published = validated(ImportPublished, {**answer, **({"changes_truncated": 3} if more else {})})
    printed = cli._imported(published)  # pyright: ignore[reportPrivateUsage]
    least, them = "at least " if more else "", "it" if count == 1 and not more else "them"
    s, where = "" if them == "it" else "s", "(`aibi queue d --release 7`)"
    fields = ", ".join(f"{name}/fields/units" for name in names)
    assert printed[-2:] == [
        f"  {least}{count} ended or read anew by the importer, whatever was set on {them}: "
        f"{fields} {where}",
        f"  {least}{count} new column{s} in tables that were there, with nothing set on {them}: "
        f"{', '.join(names)} {where}",
    ]
