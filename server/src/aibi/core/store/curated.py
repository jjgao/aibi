"""What an operator set in a release, and the tables and columns that it is about (SPEC §12.3,
D476), by which a re-import tells what goes with an id that is gone: ``moves`` asks for it, and
``carry`` leaves it behind.

- What is **set**: an entry that an operator asserted; a removal, which leaves a tombstone; a
  relationship, coverage, endpoint or derived column that no importer inferred; a ``provenance``
  that the import does not give; and a table's ``withhold_under_k``, whoever set it.
- What it is **about**: the table or the column it is on, and whatever a relationship, a coverage,
  an endpoint, a derived column or a key names. A relationship is one statement of both its ends,
  so each field of it is about both.

Everything that is set **hides** (``Set.hides``) but what ``ALIKE`` lists, which is closed: each
thing on it is there with the reason why no public tool serves less by it. So a field that is new to
a model is asked for until somebody shows that. Every removal hides, a definition's too: what an
importer inferred comes back with a new id, and is served again."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import cast

from pydantic import JsonValue

from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CoverageDescriptor,
    Descriptor,
    EndpointDescriptor,
    RelationshipDescriptor,
    TableDescriptor,
    derived_inputs,
)
from aibi.core.schema.document import CoveredLeaf, ExistsLeaf, ValueLeaf, walk
from aibi.core.schema.jsonio import canonical
from aibi.core.schema.loading import load_descriptor
from aibi.core.store.gate import needed
from aibi.core.store.tombstones import Tombstone

FLAG = "/fields/withhold_under_k"
KEY = "/fields/primary_key"
CODES = "/fields/missing_codes"
ASSUMED = "/fields/assumed"
KINDS = {"rel": "relationship", "cov": "coverage", "ep": "endpoint"}


@dataclass(frozen=True)
class Set:
    """One thing that is set, and the ids of the tables and columns that it is about."""

    at: str
    """The descriptor's id, and the pointer of the field where it is one field."""
    about: frozenset[str]
    removed: bool = False
    withholds: bool = False
    hides: bool = False
    """Whether its loss can show what it kept from being served: of any other thing, an id that is
    gone is asked for by evidence alone."""


_WORDS: Mapping[str, str] = {
    "/label": "words that are shown as they are, and that search_catalog finds the dataset by",
    "/definition": "words that are shown as they are, and that search_catalog finds more by",
}
_SHOWN_AS_IT_IS = "shown as it is, and read by nothing else"
_CONCEPT = "read by search_catalog alone, which finds the dataset by its concept as well"
ALIKE: Mapping[str, Mapping[str, str]] = {
    "table": {
        **_WORDS,
        "/provenance": _SHOWN_AS_IT_IS,
        "/fields/grain": "words that are shown as they are, and that search_catalog finds more by",
        "/fields/maps_to": _CONCEPT,
        "/fields/time_origin": _SHOWN_AS_IT_IS,
    },
    "column": {
        **_WORDS,
        "/provenance": _SHOWN_AS_IT_IS,
        "/fields/concepts": _SHOWN_AS_IT_IS,
        "/fields/completeness": "shown as it is: search_catalog counts the values itself",
    },
    "relationship": {**_WORDS, "/provenance": _SHOWN_AS_IT_IS},
    "coverage": {**_WORDS, "/provenance": _SHOWN_AS_IT_IS},
    "endpoint": {**_WORDS, "/provenance": _SHOWN_AS_IT_IS, "/fields/time_origin": _SHOWN_AS_IT_IS},
}
"""By the kind of a descriptor, the pointers of what is set there that makes no public tool serve
less, each with the reason: a closed list. Whatever is not on it hides, an extension's members
among it, which a pack reads as it likes."""


def hides(kind: str, pointer: str) -> bool:
    """Whether what an operator set there can keep anything from being served. What is set on the
    dataset is D472's."""
    return kind in ALIKE and pointer not in ALIKE[kind]


def no_value(pointer: str, value: JsonValue) -> frozenset[str]:
    """The spellings that are read as no plain value by the ``CODES`` or the ``ASSUMED`` of a
    column."""
    if not isinstance(value, dict):
        return frozenset()
    return frozenset(value if pointer == CODES else cast(list[str], value.get("tokens") or ()))


def followed(pointer: str, value: JsonValue, before: JsonValue, now: JsonValue) -> JsonValue:
    """What an operator set, ``value``, over what the importer inferred ``before``, where it infers
    ``now``: as it is, but of a ``source``, which says how the file is read, what they changed in
    it alone. What they left as it was follows the file."""
    if pointer != "/fields/source":
        return value
    return _changed(value, before, now)


def _changed(value: JsonValue, before: JsonValue, now: JsonValue) -> JsonValue:
    if not (isinstance(value, dict) and isinstance(before, dict) and isinstance(now, dict)):
        return now if canonical(value) == canonical(before) else value
    absent = object()
    found: dict[str, JsonValue] = {}
    for name in {**now, **value}:
        mine, was, new = (side.get(name, absent) for side in (value, before, now))
        if mine is absent or was is absent or new is absent:
            same = (mine is was) or (
                mine is not absent
                and was is not absent
                and canonical(cast(JsonValue, mine)) == canonical(cast(JsonValue, was))
            )
            chosen = new if same else mine
        else:
            chosen = _changed(*(cast(JsonValue, each) for each in (mine, was, new)))
        if chosen is not absent:
            found[name] = cast(JsonValue, chosen)
    return found


def recalled(pointer: str, value: JsonValue, before: JsonValue, now: JsonValue) -> JsonValue:
    """What the entry of an operator's ``value`` holds as inferred, where the importer inferred
    ``before`` and infers ``now``: ``now``, so that an edit made after this has in its entry what
    was in view then. Of a ``source``, ``before`` for the members which they changed: the others
    follow the file (``followed``), and so does this."""
    return now if pointer != "/fields/source" else _changed(before, value, now)


def _whole(tombstone: Tombstone) -> Descriptor | None:
    """The descriptor whose removal ``tombstone`` records, as far as its inferences give it."""
    prefix = tombstone.descriptor.partition(":")[0]
    inferred = tombstone.inferred if isinstance(tombstone.inferred, dict) else {}
    fields: dict[str, JsonValue] = {
        pointer.removeprefix("/fields/"): value
        for pointer, value in inferred.items()
        if pointer.startswith("/fields/")
    }
    entry: JsonValue = {"status": "imported", "by": "importer:x@1", "at": "2026-01-01T00:00:00Z"}
    written: dict[str, JsonValue] = {
        "kind": KINDS.get(prefix, "column"),
        "id": tombstone.descriptor,
        "version": 1,
        "label": tombstone.descriptor,
        "fields": fields,
        "curation": dict.fromkeys(("/label", *(f"/fields/{n}" for n in fields)), entry),
    }
    return load_descriptor(canonical(written)).descriptor


def _by_id(identifier: str) -> set[str]:
    """The table and columns that a descriptor's id gives: a role is no column, and is in no
    release's columns either."""
    prefix, colon, rest = identifier.partition(":")
    if colon and prefix not in ("rel", "cov"):
        return set()
    table, _, columns = (rest if colon else identifier).partition(".")
    return {table, *(f"{table}.{column}" for column in columns.split("+") if column)}


class _About:
    """What a release's descriptors are about, its removed relationships among them."""

    def __init__(self, descriptors: Iterable[Descriptor]) -> None:
        self.relationships = {
            item.id: item for item in descriptors if isinstance(item, RelationshipDescriptor)
        }

    def of(self, item: Descriptor) -> set[str]:
        found = _by_id(item.id)
        if isinstance(item, ColumnDescriptor) and item.fields.derived is not None:
            table = item.id.partition(".")[0]
            found |= {f"{table}.{name}" for _, name in derived_inputs(item.fields.derived)}
        elif isinstance(item, RelationshipDescriptor | EndpointDescriptor):
            found |= _named([item])
        elif isinstance(item, CoverageDescriptor):
            found |= _named([item, *self._relationship(item.fields.relationship)])
            if item.fields.parent_scope is not None:
                for clause, _, _ in walk([item.fields.parent_scope], []):
                    if isinstance(clause, ValueLeaf):
                        found |= _by_id(clause.column)
                    elif isinstance(clause, ExistsLeaf | CoveredLeaf):
                        columns = clause.scope or {} if isinstance(clause, CoveredLeaf) else {}
                        found |= {clause.table, *(f"{clause.table}.{each}" for each in columns)}
                    if isinstance(clause, ValueLeaf | ExistsLeaf | CoveredLeaf) and isinstance(
                        clause.via, list
                    ):
                        for step in clause.via:
                            found |= _named(self._relationship(step.rel))
        return found

    def _relationship(self, identifier: str) -> list[RelationshipDescriptor]:
        found = self.relationships.get(identifier)
        return [] if found is None else [found]


def about(identifiers: Iterable[str], release: Mapping[str, Descriptor]) -> set[str]:
    """The tables and columns that these descriptors of ``release`` are about, a key's named."""
    items, of = [release[at] for at in identifiers if at in release], _About(release.values())
    keys = [
        _key(item.id, [*(item.fields.primary_key or ())])
        for item in items
        if isinstance(item, TableDescriptor)
    ]
    return set[str]().union(*keys, *map(of.of, items))


def _named(items: Sequence[Descriptor]) -> set[str]:
    """The tables and columns that relationships, coverages and endpoints name."""
    return {
        name
        for table, columns in needed(items).items()
        for name in (table, *(f"{table}.{column}" for column in columns))
    }


def _key(table: str, columns: JsonValue) -> set[str]:
    """The columns that a table's key names, where it has one."""
    return {f"{table}.{column}" for column in columns} if isinstance(columns, list) else set()


def set_in(
    before: Sequence[Descriptor],
    tombstones: Sequence[Tombstone],
    imported: Sequence[Descriptor],
) -> list[Set]:
    """What is set in the release that has ``before`` and ``tombstones``; ``imported`` is what the
    importer proposes now. Of a table's ``withhold_under_k: true`` whoever set it is not asked."""
    wholes = [each for each in tombstones if each.pointer == ""]
    removed = {item.id: item for item in map(_whole, wholes) if item is not None}
    about = _About([*removed.values(), *before])
    given = {item.id for item in imported if item.provenance is not None}
    items = {**removed, **{item.id: item for item in before}}
    found = [each for item in before for each in _of(item, about, imports=item.id in given)]
    for each in tombstones:
        item = items.get(each.descriptor)
        named = _by_id(each.descriptor) if item is None else about.of(item)
        if each.pointer == KEY:
            named = named | _key(each.descriptor, each.inferred)
        at = each.descriptor + each.pointer
        found.append(Set(at, frozenset(named), removed=True, hides=True))
    return found


def _of(item: Descriptor, about: _About, *, imports: bool) -> list[Set]:
    """What is set on one descriptor; ``imports``, the import gives it a ``provenance``."""
    source = isinstance(item, TableDescriptor) or (
        isinstance(item, ColumnDescriptor) and item.fields.derived is None
    )
    if item.kind == "dataset":
        return []
    if not (
        source or any("inferred" in entry.model_fields_set for entry in item.curation.values())
    ):
        return [Set(item.id, frozenset(about.of(item)), hides=True)]
    fields = {pointer for pointer, entry in item.curation.items() if entry.status == "asserted"}
    withholds = isinstance(item, TableDescriptor) and item.fields.withhold_under_k is True
    fields |= {FLAG} if withholds else set()
    fields |= {"/provenance"} if item.provenance is not None and not imports else set()
    found: list[Set] = []
    for pointer in sorted(fields):
        named = about.of(item)
        if isinstance(item, TableDescriptor) and pointer == KEY:
            named |= _key(item.id, [*(item.fields.primary_key or ())])
        found.append(
            Set(
                item.id + pointer,
                frozenset(named),
                withholds=withholds and pointer == FLAG,
                hides=pointer not in ALIKE[item.kind],
            )
        )
    return found


__all__ = [
    "ALIKE",
    "ASSUMED",
    "CODES",
    "FLAG",
    "KEY",
    "KINDS",
    "Set",
    "about",
    "followed",
    "hides",
    "no_value",
    "recalled",
    "set_in",
]
