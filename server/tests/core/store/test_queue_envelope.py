"""What a curation queue's body holds beside its items (D462): the separators and the envelope.

The server bounds a queue's items, at most ``MAX_QUEUE_ITEMS`` and at most ``MAX_QUEUE_BYTES`` of
their JSON, and counts nothing between or around them; the web client reads the operator's queue to
a cap of its own (``QUEUE_CAP_BYTES``, ``web/src/api/client.ts``), 1 MiB above the items' bound.
Here the fullest queues the server's own filling admits are written as the operator's router writes
them, with the longest envelope there is, and what they hold beside their items is measured against
that 1 MiB: with the most items (a comma between each two), with the most bytes, and with both.

Mutants: a cap of 8 MiB; the items counted as characters and not as bytes; indented JSON; a member
with a default added to each item after it was counted.
"""

import re
from pathlib import Path

import pytest

from aibi.core.operator import router
from aibi.core.schema.curation import (
    CurationQueue,
    QueueField,
    QueueNote,
    QueueProposal,
    QueueUndeclared,
)
from aibi.core.schema.limits import MAX_IDENTIFIER, MAX_QUEUE_BYTES, MAX_QUEUE_ITEMS
from aibi.core.schema.output import Output
from aibi.core.store import proposals

ALLOWED = 2**20
SHA = "sha256:" + "a" * 64
AT = "2026-01-01T00:00:00Z"
LARGEST = 2**53 - 1
CLIENT = Path(__file__).resolve().parents[4] / "web/src/api/client.ts"


def _item(kind: str, text: str) -> Output:
    if kind == "fields":
        return QueueField(
            descriptor="t",
            kind="table",
            pointer="",
            status="proposed",
            by="agent:a",
            at=AT,
            value=text,
        )
    if kind == "undeclared":
        return QueueUndeclared(descriptor="t", kind="table", pointer="/" + text)
    if kind == "proposals":
        return QueueProposal(
            id=1,
            descriptor="t",
            pointer="",
            value=text,
            remove=False,
            proposer="agent:a",
            at=AT,
            release=SHA,
            stale=False,
            accepted_in_draft=False,
        )
    # A datum of a message holds at most 200 characters.
    message = [{"data": text[start : start + 200]} for start in range(0, max(len(text), 1), 200)]
    return QueueNote.model_validate({"kind": "gap", "message": message})


def _filled(kinds: tuple[str, ...], count: int, text: str) -> tuple[int, int, bytes]:
    """The items the filling admitted, their bytes, and the body with the longest envelope."""
    queue = proposals._Filling(None)  # pyright: ignore[reportPrivateUsage]
    for kind in ("fields", "undeclared", "proposals", "notes"):
        if kind in kinds:
            item = _item(kind, text)
            for position in range(count // len(kinds)):
                queue.add(kind, position, item)
    made = CurationQueue.model_validate(
        {
            "dataset": "d" * MAX_IDENTIFIER,
            "release": SHA,
            "label": LARGEST,
            "truncated": LARGEST,
            **{kind: [item.model_dump() for item in items] for kind, items in queue.items.items()},
        }
    )
    body = router._json(made).body  # pyright: ignore[reportPrivateUsage]
    return queue.counted, queue.size, bytes(body)


ALL = ("fields", "undeclared", "proposals", "notes")


@pytest.mark.parametrize(
    ("kinds", "count", "text"),
    [
        *(((kind,), MAX_QUEUE_ITEMS, "é") for kind in ALL),
        (ALL, MAX_QUEUE_ITEMS, "é"),
        (ALL, MAX_QUEUE_ITEMS, "é" * 300),
        (ALL, MAX_QUEUE_ITEMS, "x" * 700),
        (ALL, 4 * 600, "\U0001f333" * 900),
    ],
    ids=[*ALL, "all", "two bytes a character", "one byte a character", "long items"],
)
def test_a_full_queues_body_is_its_items_and_far_under_a_mebibyte_more(
    kinds: tuple[str, ...], count: int, text: str
) -> None:
    counted, size, body = _filled(kinds, count, text)
    assert size <= MAX_QUEUE_BYTES
    assert counted == MAX_QUEUE_ITEMS or size > MAX_QUEUE_BYTES - 8192 or count < MAX_QUEUE_ITEMS
    beside = len(body) - size
    # A comma between two items of a section, and the envelope: member names, an id, two numbers.
    assert counted - 4 <= beside <= counted + 1024
    assert beside <= ALLOWED
    assert len(body) <= MAX_QUEUE_BYTES + ALLOWED


def test_the_fullest_queue_is_above_the_clients_other_cap_and_under_the_queues_own() -> None:
    # Items of 838 bytes: 10,000 of them are 8 MiB less some, so that both bounds are met at once.
    overhead = len(_item("undeclared", "").model_dump_json().encode())
    text = "x" * (MAX_QUEUE_BYTES // MAX_QUEUE_ITEMS - overhead)
    counted, size, body = _filled(("undeclared",), MAX_QUEUE_ITEMS, text)
    assert counted == MAX_QUEUE_ITEMS
    assert size > MAX_QUEUE_BYTES - MAX_QUEUE_ITEMS
    assert len(body) > 8 * 2**20
    source = CLIENT.read_text(encoding="utf-8")
    caps = {
        name: int(factor) * 2**20
        for name, factor in re.findall(
            r"^export const (\w+_CAP_BYTES) = (\d+) \* 1024 \* 1024;$", source, re.MULTILINE
        )
    }
    assert caps == {"RESPONSE_CAP_BYTES": 8 * 2**20, "QUEUE_CAP_BYTES": MAX_QUEUE_BYTES + ALLOWED}
    assert len(body) <= caps["QUEUE_CAP_BYTES"]
