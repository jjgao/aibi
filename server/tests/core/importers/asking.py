"""A re-import that asks for what is set and would end (SPEC D482), answered as an operator does."""

from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Any

from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.output import DataSegment
from aibi.core.schema.refusals import Refusal
from aibi.core.store.store import Store

ANY_OF = "gives_up.settings, any one of"
"""What a refusal names of what may be at fault."""
TRIED = "given up already, and not enough"
"""And of what the request gave up, after which the release was refused again."""


def fields(refusal: Refusal) -> set[str]:
    """The fields that a refusal says would end, an extension's member as ``extensions/…``; all of
    a descriptor as ``*``."""
    named = [
        part.data.partition("/")[2] for part in refusal.message if isinstance(part, DataSegment)
    ]
    return {
        each.removeprefix("fields/")
        for each in named
        if each.startswith(("fields/", "extensions/"))
    } or {"*"}


def ends(refusal: Refusal) -> list[str]:
    """What the refusal names for ``gives_up.settings``: the fields that end, or ``all``, and those
    of which any one can be enough."""
    return ending(refusal.model_dump(mode="json"))


def ending(refusal: Mapping[str, Any]) -> list[str]:
    """``ends`` of a refusal as the wire has it."""
    found = answers(refusal)
    return [*found.get("gives_up.settings", ()), *found.get(ANY_OF, ())]


def answers(refusal: Mapping[str, Any]) -> dict[str, list[str]]:
    """What a refusal's ``alternatives`` name for each member of the request."""
    found: dict[str, list[str]] = {}
    for each in refusal["alternatives"]:
        if "text" in each:
            found[each["text"]] = []
        else:
            found[[*found][-1]].append(each["data"])
    return found


def keeping(refusals: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The members of a request that keeps all that ``refusals`` say can be kept."""
    asked = {each["path"].removeprefix("/descriptors/"): answers(each) for each in refusals}
    keeps = {at: each["keeps"] for at, each in asked.items() if "keeps" in each}
    reads = {one for each in asked.values() for one in each.get("read", ())}
    assert len(reads) <= 1, "one source"
    return {"keeps": keeps, "read": reads.pop()} if keeps else {}


def tries(
    refusals: Sequence[Mapping[str, Any]], had: Mapping[str, Any]
) -> Iterator[dict[str, Any]]:
    """The members of each request that gives up what ``refusals`` say ends and one thing of what
    they say may be at fault, and then that beside what was not enough; and that keeps all else that
    can be, as ``had`` keeps and gives up what is not asked for again."""
    asked = {each["path"].removeprefix("/descriptors/"): answers(each) for each in refusals}
    may = [(at, one) for at, each in asked.items() for one in each.get(ANY_OF, ())]
    tried = [(at, one) for at, each in asked.items() for one in each.get(TRIED, ())]
    old = {of: each for of, each in had.get("keeps", {}).items() if of not in asked}
    given = had.get("gives_up", {}).get("settings", {})
    given = {of: each for of, each in given.items() if of not in asked}
    kept = keeping(refusals) if had else {}
    kept = {**had, **kept, "keeps": {**old, **kept.get("keeps", {})}}
    for beside in ([], tried) if tried else ([],):
        for option in may or [("", "")]:
            ups = {of: [*each.get("gives_up.settings", ())] for of, each in asked.items()}
            for at, one in (option, *beside):
                ups[at] = [*ups.get(at, ()), *([one] if one else ())]
            ups = given | {of: each for of, each in ups.items() if each}
            keeps = {
                of: [each for each in fields_ if each not in ups.get(of, ())]
                for of, fields_ in kept["keeps"].items()
            }
            keeps = {of: each for of, each in keeps.items() if each}
            yield {
                "gives_up": {"settings": ups},
                **({"keeps": keeps, "read": kept["read"]} if keeps else {}),
            }


def given_up(
    store: Store, dataset: str, send: Callable[..., Any]
) -> tuple[Any, dict[str, set[str]]]:
    """What ``send`` publishes, and what it asked for and was given up: the fields by descriptor.

    ``send`` takes ``reimport_dataset``'s ``gives_up`` and ``expected``. A refusal that asks for
    nothing set is raised, and so is one that comes after the answer."""
    try:
        return send(), {}
    except ImportRefused as error:
        if {str(each.code) for each in error.refusals} != {"CURATION_MOVED"}:
            raise
        asked = {str(each.path).removeprefix("/descriptors/"): each for each in error.refusals}
    latest = store.latest(dataset)
    assert latest is not None
    published = send(
        gives_up=GivesUp(settings={at: ends(asked[at]) for at in asked}), expected=latest.manifest
    )
    return published, {at: fields(each) for at, each in asked.items()}
