"""The predictor of the ``onco.genomic`` leaf (SPEC D455, M4.3 slice 1): what a gene query answers,
at the sample and the patient unit, on several synthetic studies, written from SPEC §6.3's
three-valued logic, §6.5 (steps 1, 4, 5 and 7), the coverages as D446, D448 and D454 state them,
and D455's definition of each term, which this module writes again from cBioPortal's sources
(``getSimplifiedMutationType`` and ``getMutationSubType`` in ``MutationUtils.ts``, the ``TRUNC``
rule of ``oqlfilter.ts``) and the plan's no-coverage rule: never from the pack's code.

This is not a test: pytest does not collect it, and it imports nothing of ``aibi`` (neither the
engine nor the pack, which ``test_genomic_oracle`` holds by its AST), so that a mutant of the
leaf's compile (a class put in the wrong term, a status kept, a TERT rule lost, a level map read
the wrong way) cannot pass both sides. Its inputs are the studies' truth, written here as
literals: each sample's MAF rows (symbol, class, status, with the spellings of no value and the
assumed tokens), the gene panel definitions and matrix cells, the discrete copy-number cells, the
structural variant events and the patients; and, per study, whether the importer builds the MAF's
coverage (which ``test_genomic_oracle`` holds against the descriptors). At the patients every clause
is lifted ``assessed`` over the pack's patient coverage, ``parents: "all"`` (D457).

The profiled terms (D458) are written again from the plan's rule, never the pack's code: a sample is
profiled for a data type and a gene iff its matrix cell for the data type names a defined panel
that lists the gene as written; a term is refused unless the study's coverage for the data type is
built and every sample of the sample file is so assigned (the flag, ``mut_flag``, ``sv_flag``).

A case's entries are read from its ``q`` by the simplest reading of the grammar (split at ``;``,
then at ``:``, then at spaces), never by the pack's parser.

A repeated gene in the matrix (D460) is written again from cBioPortal's validator, never the pack's
code (``kept_cna``): a row whose key (the Entrez id stripped, else the symbol stripped, cut at
``|`` and upper-cased) an earlier kept row has is dropped, the first row kept; a symbol repeated
under another key with the same cells is the kept row's.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

# --- cBioPortal's classes, written again from its sources -----------------------------------------

PORTAL: dict[str, str] = {}
for _kind, _spellings in {
    "missense": "missense_mutation missense missense_variant",
    "frameshift": "frame_shift_ins frame_shift_del frameshift frameshift_deletion "
    "frameshift_insertion de_novo_start_outofframe frameshift_variant",
    "nonsense": "nonsense_mutation nonsense stopgain_snv",
    "splice": "splice_site splice splicing splice_site_snp splice_site_del splice_site_indel "
    "splice_region",
    "nonstart": "translation_start_site start_codon_snp start_codon_del",
    "nonstop": "nonstop_mutation",
    "fusion": "fusion",
    "inframe": "in_frame_del in_frame_ins in_frame_deletion in_frame_insertion indel "
    "nonframeshift_deletion nonframeshift nonframeshift_insertion",
}.items():
    for _spelling in _spellings.split():
        PORTAL[_spelling] = _kind
PORTAL["splice site"] = "splice"
PORTAL["nonframeshift insertion"] = "inframe"
"""cBioPortal's switch: a lower-cased class to its simplified type; any other class is ``other``."""
CAPITALISED = {
    s.lower(): s
    for s in [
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
    ]
}
"""The MAF format's classes as it capitalises them, by their lower case."""
DEFAULT_SKIP = ("Silent", "Intron", "3'UTR", "3'Flank", "5'UTR", "5'Flank", "IGR", "RNA")
TERM_TYPE = {
    "MISSENSE": "missense",
    "NONSENSE": "nonsense",
    "NONSTART": "nonstart",
    "NONSTOP": "nonstop",
    "FRAMESHIFT": "frameshift",
    "INFRAME": "inframe",
    "SPLICE": "splice",
}
MUTATION_TERMS = frozenset({"MUT", "TRUNC", "PROMOTER", *TERM_TYPE})
PROFILED_TERMS = {"MUT_PROFILED": "mut_profiled", "SV_PROFILED": "sv_profiled"}
"""Each profiled term and its member kind (D458); ``CNA_PROFILED`` is refused."""
LEVEL = {"AMP": "2", "GAIN": "1", "HETLOSS": "-1", "HOMDEL": "-2"}
NOT_A_MUTATION = ("wildtype", "loh", "none", "uncalled")


def ascii_lower(value: str) -> str:
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in value)


def ascii_upper(value: str) -> str:
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in value)


def kind_of(value: str) -> str:
    return PORTAL.get(ascii_lower(value), "other")


@dataclass(frozen=True)
class Regime:
    """What cBioPortal's loader skips (D456, from ``ImportExtendedMutationData`` at cbioportal-core
    47890bb): ``classes`` compared in ASCII case (its default branch, and a leaf's ``skip``) or,
    ``exact``, as written (its study branch, the meta's ``variant_classification_filter``); a row
    of class ``RNA`` in any case is skipped in every branch; ``tert``: the default branch keeps
    ``5'Flank`` on TERT."""

    classes: tuple[str, ...]
    exact: bool = False
    tert: bool = False


DEFAULT = Regime(DEFAULT_SKIP, tert=True)


def loaded(value: str, regime: Regime) -> bool:
    """Whether the loader keeps a row of class ``value``."""
    if ascii_lower(value) == "rna":
        return False
    if regime.exact:
        return value not in regime.classes
    return ascii_lower(value) not in {ascii_lower(s) for s in regime.classes}


def promoter(gene: str, value: str, regime: Regime) -> bool:
    """The TERT promoter: a TERT row of class ``5'Flank``, in any ASCII case, that the loader
    keeps (the default branch keeps it whatever)."""
    is_flank = gene == "TERT" and ascii_lower(value) == "5'flank"
    return is_flank and (regime.tert or loaded(value, regime))


def portal_counts(term: str, value: str, gene: str, regime: Regime) -> bool:
    """Whether cBioPortal's term counts a row of class ``value`` on ``gene`` (the classes it
    loads, and the TERT promoter; ``Fusion`` has no mutation type)."""
    kept = loaded(value, regime)
    kind = kind_of(value)
    if term == "PROMOTER":
        return promoter(gene, value, regime)
    if term == "MUT":
        return (kept and kind != "fusion") or promoter(gene, value, regime)
    if term == "TRUNC":
        truncating = kind not in ("missense", "inframe", "fusion")
        return (kept and truncating) or promoter(gene, value, regime)
    return kept and kind == TERM_TYPE[term]


def listed(term: str, value: str, gene: str, regime: Regime) -> bool:
    """Whether a row of class ``value`` is TRUE for ``term`` with no mutations coverage (D455):
    ``MUT`` by its negated list, which leaves out exactly what the loader skips; every other term
    only for a spelling it lists in four forms (as written, the MAF format's capitalisation, upper
    and lower case) that the loader keeps, and ``5'Flank`` in any case the promoter rule keeps for
    TERT's ``TRUNC`` and ``PROMOTER``."""
    if term == "MUT":
        return portal_counts(term, value, gene, regime)
    if term in ("TRUNC", "PROMOTER") and promoter(gene, value, regime):
        return True
    if term == "PROMOTER":
        return False
    if term == "TRUNC":
        kinds = ("frameshift", "nonsense", "splice", "nonstart", "nonstop")
        spellings = [s for s, k in PORTAL.items() if k in kinds]
        spellings += [c for low, c in CAPITALISED.items() if kind_of(low) == "other"]
    else:
        spellings = [s for s, k in PORTAL.items() if k == TERM_TYPE[term]]
    for spelling in spellings:
        forms = {spelling, CAPITALISED.get(spelling.lower(), spelling)}
        forms |= {ascii_upper(spelling), ascii_lower(spelling)}
        if value in forms and loaded(value, regime):
            return True
    return False


def case_forms(value: str) -> set[str]:
    """Every ASCII case form of ``value``."""
    choices = [(ascii_lower(c), ascii_upper(c)) for c in value]
    found = {""}
    for lower, upper in choices:
        found = {f + lower for f in found} | {f + upper for f in found}
    return found


def candidates() -> set[str]:
    """Every value a no-coverage positive list may hold: four forms of each spelling, and every
    case form of ``5'Flank``."""
    found = set(case_forms("5'Flank"))
    for spelling in [*PORTAL, *CAPITALISED.values()]:
        found |= {spelling, CAPITALISED.get(spelling.lower(), spelling)}
        found |= {ascii_upper(spelling), ascii_lower(spelling)}
    return found


# --- The studies ----------------------------------------------------------------------------------

Maf = tuple[str, str, str]
"""A MAF row: (Hugo_Symbol, Variant_Classification, Mutation_Status)."""
Event = tuple[str, str, str]
"""An SV event: (Site1_Hugo_Symbol, Site2_Hugo_Symbol, SV_Status)."""
CLASS_MISSING = frozenset({"unknown", "na", "n/a", "null"})
SITE_NULL = frozenset({"", "NA", "Unknown", "0"})
NO_DEFINITION = frozenset({"NA", "WGS", "WXS", "WXS/WGS"})
ENTREZ = {
    "TP53": "7157",
    "TERT": "7015",
    "KRAS": "3845",
    "EGFR": "1956",
    "CDKN2A": "1029",
    "ERBB2": "2064",
    "ALK": "238",
    "EML4": "27436",
    "BRAF": "673",
    "PTEN": "5728",
    "MLL2": "8085",
}


CnaRow = tuple[str, str, Mapping[str, str]]
"""A matrix row as written: the symbol, the Entrez id and the cells by sample."""


def kept_cna(rows: Sequence[CnaRow]) -> dict[str, dict[str, str]]:
    """The genes the matrix ``rows`` gives, each by its symbol (D460): the first row of each key
    kept and every later row of the key dropped, a later row whose symbol a kept row holds under
    another key dropped too where its cells are the kept row's (a fixture that would refuse, a key
    across the two kinds or a symbol with other cells, is not written here)."""
    kept: dict[str, dict[str, str]] = {}
    keys: dict[str, str] = {}
    for symbol, entrez, cells in rows:
        number = entrez.strip()
        key, kind = (number, "id") if number else (symbol.strip().split("|")[0].upper(), "name")
        if key in keys:
            assert keys[key] == kind, (symbol, entrez)
            continue
        keys[key] = kind
        if symbol in kept:
            assert kept[symbol] == dict(cells), symbol
            continue
        kept[symbol] = dict(cells)
    return kept


@dataclass(frozen=True)
class Study:
    """One study's truth."""

    name: str
    rows: dict[str, list[Maf]]
    patients: dict[str, list[str]]
    definitions: dict[str, list[str]] | None
    """The gene panel definitions, ``None`` where the study has no ``gene_panels/``."""
    matrix: dict[str, tuple[str, str]]
    """Each sample's (``mutations``, ``structural_variants``) matrix cells."""
    maf_coverage: bool
    """Whether the importer builds the MAF's coverage (and its row-kind filter)."""
    status: bool = True
    """Whether the MAF has a ``Mutation_Status`` column."""
    fillers: int = 0
    """BRAF rows of class ``filler_class`` and status ``filler_status`` on the first sample, which
    keep the class column a category by D228's half rule."""
    filler_class: str = "Missense_Mutation"
    filler_status: str = "Somatic"
    cna: dict[str, dict[str, str]] | None = None
    """Each gene's discrete copy-number cells by sample; a sample it does not name is not in the
    matrix."""
    sv: dict[str, list[Event]] | None = None
    asserted: bool = False
    """Whether a curator asserted the copy-number column's value map."""
    filter: tuple[str, ...] | None = None
    """The mutation meta's ``variant_classification_filter``'s items as written (``None``: no
    key; ``()``: the key with an empty value)."""
    cna_rows: tuple[CnaRow, ...] | None = None
    """The matrix's rows as written, with an Entrez column, where it repeats a gene (D460): the
    study's ``cna`` is then the genes ``kept_cna`` gives."""

    def __post_init__(self) -> None:
        if self.cna_rows is not None:
            assert self.cna is None
            object.__setattr__(self, "cna", kept_cna(self.cna_rows))

    @property
    def samples(self) -> list[str]:
        return [s for found in self.patients.values() for s in found]

    def all_rows(self, sample: str) -> list[Maf]:
        found = list(self.rows.get(sample, []))
        if sample == self.samples[0]:
            found += [("BRAF", self.filler_class, self.filler_status)] * self.fillers
        return found

    def classes(self) -> set[str]:
        """The present classes the MAF holds: what its filter lists."""
        return {
            c
            for s in self.samples
            for _, c, _ in self.all_rows(s)
            if c != "" and ascii_lower(c) not in CLASS_MISSING
        }

    def cna_samples(self) -> list[str]:
        if self.cna is None:
            return []
        return sorted({s for cells in self.cna.values() for s in cells}, key=self.samples.index)

    def holds_half(self) -> bool:
        return self.cna is not None and any("-1.5" in c.values() for c in self.cna.values())


SOM = "Somatic"

A_ROWS: dict[str, list[Maf]] = {
    "S1": [("TP53", "Missense_Mutation", SOM)],
    "S2": [("TP53", "Nonsense_Mutation", ""), ("KRAS", "Missense_Mutation", SOM)],
    "S3": [("TP53", "Silent", SOM)],
    "S4": [("TP53", "Missense_Mutation", "Wildtype")],
    "S5": [("TP53", "Frame_Shift_Del", "LOH"), ("TP53", "Splice_Region", "None")],
    "S6": [("TP53", "In_Frame_Del", SOM), ("TP53", "Missense_Mutation", "UNCALLED")],
    "S7": [("TERT", "5'Flank", SOM)],
    "S8": [("TERT", "Missense_Mutation", "Unknown")],
    "S9": [("TP53", "null", SOM)],
    "S10": [("TP53", "Targeted_Region", "Germline")],
    "S11": [("KRAS", "Fusion", SOM), ("TP53", "nonsynonymous_SNV", SOM)],
    "S12": [("TP53", "Translation_Start_Site", "NA"), ("TP53", "Nonstop_Mutation", SOM)],
    "S13": [("PTEN", "Missense_Mutation", SOM), ("TP53", "Intron", SOM)],
    "S14": [("EGFR", "Missense_Mutation", SOM), ("TP53", "De_novo_Start_InFrame", SOM)],
    "S15": [],
    "S16": [],
    "S17": [],
    "S18": [("TP53", "Frame_Shift_Ins", SOM)],
    "S19": [("KRAS", "3'UTR", SOM)],
    "S20": [("TERT", "5'UTR", SOM), ("TP53", "De_novo_Start_OutOfFrame", "NA")],
    "S21": [("TP53", "In_Frame_Ins", SOM), ("TP53", "Splice_Site", "N/A")],
    "S22": [("TP53", "RNA", SOM), ("TERT", "3'Flank", SOM), ("KRAS", "IGR", SOM)],
    "S23": [("TP53", "NA", SOM), ("TERT", "Unknown", SOM)],
}
A_PATIENTS: dict[str, list[str]] = {
    "Q1": ["S1", "S2"],
    "Q2": ["S3"],
    "Q3": ["S4", "S5"],
    "Q4": ["S6"],
    "Q5": ["S7", "S8"],
    "Q6": ["S9"],
    "Q7": ["S10", "S11"],
    "Q8": ["S12"],
    "Q9": ["S13", "S14"],
    "Q10": ["S15", "S16"],
    "Q11": ["S17"],
    "Q12": ["S18", "S19"],
    "Q13": ["S20"],
    "Q14": ["S21", "S22"],
    "Q15": ["S23"],
}
DEFINITIONS = {
    "P1": ["TP53", "TERT", "KRAS", "CDKN2A", "ERBB2", "ALK", "EML4"],
    "P2": ["KRAS", "EGFR", "ALK"],
}
A_MATRIX: dict[str, tuple[str, str]] = {
    "S1": ("P1", "P1"),
    "S2": ("P1", "P1"),
    "S3": ("P1", "P2"),
    "S4": ("P1", "NA"),
    "S5": ("P1", "P1"),
    "S6": ("P1", "P1"),
    "S7": ("P1", "P1"),
    "S8": ("P2", "P1"),
    "S9": ("P1", "P1"),
    "S10": ("P1", "P2"),
    "S11": ("P1", "P1"),
    "S12": ("P1", "P1"),
    "S13": ("P1", "NA"),
    "S14": ("P2", "P1"),
    "S15": ("P1", "P2"),
    "S16": ("NA", "NA"),
    "S17": ("WGS", "WGS"),
    "S18": ("WXS", "P1"),
    "S20": ("P1", "P1"),
    "S21": ("P1", "P1"),
    "S22": ("P1", "P1"),
    "S23": ("P1", "WXS"),
}
"""S19 is not in the matrix; each kind of cell (a panel, ``NA``, ``WGS``, ``WXS``) appears."""
A_CNA: dict[str, dict[str, str]] = {
    "CDKN2A": {
        "S1": "-2",
        "S2": "-1.5",
        "S3": "0",
        "S4": "NA",
        "S5": "-1",
        "S6": "1",
        "S7": "2",
        "S8": "-2",
        "S9": "0",
        "S10": "NA",
        "S11": "-1.5",
        "S12": "0",
        "S13": "0",
        "S14": "0",
        "S15": "0",
        "S16": "NA",
    },
    "ERBB2": {
        "S1": "2",
        "S2": "0",
        "S3": "NA",
        "S4": "2",
        "S5": "1",
        "S6": "-2",
        "S7": "0",
        "S8": "0",
        "S9": "2",
        "S10": "NA",
        "S11": "0",
        "S12": "-1",
        "S13": "0",
        "S14": "2",
        "S15": "0",
        "S16": "NA",
    },
    "TP53": {
        "S1": "0",
        "S2": "-1",
        "S3": "-1.5",
        "S4": "0",
        "S5": "NA",
        "S6": "0",
        "S7": "0",
        "S8": "2",
        "S9": "-2",
        "S10": "0",
        "S11": "0",
        "S12": "0",
        "S13": "NA",
        "S14": "0",
        "S15": "0",
        "S16": "NA",
    },
}
"""S16's column is all ``NA`` (no group); S17 to S23 are not in the matrix."""
A_SV: dict[str, list[Event]] = {
    "S1": [("EML4", "ALK", "SOMATIC")],
    "S2": [],
    "S3": [("ALK", "ALK", "SOMATIC")],
    "S5": [("", "KRAS", "SOMATIC")],
    "S6": [("KRAS", "EML4", "SOMATIC")],
    "S10": [("ALK", "PTEN", "SOMATIC")],
    "S13": [("BRAF", "ALK", "SOMATIC")],
    "S15": [],
    "S18": [("TP53", "NA", "SOMATIC")],
}

B_ROWS: dict[str, list[Maf]] = {
    "S1": [("TP53", "missense", "SOMATIC")],
    "S2": [("TP53", "frameshift_insertion", "WILDTYPE")],
    "S3": [("TP53", "splicing", "loh")],
    "S4": [("TERT", "5'FLANK", "SOMATIC")],
    "S5": [("TP53", "silent", "SOMATIC"), ("TP53", "stopgain_SNV", "none")],
    "S6": [("TP53", "indel", "Uncalled"), ("TP53", "nonframeshift_deletion", "SOMATIC")],
    "S7": [("TP53", "start_codon_snp", "")],
    "S8": [("KRAS", "fusion", "SOMATIC"), ("TP53", "targeted_region", "GERMLINE")],
    "S9": [("TP53", "missense_variant", "SOMATIC"), ("TP53", "splice_region", "SOMATIC")],
    "S10": [("TERT", "5'FLANK", "unknown")],
    "S11": [],
}
B_PATIENTS = {
    "Q1": ["S1", "S2"],
    "Q2": ["S3", "S4"],
    "Q3": ["S5"],
    "Q4": ["S6", "S7"],
    "Q5": ["S8"],
    "Q6": ["S9", "S10", "S11"],
}
B_MATRIX = dict.fromkeys(B_ROWS, ("P1", "P1")) | {"S11": ("P2", "P2")}
B_CNA = {
    "CDKN2A": {"S1": "-2", "S2": "0", "S3": "-1", "S4": "1", "S5": "2", "S6": "NA", "S7": "0"},
    "TP53": {"S1": "0", "S2": "-2", "S3": "0", "S4": "NA", "S5": "0", "S6": "0", "S7": "2"},
}

R_EGFR = {"S1": "2", "S2": "0", "S3": "NA", "S4": "-2", "S5": "0", "S6": "0", "S7": "1"}
R_CNA_ROWS: tuple[CnaRow, ...] = (
    ("CDKN2A", "1029", B_CNA["CDKN2A"]),
    ("TP53", "7157", B_CNA["TP53"]),
    ("KRAS", "1029", dict.fromkeys(B_CNA["TP53"], "2")),
    ("TP53", "7157", {"S1": "-1.5", "S2": "2", "S3": "-2", "S4": "2", "S5": "NA", "S6": "2"}),
    ("EGFR", "1956", R_EGFR),
    ("EGFR", "999", R_EGFR),
    ("ERBB2", "999", dict.fromkeys(B_CNA["TP53"], "2")),
    ("tp53", "", dict.fromkeys(B_CNA["TP53"], "-2")),
)
"""``b``'s matrix with its genes repeated (D460): ``KRAS`` under ``CDKN2A``'s Entrez id and a
second ``TP53`` row (its ``-1.5`` cell the only one) dropped by the key; ``EGFR`` under another
Entrez id with the same cells, dropped by the symbol, then ``ERBB2`` under that id, dropped by
the key it left; ``tp53`` with no Entrez id, a key of its own (``TP53`` by the symbol, not the
Entrez id ``7157``), kept."""

E_ROWS: dict[str, list[Maf]] = {
    "S1": [("TP53", "Missense_Mutation", SOM)],
    "S2": [("TP53", "Nonsense_Mutation", SOM)],
    "S3": [("TP53", "Silent", SOM)],
    "S4": [],
}
E_PATIENTS = {"Q1": ["S1", "S2"], "Q2": ["S3", "S4"]}

D_EXTRA: dict[str, list[Maf]] = {
    "S15": [("TP53", "MISSENSE_mutation", SOM)],
    "S16": [("TP53", "missense_mutation", "wildtype")],
    "S17": [("KRAS", "5'Flan\u212a", SOM)],
}
"""What withholds study D's filter: a class equal to another in lower case, one in an unlisted
case form, a status equal to another in lower case, and a class with U+212A KELVIN SIGN (not
ASCII: ``5'Flan`` + K, which no ASCII fold makes ``5'Flank``)."""

M_ROWS: dict[str, list[Maf]] = {
    "S1": [("TP53", "Missense_Mutation", SOM)],
    "S2": [("KRAS", "Missense_Mutation", SOM), ("MLL2", "Nonsense_Mutation", SOM)],
    "S3": [("MLL2", "Missense_Mutation", SOM)],
    "S4": [],
    "S5": [("TP53", "Silent", SOM)],
    "S6": [("EGFR", "Missense_Mutation", SOM)],
}
M_PATIENTS = {"Q1": ["S1", "S2"], "Q2": ["S3"], "Q3": ["S4", "S5"], "Q4": ["S6"]}
M_DEFINITIONS = {"P1": [*DEFINITIONS["P1"], "KMT2D"], "P2": DEFINITIONS["P2"]}
"""The definitions write ``KMT2D``; the MAF writes its previous symbol ``MLL2`` (#177)."""
M_MATRIX: dict[str, tuple[str, str]] = {
    "S1": ("P1", "P1"),
    "S2": ("P2", "P2"),
    "S3": ("P1", "P2"),
    "S4": ("P2", "P1"),
    "S5": ("P2", "P2"),
    "S6": ("P1", "P1"),
}
"""Every sample assigned a defined panel for both data types; patients on two panels."""
M_SV: dict[str, list[Event]] = {
    "S1": [("EML4", "ALK", "SOMATIC")],
    "S4": [("ALK", "ALK", "SOMATIC")],
    "S6": [],
}

K_EXTRA: dict[str, list[Maf]] = {
    "S15": [("TP53", "MISSENSE_MUTATION", SOM), ("TERT", "5'FLANK", SOM)],
    "S16": [("TP53", "silent", SOM), ("KRAS", "5'Flank", SOM)],
    "S17": [("TP53", "rna", SOM), ("TP53", "Rna", SOM)],
}
"""What ``k`` adds: classes the filter lists in another case (loaded), ``5'Flank`` as listed on
another gene (skipped) and ``RNA`` in two other cases (skipped whatever the filter)."""

STUDIES: dict[str, Study] = {
    "a": Study(
        "a", A_ROWS, A_PATIENTS, DEFINITIONS, A_MATRIX, True, fillers=30, cna=A_CNA, sv=A_SV
    ),
    "b": Study(
        "b",
        B_ROWS,
        B_PATIENTS,
        DEFINITIONS,
        B_MATRIX,
        True,
        fillers=20,
        cna=B_CNA,
        filler_class="missense",
        filler_status="SOMATIC",
    ),
    "c": Study("c", A_ROWS, A_PATIENTS, None, A_MATRIX, False, fillers=30, cna=A_CNA, sv=A_SV),
    "d": Study(
        "d",
        {s: A_ROWS.get(s, []) + D_EXTRA.get(s, []) for s in A_ROWS},
        A_PATIENTS,
        DEFINITIONS,
        A_MATRIX,
        False,
        fillers=30,
        sv=A_SV,
    ),
    "e": Study("e", E_ROWS, E_PATIENTS, DEFINITIONS, dict.fromkeys(E_ROWS, ("P1", "P1")), False),
    "f": Study(
        "f",
        B_ROWS,
        B_PATIENTS,
        DEFINITIONS,
        B_MATRIX,
        True,
        status=False,
        fillers=20,
        filler_class="missense",
        filler_status="SOMATIC",
    ),
    "a_asserted": Study(
        "a_asserted",
        A_ROWS,
        A_PATIENTS,
        DEFINITIONS,
        A_MATRIX,
        True,
        fillers=30,
        cna=A_CNA,
        sv=A_SV,
        asserted=True,
    ),
    "g": Study(
        "g",
        A_ROWS,
        A_PATIENTS,
        DEFINITIONS,
        A_MATRIX,
        True,
        fillers=30,
        cna=A_CNA,
        sv=A_SV,
        filter=("Missense_Mutation", "Nonsense_Mutation"),
    ),
    "h": Study("h", A_ROWS, A_PATIENTS, DEFINITIONS, A_MATRIX, True, fillers=30, filter=()),
    "i": Study(
        "i",
        B_ROWS,
        B_PATIENTS,
        DEFINITIONS,
        B_MATRIX,
        True,
        fillers=20,
        filler_class="missense",
        filler_status="SOMATIC",
        filter=("Missense", "Silent", "5'Flank", "Splicing", "Indel"),
    ),
    "j": Study(
        "j",
        A_ROWS,
        A_PATIENTS,
        DEFINITIONS,
        A_MATRIX,
        True,
        fillers=30,
        filter=("5'Flank", "Silent", "Intron"),
    ),
    "k": Study(
        "k",
        {s: A_ROWS.get(s, []) + K_EXTRA.get(s, []) for s in A_ROWS},
        A_PATIENTS,
        None,
        A_MATRIX,
        False,
        fillers=30,
        filter=("5'Flank", "Silent", "Missense_Mutation"),
    ),
    "m": Study("m", M_ROWS, M_PATIENTS, M_DEFINITIONS, M_MATRIX, True, fillers=20, sv=M_SV),
    "r": Study(
        "r",
        B_ROWS,
        B_PATIENTS,
        DEFINITIONS,
        B_MATRIX,
        True,
        fillers=20,
        filler_class="missense",
        filler_status="SOMATIC",
        cna_rows=R_CNA_ROWS,
    ),
    "n": Study(
        "n",
        M_ROWS,
        M_PATIENTS,
        M_DEFINITIONS,
        M_MATRIX | {"S5": ("NA", "P2")},
        True,
        fillers=20,
        sv=M_SV,
    ),
}
"""``a`` MAF spellings, a legal filter, every table, ``-1.5`` cells; ``b`` cBioPortal's lower-case
spellings and upper-case statuses, a legal filter, no ``-1.5``, no SV file; ``c`` ``a`` without
``gene_panels/`` (no MAF or SV coverage); ``d`` ``a`` with cells that withhold the filter; ``e``
a class column that is a string by D228 (three rows, three classes); ``f`` ``b`` without
``Mutation_Status`` (a class-only filter); ``a_asserted`` ``a`` once a curator asserts the
copy-number value map. The study's filter (D456): ``g`` ``a`` whose meta lists two classes (the
corpus's filter), so its Silent, Intron, UTR and 5'Flank rows load; ``h`` ``a`` with the key and
an empty value (nothing is filtered but RNA); ``i`` ``b`` whose filter names its classes in another
case only (none is skipped: the filter is exact); ``j`` ``a`` whose filter lists ``5'Flank`` (the
TERT promoter is skipped: PROMOTER is refused); ``k`` ``a`` without ``gene_panels/`` (the
no-coverage path) under a filter, with case forms of the listed classes. The profiled terms (D458):
``m`` every sample assigned a defined panel for both data types (both flags true), patients on two
panels, a previous symbol (``MLL2``) in the MAF where the definitions write ``KMT2D``; ``n`` ``m``
with one ``mutations`` cell ``NA`` (the mutations' flag false, the SV flag true). A repeated gene
(D460): ``r`` ``b`` with its matrix's genes repeated (``R_CNA_ROWS``)."""


# --- Answers --------------------------------------------------------------------------------------

T, F, U = "TRUE", "FALSE", "UNKNOWN"


@dataclass(frozen=True)
class V:
    t: str
    r: frozenset[str] = frozenset()
    f: frozenset[str] = frozenset()


def of(t: str, reasons: Any = ()) -> V:
    return V(t, frozenset(reasons))


def render(v: V) -> str:
    found = v.t if v.t != U else "U(" + ",".join(sorted(v.r)) + ")"
    for flag in sorted(v.f):
        found += "+" + flag
    return found


def conj(*xs: V) -> V:
    if any(x.t == F for x in xs):
        return of(F)
    unknown = [x for x in xs if x.t == U]
    if unknown:
        return of(U, frozenset().union(*(x.r for x in unknown)))
    return of(T)


def disj(*xs: V) -> V:
    if any(x.t == T for x in xs):
        return of(T)
    unknown = [x for x in xs if x.t == U]
    if unknown:
        return of(U, frozenset().union(*(x.r for x in unknown)))
    return of(F)


NO_INFO = of(U, {"NO_INFORMATION"})


def status_value(study: Study, cell: str) -> str | None:
    """A status cell as the column reads it: the assumed ``Somatic`` for an empty or ``NA`` cell
    (D450: the status is a category in every study here), ``None`` for a spelling of no value."""
    if cell == "" or ascii_lower(cell) == "na":
        variants = {
            c for s in study.samples for _, _, c in study.all_rows(s) if ascii_lower(c) == "somatic"
        }
        return next(iter(variants)) if len(variants) == 1 else SOM
    if ascii_lower(cell) in ("unknown", "n/a", "null"):
        return None
    return cell


def mutation_row(study: Study, row: Maf, gene: str, terms: frozenset[str], skip: Regime) -> V:
    """A MAF row against an entry's mutation terms (ORed): its gene, class and status."""
    symbol, value, status = row
    if symbol != gene:
        return of(F)
    parts: list[V] = []
    if value == "" or ascii_lower(value) in CLASS_MISSING:
        parts.append(NO_INFO)
    else:
        test = portal_counts if study.maf_coverage else listed
        parts.append(of(T if any(test(t, value, gene, skip) for t in terms) else F))
    if study.status:
        read = status_value(study, status)
        if read is None:
            parts.append(NO_INFO)
        else:
            parts.append(of(F if ascii_lower(read) in NOT_A_MUTATION else T))
    return conj(*parts)


def panel_of(study: Study, sample: str, column: int) -> list[str] | None:
    cells = study.matrix.get(sample)
    if cells is None or study.definitions is None:
        return None
    cell = cells[column]
    if cell in NO_DEFINITION or cell not in study.definitions:
        return None
    return study.definitions[cell]


def exists(rows: list[V], closed: bool, covered: bool) -> V:
    """``some`` over a sample's rows (§6.5 steps 4, 5)."""
    reason = {"NOT_COVERED"} if covered else {"NO_INFORMATION"}
    true = [v for v in rows if v.t == T]
    maybe = [v for v in rows if v.t == U]
    if true:
        return of(T)
    if maybe:
        return of(U, frozenset().union(*(v.r for v in maybe)) | (set() if closed else reason))
    if closed:
        return of(F)
    return of(U, reason)


def mutations_q(study: Study, sample: str, gene: str, terms: frozenset[str], skip: Regime) -> V:
    rows = [mutation_row(study, r, gene, terms, skip) for r in study.all_rows(sample)]
    panel = panel_of(study, sample, 0)
    closed = study.maf_coverage and panel is not None and gene in panel
    return exists(rows, closed, study.maf_coverage)


def levels(study: Study, terms: frozenset[str]) -> set[str]:
    found = {LEVEL[t] for t in terms}
    if "HOMDEL" in terms and study.asserted:
        found.add("-1.5")
    return found


def cna_q(study: Study, sample: str, gene: str, terms: frozenset[str]) -> V:
    assert study.cna is not None
    wanted = levels(study, terms)
    cells = study.cna.get(gene, {})
    cell = cells.get(sample)
    rows = [] if cell in (None, "0", "NA") else [of(T if cell in wanted else F)]
    assessed = {g for g, c in study.cna.items() if c.get(sample) not in (None, "NA")}
    closed = gene in assessed
    return exists(rows, closed, True)


def sv_q(study: Study, sample: str, gene: str) -> V:
    assert study.sv is not None
    rows: list[V] = []
    for first, second, _ in study.sv.get(sample, []):
        for site in (first, second):
            rows.append(NO_INFO if site in SITE_NULL else of(T if site == gene else F))
    covered = study.definitions is not None
    panel = panel_of(study, sample, 1)
    closed = covered and panel is not None and gene in panel
    return exists(rows, closed, covered)


Member = tuple[str, str, frozenset[str]]
"""One ``exists`` of the expansion: (table kind, gene, terms)."""


def members(entries: list[tuple[str, frozenset[str]]]) -> list[Member]:
    merged: dict[str, set[str]] = {}
    for gene, terms in entries:
        merged.setdefault(gene, set()).update(terms)
    found: list[Member] = []
    for gene, terms in merged.items():
        mutation = frozenset(t for t in terms if t in MUTATION_TERMS)
        cna = frozenset(t for t in terms if t in LEVEL)
        if mutation:
            found.append(("mutations", gene, mutation))
        if cna:
            found.append(("cna", gene, cna))
        if "FUSION" in terms:
            found.append(("sv", gene, frozenset({"FUSION"})))
        for term, kind in PROFILED_TERMS.items():
            if term in terms:
                found.append((kind, gene, frozenset({term})))
    return found


def mut_flag(study: Study) -> bool:
    """The mutations' ``all_assessed``: the study has definitions and every sample's matrix
    ``mutations`` cell names a defined panel (a sample the matrix omits is not)."""
    return study.definitions is not None and all(
        panel_of(study, s, 0) is not None for s in study.samples
    )


def sv_coverage(study: Study) -> bool:
    """Whether the importer builds the SV site table's coverage: an SV file, definitions, and a
    sample whose ``structural_variants`` cell names a defined panel."""
    if study.sv is None or study.definitions is None:
        return False
    return any(panel_of(study, s, 1) is not None for s in study.samples)


def sv_flag(study: Study) -> bool | None:
    """The site table's ``all_assessed`` (``None`` with no SV file, which has no site table)."""
    if study.sv is None:
        return None
    return study.definitions is not None and all(
        panel_of(study, s, 1) is not None for s in study.samples
    )


def covered_q(study: Study, sample: str, column: int, gene: str) -> V:
    """``covered`` of a gene for a sample (§6.5): TRUE iff its cell for the data type names a
    defined panel that lists the gene as written, else FALSE (two-valued)."""
    panel = panel_of(study, sample, column)
    return of(T if panel is not None and gene in panel else F)


def member_sample(study: Study, member: Member, sample: str, skip: Regime) -> V:
    kind, gene, terms = member
    if kind == "mutations":
        return mutations_q(study, sample, gene, terms, skip)
    if kind == "cna":
        return cna_q(study, sample, gene, terms)
    if kind == "mut_profiled":
        return covered_q(study, sample, 0, gene)
    if kind == "sv_profiled":
        return covered_q(study, sample, 1, gene)
    return sv_q(study, sample, gene)


def member_patient(study: Study, member: Member, patient: str, skip: Regime) -> V:
    """patient -> samples (the pack's patient coverage, ``parents: "all"``: closed, D457) -> rows,
    ``some``/``some``, ``assessed`` (the leaf's lift): a child UNKNOWN for ``NOT_COVERED`` alone is
    dropped (§6.5 step 3); TRUE if a kept child is, UNKNOWN with the kept UNKNOWNs' reasons if one
    is, UNKNOWN(NOT_COVERED) if none is kept, else FALSE (steps 4, 5)."""
    children = [member_sample(study, member, s, skip) for s in study.patients[patient]]
    kept = [v for v in children if not (v.t == U and v.r <= {"NOT_COVERED", "OUT_OF_SCOPE"})]
    if any(v.t == T for v in kept):
        return of(T)
    maybe = [v for v in kept if v.t == U]
    if maybe:
        return of(U, frozenset().union(*(v.r for v in maybe)))
    if not kept:
        return of(U, {"NOT_COVERED"})
    return of(F)


def refusal(study: Study, entries: list[tuple[str, frozenset[str]]], skip: Regime) -> str | None:
    """The leaf's refusal code, or ``None``: the grammar's first (an entry's ``CNA_PROFILED``,
    then a leaf that has held profiled and alteration terms by the end of an entry); then each
    member in order, mutations, then copy number, then fusion, then the profiled terms."""
    seen: set[str] = set()
    for _, terms in entries:
        if "CNA_PROFILED" in terms:
            return "onco.GENOMIC_CNA_PROFILED"
        seen |= terms
        if seen & set(PROFILED_TERMS) and seen - set(PROFILED_TERMS):
            return "onco.GENOMIC_MIXED_PROFILED"
    for kind, gene, terms in members(entries):
        if kind == "mutations":
            if study.maf_coverage:
                for term in sorted(terms):
                    if not any(portal_counts(term, c, gene, skip) for c in study.classes()):
                        return "onco.GENOMIC_EMPTY_CLASS"
            else:
                # each term but MUT is refused empty, MUT beside it or not (as the filter path)
                for term in sorted(terms - {"MUT"}):
                    if not any(listed(term, c, gene, skip) for c in candidates()):
                        return "onco.GENOMIC_EMPTY_CLASS"
                if "MUT" in terms and not skip.exact:
                    kept = {ascii_lower(v): v for v in (*skip.classes, "RNA", "Fusion")}
                    if gene == "TERT" and skip.tert:
                        kept.pop("5'flank", None)
                    letters = [sum(c.isascii() and c.isalpha() for c in v) for v in kept.values()]
                    if sum(2**n for n in letters) > 10_000:
                        return "onco.GENOMIC_TOO_LARGE"
        elif kind == "cna":
            if study.cna is None:
                return "onco.GENOMIC_NO_TABLE"
            if "HOMDEL" in terms and study.holds_half() and not study.asserted:
                return "onco.GENOMIC_CNA_UNASSERTED"
        elif kind == "mut_profiled":
            if not study.maf_coverage:
                return "onco.GENOMIC_NO_COVERAGE"
            if not mut_flag(study):
                return "onco.GENOMIC_NOT_ASSESSED"
        elif study.sv is None:
            return "onco.GENOMIC_NO_TABLE"
        elif kind == "sv_profiled":
            if not sv_coverage(study):
                return "onco.GENOMIC_NO_COVERAGE"
            if not sv_flag(study):
                return "onco.GENOMIC_NOT_ASSESSED"
    return None


# --- The cases ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Case:
    q: str
    entries: list[tuple[str, frozenset[str]]]
    skip: tuple[str, ...] | None = None
    studies: tuple[str, ...] = ()
    note: str = field(default="")


def case(q: str, *studies: str, skip: tuple[str, ...] | None = None) -> Case:
    """A case: ``q`` and its entries, written by hand below and checked against ``q``'s words
    by ``test_genomic_oracle`` (one gene, then its terms, per ``;``)."""
    entries: list[tuple[str, frozenset[str]]] = []
    for part in q.split(";"):
        gene, _, terms = part.partition(":")
        entries.append((gene.strip(), frozenset(t.upper() for t in terms.split())))
    return Case(q, entries, skip, studies)


MUTATIONS_ALL = ("a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k")
FILTERED = ("g", "h", "i", "j", "k")
"""The studies whose meta lists a filter (D456)."""
CASES: list[Case] = [
    case("TP53: MUT", *MUTATIONS_ALL),
    case("TP53: MISSENSE", *MUTATIONS_ALL),
    case("TP53: NONSENSE", *MUTATIONS_ALL),
    case("TP53: NONSTART", "a", "b", "c", "d", "f", *FILTERED),
    case("TP53: NONSTOP", "a", "b", "c", "d", *FILTERED),
    case("TP53: FRAMESHIFT", "a", "b", "c", "d", "f", *FILTERED),
    case("TP53: INFRAME", "a", "b", "c", "d", "f", *FILTERED),
    case("TP53: SPLICE", "a", "b", "c", "d", "f", *FILTERED),
    case("TP53: TRUNC", *MUTATIONS_ALL),
    case("TERT: MUT", "a", "b", "c", "d", "f", *FILTERED),
    case("TERT: TRUNC", "a", "b", "c", "d", "f", *FILTERED),
    case("TERT: PROMOTER", "a", "b", "c", "d", "f", *FILTERED),
    case("TERT: MISSENSE", "a", "c", "d", *FILTERED),
    case("KRAS: MUT", "a", "b", "c", "d", "f", *FILTERED),
    case("KRAS: PROMOTER", "a", "c", "k"),
    case("KRAS: TRUNC", "a", "c", "d", *FILTERED),
    case("PTEN: MUT", "a", "c", *FILTERED),
    case("EGFR: MUT", "a", "c", "d", *FILTERED),
    case("TP53: MISSENSE TRUNC", "a", "b", "c", "d", *FILTERED),
    case("TP53: MUT MISSENSE", "a", "c", "d", *FILTERED),
    case("TP53: MISSENSE; TERT: PROMOTER", "a", "b", "c", "d", *FILTERED),
    case("TP53: MUT", "a", "c", "d", "g", "k", skip=("Missense_Mutation",)),
    case("TP53: TRUNC", "a", "b", "c", "d", "g", "i", skip=()),
    case("TERT: MUT", "a", "b", "c", "i", "k", skip=("5'Flank", "silent")),
    case("TERT: TRUNC", "a", "c", "j", "k", skip=("5'FLANK",)),
    case("TERT: PROMOTER", "a", "c", "k", skip=("5'flank",)),
    case("TERT: PROMOTER", "a", "j", "k", skip=("Silent",)),
    case("TP53: MISSENSE", "a", "c", "g", "k", skip=("missense_mutation", "Silent")),
    case("TP53: MUT", "a", "c", "h", "k", skip=("Silent", "rna")),
    case("TP53: MUT", "b", "i", skip=("SILENT",)),
    case("CDKN2A: AMP", "a", "b", "c", "a_asserted"),
    case("CDKN2A: GAIN", "a", "b"),
    case("CDKN2A: HETLOSS", "a", "b", "a_asserted"),
    case("CDKN2A: HOMDEL", "a", "b", "a_asserted"),
    case("CDKN2A: HOMDEL AMP", "a", "a_asserted"),
    case("TP53: HOMDEL", "a", "b", "a_asserted"),
    case("ERBB2: AMP", "a", "c", "a_asserted"),
    case("ERBB2: AMP GAIN HETLOSS", "a"),
    case("PTEN: AMP", "a"),
    case("TP53: HETLOSS", "a", "b"),
    case("ALK: FUSION", "a", "b", "c", "d", "g"),
    case("ERBB2: AMP; ALK: FUSION", "g"),
    case("EML4: FUSION", "a", "c", "d"),
    case("KRAS: FUSION", "a", "d"),
    case("TP53: FUSION", "a"),
    case("TP53: MUT AMP FUSION", "a", "c", "a_asserted"),
    case("TP53: MUT HOMDEL", "a_asserted", "b"),
    case("TP53: MISSENSE; CDKN2A: HOMDEL; ALK: FUSION; TERT: PROMOTER", "a_asserted"),
    case("TP53: MISSENSE; TP53: AMP", "a", "c"),
    case("ERBB2: AMP; TP53: MUT", "a", "b"),
    case("TP53: MUT", "m", "n"),
    case("MLL2: MUT", "m"),
    case("ALK: FUSION", "m", "n"),
    case("TP53: MUT_PROFILED", "a", "b", "c", "d", "e", "f", "m", "n"),
    case("KRAS: MUT_PROFILED", "b", "m", "n"),
    case("EGFR: MUT_PROFILED", "b", "f", "m"),
    case("PTEN: MUT_PROFILED", "m"),
    case("MLL2: MUT_PROFILED", "m"),
    case("KMT2D: MUT_PROFILED", "m"),
    case("ALK: SV_PROFILED", "a", "b", "c", "m", "n"),
    case("EML4: SV_PROFILED", "m", "n"),
    case("TP53: MUT_PROFILED SV_PROFILED", "m", "n"),
    case("TP53: MUT_PROFILED; EGFR: MUT_PROFILED", "b", "m"),
    case("TP53: MUT_PROFILED; KRAS: SV_PROFILED", "m"),
    case("TP53: CNA_PROFILED", "a", "m"),
    case("TP53: MUT MUT_PROFILED", "a", "m"),
    case("TP53: MUT_PROFILED; TP53: AMP", "m"),
    case("ALK: FUSION SV_PROFILED", "m"),
    case("TP53: MUT_PROFILED; KRAS: CNA_PROFILED", "m"),
    case("TP53: MUT; KRAS: MUT_PROFILED", "m"),
    case("CDKN2A: HOMDEL", "r"),
    case("CDKN2A: AMP GAIN", "r"),
    case("TP53: HOMDEL", "r"),
    case("TP53: AMP", "r"),
    case("KRAS: AMP", "r"),
    case("EGFR: AMP; EGFR: HOMDEL", "r"),
    case("EGFR: HETLOSS GAIN", "r"),
    case("ERBB2: AMP", "r"),
    case("TP53: MUT AMP", "r"),
]


def cases(study: Study) -> Iterator[Case]:
    for found in CASES:
        if study.name in found.studies:
            yield found


def regime(study: Study, found: Case) -> Regime:
    """The case's skip regime: its ``skip`` where it writes one (in ASCII case, RNA always),
    else the study's filter (exact), else the loader's default."""
    if found.skip is not None:
        return Regime(found.skip)
    if study.filter is not None:
        return Regime(study.filter, exact=True)
    return DEFAULT


def answer(study: Study, found: Case, unit: str, uid: str) -> V:
    skip = regime(study, found)
    answers = [
        member_sample(study, m, uid, skip)
        if unit == "samples"
        else member_patient(study, m, uid, skip)
        for m in members(found.entries)
    ]
    return disj(*answers)


def refused(study: Study, found: Case) -> str | None:
    return refusal(study, found.entries, regime(study, found))


__all__ = [
    "CASES",
    "R_CNA_ROWS",
    "STUDIES",
    "Study",
    "answer",
    "cases",
    "covered_q",
    "kept_cna",
    "mut_flag",
    "refused",
    "render",
    "sv_flag",
]
