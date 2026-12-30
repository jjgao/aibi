"""What an operator set on a table or a column that is there still, at a re-import (SPEC §12.3,
D482).

Everything that is set and hides (``curated.ALIKE`` lists the rest) is in the new release as well,
or the re-import asks. ``carry`` keeps it, whatever the importer infers now. What the new data does
not allow **ends**: the importer's is taken there, or nothing, and ``asked`` refuses
(``CURATION_MOVED``) at the id of what it was set on, unless ``gives_up.settings`` names that.

``shows`` finds what would have readers see what the importer's own reading would not have them
see. It compares two releases of the same cells: the one built, and the **plain** one, of the
importer's own proposals, each after the gate and without what that dropped.

- A setting is **moved** where the importer infers another thing there now than when it was set.
  Its entry holds that, or its tombstone, and a re-import that keeps it in silence does not write
  what it infers instead: over any number of files the last one is compared with the one that the
  operator had in view, never with the file before. For the tokens that are no value, only a new
  one moves it: fewer hide no less.
- What is moved, and says another thing than the importer does, ends by the ``Question`` of its
  field (``shown``): one that decides how cells are read, where the column is served; what relates
  tables, where both have rows; what a coverage, an endpoint or a pack's extension says, always.
- Where a column is served that the plain release has as an identifier, or the rows of a table are
  counted that it does not count, whatever is moved of what makes it so there ends (``_blamed``): a
  table's key and its columns; a relationship or a coverage, removed or dropped too, with what is
  set on either end. Where nothing accounts for it, all that is moved ends.
- So it is of a column whose values name rows in the plain release (``resolve.naming_columns``,
  D484), which no analysis reads out under a disclosure setting, and do not in the one built. What
  makes that so is on its table, on the parents of that, or relates them (``_near``). It is asked
  whether or not such a setting is made now, since one can be at any time.
- What is set and not moved is the operator's own, and is never asked for.

No cell is compared: a boolean that a kept category would list is asked for as it is.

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

from aibi.core.engine.data import PRESENT, Release, Units
from aibi.core.engine.resolve import naming_columns
from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CoverageDescriptor,
    Descriptor,
    RelationshipDescriptor,
    TableDescriptor,
    derived_inputs,
)
from aibi.core.schema.jsonio import canonical, escape_token, unescape_token
from aibi.core.schema.operator import ALL, GivesUp
from aibi.core.schema.output import Segment, data, text
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.build import Built
from aibi.core.store.carry import WAY_ON, Change
from aibi.core.store.curated import (
    ASSUMED,
    CODES,
    FLAG,
    KINDS,
    Set,
    about,
    followed,
    hides,
    no_value,
    set_in,
)
from aibi.core.store.shown import NOT_SERVED, Question, question
from aibi.core.store.statistics import identifiers
from aibi.core.store.tombstones import Tombstone

Reason = Sequence[Segment]
_IDENTIFIER = "/fields/identifier"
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


def _said(item: Descriptor | None, pointer: str) -> bytes | None:
    """What an importer infers there; ``None`` where it infers nothing."""
    entry = None if item is None else item.curation.get(pointer)
    if item is None or entry is None:
        return None
    return canonical(_inferred(item, pointer))


def _dataset(at: str) -> bool:
    """Whether a place is on the dataset, whose settings are D472's."""
    return at.partition("/")[0] == "dataset"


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
        self.ends: dict[str, Reason] = {}
        """What ends, a descriptor's id or with a pointer, and why."""
        self.places: dict[str, bool] = {}
        self.tokens: dict[str, int] = {}
        """Of what is moved by them, how many new tokens the importer reads as no value."""

    def _of(self, identifier: str) -> list[Set]:
        return [each for at, each in self.set.items() if at.partition("/")[0] == identifier]

    # --- What shows more -------------------------------------------------------------------------

    def _known(self, item: Descriptor, removed: Mapping[str, JsonValue]) -> frozenset[str]:
        """The tokens that are no value of a column by what is set there, or were by what the
        importer inferred when it was set."""
        known: set[str] = set()
        for pointer in (CODES, ASSUMED):
            known |= no_value(pointer, _value(item, pointer))
            known |= no_value(pointer, _inferred(item, pointer))
            known |= no_value(pointer, removed.get(pointer))
        return frozenset(known)

    def against(
        self, built: Sequence[Descriptor], tombstones: Sequence[Tombstone]
    ) -> dict[str, bool]:
        """What is set in ``built`` and says another thing than the importer does now, by its
        place, and whether it is moved."""
        found: dict[str, bool] = {}
        removed: dict[str, dict[str, JsonValue]] = {}
        for each in tombstones:
            removed.setdefault(each.descriptor, {})[each.pointer] = each.inferred
        for item in built:
            now, gone = self.imported.get(item.id), removed.get(item.id, {})
            places = {
                pointer: canonical(_inferred(item, pointer))
                if "inferred" in entry.model_fields_set
                else None
                for pointer, entry in item.curation.items()
                if entry.status == "asserted"
            } | {pointer: canonical(inferred) for pointer, inferred in gone.items()}
            for pointer, had in places.items():
                says = _said(now, pointer)
                value = None if pointer in gone else canonical(_value(item, pointer))
                if not hides(item.kind, pointer) or pointer == FLAG or value == says:
                    continue
                if pointer in (CODES, ASSUMED):
                    codes = None if now is None else _inferred(now, pointer)
                    if not (new := no_value(pointer, codes) - self._known(item, gone)):
                        continue
                    self.tokens[item.id + pointer] = len(new)
                    found[item.id + pointer] = True
                else:
                    found[item.id + pointer] = had != says
        kept = {item.id for item in built}
        for identifier, now in self.imported.items():
            if "" in (gone := removed.get(identifier, {})) and identifier not in kept:
                was = cast(dict[str, JsonValue], gone[""] or {})
                found[identifier] = any(
                    (canonical(was[pointer]) if pointer in was else None) != _said(now, pointer)
                    for pointer in {*was, *now.curation}
                    if hides(now.kind, pointer)
                )
        return found

    def shows(
        self,
        built: Built,
        tombstones: Sequence[Tombstone],
        imported: Callable[[], Sequence[Descriptor]],
    ) -> bool:
        """End what is moved and has readers see what the plain release would not have them see,
        whose descriptors ``imported`` gives where anything is; whether there is any."""
        self.places = self.against(built.descriptors, tombstones)
        release = {item.id: item for item in built.descriptors}
        cells = {item.id for item in built.descriptors if _holds(built, item)}
        held = cells - _identifying(built.descriptors).keys()
        served = {each for each in held if _type(release[each]) not in NOT_SERVED}
        found = self._derived(built, served)
        plain = imported() if any(self.places.values()) else built.descriptors
        for at, moved in self.places.items():
            identifier, slash, rest = at.partition("/")
            item = release.get(identifier)
            asked = question("" if item is None else item.kind, slash + rest)
            if not moved or item is None or asked in (Question.EFFECT, Question.NEVER):
                continue
            if asked in (Question.READ, Question.TOKEN):
                columns = served if asked is Question.READ else held
                table = isinstance(item, TableDescriptor)
                due = identifier in ({*map(_table, columns)} if table else columns)
                place = at
            else:
                due = asked is Question.CLAIM or _joined(built, item)
                place = identifier if asked is Question.JOIN else self._whole(at)
            if due:
                found[place] = self._reason(at, asked)
        hidden = _identifying(plain)
        for column in sorted(served & hidden.keys()):
            for source in hidden[column]:
                named = self._naming(source, column, plain)
                found |= dict.fromkeys(self._blamed(named), _bares(column))
        mine, theirs = (Units.of(side, under_k=False) for side in (built.descriptors, plain))
        for table in {*mine.allowed} - {*theirs.allowed}:
            if _rows(built, table):
                for source in [
                    each
                    for each in plain
                    if each.id == table
                    or (isinstance(each, CoverageDescriptor) and table in each.fields.tables())
                ]:
                    named = self._naming(source, table, plain)
                    found |= dict.fromkeys(self._blamed(named), _counts(table))
        typed = {each for each in cells if _type(release[each]) not in NOT_SERVED}
        for column in sorted((typed & _names(built.descriptors, plain)) - (served & hidden.keys())):
            near = _near(_table(column), [*built.descriptors, *plain])
            named = {
                at
                for at in self.places
                if {identifier := at.partition("/")[0], _table(identifier)} & near
            }
            found |= dict.fromkeys(self._blamed(named), _tells(column))
        return self._end({at: reason for at, reason in found.items() if at not in self.ends})

    def _naming(self, source: Descriptor, name: str, plain: Sequence[Descriptor]) -> set[str]:
        """What is set, by its place, of what ``source``, of the plain release, says of ``name``
        there, a column or a table."""
        if isinstance(source, ColumnDescriptor):
            return {source.id + _IDENTIFIER}
        ids = {source.id, name} | about(source, plain)
        if isinstance(source, CoverageDescriptor):
            ids.add(source.fields.relationship)
        return {at for at in self.places if at.partition("/")[0] in ids}

    def _blamed(self, named: Collection[str]) -> set[str]:
        """What ends of the places that may account for something: those that are moved; all that
        is moved where none of them is set; and nothing where they are the operator's own."""
        moved = {at for at, moved in self.places.items() if moved}
        if self.places.keys() & named:
            moved &= {*named}
        return {self._whole(at) for at in moved}

    def _whole(self, at: str) -> str:
        """A relationship ends whole, and so does what the importer does not propose."""
        identifier = at.partition("/")[0]
        now = self.imported.get(identifier)
        return identifier if now is None or isinstance(now, RelationshipDescriptor) else at

    def _derived(self, built: Built, served: Collection[str]) -> dict[str, Reason]:
        """A column that an operator derived, of one that is served no more and was: no importer
        reads it, and it would show that one's values still."""
        before = [*self.before.values()]
        was, now = _identifying(before), _identifying(built.descriptors)
        return {
            item.id: _bares(column)
            for item in built.descriptors
            if item.id in served and isinstance(item, ColumnDescriptor) and item.fields.derived
            for _, name in derived_inputs(item.fields.derived)
            if (column := f"{_table(item.id)}.{name}") in now and column not in was
        }

    def _reason(self, at: str, asked: Question) -> Reason:
        if at in self.tokens:
            return _tokens(self.tokens[at])
        identifier, slash, rest = at.partition("/")
        if asked is not Question.READ:
            covers = _kind(identifier) == "coverage"
            return _JOINS if asked is Question.JOIN else _CLAIMED if covers else _SAYS
        now = self.imported.get(identifier)
        if slash + rest != "/fields/datatype" or not isinstance(now, ColumnDescriptor):
            return _READS
        return _types(now.fields.datatype)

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
            if _kind(identifier) == "relationship" or identifier not in self.imported:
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
        found = {at.partition("/")[0] if _kind(at) == "relationship" else at for at in found}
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


def unset(settings: Settings, lost: Collection[str], given: GivesUp) -> list[Refusal]:
    """The refusals of the fields that a request gives up of an id that is asked for, at which
    nothing is set; one that is set, and holds, may be named, as where the file was changed."""
    return [
        Refusal(
            code=RefusalCode.INVALID_VALUE,
            path=f"/gives_up/settings/{escape_token(identifier)}/{index}",
            message=[
                text("Nothing is set on "),
                data(identifier),
                text(" at "),
                data(each),
                text(", so it is not given up. Name only what is asked for. Nothing was published"),
            ],
        )
        for identifier, fields in given.settings.items()
        if identifier in lost
        for index, each in enumerate(fields)
        if each != ALL and identifier + each not in settings.set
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
_SAYS: Reason = (text("the importer says otherwise now what this says of the data"),)
_OWNED: Reason = (text("the importer lays the table out itself now, and says this of it"),)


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


def _kind(at: str) -> str | None:
    """The kind of what a place is on, by its id: ``None`` of a table or a column."""
    prefix, colon, _ = at.partition("/")[0].partition(":")
    return KINDS.get(prefix) if colon else None


def _table(column: str) -> str:
    return column.partition(".")[0]


def _identifying(descriptors: Sequence[Descriptor]) -> dict[str, list[Descriptor]]:
    """The identifier columns of a release, by id, each with what makes it one."""
    found: dict[str, list[Descriptor]] = {}
    for item in descriptors:
        for table, columns in identifiers([item]).items():
            for column in columns:
                found.setdefault(f"{table}.{column}", []).append(item)
    return found


def _names(built: Sequence[Descriptor], plain: Sequence[Descriptor]) -> set[str]:
    """The columns that name rows in the plain release, with what an operator derived there, and
    not in the one that was built (D484)."""
    there = {item.id for item in plain}
    derived = [
        item
        for item in built
        if isinstance(item, ColumnDescriptor) and item.fields.derived and item.id not in there
    ]
    mine, theirs = (
        Release(dataset="", manifest="", descriptors=tuple(side), tables={})
        for side in (built, [*plain, *derived])
    )
    return {
        f"{table}.{column}"
        for table in theirs.table_ids
        for column in naming_columns(theirs, table) - naming_columns(mine, table)
    }


def _near(table: str, descriptors: Sequence[Descriptor]) -> set[str]:
    """The ids of all that ``naming_columns`` reads of a table: it and its parents, whose columns
    go with them, what relates either to any table, and what covers that."""
    links = [each for each in descriptors if isinstance(each, RelationshipDescriptor)]
    tables = {table, *(x.fields.parent_table for x in links if x.fields.child_table == table)}
    related = {x.id for x in links if {x.fields.child_table, x.fields.parent_table} & tables}
    return (
        tables
        | related
        | {
            each.id
            for each in descriptors
            if isinstance(each, CoverageDescriptor) and each.fields.relationship in related
        }
    )


def _rows(built: Built, table: str) -> int:
    reports = [*built.reports.get(table, {}).values()]
    return sum(reports[0].states.values()) if reports else 0


def _type(item: Descriptor) -> str | None:
    return item.fields.datatype if isinstance(item, ColumnDescriptor) else None


def _holds(built: Built, item: Descriptor) -> bool:
    """Whether a column has a cell that is not missing."""
    if not isinstance(item, ColumnDescriptor):
        return False
    table, _, name = item.id.partition(".")
    report = built.reports.get(table, {}).get(name)
    # Without a report nothing is known of its cells. One that the type cannot read is a cell.
    return report is None or report.states.get(PRESENT, 0) + report.unparsed_cells > 0


def _joined(built: Built, item: Descriptor) -> bool:
    """Whether a relationship has a row of either table to join, by what its columns hold."""
    if not isinstance(item, RelationshipDescriptor):
        return True
    release = {each.id: each for each in built.descriptors}
    ends = (
        (item.fields.child_table, item.fields.child_columns),
        (item.fields.parent_table, item.fields.parent_columns),
    )
    return all(
        _holds(built, release[f"{table}.{name}"]) for table, columns in ends for name in columns
    )


def _types(datatype: str | None) -> Reason:
    if datatype is None:
        return (text("the importer reads the column as no type now"),)
    if datatype == "string":
        return (text("the importer reads the column as text now, whose values are not listed"),)
    return (text("the importer reads the column as "), data(datatype), text(" now"))


_READS: Reason = (text("the importer reads the column otherwise now"),)
_JOINS: Reason = (text("the importer relates the tables otherwise now, or not at all"),)


def _bares(column: str) -> Reason:
    return (
        text("the importer makes "),
        data(column),
        text(" an identifier now, whose values are not listed, and with this they would be"),
    )


def _tells(column: str) -> Reason:
    return (
        text("by what the importer says now the values of "),
        data(column),
        text(
            " tell the rows of its table apart, so that no analysis gives them under a disclosure "
            "setting, and with this they would be given"
        ),
    )


def _counts(table: str) -> Reason:
    return (
        text("the importer gives "),
        data(table),
        text(" no key now, or says that it only tells what was covered: its rows are not counted "),
        text("as units then, and with this they would be"),
    )


_COLUMN = (
    "To keep the column's values from being listed whatever it holds, set identifier on it in a "
    "curation session, and re-import once that is published. "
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
    if any(each.at.endswith((CODES, ASSUMED)) for each in found):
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


__all__ = ["Settings", "asked", "outside", "unset"]
