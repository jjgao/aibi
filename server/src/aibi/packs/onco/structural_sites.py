"""A structural variant's two sites, one row each (SPEC D452, M4.2b-2c-1): the table
``structural_variant_sites``, made by a second pass over the SV file ``structural`` has read.

The reader (``structural``, D445) keeps no row: it checks every line and returns the file's bytes,
how the core parses them and its columns. This module reads those bytes again, after the reader
has accepted them, and makes for each event row, in the file's order, two rows, site 1 then site
2: ``(sample_id, site, gene, sv_status)``, the event's ``Sample_Id`` and ``SV_Status`` as written
and the site's ``SiteN_Hugo_Symbol`` as written (no alias, no case or width folding: D5). A site
whose symbol is a spelling of no value (``''``, ``NA``, ``Unknown``, ``0``) keeps its row with that
token, which the table declares a missing code, so that its gene is unknown, never a value; a file
with no ``SiteN_Hugo_Symbol`` column gives every site N the gene ``''`` (unknown), never the Entrez
id. The two rows of an event hold the same sample id and status objects.

**Lines** are found as the reader finds them (``clinical.spans``: ``\\r\\n``, ``\\n`` and ``\\r``
alone), each decoded alone; the reader's ``skip_rows`` top lines are passed, then its header line,
and every line after it is an event, its fields split at tabs: the reader refused every other line
(a blank or comment line, a repeated header, a row of another width) and every quote (the quote is
``\\x01``, a control character), so these are the rows the core's parse gives the event table
(D452's parity, held by a test against it). The core's parse of the whole file (``parse_text``) is
never called here: it would hold every cell of the file at once.

**The one check** is the cell bound: the table's four cells a row are counted as each event's two
rows are made, with the cells before it (the import's, the MAF's and the SV file's own), and a row
past ``import_cells``, or a file of no event whose table's one counted row is, is
``TOO_MANY_CELLS``, before the CNA file is read and before the core's ``LIMIT_EXCEEDED``
(stricter). It comes after every refusal of the SV reader, which has read the whole file.

**Memory.** The rows, and the strings they share with nothing past the call: the module keeps no
cache (D438).
"""

from collections.abc import Sequence
from dataclasses import dataclass

from aibi.core.schema.limits import ImportLimits
from aibi.packs.onco.clinical import spans
from aibi.packs.onco.mutation import Maf
from aibi.packs.onco.refusals import placed
from aibi.packs.onco.structural import HUGO, SAMPLE, STATUS, Structural

TAB = "\t"
COLUMNS = ("sample_id", "site", "gene", "sv_status")
"""The table's columns, in order."""
SITES = (1, 2)
NO_SYMBOL = ""
"""A site's gene where the file has no ``SiteN_Hugo_Symbol`` column: a declared missing code."""
TOO_MANY = (
    "the study's files, with two rows for each structural variant's sites, have more cells than "
    "an import may"
)

Site = tuple[str, int, str, str]


@dataclass(frozen=True)
class Sites:
    """The site table of an SV file: its entry's name and its rows."""

    name: str
    rows: tuple[Site, ...]

    @property
    def cells(self) -> int:
        """The cells the core counts for the table (``_limits``)."""
        return len(COLUMNS) * max(1, len(self.rows))


def read(sv: Structural, limits: ImportLimits, *, cells_before: int = 0) -> Sites:
    """The site rows of the SV file ``sv``, read and accepted by ``structural.read``, with
    ``cells_before`` cells of the import counted before them. Raises ``Refused``."""
    names = [column.name for column in sv.columns]
    sample = names.index(SAMPLE)
    status = names.index(STATUS)
    genes = [names.index(column) if column in names else None for column in HUGO]
    left = limits.import_cells - cells_before
    skipped = sv.settings.skip_rows + 1
    view = memoryview(sv.data)
    rows: list[Site] = []
    number = 0
    for number, start, end in spans(sv.data):
        if number <= skipped:
            continue
        fields = str(view[start:end], "utf-8").split(TAB)
        sample_id = fields[sample]
        sv_status = fields[status]
        for site, gene in zip(SITES, genes, strict=True):
            rows.append((sample_id, site, NO_SYMBOL if gene is None else fields[gene], sv_status))
        if len(COLUMNS) * len(rows) > left:
            break
    if len(COLUMNS) * max(1, len(rows)) > left:
        raise placed("TOO_MANY_CELLS", sv.name, number if rows else None, None, TOO_MANY)
    return Sites(sv.name, tuple(rows))


def imported(
    files: tuple[Maf | None, Structural | None], limits: ImportLimits, cells_before: int
) -> Sites | None:
    """The site table of the study's SV file, the second of ``files`` (the MAF's and the SV
    file's, each where read), after the import's ``cells_before`` cells and theirs, or ``None``
    for a study with no SV file."""
    sv = files[1]
    if sv is None:
        return None
    counted: Sequence[Maf | Structural | None] = files
    before = cells_before + sum(file.cells for file in counted if file is not None)
    return read(sv, limits, cells_before=before)


def counted(found: Sites | None) -> int:
    """The cells the core counts for the site table, or none without one."""
    return 0 if found is None else found.cells


__all__ = ["COLUMNS", "NO_SYMBOL", "TOO_MANY", "Sites", "counted", "imported", "read"]
