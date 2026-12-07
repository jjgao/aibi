"""The corpus of mutation meta files the loader's reading is held to (SPEC D456): generated from
the alphabet of JDK 21's character classes for ``Properties.load``, not from a list of instances.

This is not a test: ``test_properties`` reads ``cases()`` and holds the pack's port
(``aibi.packs.onco.properties``) to the pinned table of JDK 21's outputs on every case
(``fixtures/onco/properties/jdk21.tsv``, written by ``Probe.java`` beside it from the records this
module writes when run as a script). It imports nothing of ``aibi``, and is deterministic: the
table's header holds the digest of the records, which the test compares.

The cases:

- **alphabet**: every string of one to three symbols of ``ALPHABET`` (the characters each branch of
  ``LineReader.readLine``, ``load0`` and ``loadConvert`` tells apart: ``\\``, the separators, the
  three whitespace characters, the line ends, the comment markers, ``u`` and a hexadecimal digit, a
  non-hexadecimal letter, ``,``, a key character, the BOM's bytes, the UTF-8 bytes of U+00A0,
  U+0085 and U+3000, and the controls ``\\x01``, ``\\x0b`` and ``\\x1c``), at each of the
  ``PLACES``: at the start of the key's line, between the key and the value, after the value, and
  at the end of the line before; at the value's start and inside an item, every string of one or
  two symbols; and, at each place, a seeded sample of longer strings (four to six symbols);
- **structured**: a seeded sample of the product of the structured axes (``AXES``): the line end,
  a final line end or none, a BOM, the line before (a continuation by an odd or an even run of
  ``\\``, a continued empty line, a comment line ending in ``\\``, a malformed ``\\u`` in another
  key, a continuation before a blank or a whitespace-only line, before a comment), the separator,
  the value (``,``, ``Silent,``, ``,Silent``, an empty value, an empty item inside, escapes, a
  malformed ``\\u``, a ``\\`` at the end of the file) and the line after (a repeated key, the key in
  a comment, a padded key);
- **edges**: each code point U+0000 to U+0020, U+0085, U+00A0 and U+3000 at both edges of an item,
  as UTF-8 and, below U+0100, as its one Latin-1 byte;
- **escapes**: every ASCII letter and digit after a backslash inside an item (``loadConvert``'s
  ``t``, ``n``, ``r``, ``f`` and ``u``, and any other, which it reads as itself), alone, so that
  each escape's reading is held to Java's whatever the structured sample draws;
- **blanks**: a line of a lone ``\\``, blank lines (of every line end, empty or of one space or
  tab), then an indented key, so that the whitespace skip after an empty line is held to Java's.
"""

import hashlib
import itertools
import random
import string
import struct
import sys
from collections.abc import Iterator

KEY = b"variant_classification_filter"
STUDY = b"cancer_study_identifier: s"
ALPHABET: tuple[bytes, ...] = (
    b"\\",
    b":",
    b"=",
    b" ",
    b"\t",
    b"\f",
    b"\r",
    b"\n",
    b"#",
    b"!",
    b"u",
    b"0",
    b"g",
    b",",
    b"_",
    b"\xef\xbb\xbf",
    "\u00a0".encode(),
    "\u0085".encode(),
    "\u3000".encode(),
    b"\x01",
    b"\x0b",
    b"\x1c",
)
"""JDK 21's character classes for ``Properties.load``: one symbol each (a symbol may be several
bytes, the BOM's and the UTF-8 encodings)."""


def _start(s: bytes) -> bytes:
    return STUDY + b"\n" + s + KEY + b": Silent, Intron\n"


def _between(s: bytes) -> bytes:
    return STUDY + b"\n" + KEY + s + b"Silent, Intron\n"


def _after(s: bytes) -> bytes:
    return STUDY + b"\n" + KEY + b": Silent, Intron" + s + b"\n"


def _before(s: bytes) -> bytes:
    return b"profile_name: x" + s + b"\n" + KEY + b": Silent\n"


def _value(s: bytes) -> bytes:
    return STUDY + b"\n" + KEY + b":" + s + b"Silent,Intron\n"


def _inside(s: bytes) -> bytes:
    return STUDY + b"\n" + KEY + b": Silent" + s + b",Intron\n"


PLACES = (("start", _start, 3), ("between", _between, 3), ("after", _after, 3))
PLACES += (("before", _before, 3), ("value", _value, 2), ("inside", _inside, 2))
"""Where a string of symbols is put, and the longest string put there in full."""
LONGER = 1_500
"""The longer strings (four to six symbols) sampled at each place."""

AXES: dict[str, tuple[bytes, ...]] = {
    "end": (b"\n", b"\r", b"\r\n"),
    "final": (b"yes", b"no"),
    "bom": (b"", b"\xef\xbb\xbf"),
    "before": (
        b"",
        b"profile_name: x\\\n",
        b"profile_name: x\\\\\n",
        b"profile_name: x\\\\\\\n",
        b"\\\n",
        b"#c: d\\\n",
        b"!c: d\\\n",
        b"a: \\u00zz\n",
        b"a\\u0: b\n",
        b"profile_name: x\\\n\n",
        b"profile_name: x\\\n \t\f\n",
        b"\\\n#c\n",
        b"\\\n!c\n",
        b"profile_name: x\\\n#c\n",
        b"a: \\u0041\\\n",
    ),
    "lead": (b"", b"  ", b"\t", b"\f", b"\x0b"),
    "key": (KEY, b"variant\\_classification_filter", b"\\u0076ariant_classification_filter"),
    "sep": (b":", b"=", b" ", b" :", b"\t=", b"\f:", b"::", b":\\\n  ", b"\\\n:", b" = "),
    "value": (
        b"Silent",
        b"Silent, Intron",
        b"Silent,",
        b",",
        b",Silent",
        b"",
        b"Silent,,Intron",
        b"Silent , Silent",
        b"\\u0053ilent",
        b"Si\\u006Cent",
        b"\\u0053\\u0069LENT",
        b"\\u005",
        b"\\uZZZZ",
        b"Silent\\",
        b"Silent\\\\",
        b"Silent\\tx",
        b"Silent\\rx",
        b"Silent\\fx",
        b"Silent\\gx",
        b"Silent\\,Intron",
        b"Silent\\nIntron",
        b"Silent#x",
    ),
    "after": (
        b"",
        KEY + b": Intron\n",
        b" " + KEY + b": Intron\n",
        b"#" + KEY + b": Intron\n",
        b"!" + KEY + b": Intron\n",
        KEY + b" : Intron\n",
    ),
}
"""The structured axes (a ``final`` of ``no`` drops the file's last line end)."""
STRUCTURED = 9_000
"""The structured combinations sampled."""
EDGES = (*range(0x21), 0x85, 0xA0, 0x3000)


def _structured(axes: dict[str, bytes]) -> bytes:
    end = axes["end"]
    body = axes["before"] + axes["lead"] + axes["key"] + axes["sep"] + axes["value"] + b"\n"
    body += axes["after"]
    if axes["final"] == b"no" and body.endswith(b"\n"):
        body = body[:-1]
    body = body.replace(b"\n", end)
    if axes["bom"]:
        return axes["bom"] + body
    return STUDY + end + body


def _edges() -> Iterator[bytes]:
    for point in EDGES:
        encodings = [chr(point).encode()]
        if point < 0x100 and chr(point).encode() != bytes([point]):
            encodings.append(bytes([point]))
        for c in encodings:
            yield STUDY + b"\n" + KEY + b": " + c + b"Silent" + c + b"\n"
            yield STUDY + b"\n" + KEY + b": Silent," + c + b"Intron" + c + b",IGR\n"


def _escapes() -> Iterator[bytes]:
    for letter in string.ascii_letters + string.digits:
        escape = b"\\" + letter.encode()
        yield STUDY + b"\n" + KEY + b": Silent" + escape + b"Intron\n"
        yield STUDY + b"\n" + KEY + b": " + escape + b"\n"


def _blanks() -> Iterator[bytes]:
    """A line of a lone ``\\`` (continued into an empty line), then blank lines, then an indented
    key: ``readLine`` skips the indentation after an empty line, which the structured sample
    reaches only by chance."""
    for before in (b"", b"a: b\n"):
        for lone in (b"\\", b" \\", b"\t\\", b"\f\\"):
            for end in (b"\n", b"\r\n", b"\r"):
                for blanks in (end, end * 2, end * 3, b" " + end, b"\t" + end):
                    for lead in (b"  ", b"\t", b"\f", b" \t\f"):
                        for sep in (b"=", b": "):
                            yield (
                                STUDY
                                + end
                                + before.replace(b"\n", end)
                                + lone
                                + end
                                + blanks
                                + lead
                                + KEY
                                + sep
                                + b"Silent"
                                + end
                            )


def cases() -> list[bytes]:
    """Every case, in a fixed order, repeats dropped."""
    rng = random.Random(456)
    found: dict[bytes, None] = {}
    for _, place, most in PLACES:
        for size in range(1, most + 1):
            for symbols in itertools.product(ALPHABET, repeat=size):
                found.setdefault(place(b"".join(symbols)), None)
        for _ in range(LONGER):
            size = rng.randint(4, 6)
            found.setdefault(place(b"".join(rng.choice(ALPHABET) for _ in range(size))), None)
    names = list(AXES)
    for _ in range(STRUCTURED):
        chosen = {name: rng.choice(AXES[name]) for name in names}
        found.setdefault(_structured(chosen), None)
    for case in _edges():
        found.setdefault(case, None)
    for case in _escapes():
        found.setdefault(case, None)
    for case in _blanks():
        found.setdefault(case, None)
    return list(found)


def records(found: list[bytes]) -> bytes:
    """The cases as ``Probe.java`` reads them: each a 4-byte big-endian length and its bytes."""
    return b"".join(struct.pack(">I", len(case)) + case for case in found)


def digest(found: list[bytes]) -> str:
    return hashlib.sha256(records(found)).hexdigest()


if __name__ == "__main__":
    with open(sys.argv[1], "wb") as out:
        out.write(records(cases()))
