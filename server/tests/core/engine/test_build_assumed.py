"""The test-release builder reads a column's declared assumption as a table build does (D450):
a plain value that is one of the tokens, and no missing code, is the PRESENT assumed value."""

from aibi.core.engine import build
from aibi.core.engine.data import EMPTY, PRESENT, Cell
from aibi.core.schema.descriptors import Assumed
from aibi.core.schema.semantics import ObservationState
from aibi.core.store.cells import ColumnCells


def test_the_builder_reads_a_token_as_the_assumed_value() -> None:
    assumed = {"value": "no", "tokens": ["", "n.a."]}
    descriptors = [
        build.dataset(),
        build.table("t", ["id"]),
        build.column("t.id", "string"),
        build.column(
            "t.paid",
            "category",
            missing_codes={"NA": "UNKNOWN"},
            assumed=assumed,
        ),
    ]
    values = ["yes", "", "n.a.", "NA", None]
    rows = [{"id": str(i), "paid": value} for i, value in enumerate(values)]
    made = build.release(descriptors, {"t": rows})
    found = [row["paid"] for row in made.tables["t"].rows]
    assert found == [
        Cell(PRESENT, "yes"),
        Cell(PRESENT, "no"),
        Cell(PRESENT, "no"),
        Cell(ObservationState.UNKNOWN),
        EMPTY,
    ]
    typer = ColumnCells("category", {"NA": "UNKNOWN"}, None, Assumed.model_validate(assumed))
    assert [typer.cell(value) for value in values] == found
