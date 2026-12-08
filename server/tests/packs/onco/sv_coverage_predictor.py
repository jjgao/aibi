"""The predictor of the SV site table's coverage (SPEC D454, M4.2b-2c-2): what a question over the
``structural_variant_sites`` rows answers, at the sample and the patient unit, before the coverage
(pack 0.12.0, D452: TRUE or UNKNOWN) and after it, written from SPEC §6.5 (steps 1, 4, 5 and 7),
§6.3's three-valued logic and the coverage's rule as D454 states it: a sample is assigned the
panel its gene panel matrix ``structural_variants`` cell names where that is a defined
``stable_id`` as written (never its ``mutations`` cell), the groups are the definitions' genes,
the scope column is the site's gene, and there is no row-kind filter.

This is not a test: pytest does not collect it, and it imports nothing of ``aibi`` (neither the
engine nor the pack, which ``test_sv_coverage_oracle`` holds by its AST), so that a mutant of the
pack's coverage (an assignment from the ``mutations`` cell, a groups table that drops a gene, a
filter from the rows, a site row dropped) cannot pass both sides. Its inputs are the fixture's
truth, written here as literals: each sample's two matrix cells (they differ for most samples),
the definitions, each event's two site symbols (with an Entrez id where the symbol is spelled as
no value, as the SV reader requires of an event that names a gene at one site only) and its
status, with the four spellings of no value, and the patients' samples. At the patients the pack's
patient coverage (``parents: "all"``, D457) closes every patient, before and after.
"""

import itertools
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

# --- The fixture's truth ----------------------------------------------------------------------

SOM, GERM = "SOMATIC", "GERMLINE"
Event = tuple[str, str, str]
"""An SV event: (Site1_Hugo_Symbol, Site2_Hugo_Symbol, SV_Status)."""

EVENTS: dict[str, list[Event]] = {
    "S1": [("EML4", "ALK", SOM)],
    "S2": [],
    "S3": [("", "ALK", SOM)],
    "S4": [("TP53", "TP53", GERM)],
    "S5": [],
    "S6": [("ALK", "NA", SOM)],
    "S7": [],
    "S8": [("Unknown", "EML4", "")],
    "S9": [("0", "ALK", "NA")],
    "S10": [("RET", "KIF5B", SOM)],
    "S11": [],
    "S12": [("EML4", "ALK", SOM)],
    "S13": [("ALK", "ALK", SOM), ("EML4", "RET", GERM)],
    "S14": [("BRAF", "", "Unknown")],
    "S15": [("ALK", "EML4", "0")],
    "S16": [],
}
NOT_IN_MATRIX = frozenset({"S12"})
"""Samples the gene panel matrix has no row for."""
MATRIX: dict[str, tuple[str, str]] = {
    "S1": ("P2", "P1"),
    "S2": ("P1", "P2"),
    "S3": ("NA", "P1"),
    "S4": ("P1", "NA"),
    "S5": ("P1", "WGS"),
    "S6": ("P2", "p1"),
    "S7": ("NA", "P9"),
    "S8": ("P2", "P1"),
    "S9": ("P1", "P1"),
    "S10": ("P1", "P2"),
    "S11": ("P2", "P1"),
    "S13": ("NA", "P1"),
    "S14": ("P1", "P2"),
    "S15": ("P1", "WXS/WGS"),
    "S16": ("P2", "P3"),
}
"""Each sample's (``mutations``, ``structural_variants``) cells: the two differ for every sample
but S9, and a sample is SV-assigned and MAF-``NA`` (S3, S13) or the reverse (S4); one sample per
D7 kind of the ``structural_variants`` cell (``NA``, ``WGS``, ``WXS/WGS``, ``p1``, ``P9``)."""
DEFINITIONS: dict[str, list[str]] = {
    "P1": ["ALK", "EML4", "TP53"],
    "P2": ["ALK", "RET"],
    "P3": ["BRAF"],
}
"""The definitions, each in a file of its own."""
PATIENT: dict[str, list[str]] = {
    "Q1": ["S1", "S2"],
    "Q2": ["S3"],
    "Q3": ["S4", "S5"],
    "Q4": ["S6", "S7"],
    "Q5": ["S8"],
    "Q6": ["S9", "S10"],
    "Q7": ["S11"],
    "Q8": ["S12", "S13"],
    "Q9": ["S14", "S15", "S16"],
}
NULL = frozenset({"", "NA", "Unknown", "0"})
"""The four spellings of no value of a site's symbol and of the status (D445, D452)."""
ENTREZ = {"ALK": "238", "EML4": "27436", "TP53": "7157", "RET": "5979", "KIF5B": "3799"}
ENTREZ |= {"BRAF": "673"}
"""Each symbol's Entrez id, written beside it; a site whose symbol is spelled as no value takes
EML4's id, an Entrez-only site, which the site table never reads as a gene (D452)."""
ENTREZ_ONLY = ENTREZ["EML4"]
NO_DEFINITION_WORDS = frozenset({"NA", "WGS", "WXS", "WXS/WGS"})

Row = tuple[str, int, str]
"""A site row: (gene, site, status)."""


def rows(sample: str) -> list[Row]:
    """A sample's site rows, two an event, site 1 then site 2 (D452)."""
    return [
        row
        for first, second, status in EVENTS[sample]
        for row in ((first, 1, status), (second, 2, status))
    ]


def assigned(sample: str) -> str | None:
    """A sample's SV panel: its ``structural_variants`` cell, where a defined panel as written."""
    cells = MATRIX.get(sample)
    if cells is None:
        return None
    cell = cells[1]
    if cell in NO_DEFINITION_WORDS or cell not in DEFINITIONS:
        return None
    return cell


# --- Answers ------------------------------------------------------------------------------------

T, F, U = "TRUE", "FALSE", "UNKNOWN"


@dataclass(frozen=True)
class V:
    """An answer: its truth, its reasons (UNKNOWN) and its flags."""

    t: str
    r: frozenset[str] = frozenset()
    f: frozenset[str] = frozenset()


def of(t: str, reasons: Any = (), flags: Any = ()) -> V:
    return V(t, frozenset(reasons), frozenset(flags))


def render(v: V) -> str:
    """An answer as text: ``TRUE``, ``FALSE`` or ``U(<reasons>)``, then ``+<flag>`` for each."""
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


def neg(x: V) -> V:
    return V({T: F, F: T, U: U}[x.t], x.r, x.f)


Clause = tuple[str, tuple[Any, ...], bool]
"""``(column, values, negate)`` on a site table column: ``gene``, ``sv_status`` or ``site``."""


def leaf(row: Row, clause: Clause) -> V:
    """A ``where`` leaf on a site row (§6.3): a gene or status spelled as no value is
    UNKNOWN(NO_INFORMATION); the site is an integer, never missing."""
    column, values, negate = clause
    gene, site, status = row
    cell: Any = {"gene": gene, "sv_status": status, "site": site}[column]
    if column != "site" and cell in NULL:
        return of(U, {"NO_INFORMATION"})
    return of(T if (cell in values) != negate else F)


def admitted_of(where: list[Clause]) -> set[str] | None:
    """The genes a ``where`` admits: the intersection of its non-negated gene leaves' values."""
    genes = [set(c[1]) for c in where if c[0] == "gene" and not c[2]]
    return set.intersection(*genes) if genes else None


def closed_sample(
    sample: str, after: bool, every: bool, admitted: set[str] | None
) -> tuple[bool, bool]:
    """Whether a sample's sites are closed for a question (§6.5 step 4), and whether a FALSE
    carries ``SCOPE_PARTIAL``: never before the coverage; after it, only where the sample is
    SV-assigned and its panel lists every admitted gene, or any gene where none is admitted or
    the quantifier is ``every``."""
    if not after:
        return False, False
    panel = assigned(sample)
    if panel is None:
        return False, False
    genes = set(DEFINITIONS[panel])
    if every or admitted is None:
        return bool(genes), True
    return admitted <= genes, False


def sample_q(where: list[Clause], quant: str, k: int, sample: str, after: bool) -> V:
    """An existence question at a sample (steps 1, 4, 5, 7): ``some`` (at least ``k`` rows) or
    ``every``; no filter, so every row is evidence of its own leaves."""
    found_rows = rows(sample)
    closed, partial = closed_sample(sample, after, quant == "every", admitted_of(where))
    reason = "NOT_COVERED" if after else "NO_INFORMATION"

    def holds(row: Row) -> V:
        return conj(*(leaf(row, c) for c in where)) if where else of(T)

    def unknown(reasons: set[str]) -> V:
        return of(U, reasons | ({reason} if not closed else set()))

    flags = {"SCOPE_PARTIAL"} if partial else set()
    if quant == "some":
        found = [holds(row) for row in found_rows]
        true = [v for v in found if v.t == T]
        maybe = [v for v in found if v.t == U]
        if len(true) >= k:
            return of(T)
        if len(true) + len(maybe) >= k:
            return unknown(set().union(*(v.r for v in maybe)))
        if closed:
            return of(F, flags=flags)
        return unknown(set())
    found = [holds(row) for row in found_rows]
    if any(v.t == F for v in found):
        return of(F)
    if not found_rows:
        return unknown({"NO_ROWS"})
    maybe = [v for v in found if v.t == U]
    if maybe:
        return unknown(set().union(*(v.r for v in maybe)))
    if closed:
        return of(T, flags=flags)
    return unknown(set())


DROP = {
    "strict": frozenset({"OUT_OF_SCOPE"}),
    "assessed": frozenset({"OUT_OF_SCOPE", "NOT_COVERED"}),
}
"""The reasons a lift drops a child for (§6.5 step 7)."""


def lifted(children: list[V], lift: str) -> tuple[list[V], list[V]]:
    kept = [c for c in children if not (c.t == U and c.r <= DROP[lift])]
    dropped = [c for c in children if c.t == U and c.r <= DROP[lift]]
    return kept, dropped


def flags_of(vs: list[V]) -> frozenset[str]:
    return frozenset().union(*(v.f for v in vs)) if vs else frozenset()


def patient_q(where: list[Clause], outer: str, lift: str, patient: str, after: bool) -> V:
    """patient -> samples (the pack's patient coverage, ``parents: "all"``, D457: every patient
    closed) -> sites, ``some`` inside; ``outer`` ``some`` or ``every``."""
    children = [sample_q(where, "some", 1, s, after) for s in PATIENT[patient]]
    kept, dropped = lifted(children, lift)
    true = [v for v in kept if v.t == T]
    false = [v for v in kept if v.t == F]
    maybe = [v for v in kept if v.t == U]

    def unknown(reasons: set[str]) -> V:
        return of(U, reasons, flags_of(maybe + dropped))

    if outer == "every":
        if false:
            return of(F, flags=flags_of(false))
        if not kept:
            return unknown({"NOT_COVERED"})
        if maybe:
            return unknown(set().union(*(v.r for v in maybe)))
        return of(T, flags=flags_of(kept + dropped))
    if true:
        return of(T, flags=flags_of(true))
    if maybe:
        return unknown(set().union(*(v.r for v in maybe)))
    if not kept:
        return unknown({"NOT_COVERED"})
    return of(F, flags=flags_of(kept + dropped))


def covered_sample(scope: list[str] | None, sample: str, after: bool) -> V:
    """``covered`` at a sample: TRUE where closed (``SCOPE_PARTIAL`` without a scope), else
    FALSE; UNKNOWN(NO_INFORMATION) before the coverage."""
    if not after:
        return of(U, {"NO_INFORMATION"})
    closed, partial = closed_sample(sample, after, False, set(scope) if scope else None)
    if closed:
        return of(T, flags={"SCOPE_PARTIAL"} if partial else set())
    return of(F)


def refused(where: list[Clause], every: bool, after: bool, scope: bool = False) -> str | None:
    """The refusal codes a question gets, comma-joined, or ``None``: after the coverage a gene
    leaf under ``every`` or negated is ``SCOPE_COLUMN_MENTION``; before it, a ``covered`` scope is
    ``UNKNOWN_SCOPE_COLUMN`` (there is no scope column)."""
    if not after:
        return "UNKNOWN_SCOPE_COLUMN" if scope else None
    genes = [c for c in where if c[0] == "gene"]
    if (every and genes) or any(c[2] for c in genes):
        return "SCOPE_COLUMN_MENTION"
    return None


# --- The grammar ---------------------------------------------------------------------------------

WHERES: list[list[Clause]] = [
    [],
    [("gene", ("ALK",), False)],
    [("gene", ("EML4",), False)],
    [("gene", ("TP53",), False)],
    [("gene", ("RET",), False)],
    [("gene", ("BRAF",), False)],
    [("gene", ("ALK", "EML4"), False)],
    [("gene", ("ALK", "GENEX"), False)],
    [("gene", ("GENEX",), False)],
    [("sv_status", (SOM,), False)],
    [("gene", ("ALK",), False), ("sv_status", (GERM,), False)],
    [("gene", ("ALK",), False), ("sv_status", (SOM,), True)],
    [("site", (2,), False), ("gene", ("ALK",), False)],
    [("gene", ("ALK",), True)],
]
SCOPES: list[list[str] | None] = [None, ["ALK"], ["ALK", "EML4"], ["BRAF"], ["GENEX"]]
TABLE = "structural_variant_sites"


def leaf_document(clause: Clause) -> dict[str, Any]:
    column, values, negate = clause
    found: dict[str, Any] = {"kind": "value", "column": f"{TABLE}.{column}", "values": list(values)}
    if negate:
        found["negate"] = True
    return found


def describe(where: list[Clause]) -> str:
    if not where:
        return "any row"
    return " & ".join(
        ("not " if c[2] else "") + c[0] + "=" + "|".join(str(v) for v in c[1]) for c in where
    )


@dataclass(frozen=True)
class Case:
    """A question at a unit, as a document clause, and what it answers: ``refused`` (codes) or
    ``answer(unit id)``; ``shape`` names it."""

    unit: str
    clause: dict[str, Any]
    after: bool
    shape: str
    refused: str | None
    answer: Callable[[str], V]


def cases(after: bool) -> Iterator[Case]:
    """Every case of the grammar, before (``after`` false) or after the coverage: at the sample
    unit every ``where`` x {some, ``min_count`` 2, every} x {plain, ``not``}; at the patient unit
    every ``where`` x {some, every} x lift x {plain, ``not``}, nested; ``covered`` with each
    scope at the sample unit."""
    for where, (quant, k), negated in itertools.product(
        WHERES, (("some", 1), ("some", 2), ("every", 1)), (False, True)
    ):
        exists: dict[str, Any] = {
            "kind": "exists",
            "table": TABLE,
            "where": [leaf_document(c) for c in where],
        }
        if quant == "every":
            exists["quantifier"] = "every"
        if k != 1:
            exists["min_count"] = k
        label = ("not " if negated else "") + f"exists[{quant} {k}]({describe(where)})"

        def answer(
            uid: str, where: list[Clause] = where, quant: str = quant, k: int = k, n: bool = negated
        ) -> V:
            found = sample_q(where, quant, k, uid, after)
            return neg(found) if n else found

        yield Case(
            "samples",
            {"not": exists} if negated else exists,
            after,
            label,
            refused(where, quant == "every", after),
            answer,
        )
    for where, outer, lift, negated in itertools.product(
        WHERES, ("some", "every"), ("strict", "assessed"), (False, True)
    ):
        nested = {"kind": "exists", "table": TABLE, "where": [leaf_document(c) for c in where]}
        exists = {"kind": "exists", "table": "samples", "where": [nested], "lift": lift}
        if outer != "some":
            exists["quantifier"] = outer
        label = ("not " if negated else "") + f"exists[{outer},some; {lift}]({describe(where)})"

        def panswer(
            uid: str,
            where: list[Clause] = where,
            outer: str = outer,
            lift: str = lift,
            n: bool = negated,
        ) -> V:
            found = patient_q(where, outer, lift, uid, after)
            return neg(found) if n else found

        yield Case(
            "patients",
            {"not": exists} if negated else exists,
            after,
            label,
            refused(where, False, after),
            panswer,
        )
    for scope, negated in itertools.product(SCOPES, (False, True)):
        covered: dict[str, Any] = {"kind": "covered", "table": TABLE}
        if scope:
            covered["scope"] = {"gene": list(scope)}
        label = ("not " if negated else "") + "covered" + (f"[{'|'.join(scope)}]" if scope else "")

        def sanswer(uid: str, scope: list[str] | None = scope, n: bool = negated) -> V:
            found = covered_sample(scope, uid, after)
            return neg(found) if n else found

        yield Case(
            "samples",
            {"not": covered} if negated else covered,
            after,
            label,
            refused([], False, after, bool(scope)),
            sanswer,
        )
