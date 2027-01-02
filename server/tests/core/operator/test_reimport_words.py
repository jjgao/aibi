"""What the browser's confirmation of a re-import says (SPEC R88a, D475), in fixed words
(``web/src/operator/Sure.tsx``, ``Reimport.tsx``, ``Ways.tsx``, ``Notes.tsx``), and the server does.

The page reads nothing of the file and works out nothing of what a re-import would do: it says what
holds of every one. So each sentence is written out here (``WORDS``), held to the page's, and run:
a file is sent over a release as the page sends it, and what a sentence says is looked for in what
the server then publishes, serves or refuses.

Mutants: any sentence reworded; the tables of a zip kept that the next one does not have; a setting
that ends in silence; a proposal dropped."""

import hashlib
import io
import json
import re
import sqlite3
import zipfile
from collections.abc import Callable, Iterator, Mapping
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.core.operator.harness import BASE_URL, Server, surveys_registry

from aibi.core.api.app import create_app
from aibi.core.api.protection import Policy
from aibi.core.api.serve import tools_of
from aibi.core.schema.curation import ProposalInput
from aibi.core.store.proposals import propose_descriptor

Json = dict[str, Any]
MakeServer = Callable[..., Server]
Ask = Callable[..., Any]

WEB = Path(__file__).resolve().parents[4] / "web" / "src" / "operator"
WORDS = {
    "serves-new": (
        "Readers who name no release are served the new one from then on. The release it "
        "replaces can still be read by its number until it is withdrawn."
    ),
    "file-seen": (
        "Take all that the file holds as seen by readers, as far as the dataset's "
        "settings do not hide it. They also see the file's SHA-256, by which anyone who "
        "has the same file knows it."
    ),
    "settings-stay": (
        "The dataset's label and name, its smallest count that may be shown and whether "
        "row ids are allowed stay as they are shown here. The server may have a smallest "
        "count of its own."
    ),
    "rest-goes": (
        "The new release has the tables and columns that the server reads in this file, "
        "the columns derived from those, and no others. What is not in the file goes, "
        "with the relationships, coverages and endpoints that name it, and with any label"
        " or definition set there."
    ),
    "asks-first": (
        "If something that an operator set here, and that can hide something, would end, "
        "the server asks first and publishes nothing. Words that hide nothing, such as "
        "what one row of a table is, can be replaced without a question."
    ),
    "shows-unasked": (
        "More can be shown than now, without a question, where a table or column is new, "
        "where values come under a name that had others before, and where nobody has "
        "confirmed what the server read. Look at what is new in the file first."
    ),
    "proposals-wait": (
        "Every open proposal stays open. It is then listed as not made against the latest"
        " published release, unless its proposer makes it again. One on a table or column"
        " that is gone can only be rejected. The packs' proposers run before the server "
        "answers, and may add proposals."
    ),
    "file-kept": ("The server keeps the file, even where it refuses the re-import."),
}
"""The sentences of the confirmation that are a re-import's alone; an import's are held by
``test_import_is_public.py``."""
OTHERS = {
    "Reimport.tsx": (
        "The file is published as the dataset's next release as soon as it is imported: readers "
        "who name no release are served it then. There is no draft to look at first.",
        "One file is the whole of the next release. For several tables, choose a workbook or a "
        ".zip that has all of them.",
        "A new version of the table",
        "Another table, named after the file:",
        "a file that is sent from this page is read by the server's own importer of files, "
        "aibi.files, and entries of this release name others.",
        "no entry of this release names its importer any more, so this page cannot say what the "
        "dataset came from.",
    ),
    "Ways.tsx": (
        "Without --name, the label and the name that the dataset has can be replaced by the "
        "source's.",
    ),
    "Notes.tsx": (
        "new in this release",
        "gone, with what the file does not have",
        "taken out: the importer gives nothing for it now",
        "the importer's new proposal is taken",
        "what was set there, or that it was removed, stays, though the importer now gives "
        "something else or nothing",
    ),
    "Import.tsx": (
        "What went is listed by its id, as far as the server lists it, and not what was set on it. "
        "What was added has nothing set on it by an operator.",
    ),
}

ROWS = 60
"""Enough that a column of a few texts is read as a category, whose values are counted."""
CODES = [f"zz_code_{number % 3}" for number in range(ROWS)]
AREAS = [f"zz_area_{number % 4}" for number in range(ROWS)]


def csv_of(**columns: list[str]) -> bytes:
    rows = [list(columns), *map(list, zip(*columns.values(), strict=True))]
    return "".join(",".join(row) + "\n" for row in rows).encode()


def ids(prefix: str, count: int = ROWS) -> list[str]:
    return [f"{prefix}{number}" for number in range(count)]


def zip_of(files: Mapping[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return out.getvalue()


def patients(**more: list[str]) -> bytes:
    return csv_of(**{"id": ids("p"), "code": CODES, **more})


def uploaded(server: Server, content: bytes, extension: str) -> str:
    answer = server.client.post(
        f"/operator/datasets/d/uploads?extension={extension}",
        content=content,
        headers={**server.headers(), "Content-Type": "application/octet-stream"},
    )
    assert answer.status_code == 200, answer.text
    name: str = answer.json()["upload"]
    return name


def first(server: Server, content: bytes, original: str = "patients.csv") -> Json:
    extension = original.rpartition(".")[2]
    source = {"upload": uploaded(server, content, extension)}
    body = {"source": source, "original_name": original, "name": "Study"}
    answer = server.post("/operator/datasets/d/import", body)
    assert answer.status_code == 200, answer.text
    found: Json = answer.json()
    return found


def replaces(server: Server) -> Json:
    found: Json = server.get("/operator/datasets/d/replaces").json()
    return found


def again(server: Server, content: bytes, original: str = "patients.csv") -> Any:
    """A file sent over the latest release as the page sends it: the four members, and no more."""
    shown = replaces(server)
    body = {
        "source": {"upload": uploaded(server, content, original.rpartition(".")[2])},
        "original_name": original,
        "name": shown["name"],
        "expected": shown["release"],
    }
    return server.post("/operator/datasets/d/reimport", body)


def done(answer: Any) -> Json:
    assert answer.status_code == 200, answer.text
    found: Json = answer.json()
    return found


def asked(answer: Any) -> list[str]:
    """What the server asks about; it published nothing."""
    assert answer.status_code == 409, answer.text
    refusals = answer.json()["refusals"]
    assert {each["code"] for each in refusals} <= {"CURATION_MOVED", "PROTECTION_LOST"}
    return [each["path"] for each in refusals]


def set_(descriptor: str, pointer: str, value: Any) -> Json:
    return {"op": "set", "descriptor": descriptor, "pointer": pointer, "value": value}


def descriptors(server: Server) -> dict[str, Json]:
    latest = server.store.latest("d")
    assert latest is not None
    found = server.store.descriptors(latest.manifest)
    return {each.id: each.model_dump(mode="json") for each in found}


@pytest.fixture
def public(server: Server) -> Iterator[Ask]:
    yield from asking(server)


def asking(server: Server) -> Iterator[Ask]:
    """The public tools over the same store, asked without a token."""
    policy = Policy.of(server.config, csrf_key=b"k" * 32)
    tools = create_app(policy, server.services, tools=tools_of(server.config, server.store, None))
    with TestClient(tools, base_url=BASE_URL) as client:

        def ask(tool: str, **body: Any) -> Any:
            given = body if tool == "run_analysis" else {"dataset": "d", **body}
            return client.post(f"/api/tools/{tool}", json=given)

        yield ask


def seen(ask: Ask) -> str:
    """What anyone is given of the latest release: every table and column, and the unit's rows."""
    described = ask("describe_dataset")
    assert described.status_code == 200, described.text
    texts = [described.text, ask("curation_queue").text]
    for table in described.json()["tables"]:
        ids_ = [column["id"] for column in table["columns"]]
        texts += [ask("describe_column", column=each).text for each in ids_]
        if table["descriptor"]["fields"].get("primary_key") is None:
            continue
        kinds = {column["id"]: column.get("datatype") for column in table["columns"]}
        shown = [{"column": each} for each in ids_ if kinds[each] == "category"]
        views: list[Json] = [{"analysis": "summary.members", "cohorts": ["all"], "params": {}}]
        if shown:
            params = {"columns": shown}
            views.append({"analysis": "summary.distribution", "cohorts": ["all"], "params": params})
        document = {
            "aibi": "1",
            "dataset": "d",
            "unit": table["id"],
            "cohorts": {"all": {"all": []}},
            "views": views,
        }
        for view in views:
            texts.append(ask("run_analysis", document={**document, "views": [view]}).text)
    return "\n".join(texts)


# --- The sentences --------------------------------------------------------------------------------


def test_each_sentence_is_the_one_that_the_page_shows() -> None:
    source = (WEB / "Sure.tsx").read_text(encoding="utf-8")
    shown = dict(re.findall(r'"?([a-z-]+)"?:\s+"([^"\n]+)",', source))
    assert {key: shown.get(key) for key in WORDS} == WORDS
    for name, sentences in OTHERS.items():
        text = (WEB / name).read_text(encoding="utf-8")
        for sentence in sentences:
            assert sentence in text, sentence


def test_readers_are_served_the_new_release_and_the_one_before_by_its_number(
    server: Server, public: Ask
) -> None:
    first(server, patients())
    assert done(again(server, patients(area=AREAS)))["label"] == 2
    assert "zz_area_0" in seen(public)
    for release, there in ((1, False), (2, True)):
        answer = public("describe_dataset", release=release)
        assert answer.status_code == 200, answer.text
        assert ("patients.area" in answer.text) is there
    assert server.post("/operator/datasets/d/withdraw", {"release": 1}).status_code == 200
    gone = public("describe_dataset", release=1)
    assert gone.status_code >= 400
    assert "RELEASE_WITHDRAWN" in gone.text
    assert public("describe_dataset").json()["tables"] != []


@pytest.mark.parametrize("hidden", [False, True])
def test_all_of_the_file_is_seen_but_for_what_the_settings_hide_and_its_digest_always(
    server: Server, public: Ask, hidden: bool
) -> None:
    first(server, patients(area=AREAS))
    if hidden:
        edits = [set_("dataset", "/fields/disclosure", {"min_cell_count": 50})]
        edits.append(set_("patients", "/fields/withhold_under_k", True))
        server.curate("d", *edits)
    content = patients(area=[each.upper() for each in AREAS])
    done(again(server, content))
    found = seen(public)
    assert hashlib.sha256(content).hexdigest() in found
    for mark in ("ZZ_AREA_1", "zz_code_2", "p7"):
        assert (mark in found) is not hidden, mark


@pytest.mark.parametrize("by_operator", [False, True])
def test_the_four_of_the_dataset_stay_and_the_server_s_own_count_is_another_matter(
    make_server: MakeServer, by_operator: bool
) -> None:
    server = make_server(disclosure={"min_cell_count_floor": 7})
    first(server, patients())
    if by_operator:
        edits = [
            set_("dataset", "/label", "Set by hand"),
            set_("dataset", "/fields/disclosure", {"min_cell_count": 5, "allow_row_ids": False}),
        ]
        server.curate("d", *edits)
    four = ("label_held", "name_held", "min_cell_count", "allow_row_ids")
    before = replaces(server)
    assert before["min_cell_count"] == (5 if by_operator else None)
    assert before["allow_row_ids"] is not by_operator
    done(again(server, patients(area=AREAS), "patients.csv"))
    done(again(server, patients(), "another.csv"))
    after = replaces(server)
    assert after["label"] == before["label"] + 2
    assert [after[each] for each in four] == [before[each] for each in four]
    # None of the dataset's is above the floor, and readers are served by that.
    for ask in asking(server):
        assert '"min_cell_count":7' in ask("describe_dataset").text.replace(" ", "")


FILES = {
    "trees.csv": csv_of(
        tree_id=ids("t"),
        plot_id=[f"plot{number % 20}" for number in range(ROWS)],
        height=[str(number + 1) for number in range(ROWS)],
        note=CODES,
    ),
    "plots.csv": csv_of(plot_id=ids("plot", 20), soil=CODES[:20]),
}


def without_notes() -> bytes:
    rows = FILES["trees.csv"].decode().splitlines()
    return "".join(row.rpartition(",")[0] + "\n" for row in rows).encode()


def derived(of: str) -> Json:
    by = {"op": "value_map", "input": of, "map": {"zz_code_0": "none"}}
    if of == "height":
        by = {"op": "arith", "operator": "*", "args": [of, 2]}
    fields = {"datatype": "number" if of == "height" else "category", "derived": by}
    column = {"kind": "column", "id": f"trees.from_{of}", "label": "Derived", "fields": fields}
    return {"op": "put", "descriptor": column}


def test_what_the_file_does_not_have_goes_with_what_names_it_and_its_words(server: Server) -> None:
    """S40: a zip without one of its tables, where nothing that hides is set on it."""
    first(server, zip_of(FILES), "all.zip")
    server.curate(
        "d",
        derived("height"),
        set_("trees.note", "/label", "A note"),
        set_("plots.soil", "/definition", "What it stands on"),
    )
    before = descriptors(server)
    [rel] = [each for each in before if each.startswith("rel:")]
    assert {"plots", "plots.plot_id", "plots.soil", "trees.note"} <= before.keys()
    without = without_notes()
    published = done(
        again(server, zip_of({"trees.csv": without, "walks.csv": b"walk_id\na\nb\n"}), "next.zip")
    )
    now = descriptors(server)
    tables = {"trees", "trees.tree_id", "trees.plot_id", "trees.height", "trees.from_height"}
    assert {each for each in now if ":" not in each} == {
        *tables,
        "dataset",
        "walks",
        "walks.walk_id",
    }
    assert all("plots" not in each for each in now)
    assert now["trees.from_height"]["fields"] == before["trees.from_height"]["fields"]
    # The answer lists what went by its id alone, and nothing that was set there.
    happened = {
        (each["descriptor"], each["pointer"]): each["happened"] for each in published["changes"]
    }
    for gone in ("plots", "plots.soil", "trees.note", rel):
        assert happened[gone, ""] == ("removed" if gone == rel else "gone"), gone
    assert "A note" not in json.dumps(published["changes"])
    assert "What it stands on" not in json.dumps(published)
    added = {at for (at, pointer), did in happened.items() if did == "added" and not pointer}
    assert {"walks", "walks.walk_id"} <= added
    for each in added:
        said = now[each]["curation"].values()
        assert [one["by"] for one in said if one["by"].startswith("operator:")] == [], each


def test_a_column_that_is_derived_from_one_that_is_gone_goes_only_once_that_is_answered(
    server: Server,
) -> None:
    first(server, FILES["trees.csv"], "trees.csv")
    server.curate("d", derived("note"))
    before = replaces(server)
    assert asked(again(server, without_notes(), "trees.csv")) == ["/descriptors/trees.note"]
    assert replaces(server) == before


def test_a_file_of_one_table_over_several_takes_the_others_out(server: Server) -> None:
    first(server, zip_of(FILES), "all.zip")
    done(again(server, FILES["trees.csv"], "trees.csv"))
    assert {each["id"] for each in replaces(server)["tables"]} == {"trees"}


HIDES = [
    ("patients.area", "/fields/identifier", True),
    ("patients.area", "/fields/datatype", "string"),
    ("patients", "/fields/withhold_under_k", True),
]


@pytest.mark.parametrize(("descriptor", "pointer", "value"), HIDES)
def test_what_hides_and_would_end_is_asked_about_and_nothing_is_published(
    server: Server, descriptor: str, pointer: str, value: Any
) -> None:
    first(server, patients(area=AREAS))
    server.curate("d", set_(descriptor, pointer, value))
    before = replaces(server)
    sent = (patients(), "patients.csv") if "." in descriptor else (patients(), "another.csv")
    assert any(descriptor in path for path in asked(again(server, *sent)))
    assert replaces(server) == before


def test_what_one_row_is_is_replaced_without_a_question(server: Server) -> None:
    first(server, patients())
    server.curate("d", set_("patients", "/fields/grain", "one visit of a patient"))
    visits = csv_of(id=[f"p{number % 30}" for number in range(ROWS)], visit=ids("v"), code=CODES)
    done(again(server, visits))
    assert descriptors(server)["patients"]["fields"].get("grain") != "one visit of a patient"


def test_what_can_be_shown_besides_without_a_question(server: Server, public: Ask) -> None:
    """A column that is new, values under a name that had others, and what nobody confirmed."""
    first(server, patients(area=AREAS))
    edits = [set_("patients.area", "/fields/identifier", True)]
    server.curate("d", *edits, set_("dataset", "/fields/disclosure", {"min_cell_count": 5}))
    assert "zz_area_1" not in seen(public)
    done(again(server, patients(area=AREAS, zip=AREAS)))
    assert "zz_area_1" in seen(public), "a copy of the hidden column"
    done(again(server, csv_of(id=ids("p"), code=AREAS, area=CODES)))
    found = public("describe_column", column="patients.code").text
    assert "zz_area_1" in found, "what was hidden, under the other header"
    described = public("describe_column", column="patients.id").json()
    assert "p1" not in json.dumps(described), "the key's own values, as the server read it"
    few = ["p0", *[f"p{number % 5}" for number in range(1, ROWS)]]
    done(again(server, csv_of(id=few, code=CODES, area=AREAS)))
    assert '"p1"' in public("describe_column", column="patients.id").text, (
        "the key nobody confirmed"
    )


def test_the_file_is_there_after_a_refusal(server: Server) -> None:
    first(server, patients(area=AREAS))
    server.curate("d", set_("patients.area", "/fields/identifier", True))
    content = patients()
    asked(again(server, content))
    names = {path.name for path in server.store.root.rglob("*") if path.is_file()}
    assert f"{hashlib.sha256(content).hexdigest()}.csv" in names


def test_proposals_stay_open_as_stale_but_for_those_that_are_made_again(
    make_server: MakeServer,
) -> None:
    server = make_server(registry=surveys_registry())
    first(server, zip_of(FILES), "all.zip")
    server.curate("d", set_("dataset", "/fields/packs", ["surveys"]))
    sent = [("trees.note", "A note"), ("trees.height", "How high")]
    for at, text in sent:
        propose(server, at, text)
    before = proposals(server)
    assert {at for at, _, _ in before} >= {"trees.note", "trees.height"}
    without = without_notes()
    published = done(
        again(server, zip_of({"trees.csv": without, "walks.csv": b"walk_id\na\nb\n"}), "next.zip")
    )
    after = proposals(server)
    assert {(at, number) for at, number, _ in before} <= {(at, number) for at, number, _ in after}
    stale = {at: old for at, _, old in after}
    assert stale["trees.note"] is stale["trees.height"] is True
    assert stale["trees"] is stale["walks"] is False, "the pack's proposer makes its own again"
    ran = published["proposers"]
    assert {number for at, number, _ in after if at == "walks"} <= set(ran["proposals"])
    number = {at: one for at, one, _ in after}
    opened = server.open("d")
    refused = server.change("d", opened, {"op": "accept", "proposal": number["trees.note"]})
    assert refused.status_code >= 400, refused.text
    taken = server.change("d", opened, {"op": "accept", "proposal": number["trees.height"]})
    assert taken.status_code == 200, taken.text
    path = f"/operator/datasets/d/proposals/{number['trees.note']}/reject"
    assert server.post(path).status_code == 200


def propose(server: Server, at: str, text: str) -> int:
    given = {"descriptor": at, "pointer": "/definition", "evidence": "Why", "value": text}
    return propose_descriptor(
        server.store, "d", ProposalInput.model_validate(given), "agent:helper"
    )


def proposals(server: Server) -> list[tuple[str, int, bool]]:
    found = server.get("/operator/datasets/d/queue").json()["proposals"]
    return [(each["descriptor"], each["id"], each["stale"]) for each in found]


def test_what_happened_to_a_field_is_what_the_answer_s_words_say(server: Server) -> None:
    """``CHANGED`` in ``Notes.tsx``: each word of the server's that is of a field of what is there
    still; a whole descriptor's are held above, and ``returned`` and ``dropped`` by the
    carry's own tests."""
    first(server, patients(n=[str(number) for number in range(ROWS)]))
    key, grain = ("patients", "/fields/primary_key"), ("patients", "/fields/grain")
    before = descriptors(server)["patients"]["fields"]
    assert before["primary_key"] == ["id"]
    server.curate("d", {"op": "confirm", "descriptor": "patients", "pointers": [grain[1]]})
    many = [f"p{number % 5}" for number in range(ROWS)]
    happened = told(done(again(server, csv_of(id=many, code=CODES, n=AREAS))))
    # The importer's new proposal is taken; nothing is given for a key that is none now; and what
    # was set stays, though nothing is given for it either.
    assert happened["patients.n", "/fields/datatype"] == "proposed"
    assert (happened[key], happened[grain]) == ("removed", "kept")
    now = descriptors(server)["patients"]["fields"]
    assert ("primary_key" in now, now["grain"]) == (False, before["grain"])


def test_what_an_operator_removed_stays_removed_and_is_said_to(server: Server) -> None:
    first(server, patients())
    server.curate("d", {"op": "remove", "descriptor": "patients", "pointer": "/fields/grain"})
    many = [f"p{number % 5}" for number in range(ROWS)]
    happened = told(done(again(server, csv_of(id=many, code=CODES, n=ids("n")))))
    assert happened["patients", "/fields/grain"] == "kept"
    assert "grain" not in descriptors(server)["patients"]["fields"]


def told(published: Json) -> dict[tuple[str, str], str]:
    return {(at["descriptor"], at["pointer"]): at["happened"] for at in published["changes"]}


# --- The choice of the table, and what is not offered ---------------------------------------------


def test_the_file_is_that_table_again_under_its_name_and_another_under_its_own(
    server: Server,
) -> None:
    first(server, patients())
    server.curate("d", set_("patients", "/definition", "Who came"))
    [table] = replaces(server)["tables"]
    done(again(server, patients(area=AREAS), f"{table['name']}.csv"))
    assert descriptors(server)["patients"]["definition"] == "Who came"
    done(again(server, patients(), "patients (1).csv"))
    now = descriptors(server)
    [other] = [each for each in now.values() if each["kind"] == "table"]
    assert (other["id"], other["label"], other.get("definition")) == (
        "patients_1", "patients (1)", None,
    )  # fmt: skip


def test_the_importers_that_a_release_names(make_server: MakeServer) -> None:
    server = make_server(
        registry=surveys_registry(),
        databases={"db": {"kind": "sqlite", "path": "imports/db.sqlite"}},
    )
    (server.imports / "patients.csv").write_bytes(patients())
    path: Json = {"source": {"path": str(server.imports / "patients.csv")}}
    assert (
        server.post("/operator/datasets/p/import", {**path, "pack": "surveys"}).status_code == 200
    )
    with closing(sqlite3.connect(server.imports / "db.sqlite")) as made:
        made.executescript("create table t (id text primary key); insert into t values ('a');")
    source: Json = {"source": {"connection": "db"}}
    assert server.post("/operator/datasets/b/import", source).status_code == 200
    first(server, patients())

    def importers(dataset: str) -> list[str]:
        found: list[str] = server.get(f"/operator/datasets/{dataset}/replaces").json()["importers"]
        return found

    assert importers("d") == ["aibi.files"]
    for dataset in ("p", "b"):
        assert importers(dataset) not in ([], ["aibi.files"]), dataset
    # Every entry stated by an operator: none names an importer, of a file as of anything else.
    server.curate(
        "d",
        *[
            {"op": "confirm", "descriptor": at, "pointers": sorted(each["curation"])}
            for at, each in descriptors(server).items()
        ],
    )
    assert importers("d") == []
