"""What a curation session's draft changes against its base (SPEC §11.2, §12.3, D463), what
accepting a proposal (D466) or other edits (D471) would change of the draft, the draft's
descriptors, and what withdrawing a release would change (D490).

A stored descriptor is taken apart into its **members** (``members``), each at a JSON Pointer:
``/label``, ``/definition``, ``/fields/<name>`` and ``/extensions/<pack>/<name>`` with the curation
entry each has, ``/provenance``, an object that is there and empty (``/extensions/<pack>``,
``/extensions``, ``/fields``) with ``{}``, and any member a descriptor gains later under its own
name. ``compared`` lists every member whose value, entry or tombstone the draft holds otherwise
than the base, by (descriptor, pointer) in code-point order, and the descriptor itself at ``""``
where it is added or removed or its own tombstone differs. Values are compared by their RFC 8785
bytes, never as Python compares them (``1 == True``).

**Nothing changed is left out.** The parts are read from the stored blobs, not from the edits.
``Unlisted`` is raised, and the request answered 500 with fixed words, where a descriptor put
together again from its members is not the stored one (``version`` apart, which follows from the
rest, D243), where a descriptor differs and no member of it does, and where the releases differ
and nothing at all is listed or flagged: no reader is told less than there is. So an answer lists
no change and sets no flag exactly when the draft is the base, which is publish's own test of
``NO_CHANGE``.

**The flags** (``_flags``) are about the rest of the two manifests: the tables whose cells are
stored otherwise, those whose statistics differ, whether the import report's notes differ, and
whether anything else does. They follow from the changes and say what readers may see change; a
difference no reader sees (a missing code no cell holds) sets one too.

**Disclosure** (``disclosure_between``, D468) is told by itself, since the flags are about what is
stored and a setting changes what is served of it: the dataset's ``min_cell_count`` and
``allow_row_ids`` on both sides, and the tables that declare ``withhold_under_k``, the identifier
columns, the relationships whose memberships are withheld (D383) and the columns whose values are
withheld for what they tell (D485) of one side alone. It is one function over two sets of
descriptors, which reads each by the function that the catalogue, the statistics or the analyses
read it by. A listing gives it of the base against the draft, and a preview of the draft against
what the accept, or the edits, make of it.

Under a count that stays, much else can bring back what was hidden: a declared range gives a
histogram its bins, a declared value leaves the pool of the others, a missing code or a key moves a
count over the limit. ``counting`` names every descriptor that came, went or differs in any member
but the words and the settings (``_SETTINGS_OR_WORDS``), so that no such change is silent and a
field added later is told until it is sorted. It follows no rows: a name there says that counts may
be served otherwise, and may be a false alarm; a silence never is one, so a listing and a preview
hold it to the flags beside it (``_accounted``): a table whose cells or statistics are, or would
be, stored otherwise is in it where nothing named is of that table. A re-import can bring back what
was hidden too, and what it brings is told of nowhere here: it publishes itself, and is refused
while a session is open. A withdrawal can undo one, and is told of below.

**A draft that is a withdrawn release** is said to be on every page (``withdrawn``), read with the
session: a publish of it is refused.

**A page** (``draft_changes``) holds items from a position on: the changes, then the proposals the
session accepted and the draft still holds, which a publish marks accepted (D248). It has at most
``MAX_CHANGES_ITEMS`` items and ``MAX_CHANGES_BYTES`` of them in JSON, the first page's table ids
and its ``disclosure`` counted, and one item at least; ``next`` gives where the following page
starts. A change larger than that alone (an importer's descriptor can be: an edit's is within
``descriptor_bytes``) is sent without its values, with its size. The proposals are replayed only by
a page that reaches them; one that is full at the last change gives ``next`` where the session has
any decision, so the last page may be empty.

**The state** (``proposals.session_state``) is on every page and in ``next``: it names the session,
its draft, the proposals decided in it that are open still and the erasures' redactions that wait,
since the draft's bytes alone do not say which proposals are accepted (edited away and back, they
are the same). A page after the first is asked for at the state of the page before, and refused
(``CONFLICT``) at another, so no two pages are of two states; a publish, a discard and a change take
the same state (``sessions``).

The session's row, its state, both manifests, which are pinned, and the session's decisions are
read under the store's lock; everything else is read and compared outside it. A proposal is read as
open, so once they are replayed the session must still be at that state, or the page is refused: a
publish or a rejection in between would have left some out. It writes nothing and shows neither the
session's handle nor its hash.

**Accepting a proposal** (``accept_preview``) is worked out by the functions that a change runs,
never by rules of its own: ``sessions.applied``, up to the build, and ``build.same_tables`` and
``build.same_columns``, what the build refuses before it reads a source. So it refuses what a change
does by then, in its words, and the draft it compares is the one the change would build. The changes
are ``compared``'s, of the draft against that, all of them or none: an answer over
``MAX_CHANGES_BYTES`` is refused (``LIMIT_EXCEEDED``), since a part of it would show an accept as
doing less than it does, and once the changes alone are that large nothing more is made. The tables
it would make again are ``build.remade``'s, which the build itself goes by, and so is whether the
import report, or anything else that the flags are about, may change. The session's other proposals
that the draft would stop holding, or hold again, are ``proposals.held``'s of the draft and of the
result, asked only of the descriptors that the accept changes. So the preview has a member for each
of ``DraftChanges`` that an accept can move, which the tests hold to the members of the model.

Reading the tables, the validation gate and the packs' validators take the slot, and minutes on a
large table: they are not run, and an accept may still be refused by them. What is run costs by the
JSON values of the descriptors touched, on both sides, and includes the packs' schemas, about 11 s
for an extension object at the largest step budget; no slot is held meanwhile, and the router works
out, and writes, one preview at a time.

The session's row, its state and its decisions, both releases, which are pinned, whether a redaction
of the dataset waits and the proposal are read under the store's lock; no erasure starts while a
session is open, so the proposal read is not one that an erasure is still to rewrite. One that is
not there then is refused, though it be made meanwhile. The proposal shown and the one applied are
one content (``edits.content_of``), which the accept can name, as it can the edit itself
(``edits.edits_content``). The other proposals are read as open, twice and after the lock: one that
somebody rejects meanwhile may be missing from a list, or be in one it should not be in. The session
is at another state then, as it is once another proposal is accepted, though the draft be the same
bytes: a change that names the ``state`` given here is refused. Nothing is written, but that a
redaction which waits for nothing is run, as it is when any pin is released.

**Any other edits** (``edits_preview``, D471) are worked out by the same function (``_worked_out``),
which an accept is one case of, so all of the above holds of them but for what a proposal brings: no
proposal is read, so a redaction that waits does not refuse them, as it does not refuse the change;
and a refusal is at ``/edits/<n>/…``, as the change has it, since the reader wrote the edits. The
answer gives them back as they were read, with what names them.

**A withdrawal** (``withdraw_preview``, D490) is between two releases: the latest published one, and
the one that is the latest without the release asked about (``latest_of``, which is what is served).
Where they are one release, nothing changes for who names none, and where none is left there is
nothing to compare. They may differ by a re-import, which changes rows and no descriptor, and then a
name of a table's column does not account for its cells, as it does in a session: ``counting`` has
every table whose cells or statistics differ. No listing shows the rest of what differs, so
``described`` names every descriptor that differs or that one side lacks, words and curation
included, also where ``counting`` names it, since that says nothing of its words: what was corrected
or confirmed since is undone for who names no release. ``notes`` says that the curation queue may
list other notes of the import, which name files and the names of a source: the reports differ, or
the queue leaves fewer of them out (``_blind``). The labels and the session are read, and both
releases pinned, under the store's lock; the rest is worked out outside it, of releases that do not
change. It refuses what the withdrawal does (``Store.none_open``, ``withdrawable``), and the
withdrawal is refused once its labels are others (``labels_state``).

**The draft's descriptors** are listed (``draft_descriptors``) in one order that follows from their
ids and kinds, so the draft's hash names the list and the last id given is where the next page
starts. One is given whole (``draft_descriptor``), by the ``members`` that the changes are listed
by, and its tombstones, or refused.
"""

from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import dataclass
from json import dumps, loads
from typing import Literal, cast

from pydantic import JsonValue

from aibi.core.engine.data import Release, dataset_disclosure, withheld_tables
from aibi.core.engine.resolve import READ_OUT, bounded_steps, naming_everywhere
from aibi.core.schema.curation import Accept, DraftEdit, Edit, ReleaseKind
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.jsonio import canonical, escape_token
from aibi.core.schema.limits import (
    CHANGES_BYTES,
    MAX_CHANGES_BYTES,
    MAX_CHANGES_ITEMS,
    MAX_NAMED_BY,
)
from aibi.core.schema.operator import (
    AcceptPreview,
    CellCountChange,
    DisclosureChange,
    DraftAccepted,
    DraftChange,
    DraftChanges,
    DraftDescriptor,
    DraftDescriptors,
    DraftDescriptorShown,
    DraftEntry,
    DraftField,
    DraftNext,
    DraftSide,
    DraftTombstone,
    DraftValue,
    EditsPreview,
    IdentifiersChange,
    MembershipsChange,
    NamedBy,
    ReadOutChange,
    RowIdsChange,
    ServedRelease,
    TableColumn,
    TablesChange,
    WithdrawPreview,
    WithheldChange,
)
from aibi.core.schema.output import Output
from aibi.core.schema.pack_api import PackRegistry
from aibi.core.schema.refusals import Limit, Refusal, RefusalCode
from aibi.core.schema.release import checked
from aibi.core.store import sessions, statistics
from aibi.core.store.appdb import Label, Session
from aibi.core.store.build import (
    BuildRefused,
    Remade,
    descriptors_bytes,
    read_report,
    remade,
    same_columns,
    same_tables,
)
from aibi.core.store.edits import (
    EditRefused,
    content_of,
    edits_content,
    edits_written,
    unknown_proposal,
)
from aibi.core.store.manifest import Manifest
from aibi.core.store.proposals import check_state, held, queued, session_state
from aibi.core.store.store import (
    Store,
    StoreRefused,
    labels_state,
    latest_of,
    withdrawable,
)
from aibi.core.store.tombstones import Tombstone
from aibi.core.store.writes import by_id

Json = dict[str, JsonValue]
Happened = Literal["added", "removed", "changed", "curation", "tombstone"]

_APART = frozenset({"id", "kind", "version", "curation"})
"""A descriptor's members that are not listed as members: what names it, what follows from the
rest (D243), and the entries, each listed with its field."""
_NESTED = {"fields": 1, "extensions": 2}
"""How deep the members of a descriptor's member are listed one by one."""
_ENTRY = frozenset({"status", "by", "at", "evidence", "inferred"})


class Unlisted(RuntimeError):  # noqa: N818 - what happened
    """A difference between the releases that the listing would not show. Its words are fixed: a
    log of it holds no id, pointer or value."""

    def __init__(self) -> None:
        super().__init__("a draft differs from its base in a way the listing cannot show")


@dataclass(frozen=True)
class Member:
    value: JsonValue
    entry: Json | None = None
    """The curation entry of a curated field."""


@dataclass(frozen=True)
class Contents:
    """What is compared of a release."""

    descriptors: Mapping[str, Json]
    """Each stored descriptor, by id."""
    tombstones: Mapping[tuple[str, str], Tombstone]


@dataclass(frozen=True)
class Change:
    descriptor: str
    pointer: str
    kind: str | None
    happened: Happened
    before: Member | None = None
    after: Member | None = None
    tombstone_before: Tombstone | None = None
    tombstone_after: Tombstone | None = None


def members(descriptor: Json) -> dict[str, Member]:
    """The members of a stored descriptor, by pointer."""
    found: dict[str, JsonValue] = {}
    for name, value in descriptor.items():
        if name not in _APART:
            _add(found, "/" + escape_token(name), value, _NESTED.get(name, 0))
    entries = cast(dict[str, Json], descriptor.get("curation", {}))
    return {pointer: Member(value, entries.get(pointer)) for pointer, value in found.items()}


def _add(found: dict[str, JsonValue], pointer: str, value: JsonValue, depth: int) -> None:
    if depth and isinstance(value, dict) and value:
        for name, member in value.items():
            _add(found, f"{pointer}/{escape_token(name)}", member, depth - 1)
    else:
        found[pointer] = value


def _joined(identifier: str, kind: str, parts: Mapping[str, Member]) -> Json:
    """The descriptor that has these members, without its version."""
    written: Json = {"id": identifier, "kind": kind}
    curation: Json = {}
    for pointer, member in parts.items():
        tokens = [t.replace("~1", "/").replace("~0", "~") for t in pointer.split("/")[1:]]
        at = written
        for token in tokens[:-1]:
            at = cast(Json, at.setdefault(token, {}))
        at[tokens[-1]] = member.value
        if member.entry is not None:
            curation[pointer] = member.entry
    if curation:
        written["curation"] = curation
    return written


def _checked(identifier: str, kind: str, stored: Json | None) -> dict[str, Member]:
    """The members of one side's descriptor, none where it is not there; ``Unlisted`` unless they
    are all of it."""
    if stored is None:
        return {}
    parts = members(stored)
    whole = {name: value for name, value in stored.items() if name != "version"}
    known = all(
        member.entry is None
        or (member.entry.keys() <= _ENTRY and isinstance(member.entry.get("evidence", ""), str))
        for member in parts.values()
    )
    if not known or not _same(_joined(identifier, kind, parts), whole):
        raise Unlisted
    return parts


def _same(left: JsonValue, right: JsonValue) -> bool:
    """Whether two values have the same RFC 8785 bytes. Most have the same text already as
    ``json`` writes it, which is much faster and tells ``1`` from ``true`` and from ``1.0``: the
    same text is the same value. Another text decides nothing (``1.0`` is ``1``), so the canonical
    bytes do."""
    return _written(left) == _written(right) or canonical(left) == canonical(right)


def _written(value: JsonValue) -> str:
    return dumps(value, sort_keys=True)


def _happened(before: Member | None, after: Member | None) -> Happened:
    if before is None:
        return "tombstone" if after is None else "added"
    if after is None:
        return "removed"
    if not _same(before.value, after.value):
        return "changed"
    return "tombstone" if _same(before.entry, after.entry) else "curation"


def _same_tombstone(left: Tombstone | None, right: Tombstone | None) -> bool:
    if left is None or right is None:
        return left is right
    known = (left.version, left.infers) == (right.version, right.infers)
    return known and _same(left.inferred, right.inferred)


def compared(base: Contents, draft: Contents) -> list[Change]:
    """Every difference between two releases' descriptors and tombstones, by descriptor and
    pointer."""
    fields: dict[str, set[str]] = {}
    for key in base.tombstones.keys() | draft.tombstones.keys():
        if not _same_tombstone(base.tombstones.get(key), draft.tombstones.get(key)):
            fields.setdefault(key[0], set()).add(key[1])
    found: list[Change] = []
    for identifier in sorted(base.descriptors.keys() | draft.descriptors.keys() | fields.keys()):
        before, after = base.descriptors.get(identifier), draft.descriptors.get(identifier)
        differs = not _same(before, after)
        if differs or identifier in fields:
            listed = _of(identifier, base, draft, fields.get(identifier, set()))
            if differs and not any(change.happened != "tombstone" for change in listed):
                raise Unlisted
            found.extend(listed)
    return found


def _of(identifier: str, base: Contents, draft: Contents, lifted: set[str]) -> list[Change]:
    """The changes of one descriptor; ``lifted`` are the pointers whose tombstones differ."""
    before, after = base.descriptors.get(identifier), draft.descriptors.get(identifier)
    shown = after if after is not None else before
    kind = None if shown is None else cast(str, shown["kind"])
    left = _checked(identifier, kind or "", before)
    right = _checked(identifier, kind or "", after)
    # The descriptor itself has no value of its own: what it holds is its members'.
    itself = (None if before is None else Member(None), None if after is None else Member(None))
    found: list[Change] = []
    for pointer in sorted({"", *left, *right, *lifted}):
        one, other = itself if pointer == "" else (left.get(pointer), right.get(pointer))
        happened = _happened(one, other)
        if happened == "tombstone" and pointer not in lifted:
            continue
        found.append(
            Change(
                identifier,
                pointer,
                kind,
                happened,
                None if pointer == "" else one,
                None if pointer == "" else other,
                base.tombstones.get((identifier, pointer)),
                draft.tombstones.get((identifier, pointer)),
            )
        )
    return found


# --- The rest of the manifests --------------------------------------------------------------------


@dataclass(frozen=True)
class _Flags:
    cells: list[str]
    statistics: list[str]
    report: bool
    other: bool

    def any(self) -> bool:
        return bool(self.cells or self.statistics or self.report or self.other)


_TOLD = frozenset({"descriptors", "tombstones", "tables", "statistics", "report"})
"""The manifest's members that the changes and the other flags are about."""


def _flags(store: Store, base: Manifest, draft: Manifest) -> _Flags:
    before = cast(Json, base.model_dump(mode="json"))
    after = cast(Json, draft.model_dump(mode="json"))
    other = any(
        not _same(before.get(name), after.get(name))
        for name in before.keys() | after.keys()
        if name not in _TOLD
    )
    left, right = _tables(before), _tables(after)
    cells: list[str] = []
    for table in sorted(left.keys() | right.keys()):
        one, two = left.get(table), right.get(table)
        if one is None or two is None or one["hash"] != two["hash"]:
            cells.append(table)
        if one is not None and two is not None and not _same(_unhashed(one), _unhashed(two)):
            other = True
    counted: list[str] = []
    if base.statistics != draft.statistics:
        was, now = _statistics(store, base), _statistics(store, draft)
        counted = sorted(
            table for table in was.keys() | now.keys() if not _same(was.get(table), now.get(table))
        )
        other = other or not counted
    report = False
    if base.report != draft.report:
        report = not _same(_notes(store, base), _notes(store, draft))
        other = other or not report
    return _Flags(cells, counted, report, other)


def _tables(manifest: Json) -> dict[str, Json]:
    return {cast(str, entry["id"]): entry for entry in cast(list[Json], manifest["tables"])}


def _unhashed(entry: Json) -> Json:
    return {name: value for name, value in entry.items() if name != "hash"}


def _statistics(store: Store, manifest: Manifest) -> dict[str, statistics.TableStatistics]:
    digest = manifest.statistics
    return {} if digest is None else statistics.decode(store.blobs.read(digest))


def _notes(store: Store, manifest: Manifest) -> list[JsonValue]:
    digest = manifest.report
    return [] if digest is None else [*read_report(store.blobs.read(digest))]


# --- Disclosure -----------------------------------------------------------------------------------


_DESCRIBING = frozenset({"version", "label", "definition", "provenance", "curation"})
"""The members of any descriptor that describe it and that nothing is counted by."""
_SETTINGS_OR_WORDS: Mapping[str, frozenset[str]] = {
    "dataset": frozenset(
        {
            "name",
            "description",
            "domain_tags",
            "citation",
            "references",
            "source",
            "license",
            "data_use",
        }
    ),
    "table": frozenset({"withhold_under_k", "grain"}),
    "column": frozenset({"identifier", "concepts"}),
}
"""The fields of each kind that ``counting`` leaves out: the settings that ``DisclosureChange`` has
a member for, and the words; of the dataset's ``disclosure``, ``_TOLD_SETTINGS`` alone. Every other
field, one that a later version adds among them, names its descriptor: what is not known to be
harmless is told. A table's ``source`` is no word, though an importer writes it: a session may set
how its file is read (the quote, the encoding, the header row), and then its cells are read again.
Nor is a column's: a pack's leaf finds its columns by the name they had there (D455)."""
_TOLD_SETTINGS = frozenset({"min_cell_count", "allow_row_ids"})
"""The members of the dataset's ``disclosure`` that ``DisclosureChange`` writes out itself."""
_MAPPING = "/fields/maps_to"
"""The one field whose curation status is read with it: a mapping counts once an operator asserts
it (§5.7), and a pack's leaf may ask that of it (D455)."""


def disclosure_between(
    before: Sequence[Descriptor], after: Sequence[Descriptor]
) -> DisclosureChange:
    """What ``before`` and ``after``, each a release's descriptors, declare of disclosure (D468)."""
    was, now = dataset_disclosure(before), dataset_disclosure(after)
    tables = _on_off(
        withheld_tables(before, under_k=True),
        withheld_tables(after, under_k=True),
    )
    marked = _identifiers(before), _identifiers(after)
    columns = _on_off(*marked)
    old, new = _described(before), _described(after)
    steps = _on_off(bounded_steps(old), bounded_steps(new))
    both = _readable(old) & _readable(new)
    kept = both & (naming_everywhere(old) | (set() if was.allow_row_ids else marked[0]))
    keeps = both & (naming_everywhere(new) | (set() if now.allow_row_ids else marked[1]))
    return DisclosureChange(
        min_cell_count=CellCountChange(before=was.min_cell_count, after=now.min_cell_count),
        allow_row_ids=RowIdsChange(before=was.allow_row_ids, after=now.allow_row_ids),
        withheld=WithheldChange(on=tables[0], off=tables[1]),
        identifiers=IdentifiersChange(on=columns[0], off=columns[1]),
        memberships=MembershipsChange(on=steps[0], off=steps[1]),
        read_out=ReadOutChange(on=sorted(kept - keeps), off=sorted(keeps - kept)),
        counting=_counted_otherwise(before, after),
    )


def _accounted(found: DisclosureChange, tables: Iterable[str]) -> DisclosureChange:
    """``found`` with each of ``tables`` in ``counting`` that it names nothing of. The descriptors
    account for every table that is made again, but where the release they are compared with keeps
    no statistics (it is from before D270): those are then made for every table, and the catalogue
    serves them for the first time."""
    named = (*found.counting, *found.identifiers.on, *found.identifiers.off)
    more = set(tables) - {name.split(".", 1)[0] for name in named}
    if not more:
        return found
    return found.model_copy(update={"counting": sorted({*found.counting, *more})})


def _described(descriptors: Sequence[Descriptor]) -> Release:
    """A release of descriptors alone, of which the analyses' own rules are asked: over which
    relationships memberships are withheld under any *k* (``resolve.bounded_steps``, which is
    ``open_path`` of each) and which columns' values name units (``naming_everywhere``)."""
    return Release(dataset="", manifest="", descriptors=tuple(descriptors), tables={})


def _readable(release: Release) -> set[str]:
    """The columns that the analyses read values out of, where nothing withholds them: of a
    datatype they read (``READ_OUT``), and of no coverage table, which is in no path (§6.1)."""
    return {
        found.id
        for found in release.descriptors
        if found.kind == "column"
        and found.fields.datatype in READ_OUT
        and found.id.split(".", 1)[0] not in release.coverage_tables
    }


def _counted_otherwise(before: Sequence[Descriptor], after: Sequence[Descriptor]) -> list[str]:
    """The descriptors that one side lacks or whose counted part (``_counted``) differs, by id."""
    was, now = (
        {descriptor.id: descriptor.model_dump_json() for descriptor in side}
        for side in (before, after)
    )
    return sorted(
        found
        for found in was.keys() | now.keys()
        if was.get(found) != now.get(found)
        and (
            found not in was
            or found not in now
            or not _same(_counted(was[found]), _counted(now[found]))
        )
    )


def _counted(written: str) -> Json:
    """The part of a descriptor that a count may follow."""
    descriptor = cast(Json, loads(written))
    left_out = _SETTINGS_OR_WORDS.get(cast(str, descriptor["kind"]), frozenset())
    fields = {**cast(Json, descriptor["fields"])}
    declared = fields.get("disclosure")
    if descriptor["kind"] == "dataset" and isinstance(declared, dict):
        later = {name: value for name, value in declared.items() if name not in _TOLD_SETTINGS}
        del fields["disclosure"]
        fields |= {"disclosure": later} if later else {}
    mapped = cast(dict[str, Json], descriptor.get("curation") or {}).get(_MAPPING)
    return {
        **{name: value for name, value in descriptor.items() if name not in _DESCRIBING},
        "fields": {name: value for name, value in fields.items() if name not in left_out},
        _MAPPING: None if mapped is None else mapped["status"],
    }


def _identifiers(descriptors: Sequence[Descriptor]) -> set[str]:
    return {
        f"{table}.{column}"
        for table, columns in statistics.identifiers(descriptors).items()
        for column in columns
    }


def _on_off(before: Set[str], after: Set[str]) -> tuple[list[str], list[str]]:
    return sorted(after - before), sorted(before - after)


# --- A page ---------------------------------------------------------------------------------------


def _contents(store: Store, release: str) -> Contents:
    return _stored(store.blobs.read(store.manifest(release).descriptors), store.tombstones(release))


def _stored(descriptors: bytes, tombstones: Iterable[Tombstone]) -> Contents:
    """What a release holds, from its descriptors' blob."""
    listed = cast(list[Json], loads(descriptors))
    return Contents(
        {cast(str, descriptor["id"]): descriptor for descriptor in listed},
        {found.key: found for found in tombstones},
    )


def _side(member: Member | None) -> DraftSide | None:
    if member is None:
        return None
    entry = member.entry
    if entry is None:
        return DraftSide(value=member.value)
    inferred = DraftValue(value=entry["inferred"]) if "inferred" in entry else None
    written = {name: value for name, value in entry.items() if name != "inferred"}
    return DraftSide(
        value=member.value, entry=DraftEntry.model_validate({**written, "inferred": inferred})
    )


def _kept_out(tombstone: Tombstone | None) -> DraftTombstone | None:
    if tombstone is None:
        return None
    inferred = DraftValue(value=tombstone.inferred) if tombstone.infers else None
    return DraftTombstone(inferred=inferred, version=tombstone.version)


def _ids(tables: list[str]) -> int:
    return len(canonical([*tables]))


def _bytes(item: Output) -> int:
    return len(item.model_dump_json().encode("utf-8"))


def _named(change: Change) -> dict[str, str | None]:
    return {
        "descriptor": change.descriptor,
        "pointer": change.pointer,
        "kind": change.kind,
        "happened": change.happened,
    }


def _whole(change: Change) -> DraftChange:
    """A change with everything each side holds."""
    return DraftChange.model_validate(
        {
            **_named(change),
            "before": _side(change.before),
            "after": _side(change.after),
            "tombstone_before": _kept_out(change.tombstone_before),
            "tombstone_after": _kept_out(change.tombstone_after),
        }
    )


def shown(change: Change) -> tuple[DraftChange, int]:
    """A change as a page gives it, and its size; without its values where it is larger than a
    page by itself."""
    item = _whole(change)
    size = _bytes(item)
    if size > MAX_CHANGES_BYTES:
        item = DraftChange.model_validate({**_named(change), "too_large": size})
        size = _bytes(item)
    return item, size


class _Page:
    """What a page holds so far: at least one item, and past it no more than fits."""

    def __init__(self, size: int) -> None:
        self.size = size
        self.items = 0

    def takes(self, size: int) -> bool:
        """Whether an item of ``size`` bytes fits, counting it if it does."""
        if self.items and (self.items == MAX_CHANGES_ITEMS or self.size + size > MAX_CHANGES_BYTES):
            return False
        self.items += 1
        self.size += size
        return True

    @property
    def full(self) -> bool:
        return self.items > 0 and (
            self.items == MAX_CHANGES_ITEMS or self.size >= MAX_CHANGES_BYTES
        )


def _open(store: Store, dataset: str, draft: str) -> Session:
    session = store.db.open_session_of(dataset)
    if session is None:
        raise StoreRefused(RefusalCode.NO_SESSION, "No curation session is open on the dataset")
    if session.draft != draft:
        raise StoreRefused(
            RefusalCode.CONFLICT, "The draft is not at the state named: another change came first"
        )
    return session


def _accepted(
    store: Store, session: Session, state: str, decided: list[int], passed: int, page: _Page
) -> tuple[list[DraftAccepted], bool]:
    """The proposals accepted that ``page`` still takes, after the ``passed`` that earlier pages
    gave, and whether there are more. They are read as open, without the store's lock, so the
    session must still be at ``state`` once they are; ``passed`` beyond them is refused."""
    found: list[DraftAccepted] = []
    more = False
    skipped = 0
    draft = store.descriptors(session.draft) if decided else ()
    for proposal in held(store, session.dataset, draft, decided):
        if skipped < passed:
            skipped += 1
            continue
        item = DraftAccepted(
            id=proposal.id, descriptor=proposal.descriptor, pointer=proposal.pointer
        )
        if not page.takes(_bytes(item)):
            more = True
            break
        found.append(item)
    if decided:
        check_state(store, _open(store, session.dataset, session.draft), state)
    if skipped < passed:
        raise StoreRefused(
            RefusalCode.INVALID_VALUE, "The start is past the last item of the draft's changes"
        )
    return found, more


def draft_changes(
    store: Store, dataset: str, draft: str, *, state: str | None = None, start: int | None = None
) -> DraftChanges:
    """The page from ``start`` on (from the first item, without it) of what the open session's
    draft, which must be ``draft``, changes against its base; ``start`` and ``state`` are those of
    the page before's ``next``, both or neither. Raises ``StoreRefused``: one of the two alone
    (``INVALID_VALUE``), no session is open (``NO_SESSION``), it is at another draft or another
    state (``CONFLICT``), or ``start`` is past the last item (``INVALID_VALUE``)."""
    if (state is None) != (start is None):
        raise StoreRefused(
            RefusalCode.INVALID_VALUE,
            "A page after the first names the state and the start that the page before gave in "
            "next: both or neither",
        )
    with store.pin() as pin:
        with store.lock:
            session = _open(store, dataset, draft)
            if state is not None:
                check_state(store, session, state)
            now = session_state(store, session)
            base, after = pin.manifest(session.base), pin.manifest(session.draft)
            decided = store.db.session_decisions(session.id)
            withdrawn = store.db.is_withdrawn(session.draft)
        changes = compared(_contents(store, session.base), _contents(store, session.draft))
        flags = _flags(store, base, after)
        described = (base.descriptors, base.tombstones) != (after.descriptors, after.tombstones)
        if not changes and (described or (session.base != session.draft and not flags.any())):
            raise Unlisted
        given = start or 0
        first = start is None
        disclosure = None
        fixed = 0
        if first:
            disclosure = _accounted(
                disclosure_between(
                    store.descriptors(session.base), store.descriptors(session.draft)
                ),
                (*flags.cells, *flags.statistics),
            )
            fixed = _ids(flags.cells) + _ids(flags.statistics) + _bytes(disclosure)
        page = _Page(fixed)
        listed: list[DraftChange] = []
        for change in changes[given:]:
            item, size = shown(change)
            if not page.takes(size):
                break
            listed.append(item)
        given += len(listed)
        accepted: list[DraftAccepted] = []
        more = given < len(changes)
        if not more and decided and page.full:
            more = True
        elif not more:
            passed = given - len(changes)
            accepted, more = _accepted(store, session, now, decided, passed, page)
            given += len(accepted)
    return DraftChanges(
        dataset=dataset,
        session=session.id,
        base=session.base,
        draft=session.draft,
        state=now,
        total=len(changes),
        changes=listed,
        cells=flags.cells if first else None,
        statistics=flags.statistics if first else None,
        disclosure=disclosure,
        report=flags.report,
        other=flags.other,
        withdrawn=withdrawn,
        accepted=accepted,
        next=DraftNext(state=now, start=given) if more else None,
    )


# --- What a change would do -----------------------------------------------------------------------


@dataclass(frozen=True)
class _Worked:
    """What a change by some edits would do to a draft."""

    changes: list[DraftChange]
    remade: Remade
    disclosure: DisclosureChange
    was: set[int]
    """The proposals accepted in the session that the draft holds, of those a change could move."""
    now: set[int]
    """The same of the result."""


def _worked_out(
    store: Store,
    session: Session,
    manifest: Manifest,
    decided: Sequence[int],
    edits: Sequence[Edit],
    by: str,
    registry: PackRegistry | None,
    too_large: str,
) -> _Worked:
    """What a change of the session's draft, whose manifest is ``manifest``, by ``edits`` would do,
    by the functions that a change runs. The caller has pinned the draft and the base. Raises
    ``StoreRefused`` or ``EditRefused``, as the change does before its build reads a source; then,
    with ``too_large``, as soon as the changes alone are larger than an answer may be."""
    before = store.descriptors(session.draft)
    made = sessions.applied(store, session, edits, by, store.now(), registry)
    try:
        same_tables(manifest, before, made.descriptors)
        again = remade(manifest, before, made.descriptors)
        same_columns(manifest, made.descriptors, again.rebuilds)
    except BuildRefused as error:
        raise EditRefused(by_id(error.refusals, made.descriptors, "draft")) from None
    after = _stored(descriptors_bytes(made.descriptors), made.tombstones)
    changes = compared(_contents(store, session.draft), after)
    whole: list[DraftChange] = []
    size = 0
    for change in changes:
        item = _whole(change)
        size += _bytes(item)
        if size > MAX_CHANGES_BYTES:
            raise _too_large(too_large)
        whole.append(item)
    # A proposal about any other descriptor is held by both or by neither.
    about = {change.descriptor for change in changes}
    was, now = (
        {found.id for found in held(store, session.dataset, descriptors, decided, about=about)}
        for descriptors in (before, made.descriptors)
    )
    return _Worked(
        whole,
        again,
        _accounted(
            disclosure_between(before, made.descriptors), (*again.rebuilds, *again.statistics)
        ),
        was,
        now,
    )


def _too_large(message: str) -> StoreRefused:
    return StoreRefused(
        RefusalCode.LIMIT_EXCEEDED,
        message,
        limit=Limit(name=CHANGES_BYTES, max=MAX_CHANGES_BYTES),
    )


def _uncut[T: Output](answer: T, message: str) -> T:
    """The answer, refused with ``message`` where it has more than ``MAX_CHANGES_BYTES``."""
    if _bytes(answer) > MAX_CHANGES_BYTES:
        raise _too_large(message)
    return answer


# --- What an accept would change ------------------------------------------------------------------


_AT = ("edits", 0, "proposal")
"""Where the one edit names the proposal."""
_EDIT = "/edits/0"
_ACCEPT_TOO_LARGE = (
    f"What accepting the proposal changes has more than {MAX_CHANGES_BYTES} bytes in JSON, and is "
    "never given in part; once accepted, `aibi changes` lists it in pages"
)


def _asked(refusal: Refusal) -> Refusal:
    """A refusal of the accept without the place of the edit, which the reader did not write: at
    no place where it is about the proposal itself, and at ``/proposal/…`` where it is about a part
    of it. One about the draft, at ``/draft/…``, stays where it is."""
    path = refusal.path
    if path is None or not path.startswith(_EDIT):
        return refusal
    path = path.removeprefix(_EDIT)
    return refusal.model_copy(update={"path": path if path.startswith("/proposal/") else None})


def accept_preview(
    store: Store,
    dataset: str,
    draft: str,
    proposal: int,
    by: str,
    *,
    registry: PackRegistry | None = None,
) -> AcceptPreview:
    """What a change of the open session's draft, which must be ``draft``, by the one edit that
    accepts ``proposal``, would change, asked for by the operator ``by``. Raises
    ``StoreRefused`` or ``EditRefused``: no session is open (``NO_SESSION``), it is at another draft
    (``CONFLICT``), a redaction of the dataset waits (``DATASET_BUSY``), the dataset has no such
    proposal (``UNKNOWN_PROPOSAL``), then whatever refuses that change before it reads a source, and
    last an answer that is too large (``LIMIT_EXCEEDED``)."""
    sessions.operator(by)
    with store.pin() as pin:
        with store.lock:
            session = _open(store, dataset, draft)
            manifest = pin.manifest(session.draft)
            pin.manifest(session.base)
            latest = store.latest(dataset)
            sessions.cleared(store, dataset)
            state = session_state(store, session)
            decided = store.db.session_decisions(session.id)
            stored = next(iter(store.db.proposals(dataset, ids=[proposal])), None)
        if stored is None:
            raise EditRefused([_asked(found) for found in unknown_proposal(_AT, proposal).refusals])
        edit = Accept(op="accept", proposal=proposal, content=content_of(stored))
        try:
            found = _worked_out(
                store, session, manifest, decided, [edit], by, registry, _ACCEPT_TOO_LARGE
            )
        except EditRefused as error:
            raise EditRefused([_asked(refusal) for refusal in error.refusals]) from None
    answer = AcceptPreview(
        dataset=dataset,
        session=session.id,
        draft=session.draft,
        state=state,
        proposal=queued(stored, None if latest is None else latest.manifest, accepted=False),
        content=content_of(stored),
        edits_content=edits_content([edit]),
        changes=found.changes,
        rebuilds=list(found.remade.rebuilds),
        statistics=list(found.remade.statistics),
        report_may_change=found.remade.report,
        other_may_change=found.remade.other,
        disclosure=found.disclosure,
        no_longer_accepted=sorted(found.was - found.now),
        accepted_again=sorted(found.now - found.was - {proposal}),
    )
    return _uncut(answer, _ACCEPT_TOO_LARGE)


# --- What other edits would change ----------------------------------------------------------------

_EDITS_TOO_LARGE = (
    f"What the edits change, with the edits themselves, has more than {MAX_CHANGES_BYTES} bytes in "
    "JSON, and is never given in part; make fewer edits at once, or, once they are made, `aibi "
    "changes` lists what the draft changes in pages"
)


def edits_preview(
    store: Store,
    dataset: str,
    draft: str,
    edits: Sequence[DraftEdit],
    by: str,
    *,
    registry: PackRegistry | None = None,
) -> EditsPreview:
    """What a change of the open session's draft, which must be ``draft``, by ``edits``, would
    change, asked for by the operator ``by``. Raises ``StoreRefused`` or ``EditRefused``: no
    session is open (``NO_SESSION``), it is at another draft (``CONFLICT``), then whatever refuses
    that change before it reads a source, at the same places, and last an answer that is too large
    (``LIMIT_EXCEEDED``)."""
    sessions.operator(by)
    with store.pin() as pin:
        with store.lock:
            session = _open(store, dataset, draft)
            manifest = pin.manifest(session.draft)
            pin.manifest(session.base)
            state = session_state(store, session)
            decided = store.db.session_decisions(session.id)
        found = _worked_out(
            store, session, manifest, decided, edits, by, registry, _EDITS_TOO_LARGE
        )
    answer = EditsPreview(
        dataset=dataset,
        session=session.id,
        draft=session.draft,
        state=state,
        edits=edits_written(edits),
        edits_content=edits_content(edits),
        changes=found.changes,
        rebuilds=list(found.remade.rebuilds),
        statistics=list(found.remade.statistics),
        report_may_change=found.remade.report,
        other_may_change=found.remade.other,
        disclosure=found.disclosure,
        no_longer_accepted=sorted(found.was - found.now),
        accepted_again=sorted(found.now - found.was),
    )
    return _uncut(answer, _EDITS_TOO_LARGE)


# --- What a withdrawal would change ---------------------------------------------------------------

_WITHDRAWAL_TOO_LARGE = (
    f"What withdrawing the release changes has more than {MAX_CHANGES_BYTES} bytes in JSON, and is "
    "never given in part; `aibi withdraw` without --preview does not ask for it"
)


def _served(label: Label) -> ServedRelease:
    return ServedRelease(label=label.label, manifest=label.manifest)


def _tables_between(before: Manifest, after: Manifest, cells: Sequence[str]) -> TablesChange:
    """``cells``, the tables that the two store otherwise, by which of the two has them."""
    old, new = {table.id for table in before.tables}, {table.id for table in after.tables}
    return TablesChange(
        on=[table for table in cells if table not in old],
        off=[table for table in cells if table not in new],
        otherwise=[table for table in cells if table in old and table in new],
    )


def _differing(before: Sequence[Descriptor], after: Sequence[Descriptor]) -> set[str]:
    """The descriptors of which any member but ``version`` is another, or that one side lacks."""

    def read(descriptors: Sequence[Descriptor]) -> dict[str, bytes]:
        return {
            found.id: canonical(found.model_dump(mode="json", exclude={"version"}))
            for found in descriptors
        }

    old, new = read(before), read(after)
    return {name for name in old.keys() | new.keys() if old.get(name) != new.get(name)}


def _blind(labels: Sequence[Label], of: Label) -> bool:
    """Whether a label before ``of`` is withdrawn: the public queue of a release with a withheld
    table then leaves out every note whose tables it cannot tell without that one's descriptors
    (D453)."""
    return any(label.withdrawn for label in labels if label.label < of.label)


def withdraw_preview(store: Store, dataset: str, manifest: str) -> WithdrawPreview:
    """What withdrawing the release ``manifest`` of the dataset would change. Raises
    ``StoreRefused``: a session is open (``DATASET_BUSY``), no label of the dataset has the manifest
    (``UNKNOWN_RELEASE``), it is withdrawn (``RELEASE_WITHDRAWN``), or the answer is too large
    (``LIMIT_EXCEEDED``)."""
    with store.pin() as pin:
        with store.lock:
            store.none_open(dataset)
            labels = store.labels(dataset)
            withdrawn = withdrawable(labels, store.resolve(dataset, manifest).manifest)
            latest = cast(Label, latest_of(labels))
            after = latest_of(label for label in labels if label.manifest != manifest)
            sides = None
            if after is not None and after.manifest != latest.manifest:
                sides = pin.manifest(latest.manifest), pin.manifest(after.manifest)
        disclosure, tables, described, notes = None, None, None, None
        if after is not None and sides is not None:
            flags = _flags(store, *sides)
            was, now = store.descriptors(latest.manifest), store.descriptors(after.manifest)
            found = disclosure_between(was, now)
            counting = {*found.counting, *flags.cells, *flags.statistics}
            disclosure = found.model_copy(update={"counting": sorted(counting)})
            tables = _tables_between(*sides, flags.cells)
            described = sorted(_differing(was, now))
            withheld = withheld_tables(was, under_k=True)
            bared = _blind(labels, latest) and not _blind(labels, after)
            notes = flags.report or (bool(withheld) and bared)
    answer = WithdrawPreview(
        dataset=dataset,
        manifest=manifest,
        labels=withdrawn,
        latest=_served(latest),
        next=None if after is None else _served(after),
        disclosure=disclosure,
        tables=tables,
        described=described,
        notes=notes,
        state=labels_state(labels),
    )
    return _uncut(answer, _WITHDRAWAL_TOO_LARGE)


# --- The draft's descriptors ----------------------------------------------------------------------

_KINDS = ("dataset", "table", "relationship", "coverage", "endpoint")


def _place(descriptor: Descriptor) -> tuple[int, str, str]:
    """Where a descriptor stands in the list: a column after its table, by id."""
    if descriptor.kind == "column":
        return _KINDS.index("table"), descriptor.id.partition(".")[0], descriptor.id
    within = descriptor.id if descriptor.kind != "table" else ""
    return _KINDS.index(descriptor.kind), descriptor.id, within


def _listed(found: Descriptor) -> DraftDescriptor:
    kind = cast(ReleaseKind, found.kind)
    return DraftDescriptor(descriptor=found.id, kind=kind, label=found.label)


def draft_descriptors(
    store: Store, dataset: str, draft: str, *, after: str | None = None
) -> DraftDescriptors:
    """The page that follows the descriptor ``after`` (the first page, without it) of the
    descriptors that the open session's draft, which must be ``draft``, holds. Raises
    ``StoreRefused``: no session is open (``NO_SESSION``), it is at another draft (``CONFLICT``),
    or the draft holds no descriptor ``after`` (``INVALID_VALUE``)."""
    with store.pin() as pin:
        with store.lock:
            session = _open(store, dataset, draft)
            pin.manifest(session.draft)
        held_ = sorted(store.descriptors(session.draft), key=_place)
    given = 0
    if after is not None:
        given = next((n for n, found in enumerate(held_, 1) if found.id == after), 0)
        if not given:
            raise StoreRefused(
                RefusalCode.INVALID_VALUE,
                "The draft holds no descriptor of the id the page starts after: name the one that "
                "the page before gave as next",
            )
    page = _Page(0)
    listed: list[DraftDescriptor] = []
    for found in held_[given:]:
        item = _listed(found)
        if not page.takes(_bytes(item)):
            break
        listed.append(item)
    return DraftDescriptors(
        dataset=dataset,
        session=session.id,
        draft=session.draft,
        total=len(held_),
        descriptors=listed,
        next=listed[-1].descriptor if given + len(listed) < len(held_) else None,
    )


def _named_by(listed: Sequence[Descriptor], descriptor: str) -> NamedBy | None:
    """What of a draft's descriptors ``check_release`` refuses without ``descriptor``, every
    refusal counted and none built; ``None`` for one that no edit removes."""
    found = next(each for each in listed if each.id == descriptor)
    if found.kind in ("dataset", "table") or (found.kind == "column" and not found.fields.derived):
        return None
    rest = sorted((each for each in listed if each.id != descriptor), key=_place)
    # A path is ``/<position in the list>/...``.
    at = sorted({int(path.split("/")[1]) for path, *_ in checked(rest).records if path})
    return NamedBy(
        descriptors=[_listed(rest[index]) for index in at[:MAX_NAMED_BY]],
        more=len(at) > MAX_NAMED_BY,
    )


def _columns_of(listed: Sequence[Descriptor], table: str) -> list[TableColumn]:
    """A table's columns, in the order of the page's list (``_place``)."""
    columns = sorted((each for each in listed if each.kind == "column"), key=_place)
    split = [each.id.split(".", 1) for each in columns]
    return [TableColumn(name=name) for owner, name in split if owner == table]


def draft_descriptor(
    store: Store, dataset: str, draft: str, descriptor: str
) -> DraftDescriptorShown:
    """One descriptor of the open session's draft, which must be ``draft``: each of its members and
    its tombstones, by pointer in code-point order. Raises ``StoreRefused``: no session is open
    (``NO_SESSION``), it is at another draft (``CONFLICT``), the draft holds no such descriptor
    (``NOT_FOUND``), or the answer is too large (``LIMIT_EXCEEDED``)."""
    with store.pin() as pin:
        with store.lock:
            session = _open(store, dataset, draft)
            pin.manifest(session.draft)
        contents = _contents(store, session.draft)
        listed = store.descriptors(session.draft)
    stored = contents.descriptors.get(descriptor)
    if stored is None:
        raise StoreRefused(
            RefusalCode.NOT_FOUND,
            "The draft holds no descriptor of that id: it was removed in this session, or was "
            "never there",
        )
    kind = cast(ReleaseKind, stored["kind"])
    parts = _checked(descriptor, kind, stored)
    removed = {
        pointer: found
        for (owner, pointer), found in contents.tombstones.items()
        if owner == descriptor
    }
    answer = DraftDescriptorShown(
        dataset=dataset,
        session=session.id,
        draft=session.draft,
        descriptor=descriptor,
        kind=kind,
        named_by=_named_by(listed, descriptor),
        columns=_columns_of(listed, descriptor) if kind == "table" else None,
        fields=[
            DraftField(
                pointer=pointer,
                held=_side(parts.get(pointer)),
                tombstone=_kept_out(removed.get(pointer)),
            )
            for pointer in sorted(parts.keys() | removed.keys())
        ],
    )
    return _uncut(
        answer,
        f"The descriptor has more than {MAX_CHANGES_BYTES} bytes in JSON, and is never given in "
        "part; `aibi show <dataset> <descriptor> --release draft` prints it, but for its "
        "tombstones",
    )


__all__ = [
    "Change",
    "Contents",
    "Member",
    "Unlisted",
    "accept_preview",
    "compared",
    "disclosure_between",
    "draft_changes",
    "draft_descriptor",
    "draft_descriptors",
    "edits_preview",
    "members",
    "shown",
]
