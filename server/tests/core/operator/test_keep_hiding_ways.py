"""The ways on from a re-import that asks for what an operator set on something that is there still
(SPEC D482), each as the refusal says it, and what the answer then tells.

Mutants: what is kept asked for again; a keep of another source, of another reading of it, or of a
release that is not the latest; more given up than was asked for; what was not asked for accepted,
or given up without the release that asked; a cell's text in a refusal or a note; the CLI's line of
what was kept left out."""

import itertools
import json
from pathlib import Path
from typing import Any

import pytest
from tests.core.importers.asking import STALE, keeping, naming, others
from tests.core.operator.harness import Cli
from tests.core.operator.test_curation_moved import (
    OTHERS,
    codes,
    command,
    descriptors,
    hide,
    moved,
    served,
    set_,
    words,
)

Json = dict[str, Any]
Server = Any
Cells = list[str]
ROWS = 36


def marks(*given: str) -> Cells:
    return [given[row % len(given)] for row in range(ROWS)]


ZIPS, AREAS = marks("10115", "10117", "10119"), marks("sec0", "sec1", "sec2")
ODD = [*ZIPS[:-2], "x1", "x2"]
"""Too many that are no number for the importer to read the others as numbers."""
TEXT = [f"u{row}" for row in range(ROWS)]
"""Cells that the importer reads as text."""
CODED = marks("NA", "sec1", "sec2", "sec3")
"""Cells with a token that the importer reads as missing."""


class File:
    """One table, of a key and a column whose cells are given."""

    def __init__(self, server: Server) -> None:
        self.server = server
        self.turns = itertools.count(1)

    def write(self, **columns: Cells) -> Json:
        at = self.server.imports / f"w{next(self.turns)}"
        at.mkdir()
        keyed = {"id": [f"r{row}" for row in range(ROWS)], **columns}
        rows = [",".join(row) for row in zip(*keyed.values(), strict=True)]
        (at / "t.csv").write_text("\n".join([",".join(keyed), *rows, ""]))
        return {"source": {"path": str(at)}}

    def import_(self, **columns: Cells) -> None:
        answer = self.server.post("/operator/datasets/d/import", self.write(**columns))
        assert answer.status_code == 200, answer.text

    def send(self, body: Json, *settings: str, **given: Any) -> Any:
        """The re-import, giving up what it asks for on ``settings`` in the release that asked."""
        if settings:
            asked = self.server.post("/operator/datasets/d/reimport", {**body, **given})
            ends = naming(asked.json().get("refusals", ()))
            given = {
                "expected": self.server.store.latest("d").manifest,
                "gives_up": {"settings": {each: ends.get(each, ["all"]) for each in settings}},
                **given,
            }
        return self.server.post("/operator/datasets/d/reimport", {**body, **given})

    def keep(self, body: Json, *settings: str, **given: Any) -> Any:
        """The re-import, keeping all that it says can be, and giving up what is on ``settings``."""
        refused = self.send(body)
        assert refused.status_code == 409, "nothing was asked"
        given = {**keeping(refused.json()["refusals"]), **given}
        for each in settings:
            given["keeps"].pop(each, None)
        given["expected"] = self.server.store.latest("d").manifest
        return self.send(body, *settings, **given)


@pytest.fixture
def file(server: Server) -> File:
    return File(server)


def file_of(body: Json) -> Path:
    return Path(body["source"]["path"], "t.csv")


def field(server: Server, name: str, column: str = "t.code") -> Any:
    return getattr(descriptors(server)[column].fields, name)


def told(answer: Any) -> dict[str, str]:
    """What the answer says happened, by its place; a source's name is the dataset's (D476)."""
    assert answer.status_code == 200, answer.text
    return {
        each["descriptor"] + each["pointer"]: each["happened"]
        for each in answer.json()["changes"]
        if each["descriptor"] != "dataset"
    }


def lists(server: Server, *values: str) -> bool:
    said = served(server)
    return any(f'"value":{{"data":"{value}"}}' in said for value in values)


# --- Kept ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("how", ["set", "removed"])
def test_a_column_that_was_hidden_by_its_type_stays_so_whatever_its_cells_are(
    server: Server, file: File, how: str
) -> None:
    """The case that this began with: one cell of postcodes that is no number. It is asked for once
    of each other reading, and stays as it is by an answer that gives nothing up."""
    edit = {"op": "remove", "descriptor": "t.code", "pointer": "/fields/datatype"}
    file.import_(code=ZIPS)
    server.curate("d", set_("t.code", "datatype", "string") if how == "set" else edit)
    # What the importer infers of each: a category twice, text, whole numbers twice, a category.
    said = []
    for cells in (ODD, AREAS, TEXT, ZIPS, ZIPS[::-1], AREAS):
        body = file.write(code=cells)
        answer = file.send(body)
        said.append(answer.status_code == 409)
        if said[-1]:
            assert codes(answer) == moved("t.code")
            assert told(file.keep(body)).get("t.code/fields/datatype") == "kept"
        assert field(server, "datatype") == ("string" if how == "set" else None)
        assert not lists(server, *cells)
        assert codes(file.send(body)) == [("NO_CHANGE", None)]
    # Text is what was set; what is inferred of numbers is what it was when that was kept last.
    assert said == [True, False, how == "removed", True, False, True]


def test_a_column_without_a_value_for_once_is_asked_about_when_they_return(
    server: Server, file: File
) -> None:
    """An export with nothing to infer from, and then one as before: nothing was in view last."""
    file.import_(code=AREAS)
    server.curate("d", {"op": "remove", "descriptor": "t.code", "pointer": "/fields/datatype"})
    assert codes(file.send(file.write(code=marks("")))) == []
    body = file.write(code=AREAS[::-1])
    assert codes(file.send(body)) == moved("t.code")
    assert codes(file.keep(body)) == []
    assert not lists(server, "sec1")


# --- The ways on ----------------------------------------------------------------------------------


def test_an_identifier_hides_what_is_given_up(server: Server, file: File) -> None:
    """Whoever gives a type up can hide the column by ``identifier`` first, over which no file ever
    infers another thing. Nothing is shown at any step, nor asked by a later file."""
    file.import_(code=AREAS)
    server.curate("d", {"op": "confirm", "descriptor": "t.code", "pointers": ["/fields/datatype"]})
    server.curate("d", set_("t.code", "permissible_values", {"values": [{"value": "sec1"}]}))
    body = file.write(code=[*TEXT[:-1], "u0"])
    values = ("CONFLICTING_MEMBERS", "/descriptors/t.code/fields/permissible_values")
    refused = file.send(body)
    assert codes(refused) == [OTHERS, *moved("t.code"), values]
    assert others(refused.json()["refusals"]) == [("t.code", "/fields/permissible_values")]
    server.curate("d", hide("t.code"))
    ends = {"t.code": ["/fields/datatype", "/fields/permissible_values"]}
    latest = server.store.latest("d").manifest
    assert codes(file.send(body, expected=latest, gives_up={"settings": ends})) == []
    assert field(server, "identifier") is True
    assert (field(server, "datatype"), field(server, "permissible_values")) == ("string", None)
    for cells in (AREAS, ZIPS):
        assert codes(file.send(file.write(code=cells))) == []
        assert not lists(server, *cells)


def test_a_new_missing_token_is_added_and_kept_and_then_nothing_is_asked(
    server: Server, file: File
) -> None:
    file.import_(code=CODED)
    codes_: Json = {"NA": "UNKNOWN", "sec1": "NOT_APPLICABLE"}
    server.curate("d", set_("t.code", "missing_codes", codes_))
    body = file.write(code=[*CODED[:-1], "N/A"])
    refused = file.send(body)
    assert codes(refused) == moved("t.code")
    both = {**codes_, "N/A": "UNKNOWN"}
    server.curate("d", set_("t.code", "missing_codes", both))
    # It is not what the importer infers now, which has not been in view.
    assert codes(file.keep(body)) == []
    for cells in (body, file.write(code=[*CODED[1:], "N/A"])):
        assert codes(file.send(cells)) in ([], [("NO_CHANGE", None)])
        assert field(server, "missing_codes") == both
        assert not lists(server, "sec1", "N/A")


def test_what_is_given_up_is_what_was_asked_for_and_nothing_else(
    server: Server, file: File
) -> None:
    """Two columns, each with something that holds beside something that does not."""
    file.import_(code=ZIPS, more=ZIPS)
    for column in ("t.code", "t.more"):
        server.curate(
            "d",
            {"op": "confirm", "descriptor": column, "pointers": ["/fields/datatype"]},
            set_(column, "missing_codes", {"10119": "UNKNOWN"}),
        )
    body = file.write(code=ODD, more=ODD)
    before = server.store.latest("d").manifest
    assert codes(file.send(body)) == moved("t.code", "t.more")
    assert codes(file.send(body, "t.code")) == moved("t.more")
    assert server.store.latest("d").manifest == before
    answer = file.send(body, "t.code", "t.more")
    assert told(answer) == {f"t.{name}/fields/datatype": "proposed" for name in ("code", "more")}
    for column in ("t.code", "t.more"):
        assert field(server, "datatype", column) == "category"
        assert field(server, "missing_codes", column) == {"10119": "UNKNOWN"}


def test_of_what_a_check_refuses_the_one_that_is_enough_ends(server: Server, file: File) -> None:
    """A key whose rows repeat, beside a role that no file is against: the refusal is as it was, one
    beside it names both and says of neither that it is at fault, and the other stays."""
    file.import_(code=TEXT)
    server.curate("d", set_("t", "primary_key", ["code"]), set_("t", "role", "event"))
    body = file.write(code=[*TEXT[:-1], "u0"])
    refused = file.send(body)
    key = ("KEY_NOT_UNIQUE", "/descriptors/t/fields/primary_key")
    assert codes(refused) == [OTHERS, key]
    asks = refused.json()["refusals"]
    assert others(asks) == [("t", "/fields/primary_key"), ("t", "/fields/role")]
    said = words(asks[0])
    assert "may be why, or none, or more than one" in said
    assert "of a key, a relationship or a coverage, the values of the columns that it names" in said
    given = {"expected": server.store.latest("d").manifest}
    given["gives_up"] = {"settings": {"t": ["/fields/primary_key"]}}
    assert codes(file.send(body, **given)) == []
    assert (field(server, "primary_key", "t"), field(server, "role", "t")) == (["id"], "event")


def test_a_spelling_that_the_importer_reads_no_more_is_asked_for(
    server: Server, file: File
) -> None:
    """Of tokens, whatever the operator made of them, as of any field."""
    file.import_(code=[*CODED[:-2], "N/A", "N/A"])
    server.curate("d", set_("t.code", "missing_codes", {"sec1": "UNKNOWN"}))
    body = file.write(code=CODED)
    assert codes(file.send(body)) == moved("t.code")
    assert codes(file.keep(body)) == []
    assert field(server, "missing_codes") == {"sec1": "UNKNOWN"}


def test_a_type_is_read_with_the_codes_that_are_left(server: Server, file: File) -> None:
    """``x1`` is no number, and an operator made it a missing code: with that code ended, for a
    token that is new, the cells would be unknown under the type, so both are asked for."""
    file.import_(code=[*ZIPS[:-1], "NA"])
    server.curate(
        "d",
        {"op": "confirm", "descriptor": "t.code", "pointers": ["/fields/datatype"]},
        set_("t.code", "missing_codes", {"NA": "UNKNOWN", "x1": "UNKNOWN", "x2": "UNKNOWN"}),
    )
    refused = file.send(file.write(code=[*ODD[:-4], "N/A", "NA", "x1", "x2"]))
    assert codes(refused) == moved("t.code")
    said = words(refused.json()["refusals"][0])
    assert "[t.code/fields/datatype]" in said
    assert "[t.code/fields/missing_codes]" in said


def test_what_was_not_asked_for_is_not_given_up(server: Server, file: File) -> None:
    file.import_(code=ZIPS, more=ZIPS)
    server.curate("d", hide("t.code"), hide("t.more"))
    body = file.write(code=AREAS, more=AREAS)
    given: Json = {"gives_up": {"settings": {"t.more": ["all"], "t": ["all"]}}}
    refused = file.send(body, **given, expected=server.store.latest("d").manifest)
    assert codes(refused) == [
        ("INVALID_VALUE", "/gives_up/settings/t"),
        ("INVALID_VALUE", "/gives_up/settings/t.more"),
    ]
    assert codes(file.send(body, expected=None, gives_up={"settings": {"t.code": ["all"]}})) != []
    assert codes(file.send(body)) == []
    assert not lists(server, "sec1")


def test_what_is_not_set_is_not_given_up(server: Server, file: File) -> None:
    """Beside what is asked for: a field that nothing is set at, or that is none, is refused, and
    one that is set, and holds, is not."""
    file.import_(code=ZIPS)
    server.curate(
        "d",
        {"op": "confirm", "descriptor": "t.code", "pointers": ["/fields/datatype"]},
        set_("t.code", "missing_codes", {"10119": "UNKNOWN"}),
    )
    body = file.write(code=ODD)
    given = ["/fields/units", "/fields/datatype", "/SECRET"]
    said: Json = {
        "expected": server.store.latest("d").manifest,
        "gives_up": {"settings": {"t.code": given}},
    }
    refused = file.send({**body, **said})
    assert codes(refused) == [
        ("INVALID_VALUE", "/gives_up/settings/t.code/0"),
        ("INVALID_VALUE", "/gives_up/settings/t.code/2"),
    ]
    said["gives_up"]["settings"]["t.code"] = ["/fields/datatype", "/fields/missing_codes"]
    assert codes(file.send({**body, **said})) == []
    assert field(server, "missing_codes") == {"10119": "UNKNOWN"}


def test_what_has_nothing_set_is_named_where_the_release_does_not_hold(
    server: Server, file: File
) -> None:
    """An id that was typed wrong is said, beside what the release is refused for. One that is gone
    is judged once a release can be built, which is then refused no more."""
    file.import_(code=AREAS, old=AREAS)
    server.curate("d", set_("t", "primary_key", ["id"]), set_("t.old", "identifier", True))
    body = file.write(id=["r0", *[f"r{row}" for row in range(ROWS - 1)]], code=AREAS)
    asked = file.send(body)
    assert codes(asked) == moved("t", "t.old")
    kept = keeping(asked.json()["refusals"])
    refused = [OTHERS, ("KEY_NOT_UNIQUE", "/descriptors/t/fields/primary_key")]

    def up(keeps: bool, **settings: list[str]) -> Any:
        latest = server.store.latest("d").manifest
        named = {each.replace("_", "."): some for each, some in settings.items()}
        given = {"expected": latest, "gives_up": {"settings": named}}
        return file.send(body, **given, **(kept if keeps else {}))

    wrong = ("INVALID_VALUE", "/gives_up/settings/t.cod")
    found = codes(up(True, t_cod=["all"], t_old=["all"]))
    assert sorted(found, key=str) == sorted([*refused, wrong], key=str)
    assert codes(up(True, t_old=["all"])) == refused
    wrong = ("INVALID_VALUE", "/gives_up/settings/t/0")
    assert wrong in codes(up(True, t=["/fields/grain"])), "nothing is set there"
    assert codes(up(False, t=["/fields/primary_key"])) == moved("t.old")
    assert codes(up(False, t=["/fields/primary_key"], t_old=["all"])) == []


def test_a_keep_is_of_the_source_that_was_asked_about(server: Server, file: File) -> None:
    """Of the file as it was read. One that was changed in between is asked about, whatever of it
    is moved, and nothing of the answer is taken; so is one that asks for nothing said to be kept.
    What a field was given up for in the same request is given up."""
    file.import_(code=ZIPS, more=ZIPS)
    pointers = {"pointers": ["/fields/datatype"]}
    server.curate(
        "d",
        {"op": "confirm", "descriptor": "t.code", **pointers},
        {"op": "confirm", "descriptor": "t.more", **pointers},
    )
    path = file_of(body := file.write(code=AREAS, more=AREAS))
    refused = file.send(body)
    given = keeping(refused.json()["refusals"])
    assert given["keeps"] == {f"t.{name}": ["/fields/datatype"] for name in ("code", "more")}
    given["expected"] = server.store.latest("d").manifest
    written = path.read_text()
    for changed in (written.replace("sec1", "sec9"), file_of(file.write(code=TEXT)).read_text()):
        path.write_text(changed)
        answer = file.send(body, **given)
        assert {*codes(answer)} >= {*moved("t.code")}
        assert (
            "No read was given, or it is of another source, so nothing of the answer was taken"
            in words(answer.json()["refusals"][0])
        )
        assert server.store.latest("d").manifest == given["expected"]
    path.write_text(file_of(file.write(code=ZIPS, more=AREAS)).read_text())
    assert codes(file.send(body, **given)) == moved("t.more"), "nothing is asked of the first now"
    path.write_text(written)
    other = {**given, "read": f"sha256:{'0' * 64}"}
    assert codes(file.send(body, **other)) == moved("t.code", "t.more")
    some = {
        **given,
        "keeps": {"t.code": ["all"]},
        "gives_up": {"settings": {"t.more": ["/fields/datatype"]}},
    }
    assert told(file.send(body, **some)) == {
        "t.code/fields/datatype": "kept",
        "t.more/fields/datatype": "proposed",
    }
    assert [field(server, "datatype", at) for at in ("t.code", "t.more")] == ["integer", "category"]


def test_a_keep_is_of_no_source_in_which_nothing_moved(server: Server, file: File) -> None:
    """The file was put right before the answer: nothing is asked of it, and the keep is refused."""
    file.import_(code=ZIPS)
    server.curate("d", {"op": "confirm", "descriptor": "t.code"})
    path = file_of(body := file.write(code=AREAS))
    given = keeping(file.send(body).json()["refusals"])
    given["expected"] = server.store.latest("d").manifest
    path.write_text(file_of(file.write(code=ZIPS)).read_text())
    assert codes(file.send(body, **given)) == [("CONFLICT", "/read")]
    assert codes(file.send(body)) == []


def test_what_holds_need_not_be_given_up(server: Server, file: File) -> None:
    """One that was listed, where a keep alone was enough, say: the answer says to leave it out.
    What was never set there has the message that it had, and so has all where nothing holds."""
    file.import_(code=AREAS, old=AREAS)
    server.curate("d", set_("t.old", "identifier", True))

    def says(*names: str, **cells: Cells) -> str:
        latest = server.store.latest("d").manifest
        given: Json = {"expected": latest, "gives_up": {"settings": {"t.old": [*names]}}}
        answer = file.send(file.write(**{"code": TEXT, "old": AREAS, **cells}), **given)
        assert codes(answer) == [("INVALID_VALUE", "/gives_up/settings/t.old")]
        return words(answer.json()["refusals"][0])

    one = "The release holds with what is set on this id, so leave it out: [t.old]."
    assert one in says("/fields/identifier")
    asks = "The re-import does not ask whether what is set on this id ends: [t.old]."
    assert asks in says("/fields/role")
    assert asks in says("/fields/identifier", "/fields/role")


def test_what_is_not_asked_for_is_not_kept(server: Server, file: File) -> None:
    """A field that nothing is set at, one that holds, and an id of which nothing is asked."""
    file.import_(code=ZIPS)
    server.curate(
        "d",
        {"op": "confirm", "descriptor": "t.code", "pointers": ["/fields/datatype"]},
        set_("t.code", "missing_codes", {"10119": "UNKNOWN"}),
    )
    body = file.write(code=AREAS)
    given = keeping(file.send(body).json()["refusals"])
    names = ["/fields/units", "/fields/datatype", "/fields/missing_codes", "/SECRET"]
    given |= {
        "keeps": {"t.code": names, "t": ["all"]},
        "expected": server.store.latest("d").manifest,
    }
    assert codes(file.send(body, **given)) == [
        ("INVALID_VALUE", "/keeps/t.code/0"),
        ("INVALID_VALUE", "/keeps/t.code/2"),
        ("INVALID_VALUE", "/keeps/t.code/3"),
        ("INVALID_VALUE", "/keeps/t/0"),
    ]
    assert codes(file.send(body, **{**given, "keeps": {"t.code": ["all"]}})) == []


@pytest.mark.parametrize(
    ("given", "at"),
    [
        ({"read": f"sha256:{'0' * 64}"}, "/read"),
        ({"both": ["all"]}, "/keeps/t.code"),
        ({"both": ["/fields/datatype"]}, "/keeps/t.code"),
        ({"keeps": {"t.code": ["/fields/a", "/fields/a"]}}, "/keeps/t.code/1"),
        ({"keeps": {"t.code": ["all"]}, "expected": None}, "/expected"),
    ],
)
def test_a_request_that_keeps_says_of_what_and_nothing_twice(
    server: Server, file: File, given: Json, at: str
) -> None:
    file.import_(code=ZIPS)
    if both := given.get("both"):
        given = {
            "keeps": {"t.code": ["/fields/datatype"]},
            "gives_up": {"settings": {"t.code": both}},
        }
    if "keeps" in given:
        given = {**given, "read": f"sha256:{'0' * 64}"}
    given = {"expected": server.store.latest("d").manifest, **given}
    refused = file.send(file.write(code=AREAS), **given)
    assert refused.status_code != 200
    assert at in {path for _, path in codes(refused)}, refused.text


def test_what_is_kept_ends_where_the_new_data_does_not_allow_it(server: Server, file: File) -> None:
    """A key whose rows repeat: once it is kept, it is refused as it was, and what is kept is named
    beside that, whatever it is on; nor is it asked for again."""
    file.import_(code=TEXT, more=ZIPS)
    server.curate(
        "d",
        set_("t", "primary_key", ["code"]),
        {"op": "confirm", "descriptor": "t.more", "pointers": ["/fields/datatype"]},
    )
    at = file_of(body := file.write(code=[*TEXT[:-1], "u0"], more=AREAS))
    lines = at.read_text().splitlines()
    first = ["first", *(f"z{row}" for row in range(ROWS))]
    turned = [f"{one},{line}" for one, line in zip(first, lines, strict=True)]
    at.write_text("\n".join([*turned, ""]))
    key = ("KEY_NOT_UNIQUE", "/descriptors/t/fields/primary_key")
    first = file.send(body)
    assert codes(first) == moved("t", "t.more")
    kept = {
        **keeping(first.json()["refusals"]),
        "expected": server.store.latest("d").manifest,
    }
    refused = file.send(body, **kept)
    assert codes(refused) == [OTHERS, key]
    every = [("t", "/fields/primary_key"), ("t.more", "/fields/datatype")]
    assert others(refused.json()["refusals"]) == every
    kept["keeps"].pop("t")
    said = told(file.send(body, "t", **kept))
    assert said["t.more/fields/datatype"] == "kept"
    assert said["t/fields/primary_key"] == "proposed"


def test_what_was_kept_is_in_the_audit(server: Server, file: File) -> None:
    file.import_(code=ZIPS)
    server.curate("d", {"op": "confirm", "descriptor": "t.code", "pointers": ["/fields/datatype"]})
    assert codes(file.keep(file.write(code=AREAS))) == []
    [(detail,)] = server.store.db.connection.execute(
        "SELECT detail FROM audit WHERE action = 'reimport'"
    ).fetchall()
    assert json.loads(detail)["keeps"] == {"t.code": ["/fields/datatype"]}


def test_an_answer_is_of_the_release_that_asked(server: Server, file: File) -> None:
    file.import_(code=ZIPS)
    server.curate("d", {"op": "confirm", "descriptor": "t.code", "pointers": ["/fields/datatype"]})
    body = file.write(code=ODD)
    asked = server.store.latest("d").manifest
    assert codes(file.send(body)) == moved("t.code")
    server.curate("d", set_("t.code", "missing_codes", {"10119": "UNKNOWN"}))
    assert codes(file.send(body, "t.code", expected=asked)) == [("CONFLICT", None)]
    assert codes(file.send(body, "t.code")) == []


def test_it_is_asked_with_what_else_is(server: Server, file: File) -> None:
    """A column that is gone (D476) and a type that does not hold: both in one answer, and one
    request answers both; and a table that is withheld stays so (D472)."""
    file.import_(code=ZIPS, more=AREAS)
    server.curate(
        "d",
        {"op": "confirm", "descriptor": "t.code", "pointers": ["/fields/datatype"]},
        hide("t.more"),
        set_("t", "withhold_under_k"),
    )
    body = file.write(code=ODD, new=AREAS)
    assert codes(file.send(body)) == moved("t.code", "t.more")
    assert codes(file.send(body, "t.code", "t.more")) == []
    assert field(server, "withhold_under_k", "t") is True


# --- What is told ---------------------------------------------------------------------------------


def test_no_cell_is_in_a_refusal_or_a_note(server: Server, file: File) -> None:
    """Neither a token nor a cell that cannot be read; the note, which the public queue serves, says
    neither why nor how many (D453)."""
    file.import_(code=CODED, more=ZIPS)
    server.curate(
        "d",
        set_("t.code", "missing_codes", {"NA": "UNKNOWN", "sec1": "UNKNOWN"}),
        {"op": "confirm", "descriptor": "t.more", "pointers": ["/fields/datatype"]},
    )
    body = file.write(code=[*CODED[:-1], "N/A"], more=ODD)
    refused = file.send(body)
    assert codes(refused) == moved("t.code", "t.more")
    [first, second] = [words(each) for each in refused.json()["refusals"]]
    assert "[t.code/fields/missing_codes] (the importer infers something else there now)" in first
    says = "[t.more/fields/datatype] (set to [integer], and the importer infers [category] now)"
    assert says in second
    answer = file.send(body, "t.code", "t.more")
    notes = [each for each in answer.json()["notes"] if each["kind"] == "reimported"]
    ended = [each for each in notes if "given up" in json.dumps(each)]
    assert {each["subject"] for each in ended} == {
        "t.code/fields/missing_codes",
        "t.more/fields/datatype",
    }
    for each in ended:
        assert not any(sign.isdigit() for sign in words(each))
        assert each.get("count") is None
    for text in (refused.text, json.dumps(notes)):
        for cell in ("N/A", "sec1", "x1", "x2", "10115"):
            assert cell not in text


def test_the_cli_s_command_answers_for_a_relationship(
    server: Server, file: File, run_cli: Cli
) -> None:
    """Its id has a colon; what was kept is said, and is in the next command that is printed."""

    def people(cells: Cells, code: Cells) -> str:
        body = file.write(who=cells, code=code)
        path: str = body["source"]["path"]
        rows = "".join(f"p{row},x{row % 3}\n" for row in range(ROWS))
        (server.imports / path / "p.csv").write_text(f"who,kind\n{rows}")
        return path

    first = [f"p{row % 9}" for row in range(ROWS)]
    assert run_cli("import", "d", people(first, ZIPS)).code == 0
    confirm = {"op": "confirm", "descriptor": "rel:t.who"}
    server.curate("d", confirm, set_("t.code", "datatype", "string"))
    refused = run_cli("reimport", "d", people([*first[:-1], "p99"], AREAS))
    assert refused.code == 1
    assert "--gives-up-settings=rel:t.who" in command(refused.err)
    assert "--keeps=t.code/fields/datatype" in command(refused.err, keeps=True)
    # The importer proposes the relationship no more, and what is kept of it is refused.
    again = run_cli(*command(refused.err, keeps=True))
    assert again.code == 1
    assert "No parent row has the foreign key of 1 row" in again.err
    listed = [each.strip() for each in again.err.splitlines() if each.startswith("    --gives-up")]
    flag, instead = "--gives-up-settings=rel:t.who", "(in place of its --keeps)"
    other = "--gives-up-settings=t.code/fields/datatype"
    assert listed == [f"{flag} {instead}", f"{other} {instead}"]
    kept = [each for each in command(again.err) if each != "--keeps=rel:t.who"]
    done = run_cli(*kept[: (at := kept.index("reimport") + 1)], flag, *kept[at:])
    assert done.code == 0, done.err
    assert "given up, as asked: what was set, on rel:t.who\n" in done.out
    assert "1 kept as set, though the importer reads the new data otherwise: t.code/" in done.out
    assert "rel:t.who" not in descriptors(server)


def test_the_cli_asks_again_where_less_would_end(server: Server, file: File, run_cli: Cli) -> None:
    """The file is another between the refusal and the answer, and less ends by it: that is
    another question, and its command is one."""
    file.import_(code=AREAS)
    server.curate(
        "d",
        {"op": "confirm", "descriptor": "t.code", "pointers": ["/fields/datatype"]},
        set_("t.code", "missing_codes", {"sec1": "UNKNOWN"}),
    )
    path = file_of(body := file.write(code=[*ZIPS[:-1], "N/A"]))
    refused = run_cli("reimport", "d", body["source"]["path"])
    names = [each for each in command(refused.err) if each.startswith("--gives-up-settings=")]
    assert names == [
        "--gives-up-settings=t.code/fields/datatype",
        "--gives-up-settings=t.code/fields/missing_codes",
    ]
    path.write_text(path.read_text().replace("N/A", "10115"))
    again = run_cli(*command(refused.err))
    assert again.code == 1
    assert STALE in again.err
    assert [each for each in command(again.err) if each.startswith("--gives")] == names[:1]
    done = run_cli(*command(again.err))
    assert done.code == 0, done.err
    assert "1 ended or read anew by the importer, whatever was set on it: t.code/" in done.out
    assert field(server, "missing_codes") == {"sec1": "UNKNOWN"}
