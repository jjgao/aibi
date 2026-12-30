"""What an operator set on a table or a column that is there still, at a re-import (SPEC §12.3,
D482).

Everything that is set and hides (``curated.ALIKE`` lists the rest) is in the new release as well,
or the re-import asks. ``carry`` keeps it, whatever the importer infers now. What the new data does
not allow **ends**: the importer's is taken there, or nothing, and ``asked`` refuses
(``CURATION_MOVED``) at the id of what it was set on, unless ``gives_up.settings`` names that.

Only what is set over another inference is compared: where the importer reads as it did, what was
set shows what it did. It ends where the release would show more by it than by the importer's own
reading of the same cells (``shown``), or would lose what that reading has:

- by the descriptors alone (``unfit``, ``shows``): missing codes or an assumption, set or removed,
  where the importer now reads a token as missing that neither they nor its inference before had:
  it would be a value; what a coverage says, or a pack's extension, where the importer says
  another thing now, or nothing: whether it is still true cannot be told here, and rows that are
  only not there would read as none; and a key or ``identifier``, by which a column is an
  identifier no more that the importer makes one now;
- by the cells, as the build reads them (``reading``, ``read``): a type that cannot read a cell
  which the importer's reads, or shows more of those that it reads, or, where there is none, of
  what a later file brings; and a key or a role by which
  the rows of a table are counted as units.

``blamed`` finds the rest, from why a release was refused: the field that a refusal names, where
something set stands there; else whatever is set on the descriptor and is not what the importer
infers as well; else (``without``) all that was kept against the importer, without which the
release is what the importer's own proposals give. A relationship ends whole, since each of its
fields is a part of one statement.

``lost`` decides, and by no cause: it compares what is set in the release that is replaced with the
one that was built. So what ends in a way that nobody thought of is asked for too. What is about a
table or a column that is gone is ``moves``'s to ask for (D476), and a table's
``withhold_under_k`` is ``protection``'s (D472).
"""

from collections.abc import Callable, Collection, Mapping, Sequence
from typing import cast

from pydantic import JsonValue

from aibi.core.engine.data import Units
from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CoverageDescriptor,
    Descriptor,
    TableDescriptor,
)
from aibi.core.schema.jsonio import canonical, unescape_token
from aibi.core.schema.operator import ALL
from aibi.core.schema.output import Segment, data, text
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.build import Layout
from aibi.core.store.carry import WAY_ON, Change
from aibi.core.store.curated import FLAG, KEY, Set, followed, set_in
from aibi.core.store.shown import FORMS, Compared, Form
from aibi.core.store.sources import Parsed
from aibi.core.store.statistics import identifiers
from aibi.core.store.tombstones import Tombstone

Reason = Sequence[Segment]
Reading = Callable[[str, Parsed], None]
"""Given each table of the new import as the build reads it."""
_DATATYPE, _CODES, _ASSUMED = "/fields/datatype", "/fields/missing_codes", "/fields/assumed"
_SYNTAX, _IDENTIFIER, _ROLE = "/fields/list_syntax", "/fields/identifier", "/fields/role"
_READ = (_DATATYPE, _SYNTAX)
"""The fields by which cells are compared."""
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


def _inferred(item: Descriptor, pointer: str) -> JsonValue:
    entry = item.curation.get(pointer)
    if entry is None or "inferred" not in entry.model_fields_set:
        return _value(item, pointer)
    return entry.inferred


class Settings:
    """What is set in the release that a re-import replaces, by its place, and what of it ends."""

    def __init__(
        self,
        before: Sequence[Descriptor],
        tombstones: Sequence[Tombstone],
        imported: Sequence[Descriptor],
        owned: Collection[str] = (),
    ) -> None:
        self.before = {item.id: item for item in before}
        self.imported = {item.id: item for item in imported}
        self.identifying = identifiers(imported)
        self.tombstones = {each.key: each for each in tombstones}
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
            if not each.at.startswith("dataset")
        }
        self.owned = owned
        """The fields that are the importer's own, whatever is set there (D401)."""
        self.ends: dict[str, Reason] = {}
        """What ends, a descriptor's id or with a pointer, and why."""

    def _of(self, identifier: str) -> list[Set]:
        return [each for at, each in self.set.items() if at.partition("/")[0] == identifier]

    # --- What ends -------------------------------------------------------------------------------

    def unfit(self) -> None:
        """End what the importer's descriptors alone show that a release should not take."""
        for at in self.set:
            identifier, slash, rest = at.partition("/")
            was, now = self.before.get(identifier), self.imported.get(identifier)
            if isinstance(was, CoverageDescriptor) and now is None:
                if any("inferred" in each.model_fields_set for each in was.curation.values()):
                    self.ends[identifier] = _CLAIMED
            elif was is None or now is None or not slash:
                continue
            elif (isinstance(was, CoverageDescriptor) or rest.startswith("extensions/")) and (
                # What the importer never said of the source stays the operator's to say (D239).
                self._had(was, slash + rest)
                and self._changed(was, now, slash + rest, absent=not self.set[at].removed)
                and not self._agrees(self.set[at])
            ):
                self.ends[at] = _CLAIMED
        for identifier, now in self.imported.items():
            was = self.before.get(identifier)
            if isinstance(now, ColumnDescriptor) and isinstance(was, ColumnDescriptor):
                for pointer in (_CODES, _ASSUMED):
                    if count := len(self._new_tokens(was, now, pointer)):
                        self.ends[identifier + pointer] = _tokens(count)

    def _changed(
        self, was: Descriptor, now: Descriptor, pointer: str, *, absent: bool = False
    ) -> bool:
        """Whether something is set there, and the importer infers another value now than it did, or
        one where it had none; or none any more, where that is asked for by ``absent``."""
        if was.id + pointer not in self.set:
            return False
        over = self._had(was, pointer)
        if pointer not in now.curation or not over:
            return pointer in now.curation or (absent and over)
        return canonical(self._before(was, pointer)) != canonical(_inferred(now, pointer))

    def _had(self, was: Descriptor, pointer: str) -> bool:
        """Whether what is set there is over an inference."""
        entry = was.curation.get(pointer)
        removed = (was.id, pointer) in self.tombstones
        return removed or (entry is not None and "inferred" in entry.model_fields_set)

    def _before(self, was: Descriptor, pointer: str) -> JsonValue:
        removed = self.tombstones.get((was.id, pointer))
        return _inferred(was, pointer) if removed is None else removed.inferred

    def _new_tokens(
        self, was: ColumnDescriptor, now: ColumnDescriptor, pointer: str
    ) -> frozenset[str]:
        if not self._changed(was, now, pointer):
            return frozenset()
        known = [
            _no_value(at, value)
            for at in (_CODES, _ASSUMED)
            if was.id + at in self.set
            for value in (_value(was, at), self._before(was, at))
        ]
        return _no_value(pointer, _inferred(now, pointer)).difference(*known)

    # --- What would show more ------------------------------------------------------------------

    def shows(self, carried: Sequence[Descriptor]) -> bool:
        """End what was kept against the importer and makes a column an identifier no more that is
        one by the importer's reading, where its values would then be shown; whether there is
        any."""
        release = identifiers(carried)
        found: dict[str, Reason] = {}
        for item in carried:
            table, _, name = item.id.partition(".")
            if not isinstance(item, ColumnDescriptor) or name in release.get(table, ()):
                continue
            if name in self.identifying.get(table, ()) and FORMS[item.fields.datatype]:
                found |= dict.fromkeys(self._bares(table, name), _bares(item.id))
        return self._end(found)

    def _bares(self, table: str, name: str) -> list[str]:
        """What is set over another inference, of what makes a column an identifier. A relationship
        is not among it: its id has its child columns, and it leads to a key."""
        places = (table + KEY, f"{table}.{name}{_IDENTIFIER}")
        return [pointer for pointer in places if self._over(pointer)]

    def _over(self, at: str, *, absent: bool = False) -> bool:
        """``_changed`` of a place."""
        identifier, slash, rest = at.partition("/")
        was, now = self.before.get(identifier), self.imported.get(identifier)
        if was is None or now is None or not slash:
            return False
        return self._changed(was, now, slash + rest, absent=absent)

    def reading(self, carried: Sequence[Descriptor], layouts: Mapping[str, Layout]) -> Reading:
        """Compares the cells of each column whose values are read by what was kept against the
        importer, as the release's build reads them."""
        kept = {item.id: item for item in carried}
        self.compared: dict[str, Compared] = {}
        places: dict[str, list[tuple[int, Compared]]] = {}
        for table, layout in layouts.items():
            for place, (name, _) in enumerate(layout.columns):
                at = f"{table}.{name}"
                item, now = kept.get(at), self.imported.get(at)
                if not (isinstance(item, ColumnDescriptor) and isinstance(now, ColumnDescriptor)):
                    continue
                if FORMS[item.fields.datatype] and any(
                    self._over(at + each) and at + each not in self.ends for each in _READ
                ):
                    self.compared[at] = Compared(item.fields, now.fields)
                    places.setdefault(table, []).append((place, self.compared[at]))
        mine, theirs = (
            Units.of(side, under_k=False) for side in (carried, [*self.imported.values()])
        )
        self.counted: dict[str, list[str]] = {}
        for by, tables in (
            (KEY, {*mine.allowed} - {*theirs.allowed}),
            # Though it has no key yet, as a table of a file without rows.
            (_ROLE, theirs.coverage - mine.coverage),
        ):
            for table in tables:
                if self._over(table + by, absent=True):
                    self.counted.setdefault(table, []).append(table + by)

        def read(table: str, parsed: Parsed) -> None:
            if not parsed.rows and table in self.counted:
                # What was inferred before stands where nothing is now, for a file with rows.
                self.counted[table] = [at for at in self.counted[table] if self._over(at)]
            for row in parsed.rows if table in places else ():
                for place, compared in places[table]:
                    compared.cell(row[place])

        return read

    def read(self) -> bool:
        """End what the cells that were just compared do not allow; whether there is any."""
        found: dict[str, Reason] = {}
        for at, compared in self.compared.items():
            kept, theirs = (
                cast(ColumnDescriptor, side[at]).fields.datatype
                for side in (self.before, self.imported)
            )
            if not compared.unread and not compared.more:
                continue
            by = at + (_DATATYPE if self._over(at + _DATATYPE) else _SYNTAX)
            found[by] = (
                _cells(compared.unread, kept) if compared.unread else _more(theirs, kept, by)
            )
        for table, places in self.counted.items():
            found |= {at: _counts(table) for at in places}
        return self._end(found)

    def _end(self, found: Mapping[str, Reason]) -> bool:
        new = {at: reason for at, reason in found.items() if at not in self.ends}
        self.ends |= new
        return bool(new)

    # --- What was refused ----------------------------------------------------------------------

    def blamed(self, refusals: Sequence[Refusal], kept: Sequence[Change] | None = None) -> bool:
        """End what a release was refused for; whether there is any. Given ``kept``, the changes of
        the carry, only what was kept against the importer can be blamed."""
        against = {each.descriptor + each.pointer for each in kept or () if each.happened == "kept"}
        found: dict[str, Reason] = {}
        for refusal in refusals:
            tokens = (refusal.path or "").split("/")[2:]
            if not tokens:
                continue
            identifier, written = unescape_token(tokens[0]), "/" + "/".join(tokens[1:])
            here = self._of(identifier)
            if kept is not None:
                here = [each for each in here if {each.at, identifier} & against]
            if identifier.startswith("rel:") or identifier not in self.imported:
                at = [identifier] if here else []
            else:
                here = [each for each in here if each.at not in self.ends]
                at = [each.at for each in here if self._is_at(each.at, identifier + written)]
                at = at or [each.at for each in here if not self._agrees(each)]
                at = at or [each.at for each in here]
            message = [each for each in refusal.message if each != WAY_ON]
            found |= {each: message for each in at if each not in self.ends | found}
        self.ends |= found
        return bool(found)

    def without(
        self, kept: Sequence[Change], refusals: Sequence[Refusal], *, every: bool = False
    ) -> bool:
        """End all that was kept against the importer, and, with ``every``, all else that is set and
        is not what the importer infers; whether there is any."""
        found = {
            each.descriptor + each.pointer
            for each in kept
            if each.happened == "kept" and each.pointer != FLAG
        }
        if every:
            found |= {at for at, each in self.set.items() if not self._agrees(each)}
        found = {at.partition("/")[0] if at.startswith("rel:") else at for at in found}
        message = [each for each in refusals[0].message if each != WAY_ON] if refusals else ()
        return self._end(dict.fromkeys(sorted(found), message))

    def _agrees(self, each: Set) -> bool:
        """Whether the importer's reading has the same value there, so that nothing fails by it."""
        identifier, slash, rest = each.at.partition("/")
        was, now = self.before.get(identifier), self.imported.get(identifier)
        if each.removed or not slash or was is None or now is None:
            return False
        return canonical(_value(was, slash + rest)) == canonical(_inferred(now, slash + rest))

    @staticmethod
    def _is_at(at: str, path: str) -> bool:
        return path == at or path.startswith(at + "/")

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
            pointer = slash + rest
            was, now = self.before.get(identifier), after.get(identifier)
            if each.removed:
                stands = (identifier, pointer) in removed
            else:
                assert was is not None
                stands = now is not None and self._stands(was, now, pointer)
            if not stands:
                found.setdefault(identifier, []).append(each)
        return found

    def _stands(self, was: Descriptor, now: Descriptor, pointer: str) -> bool:
        if not pointer:
            return all(self._stands(was, now, each) for each in was.curation)
        value = _value(was, pointer)
        if pointer == "/fields/source" and was.id in self.imported:
            given = _inferred(self.imported[was.id], pointer)
            value = followed(pointer, value, _inferred(was, pointer), given)
            return canonical(value) == canonical(_value(now, pointer))
        had, has = was.curation.get(pointer), now.curation.get(pointer)
        settled = had is not None and has is not None and had.status == has.status
        return settled and canonical(value) == canonical(_value(now, pointer))

    def hidden(self, column: str) -> bool:
        """Whether an operator said that a column is an identifier, which no cell ends."""
        was, at = self.before.get(column), column + _IDENTIFIER
        set_ = isinstance(was, ColumnDescriptor) and was.fields.identifier is True
        return set_ and at in self.set and at not in self.ends

    def reason(self, each: Set) -> Reason:
        identifier = each.at.partition("/")[0]
        ends = self.ends.get(each.at) or self.ends.get(identifier)
        return ends or (_OWNED if each.at in self.owned else _RESTS)


def asked(
    settings: Settings,
    lost: Mapping[str, Sequence[Set]],
    built: Sequence[Descriptor],
    given: Mapping[str, Collection[str]],
    release: str,
) -> list[Refusal]:
    """The refusals of a re-import that loses what is set and does not say so in ``given``, which
    has the fields by the id; ``release`` is the manifest of the release that they are of. An id of
    which more ends than ``given`` has is asked for again, with all that ends."""
    was, now = identifiers(settings.before.values()), identifiers(built)
    bared = {
        f"{table}.{column}"
        for table, columns in was.items()
        for column in columns - now.get(table, set())
    }
    return [
        Refusal(
            code=RefusalCode.CURATION_MOVED,
            path=f"/descriptors/{identifier}",
            message=_message(settings, identifier, found, bared, release),
            alternatives=[text("gives_up.settings"), *map(data, ending)],
        )
        for identifier, found in sorted(lost.items())
        if ALL not in (said := given.get(identifier, ()))
        if not {*(ending := _ending(settings, identifier, found))} <= {*said}
    ]


def _ending(settings: Settings, identifier: str, found: Sequence[Set]) -> list[str]:
    """The pointers of the fields of a descriptor that end, or ``ALL``."""
    whole = identifier in settings.ends or all(
        each.at == identifier and not each.removed for each in found
    )
    return [ALL] if whole else sorted(each.at.removeprefix(identifier) for each in found)


def outside(refusals: Sequence[Refusal]) -> bool:
    """Whether a release was refused for what nothing that is set is to blame for."""
    return any(each.code in _OUTSIDE for each in refusals)


# --- What a refusal says -------------------------------------------------------------------------

_RESTS: Reason = (text("the release cannot hold it with what else is in it now"),)
"""Where nothing was refused for it: what it names is not there, say."""
_CLAIMED: Reason = (
    text(
        "the importer reads otherwise now what the source covers, and rows that are only not there "
        "would count as none"
    ),
)
_OWNED: Reason = (text("the importer lays the table out itself now, and says this of it"),)


def _no_value(pointer: str, value: JsonValue) -> frozenset[str]:
    """The tokens of missing codes, or of an assumption."""
    if not isinstance(value, dict):
        return frozenset()
    return frozenset(value if pointer == _CODES else cast(list[str], value.get("tokens") or ()))


def _tokens(count: int) -> Reason:
    if count == 1:
        return (
            text(
                "the importer reads a new token as missing, which is not among these, and would "
                "be read as a value"
            ),
        )
    return (
        text("the importer reads "),
        data(str(count)),
        text(" new tokens as missing, which are not among these, and would be read as values"),
    )


def _more(theirs: str | None, kept: str | None, pointer: str) -> Reason:
    """Why what is kept at ``pointer`` shows more than the importer's reading."""
    if FORMS[theirs] is Form.VALUES and FORMS[kept] is Form.VALUES:
        return (
            text("the importer tells fewer values apart in the same cells now, and "),
            data(str(kept) if pointer == _DATATYPE else pointer),
            text(" would list more"),
        )
    said = [text("no type now, of which nothing is shown")] if theirs is None else [data(theirs)]
    return (
        text("the importer reads the column as "),
        *([text("text now, whose values are not listed")] if theirs == "string" else said),
        *([text(" now, of which less is shown")] if theirs not in (None, "string") else ()),
        text(", and "),
        data(str(kept)),
        text(_MORE[FORMS[kept]]),
    )


_MORE: Mapping[Form, str] = {
    Form.DAYS: " would show the first and the last",
    Form.NUMBERS: " would show the smallest and the largest, and how the others lie between",
    Form.VALUES: " would list them, where they are few enough",
}


def _bares(column: str) -> Reason:
    return (
        text("the importer makes "),
        data(column),
        text(" an identifier now, whose values are not listed, and with this they would be"),
    )


def _counts(table: str) -> Reason:
    return (
        text("the importer gives "),
        data(table),
        text(" no key now, or says that it only tells what was covered: its rows are not counted "),
        text("as units then, and with this they would be"),
    )


def _cells(count: int, datatype: str | None) -> Reason:
    if count == 1:
        return (text("a cell that the importer reads cannot be read as "), data(str(datatype)))
    return (
        data(str(count)),
        text(" cells that the importer reads cannot be read as "),
        data(str(datatype)),
    )


_COLUMN = (
    "To keep the column's values from being listed whatever it holds, set identifier on it in a "
    "curation session, and re-import once that is published: this can be given up then. "
)
_HIDDEN = "The column stays an identifier, whose values are not listed. "
_BARED = (
    ". To keep their values from being listed whatever they hold, set identifier on them in a "
    "curation session, and re-import once that is published: this can be given up then. "
)
_TOKEN = (
    "To keep it, add what the importer reads as missing to it in a curation session, and re-import "
    "once that is published; or, where that is a value, give this up and set it again. "
)


def _message(
    settings: Settings,
    identifier: str,
    found: Sequence[Set],
    bared: Collection[str],
    release: str,
) -> list[Segment]:
    said: list[Segment] = [
        text("What is set on "),
        data(identifier),
        text(" does not hold with the new data, and would end: "),
    ]
    whole = _ending(settings, identifier, found) == [ALL]
    of: dict[tuple[Segment, ...], list[Set]] = {}
    for each in found:
        of.setdefault(tuple(settings.reason(each)), []).append(each)
    for index, (reason, some) in enumerate(of.items()):
        said += [text("; ")] if index else []
        said += [text("all of it")] if whole else _some([(each.at, each.removed) for each in some])
        said += [text(", since "), *reason]
    said.append(text(". " if whole else ". What else is set on it is kept. "))
    if any(each.at.endswith((_CODES, _ASSUMED)) for each in found):
        said.append(text(_TOKEN))
    named = sorted({name for each in found for name in each.about} & {*bared} - {identifier})
    if named:
        said += [
            text(
                "These columns would be identifiers no more, and their values can be listed then: "
            )
        ]
        said += [*_some([(name, False) for name in named]), text(_BARED)]
    elif isinstance(column := settings.imported.get(identifier), ColumnDescriptor):
        if settings.hidden(identifier):
            said.append(text(_HIDDEN))
        elif column.fields.assumed is None:
            # An assumption that the importer declares goes with no identifier (D450).
            said.append(text(_COLUMN))
    return [
        *said,
        text("To publish without it, name "),
        data(identifier),
        text(" in gives_up.settings with what alternatives names, and as expected "),
        data(release),
        text(
            ". The importer's reading is taken there then, and what this kept from being shown "
            "can be shown. Nothing was published"
        ),
    ]


def _some(names: Sequence[tuple[str, bool]]) -> list[Segment]:
    """The first of ``names``, each with whether it was removed, and how many more there are."""
    said = [
        part
        for index, (name, removed) in enumerate(names[:_LISTED])
        for part in (
            *([text(", ")] if index else ()),
            data(name),
            *([text(" (removed)")] if removed else ()),
        )
    ]
    more = len(names) - _LISTED
    return [*said, *([text(" and "), data(str(more)), text(" more")] if more > 0 else ())]


__all__ = ["Settings", "asked", "outside"]
