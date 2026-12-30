"""How much of a column's cells is shown, by what is said of the column (SPEC §12.3, D482).

``keeping`` keeps what an operator set where the importer reads the new data otherwise. What was
kept may then show more than the importer's own reading of the same cells would, which nobody was
asked about. This module compares the two readings by what is served of each: the catalogue's
distribution without a floor and with one (§8.4), and what an analysis summarises.

``FORMS`` has a form for every datatype, from nothing to every value, in one order that holds with a
floor and without: a reading that shows nothing, days, numbers and values. ``COMPARED`` says of
every field of a column and of a table how it is compared, or why it is not. A datatype or a field
that is new to the models fails a test until it is sorted.
"""

from collections.abc import Mapping
from enum import IntEnum

from aibi.core.engine.data import PRESENT, Cell
from aibi.core.schema.descriptors import ColumnFields
from aibi.core.schema.limits import MAX_CATEGORIES
from aibi.core.store.cells import ColumnCells
from aibi.core.store.sources import SourceValue


class Form(IntEnum):
    """What is served of a column's values, the least first."""

    NOTHING = 0
    DAYS = 1
    """Without a floor the first and the last, and a histogram between them; with one, or by an
    analysis, nothing."""
    NUMBERS = 2
    """As ``DAYS``, and what analyses give of numbers, with a floor as well: a histogram over
    declared or given edges, means and quantiles."""
    VALUES = 3
    """Each value itself, with how often it occurs."""


FORMS: Mapping[str | None, Form] = {
    None: Form.NOTHING,
    "string": Form.NOTHING,
    "date": Form.DAYS,
    "datetime": Form.DAYS,
    "integer": Form.NUMBERS,
    "number": Form.NUMBERS,
    "time_offset": Form.NUMBERS,
    "boolean": Form.VALUES,
    "category": Form.VALUES,
    "list<category>": Form.VALUES,
}
"""The form of each datatype, by what an undeclared one shows too."""

_EDGES = "places the edges of a histogram that is served either way"
_WORDS = "words, shown as they are"
COMPARED: Mapping[str, Mapping[str, str]] = {
    "column": {
        "datatype": "by its form, and between two lists of values by what they tell apart",
        "list_syntax": "by the values that it splits the cells into",
        "identifier": "by the form of a column that would be one no more",
        "missing_codes": "by the tokens that would be read as values (keeping)",
        "assumed": "by the tokens that would be read as values (keeping)",
        "range": _EDGES,
        "permissible_values": "names no value that a list of the cells' values does not",
        "units": _WORDS,
        "maps_to": _WORDS,
        "concepts": _WORDS,
        "completeness": _WORDS,
        "source": "says how the file is read: the cells are compared as the release reads them",
        "absent": "a statement of what the source covers, which its importer declares (D401)",
        "derived": "of no column of a source",
    },
    "table": {
        "primary_key": "by the columns that would be identifiers no more, and by whether the "
        "table's rows can be counted as units",
        "role": "by whether the table's rows can be counted as units",
        "withhold_under_k": "asked for by D472",
        "grain": _WORDS,
        "maps_to": _WORDS,
        "time_origin": _WORDS,
        "source": "says how the file is read: the cells are compared as the release reads them",
    },
}
"""Of every field of a column and of a table, by which question it is compared, or why by none."""


class Compared:
    """One column's cells as two readings have them: what is kept, and what the importer's own
    proposal is."""

    def __init__(self, kept: ColumnFields, theirs: ColumnFields) -> None:
        self._forms = FORMS[kept.datatype], FORMS[theirs.datatype]
        self._kept, self._theirs = (
            ColumnCells(each.datatype, each.missing_codes, each.list_syntax, each.assumed)
            for each in (kept, theirs)
        )
        self.unread = 0
        """How many cells the importer's reading reads, and the kept one cannot."""
        self._typed = theirs.datatype is not None
        self._read = False
        self._values: dict[object, object] = {}
        self._finer = False
        self._items: tuple[set[object], set[object]] = set(), set()

    def cell(self, value: SourceValue) -> None:
        before = self._kept.unparsed_cells
        mine, other = self._kept.cell(value), self._theirs.cell(value)
        if other.state is not PRESENT:
            return
        self._read = True
        if self._kept.unparsed_cells > before:
            self.unread += 1
        elif self._forms[1] is Form.VALUES:
            self._value(mine, other)

    def _value(self, mine: Cell, other: Cell) -> None:
        theirs = _values(other)
        self._items[1].update(theirs)
        if self._forms[0] is not Form.VALUES or mine.state is not PRESENT:
            return
        values = _values(mine)
        self._items[0].update(values)
        if not self._kept.is_list:
            [value] = values
            self._finer |= len(theirs) > 1 or self._values.setdefault(theirs, value) != value

    @property
    def more(self) -> bool:
        """Whether what is kept shows more of these cells than the importer's reading."""
        mine, theirs = self._forms
        if theirs is Form.VALUES and len(self._items[1]) > MAX_CATEGORIES:
            # Its values are not listed, and nor are as many or more of what is kept.
            theirs = Form.NOTHING
            if len(self._items[0]) > MAX_CATEGORIES:
                return False
        if not self._read or mine is not theirs or mine is not Form.VALUES:
            # Where no cell is read, what a type shows of the next file's counts.
            return (self._read or self._typed) and mine > theirs
        if self._kept.is_list and self._theirs.is_list:
            return not self._items[0] <= self._items[1]
        return self._finer


def _values(cell: Cell) -> tuple[object, ...]:
    """The values that a PRESENT cell of a list of values is counted under."""
    if isinstance(cell.value, tuple):
        return tuple(item.value for item in cell.value if item.state is PRESENT)
    return (cell.value,)


__all__ = ["COMPARED", "FORMS", "Compared", "Form"]
