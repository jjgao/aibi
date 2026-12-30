"""Building releases: raw snapshots and descriptors to typed tables and a manifest (SPEC §12.2).

``import_release`` builds every table from new raw snapshots, laid out by the importer: for each
table, its source and the id and source name of each source column. Every source is read by a
table, since a raw snapshot no table reads would be kept as a blob that no typed row, and so no
erasure's hold check, sees (D400). ``change_release`` builds a
release from a base one and new descriptors (a draft change): it reuses the raw snapshots and
layouts, rebuilds a table only when a field that affects its parsing changed (its parse
settings, or a column's ``datatype``, ``missing_codes``, ``list_syntax``, ``derived``,
``units`` or ``assumed``, or the set of its derived columns), and reuses every other table
blob. A change that would give a table other source columns (a header read differently, a
column descriptor removed or added without a derivation) is a re-import, and is refused.

Typed values and states are a deterministic function of the raw snapshots and the descriptors,
so a table rebuilt without need gets the blob it had. Descriptors are checked as a release
(``check_release``) first. A raw snapshot that cannot be stored or read (a typed string with a
lone surrogate, a header name that is not Unicode text or is too long) is refused. Every
refusal's path points into the descriptors given.

An import runs the validation gate (``gate``, §13.2) on the tables it built, before anything
reads them as a release: a structural error refuses the import, and a proposal that fails is
dropped from the descriptors written, with its evidence. The import report (D231) holds the
importer's notes, what the gate dropped, its gaps, and the cells of each column that did not
parse, as counts and row references without values. A change carries its base's report, and
runs the gate too, in change mode, where every failure refuses (§12.3, D246): on the tables it
rebuilt, and on the columns the gate reads of each table it reused, read from its blob. A table a
pack importer reshaped is rebuilt from its reshaped rows like any typed source; what the importer
owns (D401) is changed by no change (``COLUMNS_CHANGED``, ``importers_own``).

Every build writes the release's catalogue statistics (``statistics``, D270): counted on each
table it built, carried from the base for a table a change reused while what they are computed
from is unchanged, and otherwise counted again from the table's blob, the base's totals of
assumed cells kept (D450). The import report notes each column's total of assumed cells.

``remade`` says from the descriptors alone which tables a change builds again and which of the
others it counts again, ``same_tables`` refuses what a change may do to no table, and
``same_columns`` what the parse settings and the columns of a table that is built again cannot be,
whatever its source holds; a change goes by all three before it reads a source, and so does the
preview of one (D466, D471).

Each blob is pinned through ``holder`` before it is written, so that a sweep leaves it alone
until the operation commits or fails (§12.2, Deletion).
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, cast

from pydantic import ConfigDict, JsonValue, TypeAdapter

from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    ColumnFields,
    Descriptor,
    ParseSettings,
    RelationshipDescriptor,
    TableDescriptor,
)
from aibi.core.schema.jsonio import canonical, is_text, pointer
from aibi.core.schema.limits import MAX_STRING, STRING_CHARACTERS
from aibi.core.schema.output import REPORT_CLASSIFICATION, Message, Segment, data, text
from aibi.core.schema.pack_api import NOTE_TEXT, ImportNote, NoteKind, Reshaped
from aibi.core.schema.refusals import Limit, Refusal, RefusalCode, finish_refusals
from aibi.core.schema.release import check_release
from aibi.core.store import gate, statistics, tables
from aibi.core.store.blobs import BlobStore, Holder
from aibi.core.store.gate import GateResult
from aibi.core.store.manifest import Declared, Manifest, SourceColumn, SourceEntry, TableEntry
from aibi.core.store.sources import (
    Parsed,
    RawSource,
    SourceError,
    decode,
    encode,
    parse,
    settings_problem,
)
from aibi.core.store.tables import ColumnReport, TableError, TypedTable

REPORT_FORMAT = "aibi.import-report/2"
"""The format of the import reports a build writes: a note's message holds each id, name and
value as a data token (D397)."""
REPORT_2_CLASSIFICATION = 1
"""The classification of server text (``REPORT_CLASSIFICATION``) a ``/2`` report was written
under: it is served as written only while the server's is this one (D399)."""
REPORT_FORMAT_1 = "aibi.import-report/1"
"""The format of the reports written before D397, whose messages could hold an id as server text:
they are read with each note's fixed text (``read_report``) and never rewritten."""
_PARSE_FIELDS = ("datatype", "missing_codes", "list_syntax", "derived", "units", "assumed")
_DESCRIPTORS: TypeAdapter[list[Descriptor]] = TypeAdapter(list[Descriptor])


@dataclass(frozen=True)
class Layout:
    """A table's source and its source columns, in source order: (column id, source name)."""

    source: str
    columns: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Built:
    manifest: Manifest
    reports: Mapping[str, Mapping[str, ColumnReport]]
    """For each table built, by column: its states and the tokens that did not parse."""
    rebuilt: frozenset[str]
    """The tables built; the others reused their blobs."""
    descriptors: tuple[Descriptor, ...] = ()
    """The descriptors written: those given, less what the gate dropped."""
    gate: GateResult | None = None
    notes: tuple[ImportNote, ...] = ()
    """The import report's notes, in the report's order."""


class BuildRefused(Exception):  # noqa: N818 - the spec's word
    def __init__(self, refusals: Sequence[Refusal]) -> None:
        super().__init__("; ".join(f"{refusal.code} at {refusal.path}" for refusal in refusals))
        self.refusals = tuple(refusals)


def import_release(
    blobs: BlobStore,
    dataset: str,
    descriptors: Sequence[Descriptor],
    sources: Mapping[str, RawSource],
    layouts: Mapping[str, Layout],
    *,
    holder: Holder | None = None,
    tombstones: str | None = None,
    notes: Sequence[ImportNote] = (),
    revise: Callable[[tuple[Descriptor, ...]], Sequence[Descriptor]] | None = None,
    reshaped: Mapping[str, Reshaped] | None = None,
    read: Callable[[str, Parsed], None] | None = None,
) -> Built:
    """A release built from new raw snapshots, through the validation gate, with its import
    report, which holds ``notes``. ``reshaped`` holds what a pack's importer declared it dropped
    from each table it unpivoted, which the gate checks the coverage against (D401). ``revise``
    is given the descriptors the gate left and returns those written, changed in nothing the
    gate or the build reads (a re-import's versions, D243). ``read`` is given each table as it is
    read, before it is typed (D482). Raises ``BuildRefused``."""
    index = _Index(descriptors)
    _refuse_if(check_release(descriptors))
    refusals: list[Refusal] = []
    for table in index.tables:
        if table not in layouts:
            message = (text("No source lays out the table"),)
            refusals.append(index.refusal(RefusalCode.COLUMNS_CHANGED, table, (), message))
    for table, layout in layouts.items():
        if table not in index.tables:
            message = (text("No descriptor for the table "), data(table))
            refusals.append(_refusal(RefusalCode.UNKNOWN_DESCRIPTOR, None, message))
        elif len({column for column, _ in layout.columns}) != len(layout.columns):
            message = (text("The layout gives a column id to two source columns"),)
            refusals.append(index.refusal(RefusalCode.DUPLICATE_ENTRY, table, (), message))
        if layout.source not in sources:
            raise ValueError(f"table {table} is laid out on no source: {layout.source}")
    _refuse_if(refusals)
    unread = sorted(set(sources) - {layout.source for layout in layouts.values()})
    if unread:
        raise ValueError(f"no table reads the source {unread[0]}")
    entries: list[SourceEntry] = []
    for name, source in sorted(sources.items()):
        try:
            stored = encode(source)
        except SourceError as error:
            readers = sorted(table for table, layout in layouts.items() if layout.source == name)
            path = [index.tables[readers[0]]] if readers and readers[0] in index.tables else None
            raise BuildRefused(
                [_refusal(RefusalCode.UNPARSEABLE_SOURCE, path, error.message)]
            ) from None
        entries.append(SourceEntry(name=name, kind=source.kind, hash=blobs.put(stored, holder)))
    builder = _Builder(blobs, index, holder, gate.needed(descriptors))
    builder.read = read
    builder.declared = {
        table: Declared(column=found.column, dropped=found.dropped, digest=found.digest)
        for table, found in (reshaped or {}).items()
    }
    for table, layout in sorted(layouts.items()):
        builder.table(table, sources[layout.source], layout.source, layout.columns)
    result = gate.check(descriptors, builder.typed, mode="import", declared=builder.declared)
    _refuse_if(result.refusals)
    builder.checked(result.descriptors)
    kept = result.descriptors if revise is None else tuple(revise(result.descriptors))
    builder.index = _Index(kept)
    found = sorted_notes(
        [
            *notes,
            *_gate_notes(result),
            *_unparsed_notes(builder.reports),
            *_assumed_notes(builder.reports),
        ]
    )
    report = blobs.put(report_bytes(found), holder)
    return builder.finish(dataset, tuple(entries), tombstones, report, result, found)


@dataclass(frozen=True)
class Remade:
    """What a change makes again of the tables it is given, by id, in order."""

    rebuilds: tuple[str, ...]
    """The tables built again from their raw snapshots: every cell of theirs may change, and so may
    their statistics. A table that is not named keeps its blob."""
    statistics: tuple[str, ...]
    """Of the others, those whose statistics are counted again: which columns are identifiers,
    whose values no statistic shows, may have changed, or a range or the values listed (D270)."""
    report: bool
    """Whether a note of the import report on a declared assumption is written, dropped or counted
    again (``_Builder._followed``, D450): where none is, the report is the base's."""
    other: bool
    """Whether the coverage of a reshaped table may be checked again, whose digest its entry in the
    manifest keeps (``Declared.checked``, D401): only then may anything else of the manifest."""


def remade(base: Manifest, before: Sequence[Descriptor], after: Sequence[Descriptor]) -> Remade:
    """What a change of ``base``, whose descriptors are ``before``, to ``after`` makes again. It
    reads no cell. ``change_release`` goes by it, so that it is what a change does."""
    old, new = _Index(before), _Index(after)
    rebuilds: list[str] = []
    counted: list[str] = []
    was, now = statistics.identifiers(before), statistics.identifiers(after)
    for entry in sorted(base.tables, key=lambda entry: entry.id):
        table = entry.id
        if old.fingerprint(table) != new.fingerprint(table):
            rebuilds.append(table)
        elif base.statistics is None or statistics.inputs(
            old.column_fields(table), was.get(table, ()), entry.hash
        ) != statistics.inputs(new.column_fields(table), now.get(table, ()), entry.hash):
            counted.append(table)
    assuming = {
        table
        for index in (old, new)
        for table in index.columns
        if any(fields.assumed is not None for fields in index.column_fields(table).values())
    }
    whole = base.statistics is None or base.report is None  # its totals, or its notes, are not kept
    return Remade(
        tuple(rebuilds),
        tuple(counted),
        report=bool(assuming if whole else assuming & {*rebuilds}),
        other=_checked_again(base, after, rebuilds),
    )


def _checked_again(base: Manifest, after: Sequence[Descriptor], rebuilds: Sequence[str]) -> bool:
    """Whether what the gate read to check a reshaped table's coverage may not be what it read when
    the check last passed. A table that is built again may have other cells, so its hash is taken
    to be another."""
    hashes = {entry.id: "" if entry.id in rebuilds else entry.hash for entry in base.tables}
    return any(
        entry.reshaped.checked != gate.declaration_inputs(entry.id, entry.reshaped, after, hashes)
        for entry in base.tables
        if entry.reshaped is not None
    )


def same_tables(base: Manifest, before: Sequence[Descriptor], after: Sequence[Descriptor]) -> None:
    """Refuse (``BuildRefused``, ``COLUMNS_CHANGED``) a change of ``base``, whose descriptors are
    ``before``, that adds or removes a table or changes what an importer owns (``importers_own``).
    It reads no cell."""
    index = _Index(after)
    refusals: list[Refusal] = []
    changed = RefusalCode.COLUMNS_CHANGED
    stored = {entry.id for entry in base.tables}
    for table in index.tables:
        if table not in stored:
            message = (text("The table has no source; adding a table is a re-import"),)
            refusals.append(index.refusal(changed, table, (), message))
    for entry in base.tables:
        if entry.id not in index.tables:
            message = (text("Removing the table "), data(entry.id), text(" is a re-import"))
            refusals.append(_refusal(changed, None, message))
    refusals.extend(importers_own(before, after))
    _refuse_if(refusals)


def same_columns(base: Manifest, after: Sequence[Descriptor], rebuilds: Sequence[str]) -> None:
    """Refuse (``BuildRefused``) a change of ``base`` to the descriptors ``after`` for what is wrong
    with the tables ``rebuilds``, which it builds again, whatever their sources hold: parse settings
    that no source of its kind is read with (``sources.settings_problem``), a column that is neither
    in the source nor derived, a derivation its inputs or its own fields do not fit
    (``tables.column_problems``). A build asks both too. It reads no cell. A table that is not built
    again was asked when it was built."""
    index = _Index(after)
    refusals: list[Refusal] = []
    for entry in base.tables:
        if entry.id in rebuilds:
            source = base.source(entry.source)
            assert source is not None
            if problem := settings_problem(source.kind, index.parse_settings(entry.id)):
                refusals.append(index.unparseable(entry.id, problem))
            layout = [column.id for column in entry.columns]
            found = tables.column_problems(layout, index.column_fields(entry.id))
            refusals += index.refusals(entry.id, found)
    _refuse_if(refusals)


def change_release(
    blobs: BlobStore,
    base: Manifest,
    base_descriptors: Sequence[Descriptor],
    descriptors: Sequence[Descriptor],
    *,
    holder: Holder | None = None,
    tombstones: str | None = None,
    keep_tombstones: bool = True,
    gate_mode: Literal["change"] | None = "change",
) -> Built:
    """A release made from ``base`` with new descriptors, through the gate in change mode, which
    drops none of them, unless ``gate_mode`` is ``None``. Raises ``BuildRefused``.

    ``tombstones`` are the base's unless given (or dropped with ``keep_tombstones=False``).
    """
    _refuse_if(check_release(descriptors))
    same_tables(base, base_descriptors, descriptors)
    index, again = _Index(descriptors), remade(base, base_descriptors, descriptors)
    same_columns(base, descriptors, again.rebuilds)
    needed = gate.needed(descriptors) if gate_mode is not None else None
    builder = _Builder(blobs, index, holder, needed)
    builder.declared = {entry.id: entry.reshaped for entry in base.tables if entry.reshaped}
    reused: list[TableEntry] = []
    for entry in base.tables:
        if entry.id not in again.rebuilds:
            builder.reuse(entry)
            reused.append(entry)
            continue
        source = base.source(entry.source)
        assert source is not None
        raw = decode(source.kind, blobs.read(source.hash))
        columns = tuple((column.id, column.name) for column in entry.columns)
        builder.table(entry.id, raw, entry.source, columns)
    result: GateResult | None = None
    if gate_mode is not None and needed is not None:
        typed: dict[str, gate.Cells] = dict(builder.typed)
        for entry in reused:
            if needed.get(entry.id):
                stored = blobs.read(entry.hash)
                typed[entry.id] = tables.decode_cells(entry.id, stored, needed[entry.id])
        unchanged = builder.unchanged(descriptors)
        declared = {t: d for t, d in builder.declared.items() if t not in unchanged}
        result = gate.check(descriptors, typed, mode=gate_mode, declared=declared)
        _refuse_if(result.refusals)
        builder.checked(result.descriptors)
        builder.index = _Index(result.descriptors)
    if base.statistics is not None:
        carried = statistics.decode(blobs.read(base.statistics))
        for entry in reused:
            if entry.id in carried:
                same = entry.id not in again.statistics
                builder.carried[entry.id] = (same, carried[entry.id])
    kept = base.tombstones if keep_tombstones and tombstones is None else tombstones
    return builder.finish(
        base.dataset, base.sources, kept, base.report, result, follow=again.report
    )


_OWNED = "is the importer's: changing it is a re-import (D401)"


def importers_own(before: Sequence[Descriptor], after: Sequence[Descriptor]) -> list[Refusal]:
    """Refusals for a change to what an importer that reshaped a table owns (D401), against
    the base: any column's ``absent``; and, for each table with a column with ``absent`` in the
    base (a reshaped table), its ``source`` and ``primary_key``, the relationships whose child it
    is (their existence, tables and columns), and their coverages' ``parents``, which may only
    be removed, leaving the relationship open."""
    old = {descriptor.id: descriptor for descriptor in before}
    positions = {descriptor.id: at for at, descriptor in enumerate(after)}
    new = {descriptor.id: descriptor for descriptor in after}
    found: list[Refusal] = []

    def refuse(descriptor: str, where: tuple[str | int, ...], what: str) -> None:
        path = None if descriptor not in positions else [positions[descriptor], *where]
        found.append(_refusal(RefusalCode.COLUMNS_CHANGED, path, (text(f"{what} {_OWNED}"),)))

    def dumped(descriptor: Descriptor | None, field: str) -> JsonValue:
        if descriptor is None:
            return None
        fields = cast(dict[str, JsonValue], descriptor.model_dump(mode="json")["fields"])
        return fields.get(field)

    reshaped: set[str] = set()
    for id_ in sorted({*old, *new}):
        was, now = old.get(id_), new.get(id_)
        if isinstance(was, ColumnDescriptor) or isinstance(now, ColumnDescriptor):
            if dumped(was, "absent") != dumped(now, "absent"):
                refuse(id_, ("fields", "absent"), "A column's absent values")
            if isinstance(was, ColumnDescriptor) and was.fields.absent is not None:
                reshaped.add(id_.split(".", 1)[0])
    for table in sorted(reshaped):
        for field in ("source", "primary_key"):
            if dumped(old.get(table), field) != dumped(new.get(table), field):
                refuse(table, ("fields", field), f"A reshaped table's {field}")
    into = {
        id_
        for side in (old, new)
        for id_, descriptor in side.items()
        if isinstance(descriptor, RelationshipDescriptor)
        and descriptor.fields.child_table in reshaped
    }
    for relationship in sorted(into):
        was, now = old.get(relationship), new.get(relationship)
        parts = ("child_table", "child_columns", "parent_table", "parent_columns")
        if was is None or now is None or any(dumped(was, p) != dumped(now, p) for p in parts):
            refuse(relationship, (), "A relationship into a reshaped table")
        coverage = "cov:" + relationship.removeprefix("rel:")
        held, given = dumped(old.get(coverage), "parents"), dumped(new.get(coverage), "parents")
        if given is not None and given != held:
            refuse(coverage, ("fields", "parents"), "The coverage of a reshaped table")
    return found


def descriptors_bytes(descriptors: Sequence[Descriptor]) -> bytes:
    """The descriptors blob: every descriptor, sorted by id, in RFC 8785 form."""
    ordered = sorted(descriptors, key=lambda descriptor: descriptor.id)
    dumped: list[JsonValue] = [descriptor.model_dump(mode="json") for descriptor in ordered]
    return canonical(dumped)


def read_descriptors(data: bytes) -> tuple[Descriptor, ...]:
    return tuple(_DESCRIPTORS.validate_json(data))


# An error of the adapter holds the input it refused, which may be a look-alike of server text
# (A6, D399): an adapter takes the configuration of its own, not its models'.
_NOTE_SEGMENTS: TypeAdapter[list[Segment]] = TypeAdapter(
    list[Segment], config=ConfigDict(hide_input_in_errors=True)
)


def _note_json(note: ImportNote) -> JsonValue:
    """A note as its report writes it. Its message is validated as the segments it holds
    first, with no boundary's capability: a look-alike of server text is refused here, never
    written to be read back as server text (D399)."""
    checked = _NOTE_SEGMENTS.validate_python(list(note.message))
    written: dict[str, JsonValue] = {
        "kind": note.kind,
        "message": [segment.model_dump(mode="json") for segment in checked],
    }
    if note.subject is not None:
        written["subject"] = note.subject
    if note.count is not None:
        written["count"] = note.count
    if note.rows:
        written["rows"] = list(note.rows)
    return written


def sorted_notes(notes: Sequence[ImportNote]) -> list[ImportNote]:
    """Notes in the report's order: by kind, subject and content."""
    keys = [(note.kind, note.subject or "", canonical(_note_json(note))) for note in notes]
    return [notes[i] for i in sorted(range(len(notes)), key=lambda i: keys[i])]


def report_bytes(notes: Sequence[ImportNote]) -> bytes:
    """The import report blob (D231): ``{"format": "aibi.import-report/2", "notes": [...]}`` in
    RFC 8785 form, the notes in ``sorted_notes`` order, without timestamps, so that the same
    inputs give the same report."""
    ordered: list[JsonValue] = [_note_json(note) for note in sorted_notes(notes)]
    return canonical({"format": REPORT_FORMAT, "notes": ordered})


def _written(notes: Sequence[JsonValue]) -> bytes:
    """A report of notes already as JSON, in ``sorted_notes`` order (kind, subject, content)."""

    def key(note: JsonValue) -> tuple[str, str, bytes]:
        found = cast(dict[str, JsonValue], note)
        return (str(found["kind"]), str(found.get("subject", "")), canonical(note))

    return canonical({"format": REPORT_FORMAT, "notes": sorted(notes, key=key)})


def read_report(data: bytes) -> list[dict[str, JsonValue]]:
    """The notes of an import report blob, as JSON values: the one reader of reports, which the
    operator's queue and the public ``curation_queue`` both read through.

    A ``/2`` report is read as written while the server's classification of server text is the
    one it was written under (``REPORT_2_CLASSIFICATION``, D399). A ``/1`` report, written before
    D397, may hold an id a source's names gave as server text, so each of its notes, of every
    kind, is given its kind's fixed text (``NOTE_TEXT``) instead of its stored message; its
    subject, count and rows are kept; and so is a ``/2`` report under a later classification.
    The blob is never rewritten (D231, D397, D399)."""
    parsed: object = json.loads(data)
    if not isinstance(parsed, dict):
        raise ValueError(f"an import report is {REPORT_FORMAT}")
    report = cast(dict[str, JsonValue], parsed)
    given = report.get("format")
    if given not in (REPORT_FORMAT, REPORT_FORMAT_1):
        raise ValueError(f"an import report is {REPORT_FORMAT}")
    notes = report.get("notes")
    if not isinstance(notes, list):
        raise ValueError("an import report holds its notes as a list")
    if given == REPORT_FORMAT and REPORT_CLASSIFICATION == REPORT_2_CLASSIFICATION:
        return cast(list[dict[str, JsonValue]], notes)
    return [_fixed(note) for note in notes]


def _fixed(note: JsonValue) -> dict[str, JsonValue]:
    """A note of a ``/1`` report, or of a ``/2`` report under a later classification, its
    message its kind's fixed text (D397, D399)."""
    if not isinstance(note, dict):
        raise ValueError(f"a note of an import report of {REPORT_FORMAT_1} is an object")
    kind = note.get("kind")
    if not isinstance(kind, str) or kind not in NOTE_TEXT:
        raise ValueError(
            f"an import report of {REPORT_FORMAT_1} holds a note of a kind it does not know"
        )
    said: JsonValue = [{"text": NOTE_TEXT[cast(NoteKind, kind)]}]
    return {**note, "message": said}


def _gate_notes(result: GateResult) -> list[ImportNote]:
    found: list[ImportNote] = []
    for dropped in result.dropped:
        message: list[Segment] = []
        if dropped.pointer:
            message += [text("The proposed field "), data(dropped.pointer), text(" was dropped")]
        else:
            message.append(text("The proposed descriptor was dropped"))
        message += [text(f" ({dropped.code}). "), *dropped.message]
        if dropped.evidence:
            message.extend((text(". Its evidence: "), data(dropped.evidence)))
        count = dropped.count or None
        found.append(ImportNote("dropped", dropped.descriptor, message, count, dropped.rows))
    for gap in result.gaps:
        said = {
            "outside_coverage": "Child rows whose parent the coverage does not list; they are "
            "kept, as evidence",
            "invalid_endpoint_rows": "Rows with a status outside the event coding, a negative "
            "time or an entry at or after the time; analyses exclude them as INVALID_VALUE",
        }[gap.kind]
        found.append(ImportNote("gap", gap.subject, [text(said)], gap.count, gap.rows))
    return found


def _unparsed_notes(reports: Mapping[str, Mapping[str, ColumnReport]]) -> list[ImportNote]:
    found: list[ImportNote] = []
    for table, columns in sorted(reports.items()):
        for column, report in sorted(columns.items()):
            count = report.unparsed_cells
            if not count:
                continue
            message = "Cells whose value does not parse as the column's datatype, which are UNKNOWN"
            rows = tuple(row + 1 for row in report.unparsed_rows)
            found.append(ImportNote("unparsed", f"{table}.{column}", [text(message)], count, rows))
    return found


def _assumed_notes(reports: Mapping[str, Mapping[str, ColumnReport]]) -> list[ImportNote]:
    """A note for each column that declares an assumption, its total 0 included (D450): its
    fixed words and the total, never a token, a value or a row. Written whatever the total, so
    that its presence follows the descriptors and never the data (D277)."""
    found: list[ImportNote] = []
    for table, columns in sorted(reports.items()):
        for column, report in sorted(columns.items()):
            if report.assumed is not None:
                subject = f"{table}.{column}"
                found.append(
                    ImportNote("assumed", subject, [text(NOTE_TEXT["assumed"])], report.assumed)
                )
    return found


class _Index:
    """The descriptors of a release, by table: positions for refusal paths, and fields."""

    def __init__(self, descriptors: Sequence[Descriptor]) -> None:
        self.descriptors = descriptors
        self.tables: dict[str, int] = {}
        self.columns: dict[str, dict[str, int]] = {}
        for position, descriptor in enumerate(descriptors):
            if isinstance(descriptor, TableDescriptor):
                self.tables.setdefault(descriptor.id, position)
            elif isinstance(descriptor, ColumnDescriptor):
                table, column = descriptor.id.split(".", 1)
                self.columns.setdefault(table, {}).setdefault(column, position)

    def table_fields(self, table: str) -> TableDescriptor:
        found = self.descriptors[self.tables[table]]
        assert isinstance(found, TableDescriptor)
        return found

    def column_fields(self, table: str) -> dict[str, ColumnFields]:
        found: dict[str, ColumnFields] = {}
        for column, position in self.columns.get(table, {}).items():
            descriptor = self.descriptors[position]
            assert isinstance(descriptor, ColumnDescriptor)
            found[column] = descriptor.fields
        return found

    def parse_settings(self, table: str) -> ParseSettings | None:
        source = self.table_fields(table).fields.source
        return None if source is None else source.parse

    def settings_path(self, table: str) -> list[str | int]:
        """Where the table's parse settings are, or the table that has none."""
        at: list[str | int] = [self.tables[table]]
        return at if self.parse_settings(table) is None else [*at, "fields", "source", "parse"]

    def unparseable(self, table: str, message: Message) -> Refusal:
        """That of a table whose source is not read with its parse settings."""
        return _refusal(RefusalCode.UNPARSEABLE_SOURCE, self.settings_path(table), message)

    def fingerprint(self, table: str) -> bytes:
        """What of the table's descriptors affects how it is built (D220)."""
        if table not in self.tables:
            return b""
        settings = self.parse_settings(table)
        columns: dict[str, JsonValue] = {}
        for column, fields in sorted(self.column_fields(table).items()):
            dumped = fields.model_dump(mode="json")
            columns[column] = {name: dumped[name] for name in _PARSE_FIELDS if name in dumped}
        parse_dump: JsonValue = None if settings is None else settings.model_dump(mode="json")
        return canonical({"columns": columns, "parse": parse_dump})

    def refusal(
        self,
        code: RefusalCode,
        table: str,
        where: tuple[str | int, ...],
        message: Message,
        column: str | None = None,
    ) -> Refusal:
        """A refusal at ``where`` in the column's ``fields``, or at the table's descriptor."""
        path: list[str | int] = []
        if column is not None and column in self.columns.get(table, {}):
            path = [self.columns[table][column]]
            if where:
                path.extend(("fields", *where))
        elif table in self.tables:
            path = [self.tables[table]]
        return _refusal(code, path, message)

    def refusals(self, table: str, problems: Sequence[tables.Problem]) -> list[Refusal]:
        """Those of what is wrong with a table (``tables.column_problems``)."""
        return [
            self.refusal(code, table, where, message, column)
            for code, column, where, message in problems
        ]


def _refusal(code: RefusalCode, path: Sequence[str | int] | None, message: Message) -> Refusal:
    return Refusal(code=code, path=None if path is None else pointer(path), message=list(message))


def _header_problems(names: Sequence[str], path: Sequence[str | int]) -> list[Refusal]:
    """A header name is kept in the manifest, so it is a string of a descriptor (§14): Unicode
    text of at most ``MAX_STRING`` characters."""
    found: list[Refusal] = []
    for position, name in enumerate(names, start=1):
        if len(name) > MAX_STRING:
            message = f"Header name {position} is longer than {MAX_STRING} characters"
            found.append(
                Refusal(
                    code=RefusalCode.LIMIT_EXCEEDED,
                    path=pointer(path),
                    message=[text(message)],
                    limit=Limit(name=STRING_CHARACTERS, max=MAX_STRING),
                )
            )
        elif not is_text(name):
            message = f"Header name {position} is not Unicode text (a noncharacter or surrogate)"
            found.append(_refusal(RefusalCode.UNPARSEABLE_SOURCE, path, (text(message),)))
    return found


def _refuse_if(refusals: Sequence[Refusal]) -> None:
    if refusals:
        raise BuildRefused(finish_refusals(list(refusals)))


class _Builder:
    def __init__(
        self,
        blobs: BlobStore,
        index: _Index,
        holder: Holder | None,
        keep: Mapping[str, set[str]] | None = None,
    ) -> None:
        self.blobs = blobs
        self.index = index
        self.holder = holder
        self.keep = keep
        """The columns of each table the gate reads, kept in memory once it is built."""
        self.read: Callable[[str, Parsed], None] | None = None
        """Given each table as it is read."""
        self.entries: list[TableEntry] = []
        self.reports: dict[str, Mapping[str, ColumnReport]] = {}
        self.rebuilt: set[str] = set()
        self.typed: dict[str, TypedTable] = {}
        self.counted: dict[str, statistics.TableStatistics] = {}
        """The statistics of each table built, before identifier columns lose their
        distributions, which the descriptors written decide (D270)."""
        self.stated: dict[str, statistics.TableStatistics] = {}
        """The statistics of each table as written, once ``_statistics`` has run."""
        self.carried: dict[str, tuple[bool, statistics.TableStatistics]] = {}
        """A reused table's statistics in the base, and whether what they are computed from is
        unchanged, so that they are the new release's too (``remade``)."""
        self.declared: dict[str, Declared] = {}
        """What a pack's importer declared it dropped from each table it unpivoted (D401): the
        import's, or the base's, which a change keeps."""

    def reuse(self, entry: TableEntry) -> None:
        self.entries.append(entry)

    def _inputs(self, descriptors: Sequence[Descriptor]) -> dict[str, str]:
        hashes = {entry.id: entry.hash for entry in self.entries}
        return {
            table: gate.declaration_inputs(table, declaration, descriptors, hashes)
            for table, declaration in self.declared.items()
        }

    def unchanged(self, descriptors: Sequence[Descriptor]) -> set[str]:
        """The tables whose declaration the base's check passed on the same inputs, which the
        gate need not check again: the check is a function of those inputs alone (D401)."""
        inputs = self._inputs(descriptors)
        return {
            table
            for table, declaration in self.declared.items()
            if declaration.checked is not None and declaration.checked == inputs[table]
        }

    def checked(self, descriptors: Sequence[Descriptor]) -> None:
        """Keep, with each declaration, the digest of the inputs its passing check read."""
        inputs = self._inputs(descriptors)
        self.declared = {
            table: declaration.model_copy(update={"checked": inputs[table]})
            for table, declaration in self.declared.items()
        }

    def table(
        self, table: str, raw: RawSource, source: str, columns: tuple[tuple[str, str], ...]
    ) -> None:
        settings = self.index.parse_settings(table)
        settings_path = self.index.settings_path(table)
        try:
            parsed = parse(raw, settings)
        except SourceError as error:
            raise BuildRefused([self.index.unparseable(table, error.message)]) from None
        _refuse_if(_header_problems(parsed.names, settings_path))
        names = tuple(name for _, name in columns)
        if parsed.names != names:
            message = (
                text("The parse settings give other source columns; changing them is a re-import"),
            )
            raise BuildRefused([_refusal(RefusalCode.COLUMNS_CHANGED, settings_path, message)])
        if self.read is not None:
            self.read(table, parsed)
        fields = self.index.column_fields(table)
        try:
            typed = tables.build_table(table, parsed, [column for column, _ in columns], fields)
        except TableError as error:
            raise BuildRefused(
                finish_refusals(self.index.refusals(table, error.problems))
            ) from None
        digest = self.blobs.put(tables.encode(typed, fields), self.holder)
        laid_out = tuple(SourceColumn(id=column, name=name) for column, name in columns)
        self.entries.append(
            TableEntry(
                id=table,
                hash=digest,
                source=source,
                columns=laid_out,
                reshaped=self.declared.get(table),
            )
        )
        self.reports[table] = typed.report
        self.rebuilt.add(table)
        assumed = {
            name: found.assumed for name, found in typed.report.items() if found.assumed is not None
        }
        self.counted[table] = statistics.table_statistics(
            typed.rows, typed.cells, fields, (), assumed
        )
        if self.keep is not None:
            kept = self.keep.get(table, set())
            cells = {name: found for name, found in typed.cells.items() if name in kept}
            self.typed[table] = TypedTable(table, typed.columns, cells, typed.rows, {})

    def _followed(
        self, base: str | None, counted: Mapping[str, statistics.TableStatistics]
    ) -> str | None:
        """The base's import report with its ``assumed`` notes recomputed for the descriptors
        (D450, D270): one for each column that declares an assumption, with the total the
        recounted statistics hold (no count where they hold none), and none for any other. A
        report whose ``assumed`` notes are already those is returned as it is, byte for byte;
        every other note is the base's."""
        wanted: list[JsonValue] = []
        for entry in self.entries:
            totals = statistics.assumed_totals(counted[entry.id]) if entry.id in counted else {}
            for column, fields in sorted(self.index.column_fields(entry.id).items()):
                if fields.assumed is not None:
                    message = [text(NOTE_TEXT["assumed"])]
                    subject = f"{entry.id}.{column}"
                    wanted.append(
                        _note_json(ImportNote("assumed", subject, message, totals.get(column)))
                    )
        kept: list[JsonValue] = []
        if base is not None:
            kept = [*read_report(self.blobs.read(base))]
        held = [note for note in kept if cast(dict[str, JsonValue], note).get("kind") == "assumed"]
        if base is not None and sorted(map(canonical, held)) == sorted(map(canonical, wanted)):
            return base
        if base is None and not wanted:
            return None
        others = [note for note in kept if note not in held]
        return self.blobs.put(_written([*others, *wanted]), self.holder)

    def _statistics(self) -> str:
        """The statistics blob (D270): each table's, identifier columns without distributions;
        a reused table's carried from the base when what they are computed from is unchanged,
        and otherwise counted again from its blob. ``stated`` keeps the tables."""
        marked = statistics.identifiers(self.index.descriptors)
        found: dict[str, statistics.TableStatistics] = {}
        for entry in self.entries:
            columns = self.index.column_fields(entry.id)
            identifying = marked.get(entry.id, set())
            built = self.counted.get(entry.id)
            if built is not None:
                found[entry.id] = statistics.without_distributions(built, identifying)
                continue
            carried = self.carried.get(entry.id)
            if carried is not None and carried[0]:
                found[entry.id] = carried[1]
                continue
            typed = tables.decode_cells(entry.id, self.blobs.read(entry.hash), list(columns))
            # A reused blob was built under the same ``assumed`` (``_PARSE_FIELDS``), whose
            # totals its cells no longer show: they are the base's (D270, D450).
            totals = None if carried is None else statistics.assumed_totals(carried[1])
            found[entry.id] = statistics.table_statistics(
                typed.rows, typed.cells, columns, identifying, totals
            )
        self.stated = found
        return self.blobs.put(statistics.encode(found), self.holder)

    def finish(
        self,
        dataset: str,
        sources: tuple[SourceEntry, ...],
        tombstones: str | None,
        report: str | None = None,
        result: GateResult | None = None,
        notes: Sequence[ImportNote] = (),
        *,
        follow: bool = False,
    ) -> Built:
        """The release's manifest and its blobs. ``follow`` says that ``report`` is the base's and
        that its ``assumed`` notes may no longer be the descriptors' (``Remade.report``): they are
        made to follow them (``_followed``). A draft change reuses the base's report in every other
        note, and whole where none of those can move."""
        described = self.blobs.put(descriptors_bytes(self.index.descriptors), self.holder)
        entries: list[TableEntry] = [
            TableEntry.model_validate({**entry.model_dump(), "reshaped": self.declared[entry.id]})
            if entry.id in self.declared
            else entry
            for entry in self.entries
        ]
        statistics_blob = self._statistics()
        if follow:
            report = self._followed(report, self.stated)
        manifest = Manifest(
            dataset=dataset,
            descriptors=described,
            sources=sources,
            tables=tuple(sorted(entries, key=lambda entry: entry.id)),
            statistics=statistics_blob,
            tombstones=tombstones,
            report=report,
        )
        self.blobs.put(manifest.canonical_bytes(), self.holder)
        return Built(
            manifest,
            self.reports,
            frozenset(self.rebuilt),
            tuple(self.index.descriptors),
            result,
            tuple(notes),
        )


__all__ = [
    "REPORT_FORMAT",
    "REPORT_FORMAT_1",
    "BuildRefused",
    "Built",
    "Layout",
    "Remade",
    "change_release",
    "descriptors_bytes",
    "import_release",
    "importers_own",
    "read_descriptors",
    "read_report",
    "remade",
    "report_bytes",
    "same_columns",
    "same_tables",
    "sorted_notes",
]
