"""``ASSUMED_VALUES``, the caveat of a declared assumption (SPEC §5.4, §8.3, D450).

A column's ``assumed`` reads some raw tokens as one PRESENT value. Every output that reads the
column, or a derived column whose input chain reaches it, carries ``ASSUMED_VALUES``: raised from
the descriptors alone (resolution records ``/fields/assumed`` of each such column as a field read,
``reached``), so ``validate_document`` shows it too, and its code, severity and ``affects`` enter a
digest as any caveat's do, never a count.

This module is the one place the caveat is built (``assumed_caveat``): cohort counts
(``counts.static_caveats``), every analysis, a pack's included (``views.static_caveats``), and
``describe_column`` and ``describe_dataset`` call it. Its message is fixed text that names the
columns, and gives each column's total of assumed cells only where ``totals`` has it: the service
layer reads the totals from the release's statistics and passes them only where no disclosure
setting applies to the output (its effective *k* is ``None``); under any *k* the message gives no
number, since a total subtracts from the value's category count (§8.4, D450). The words are true
when the total is 0 as well: the caveat says cells *may* be assumed.
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Protocol

from aibi.core.schema.caveats import CORE_SEVERITIES, Caveat, CaveatCode
from aibi.core.schema.descriptors import ColumnDescriptor, derived_inputs
from aibi.core.schema.output import Segment, data, text

ASSUMED = "/fields/assumed"
"""The field a read of an assumed column records (``FieldRead.pointer``)."""

Read = tuple[str, str]
"""A column that declares an assumption, read by an output: (its release's manifest, its id)."""
Totals = Mapping[Read, int]
"""Each read column's total of assumed cells, from its release's statistics."""

_SAID = (
    "Cells of these columns may have been read as the value of a declared assumption, in place "
    "of a missing one (§5.4); the result marks none of them: "
)
_POOLED = "; the counts here include them"


class _Field(Protocol):
    @property
    def descriptor(self) -> str: ...
    @property
    def pointer(self) -> str: ...


def reached(
    column: ColumnDescriptor, lookup: Callable[[str, str], ColumnDescriptor | None]
) -> list[ColumnDescriptor]:
    """The columns that declare an assumption among ``column`` and every input its derivation
    chain reads, transitively (inputs are of its table); ``lookup(table, name)`` finds one."""
    table = column.id.split(".", 1)[0]
    found: list[ColumnDescriptor] = []
    seen: set[str] = set()
    pending = [column]
    while pending:
        current = pending.pop()
        if current.id in seen:
            continue
        seen.add(current.id)
        if current.fields.assumed is not None:
            found.append(current)
        if current.fields.derived is not None:
            for _, name in derived_inputs(current.fields.derived):
                input_ = lookup(table, name)
                if input_ is not None:
                    pending.append(input_)
    return sorted(found, key=lambda descriptor: descriptor.id)


def reads_of(manifest: str, fields: Iterable[_Field]) -> list[Read]:
    """The assumed columns among the fields an output read in the release ``manifest``."""
    return [(manifest, read.descriptor) for read in fields if read.pointer == ASSUMED]


def _cells(total: int) -> str:
    return "1 cell" if total == 1 else f"{total} cells"


def assumed_caveat(
    reads: Iterable[Read],
    affects: Sequence[str],
    totals: Totals | None,
    *,
    pooled: bool = False,
) -> Caveat | None:
    """``ASSUMED_VALUES`` for the assumed columns read, affecting ``affects``, or ``None`` when
    none was read. Each column's total is given only where ``totals`` holds it, which the service
    layer passes only with no disclosure setting (module docstring). ``pooled`` says the output's
    counts include the assumed cells (``describe_column``). A column id read in two releases is
    named once, with the sum of their totals: merging same-id columns across releases is
    unreachable until M6, and says nothing about which dataset a cell is in."""
    given = set(reads)
    if not given:
        return None
    message: list[Segment] = [text(_SAID)]
    for position, id_ in enumerate(sorted({read[1] for read in given})):
        if position:
            message.append(text(", "))
        message.append(data(id_))
        # Two releases read by one output may hold a column of one id: it is named once, with
        # the sum of their totals.
        held = [totals[read] for read in given if read[1] == id_ and totals and read in totals]
        if held:
            message.append(text(f" ({_cells(sum(held))} assumed)"))
    if pooled:
        message.append(text(_POOLED))
    code = CaveatCode.ASSUMED_VALUES
    return Caveat(code=code, severity=CORE_SEVERITIES[code], message=message, affects=[*affects])


__all__ = ["ASSUMED", "Read", "Totals", "assumed_caveat", "reached", "reads_of"]
