"""The number types a core model serves hold the same values in their JSON Schema as in Pydantic
(#103): each type's served schema, checked by a 2020-12 validator, accepts and refuses exactly
what the model does, on every value of a grid of the cases that matter (the bounds, both sides of
them, the signs of zero, the largest safe integer and what is beyond it, integers and floats).

A client validates from the served schema (the web's form renderer, D422); a keyword the dialect
does not have (``ge``, ``gt``, ``le``) is ignored, and the schema then allows what the server
refuses. The two ways a bound goes missing are both held here: a bound written on top of an
after-validator (written as a raw keyword, refused by the vocabulary test too), and a bound copied
from ``Finite`` that the type does not have (the schema would allow a negative time)."""

import json
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from pydantic import TypeAdapter, ValidationError

from aibi.core.schema.ids import MAX_SAFE_INTEGER
from aibi.core.schema.numbers import DegreesOfFreedom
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
    """The one input whose refusal text differs from before #103's fix: ``Finite``'s range check
    came first, so ``-1e300`` was ``number_out_of_range``; the floor comes first now, so it is
    ``greater_than_equal``. Refused either way, by the same code and at the same place."""
    adapter = TypeAdapter(NonNegativeFinite)
    for value in (-1e300, -float(SAFE) - 2, -SAFE - 1):
        with pytest.raises(ValidationError) as caught:
            adapter.validate_python(value)
        assert [error["type"] for error in caught.value.errors()] == ["greater_than_equal"]
    with pytest.raises(ValidationError) as caught:
        adapter.validate_python(1e300)
    assert [error["type"] for error in caught.value.errors()] == ["number_out_of_range"]
