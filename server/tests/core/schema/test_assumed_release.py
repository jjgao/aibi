"""A declared assumption's admission (SPEC §5.4, D450): the model's token rules, and
``check_release``'s, over a ledger (non-biomedical, SPEC P8).

The release is a ledger: ``accounts``, their ``invoices`` and the invoices' ``lines``; an invoice's
``paid`` is a category whose blank and ``n.a.`` cells are assumed ``no``. ``d1`` is derived from
``paid`` and ``d2`` from ``d1``, so that a role can be given to the assumed column itself (0 hops)
or to a derived column over it (1 or 2 hops).

The refused set is the columns the descriptors *name*. ``test_every_string_id_of_the_models_is_
classified`` walks every string id of the descriptor models by its path (an annotation alone
cannot tell a column from a table: ``ColumnId`` is ``TableId``), and fails on a path the hand table
``NAMINGS`` does not classify as a column in a role (refused), a column named as no role (exempt:
a derived input, a record filter's key) or no column; ``test_a_role_refuses_the_assumption_at_
every_hop`` gives each classified path its role at 0, 1 and 2 hops and checks the refusal; an
``identifier: true`` is added by hand.
"""

import copy
import json
import types
from collections.abc import Callable
from typing import Annotated, Any, Literal, Union, cast, get_args, get_origin

import pytest
from pydantic import BaseModel, TypeAdapter, ValidationError
from pydantic.types import StringConstraints

from aibi.core.engine.data import Release
from aibi.core.engine.resolve import check_parent_scopes
from aibi.core.schema.descriptors import (
    MAX_ASSUMED_CHARACTERS,
    MAX_ASSUMED_TOKENS,
    ColumnFields,
    Descriptor,
)
from aibi.core.schema.loading import load_descriptor
from aibi.core.schema.release import check_release, checked

ADAPTER: TypeAdapter[Any] = TypeAdapter(Descriptor)
ASSUMED = {"value": "no", "tokens": ["", "n.a."]}
VALUES = {"values": [{"value": "no"}, {"value": "yes"}]}


def _status() -> dict[str, Any]:
    return {"status": "imported", "by": "importer:files@0.1.0", "at": "2026-09-24T06:00:00Z"}


def curated(kind: str, id: str, fields: dict[str, Any]) -> dict[str, Any]:
    pointers = ["/label", *(f"/fields/{name}" for name in fields)]
    return {
        "kind": kind,
        "id": id,
        "version": 1,
        "label": id,
        "fields": fields,
        "curation": {pointer: _status() for pointer in pointers},
    }


def column(id: str, **fields: Any) -> dict[str, Any]:
    return curated("column", id, fields)


def table(id: str, **fields: Any) -> dict[str, Any]:
    return curated("table", id, fields)


def relationship(
    child: str, columns: list[str], parent: str, parents: list[str], role: str | None = None
) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "child_table": child,
        "child_columns": columns,
        "parent_table": parent,
        "parent_columns": parents,
        "cardinality": "many-to-one",
    }
    if role is not None:
        fields["role"] = role
    return curated("relationship", f"rel:{child}.{role or '+'.join(columns)}", fields)


def coverage(relationship_id: str, **fields: Any) -> dict[str, Any]:
    return curated(
        "coverage",
        "cov:" + relationship_id.removeprefix("rel:"),
        {"relationship": relationship_id, **fields},
    )


def ledger(home: str = "invoices") -> list[dict[str, Any]]:
    """The ledger, ``paid`` (with ``d1`` and ``d2`` over it) in table ``home``."""
    tables = {
        "accounts": ["account_id", "tier"],
        "invoices": ["invoice_id", "account_id"],
        "lines": ["line_id", "invoice_id", "ref"],
        "checked": ["acc", "inv", "sc", "grp", "every"],
    }
    keys = {"accounts": ["account_id"], "invoices": ["invoice_id"], "lines": ["line_id"]}
    found: list[dict[str, Any]] = [curated("dataset", "dataset", {"packs": []})]
    for name, columns in tables.items():
        fields: dict[str, Any] = {"role": "coverage"} if name == "checked" else {}
        if name in keys:
            fields["primary_key"] = keys[name]
        found.append(table(name, **fields))
        found += [column(f"{name}.{c}", datatype="string") for c in columns]
    found += [
        column(
            f"{home}.paid", datatype="category", permissible_values=VALUES, assumed=dict(ASSUMED)
        ),
        column(
            f"{home}.d1",
            datatype="category",
            derived={"op": "value_map", "input": "paid", "map": {"no": "n", "yes": "y"}},
        ),
        column(
            f"{home}.d2",
            datatype="category",
            derived={"op": "value_map", "input": "d1", "map": {"n": "0", "y": "1"}},
        ),
        relationship("invoices", ["account_id"], "accounts", ["account_id"]),
        relationship("lines", ["invoice_id"], "invoices", ["invoice_id"]),
    ]
    return found


def built(descriptors: list[dict[str, Any]]) -> list[Any]:
    return [ADAPTER.validate_python(descriptor) for descriptor in descriptors]


def refusals(descriptors: list[dict[str, Any]]) -> list[Any]:
    return check_release(built(descriptors))


def at_assumed(descriptors: list[dict[str, Any]], column: str) -> list[Any]:
    index = next(i for i, d in enumerate(descriptors) if d["id"] == column)
    prefix = f"/{index}/fields/assumed"
    return [r for r in refusals(descriptors) if r.path is not None and r.path.startswith(prefix)]


def recorded(descriptors: list[dict[str, Any]], column: str) -> list[tuple[str, str, str]]:
    """Every refusal recorded at the column's assumption, before ``check_release`` keeps the
    first of each path and code: (path, code, words)."""
    index = next(i for i, d in enumerate(descriptors) if d["id"] == column)
    prefix = f"/{index}/fields/assumed"
    return [
        (cast(str, at), code, "".join(cast(tuple[str, ...], parts)))
        for at, code, _, parts in checked(built(descriptors)).records
        if at is not None and at.startswith(prefix)
    ]


def named_by(descriptors: list[dict[str, Any]], column: str) -> list[str]:
    """The holders the role refusals at the column's assumption name."""
    return [
        words.rsplit(" is named by ", 1)[1]
        for at, code, words in recorded(descriptors, column)
        if " is named by " in words and code == "INVALID_VALUE" and at.endswith("/assumed")
    ]


def text_of(refusal: Any) -> str:
    return "".join(getattr(part, "text", None) or part.data for part in refusal.message)


def replaced(descriptors: list[dict[str, Any]], id: str, **fields: Any) -> list[dict[str, Any]]:
    found = copy.deepcopy(descriptors)
    for descriptor in found:
        if descriptor["id"] == id:
            descriptor["fields"].update(fields)
            for name in fields:
                descriptor["curation"][f"/fields/{name}"] = _status()
    return found


# --- The model: token rules -----------------------------------------------------------------


def test_a_ledger_s_assumption_is_admitted() -> None:
    assert refusals(ledger()) == []


@pytest.mark.parametrize(
    ("assumed", "kind"),
    [
        ({"value": "", "tokens": ["x"]}, "assumed_empty"),
        ({"value": "no", "tokens": ["n.a.", ""]}, "unordered_values"),
        ({"value": "no", "tokens": ["x", "x"]}, "unordered_values"),
        ({"value": "no", "tokens": []}, "assumed_tokens"),
        (
            {"value": "no", "tokens": [f"t{i:02d}" for i in range(MAX_ASSUMED_TOKENS + 1)]},
            "assumed_tokens",
        ),
        ({"value": "no", "tokens": ["x" * (MAX_ASSUMED_CHARACTERS + 1)]}, "assumed_too_long"),
        ({"value": "n" * (MAX_ASSUMED_CHARACTERS + 1), "tokens": ["x"]}, "assumed_too_long"),
        ({"value": "no", "tokens": ["n\x00a"]}, "assumed_unseen"),
        ({"value": "no", "tokens": ["n\ta"]}, "assumed_unseen"),
        ({"value": "no", "tokens": ["n\u200ba"]}, "assumed_unseen"),
        ({"value": "no", "tokens": ["n\u202ea"]}, "assumed_unseen"),
        ({"value": "n\u2028o", "tokens": ["x"]}, "assumed_unseen"),
    ],
)
def test_the_model_refuses_tokens_outside_its_rules(assumed: dict[str, Any], kind: str) -> None:
    with pytest.raises(ValidationError) as raised:
        ColumnFields.model_validate({"datatype": "category", "assumed": assumed})
    assert [error["type"] for error in raised.value.errors()] == [kind]


def test_the_model_s_bounds_are_reached() -> None:
    tokens = sorted(f"{i:02d}" + "x" * (MAX_ASSUMED_CHARACTERS - 2) for i in range(32))
    fields = ColumnFields.model_validate(
        {"datatype": "category", "assumed": {"value": "v" * 64, "tokens": tokens}}
    )
    assert fields.assumed is not None
    assert len(fields.assumed.tokens) == MAX_ASSUMED_TOKENS


def test_a_refused_assumption_is_invalid_value_at_its_member_when_loaded() -> None:
    written = column("invoices.paid", datatype="category", assumed={"value": "no", "tokens": []})
    loaded = load_descriptor(json.dumps(written))
    assert [(r.code, r.path) for r in loaded.refusals] == [
        ("INVALID_VALUE", "/fields/assumed/tokens")
    ]


# --- check_release: the value and the tokens ----------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "member"),
    [
        ({"assumed": {"value": "no", "tokens": ["", "no"]}}, "tokens/1"),
        ({"assumed": {"value": "no", "tokens": ["", "no"]}, "permissible_values": None},
         "tokens/1"),
        ({"assumed": {"value": "no", "tokens": ["", "yes"]}}, "tokens/1"),
        ({"assumed": {"value": "no", "tokens": ["", "NA"]}, "missing_codes": {"NA": "UNKNOWN"}},
         "tokens/1"),
        ({"assumed": {"value": "maybe", "tokens": [""]}}, "value"),
        ({"assumed": {"value": "NA", "tokens": [""]}, "missing_codes": {"NA": "UNKNOWN"},
          "permissible_values": None}, "value"),
    ],
)  # fmt: skip
def test_tokens_and_the_value_follow_the_other_fields(fields: dict[str, Any], member: str) -> None:
    given = {name: value for name, value in fields.items() if value is not None}
    descriptors = replaced(ledger(), "invoices.paid", **given)
    if fields.get("permissible_values", 0) is None:
        for descriptor in descriptors:
            if descriptor["id"] == "invoices.paid":
                del descriptor["fields"]["permissible_values"]
                del descriptor["curation"]["/fields/permissible_values"]
    found = at_assumed(descriptors, "invoices.paid")
    assert {(r.code, r.path.rsplit("/fields/assumed/", 1)[1]) for r in found} == {
        ("INVALID_VALUE", member)
    }
    assert refusals(descriptors) == found


def test_a_token_listed_as_absent_is_refused() -> None:
    """``absent`` is the importer's (D401) and itself refused beside an assumption, but its
    token rule holds by itself too."""
    descriptors = replaced(ledger(), "invoices.paid", absent=["n.a."])
    members = {
        r.path.rsplit("/fields/assumed", 1)[1] for r in at_assumed(descriptors, "invoices.paid")
    }
    assert {"/tokens/1", ""} <= members


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"datatype": "string", "permissible_values": None}, "is on a category column"),
        ({"datatype": "list<category>", "list_syntax": {"format": "json"}}, "category column"),
        ({"derived": {"op": "value_map", "input": "invoice_id", "map": {"a": "no"}}}, "stored"),
    ],
)
def test_the_column_is_a_stored_category(change: dict[str, Any], expected: str) -> None:
    descriptors = ledger()
    for descriptor in descriptors:
        if descriptor["id"] == "invoices.paid":
            for name, value in change.items():
                if value is None:
                    descriptor["fields"].pop(name)
                    descriptor["curation"].pop(f"/fields/{name}")
                else:
                    descriptor["fields"][name] = value
                    descriptor["curation"][f"/fields/{name}"] = _status()
    found = at_assumed(descriptors, "invoices.paid")
    assert found
    assert all(r.path.endswith("/fields/assumed") for r in found)
    assert any(expected in text_of(r) for r in found)
    assert all(r.code == "INVALID_VALUE" for r in found)


def test_no_column_of_a_coverage_table_whatever_its_role() -> None:
    """A coverage table is any table some coverage names (``_coverage_table`` admits an
    undeclared role), not one of role ``coverage`` alone."""
    descriptors = replaced(ledger("checked"), "checked", role=None)
    for descriptor in descriptors:
        if descriptor["id"] == "checked":
            descriptor["fields"].pop("role")
            descriptor["curation"].pop("/fields/role")
    descriptors.append(
        coverage(
            "rel:invoices.account_id",
            parents={"table": "checked", "parent_columns": {"acc": "account_id"}},
        )
    )
    found = at_assumed(descriptors, "checked.paid")
    assert any("coverage table" in text_of(r) for r in found)


def test_no_column_of_a_reshaped_table() -> None:
    descriptors = ledger()
    descriptors.append(column("invoices.cna", datatype="category", absent=["0"]))
    found = at_assumed(descriptors, "invoices.paid")
    assert any("reshaped" in text_of(r) for r in found)


def test_the_value_is_one_every_record_filter_on_the_column_lists() -> None:
    """The descriptor-only check beside the gate's ``OUTSIDE_RECORD_FILTER``."""
    rel = "rel:invoices.account_id"
    descriptors = ledger()
    descriptors.append(coverage(rel, parents="all", record_filter={"paid": ["yes"]}))
    found = at_assumed(descriptors, "invoices.paid")
    assert [(r.code, r.path.rsplit("/fields/assumed", 1)[1]) for r in found] == [
        ("INVALID_VALUE", "/value")
    ]
    assert "cov:invoices.account_id" in text_of(found[0])
    listed = [*ledger(), coverage(rel, parents="all", record_filter={"paid": ["no", "yes"]})]
    assert refusals(listed) == []


# --- The refused set: every naming, by path, at every hop ---------------------------------------

Kind = Literal["refused", "exempt", "none"]

NAMINGS: dict[str, Kind] = {
    "table/id": "none",
    "table/fields/primary_key/[]": "refused",
    "table/fields/maps_to/concept": "none",
    "table/fields/time_origin": "none",
    "column/id": "none",
    "column/fields/maps_to/concept": "none",
    "column/fields/derived/from_": "exempt",
    "column/fields/derived/to": "exempt",
    "column/fields/derived/args/[]": "exempt",
    "column/fields/derived/input": "exempt",
    "relationship/id": "none",
    "relationship/fields/child_table": "none",
    "relationship/fields/child_columns/[]": "refused",
    "relationship/fields/parent_table": "none",
    "relationship/fields/parent_columns/[]": "refused",
    "relationship/fields/role": "none",
    "coverage/id": "none",
    "coverage/fields/relationship": "none",
    "coverage/fields/parents/table": "none",
    "coverage/fields/parents/parent_columns/{key}": "refused",
    "coverage/fields/parents/parent_columns/{value}": "refused",
    "coverage/fields/parents/scope_columns/{key}": "refused",
    "coverage/fields/parents/scope_columns/{value}": "refused",
    "coverage/fields/parents/assignment/table": "none",
    "coverage/fields/parents/assignment/parent_columns/{key}": "refused",
    "coverage/fields/parents/assignment/parent_columns/{value}": "refused",
    "coverage/fields/parents/assignment/group_column": "refused",
    "coverage/fields/parents/groups/table": "none",
    "coverage/fields/parents/groups/group_column": "refused",
    "coverage/fields/parents/groups/scope_columns/{key}": "refused",
    "coverage/fields/parents/groups/scope_columns/{value}": "refused",
    "coverage/fields/parents/groups/covers_all_column": "refused",
    "coverage/fields/record_filter/{key}": "exempt",
    "coverage/fields/parent_scope": "refused",
    "endpoint/id": "none",
    "endpoint/fields/table": "none",
    "endpoint/fields/time_column": "refused",
    "endpoint/fields/status_column": "refused",
    "endpoint/fields/time_origin": "none",
    "endpoint/fields/entry/column": "refused",
    "endpoint/fields/maps_to/concept": "none",
    "dataset/fields/packs/[]": "none",
    "concept/id": "none",
    "model/id": "none",
    "model/fields/configuration_digest": "none",
    "analysis/id": "none",
    "analysis/fields/requires/[]/role": "none",
    "analysis/fields/requires/[]/predicate": "none",
    "analysis/fields/methods/{key}": "none",
    "analysis/fields/caveats/[]": "none",
}
"""Every string id of the descriptor models, by path (a pack's extension keys aside: no extension
names a column), as a column in a role, a column named as no role, or no column. A parent scope
is a document clause (``walk``): every column it names at any depth, a lookup's included, is in a
role. A concept in a parent scope, and an ``exists`` or ``covered`` leaf there, are refused by the
resolver today (``test_a_parent_scope_names_no_concept_and_asks_no_question``); when one is
admitted, the set must cover what it names."""


def _leaves(tp: Any, path: list[str], stack: list[type], out: set[str]) -> None:
    origin = get_origin(tp)
    if origin is Annotated:
        base, *meta = get_args(tp)
        if base is str:
            if any(isinstance(m, StringConstraints) and m.pattern for m in meta):
                out.add("/".join(path))
            return
        _leaves(base, path, stack, out)
        return
    if origin in (Union, types.UnionType):
        for arg in get_args(tp):
            _leaves(arg, path, stack, out)
        return
    if origin in (list, tuple):
        for arg in get_args(tp):
            if arg is not Ellipsis:
                _leaves(arg, [*path, "[]"], stack, out)
        return
    if origin is dict:
        key, value = get_args(tp)
        _leaves(key, [*path, "{key}"], stack, out)
        _leaves(value, [*path, "{value}"], stack, out)
        return
    if isinstance(tp, type) and issubclass(tp, BaseModel):
        if tp.__module__ == "aibi.core.schema.document":
            out.add("/".join(path))
            return
        if tp in stack:
            out.add("/".join(path))
            return
        for name, info in tp.model_fields.items():
            annotation = info.annotation
            if info.metadata:
                annotation = Annotated[(annotation, *info.metadata)]  # type: ignore[valid-type]
            _leaves(annotation, [*path, name], [*stack, tp], out)


def string_ids() -> set[str]:
    members = [
        get_args(kind)[0] if get_origin(kind) is Annotated else kind
        for kind in get_args(get_args(Descriptor)[0])
    ]
    kinds = [kind for kind in members if isinstance(kind, type) and issubclass(kind, BaseModel)]
    assert len(kinds) == 9
    found: set[str] = set()
    for kind in kinds:
        name = get_args(kind.model_fields["kind"].annotation)[0]
        _leaves(kind, [name], [], found)
    return {path for path in found if "/extensions/" not in path}


def test_every_string_id_of_the_models_is_classified() -> None:
    assert sorted(string_ids() - set(NAMINGS)) == []
    assert sorted(set(NAMINGS) - string_ids()) == []


Build = Callable[[str], list[dict[str, Any]]]
"""A release in which ``name`` (``paid``, ``d1`` or ``d2``) holds a role."""

COVERED = "rel:invoices.account_id"
"""``invoices`` is its child; ``accounts`` its parent."""
LINES = "rel:lines.invoice_id"
"""``lines`` is its child; ``invoices`` its parent."""


def _primary_key(name: str) -> list[dict[str, Any]]:
    return replaced(ledger(), "invoices", primary_key=[name])


def _child_columns(name: str) -> list[dict[str, Any]]:
    return [*ledger(), relationship("invoices", [name], "accounts", ["account_id"], role="by")]


def _parent_columns(name: str) -> list[dict[str, Any]]:
    return [*ledger(), relationship("lines", ["ref"], "invoices", [name], role="refd")]


def _direct(home: str, **parents: Any) -> Build:
    def build(name: str) -> list[dict[str, Any]]:
        mapped = {
            member: {key: name if value == "X" else value for key, value in columns.items()}
            if isinstance(columns, dict)
            else columns
            for member, columns in parents.items()
        }
        mapped = {
            member: {name if key == "X" else key: value for key, value in columns.items()}
            if isinstance(columns, dict)
            else columns
            for member, columns in mapped.items()
        }
        rel = LINES if home == "invoices" else COVERED
        return [*ledger(home), coverage(rel, parents={"table": "checked", **mapped})]

    return build


def _grouped(home: str, assignment: dict[str, Any], groups: dict[str, Any]) -> Build:
    def build(name: str) -> list[dict[str, Any]]:
        def swap(value: Any) -> Any:
            if value == "X":
                return name
            if isinstance(value, dict):
                return {swap(k): swap(v) for k, v in value.items()}
            return value

        rel = LINES if home == "invoices" else COVERED
        parents = {
            "assignment": {"table": "checked", **swap(assignment)},
            "groups": {"table": "checked", **swap(groups)},
        }
        return [*ledger(home), coverage(rel, parents=parents)]

    return build


def _scope(name: str) -> list[dict[str, Any]]:
    scope = {"kind": "value", "column": f"invoices.{name}", "values": ["no"]}
    return [*ledger(), coverage(LINES, parents="all", parent_scope=scope)]


def _scope_through_a_lookup(name: str) -> list[dict[str, Any]]:
    """A parent scope over ``lines``' parent ``invoices`` reading a column of ``accounts``
    through a lookup."""
    scope = {
        "kind": "value",
        "column": f"accounts.{name}",
        "values": ["no"],
        "via": [{"rel": COVERED, "dir": "up"}],
    }
    return [*ledger("accounts"), coverage(LINES, parents="all", parent_scope=scope)]


def _endpoint(member: str) -> Build:
    def build(name: str) -> list[dict[str, Any]]:
        fields: dict[str, Any] = {"table": "invoices", member: name}
        if member == "entry":
            fields = {"table": "invoices", "entry": {"column": name}}
        return [*ledger(), curated("endpoint", "ep:due", fields)]

    return build


def _record_filter(name: str) -> list[dict[str, Any]]:
    listed = {"paid": ["no", "yes"], "d1": ["n", "y"], "d2": ["0", "1"]}[name]
    return [*ledger(), coverage(COVERED, parents="all", record_filter={name: listed})]


def _derived_input(name: str) -> list[dict[str, Any]]:
    return [
        *ledger(),
        column(
            "invoices.d3",
            derived={"op": "arith", "operator": "+", "args": [{"op": "arith", "operator": "+",
                     "args": [name, 1]}, 1]},
        ),
    ]  # fmt: skip


ROLES: dict[str, Build] = {
    "table/fields/primary_key/[]": _primary_key,
    "relationship/fields/child_columns/[]": _child_columns,
    "relationship/fields/parent_columns/[]": _parent_columns,
    "coverage/fields/parents/parent_columns/{key}": _direct(
        "checked", parent_columns={"X": "account_id"}
    ),
    "coverage/fields/parents/parent_columns/{value}": _direct(
        "invoices", parent_columns={"inv": "X"}
    ),
    "coverage/fields/parents/scope_columns/{key}": _direct(
        "checked", parent_columns={"acc": "account_id"}, scope_columns={"X": "invoice_id"}
    ),
    "coverage/fields/parents/scope_columns/{value}": lambda name: [
        *ledger(),
        coverage(
            COVERED,
            parents={
                "table": "checked",
                "parent_columns": {"acc": "account_id"},
                "scope_columns": {"sc": name},
            },
        ),
    ],
    "coverage/fields/parents/assignment/parent_columns/{key}": _grouped(
        "checked",
        {"parent_columns": {"X": "account_id"}, "group_column": "grp"},
        {"group_column": "grp", "scope_columns": {"sc": "invoice_id"}},
    ),
    "coverage/fields/parents/assignment/parent_columns/{value}": _grouped(
        "invoices",
        {"parent_columns": {"inv": "X"}, "group_column": "grp"},
        {"group_column": "grp", "scope_columns": {"sc": "line_id"}},
    ),
    "coverage/fields/parents/assignment/group_column": _grouped(
        "checked",
        {"parent_columns": {"acc": "account_id"}, "group_column": "X"},
        {"group_column": "grp", "scope_columns": {"sc": "invoice_id"}},
    ),
    "coverage/fields/parents/groups/group_column": _grouped(
        "checked",
        {"parent_columns": {"acc": "account_id"}, "group_column": "grp"},
        {"group_column": "X", "scope_columns": {"sc": "invoice_id"}},
    ),
    "coverage/fields/parents/groups/scope_columns/{key}": _grouped(
        "checked",
        {"parent_columns": {"acc": "account_id"}, "group_column": "grp"},
        {"group_column": "grp", "scope_columns": {"X": "invoice_id"}},
    ),
    "coverage/fields/parents/groups/scope_columns/{value}": lambda name: [
        *ledger(),
        coverage(
            COVERED,
            parents={
                "assignment": {
                    "table": "checked",
                    "parent_columns": {"acc": "account_id"},
                    "group_column": "grp",
                },
                "groups": {
                    "table": "checked",
                    "group_column": "grp",
                    "scope_columns": {"sc": name},
                },
            },
        ),
    ],
    "coverage/fields/parents/groups/covers_all_column": _grouped(
        "checked",
        {"parent_columns": {"acc": "account_id"}, "group_column": "grp"},
        {"group_column": "grp", "scope_columns": {"sc": "invoice_id"}, "covers_all_column": "X"},
    ),
    "coverage/fields/parent_scope": _scope,
    "endpoint/fields/time_column": _endpoint("time_column"),
    "endpoint/fields/status_column": _endpoint("status_column"),
    "endpoint/fields/entry/column": _endpoint("entry"),
}
"""A release giving each refused path its role."""

EXEMPT: dict[str, Build] = {
    "coverage/fields/record_filter/{key}": _record_filter,
    "column/fields/derived/args/[]": _derived_input,
}
"""A release naming the column at each exempt path (the base ledger's ``d1`` and ``d2`` name
``paid`` and ``d1`` as a ``value_map``'s ``input``; ``from_`` and ``to`` are read as the inputs
``derived_inputs`` gives, as ``args`` are)."""


def test_the_grid_covers_every_classified_path() -> None:
    assert set(ROLES) == {path for path, kind in NAMINGS.items() if kind == "refused"}
    exempt = {path for path, kind in NAMINGS.items() if kind == "exempt"}
    assert set(EXEMPT) <= exempt
    assert exempt - set(EXEMPT) == {
        "column/fields/derived/from_",
        "column/fields/derived/to",
        "column/fields/derived/input",
    }


def _home(descriptors: list[dict[str, Any]]) -> str:
    return next(d["id"] for d in descriptors if d["kind"] == "column" and "assumed" in d["fields"])


@pytest.mark.parametrize("hop", ["paid", "d1", "d2"])
@pytest.mark.parametrize("path", sorted(ROLES))
def test_a_role_refuses_the_assumption_at_every_hop(path: str, hop: str) -> None:
    """Each refused path, given to the assumed column or to a derived column over it, refuses
    the assumption, naming the descriptor that holds the role; and the release refuses it."""
    descriptors = ROLES[path](hop)
    home = _home(descriptors)
    holder = "invoices" if path == "table/fields/primary_key/[]" else descriptors[-1]["id"]
    assert holder in named_by(descriptors, home), (path, hop)
    assert at_assumed(descriptors, home)


def test_a_parent_scope_through_a_lookup_is_a_role() -> None:
    for hop in ("paid", "d1", "d2"):
        descriptors = _scope_through_a_lookup(hop)
        assert named_by(descriptors, "accounts.paid") == ["cov:lines.invoice_id"], hop


@pytest.mark.parametrize("hop", ["paid", "d1", "d2"])
@pytest.mark.parametrize("path", sorted(EXEMPT))
def test_an_exempt_naming_is_no_role(path: str, hop: str) -> None:
    descriptors = EXEMPT[path](hop)
    assert at_assumed(descriptors, "invoices.paid") == []


@pytest.mark.parametrize("hop", ["paid", "d1", "d2"])
def test_an_identifier_is_refused_by_hand(hop: str) -> None:
    descriptors = replaced(ledger(), f"invoices.{hop}", identifier=True)
    assert named_by(descriptors, "invoices.paid") == [f"invoices.{hop}"]


def test_each_naming_counts_by_itself() -> None:
    """A record filter's key that is also a scope column is still refused."""
    descriptors = [
        *ledger(),
        coverage(
            COVERED,
            parents={
                "table": "checked",
                "parent_columns": {"acc": "account_id"},
                "scope_columns": {"sc": "paid"},
            },
            record_filter={"paid": ["no", "yes"]},
        ),
    ]
    assert named_by(descriptors, "invoices.paid") == ["cov:invoices.account_id"]


def test_every_refusal_points_under_the_assumption() -> None:
    """Every admission refusal is ``INVALID_VALUE`` at the assumed column's ``/fields/assumed``
    or a member of it, never at its datatype, a key, a relationship or a coverage: a re-import
    can only give the assumption up (D241)."""
    cases = [build("paid") for build in ROLES.values()]
    cases.append(replaced(ledger(), "invoices.paid", assumed={"value": "no", "tokens": ["yes"]}))
    cases.append(replaced(ledger(), "invoices.paid", assumed={"value": "nope", "tokens": [""]}))
    cases.append(replaced(ledger(), "invoices.paid", assumed={"value": "no", "tokens": ["no"]}))
    for descriptors in cases:
        clean = copy.deepcopy(descriptors)
        for descriptor in clean:
            if "assumed" in descriptor["fields"]:
                del descriptor["fields"]["assumed"]
                del descriptor["curation"]["/fields/assumed"]
        without = {(r.code, r.path) for r in refusals(clean)}
        added = [r for r in refusals(descriptors) if (r.code, r.path) not in without]
        assert added
        assert all(r.code == "INVALID_VALUE" and "/fields/assumed" in r.path for r in added)


def test_a_parent_scope_names_no_concept_and_asks_no_question() -> None:
    """What the refused set does not reach yet: a concept in a parent scope and an ``exists``
    or ``covered`` leaf there are refused by the resolver (D207); D450 records that the set must
    cover what they name once they are admitted."""
    for scope in (
        {"kind": "value", "column": "core:sex", "values": ["no"]},
        {"kind": "exists", "table": "lines"},
    ):
        descriptors = built([*ledger(), coverage(LINES, parents="all", parent_scope=scope)])
        release = Release("ledger", "m", tuple(descriptors), {})
        assert check_parent_scopes(release) != []


def test_a_role_reaches_through_nested_arith_operands() -> None:
    """``derived_inputs`` reads an ``arith``'s operands at any depth."""
    descriptors = [*_derived_input("paid")]
    descriptors = replaced(descriptors, "invoices", primary_key=["d3"])
    assert named_by(descriptors, "invoices.paid") == ["invoices"]
