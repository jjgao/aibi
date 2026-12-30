"""What an operator set on a table or a column that is there still, at a re-import (SPEC §12.3,
D482).

Everything that is set and hides (``curated.ALIKE`` lists the rest) is in the new release as well,
or the re-import asks. A setting is **moved** where the importer infers something else there now
than when it was set, confirmed or removed, and what is set is not what it infers now. The entry,
and the tombstone of a removal, hold what was inferred then (``carry``), however many files are
read meanwhile. What is moved is asked for, whatever its field, and whether or not anything more
would be shown: what a reader gets of a release depends on the type, the key, the relationships,
the tokens and what a pack reads, and a rule that says which of these a field decides is wrong
wherever it leaves one out. What is not moved is the operator's own, in view when they set it.

There are two answers for each field. **Kept**, it is applied to the new data, and what the importer
infers now is recorded with it, so that it isn't asked for while that is inferred. A keep holds
only for the source that was asked about, by ``read_digest``. **Given up**, it ends, and the
importer's is taken there, or nothing.

What the new data does not allow **ends** as well, kept or not, and can only be given up:
``blamed`` finds it, from why a release was refused: the field that a refusal names, where
something set stands there; else whatever is set on the descriptor and is not what the importer
infers as well. A relationship ends whole, since each of its fields is a part of one statement, and
so does what the importer proposes no more.

``lost`` decides, and by no cause: it compares what is set in the release that is replaced with the
one that was built. So what ends in a way that nobody thought of is asked for too. What is about a
table or a column that is gone is ``moves``'s to ask for (D476), and a table's
``withhold_under_k`` is ``protection``'s (D472).
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from typing import cast

from pydantic import JsonValue

from aibi.core.schema.descriptors import ColumnDescriptor, Descriptor, TableDescriptor
from aibi.core.schema.digests import hashed
from aibi.core.schema.jsonio import canonical, escape_token, unescape_token
from aibi.core.schema.operator import ALL, GivesUp
from aibi.core.schema.output import Segment, data, text
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.carry import WAY_ON, Change
from aibi.core.store.curated import FLAG, KINDS, Set, followed, hides, recalled, set_in
from aibi.core.store.manifest import Manifest
from aibi.core.store.statistics import identifiers
from aibi.core.store.tombstones import Tombstone

Settled = Mapping[str, Collection[str]]
"""What an answer gives: by the id, the pointers of its fields, or ``ALL``."""
Reason = Sequence[Segment]
_OUTSIDE = (RefusalCode.PACK_FAILED, RefusalCode.LIMIT_EXCEEDED)
"""The refusals that nothing which is set is to blame for: a pack's fault, and a bound."""
_LISTED = 5


def _value(item: Descriptor, pointer: str) -> JsonValue:
    """The value at a curated field's pointer; ``None`` where there is none."""
    found = cast(JsonValue, item.model_dump(mode="json"))
    for token in pointer.split("/")[1:]:
        if not isinstance(found, dict):
            return None
        found = found.get(unescape_token(token))
    return found


def _infers(item: Descriptor | None, pointer: str) -> tuple[JsonValue] | None:
    """What an importer infers there; ``None`` where it infers nothing."""
    entry = None if item is None else item.curation.get(pointer)
    if item is None or entry is None:
        return None
    return (entry.inferred if "inferred" in entry.model_fields_set else _value(item, pointer),)


def _other(left: tuple[JsonValue] | None, right: tuple[JsonValue] | None) -> bool:
    if left is None or right is None:
        return left is not right
    return canonical(left[0]) != canonical(right[0])


def _dataset(at: str) -> bool:
    """Whether a place is on the dataset, whose settings are D472's."""
    return at.partition("/")[0] == "dataset"


def read_digest(built: Manifest, imported: Sequence[Descriptor]) -> str:
    """The digest of a source as it was read: its raw snapshots' digests, which the release holds
    too, and which version of which importer read them. It is of no cell's value alone."""
    by: set[JsonValue] = {entry.by for item in imported for entry in item.curation.values()}
    sources: list[JsonValue] = [[each.name, each.kind, each.hash] for each in built.sources]
    return f"sha256:{hashed([sorted(by, key=str), sources])}"


class Settings:
    """What is set in the release that a re-import replaces, by its place, and what of it ends:
    what is moved, but what ``keeps`` has, and what was refused."""

    def __init__(
        self,
        before: Sequence[Descriptor],
        tombstones: Sequence[Tombstone],
        imported: Sequence[Descriptor],
        owned: Collection[str] = (),
        keeps: Settled | None = None,
    ) -> None:
        self.before = {item.id: item for item in before}
        self.imported = {item.id: item for item in imported}
        self.removed = {each.key: each.inferred for each in tombstones}
        gone = {
            item.id
            for item in before
            if isinstance(item, TableDescriptor | ColumnDescriptor)
            and not (isinstance(item, ColumnDescriptor) and item.fields.derived is not None)
            and item.id not in self.imported
        }
        self.set = {
            each.at: each
            for each in set_in(before, tombstones, imported)
            if each.hides and not each.at.endswith(FLAG) and not each.about & gone
            if not _dataset(each.at)
        }
        self.owned = owned
        """The fields that are the importer's own, whatever is set there (D401)."""
        self.moved = {self._whole(at) for at, each in self.set.items() if self._moves(each)}
        given = keeps or {}
        self.kept = {
            at
            for at in self.moved - {*owned}
            if (parts := at.partition("/"))[2] in {each[1:] for each in given.get(parts[0], ())}
            or ALL in given.get(parts[0], ())
        }
        self.stale = False
        """Whether what the request keeps is of another source, and so was left out."""
        self.refused: dict[str, Reason] = {}
        """What the new data does not allow, a descriptor's id or with a pointer, and why."""

    @property
    def ends(self) -> set[str]:
        return (self.moved - self.kept) | self.refused.keys()

    def _of(self, identifier: str) -> list[Set]:
        return [each for at, each in self.set.items() if at.partition("/")[0] == identifier]

    # --- What is moved ---------------------------------------------------------------------------

    def _moves(self, each: Set) -> bool:
        """Whether the importer infers something else there now than when it was set or removed,
        and what is set is not what it infers now."""
        identifier, slash, rest = each.at.partition("/")
        pointer = slash + rest
        was, now = self.before.get(identifier), self.imported.get(identifier)
        if each.removed:
            held = self.removed[(identifier, pointer)]
            if pointer:
                says = _infers(now, pointer)
                return (
                    now is not None
                    and says is not None
                    and hides(now.kind, pointer)
                    and _other((held,), says)
                )
            whole = held if isinstance(held, dict) else {}
            return now is not None and any(
                _other((whole[at],) if at in whole else None, _infers(now, at))
                for at in {*whole, *now.curation}
                if hides(now.kind, at)
            )
        assert was is not None
        if not pointer:
            # No importer inferred it when it was set.
            return now is not None and any(
                _other((_value(was, at),) if at in was.curation else None, _infers(now, at))
                for at in {*was.curation, *now.curation}
                if hides(was.kind, at)
            )
        if now is None:
            return True
        had, says, value = was.curation[pointer], _infers(now, pointer), _value(was, pointer)
        before = (had.inferred,) if "inferred" in had.model_fields_set else None
        if before is not None and says is not None:
            value, before = (
                followed(pointer, value, before[0], says[0]),
                (recalled(pointer, value, before[0], says[0]),),
            )
        return _other(before, says) and _other((value,), says)

    def _whole(self, at: str) -> str:
        """A relationship ends or is kept whole, and so is what the importer does not propose."""
        identifier = at.partition("/")[0]
        whole = identifier not in self.imported or _kind(identifier) == "relationship"
        return identifier if whole else at

    def over(
        self, before: Sequence[Descriptor], tombstones: Sequence[Tombstone]
    ) -> tuple[list[Descriptor], list[Tombstone]]:
        """What the release that is replaced has, with what the importer infers now recorded at
        what is kept, over which ``carry`` then keeps it as it does over an inference that is the
        same; where it infers nothing now, what is kept is the operator's own from here on. What is
        kept whole gets no field besides: one that it infers now and that is not there is removed
        from it."""
        return (
            [self._recorded(item) for item in before],
            [
                *(
                    replace(each, inferred=self._now(each))
                    if {each.descriptor, each.descriptor + each.pointer} & self.kept
                    else each
                    for each in tombstones
                ),
                *(
                    Tombstone(
                        item.id,
                        at,
                        cast(tuple[JsonValue], _infers(now, at))[0],
                        cast(int, item.version),
                    )
                    for item in before
                    if item.id in self.kept and (now := self.imported.get(item.id)) is not None
                    for at in sorted(now.curation.keys() - item.curation.keys())
                    if (item.id, at) not in self.removed
                ),
            ],
        )

    def _now(self, each: Tombstone) -> JsonValue:
        now = self.imported.get(each.descriptor)
        if now is None or each.pointer:
            return (_infers(now, each.pointer) or (each.inferred,))[0]
        return {at: cast(tuple[JsonValue], _infers(now, at))[0] for at in sorted(now.curation)}

    def _recorded(self, item: Descriptor) -> Descriptor:
        whole = item.id in self.kept
        places = [each for each in item.curation if whole or item.id + each in self.kept]
        if not places:
            return item
        written = cast(dict[str, JsonValue], item.model_dump(mode="json"))
        entries = cast(dict[str, dict[str, JsonValue]], written["curation"])
        for pointer in places:
            says, had = _infers(self.imported.get(item.id), pointer), entries[pointer]
            if says is None:
                had.pop("inferred", None)
                continue
            if pointer == "/fields/source" and "inferred" in had:
                fields = cast(dict[str, JsonValue], written["fields"])
                fields["source"] = followed(pointer, fields["source"], had["inferred"], says[0])
            had["inferred"] = says[0]
        return type(item).model_validate(written)

    def reported(self) -> list[Change]:
        """The changes that say what was kept, as the request asks."""
        return [
            Change(identifier, slash + rest, "kept")
            for at in sorted(self.kept)
            for identifier, slash, rest in [at.partition("/")]
        ]

    # --- What was refused ----------------------------------------------------------------------

    def blamed(self, refusals: Sequence[Refusal], *, pack: bool = False) -> bool:
        """End what a release was refused for; whether there is any. Of a ``pack``'s check only
        what was kept as the request asks can be blamed: that a pack is not installed, say, ends
        nothing else."""
        found: dict[str, Reason] = {}
        for refusal in refusals:
            tokens = (refusal.path or "").split("/")[2:]
            if not tokens:
                continue
            identifier, written = unescape_token(tokens[0]), "/" + "/".join(tokens[1:])
            here = self._of(identifier)
            if pack:
                here = [each for each in here if {each.at, identifier} & self.kept]
            if self._whole(identifier + written) == identifier:
                at = [identifier] if here else []
            else:
                here = [each for each in here if each.at not in self.ends]
                at = [each.at for each in here if self._is_at(each.at, identifier + written)]
                at = at or [each.at for each in here if not self._agrees(each)]
                at = at or [each.at for each in here]
            found |= {each: _words(refusal) for each in at if each not in self.ends | found.keys()}
        self.refused |= found
        return bool(found)

    def without(self, refusal: Refusal, *, every: bool = False) -> bool:
        """End all that was kept as the request asks, and, with ``every``, all else that is set and
        is not what the importer infers; whether there is any."""
        found = {*self.kept}
        if every:
            found |= {self._whole(at) for at, each in self.set.items() if not self._agrees(each)}
        found -= self.ends
        self.refused |= dict.fromkeys(sorted(found), _words(refusal))
        return bool(found)

    def _agrees(self, each: Set) -> bool:
        """Whether the importer's reading has the same value there, so that nothing fails by it."""
        identifier, slash, rest = each.at.partition("/")
        was, says = (
            self.before.get(identifier),
            _infers(self.imported.get(identifier), slash + rest),
        )
        if each.removed or not slash or was is None:
            return False
        return not _other((_value(was, slash + rest),), says)

    @staticmethod
    def _is_at(at: str, path: str) -> bool:
        return path == at or path.startswith(at + "/")

    # --- What is asked for -----------------------------------------------------------------------

    def lost(
        self, built: Sequence[Descriptor], tombstones: Sequence[Tombstone]
    ) -> dict[str, list[Set]]:
        """What is set, by the descriptor it is on, and is not in the release that was built. What
        was kept, and went with something else that ended, cannot be kept."""
        after = {item.id: item for item in built}
        removed = {each.key for each in tombstones}
        found: dict[str, list[Set]] = {}
        for at, each in self.set.items():
            identifier, slash, rest = at.partition("/")
            pointer = slash + rest
            was, now = self.before.get(identifier), after.get(identifier)
            if each.removed:
                stands = (identifier, pointer) in removed
            else:
                assert was is not None
                stands = now is not None and self._stands(was, now, pointer)
            if not stands:
                found.setdefault(identifier, []).append(each)
                if (whole := self._whole(at)) in self.kept:
                    self.refused.setdefault(whole, _RESTS)
        return found

    def _stands(self, was: Descriptor, now: Descriptor, pointer: str) -> bool:
        if not pointer:
            return all(self._stands(was, now, each) for each in was.curation)
        value = _value(was, pointer)
        says, entry = _infers(self.imported.get(was.id), pointer), was.curation.get(pointer)
        if says is not None and entry is not None and "inferred" in entry.model_fields_set:
            value = followed(pointer, value, entry.inferred, says[0])
            if pointer == "/fields/source":
                return canonical(value) == canonical(_value(now, pointer))
        had, has = was.curation.get(pointer), now.curation.get(pointer)
        settled = had is not None and has is not None and had.status == has.status
        return settled and canonical(value) == canonical(_value(now, pointer))

    def reason(self, each: Set) -> Reason:
        found = self.refused.get(each.at) or self.refused.get(each.at.partition("/")[0])
        return found or (_OWNED if each.at in self.owned else _RESTS)

    def open(self, each: Set) -> bool:
        """Whether what ends is moved alone, so that it can be kept."""
        at = self._whole(each.at)
        refused = {at, at.partition("/")[0]} & self.refused.keys()
        return at in self.moved and not refused and each.at not in self.owned

    def keepable(self, identifier: str) -> list[str]:
        """The pointers of what can be kept of what is on a descriptor, or ``ALL``."""
        found = [self._whole(each.at) for each in self._of(identifier) if self.open(each)]
        return sorted({at.removeprefix(identifier) or ALL for at in found})

    def moves(self, each: Set) -> Reason:
        """What a field was set to, and what the importer infers there now: by name of what is no
        cell's, a type or the columns of a key, and of anything else only whether it infers any."""
        identifier, slash, rest = each.at.partition("/")
        pointer = slash + rest
        if self._whole(each.at) == identifier:
            now = self.imported.get(identifier)
            return (
                text("the importer says otherwise now" if now else "the importer has none now"),
            )
        says = _infers(self.imported.get(identifier), pointer)
        named = pointer in _NAMED
        mine: Reason = (text("removed"),) if each.removed else ()
        if named and not each.removed:
            mine = (text("set to "), data(_plain(_value(self.before[identifier], pointer))))
        if says is None:
            theirs: Reason = (text("the importer infers nothing there now"),)
        elif named:
            theirs = (text("the importer infers "), data(_plain(says[0])), text(" now"))
        else:
            theirs = (text("the importer infers something else there now"),)
        return (*mine, *([text(", and ")] if mine else ()), *theirs)


def asked(
    settings: Settings,
    lost: Mapping[str, Sequence[Set]],
    built: Sequence[Descriptor],
    given: Settled,
    release: str,
    read: str,
) -> list[Refusal]:
    """The refusals of a re-import that loses what is set and does not say so in ``given``, which
    has the fields by the id; ``release`` is the manifest of the release that they are of, and
    ``read`` the digest of the source (``read_digest``). An id of which more ends than ``given``
    has is asked for again, with all that ends and all that can be kept, what the request keeps
    already among it: what is named of an id is the whole answer for it."""
    was, now = identifiers(settings.before.values()), identifiers(built)
    bared = {
        f"{table}.{column}"
        for table, columns in was.items()
        for column in columns - now.get(table, set())
    }
    found: list[Refusal] = []
    for identifier, ended in sorted(lost.items()):
        ending = _ending(settings, identifier, ended)
        if ALL in (said := given.get(identifier, ())) or {*ending} <= {*said}:
            continue
        kept = settings.keepable(identifier)
        ways = [text(KEEPS), *map(data, kept), text(READ), data(read)] if kept else []
        found.append(
            Refusal(
                code=RefusalCode.CURATION_MOVED,
                path=f"/descriptors/{identifier}",
                message=_message(settings, identifier, ended, bared, release),
                alternatives=[*ways, text(SETTINGS), *map(data, ending)],
            )
        )
    return found


def unset(
    settings: Settings, lost: Collection[str], given: GivesUp, keeps: Settled
) -> list[Refusal]:
    """The refusals of the fields that a request gives up of an id that is asked for, at which
    nothing is set, and of those that it keeps and that are not asked for. One that is set, and
    holds, may be given up, as where the file was changed; a keep is of the source that was."""
    ups = {at: fields for at, fields in given.settings.items() if at in lost}
    known = settings.set.keys() | {at + ALL for at in ups}
    asks = settings.moved | {at.partition("/")[0] + ALL for at in settings.moved}
    return [
        Refusal(
            code=RefusalCode.INVALID_VALUE,
            path=f"{path}/{escape_token(identifier)}/{index}",
            message=[
                text(says),
                data(identifier),
                text(" at "),
                data(each),
                text(". Name only what is asked for. Nothing was published"),
            ],
        )
        for path, of, says, may in (
            ("/gives_up/settings", ups, "Nothing is set that could be given up on ", known),
            ("/keeps", keeps, "The re-import does not ask what is to be kept on ", asks),
        )
        for identifier, fields in of.items()
        for index, each in enumerate(fields)
        if identifier + each not in may
    ]


def _ending(settings: Settings, identifier: str, found: Sequence[Set]) -> list[str]:
    """The pointers of the fields of a descriptor that end, or ``ALL``."""
    whole = identifier in settings.ends or (
        bool(found) and all(each.at == identifier and not each.removed for each in found)
    )
    return [ALL] if whole and found else sorted(each.at.removeprefix(identifier) for each in found)


def outside(refusals: Sequence[Refusal]) -> bool:
    """Whether a release was refused for what nothing that is set is to blame for."""
    return any(each.code in _OUTSIDE for each in refusals)


# --- What a refusal says -------------------------------------------------------------------------

KEEPS, READ, SETTINGS = "keeps", "read", "gives_up.settings"
"""What the ``alternatives`` name, each before what the request gives in it."""
_NAMED = ("/fields/datatype", "/fields/identifier", "/fields/primary_key", "/fields/role")
"""The fields whose values a refusal names: a type, a yes or no, columns' ids and a role. Of any
other a value may be a cell's."""
_RESTS: Reason = (text("the release cannot hold it with what else is in it now"),)
"""Where nothing was refused for it: what it names is not there, say."""
_OWNED: Reason = (text("the importer lays the table out itself now, and says this of it"),)


def _words(refusal: Refusal) -> Reason:
    return [each for each in refusal.message if each != WAY_ON]


def _plain(value: JsonValue) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return ", ".join(map(str, value)) if isinstance(value, list) else str(value)


def _kind(at: str) -> str | None:
    """The kind of what a place is on, by its id: ``None`` of a table or a column."""
    prefix, colon, _ = at.partition("/")[0].partition(":")
    return KINDS.get(prefix) if colon else None


_BARED = (
    ". To keep their values from being listed whatever they hold, set identifier on them in a "
    "curation session, and re-import once that is published: this can be given up then. "
)
_STALE = "The source is not the one that was asked about, so nothing was kept. "
_KEEP = (
    "To keep it, name it in keeps as alternatives does, with read: it is applied to the new data "
    "as it stands, and is not asked for again while the importer infers the same. "
)
_GIVE_UP = (
    "To give it up, name it in gives_up.settings as alternatives does: the importer's reading is "
    "taken there then, and what this kept from being shown can be shown. "
)


def _message(
    settings: Settings,
    identifier: str,
    found: Sequence[Set],
    bared: Collection[str],
    release: str,
) -> list[Segment]:
    moved = [each for each in found if settings.open(each)]
    fails = [each for each in found if not settings.open(each)]
    said: list[Segment] = [text(_STALE)] if settings.stale else []
    if moved:
        said += [
            text("What the importer infers is no longer what it was when this was set on "),
            data(identifier),
            text(": "),
            *_each(settings, identifier, moved, {each.at: settings.moves(each) for each in moved}),
            text(". "),
        ]
    if fails:
        said += [
            text("What is set on "),
            data(identifier),
            text(" does not hold with the new data, and would end: "),
            *_each(settings, identifier, fails, {each.at: settings.reason(each) for each in fails}),
            text(". "),
        ]
    if ALL not in _ending(settings, identifier, found):
        said.append(text("What else is set on it is kept. "))
    named = sorted({name for each in fails for name in each.about} & {*bared} - {identifier})
    if named:
        said += [
            text(
                "These columns would be identifiers no more, and their values can be listed then: "
            ),
            *_some([[data(name)] for name in named]),
            text(_BARED),
        ]
    return [
        *said,
        *([text(_KEEP)] if moved else ()),
        text(_GIVE_UP),
        text("Either is of the release that is replaced: name as expected "),
        data(release),
        text(". Nothing was published"),
    ]


def _each(
    settings: Settings, identifier: str, found: Sequence[Set], why: Mapping[str, Reason]
) -> list[Segment]:
    """Each field with its reason, one reason once for all that have it; or all of it."""
    of: dict[tuple[Segment, ...], list[Set]] = {}
    for each in found:
        of.setdefault(tuple(why[each.at]), []).append(each)
    whole = ALL in _ending(settings, identifier, found)
    said: list[Segment] = []
    for reason, some in of.items():
        said += [text("; ")] if said else []
        said += [text("all of it")] if whole else _some([[data(each.at)] for each in some])
        said += [text(" ("), *reason, text(")")]
    return said


def _some(names: Sequence[Sequence[Segment]]) -> list[Segment]:
    """The first of ``names``, and how many more there are."""
    said = [
        part
        for index, name in enumerate(names[:_LISTED])
        for part in (*([text(", ")] if index else ()), *name)
    ]
    more = len(names) - _LISTED
    return [*said, *([text(" and "), data(str(more)), text(" more")] if more > 0 else ())]


__all__ = ["Settings", "asked", "outside", "read_digest", "unset"]
