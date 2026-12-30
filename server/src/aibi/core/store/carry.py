"""Carrying curation forward on re-import (SPEC §12.3, D239, D240, D241).

``carry_forward`` takes the latest release's descriptors and tombstones and what the importer
proposes now, and gives the descriptors to import, by descriptor id:

- tables and source columns exist exactly when the new import has them; one that is gone is
  removed, and so is every other descriptor the base had that names something no longer there,
  down the chain (a relationship whose column is gone, then its coverage; a derived column whose
  input is gone);
- what an operator set on a descriptor that both have, and that is about such a table or source
  column (``curated``: a key that names it; any field of a relationship, a coverage or an endpoint
  that does, which is one statement), ends with it: the importer's proposal is taken, or the field
  is removed, so that nothing said of one table stands on another. The re-import publishes that
  only where the request says so, at the id that is gone (D476);
- a descriptor the importer no longer proposes, and whose fields it had inferred, is removed,
  unless an operator set or confirmed something on it that hides, when it is kept whole (D482);
  one an operator added (no field of it inferred), a derived column among them, is carried as it is,
  unless it is about such a table or source column (a coverage is about both ends of its
  relationship);
- a descriptor new to the release is added as the importer proposes it, unless a tombstone is of
  it, when it stays removed; or it names a descriptor whose removal stands, when it is dropped,
  whatever the statuses of its fields;
- for a descriptor in both, the dataset's included, each field is compared by its inferences, as
  RFC 8785 bytes: the previous one is the base entry's ``inferred`` (present when the member is
  set, ``null`` included) or a field tombstone's, and the new one the importer's, or *absent*
  when it no longer sets the field. Equal, the base's value and entry are carried verbatim, and a
  tombstoned field stays absent. Different, what an operator set there is kept (``kept``) where
  it can hide anything (``curated.hides``, D482), and whatever it is where the new inference is
  absent: the value and the entry, whose ``inferred`` stays what it was when the value was set, so
  that the next re-import compares with that, not with this one; and of a ``source`` the members
  that they changed (``curated.followed``, ``recalled``). Any other field takes the
  importer's new proposal and entry, or is removed when the new inference is absent. A field with
  no previous inference that has a value is an operator's, and is carried; the importer's new
  inference is not written into it, so
  that an unchanged re-import changes nothing (D241). A field with no value and no previous
  inference takes the new proposal. One exception is by field (D451, D241): a narrowing
  field (``NARROWING_FIELDS``) whose base value is its narrowing value is kept, value and entry
  verbatim (its ``inferred`` the base's), when the importer's inference differs and its proposal
  is absent or another value (``kept``), so that only an operator's edit clears it. The
  dataset's ``packs`` is the base's, value and entry: which packs a dataset uses is the
  operator's, not the source's. ``provenance``, which has no curation entry (§5.1), is the new
  import's when it has one, else the base's, so that an operator's ``put`` of it survives an
  importer that sets none;
- a field tombstone of a descriptor new to the release (one the gate dropped from the base, say)
  keeps the field out of it, as for a descriptor in both, unless the descriptor does not hold
  without the field, when it returns.

What an operator set does not always hold with the new data. ``ends`` names what does not, a
descriptor's id or with a pointer: it ends, and the importer's is taken there, or nothing.
``keeping`` finds it, and the re-import publishes without it only where the request says so (D482).

A removal is an operator's word, as a value is: its tombstone is kept, whatever the importer infers
now, also when it infers nothing, or does not propose the descriptor (D240, D482). It goes where
what it is of is gone from the source, where the descriptor is added without the field's removal
(above), and where it ends. A tombstone holds, as an entry does, what was inferred when the removal
was made, which an edit that lifts it records in its entry (D245); of a field that hides nothing,
whose entry follows the importer, what is inferred now, so that the same files change nothing once
it is lifted.

A narrowing field is the exception (D451): its removal, and another value than its narrowing one,
are what shows, so they go where the inference differs or is absent, and the tombstone is consumed.
A narrowing value kept against the importer has the inference of the import that set it, and so has
the tombstone of its removal.

A carried value that no longer holds against the new descriptors (its model, or
``check_release``) is replaced by the new proposal when its status is ``proposed`` or
``imported_default``, since it is still a guess, unless it is a narrowing value the proposal
would clear (D451; no check names such a field today). A new proposal of the importer's (status
``proposed``) that does not hold against the carried curation is dropped, as at import: the field
alone when its descriptor holds without it, a descriptor new to the release included; else, in a
descriptor the base has, the field goes back to the base's value and entry; else the whole
descriptor, when it is new to the release or a guess of the base's that holds no asserted field,
with the descriptors that name it, unless one of those holds an asserted field. Anything else
refuses the re-import, naming the field (``CarryRefused``, paths ``/descriptors/<id>/…``): a
failing field of a table or source column new to the release that it cannot hold without, or that
the importer did not merely propose, say. A result that reads as a plain value a spelling both
the base and the importer read as no value (a missing code or an assumed token, ``""`` aside)
refuses the re-import too, at ``/descriptors/<column>/fields/assumed`` (D241, D450), whether a
carried field or a dropped proposal makes it one. The validation gate then runs on the result, in
import mode (D241).

Every change is reported (``Change``): a field that took a new proposal (``proposed``), was
removed (``removed``), returned from a tombstone (``returned``) or kept against the importer
(``kept``, D451; a re-import whose manifest is the latest's is refused ``NO_CHANGE`` all the
same, so nothing reports it then); a new proposal dropped
(``dropped``), whether the field went or went back to the base's; and a descriptor added
(``added``), removed (``removed``, the pointer ``""``), returned, gone (``gone``) or dropped.
Versions are the caller's (``writes.versions``, D243).
"""

from collections.abc import Mapping, Sequence, Set
from dataclasses import dataclass, replace
from typing import Literal, cast

from pydantic import JsonValue, TypeAdapter

from aibi.core.schema.descriptors import RELEASE_KINDS, Descriptor
from aibi.core.schema.jsonio import canonical, escape_token
from aibi.core.schema.loading import load_descriptor
from aibi.core.schema.output import TextSegment, text
from aibi.core.schema.refusals import Refusal, RefusalCode, finish_refusals
from aibi.core.schema.release import check_release
from aibi.core.store.curated import (
    ASSUMED,
    CODES,
    followed,
    hides,
    no_value,
    recalled,
    set_in,
)
from aibi.core.store.edits import curated_pointers, remove_field
from aibi.core.store.tombstones import Tombstone, ordered

Json = dict[str, JsonValue]
Happened = Literal["proposed", "removed", "returned", "added", "gone", "dropped", "kept"]
NARROWING_FIELDS: Mapping[tuple[str, str], JsonValue] = {
    ("table", "/fields/withhold_under_k"): True
}
"""The narrowing fields (D451), by descriptor kind and pointer, each with its narrowing value: a
value whose removal can widen what is disclosed. Once the base holds it, a re-import keeps it,
value and entry verbatim (``kept``), whatever the importer now infers, so that only an operator's
edit clears it (D239, D241's exception)."""
_ADAPTER: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)


@dataclass(frozen=True)
class Change:
    descriptor: str
    pointer: str
    """``""`` for a whole descriptor."""
    happened: Happened


@dataclass(frozen=True)
class Carried:
    descriptors: tuple[Descriptor, ...]
    """By id; their versions are the importer's until the caller sets them."""
    tombstones: tuple[Tombstone, ...]
    changes: tuple[Change, ...]


class CarryRefused(Exception):  # noqa: N818 - the spec's word
    def __init__(self, refusals: Sequence[Refusal], changes: Sequence[Change] = ()) -> None:
        super().__init__("; ".join(f"{refusal.code} at {refusal.path}" for refusal in refusals))
        self.refusals = tuple(finish_refusals(list(refusals)))
        self.changes = changes
        """What the carry had changed or kept when it was refused."""


def _tokens(written: str) -> list[str]:
    return [token.replace("~1", "/").replace("~0", "~") for token in written.split("/")[1:]]


def _field(descriptor: Json, written: str) -> tuple[bool, JsonValue]:
    tokens = _tokens(written)
    node: JsonValue = descriptor
    for token in tokens:
        if not isinstance(node, dict) or token not in node:
            return (False, None)
        node = node[token]
    return (True, node)


def _put(descriptor: Json, written: str, value: JsonValue) -> None:
    tokens = _tokens(written)
    node = descriptor
    for token in tokens[:-1]:
        node = cast(Json, node.setdefault(token, {}))
    node[tokens[-1]] = value


def _narrowed(before: Json, written: str, value: JsonValue, has: bool, proposal: JsonValue) -> bool:
    """Whether the base's ``value`` of the field at ``written`` is a narrowing field's narrowing
    value (``NARROWING_FIELDS``) that the importer's proposal would clear or change (absent, or
    another value), so that it is kept (D451)."""
    key = (cast(str, before.get("kind")), written)
    if key not in NARROWING_FIELDS:
        return False
    narrowing = NARROWING_FIELDS[key]
    return _same(value, narrowing) and not (has and _same(proposal, narrowing))


def _operators(kind: str, written: str) -> bool:
    """Whether what an operator set or removed there is theirs whatever is inferred (D482). It is
    not of the dataset (D472), nor of a narrowing field: a removal of that, or another value, shows
    what the importer now hides (D451)."""
    return kind != "dataset" and (kind, written) not in NARROWING_FIELDS


def _same(left: JsonValue, right: JsonValue) -> bool:
    return canonical(left) == canonical(right)


def _source(descriptor: Json) -> bool:
    """Whether a written descriptor is the source's: the dataset, a table or a source column."""
    kind = descriptor.get("kind")
    fields = cast(Json, descriptor.get("fields", {}))
    return kind in ("dataset", "table") or (kind == "column" and "derived" not in fields)


def _curation(descriptor: Json) -> dict[str, Json]:
    return cast(dict[str, Json], descriptor.get("curation", {}))


def _inferences(descriptor: Json) -> Json:
    """A descriptor's inferences, by pointer, as a descriptor tombstone holds them."""
    return {
        written: entry["inferred"]
        for written, entry in sorted(_curation(descriptor).items())
        if "inferred" in entry
    }


def with_inferences(descriptors: Sequence[Descriptor]) -> list[Descriptor]:
    """The importer's descriptors, each entry by an importer that has no ``inferred`` given its
    field's value as one: what an importer proposes is its inference (§5.1, D227), so that a
    pack's importer is carried forward as the core's is."""
    found: list[Descriptor] = []
    for descriptor in descriptors:
        missing = [
            written
            for written, entry in descriptor.curation.items()
            if entry.by.startswith("importer:") and "inferred" not in entry.model_fields_set
        ]
        if descriptor.kind not in RELEASE_KINDS or not missing:
            found.append(descriptor)
            continue
        dumped = cast(Json, descriptor.model_dump(mode="json"))
        for written in missing:
            _curation(dumped)[written]["inferred"] = _field(dumped, written)[1]
        found.append(_ADAPTER.validate_python(dumped))
    return found


class _Carrying:
    def __init__(
        self,
        base: Sequence[Descriptor],
        tombstones: Sequence[Tombstone],
        new: Sequence[Descriptor],
        left: Set[str],
        ends: Set[str],
    ) -> None:
        self.base = {descriptor.id: descriptor for descriptor in base}
        self.new = {descriptor.id: descriptor for descriptor in new}
        self.base_dumps: dict[str, Json] = {}
        self.new_dumps: dict[str, Json] = {}
        self.tombstones = {tombstone.key: tombstone for tombstone in tombstones}
        self.out: dict[str, Json] = {}
        self.carried: set[tuple[str, str]] = set()
        """Fields carried from the base, which a failing check may replace."""
        self.fresh: set[tuple[str, str]] = set()
        """Fields that took the importer's new proposal, which a failing check may drop."""
        self.reverted: set[tuple[str, str]] = set()
        """Fields a failing check sent back to the base's value and entry, as guesses of the
        base's that a failing check may drop."""
        self.added: set[str] = set()
        """Descriptors new to the release, as the importer proposes them."""
        self.arrived: dict[str, Json] = {}
        """Each descriptor new to the release as it arrived: the importer's proposal without the
        fields its tombstones keep out, before any check dropped a field of it."""
        self.dropped: set[str] = set()
        """Descriptors a failing check dropped, and new ones naming a descriptor whose removal
        stands."""
        self.lifted: dict[str, list[Tombstone]] = {}
        """Field tombstones of the importer's inference that a descriptor new to the release
        consumed only because it does not hold without their fields, which a drop puts back."""
        self.changes: dict[tuple[str, str], Happened] = {}
        self.left = left
        """What is left behind (``_left_behind``)."""
        self.ends = ends
        """What is set and cannot be kept (``keeping``): a descriptor's id, or with a pointer."""
        self.standing = {
            descriptor
            for descriptor, written in self.tombstones
            if written == "" and descriptor in self.new and descriptor not in self.base
            if not self.leaves(descriptor, "")
        }
        """Descriptors the importer proposes whose removal stands."""

    def dump(self, identifier: str, *, new: bool) -> Json:
        cache, source = (self.new_dumps, self.new) if new else (self.base_dumps, self.base)
        if identifier not in cache:
            cache[identifier] = cast(Json, source[identifier].model_dump(mode="json"))
        return cache[identifier]

    def run(self) -> None:
        for identifier in sorted(self.base.keys() | self.new.keys()):
            before, after = self.base.get(identifier), self.new.get(identifier)
            if identifier == "dataset" and before is not None and after is None:
                self.out[identifier] = self.dump(identifier, new=False)
            elif after is None:
                assert before is not None
                inferred = any("inferred" in e.model_fields_set for e in before.curation.values())
                if _source(self.dump(identifier, new=False)) or identifier in self.left:
                    self.changes[(identifier, "")] = "gone"
                elif self.leaves(identifier, "") or (inferred and not self.held(before)):
                    self.changes[(identifier, "")] = "removed"
                else:
                    self.out[identifier] = self.dump(identifier, new=False)
                    if inferred:
                        self.changes[(identifier, "")] = "kept"
            elif before is None:
                self.arrive(identifier)
            else:
                self.merge(identifier)

    def held(self, item: Descriptor) -> bool:
        """Whether an operator set anything on it that hides and does not end."""
        return any(
            entry.status == "asserted" and hides(item.kind, written)
            for written, entry in item.curation.items()
            if not self.leaves(item.id, written)
        )

    def stands(self, kind: str, tombstone: Tombstone, inferred: JsonValue) -> None:
        """A removal the importer proposes ``inferred`` over. Of a field that can hide something it
        holds what was inferred when it was made; of any other, and of one that a removed descriptor
        did not have, what is inferred now, as an entry would. That of a descriptor may hold more,
        of a field that is inferred no longer."""
        held, latest = tombstone.inferred, inferred
        if tombstone.pointer:
            latest = held if hides(kind, tombstone.pointer) else inferred
        elif isinstance(held, dict) and isinstance(inferred, dict):
            stay = {at for at in held if at not in inferred or hides(kind, at)}
            latest = {**inferred, **{at: held[at] for at in stay}}
            held = {at: held[at] for at in inferred if at in held}
        if not _same(held, inferred):
            self.tombstones[tombstone.key] = replace(tombstone, inferred=latest)
            self.changes[tombstone.key] = "kept"

    def arrive(self, identifier: str) -> None:
        new = self.dump(identifier, new=True)
        whole = self.tombstones.get((identifier, ""))
        if identifier in self.standing:
            assert whole is not None
            return self.stands(cast(str, new["kind"]), whole, _inferences(new))
        if whole is not None:
            del self.tombstones[whole.key]
        if _names(new.get("fields"), self.standing):
            self.dropped.add(identifier)
            self.changes[(identifier, "")] = "dropped"
            return
        self.out[identifier] = self.without_removed(identifier, new)
        self.arrived[identifier] = cast(Json, _copy(self.out[identifier]))
        self.added.add(identifier)
        if whole is not None:
            self.changes[(identifier, "")] = "returned"
        else:
            self.changes[(identifier, "")] = "added"

    def without_removed(self, identifier: str, new: Json) -> Json:
        """A descriptor new to the release without the fields whose tombstones stand; all of them
        consumed when it does not hold without those fields."""
        tombstones = [
            tombstone
            for (owner, written), tombstone in sorted(self.tombstones.items())
            if owner == identifier and written
        ]
        if not tombstones:
            return new
        found = cast(Json, _copy(new))
        standing: list[Tombstone] = []
        for tombstone in tombstones:
            has, proposal = _field(found, tombstone.pointer)
            if self.leaves(identifier, tombstone.pointer):
                continue
            entry = _curation(found).get(tombstone.pointer, {})
            same = has and _same(tombstone.inferred, entry.get("inferred", proposal))
            if not same and not _operators(cast(str, new["kind"]), tombstone.pointer):
                continue
            standing.append(tombstone)
            if has:
                remove_field(found, tombstone.pointer)
                del _curation(found)[tombstone.pointer]
        if standing and load_descriptor(canonical(found)).refusals:
            self.lifted[identifier] = standing
            found, standing = new, []
        for tombstone in tombstones:
            if tombstone in standing:
                has, proposal = _field(new, tombstone.pointer)
                if has:
                    entry = _curation(new).get(tombstone.pointer, {})
                    self.stands(cast(str, new["kind"]), tombstone, entry.get("inferred", proposal))
                continue
            del self.tombstones[tombstone.key]
            if _field(found, tombstone.pointer)[0]:
                self.changes[tombstone.key] = "returned"
        return found

    def merge(self, identifier: str) -> None:
        before, after = self.dump(identifier, new=False), self.dump(identifier, new=True)
        merged: Json = {
            key: value
            for key, value in before.items()
            if key not in ("label", "definition", "fields", "extensions", "curation", "provenance")
        }
        for provenanced in (after,) if self.leaves(identifier, "/provenance") else (after, before):
            if "provenance" in provenanced:
                merged["provenance"] = provenanced["provenance"]
                break
        if "provenance" in before and "provenance" not in merged:
            self.changes[(identifier, "/provenance")] = "removed"
        merged["fields"] = {}
        entries: dict[str, JsonValue] = {}
        tombstoned = {written for (owner, written) in self.tombstones if owner == identifier}
        pointers = set(curated_pointers(before)) | set(curated_pointers(after))
        for written in sorted(pointers | (tombstoned - {""})):
            chosen = self.field(identifier, written, before, after)
            if chosen is None:
                continue
            source, value, entry = chosen
            _put(merged, written, value)
            entries[written] = entry
            if source == "base":
                self.carried.add((identifier, written))
            elif cast(Json, entry).get("status") == "proposed":
                self.fresh.add((identifier, written))
        if not merged.get("extensions"):
            merged.pop("extensions", None)
        merged["curation"] = entries
        self.out[identifier] = merged

    def leaves(self, identifier: str, written: str) -> bool:
        """Whether what an operator set there is left behind, or cannot be kept."""
        return any(at in self.left or at in self.ends for at in (identifier, identifier + written))

    def field(
        self, identifier: str, written: str, before: Json, after: Json
    ) -> tuple[str, JsonValue, JsonValue] | None:
        """Where the field comes from (``base`` or ``new``), its value and its entry; ``None``
        when it has no value."""
        had, value = _field(before, written)
        entry = _curation(before).get(written)
        has, proposal = _field(after, written)
        proposed = _curation(after).get(written)
        tombstone = self.tombstones.get((identifier, written))
        if identifier == "dataset" and written == "/fields/packs":
            return ("base", value, cast(JsonValue, entry)) if had else None
        if self.leaves(identifier, written):
            removed = self.tombstones.pop((identifier, written), None)
            if has:
                happened: Happened = "proposed" if removed is None else "returned"
                self.changes[(identifier, written)] = happened
                return ("new", proposal, cast(JsonValue, proposed))
            if had:
                self.changes[(identifier, written)] = "removed"
            return None
        previous: tuple[JsonValue, bool] | None = None
        if had and entry is not None and "inferred" in entry:
            previous = (entry["inferred"], False)
        elif not had and tombstone is not None:
            previous = (tombstone.inferred, True)
        inferred: tuple[JsonValue] | None = None
        if has:
            inferred = (proposed["inferred"] if proposed and "inferred" in proposed else proposal,)
        if previous is None:
            if had:
                return ("base", value, cast(JsonValue, entry))
            if has:
                self.changes[(identifier, written)] = "proposed"
                return ("new", proposal, cast(JsonValue, proposed))
            return None
        inference, from_tombstone = previous
        if inferred is not None and _same(inference, inferred[0]):
            return None if from_tombstone else ("base", value, cast(JsonValue, entry))
        if not from_tombstone and _narrowed(before, written, value, has, proposal):
            self.changes[(identifier, written)] = "kept"
            return ("base", value, cast(JsonValue, entry))
        kind = cast(str, before["kind"])
        if from_tombstone and _operators(kind, written):
            if inferred is not None:
                self.stands(kind, cast(Tombstone, tombstone), inferred[0])
            return None
        said = entry is not None and entry["status"] == "asserted" and _operators(kind, written)
        if said and (inferred is None or hides(kind, written)):
            assert entry is not None
            now, kept, mine = dict(entry), value, False
            if inferred is not None:
                kept = followed(written, value, inference, inferred[0])
                now["inferred"] = recalled(written, value, inference, inferred[0])
                mine = not _same(now["inferred"], inferred[0])
            if inferred is None or not _same(kept, proposal):
                self.changes[(identifier, written)] = "kept"
            elif not _same(kept, value) and not mine:
                self.changes[(identifier, written)] = "proposed"
                return ("new", proposal, cast(JsonValue, proposed))
            return ("base", kept, cast(JsonValue, now))
        if from_tombstone:
            del self.tombstones[(identifier, written)]
            if not has:
                return None
        if has:
            self.changes[(identifier, written)] = "returned" if from_tombstone else "proposed"
            return ("new", proposal, cast(JsonValue, proposed))
        self.changes[(identifier, written)] = "removed"
        return None

    # --- Checks on what was carried --------------------------------------------------------------

    def replace(self, identifier: str, written: str) -> bool:
        """Replace a carried guess (``proposed`` or ``imported_default``) with the new proposal;
        whether it was one."""
        if (identifier, written) not in self.carried or identifier not in self.new:
            return False
        merged = self.out[identifier]
        entry = _curation(merged).get(written)
        if entry is None or entry.get("status") not in ("proposed", "imported_default"):
            return False
        after = self.dump(identifier, new=True)
        has, proposal = _field(after, written)
        if _narrowed(merged, written, _field(merged, written)[1], has, proposal):
            return False  # a narrowing value is never replaced by the importer (D451)
        self.carried.discard((identifier, written))
        remove_field(merged, written)
        del _curation(merged)[written]
        if has:
            _put(merged, written, proposal)
            _curation(merged)[written] = _curation(after)[written]
            self.changes[(identifier, written)] = "proposed"
            if _curation(after)[written].get("status") == "proposed":
                self.fresh.add((identifier, written))
        else:
            self.changes[(identifier, written)] = "removed"
        return True

    def drop(self, identifier: str, written: str | None) -> bool:
        """Drop a new proposal of the importer's that fails a check (D241); whether it was one.

        The proposal is a field that took the importer's proposal (``proposed``), a guess of the
        base's that such a field went back to, or a whole descriptor new to the release whose
        failing field is proposed. A field is dropped alone when its descriptor holds without it,
        a new descriptor's included; otherwise a field that took the importer's proposal goes back
        to the base's value and entry, when the base has one; otherwise the whole descriptor is
        dropped, unless it is the source's or a descriptor of the base's that holds a value someone
        asserted."""
        found = self.out.get(identifier)
        if found is None or written is None:
            return False
        key = (identifier, written)
        if _curation(found).get(written, {}).get("status") != "proposed":
            return False
        added = identifier in self.added
        if not added and key not in self.fresh and key not in self.reverted:
            return False
        without = cast(Json, _copy(found))
        remove_field(without, written)
        del _curation(without)[written]
        if not load_descriptor(canonical(without)).refusals:
            self.fresh.discard(key)
            self.reverted.discard(key)
            self.out[identifier] = without
            self.changes[key] = "dropped"
            return True
        if not added and key in self.fresh and self.revert(identifier, written):
            return True
        asserted = any(entry.get("status") == "asserted" for entry in _curation(found).values())
        if _source(found) or (asserted and not added):
            return False
        self.discard(identifier)
        return True

    def revert(self, identifier: str, written: str) -> bool:
        """Send a field that took the importer's failing proposal back to the base's value and
        entry; whether the base has one that is not left behind."""
        had, value = _field(self.dump(identifier, new=False), written)
        if not had or self.leaves(identifier, written):
            return False
        merged = self.out[identifier]
        _put(merged, written, value)
        _curation(merged)[written] = _curation(self.dump(identifier, new=False))[written]
        self.fresh.discard((identifier, written))
        self.reverted.add((identifier, written))
        self.changes[(identifier, written)] = "dropped"
        return True

    def discard(self, identifier: str) -> None:
        """Drop a whole descriptor, which is then reported as that alone. A descriptor tombstone
        it returned from is not put back, since its inferences differ from the import's (D240);
        field tombstones of the import's inference that it consumed only to hold are."""
        del self.out[identifier]
        for tombstone in self.lifted.pop(identifier, ()):
            self.tombstones[tombstone.key] = tombstone
        self.dropped.add(identifier)
        for key in [key for key in self.changes if key[0] == identifier]:
            del self.changes[key]
        self.changes[(identifier, "")] = "dropped"

    def gone(self, identifier: str) -> bool:
        """Remove a descriptor that names one a failing check dropped, unless it holds an asserted
        field, or a carried descriptor the new import does not have that names something gone;
        whether it was one."""
        found = self.out.get(identifier)
        if found is None or _source(found):
            return False
        if _names(found.get("fields"), self.dropped):
            if any(entry.get("status") == "asserted" for entry in _curation(found).values()):
                return False
            self.discard(identifier)
            return True
        if identifier in self.new:
            return False
        del self.out[identifier]
        self.changes[(identifier, "")] = "gone"
        return True

    def descriptors(self) -> tuple[list[Descriptor], list[Refusal]]:
        found: list[Descriptor] = []
        refusals: list[Refusal] = []
        for identifier, written in sorted(self.out.items()):
            known = self._known(identifier, written)
            if known is not None:
                found.append(known)
                continue
            loaded = load_descriptor(canonical(written))
            prefix = f"/{escape_token(identifier)}"
            refusals.extend(
                refusal.model_copy(update={"path": prefix + (refusal.path or "")})
                for refusal in loaded.refusals
            )
            if loaded.descriptor is not None:
                found.append(loaded.descriptor)
        return found, refusals

    def _known(self, identifier: str, written: Json) -> Descriptor | None:
        """The base's or the importer's descriptor, when ``written`` is it."""
        for dumps, source in ((self.base_dumps, self.base), (self.new_dumps, self.new)):
            if identifier in source:
                dumped = dumps.get(identifier)
                if dumped is written or (
                    dumped is not None and canonical(dumped) == canonical(written)
                ):
                    return source[identifier]
        return None

    def settle(self) -> list[Descriptor]:
        """The carried descriptors, once every carried guess that fails a check is replaced and
        every descriptor that names something gone is removed; raises ``CarryRefused``."""
        while True:
            found, refusals = self.descriptors()
            ids: list[str] | None = None
            if not refusals:
                ids = [descriptor.id for descriptor in found]
                refusals = check_release(found)
                if not refusals:
                    return found
            resolved = [self.resolve(refusal, by_position=ids) for refusal in refusals]
            if not any(resolved):
                shown = refusals if ids is None else [_by_id(refusal, ids) for refusal in refusals]
                raise CarryRefused(
                    [_rooted(self.answerable(refusal)) for refusal in shown], self.changed()
                )

    def answerable(self, refusal: Refusal) -> Refusal:
        """The refusal, by its descriptor's id, of a field that the base holds, with the way on."""
        identifier, *rest = _tokens(refusal.path or "") or [""]
        written = _pointer_of(rest)
        if written is None or (identifier, written) not in self.carried:
            return refusal
        return refusal.model_copy(update={"message": [*refusal.message, WAY_ON]})

    def resolve(self, refusal: Refusal, *, by_position: Sequence[str] | None) -> bool:
        tokens = _tokens(refusal.path or "")
        if not tokens:
            return False
        head = tokens[0]
        if by_position is not None:
            if not head.isdigit() or int(head) >= len(by_position):
                return False
            identifier = by_position[int(head)]
        else:
            identifier = head
        rest = tokens[1:]
        written = _pointer_of(rest)
        if written is not None and self.replace(identifier, written):
            return True
        if refusal.code == RefusalCode.UNKNOWN_DESCRIPTOR and self.gone(identifier):
            return True
        return self.drop(identifier, written)

    def no_value_kept(self) -> None:
        """Refuse a merge that makes a plain value of a spelling the stored release and the
        importer both read as no value (D241, D450); raises ``CarryRefused``.

        A column reads as no plain value its missing codes and its assumption's tokens (``""``
        reads as empty either way, so it is never one). For each column of the settled result, the
        spellings both the base (``owned``'s, which differs from the stored release only in what no
        column holds) and the importer read so, which the merge reads as plain values, are refused
        at ``/fields/assumed``, by their count alone: for a column new to the release, the base's
        reading is the importer's proposal as it arrived, so that a proposal a check dropped is
        refused here as a first import of it is."""
        refusals: list[Refusal] = []
        for identifier, written in sorted(self.out.items()):
            if identifier not in self.new:
                continue
            new = _no_value(self.dump(identifier, new=True))
            if identifier in self.base:
                stored = _no_value(self.dump(identifier, new=False))
            else:
                stored = _no_value(self.arrived.get(identifier))
            made = (stored & new) - _no_value(written) - {""}
            if made:
                refusals.append(
                    Refusal(
                        code=RefusalCode.INVALID_VALUE,
                        path=f"/descriptors/{escape_token(identifier)}/fields/assumed",
                        message=[_made_values(len(made))],
                    )
                )
        if refusals:
            raise CarryRefused(refusals, self.changed())

    def changed(self) -> tuple[Change, ...]:
        return tuple(
            Change(identifier, written, happened)
            for (identifier, written), happened in sorted(self.changes.items())
        )

    def result(self, descriptors: Sequence[Descriptor]) -> Carried:
        kept = [
            tombstone
            for tombstone in self.tombstones.values()
            if not self.leaves(*tombstone.key)
            and (tombstone.pointer != "" or tombstone.descriptor not in self.out)
        ]
        return Carried(tuple(descriptors), ordered(kept), self.changed())


WAY_ON = text(
    ". The latest release holds this. To go on, change or remove it there in a curation session, "
    "and re-import once that is published"
)


def _no_value(written: Json | None) -> set[str]:
    """The spellings a written column reads as no plain value: its missing codes and its
    assumption's tokens (D450); none for another descriptor, or none."""
    if written is None or written.get("kind") != "column":
        return set()
    return {
        token for each in (CODES, ASSUMED) for token in no_value(each, _field(written, each)[1])
    }


def _made_values(count: int) -> TextSegment:
    return text(
        f"The merge would read as plain values {count} of the spellings that the stored release "
        "(for a column new to it, the importer's proposal as it arrived) and the importer both "
        "read as no value (missing codes, or tokens of an assumption the release or the importer "
        "declared). To proceed, keep each a missing code or an assumed token: where the stored "
        "release holds the column, in one session on it, move the spellings into the other field "
        "(from the missing codes into the assumption's tokens, or from the tokens into the "
        "missing codes), or remove the operator's assumption, then re-import; asserting them "
        "again in a field the importer infers does not hold, since its change replaces them "
        "(D241). Where the importer's own proposed assumption fails a check, as for a column new "
        "to the release, change the curation it fails against, or the source or the pack (D450)"
    )


def _copy(value: JsonValue) -> JsonValue:
    if isinstance(value, dict):
        return {key: _copy(member) for key, member in value.items()}
    if isinstance(value, list):
        return [_copy(item) for item in value]
    return value


def _names(value: JsonValue, identifiers: set[str]) -> bool:
    """Whether a value names one of ``identifiers``, anywhere in it."""
    if isinstance(value, str):
        return value in identifiers
    if isinstance(value, list):
        return any(_names(item, identifiers) for item in value)
    if isinstance(value, dict):
        return any(_names(item, identifiers) for item in value.values())
    return False


def _pointer_of(tokens: Sequence[str]) -> str | None:
    """The curated field a path inside a descriptor is in, if any."""
    if not tokens:
        return None
    if tokens[0] in ("label", "definition"):
        return "/" + tokens[0]
    if tokens[0] == "fields" and len(tokens) > 1:
        return "/fields/" + escape_token(tokens[1])
    if tokens[0] == "extensions" and len(tokens) > 2:
        return f"/extensions/{escape_token(tokens[1])}/{escape_token(tokens[2])}"
    if tokens[0] == "curation" and len(tokens) > 1:
        return tokens[1]
    return None


def _by_id(refusal: Refusal, ids: Sequence[str]) -> Refusal:
    tokens = (refusal.path or "").split("/")
    if len(tokens) > 1 and tokens[1].isdigit() and int(tokens[1]) < len(ids):
        tokens[1] = escape_token(ids[int(tokens[1])])
        return refusal.model_copy(update={"path": "/".join(tokens)})
    return refusal


def _rooted(refusal: Refusal) -> Refusal:
    if refusal.path is None:
        return refusal
    return refusal.model_copy(update={"path": "/descriptors" + refusal.path})


def _left_behind(
    base: Sequence[Descriptor], tombstones: Sequence[Tombstone], new: Sequence[Descriptor]
) -> set[str]:
    """What an operator set about a table or a source column that the source has no more: each a
    descriptor's id, with the pointer of the field where it is one field."""
    there = {descriptor.id for descriptor in new}
    gone = {
        descriptor.id
        for descriptor in base
        if descriptor.id not in there and _source(cast(Json, descriptor.model_dump(mode="json")))
    }
    return {each.at for each in set_in(base, tombstones, new) if each.about & gone}


def carry_forward(
    base: Sequence[Descriptor],
    tombstones: Sequence[Tombstone],
    new: Sequence[Descriptor],
    ends: Set[str] = frozenset(),
) -> Carried:
    """The descriptors a re-import writes, from the latest release's ``base`` and ``tombstones``
    and the importer's ``new`` descriptors (D239). ``ends`` is what is set and the new data does
    not allow (``keeping``, D482): the importer's is taken there. Raises ``CarryRefused``."""
    carrying = _Carrying(base, tombstones, new, _left_behind(base, tombstones, new), ends)
    carrying.run()
    settled = carrying.settle()
    carrying.no_value_kept()
    return carrying.result(settled)


__all__ = [
    "WAY_ON",
    "Carried",
    "CarryRefused",
    "Change",
    "Happened",
    "carry_forward",
    "with_inferences",
]
