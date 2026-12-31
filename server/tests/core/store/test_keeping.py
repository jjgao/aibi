"""What is asked for of what an operator set (``store.keeping``, SPEC D482): whatever is moved, on
every field that the models have, and nothing else; and what a kept one comes to.

**The domain** of ``test_what_is_moved``: each field of the models of each kind, whatever its type,
an extension's member and a field that no model has, by what the operator did (``DID``), by what
the importer inferred there before, and by what it infers now. **The oracle** is the rule in a
line: the inference is another, and what is set is not what is inferred now; only the fields that
``curated.ALIKE`` lists, the ``withhold_under_k`` of a table and the dataset are left out.

Mutants: any field, or a kind, left out; a removal, or a value that is not over an inference; what
agrees asked for; an inference that is gone, or new, taken for the same; a kept inference not
recorded, or that of another field."""

import itertools
from collections.abc import Iterator
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, cast

import pytest
from pydantic import TypeAdapter
from tests.core.store.test_carry import (
    AT,
    IMPORTER,
    OPERATOR,
    asserted,
    column,
    coverage,
    described,
    relationship,
    release,
    table,
)

from aibi.core.schema.descriptors import (
    ColumnFields,
    CoverageFields,
    Descriptor,
    EndpointFields,
    RelationshipFields,
    TableFields,
)
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.output import TextSegment, data, text
from aibi.core.schema.refusals import Refusal
from aibi.core.store.carry import WAY_ON, carry_forward
from aibi.core.store.curated import ALIKE, followed
from aibi.core.store.keeping import Settings, asked, read_digest, unset
from aibi.core.store.manifest import Manifest, SourceEntry
from aibi.core.store.tombstones import Tombstone

MODELS: dict[str, tuple[str, type[Any]]] = {
    "table": ("p", TableFields),
    "column": ("p.age", ColumnFields),
    "relationship": ("rel:c.p_id", RelationshipFields),
    "coverage": ("cov:c.p_id", CoverageFields),
    "endpoint": ("ep:os", EndpointFields),
}
OF = [
    *(
        (kind, f"/fields/{name}")
        for kind, (_, model) in MODELS.items()
        for name in model.model_fields
        if name != "withhold_under_k"
    ),
    *((kind, at) for kind in MODELS for at in ("/extensions/x/y", "/fields/new", "/definition")),
]
DID = ("set", "removed", "nothing")
LINKED = {"table": "listed", "parent_columns": {"id": "p_id"}}
VALUES: dict[str, list[Any]] = {
    "table.grain": ["One.", "Two.", "Three."],
    "table.role": ["entity", "event", "link"],
    "table.primary_key": [["id"], ["age"], ["age", "id"]],
    "table.maps_to": [{"concept": f"x:{each}"} for each in "abc"],
    "table.time_origin": ["x:a", "x:b", "x:c"],
    "table.source": [{"kind": "file", "name": n, "original_name": f"{n}.csv"} for n in "abc"],
    "column.datatype": ["integer", "string", "category"],
    "column.units": ["d", "a", "1"],
    "column.range": [{"min": 0, "max": each} for each in (1, 2, 3)],
    "column.permissible_values": [{"values": [{"value": each}]} for each in "abc"],
    "column.missing_codes": [{"NA": "UNKNOWN"}, {"NA": "NOT_APPLICABLE"}, {"-": "UNKNOWN"}],
    "column.identifier": [True, False, True],
    "column.concepts": [
        [{"system": "S", "code": each, "label": "L", "relation": "exact"}] for each in "abc"
    ],
    "column.maps_to": [{"concept": f"x:{each}"} for each in "abc"],
    "column.derived": [{"op": "value_map", "input": "id", "map": {"a": each}} for each in "abc"],
    "column.list_syntax": [{"format": "delimited", "delimiter": each} for each in ";|/"],
    "column.completeness": ["complete", "partial", "unknown"],
    "column.source": [{"original_name": each} for each in "abc"],
    "column.absent": [["a"], ["b"], ["c"]],
    "column.assumed": [{"value": "x", "tokens": [each]} for each in "abc"],
    "relationship.child_table": ["c", "p", "q"],
    "relationship.child_columns": [["p_id"], ["id"], ["other"]],
    "relationship.parent_table": ["p", "c", "q"],
    "relationship.parent_columns": [["id"], ["age"], ["other"]],
    "relationship.cardinality": ["many-to-one", "one-to-one", "many-to-one"],
    "relationship.role": ["a", "b", "c"],
    "coverage.relationship": ["rel:c.p_id", "rel:c.id", "rel:p.id"],
    "coverage.parents": ["all", LINKED, {**LINKED, "table": "other"}],
    "coverage.record_filter": [{"kind": [each]} for each in "abc"],
    "coverage.parent_scope": [
        {"kind": "value", "column": "p.age", "op": ">", "value": each} for each in (1, 2, 3)
    ],
    "endpoint.table": ["p", "c", "q"],
    "endpoint.time_column": ["age", "id", "other"],
    "endpoint.status_column": ["age", "id", "other"],
    "endpoint.event_coding": [{"event": [each], "censored": ["0"]} for each in "abc"],
    "endpoint.time_origin": ["x:a", "x:b", "x:c"],
    "endpoint.entry": ["at_origin", {"column": "age"}, {"column": "id"}],
    "endpoint.maps_to": [{"concept": f"x:{each}"} for each in "abc"],
}
"""Three values of each field that a model has: a field that is new fails until it is here."""
ENDPOINT = described("endpoint", "ep:os", {"table": "p", "time_column": "age"})
RELEASE = release(coverage("rel:c.p_id"), ENDPOINT)


def _with(item: Descriptor, at: str, value: Any, entry: dict[str, Any] | None) -> Descriptor:
    """The descriptor with a value at a field, and nothing else that its model wants with it."""
    [_, member, name, *rest] = [*at.split("/"), ""]
    curation = {each: one for each, one in item.curation.items() if each != at}
    if entry is not None:
        given = {"status": "asserted", "at": AT, **entry}
        by = OPERATOR if given["status"] == "asserted" else IMPORTER
        curation[at] = type(item.curation["/label"]).model_validate({"by": by, **given})
    said: dict[str, Any] = {"curation": curation}
    model = MODELS[item.kind][1]
    field = model.model_fields.get(name) if member == "fields" else None
    if field is not None and (value is not None or not field.is_required()):
        typed = TypeAdapter(field.annotation).validate_python(value)
        said["fields"] = item.fields.model_copy(update={name: typed})
    elif member == "extensions":
        said["extensions"] = {} if value is None else {name: {rest[0]: value}}
    elif member != "fields":
        said[member] = value
    return item.model_copy(update=said)


def _cases(kind: str) -> Iterator[tuple[str, str, Any, Any, Any]]:
    for of, at in OF:
        if of != kind:
            continue
        values = VALUES.get(f"{kind}.{at.removeprefix('/fields/')}", ["a", "b", "c"])
        says = (None, *values[:2])
        for did, before, now in itertools.product(DID, says, says):
            if did == "removed" and before is None:
                continue  # Nothing was there to remove.
            if did == "set" and at == "/fields/new":
                continue  # A field that no model has holds no value.
            for value in values if did == "set" else (None,):
                yield at, did, before, now, value


@pytest.mark.parametrize("kind", MODELS)
def test_what_is_moved(kind: str) -> None:
    identifier, _ = MODELS[kind]
    seen: set[bool] = set()
    for at, did, before, now, value in _cases(kind):
        [item] = [each for each in RELEASE if each.id == identifier]
        held = {} if before is None else {"inferred": before}
        was = _with(item, at, value, held if did == "set" else None)
        says = _with(
            item, at, now, None if now is None else {"inferred": now, "status": "proposed"}
        )
        tombstones = [Tombstone(identifier, at, before, 1)] if did == "removed" else []
        rest = [each for each in RELEASE if each.id != identifier]
        settings = Settings([was, *rest], tombstones, [says, *rest])
        # Of a removal there is nothing to ask where nothing is inferred: the field stays out.
        moved = did != "nothing" and at not in ALIKE[kind] and before != now
        moved &= now is not None if did == "removed" else value != now
        if at == "/fields/source" and did == "set":
            # What they left as it was follows the file.
            moved &= before is None or now is None or followed(at, value, before, now) != now
        place = identifier if kind == "relationship" else identifier + at
        assert settings.moved == ({place} if moved else set()), (at, did, before, now, value)
        assert settings.ends == settings.moved
        seen.add(moved)
    assert seen == {True, False}


def test_every_kind_is_in_the_domain() -> None:
    assert MODELS.keys() == ALIKE.keys()


OTHER = {"rel:c.p_id": "q", "cov:c.p_id": "rel:c.id", "ep:os": "c"}
"""Another value of the first field of each."""


@pytest.mark.parametrize("identifier", ["rel:c.p_id", "cov:c.p_id", "ep:os"])
@pytest.mark.parametrize("did", ["set", "removed", "own"])
def test_what_the_importer_proposes_or_no_more_is_moved_whole(identifier: str, did: str) -> None:
    [item] = [each for each in RELEASE if each.id == identifier]
    rest = [each for each in RELEASE if each.id != identifier]
    inferred = {at: entry.inferred for at, entry in item.curation.items()}
    first = next(each for each in item.curation if each != "/label")
    if did == "set":
        was = asserted(item, first)
        assert Settings([was, *rest], [], [*rest, item]).moved == set()
        assert Settings([was, *rest], [], rest).moved == {identifier}
        return
    if did == "own":
        for each in (True, False):
            own = _with(item, first, OTHER[identifier], {}) if each else item
            entries = {at: e.model_copy() for at, e in own.curation.items()}
            for entry in entries.values():
                entry.model_fields_set.discard("inferred")
            own = own.model_copy(update={"curation": entries})
            moved = Settings([own, *rest], [], [*rest, item]).moved
            assert moved == {*([identifier] if each else [])}
            assert Settings([own, *rest], [], rest).moved == set(), "it is the operator's own"
        return
    for other, moved in (({}, False), ({first: "another"}, True), ({"/label": "x"}, False)):
        tombstone = Tombstone(identifier, "", {**inferred, **other}, 1)
        settings = Settings(rest, [tombstone], [*rest, item])
        assert settings.moved == ({identifier} if moved else set())
        assert Settings(rest, [tombstone], rest).moved == set()
    less = {at: value for at, value in inferred.items() if at != first}
    tombstone = Tombstone(identifier, "", less, 1)
    assert Settings(rest, [tombstone], [*rest, item]).moved == {identifier}, "a field came new"
    tombstone = Tombstone(identifier, "", {**inferred, "/fields/more": "x"}, 1)
    assert Settings(rest, [tombstone], [*rest, item]).moved == {identifier}, "and one went"
    tombstone = replace(tombstone, infers=False)
    assert Settings(rest, [tombstone], [*rest, item]).moved == {identifier}, "it came new"


def _kept(
    before: list[Descriptor], tombstones: list[Tombstone], imported: list[Descriptor], *at: str
) -> tuple[dict[str, Any], tuple[Tombstone, ...]]:
    """What a re-import has that keeps ``at``: held to ask nothing again of the same inference,
    and once more where the importer infers what it did before."""
    keeps = {each.partition("/")[0]: ["/" + each.partition("/")[2]] for each in at if "/" in each}
    keeps |= {each: ["all"] for each in at if "/" not in each}
    settings = Settings(before, tombstones, imported, keeps=keeps)
    assert settings.moved == settings.kept == {*at}
    carried = carry_forward(*settings.over(before, tombstones), imported, settings.ends)
    assert not settings.lost(carried.descriptors, carried.tombstones)
    again = Settings(carried.descriptors, carried.tombstones, imported)
    assert again.moved == set(), "asked of the same inference again"
    twice = carry_forward(*again.over(carried.descriptors, carried.tombstones), imported)
    assert (twice.descriptors, twice.tombstones, twice.changes) == (
        carried.descriptors,
        carried.tombstones,
        (),
    )
    return {each.id: each for each in carried.descriptors}, carried.tombstones


def test_a_kept_value_holds_the_new_inference() -> None:
    now = release(age="string")
    was = release(age="integer")
    held = [asserted(each, "/fields/datatype") if each.id == "p.age" else each for each in was]
    found, _ = _kept(held, [], now, "p.age/fields/datatype")
    entry = found["p.age"].curation["/fields/datatype"]
    assert (found["p.age"].fields.datatype, entry.status) == ("integer", "asserted")
    assert entry.inferred == "string"
    assert Settings([*found.values()], [], was).moved == set(), "it is what is inferred again"
    assert Settings([*found.values()], [], release(age="date")).moved == {"p.age/fields/datatype"}


def test_a_value_that_is_kept_over_nothing_is_the_operator_s_own() -> None:
    [age] = [each for each in release() if each.id == "p.age"]
    rest = [each for each in release() if each.id != "p.age"]
    now = [*rest, described("column", "p.age", {})]
    found, _ = _kept([*rest, asserted(age, "/fields/datatype")], [], now, "p.age/fields/datatype")
    entry = found["p.age"].curation["/fields/datatype"]
    assert found["p.age"].fields.datatype == "integer"
    assert "inferred" not in entry.model_fields_set
    assert Settings([*found.values()], [], release(age="date")).moved == {"p.age/fields/datatype"}


def test_a_kept_removal_holds_the_new_inference() -> None:
    was = [described("column", "p.age", {}), *(e for e in release() if e.id != "p.age")]
    tombstone = Tombstone("p.age", "/fields/datatype", "integer", 1)
    found, [stands] = _kept(was, [tombstone], release(age="string"), "p.age/fields/datatype")
    assert found["p.age"].fields.datatype is None
    assert stands.inferred == "string"


def test_a_relationship_is_kept_whole() -> None:
    """With what the importer says of it now where it says anything, and without what is new: a
    field that they did not have there is none that they kept."""
    was = release()
    [link] = [each for each in was if each.id == "rel:c.p_id"]
    rest = [each for each in was if each.id != "rel:c.p_id"]
    other = described(
        "relationship",
        link.id,
        {**link.fields.model_dump(exclude_unset=True), "cardinality": "one-to-one"},
    )
    other = _with(other, "/definition", "x", {"status": "proposed", "inferred": "x"})
    held = asserted(link, "/fields/cardinality")
    found, [tombstone] = _kept([*rest, held], [], [*rest, other], link.id)
    assert found[link.id].fields.model_dump() == link.fields.model_dump()
    assert found[link.id].curation["/fields/cardinality"].inferred == "one-to-one"
    assert (tombstone.key, tombstone.inferred, tombstone.infers) == (
        (link.id, "/definition"),
        "x",
        True,
    )
    mine = Tombstone(link.id, "/definition", "w", 7)
    _, [stands] = _kept([*rest, held], [mine], [*rest, other], link.id)
    assert (stands.inferred, stands.version) == ("x", 7), "a field that they removed before"
    found, _ = _kept([*rest, held], [], rest, link.id)
    assert found[link.id].fields == link.fields
    assert all("inferred" not in e.model_fields_set for e in found[link.id].curation.values())
    removed = Tombstone(link.id, "", {"/fields/cardinality": "many-to-one"}, 1)
    found, [stands] = _kept(rest, [removed], [*rest, other], link.id)
    assert link.id not in found
    assert isinstance(stands.inferred, dict)
    assert stands.inferred["/fields/cardinality"] == "one-to-one"


def test_what_is_kept_of_a_source_follows_the_file() -> None:
    def of(name: str = "Age", says: str = "x") -> list[Descriptor]:
        source = {"original_name": name, "metadata": {"m": says}}
        own = described("column", "p.age", {"datatype": "integer", "source": source})
        return [own if each.id == "p.age" else each for each in release()]

    mine = {"original_name": "Years", "metadata": {"m": "x"}}
    held = [asserted(e, "/fields/source", mine) if e.id == "p.age" else e for e in of()]
    assert Settings(held, [], of(says="y")).moved == set(), "they did not say another there"
    found, _ = _kept(held, [], of("AGE", "y"), "p.age/fields/source")
    source = found["p.age"].fields.source
    assert (source.original_name, source.metadata) == ("Years", {"m": "y"})


def test_what_the_importer_owns_is_not_kept() -> None:
    held = [asserted(e, "/fields/primary_key", ["age"]) if e.id == "p" else e for e in release()]
    imported = [table("p", ["id", "age"]) if e.id == "p" else e for e in release()]
    at = "p/fields/primary_key"
    keeps = {"p": ["/fields/primary_key"]}
    assert Settings(held, [], imported, keeps=keeps).ends == set()
    settings = Settings(held, [], imported, [at], keeps)
    assert (settings.moved, settings.ends) == ({at}, {at})
    assert settings.how(settings.set[at]) == "fails"


def test_a_check_s_reason_names_ids_and_nothing_else() -> None:
    """A check may name a cell or a token besides (``test_no_token_is_in_a_refusal``); and the way
    on that the carry names is another than the question's."""
    held = [asserted(e, "/fields/datatype") if e.id == "p.age" else e for e in release()]
    said = [text("Of "), data("p.age"), text(" and "), data("c.p_id"), text(": "), data("N/A")]
    refusal = Refusal(
        code="INVALID_VALUE", path="/descriptors/p.age/fields/datatype", message=[*said, WAY_ON]
    )
    settings = Settings(held, [], release(age="string"), keeps={"p.age": ["all"]})
    assert settings.blamed([refusal])
    reason = settings.reason(settings.set["p.age/fields/datatype"])
    assert [*reason] == [*said[:-1], text("a value")]


def test_what_is_refused_is_not_kept() -> None:
    held = [asserted(e, "/fields/datatype") if e.id == "p.age" else e for e in release()]
    at = "p.age/fields/datatype"
    settings = Settings(held, [], release(age="string"), keeps={"p.age": ["all"]})
    assert settings.ends == set()
    refusal = Refusal(code="INVALID_VALUE", path="/descriptors/" + at, message=[])
    assert settings.blamed([refusal])
    assert settings.ends == {at}
    assert settings.how(settings.set[at]) == "fails"
    assert not settings.blamed([refusal]), "it ends once"


def test_a_refusal_is_laid_at_what_differs_from_the_importer_s() -> None:
    """Of a refusal at a field that nothing is set at, what the importer reads otherwise can be at
    fault, and never what it agrees with: without that, it says the same."""
    [age] = [each for each in release() if each.id == "p.age"]
    both = asserted(asserted(age, "/fields/datatype"), "/fields/units", "year")
    path = "/descriptors/p.age/fields/range"
    refusal = Refusal(code="INVALID_VALUE", path=path, message=[])
    settings = Settings([both], [], [age])
    assert settings.moved == set()
    assert settings.blamed([refusal])
    assert settings.ends == {"p.age/fields/units"}
    assert not settings.blamed([refusal])


def test_a_refusal_names_a_field_and_not_one_whose_name_begins_as_it_does() -> None:
    """The one that it names is known to be at fault; of the other it is not said."""
    [age] = [each for each in release() if each.id == "p.age"]
    for name in ("a", "ab"):
        age = _with(age, f"/extensions/x/{name}", 1, {})
    settings = Settings([age], [], release())
    at = "p.age/extensions/x/ab"
    refusal = Refusal(code="INVALID_VALUE", path=f"/descriptors/{at}/of", message=[])
    assert settings.blamed([refusal])
    assert (settings.refused.keys(), settings.ends, settings.may) == ({at}, {at}, {})


def test_what_is_refused_once_something_only_may_be_at_fault_is_no_more_certain() -> None:
    """And what went with it is not asked for: it can stay where less ends."""
    own = {"/fields/units": "year", "/fields/range": {"min": 0, "max": 1}}
    held = release()
    for at, value in own.items():
        held = [asserted(e, at, value) if e.id == "p.age" else e for e in held]
    held = [asserted(e, "/fields/role", "event") if e.id == "p" else e for e in held]
    settings = Settings(held, [], release())
    first = Refusal(code="INVALID_VALUE", path="/descriptors/p/fields/grain", message=[])
    named = Refusal(code="INVALID_VALUE", path="/descriptors/p.age/fields/units", message=[])
    assert settings.blamed([first])
    assert settings.blamed([named])
    assert (settings.refused, settings.may.keys()) == ({}, {"p/fields/role", "p.age/fields/units"})
    lost = [each.at for some in settings.lost(release(), []).values() for each in some]
    assert sorted(lost) == ["p.age/fields/units", "p/fields/role"]


def test_what_a_request_gives_up_by_an_id_alone_is_what_is_asked_about_on_it() -> None:
    """A field that is named goes at the first refusal, and so does a descriptor that ends whole; of
    another id the rest is not lost for a refusal that has nothing to do with it."""
    held = release()
    for of, at, value in (
        ("p.age", "/fields/units", "year"),
        ("p.age", "/fields/range", {"min": 0, "max": 1}),
        ("p", "/fields/role", "event"),
        ("rel:c.p_id", "/fields/cardinality", "one-to-one"),
    ):
        held = [asserted(e, at, value) if e.id == of else e for e in held]
    gives = {"p.age": ["all"], "rel:c.p_id": ["all"]}
    settings = Settings(held, [], release(), gives=gives)
    table_s = Refusal(code="INVALID_VALUE", path="/descriptors/p/fields/grain", message=[])
    column_s = Refusal(code="INVALID_VALUE", path="/descriptors/p.age/fields/derived", message=[])
    assert settings.blamed([table_s])
    assert (settings.ends, settings.may) == ({"rel:c.p_id"}, {})
    assert settings.blamed([column_s])
    assert settings.ends == {"rel:c.p_id", "p.age/fields/units", "p.age/fields/range"}
    assert settings.may == {}, "it was given up, so it is not asked about"
    assert settings.blamed([table_s])
    assert settings.may.keys() == {"p/fields/role"}


def test_what_is_set_on_a_relationship_may_be_why_it_is_refused() -> None:
    """At a field that nothing is set at, with what is set on its tables and columns."""
    own = ("/fields/cardinality", "one-to-one")
    fields = relationship("c", "p_id", "p").fields.model_dump(mode="json", exclude_none=True)
    link = described("relationship", "rel:c.p_id", fields, status="imported")
    now = [link if each.id == link.id else each for each in release()]
    held = [asserted(e, *own) if e.id == link.id else e for e in now]
    held = [asserted(e, "/fields/role", "event") if e.id == "p" else e for e in held]
    held = [asserted(e, "/fields/units", "year") if e.id == "p.age" else e for e in held]
    settings = Settings(held, [], now)
    at = "/descriptors/rel:c.p_id/fields/parent_columns"
    assert settings.blamed([Refusal(code="INVALID_VALUE", path=at, message=[])])
    assert settings.may.keys() == {"rel:c.p_id", "p/fields/role"}


def test_an_operator_s_word_that_holds_what_the_importer_only_proposes_is_why() -> None:
    """The carry drops a proposal that does not hold, but from no descriptor on which something is
    set, whatever that is and though the importer says the same. What the importer declares is
    refused without that word too."""
    link = ("relationship", "rel:c.p_id", relationship("c", "p_id", "p").fields)
    cover = ("coverage", "cov:c.p_id", coverage("rel:c.p_id").fields)
    rest = [each for each in release() if each.id != "rel:c.p_id"]
    for (kind, identifier, fields), at, refused_at, known in (
        (link, "/fields/cardinality", "/fields/child_columns", {"rel:c.p_id"}),
        (cover, "/fields/parents", "/fields/relationship", set[str]()),
    ):
        for status in ("proposed", "imported"):
            given = fields.model_dump(mode="json", exclude_none=True)
            item = described(kind, identifier, given, status=status)
            settings = Settings([*rest, asserted(item, at)], [], [*rest, item])
            path = f"/descriptors/{identifier}{refused_at}"
            refusal = Refusal(code="INVALID_VALUE", path=path, message=[])
            assert not settings.blamed([refusal], pack=True), "nothing was kept"
            assert settings.blamed([refusal]) == (status == "proposed")
            may = set[str]() if known else {identifier + at}
            says = (known, may) if status == "proposed" else (set[str](), set[str]())
            assert ({*settings.refused}, {*settings.may}) == says


def test_an_operator_s_word_that_holds_what_the_importer_proposes_no_more_is_why() -> None:
    """Of what is at another field than the refusal's too: nothing else has it in the release."""
    held = [asserted(e, "/fields/cardinality") if e.id == "rel:c.p_id" else e for e in release()]
    now = [each for each in release() if each.id != "rel:c.p_id"]
    settings = Settings(held, [], now, keeps={"rel:c.p_id": ["all"]})
    path = "/descriptors/rel:c.p_id/fields/child_columns"
    assert settings.blamed([Refusal(code="INVALID_VALUE", path=path, message=[])])
    assert ({*settings.refused}, {*settings.may}) == ({"rel:c.p_id"}, set())


def test_of_a_column_a_proposal_goes_alone_so_what_is_beside_it_is_not_why() -> None:
    age = described("column", "p.age", {"datatype": "integer", "units": "year"})
    now = [age if each.id == age.id else each for each in release()]
    held = [asserted(e, "/fields/units") if e.id == age.id else e for e in now]
    settings = Settings(held, [], now)
    path = "/descriptors/p.age/fields/datatype"
    assert not settings.blamed([Refusal(code="INVALID_VALUE", path=path, message=[])])


def test_a_removal_of_what_the_importer_does_not_propose_is_never_why() -> None:
    removed = Tombstone("ep:os", "", {"/fields/table": "p", "/fields/time_column": "age"}, 1)
    settings = Settings(release(), [removed], release())
    assert settings.set.keys() == {"ep:os"}
    refusal = Refusal(code="INVALID_VALUE", path="/descriptors/ep:os", message=[])
    assert not settings.blamed([refusal])
    [end] = [described("endpoint", "ep:os", {"table": "p", "time_column": "age"})]
    assert Settings(release(), [removed], [*release(), end]).blamed([refusal])


def test_a_key_that_may_be_why_names_the_columns_that_it_makes_identifiers() -> None:
    held = [asserted(e, "/fields/primary_key", ["age"]) if e.id == "p" else e for e in release()]
    settings = Settings(held, [], release())
    path = "/descriptors/p/fields/grain"
    assert settings.blamed([Refusal(code="INVALID_VALUE", path=path, message=[text("no")])])
    lost = settings.lost(release(), [])
    [refusal] = asked(settings, lost, release(), {}, "sha256:x", "sha256:y")
    said = "".join(e.text if isinstance(e, TextSegment) else e.data for e in refusal.message)
    assert "p/fields/primary_key (no)" in said
    assert (
        "These columns can be identifiers no more then, and their values can be listed: p.age"
        in said
    )


def test_an_id_and_its_field_are_not_another_id() -> None:
    """``p.x`` with ``all`` is not ``p.xall``, which is what is asked about."""
    settings = cast(Settings, SimpleNamespace(set={"p.xall": None}, moved={"p.xall"}))
    [refusal] = unset(settings, [], GivesUp(), {"p.x": ["all"]})
    assert refusal.path == "/keeps/p.x/0"
    assert unset(settings, [], GivesUp(), {"p.xall": ["all"]}) == []


def test_a_coverage_of_another_parent_that_is_what_the_importer_says_is_not_moved() -> None:
    """The relationship has another parent, so what is set on its coverage is asked about, but
    where the importer says the same of it now."""
    link, cover = relationship("c", "p_id", "p"), coverage("rel:c.p_id")
    rest = [each for each in release() if each.id != link.id]
    held = [*rest, link, asserted(cover, "/fields/parents")]
    other = relationship("c", "p_id", "c")
    at = "cov:c.p_id/fields/parents"
    assert Settings(held, [], [*rest, other, cover]).moved == set()
    lacks = described("coverage", cover.id, {"relationship": link.id})
    assert Settings(held, [], [*rest, other, lacks]).moved == {at}


def test_what_only_the_importer_says_is_lost_whatever_its_value() -> None:
    """The next re-import would follow the importer there, and nobody would be asked."""
    [age] = [each for each in release() if each.id == "p.age"]
    held = asserted(age, "/fields/datatype")
    settings = Settings([held], [], [age])
    assert settings.lost([held], []) == {}
    [lost] = settings.lost([age], [])["p.age"]
    assert lost.at == "p.age/fields/datatype"


def test_what_was_kept_and_went_with_something_else_is_not_kept() -> None:
    held = [asserted(e, "/fields/datatype") if e.id == "p.age" else e for e in release()]
    now = release(age="string")
    settings = Settings(held, [], now, keeps={"p.age": ["/fields/datatype"]})
    lost = settings.lost(now, [])
    assert [*lost] == ["p.age"]
    assert settings.keepable("p.age") == []
    [refusal] = asked(settings, lost, now, {}, "sha256:x", "sha256:y")
    assert [each.text for each in refusal.alternatives if isinstance(each, TextSegment)] == [
        "gives_up.settings"
    ]


LINK, COVER = relationship("c", "p_id", "p"), coverage("rel:c.p_id")
ROLE = _with(LINK, "/fields/role", "by", {"status": "proposed", "inferred": "by"})
END = described("endpoint", "ep:os", {"table": "p", "time_column": "age"})
REMOVED: dict[str, tuple[Descriptor, Descriptor | None, str, str]] = {
    "a relationship": (LINK, None, "", "says otherwise now"),
    "a coverage": (COVER, None, "", "says otherwise now"),
    "an endpoint": (END, None, "", "says otherwise now"),
    "a relationship's role": (ROLE, LINK, "/fields/role", "says otherwise now"),
    "a coverage's parents": (
        COVER,
        described("coverage", COVER.id, {"relationship": LINK.id}),
        "/fields/parents",
        "infers something else there now",
    ),
    "a column's type": (
        column("p.age"),
        described("column", "p.age", {}),
        "/fields/datatype",
        "infers string now",
    ),
}
"""What the importer proposes, what the release has of it, the field that was removed where it is
one, and what is said of the importer."""


def _asked(held: list[Descriptor], tombstones: list[Tombstone], imported: list[Descriptor]) -> str:
    """What the one question of a re-import says."""
    settings = Settings(held, tombstones, imported)
    built = carry_forward(*settings.over(held, tombstones), imported, settings.ends)
    lost = settings.lost(built.descriptors, built.tombstones)
    [refusal] = asked(settings, lost, built.descriptors, {}, "sha256:x", "sha256:y")
    return "".join(
        each.text if isinstance(each, TextSegment) else each.data for each in refusal.message
    )


@pytest.mark.parametrize("name", REMOVED)
def test_a_question_about_a_removal_says_so(name: str) -> None:
    """And what is in the release after each answer. One about a value that is set does not."""
    item, left, at, says = REMOVED[name]
    rest = [each for each in release() if each.id != item.id]
    held, now = [*rest, *([left] if left else [])], [*rest, item]
    tombstone = Tombstone(item.id, at, "another" if at else {"/label": "x"}, 1)
    said = _asked(held, [tombstone], now)
    assert f"{item.id}{at}, which was removed (the importer {says})" in said
    assert "What was removed stays out of the release then." in said
    assert "What was removed is in the release again then, as the importer proposes it." in said
    if not at:
        assert "all of it" not in said


def test_a_question_about_what_is_set_says_what_the_importer_has() -> None:
    [link] = [each for each in release() if each.id == "rel:c.p_id"]
    rest = [each for each in release() if each.id != link.id]
    other = relationship("c", "p_id", "c")
    held = [*rest, asserted(link, "/fields/cardinality")]
    for now, says in (
        ([*rest, other], "the importer says otherwise now"),
        (rest, "the importer has none now"),
    ):
        said = _asked(held, [], now)
        assert f"on {link.id}: all of it ({says})" in said
        assert "What was removed" not in said


def test_the_digest_of_a_source_is_of_its_bytes_and_of_who_read_it() -> None:
    def digest(content: str = "0", by: str = "importer:core.csv@1", name: str = "p") -> str:
        sources = (SourceEntry(name=name, kind="text", hash=content * 64),)
        item = column("p.age")
        entries = {at: each.model_copy(update={"by": by}) for at, each in item.curation.items()}
        built = Manifest.model_construct(sources=sources)
        return read_digest(built, [item.model_copy(update={"curation": entries})])

    assert digest() == digest()
    assert digest().startswith("sha256:")
    assert len({digest(), digest("1"), digest(by="importer:core.csv@2"), digest(name="q")}) == 4
