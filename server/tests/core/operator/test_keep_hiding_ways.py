"""The ways on from a re-import that asks for what an operator set on something that is there still
(SPEC D482), each as the refusal says it, and what the answer then tells.

Mutants: more given up than was asked for; what was not asked for accepted, or given up without
the release that asked; a cell's text in a refusal or a note; the CLI's line of what was kept left
out."""

import itertools
import json
from pathlib import Path
from typing import Any

import pytest
from tests.core.operator.harness import Cli
from tests.core.operator.test_curation_moved import (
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
        """The re-import, giving up what is set on ``settings`` in the release that asked."""
        if settings:
            of = self.server.store.latest("d").manifest
            given = {
                "expected": of,
                "gives_up": {"settings": {each: ["all"] for each in settings}},
                **given,
            }
        return self.server.post("/operator/datasets/d/reimport", {**body, **given})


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
    """The case that this began with: one cell of postcodes that is no number. Nothing is asked, the
    answer says what was kept, and the same file again changes nothing."""
    edit = {"op": "remove", "descriptor": "t.code", "pointer": "/fields/datatype"}
    file.import_(code=ZIPS)
    server.curate("d", set_("t.code", "datatype", "string") if how == "set" else edit)
    # What the importer infers of each: a category twice, text, whole numbers, a category.
    said = []
    for cells in (ODD, AREAS, TEXT, ZIPS[::-1], AREAS):
        body = file.write(code=cells)
        answer = file.send(body)
        said.append(told(answer).get("t.code/fields/datatype"))
        assert field(server, "datatype") == ("string" if how == "set" else None)
        assert not lists(server, *cells)
        assert codes(file.send(body)) == [("NO_CHANGE", None)]
    # Told while the importer infers another thing than when it was set, and than what is set.
    assert said == ["kept", "kept", None if how == "set" else "kept", None, "kept"]


def test_a_column_without_a_value_for_once_is_hidden_when_they_return(
    server: Server, file: File
) -> None:
    """An export with nothing to infer from, and then one as before."""
    file.import_(code=AREAS)
    server.curate("d", {"op": "remove", "descriptor": "t.code", "pointer": "/fields/datatype"})
    for cells in (marks(""), AREAS[::-1]):
        assert codes(file.send(file.write(code=cells))) == []
        assert not lists(server, "sec1")


# --- The ways on ----------------------------------------------------------------------------------


def test_an_identifier_hides_what_is_given_up(server: Server, file: File) -> None:
    """What the refusal says: set ``identifier`` in a session, send the file again, and give up what
    does not hold. Nothing is shown at any step, nor by a later file."""
    file.import_(code=AREAS)
    assert lists(server, "sec1")
    server.curate("d", {"op": "confirm", "descriptor": "t.code", "pointers": ["/fields/datatype"]})
    server.curate("d", set_("t.code", "permissible_values", {"values": [{"value": "sec1"}]}))
    # One twice: the importer says itself of values that are all different that they identify.
    assert codes(file.send(file.write(code=TEXT))) == []
    assert not lists(server, *TEXT)
    body = file.write(code=[*TEXT[:-1], "u0"])
    refused = file.send(body)
    assert codes(refused) == moved("t.code")
    said = words(refused.json()["refusals"][0])
    assert "set identifier on it in a curation session, and re-import once that is" in said
    server.curate("d", hide("t.code"))
    # Nothing of it is served now, by either type.
    assert told(file.send(body))["t.code/fields/datatype"] == "kept"
    assert field(server, "identifier") is True
    for cells in (AREAS, ZIPS):
        assert codes(file.send(file.write(code=cells))) == []
        assert not lists(server, *cells)


def test_a_new_missing_token_is_added_and_then_nothing_is_asked(server: Server, file: File) -> None:
    file.import_(code=CODED)
    codes_: Json = {"NA": "UNKNOWN", "sec1": "NOT_APPLICABLE"}
    server.curate("d", set_("t.code", "missing_codes", codes_))
    body = file.write(code=[*CODED[:-1], "N/A"])
    refused = file.send(body)
    assert codes(refused) == moved("t.code")
    said = words(refused.json()["refusals"][0])
    assert "a new token as missing" in said
    assert "add what the importer reads as missing to it in a curation session" in said
    server.curate("d", set_("t.code", "missing_codes", {**codes_, "N/A": "UNKNOWN"}))
    assert codes(file.send(body)) == []
    assert field(server, "missing_codes") == {**codes_, "N/A": "UNKNOWN"}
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


def test_a_check_s_refusal_ends_the_field_that_it_names_alone(server: Server, file: File) -> None:
    """A key whose rows repeat, beside a role that no file is against."""
    file.import_(code=TEXT)
    server.curate("d", set_("t", "primary_key", ["code"]), set_("t", "role", "event"))
    body = file.write(code=[*TEXT[:-1], "u0"])
    refused = file.send(body)
    assert codes(refused) == moved("t")
    said = words(refused.json()["refusals"][0])
    assert "[t/fields/primary_key]" in said
    assert "[t/fields/role]" not in said
    assert "These columns would be identifiers no more, and their values can be listed" in said
    assert "[t.code]" in said
    assert codes(file.send(body, "t")) == []
    assert (field(server, "primary_key", "t"), field(server, "role", "t")) == (["id"], "event")


def test_what_an_operator_made_a_value_is_no_new_token(server: Server, file: File) -> None:
    """They took ``NA`` out of the missing codes, where it is a value: a file that has it as before
    beside one spelling fewer asks for nothing."""
    file.import_(code=[*CODED[:-2], "N/A", "N/A"])
    server.curate("d", set_("t.code", "missing_codes", {"sec1": "UNKNOWN"}))
    assert codes(file.send(file.write(code=CODED))) == []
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
    refused = file.send(body, "t.more", "t")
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


def test_nothing_is_asked_of_what_neither_would_show(server: Server, file: File) -> None:
    """A key, by the operator's setting and by the importer's reading, whose type is another now."""
    file.import_()
    server.curate("d", set_("t.id", "datatype", "category"))
    body = file.write()
    path = file_of(body)
    path.write_text(path.read_text().replace("r", "4"))
    assert told(file.send(body))["t.id/fields/datatype"] == "kept"
    assert not lists(server, "41")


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
    assert "a new token" in first
    assert "the importer reads the column as [category] now" in second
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
    """Its id has a colon; and what was kept is said."""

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
    done = run_cli(*command(refused.err))
    assert done.code == 0, done.err
    assert "given up, as asked: what was set and could not be kept, on rel:t.who" in done.out
    assert "1 kept as set, though the importer reads the new data otherwise: t.code/" in done.out
    assert "rel:t.who" not in descriptors(server)


def test_the_cli_prints_what_ended_and_not_what_was_named(
    server: Server, file: File, run_cli: Cli
) -> None:
    """The file is another between the refusal and the answer, and less ends by it."""
    file.import_(code=CODED)
    server.curate(
        "d",
        {"op": "confirm", "descriptor": "t.code", "pointers": ["/fields/datatype"]},
        set_("t.code", "missing_codes", {"NA": "UNKNOWN", "sec1": "UNKNOWN"}),
    )
    path = file_of(body := file.write(code=[*ZIPS[:-1], "N/A"]))
    refused = run_cli("reimport", "d", body["source"]["path"])
    names = [each for each in command(refused.err) if each.startswith("--gives-up-settings=")]
    assert names == [
        "--gives-up-settings=t.code/fields/datatype",
        "--gives-up-settings=t.code/fields/missing_codes",
    ]
    path.write_text(path.read_text().replace("N/A", "10115"))
    done = run_cli(*command(refused.err))
    assert done.code == 0, done.err
    [line] = [each for each in done.out.splitlines() if "given up, as asked" in each]
    assert "t.code/fields/datatype" in line
    assert "missing_codes" not in line
    assert field(server, "missing_codes") == {"NA": "UNKNOWN", "sec1": "UNKNOWN"}
