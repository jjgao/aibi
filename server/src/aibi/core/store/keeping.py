"""What an operator set on a table or a column that is there still, at a re-import (SPEC §12.3,
D482).

Everything that is set and hides (``curated.ALIKE`` lists the rest) is in the new release as well,
or the re-import asks. A setting is **moved** where the importer infers something else there now
than it did of the latest file, which was in view when anything was set since (``carry``), and what
is set is not what it infers now. A relationship is one statement, moved whole by any field of it;
and a coverage is moved as well where its relationship has another parent. What is moved is asked
for, whatever its field, and whether or not anything more would be shown.

What is **kept** is applied to the new data, and what the importer infers now is recorded with it,
so that it isn't asked for while that is inferred. What is **given up** ends, and the importer's is
taken there, or nothing. Every answer is of one source, by ``read_digest`` (``of_source``, D488).

A build does **not hold** where it is refused, or where something set is not in it that is not
moved, not the importer's own and not given up. What the request gives up is taken out of it then,
once. Where it does not hold still, no rule says which setting is at fault, since none would name
every one: ``_others`` lists all that is set.

What ends in a way that nobody thought of is asked for too (``lost``). What is about a table or a
column that is gone is ``moves``'s to ask for (D476), and ``withhold_under_k`` is ``protection``'s.
"""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from hashlib import sha256
from typing import cast

from pydantic import JsonValue

from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CoverageDescriptor,
    Descriptor,
    TableDescriptor,
)
from aibi.core.schema.digests import hashed
from aibi.core.schema.jsonio import canonical, escape_token, unescape_token
from aibi.core.schema.operator import ALL, ANY_OF, TRIED
from aibi.core.schema.output import Segment, data, text
from aibi.core.schema.pack_api import ImportResult
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.carry import Change
from aibi.core.store.curated import FLAG, KINDS, Set, about, followed, hides, recalled, set_in
from aibi.core.store.sources import encode
from aibi.core.store.statistics import identifiers
from aibi.core.store.tombstones import Tombstone

Settled = Mapping[str, Collection[str]]
"""What an answer gives: by the id, the pointers of its fields, or ``ALL``."""
Reason = Sequence[Segment]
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


def read_digest(read: ImportResult, places: Mapping[str, Sequence[str]]) -> str:
    """The digest of a source as it was read, by all that the questions are made of: its raw
    snapshots, the tables laid out on them, where in it each was (``places``), and all that the
    importers said, each value and what it is inferred to be (``_infers``), with who said it, in
    which version. One hash: no cell is guessed without all else. Raises ``SourceError``."""
    sources: list[JsonValue] = [
        [name, each.kind, sha256(encode(each)).hexdigest()]
        for name, each in sorted(read.sources.items())
    ]
    says: dict[str, JsonValue] = {
        item.id: {
            at: [entry.by, entry.status, _value(item, at), *(_infers(item, at) or ())]
            for at, entry in item.curation.items()
        }
        for item in read.descriptors
    }
    laid: JsonValue = {at: [one.source, dict(one.columns)] for at, one in read.layouts.items()}
    at: JsonValue = {table: [*place] for table, place in places.items()}
    return f"sha256:{hashed([sources, laid, at, says])}"


def of_source(
    refusals: Iterable[Refusal], release: str, read: Callable[[], str], *, stale: bool
) -> list[Refusal]:
    """The refusals, each that asks with what any answer to it needs (D488): as ``expected`` the
    manifest of the ``release`` that is replaced, and the ``read``, which is asked for where one
    does; and, where the request answered about another source (``stale``), saying so first."""
    codes = (RefusalCode.CURATION_MOVED, RefusalCode.PROTECTION_LOST)
    return [
        Refusal(
            code=each.code,
            path=each.path,
            message=[*([text(_STALE)] if stale else ()), *each.message, text(_OF_SOURCE)],
            alternatives=[*each.alternatives, *_of(release, read())],
        )
        if each.code in codes
        else each
        for each in refusals
    ]


def _of(release: str, read: str) -> tuple[Segment, ...]:
    return text("expected"), data(release), text("read"), data(read)


def unasked_of() -> Refusal:
    """The refusal of an answer about another source than was read, of which nothing is asked: an
    answer is taken whole or refused, and what it says would be untrue of the release (D488)."""
    return Refusal(
        code=RefusalCode.CONFLICT,
        path="/read",
        message=[text(_STALE), text(_UNASKED)],
    )


_STALE = "No read was given, or it is of another source, so nothing of the answer was taken. "
_UNASKED = (
    "Nothing is asked of this source: if it is the right one, send it without an answer. Nothing "
    "was published"
)
_OF_SOURCE = (
    ". Give expected and read with any answer, as alternatives does: it is of this release and "
    "this source alone"
)


class Settings:
    """What is set in the release that a re-import replaces, by its place, and what of it ends:
    what is moved, but what ``keeps`` has, and what was taken out as the request gives it up."""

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
        self.removed = {each.key: each for each in tombstones}
        gone = {
            item.id
            for item in before
            if isinstance(item, TableDescriptor | ColumnDescriptor)
            and getattr(item.fields, "derived", None) is None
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
        self.gives, self.keeps = gives or {}, keeps or {}
        self.owned = owned
        """The fields that are the importer's own, whatever is set there (D401)."""
        self.names = {self.whole(at) for at in self.set.keys() - {*owned}}
        """All that is set, but where the importer's own is taken, by what ends of it at once."""
        self.known = {_pair(name) for at in self.set for name in (at, self.whole(at))}
        """What is set, by every name that an answer can have for it."""
        self.moved = self.names & {self.whole(at) for at, e in self.set.items() if self._moves(e)}
        kept = {(at, name) for at, names in self.keeps.items() for name in names}
        self.kept = {at for at in self.moved if {_pair(at), (_pair(at)[0], ALL)} & kept}
        self.given: set[str] = set()
        """What the request gives up, and was taken out of a build that did not hold."""
        self.ends = self.moved - self.kept
        """What is moved and not kept, and what was taken out."""

    # --- What is moved ---------------------------------------------------------------------------

    def _moves(self, each: Set) -> bool:
        """Whether the importer infers something else there now than the entry or the tombstone
        holds, and what is set is not what it infers now; of a relationship, by any field."""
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

    def whole(self, at: str) -> str:
        """A relationship ends or is kept whole, and so is what the importer does not propose."""
        identifier = at.partition("/")[0]
        whole = identifier not in self.imported or _kind(identifier) == "relationship"
        return identifier if whole else at

    def over(
        self, before: Sequence[Descriptor], tombstones: Sequence[Tombstone]
    ) -> tuple[list[Descriptor], list[Tombstone]]:
        """What the release that is replaced has, with what the importer infers now, or nothing,
        recorded at what is kept, over which ``carry`` keeps it. What is kept whole gets no field
        besides: one that it infers now and that is not there is removed from it."""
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
        places = [at.partition("/") for at in sorted(self.kept)]
        return [Change(identifier, slash + rest, "kept") for identifier, slash, rest in places]

    # --- Where a build does not hold -------------------------------------------------------------

    def _gives(self, at: str) -> bool:
        """Whether the request gives up what ends as ``at``, by the name that it has."""
        identifier, name = _pair(at)
        return name in self.gives.get(identifier, ())

    def fell(self, lost: Mapping[str, Sequence[Set]]) -> list[Refusal] | None:
        """``None`` where the release that was built holds; else no refusal: the gate drops a
        relationship that is only proposed, with what is set on its coverage, and refuses none."""
        gone = {self.whole(each.at) for some in lost.values() for each in some} & self.names
        return None if all(map(self._gives, gone - self.ends)) else []

    def stands(self) -> set[str]:
        """The ids whose settings are given up: what was built has those that are not asked for."""
        return {at for at, names in self.gives.items() if {(at, e) for e in names} <= self.known}

    def take_out(self) -> bool:
        """Take out what the request gives up and is in the build; whether there was any."""
        found = {*filter(self._gives, self.names - self.ends)}
        self.given |= found
        self.ends |= found
        return bool(found)

    def out(self) -> dict[str, list[Set]]:
        """What is out of the build, by the descriptor that it is on."""
        found: dict[str, list[Set]] = {}
        for at, each in self.set.items():
            if self.whole(at) in self.ends:
                found.setdefault(at.partition("/")[0], []).append(each)
        return found

    # --- What is asked for -----------------------------------------------------------------------

    def lost(
        self, built: Sequence[Descriptor], tombstones: Sequence[Tombstone]
    ) -> dict[str, list[Set]]:
        """What is set, by the descriptor it is on, and is not in the release that was built."""
        after = {item.id: item for item in built}
        removed = {each.key for each in tombstones}
        found: dict[str, list[Set]] = {}
        for at, each in self.set.items():
            identifier, slash, rest = at.partition("/")
            pointer, now = slash + rest, after.get(identifier)
            if each.removed:
                stands = (identifier, pointer) in removed
            else:
                stands = now is not None and self._stands(self.before[identifier], now, pointer)
            if not stands:
                found.setdefault(identifier, []).append(each)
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

    def falls(self, each: Set) -> bool:
        """Whether it ends though it was to stay, or is the importer's own: no answer keeps it."""
        return self.whole(each.at) not in self.ends

    def keepable(self, identifier: str) -> list[str]:
        """What an answer can keep of what is on a descriptor, what is kept already among it."""
        return self.named(e for e in self.on[identifier] if self.whole(e.at) in self.moved)

    def named(self, found: Iterable[Set]) -> list[str]:
        """The pointers of fields of one descriptor, or ``ALL``, as an answer names them."""
        return sorted({_pair(self.whole(each.at))[1] for each in found})

    def reason(self, each: Set) -> Reason:
        """Why it ends. Of what is moved, what a field was set to and what the importer infers now,
        by name of what is no cell's (``_NAMED``)."""
        if self.falls(each):
            return _OWNED if each.at in self.owned else _RESTS
        identifier, slash, rest = each.at.partition("/")
        pointer = slash + rest
        if self.whole(each.at) == identifier:
            now = self.imported.get(identifier)
            if now is None and self._reparented(self.before.get(identifier)):
                return (text("the importer gives its relationship another parent now"),)
            return (
                text("the importer says otherwise now" if now else "the importer has none now"),
            )
        says, said = _infers(self.imported.get(identifier), pointer), list[Segment]()
        named = pointer in _NAMED
        if named and not each.removed:
            value = _plain(_value(self.before[identifier], pointer))
            said += [text("set to "), data(value), text(", and ")]
        if says is None:
            return (*said, text("the importer infers nothing there now"))
        if named:
            return (*said, text("the importer infers "), data(_plain(says[0])), text(" now"))
        return (*said, text("the importer infers something else there now"))


def asked(
    settings: Settings,
    ids: Collection[str],
    lost: Mapping[str, Sequence[Set]],
    built: Sequence[Descriptor],
    unheld: Sequence[Refusal] | None,
) -> list[Refusal]:
    """The refusals of a re-import that loses what is set and does not give it up, and of a name
    that it gives of any of ``ids`` and that is not asked for (``_unset``). What is named of an id
    is the whole answer for it.
    Where the build does not hold (``unheld``), all that is moved is asked for again, since keeping
    it may be what is missing."""
    holds = unheld is None
    was, now = (
        {f"{table}.{column}" for table, columns in identifiers(of).items() for column in columns}
        for of in (settings.before.values(), built)
    )
    found = _unset(settings, ids)
    for identifier, every in sorted(lost.items()):
        ended = [each for each in every if settings.whole(each.at) not in settings.given]
        names = settings.named(every if holds else ended)
        if not ended or (holds and {*names} <= {*settings.gives.get(identifier, ())}):
            continue
        kept = settings.keepable(identifier)
        ways: list[Segment] = [text(KEEPS), *map(data, kept)] if kept else []
        ways += [text(SETTINGS), *map(data, names)]
        found.append(
            Refusal(
                code=RefusalCode.CURATION_MOVED,
                path=f"/descriptors/{identifier}",
                message=_message(settings, identifier, ended, was - now),
                alternatives=ways,
            )
        )
    return found if unheld is None else [*found, *_others(settings, unheld, lost)]


def _unset(settings: Settings, ids: Collection[str]) -> list[Refusal]:
    """The refusals of what a request gives up of an id that is asked for, and is not set there or
    does not end so, and of what it keeps and is not asked for."""
    ups = {at: fields for at, fields in settings.gives.items() if at in ids}
    asks = {_pair(name) for at in settings.moved for name in (at, at.partition("/")[0])}
    return [
        Refusal(
            code=RefusalCode.INVALID_VALUE,
            path=f"{path}/{escape_token(identifier)}/{index}",
            message=[
                text(says),
                data(identifier),
                text(": "),
                data(each),
                text(". Name only what is asked for. Nothing was published"),
            ],
        )
        for path, of, says, may in (
            ("/gives_up/settings", ups, "Nothing that is set has this name on ", settings.known),
            ("/keeps", settings.keeps, "The re-import does not ask what is to be kept on ", asks),
        )
        for identifier, fields in of.items()
        for index, each in enumerate(fields)
        if (identifier, each) not in may
    ]


def _pair(at: str) -> tuple[str, str]:
    """An id and what an answer names on it: a field's pointer, or ``ALL`` of the id alone."""
    identifier, slash, rest = at.partition("/")
    return identifier, slash + rest or ALL


def _others(
    settings: Settings, refusals: Sequence[Refusal], lost: Mapping[str, Sequence[Set]]
) -> list[Refusal]:
    """One refusal that names all else that is set and in a build that does not hold, what is near
    what ``refusals`` name or fell first, and what was given up. No path: no limit leaves it out."""
    fell = {settings.whole(each.at) for some in lost.values() for each in some}
    paths = [(each.path or "").removeprefix("/descriptors/") for each in refusals]
    ids = {at.partition("/")[0] for at in (*paths, *(fell - settings.ends))}
    for of in (settings.before, settings.imported):
        ids = ids | about(ids, of)
    listed = sorted(
        settings.names - settings.ends - fell, key=lambda at: (_pair(at)[0] not in ids, at)
    )
    tried = sorted(settings.given)
    if not listed and not tried:
        return []
    return [
        Refusal(
            code=RefusalCode.CURATION_MOVED,
            path=None,
            message=[
                text(_UNHELD),
                *([text(_KEEPING)] if settings.ends - settings.given else ()),
                *([text(_TRIED)] if tried else ()),
                text(_ELSE),
                text("Nothing was published"),
            ],
            alternatives=[
                *([text(ANY_OF), *map(data, listed)] if listed else ()),
                *([text(TRIED), *map(data, tried)] if tried else ()),
            ],
        )
    ]


# --- What a refusal says -------------------------------------------------------------------------

KEEPS, SETTINGS = "keeps", "gives_up.settings"
"""What the ``alternatives`` name, each before what the request gives in it."""
_NAMED = ("/fields/datatype", "/fields/identifier", "/fields/primary_key", "/fields/role")
"""The fields whose values a refusal names: a type, a yes or no, columns' ids and a role. Of any
other a value may be a cell's."""
_RESTS: Reason = (text("the release cannot hold it with what else is in it now"),)
"""Of what went with something else: what it names is not there, say."""
_OWNED: Reason = (text("the importer lays the table out itself now, and says this of it"),)


def _plain(value: JsonValue) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    return ", ".join(map(str, value)) if isinstance(value, list) else str(value)


def _kind(at: str) -> str | None:
    """The kind of what a place is on, by its id: ``None`` of a table or a column."""
    prefix, colon, _ = at.partition("/")[0].partition(":")
    return KINDS.get(prefix) if colon else None


_UNHELD = (
    "The release does not hold as this request would build it: the other refusals say where. If "
    "the source is wrong, correct it and re-import: nothing has to be given up for that. If it is "
    "right, any one of what alternatives names may be why, or none, or more than one: each is an "
    "id with the field that is set or removed there, or an id alone for all that is set on it. To "
    "give one up, name it in gives_up.settings, and in keeps no more; give up no more than is "
    "enough. The importer's reading is taken there then, and what it kept from being shown can be "
    "shown: of a key, a relationship or a coverage, the values of the columns that it names too. "
)
_KEEPING = "Keeping what the other refusals ask about can be enough as well. "
_TRIED = (
    f'What was given up already was not enough, and alternatives names it after "{TRIED}": try '
    "another in its place, and give up both only where neither is enough alone. "
)
_ELSE = (
    "Where none of these is why, change what else is set, a concept or a grain say, in a curation "
    "session. "
)
_MOVED = (
    "The importer infers something else now than at the latest release, where this is set or was "
    "removed on "
)
_NO_MORE = "These columns can be identifiers no more then, and their values can be listed: "
_BARED = (
    ". To keep their values from being listed whatever they hold, set identifier on them in a "
    "curation session, and re-import once that is published: this can be given up then. "
)
_STAYS_OUT = "What was removed stays out of the release then. "
_IS_BACK = "What was removed is in the release again then, as the importer proposes it. "
_KEEP = (
    "To keep it, name it in keeps as alternatives does: it is applied to the new data "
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
) -> list[Segment]:
    """What is said of ``found``, which ends."""
    falls = [each for each in found if settings.falls(each)]
    moved = [each for each in found if each not in falls]
    said: list[Segment] = []
    for opens, goes_on, some in (
        (text(_MOVED), text(": "), moved),
        (text("What is set or removed on "), text(" would end: "), falls),
    ):
        if some:
            why = _each(settings, identifier, some)
            said += [opens, data(identifier), goes_on, *why, text(". ")]
    said += [
        *([text(_KEEP)] if settings.keepable(identifier) else ()),
        *([text(_STAYS_OUT)] if any(each.removed for each in moved) else ()),
        text(_GIVE_UP),
        *([text(_IS_BACK)] if any(each.removed for each in found) else ()),
    ]
    named = {name for each in found for name in each.about} & {*bared} - {identifier}
    if named:
        names = _some([[data(name)] for name in sorted(named)])
        said += [text(_NO_MORE), *names, text(_BARED)]
    return [*said, text("Nothing was published")]


def _each(settings: Settings, identifier: str, found: Sequence[Set]) -> list[Segment]:
    """Each field with its reason, one reason once for all that have it; or all of it."""
    of: dict[tuple[bool, tuple[Segment, ...]], list[Set]] = {}
    for each in found:
        of.setdefault((each.removed, tuple(settings.reason(each))), []).append(each)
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


__all__ = ["Settings", "asked", "of_source", "read_digest"]
