"""What the release that a re-import builds is compared by with what a plain import of the same
source would give (SPEC §12.3, D482).

Of a release a reader gets, of each column, nothing or its values as they are read; of each table,
whether its rows are counted as units; which tables join; and what the rows that are not there mean.
``QUESTIONS`` sorts every field that can hide something (``curated.ALIKE`` has the others, with the
reason) by which of these it bears on, so by when what is kept in it is asked for (``keeping``). A
field or a datatype that is new to the models fails a test until it is sorted; until then a field is
asked for as a ``CLAIM`` is, and a datatype is served.
"""

from collections.abc import Mapping
from enum import StrEnum

NOT_SERVED: frozenset[str | None] = frozenset({None, "string"})
"""The datatypes of which no public tool serves a value: text, and none declared."""


class Question(StrEnum):
    """When a field is asked for that the importer reads otherwise than when it was set, and that
    says another thing than the importer does now."""

    READ = "where a value of the column is served: it decides how cells are read"
    TOKEN = "where the column has a cell and is no identifier: what is no value would be one"
    JOIN = "where both tables have rows: it relates them"
    CLAIM = "always: rows that are only not there would be read by it"
    EFFECT = "where a column is served, or a table's rows are counted, which else would not be"
    NEVER = "by D472 or D476, or no answer reads a cell otherwise by it"


_CLAIMS = (
    "table time_column status_column event_coding entry maps_to",
    "relationship parents record_filter parent_scope",
)
_READS = "datatype units range permissible_values derived list_syntax absent"
_JOINS = "child_table child_columns parent_table parent_columns cardinality role"
QUESTIONS: Mapping[str, Mapping[str, Question]] = {
    "table": {
        "primary_key": Question.EFFECT,
        "role": Question.EFFECT,
        "source": Question.READ,
        "withhold_under_k": Question.NEVER,
    },
    "column": {
        **dict.fromkeys(_READS.split(), Question.READ),
        **dict.fromkeys(("missing_codes", "assumed"), Question.TOKEN),
        "identifier": Question.EFFECT,
        **dict.fromkeys(("maps_to", "source"), Question.NEVER),
    },
    "relationship": dict.fromkeys(_JOINS.split(), Question.JOIN),
    "endpoint": dict.fromkeys(_CLAIMS[0].split(), Question.CLAIM),
    "coverage": dict.fromkeys(_CLAIMS[1].split(), Question.CLAIM),
}


def question(kind: str, pointer: str) -> Question:
    """The question of a field, by its pointer; of an extension's member, which a pack reads as it
    likes, ``CLAIM``; and of a whole descriptor that was removed, ``EFFECT``."""
    if not pointer:
        return Question.EFFECT
    _, part, *name = pointer.split("/")
    if part != "fields" or kind not in QUESTIONS:
        return Question.CLAIM
    return QUESTIONS[kind].get("/".join(name), Question.CLAIM)


__all__ = ["NOT_SERVED", "QUESTIONS", "Question", "question"]
