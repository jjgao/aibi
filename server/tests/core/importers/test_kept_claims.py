"""What an operator set of what the source covers, at a re-import (SPEC §6.5, §12.3, D482).

A coverage, and what a pack writes on a descriptor, say what the source has rows of. Kept where
the importer now says another thing of it, they could be true no more, and rows that are only not
there would read as none. The domain: what is set (``SET``) by what the importer infers next
(``NEXT``). The oracle is a new import of the same survey: where the inference changed, the release
has what that has, once the re-import has asked at the descriptor; where it did not, the release
has what the operator left, and nothing is asked.

Mutants: a claim that is never asked for; what hides nothing kept; what a check does not name
kept."""

import json
from dataclasses import dataclass, replace
from functools import partial
from typing import Any

import pytest
from pydantic import TypeAdapter
from tests.core.importers.asking import given_up

import aibi
from aibi.core.schema.curation import ChangeRequest
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.output import Segment, text
from aibi.core.schema.pack_api import ImportOptions, ImportResult, PackRegistry
from aibi.core.schema.refusals import Refusal
from aibi.core.store import sessions
from aibi.core.store.store import Store

Json = dict[str, Any]
Lifecycle = Any
Birds = Any
Roots = Any
ADA = "operator:ada"
COV, TABLE = "cov:counts.checklist_id", "counts"
SEEN = ["curlew", "wren"]
"""The species that the survey has rows of, which any filter lists."""
FILTER, PROTOCOL = "/fields/record_filter", "/extensions/birds/protocol"
_ADAPTER: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)


@dataclass
class Claiming:
    """The birds importer, whose coverage has a filter of the species seen and some more, and whose
    counts name a protocol (``None``: it says nothing of it), or that proposes no coverage."""

    inner: Any
    species: list[str] | None = None
    protocol: str | None = None
    grain: str | None = None
    habitat: str = "category"
    covers: bool = True

    def import_source(self, source: Any, options: ImportOptions) -> ImportResult:
        result = self.inner.import_source(source, options)
        descriptors = [self._claim(each) for each in result.descriptors]
        kept = [each for each in descriptors if self.covers or each.id != COV]
        return replace(result, descriptors=kept)

    def _claim(self, descriptor: Descriptor) -> Descriptor:
        dumped = descriptor.model_dump(mode="json", exclude_unset=True)
        entry = dumped["curation"]["/label"]
        if descriptor.id == COV and self.species is not None:
            dumped["fields"]["record_filter"] = {"species": [*SEEN, *self.species]}
            dumped["curation"][FILTER] = entry
        if descriptor.id == TABLE and self.protocol is not None:
            dumped["extensions"] = {"birds": {"protocol": self.protocol}}
            dumped["curation"][PROTOCOL] = entry
        if descriptor.id == "sites.habitat":
            dumped["fields"]["datatype"] = self.habitat
        if descriptor.id == TABLE and self.grain is not None:
            dumped["fields"]["grain"] = self.grain
            dumped["curation"]["/fields/grain"] = entry
        return _ADAPTER.validate_python(dumped)


FIRST: Json = {"species": ["redshank"], "protocol": "stationary"}
NEXT: dict[str, Json] = {
    "the same": FIRST,
    "another filter": {**FIRST, "species": ["redshank", "robin"]},
    "no filter": {**FIRST, "species": None},
    "another protocol": {**FIRST, "protocol": "travelling"},
    "no protocol": {**FIRST, "protocol": None},
    "no coverage": {**FIRST, "covers": False},
}


def edit(descriptor: str, pointer: str, *value: Any) -> Json:
    if not value:
        return {"op": "remove", "descriptor": descriptor, "pointer": pointer}
    return {"op": "set", "descriptor": descriptor, "pointer": pointer, "value": value[0]}


SET: dict[str, tuple[str, str, Json]] = {
    "a filter set": (COV, FILTER, edit(COV, FILTER, {"species": [*SEEN, "swift"]})),
    "a filter removed": (COV, FILTER, edit(COV, FILTER)),
    "a filter confirmed": (
        COV,
        FILTER,
        {"op": "confirm", "descriptor": COV, "pointers": [FILTER]},
    ),
    "a protocol set": (TABLE, PROTOCOL, edit(TABLE, PROTOCOL, "travelling")),
    "a protocol removed": (TABLE, PROTOCOL, edit(TABLE, PROTOCOL)),
    "a protocol confirmed": (
        TABLE,
        PROTOCOL,
        {"op": "confirm", "descriptor": TABLE, "pointers": [PROTOCOL]},
    ),
}


def said(store: Store, dataset: str, descriptor: str, pointer: str) -> Any:
    """What the latest release has there; ``None`` where it has nothing."""
    latest = store.latest(dataset)
    assert latest is not None
    for each in store.descriptors(latest.manifest):
        if each.id == descriptor:
            found: Any = each.model_dump(mode="json")
            for token in pointer.split("/")[1:]:
                found = (found or {}).get(token)
            return found
    return None


def change(store: Store, dataset: str, registry: PackRegistry, made: Json) -> None:
    opened = sessions.open_session(store, dataset, ADA)
    body = ChangeRequest.model_validate({"edits": [made]})
    draft = sessions.change(
        store, dataset, opened.handle, opened.draft, body, ADA, registry=registry
    )
    sessions.publish(store, dataset, opened.handle, draft, ADA, registry=registry)


def packs(birds: Birds, claims: Json, **given: Any) -> PackRegistry:
    schemas = birds.pack.extension_schemas
    pack = replace(
        birds.pack,
        importer=Claiming(birds.importer, **claims),
        extension_schemas={**schemas, "table": schemas["dataset"]},
        **given,
    )
    return PackRegistry([pack], core_version=aibi.__version__)


def surveys(roots: Roots, birds: Birds) -> tuple[Any, Any]:
    """A survey, and the same with another count."""
    survey = birds.survey()
    first = roots.write("survey.json", json.dumps(survey).encode())
    survey["counts"][0]["count"] += 1
    return first, roots.write("later.json", json.dumps(survey).encode())


@pytest.mark.parametrize("name", SET)
def test_a_claim_of_what_is_covered_ends_with_the_inference_it_was_set_over(
    lifecycle: Lifecycle, roots: Roots, birds: Birds, name: str
) -> None:
    descriptor, pointer, made = SET[name]
    source, later = surveys(roots, birds)
    for at, (what, claims) in enumerate(NEXT.items()):
        dataset, fresh, first = f"d{at}", f"fresh{at}", packs(birds, FIRST)
        lifecycle.import_(source, dataset=dataset, registry=first, pack="birds")
        inferred = said(lifecycle.store, dataset, descriptor, pointer)
        change(lifecycle.store, dataset, first, made)
        left = said(lifecycle.store, dataset, descriptor, pointer)
        now = packs(birds, claims)
        send = partial(lifecycle.reimport, later, dataset=dataset, registry=now, pack="birds")
        _, ended = given_up(lifecycle.store, dataset, send)
        lifecycle.import_(later, dataset=fresh, registry=now, pack="birds")
        theirs = said(lifecycle.store, fresh, descriptor, pointer)
        # Without the coverage no row is read as none, so its filter's removal stays as it is.
        gone = descriptor == COV and not claims.get("covers", True) and left is not None
        # A removal of what the importer says no more has nothing to end.
        # What it says now as the operator does ends nothing either.
        changed = gone or (theirs != inferred and theirs != left)
        case = f"{name}, {what}"
        assert set(ended) == ({descriptor} if changed else set()), (case, ended)
        assert said(lifecycle.store, dataset, descriptor, pointer) == (
            theirs if changed else left
        ), case


def test_a_claim_that_no_importer_made_stays_until_one_says_otherwise(
    lifecycle: Lifecycle, roots: Roots, birds: Birds
) -> None:
    """It was set over no inference (D239), so another one is news, and is asked about as any."""
    source, later = surveys(roots, birds)
    first = packs(birds, {**FIRST, "protocol": None})
    for dataset, claims, asks in (
        ("none", {**FIRST, "protocol": None}, False),
        ("alike", {**FIRST, "protocol": "travelling"}, False),
        ("other", FIRST, True),
    ):
        lifecycle.import_(source, dataset=dataset, registry=first, pack="birds")
        change(lifecycle.store, dataset, first, edit(TABLE, PROTOCOL, "travelling"))
        now = packs(birds, claims)
        send = partial(lifecycle.reimport, later, dataset=dataset, registry=now, pack="birds")
        _, ended = given_up(lifecycle.store, dataset, send)
        assert set(ended) == ({TABLE} if asks else set()), dataset
        left = "stationary" if asks else "travelling"
        assert said(lifecycle.store, dataset, TABLE, PROTOCOL) == left


def test_what_hides_nothing_follows_the_importer_while_it_infers_anything(
    lifecycle: Lifecycle, roots: Roots, birds: Birds
) -> None:
    """A table's grain is words: an operator's is replaced by another inference, as before D482, and
    is kept where the importer has none any more."""
    source, later = surveys(roots, birds)
    grain = "/fields/grain"
    first = packs(birds, {**FIRST, "grain": "a count"})
    for dataset, claims, left in (
        ("other", {**FIRST, "grain": "a bird"}, "a bird"),
        ("none", FIRST, "one count"),
    ):
        lifecycle.import_(source, dataset=dataset, registry=first, pack="birds")
        change(lifecycle.store, dataset, first, edit(TABLE, grain, "one count"))
        now = packs(birds, claims)
        lifecycle.reimport(later, dataset=dataset, registry=now, pack="birds")
        assert said(lifecycle.store, dataset, TABLE, grain) == left


class Strict:
    """A pack's check of a release that names nothing: habitats are categories."""

    def validate_source(self, source: Any, result: Any) -> list[Refusal]:
        return []

    def validate_descriptors(self, release: Any) -> list[Refusal]:
        if release.descriptors["sites.habitat"].fields.datatype == "category":
            return []
        message: list[Segment] = [text("Habitats are categories")]
        return [Refusal(code="birds.HABITAT", path=None, message=message)]


def test_where_a_check_names_nothing_all_that_was_kept_is_asked_for(
    lifecycle: Lifecycle, roots: Roots, birds: Birds
) -> None:
    """What an operator set over an inference that is another now may be at fault, and nothing says
    what is: without all of it the release is what the importer's own proposals give."""
    source, later = surveys(roots, birds)
    first = packs(birds, {**FIRST, "habitat": "integer"}, validator=None)
    lifecycle.import_(source, registry=first, pack="birds")
    change(lifecycle.store, "d", first, edit("sites.habitat", "/fields/datatype", "string"))
    now = packs(birds, FIRST, validator=Strict())
    send = partial(lifecycle.reimport, later, registry=now, pack="birds")
    _, ended = given_up(lifecycle.store, "d", send)
    assert ended == {"sites.habitat": {"datatype"}}
    assert said(lifecycle.store, "d", "sites.habitat", "/fields/datatype") == "category"
