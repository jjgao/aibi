"""What counts as set in a release, and what each thing is about (SPEC D476): ``curated.set_in``.

Every table and column here has a name of its own, so that what a descriptor names is what stands in
its JSON: ``named`` looks for the names there, and knows nothing of the members that hold them.
``FIELDS`` has every field of each kind that names another, so that one added to a model fails until
it is here; of a column that is ``derived`` alone, whose forms are ``DERIVED``. Each is
taken asserted, removed, proposed by an importer, and a whole descriptor that no importer inferred.

Mutants: each branch of ``_About.of``; the relationship of a coverage, or of a ``via``, left out; a
key's columns; a removed relationship not looked up; a status besides ``asserted`` taken; a removal,
a ``provenance``, or a flag that an importer set, left out; an entry of ``curated.ALIKE`` left out,
or one more there; a value looked at to say whether it hides.
"""

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

import pytest
from pydantic import BaseModel

from aibi.core.schema import descriptors as models
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.loading import load_descriptor
from aibi.core.store.curated import ALIKE, FLAG, Set, set_in
from aibi.core.store.tombstones import Tombstone

AT = "2026-01-01T00:00:00Z"
IMPORTER = {"status": "proposed", "by": "importer:files@1.0.0", "at": AT}
OPERATOR = {"status": "asserted", "by": "operator:kay", "at": AT}
COLUMNS = {
    "visit": ("vkey", "vwho", "vkind", "vstate"),
    "person": ("pkey", "ptime", "pstate", "pentry"),
    "seen": ("swho", "skind"),
    "given": ("gwho", "ggroup"),
    "parts": ("rgroup", "rkind", "rsort", "rall"),
}
SCOPE = {"rkind": "vkind"}
FIELDS: dict[str, dict[str, Any]] = {
    "person": {
        "grain": "one person",
        "role": "entity",
        "primary_key": ["pkey"],
        "maps_to": {"concept": "core:entity"},
        "time_origin": "core:origin.birth",
        "source": {"kind": "file", "name": "x", "original_name": "x.csv"},
        "withhold_under_k": True,
    },
    "visit.vkind": {
        **dict.fromkeys(models.ColumnFields.model_fields),
        "datatype": "category",
        "identifier": True,
        "missing_codes": {"NA": "UNKNOWN"},
    },
    "rel:visit.vwho": {
        "child_table": "visit",
        "child_columns": ["vwho"],
        "parent_table": "person",
        "parent_columns": ["pkey"],
        "cardinality": "many-to-one",
        "role": None,
    },
    "cov:visit.vwho": {
        "relationship": "rel:visit.vwho",
        "parents": {
            "assignment": {
                "table": "given",
                "parent_columns": {"gwho": "pkey"},
                "group_column": "ggroup",
            },
            "groups": {
                "table": "parts",
                "group_column": "rgroup",
                "scope_columns": SCOPE,
                "covers_all_column": "rall",
            },
        },
        "record_filter": {"vstate": ["x"]},
        "parent_scope": {
            "all": [
                {"kind": "value", "column": "person.pstate", "values": ["x"]},
                {
                    "not": {
                        "kind": "exists",
                        "table": "seen",
                        "where": [{"kind": "value", "column": "seen.skind", "values": ["x"]}],
                    }
                },
                {"kind": "covered", "table": "parts", "scope": {"rsort": ["x"]}},
            ]
        },
    },
    "ep:death": {
        "table": "person",
        "time_column": "ptime",
        "status_column": "pstate",
        "event_coding": {"event": ["x"], "censored": ["y"]},
        "time_origin": "core:origin.birth",
        "entry": {"column": "pentry"},
        "maps_to": {"concept": "core:endpoint"},
    },
}
KINDS = {"rel": "relationship", "cov": "coverage", "ep": "endpoint"}


Json = dict[str, Any]


def written(identifier: str, fields: Mapping[str, Any], entry: Json | None = None) -> Json:
    kind = KINDS.get(identifier.partition(":")[0], "column" if "." in identifier else "table")
    held = {name: value for name, value in fields.items() if value is not None}
    curation = {
        f"/{'fields/' + name if name != 'label' else name}": entry or IMPORTER | {"inferred": value}
        for name, value in {"label": "x", **held}.items()
    }
    return {
        "kind": kind,
        "id": identifier,
        "version": 1,
        "label": "x",
        "fields": held,
        "curation": curation,
    }


def loaded(given: Json) -> Descriptor:
    found = load_descriptor(json.dumps(given))
    assert found.descriptor is not None, found.refusals
    return found.descriptor


def named(*given: Any) -> set[str]:
    """The tables and columns whose names stand in the JSON."""
    words = set(re.findall(r"[a-z]+", json.dumps(given)))
    return {
        name
        for table, columns in COLUMNS.items()
        for name in (table, *(f"{table}.{column}" for column in columns))
        if name.rpartition(".")[2] in words
    }


REL, COV = "rel:visit.vwho", "cov:visit.vwho"
DIRECT = {"table": "seen", "parent_columns": {"swho": "pkey"}, "scope_columns": {"skind": "vkind"}}
OF = {
    "person": {"person"},
    "visit.vkind": {"visit", "visit.vkind"},
    REL: named(FIELDS[REL]),
    COV: named(FIELDS[REL], FIELDS[COV]),
    "ep:death": named(FIELDS["ep:death"]),
}
"""What each is about: what it is on, and what its fields name, a coverage's relationship too."""


def about(found: Sequence[Set]) -> dict[str, set[str]]:
    assert len({each.at for each in found}) == len(found)
    return {each.at: {*each.about} for each in found}


def release(*others: Descriptor, without: str = "") -> list[Descriptor]:
    """Every descriptor as an importer proposed it."""
    given = [loaded(written(name, fields)) for name, fields in FIELDS.items() if name != without]
    return [*others, *given]


def test_the_names_that_a_descriptor_holds_are_found() -> None:
    assert OF[REL] == {"visit", "visit.vwho", "person", "person.pkey"}
    assert OF[COV] - OF[REL] == {
        *("visit.vkind", "visit.vstate", "person.pstate", "seen", "seen.skind", "given"),
        *("given.gwho", "given.ggroup", "parts", "parts.rgroup", "parts.rkind", "parts.rall"),
        "parts.rsort",
    }
    assert OF["ep:death"] == {"person", "person.ptime", "person.pstate", "person.pentry"}


def test_every_field_of_each_kind_is_here() -> None:
    of: dict[str, type[BaseModel]] = {
        "person": models.TableFields,
        "visit.vkind": models.ColumnFields,
        REL: models.RelationshipFields,
        COV: models.CoverageFields,
        "ep:death": models.EndpointFields,
    }
    assert {name: {*fields} for name, fields in FIELDS.items()} == {
        name: {*model.model_fields} for name, model in of.items()
    }


def test_what_an_importer_proposed_is_not_set_but_the_flag() -> None:
    assert about(set_in(release(), [], [])) == {f"person{FLAG}": {"person"}}
    [found] = set_in(release(), [], [])
    assert found.withholds
    assert not found.removed
    for status in ("imported", "imported_default"):
        entry = {**IMPORTER, "status": status, "inferred": "x"}
        one = loaded(written("person.pkey", {"datatype": "string"}, entry))
        assert set_in([one], [], []) == [], status


@pytest.mark.parametrize("identifier", FIELDS)
def test_each_field_that_an_operator_asserted_is_set_and_each_that_is_removed(
    identifier: str,
) -> None:
    before = release(without=identifier)
    others = {**about(set_in(before, [], []))}
    given = written(identifier, FIELDS[identifier])
    for pointer, entry in given["curation"].items():
        one = {**given, "curation": {**given["curation"], pointer: OPERATOR | entry | OPERATOR}}
        expected = OF[identifier]
        if pointer == "/fields/primary_key":
            expected = expected | {"person.pkey"}
        at = {**about(set_in([loaded(given), *before], [], [])), identifier + pointer: expected}
        found = set_in([loaded(one), *before], [], [])
        assert about(found) == others | at, pointer
        assert [each.at for each in found if each.withholds] == [f"person{FLAG}"]
        # Removed, a field leaves its inference, and with it what it named.
        tombstone = Tombstone(identifier, pointer, entry["inferred"], 1)
        found = set_in([loaded(given), *before], [tombstone], [])
        assert about([each for each in found if each.removed]) == {identifier + pointer: expected}


def test_a_flag_that_an_operator_took_off_or_asserted_off_is_set() -> None:
    fields = {**FIELDS["person"], "withhold_under_k": False}
    given = written("person", fields)
    assert set_in([loaded(given)], [], []) == []
    given["curation"][FLAG] = OPERATOR
    [found] = set_in([loaded(given)], [], [])
    assert (found.at, found.withholds) == (f"person{FLAG}", False)


@pytest.mark.parametrize("identifier", [REL, COV, "ep:death"])
def test_a_descriptor_that_no_importer_inferred_is_set_and_one_that_is_removed(
    identifier: str,
) -> None:
    given = written(identifier, FIELDS[identifier], {**IMPORTER, "by": "model:x"})
    before = [each for each in release(without=identifier) if each.id != "person"]
    assert about(set_in([loaded(given), *before], [], [])) == {identifier: OF[identifier]}
    inferred = {f"/fields/{name}": value for name, value in FIELDS[identifier].items() if value}
    removed = Tombstone(identifier, "", inferred, 1)
    assert about(set_in(before, [removed], [])) == {identifier: OF[identifier]}
    # Of a coverage whose relationship is removed too, and of one of which too little is known.
    if identifier == COV:
        rel = Tombstone(REL, "", {f"/fields/{k}": v for k, v in FIELDS[REL].items() if v}, 1)
        before = [each for each in before if each.id != REL]
        assert about(set_in(before, [removed, rel], [])) == {COV: OF[COV], REL: OF[REL]}
    little = about(set_in([], [Tombstone(identifier, "", {}, 1)], []))
    assert little == {identifier: set() if identifier == "ep:death" else {"visit", "visit.vwho"}}


DERIVED: list[dict[str, Any]] = [
    {"op": "date_diff", "from": "ptime", "to": "pentry", "units": "day"},
    {
        "op": "arith",
        "operator": "+",
        "args": ["ptime", {"op": "arith", "operator": "-", "args": ["pentry", 1]}],
    },
    {"op": "value_map", "input": "pstate", "map": {"x": "y"}},
    {"op": "unit_convert", "input": "ptime", "units": "day"},
]


@pytest.mark.parametrize("form", DERIVED, ids=lambda form: form["op"])
def test_a_derived_column_is_set_and_about_what_it_reads(form: Json) -> None:
    given = loaded(written("person.age", {"derived": form}, OPERATOR))
    assert about(set_in([given], [], [])) == {"person.age": {"person", "person.age"} | named(form)}


def test_a_coverage_is_about_the_table_of_its_direct_form_and_the_relationships_on_its_way() -> (
    None
):
    scope = {
        "kind": "exists",
        "table": "seen",
        "via": [{"rel": "rel:given.gwho", "dir": "down"}],
    }
    fields = {"relationship": REL, "parents": DIRECT, "parent_scope": scope}
    way = {
        "child_table": "given",
        "child_columns": ["gwho"],
        "parent_table": "parts",
        "parent_columns": ["rgroup"],
        "cardinality": "many-to-one",
    }
    before = [
        loaded(written(COV, fields, OPERATOR)),
        loaded(written(REL, FIELDS[REL])),
        loaded(written("rel:given.gwho", way)),
    ]
    assert about(set_in(before, [], [])) == {COV: named(fields, FIELDS[REL], way)}


ASKED: dict[str, dict[str, str]] = {
    "table": {
        "role": "count_cohort and each analysis: no unit is of a coverage table",
        "primary_key": "describe_column: a key's columns are identifiers; and each unit",
        "source": "every tool: how the rows are read from it (parse)",
        "withhold_under_k": "every tool under a floor (D451), and always asked for (D472)",
    },
    "column": {
        "datatype": "describe_column lists, bins or counts by it; and which analyses apply",
        "units": "an endpoint whose times have other units than its entries is refused",
        "range": "describe_column's bins; under a floor there are none without it",
        "permissible_values": "describe_column lists by them, and others are INVALID",
        "missing_codes": "describe_column and each analysis: they are no value",
        "identifier": "describe_column lists none",
        "maps_to": "the oncology pack's leaf: which copy-number values a level is",
        "derived": "describe_column: whether the column is there, and what is in it",
        "list_syntax": "describe_column: what an item is",
        "source": "the oncology pack: which column an endpoint is of",
        "absent": "count_cohort refuses a filter on them",
        "assumed": "describe_column: the tokens are read as one value",
    },
    "relationship": dict.fromkeys(models.RelationshipFields.model_fields, "its ends, identifiers"),
    "coverage": dict.fromkeys(models.CoverageFields.model_fields, "its columns, identifiers"),
    "endpoint": {
        "table": "survival.*: whose the endpoint is",
        "time_column": "survival.*: the times",
        "status_column": "survival.*: the events",
        "event_coding": "survival.*: a status that is in neither list is INVALID",
        "entry": "survival.*: who had not entered is not at risk",
        "maps_to": "the public queue: the oncology pack proposes no second one of a concept",
    },
}
"""By kind, each field that some reader serves less by, or may, with that reader: with ``ALIKE``'s,
all that the models have. A field that is new is put here, or, with the reason why no tool can serve
less by it, on the list of ``curated``; ``test_every_field`` holds a table's and a column's to the
tools, and an endpoint's ``time_origin``."""
MODELS: dict[str, tuple[type[BaseModel], type[BaseModel]]] = {
    "table": (models.TableDescriptor, models.TableFields),
    "column": (models.ColumnDescriptor, models.ColumnFields),
    "relationship": (models.RelationshipDescriptor, models.RelationshipFields),
    "coverage": (models.CoverageDescriptor, models.CoverageFields),
    "endpoint": (models.EndpointDescriptor, models.EndpointFields),
}
NOT_SET = {"kind", "id", "version", "curation", "fields"}
"""The members of a descriptor that hold no setting of their own."""


@pytest.mark.parametrize("kind", MODELS)
def test_every_field_of_the_models_is_asked_for_or_on_the_list_with_a_reason(kind: str) -> None:
    descriptor, fields = MODELS[kind]
    listed = {pointer.rpartition("/")[2] for pointer in ALIKE[kind] if "/fields/" in pointer}
    assert not listed & ASKED[kind].keys()
    assert listed | ASKED[kind].keys() == {*fields.model_fields}
    # A pack reads an extension's members as it likes.
    assert {*ALIKE[kind]} - {f"/fields/{name}" for name in listed} == {
        f"/{name}" for name in descriptor.model_fields.keys() - NOT_SET - {"extensions"}
    }
    assert all(ALIKE[kind].values())


def test_the_list_has_each_kind_that_a_release_loses() -> None:
    assert {*ALIKE} == {*MODELS} == {*models.RELEASE_KINDS} - {"dataset"}


@pytest.mark.parametrize("identifier", FIELDS)
def test_what_hides_a_value_and_what_does_not(identifier: str) -> None:
    given = written(identifier, FIELDS[identifier], OPERATOR | {"inferred": "x"})
    given["extensions"] = {"onco": {"meta": "x"}}
    given["curation"]["/extensions/onco/meta"] = OPERATOR | {"inferred": "x"}
    found = {each.at: each.hides for each in set_in([loaded(given)], [], [])}
    names = {name for name in ASKED[given["kind"]] if name in given["fields"]}
    hiding = {f"{identifier}/fields/{name}" for name in names} | {
        f"{identifier}/extensions/onco/meta"
    }
    assert {at for at, hides in found.items() if hides} == hiding
    # Removed, each comes back with a new id as the importer infers it, a definition too.
    for pointer in ("/label", "/definition", *(f"/fields/{name}" for name in given["fields"])):
        [removed] = set_in([], [Tombstone(identifier, pointer, "x", 1)], [])
        assert removed.hides


def test_a_descriptor_that_no_importer_inferred_hides() -> None:
    for identifier in (REL, COV, "ep:death"):
        given = written(identifier, FIELDS[identifier], {**IMPORTER, "by": "model:x"})
        [found] = set_in([loaded(given)], [], [])
        assert found.hides
        [removed] = set_in([], [Tombstone(identifier, "", {}, 1)], [])
        assert removed.hides


@pytest.mark.parametrize(
    "fields",
    [
        {"datatype": "string"},
        # Over 150 values none is listed, and under a floor the rare ones are not.
        {"datatype": "category", "identifier": False},
        {"datatype": "number", "range": {"min": 0, "max": 1e9}},
        {
            "datatype": "category",
            "permissible_values": {"values": [{"value": "x", "label": "x"}]},
        },
        {"datatype": "list<category>", "list_syntax": {"format": "delimited", "delimiter": ";"}},
        {"datatype": "category", "assumed": {"value": "none", "tokens": ["", "x"]}},
        {"datatype": "number", "units": "a"},
        {"datatype": "category", "completeness": "partial"},
    ],
)
def test_no_value_of_a_field_says_that_it_hides_nothing(fields: Json) -> None:
    column = loaded(written("visit.vkind", fields, OPERATOR))
    found = {each.at for each in set_in([column], [], []) if each.hides}
    names = {*fields} - {"completeness"}
    assert found == {f"visit.vkind/fields/{name}" for name in names}


def test_a_provenance_that_the_import_does_not_give_is_set() -> None:
    given = written("person", {"grain": "x"}) | {"provenance": {"source": "x"}}
    assert about(set_in([loaded(given)], [], [])) == {"person/provenance": {"person"}}
    assert set_in([loaded(given)], [], [loaded(given)]) == []
    without = loaded(written("person", {"grain": "x"}))
    assert about(set_in([loaded(given)], [], [without])) == {"person/provenance": {"person"}}
