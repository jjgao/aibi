"""The numbers a core model serves hold the same values in their JSON Schema as in Pydantic
(#103): a served schema, checked by a 2020-12 validator, accepts and refuses exactly what the
model does, on every value of a grid of the cases that matter (the bounds, both sides of them,
the signs of zero, the largest safe integer and what is beyond it, integers and floats). Held for
the four number types, and for **every numeric field of every model of ``aibi.core.schema``**
(the JSON-value fields, whose schemas are ``{}``, aside), as the field is served: a type alias held
alone is not what a model serves, as a bound can be lost or copied where the alias is used.

A client validates from the served schema (the web's form renderer, D422); a keyword the dialect
does not have (``ge``, ``gt``, ``le``) is ignored, and the schema then allows what the server
refuses. The two ways a bound goes missing are both held here: a bound written on top of an
after-validator (written as a raw keyword, refused by the vocabulary test too), and a bound copied
from ``Finite`` that the type does not have (the schema would allow a negative time)."""

import importlib
import json
import pkgutil
from collections.abc import Iterator
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from pydantic import BaseModel, TypeAdapter, ValidationError, create_model

import aibi.core.schema as schema_package
from aibi.core.schema.analyses import CurveStep, Landmark, SurvivalParams
from aibi.core.schema.ids import MAX_SAFE_INTEGER
from aibi.core.schema.numbers import DegreesOfFreedom, HypothesisTest
from aibi.core.schema.output import Finite, NonNegativeFinite, PositiveFinite

SAFE = MAX_SAFE_INTEGER
TINY = 5e-324

GRID: list[int | float] = [
    *(0, 1, -1, 2, 5, 100, SAFE - 1, SAFE, SAFE + 1, -SAFE, -SAFE - 1, -SAFE + 1),
    *(0.0, -0.0, 0.5, -0.5, 1.0, -1.0, 1.5, TINY, -TINY, 1e-300, -1e-300, 2.5e5),
    *(float(SAFE), float(SAFE) - 1, float(SAFE) + 2, -float(SAFE), -float(SAFE) - 2),
    *(1e15, 1e16, 1e300, -1e300, 1.7976931348623157e308, -1.7976931348623157e308),
]

TYPES: dict[str, Any] = {
    "Finite": Finite,
    "NonNegativeFinite": NonNegativeFinite,
    "PositiveFinite": PositiveFinite,
    "DegreesOfFreedom": DegreesOfFreedom,
}


def _model_accepts(adapter: TypeAdapter[Any], text: str) -> bool:
    try:
        adapter.validate_json(text)
    except ValidationError:
        return False
    return True


@pytest.mark.parametrize("name", sorted(TYPES))
def test_the_served_schema_and_the_model_hold_the_same_values(name: str) -> None:
    adapter: TypeAdapter[Any] = TypeAdapter(TYPES[name])
    schema = adapter.json_schema()
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    disagreements = []
    for value in GRID:
        text = json.dumps(value)
        if _model_accepts(adapter, text) != validator.is_valid(json.loads(text)):
            disagreements.append(text)
    assert not disagreements, (name, disagreements)


@pytest.mark.parametrize("name", sorted(TYPES))
def test_the_grid_has_both_answers_for_each_type(name: str) -> None:
    """Else the comparison above could pass by both refusing (or both accepting) everything."""
    adapter: TypeAdapter[Any] = TypeAdapter(TYPES[name])
    answers = {_model_accepts(adapter, json.dumps(value)) for value in GRID}
    assert answers == {True, False}


def _models() -> Iterator[type[BaseModel]]:
    for module in pkgutil.iter_modules(schema_package.__path__):
        importlib.import_module(f"{schema_package.__name__}.{module.name}")
    pending = [BaseModel]
    seen: set[type[BaseModel]] = set()
    while pending:
        for model in pending.pop().__subclasses__():
            if model not in seen:
                seen.add(model)
                pending.append(model)
                if model.__module__.startswith(schema_package.__name__):
                    yield model


def _numeric(schema: Any) -> bool:
    text = json.dumps(schema)
    return '"number"' in text or '"integer"' in text


def test_every_numeric_field_a_core_model_serves_holds_what_its_model_holds() -> None:
    """Each field is held as the model serves it: a one-field model made from the field itself
    (its metadata, its ``json_schema_extra``), its schema as the model writes it, checked against
    the model on the grid. A float written as an integer (``0.0``, ``9007199254740991.0``) is
    what JSON Schema's ``integer`` admits and a strict integer does not: that is a spelling, not a
    bound, and is set aside only where the integer itself is accepted."""
    checked: list[str] = []
    disagreements: list[tuple[str, str, int | float]] = []
    for model in _models():
        for name, field in model.model_fields.items():
            if field.alias or field.validation_alias or field.serialization_alias:
                continue
            one = create_model("One", v=(field.annotation, field))
            schema = one.model_json_schema(mode="validation")
            if not _numeric(schema["properties"]["v"]) and not _numeric(schema.get("$defs", {})):
                continue
            checked.append(f"{model.__qualname__}.{name}")
            validator = Draft202012Validator(schema)
            for value in GRID:
                text = json.dumps({"v": value})
                accepted = _holds(one, text)
                if accepted == validator.is_valid(json.loads(text)):
                    continue
                if (
                    isinstance(value, float)
                    and value.is_integer()
                    and not accepted
                    and _holds(one, json.dumps({"v": int(value)}))
                ):
                    continue
                disagreements.append((model.__qualname__, name, value))
    assert not disagreements, disagreements
    assert len(checked) > 300, "the walk finds the core's numeric fields"
    assert {
        "CurveStep.time",
        "Landmark.time",
        "SurvivalParams.landmarks",
        "SurvivalParams.grid",
        "HypothesisTest.df",
        "HypothesisTest.df_denominator",
        "AnalysedCounts.n",
    } <= set(checked)


def _holds(model: type[BaseModel], text: str) -> bool:
    try:
        model.model_validate_json(text)
    except ValidationError:
        return False
    return True


def test_the_served_nodes_of_the_times_and_the_degrees_of_freedom_are_pinned() -> None:
    """The intended bounds, exactly: the comparison above holds a schema to its model, and a
    model changed with its schema (a floor dropped from both) would pass it."""
    time = {"type": "number", "minimum": 0, "maximum": SAFE}
    positive = {"type": "number", "exclusiveMinimum": 0, "maximum": SAFE}
    params = SurvivalParams.model_json_schema()["properties"]
    assert params["landmarks"]["anyOf"][0]["items"] == time
    assert params["grid"]["anyOf"][0]["items"] == time
    assert CurveStep.model_json_schema()["properties"]["time"] == {
        **time,
        "title": "Time",
    }
    assert Landmark.model_json_schema()["properties"]["time"] == {**time, "title": "Time"}
    shown = HypothesisTest.model_json_schema()["properties"]
    assert shown["df"]["anyOf"][:2] == [
        {"type": "integer", "minimum": 1, "maximum": SAFE},
        positive,
    ]
    assert shown["df_denominator"]["anyOf"][0] == positive
    assert TypeAdapter(DegreesOfFreedom).json_schema()["anyOf"] == [
        {"type": "integer", "minimum": 1, "maximum": SAFE},
        positive,
    ]


def test_the_floors_are_in_the_served_schema() -> None:
    """The keywords themselves, for the reader of the served schema: a floor is ``minimum`` or
    ``exclusiveMinimum``, never ``ge`` or ``gt``."""
    assert TypeAdapter(NonNegativeFinite).json_schema() == {
        "type": "number",
        "minimum": 0,
        "maximum": SAFE,
    }
    assert TypeAdapter(PositiveFinite).json_schema() == {
        "type": "number",
        "exclusiveMinimum": 0,
        "maximum": SAFE,
    }


def test_a_negative_time_beyond_the_safe_range_is_refused_for_its_floor() -> None:
    """The one input class whose model-level error type differs from before #103's fix: ``Finite``'s
    range check came first, so ``-1e300`` was ``number_out_of_range``; the floor comes first now,
    so it is ``greater_than_equal``. Refused either way. No served byte differs: the document's
    reader refuses every number beyond ±(2^53 - 1) as ``INTEGER_OUT_OF_RANGE`` before a model
    runs (cold round 2 compared 144 cases through ``validate_document`` and ``run_analysis``)."""
    adapter = TypeAdapter(NonNegativeFinite)
    for value in (-1e300, -float(SAFE) - 2, -SAFE - 1):
        with pytest.raises(ValidationError) as caught:
            adapter.validate_python(value)
        assert [error["type"] for error in caught.value.errors()] == ["greater_than_equal"]
    with pytest.raises(ValidationError) as caught:
        adapter.validate_python(1e300)
    assert [error["type"] for error in caught.value.errors()] == ["number_out_of_range"]
