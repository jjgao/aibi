"""What readers are given of an imported file (SPEC D474, §12.3): the words of the browser's
confirmation (``web/src/operator/Sure.tsx``) say it before the file is sent, and this holds the
whole of it, so that nothing else becomes public unsaid.

Every place in an archive, a workbook, a Parquet file and a CSV that can hold a text of its maker's
holds a mark of its own (``MARKS``: the file, the place and whether readers are given it). The file
is imported as the browser imports it, and every public tool that reads a release, and the
catalogue's pages, are asked of it without a token. The marks found are exactly those that are said
to be served, and each of these is of a kind that the confirmation names (``SAID``). A tool added to
the public ones has to be classed here (``READS``, ``NOTHING``)."""

import hashlib
import io
import json
import re
import zipfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from tests.core.importers.builders import Entry, build_ods, build_xlsx, build_zip
from tests.core.operator.harness import BASE_URL

from aibi.core.api.app import create_app
from aibi.core.api.protection import Policy
from aibi.core.api.serve import tools_of
from aibi.core.catalog.tools import TOOLS

Server = Any
SURE = Path(__file__).resolve().parents[4] / "web" / "src" / "operator" / "Sure.tsx"

READS = {"search_catalog", "describe_dataset", "describe_column", "curation_queue", "run_analysis"}
"""The public tools asked here: those whose answer can hold a text of a release's file."""
NOTHING = {
    "propose_descriptor": "a write",
    "validate_document": "reads no row and names what the document names",
    "count_cohort": "counts, and a readback of what the document names",
    "explain": "what another tool answered",
    "list_analyses": "the registry's entries, and the names a release's tables have",
    "list_leaf_kinds": "the packs' own",
}
"""The others, and why they add nothing to what those give."""

SAID = {
    "dataset": "the dataset's id and its name",
    "table": "the names of its tables",
    "column": "columns, its values and counts",
    "value": "its values and counts",
    "row": "the ids of its rows",
    "sheet": "the names of all of these files and sheets",
    "all sheets": "the names of all its sheets",
    "left out": "the name of each file that is left out, a hidden one too",
    "its folder": "with the folders it is in",
    "given name": "takes this name. Readers see it",
}
"""What the confirmation says of a kind of text, in its words."""


ROWS = 60
"""Enough that a column of a few texts is read as a category, whose values are counted."""


HIDDEN = range(1, 7)
"""The rows of the workbook's first sheet that it hides."""


def _rows(mark: str) -> list[list[str]]:
    """A key and a category, each value of them marked: one in three is the category's other."""
    return [
        [f"id_{mark}{number}", f"{'other' if number % 3 == 0 else 'value'}_{mark}"]
        for number in range(ROWS)
    ]


def _csv(mark: str) -> bytes:
    rows = [["key", f"column_{mark}"], *_rows(mark)]
    return "".join(",".join(row) + "\n" for row in rows).encode()


def _altered(workbook: bytes, parts: Mapping[str, str], *subs: tuple[str, str, str]) -> bytes:
    """A workbook with ``parts`` added and a text put after another in the parts named."""
    held = zipfile.ZipFile(io.BytesIO(workbook))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as made:
        for name in held.namelist():
            text = held.read(name).decode()
            for part, after, put in subs:
                if part == name:
                    assert text.count(after) == 1, (part, after)
                    text = text.replace(after, after + put)
            made.writestr(name, text)
        for name, text in parts.items():
            made.writestr(name, text)
        made.comment = b"zz_workbook_comment"
    return out.getvalue()


def _workbook() -> bytes:
    shown, hidden = _rows("zz_shown"), _rows("zz_hidden")
    cells = [[*left, right[1]] for left, right in zip(shown, hidden, strict=True)]
    for at in HIDDEN:
        cells[at] = [f"id_zz_hidden_row{at}", "value_zz_row", "value_zz_hidden"]
    rows = [["key", "column_zz_shown", "column_zz_hidden"], *cells]
    made = build_xlsx(
        [
            ("zz_sheet", rows),
            ("zz_sheet_hidden", [["id", "x"], ["1", "a"], ["2", "a"]]),
            ("zz_sheet_very_hidden", [["id", "x"], ["1", "b"], ["2", "b"]]),
            ("zz_sheet_empty", []),
        ]
    )
    main = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    core = "http://schemas.openxmlformats.org/package/2006/metadata/core-properties"
    book, first = "xl/workbook.xml", "xl/worksheets/sheet1.xml"
    return _altered(
        made,
        {
            "docProps/core.xml": f'<coreProperties xmlns="{core}"><title>zz_title</title>'
            "<creator>zz_author</creator></coreProperties>",
            "docProps/app.xml": "<Properties><Company>zz_company</Company></Properties>",
            "xl/comments1.xml": f"<comments {main}><authors><author>zz_comment_author</author>"
            '</authors><commentList><comment ref="A1" authorId="0"><text><t>zz_comment</t></text>'
            "</comment></commentList></comments>",
            "customXml/item1.xml": "<x>zz_custom</x>",
        },
        (book, 'name="zz_sheet_hidden"', ' state="hidden"'),
        (book, 'name="zz_sheet_very_hidden"', ' state="veryHidden"'),
        (book, "</sheets>", '<definedNames><definedName name="zz_name">zz_sheet!$A$1'
         "</definedName></definedNames>"),
        (first, "</sheetData>", "<headerFooter><oddHeader>zz_header</oddHeader></headerFooter>"),
        *((first, f'<row r="{at + 2}"', ' hidden="1"') for at in HIDDEN),
        (first, "<worksheet " + main + ">", '<cols><col min="3" max="3" width="9" hidden="1"/>'
         "</cols>"),
    )  # fmt: skip


def _ods() -> bytes:
    """A workbook whose first key has a comment, which such a file holds in the cell itself, beside
    its value; and that keeps a row that was deleted, with who deleted it."""
    made = build_ods(
        [
            ("zz_sheet", [["key", "column_zz_shown"], *_rows("zz_shown")]),
            ("zz_sheet_empty", []),
        ]
    )
    creator = '<dc:creator xmlns:dc="http://purl.org/dc/elements/1.1/">'
    return _altered(
        made,
        {},
        ("content.xml", "<text:p>id_zz_shown0</text:p>", f"<office:annotation>{creator}"
         "zz_comment_author</dc:creator><text:p>zz_comment</text:p></office:annotation>"),
        ("content.xml", "<office:spreadsheet>", '<table:tracked-changes><table:deletion table:id='
         '"ct1" table:type="row" table:position="1"><office:change-info>' + creator +
         "zz_deleted_by</dc:creator></office:change-info><table:deletions><table:cell-content-"
         "deletion><table:change-track-table-cell><text:p>zz_deleted</text:p></table:change-track-"
         "table-cell></table:cell-content-deletion></table:deletions></table:deletion>"
         "</table:tracked-changes>"),
    )  # fmt: skip


def _parquet() -> bytes:
    fields = [
        pa.field("key", pa.string()),
        pa.field("column_zz_shown", pa.string(), metadata={"note": "zz_field_note"}),
    ]
    schema = pa.schema(fields, metadata={"zz_key": "zz_schema_note"})
    keys, values = zip(*_rows("zz_shown"), strict=True)
    out = io.BytesIO()
    pq.write_table(pa.table({"key": keys, "column_zz_shown": values}, schema=schema), out)
    return out.getvalue()


def _archive() -> bytes:
    made = build_zip(
        [
            Entry("zz_empty_folder/"),
            Entry("zz_read_folder/zz_file.csv", _csv("zz_csv")),
            Entry("zz_book.xlsx", _workbook()),
            Entry("zz_folder/zz_inner/zz_paper.docx", b"zz_paper_text"),
            Entry("zz_noted/.zz_store", b"zz_store_text"),
            Entry(".zz_hidden_folder/zz_inside.csv", _csv("zz_inside_text")),
            Entry("__MACOSX/zz_mac_folder/._zz_file.csv", b"zz_mac_text"),
        ]
    )
    out = io.BytesIO(made)
    with zipfile.ZipFile(out, "a") as archive:
        archive.comment = b"zz_archive_comment"
    return out.getvalue()


_CELLS = {
    "id_zz_shown": "row",
    "column_zz_shown": "column",
    "value_zz_shown": "value",
    "other_zz_shown": "value",
}
_WORKBOOK = {
    **_CELLS,
    "column_zz_hidden": "column",
    "value_zz_hidden": "value",
    "other_zz_hidden": "value",
    "value_zz_row": "value",
    "id_zz_hidden_row": "row",
}
FILES: dict[str, tuple[bytes, dict[str, str], str]] = {
    "csv": (
        _csv("zz_csv"),
        {
            "id_zz_csv": "row",
            "column_zz_csv": "column",
            "value_zz_csv": "value",
            "other_zz_csv": "value",
        },
        "names-table",
    ),
    "parquet": (_parquet(), _CELLS, "names-table"),
    "xlsx": (
        _workbook(),
        {
            **_WORKBOOK,
            "zz_sheet": "table",
            "zz_sheet_hidden": "all sheets",
            "zz_sheet_very_hidden": "all sheets",
            "zz_sheet_empty": "all sheets",
        },
        "names-sheets",
    ),
    "ods": (
        _ods(),
        {**_CELLS, "zz_sheet": "table", "zz_sheet_empty": "all sheets"},
        "names-sheets",
    ),
    "zip": (
        _archive(),
        {
            **_WORKBOOK,
            "id_zz_csv": "row",
            "column_zz_csv": "column",
            "value_zz_csv": "value",
            "other_zz_csv": "value",
            "zz_file": "table",
            "zz_book": "sheet",
            "zz_sheet": "sheet",
            "zz_sheet_hidden": "sheet",
            "zz_sheet_very_hidden": "sheet",
            "zz_sheet_empty": "sheet",
            "zz_paper": "left out",
            "zz_folder": "its folder",
            "zz_inner": "its folder",
            "zz_store": "left out",
            "zz_noted": "its folder",
            "zz_hidden_folder": "its folder",
            "zz_inside": "left out",
            "zz_mac_folder": "its folder",
        },
        "names-files",
    ),
}
"""Each file, the marks in it that readers are given, with the kind of each, and the sentence that
says it of a file of its format. Every other mark in it is in none of the answers."""


def _public(public: TestClient, dataset: str) -> str:
    """Everything that the public tools and pages give of a dataset, without a token."""
    texts: list[str] = []

    def ask(tool: str, body: Mapping[str, Any]) -> Any:
        answer = public.post(f"/api/tools/{tool}", json=body)
        assert answer.status_code == 200, answer.text
        texts.append(json.dumps(answer.json(), ensure_ascii=False))
        return answer.json()

    asked: set[str] = {"search_catalog", "describe_dataset", "curation_queue"}
    ask("search_catalog", {})
    described = ask("describe_dataset", {"dataset": dataset})
    ask("curation_queue", {"dataset": dataset})
    for table in described["tables"]:
        for column in table["columns"]:
            asked.add("describe_column")
            ask("describe_column", {"dataset": dataset, "column": column["id"]})
        asked.add("run_analysis")
        if table["descriptor"]["fields"].get("primary_key") is None:
            continue
        columns = [
            {"column": column["id"]}
            for column in table["columns"]
            if column.get("datatype") == "category"
        ]
        document = {
            "aibi": "1",
            "dataset": dataset,
            "unit": table["id"],
            "cohorts": {"all": {"all": []}},
            "views": [
                {"analysis": "summary.members", "cohorts": ["all"], "params": {}},
                {
                    "analysis": "summary.distribution",
                    "cohorts": ["all"],
                    "params": {"columns": columns},
                },
            ],
        }
        ask("run_analysis", {"document": document})
    assert asked == READS
    for page in ("/", f"/datasets/{dataset}"):
        answer = public.get(page, headers={"Accept": "text/html"})
        assert answer.status_code == 200, page
        texts.append(answer.text)
    return "\n".join(texts)


def _marks(text: str) -> set[str]:
    """The marks in a text: each run of the letters they are made of that holds ``zz_``."""
    found = re.findall(r"[a-z_]*zz_[a-z_]+", text)
    return {mark.strip("_") for mark in found}


def _sentences() -> dict[str, str]:
    source = SURE.read_text(encoding="utf-8")
    return dict(re.findall(r'"?([a-z-]+)"?:\s+"([^"\n]+)",', source))


def test_every_public_tool_is_asked_or_gives_nothing_more() -> None:
    assert {tool.name for tool in TOOLS} == READS | set(NOTHING)


@pytest.mark.parametrize("extension", FILES)
def test_readers_are_given_the_marks_that_the_confirmation_names_and_no_other(
    server: Server, extension: str
) -> None:
    content, served, sentence = FILES[extension]
    uploaded = server.client.post(
        "/operator/datasets/zz/uploads",
        params={"extension": extension},
        content=content,
        headers={**server.headers("zz_operator"), "Content-Type": "application/octet-stream"},
    )
    assert uploaded.status_code == 200, uploaded.text
    body = {
        "source": {"upload": uploaded.json()["upload"]},
        "original_name": f"zz_given.{extension}",
        "name": "zz_dataset",
    }
    published = server.post("/operator/datasets/zz/import", body)
    assert published.status_code == 200, published.text
    alone = {"zz_given": "given name"} if sentence == "names-table" else {}
    want = {**served, **alone, "zz_dataset": "dataset"}
    # The operator tests' server has no tools: the same store, an application with them.
    policy = Policy.of(server.config, csrf_key=b"k" * 32)
    tools = create_app(policy, server.services, tools=tools_of(server.config, server.store, None))
    with TestClient(tools, base_url=BASE_URL) as public:
        text = _public(public, "zz")
    assert uploaded.json()["upload"].partition(".")[0] in text
    if extension == "zip":  # The confirmation names the SHA-256 of the file sent, and no other.
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            held = [archive.read(member) for member in archive.namelist()]
        digests = {hashlib.sha256(member).hexdigest() for member in held}
        assert len(digests) > 1
        assert [digest for digest in digests if digest in text] == []
    found = _marks(text)
    # A table of a workbook in an archive is named for both, and an id joins the words of a name.
    unknown = {mark for mark in found if mark not in want}
    joined = {f"{book}_{sheet}" for book in want for sheet in want}
    assert unknown <= joined, unknown - joined
    assert set(want) - found == set()
    sentences = _sentences()
    words = f"{sentences[sentence]} {sentences['readers-see']}"
    for mark, kind in want.items():
        assert SAID[kind] in words, mark
