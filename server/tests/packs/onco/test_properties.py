"""The loader's reading of the mutation meta (SPEC D456): the pack's port of JDK 21's
``Properties.load`` (``aibi.packs.onco.properties``) held to a pinned table of Java's outputs, and
the importer's decision (``meta.loader_filter``) held to it.

The corpus (``properties_corpus.py``) is generated over the alphabet of the JDK's character
classes; ``fixtures/onco/properties/jdk21.tsv`` is what ``Probe.java`` beside it wrote from it under
JDK 21 (its header names the JDK and the corpus's digest, which this module compares, so a changed
generator fails until the table is written again). CI needs no Java.

- the port equals the table on every case (the only check that holds the port: the decision below
  is computed from the port);
- the importer accepts a case iff the validator's reading (``meta.parse``) and the port's agree
  once empty items are dropped, the load does not throw and the items keep the member's bounds,
  and then the member is the table's set without the empty item;
- the port is total (a reading or ``MalformedError``) on arbitrary bytes, and linear;
- JDK 21's behaviours the round named (a to k), each by a case.
"""

import contextlib
import functools
import importlib
import importlib.util
import re
import time
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aibi.core.schema.pack_api import Refused

HERE = Path(__file__).resolve().parent
TABLE = HERE.parents[3] / "fixtures" / "onco" / "properties" / "jdk21.tsv"
NAME = "meta_mutations.txt"


def _pack() -> tuple[ModuleType, ModuleType]:
    """The pack's ``meta`` and ``properties``, imported in a test's body alone (``test_lazy``)."""
    return (
        importlib.import_module("aibi.packs.onco.meta"),
        importlib.import_module("aibi.packs.onco.properties"),
    )


@functools.cache
def corpus() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "properties_corpus", HERE / "properties_corpus.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


Reading = frozenset[str] | None | str
"""A reading: the loader's item set, ``None`` (no key) or ``"EXC"`` (the load throws)."""


def _decoded(item: str) -> str:
    return re.sub(r"\\u([0-9a-f]{4})", lambda m: chr(int(m.group(1), 16)), item)


def _parsed(result: str) -> Reading:
    if result == "null":
        return None
    if result == "EXC":
        return "EXC"
    assert result.startswith("SET"), result
    count, _, body = result[3:].partition(":")
    items = body.split("|") if int(count) else []
    assert len(items) == int(count), result
    return frozenset(_decoded(item) for item in items)


@functools.cache
def table() -> tuple[str, str, list[Reading]]:
    """The table's two header lines and its readings, one a case."""
    lines = TABLE.read_text(encoding="utf-8").splitlines()
    jdk, digest = lines[0], lines[1]
    found: list[Reading] = []
    for line in lines[2:]:
        run, _, result = line.partition("\t")
        found += [_parsed(result)] * int(run)
    return jdk, digest, found


def ported(raw: bytes) -> Reading:
    _, properties = _pack()
    try:
        return properties.loader_items(raw)
    except properties.MalformedError:
        return "EXC"


def test_the_table_is_jdk_21_s_of_this_corpus() -> None:
    """The table was written under JDK 21 (the pin builds on Temurin 21) from this generator's
    corpus, case for case."""
    jdk, digest, readings = table()
    cases = corpus().cases()
    assert jdk.startswith("# java.util.Properties.load under JDK 21."), jdk
    assert digest == f"# corpus {len(cases)} cases, sha256 {corpus().digest(cases)}"
    assert len(readings) == len(cases) > 60_000
    kinds = {type(r).__name__ if not isinstance(r, str) else r for r in readings}
    assert kinds == {"NoneType", "EXC", "frozenset"}


def test_the_port_is_the_table() -> None:
    """The port's reading equals Java's on every case of the corpus."""
    _, _, readings = table()
    wrong = [
        (case, want, got)
        for case, want in zip(corpus().cases(), readings, strict=True)
        if (got := ported(case)) != want
    ]
    assert wrong == []


def _decision(raw: bytes) -> tuple[str, Any]:
    meta, _ = _pack()
    try:
        found = meta.parse(raw, NAME)
    except Refused as refused:
        return ("parse", str(refused.refusals[0].code))
    try:
        return ("accepted", meta.loader_filter(raw, found, NAME))
    except Refused as refused:
        return ("refused", str(refused.refusals[0].code))


def _printable(item: str) -> bool:
    return all(" " <= c <= "~" for c in item)


def test_the_importer_accepts_iff_the_readings_agree_and_takes_the_loader_s() -> None:
    """On every case: accepted iff ``meta.parse`` reads the file, Java's load does not throw, the
    two readings agree once empty items are dropped and every item is within the member's bounds
    (at most 64 items of 1 to 64 printable ASCII characters); and an accepted member is exactly
    Java's set without the empty item, sorted. Every outcome is reached."""
    meta, properties = _pack()
    _, _, readings = table()
    outcomes: dict[str, int] = {}
    for case, want in zip(corpus().cases(), readings, strict=True):
        outcome, found = _decision(case)
        key = outcome if outcome == "accepted" else found
        outcomes[key] = outcomes.get(key, 0) + 1
        if outcome == "parse":
            continue
        if want == "EXC":
            assert (outcome, found) == ("refused", "onco.META_LOAD"), case
            continue
        value = meta.parse(case, NAME).get(properties.KEY)
        validated = None if value is None else {i.strip() for i in value.split(",")} - {""}
        loader = None if want is None else set(want) - {""}
        if validated != loader:
            assert (outcome, found) == ("refused", "onco.FILTER_READING"), case
            continue
        if loader is None:
            assert (outcome, found) == ("accepted", None), case
            continue
        valid = len(loader) <= 64 and all(
            len(i) <= 64 and _printable(i) and i == properties.trim(i) for i in loader
        )
        if not valid:
            assert outcome == "refused", case
            assert found in ("onco.FILTER_ITEM", "onco.FILTER_ITEMS"), case
            continue
        assert (outcome, found) == ("accepted", tuple(sorted(loader))), case
    assert outcomes.get("accepted", 0) > 1_000
    for code in ("onco.META_LOAD", "onco.FILTER_READING", "onco.FILTER_ITEM", "onco.META_FILE"):
        assert outcomes.get(code, 0) > 0, (code, outcomes)


@settings(max_examples=500, deadline=None)
@given(st.binary(max_size=200))
def test_the_port_is_total(raw: bytes) -> None:
    """A reading or ``MalformedError``, nothing else, on any bytes; and the importer's decision a
    reading or ``Refused``."""
    meta, properties = _pack()
    with contextlib.suppress(properties.MalformedError):
        properties.loader_items(raw)
    with contextlib.suppress(Refused):
        meta.loader_filter(raw, {}, NAME)


@settings(max_examples=300, deadline=None)
@given(st.text(alphabet="\\:= \t\f\r\n#!u0Ag,_\ufeff\xa0\x85\x01\x0bk", max_size=60))
def test_the_port_is_total_over_the_alphabet(text: str) -> None:
    _, properties = _pack()
    with contextlib.suppress(properties.MalformedError):
        properties.load(text.encode("utf-8"))


def test_the_port_is_linear() -> None:
    """Long runs of each class read in time linear in their length."""
    for unit in (b"\\", b" ", b"\\\n", b"#\n", b"a=", b"\\u0041", b"\r\n", b",", b"\\\\"):
        small = unit * 20_000
        large = unit * 80_000
        start = time.perf_counter()
        ported(small)
        middle = time.perf_counter()
        ported(large)
        end = time.perf_counter()
        assert end - middle < 12 * (middle - start) + 0.05, unit


K = b"variant_classification_filter"
BEHAVIOURS: dict[str, tuple[bytes, Reading]] = {
    "a: \\r alone ends a line": (b"a: b\r" + K + b": Silent\r", frozenset({"Silent"})),
    "a: \\r\\n after a continuation is one end": (
        b"profile_name: x\\\r\n" + K + b": Silent",
        None,
    ),
    "b: \\x0b is no whitespace": (b"\x0b" + K + b": Silent\n", None),
    "b: U+00A0 is no whitespace": ("\u00a0".encode("latin-1") + K + b": Silent\n", None),
    "c: a blank line ends a continuation": (
        b"profile_name: x\\\n\n" + K + b": Silent\n",
        frozenset({"Silent"}),
    ),
    "c: a whitespace-only line ends one": (
        b"profile_name: x\\\n \t\f\n" + K + b": Silent\n",
        frozenset({"Silent"}),
    ),
    "d: a comment after an empty continued line": (
        b"\\\n#c\n" + K + b": Silent\n",
        frozenset({"Silent"}),
    ),
    "d: a # in a continued line is content": (
        b"a: x\\\n#" + K + b": Silent\n",
        None,
    ),
    "e: an even run of backslashes does not continue": (
        b"profile_name: x\\\\\n" + K + b": Silent\n",
        frozenset({"Silent"}),
    ),
    "e: an odd run continues": (b"profile_name: x\\\\\\\n" + K + b": Silent\n", None),
    "f: a comment ending in a backslash does not continue": (
        b"!c: d\\\n" + K + b": Silent\n",
        frozenset({"Silent"}),
    ),
    "g: a backslash at the end of the file is dropped": (
        K + b": Silent\\",
        frozenset({"Silent"}),
    ),
    "h: escapes": (K + b": S\\ilent\\tx", frozenset({"Silent\tx"})),
    "i: a malformed \\u in another key throws": (
        b"profile_description: see C:\\users\\x\n" + K + b": Silent\n",
        "EXC",
    ),
    "j: whitespace, then a separator": (K + b" : Silent\n", frozenset({"Silent"})),
    "k: a lone comma is present and empty": (K + b": ,\n", frozenset()),
    "k: trailing empty items dropped": (K + b": Silent,\n", frozenset({"Silent"})),
    "k: an inner empty item kept": (K + b": Silent,,IGR\n", frozenset({"Silent", "", "IGR"})),
    "the BOM is content": (b"\xef\xbb\xbf" + K + b": Silent\n", None),
    "the last of a repeated key": (
        K + b": Silent\n" + K + b": Intron\n",
        frozenset({"Intron"}),
    ),
}


@pytest.mark.parametrize("name", list(BEHAVIOURS))
def test_jdk_21_s_behaviours(name: str) -> None:
    """Each behaviour of JDK 21's ``Properties.load`` the verification round named, by a case
    (each also in the table's corpus or its class)."""
    raw, want = BEHAVIOURS[name]
    assert ported(raw) == want
