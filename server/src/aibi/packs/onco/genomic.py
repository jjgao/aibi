"""The oncology pack's ``onco.genomic`` leaf kind (SPEC §7.3, §10.2; D455, M4.3 slice 1; D458,
slice 2c): a gene query in a subset of cBioPortal's OQL, compiled to core ``exists`` clauses over
the mutations, the copy-number calls and the structural variant sites, or to ``covered`` clauses
for its profiled terms.

**The leaf.** ``{"kind": "onco.genomic", "q": "<text>", "skip": [<class>, …]}``: ``q`` at most
``Q_MOST`` characters; ``skip`` (optional) at most ``SKIP_MOST`` distinct classes of at most
``SKIP_LENGTH`` characters. The schema holds no ``pattern`` (§10.1): ``q`` is read here by a
hand-written parser, linear in its length.

**The effective skip set** (``Skip``, D456, as cBioPortal's loader at cbioportal-core 47890bb
skips a MAF row): the leaf's ``skip`` where it writes one, compared in ASCII case (the study's
filter is then not read); else the study's ``variant_classification_filter`` where the mutation
meta lists one (the mutations table's member, ``required.FILTER``), compared exactly as written, as
the loader's study branch does; else the loader's default (``DEFAULT_SKIP``: ``Silent``,
``Intron``, ``3'UTR``, ``3'Flank``, ``5'UTR``, ``5'Flank``, ``IGR`` in ASCII case, the TERT
promoter kept). ``RNA``, which the loader skips in either branch in any case, is in each. A release
without the member (imported by pack 0.14.0, or the member removed in a session) refuses a
mutation term with no ``skip`` (``GENOMIC_FILTER_UNKNOWN``); a ``FUSION`` or copy-number term does
not read it.

**The grammar** (``parse``)::

    q     := entry (';' entry)*            at most ENTRIES_MOST entries
    entry := GENE ':' term+                one gene a entry
    term  := MUT | MISSENSE | NONSENSE | NONSTART | NONSTOP | FRAMESHIFT | INFRAME | SPLICE
           | TRUNC | PROMOTER | AMP | GAIN | HETLOSS | HOMDEL | FUSION
           | MUT_PROFILED | SV_PROFILED              never beside an alteration term (D458)

Whitespace is the ASCII space, tab and line feed, and nothing else; keywords are read in any ASCII
case (one canonical form, so one id). A gene token is ``[A-Z](?:[A-Z0-9][A-Za-z0-9._-]{0,62})?``
(``GENE_TOKEN``, checked by hand): its first two characters are no lower-case letter, so ``tp53``,
``Tp53`` and ``cdkn2a`` are refused (they would close a wrong FALSE: the panels write ``TP53``)
while ``CDKN2Ap16INK4A`` and ``C1orf112`` are read. Refused by name, each with its rewrite
(``GENOMIC_UNSUPPORTED``): a run of genes before ``:`` (OQL reads ``A B: MUT`` as two queries, a
bare ``A`` and ``B: MUT``), a bare gene, ``,``, merged tracks ``[A B]``, ``MUT = X``, ``MUT != X``
and ``CNA >= X``, ``DRIVER`` (and ``_DRIVER``), ``GERMLINE``, ``SOMATIC``, ranges ``(a-b)``, a
protein change (``V600E``; ``Q61*`` is ``GENOMIC_SYNTAX`` at the ``*``), ``EXP``, ``PROT``, partner
fusions ``A::B``, ``DATATYPES`` and a bare ``PROFILED`` (write the data type's term). A leaf that
holds a profiled term and an alteration term is ``GENOMIC_MIXED_PROFILED`` at the first term of the
second kind, and ``CNA_PROFILED`` is ``GENOMIC_CNA_PROFILED`` (D458). A refusal points at ``/q`` (or
``/skip``) below the leaf (§7.3), names a position counted from 1 and echoes nothing of ``q`` but a
gene token the rule refuses, which is of ASCII letters, digits, ``.``, ``_`` and ``-`` and at most
``TOKEN_MOST`` characters (an unknown term is named by its position alone).

**The compile** (``GenomicLeaf.compile``) reads the release's descriptors once and emits one
clause: an ``exists`` per entry and table, or an ``any`` of them, sorted. Gene, class and status
appear only as top-level ``values`` conjuncts of an ``exists`` (§6.5 steps 1 and 4), positive but
for ``MUT``'s class list and the status list where no filter lists them (``negate``), so none of
D448's and D454's refused shapes is emitted. Terms of one entry on one table merge into one class
(or level) list, so an entry costs at most one ``exists`` a table. Every ``exists`` is lifted
``assessed`` (D457): at the samples the lift of a final question is inert (§6.5), so a sample's
answer is the same; at the patients, through the pack's patient coverage (``cov:samples.*``,
``parents: "all"``), the lift applies to each ``exists`` by itself, never to the whole question: for
each table a term reads, a patient is TRUE if one of its samples is and FALSE if a sample was
assessed for that table and every sample assessed for it is FALSE, and the entries' ``exists`` are
joined by OR. So a patient can be FALSE while each of its samples is UNKNOWN for the whole
question (``TP53: MISSENSE; TP53: AMP`` where one sample was assessed for mutations alone and
another for copy number alone), and a sample profiled for mutations alone is UNKNOWN for
``MUT AMP`` where cBioPortal calls it profiled and unaltered.

- *Mutation terms* (over ``mutations``). With the mutations coverage (``cov:mutations.*``) its
  row-kind filter lists the file's classes and statuses (D448): the class conjunct is those of its
  classes the terms select (``selects``: cBioPortal's lower-cased switch of a class to a simplified
  type, ``x.ts``; the effective skip set; never ``Fusion``), the status conjunct
  its statuses but ``NOT_MUTATED`` (``Wildtype``, ``LOH``, ``None``, ``UNCALLED``, in any ASCII
  case). With no coverage (no ``gene_panels/``, or a filter the importer withheld) nothing closes
  FALSE, so the lists are the pack's constants, never rows (``Lists``): ``MUT`` a ``negate`` list of
  every ASCII case form of the skip set and ``Fusion`` (under the study's filter, its classes as
  written and every case form of ``RNA`` and ``Fusion``), the status a ``negate`` list of every case
  form of ``NOT_MUTATED``, every other term a positive list of its spellings in four forms each
  (``four_forms``), a term whose list is empty refused ``GENOMIC_EMPTY_CLASS`` with ``MUT`` beside
  it or not, as the filter path refuses it; an unlisted spelling is UNKNOWN where the filter would
  say TRUE, never a wrong TRUE or a wrong FALSE (D455's stated residual). ``TRUNC`` is cBioPortal's
  "neither missense nor in-frame" (``other`` included, ``Fusion`` not); the TERT promoter is
  ``5'Flank`` on gene ``TERT``, in ``MUT``, ``TRUNC`` and ``PROMOTER`` where the skip set keeps it,
  and under the default always (D456).
- *Copy number* (over ``cna_calls``): ``AMP`` ``2``, ``GAIN`` ``1``, ``HETLOSS`` ``-1``, ``HOMDEL``
  ``-2``, the format's levels, while the column's value map is not ``asserted``; once it is, the
  levels are the asserted map inverted. ``-1.5`` (listed by the importer only where the file holds
  one, D446) is ``HOMDEL`` only by an asserted map: a ``HOMDEL`` question on a column that lists it,
  or lists no values (an operator's edit that drops the list), unasserted is refused
  (``GENOMIC_CNA_UNASSERTED``), never answered without it.
- *Fusion* (over ``structural_variant_sites``): a site row of the gene, at either site.
- *Profiled* (D458): ``MUT_PROFILED`` is ``{"kind": "covered", "table": "mutations", "scope":
  {<gene column>: [GENE]}, "lift": "assessed"}``, ``SV_PROFILED`` the same over
  ``structural_variant_sites``: TRUE for a sample whose panel for the data type lists the gene as
  the study's definitions spell it, FALSE otherwise; at the patients TRUE if one sample is. Each
  is answered only where its table's ``all_assessed`` flag is true (``required.MUT_ASSESSED``,
  ``required.SV_ASSESSED``: every sample of the study assigned a defined panel for the data type,
  so the coverage is cBioPortal's profiled), and the table's coverage is declared and grouped by
  the gene column; refused otherwise, in that order: the table (``GENOMIC_NO_TABLE``), the coverage
  (``GENOMIC_NO_COVERAGE``, or ``GENOMIC_NO_CLASSES`` where it is not grouped by the gene), the
  flag absent (``GENOMIC_ASSESSED_UNKNOWN``) or false (``GENOMIC_NOT_ASSESSED``).
  ``CNA_PROFILED`` is refused while the copy-number coverage is the matrix's ``NA`` pattern (it
  would claim genes the sample's panel does not list).

The gene column is the pack's own (``Hugo_Symbol``'s, ``gene``), never the coverage's scope column:
a coverage grouped by another column is refused (``GENOMIC_NO_CLASSES``). What the compile reads is
descriptors, served under every *k* (the row-kind filter is row-derived and served, D448; the
study's filter is declared by its meta, D456); its output
channels are the expansion (core clauses, ``copiers.expansion``), the summary (static text,
``SUMMARY``) and the refusals (the pack's text, positions and a bounded ASCII token).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import product
from types import MappingProxyType
from typing import Any

from pydantic import JsonValue

from aibi.core.schema.document import AnyClause, Clause, CoveredLeaf, ExistsLeaf, PackLeaf
from aibi.core.schema.jsonio import canonical
from aibi.core.schema.limits import MAX_LIST
from aibi.core.schema.output import Segment, TextSegment, data, text
from aibi.core.schema.pack_api import JsonSchema, Refused, ReleaseView
from aibi.core.schema.refusals import Refusal
from aibi.packs.onco.build import CNA_CALLS, MUTATIONS, STRUCTURAL_VARIANT_SITES
from aibi.packs.onco.mutation import CLASSIFICATION, HUGO, SKIP_DEFAULT, STATUS
from aibi.packs.onco.required import FILTER, MUT_ASSESSED, SV_ASSESSED, Required, read

KIND = "onco.genomic"
Q_MOST = 2_000
"""The longest ``q``, in characters (the schema's ``maxLength``)."""
ENTRIES_MOST = 4
"""The most entries of one ``q``: four worst entries take 36 leaves at the samples and 48 at the
patients of a cohort's 64 (``MAX_LEAVES``)."""
SKIP_MOST = 32
SKIP_LENGTH = 64
TOKEN_MOST = 64
"""The longest token ``q`` may hold, and the longest a refusal echoes."""
FORMS_MOST = MAX_LIST
"""The most values one list of the no-coverage path may hold: a list of every ASCII case form
of a ``skip`` the caller wrote is refused past it, never cut (a cut ``negate`` list would be a
wrong TRUE)."""

# --- cBioPortal's classes (x.ts, getSimplifiedMutationType; oqlfilter.ts) -------------------------

SWITCH: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "missense": ("missense_mutation", "missense", "missense_variant"),
        "frameshift": (
            "frame_shift_ins",
            "frame_shift_del",
            "frameshift",
            "frameshift_deletion",
            "frameshift_insertion",
            "de_novo_start_outofframe",
            "frameshift_variant",
        ),
        "nonsense": ("nonsense_mutation", "nonsense", "stopgain_snv"),
        "splice": (
            "splice_site",
            "splice",
            "splice site",
            "splicing",
            "splice_site_snp",
            "splice_site_del",
            "splice_site_indel",
            "splice_region",
        ),
        "nonstart": ("translation_start_site", "start_codon_snp", "start_codon_del"),
        "nonstop": ("nonstop_mutation",),
        "fusion": ("fusion",),
        "inframe": (
            "in_frame_del",
            "in_frame_ins",
            "in_frame_deletion",
            "in_frame_insertion",
            "indel",
            "nonframeshift_deletion",
            "nonframeshift",
            "nonframeshift insertion",
            "nonframeshift_insertion",
        ),
    }
)
"""cBioPortal's simplified mutation types and the lower-cased classes its switch maps to each;
every other class is ``other``."""
_TYPE_OF: Mapping[str, str] = MappingProxyType(
    {spelling: kind for kind, spellings in SWITCH.items() for spelling in spellings}
)
OTHER = "other"
FUSION_CLASS = "Fusion"
MAF_CLASSES = (
    "Frame_Shift_Del",
    "Frame_Shift_Ins",
    "In_Frame_Del",
    "In_Frame_Ins",
    "Missense_Mutation",
    "Nonsense_Mutation",
    "Silent",
    "Splice_Site",
    "Splice_Region",
    "Translation_Start_Site",
    "Nonstop_Mutation",
    "3'UTR",
    "3'Flank",
    "5'UTR",
    "5'Flank",
    "IGR",
    "Intron",
    "RNA",
    "Targeted_Region",
    "De_novo_Start_InFrame",
    "De_novo_Start_OutOfFrame",
)
"""The MAF format's variant classifications as it capitalises them (the classes of
``genepanels.MAF_KINDS``, which holds its statuses too)."""
NOT_MUTATED = ("Wildtype", "LOH", "None", "UNCALLED")
"""The statuses a mutation term leaves out, compared in ASCII case only (D448's list: rows of
these statuses are values, not mutations; whether cBioPortal's loader drops exactly these is
unverified, D455)."""
TERT = "TERT"
PROMOTER_CLASS = "5'Flank"
"""The class of the TERT promoter rows: the loader's default skips ``5'Flank`` but on gene TERT
(Entrez 7015), D456."""
RNA = "RNA"
"""The class the loader skips in either branch, compared in any case (``equalsIgnoreCase``, D456):
in every effective skip set."""

NARROW: Mapping[str, str] = MappingProxyType(
    {
        "MISSENSE": "missense",
        "NONSENSE": "nonsense",
        "NONSTART": "nonstart",
        "NONSTOP": "nonstop",
        "FRAMESHIFT": "frameshift",
        "INFRAME": "inframe",
        "SPLICE": "splice",
    }
)
"""Each narrow mutation term and the simplified type it selects."""
TRUNCATING = ("frameshift", "nonsense", "splice", "nonstart", "nonstop", OTHER)
"""The simplified types ``TRUNC`` selects: every type but missense and in-frame (and fusion,
which cBioPortal's ``getMutationSubType`` makes no mutation type at all)."""
MUTATION_TERMS = ("MUT", *NARROW, "TRUNC", "PROMOTER")
LEVELS: Mapping[str, str] = MappingProxyType(
    {"AMP": "2", "GAIN": "1", "HETLOSS": "-1", "HOMDEL": "-2"}
)
"""Each copy-number term and its level in cBioPortal's discrete format (GISTIC's)."""
HALF = "-1.5"
FUSION = "FUSION"
PROFILED: Mapping[str, Required] = MappingProxyType(
    {"MUT_PROFILED": MUT_ASSESSED, "SV_PROFILED": SV_ASSESSED}
)
"""Each profiled term and the required flag of the table it asks of (D458)."""
CNA_PROFILED = "CNA_PROFILED"
TERMS = (*MUTATION_TERMS, *LEVELS, FUSION, *PROFILED)
"""Every term ``q`` may hold, in canonical order: the alteration terms, then the profiled ones,
which a leaf never mixes."""
CNA_CONCEPT = "onco:cna_level"
MAPS_TO = "/fields/maps_to"

UNSUPPORTED_WORDS: Mapping[str, str] = MappingProxyType(
    {
        "DRIVER": "driver annotations are not supported",
        "GERMLINE": "a germline or somatic modifier is not supported",
        "SOMATIC": "a germline or somatic modifier is not supported",
        "EXP": "expression terms are not supported",
        "PROT": "protein terms are not supported",
        "PROFILED": "a bare PROFILED names no data type: write MUT_PROFILED or SV_PROFILED, or "
        "an any of one leaf each for several",
        "DATATYPES": "DATATYPES is not supported",
        "CNA": "CNA comparisons are not supported: write the level, AMP, GAIN, HETLOSS or HOMDEL",
    }
)
"""Words OQL knows that slice 1 refuses by name, each with its rewrite."""


# --- ASCII case -----------------------------------------------------------------------------------

_LOWER = MappingProxyType(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))
_UPPER = MappingProxyType(str.maketrans("abcdefghijklmnopqrstuvwxyz", "ABCDEFGHIJKLMNOPQRSTUVWXYZ"))
"""Frozen, as every module value of the pack is (D438's retention guards)."""


def fold(value: str) -> str:
    """``value`` with its ASCII letters in lower case and every other code point as it is: never
    ``str.lower()``, which maps U+212A KELVIN SIGN to ``k`` (D455's v1)."""
    return value.translate(_LOWER)


def upper(value: str) -> str:
    return value.translate(_UPPER)


def _is_letter(point: str) -> bool:
    return "a" <= point <= "z" or "A" <= point <= "Z"


def form_count(value: str) -> int:
    """How many ASCII case forms ``value`` has: 2 to the power of its ASCII letters."""
    return 1 << sum(1 for point in value if _is_letter(point))


def every_form(value: str) -> list[str]:
    """Every ASCII case form of ``value``, sorted."""
    choices = [(p.translate(_LOWER), p.translate(_UPPER)) if _is_letter(p) else (p,) for p in value]
    return sorted({"".join(parts) for parts in product(*choices)})


_MAF_CAPITAL: Mapping[str, str] = MappingProxyType({fold(kind): kind for kind in MAF_CLASSES})


def four_forms(spelling: str) -> list[str]:
    """A spelling in four forms: as written, as the MAF format capitalises it (where it is one of
    its classes), in upper case and in lower case (ASCII), sorted."""
    return sorted(
        {spelling, _MAF_CAPITAL.get(fold(spelling), spelling), upper(spelling), fold(spelling)}
    )


def portal_type(value: str) -> str:
    """cBioPortal's simplified type of a class (its switch, on the ASCII-folded class)."""
    return _TYPE_OF.get(fold(value), OTHER)


@dataclass(frozen=True)
class Skip:
    """The effective skip set (D456): the classes a mutation term leaves out, and how they are
    compared. ``exact``: the study's filter, compared exactly as written, as the loader's study
    branch does; otherwise in ASCII case (the loader's default and a leaf's ``skip``). ``RNA`` is
    skipped in any case whatever the classes (the loader's row skip, in either branch); ``tert``:
    the TERT promoter is kept though ``5'Flank`` is skipped (the default's alone)."""

    classes: tuple[str, ...]
    exact: bool = False
    tert: bool = False

    @property
    def folded(self) -> frozenset[str]:
        return frozenset(fold(value) for value in self.classes)

    def skipped(self, value: str) -> bool:
        """Whether a row of class ``value`` is skipped."""
        if fold(value) == fold(RNA):
            return True
        if self.exact:
            return value in self.classes
        return fold(value) in self.folded


DEFAULT_SKIP = Skip(SKIP_DEFAULT, tert=True)
"""The loader's default branch: its seven classes and ``RNA``, in ASCII case, the TERT promoter
kept (prefix reading is a stated gap, D456)."""


def selects(term: str, value: str, gene: str, skip: Skip) -> bool:
    """Whether a mutation term selects a row of class ``value`` on ``gene`` under the effective
    skip set: the definition both paths implement (the filter path by it, the no-coverage lists
    by ``Lists``, which the property test holds to it)."""
    folded = fold(value)
    kept = not skip.skipped(value)
    promoter = gene == TERT and folded == fold(PROMOTER_CLASS) and (skip.tert or kept)
    if term == "PROMOTER":
        return promoter
    kind = portal_type(value)
    kept = kept and kind != "fusion"
    if term == "MUT":
        return kept or promoter
    if term == "TRUNC":
        return (kept and kind in TRUNCATING) or promoter
    return kept and kind == NARROW[term]


def mutated(status: str) -> bool:
    """Whether a status is a mutation's (not one of ``NOT_MUTATED``, in ASCII case)."""
    return fold(status) not in _NOT_MUTATED


_NOT_MUTATED = frozenset(fold(status) for status in NOT_MUTATED)


# --- The no-coverage lists ------------------------------------------------------------------------


class TooManyFormsError(Exception):
    """A list of the no-coverage path would pass ``FORMS_MOST`` values."""


@dataclass(frozen=True)
class Lists:
    """The no-coverage path's lists, from the pack's constants and the effective skip set alone
    (never rows)."""

    skip: Skip

    def mut_negated(self, gene: str) -> list[str]:
        """``MUT``'s ``negate`` list: the skip set and ``Fusion``, every ASCII case form of each
        (under the study's filter its classes as written, and every case form of ``RNA`` and
        ``Fusion``); on ``TERT`` under the default, without ``5'Flank``'s forms (the promoter)."""
        skip = self.skip
        if skip.exact:
            values = {*skip.classes, *every_form(RNA), *every_form(FUSION_CLASS)}
        else:
            firsts: dict[str, str] = {}
            for value in (*skip.classes, RNA, FUSION_CLASS):
                firsts.setdefault(fold(value), value)
            if sum(form_count(value) for value in firsts.values()) > FORMS_MOST:
                raise TooManyFormsError
            values = {form for value in firsts.values() for form in every_form(value)}
        if gene == TERT and skip.tert:
            values -= set(every_form(PROMOTER_CLASS))
        return sorted(values)

    def positive(self, term: str, gene: str) -> list[str]:
        """A term's positive list: four forms of each spelling the term selects (cBioPortal's
        switch, and for ``TRUNC`` the MAF format's named ``other`` classes), none the skip set
        skips; on ``TERT``, the case forms of ``5'Flank`` the promoter rule keeps, for ``TRUNC``
        and ``PROMOTER``."""
        skip = self.skip
        found: set[str] = set()
        if term == "PROMOTER":
            spellings: list[str] = []
        elif term == "TRUNC":
            spellings = [s for kind in TRUNCATING if kind != OTHER for s in SWITCH[kind]]
            spellings += [k for k in MAF_CLASSES if portal_type(k) == OTHER]
        else:
            spellings = list(SWITCH[NARROW[term]])
        for spelling in spellings:
            found.update(form for form in four_forms(spelling) if not skip.skipped(form))
        if term in ("TRUNC", "PROMOTER") and gene == TERT:
            found.update(
                form for form in every_form(PROMOTER_CLASS) if skip.tert or not skip.skipped(form)
            )
        return sorted(found)

    def status_negated(self) -> list[str]:
        """The status's ``negate`` list: every ASCII case form of ``NOT_MUTATED``."""
        return sorted({form for status in NOT_MUTATED for form in every_form(status)})


# --- Parsing --------------------------------------------------------------------------------------

_SPACE = frozenset(" \t\n")
_WORD = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-")
_GENE_REST = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._-")
_GENE_SECOND = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
_UPPER_LETTERS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
_DIGITS = frozenset("0123456789")
_AMINO = frozenset("ACDEFGHIKLMNPQRSTVWY")


def gene_token(token: str) -> bool:
    """Whether ``token`` is a gene token: ``[A-Z](?:[A-Z0-9][A-Za-z0-9._-]{0,62})?``."""
    if not 1 <= len(token) <= TOKEN_MOST or token[0] not in _UPPER_LETTERS:
        return False
    if len(token) == 1:
        return True
    return token[1] in _GENE_SECOND and all(point in _GENE_REST for point in token[2:])


def _protein_change(token: str) -> bool:
    """Whether a term token reads as a protein change (``V600E``, ``V600``, ``E746FS``); ``*`` is no
    word character, so ``Q61*`` is ``GENOMIC_SYNTAX`` at the ``*``."""
    word = upper(token)
    if len(word) < 2 or word[0] not in _AMINO:
        return False
    rest = word[1:]
    digits = len(rest) - len(rest.lstrip("0123456789"))
    return digits > 0 and (digits == len(rest) or rest[digits:] in _AMINO or rest[digits:] == "FS")


@dataclass(frozen=True)
class Entry:
    gene: str
    terms: frozenset[str]


class _RefusalError(Exception):
    def __init__(self, code: str, path: str, *message: Segment) -> None:
        super().__init__(code)
        self.code = code
        self.path = path
        self.message = list(message)


def _at(position: int) -> TextSegment:
    return text(f" (at character {position} of q)")


def _q(code: str, *message: Segment) -> _RefusalError:
    return _RefusalError(code, "/q", *message)


_ALTERNATIVES: tuple[Segment, ...] = (text("Supported terms: " + ", ".join(TERMS)),)


class _Reader:
    """``q``, read once from left to right: tokens are words, ``:``, ``;`` and the end."""

    def __init__(self, q: str) -> None:
        self.q = q
        self.at = 0

    def step(self) -> None:
        """Past one character (``:`` or ``;``): the reader's position moves only by its own
        methods, so ``self`` is the one attribute store of the module (D455's whitelist)."""
        self.at += 1

    def skip_space(self) -> None:
        while self.at < len(self.q) and self.q[self.at] in _SPACE:
            self.at += 1

    def peek(self) -> str:
        """The next token's first character, after whitespace, or ``""`` at the end; a character
        no token starts with is refused here."""
        self.skip_space()
        if self.at >= len(self.q):
            return ""
        point = self.q[self.at]
        if point in _WORD or point in ":;":
            return point
        raise self._stray(point)

    def _stray(self, point: str) -> _RefusalError:
        where = _at(self.at + 1)
        named = {
            ",": "a comma: entries are separated by ';'",
            "[": "merged tracks [A B] are not supported: write one entry a gene",
            "]": "merged tracks [A B] are not supported: write one entry a gene",
            "=": "a comparison is not supported: write the term itself, e.g. MISSENSE",
            "!": "a comparison is not supported: write the term itself, e.g. MISSENSE",
            ">": "a comparison is not supported: write the level, AMP, GAIN, HETLOSS or HOMDEL",
            "<": "a comparison is not supported: write the level, AMP, GAIN, HETLOSS or HOMDEL",
            "(": "a range (a-b) is not supported",
            ")": "a range (a-b) is not supported",
        }
        if point in named:
            return _q("onco.GENOMIC_UNSUPPORTED", text(named[point]), where)
        return _q(
            "onco.GENOMIC_SYNTAX",
            text("A character q may not hold here: words, ':', ';' and ASCII spaces, tabs and "),
            text("line feeds only"),
            where,
        )

    def word(self) -> tuple[str, int]:
        """The word at the reader, and its position counted from 1."""
        start = self.at
        while self.at < len(self.q) and self.q[self.at] in _WORD:
            self.at += 1
            if self.at - start > TOKEN_MOST:
                raise _q(
                    "onco.GENOMIC_SYNTAX",
                    text(f"A token longer than {TOKEN_MOST} characters"),
                    _at(start + 1),
                )
        return self.q[start : self.at], start + 1


def parse(q: str) -> list[Entry]:
    """``q``'s entries, merged by gene in their first order, or ``_RefusalError``."""
    if len(q) > Q_MOST:
        raise _q("onco.GENOMIC_TOO_LARGE", text(f"q holds more than {Q_MOST} characters"))
    reader = _Reader(q)
    entries: list[tuple[str, set[str]]] = []
    profiled: bool | None = None
    while True:
        gene, terms, order = _entry(reader)  # read before it is counted: a trailing ';' is SYNTAX
        for word, at in order:
            if profiled is None:
                profiled = word in PROFILED
            elif profiled != (word in PROFILED):
                raise _q(
                    "onco.GENOMIC_MIXED_PROFILED",
                    text("A profiled term and an alteration term in one leaf are not "),
                    text("supported (profiled is TRUE or FALSE, and an OR with an alteration "),
                    text("would hide its UNKNOWN): write the wild-type form as an all of a "),
                    text("profiled leaf and the not of an alteration leaf"),
                    _at(at),
                )
        if len(entries) == ENTRIES_MOST:
            raise _q(
                "onco.GENOMIC_TOO_LARGE",
                text(f"q holds more than {ENTRIES_MOST} entries; write the rest as another leaf"),
                text(" in an any"),
            )
        entries.append((gene, terms))
        if reader.peek() == "":
            break
        reader.step()  # the ';'
    merged: dict[str, set[str]] = {}
    for gene, terms in entries:
        merged.setdefault(gene, set()).update(terms)
    return [Entry(gene, frozenset(terms)) for gene, terms in merged.items()]


def _entry(reader: _Reader) -> tuple[str, set[str], list[tuple[str, int]]]:
    """An entry's gene, its terms, and each term as read with its position, in order."""
    first = reader.peek()
    if first == ":":
        reader.step()
        if reader.at < len(reader.q) and reader.q[reader.at] == ":":
            raise _q(
                "onco.GENOMIC_UNSUPPORTED",
                text("A partner fusion ::B is not supported: write B: FUSION"),
                _at(reader.at),
            )
        raise _q("onco.GENOMIC_SYNTAX", text("A gene is missing before ':'"), _at(reader.at))
    if first in ("", ";"):
        raise _q(
            "onco.GENOMIC_SYNTAX", text("An entry is missing: write GENE: TERM"), _at(reader.at + 1)
        )
    genes: list[tuple[str, int]] = []
    while reader.peek() not in ("", ";", ":"):
        genes.append(reader.word())
    gene, position = genes[0]
    if upper(gene) == "DATATYPES":
        raise _q("onco.GENOMIC_UNSUPPORTED", text(UNSUPPORTED_WORDS["DATATYPES"]), _at(position))
    if reader.peek() != ":":
        raise _q(
            "onco.GENOMIC_UNSUPPORTED",
            text("A gene without terms is not supported (OQL's defaults are not assumed): "),
            text("write GENE: MUT FUSION AMP HOMDEL, or the terms meant"),
            _at(position),
        )
    if len(genes) > 1:
        raise _q(
            "onco.GENOMIC_UNSUPPORTED",
            text("Several genes before ':' are not supported (OQL reads them as separate "),
            text("queries): write one entry a gene, A: MUT; B: MUT"),
            _at(genes[1][1]),
        )
    if not gene_token(gene):
        raise _q(
            "onco.GENOMIC_GENE_TOKEN",
            text("The gene "),
            data(gene),
            text(" is not a gene token: an upper-case letter, then an upper-case letter or a "),
            text("digit, then letters, digits, '.', '_' or '-', at most 64 characters, as the "),
            text("study writes its symbols (TP53, not tp53)"),
            _at(position),
        )
    colon = reader.at
    reader.step()
    if reader.at < len(reader.q) and reader.q[reader.at] == ":":
        raise _q(
            "onco.GENOMIC_UNSUPPORTED",
            text("A partner fusion A::B is not supported: write A: FUSION"),
            _at(colon + 1),
        )
    terms: set[str] = set()
    order: list[tuple[str, int]] = []
    while reader.peek() not in ("", ";"):
        if reader.peek() == ":":
            raise _q("onco.GENOMIC_SYNTAX", text("A ':' out of place"), _at(reader.at + 1))
        token, at = reader.word()
        word = upper(token)
        if reader.peek() == ":":
            raise _q(
                "onco.GENOMIC_SYNTAX",
                text("A new entry begins without ';': entries are separated by ';'"),
                _at(at),
            )
        if word in TERMS:
            terms.add(word)
            order.append((word, at))
        elif word == CNA_PROFILED:
            raise _q(
                "onco.GENOMIC_CNA_PROFILED",
                text("CNA_PROFILED is not supported: the copy-number coverage is the matrix's "),
                text("NA pattern, which says assessed for genes a sample's panel does not list, "),
                text("so it would say profiled where cBioPortal does not"),
                _at(at),
            )
        elif word in UNSUPPORTED_WORDS:
            raise _q("onco.GENOMIC_UNSUPPORTED", text(UNSUPPORTED_WORDS[word]), _at(at))
        elif word.endswith("_DRIVER"):
            raise _q("onco.GENOMIC_UNSUPPORTED", text(UNSUPPORTED_WORDS["DRIVER"]), _at(at))
        elif _protein_change(token):
            raise _q("onco.GENOMIC_UNSUPPORTED", text("A protein change is not supported"), _at(at))
        else:
            raise _q("onco.GENOMIC_SYNTAX", text("A term q does not know"), _at(at))
    if not terms:
        raise _q("onco.GENOMIC_SYNTAX", text("No term after ':'"), _at(colon + 1))
    return gene, terms, order


# --- The release ----------------------------------------------------------------------------------


def _fields(release: ReleaseView, key: str) -> dict[str, Any]:
    return release.descriptors[key].fields.model_dump(mode="json")


def _column(release: ReleaseView, table: str, original: str) -> str | None:
    """The id of ``table``'s column read from the file's column ``original``."""
    prefix = table + "."
    for key in sorted(release.descriptors):
        if key.startswith(prefix):
            found = _fields(release, key)
            source = found.get("source") or {}
            if source.get("original_name") == original:
                return key
    return None


def _coverage(release: ReleaseView, table: str) -> tuple[str, dict[str, Any]] | None:
    """The coverage of ``table``'s rows (``cov:<table>.<column>``), and its fields."""
    prefix = f"cov:{table}."
    for key in sorted(release.descriptors):
        if key.startswith(prefix):
            return key, _fields(release, key)
    return None


def _gene_column(release: ReleaseView, table: str, gene: str | None) -> str | None:
    """``gene``, the pack's own gene column of ``table`` (``None`` if the release lacks it), held
    against the table's coverage: a coverage grouped by one scope column must be grouped by this
    one, else the coverage closes no gene question and the leaf is refused (``GENOMIC_NO_CLASSES``),
    never answered from a column the coverage does not name or by its scope column instead."""
    if gene is None or gene not in release.descriptors:
        return None
    coverage = _coverage(release, table)
    if coverage is not None:
        parents = coverage[1].get("parents")
        if isinstance(parents, dict):
            groups = parents.get("groups") or {}
            scope = groups.get("scope_columns") or {}
            if scope and [f"{table}.{column}" for column in scope.values()] != [gene]:
                raise _q(
                    "onco.GENOMIC_NO_CLASSES",
                    text("The coverage of "),
                    text(table),
                    text(" is grouped by another column than the pack's gene column, so no gene "),
                    text("can be named"),
                )
    return gene


def _no_table(term: str, table: str) -> _RefusalError:
    return _q(
        "onco.GENOMIC_NO_TABLE",
        text("The release has no table for the term "),
        text(term),
        text(": the study holds no "),
        text(table),
    )


def _values(column: str, values: Sequence[str], negate: bool = False) -> dict[str, JsonValue]:
    found: dict[str, JsonValue] = {"kind": "value", "column": column, "values": list(values)}
    if negate:
        found["negate"] = True
    return found


def _exists(table: str, where: list[dict[str, JsonValue]]) -> dict[str, JsonValue]:
    """One ``exists`` over ``table``, lifted ``assessed`` (D457): at the patients a sample the
    coverage leaves out is dropped, so for this table a patient is TRUE if a sample is, FALSE if a
    sample was assessed for it and every assessed sample is FALSE; at the samples the lift of the
    final question is inert (§6.5)."""
    return {"kind": "exists", "table": table, "where": list[JsonValue](where), "lift": "assessed"}


@dataclass(frozen=True)
class _Mutations:
    """What the release says of its mutations, read once."""

    gene: str
    classes: str
    status: str | None
    filter: Mapping[str, Sequence[str]] | None
    """The row-kind filter's lists by column id (with the table), ``None`` with no coverage."""


def _mutations(release: ReleaseView) -> _Mutations | None:
    if MUTATIONS not in release.descriptors:
        return None
    classes = _column(release, MUTATIONS, CLASSIFICATION)
    status = _column(release, MUTATIONS, STATUS)
    coverage = _coverage(release, MUTATIONS)
    fields = None if coverage is None else coverage[1]
    gene = _gene_column(release, MUTATIONS, _column(release, MUTATIONS, HUGO))
    if classes is None or gene is None:
        return None
    flt: dict[str, list[str]] | None = None
    if fields is not None:
        written = fields.get("record_filter")
        if isinstance(written, dict):
            flt = {
                f"{MUTATIONS}.{k}": [v for v in vs if isinstance(v, str)]
                for k, vs in written.items()
            }
        else:
            flt = {}
    return _Mutations(gene, classes, status, flt)


def _mutation_where(
    found: _Mutations, entry: Entry, terms: list[str], skip: Skip
) -> list[dict[str, JsonValue]]:
    """The ``where`` of an entry's ``exists`` over the mutations."""
    gene = entry.gene
    where = [_values(found.gene, [gene])]
    if found.filter is not None:
        allowed = found.filter.get(found.classes)
        if allowed is None:
            raise _q(
                "onco.GENOMIC_NO_CLASSES",
                text("The mutations' coverage has no row-kind filter on the class column, so no "),
                text("class can be named"),
            )
        chosen: set[str] = set()
        for term in terms:
            picked = {value for value in allowed if selects(term, value, gene, skip)}
            if not picked:
                raise _empty(term, skip)
            chosen |= picked
        where.append(_values(found.classes, sorted(chosen)))
    else:
        lists = Lists(skip)
        for term in terms:  # each term is refused empty on both paths, MUT beside it or not
            if term != "MUT" and not lists.positive(term, gene):
                raise _empty(term, skip)
        if "MUT" in terms:
            try:
                where.append(_values(found.classes, lists.mut_negated(gene), negate=True))
            except TooManyFormsError:
                raise _RefusalError(
                    "onco.GENOMIC_TOO_LARGE",
                    "/skip",
                    text("With no mutations coverage, MUT is the classes outside skip in every "),
                    text(
                        f"ASCII case, which would pass {FORMS_MOST} values: skip fewer or shorter "
                    ),
                    text("classes"),
                ) from None
        else:
            union: set[str] = set()
            for term in terms:
                union.update(lists.positive(term, gene))
            where.append(_values(found.classes, sorted(union)))
    if found.status is not None:
        statuses = None if found.filter is None else found.filter.get(found.status)
        if statuses is None:
            where.append(_values(found.status, Lists(skip).status_negated(), negate=True))
        else:
            kept = sorted(value for value in statuses if mutated(value))
            if not kept:
                raise _q(
                    "onco.GENOMIC_EMPTY_CLASS",
                    text("No mutation status of the study's mutations is a mutation's: each is "),
                    text(", ".join(NOT_MUTATED)),
                )
            where.append(_values(found.status, kept))
    return where


def _empty(term: str, skip: Skip) -> _RefusalError:
    said = [
        text("No class of the study's mutations is of the kind "),
        text(term),
        text(" (PROMOTER is TERT's alone)"),
    ]
    if skip.exact:
        said.append(text(" outside the study's variant_classification_filter"))
    said.append(text("; the term would be false for every row"))
    return _q("onco.GENOMIC_EMPTY_CLASS", *said)


def _skip(release: ReleaseView, written: tuple[str, ...] | None) -> Skip:
    """The effective skip set (D456): the leaf's ``skip`` where it writes one (the study's filter
    is then not read), else the study's filter where its mutation meta lists one, else the
    loader's default; ``RNA`` in each (``Skip.skipped``). A release without the member the pack
    writes (``required.FILTER``) is refused, never read as the default."""
    if written is not None:
        return Skip(written)
    value = read(release, FILTER)
    if not isinstance(value, dict):
        raise _absent(FILTER)
    listed = value.get("listed")
    if isinstance(listed, list):
        return Skip(tuple(item for item in listed if isinstance(item, str)), exact=True)
    return DEFAULT_SKIP


def _absent(required: Required) -> _RefusalError:
    """Class rule A's refusal (D456, D458): the release lacks a member the term reads, or holds a
    value the pack would not write; one text naming both remedies."""
    return _q(
        f"onco.{required.absent}",
        text(f"The release does not say {required.says}: its "),
        text(f"{required.table} table has no {required.member} member the pack writes "),
        text("(imported before pack "),
        text(f"{required.since}, or removed in a session), so "),
        text(required.reads),
        text(" cannot be answered: re-import with the pack that writes it, or, after a "),
        text("removal in a session, re-add the member"),
    )


_DATA_TYPE: Mapping[str, str] = MappingProxyType(
    {MUTATIONS: "mutation file", STRUCTURAL_VARIANT_SITES: "structural variant file"}
)


_NO_COVERAGE_CAUSES: Mapping[str, str] = MappingProxyType(
    {
        MUTATIONS: (
            " (no gene panel definitions, a mutations coverage the importer withheld, a "
            "matrix with no column for the data type, or a coverage removed in a session), "
        ),
        STRUCTURAL_VARIANT_SITES: (
            " (no gene panel definitions, a matrix with no structural_variants column, no "
            "sample assigned a defined panel for it, or a coverage removed in a session), "
        ),
    }
)
"""Why each table's coverage may be absent (D458), each cause true of that table alone."""


def _profiled(release: ReleaseView, term: str, gene: str) -> dict[str, JsonValue]:
    """A profiled term's ``covered`` over its table (D458), lifted ``assessed``, or its refusal:
    the table, its coverage grouped by the pack's gene column, then the table's flag, absent or
    false."""
    required = PROFILED[term]
    table = required.table
    original = _column(release, MUTATIONS, HUGO) if table == MUTATIONS else f"{table}.gene"
    column = _gene_column(release, table, original)
    if table not in release.descriptors or column is None:
        raise _no_table(term, _DATA_TYPE[table])
    coverage = _coverage(release, table)
    if coverage is None:
        raise _q(
            "onco.GENOMIC_NO_COVERAGE",
            text("The release declares no coverage of the study's "),
            text(table),
            text(_NO_COVERAGE_CAUSES[table]),
            text("so "),
            text(term),
            text(" cannot be answered"),
        )
    parents = coverage[1].get("parents")
    groups = parents.get("groups") if isinstance(parents, dict) else None
    scope = (groups.get("scope_columns") if isinstance(groups, dict) else None) or {}
    if [f"{table}.{name}" for name in scope.values()] != [column]:
        raise _q(
            "onco.GENOMIC_NO_CLASSES",
            text("The coverage of "),
            text(table),
            text(" is not grouped by the pack's gene column, so no gene can be named"),
        )
    flag = read(release, required)
    if not isinstance(flag, bool):
        raise _absent(required)
    if not flag:
        raise _q(
            "onco.GENOMIC_NOT_ASSESSED",
            text("Not every sample of the study was assigned a defined gene panel for its "),
            text(table),
            text(" (a gene panel matrix cell NA, WGS, WXS or WXS/WGS, a panel with no "),
            text("definition, or a sample missing from the matrix: the table's all_assessed "),
            text("member is false), "),
            text("so a sample's coverage is not cBioPortal's profiled and "),
            text(term),
            text(" is refused"),
        )
    return _covered(table, column[len(table) + 1 :], gene)


def _covered(table: str, column: str, gene: str) -> dict[str, JsonValue]:
    """One ``covered`` over ``table`` scoped by its gene ``column``, lifted ``assessed`` as
    ``_exists`` is (D457, D458): at the patients a sample the coverage leaves out is dropped, so a
    patient is TRUE if one of its samples is profiled for the gene."""
    return {"kind": "covered", "table": table, "scope": {column: [gene]}, "lift": "assessed"}


def _cna_levels(release: ReleaseView, terms: list[str]) -> list[str]:
    """The raw values of the ``cna`` column the copy-number terms select."""
    column = release.descriptors[f"{CNA_CALLS}.cna"]
    fields = column.fields.model_dump(mode="json")
    listed = fields.get("permissible_values") or {}
    permitted = [v.get("value") for v in listed.get("values") or [] if isinstance(v, dict)]
    mapping = fields.get("maps_to") or {}
    status = column.curation.get(MAPS_TO)
    asserted = (
        status is not None and status.status == "asserted" and mapping.get("concept") == CNA_CONCEPT
    )
    chosen: set[str] = set()
    for term in terms:
        level = LEVELS[term]
        if asserted:
            transform = mapping.get("transform") or {}
            value_map = transform.get("value_map")
            if isinstance(value_map, dict):
                raw = {str(k) for k, v in value_map.items() if v == level}
            else:
                raw = {level}
        else:
            if term == "HOMDEL" and (not permitted or HALF in permitted):
                # A column that lists no values may hold -1.5: refused as one that lists it.
                raise _q(
                    "onco.GENOMIC_CNA_UNASSERTED",
                    text(
                        "The copy-number column lists -1.5 (or lists no values), which its value "
                    ),
                    text(
                        "map reads as -2 unasserted: HOMDEL is answered once a curator asserts the "
                    ),
                    text("column's value map (or a re-import finds no -1.5 cell)"),
                )
            raw = {level}
        if permitted:
            raw &= {str(v) for v in permitted}
        if not raw:
            raise _q(
                "onco.GENOMIC_EMPTY_CLASS",
                text("No value of the copy-number column is the level "),
                text(term),
            )
        chosen |= raw
    return sorted(chosen, key=_level_order)


def _level_order(value: str) -> tuple[float, str]:
    try:
        return (float(value), value)
    except ValueError:
        return (0.0, value)


def _sort_key(clause: Mapping[str, JsonValue]) -> bytes:
    return canonical(dict(clause))


def expansion(
    entries: Sequence[Entry], release: ReleaseView, written: tuple[str, ...] | None
) -> dict[str, JsonValue]:
    """The leaf's one clause as JSON: an ``exists`` per entry and table, in an ``any`` when there
    is more than one, sorted by their canonical bytes, repeats dropped; ``written`` the leaf's
    ``skip``, or ``None``."""
    found: _Mutations | None = None
    skip: Skip | None = None
    out: dict[bytes, dict[str, JsonValue]] = {}
    for entry in entries:
        mutation_terms = [t for t in MUTATION_TERMS if t in entry.terms]
        level_terms = [t for t in LEVELS if t in entry.terms]
        if mutation_terms:
            if skip is None:
                found = _mutations(release)
                if found is None:
                    raise _no_table(mutation_terms[0], "mutation file")
                skip = _skip(release, written)
            assert found is not None
            clause = _exists(MUTATIONS, _mutation_where(found, entry, mutation_terms, skip))
            out[_sort_key(clause)] = clause
        if level_terms:
            gene = _gene_column(release, CNA_CALLS, f"{CNA_CALLS}.gene")
            if (
                CNA_CALLS not in release.descriptors
                or f"{CNA_CALLS}.cna" not in release.descriptors
                or gene is None
            ):
                raise _no_table(level_terms[0], "discrete copy-number matrix")
            levels = _cna_levels(release, level_terms)
            clause = _exists(
                CNA_CALLS, [_values(gene, [entry.gene]), _values(f"{CNA_CALLS}.cna", levels)]
            )
            out[_sort_key(clause)] = clause
        if FUSION in entry.terms:
            gene = _gene_column(
                release, STRUCTURAL_VARIANT_SITES, f"{STRUCTURAL_VARIANT_SITES}.gene"
            )
            if STRUCTURAL_VARIANT_SITES not in release.descriptors or gene is None:
                raise _no_table(FUSION, "structural variant file")
            clause = _exists(STRUCTURAL_VARIANT_SITES, [_values(gene, [entry.gene])])
            out[_sort_key(clause)] = clause
        for term in PROFILED:
            if term in entry.terms:
                clause = _profiled(release, term, entry.gene)
                out[_sort_key(clause)] = clause
    members = [out[key] for key in sorted(out)]
    if len(members) == 1:
        return members[0]
    return {"any": list[JsonValue](members)}


# --- The leaf kind --------------------------------------------------------------------------------


def schema() -> dict[str, JsonValue]:
    """The leaf's JSON Schema, made afresh at each read (a module-level dict would be state the
    retention guards refuse, D438)."""
    return {
        "type": "object",
        "properties": {
            "kind": {"const": KIND},
            "q": {"type": "string", "minLength": 1, "maxLength": Q_MOST},
            "skip": {
                "type": "array",
                "maxItems": SKIP_MOST,
                "uniqueItems": True,
                "items": {"type": "string", "maxLength": SKIP_LENGTH},
            },
        },
        "required": ["kind", "q"],
        "additionalProperties": False,
    }


SUMMARY: tuple[str, ...] = (
    "A gene query in a subset of cBioPortal's OQL (entries separated by ';' are alternatives, "
    "and so are the terms of an entry), compiled to existence questions over the study's "
    "mutations, copy-number calls and structural variant sites, and its profiled terms to "
    "coverage questions. ",
    "A sample its panel or matrix did not assess for the gene is UNKNOWN, not FALSE; where the "
    "mutations have no coverage (no gene panel definitions, or a row-kind filter the importer "
    "withheld) a mutation question is TRUE or UNKNOWN only, and a class spelling outside the "
    "pack's lists is UNKNOWN. ",
    "Mutations leave out the skip set: a skip given, in any ASCII case; else the study's "
    "variant_classification_filter as cBioPortal's loader reads it, compared exactly as written; "
    "else the loader's default, Silent, Intron, 3'UTR, 3'Flank, 5'UTR, 5'Flank and IGR in any "
    "ASCII case. RNA in any case is left out whatever the skip set, and so are Fusion-class rows "
    "and the statuses Wildtype, LOH, None and UNCALLED in any ASCII case; a row whose class or "
    "status is missing is UNKNOWN, and a mutation term with no skip given is refused on a release "
    "that does not record the study's filter. ",
    "TRUNC is cBioPortal's: neither missense nor in-frame, other classes included. The TERT "
    "promoter is a TERT row of class 5'Flank, counted by MUT, TRUNC and PROMOTER where the skip "
    "set keeps it, and under the loader's default always (the list of statuses is not verified "
    "against cBioPortal's loader). ",
    "AMP, GAIN, HETLOSS and HOMDEL are the levels 2, 1, -1 and -2; -1.5 counts as HOMDEL only "
    "once a curator asserts the column's value map, and HOMDEL is refused while it is listed "
    "unasserted. FUSION is a structural variant with the gene at either site. ",
    "Samples whose panel cell is WGS or WXS read as not assessed; a row written with a previous "
    "symbol of the gene is not the gene. The wild-type form is all of a profiled leaf and the not "
    "of an alteration leaf (the negation of an AND is not it). ",
    "MUT_PROFILED and SV_PROFILED are TRUE for a sample whose gene panel for the data type lists "
    "the gene as the study's definitions spell it, else FALSE (a gene written by an alias or a "
    "previous symbol is FALSE for every sample, where cBioPortal may say profiled); each is "
    "answered only where the release declares the data type's coverage and says every sample of "
    "the study was assigned a defined panel for it, and is refused otherwise; CNA_PROFILED is "
    "refused (the copy-number coverage is the matrix's NA pattern, which claims more genes than "
    "the panels list), and so are a bare PROFILED and a leaf that mixes profiled and alteration "
    "terms. ",
    "At the patients each term is read by its table: for the table, a patient is TRUE if one of "
    "its samples is; where the release declares the patient coverage, FALSE if a sample was "
    "assessed for the table and every sample assessed for it is FALSE, and UNKNOWN where none "
    "was; the terms are joined by OR, so a patient can be FALSE while each of its samples is "
    "UNKNOWN for the whole question; on a release without that coverage it is TRUE or UNKNOWN "
    "only. ",
    "A profiled term is TRUE for a patient one of whose samples is profiled and FALSE for the "
    "others where the release declares the patient coverage, and UNKNOWN for every patient on a "
    "release without it.",
)
"""The leaf's summary: static text naming the rules (it sees the leaf alone, §10.1)."""


def _refused(error: _RefusalError) -> Refused:
    return Refused(
        [
            Refusal(
                code=error.code,
                path=error.path,
                message=error.message,
                alternatives=list(_ALTERNATIVES),
            )
        ]
    )


class GenomicLeaf:
    """The ``onco.genomic`` leaf kind (``Pack.leaf_kinds``): a plain class that binds nothing, its
    one instance ``LEAF`` (which D438's allow-list admits by identity)."""

    @property
    def schema(self) -> JsonSchema:
        return schema()

    def compile(self, leaf: PackLeaf, release: ReleaseView, pack_version: str) -> list[Clause]:
        members = leaf.model_extra or {}
        q = members.get("q")
        skip_written = members.get("skip")
        assert isinstance(q, str)
        skip = None if skip_written is None else tuple(_texts(skip_written))
        try:
            entries = parse(q)
            written = expansion(entries, release, skip)
        except _RefusalError as error:
            raise _refused(error) from None
        if "any" in written:
            return [AnyClause.model_validate(written)]
        if written.get("kind") == "covered":
            return [CoveredLeaf.model_validate(written)]
        return [ExistsLeaf.model_validate(written)]

    def summary(self, leaf: PackLeaf) -> list[Segment]:
        return [text(sentence) for sentence in SUMMARY]


def _texts(values: object) -> Iterable[str]:
    assert isinstance(values, list)
    for value in values:
        assert isinstance(value, str)
        yield value


LEAF = GenomicLeaf()
LEAF_KINDS: Mapping[str, GenomicLeaf] = MappingProxyType({KIND: LEAF})

__all__ = [
    "CNA_PROFILED",
    "DEFAULT_SKIP",
    "ENTRIES_MOST",
    "KIND",
    "LEAF",
    "LEAF_KINDS",
    "PROFILED",
    "SUMMARY",
    "Entry",
    "GenomicLeaf",
    "Lists",
    "Skip",
    "every_form",
    "fold",
    "four_forms",
    "gene_token",
    "parse",
    "portal_type",
    "schema",
    "selects",
]
