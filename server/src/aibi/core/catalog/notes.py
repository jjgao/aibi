"""Which import report notes the public curation queue serves under a disclosure setting (SPEC
§5.3, §8.1, D277, D451, D453).

A note's *existence* is a fact the queue serves whatever its count: the disclosure pass can
suppress a note's count, never the note. So, wherever a table is withheld whole (``data.
withheld_tables``: under an effective *k*, a table that declares ``withhold_under_k: true``),
the public ``curation_queue`` serves no note whose existence the rows of a withheld table can
decide, and gives each note it serves the reference of its rank among the notes it serves
(``stat:<manifest>/dataset/report/<i>``), so that no hole numbers what was left out. The rule
reads a note's kind and subject and the release's descriptors, never a row and never a note's
message, whose words the rows may decide. Without *k* nothing is withheld and every note is
served as written. The operator's queue is the report as written (§14: the operator is trusted).

``NOTE_READS`` classes every kind (``NoteKind``), and a kind added to the core is refused by
its inventory test until it is classed:

- ``any``: omitted whenever any table is withheld, whatever its subject or message. A
  ``not_proposed`` note of the core's file importer is written from the containment of a
  column's values in other tables' keys, from distinctness and from presence (``importers.
  infer``): which note exists, and which tables its message names, follow the rows of the
  parents it read, which its subject does not name; a pack's own ``not_proposed`` notes are its
  importer's, which the core cannot read. A ``dropped`` note is the gate's (``gate._drop``): a
  proposed key, relationship or coverage that the rows of its tables, a parent's or a coverage
  table's included, did not hold, and a descriptor dropped whole is gone from the release, so
  its tables cannot be read back from it. Both fail closed.
- ``subject``: omitted when the tables its subject touches include a withheld one, and when its
  subject touches no table the served release can name (``None``, an id of no descriptor, or a
  descriptor whose tables are gone: an operator may remove a coverage after the import that
  wrote its gap). ``gap`` is the gate's (``gate.gaps``): ``outside_coverage`` reads the child's
  rows and the coverage's tables' (``gate.outside``, ``gate.listing``), and
  ``invalid_endpoint_rows`` the endpoint's table (``gate.invalid``); ``unparsed`` counts its own
  column's cells (``build._unparsed_notes``). What a subject touches in one descriptor state
  (``touched``): ``rel:`` its child and its parent (the parent is not in the id: it is read from
  the descriptor); ``cov:`` its relationship's child and parent and the coverage's tables;
  ``ep:`` the endpoint's table; a table or a column, its table. The gate wrote the note against
  the descriptors of the release that imported it, and a curation change carries the report's
  notes as written (``build._followed``) while an operator may repoint a coverage's tables, a
  relationship's parent or an endpoint's table (a coverage's relationship and a relationship's
  child are in their ids, and a table or a column id fixes its table). So a note about a
  ``rel:``, ``cov:`` or ``ep:`` subject (``REPOINTABLE``) is judged by every descriptor state its
  writer could have read: the union of what its subject touches in the served release and in
  every published label before it (``Lineage``), from descriptors alone, never a row. Whether
  that lineage is complete is decided by the label table alone: if any earlier label is
  withdrawn, it is not, and every such note fails closed, for good and whatever a process has
  cached. What each earlier label's subjects touch is kept per manifest, which is immutable,
  in a bounded cache (``Touches``, ``TOUCHES_BOUND`` entries); a non-withdrawn earlier label the
  cache does not hold is read, and one whose blobs cannot be read (missing, corrupt, not openable
  or refused by today's models) fails closed. That holds in a cold process only: a warm entry
  may serve a label whose blob was since damaged, and it is correct, the manifest committing to
  its descriptors. Withdrawal, judged from the label table, is the deterministic rule. A table or a
  column subject (an ``unparsed`` note's) is judged by the served release alone.
- ``none``: kept. ``assumed`` is written for every column that declares an assumption, its
  total 0 included (D450), so its existence follows the descriptors; ``reshaped`` is written
  twice for each table a pack declared reshaped, from that declaration; ``skipped_source`` and
  ``renamed`` follow sources and names; ``reimported`` follows the changes of a re-import to
  the descriptors, which ``describe_dataset`` and ``describe_column`` serve as well, so a note
  that follows a descriptor field the importer inferred from rows, a carry's revert of a
  proposal (``store.carry``) included, is D451's stated residual of inferred descriptor fields,
  not a fact of the queue alone.
"""

import threading
from collections import OrderedDict
from collections.abc import Iterable, Mapping, Sequence
from types import MappingProxyType
from typing import Literal, cast

from pydantic import JsonValue

from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CoverageDescriptor,
    Descriptor,
    EndpointDescriptor,
    RelationshipDescriptor,
    TableDescriptor,
)
from aibi.core.schema.pack_api import NoteKind

NoteRead = Literal["any", "subject", "none"]
"""What decides whether a note of a kind is served where a table is withheld (module
docstring): ``any`` table withheld, the tables its ``subject`` touches, or ``none``."""

NOTE_READS: Mapping[NoteKind, NoteRead] = MappingProxyType(
    {
        "not_proposed": "any",
        "dropped": "any",
        "gap": "subject",
        "unparsed": "subject",
        "assumed": "none",
        "reshaped": "none",
        "reimported": "none",
        "skipped_source": "none",
        "renamed": "none",
    }
)
"""Each note kind's class (module docstring), total over ``NoteKind``."""


def _indexed(descriptors: Iterable[Descriptor]) -> Mapping[str, Descriptor]:
    return {descriptor.id: descriptor for descriptor in descriptors}


def _touched(subject: str, by_id: Mapping[str, Descriptor]) -> frozenset[str] | None:
    found = by_id.get(subject)
    if isinstance(found, TableDescriptor):
        return frozenset({found.id})
    if isinstance(found, ColumnDescriptor):
        table = found.id.split(".", 1)[0]
        return frozenset({table}) if isinstance(by_id.get(table), TableDescriptor) else None
    if isinstance(found, RelationshipDescriptor):
        return frozenset({found.fields.child_table, found.fields.parent_table})
    if isinstance(found, CoverageDescriptor):
        relationship = by_id.get(found.fields.relationship)
        if not isinstance(relationship, RelationshipDescriptor):
            return None
        fields = relationship.fields
        return frozenset({fields.child_table, fields.parent_table, *found.fields.tables()})
    if isinstance(found, EndpointDescriptor):
        table = found.fields.table
        return None if table is None else frozenset({table})
    return None


def touched(subject: str | None, descriptors: Sequence[Descriptor]) -> frozenset[str] | None:
    """The tables whose rows a note about ``subject`` may have read, as one descriptor state
    names them, or ``None`` when the subject names no descriptor whose tables that state still
    holds (module docstring)."""
    return None if subject is None else _touched(subject, _indexed(descriptors))


REPOINTABLE = ("rel:", "cov:", "ep:")
"""The subject forms whose tables a later descriptor state may name differently."""

Touched = Mapping[str, frozenset[str]]
"""What the ``REPOINTABLE`` subjects of one descriptor state touch, by subject (a subject that
resolves to no table in that state is absent)."""


def touches(descriptors: Iterable[Descriptor]) -> Touched:
    """What every ``REPOINTABLE`` subject of one descriptor state touches."""
    found = tuple(descriptors)
    by_id = _indexed(found)
    out: dict[str, frozenset[str]] = {}
    for descriptor in found:
        if descriptor.id.startswith(REPOINTABLE):
            tables = _touched(descriptor.id, by_id)
            if tables is not None:
                out[descriptor.id] = tables
    return MappingProxyType(out)


TOUCHES_BOUND = 1024
"""How many manifests' ``touches`` the cache keeps: several hundred labels of one dataset, or a
few labels of many."""


class Touches:
    """``touches`` of each manifest, by its id, least recently used first out past ``bound``: a
    manifest is immutable, so an entry never goes stale."""

    def __init__(self, bound: int = TOUCHES_BOUND) -> None:
        self.bound = bound
        self._lock = threading.Lock()
        self._kept: OrderedDict[str, Touched] = OrderedDict()

    def get(self, manifest: str) -> Touched | None:
        with self._lock:
            found = self._kept.get(manifest)
            if found is not None:
                self._kept.move_to_end(manifest)
            return found

    def put(self, manifest: str, found: Touched) -> None:
        with self._lock:
            self._kept[manifest] = found
            self._kept.move_to_end(manifest)
            while len(self._kept) > self.bound:
                self._kept.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._kept.clear()

    def __len__(self) -> int:
        return len(self._kept)


TOUCHES = Touches()
"""The process's one cache of ``touches``."""


class Lineage:
    """What the ``REPOINTABLE`` subjects touch in each published label before the served one,
    which the writer of the served release's report may have read (module docstring): ``None``
    when an earlier label is withdrawn or cannot be read, and every such note then fails closed."""

    def __init__(self, earlier: Iterable[Touched] | None) -> None:
        self.complete = earlier is not None
        self._states = tuple(earlier or ())

    def touched(self, subject: str) -> frozenset[str]:
        """The tables ``subject`` touches in any earlier state where it resolves."""
        union: set[str] = set()
        for state in self._states:
            union |= state.get(subject, frozenset())
        return frozenset(union)


SERVED_ONLY = Lineage(())
"""No earlier state: a release that is its dataset's first label."""


def omits(
    note: Mapping[str, JsonValue],
    descriptors: Sequence[Descriptor],
    withheld: frozenset[str],
    lineage: Lineage = SERVED_ONLY,
) -> bool:
    """Whether the public queue leaves ``note`` out, a note of the import report as it is read
    (``build.read_report``), given the served release's descriptors, the earlier labels'
    (``lineage``) and the tables ``withheld`` under the served release's effective *k*
    (``data.withheld_tables``): never while none is; by ``NOTE_READS`` otherwise, a kind it does
    not know left out, and a ``subject`` note left out when the served release cannot name its
    tables, and a ``REPOINTABLE`` one by the union of what its subject touches in every state,
    left out when the lineage is incomplete."""
    if not withheld:
        return False
    kind = note.get("kind")
    read = NOTE_READS.get(cast(NoteKind, kind)) if isinstance(kind, str) else None
    if read == "none":
        return False
    if read != "subject":
        return True
    subject = note.get("subject")
    if not isinstance(subject, str):
        return True
    tables = touched(subject, descriptors)
    if tables is None:
        return True
    if subject.startswith(REPOINTABLE):
        if not lineage.complete:
            return True
        tables |= lineage.touched(subject)
    return not tables.isdisjoint(withheld)


__all__ = [
    "NOTE_READS",
    "REPOINTABLE",
    "SERVED_ONLY",
    "TOUCHES",
    "TOUCHES_BOUND",
    "Lineage",
    "NoteRead",
    "Touched",
    "Touches",
    "omits",
    "touched",
    "touches",
]
