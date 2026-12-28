"""How the core gave tables their ids before D238 was amended, written out for the tests: always the
smallest free id, and the order of a name's tables read from their suffixes alone. A release that
is already published was made so."""

import itertools
import re
from collections.abc import Iterable, Sequence
from typing import Any, Literal

from aibi.core.importers import files, run
from aibi.core.schema.ids import normalise

Kind = Literal["table", "column"]


def marks(names: Sequence[str]) -> list[tuple[str, int]]:
    """Each name with how many equal ones come before it."""
    return [(name, names[:at].count(name)) for at, name in enumerate(names)]


def smallest_free(
    names: Iterable[str], kind: Kind, previous: Sequence[tuple[str, str]] | None = None
) -> list[str]:
    names, previous = list(names), previous or ()
    before: dict[tuple[str, int], str] = {}
    for mark, (_, found) in zip(marks([n for n, _ in previous]), previous, strict=True):
        before[mark] = found
    taken = {before[mark] for mark in marks(names) if mark in before}
    if kind == "table":
        taken.add("dataset")
    ids: list[str] = []
    for position, mark in enumerate(marks(names), start=1):
        if mark in before:
            ids.append(before[mark])
            continue
        base = normalise(mark[0]) or f"{kind[0]}_{position}"
        base = f"{kind[0]}_{base}"[:64].rstrip("_") if base[0].isdigit() else base
        numbered = (base[: 63 - len(str(n))].rstrip("_") + f"_{n}" for n in itertools.count(2))
        ids.append(next(found for found in itertools.chain([base], numbered) if found not in taken))
        taken.add(ids[-1])
    return ids


def by_suffix(name: str, identifier: str, _kind: Any = None) -> int:
    """The number an id ends in, 0 for the name's own id and for one without a number."""
    base = normalise(name)
    if identifier == (f"t_{base}"[:64].rstrip("_") if base[:1].isdigit() else base):
        return 0
    found = re.search(r"_([0-9]+)$", identifier)
    return int(found[1]) if found else 0


def told(names: Sequence[str], ids: Sequence[str]) -> list[tuple[str, str]]:
    """What the next import was told of a release's tables, which it found by id."""
    found = sorted(zip(names, ids, strict=True), key=lambda pair: pair[1])
    return sorted(found, key=lambda pair: (pair[0], by_suffix(*pair)))


def install(patch: Any) -> None:
    """Import as before D238 was amended, while ``patch`` holds: ids, and the order that a re-import
    reads."""

    def kept(_names: Any, previous: Any, *_: Any) -> Any:
        return previous

    def names(given: Any, kind: Kind, previous: Any = None, kept: Any = None) -> list[str]:
        return smallest_free(given, kind, kept if kind == "table" else previous)

    patch.setattr(files, "kept_ids", kept)
    patch.setattr(files, "normalise_names", names)
    patch.setattr(run, "assignment_order", by_suffix)
