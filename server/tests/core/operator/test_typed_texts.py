"""Which texts a person types into a draft the server takes, and that it keeps each as it was given
(D483): ``web/tests/fixtures/typed-texts.json``, to which the page's own refusal is held.

The page refuses a text that the server would refuse whatever the draft holds, before it sends one,
so that a token pasted into the wrong field leaves by no request; and it says that nothing of what
is typed is changed. So the domain is written here once, from the classes of
``schemas/visible-form.json`` (every range that D312 escapes and every one that it leaves raw, its
first and its last code point), the categories of Unicode, the noncharacters, the ends of lines, the
blanks, the directions, the bounds and the forms of a secret; and the verdict on each is what the
running server answers over HTTP, as a label, as a definition, as the evidence of either and as that
of a confirmation. ``AIBI_WRITE_GOLDEN=1`` writes the file.

The verdicts are the server's; the file shares with the page only the texts themselves.
"""

import json
import os
from collections.abc import Callable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from aibi.core.schema.limits import MAX_STRING, MAX_TEXT

ROOT = Path(__file__).resolve().parents[4]
FIXTURE = ROOT / "web" / "tests" / "fixtures" / "typed-texts.json"
VISIBLE = json.loads((ROOT / "schemas" / "visible-form.json").read_text(encoding="utf-8"))
Json = dict[str, Any]
Pieces = Sequence[tuple[str, int]]
FIELDS = ("label", "definition", "evidence")

# --- The domain ---------------------------------------------------------------------------------

CATEGORIES = {
    "Lu": "A", "Ll": "z", "Lt": "\u01c5", "Lm": "\u02b0", "Lo": "\u6f22", "Mn": "\u0301",
    "Mc": "\u0903", "Me": "\u20dd", "Nd": "\u0663", "Nl": "\u2160", "No": "\u00bd", "Pc": "_",
    "Pd": "-", "Ps": "(", "Pe": ")", "Pi": "\u00ab", "Pf": "\u00bb", "Po": "\\", "Sm": "+",
    "Sc": "$", "Sk": "^", "So": "\U0001f600", "Zs": "\u00a0", "Zl": "\u2028", "Zp": "\u2029",
    "Cc": "\x00", "Cf": "\u00ad", "Cs": "\ud800", "Co": "\ue000", "Cn": "\u0378",
}  # fmt: skip
"""One of each general category."""

NONCHARACTERS = [
    0xFDD0,
    0xFDEF,
    *(plane << 16 | low for plane in (0, 1, 16) for low in (0xFFFE, 0xFFFF)),
]
"""The ends of each run of them, in the first planes and the last."""

RAW = ("default_ignorable_assigned", "default_ignorable_unassigned", "space_separators")

LINES = {
    "lf": "a\nb", "cr": "a\rb", "crlf": "a\r\nb", "lfcr": "a\n\rb", "nel": "a\x85b", "vt": "a\x0bb",
    "ff": "a\x0cb", "ls": "a\u2028b", "ps": "a\u2029b", "lf last": "a\n", "crlf last": "a\r\n",
    "lf first": "\na", "many": "a\n\n\nb\n",
}  # fmt: skip
BLANKS = {
    "space": " ",
    "spaces": "   ",
    "tab": "\t",
    "line feed": "\n",
    "mixed": " \t\n ",
    "nbsp": "\u00a0",
}
EDGES = {"space first": " a", "space last": "a ", "tab first": "\ta", "tab last": "a\t"}
BIDI = {
    "arabic": "\u0633\u0644\u0627\u0645 abc", "hebrew": "abc \u05e9\u05dc\u05d5\u05dd",
    "override": "abc\u202edef\u202c", "isolate": "\u2067abc\u2069", "marks": "\u200ea\u200fb",
}  # fmt: skip
OTHERS = {
    "nfd": "e\u0301", "nfc": "\u00e9", "zwj": "\U0001f468\u200d\U0001f469", "zwnj": "a\u200cb",
    "flag": "\U0001f3f4\U000e0067\U000e007f", "variation": "\u2764\ufe0f", "bom": "\ufeffa",
    "markup": "<b>&amp;</b>", "quotes": "\"'`", "null": "null", "number": "1", "slash": "/label",
    "reversed pair": "\ude00\ud83d", "pair and a half": "\U0001f600\ud83d",
    "percent": "100%25",
}  # fmt: skip
SPELLED = (
    "\\x00", "a\\xadb", "\\xa0", "\\x0a", "\\u200b", "\\ue000", "\\U000e0041", "\\\\xad",
    "\\x41", "\\xAD", "\\Xad", "\\u00ad", "\\u6f22", "\\U0001f600", "\\U0000200b",
    "\\U00110000", "\\xa",
)  # fmt: skip
"""What a page writes for a character that it does not draw, spelled out, and what no page does."""
TOKEN = "aibi_" + "A" * 43
HANDLE = "ses_" + "B" * 43
SECRETS = {
    "token": TOKEN, "handle": HANDLE, "token cut": TOKEN[:-1], "token prefix": "aibi_",
    "handle after a line": f"see\n{HANDLE}", "handle of capitals": HANDLE.upper(),
    **{f"token beside {ord(one):04x}": f"{one}{TOKEN}{one}" for one in " .-_xé%/"},
    **{
        f"handle encoded {times} times": HANDLE.replace("_", f"%{'25' * (times - 1)}5F")
        for times in range(1, 7)
    },
}  # fmt: skip


def texts() -> Iterator[tuple[str, Pieces]]:
    points = {f"category {name}": ord(one) for name, one in CATEGORIES.items()}
    points |= {f"noncharacter {at:04x}": at for at in NONCHARACTERS}
    ranges = [*VISIBLE["unsafe"], *(one for name in RAW for one in VISIBLE["raw_by_d312"][name])]
    points |= {f"range {at:04x}": at for one in ranges for at in one}
    for name, at in points.items():
        one = chr(at)
        yield f"{name}, alone", [(one, 1)]
        yield f"{name}, first", [(f"{one}b", 1)]
        yield f"{name}, within", [(f"a{one}b", 1)]
        yield f"{name}, last", [(f"a{one}", 1)]
    yield "empty", []
    for of, group in {
        "line": LINES, "blank": BLANKS, "edge": EDGES, "bidi": BIDI, "other": OTHERS,
        "secret": SECRETS, "spelled": {repr(one): one for one in SPELLED},
    }.items():  # fmt: skip
        for name, one in group.items():
            yield f"{of} {name}", [(one, 1)]
    # The bounds are of code points: neither of bytes nor of UTF-16's halves.
    for width, one in enumerate(("a", "\u00e9", "\u6f22", "\U0001f600"), start=1):
        for bound in (MAX_STRING, MAX_TEXT):
            for over in (-1, 0, 1):
                yield f"bound {bound}{over:+d} of {width} bytes", [(one, bound + over)]
    yield "bound with an accent of its own", [("e\u0301", MAX_STRING // 2), ("a", 1)]


def text_of(pieces: Pieces) -> str:
    return "".join(one * times for one, times in pieces)


# --- What the server says -------------------------------------------------------------------------

COLUMNS = 128
TOGETHER = 32
"""How many edits one change makes, so that the listing of the draft's changes holds them all."""


def wide(server: Any) -> Json:
    """A dataset of many columns, so that one request can write a text into each, and a session."""
    directory = server.imports / "wide"
    directory.mkdir()
    names = [f"c{at}" for at in range(COLUMNS)]
    (directory / "wide.csv").write_text(f"{','.join(names)}\n{','.join('1' for _ in names)}\n")
    server.import_("d", directory)
    opened: Json = server.open("d")
    return opened


def set_of(field: str, column: int, value: str) -> Json:
    pointer = "/definition" if field == "definition" else "/label"
    edit = {"op": "set", "descriptor": f"wide.c{column}", "pointer": pointer, "value": value}
    return edit if field != "evidence" else {**edit, "value": "A label", "evidence": value}


def confirm_of(column: int, value: str) -> Json:
    of = {"descriptor": f"wide.c{column}", "pointers": ["/label"]}
    return {"op": "confirm", **of, "evidence": value}


def sent(server: Any, action: str, body: Json) -> Any:
    """A POST of this body, written as a browser's ``JSON.stringify`` writes a lone surrogate."""
    headers = {**server.headers(), "Content-Type": "application/json"}
    path = f"/operator/datasets/d/session/{action}"
    return server.client.post(path, content=json.dumps(body).encode("ascii"), headers=headers)


def verdicts(server: Any, opened: Json, edits: Sequence[Json]) -> list[str | None]:
    """Of each edit, the code that the server refuses it with, or ``None``: asked together, and
    again without those that were refused, until the rest is taken and answered as it was given."""
    found: list[str | None] = [None] * len(edits)
    while waiting := [at for at, code in enumerate(found) if code is None]:
        given = [edits[at] for at in waiting]
        response = sent(server, "preview", {"draft": opened["draft"], "edits": given})
        if response.status_code == 200:
            assert response.json()["edits"] == given
            return found
        assert response.status_code in (400, 422), response.text
        # A refusal is of the request, by the edit, or of the draft it would make, by the column.
        columns = {edit["descriptor"]: at for at, edit in enumerate(given)}
        for refusal in response.json()["refusals"]:
            _, of, one, *rest = refusal["path"].split("/")
            at = int(one) if of == "edits" else columns[one]
            assert rest[-1] == (
                "evidence"
                if "evidence" in given[at]
                else given[at].get("pointer", "")[1:]
                if of == "draft"
                else "value"
            ), refusal
            found[waiting[at]] = refusal["code"]
    return found


def stored(server: Any, opened: Json, edits: Sequence[Json]) -> None:
    """The edits made in one change: the draft holds each text as it was given, and serves it so."""
    body = {"handle": opened["handle"], "expected": opened["draft"], "edits": list(edits)}
    response = sent(server, "change", body)
    assert response.status_code == 200, response.text
    opened["draft"] = response.json()["draft"]
    kept = {
        one.id: one.model_dump(mode="json") for one in server.store.descriptors(opened["draft"])
    }
    listing = server.get(f"/operator/datasets/d/session/changes?draft={opened['draft']}")
    served = {
        (one["descriptor"], one["pointer"]): one["after"] for one in listing.json()["changes"]
    }
    for edit in edits:
        pointer = edit.get("pointer", "/label")
        descriptor = kept[edit["descriptor"]]
        held = (
            descriptor[pointer.removeprefix("/")],
            descriptor["curation"][pointer].get("evidence"),
        )
        side = served[edit["descriptor"], pointer]
        assert held == (side["value"], side["entry"].get("evidence"))
        assert held[1] == edit.get("evidence")
        assert edit["op"] == "confirm" or held[0] == edit["value"]


@pytest.fixture
def every(make_server: Callable[..., Any]) -> list[Json]:
    """Each text of the domain with the server's verdicts; those that it takes are stored."""
    server = make_server()
    opened = wide(server)
    domain = list(texts())
    assert len({name for name, _ in domain}) == len(domain)
    kinds: Mapping[str, Callable[[int, str], Json]] = {
        **{field: lambda at, value, field=field: set_of(field, at, value) for field in FIELDS},
        "confirm": confirm_of,
    }
    said: dict[str, list[str | None]] = {}
    for kind, make in kinds.items():
        codes: list[str | None] = []
        for start in range(0, len(domain), COLUMNS):
            part = domain[start : start + COLUMNS]
            edits = [make(at, text_of(pieces)) for at, (_, pieces) in enumerate(part)]
            found = verdicts(server, opened, edits)
            taken = [edit for edit, code in zip(edits, found, strict=True) if code is None]
            for at in range(0, len(taken), TOGETHER):
                stored(server, opened, taken[at : at + TOGETHER])
            codes += found
        said[kind] = codes
    # The token this server knows is found inside a longer word too, whose form is no token's.
    for make in kinds.values():
        [code] = verdicts(server, opened, [make(0, f"x{server.token}y")])
        assert code == "INVALID_VALUE"
    # What is said of an evidence is said of it alone, whatever it is given for.
    assert said["evidence"] == said["confirm"]
    return [
        {"name": name, "text": [list(one) for one in pieces], **{of: said[of][at] for of in FIELDS}}
        for at, (name, pieces) in enumerate(domain)
    ]


def test_the_file_is_what_the_server_says(every: list[Json]) -> None:
    lines = ",\n".join(json.dumps(one, ensure_ascii=True) for one in every)
    written = f"[\n{lines}\n]\n"
    if os.environ.get("AIBI_WRITE_GOLDEN") == "1":
        FIXTURE.write_text(written, encoding="ascii")
    assert FIXTURE.read_text(encoding="ascii") == written
    # The domain meets every answer of each field.
    assert len(every) > 400
    for field in FIELDS:
        assert {one[field] is None for one in every} == {True, False}
