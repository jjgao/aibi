"""A re-import that asks for what is set and would end (SPEC D482), answered as an operator does."""

from collections.abc import Callable
from typing import Any

from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.output import DataSegment
from aibi.core.schema.refusals import Refusal
from aibi.core.store.store import Store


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
    """What the refusal names for ``gives_up.settings``: the fields that end, or ``all``."""
    return [each.data for each in refusal.alternatives or [] if isinstance(each, DataSegment)]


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
