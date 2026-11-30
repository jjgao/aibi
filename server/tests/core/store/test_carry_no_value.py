"""A re-import never makes a plain value of a spelling that the stored release and the importer
both read as no value (SPEC D241, D450): a brute force straight through ``carry_forward``.

One column, ``t.v``, varies; the spellings are ``""``, ``9`` (which an ``integer`` column parses, so
that the hazard under that datatype is seen) and ``" "`` (a value of spaces is a value: tokens are
matched exactly, D450). Its missing codes and its assumption's tokens range over four sets of them
(``{9}``, ``{" "}``, ``{"", 9}``, ``{"", " "}``: ``""`` there or not), in the base and in the
importer's new proposal, each field under every entry kind (the importer's ``imported``,
``proposed`` and ``imported_default``; an operator's assertion with no inference and over another
inference; an agent's proposal); the base column is also absent (a column new to the release). The
base's datatype is ``category``; the new proposal's is ``category``, ``string`` or ``integer``, so
that a datatype that admits no assumption (the settle drops a proposed one) and a typed one are
held too. The oracle is independent of the rule: it reads each spelling with ``ColumnCells`` under
the base, the new proposal and the merged result, and finds the hazard where the first two read it
as no plain value and the merge as a plain value (a PRESENT cell that is not the assumed value).
The carry refuses with the rule's refusal if and only if the oracle finds it, but for the stated
over-approximation: under a datatype that is no text (``integer``) a spelling that is neither a
code nor a token reads UNPARSED, not plain, so a spelling both the base and the new proposal read
as no value (a code or a token, not unparsed) and the merge leaves unparsed is refused although no
value is read (a first import of the same proposal refuses too; every such refusal is counted
apart and held to that shape, and ``test_the_rule_over_approximates_a_typed_column`` names one). A
merge the carry refused before the rule (``settle``) is counted apart.
"""

import itertools
from collections import Counter
from collections.abc import Sequence
from typing import Any

import pytest
from pydantic import TypeAdapter

from aibi.core.schema.descriptors import ColumnDescriptor, Descriptor
from aibi.core.schema.release import check_release
from aibi.core.store import carry
from aibi.core.store.carry import CarryRefused, carry_forward
from aibi.core.store.cells import ColumnCells

AT = "2026-01-01T00:00:00Z"
IMPORTER = "importer:test@1"
OPERATOR = "operator:ada"
AGENT = "agent:bot"
SPELLINGS = ("", "9", " ")
VALUE = "v"
COLUMN = "t.v"
_ADAPTER: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)

SETS: list[list[str]] = [["9"], [" "], ["", "9"], ["", " "]]
"""The sets of spellings a field holds: each route the rule tells apart needs a spelling shared or
not shared, and ``""`` there or not."""
DATATYPES = ("category", "string", "integer")
"""The new proposal's datatype."""
OTHER_CODES = {"b": "UNKNOWN"}
OTHER_ASSUMED = {"value": VALUE, "tokens": ["a"]}
"""The other inference an operator's assertion is over."""
BASE_KINDS = ("imported", "proposed", "imported_default", "asserted", "asserted over", "agent")
IMPORTER_KINDS = ("imported", "proposed", "imported_default")
NEW_KINDS = ("imported", "proposed")
"""An importer's new entry is ``imported_default`` only where it would be ``imported`` for the
carry: a new proposal is dropped only at ``proposed``, and only a carried guess is replaced."""


def _entry(kind: str, value: Any, other: Any) -> dict[str, Any]:
    if kind in IMPORTER_KINDS:
        return {"status": kind, "by": IMPORTER, "at": AT, "inferred": value}
    if kind == "asserted":
        return {"status": "asserted", "by": OPERATOR, "at": AT}
    if kind == "asserted over":
        return {"status": "asserted", "by": OPERATOR, "at": AT, "inferred": other}
    assert kind == "agent"
    return {"status": "proposed", "by": AGENT, "at": AT}


def _described(kind: str, id: str, fields: dict[str, Any]) -> Descriptor:
    curation: dict[str, Any] = {"/label": _entry("imported", id, None)}
    curation.update({f"/fields/{key}": _entry("imported", v, None) for key, v in fields.items()})
    written = {"kind": kind, "id": id, "version": 1, "label": id, "fields": fields}
    return _ADAPTER.validate_python({**written, "curation": curation})


OTHERS = [
    _described("dataset", "dataset", {"name": "Test"}),
    _described("table", "t", {"role": "entity", "primary_key": ["id"]}),
    _described("column", "t.id", {"datatype": "string"}),
]


def _column(
    codes: Sequence[str] | None,
    codes_kind: str,
    tokens: Sequence[str] | None,
    tokens_kind: str,
    datatype: str = "category",
) -> Descriptor:
    fields: dict[str, Any] = {"datatype": datatype}
    if datatype == "list<category>":
        fields["list_syntax"] = {"format": "delimited", "delimiter": ";"}
    written = _described("column", COLUMN, fields).model_dump(mode="json")
    if codes is not None:
        value = dict.fromkeys(codes, "UNKNOWN")
        written["fields"]["missing_codes"] = value
        written["curation"]["/fields/missing_codes"] = _entry(codes_kind, value, OTHER_CODES)
    if tokens is not None:
        value = {"value": VALUE, "tokens": sorted(tokens)}
        written["fields"]["assumed"] = value
        written["curation"]["/fields/assumed"] = _entry(tokens_kind, value, OTHER_ASSUMED)
    return _ADAPTER.validate_python(written)


def _fields(kinds: Sequence[str]) -> list[tuple[list[str] | None, str]]:
    found: list[tuple[list[str] | None, str]] = [(None, "")]
    return found + [(chosen, kind) for chosen in SETS for kind in kinds]


def _reads_plain(descriptor: Descriptor, spelling: str) -> bool:
    """Whether the column reads the spelling as a plain value: a PRESENT cell that is not the
    assumed value (a code, an assumed token, ``""`` and an unparsed token are none)."""
    assert isinstance(descriptor, ColumnDescriptor)
    fields = descriptor.fields
    cell = ColumnCells(
        fields.datatype, fields.missing_codes, fields.list_syntax, fields.assumed
    ).cell(spelling)
    return str(cell.state) == "PRESENT" and cell.value != VALUE


def _plain(descriptor: Descriptor | None) -> dict[str, bool]:
    """Whether each spelling reads as a plain value under the column (none, if there is none)."""
    if descriptor is None:
        return dict.fromkeys(SPELLINGS, False)
    return {spelling: _reads_plain(descriptor, spelling) for spelling in SPELLINGS}


def _unparsed(descriptor: Descriptor, spelling: str) -> bool:
    """Whether the column reads the spelling as no value of its datatype, and neither a code nor a
    token (``ColumnCells`` counts it)."""
    assert isinstance(descriptor, ColumnDescriptor)
    fields = descriptor.fields
    cells = ColumnCells(fields.datatype, fields.missing_codes, None, fields.assumed)
    cells.cell(spelling)
    return cells.unparsed_cells == 1


def _bases() -> list[Descriptor | None]:
    found: list[Descriptor | None] = [None]
    for (codes, codes_kind), (tokens, tokens_kind) in itertools.product(
        _fields(BASE_KINDS), _fields(BASE_KINDS)
    ):
        column = _column(codes, codes_kind, tokens, tokens_kind)
        if not check_release([*OTHERS, column]):
            found.append(column)
    return found


NEWS = [
    _column(codes, codes_kind, tokens, tokens_kind, datatype)
    for datatype in DATATYPES
    for (codes, codes_kind), (tokens, tokens_kind) in itertools.product(
        _fields(NEW_KINDS), _fields(NEW_KINDS)
    )
    if not set(codes or ()) & set(tokens or ())
]
"""The importer's proposals: none gives a spelling as a code and as a token (no datatype admits
that), and a datatype that admits no assumption is given one all the same, as a pack may."""


def _datatype(descriptor: Descriptor) -> str | None:
    assert isinstance(descriptor, ColumnDescriptor)
    return descriptor.fields.datatype


@pytest.mark.parametrize("codes_kind", ["absent", *BASE_KINDS])
def test_the_carry_refuses_iff_the_merge_makes_a_no_value_spelling_plain(
    codes_kind: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Split by the base's ``missing_codes`` entry kind (``absent``: none, or no base column)."""
    settled: list[list[Descriptor]] = []
    real = carry._Carrying.settle  # pyright: ignore[reportPrivateUsage]

    def recorded(self: Any) -> list[Descriptor]:
        found = real(self)
        settled.append(found)
        return found

    monkeypatch.setattr(carry._Carrying, "settle", recorded)  # pyright: ignore[reportPrivateUsage]
    counted: Counter[str] = Counter()
    mismatches: list[tuple[Any, ...]] = []
    for base in _bases():
        if base is None:
            kind = "absent"
        else:
            entry = base.curation.get("/fields/missing_codes")
            kind = "absent" if entry is None else _kind(entry.model_dump(mode="json"))
        if kind != codes_kind:
            continue
        before = [*OTHERS] if base is None else [*OTHERS, base]
        read_before = _plain(base)
        for new in NEWS:
            settled.clear()
            try:
                carried = carry_forward(before, [], [*OTHERS, new])
            except CarryRefused as error:
                if not settled:
                    counted["refused before the rule"] += 1
                    continue
                refused = True
                [merged] = [d for d in settled[0] if d.id == COLUMN]
                paths = {refusal.path for refusal in error.refusals}
                assert paths == {f"/descriptors/{COLUMN}/fields/assumed"}
            else:
                refused = False
                [merged] = [d for d in carried.descriptors if d.id == COLUMN]
            read_new, read_merged = _plain(new), _plain(merged)
            hazard = any(
                not read_before[s] and not read_new[s] and read_merged[s] for s in SPELLINGS
            )
            if base is None:
                hazard = any(not read_new[s] and read_merged[s] for s in SPELLINGS)
            if refused and not hazard and _datatype(merged) == "integer":
                # the stated over-approximation: a spelling both sides read as no value, which
                # the merge leaves unparsed
                unread = [
                    s
                    for s in SPELLINGS
                    if s
                    and not read_new[s]
                    and not _unparsed(new, s)
                    and (base is None or (not read_before[s] and not _unparsed(base, s)))
                ]
                assert any(_unparsed(merged, s) for s in unread), (base, new, merged)
                counted["refused, over-approximated"] += 1
                continue
            counted["refused by the rule" if refused else "published"] += 1
            if refused:
                counted[f"refused by the rule, {_datatype(new)}"] += 1
            if refused != hazard:
                mismatches.append((base, new, merged, refused))
    assert not mismatches, mismatches[:3]
    assert counted["published"] > 0
    assert counted["refused by the rule"] > 0
    assert counted["refused, over-approximated"] > 0
    for datatype in DATATYPES:
        # each axis holds the property itself: a real hazard refused (a spelling the merge reads
        # as plain that the base and the proposal read as no value), not only the allowance. A
        # ``category`` proposal makes a hazard only against a base that holds a code, and the
        # ``absent`` bucket holds none
        if datatype == "category" and codes_kind == "absent":
            continue
        assert counted[f"refused by the rule, {datatype}"] > 0, datatype


def _kind(entry: dict[str, Any]) -> str:
    if entry["by"] == AGENT:
        return "agent"
    if entry["status"] == "asserted":
        return "asserted over" if "inferred" in entry else "asserted"
    return entry["status"]


REFUSED = {f"/descriptors/{COLUMN}/fields/assumed"}
"""The paths of the rule's refusal."""


def _refusals(base: Descriptor | None, new: Descriptor) -> set[str]:
    """The paths the carry refuses at (none: it publishes)."""
    before = [*OTHERS] if base is None else [*OTHERS, base]
    try:
        carry_forward(before, [], [*OTHERS, new])
    except CarryRefused as error:
        return {refusal.path or "" for refusal in error.refusals}
    return set()


def test_the_datatype_the_proposal_gives_is_read() -> None:
    """The string route: the base's code ``a`` becomes a token of a pack's ``proposed`` assumption
    over a ``string`` column, which admits none, so the settle drops it and the merge would read
    ``a`` as a plain string: refused (a rule that looked at ``category`` alone would publish it)."""
    base = _column(["a"], "imported", None, "")
    assert _refusals(base, _column(None, "", ["a"], "proposed", "string")) == REFUSED
    merged = _column(None, "", None, "", "string")
    assert _reads_plain(merged, "a")


def test_a_missing_code_is_not_published_as_a_number() -> None:
    """The integer route: the base's missing code ``9`` becomes a token of a pack's ``proposed``
    assumption over an ``integer`` column, which admits none, so the settle drops it and the merge
    would read ``9`` as the number 9 (a code ``999`` on an age column, the age 999): refused."""
    base = _column(["9"], "imported", None, "")
    new = _column(None, "", ["9"], "proposed", "integer")
    assert _refusals(base, new) == REFUSED
    assert _refusals(None, new) == REFUSED
    merged = _column(None, "", None, "", "integer")
    assert _plain(merged)["9"]
    assert not _plain(base)["9"]


@pytest.mark.parametrize(
    ("datatype", "spelling"),
    [("number", "9"), ("list<category>", "9"), ("boolean", "true")],
)
def test_a_missing_code_is_not_published_as_a_value_of_any_datatype(
    datatype: str, spelling: str
) -> None:
    """The route holds under every datatype a proposed assumption is dropped from (D450): the base's
    missing code becomes a token of a pack's ``proposed`` assumption over a ``number``, a delimited
    ``list<category>`` or a ``boolean`` column, which admit none, so the settle drops it and the
    merge would read the spelling as a value (the number 9, the one-item list, ``true``): refused,
    once, at the assumption, as for a ``category``, a ``string`` and an ``integer`` column. The
    brute force ranges over those three; a rule that exempted a spelling its datatype parses, or
    skipped lists or booleans, would pass it."""
    base = _column([spelling], "imported", None, "")
    new = _column(None, "", [spelling], "proposed", datatype)
    assert _refusals(base, new) == REFUSED
    assert _refusals(None, new) == REFUSED
    merged = _column(None, "", None, "", datatype)
    assert _reads_plain(merged, spelling)
    assert not _reads_plain(base, spelling)


def test_the_rule_over_approximates_a_typed_column() -> None:
    """The stated over-approximation, named: the same proposal over an ``integer`` column, where the
    merge leaves ``a`` unparsed, which reads no plain value (EMPTY, counted as unparsed), is
    refused all the same, as it is for a column new to the release; a proposal that keeps ``a`` a
    token or a code is not."""
    base = _column(["a"], "imported", None, "")
    typed = _column(None, "", ["a"], "proposed", "integer")
    merged = _column(None, "", None, "", "integer")
    assert not _reads_plain(merged, "a")
    assert _unparsed(merged, "a")
    assert _refusals(base, typed) == REFUSED
    assert _refusals(None, typed) == REFUSED
    assert _refusals(base, _column(["a"], "imported", None, "", "integer")) == set()


def test_a_code_a_typed_cell_matches_is_no_token_to_it() -> None:
    """The stated under-approximation (D450): a missing code matches the canonical string of a
    typed cell (the integer ``99``), an assumed token only a text cell. A spelling that is a code
    in the base and a token in the proposal is published for the integer cell, which the merged
    column reads as PRESENT, as a first import of the same proposal reads it; no shipped importer
    proposes a token on a typed source's column."""
    base = _column(["99"], "imported", None, "")
    new = _column(None, "", ["99"], "proposed")
    assert _refusals(base, new) == set()
    for column in (base, _column(None, "", ["99"], "proposed")):
        assert isinstance(column, ColumnDescriptor)
        fields = column.fields
        cell = ColumnCells(fields.datatype, fields.missing_codes, None, fields.assumed).cell(99)
        assert str(cell.state) == ("UNKNOWN" if column is base else "PRESENT")
