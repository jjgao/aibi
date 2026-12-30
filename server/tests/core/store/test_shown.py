"""What the release that a re-import builds is compared by (``store.shown``, SPEC D482): sorted for
every kind of descriptor, every field and every datatype that the models have, and as the tools
serve it."""

import typing

import pytest

from aibi.core.analyses.distribution import SUMMARISED
from aibi.core.catalog import disclosure
from aibi.core.engine.data import PRESENT
from aibi.core.schema.descriptors import (
    ColumnFields,
    CoverageFields,
    Datatype,
    EndpointFields,
    RelationshipFields,
    TableFields,
)
from aibi.core.store import statistics
from aibi.core.store.cells import ColumnCells
from aibi.core.store.curated import ALIKE
from aibi.core.store.shown import NOT_SERVED, QUESTIONS, Question, question

MODELS = {
    "table": TableFields,
    "column": ColumnFields,
    "relationship": RelationshipFields,
    "coverage": CoverageFields,
    "endpoint": EndpointFields,
}
CELLS = {
    "date": ["2020-01-02", "2020-03-04"],
    "datetime": ["2020-01-02T10:00:00", "2020-03-04T11:00:00"],
    "boolean": ["true", "false"],
    "integer": ["1", "2"],
    "number": ["1", "2"],
    "time_offset": ["1", "2"],
}
TYPES = (None, *typing.get_args(Datatype))


def test_every_field_that_can_hide_has_one_question() -> None:
    """Of every kind that a release holds but the dataset, which is D472's."""
    assert QUESTIONS.keys() == ALIKE.keys() == MODELS.keys()
    for kind, model in MODELS.items():
        alike = {each.removeprefix("/fields/") for each in ALIKE[kind] if "/fields/" in each}
        assert not alike & QUESTIONS[kind].keys(), kind
        assert alike | QUESTIONS[kind].keys() == {*model.model_fields}, kind


def test_what_is_not_sorted_is_asked_for() -> None:
    for kind, pointer in (("table", "/extensions/p/x"), ("column", "/fields/new"), ("new", "/x")):
        assert question(kind, pointer) is Question.CLAIM
    assert question("relationship", "") is Question.EFFECT


@pytest.mark.parametrize("datatype", TYPES)
def test_the_types_that_are_not_served_are_what_no_tool_serves(datatype: str | None) -> None:
    given: dict[str, typing.Any] = {} if datatype is None else {"datatype": datatype}
    if datatype == "list<category>":
        given["list_syntax"] = {"format": "delimited", "delimiter": ";"}
    if datatype == "time_offset":
        given["units"] = "d"
    column = ColumnFields.model_validate(given)
    cells = ColumnCells(column.datatype, None, column.list_syntax, None)
    read = [cells.cell(each) for each in CELLS.get(datatype or "", ["a", "b"]) for _ in range(9)]
    assert all(each.state is PRESENT for each in read)
    made = statistics.table_statistics(len(read), {"c": read}, {"c": column}, ())
    shown = disclosure.disclose_table(made, None).distributions["c"]["kind"] != "none"
    assert (datatype in NOT_SERVED) is not shown
    assert shown or datatype not in SUMMARISED
