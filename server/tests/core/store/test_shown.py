"""What a reading of a column shows (``store.shown``, SPEC D482): sorted for every datatype and
every field that the models have, and as the tools serve it."""

import typing
from typing import Any

import pytest

from aibi.core.analyses.distribution import SUMMARISED
from aibi.core.catalog import disclosure
from aibi.core.engine.data import PRESENT
from aibi.core.schema.descriptors import ColumnFields, Datatype, TableFields
from aibi.core.schema.limits import MAX_CATEGORIES
from aibi.core.store import statistics
from aibi.core.store.cells import ColumnCells
from aibi.core.store.shown import COMPARED, FORMS, Compared, Form

CELLS = {
    "date": ["2020-01-02", "2020-03-04"],
    "datetime": ["2020-01-02T10:00:00", "2020-03-04T11:00:00"],
    "boolean": ["true", "false"],
    "integer": ["1", "2"],
    "number": ["1", "2"],
    "time_offset": ["1", "2"],
}


def fields(datatype: str | None, **given: Any) -> ColumnFields:
    if datatype == "list<category>":
        given = {"list_syntax": {"format": "delimited", "delimiter": ";"}, **given}
    if datatype == "time_offset":
        given = {"units": "d", **given}
    said = {} if datatype is None else {"datatype": datatype}
    return ColumnFields.model_validate({**said, **given})


def test_every_datatype_and_every_field_is_sorted() -> None:
    assert {*FORMS} == {None, *typing.get_args(Datatype)}
    assert {kind: {*sorted_} for kind, sorted_ in COMPARED.items()} == {
        "column": {*ColumnFields.model_fields},
        "table": {*TableFields.model_fields},
    }


def served(datatype: str | None, k: int | None, **given: Any) -> str:
    """The kind of distribution that the catalogue serves of a column."""
    column = fields(datatype, **given)
    cells = ColumnCells(column.datatype, None, column.list_syntax, None)
    read = [cells.cell(each) for each in CELLS.get(datatype or "", ["a", "b"]) for _ in range(9)]
    assert all(each.state is PRESENT for each in read)
    made = statistics.table_statistics(len(read), {"c": read}, {"c": column}, ())
    kind = disclosure.disclose_table(made, k).distributions["c"]["kind"]
    assert isinstance(kind, str)
    return kind


@pytest.mark.parametrize("datatype", FORMS)
def test_the_forms_are_what_the_catalogue_and_the_analyses_serve(datatype: str | None) -> None:
    form = FORMS[datatype]
    expected = {
        Form.NOTHING: ("none", "none"),
        Form.DAYS: ("histogram", "none"),
        Form.NUMBERS: ("histogram", "none"),
        Form.VALUES: ("categories", "categories"),
    }[form]
    assert (served(datatype, None), served(datatype, 5)) == expected
    if form is Form.NUMBERS:
        assert served(datatype, 5, range={"min": 0, "max": 9}) == "histogram"
    # What it summarises: values and numbers, but no list and no day.
    summarised = form in (Form.NUMBERS, Form.VALUES) and datatype != "list<category>"
    assert (datatype in SUMMARISED) is summarised


def compared(kept: str | None, theirs: str | None, *cells: str, **given: Any) -> Compared:
    found = Compared(fields(kept, **given), fields(theirs))
    for each in cells:
        found.cell(each)
    return found


@pytest.mark.parametrize("kept", FORMS)
@pytest.mark.parametrize("theirs", FORMS)
def test_a_reading_shows_more_where_its_form_is_later(kept: str | None, theirs: str | None) -> None:
    cells = CELLS.get(theirs or "", ["a", "b"])
    found = compared(kept, theirs, *cells)
    if not found.unread and FORMS[kept] is not FORMS[theirs]:
        assert found.more is (FORMS[kept] > FORMS[theirs])
    # Without a cell, by what the types show of a later file's.
    for none in (compared(kept, theirs), compared(kept, theirs, "")):
        assert none.more is (theirs is not None and FORMS[kept] > FORMS[theirs])


def test_two_lists_of_values_are_compared_by_what_they_tell_apart() -> None:
    assert not compared("category", "boolean", "true", "false").more
    assert not compared("boolean", "category", "true", "false").more
    assert compared("category", "boolean", "true", "True").more
    # The members of a list one by one, and the whole cell, which joins them.
    assert compared("category", "list<category>", "a;b", "a").more
    assert not compared("list<category>", "category", "a;b", "a").more
    split = {"format": "delimited", "delimiter": "b"}
    assert compared("list<category>", "list<category>", "abc;d", list_syntax=split).more


def test_so_many_values_that_the_importer_s_are_not_listed() -> None:
    many = [f"v{each}" for each in range(MAX_CATEGORIES + 1)]
    assert not compared("category", "category", *many[:-1]).more
    assert not compared("category", "category", *many).more
    # Of as many cells the one lists none, and the other the few values that they are made of.
    split = {"format": "delimited", "delimiter": "v"}
    few = Compared(fields("list<category>", list_syntax=split), fields("category"))
    for row in range(MAX_CATEGORIES + 1):
        few.cell("v" * row + "x")
    assert few.more


def test_a_cell_that_only_the_importer_reads_is_counted() -> None:
    assert compared("integer", "category", "1", "a", "b", "").unread == 2
    assert compared("category", "integer", "1", "a").unread == 0
