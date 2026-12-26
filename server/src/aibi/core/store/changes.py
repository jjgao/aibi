"""What a curation session's draft changes against its base (SPEC §11.2, §12.3, D463).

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

**A page** (``draft_changes``) holds items from a position on: the changes, then the proposals the
session accepted and the draft still holds, which a publish marks accepted (D248). It has at most
``MAX_CHANGES_ITEMS`` items and ``MAX_CHANGES_BYTES`` of them in JSON, the first page's table ids
counted, and one item at least; ``next`` gives where the following page starts. A change larger
than that alone (an importer's descriptor can be: an edit's is within ``descriptor_bytes``) is
sent without its values, with its size. The proposals are replayed only by a page that reaches
them; one that is full at the last change gives ``next`` where the session has any decision, so
the last page may be empty.

**The state** (``proposals.session_state``) is on every page and in ``next``: it names the session,
its draft, the proposals decided in it that are open still and the erasures' redactions that wait,
since the draft's bytes alone do not say which proposals are accepted (edited away and back, they
are the same; a redaction rewrites what a proposal proposes). A page after the first
is asked for at the state of the page before, and refused (``CONFLICT``) at another, so no two pages
are of two states; a publish and a discard take the same state (``sessions``).

The session's row, its state, both manifests, which are pinned, and the session's decisions are
read under the store's lock; everything else is read and compared outside it. A proposal is read as
open, so once they are replayed the session must still be at that state, or the page is refused: a
publish, a rejection or an erasure's redaction in between would have left some out. It writes
nothing and shows neither the session's handle nor its hash.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from json import dumps, loads
from typing import Literal, cast

from pydantic import JsonValue

from aibi.core.schema.jsonio import canonical, escape_token
from aibi.core.schema.limits import MAX_CHANGES_BYTES, MAX_CHANGES_ITEMS
from aibi.core.schema.operator import (
    DraftAccepted,
    DraftChange,
    DraftChanges,
    DraftEntry,
    DraftNext,
    DraftSide,
    DraftTombstone,
    DraftValue,
)
from aibi.core.schema.output import Output
from aibi.core.schema.refusals import RefusalCode
from aibi.core.store import statistics
from aibi.core.store.appdb import Session
from aibi.core.store.build import read_report
from aibi.core.store.manifest import Manifest
from aibi.core.store.proposals import check_state, held, session_state
from aibi.core.store.store import Store, StoreRefused
from aibi.core.store.tombstones import Tombstone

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
    return left.version == right.version and _same(left.inferred, right.inferred)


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


# --- A page ---------------------------------------------------------------------------------------


def _contents(store: Store, release: str) -> Contents:
    stored = cast(list[Json], loads(store.blobs.read(store.manifest(release).descriptors)))
    descriptors = {cast(str, descriptor["id"]): descriptor for descriptor in stored}
    return Contents(descriptors, {found.key: found for found in store.tombstones(release)})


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
    return DraftTombstone(inferred=DraftValue(value=tombstone.inferred), version=tombstone.version)


def _ids(tables: list[str]) -> int:
    return len(canonical([*tables]))


def _bytes(item: Output) -> int:
    return len(item.model_dump_json().encode("utf-8"))


def shown(change: Change) -> tuple[DraftChange, int]:
    """A change as the answer gives it, and its size; without its values where it is larger than
    a page by itself."""
    named = {
        "descriptor": change.descriptor,
        "pointer": change.pointer,
        "kind": change.kind,
        "happened": change.happened,
    }
    item = DraftChange.model_validate(
        {
            **named,
            "before": _side(change.before),
            "after": _side(change.after),
            "tombstone_before": _kept_out(change.tombstone_before),
            "tombstone_after": _kept_out(change.tombstone_after),
        }
    )
    size = _bytes(item)
    if size > MAX_CHANGES_BYTES:
        item = DraftChange.model_validate({**named, "too_large": size})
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
        changes = compared(_contents(store, session.base), _contents(store, session.draft))
        flags = _flags(store, base, after)
        described = (base.descriptors, base.tombstones) != (after.descriptors, after.tombstones)
        if not changes and (described or (session.base != session.draft and not flags.any())):
            raise Unlisted
        given = start or 0
        first = start is None
        page = _Page(_ids(flags.cells) + _ids(flags.statistics) if first else 0)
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
        report=flags.report,
        other=flags.other,
        accepted=accepted,
        next=DraftNext(state=now, start=given) if more else None,
    )


__all__ = [
    "Change",
    "Contents",
    "Member",
    "Unlisted",
    "compared",
    "draft_changes",
    "members",
    "shown",
]
