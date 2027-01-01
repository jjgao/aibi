"""Every list an operator's answer holds, and what bounds it (SPEC D470).

A browser reads 8 MiB of an answer at most, and a write whose answer it cannot read is told as one
of which nothing is known. So each list, map and member of free JSON that the response model of an
operator route holds, and each that ``Refusals`` holds, is written down here with the limit that
bounds it, or with why it has none. The members are read from the models themselves, so that one
added later fails here until it is in ``LISTS``.
"""

import types
from enum import Enum
from typing import Any, Literal, TypeAliasType, Union, get_args, get_origin

import pytest
from fastapi.routing import APIRoute
from pydantic import BaseModel, JsonValue

from aibi.core.operator.router import operator_router
from aibi.core.schema import limits
from aibi.core.schema.operator import Refusals

Server = Any

PUBLISHED = "a part of an answer that `router._prefix` or `_ran` cuts"
QUEUE = "the queue's own filling (D250); the web client reads 9 MiB of it (D462)"
PAGE = (
    "a page of a draft's changes (D463) or descriptors (D471), or a preview (D466, D471, D490) or "
    "one descriptor of a draft (D471), which is refused over it"
)
COUNTS = "a count's refusal alone, which no operator route gives"
ITEM = "within an item, whose bytes the list that holds it counts"
A_READ = "none: one small item a release, about 73,000 of which make 8 MiB; a read, asked again"
A_LABEL = "none: a few bytes a label, over a million of which make 8 MiB"
THE_CLIS = "none: one issuance of the log, which the CLI alone reads"

LISTS: dict[str, tuple[str | None, str]] = {
    "ImportPublished.notes": ("PUBLISHED_NOTES_BYTES", PUBLISHED),
    "ImportPublished.changes": ("PUBLISHED_CHANGES_BYTES", PUBLISHED),
    "ProposersRan.proposals": ("MAX_QUEUE_ITEMS", PUBLISHED),
    "ProposersRan.skipped": ("PUBLISHED_SKIPPED_BYTES", PUBLISHED),
    "SkippedProposal.codes": ("PUBLISHED_SKIPPED_BYTES", ITEM),
    "Replaces.tables": ("REPLACES_TABLES_BYTES", PUBLISHED),
    "Replaces.importers": ("MAX_REPLACED_IMPORTERS", "past it the read is refused"),
    "CurationQueue.fields": ("MAX_QUEUE_BYTES", QUEUE),
    "CurationQueue.undeclared": ("MAX_QUEUE_BYTES", QUEUE),
    "CurationQueue.proposals": ("MAX_QUEUE_BYTES", QUEUE),
    "CurationQueue.notes": ("MAX_QUEUE_BYTES", QUEUE),
    "QueueField.value": ("MAX_QUEUE_BYTES", ITEM),
    "QueueProposal.value": ("MAX_PROPOSAL_BYTES", ITEM),
    "QueueNote.message": ("MAX_QUEUE_BYTES", ITEM),
    "QueueNote.rows": ("MAX_QUEUE_BYTES", ITEM),
    "QueueNote.not_estimable": ("MAX_QUEUE_BYTES", ITEM),
    "DraftChanges.changes": ("MAX_CHANGES_BYTES", PAGE),
    "DraftChanges.cells": ("MAX_CHANGES_BYTES", PAGE),
    "DraftChanges.statistics": ("MAX_CHANGES_BYTES", PAGE),
    "DraftChanges.accepted": ("MAX_CHANGES_BYTES", PAGE),
    "WithheldChange.on": ("MAX_CHANGES_BYTES", PAGE),
    "WithheldChange.off": ("MAX_CHANGES_BYTES", PAGE),
    "IdentifiersChange.on": ("MAX_CHANGES_BYTES", PAGE),
    "IdentifiersChange.off": ("MAX_CHANGES_BYTES", PAGE),
    "MembershipsChange.on": ("MAX_CHANGES_BYTES", PAGE),
    "MembershipsChange.off": ("MAX_CHANGES_BYTES", PAGE),
    "ReadOutChange.on": ("MAX_CHANGES_BYTES", PAGE),
    "ReadOutChange.off": ("MAX_CHANGES_BYTES", PAGE),
    "DisclosureChange.counting": ("MAX_CHANGES_BYTES", PAGE),
    "DraftSide.value": ("MAX_CHANGES_BYTES", ITEM),
    "DraftValue.value": ("MAX_CHANGES_BYTES", ITEM),
    "AcceptPreview.changes": ("MAX_CHANGES_BYTES", PAGE),
    "AcceptPreview.rebuilds": ("MAX_CHANGES_BYTES", PAGE),
    "AcceptPreview.statistics": ("MAX_CHANGES_BYTES", PAGE),
    "AcceptPreview.no_longer_accepted": ("MAX_CHANGES_BYTES", PAGE),
    "AcceptPreview.accepted_again": ("MAX_CHANGES_BYTES", PAGE),
    "EditsPreview.edits": ("MAX_CHANGES_BYTES", PAGE),
    "EditsPreview.changes": ("MAX_CHANGES_BYTES", PAGE),
    "EditsPreview.rebuilds": ("MAX_CHANGES_BYTES", PAGE),
    "EditsPreview.statistics": ("MAX_CHANGES_BYTES", PAGE),
    "EditsPreview.no_longer_accepted": ("MAX_CHANGES_BYTES", PAGE),
    "EditsPreview.accepted_again": ("MAX_CHANGES_BYTES", PAGE),
    "WithdrawPreview.labels": ("MAX_CHANGES_BYTES", PAGE),
    "WithdrawPreview.described": ("MAX_CHANGES_BYTES", PAGE),
    "TablesChange.on": ("MAX_CHANGES_BYTES", PAGE),
    "TablesChange.off": ("MAX_CHANGES_BYTES", PAGE),
    "TablesChange.otherwise": ("MAX_CHANGES_BYTES", PAGE),
    "DraftDescriptors.descriptors": ("MAX_CHANGES_BYTES", PAGE),
    "NamedBy.descriptors": ("MAX_NAMED_BY", "past it, that there are more is said (D487)"),
    "DraftDescriptorShown.fields": ("MAX_CHANGES_BYTES", PAGE),
    "DraftDescriptorShown.columns": ("MAX_CHANGES_BYTES", PAGE),
    "DraftChanged.accepted": ("MAX_CHANGE_EDITS", "one for each `accept` of the change"),
    "Datasets.datasets": (None, A_READ),
    "DatasetState.labels": (None, A_READ),
    "Withdrawn.labels": (None, A_LABEL),
    "ErasedOut.withdrawn": (None, A_LABEL),
    "DescriptorShown.descriptor": (
        None,
        "none for a descriptor an importer wrote (an edit's is bounded); a read, asked again",
    ),
    "LoggedIssuance.document": (None, THE_CLIS),
    "LoggedIssuance.params": (None, THE_CLIS),
    "LoggedIssuance.sql": (None, THE_CLIS),
    "LoggedIssuance.packs": (None, THE_CLIS),
    "Refusals.refusals": (
        "MAX_REFUSALS",
        "by their number, not their bytes: a pack's words may make 1,000 of them larger than a "
        "browser reads, so that a write that was refused is told as one of which nothing is known",
    ),
    "Refusal.message": (None, "none by itself: see `Refusals.refusals`"),
    "Refusal.alternatives": (None, "none by itself: see `Refusals.refusals`"),
    "Refusal.counts": (None, COUNTS),
    "CohortCount.readback": (None, COUNTS),
    "CohortCount.caveats": (None, COUNTS),
    "CohortCount.releases": (None, COUNTS),
    "Caveat.message": (None, COUNTS),
    "Caveat.affects": (None, COUNTS),
    "Population.unknown_by_reason": (None, COUNTS),
    "Population.unknown_by_leaf": (None, COUNTS),
    "Population.suppressed": (None, COUNTS),
    "Proportion.not_estimable": (None, COUNTS),
    "Proportion.denominator_text": (None, COUNTS),
    "Proportion.excluded": (None, COUNTS),
}


def lists_of(*models: type[BaseModel]) -> set[str]:
    """Each member of ``models``, and of every model they hold, that is a list, a map or free
    JSON, as ``Model.member``. A type it cannot read is an error, never passed over."""
    found: set[str] = set()
    walked: set[type[BaseModel]] = set()

    def walk(model: type[BaseModel]) -> None:
        if model not in walked:
            walked.add(model)
            for name, given in model.model_fields.items():
                read(f"{model.__name__}.{name}", given.annotation)

    def read(at: str, kind: Any) -> None:
        if kind is JsonValue:
            found.add(at)
        elif isinstance(kind, TypeAliasType):
            read(at, kind.__value__)
        elif (origin := get_origin(kind)) in (Union, types.UnionType):
            for part in get_args(kind):
                read(at, part)
        elif hasattr(kind, "__metadata__"):
            read(at, get_args(kind)[0])
        elif origin in (list, dict, tuple, set, frozenset):
            found.add(at)
            for part in get_args(kind):
                read(at, part)
        elif isinstance(kind, type) and issubclass(kind, BaseModel):
            walk(kind)
        elif not (
            origin is Literal
            or kind in (str, int, float, bool, type(None), ...)
            or (isinstance(kind, type) and issubclass(kind, Enum))
        ):
            raise AssertionError(f"{at}: a type this test cannot read: {kind}")

    for model in models:
        walk(model)
    return found


def test_every_list_of_an_operators_answer_is_bounded_or_says_why_not(server: Server) -> None:
    routes = [r for r in operator_router(server.services).routes if isinstance(r, APIRoute)]
    assert len(routes) == len(operator_router(server.services).routes) > 20
    models = [route.response_model for route in routes]
    assert all(isinstance(model, type) and issubclass(model, BaseModel) for model in models)
    assert lists_of(*models, Refusals) == set(LISTS)
    for member, (bound, why) in LISTS.items():
        assert why, member
        assert bound is None or isinstance(getattr(limits, bound), int), member


class _Below(BaseModel):
    deep: dict[str, int]


class _Shapes(BaseModel):
    plain: int
    optional: list[int] | None = None
    either: str | tuple[int, ...]
    free: JsonValue
    held: list[_Below]


class _Unread(BaseModel):
    odd: Any


def test_the_walk_reads_each_shape_and_no_shape_silently() -> None:
    assert lists_of(_Shapes) == {
        "_Shapes.optional",
        "_Shapes.either",
        "_Shapes.free",
        "_Shapes.held",
        "_Below.deep",
    }
    with pytest.raises(AssertionError, match="cannot read"):
        lists_of(_Unread)
