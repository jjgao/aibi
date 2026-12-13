"""The ``onco.genomic`` leaf's profiled terms and the ``all_assessed`` flags (SPEC D458, M4.3
slice 2c).

- the expansion: ``MUT_PROFILED`` and ``SV_PROFILED`` compile to ``covered`` over their tables,
  scoped by the pack's gene column, lifted ``assessed``, sorted in an ``any`` beside each other;
  the leaf's cohort has the id and the count of the hand-written ``covered`` at *k* None and 2 to
  5;
- the refusals' class test over every leaf shape and position of up to two entries of up to two
  terms (and a seeded sample of three entries): a bare ``PROFILED``, ``CNA_PROFILED`` and a leaf
  mixing profiled and alteration terms, each at the position an independent rule names, the
  rest held to the predictor; and every state of the fields a profiled term reads (the table, its
  coverage removed or not grouped by the gene, the flag absent, invalid or false, each with the
  coverage present and removed), each refusing only the term that reads it;
- the flags as the importer writes them: true with every sample assigned a defined panel, false
  for every left-out reason (``NA``, ``WGS``, ``WXS``, ``WXS/WGS``, a near id, an undefined id, a
  sample missing from the matrix) with a MAF row or an SV event of the sample present or absent,
  the other data type's flag unchanged; the SV flag the same with the site table's rows and
  without; a study with no definitions (flag false, no coverage) and one whose mutations coverage
  is withheld (flag true, no coverage);
- the gene axis: a previous symbol (``MLL2``, whose definitions write ``KMT2D``) and a typo are
  FALSE for every sample and patient, so the wild-type form is FALSE where the alteration is
  UNKNOWN;
- at the patients: TRUE if one sample is profiled, else FALSE, with the patient coverage; without
  it (removed in a session) UNKNOWN (``NO_INFORMATION``) for every patient, the samples unchanged
  (the plan's probe, D458);
- the validator, the extension schema and the summary's sentences.

The answers are held to the independent predictor by ``genomic/test_genomic_oracle`` (both units,
both of D449's paths); this module's checks are the default run's.
"""

import functools
import importlib
import importlib.util
import itertools
import json
import random
from collections.abc import Callable, Mapping
from dataclasses import replace
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from aibi.core.schema.document import PackLeaf
from aibi.core.schema.output import TextSegment
from aibi.core.schema.pack_api import PackRegistry, Refused

pytestmark = pytest.mark.usefixtures("leaf_state_guard")
"""D438's state guards around every test that calls the leaf (``conftest.leaf_state_guard``)."""

HERE = Path(__file__).resolve().parent
MODULE = "aibi.packs.onco.genomic"
FLAG = "all_assessed"
SPEC = Path(__file__).resolve().parents[4] / "SPEC.md"
MUT_COVERAGE = "cov:mutations.tumor_sample_barcode"
SV_COVERAGE = "cov:structural_variant_sites.sample_id"
SITES = "structural_variant_sites"


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def predictor() -> ModuleType:
    return _load("genomic_predictor_profiled", HERE / "genomic_predictor.py")


@functools.cache
def oracle() -> ModuleType:
    return _load("genomic_oracle_profiled", HERE / "genomic" / "test_genomic_oracle.py")


@pytest.fixture
def genomic() -> ModuleType:
    return importlib.import_module(MODULE)


def _publish(world: Any, registry: PackRegistry, dataset: str, study: Any) -> Any:
    directory = oracle().write(world, dataset, oracle().study_files(study))
    return world.store.load(world.publish(dataset, directory, registry, pack="onco").manifest)


@pytest.fixture
def released(world: Any, registry: PackRegistry) -> dict[str, Any]:
    """The predictor's ``m`` (both flags true), ``n`` (the mutations' flag false), ``a`` (both
    false), ``b`` (no SV file), ``c`` (no definitions) and ``e`` (the mutations coverage
    withheld, its flag true) imported."""
    p = predictor()
    return {name: _publish(world, registry, name, p.STUDIES[name]) for name in "mnabce"}


def _view(release: Any, edit: Callable[[dict[str, Any]], None] | None = None) -> Any:
    from pydantic import TypeAdapter

    from aibi.core.engine.resolve import PackView
    from aibi.core.schema.descriptors import Descriptor

    view = PackView.of(release)
    if edit is None:
        return view
    written = {k: d.model_dump(mode="json", by_alias=True) for k, d in view.descriptors.items()}
    edit(written)
    adapter: TypeAdapter[Any] = TypeAdapter(Descriptor)
    descriptors = {k: adapter.validate_python(d) for k, d in written.items()}
    return PackView(view.dataset, view.manifest, view.packs, descriptors)


def _compile(genomic: ModuleType, view: Any, q: str) -> Any:
    """The leaf's clause as JSON, or its refusal's (code, path, text)."""
    leaf = PackLeaf.model_validate({"kind": "onco.genomic", "q": q})
    try:
        (clause,) = genomic.GenomicLeaf().compile(leaf, view, "0.18.0")
    except Refused as refused:
        (refusal,) = refused.refusals
        said = "".join(s.text for s in refusal.message if isinstance(s, TextSegment))
        return (str(refusal.code), refusal.path, said)
    return clause.model_dump(mode="json", by_alias=True, exclude_defaults=True)


def test_homdel_compiles_where_a_half_is_only_in_an_ignored_row(
    world: Any, registry: PackRegistry, genomic: ModuleType
) -> None:
    """D460 with D455: a ``-1.5`` cell only in a row the importer ignores (its key a kept row's)
    lists no ``-1.5`` level, so ``HOMDEL`` compiles unasserted; the twin whose kept row holds it is
    refused until a curator asserts the value map."""
    corpus = _load("cna_corpus_profiled", HERE / "cna_corpus.py")
    found: dict[str, Any] = {}
    for name, rows in (
        ("ignored", [("TP53", "0", "-2", "NA"), ("tp53", "-1.5", "-1.5", "2")]),
        ("kept", [("TP53", "0", "-1.5", "NA"), ("tp53", "-1.5", "-1.5", "2")]),
    ):
        files = corpus.data(corpus.tsv([corpus.HEADER, *rows]))
        directory = oracle().write(world, name, files)
        release = world.store.load(world.publish(name, directory, registry, pack="onco").manifest)
        found[name] = _compile(genomic, _view(release), "TP53: HOMDEL")
    assert isinstance(found["ignored"], dict), found["ignored"]
    assert isinstance(found["kept"], tuple), found["kept"]


def _flag(release: Any, table: str) -> Any:
    (descriptor,) = [d for d in release.descriptors if d.id == table]
    return descriptor.extensions.get("onco", {}).get(FLAG, "absent")


def _answers(release: Any, clause: Any, unit: str, registry: PackRegistry) -> Any:
    """Each unit's rendered answer to ``clause``, by its id, or the refusal codes."""
    from aibi.core.engine.evaluate import evaluate

    found = oracle().resolved(release, clause, unit, registry)
    if isinstance(found, str):
        return found
    table = release.rows(unit)
    key = "sample_id" if unit == "samples" else "patient_id"
    return {
        str(table.cell(row, key).value): oracle().rendered(value)
        for row, value in enumerate(evaluate(found).values)
    }


def _leaf(q: str) -> dict[str, Any]:
    return {"kind": "onco.genomic", "q": q}


# --- The expansion --------------------------------------------------------------------------------


def test_the_profiled_terms_compile_to_covered(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """``MUT_PROFILED`` is a ``covered`` of the mutations scoped by ``hugo_symbol``, ``SV_PROFILED``
    one of the site table scoped by ``gene``, each lifted ``assessed``; several sort in an ``any``
    by their canonical bytes, whatever the order written; a term repeated is one clause."""
    view = _view(released["m"])
    mutations = {
        "kind": "covered",
        "table": "mutations",
        "scope": {"hugo_symbol": ["TP53"]},
        "lift": "assessed",
    }
    sites = {"kind": "covered", "table": SITES, "scope": {"gene": ["ALK"]}, "lift": "assessed"}
    assert _compile(genomic, view, "TP53: MUT_PROFILED") == mutations
    assert _compile(genomic, view, "ALK: sv_profiled") == sites
    one, other = (
        _compile(genomic, view, q)
        for q in ("TP53: MUT_PROFILED; ALK: SV_PROFILED", "ALK: SV_PROFILED; TP53: mut_profiled")
    )
    assert one == other
    assert sorted(one["any"], key=lambda m: m["table"]) == [mutations, sites]
    both = _compile(genomic, view, "ALK: MUT_PROFILED SV_PROFILED; ALK: MUT_PROFILED")
    assert sorted(m["table"] for m in both["any"]) == ["mutations", SITES]
    assert len(both["any"]) == 2


def test_a_profiled_leaf_is_its_covered_one_id_one_count(
    world: Any, registry: PackRegistry, released: dict[str, Any]
) -> None:
    """S:948 for ``covered``: the leaf's cohort has the id and the count of the hand-written
    expansion at the samples, at *k* None and 2 to 5, for each data type (the site table withheld
    under *k*, D452: ``covered`` reads only the assignment and the groups)."""
    from aibi.core.catalog.service import Catalog
    from aibi.core.catalog.tools import BY_NAME, call
    from aibi.core.engine.worker import Workers
    from aibi.core.schema.cohorts import CohortCounts
    from aibi.core.schema.limits import QueryLimits

    genomic = importlib.import_module(MODULE)
    view = _view(released["m"])

    def counted(clause: Any, k: int | None, unit: str) -> Any:
        catalog = Catalog(world.store, workers=Workers(QueryLimits()), floor=k, registry=registry)
        document = {"aibi": "1", "dataset": "m", "unit": unit, "cohorts": {"c": {"all": [clause]}}}
        found = call(catalog, BY_NAME["count_cohort"], json.dumps({"document": document}).encode())
        assert isinstance(found, CohortCounts), found
        (named,) = found.counts
        return named.count.model_dump(mode="json")

    seen: set[Any] = set()
    for q in ("TP53: MUT_PROFILED", "ALK: SV_PROFILED", "EGFR: MUT_PROFILED SV_PROFILED"):
        hand = _compile(genomic, view, q)
        for unit in ("samples", "patients"):
            for k in (None, 2, 3, 4, 5):
                leaf = counted(_leaf(q), k, unit)
                written = counted(hand, k, unit)
                apart = ("readback", "issuance")
                assert {key: v for key, v in leaf.items() if key not in apart} == {
                    key: v for key, v in written.items() if key not in apart
                }, (q, unit, k)
                told = {key: v for key, v in leaf.items() if key not in (*apart, "id")}
                seen.add(json.dumps(told, sort_keys=True))
    assert len(seen) > 1


# --- The refusals' class test ---------------------------------------------------------------------

POOL: tuple[str, ...] = (
    "MUT",
    "AMP",
    "FUSION",
    "MUT_PROFILED",
    "SV_PROFILED",
    "CNA_PROFILED",
    "PROFILED",
)
GENES: tuple[str, ...] = ("TP53", "ALK")


def _shape(entries: list[tuple[str, tuple[str, ...]]]) -> tuple[str, list[list[tuple[str, int]]]]:
    """``q`` written from ``entries`` and each entry's terms with their positions, counted from 1
    (independently of the pack's reader)."""
    q = ""
    placed: list[list[tuple[str, int]]] = []
    for index, (gene, terms) in enumerate(entries):
        if index:
            q += "; "
        q += f"{gene}: "
        found: list[tuple[str, int]] = []
        for at, term in enumerate(terms):
            if at:
                q += " "
            found.append((term, len(q) + 1))
            q += term
        placed.append(found)
    return q, placed


def _grammar(placed: list[list[tuple[str, int]]]) -> tuple[str, int] | None:
    """The grammar's refusal and its position (D458's rule, written again): a bare ``PROFILED``
    and ``CNA_PROFILED`` where they are read; else, at the end of each entry, the first term of
    the leaf so far whose kind (profiled or alteration) is not its first term's."""
    so_far: list[tuple[str, int]] = []
    for terms in placed:
        for term, at in terms:
            if term == "PROFILED":
                return "onco.GENOMIC_UNSUPPORTED", at
            if term == "CNA_PROFILED":
                return "onco.GENOMIC_CNA_PROFILED", at
        so_far += terms
        first = so_far[0][0].endswith("_PROFILED")
        for term, at in so_far:
            if term.endswith("_PROFILED") != first:
                return "onco.GENOMIC_MIXED_PROFILED", at
    return None


def _shapes() -> list[list[tuple[str, tuple[str, ...]]]]:
    """Every leaf of one or two entries of one or two terms (``POOL`` on ``GENES``), and a seeded
    sample of three entries."""
    entry_shapes: list[tuple[str, tuple[str, ...]]] = [
        (gene, terms)
        for gene in GENES
        for size in (1, 2)
        for terms in itertools.product(POOL, repeat=size)
    ]
    found = [[e] for e in entry_shapes]
    found += [[x, y] for x, y in itertools.product(entry_shapes, repeat=2)]
    rng = random.Random(458)
    found += [[rng.choice(entry_shapes) for _ in range(3)] for _ in range(1_500)]
    return found


def test_every_leaf_shape_is_refused_where_the_rule_says(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """Over every leaf shape and position: the grammar's refusals (a bare ``PROFILED``,
    ``CNA_PROFILED``, a mix) at the position the independent rule names, never a refusal it does
    not; every other leaf answers or is refused as the predictor says on ``m`` (where a profiled
    term answers and a copy-number term has no table)."""
    p = predictor()
    view = _view(released["m"])
    study = p.STUDIES["m"]
    counts: dict[str, int] = {}
    for entries in _shapes():
        q, placed = _shape(entries)
        found = _compile(genomic, view, q)
        code = found[0] if isinstance(found, tuple) else None
        want = _grammar(placed)
        if want is not None:
            assert code == want[0], (q, found)
            assert f"(at character {want[1]} of q)" in found[2], (q, found)
        else:
            case = p.case(q, "m")
            assert code == p.refused(study, case), (q, found)
        counts[str(code)] = counts.get(str(code), 0) + 1
    assert {
        "None",
        "onco.GENOMIC_UNSUPPORTED",
        "onco.GENOMIC_CNA_PROFILED",
        "onco.GENOMIC_MIXED_PROFILED",
        "onco.GENOMIC_NO_TABLE",
    } <= set(counts), counts


def _set_flag(table: str, value: Any) -> Callable[[dict[str, Any]], None]:
    """``table``'s flag written as ``value``, or removed (``"absent"``), as a session could."""

    def edit(written: dict[str, Any]) -> None:
        members = written[table].setdefault("extensions", {}).setdefault("onco", {})
        if value == "absent":
            members.pop(FLAG, None)
            written[table]["curation"].pop(f"/extensions/onco/{FLAG}", None)
        else:
            members[FLAG] = value

    return edit


def _drop(*keys: str) -> Callable[[dict[str, Any]], None]:
    def edit(written: dict[str, Any]) -> None:
        prefixes = tuple(f"{key}." for key in keys)
        for key in [k for k in written if k in keys or k.startswith(prefixes)]:
            written.pop(key)

    return edit


def _ungrouped(coverage: str) -> Callable[[dict[str, Any]], None]:
    def edit(written: dict[str, Any]) -> None:
        written[coverage]["fields"]["parents"] = "all"

    return edit


def _rescoped(coverage: str, column: str) -> Callable[[dict[str, Any]], None]:
    def edit(written: dict[str, Any]) -> None:
        written[coverage]["fields"]["parents"]["groups"]["scope_columns"] = {"gene": column}

    return edit


def _both(*edits: Callable[[dict[str, Any]], None]) -> Callable[[dict[str, Any]], None]:
    def edit(written: dict[str, Any]) -> None:
        for each in edits:
            each(written)

    return edit


TABLE_OF = {"MUT_PROFILED": ("mutations", MUT_COVERAGE), "SV_PROFILED": (SITES, SV_COVERAGE)}


def _states(table: str, coverage: str) -> dict[str, tuple[Callable[[dict[str, Any]], None], str]]:
    """Every state of the fields a profiled term over ``table`` reads, and the code it gives (the
    order: the table, the coverage, its grouping, the flag absent or invalid, the flag false; so a
    coverage not grouped by the gene with the flag absent, invalid or false is ``NO_CLASSES``)."""
    found: dict[str, tuple[Callable[[dict[str, Any]], None], str]] = {
        "as imported": (lambda written: None, "answered"),
        "flag false": (_set_flag(table, False), "onco.GENOMIC_NOT_ASSESSED"),
        "flag absent": (_set_flag(table, "absent"), "onco.GENOMIC_ASSESSED_UNKNOWN"),
        "no table": (_drop(table), "onco.GENOMIC_NO_TABLE"),
        "coverage not grouped": (_ungrouped(coverage), "onco.GENOMIC_NO_CLASSES"),
        "coverage grouped by another column": (
            _rescoped(coverage, "sample_id" if table == SITES else "tumor_sample_barcode"),
            "onco.GENOMIC_NO_CLASSES",
        ),
    }
    for invalid in ("true", 1, 0, [], {}, ""):
        found[f"flag {invalid!r}"] = (_set_flag(table, invalid), "onco.GENOMIC_ASSESSED_UNKNOWN")
    for flag in (True, False, "absent", "true"):
        found[f"no coverage, flag {flag!r}"] = (
            _both(_drop(coverage), _set_flag(table, flag)),
            "onco.GENOMIC_NO_COVERAGE",
        )
    other = "sample_id" if table == SITES else "tumor_sample_barcode"
    for flag in (False, "absent", "true"):
        # The grouping is checked before the flag: no class to name, whatever the flag.
        found[f"coverage not grouped, flag {flag!r}"] = (
            _both(_ungrouped(coverage), _set_flag(table, flag)),
            "onco.GENOMIC_NO_CLASSES",
        )
        found[f"coverage grouped by another column, flag {flag!r}"] = (
            _both(_rescoped(coverage, other), _set_flag(table, flag)),
            "onco.GENOMIC_NO_CLASSES",
        )
    return found


def test_every_state_of_what_a_profiled_term_reads(
    genomic: ModuleType, released: dict[str, Any]
) -> None:
    """Each profiled term under every state of the fields it reads (``_states``) gives the state's
    code at ``/q``; the other profiled term and the alteration terms over the same tables answer
    as on the release as imported, and under a state of the flag every alteration term answers too
    (rule A: only the terms that read a member are refused)."""
    m = released["m"]
    plain = _view(m)
    others = ("TP53: MUT", "ALK: FUSION")
    for term, (table, coverage) in TABLE_OF.items():
        other = next(t for t in TABLE_OF if t != term)
        for name, (edit, want) in _states(table, coverage).items():
            view = _view(m, edit)
            found = _compile(genomic, view, f"ALK: {term}")
            code = found[0] if isinstance(found, tuple) else "answered"
            assert code == want, (term, name, found)
            if isinstance(found, tuple):
                assert found[1] == "/q"
                if want != "onco.GENOMIC_NO_CLASSES":
                    assert term in found[2], (term, name, found)
            assert _compile(genomic, view, f"ALK: {other}") == _compile(
                genomic, plain, f"ALK: {other}"
            ), (term, name)
            if name.startswith("flag"):
                for q in others:
                    assert isinstance(_compile(genomic, view, q), dict), (term, name, q)


ABSENT_TEXT = (
    "The release does not say whether every sample of the study was assessed for its mutations: "
    "its mutations table has no all_assessed member the pack writes (imported before pack 0.17.0, "
    "or removed in a session), so MUT_PROFILED cannot be answered: re-import with the pack that "
    "writes it, or, after a removal in a session, re-add the member"
)


def test_the_refusals_name_why(genomic: ModuleType, released: dict[str, Any]) -> None:
    """Each refusal's text says why and names its remedy; none echoes ``q`` but the term."""
    m = released["m"]
    absent = _compile(genomic, _view(m, _set_flag("mutations", "absent")), "TP53: MUT_PROFILED")
    assert absent == ("onco.GENOMIC_ASSESSED_UNKNOWN", "/q", ABSENT_TEXT)
    sites = _compile(genomic, _view(m, _set_flag(SITES, "absent")), "TP53: SV_PROFILED")
    assert "assessed for its structural variants" in sites[2]
    assert "structural_variant_sites table has no all_assessed member" in sites[2]
    false = _compile(genomic, _view(m, _set_flag(SITES, False)), "ZQGENE: SV_PROFILED")
    assert false[0] == "onco.GENOMIC_NOT_ASSESSED"
    assert "all_assessed member is false" in false[2]
    assert "ZQGENE" not in false[2]
    for q, code, words in (
        ("TP53: PROFILED", "onco.GENOMIC_UNSUPPORTED", "MUT_PROFILED or SV_PROFILED"),
        ("TP53: CNA_PROFILED", "onco.GENOMIC_CNA_PROFILED", "NA pattern"),
        ("TP53: MUT_PROFILED AMP", "onco.GENOMIC_MIXED_PROFILED", "all of a profiled leaf"),
    ):
        found = _compile(genomic, _view(m), q)
        assert found[:2] == (code, "/q"), found
        assert words in found[2], found
    no_coverage = _compile(genomic, _view(released["c"]), "TP53: MUT_PROFILED")
    assert no_coverage[0] == "onco.GENOMIC_NO_COVERAGE"
    assert "no gene panel definitions" in no_coverage[2]


def test_the_no_coverage_text_names_the_causes_of_its_table(
    genomic: ModuleType, world: Any, registry: PackRegistry, released: dict[str, Any]
) -> None:
    """``GENOMIC_NO_COVERAGE``'s text lists the causes that hold of the term's table (D458): the
    mutations' include a coverage the importer withheld; the site table's do not, and name a
    matrix with no ``structural_variants`` column and one with no sample assigned a defined panel
    (every cell ``NA``, which imports without the coverage and with the flag false)."""
    mutations = _compile(genomic, _view(released["e"]), "TP53: MUT_PROFILED")
    assert mutations == (
        "onco.GENOMIC_NO_COVERAGE",
        "/q",
        "The release declares no coverage of the study's mutations (no gene panel definitions, a "
        "mutations coverage the importer withheld, a matrix with no column for the data type, or "
        "a coverage removed in a session), so MUT_PROFILED cannot be answered",
    )
    p = predictor()
    m = p.STUDIES["m"]
    every_cell_na = replace(m, matrix={s: (cells[0], "NA") for s, cells in m.matrix.items()})
    release = _publish(world, registry, "all_na", every_cell_na)
    assert SV_COVERAGE not in _ids(release)
    assert _flag(release, SITES) is False
    sites = _compile(genomic, _view(release), "ALK: SV_PROFILED")
    assert sites == (
        "onco.GENOMIC_NO_COVERAGE",
        "/q",
        "The release declares no coverage of the study's structural_variant_sites (no gene panel "
        "definitions, a matrix with no structural_variants column, no sample assigned a defined "
        "panel for it, or a coverage removed in a session), so SV_PROFILED cannot be answered",
    )


def test_the_flag_and_the_coverage_are_separate_fields(released: dict[str, Any]) -> None:
    """As imported: ``m`` both flags true; ``n`` the mutations' false, the SV flag true; ``a``
    both false; ``b`` (no SV file) the mutations' true and no site table; ``c`` (no definitions)
    both false and no coverage; ``e`` (its filter withheld) the mutations' true and no coverage,
    so ``MUT_PROFILED`` is refused for no coverage."""
    found = {
        name: (_flag(r, "mutations"), _flag(r, SITES) if SITES in _ids(r) else None)
        for name, r in released.items()
    }
    assert found == {
        "m": (True, True),
        "n": (False, True),
        "a": (False, False),
        "b": (True, None),
        "c": (False, False),
        "e": (True, None),
    }
    assert MUT_COVERAGE not in _ids(released["e"])
    assert MUT_COVERAGE not in _ids(released["c"])
    assert SV_COVERAGE not in _ids(released["c"])
    genomic = importlib.import_module(MODULE)
    for name in ("c", "e"):
        assert _compile(genomic, _view(released[name]), "TP53: MUT_PROFILED")[0] == (
            "onco.GENOMIC_NO_COVERAGE"
        )


def _ids(release: Any) -> set[str]:
    return {d.id for d in release.descriptors}


# --- The flags as the importer writes them --------------------------------------------------------

REASONS: Mapping[str, str | None] = {
    "NA": "NA",
    "WGS": "WGS",
    "WXS": "WXS",
    "WXS/WGS": "WXS/WGS",
    "near": "p2",
    "undefined": "P9",
    "missing from the matrix": None,
}
"""Every reason a sample is left out of a data type's assignment, as its matrix cell (``None``:
the sample has no row of the matrix)."""


def test_every_left_out_reason_makes_the_flag_false(
    genomic: ModuleType, world: Any, registry: PackRegistry
) -> None:
    """For every left-out reason, in either column, with the sample's MAF row (or SV event)
    present or absent: the column's flag is false and its profiled term refused
    ``GENOMIC_NOT_ASSESSED``; the other column's flag stays true and its term answers (but where
    the sample is missing from the matrix, which leaves it out of both). The flag never reads a
    row: present or absent, the release says the same."""
    p = predictor()
    m = p.STUDIES["m"]
    sample = "S4"
    seen: dict[tuple[str, int], set[str]] = {}
    for (reason, cell), column, present in itertools.product(REASONS.items(), (0, 1), (1, 0)):
        if cell is None and column == 1:
            continue
        matrix = dict(m.matrix)
        if cell is None:
            matrix.pop(sample)
        else:
            pair = list(matrix[sample])
            pair[column] = cell
            matrix[sample] = (pair[0], pair[1])
        rows = dict(m.rows) | {
            sample: [("TP53", "Missense_Mutation", "Somatic")] if present else []
        }
        sv = dict(m.sv or {}) | {sample: [("ALK", "EML4", "SOMATIC")] if present else []}
        study = replace(m, matrix=matrix, rows=rows, sv=sv)
        name = f"r{len(seen)}_{column}_{present}"
        release = _publish(world, registry, name, study)
        flags = (_flag(release, "mutations"), _flag(release, SITES))
        want = [True, True]
        want[column] = False
        if cell is None:
            want = [False, False]
        assert flags == tuple(want), (reason, column, present, flags)
        assert (p.mut_flag(study), p.sv_flag(study)) == flags
        view = _view(release)
        for index, term in enumerate(("TP53: MUT_PROFILED", "ALK: SV_PROFILED")):
            found = _compile(genomic, view, term)
            if want[index]:
                assert isinstance(found, dict), (reason, term, found)
            else:
                assert found[0] == "onco.GENOMIC_NOT_ASSESSED", (reason, term, found)
        described = json.dumps(
            [
                d.model_dump(mode="json")["extensions"]
                for d in release.descriptors
                if d.id in ("mutations", SITES)
            ],
            sort_keys=True,
        )
        seen.setdefault((reason, column), set()).add(described)
    assert all(len(v) == 1 for v in seen.values()), seen
    assert len(seen) == 13


ASSIGNMENTS = {"mutations": "mutation_assignment", SITES: "structural_variant_assignment"}


def _served(world: Any, registry: PackRegistry, dataset: str, k: int | None) -> Any:
    """``describe_dataset`` at floor ``k``: each table's served row count and, for the two flagged
    tables, the flag as served (the descriptor in the response)."""
    from aibi.core.catalog.service import Catalog
    from aibi.core.schema.catalog import DescribeDataset

    catalog = Catalog(world.store, floor=k, registry=registry)
    described = catalog.describe_dataset(DescribeDataset.model_validate({"dataset": dataset}))
    counts = {t.id: t.rows.count for t in described.tables}
    flags = {
        t.id: t.model_dump(mode="json")["descriptor"]["extensions"]["onco"][FLAG]
        for t in described.tables
        if t.id in ASSIGNMENTS
    }
    return counts, flags


def test_the_flag_is_the_comparison_of_the_true_counts_and_a_served_bit_where_they_hide(
    world: Any, registry: PackRegistry, released: dict[str, Any]
) -> None:
    """D458, D451: the matrix is a subset of the sample file and a row a sample, so a data type's
    flag is true iff its assignment table has as many rows as the sample table. Over *k* None and
    2 to 8 (the worlds have six samples), in the worlds of ``m`` (both true), ``n`` (the mutations'
    false) and ``m`` with one ``structural_variants`` cell ``NA`` (the SV flag false): the flag is
    always served and always the comparison of the true counts; where neither count is hidden it
    adds nothing to them, and where the sample table has 1 to *k* - 1 rows (*k* 7 and 8: the sample
    and the assignment counts are ``null``) it is a bit beyond the served counts, a stated gap of
    D451's residual."""
    p = predictor()
    m = p.STUDIES["m"]
    sv_left = _publish(
        world, registry, "sv_left", replace(m, matrix=m.matrix | {"S2": ("P2", "NA")})
    )
    worlds = {"m": released["m"], "n": released["n"], "sv_left": sv_left}
    seen: set[tuple[bool, bool]] = set()
    hidden_in: set[str] = set()
    for name, release in worlds.items():
        assert len(release.rows("samples")) == 6
        for k in (None, *range(2, 9)):
            counts, flags = _served(world, registry, name, k)
            for table, assignment in ASSIGNMENTS.items():
                want = len(release.rows(assignment)) == len(release.rows("samples"))
                assert _flag(release, table) is want, (name, table)
                assert flags[table] is want, (name, k, table, flags)
                hidden = counts["samples"] is None
                if hidden:
                    # D271 hides 1 to k - 1 rows: the sample table, and so the assignment.
                    assert k is not None, (name, k, counts)
                    assert k > 6, (name, k, counts)
                    assert counts[assignment] is None, (name, k, counts)
                    hidden_in.add(name)
                elif counts[assignment] is None:
                    # Only the assignment is hidden (fewer rows than the served 6 and than k):
                    # the flag is false, which the served counts already imply.
                    assert counts["samples"] == 6, (name, k, counts)
                    assert not want, (name, k, counts)
                else:
                    assert counts["samples"] == 6, (name, k, counts)
                    assert want is (counts[assignment] == counts["samples"]), (name, k, counts)
                seen.add((want, hidden))
    assert seen == {(True, True), (True, False), (False, True), (False, False)}
    assert hidden_in == {"m", "n", "sv_left"}


@pytest.mark.parametrize(
    "withheld", ["samples", "mutation_assignment", "structural_variant_assignment"]
)
def test_an_operator_withheld_sample_or_assignment_table_is_pinned_by_the_flag(
    world: Any, registry: PackRegistry, released: dict[str, Any], withheld: str
) -> None:
    """D458, D451's residual: an operator sets ``withhold_under_k`` on the sample table or on an
    assignment table. Under *k* 3 that table's count is ``null``, the other's is served, and the
    flag (``m``: true; the SV flag of ``sv_left``: false) is served: with the other count served,
    it says whether the withheld count equals it: a true flag pins the count, a false one bounds it
    (D451 lists it)."""
    p = predictor()
    m = p.STUDIES["m"]
    _publish(world, registry, "sv_left", replace(m, matrix=m.matrix | {"S2": ("P2", "NA")}))
    seen: set[bool] = set()
    for dataset in ("m", "n", "sv_left"):
        world.curate(
            dataset,
            registry,
            {
                "op": "set",
                "descriptor": withheld,
                "pointer": "/fields/withhold_under_k",
                "value": True,
            },
        )
        latest = world.store.latest(dataset)
        release = world.store.load(latest.manifest)
        counts, flags = _served(world, registry, dataset, 3)
        assert counts[withheld] is None, (dataset, counts)
        for table, assignment in ASSIGNMENTS.items():
            if withheld not in ("samples", assignment):
                continue
            other = assignment if withheld == "samples" else "samples"
            assert counts[other] is not None, (dataset, counts)
            true = len(release.rows(withheld))
            assert flags[table] is (true == counts[other]), (dataset, withheld, table, counts)
            seen.add(flags[table])
    assert seen == {True, False}, (withheld, seen)


@pytest.mark.parametrize("withheld", ["mutations", "mutation_groups", "structural_variant_groups"])
def test_withholding_a_measurement_or_groups_table_leaves_the_flag_and_the_counts_alone(
    world: Any, registry: PackRegistry, released: dict[str, Any], withheld: str
) -> None:
    """The harmless withholds (D458): the flag is no function of these tables' rows, so the flag
    and the sample and assignment counts are what they are without the operator's edit."""
    before = _served(world, registry, "m", 3)
    world.curate(
        "m",
        registry,
        {"op": "set", "descriptor": withheld, "pointer": "/fields/withhold_under_k", "value": True},
    )
    counts, flags = _served(world, registry, "m", 3)
    assert counts[withheld] is None
    assert flags == before[1] == {"mutations": True, SITES: True}
    for table in ("samples", *ASSIGNMENTS.values()):
        assert counts[table] == before[0][table] == 6


def test_d451_lists_the_flags_under_their_two_conditions() -> None:
    """D451's residual list names the ``all_assessed`` flags where the sample table has 1 to *k* - 1
    rows and where an operator withholds the sample table or an assignment table, and D458 and the
    changelog say the same (a removed sentence fails here)."""
    text = SPEC.read_text(encoding="utf-8")
    lines = text.splitlines()
    (d451,) = [line for line in lines if line.startswith("| D451 |")]
    (d458,) = [line for line in lines if line.startswith("| D458 |")]
    (log,) = [line for line in lines if line.startswith("- **v0.8.123**")]
    listed = (
        "The oncology pack's `all_assessed` flags (pack 0.17.0, D458) are in this list under "
        "exactly two conditions"
    )
    assert listed in d451
    for row in (d451, d458, log):
        assert "1 to *k* \u2212 1 rows" in row
        assert "withholds the sample table or an assignment table" in row or (
            "`withhold_under_k` on `samples` or on an assignment table" in row
        )
    harmless = "withholding `mutations`, a groups table, the site table or `gene_panel_matrix`"
    assert harmless in d451
    assert "the flag's source, is harmless" in d451
    # D458's Disclosure: the three conditions, each in its own words.
    for phrase in (
        "the flag is a served bit under *k* in two stated cases, and adds nothing elsewhere",
        "(1) where the sample table has 1 to *k* \u2212 1 rows",
        "and (2) wherever an operator sets `withhold_under_k` on `samples` or on an assignment "
        "table (`mutation_assignment`, `structural_variant_assignment`)",
        "Withholding `mutations`, a groups table, the site table or `gene_panel_matrix`, the "
        "flag's source, is harmless (the flag is not derived from their rows)",
    ):
        assert phrase in d458, phrase
    assert "D451's residual list names the flags under exactly those conditions" in log
    assert "the D451 list is unchanged" not in text
    # No row that names the flag says it adds nothing under every k.
    named = [line for line in lines if "all_assessed" in line]
    assert {d451, d458, log} <= set(named)
    for row in named:
        for barred in (
            "adds no information under any",
            "no information under any",
            "no new bit",
            "no new served bit",
            "served exactly under every *k*",
        ):
            assert barred not in row, barred


def test_the_sv_flag_is_the_same_with_and_without_site_rows(
    genomic: ModuleType, world: Any, registry: PackRegistry
) -> None:
    """The SV flag comes from the matrix and the sample file, never from the site table's rows
    (D451's pack duty, D452): ``m`` with its events and with an SV file of none (no site row) has
    the same flag, true, and ``n``-like ``m`` with one ``structural_variants`` cell ``NA`` the same
    flag, false, either way; ``SV_PROFILED`` answers alike."""
    p = predictor()
    m = p.STUDIES["m"]
    unassigned = replace(m, matrix=m.matrix | {"S2": ("P2", "NA")})
    for base, want in ((m, True), (unassigned, False)):
        answers: list[Any] = []
        for events in (m.sv, {}):
            study = replace(base, sv=events)
            name = f"sv{int(want)}{len(events or {})}"
            release = _publish(world, registry, name, study)
            (sites,) = [d for d in release.descriptors if d.id == SITES]
            assert (len(release.rows(SITES)) == 0) == (not events), name
            assert _flag(release, SITES) is want
            assert p.sv_flag(study) is want
            answers.append(_compile(genomic, _view(release), "ALK: SV_PROFILED"))
            assert sites.extensions["onco"][FLAG] is want
        assert answers[0] == answers[1]


# --- The gene axis and the patients ---------------------------------------------------------------


def test_a_previous_symbol_or_a_typo_is_false_everywhere(
    world: Any, registry: PackRegistry, released: dict[str, Any]
) -> None:
    """The definitions spell the gene (D448): ``MLL2``, which the MAF writes where the definitions
    write ``KMT2D`` (#177), and the typo ``TP53X`` are FALSE for every sample and patient; so the
    wild-type form, ``all`` of ``MLL2: MUT_PROFILED`` and ``not MLL2: MUT``, is FALSE everywhere,
    where the alteration is UNKNOWN (``NOT_COVERED``) on the samples it has no row of; the
    definitions' own spelling, ``KMT2D``, is TRUE on the panel that lists it."""
    m = released["m"]
    for unit in ("samples", "patients"):
        for gene in ("MLL2", "TP53X"):
            found = _answers(m, _leaf(f"{gene}: MUT_PROFILED"), unit, registry)
            assert set(found.values()) == {"FALSE"}, (gene, unit, found)
            wild = {"all": [_leaf(f"{gene}: MUT_PROFILED"), {"not": _leaf(f"{gene}: MUT")}]}
            assert set(_answers(m, wild, unit, registry).values()) == {"FALSE"}, (gene, unit)
    samples = _answers(m, _leaf("MLL2: MUT"), "samples", registry)
    assert samples == {
        "S1": "U(NOT_COVERED)",
        "S2": "TRUE",
        "S3": "TRUE",
        "S4": "U(NOT_COVERED)",
        "S5": "U(NOT_COVERED)",
        "S6": "U(NOT_COVERED)",
    }
    kmt2d = _answers(m, _leaf("KMT2D: MUT_PROFILED"), "samples", registry)
    assert kmt2d == {
        "S1": "TRUE",
        "S2": "FALSE",
        "S3": "TRUE",
        "S4": "FALSE",
        "S5": "FALSE",
        "S6": "TRUE",
    }
    wild = {"all": [_leaf("KMT2D: MUT_PROFILED"), {"not": _leaf("KMT2D: MUT")}]}
    assert _answers(m, wild, "samples", registry) == kmt2d


def test_at_the_patients_one_profiled_sample_is_enough(
    world: Any, registry: PackRegistry, released: dict[str, Any]
) -> None:
    """With the patient coverage a patient is TRUE if one of its samples is profiled for the gene,
    else FALSE (``m``'s Q1 has samples on P1 and P2, Q3 on P2 and P1); without it (removed in a
    session) every patient is UNKNOWN (``NO_INFORMATION``), the samples' answers unchanged: the
    plan's probe (D458), neither a wrong TRUE nor a wrong FALSE."""
    m = released["m"]
    tp53 = _leaf("TP53: MUT_PROFILED")
    egfr = _leaf("EGFR: MUT_PROFILED")
    assert _answers(m, tp53, "patients", registry) == {
        "Q1": "TRUE",
        "Q2": "TRUE",
        "Q3": "FALSE",
        "Q4": "TRUE",
    }
    assert _answers(m, egfr, "patients", registry) == {
        "Q1": "TRUE",
        "Q2": "FALSE",
        "Q3": "TRUE",
        "Q4": "FALSE",
    }
    samples = {q: _answers(m, _leaf(q), "samples", registry) for q in ("TP53: MUT_PROFILED",)}
    world.curate("m", registry, {"op": "remove_descriptor", "descriptor": "cov:samples.patient_id"})
    latest = world.store.latest("m")
    assert latest is not None
    without = world.store.load(latest.manifest)
    assert "cov:samples.patient_id" not in _ids(without)
    for leaf in (tp53, egfr, _leaf("ALK: SV_PROFILED"), _leaf("PTEN: MUT_PROFILED")):
        found = _answers(without, leaf, "patients", registry)
        assert set(found.values()) == {"U(NO_INFORMATION)"}, (leaf, found)
    for q, want in samples.items():
        assert _answers(without, _leaf(q), "samples", registry) == want


# --- The validator, the schema and the summary ----------------------------------------------------


def test_the_validator_holds_the_flags_to_their_tables(released: dict[str, Any]) -> None:
    """A flag on any table but ``mutations`` and ``structural_variant_sites``, or a value that is
    not a boolean on either, is ``onco.ASSESSED_MEMBER`` at its pointer; the release as imported
    passes."""
    from aibi.packs.onco.validators import OncoValidator

    validator = OncoValidator()
    m = released["m"]
    assert validator.validate_descriptors(_view(m)) == []
    for table in ("mutations", SITES):
        for value in ("true", 1, 0, [], {}, ""):
            refusals = validator.validate_descriptors(_view(m, _set_flag(table, value)))
            assert [(str(r.code), r.path) for r in refusals] == [
                ("onco.ASSESSED_MEMBER", f"/{table}/extensions/onco/{FLAG}")
            ], (table, value)
            said = "".join(s.text for s in refusals[0].message if isinstance(s, TextSegment))
            assert said == "The all_assessed member is not one the pack writes: true or false"
    for table in ("samples", "patients", "cna_calls", "dataset", "mutations.hugo_symbol"):
        if table not in _view(m).descriptors:
            continue

        def elsewhere(written: dict[str, Any], table: str = table) -> None:
            written[table].setdefault("extensions", {}).setdefault("onco", {})[FLAG] = True
            entry = written["mutations"]["curation"][f"/extensions/onco/{FLAG}"]
            written[table]["curation"][f"/extensions/onco/{FLAG}"] = entry

        refusals = validator.validate_descriptors(_view(m, elsewhere))
        pointer = f"/{table}/extensions/onco/{FLAG}"
        assert [(str(r.code), r.path) for r in refusals] == [("onco.ASSESSED_MEMBER", pointer)]
        said = "".join(s.text for s in refusals[0].message if isinstance(s, TextSegment))
        assert said == (
            "The all_assessed member belongs to the mutations and structural_variant_sites "
            "tables alone"
        )


def test_the_extension_schema_takes_a_boolean() -> None:
    from aibi.packs.onco.schemas import TABLE

    found = json.loads(json.dumps(dict(TABLE)))["properties"][FLAG]
    assert found == {"type": "boolean"}


def test_the_summary_names_the_profiled_rules(genomic: ModuleType) -> None:
    """The summary says what a profiled term is, when it is refused, the gene axis and the
    patients (the whole text is pinned by ``test_genomic``'s digest)."""
    words = "".join(genomic.SUMMARY)
    for rule in (
        "MUT_PROFILED",
        "SV_PROFILED",
        "CNA_PROFILED",
        "a previous symbol is FALSE for every sample",
        "a bare PROFILED",
        "mixes profiled and alteration",
        "UNKNOWN for every patient on a release without it",
        "all of a profiled leaf and the not of an alteration leaf",
    ):
        assert rule in words, rule


def test_the_profiled_budget_at_both_units(
    released: dict[str, Any], registry: PackRegistry
) -> None:
    """Four entries of both profiled terms, the worst profiled leaf, take 8 of the cohort's 64
    leaves at either unit, with no core refusal (a ``covered`` is one leaf, lifted or not)."""
    from aibi.core.engine.resolved import measure
    from aibi.core.schema.limits import MAX_LEAVES

    q = "; ".join(f"{g}: MUT_PROFILED SV_PROFILED" for g in ("TP53", "ALK", "EGFR", "KMT2D"))
    found: dict[str, int] = {}
    for unit in ("samples", "patients"):
        cohort = oracle().resolved(released["m"], _leaf(q), unit, registry)
        assert not isinstance(cohort, str), cohort
        _, _, found[unit] = measure(cohort.clauses)
    assert found == {"samples": 8, "patients": 8}, found
    assert max(found.values()) <= MAX_LEAVES
