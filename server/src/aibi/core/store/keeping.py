"""What an operator set on a table or a column that is there still, at a re-import (SPEC §12.3,
D482).

Everything that is set and hides (``curated.ALIKE`` lists the rest) is in the new release as well,
or the re-import asks. ``carry`` keeps it, whatever the importer infers now. What the new data does
not allow **ends**: the importer's is taken there, or nothing, and ``asked`` refuses
(``CURATION_MOVED``) at the id of what it was set on, unless ``gives_up.settings`` names that.

``unfit`` finds, before anything is built, what the release would take and should not:

- a datatype that cannot read a cell which the importer's reads: the cell would be unknown;
- a category, or a list of them, where the importer reads text: values would be listed that it does
  not list, now or once a later file has few enough of them;
- missing codes or an assumption, set or removed, where the importer now reads a token as missing
  that neither they nor its inference before had: it would be a value;
- what a coverage says, or a pack's extension, where the importer says another thing now, or
  nothing: whether it is still true cannot be told here, and rows that are only not there would
  read as none.

``blamed`` finds the rest, from why a release was refused: the field that a refusal names, where
something set stands there; else whatever is set on the descriptor and is not what the importer
infers as well; else all that was kept against the importer, without which the release is what the
importer's own proposals give. A relationship ends whole, since each of its fields is a part of one
statement.

``lost`` decides, and by no cause: it compares what is set in the release that is replaced with the
one that was built. So what ends in a way that nobody thought of is asked for too. What is about a
table or a column that is gone is ``moves``'s to ask for (D476), and a table's
``withhold_under_k`` is ``protection``'s (D472).
"""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from typing import cast

from pydantic import JsonValue

from aibi.core.engine.data import PRESENT
from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CoverageDescriptor,
    Descriptor,
    TableDescriptor,
)
from aibi.core.schema.jsonio import canonical, unescape_token
from aibi.core.schema.output import Segment, data, text
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.carry import WAY_ON, Change
from aibi.core.store.cells import ColumnCells
from aibi.core.store.curated import FLAG, Set, followed, set_in
from aibi.core.store.sources import SourceValue
from aibi.core.store.statistics import identifiers
from aibi.core.store.tombstones import Tombstone

Reason = Sequence[Segment]
Column = Callable[[ColumnDescriptor], Iterable[SourceValue]]
"""The cells of a source column of the new import, as they are read."""
_DATATYPE, _CODES, _ASSUMED = "/fields/datatype", "/fields/missing_codes", "/fields/assumed"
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
        """The fields that are the importer's own, whatever is set there (D401): its entry in the
        place of an operator's of the same value ends nothing."""
        self.ends: dict[str, Reason] = {}
        """What ends, a descriptor's id or with a pointer, and why."""

    def _of(self, identifier: str) -> list[Set]:
        return [each for at, each in self.set.items() if at.partition("/")[0] == identifier]

    # --- What ends -------------------------------------------------------------------------------

    def unfit(self, column: Column) -> None:
        """End what the new data does not allow, though a release could be built with it."""
        for at in self.set:
            identifier, slash, rest = at.partition("/")
            was, now = self.before.get(identifier), self.imported.get(identifier)
            if isinstance(was, CoverageDescriptor) and now is None:
                if any("inferred" in each.model_fields_set for each in was.curation.values()):
                    self.ends[identifier] = _CLAIMED
            elif was is None or now is None or not slash:
                continue
            elif (
                isinstance(was, CoverageDescriptor) or rest.startswith("extensions/")
            ) and self._changed(was, now, slash + rest, absent=not self.set[at].removed):
                self.ends[at] = _CLAIMED
        for identifier, now in self.imported.items():
            was = self.before.get(identifier)
            if isinstance(now, ColumnDescriptor) and isinstance(was, ColumnDescriptor):
                for pointer in (_CODES, _ASSUMED):
                    if count := len(self._new_tokens(was, now, pointer)):
                        self.ends[identifier + pointer] = _tokens(count)
                reason = self._unread(was, now, column)
                if reason is not None:
                    self.ends[identifier + _DATATYPE] = reason

    def _changed(
        self, was: Descriptor, now: Descriptor, pointer: str, *, absent: bool = False
    ) -> bool:
        """Whether something is set there over what the importer inferred, and it infers another
        value now; or none, where that is asked for by ``absent``."""
        removed = (was.id, pointer) in self.tombstones
        entry = was.curation.get(pointer)
        over = removed or (entry is not None and "inferred" in entry.model_fields_set)
        if was.id + pointer not in self.set or not over:
            return False
        if pointer not in now.curation:
            return absent
        return canonical(self._before(was, pointer)) != canonical(_inferred(now, pointer))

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

    def _unread(
        self, was: ColumnDescriptor, now: ColumnDescriptor, column: Column
    ) -> Reason | None:
        kept, theirs = was.fields.datatype, now.fields.datatype
        if kept in (None, theirs, "string") or not self._changed(was, now, _DATATYPE):
            return None
        assert kept is not None
        if kept in ("category", "list<category>"):
            return _text(kept) if theirs == "string" else None
        coded = was.id + _CODES in self.set and was.id + _CODES not in self.ends
        codes = (was if coded else now).fields.missing_codes
        reads = ColumnCells(kept, codes)
        importer = ColumnCells(theirs, now.fields.missing_codes, now.fields.list_syntax)
        count = 0
        for value in column(now):
            before = reads.unparsed_cells
            reads.cell(value)
            if importer.cell(value).state is PRESENT and reads.unparsed_cells > before:
                count += 1
        return _cells(count, kept) if count else None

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

    def without(self, kept: Sequence[Change], refusals: Sequence[Refusal]) -> bool:
        """End all that was kept against the importer; whether there is any."""
        found = {
            each.descriptor + each.pointer
            for each in kept
            if each.happened == "kept" and each.pointer != FLAG
        } - self.ends.keys()
        self.ends |= dict.fromkeys(found, refusals[0].message if refusals else ())
        return bool(found)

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
        settled |= was.id + pointer in self.owned
        return settled and canonical(value) == canonical(_value(now, pointer))

    def reason(self, each: Set) -> Reason:
        identifier = each.at.partition("/")[0]
        ends = self.ends.get(each.at) or self.ends.get(identifier)
        return ends or (_OWNED if each.at in self.owned else _RESTS)


def asked(
    settings: Settings,
    lost: Mapping[str, Sequence[Set]],
    built: Sequence[Descriptor],
    given: Collection[str],
    release: str,
) -> list[Refusal]:
    """The refusals of a re-import that loses what is set and does not say so in ``given``;
    ``release`` is the manifest of the release that they are of."""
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
            alternatives=[text("gives_up.settings")],
        )
        for identifier, found in sorted(lost.items())
        if identifier not in given
    ]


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


def _text(datatype: str) -> Reason:
    return (
        text("the importer reads the column as text now, whose values are not listed, and "),
        data(datatype),
        text(" would list them, where they are few enough"),
    )


def _cells(count: int, datatype: str) -> Reason:
    if count == 1:
        return (text("a cell that the importer reads cannot be read as "), data(datatype))
    return (
        data(str(count)),
        text(" cells that the importer reads cannot be read as "),
        data(datatype),
    )


_COLUMN = (
    "To keep the column's values from being listed whatever it holds, set identifier on it in a "
    "curation session, and re-import once that is published: this can be given up then. "
)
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
    whole = identifier in settings.ends or all(
        each.at == identifier and not each.removed for each in found
    )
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
        # An assumption that the importer declares goes with no identifier (D450).
        said += [text(_COLUMN)] if column.fields.assumed is None else []
    return [
        *said,
        text("To publish without it, name "),
        data(identifier),
        text(" in gives_up.settings, and as expected "),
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


__all__ = ["Settings", "asked"]
