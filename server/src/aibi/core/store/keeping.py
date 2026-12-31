"""What an operator set on a table or a column that is there still, at a re-import (SPEC §12.3,
D482).

Everything that is set and hides (``curated.ALIKE`` lists the rest) is in the new release as well,
or the re-import asks. A setting is **moved** where the importer infers something else there now
than it did of the latest file, which was in view when anything was set since, and what is set is
not what it infers now. The entry, and the tombstone of a removal, hold that inference, or that
there was none (``carry``). A relationship is one statement, moved whole by any field of it; and a
coverage is moved as well where its relationship has another parent. What is moved is asked for,
whatever its field, and whether or not anything more would be shown: that depends on the type, the
key, the relationships, the tokens and what a pack reads, and a rule that says which of these a
field decides is wrong wherever it leaves one out. What is not moved is the operator's own, in view
when they set it, though the inputs of a derived column or of an endpoint may have moved.

There are two answers for each field. **Kept**, it is applied to the new data, and what the importer
infers now is recorded with it, so that it isn't asked for while that is inferred. A keep holds
only for the source that was asked about, by ``read_digest``. **Given up**, it ends, and the
importer's is taken there, or nothing.

Where a release is refused, what the request gives up is taken out of it first (``blamed``), so that
any answer that is enough publishes, whatever was asked. What is **known** to be at fault then ends:
what is set at a field that a refusal names. Of anything else a refusal says only that it was
refused, and what is set on what it is about **may** be at fault: it is asked for as that, and the
answer is any one that is enough. A relationship ends whole, and so does what the importer proposes
no more.

``lost`` decides, and by no cause: it compares what is set in the release that is replaced with the
one that was built. So what ends in a way that nobody thought of is asked for too. What is about a
table or a column that is gone is ``moves``'s to ask for (D476), and a table's
``withhold_under_k`` is ``protection``'s (D472).
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from typing import Literal, cast

from pydantic import JsonValue

from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CoverageDescriptor,
    Descriptor,
    TableDescriptor,
)
from aibi.core.schema.digests import hashed
from aibi.core.schema.jsonio import canonical, escape_token, unescape_token
from aibi.core.schema.operator import ALL, GivesUp
from aibi.core.schema.output import Segment, TextSegment, data, text
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.carry import WAY_ON, Change
from aibi.core.store.curated import FLAG, KINDS, Set, about, followed, hides, recalled, set_in
from aibi.core.store.manifest import Manifest
from aibi.core.store.statistics import identifiers
from aibi.core.store.tombstones import Tombstone

Settled = Mapping[str, Collection[str]]
"""What an answer gives: by the id, the pointers of its fields, or ``ALL``."""
Reason = Sequence[Segment]
_OUTSIDE = (RefusalCode.PACK_FAILED, RefusalCode.LIMIT_EXCEEDED)
"""The refusals that nothing which is set is to blame for: a pack's fault, and a bound."""
_PARENT = ("/fields/parent_table", "/fields/parent_columns")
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
        gives: Settled | None = None,
    ) -> None:
        self.before = {item.id: item for item in before}
        self.imported = {item.id: item for item in imported}
        self.ids = self.before.keys() | self.imported.keys()
        self.removed = {each.key: each for each in tombstones}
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
            if each.at.partition("/")[0] != "dataset"
        }
        self.on: dict[str, list[Set]] = {}
        for at, each in self.set.items():
            self.on.setdefault(at.partition("/")[0], []).append(each)
        self.gives = gives or {}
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
        self.may: dict[str, Reason] = {}
        """What may be why the release was refused, and what that says."""
        self.ends = self.moved - self.kept
        """What is moved and not kept, and what a refusal ended, or the request after one."""

    # --- What is moved ---------------------------------------------------------------------------

    def _moves(self, each: Set) -> bool:
        """Whether the importer infers something else there now than the entry or the tombstone
        holds, and what is set is not what it infers now. A relationship is moved whole, by any
        field that it has, and a coverage also where its relationship has another parent."""
        identifier, slash, rest = each.at.partition("/")
        pointer = slash + rest
        was, now = self.before.get(identifier), self.imported.get(identifier)
        if now is None and (pointer or each.removed):
            return not each.removed
        fields = {pointer}
        if not pointer or _kind(identifier) == "relationship":
            fields = {at for item in (was, now) if item is not None for at in item.curation}
            fields |= set(self._removed(identifier))
        fields = {at for at in fields if hides(cast(Descriptor, was or now).kind, at)}
        if now is not None and any(self._differs(now, at) for at in fields):
            return True
        return self._reparented(was or now) and any(
            _other(self._set(identifier, at), _infers(now, at)) for at in fields
        )

    def _reparented(self, item: Descriptor | None) -> bool:
        """Whether a coverage is of a relationship to another parent than it was."""
        of = item.fields.relationship if isinstance(item, CoverageDescriptor) else ""
        now = self.imported.get(of) if of in self.before else None
        return now is not None and any(self._differs(now, at) for at in _PARENT)

    def _removed(self, identifier: str) -> dict[str, JsonValue]:
        """What was inferred of a descriptor when it was removed, by the pointer."""
        found = self.removed.get((identifier, ""))
        return cast(dict[str, JsonValue], found.inferred) if found and found.infers else {}

    def _set(self, identifier: str, at: str) -> tuple[JsonValue] | None:
        """What the release has at a field; ``None`` where it has nothing."""
        was = self.before.get(identifier)
        return (_value(was, at),) if was is not None and at in was.curation else None

    def _differs(self, now: Descriptor, at: str) -> bool:
        """Whether the importer infers something else at a field now than it did, and than what is
        there. A removal has no value, and keeps nothing out where nothing is inferred now."""
        says, value = _infers(now, at), self._set(now.id, at)
        if value is None:
            held, whole = self.removed.get((now.id, at)), self._removed(now.id)
            if held is not None:
                return says is not None and _other((held.inferred,) if held.infers else None, says)
            return _other((whole[at],) if at in whole else None, says)
        entry = self.before[now.id].curation[at]
        before = (entry.inferred,) if "inferred" in entry.model_fields_set else None
        if at == "/fields/source" and before is not None and says is not None:
            value, before = (
                (followed(at, value[0], before[0], says[0]),),
                (recalled(at, value[0], before[0], says[0]),),
            )
        return _other(before, says) and _other(value, says)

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
                *tombstones,
                *(
                    Tombstone(item.id, at, None, cast(int, item.version), infers=False)
                    for item in before
                    if item.id in self.kept and (now := self.imported.get(item.id)) is not None
                    for at in sorted(now.curation.keys() - item.curation.keys())
                    if (item.id, at) not in self.removed
                ),
            ],
        )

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

    def blamed(
        self, refusals: Sequence[Refusal], *, pack: bool = False, last: bool = False
    ) -> bool:
        """End one step more of what a release was refused for; whether there is any. First what the
        request gives up. Then what is set at a field that a refusal names; or else what may be at
        fault: what is set on the descriptor or on what it is about, and is not as the importer has
        it too; or else, and at the ``last`` turn, all that is so. What is refused once that ended
        may hold where less does, so it is no more certain. Of a ``pack``'s check only what was kept
        as the request asks can be blamed: that a pack is not installed, say, ends nothing else."""
        every = set(map(self._whole, self.set)) - self.ends
        if given := {at for at in every if self._asked_to_end(at)}:
            return self._end(given)
        can = self.kept if pack else every
        differ = {self._whole(at) for at, each in self.set.items() if not self._agrees(each)} & can
        known: dict[str, Reason] = {}
        may: dict[str, Reason] = {}
        for refusal in refusals if not last else ():
            tokens = (refusal.path or "").split("/")[2:]
            identifier = unescape_token(tokens[0]) if tokens else ""
            path = "/".join([identifier, *tokens[1:], ""])
            item = self.imported.get(identifier)
            on = [each for each in self.on.get(identifier, ()) if item or not each.removed]
            # Where the importer only proposes what is refused, or proposes the descriptor no more,
            # it is there by the operator's word: the carry drops one on which nothing is set.
            alone = item is None or any(
                path.startswith(f"{identifier}{at}/") and entry.status == "proposed"
                for at, entry in item.curation.items()
            )
            named = {
                self._whole(each.at)
                for each in on
                if (path.startswith(each.at + "/") and (alone or not self._agrees(each)))
                or (alone and self._whole(each.at) == identifier)
            }
            known |= dict.fromkeys(named & can, self._words(refusal))
            near = {identifier} if item is None else about(item, self.imported.values())
            beside = {at for at in differ if at.partition("/")[0] in {identifier, *near}}
            if alone and _kind(identifier):
                beside |= {self._whole(each.at) for each in on} & can
            may |= dict.fromkeys(beside, self._words(refusal))
        if known and not self.may:
            self.refused |= known
            return self._end({*known})
        may = known or may or dict.fromkeys(differ, self._words(refusals[0]))
        if given := {at for at in may if self._asked_to_end(at, ALL)}:
            return self._end(given)
        self.may |= may
        return self._end({*may})

    def _asked_to_end(self, at: str, every: str = "") -> bool:
        """Whether the request gives up what is at a place, by its pointer: of an id alone it gives
        up all that is asked about (``every``), which is known once it is blamed."""
        identifier, slash, rest = at.partition("/")
        return bool({slash + rest or ALL, every} & {*self.gives.get(identifier, ())})

    def _end(self, found: set[str]) -> bool:
        self.ends |= found
        self.kept -= found
        return bool(found)

    def _words(self, refusal: Refusal) -> Reason:
        """Why a release was refused, by the ids that it names alone: a check may name a cell or a
        token besides."""
        return [
            each if isinstance(each, TextSegment) or each.data in self.ids else text("a value")
            for each in refusal.message
            if each != WAY_ON
        ]

    def _agrees(self, each: Set) -> bool:
        """Whether the importer's reading has the same value there, so that nothing fails by it."""
        identifier, slash, rest = each.at.partition("/")
        now = self.imported.get(identifier)
        if not slash:
            return each.removed and now is None
        return not _other(self._set(identifier, slash + rest), _infers(now, slash + rest))

    # --- What is asked for -----------------------------------------------------------------------

    def lost(
        self, built: Sequence[Descriptor], tombstones: Sequence[Tombstone]
    ) -> dict[str, list[Set]]:
        """What is set, by the descriptor it is on, and is not in the release that was built. What
        went with something that only may be at fault can stay, and is asked for if it does not.
        What was kept, and went with something else that ended, cannot be kept."""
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
            if not stands and (not self.may or self._whole(at) in self.ends):
                found.setdefault(identifier, []).append(each)
                if (whole := self._whole(at)) in self.kept:
                    self.refused[whole] = _RESTS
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
        found = (self.refused | self.may).get(self._whole(each.at))
        return found or (_OWNED if each.at in self.owned else _RESTS)

    def how(self, each: Set) -> Literal["fails", "may", "moved", "given"]:
        """How it ends: it cannot be kept; or it may be at fault; or it is moved alone, so that it
        can be kept; or the request gave it up, and that was tried."""
        at = self._whole(each.at)
        if at in self.refused or each.at in self.owned:
            return "fails"
        if at in self.may:
            return "may"
        return "moved" if at in self.moved else "given" if at in self.ends else "fails"

    def keepable(self, identifier: str) -> list[str]:
        """What an answer can keep of what is on a descriptor, what is kept already among it."""
        moved = (each for each in self.on[identifier] if self._whole(each.at) in self.moved)
        return self.named(each for each in moved if self.how(each) != "fails")

    def named(self, found: Iterable[Set]) -> list[str]:
        """The pointers of fields of one descriptor, or ``ALL``, as an answer names them."""
        ats = {self._whole(each.at).partition("/") for each in found}
        return sorted(slash + rest or ALL for _, slash, rest in ats)

    def moves(self, each: Set) -> Reason:
        """What a field was set to, and what the importer infers there now: by name of what is no
        cell's, a type or the columns of a key, and of anything else only whether it infers any."""
        identifier, slash, rest = each.at.partition("/")
        pointer = slash + rest
        if self._whole(each.at) == identifier:
            now = self.imported.get(identifier)
            if now is None and self._reparented(self.before.get(identifier)):
                return (text("the importer gives its relationship another parent now"),)
            return (
                text("the importer says otherwise now" if now else "the importer has none now"),
            )
        says = _infers(self.imported.get(identifier), pointer)
        named = pointer in _NAMED
        mine: Reason = ()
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
    already among it: what is named of an id is the whole answer for it, but for what only may be at
    fault, which is named apart."""
    was, now = identifiers(settings.before.values()), identifiers(built)
    bared = {
        f"{table}.{column}"
        for table, columns in was.items()
        for column in columns - now.get(table, set())
    }
    found: list[Refusal] = []
    for identifier, ended in sorted(lost.items()):
        if ALL in (said := given.get(identifier, ())) or {*settings.named(ended)} <= {*said}:
            continue
        may = [each for each in ended if settings.how(each) == "may"]
        kept = settings.keepable(identifier)
        ways: list[Segment] = (
            [text(KEEPS), *map(data, kept), text(READ), data(read)] if kept else []
        )
        if sure := settings.named(each for each in ended if each not in may):
            ways += [text(SETTINGS), *map(data, sure)]
        if may:
            ways += [text(ANY_OF), *map(data, settings.named(may))]
        found.append(
            Refusal(
                code=RefusalCode.CURATION_MOVED,
                path=f"/descriptors/{identifier}",
                message=_message(settings, identifier, ended, bared, release),
                alternatives=ways,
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
    known = _pairs(settings.set) | {(at, ALL) for at in ups}
    asks = _pairs(settings.moved) | {(at.partition("/")[0], ALL) for at in settings.moved}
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
        if (identifier, each) not in may
    ]


def _pairs(places: Iterable[str]) -> set[tuple[str, str]]:
    return {(at, slash + rest) for each in places for at, slash, rest in [each.partition("/")]}


def outside(refusals: Sequence[Refusal]) -> bool:
    """Whether a release was refused for what nothing that is set is to blame for."""
    return any(each.code in _OUTSIDE for each in refusals)


# --- What a refusal says -------------------------------------------------------------------------

KEEPS, READ, SETTINGS = "keeps", "read", "gives_up.settings"
"""What the ``alternatives`` name, each before what the request gives in it."""
ANY_OF = "gives_up.settings, any one of"
"""Before what may be at fault: as ``SETTINGS``, but one that is enough is the answer."""
_NAMED = ("/fields/datatype", "/fields/identifier", "/fields/primary_key", "/fields/role")
"""The fields whose values a refusal names: a type, a yes or no, columns' ids and a role. Of any
other a value may be a cell's."""
_RESTS: Reason = (text("the release cannot hold it with what else is in it now"),)
"""Where nothing was refused for it: what it names is not there, say."""
_OWNED: Reason = (text("the importer lays the table out itself now, and says this of it"),)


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
_STAYS_OUT = "What was removed stays out of the release then. "
_IS_BACK = "What was removed is in the release again then, as the importer proposes it. "
_STALE = "The source is not the one that was asked about, so nothing was kept. "
_KEEP = (
    "To keep it, name it in keeps as alternatives does, with read: it is applied to the new data "
    "as it stands, which can show more of them than the importer's reading would, and is not asked "
    "for again while the importer infers the same. "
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
    given, may, moved, fails = (
        [each for each in found if settings.how(each) == how]
        for how in ("given", "may", "moved", "fails")
    )
    said: list[Segment] = [text(_STALE)] if settings.stale else []
    if moved:
        said += [
            text(
                "The importer infers something else now than at the latest release, where this is "
                "set or was removed on "
            ),
            data(identifier),
            text(": "),
            *_each(settings, identifier, moved, {each.at: settings.moves(each) for each in moved}),
            text(". "),
        ]
    if fails:
        said += [
            text("What is set or removed on "),
            data(identifier),
            text(" does not hold with the new data, and would end: "),
            *_each(settings, identifier, fails, {each.at: settings.reason(each) for each in fails}),
            text(". "),
        ]
    if may:
        said += [
            text("The release was refused, and what is set or removed on "),
            data(identifier),
            text(" may be why, or not: "),
            *_each(settings, identifier, may, {each.at: settings.reason(each) for each in may}),
            text(". Of all that may be why, it is enough to give up what is. "),
        ]
    if ALL not in settings.named(found) and not given:
        said.append(text("What else is set on it is kept. "))
    named = {name for each in (*fails, *may) for name in each.about} & {*bared} - {identifier}
    if named:
        said += [
            text("These columns can be identifiers no more then, and their values can be listed: "),
            *_some([[data(name)] for name in sorted(named)]),
            text(_BARED),
        ]
    return [
        *said,
        *([text(_KEEP)] if moved else ()),
        *([text(_STAYS_OUT)] if any(each.removed for each in moved) else ()),
        text(_GIVE_UP),
        *([text(_IS_BACK)] if any(each.removed for each in found) else ()),
        text("Either is of the release that is replaced: name as expected "),
        data(release),
        text(". Nothing was published"),
    ]


def _each(
    settings: Settings, identifier: str, found: Sequence[Set], why: Mapping[str, Reason]
) -> list[Segment]:
    """Each field with its reason, one reason once for all that have it; or all of it. What was
    removed is said to have been."""
    of: dict[tuple[bool, tuple[Segment, ...]], list[Set]] = {}
    for each in found:
        of.setdefault((each.removed, tuple(why[each.at])), []).append(each)
    whole = ALL in settings.named(found)
    said: list[Segment] = []
    for (removed, reason), some in of.items():
        said += [text("; ")] if said else []
        said += (
            [text("all of it")]
            if whole and not removed
            else _some([[data(each.at)] for each in some])
        )
        said += [text(", which was removed")] if removed else []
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
