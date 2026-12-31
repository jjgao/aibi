"""The oracle of a draft's changes (SPEC D463): it rebuilds one side of the comparison from the
other and the answer's own JSON, on RFC 8785 bytes, and reads neither ``store.edits`` nor
``store.changes``.

It shares with the code under test how JSON Pointers escape (RFC 6901), the canonical form
(``schema.jsonio.canonical``) and the answer's member names, which are the contract. It holds no
list of a descriptor's members: a pointer is only a path, an object left empty by a removal is
dropped (one that is stored empty is a change of its own), and what the answer says each side held
must be what is there."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from aibi.core.schema.jsonio import canonical

Json = dict[str, Any]
Key = tuple[str, str]


@dataclass(frozen=True)
class Stored:
    """A release's descriptors by id, as stored, and its tombstones by (descriptor, pointer)."""

    descriptors: Mapping[str, Json]
    tombstones: Mapping[Key, Json]

    def written(self, *, version: bool) -> bytes:
        """Every byte that is compared; ``version`` follows from the rest and is left out where a
        side is rebuilt (D243)."""
        kept: Any = [
            {name: value for name, value in found.items() if version or name != "version"}
            for _, found in sorted(self.descriptors.items())
        ]
        tombs: Any = [[*key, value] for key, value in sorted(self.tombstones.items())]
        return canonical([kept, tombs])


def stored(descriptors: Iterable[Any], tombstones: Iterable[Any]) -> Stored:
    """The release of these descriptor models and ``Tombstone``s."""
    return Stored(
        {found.id: found.model_dump(mode="json") for found in descriptors},
        {
            (found.descriptor, found.pointer): {
                **({"inferred": found.inferred} if found.infers else {}),
                "version": found.version,
            }
            for found in tombstones
        },
    )


def _path(pointer: str) -> list[str]:
    return [token.replace("~1", "/").replace("~0", "~") for token in pointer.split("/")[1:]]


def _entry(given: Json) -> Json:
    entry = dict(given)
    if "inferred" in entry:
        assert set(entry["inferred"]) == {"value"}
        entry["inferred"] = entry["inferred"]["value"]
    return entry


def _take(descriptor: Json, pointer: str, side: Json) -> None:
    """Take a member out, which must be what ``side`` says, and the objects this leaves empty."""
    *above, last = _path(pointer)
    trail = [descriptor]
    for token in above:
        trail.append(trail[-1][token])
    assert canonical(trail[-1].pop(last)) == canonical(side["value"]), pointer
    for token, holder in reversed(list(zip(above, trail[:-1], strict=True))):
        if holder[token] == {}:
            del holder[token]
    held = descriptor["curation"].pop(pointer, None)
    said = _entry(side["entry"]) if "entry" in side else None
    assert canonical(held) == canonical(said), pointer


def _give(descriptor: Json, pointer: str, side: Json) -> None:
    *above, last = _path(pointer)
    at = descriptor
    for token in above:
        at = at.setdefault(token, {})
    assert last not in at, pointer
    at[last] = side["value"]
    if "entry" in side:
        descriptor["curation"][pointer] = _entry(side["entry"])


def rebuilt(release: Stored, changes: Iterable[Json], *, forward: bool = True) -> Stored:
    """The draft from its base and the changes, or, not ``forward``, the base from the draft."""
    one, two = ("before", "after") if forward else ("after", "before")
    gone, come = ("removed", "added") if forward else ("added", "removed")
    listed = list(changes)
    keys = [(change["descriptor"], change["pointer"]) for change in listed]
    assert keys == sorted(set(keys)), "in order, each once"
    descriptors: dict[str, Json] = json.loads(json.dumps(dict(release.descriptors)))
    tombstones = dict(release.tombstones)
    for change in listed:
        assert "too_large" not in change
        identifier, pointer = change["descriptor"], change["pointer"]
        if one in change:
            _take(descriptors[identifier], pointer, change[one])
        held = tombstones.pop((identifier, pointer), None)
        said = change.get(f"tombstone_{one}")
        assert canonical(held) == canonical(_tombstone(said)), pointer
    for change in listed:
        identifier, pointer = change["descriptor"], change["pointer"]
        if pointer == "" and change["happened"] == gone:
            left = descriptors.pop(identifier)
            assert set(left) <= {"id", "kind", "version", "curation"}, left
            assert left["curation"] == {}
        if pointer == "" and change["happened"] == come:
            assert identifier not in descriptors
            descriptors[identifier] = {"id": identifier, "kind": change["kind"], "curation": {}}
    for change in listed:
        identifier, pointer = change["descriptor"], change["pointer"]
        if two in change:
            _give(descriptors[identifier], pointer, change[two])
        said = _tombstone(change.get(f"tombstone_{two}"))
        if said is not None:
            tombstones[(identifier, pointer)] = said
    return Stored(descriptors, tombstones)


def _tombstone(given: Json | None) -> Json | None:
    if given is None:
        return None
    if "inferred" not in given:
        return dict(given)
    assert set(given["inferred"]) == {"value"}
    return {"inferred": given["inferred"]["value"], "version": given["version"]}


def agree(base: Stored, draft: Stored, changes: list[Json]) -> None:
    """The changes are all there is between the two, both ways, and none is idle."""
    assert rebuilt(base, changes).written(version=False) == draft.written(version=False)
    back = rebuilt(draft, changes, forward=False)
    assert back.written(version=False) == base.written(version=False)
    assert (changes == []) == (base.written(version=True) == draft.written(version=True))
    for change in changes:
        assert change["happened"] == happened(change), change
        same = ("before", "after"), ("tombstone_before", "tombstone_after")
        idle = all(canonical(change.get(a)) == canonical(change.get(b)) for a, b in same)
        assert not idle or change["happened"] in ("added", "removed"), change
        assert not idle or change["pointer"] == "", change


def happened(change: Json) -> str:
    """The truth table of ``happened`` (D463), from the sides the answer shows; for the
    descriptor itself, which shows none, what the answer says of it."""
    before, after = change.get("before"), change.get("after")
    if change["pointer"] == "":
        assert before is None
        assert after is None
        return str(change["happened"])
    if before is None or after is None:
        if before is None and after is None:
            return "tombstone"
        return "added" if before is None else "removed"
    if canonical(before["value"]) != canonical(after["value"]):
        return "changed"
    if canonical(before.get("entry")) != canonical(after.get("entry")):
        return "curation"
    return "tombstone"
