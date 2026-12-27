"""The ``onco.genomic`` leaf kind beyond the oracle (SPEC D455, M4.3 slice 1): the no-coverage
lists (sizes, digests, the property that they never say TRUE where the filter would not), the
class partition against the predictor's table written from cBioPortal's source, the gene token's
domain, the parser's refusals and their bounded echo, the schema and summary, the leaf budget at
both units, the equivalence of the leaf with the hand-written clause (one id, one count at *k* 2
to 5), a smoke of the oracle, D438's state guards around every test (``leaf_state_guard``, which
the collection requires of every module that calls the leaf), a corpus that executes every line
of ``genomic.py`` under them, and the ``genomic`` job's report check.

``genomic/test_genomic_oracle`` (CI's ``genomic`` job, ``-m genomic``) holds the leaf's answers to
the independent predictor on whole studies, and that no compile gives a shape the coverage
refuses.
"""

import ast
import contextlib
import functools
import hashlib
import importlib.util
import itertools
import json
import random
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aibi.core.schema.document import PackLeaf
from aibi.core.schema.limits import MAX_LEAVES, MAX_LIST, MAX_VALUES
from aibi.core.schema.output import DataSegment, TextSegment
from aibi.core.schema.pack_api import PackRegistry, Refused

pytestmark = pytest.mark.usefixtures("leaf_state_guard")
"""D438's state guards around every test that calls the leaf (``conftest.leaf_state_guard``)."""

HERE = Path(__file__).resolve().parent
MODULE = "aibi.packs.onco.genomic"


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def predictor() -> ModuleType:
    return _load("genomic_predictor_unit", HERE / "genomic_predictor.py")


@functools.cache
def oracle() -> ModuleType:
    return _load("genomic_oracle_unit", HERE / "genomic" / "test_genomic_oracle.py")


@pytest.fixture
def genomic() -> ModuleType:
    return importlib.import_module(MODULE)


# --- The no-coverage lists ------------------------------------------------------------------------

DIGESTS = {
    "mut": (288, "855282dba82dbb9001711977960ec3320d0966555abb2d5e9470e86621dfadfb"),
    "mut_tert": (256, "6b4e7f46bb98483ffb70e5cb45e89bbe15bb0f4a315e5534dbf9c485dd89cc02"),
    "status": (536, "133678abafd57a60e275f7beeafb4721c5833b705068d1dba1f991f34579adf8"),
}
SIZES = {
    "MISSENSE": 7,
    "NONSENSE": 7,
    "NONSTART": 7,
    "NONSTOP": 3,
    "FRAMESHIFT": 17,
    "INFRAME": 20,
    "SPLICE": 18,
    "TRUNC": 58,
}
NARROW_AND_TRUNC = tuple(SIZES)


def _digest(values: list[str]) -> str:
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def test_the_lists_are_pinned(genomic: ModuleType) -> None:
    """D455: MUT's ``negate`` list (288 values; 256 on TERT, without ``5'Flank``'s 32), the
    status's (536), PROMOTER's 32 and each term's four-form list, by size and digest; their union
    85 values, every list far inside ``MAX_LIST`` and four entries' inside ``MAX_VALUES``."""
    lists = genomic.Lists(genomic.DEFAULT_SKIP)
    found = {
        "mut": lists.mut_negated("TP53"),
        "mut_tert": lists.mut_negated("TERT"),
        "status": lists.status_negated(),
    }
    for name, values in found.items():
        assert (len(values), _digest(values)) == DIGESTS[name], name
        assert values == sorted(set(values))
    assert lists.positive("PROMOTER", "TERT") == genomic.every_form("5'Flank")
    assert len(lists.positive("PROMOTER", "TERT")) == 32
    assert lists.positive("PROMOTER", "KRAS") == []
    union: set[str] = set()
    for term, size in SIZES.items():
        assert len(lists.positive(term, "TP53")) == size, term
        union |= set(lists.positive(term, "TP53"))
    assert len(union) == 85
    assert set(lists.positive("TRUNC", "TERT")) == set(lists.positive("TRUNC", "TP53")) | set(
        genomic.every_form("5'Flank")
    )
    entry = 288 + 536 + 2 + 2 + 4 + 1
    assert all(len(v) <= MAX_LIST for v in found.values())
    assert 4 * entry < MAX_VALUES


def _domain(rng: random.Random) -> list[str]:
    """Every spelling of cBioPortal's switch, the MAF classes, the skip set and ``Fusion``, in every
    ASCII case form up to eight letters and a seeded sample of 64 forms beyond; look-alikes with
    U+212A KELVIN SIGN and U+017F LONG S; and other tokens."""
    p = predictor()
    spellings = sorted({*p.PORTAL, *p.CAPITALISED.values(), *p.DEFAULT_SKIP, "Fusion", "promoter"})
    found: set[str] = set()
    for spelling in spellings:
        letters = sum(1 for c in spelling if c.isascii() and c.isalpha())
        if letters <= 8:
            found.update(_forms(spelling))
        else:
            for _ in range(64):
                found.add("".join(c.upper() if rng.random() < 0.5 else c.lower() for c in spelling))
            found.update({spelling, spelling.upper(), spelling.lower(), spelling.title()})
    for spelling in ("5'Flank", "Silent", "Splice_Site", "Missense_Mutation", "Intron"):
        found.add(spelling.replace("k", "\u212a").replace("K", "\u212a"))
        found.add(spelling.replace("s", "\u017f").replace("S", "\u017f"))
    found.update(
        {"S1", "nonsynonymous_SNV", "Unknown_Kind", "x", "5'flank ", "Post-transcriptional"}
    )
    return sorted(found)


def _forms(value: str) -> set[str]:
    choices = [(c.lower(), c.upper()) if c.isascii() and c.isalpha() else (c,) for c in value]
    return {"".join(p) for p in itertools.product(*choices)}


SKIPS: tuple[tuple[str, ...], ...] = (
    ("Silent", "Intron", "3'UTR", "3'Flank", "5'UTR", "5'Flank", "IGR", "RNA"),
    (),
    ("silent", "5'FLANK"),
    ("Splice_Site", "IGR", "RNA"),
)
"""Leaf ``skip`` sets (D456: compared in ASCII case, ``RNA`` added, no TERT exception)."""
FILTERS: tuple[tuple[str, ...], ...] = (
    ("Missense_Mutation", "Nonsense_Mutation"),
    (),
    ("5'Flank", "Silent", "Intron"),
    ("silent", "MISSENSE_MUTATION", "5'FLANK", "Fusion", "rna"),
)
"""Study filters (D456: compared exactly as written, ``RNA`` in any case added)."""


def regimes(genomic: ModuleType) -> list[tuple[str, Any, Any]]:
    """Each regime of the effective skip set (D456) as the pack builds it and as the predictor
    writes it: the loader's default, each leaf ``skip`` and each study filter."""
    p = predictor()
    found: list[tuple[str, Any, Any]] = [("default", genomic.DEFAULT_SKIP, p.DEFAULT)]
    for skip in SKIPS:
        found.append((f"skip {skip}", genomic.Skip(skip), p.Regime(skip)))
    for listed in FILTERS:
        found.append(
            (f"filter {listed}", genomic.Skip(listed, exact=True), p.Regime(listed, exact=True))
        )
    return found


def test_the_class_partition_is_cbioportal_s(genomic: ModuleType) -> None:
    """The filter path's definition (``selects``) against the predictor's table, written again
    from cBioPortal's switch and ``TRUNC`` rule and the loader's skip (it imports nothing of the
    pack), on every value of the domain, every mutation term, a TERT and another gene and each
    regime of the effective skip set (the default, leaf ``skip`` sets, study filters, D456); and
    the no-coverage lists against the predictor's four-form rule, value for value."""
    p = predictor()
    domain = _domain(random.Random(7))
    assert len(domain) > 4_000
    checked = 0
    for name, skip, regime in regimes(genomic):
        lists = genomic.Lists(skip)
        listed = {
            (term, gene): set(lists.positive(term, gene))
            for term in (*NARROW_AND_TRUNC, "PROMOTER")
            for gene in ("TP53", "TERT")
        }
        negated = {gene: set(lists.mut_negated(gene)) for gene in ("TP53", "TERT")}
        for value, term, gene in itertools.product(
            domain, ("MUT", *NARROW_AND_TRUNC, "PROMOTER"), ("TP53", "TERT")
        ):
            want = p.portal_counts(term, value, gene, regime)
            assert genomic.selects(term, value, gene, skip) == want, (value, term, gene, name)
            got = value not in negated[gene] if term == "MUT" else value in listed[(term, gene)]
            assert got == p.listed(term, value, gene, regime), (value, term, gene, name)
            checked += 1
    assert checked > 400_000


def test_the_no_coverage_path_never_says_true_where_the_filter_would_not(
    genomic: ModuleType,
) -> None:
    """D455's property (review R3-M1, v1-v3): over the domain, with no coverage a value is TRUE
    for a term only where the filter path's definition is (an unlisted spelling may be UNKNOWN
    where the filter says TRUE; never the reverse); MUT and the status agree exactly in every
    ASCII case, and the U+212A and U+017F look-alikes are no skip value on either path; no TRUNC
    list holds a missense or in-frame spelling, a skip value or ``Fusion``; MUT subsumes every
    positive list (so an entry with MUT emits MUT's leaf alone, v2); a crafted cell that withholds
    the filter can move a row's answer only from TRUE to TRUE or to FALSE (a sample's UNKNOWN,
    since nothing closes without a coverage), never from FALSE to TRUE."""
    p = predictor()
    domain = _domain(random.Random(11))
    for _, skip, _ in regimes(genomic):
        lists = genomic.Lists(skip)
        for gene in ("TP53", "TERT"):
            negated = set(lists.mut_negated(gene))
            for value in domain:
                assert (value not in negated) == genomic.selects("MUT", value, gene, skip)
            for term in (*NARROW_AND_TRUNC, "PROMOTER"):
                positive = lists.positive(term, gene)
                assert len(positive) <= MAX_LIST
                for value in positive:
                    assert genomic.selects(term, value, gene, skip), (term, value)
                    assert value not in negated, (term, value)
            for value in lists.positive("TRUNC", gene):
                kind = p.kind_of(value)
                assert kind not in ("missense", "inframe", "fusion"), value
                if not (gene == "TERT" and genomic.fold(value) == "5'flank" and skip.tert):
                    assert not skip.skipped(value), value
    for look in ("5'Flan\u212a", "\u017filent", "Splice_\u017fite"):
        assert genomic.selects("MUT", look, "KRAS", genomic.Skip(SKIPS[0]))
        assert look not in genomic.Lists(genomic.Skip(SKIPS[0])).mut_negated("KRAS")
    statuses = set(genomic.Lists(genomic.DEFAULT_SKIP).status_negated())
    for status in sorted(
        {f for s in ("Wildtype", "LOH", "None", "UNCALLED", "Somatic") for f in _forms(s)}
    ):
        assert (status not in statuses) == genomic.mutated(status), status
    assert genomic.mutated("WILDTYPE\u212a")
    assert genomic.mutated("\u017fomatic")


def test_a_long_skip_with_no_coverage_is_refused_never_cut(genomic: ModuleType) -> None:
    """Every ASCII case form of a long class passes ``MAX_LIST``: the list is refused, never cut
    (a cut ``negate`` list would be a wrong TRUE)."""
    lists = genomic.Lists(genomic.Skip(("Missense_Mutation",)))
    with pytest.raises(genomic.TooManyFormsError):
        lists.mut_negated("TP53")
    two = genomic.Lists(genomic.Skip(("Silent", "Intron"))).mut_negated("TP53")
    assert len(two) == 64 + 64 + 64 + 8
    # A study's filter compares as written: its classes, and RNA's and Fusion's forms, alone.
    exact = genomic.Lists(genomic.Skip(("Missense_Mutation",), exact=True)).mut_negated("TP53")
    assert len(exact) == 1 + 8 + 64


# --- The gene token -------------------------------------------------------------------------------

GENE_RULE = re.compile(r"[A-Z](?:[A-Z0-9][A-Za-z0-9._-]{0,62})?")
ACCEPTED = (
    "TP53",
    "CDKN2Ap14ARF",
    "CDKN2Ap16INK4A",
    "C1orf112",
    "CXorf26",
    "C10orf11",
    "HLA-A",
    "H3-3A",
    "NKX2-1",
    "MT-ND1",
    "B2M",
    "A",
    "KMT2D",
    "TP53.1",
    "X" * 64,
)
REFUSED_TOKENS = (
    "tp53",
    "Tp53",
    "cdkn2a",
    "None",
    "c.5778",
    "rearrangement",
    "X" * 65,
    "1ABC",
    "_X",
    "-A",
    "A_b",
)


def test_the_gene_token_rule(genomic: ModuleType) -> None:
    """D455 (review R2-M3): the real shapes are read, a token whose first or second character is
    lower case is refused, and the hand-written check is the rule's regular expression."""
    for token in ACCEPTED:
        assert genomic.gene_token(token), token
    for token in REFUSED_TOKENS:
        assert not genomic.gene_token(token), token


@settings(max_examples=400, deadline=None)
@given(st.text(alphabet="ABCabcXyz019._-\u212a ", max_size=70))
def test_the_gene_token_is_its_regular_expression(token: str) -> None:
    genomic = importlib.import_module(MODULE)
    assert genomic.gene_token(token) == bool(GENE_RULE.fullmatch(token)), token
    if len(token) >= 2 and (token[0].islower() or token[1].islower()):
        assert not genomic.gene_token(token)


# --- Parsing and refusals -------------------------------------------------------------------------


class _Empty:
    """A release view with no descriptor: enough for a refusal of ``q`` itself."""

    dataset = "d"
    manifest = "0" * 64
    packs = ("onco",)
    descriptors: Mapping[str, Any] = {}


def _compile(genomic: ModuleType, q: str, skip: list[str] | None = None) -> Any:
    members: dict[str, Any] = {"kind": "onco.genomic", "q": q}
    if skip is not None:
        members["skip"] = skip
    leaf = PackLeaf.model_validate(members)
    return genomic.GenomicLeaf().compile(leaf, _Empty(), "0.14.0")


def _refusal(genomic: ModuleType, q: str) -> tuple[str, str, str]:
    with pytest.raises(Refused) as raised:
        _compile(genomic, q)
    (refusal,) = raised.value.refusals
    words = "".join(s.text if isinstance(s, TextSegment) else s.data for s in refusal.message)
    assert refusal.limit is None
    assert refusal.counts is None
    return str(refusal.code), refusal.path or "", words


SYNTAX: list[tuple[str, str, str]] = [
    ("", "onco.GENOMIC_SYNTAX", "character 1"),
    ("TP53:", "onco.GENOMIC_SYNTAX", "character 5"),
    ("TP53: MUT;", "onco.GENOMIC_SYNTAX", "character 11"),
    (": MUT", "onco.GENOMIC_SYNTAX", "character 1"),
    ("TP53: MUT:", "onco.GENOMIC_SYNTAX", "character 7"),
    ("TP53: MUT EGFR: AMP", "onco.GENOMIC_SYNTAX", "character 11"),
    ("TP53: MUTX", "onco.GENOMIC_SYNTAX", "character 7"),
    ("TP53:\xa0MUT", "onco.GENOMIC_SYNTAX", "character 6"),
    ("TP53: MUT\r\n", "onco.GENOMIC_SYNTAX", "character 10"),
    ("TP53: MUT　", "onco.GENOMIC_SYNTAX", "character 10"),
    ('TP53: "MUT"', "onco.GENOMIC_SYNTAX", "character 7"),
    ("TP53: " + "M" * 65, "onco.GENOMIC_SYNTAX", "character 7"),
    ("TP53 EGFR: MUT", "onco.GENOMIC_UNSUPPORTED", "character 6"),
    ("TP53", "onco.GENOMIC_UNSUPPORTED", "character 1"),
    ("TP53; EGFR: MUT", "onco.GENOMIC_UNSUPPORTED", "character 1"),
    ("TP53: MUT, EGFR: MUT", "onco.GENOMIC_UNSUPPORTED", "character 10"),
    ("[TP53 EGFR]: MUT", "onco.GENOMIC_UNSUPPORTED", "character 1"),
    ("TP53: MUT = MISSENSE", "onco.GENOMIC_UNSUPPORTED", "character 11"),
    ("TP53: MUT != MISSENSE", "onco.GENOMIC_UNSUPPORTED", "character 11"),
    ("TP53: CNA >= GAIN", "onco.GENOMIC_UNSUPPORTED", "character 11"),
    ("TP53: DRIVER", "onco.GENOMIC_UNSUPPORTED", "character 7"),
    ("TP53: AMP_DRIVER", "onco.GENOMIC_UNSUPPORTED", "character 7"),
    ("TP53: GERMLINE", "onco.GENOMIC_UNSUPPORTED", "character 7"),
    ("TP53: somatic", "onco.GENOMIC_UNSUPPORTED", "character 7"),
    ("TP53: MUT (1-100)", "onco.GENOMIC_UNSUPPORTED", "character 11"),
    ("BRAF: V600E", "onco.GENOMIC_UNSUPPORTED", "character 7"),
    ("KRAS: G12", "onco.GENOMIC_UNSUPPORTED", "character 7"),
    ("TP53: EXP", "onco.GENOMIC_UNSUPPORTED", "character 7"),
    ("TP53: PROT", "onco.GENOMIC_UNSUPPORTED", "character 7"),
    ("EML4::ALK", "onco.GENOMIC_UNSUPPORTED", "character 5"),
    ("::ALK", "onco.GENOMIC_UNSUPPORTED", "character 1"),
    ("DATATYPES: MUT", "onco.GENOMIC_UNSUPPORTED", "character 1"),
    ("TP53: PROFILED", "onco.GENOMIC_UNSUPPORTED", "character 7"),
    ("TP53: MUT CNA_PROFILED", "onco.GENOMIC_CNA_PROFILED", "character 11"),
    ("TP53: MUT_PROFILED AMP", "onco.GENOMIC_MIXED_PROFILED", "character 20"),
    ("TP53: AMP; KRAS: SV_PROFILED", "onco.GENOMIC_MIXED_PROFILED", "character 18"),
    ("TP53: MUT_PROFILED; KRAS: SV_PROFILED MUT", "onco.GENOMIC_MIXED_PROFILED", "character 39"),
    ("tp53: MUT", "onco.GENOMIC_GENE_TOKEN", "character 1"),
    ("TP53: CNA", "onco.GENOMIC_UNSUPPORTED", "CNA comparisons"),
    ("TP53: MUT*", "onco.GENOMIC_SYNTAX", "character 10"),
    ("A" * 65 + ": MUT", "onco.GENOMIC_SYNTAX", "longer than 64"),
    ("Datatypes: MUT", "onco.GENOMIC_UNSUPPORTED", "DATATYPES"),
    ("TP53: R213fs", "onco.GENOMIC_UNSUPPORTED", "protein change"),
    ("TP53: : MUT", "onco.GENOMIC_SYNTAX", "out of place"),
    ("TP53: :", "onco.GENOMIC_SYNTAX", "character 7"),
    ("A: MUT; B: MUT; C: MUT; D: MUT; E: MUT", "onco.GENOMIC_TOO_LARGE", "more than 4"),
    ("A: MUT; B: MUT; C: MUT; D: MUT;", "onco.GENOMIC_SYNTAX", "character 32"),
    ("A: MUT; A: AMP; A: GAIN; A: HETLOSS; A: FUSION", "onco.GENOMIC_TOO_LARGE", "more than 4"),
    ("TP53: Q61*", "onco.GENOMIC_SYNTAX", "character 10"),
    ("TP53: A1BC", "onco.GENOMIC_SYNTAX", "character 7"),
    ("TP53: 600E", "onco.GENOMIC_SYNTAX", "character 7"),
    ("TP53: B600E", "onco.GENOMIC_SYNTAX", "character 7"),
]


@pytest.mark.parametrize(("q", "code", "where"), SYNTAX)
def test_each_refusal_of_q(genomic: ModuleType, q: str, code: str, where: str) -> None:
    """Each refusal of the grammar (D455, r2): its code, ``/q``, its position, counted from 1."""
    found, path, words = _refusal(genomic, q)
    assert (found, path) == (code, "/q"), words
    assert where in words, words


SENTINEL = "ZQSENT"


def test_no_refusal_echoes_q_but_a_refused_gene_token(genomic: ModuleType) -> None:
    """A sentinel in every place of ``q`` a refusal is about is in no message but the gene token's
    refusal, where it is a ``data`` segment of the ASCII token class, at most 64 characters; a
    non-ASCII character is never shown."""
    s = SENTINEL
    for q in (
        f"TP53: {s}",
        f"TP53: MUT {s}9",
        f"TP53 {s}: MUT",
        f"{s}",
        f"TP53: {s}: MUT",
        f"TP53: MUT; {s}",
        f"TP53: {s}\xa0",
        f"TP53: MUT\xa0{s}",
        f"TP53: V600{s}",
    ):
        _, _, words = _refusal(genomic, q)
        assert s not in words, (q, words)
        assert "\xa0" not in words
    with pytest.raises(Refused) as raised:
        _compile(genomic, f"t{s}: MUT")
    (refusal,) = raised.value.refusals
    data = [x.data for x in refusal.message if isinstance(x, DataSegment)]
    assert data == [f"t{s}"]


def test_the_grammar_reads_case_whitespace_and_merges_a_gene(genomic: ModuleType) -> None:
    """Keywords in any ASCII case are one term; space, tab and line feed separate; entries of one
    gene merge; at most four entries (four read, five refused); every alteration term in one
    entry, and the profiled terms in another (a leaf mixing them is refused, D458)."""
    entries = genomic.parse("TP53:\tmut Missense\n; EGFR : amp ;TP53: Fusion")
    assert entries == [
        genomic.Entry("TP53", frozenset({"MUT", "MISSENSE", "FUSION"})),
        genomic.Entry("EGFR", frozenset({"AMP"})),
    ]
    assert len(genomic.parse("A: MUT; B: MUT; C: MUT; D: MUT")) == 4
    alterations = [t for t in genomic.TERMS if t not in genomic.PROFILED]
    assert genomic.parse("TP53: " + " ".join(alterations))[0].terms == frozenset(alterations)
    assert genomic.parse("TP53: sv_profiled Mut_Profiled")[0].terms == frozenset(genomic.PROFILED)


@settings(max_examples=300, deadline=None)
@given(st.text(alphabet="TP53ERmutAMPFUSION:; \t\n\xa0,=[]()V*", max_size=60))
def test_the_parser_is_total(q: str) -> None:
    """Any text: entries, or one refusal in the pack's codes at ``/q``."""
    genomic = importlib.import_module(MODULE)
    error = None
    try:
        genomic.parse(q)
    except genomic._RefusalError as raised:  # pyright: ignore[reportPrivateUsage]
        error = raised
    if error is not None:
        assert error.code.startswith("onco.GENOMIC_")
        assert error.path == "/q"


def test_the_parser_is_linear(genomic: ModuleType) -> None:
    """``q`` of ``Q_MOST`` characters is read in one pass: a long run of spaces, then a refusal at
    its end, and a longest legal ``q``."""
    q = "TP53:" + " " * (genomic.Q_MOST - 9) + "MUT;"
    _, _, words = _refusal(genomic, q)
    assert f"character {len(q) + 1}" in words
    longest = "TP53: " + " ".join(["MUT"] * 400)
    assert len(genomic.parse(longest[: genomic.Q_MOST].rsplit(" ", 1)[0])) == 1


SUMMARY_DIGEST = "659b38e9a178673034c8a43b57fac6cde94475325bc9cfaa14028f1a4eb590f7"
"""The digest of the seven sentences of ``SUMMARY`` (``_digest``, D455; the seventh D457's)."""


def test_the_schema_and_summary(genomic: ModuleType, registry: PackRegistry) -> None:
    """The schema (no ``pattern``; ``q`` at most 2,000 characters; ``skip`` at most 32 distinct
    classes of at most 64) as registered, the leaf listed with the pack; the summary is the static
    text naming the rules, of one segment a sentence, within the core's bounds."""
    schema = genomic.GenomicLeaf().schema
    assert "pattern" not in json.dumps(dict(schema))
    assert json.loads(json.dumps(dict(schema))) == {
        "type": "object",
        "properties": {
            "kind": {"const": "onco.genomic"},
            "q": {"type": "string", "minLength": 1, "maxLength": 2000},
            "skip": {
                "type": "array",
                "maxItems": 32,
                "uniqueItems": True,
                "items": {"type": "string", "maxLength": 64},
            },
        },
        "required": ["kind", "q"],
        "additionalProperties": False,
    }
    assert schema["properties"]["q"]["maxLength"] == 2000  # type: ignore[index]
    skip = schema["properties"]["skip"]  # type: ignore[index]
    assert (skip["maxItems"], skip["uniqueItems"], skip["items"]["maxLength"]) == (32, True, 64)  # type: ignore[index]
    assert registry.leaf_kinds() == ["onco.genomic"]
    leaf = PackLeaf.model_validate({"kind": "onco.genomic", "q": "TP53: MUT"})
    summary = genomic.GenomicLeaf().summary(leaf)
    words = "".join(s.text for s in summary)
    for rule in (
        "Silent",
        "Fusion",
        "Wildtype",
        "UNCALLED",
        "TERT",
        "5'Flank",
        "-1.5",
        "WGS",
        "RNA",
        "MUT_PROFILED",
        "CNA_PROFILED",
    ):
        assert rule in words, rule
    assert len(summary) <= 64
    assert len(words) <= 10_000
    assert summary == genomic.GenomicLeaf().summary(
        PackLeaf.model_validate({"kind": "onco.genomic", "q": "KRAS: AMP"})
    )
    # The text itself is pinned: a wrong level or a dropped status changes it.
    assert [s.text for s in summary] == list(genomic.SUMMARY)
    assert _digest(list(genomic.SUMMARY)) == SUMMARY_DIGEST


# --- Through the resolver -------------------------------------------------------------------------


@pytest.fixture
def released(world: Any, registry: PackRegistry) -> dict[str, Any]:
    """The oracle's studies ``a`` (a filter, every table, ``-1.5``), ``b`` (lower-case spellings,
    no ``-1.5``, no SV) and ``c`` (no coverage) imported."""
    o = oracle()
    p = predictor()
    found: dict[str, Any] = {}
    for name in ("a", "b", "c"):
        files = o.study_files(p.STUDIES[name])
        manifest = world.publish(name, o.write(world, name, files), registry, pack="onco").manifest
        found[name] = world.store.load(manifest)
    return found


def _resolve(release: Any, clauses: Mapping[str, Any], unit: str, registry: PackRegistry) -> Any:
    from aibi.core.engine.resolve import resolve
    from aibi.core.schema.loading import load_document

    written = {
        "aibi": "1",
        "dataset": "d",
        "unit": unit,
        "cohorts": {name: {"all": [clause]} for name, clause in clauses.items()},
    }
    loaded = load_document(json.dumps(written))
    assert loaded.document is not None, loaded.refusals
    return resolve(loaded.document, {"d": release}, loaded.positions, registry=registry)


def test_the_leaf_budget_at_both_units(released: dict[str, Any], registry: PackRegistry) -> None:
    """Four worst entries (MUT with its gene, class and status, a level and a fusion, on four
    genes, TERT among them) take 36 leaves at the samples and 48 at the patients, within the
    cohort's 64, with no core refusal (review m-a: TERT's ``5'Flank`` is in its own list)."""
    from aibi.core.engine.resolved import measure

    q = (
        "TP53: MUT AMP FUSION; TERT: MUT HETLOSS FUSION; KRAS: TRUNC AMP FUSION; "
        "EGFR: MUT GAIN FUSION"
    )
    for name in ("a", "c"):
        for unit, want in (("samples", 36), ("patients", 48)):
            found = _resolve(
                released[name], {"c": {"kind": "onco.genomic", "q": q}}, unit, registry
            )
            assert found.refusals == [], found.refusals
            _, _, leaves = measure(found.cohorts["c"].clauses)
            assert leaves == want <= MAX_LEAVES, (name, unit, leaves)


def test_issue_199s_leaf_compiles_as_it_was_measured(
    released: dict[str, Any], registry: PackRegistry, world: Any
) -> None:
    """Issue #199's leaf, ``EGFR: AMP HOMDEL GAIN HETLOSS``, at both units on every study that
    answers it (``a`` and ``c`` refuse ``HOMDEL`` until a curator asserts their copy-number map),
    compiles under D461's rule (two operands, ``JOIN_BUDGET`` joins) to the very text the four- and
    sixteen-operand rules with no budget gave, the statement D461 measured answering at the default
    ``query_memory``: none of its combinators is wider than two and it builds fewer joins than the
    budget."""
    from aibi.core.engine import sql

    leaf = {"kind": "onco.genomic", "q": "EGFR: AMP HOMDEL GAIN HETLOSS"}
    checked = []
    for name in ("a", "b", "c"):
        release = released[name]
        sources = world.store.sources(release.manifest)
        for unit in ("samples", "patients"):
            found = _resolve(release, {"c": leaf}, unit, registry)
            if found.refusals:
                assert name in {"a", "c"}, (name, found.refusals)
                continue
            cohort = found.cohorts["c"]
            shipped = sql.compile_cohort(cohort, sources)
            for width in (4, 16):  # the two first versions, both measured
                with pytest.MonkeyPatch.context() as patch:
                    patch.setattr(sql, "JOINED_OPERANDS", width)
                    patch.setattr(sql, "JOIN_BUDGET", 10**6)
                    measured = sql.compile_cohort(cohort, sources)
                assert shipped.counts_sql == measured.counts_sql, (name, unit, width)
                assert shipped.values_sql == measured.values_sql, (name, unit, width)
            assert "LEAST(" in shipped.counts_sql or "GREATEST(" in shipped.counts_sql
            checked.append((name, unit))
    assert checked == [("b", "samples"), ("b", "patients")], checked


def _expansion(release: Any, leaf: Mapping[str, Any]) -> Any:
    genomic = importlib.import_module(MODULE)
    from aibi.core.engine.resolve import PackView

    compiled = genomic.GenomicLeaf().compile(
        PackLeaf.model_validate(dict(leaf)), PackView.of(release), "0.14.0"
    )
    return [c.model_dump(mode="json", by_alias=True, exclude_defaults=True) for c in compiled]


G = "mutations.hugo_symbol"
C = "mutations.variant_classification"
S = "mutations.mutation_status"


def test_the_expansions_as_written(released: dict[str, Any]) -> None:
    """The expansion on the filter path (the filter's classes the term selects, its statuses but
    the four), on the no-coverage path (the pack's lists), and the copy-number levels."""
    a, b, c = released["a"], released["b"], released["c"]
    statuses = ["Germline", "Somatic"]
    assert _expansion(a, {"kind": "onco.genomic", "q": "TP53: MISSENSE"}) == [
        {
            "kind": "exists",
            "table": "mutations",
            "where": [
                {"kind": "value", "column": G, "values": ["TP53"]},
                {"kind": "value", "column": C, "values": ["Missense_Mutation"]},
                {"kind": "value", "column": S, "values": statuses},
            ],
            "lift": "assessed",
        }
    ]
    found = _expansion(a, {"kind": "onco.genomic", "q": "TERT: PROMOTER"})
    assert found[0]["where"][1]["values"] == ["5'Flank"]
    found = _expansion(b, {"kind": "onco.genomic", "q": "TERT: MUT"})
    assert "5'FLANK" in found[0]["where"][1]["values"]
    assert "silent" not in found[0]["where"][1]["values"]
    assert found[0]["where"][2]["values"] == ["GERMLINE", "SOMATIC"]
    found = _expansion(c, {"kind": "onco.genomic", "q": "TP53: MUT MISSENSE"})
    assert found[0]["where"][1]["negate"] is True
    assert len(found[0]["where"][1]["values"]) == 288
    assert found[0]["where"][2]["negate"] is True
    found = _expansion(b, {"kind": "onco.genomic", "q": "CDKN2A: HOMDEL AMP"})
    assert found[0]["where"][1] == {
        "kind": "value",
        "column": "cna_calls.cna",
        "values": ["-2", "2"],
    }
    for q in ("ALK: FUSION; TP53: AMP", "TP53: AMP; ALK: FUSION"):  # sorted, not as written
        found = _expansion(a, {"kind": "onco.genomic", "q": q})
        assert [m["table"] for m in found[0]["any"]] == ["cna_calls", "structural_variant_sites"]


def _codes(found: Any) -> set[str]:
    return {str(r.code) for r in found.refusals}


def test_the_predictor_imports_nothing_of_aibi() -> None:
    tree = ast.parse((HERE / "genomic_predictor.py").read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "a relative import"
            assert node.module is not None
            names.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            assert node.func.id not in ("__import__", "exec", "eval"), node.func.id
    assert names == {"collections", "dataclasses", "typing"}, names


def test_the_truth_is_what_the_plan_asks() -> None:
    """The fixture holds what makes the oracle able to fail (D455's plan, review M10): every
    status (``Wildtype``, ``LOH``, ``None``, ``UNCALLED``, missing, ``NA``, empty); classes of every
    term, the skip set, ``Fusion``, an ``other`` class; ``-1.5`` cells; SV events at either site and
    one site spelled as no value; ``WGS`` and ``WXS`` cells; an off-panel gene; a sample the matrix
    omits; a patient on two panels and one with an unassessed sample
    (D457); studies with and without a filter."""
    p = predictor()
    a = p.STUDIES["a"]
    statuses = {st for s in a.samples for _, _, st in a.all_rows(s)}
    assert {"Wildtype", "LOH", "None", "UNCALLED", "Unknown", "N/A", "NA", ""} <= statuses
    kinds = {p.kind_of(c) for c in a.classes()}
    assert kinds >= {"missense", "frameshift", "nonsense", "splice", "nonstart", "nonstop"}
    assert kinds >= {"inframe", "fusion", "other"}
    assert {"Silent", "5'Flank", "Fusion", "Targeted_Region"} <= a.classes()
    assert a.holds_half()
    assert not p.STUDIES["b"].holds_half()
    sites = {g for found in a.sv.values() for e in found for g in e[:2]}
    assert sites & p.SITE_NULL
    assert {"ALK", "EML4"} <= sites
    cells = {c for pair in a.matrix.values() for c in pair}
    assert {"WGS", "WXS", "NA"} <= cells
    assert set(a.samples) - set(a.matrix)
    assert all(
        a.patients.values()
    )  # D457: no patient without a sample, which prevents the coverage
    # D457: a patient whose samples are on different panels, and one with an unassessed sample,
    # so that the lift decides a patient's answer.
    panels = [[a.matrix.get(s, ("-",))[0] for s in found] for found in a.patients.values()]
    assert any(len(set(cells)) > 1 and set(cells) <= set(a.definitions) for cells in panels)
    assert any(
        set(cells) & set(a.definitions) and set(cells) - set(a.definitions) for cells in panels
    )
    assert any(
        g not in a.definitions[a.matrix[s][0]]
        for s in a.samples
        for g, _, _ in a.all_rows(s)
        if s in a.matrix and a.matrix[s][0] in a.definitions
    )
    assert {s.maf_coverage for s in p.STUDIES.values()} == {True, False}
    for case in p.CASES:
        for part in case.q.split(";"):
            gene, _, terms = part.partition(":")
            assert gene.strip(), case.q
            assert terms.split(), case.q


def test_the_engine_is_the_predictor_s_on_a_smoke_of_cases(
    released: dict[str, Any], registry: PackRegistry
) -> None:
    """The default run's smoke of the oracle (the whole of it is the ``genomic`` job's,
    ``genomic/test_genomic_oracle.py``): two answered cases on the study with the filter and the
    one without, at both units, the evaluator equal to the predictor on every unit."""
    from aibi.core.engine.evaluate import evaluate

    p, o = predictor(), oracle()
    checked = 0
    for name in ("a", "c"):
        study, release = p.STUDIES[name], released[name]
        cases = [case for case in p.cases(study) if p.refused(study, case) is None][:2]
        assert len(cases) == 2
        for case in cases:
            for unit in ("samples", "patients"):
                found = o.resolved(release, o.leaf(case), unit, registry)
                assert not isinstance(found, str), (name, case.q, found)
                table = release.rows(unit)
                key = "sample_id" if unit == "samples" else "patient_id"
                for row, value in enumerate(evaluate(found).values):
                    uid = str(table.cell(row, key).value)
                    want = p.render(p.answer(study, case, unit, uid))
                    assert o.rendered(value) == want, (name, case.q, unit, uid)
                    checked += 1
    assert checked > 0


# --- One id, one count ----------------------------------------------------------------------------


def _counted(world: Any, registry: PackRegistry, dataset: str, clause: Any, k: int | None) -> Any:
    from aibi.core.catalog.service import Catalog
    from aibi.core.catalog.tools import BY_NAME, call
    from aibi.core.engine.worker import Workers
    from aibi.core.schema.cohorts import CohortCounts
    from aibi.core.schema.limits import QueryLimits

    catalog = Catalog(world.store, workers=Workers(QueryLimits()), floor=k, registry=registry)
    document = {
        "aibi": "1",
        "dataset": dataset,
        "unit": "samples",
        "cohorts": {"c": {"all": [clause]}},
    }
    found = call(catalog, BY_NAME["count_cohort"], json.dumps({"document": document}).encode())
    assert isinstance(found, CohortCounts), found
    (named,) = found.counts
    return named.count.model_dump(mode="json")


def test_the_leaf_is_its_expansion_one_id_one_count(
    world: Any, registry: PackRegistry, released: dict[str, Any]
) -> None:
    """S:948: the leaf's cohort has the id and the count of the hand-written expansion, at *k*
    None and 2 to 5 (the wrapper adds nothing; disclosure is the core's D297, not shown here);
    keyword case, entry order and term order give one id, and a different query another."""
    a = released["a"]
    q = "TP53: MISSENSE TRUNC; ALK: FUSION; ERBB2: AMP"
    same = (
        "ERBB2: amp; ALK: Fusion; TP53: trunc missense",
        "ALK:FUSION;ERBB2:AMP;TP53:TRUNC MISSENSE",
    )
    written = _expansion(a, {"kind": "onco.genomic", "q": q})
    (clause,) = written
    for k in (None, 2, 3, 4, 5):
        leaf = _counted(world, registry, "a", {"kind": "onco.genomic", "q": q}, k)
        hand = _counted(world, registry, "a", clause, k)
        assert leaf["id"] == hand["id"]
        # The readback names the leaf by its summary, and each call has its own issuance.
        apart = ("readback", "issuance")
        assert {key: v for key, v in leaf.items() if key not in apart} == {
            key: v for key, v in hand.items() if key not in apart
        }, k
        for other in same:
            assert (
                _counted(world, registry, "a", {"kind": "onco.genomic", "q": other}, k)["id"]
                == leaf["id"]
            )
    different = _counted(
        world, registry, "a", {"kind": "onco.genomic", "q": "TP53: MISSENSE"}, None
    )
    assert (
        different["id"]
        != _counted(world, registry, "a", {"kind": "onco.genomic", "q": q}, None)["id"]
    )


# --- The mutation pass's survivors ----------------------------------------------------------------


def test_the_bounds_at_their_edges(genomic: ModuleType) -> None:
    """``q`` of 2,000 characters parses (an empty release then has no table) and of 2,001 is
    refused; the no-coverage ``MUT`` list of exactly ``MAX_LIST`` forms is written and one more
    letter refuses it; a non-ASCII letter has one form (it never counts towards the bound); a
    refusal names the supported terms."""
    q = "TP53: MUT"
    assert _refusal(genomic, q + " " * (2000 - len(q)))[0] == "onco.GENOMIC_NO_TABLE"
    # A token of TOKEN_MOST characters is read (a gene or a term); one more is refused.
    assert _refusal(genomic, "X" * 64 + ": MUT")[0] == "onco.GENOMIC_NO_TABLE"
    assert _refusal(genomic, "X" * 65 + ": MUT")[0] == "onco.GENOMIC_SYNTAX"
    assert _refusal(genomic, q + " " * (2001 - len(q)))[0] == "onco.GENOMIC_TOO_LARGE"
    # Fusion's 64 forms, RNA's 8 (D456) and 2^13 + 2^10 + 2^9 + 2^7 + 2^6 + 2^3: MAX_LIST exactly.
    edge = ("a" * 13, "b" * 10, "c" * 9, "d" * 7, "e" * 6, "f" * 3)
    assert len(genomic.Lists(genomic.Skip(edge)).mut_negated("KRAS")) == MAX_LIST
    with pytest.raises(genomic.TooManyFormsError):
        genomic.Lists(genomic.Skip((*edge, "g"))).mut_negated("KRAS")
    assert genomic.form_count("\u017f" * 20) == 1
    assert len(genomic.Lists(genomic.Skip(("\u017f" * 20,))).mut_negated("KRAS")) == 73
    with pytest.raises(Refused) as raised:
        _compile(genomic, "tp53: MUT")
    (refusal,) = raised.value.refusals
    said = "".join(getattr(a, "text", "") for a in refusal.alternatives)
    assert said == "Supported terms: " + ", ".join(genomic.TERMS)


def _view(release: Any, edit: Any) -> Any:
    """``release`` as a pack reads it, its descriptors as JSON passed through ``edit``."""
    from pydantic import TypeAdapter

    from aibi.core.engine.resolve import PackView
    from aibi.core.schema.descriptors import Descriptor

    view = PackView.of(release)
    written = {k: d.model_dump(mode="json", by_alias=True) for k, d in view.descriptors.items()}
    edit(written)
    adapter: TypeAdapter[Any] = TypeAdapter(Descriptor)
    descriptors = {k: adapter.validate_python(d) for k, d in written.items()}
    return PackView(view.dataset, view.manifest, view.packs, descriptors)


def _compiled(genomic: ModuleType, view: Any, q: str) -> Any:
    leaf = PackLeaf.model_validate({"kind": "onco.genomic", "q": q})
    try:
        (clause,) = genomic.GenomicLeaf().compile(leaf, view, "0.14.0")
    except Refused as refused:
        return str(refused.refusals[0].code)
    return clause.model_dump(mode="json", by_alias=True, exclude_defaults=True)


def _coverage_of(written: dict[str, Any], table: str) -> dict[str, Any]:
    (key,) = [k for k in written if k.startswith(f"cov:{table}.")]
    return written[key]


def test_the_leaf_reads_nothing_that_a_change_of_disclosure_leaves_out(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """A listing names no descriptor of which only the words changed, or a status that is not a
    mapping's (D468): the leaf compiles the same whatever those say, so no count of it moves."""
    from aibi.core.store.changes import disclosure_between

    def reworded(written: dict[str, Any]) -> None:
        for descriptor in written.values():
            descriptor |= {"label": "X", "definition": "Y", "provenance": {"source": "Z"}}
            for name, entry in descriptor["curation"].items():
                if name != "/fields/maps_to":
                    entry |= {"status": "proposed", "by": "agent:a"}
            entry = {"status": "proposed", "by": "agent:a", "at": "2026-01-01T00:00:00Z"}
            descriptor["curation"]["/definition"] = entry
            fields = descriptor["fields"]
            if descriptor["kind"] == "table":
                source = {"kind": "pack", "name": "another", "original_name": "another"}
                fields |= {"grain": "Another", "source": source}
            elif descriptor["kind"] == "dataset":
                fields |= {"name": "Another", "description": "Another"}
            for name in fields:
                descriptor["curation"].setdefault(f"/fields/{name}", entry)

    def resourced(written: dict[str, Any]) -> None:
        written[gene]["fields"]["source"] = {"original_name": "another"}

    gene = "mutations.hugo_symbol"
    terms = ["MUT", "TRUNC", "FUSION", "HOMDEL", "AMP", "GAIN HETLOSS", "MUT AMP HOMDEL FUSION"]
    compiled: set[str] = set()
    for release in released.values():
        plain, view = _view(release, lambda _: None), _view(release, reworded)
        sides = [tuple(each.descriptors.values()) for each in (plain, view)]
        assert sides[0] != sides[1]
        moved = _view(release, resourced)
        assert _compiled(genomic, moved, "TP53: MUT") == "onco.GENOMIC_NO_TABLE"
        sides.append(tuple(moved.descriptors.values()))
        assert disclosure_between(sides[0], sides[2]).counting == [gene]
        assert disclosure_between(sides[0], sides[1]).counting == []
        for term in terms:
            found = _compiled(genomic, plain, f"TP53: {term}")
            assert _compiled(genomic, view, f"TP53: {term}") == found, term
            compiled.add(json.dumps(found))
    assert len(compiled) > len(terms)


def test_what_an_operator_may_change_under_the_leaf(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """Edits an operator's session can make, read as the compiler reads them: a coverage without
    its row-kind filter (no class can be named: refused, never the no-coverage lists, which would
    say FALSE under a coverage); a map ``proposed`` or onto another concept is not asserted;
    permissible values without a level leave its term empty; the levels in numeric order; the
    gene column the pack's own, a coverage scoped by another column refused; a release without
    the mutations has no table."""
    a, b = released["a"], released["b"]

    def no_filter(written: dict[str, Any]) -> None:
        coverage = _coverage_of(written, "mutations")
        coverage["fields"].pop("record_filter")
        coverage["curation"].pop("/fields/record_filter", None)

    assert _compiled(genomic, _view(a, no_filter), "TP53: MUT") == "onco.GENOMIC_NO_CLASSES"

    def asserted(status: str, concept: str) -> Any:
        def edit(written: dict[str, Any]) -> None:
            column = written["cna_calls.cna"]
            entry = column["curation"]["/fields/maps_to"]
            entry["status"] = status
            entry["by"] = "operator:Ada" if status == "asserted" else "importer:onco@0.18.0"
            column["fields"]["maps_to"]["concept"] = concept

        return edit

    homdel = "CDKN2A: HOMDEL"
    found = _compiled(genomic, _view(a, asserted("asserted", "onco:cna_level")), homdel)
    assert found["where"][1]["values"] == ["-2", "-1.5"]
    for status, concept in (("proposed", "onco:cna_level"), ("asserted", "onco:gene_symbol")):
        view = _view(a, asserted(status, concept))
        assert _compiled(genomic, view, homdel) == "onco.GENOMIC_CNA_UNASSERTED", status

    def without_gain(written: dict[str, Any]) -> None:
        listed = written["cna_calls.cna"]["fields"]["permissible_values"]["values"]
        listed[:] = [v for v in listed if v["value"] != "1"]

    assert _compiled(genomic, _view(b, without_gain), "ERBB2: GAIN") == "onco.GENOMIC_EMPTY_CLASS"
    found = _compiled(genomic, _view(b, lambda w: None), "ERBB2: HETLOSS AMP GAIN HOMDEL")
    assert found["where"][1]["values"] == ["-2", "-1", "1", "2"]

    assert found["where"][0]["column"] == "cna_calls.gene"

    def scoped_by(table: str, column: str) -> Any:
        def edit(written: dict[str, Any]) -> None:
            groups = _coverage_of(written, table)["fields"]["parents"]["groups"]
            groups["scope_columns"] = {"gene": column}

        return edit

    # The gene column is the pack's own, never the coverage's scope: a coverage grouped by another
    # column closes no gene question, so the leaf is refused at its table.
    for table, q, view in (
        ("cna_calls", "ERBB2: AMP", b),
        ("mutations", "TP53: MUT", a),
        ("structural_variant_sites", "ALK: FUSION", a),
    ):
        assert _compiled(genomic, _view(view, scoped_by(table, "sample_id")), q) == (
            "onco.GENOMIC_NO_CLASSES"
        ), table

    def no_mutations(written: dict[str, Any]) -> None:
        for key in [k for k in written if k == "mutations" or k.startswith("mutations.")]:
            written.pop(key)

    assert _compiled(genomic, _view(a, no_mutations), "TP53: MUT") == "onco.GENOMIC_NO_TABLE"

    def no_gene(written: dict[str, Any]) -> None:
        written.pop("cna_calls.gene")
        written.pop("structural_variant_sites.gene")

    # A table without the pack's gene column has no table for the term, never a dangling column.
    for q in ("ERBB2: AMP", "ALK: FUSION"):
        assert _compiled(genomic, _view(a, no_gene), q) == "onco.GENOMIC_NO_TABLE", q


def test_an_empty_term_is_refused_on_both_paths(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """Each mutation term is refused empty on its own, ``MUT`` beside it or not, by the filter path
    (study ``a``) and the no-coverage path (study ``c``) alike: ``PROMOTER`` is TERT's alone, and
    TERT is matched exactly (not ``TErt`` or ``TERT1``)."""
    from aibi.core.engine.resolve import PackView

    for name in ("a", "c"):
        view = PackView.of(released[name])
        for q in ("TP53: MUT PROMOTER", "TP53: PROMOTER", "TP53: MISSENSE PROMOTER"):
            assert _compiled(genomic, view, q) == "onco.GENOMIC_EMPTY_CLASS", (name, q)
        for gene in ("TErt", "TERT1", "TER"):
            for q in (f"{gene}: PROMOTER", f"{gene}: MUT PROMOTER"):
                assert _compiled(genomic, view, q) == "onco.GENOMIC_EMPTY_CLASS", (name, q)
        for q in ("TERT: MUT PROMOTER", "TERT: PROMOTER", "TP53: MUT MISSENSE"):
            found = _compiled(genomic, view, q)
            assert isinstance(found, dict), (name, q, found)
    # A skip that empties a narrow term refuses it beside MUT too, on both paths.
    every = list(genomic.SWITCH[genomic.NARROW["SPLICE"]])
    leaf = PackLeaf.model_validate({"kind": "onco.genomic", "q": "TP53: MUT SPLICE", "skip": every})
    for name in ("a", "c"):
        with pytest.raises(Refused) as raised:
            genomic.GenomicLeaf().compile(leaf, PackView.of(released[name]), "0.14.0")
        assert _codes(raised.value) == {"onco.GENOMIC_EMPTY_CLASS"}, name


def test_the_leaf_follows_the_asserted_map(genomic: ModuleType, released: dict[str, Any]) -> None:
    """An asserted value map a curator edited is what the levels are: ``-1`` moved onto ``-2``
    is counted by ``HOMDEL`` and no longer by ``HETLOSS``, which, with no other raw value on its
    level, is refused empty."""

    def moved(written: dict[str, Any]) -> None:
        column = written["cna_calls.cna"]
        entry = column["curation"]["/fields/maps_to"]
        entry["status"] = "asserted"
        entry["by"] = "operator:Ada"
        column["fields"]["maps_to"]["transform"]["value_map"]["-1"] = "-2"

    view = _view(released["a"], moved)
    found = _compiled(genomic, view, "CDKN2A: HOMDEL")
    assert found["where"][1]["values"] == ["-2", "-1.5", "-1"]
    assert _compiled(genomic, view, "CDKN2A: HETLOSS") == "onco.GENOMIC_EMPTY_CLASS"
    found = _compiled(genomic, view, "CDKN2A: AMP GAIN")
    assert found["where"][1]["values"] == ["1", "2"]


def test_an_operator_s_edits_the_leaf_reads_as_refusals_or_as_written(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """Round 2's edits: a copy-number column whose permissible values an operator dropped may hold
    ``-1.5``, so an unasserted ``HOMDEL`` is refused there as where it lists it (on ``a``, which
    holds a ``-1.5`` cell, and ``b``, which holds none); an asserted map with no ``transform`` is
    the identity; a coverage scoped by the gene column and another is refused at each table; a
    filter path that chooses every class of the filter still writes the class conjunct."""
    a, b = released["a"], released["b"]

    def no_levels(written: dict[str, Any]) -> None:
        written["cna_calls.cna"]["fields"].pop("permissible_values")
        written["cna_calls.cna"]["curation"].pop("/fields/permissible_values", None)

    for view in (a, b):
        edited = _view(view, no_levels)
        assert _compiled(genomic, edited, "CDKN2A: HOMDEL") == "onco.GENOMIC_CNA_UNASSERTED"
        found = _compiled(genomic, edited, "CDKN2A: HETLOSS AMP")
        assert found["where"][1]["values"] == ["-1", "2"]

    def identity(written: dict[str, Any]) -> None:
        column = written["cna_calls.cna"]
        entry = column["curation"]["/fields/maps_to"]
        entry["status"] = "asserted"
        entry["by"] = "operator:Ada"
        column["fields"]["maps_to"].pop("transform")

    found = _compiled(genomic, _view(a, identity), "CDKN2A: HOMDEL")
    assert found["where"][1]["values"] == ["-2"]

    def scoped_twice(table: str, gene: str) -> Any:
        def edit(written: dict[str, Any]) -> None:
            groups = _coverage_of(written, table)["fields"]["parents"]["groups"]
            groups["scope_columns"] = {"gene": gene, "panel": "sample_id"}

        return edit

    for table, gene, q in (
        ("mutations", G.removeprefix("mutations."), "TP53: MUT"),
        ("cna_calls", "gene", "ERBB2: AMP"),
        ("structural_variant_sites", "gene", "ALK: FUSION"),
    ):
        view = _view(b if table == "cna_calls" else a, scoped_twice(table, gene))
        assert _compiled(genomic, view, q) == "onco.GENOMIC_NO_CLASSES", table

    def two_classes(written: dict[str, Any]) -> None:
        flt = _coverage_of(written, "mutations")["fields"]["record_filter"]
        flt[C.removeprefix("mutations.")] = ["Missense_Mutation", "Nonsense_Mutation"]

    leaf = PackLeaf.model_validate({"kind": "onco.genomic", "q": "TP53: MUT", "skip": []})
    (clause,) = genomic.GenomicLeaf().compile(leaf, _view(a, two_classes), "0.14.0")
    where = clause.model_dump(mode="json", by_alias=True, exclude_defaults=True)["where"]
    assert where[1] == {
        "kind": "value",
        "column": C,
        "values": ["Missense_Mutation", "Nonsense_Mutation"],
    }


def test_a_written_skip_is_folded_in_ascii_case_alone(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """A ``skip`` is compared in ASCII case alone, on both paths: ``\u017filent`` (U+017F, which
    ``str.upper`` makes ``SILENT``) skips no ``Silent`` row, and ``UnKnown`` with a Kelvin sign
    (which ``str.lower`` makes ``unknown``) skips no ``Unknown`` row of a filter that holds one."""
    from aibi.core.engine.resolve import PackView

    long_s, kelvin = "\u017filent", "Un\u212anown"

    def with_unknown(written: dict[str, Any]) -> None:
        flt = _coverage_of(written, "mutations")["fields"]["record_filter"]
        flt[C.removeprefix("mutations.")] = [*flt[C.removeprefix("mutations.")], "Unknown"]

    def classes(view: Any) -> Any:
        leaf = PackLeaf.model_validate({"kind": "onco.genomic", "q": "TP53: MUT", "skip": skip})
        (clause,) = genomic.GenomicLeaf().compile(leaf, view, "0.14.0")
        return clause.model_dump(mode="json", by_alias=True, exclude_defaults=True)["where"][1]

    skip = [long_s, kelvin]
    filtered = classes(_view(released["a"], with_unknown))
    assert "Silent" in filtered["values"]
    assert "Unknown" in filtered["values"]
    listed = classes(PackView.of(released["c"]))
    assert listed["negate"] is True
    assert "Silent" not in listed["values"]
    assert "Unknown" not in listed["values"]
    assert long_s in listed["values"]
    assert kelvin.lower() not in listed["values"]


def test_a_long_skip_on_a_study_with_no_coverage_is_refused_at_skip(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """Through the compile (so that D438's guard sees the branch, ``leaf_state_guard``): on the
    study with no coverage, a ``MUT`` whose skip passes ``MAX_LIST`` forms is refused
    ``GENOMIC_TOO_LARGE`` at ``/skip``; the filter path reads no forms and answers it."""
    from aibi.core.engine.resolve import PackView

    members = {"kind": "onco.genomic", "q": "TP53: MUT", "skip": ["Missense_Mutation"]}
    leaf = PackLeaf.model_validate(members)
    with pytest.raises(Refused) as raised:
        genomic.GenomicLeaf().compile(leaf, PackView.of(released["c"]), "0.14.0")
    (refusal,) = raised.value.refusals
    assert (str(refusal.code), refusal.path) == ("onco.GENOMIC_TOO_LARGE", "/skip")
    assert genomic.GenomicLeaf().compile(leaf, PackView.of(released["a"]), "0.14.0")


def _edited(release: Any, edit: Any) -> Any:
    """``release`` with its descriptors as JSON passed through ``edit`` (its rows unchanged)."""
    from pydantic import TypeAdapter

    from aibi.core.engine.data import Release
    from aibi.core.schema.descriptors import Descriptor

    written = {d.id: d.model_dump(mode="json", by_alias=True) for d in release.descriptors}
    edit(written)
    adapter: TypeAdapter[Any] = TypeAdapter(Descriptor)
    descriptors = tuple(adapter.validate_python(d) for d in written.values())
    return Release(release.dataset, release.manifest, descriptors, release.tables)


def test_a_negated_status_under_a_coverage_is_a_shape_it_admits(
    genomic: ModuleType, released: dict[str, Any], registry: PackRegistry
) -> None:
    """An operator's edit that leaves the coverage's row-kind filter without the status column
    makes the compile write the status as a ``negate`` list under the coverage; at the samples
    and the patients no such expansion is refused ``SCOPE_COLUMN_MENTION`` or
    ``FILTER_COLUMN_MENTION``."""

    def no_status(written: dict[str, Any]) -> None:
        flt = _coverage_of(written, "mutations")["fields"]["record_filter"]
        flt.pop(S.removeprefix("mutations."))

    edited = _edited(released["a"], no_status)
    from aibi.core.engine.resolve import PackView

    found = _compiled(genomic, PackView.of(edited), "TP53: MUT")
    assert found["where"][2] == {
        "kind": "value",
        "column": S,
        "values": genomic.Lists(genomic.DEFAULT_SKIP).status_negated(),
        "negate": True,
    }
    queries = ("TP53: MUT", "TP53: MISSENSE TRUNC", "TERT: PROMOTER", "TP53: MUT AMP FUSION")
    clauses = {f"c{i}": {"kind": "onco.genomic", "q": q} for i, q in enumerate(queries)}
    for unit in ("samples", "patients"):
        resolved = _resolve(edited, clauses, unit, registry)
        assert resolved.refusals == [], (unit, resolved.refusals)


@functools.cache
def retention_state() -> ModuleType:
    return _load("retention_state_unit", HERE / "retention_state.py")


QUESTIONS = (
    "TP53: MUT",
    "TP53: MISSENSE TRUNC; ALK: FUSION; ERBB2: AMP",
    "TERT: PROMOTER; CDKN2A: HOMDEL HETLOSS",
    "ZQSTATE1: MUT AMP FUSION",
    "tp53: MUT",
    "TP53: MUT PROMOTER",
    "TP53: V600E",
)
"""Compiled, refused and summarised by the state test: each table, each path, and refusals of the
parser and of the compile."""


def test_the_leaf_s_calls_leave_the_pack_s_state_as_it_was(
    genomic: ModuleType, released: dict[str, Any], scan: ModuleType
) -> None:
    """D438's state guards around the calls the marker scan does not drive (``EXCLUDED``): the
    snapshot of every module of the pack and the allow-list's verdict, taken before and after
    the leaf kind's ``compile`` and ``summary`` over four releases (the three studies and an empty
    one) and several questions, compiled and refused, are the same; each entry point ``EXCLUDED``
    names is driven here, by its name."""
    from aibi.core.engine.resolve import PackView

    state = retention_state()
    leaf_kind = genomic.LEAF
    # The allow-list admits the one instance by identity, so it must bind nothing of its own.
    assert vars(leaf_kind) == {}
    views = [PackView.of(released[name]) for name in ("a", "b", "c")] + [_Empty()]

    def compile_all(leaf: PackLeaf) -> None:
        for view in views:
            with contextlib.suppress(Refused):
                leaf_kind.compile(leaf, view, "0.14.0")

    drivers = {"compile": compile_all, "summary": leaf_kind.summary}
    assert {f"leaf_kinds[onco.genomic].{method}" for method in drivers} == set(scan.EXCLUDED)
    # A first round warms the core's caches (pydantic's, the views' copies), not the pack's.
    for driver in drivers.values():
        driver(PackLeaf.model_validate({"kind": "onco.genomic", "q": "KRAS: MUT"}))
    modules = state.pack_modules()
    names = state.pack_names(modules)
    before = state.snapshot(modules, names)
    rejected = state.allowed(modules, state.exemptions(modules), names).rejects
    for q in QUESTIONS:
        for skip in (None, ["Silent"]):
            members: dict[str, Any] = {"kind": "onco.genomic", "q": q}
            if skip is not None:
                members["skip"] = skip
            leaf = PackLeaf.model_validate(members)
            for driver in drivers.values():
                driver(leaf)
    after = state.snapshot(modules, names)
    assert state.differences(before, after) == []
    assert vars(leaf_kind) == {}
    assert state.allowed(modules, state.exemptions(modules), names).rejects == rejected == []


def test_compiling_retains_nothing_that_grows_with_the_leaves(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """D438 for the leaf kind, which the marker scan does not drive (``retention_scan.EXCLUDED``):
    once compiled and summarised, and the results dropped, what ``tracemalloc`` still holds of 400
    distinct leaves (each its own gene, of every table, and a refused one) is no more than of 40,
    within the retention guards' block and byte bounds."""
    import gc
    import tracemalloc

    from aibi.core.engine.resolve import PackView

    view = PackView.of(released["a"])
    leaf_kind = genomic.LEAF

    def one(i: int) -> None:
        for q in (f"G{i:05d}: MUT AMP FUSION; TP53: TRUNC", f"g{i:05d}: MUT"):
            leaf = PackLeaf.model_validate({"kind": "onco.genomic", "q": q})
            leaf_kind.summary(leaf)
            with contextlib.suppress(Refused):
                leaf_kind.compile(leaf, view, "0.14.0")

    def retained(n: int, offset: int) -> tuple[int, int]:
        gc.collect()
        tracemalloc.start()
        before = tracemalloc.take_snapshot()
        for i in range(offset, offset + n):
            one(i)
        gc.collect()
        after = tracemalloc.take_snapshot()
        tracemalloc.stop()
        stats = after.compare_to(before, "traceback")
        return sum(s.count_diff for s in stats), sum(s.size_diff for s in stats)

    one(0)  # warm: the first call's imports and pydantic's caches
    small = retained(40, 1)
    large = retained(400, 1_000)
    assert large[0] - small[0] < 100, (small, large)
    assert large[1] - small[1] < 16 * 1024, (small, large)


# --- Every line of the leaf under the guard -------------------------------------------------------


def _cna_asserted(value_map: dict[str, str] | None) -> Any:
    def edit(written: dict[str, Any]) -> None:
        column = written["cna_calls.cna"]
        entry = column["curation"]["/fields/maps_to"]
        entry["status"] = "asserted"
        entry["by"] = "operator:Ada"
        if value_map is None:
            column["fields"]["maps_to"].pop("transform")
        else:
            column["fields"]["maps_to"]["transform"]["value_map"] = value_map

    return edit


def _filtered(column: str, values: list[str] | None) -> Any:
    def edit(written: dict[str, Any]) -> None:
        flt = _coverage_of(written, "mutations")["fields"]["record_filter"]
        if values is None:
            flt.pop(column)
        else:
            flt[column] = values

    return edit


def _no_filter(written: dict[str, Any]) -> None:
    coverage = _coverage_of(written, "mutations")
    coverage["fields"].pop("record_filter")
    coverage["curation"].pop("/fields/record_filter", None)


def _scoped_by(table: str, column: str) -> Any:
    def edit(written: dict[str, Any]) -> None:
        groups = _coverage_of(written, table)["fields"]["parents"]["groups"]
        groups["scope_columns"] = {"gene": column}

    return edit


def _without(*keys: str) -> Any:
    def edit(written: dict[str, Any]) -> None:
        for key in [k for k in written if k in keys or k.startswith(tuple(f"{k}." for k in keys))]:
            written.pop(key)

    return edit


def _renamed(key: str) -> Any:
    def edit(written: dict[str, Any]) -> None:
        written[key]["fields"]["source"]["original_name"] = "ZQ_RENAMED"

    return edit


def _no_levels(written: dict[str, Any]) -> None:
    written["cna_calls.cna"]["fields"].pop("permissible_values")
    written["cna_calls.cna"]["curation"].pop("/fields/permissible_values", None)


def _member(value: Any) -> Any:
    """The mutations table's ``variant_classification_filter`` member (D456) written as ``value``,
    or removed (``None``), as an operator's session could."""

    def edit(written: dict[str, Any]) -> None:
        members = written["mutations"].setdefault("extensions", {}).setdefault("onco", {})
        if value is None:
            members.pop("variant_classification_filter", None)
            written["mutations"]["curation"].pop(
                "/extensions/onco/variant_classification_filter", None
            )
        else:
            members["variant_classification_filter"] = value

    return edit


def _both(*edits: Any) -> Any:
    def edit(written: dict[str, Any]) -> None:
        for each in edits:
            each(written)

    return edit


def _ungrouped(table: str) -> Any:
    """``table``'s coverage declared ``parents: "all"``, grouped by no column."""

    def edit(written: dict[str, Any]) -> None:
        _coverage_of(written, table)["fields"]["parents"] = "all"

    return edit


def _assessed(table: str, value: Any) -> Any:
    """``table``'s ``all_assessed`` member (D458) written as ``value``, or removed (``None``)."""

    def edit(written: dict[str, Any]) -> None:
        members = written[table].setdefault("extensions", {}).setdefault("onco", {})
        if value is None:
            members.pop("all_assessed", None)
            written[table]["curation"].pop("/extensions/onco/all_assessed", None)
        else:
            members["all_assessed"] = value

    return edit


CORPUS_QUESTIONS = (
    "TP53: MUT",
    "TP53: MUT MISSENSE NONSENSE NONSTART NONSTOP FRAMESHIFT INFRAME SPLICE TRUNC PROMOTER",
    "TERT: MUT PROMOTER TRUNC",
    "TP53: MISSENSE TRUNC; ALK: FUSION; ERBB2: AMP; CDKN2A: HOMDEL HETLOSS GAIN",
    "TP53: MUT; TP53: AMP",
    "ALK: FUSION",
    "ALK: SV_PROFILED",
    "TP53: MUT_PROFILED SV_PROFILED; ALK: SV_PROFILED",
    "TP53: SV_PROFILED; ALK: MUT_PROFILED",
    "TP53: MUT_PROFILED AMP",
    "TP53: CNA_PROFILED",
)
"""Asked of every study and every edit by the line test: each table, each term, both paths."""

CORPUS_EDITS: tuple[tuple[str, Any], ...] = (
    ("a", None),
    ("b", None),
    ("c", None),
    ("a", _no_filter),
    ("a", _filtered("variant_classification", ["Wildtype"])),
    ("a", _filtered("mutation_status", ["Wildtype", "LOH"])),
    ("a", _filtered("mutation_status", None)),
    ("a", _cna_asserted({"-2": "-2", "-1.5": "-2", "2": "2"})),
    ("b", _both(_no_levels, _cna_asserted({"-2": "-2", "AMP": "2", "2": "2"}))),
    ("a", _cna_asserted(None)),
    ("b", _no_levels),
    ("a", _scoped_by("mutations", "sample_id")),
    ("a", _scoped_by("cna_calls", "sample_id")),
    ("a", _without("mutations")),
    ("a", _without("cna_calls.gene", "structural_variant_sites.gene")),
    ("a", _renamed("mutations.variant_classification")),
    ("a", _renamed("mutations.mutation_status")),
    ("a", _member(None)),
    ("a", _member({"listed": "Silent"})),
    ("a", _member({"listed": ["5'Flank", "Silent"]})),
    ("c", _member({"listed": ["Missense_Mutation", "Silent"]})),
    ("a", _both(_assessed("mutations", True), _assessed("structural_variant_sites", True))),
    ("a", _assessed("mutations", None)),
    ("a", _assessed("structural_variant_sites", "true")),
    ("a", _without("cov:mutations.tumor_sample_barcode", "cov:structural_variant_sites.sample_id")),
    ("a", _scoped_by("structural_variant_sites", "sample_id")),
    ("a", _both(_assessed("mutations", True), _ungrouped("mutations"))),
)
"""The studies, and the operator's edits that reach each branch of the compile."""


def _code_lines(module: ModuleType) -> dict[str, set[int]]:
    """The lines of every function of ``module`` (its methods, nested functions and their
    generator expressions; not the module's or a class's body, or a generator expression of
    theirs, which run at import), by qualified name and first line."""
    import inspect

    found: dict[str, set[int]] = {}
    path = module.__file__ or ""
    todo = [(compile(Path(path).read_text(), path, "exec"), False)]
    while todo:
        code, in_function = todo.pop()
        function = bool(code.co_flags & inspect.CO_OPTIMIZED)
        todo += [(c, function) for c in code.co_consts if inspect.iscode(c)]
        # A generator expression of a module's or a class's body runs at import.
        if function and (in_function or code.co_name != "<genexpr>"):
            lines = {line for _, _, line in code.co_lines() if line is not None}
            found.setdefault(f"{code.co_qualname}:{code.co_firstlineno}", set()).update(lines)
    return found


def _lines_run(module: ModuleType, run: Any) -> set[int]:
    """The lines of ``module`` that ``run()`` executes (``sys.settrace``)."""
    import sys

    path = module.__file__
    seen: set[int] = set()

    def local(frame: Any, event: str, arg: Any) -> Any:
        seen.add(frame.f_lineno)
        return local

    def calls(frame: Any, event: str, arg: Any) -> Any:
        if frame.f_code.co_filename != path:
            return None
        seen.add(frame.f_lineno)
        return local

    previous = sys.gettrace()
    sys.settrace(calls)
    try:
        run()
    finally:
        sys.settrace(previous)
    return seen


def test_the_corpus_reaches_every_line_of_the_leaf(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """Every line of every function of ``genomic.py`` (each one the compile, the summary or the
    schema reaches: the parser, the lists, the expansion, the refusals) is executed by this
    test's corpus (``SYNTAX`` on an empty release, ``CORPUS_QUESTIONS`` on each study and each
    edit of ``CORPUS_EDITS``, with and without a ``skip``, and the schema and summary), under
    ``leaf_state_guard``: so D438's state guards see every branch of the leaf, and a store of a
    call's data in a module, class or instance on any branch fails this test's teardown."""
    from aibi.core.engine.resolve import PackView

    leaf_kind = genomic.LEAF
    views: list[Any] = [_Empty()]
    for name, edit in CORPUS_EDITS:
        views.append(PackView.of(released[name]) if edit is None else _view(released[name], edit))
    leaves: list[dict[str, Any]] = [{"q": q} for q, _, _ in SYNTAX]
    leaves += [{"q": "T" * 2_001}, {"q": "TP53: MUT\x00"}, {"q": "TP53: MUT <"}]
    for q in CORPUS_QUESTIONS:
        for skip in (None, [], ["Missense_Mutation"], ["Silent", "TERT"]):
            leaves.append({"q": q} if skip is None else {"q": q, "skip": skip})

    def run() -> None:
        assert leaf_kind.schema
        for members in leaves:
            leaf = PackLeaf.model_validate({"kind": "onco.genomic", **members})
            leaf_kind.summary(leaf)
            for view in views:
                with contextlib.suppress(Refused):
                    leaf_kind.compile(leaf, view, "0.14.0")

    seen = _lines_run(genomic, run)
    missed = {
        name: sorted(lines - seen) for name, lines in _code_lines(genomic).items() if lines - seen
    }
    assert missed == {}


def test_a_filter_of_no_mutated_status_and_a_skip_of_every_truncation_are_refused_empty(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """A coverage whose row-kind filter lists only statuses that are not a mutation's
    (``Wildtype``, ``LOH``) leaves no row a mutation term may count: ``GENOMIC_EMPTY_CLASS`` at
    ``/q``. On the study with no coverage, a ``skip`` of the 32 folded spellings ``TRUNC``
    selects (``skip``'s ``maxItems``) empties ``TRUNC``: refused, never ``values: []``; on
    ``TERT`` the promoter's forms keep it."""
    from aibi.core.engine.resolve import PackView

    leaf = PackLeaf.model_validate({"kind": "onco.genomic", "q": "TP53: MUT"})
    view = _view(released["a"], _filtered("mutation_status", ["Wildtype", "LOH"]))
    with pytest.raises(Refused) as raised:
        genomic.GenomicLeaf().compile(leaf, view, "0.14.0")
    (refusal,) = raised.value.refusals
    assert (str(refusal.code), refusal.path) == ("onco.GENOMIC_EMPTY_CLASS", "/q")
    every = sorted(
        {genomic.fold(f) for f in genomic.Lists(genomic.Skip(())).positive("TRUNC", "TP53")}
    )
    assert len(every) == 31
    assert "rna" not in every
    assert len(every) < genomic.SKIP_MOST
    c = PackView.of(released["c"])
    truncated = {"kind": "onco.genomic", "q": "TP53: TRUNC", "skip": every}
    with pytest.raises(Refused) as raised:
        genomic.GenomicLeaf().compile(PackLeaf.model_validate(truncated), c, "0.14.0")
    assert _codes(raised.value) == {"onco.GENOMIC_EMPTY_CLASS"}
    # A skip given keeps no TERT promoter it names (D456: the exception is the default's).
    tert = PackLeaf.model_validate({**truncated, "q": "TERT: TRUNC"})
    with pytest.raises(Refused) as raised:
        genomic.GenomicLeaf().compile(tert, c, "0.14.0")
    assert _codes(raised.value) == {"onco.GENOMIC_EMPTY_CLASS"}
    kept = [f for f in every if f != "5'flank"]
    tert = PackLeaf.model_validate({**truncated, "q": "TERT: TRUNC", "skip": kept})
    (clause,) = genomic.GenomicLeaf().compile(tert, c, "0.14.0")
    found = clause.model_dump(mode="json", by_alias=True, exclude_defaults=True)
    assert set(found["where"][1]["values"]) == set(genomic.every_form("5'Flank"))


def _conftest(request: pytest.FixtureRequest) -> Any:
    """The pack's ``conftest.py`` as pytest loaded it (test modules can't import one another)."""
    path = HERE / "conftest.py"
    (found,) = [
        plugin
        for plugin in request.config.pluginmanager.get_plugins()
        if getattr(plugin, "__file__", None) == str(path)
    ]
    return found


LEAF_CALLS = {
    "a kind": 'leaf = {"kind": "onco.genomic", "q": "TP53: MUT"}\n',
    "a module by name": 'importlib.import_module("aibi.packs.onco.genomic")\n',
    "an import of the module": "from aibi.packs.onco.genomic import LEAF\n",
    "an import from the package": "from aibi.packs.onco import genomic\n",
    "the class": "def f(g):\n    return g.GenomicLeaf()\n",
    "the kinds": "def f(g):\n    return g.LEAF_KINDS\n",
    "the class by name": "GenomicLeaf\n",
}
LEAF_MENTIONS = {
    "a docstring": '"""The ``onco.genomic`` leaf, ``GenomicLeaf``."""\n',
    "a twin": 'TWIN = "class GenomicLeaf:\\n    pass\\n"\n',
    "another kind": 'leaf = {"kind": "onco.genomics"}\n',
}


def test_every_test_that_calls_the_leaf_is_guarded(request: pytest.FixtureRequest) -> None:
    """The collection refuses a test of a module that calls the leaf without ``leaf_state_guard``
    (``conftest.unguarded``, run by ``pytest_collection_modifyitems``): the modules it holds are
    derived from their source (``calls_the_leaf``), never listed; each kind of reference is
    found, and a docstring or a string that only mentions the leaf is not."""
    from types import SimpleNamespace

    conftest = _conftest(request)
    for name, source in LEAF_CALLS.items():
        assert conftest.calls_the_leaf(source), name
    for name, source in LEAF_MENTIONS.items():
        assert not conftest.calls_the_leaf(source), name
    calling = sorted(
        path.relative_to(HERE).as_posix()
        for path in HERE.rglob("test_*.py")
        if conftest.calls_the_leaf(path.read_text(encoding="utf-8"))
    )
    assert "test_genomic.py" in calling
    assert "genomic/test_genomic_oracle.py" in calling
    assert "test_retention.py" not in calling

    def item(path: Path, *fixtures: str) -> Any:
        return SimpleNamespace(path=path, fixturenames=list(fixtures), nodeid=path.name)

    oracle_module = HERE / "genomic" / "test_genomic_oracle.py"
    retention = HERE / "test_retention.py"
    assert conftest.unguarded([item(HERE / "test_genomic.py", "genomic")]) == ["test_genomic.py"]
    assert conftest.unguarded([item(oracle_module, "world")]) == ["test_genomic_oracle.py"]
    assert conftest.unguarded([item(oracle_module, "leaf_state_guard")]) == []
    assert conftest.unguarded([item(retention, "scan")]) == []
    with pytest.raises(pytest.UsageError, match=r"test_genomic\.py"):
        conftest.pytest_collection_modifyitems([item(HERE / "test_genomic.py", "genomic")])
    conftest.pytest_collection_modifyitems([item(oracle_module, "leaf_state_guard")])
    assert "leaf_state_guard" in request.fixturenames


# --- The genomic job's report check ---------------------------------------------------------------

REPORT = HERE.parents[2].parent / ".github" / "scripts" / "genomic_report.py"
ORACLE_TESTS = (
    "test_the_engine_is_the_predictor_s",
    "test_no_compile_gives_a_shape_the_coverage_refuses",
    "test_every_form_is_its_formula_on_every_study",
)


def test_the_genomic_job_s_report_check_refuses_all_but_a_whole_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``genomic_report.py``, run from ``server/`` as the job runs it (the shape of
    ``siteclass_report.py``'s test): it expects every test function of ``tests/packs/onco/genomic``
    (the oracle, the shape brute force and D459's table), and passes a report of all of them
    passed; it fails (exit 1) on one of them alone, on the others without it, on all but any
    one of them, a skipped, failed or errored case, a pass with a teardown error, an empty
    report, another test's name or the name with a suffix, and a missing report."""
    script = _load("genomic_report", REPORT)
    monkeypatch.chdir(HERE.parents[2])
    assert script.expected() == set(ORACLE_TESTS)

    def report(name: str, cases: list[tuple[str, str]]) -> str:
        body = "".join(
            f"<testcase classname='x' name='{test}'>{inner}</testcase>" for test, inner in cases
        )
        path = tmp_path / name
        path.write_text(f"<testsuites><testsuite>{body}</testsuite></testsuites>")
        return str(path)

    first, *rest = ORACLE_TESTS
    passed, others = (first, ""), [(name, "") for name in rest]
    assert script.main(report("pass.xml", [passed, *others])) == 0
    assert script.main(report("one.xml", [passed])) == 1
    assert script.main(report("other.xml", others)) == 1
    for omitted in ORACLE_TESTS:
        whole = [(name, "") for name in ORACLE_TESTS if name != omitted]
        assert script.main(report("without.xml", whole)) == 1, omitted
    broken = {
        "skipped": [(first, "<skipped/>"), *others],
        "failed": [(first, "<failure/>"), *others],
        "errored": [(first, "<error/>"), *others],
        "a pass and a teardown error": [passed, *others, (first, "<error/>")],
        "empty": [],
        "another test": [("test_something_else", ""), *others],
        "a suffix": [(first + "_suffix", ""), *others],
    }
    for name, cases in broken.items():
        assert script.main(report("broken.xml", cases)) == 1, name
    ran = subprocess.run(
        [sys.executable, str(REPORT), str(tmp_path / "missing.xml")],
        cwd=HERE.parents[2],
        capture_output=True,
        check=False,
    )
    assert ran.returncode == 1


def test_the_guard_sees_a_store_in_each_holder(
    request: pytest.FixtureRequest, retention_state: ModuleType
) -> None:
    """``leaf_state_guarded`` (the guard ``leaf_state_guard`` wraps each test in) fails on a call's
    value kept in the module, on the leaf kind's class or on its instance, each undone after:
    the corpus is only as strong as this."""
    genomic = importlib.import_module(MODULE)
    guarded = _conftest(request).leaf_state_guarded

    def module(value: str) -> None:
        vars(genomic)["_ZQ_KEPT"] = value

    def on_class(value: str) -> None:
        genomic.GenomicLeaf.kept = value

    def on_instance(value: str) -> None:
        vars(genomic.LEAF)["kept"] = value

    undo = {
        "module": lambda: vars(genomic).pop("_ZQ_KEPT"),
        "class": lambda: delattr(genomic.GenomicLeaf, "kept"),
        "instance": lambda: vars(genomic.LEAF).pop("kept"),
    }
    for name, keep in (("module", module), ("class", on_class), ("instance", on_instance)):
        with pytest.raises(AssertionError), guarded(retention_state):
            keep("TP53: MUT")
        undo[name]()
    with guarded(retention_state):
        genomic.LEAF.summary(PackLeaf.model_validate({"kind": "onco.genomic", "q": "TP53: MUT"}))


def test_the_line_count_reads_every_function_and_its_generator_expressions(
    tmp_path: Path,
) -> None:
    """``_code_lines`` counts a function's generator expression, whose lines may be its own, and
    not one of the module's body, which runs at import."""
    path = tmp_path / "lined.py"
    path.write_text(
        "TOP = sum(x for x in (1, 2))\n"
        "def f(xs):\n"
        "    return sum(\n"
        "        x\n"
        "        for x in xs\n"
        "    )\n"
    )
    lines = _code_lines(_load("lined_unit", path))
    assert sorted(lines) == ["f.<locals>.<genexpr>:3", "f:2"]
    assert 4 in lines["f.<locals>.<genexpr>:3"]
