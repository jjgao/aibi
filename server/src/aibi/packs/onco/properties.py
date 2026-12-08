"""cBioPortal's loader's reading of a meta file (SPEC D456): a port of JDK 21's
``java.util.Properties.load(InputStream)``, the reading ``GeneticProfileReader`` (cbioportal-core
47890bb, lines 349-362) gives the mutation meta's ``variant_classification_filter`` before it
filters a MAF row.

The loader makes a ``TrimmedProperties`` (a ``Properties`` whose ``getProperty`` trims), loads the
meta file's raw bytes into it, then splits the key's value at ``,`` (Java's ``String.split``, which
drops trailing empty items) and trims each item. The validator reads the same file otherwise
(``meta.parse``), and the pack refuses an import where the two readings of the key differ
(``meta.loader_filter``); this module is the loader's half, held to a pinned table of JDK 21's
outputs (``fixtures/onco/properties/``).

What the port reads, as JDK 21 does:

- the bytes as ISO-8859-1, one character a byte: no BOM is skipped, no newline rewritten;
- the line ends ``\\n``, ``\\r`` and ``\\r\\n``; the whitespace is space, tab and form feed alone
  (not ``\\x0b``, U+0085 or U+00A0), skipped at the start of a line;
- a line whose run of ``\\`` at its end is odd continues on the next physical line (that ``\\``
  dropped, a ``\\r\\n`` taken as one end, the next line's leading whitespace skipped); an even run
  does not; a ``\\`` at the end of the file is dropped; a blank or whitespace-only line ends a
  continued line that holds a character, and is skipped by one that holds none;
- ``#`` or ``!`` begins a comment only while the logical line holds no character yet, and a comment
  runs to the end of its physical line (it never continues);
- the key ends at the first ``=``, ``:``, space, tab or form feed no odd run of ``\\`` escapes; then
  whitespace, at most one ``=`` or ``:`` and whitespace are skipped before the value;
- in a key and a value, ``\\t``, ``\\n``, ``\\r`` and ``\\f`` are those characters, ``\\uXXXX`` the
  code unit, and any other ``\\x`` is ``x``; a ``\\u`` not followed by four hexadecimal digits
  makes Java throw (``MalformedError``), so the loader does not import the profile;
- a repeated key keeps its last value.

The module is pure: bytes in, a reading out, or ``MalformedError``; nothing else is raised, and
the work is linear in the bytes.
"""

from collections.abc import Mapping
from types import MappingProxyType

KEY = "variant_classification_filter"
"""The mutation meta's key the loader reads its skip set from."""
WHITESPACE = frozenset(" \t\f")
"""The characters JDK 21's ``Properties`` reads as whitespace."""
ENDS = frozenset("\r\n")
COMMENTS = frozenset("#!")
SEPARATORS = frozenset("=:")
HEX = frozenset("0123456789abcdefABCDEF")
ESCAPES: Mapping[str, str] = MappingProxyType({"t": "\t", "n": "\n", "r": "\r", "f": "\f"})
TRIMMED = " "
"""``String.trim`` strips every code point up to this one from both ends (``str.strip`` would
strip other whitespace too, and not ``\\x01``)."""


class MalformedError(Exception):
    """A ``\\u`` escape not followed by four hexadecimal digits: Java's ``loadConvert`` throws
    ``IllegalArgumentException``."""


def logical_lines(text: str) -> list[str]:
    """The logical lines of ``text`` as ``Properties.LineReader.readLine`` reads them: comments
    and blank lines left out, continuations joined, each line's escapes still written."""
    found: list[str] = []
    size = len(text)
    at = 0
    while True:
        line: list[str] = []
        skipping = True
        appended = False
        backslash = False
        while True:
            if at >= size:
                if line:
                    found.append("".join(line[:-1] if backslash else line))
                return found
            point = text[at]
            at += 1
            if skipping:
                if point in WHITESPACE:
                    continue
                if not appended and point in ENDS:
                    continue
                skipping = False
                appended = False
            if not line and point in COMMENTS:
                while at < size and text[at] not in ENDS:
                    at += 1
                at += 1
                skipping = True
                continue
            if point not in ENDS:
                line.append(point)
                backslash = not backslash if point == "\\" else False
                continue
            if not line:
                skipping = True
                continue
            if at >= size:
                found.append("".join(line[:-1] if backslash else line))
                return found
            if not backslash:
                found.append("".join(line))
                break
            line.pop()
            skipping = True
            appended = True
            backslash = False
            if point == "\r" and text[at] == "\n":
                at += 1


def unescaped(text: str) -> str:
    """A key or a value with its escapes read (``loadConvert``), or ``MalformedError``."""
    if "\\" not in text:
        return text
    out: list[str] = []
    size = len(text)
    at = 0
    while at < size:
        point = text[at]
        at += 1
        if point != "\\":
            out.append(point)
            continue
        if at >= size:
            raise MalformedError  # unreachable: a line never ends in an odd run of backslashes
        point = text[at]
        at += 1
        if point != "u":
            out.append(ESCAPES.get(point, point))
            continue
        if at > size - 4:
            raise MalformedError
        value = 0
        for digit in text[at : at + 4]:
            if digit not in HEX:
                raise MalformedError
            value = value * 16 + int(digit, 16)
        at += 4
        out.append(chr(value))
    return "".join(out)


def load(raw: bytes) -> dict[str, str]:
    """The keys and values ``Properties.load`` reads from ``raw`` (``load0``), the last of a
    repeated key kept, or ``MalformedError``."""
    found: dict[str, str] = {}
    for line in logical_lines(raw.decode("latin-1")):
        limit = len(line)
        end = 0
        start = limit
        separated = False
        backslash = False
        while end < limit:
            point = line[end]
            if not backslash and point in SEPARATORS:
                start = end + 1
                separated = True
                break
            if not backslash and point in WHITESPACE:
                start = end + 1
                break
            backslash = not backslash if point == "\\" else False
            end += 1
        while start < limit:
            point = line[start]
            if point not in WHITESPACE:
                if separated or point not in SEPARATORS:
                    break
                separated = True
            start += 1
        key = unescaped(line[:end])
        found[key] = unescaped(line[start:])
    return found


def trim(value: str) -> str:
    """``String.trim``: every code point up to U+0020 stripped from both ends."""
    first = 0
    last = len(value)
    while first < last and value[first] <= TRIMMED:
        first += 1
    while last > first and value[last - 1] <= TRIMMED:
        last -= 1
    return value[first:last]


def split(value: str) -> list[str]:
    """``String.split(",")``: the items, the trailing empty ones dropped (a value without a comma
    is one item, the empty value included)."""
    items = value.split(",")
    if len(items) == 1:
        return items
    while items and items[-1] == "":
        items.pop()
    return items


def loader_items(raw: bytes) -> frozenset[str] | None:
    """The set the loader filters a MAF row's class against: ``None`` where the meta has no
    ``KEY``, else its trimmed value's items, each trimmed (the empty item kept: the loader keeps
    it); or ``MalformedError``."""
    value = load(raw).get(KEY)
    if value is None:
        return None
    return frozenset(trim(item) for item in split(trim(value)))


__all__ = [
    "KEY",
    "MalformedError",
    "load",
    "loader_items",
    "logical_lines",
    "split",
    "trim",
    "unescaped",
]
