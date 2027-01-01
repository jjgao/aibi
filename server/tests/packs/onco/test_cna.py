"""The discrete copy-number reader beyond the corpus (M4.2b-3, D446): the brute forces of the cell
and row items over their token domains (each calling the reader's row check and D446's predicate
directly, never a whole-study import), pairs of rows for the gene keys, the cell count against the
core's, the bounds no corpus cell reaches, totality, memory, the one-file rule over every pair of
imported roles, the shared modules pinned, what is declared, what the published table answers, and
erasure through a sample with CNA rows.

The corpus (``test_cna_corpus.py``) holds each class against the reference's recorded outcomes and
the predicates; this module holds what needs other limits, a store or many tokens.
"""

import contextlib
import functools
import importlib
import importlib.util
import itertools
import json
import random
import shutil
import sys
import tracemalloc
import unicodedata
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.core.importers.asking import ends, keeping

from aibi.core.importers import checks as core_checks
from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CoverageDescriptor,
    RelationshipDescriptor,
    TableDescriptor,
)
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.pack_api import PackRegistry, Refused, cell_digest
from aibi.core.store.erasure import erase
from aibi.core.store.store import StoreRefused

HERE = Path(__file__).resolve().parent


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"{name}_cna_unit", HERE / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def corpus() -> ModuleType:
    return _load("cna_corpus")


@functools.cache
def oracle() -> ModuleType:
    return _load("cna_oracle")


def cna() -> Any:
    return importlib.import_module("aibi.packs.onco.cna")


SAMPLES = frozenset({"S1", "S2", "S3"})


def read(data: bytes, limits: ImportLimits | None = None, cells_before: int = 0) -> Any:
    return cna().read(data, "cna.txt", SAMPLES, limits or ImportLimits(), cells_before=cells_before)


def code(data: bytes, limits: ImportLimits | None = None, **kwargs: Any) -> str:
    try:
        read(data, limits, **kwargs)
    except Refused as error:
        (refusal,) = error.refusals
        return str(refusal.code)
    return "ok"


def texts(error: Refused | ImportRefused) -> list[tuple[str, str]]:
    return [
        (str(r.code), "".join(getattr(s, "text", "") for s in r.message)) for r in error.refusals
    ]


def write(world: Any, name: str, files: Mapping[str, Any]) -> Path:
    directory = world.root / "imports" / name
    if directory.exists():
        shutil.rmtree(directory)
    directory.mkdir(parents=True)
    for path, content in files.items():
        target = directory / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    return directory


# --- What is declared -----------------------------------------------------------------------------


def test_the_tables_columns_relationship_and_coverage(world: Any, registry: PackRegistry) -> None:
    """D446: ``cna_calls`` keyed by sample and gene, a pack's unpivoted table with its declaration
    (D401), its ``cna`` column a category of the five levels in order with the value map onto
    ``onco:cna_level`` (``-1.5`` as ``-2``), imported; the relationship to ``samples`` imported;
    the grouped coverage by ``NA`` pattern, scoped by the gene."""
    c = corpus()
    published = world.publish("t", write(world, "t", c.study()), registry, pack="onco")
    found = {d.id: d for d in world.store.descriptors(published.manifest)}
    table = found["cna_calls"]
    assert isinstance(table, TableDescriptor)
    assert table.fields.role == "measurement"
    assert table.fields.primary_key == ["sample_id", "gene"]
    assert table.fields.maps_to is not None
    assert table.fields.maps_to.concept == "onco:cna_call"
    assert table.fields.source is not None
    assert table.fields.source.kind == "pack"
    assert table.fields.source.original_name == "data_cna.txt"
    assert table.extensions["onco"] == {"meta": "COPY_NUMBER_ALTERATION:DISCRETE"}
    level = found["cna_calls.cna"]
    assert isinstance(level, ColumnDescriptor)
    assert level.fields.datatype == "category"
    assert level.fields.permissible_values is not None
    values = [v.value for v in level.fields.permissible_values.values]
    # The corpus's matrix holds a -1.5 cell: from 0.14.0 the level is listed only then (D446, D455).
    assert values == ["-2", "-1.5", "-1", "1", "2"]
    assert level.fields.permissible_values.ordered is True
    assert level.fields.absent == ["0"]
    mapped = level.fields.maps_to
    assert mapped is not None
    assert mapped.concept == "onco:cna_level"
    assert mapped.transform is not None
    assert mapped.transform.model_dump(mode="json") == {
        "value_map": {"-2": "-2", "-1.5": "-2", "-1": "-1", "1": "1", "2": "2"}
    }
    assert level.curation["/fields/maps_to"].status == "imported"
    gene = found["cna_calls.gene"]
    assert isinstance(gene, ColumnDescriptor)
    assert gene.fields.maps_to is not None
    assert gene.fields.maps_to.concept == "onco:gene_symbol"
    relationship = found["rel:cna_calls.sample_id"]
    assert isinstance(relationship, RelationshipDescriptor)
    assert relationship.fields.parent_table == "samples"
    assert relationship.curation["/fields/cardinality"].status == "imported"
    coverage = found["cov:cna_calls.sample_id"]
    assert isinstance(coverage, CoverageDescriptor)
    parents = coverage.fields.parents
    assert parents is not None
    assert parents != "all"
    written = parents.model_dump(mode="json", exclude_none=True)
    assert written == {
        "assignment": {
            "table": "cna_assignment",
            "parent_columns": {"sample_id": "sample_id"},
            "group_column": "group",
        },
        "groups": {
            "table": "cna_groups",
            "group_column": "group",
            "scope_columns": {"gene": "gene"},
        },
    }
    for name in ("cna_assignment", "cna_groups"):
        coverage_table = found[name]
        assert isinstance(coverage_table, TableDescriptor)
        assert coverage_table.fields.role == "coverage"


def test_the_tables_rows_and_the_declaration() -> None:
    """The calls are the non-neutral cells as written, gene-major in the file's order; the coverage
    is one group per distinct ``NA`` pattern, its id the digest of the genes it assessed; the
    declaration counts the ``0`` cells (dropped, digested in ``CellDigest``'s order) and the ``NA``
    cells (empty)."""
    c = corpus()
    data = c.tsv([c.HEADER, ("TP53", "0", "2", "NA"), ("EGFR", "-2", "-1.5", "0")])
    found = read(data)
    assert found.calls == (("S2", "TP53", "2"), ("S1", "EGFR", "-2"), ("S2", "EGFR", "-1.5"))
    both = cell_digest([("TP53",), ("EGFR",)])
    egfr = cell_digest([("EGFR",)])
    assert set(found.assignment) == {("S1", both), ("S2", both), ("S3", egfr)}
    assert set(found.groups) == {(both, "TP53"), (both, "EGFR"), (egfr, "EGFR")}
    assert found.dropped == 2
    assert found.digest == cell_digest([("S1", "TP53"), ("S3", "EGFR")])
    assert found.empty == 1
    assert found.halves == 1
    assert found.cells == 3 * 3 + 2 * 3 + 2 * 3 + 2 + 1


def test_the_notes_count_every_half_and_name_the_unread_columns(tmp_path: Path) -> None:
    """Review r1 R29 and R45: the ``-1.5`` note counts cells, not rows (a row holding two counts
    two); the unread note names the gene columns the file holds among ``Cytoband`` and
    ``Entrez_Gene_Id``, in that order, and is absent when it holds neither."""
    c = corpus()
    cases = (
        ("plain", [c.HEADER, ("TP53", "-1.5", "-1.5", "NA"), ("EGFR", "-1.5", "0", "0")], 3, []),
        ("entrez", [c.HEADER_E, ("TP53", "7157", "-1.5", "-1.5", "NA")], 2, ["Entrez_Gene_Id"]),
        ("cytoband", [c.HEADER_C, c.C1, c.C2], 1, ["Cytoband", "Entrez_Gene_Id"]),
    )
    for name, rows, halves, unread in cases:
        assert read(c.tsv(rows)).halves == halves, name
        result = _import(_study_dir(tmp_path / name, c.data(c.tsv(rows))), 10**6)
        found = {
            (note.subject, note.count): [getattr(segment, "data", None) for segment in note.message]
            for note in result.notes
            if note.subject is not None and note.subject.startswith("cna_calls")
        }
        assert found[("cna_calls.cna", halves)] == [None, "cna", None], name
        columns = [
            [token for token in said if token is not None]
            for (subject, _), said in found.items()
            if subject == "cna_calls"
        ]
        if unread:
            assert columns == [["data_cna.txt", *unread]], name
        else:
            assert columns == [], name


def test_an_all_na_sample_has_no_group_and_an_empty_group_is_refused_by_the_gate(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review r1 minor 8: a sample whose every cell is ``NA`` gets no assignment (it is not
    covered, so it answers UNKNOWN); a group of no gene, were the pack to make one, is refused by
    the gate (``COVERAGE_UNKNOWN``), so the rule is load-bearing; a header-only matrix gives empty
    tables, ``dropped`` 0 and the digest of no cell, and publishes."""
    c = corpus()
    data = c.tsv([c.HEADER, ("TP53", "NA", "2", "0"), ("EGFR", "NA", "0", "0")])
    found = read(data)
    assert {sample for sample, _ in found.assignment} == {"S2", "S3"}
    world.publish("na", write(world, "na", c.data(data)), registry, pack="onco")
    empty = read(c.tsv([c.HEADER]))
    assert (empty.calls, empty.assignment, empty.groups) == ((), (), ())
    assert (empty.dropped, empty.empty, empty.digest) == (0, 0, cell_digest([]))
    world.publish("empty", write(world, "empty", c.data(c.tsv([c.HEADER]))), registry, pack="onco")
    module = cna()
    original = module._Coverage.add

    def add(self: Any, sample: int, column: bytes) -> None:
        if column.count(78) == self.genes:
            self.of.append(b"empty")
            self.assigned += 1
            self.first.setdefault(b"empty", sample)
            return
        original(self, sample, column)

    monkeypatch.setattr(module._Coverage, "add", add)
    with pytest.raises(ImportRefused) as raised:
        world.publish("bad", write(world, "bad", c.data(data)), registry, pack="onco")
    assert "COVERAGE_UNKNOWN" in {str(r.code) for r in raised.value.refusals}


def test_the_digest_is_cell_digest_s_in_the_encoded_order() -> None:
    """``CellDigest`` is fed the dropped cells by sample then gene, each by UTF-8 length then
    bytes, never Python's order of the texts: over random matrices whose ids differ in length and
    script, the digest is ``cell_digest`` of the ``0`` cells."""
    rng = random.Random(3)
    ids = ("b", "ab", "S1", "\xe9", "e\u0301", "zz", "A", "\u4e00")
    for _ in range(60):
        samples = rng.sample(ids, rng.randint(1, len(ids)))
        genes = rng.sample(["g", "GG", "ab", "b", "\xdf", "\xe9", "x|y", "1"], rng.randint(0, 6))
        rows = [[rng.choice(("0", "0", "NA", "2", "-1.5")) for _ in samples] for _ in genes]
        data = corpus().tsv(
            [("Hugo_Symbol", *samples), *[(g, *r) for g, r in zip(genes, rows, strict=True)]]
        )
        found = cna().read(data, "m.txt", frozenset(ids), ImportLimits())
        zeros = [
            (sample, gene)
            for gene, row in zip(genes, rows, strict=True)
            for sample, value in zip(samples, row, strict=True)
            if value == "0"
        ]
        assert found.digest == cell_digest(zeros)
        assert found.dropped == len(zeros)


# --- The cell count, the core's (review r2 MJ3) ---------------------------------------------------


def test_the_running_count_is_the_core_s_and_refuses_at_its_first_overflow() -> None:
    """Stricter (D446): the matrix's cells counted as the core counts its tables (three a call,
    one a ``0`` or ``NA``, two an assignment or a group row, one row for a table with none), with
    the cells before it, at each row and, with the coverage, at the end; the first overflow is the
    pack's own refusal, never the core's; held here, since no corpus cell passes the default bound
    (``HELD`` of ``test_cna_corpus``)."""
    reason = "the study's files have more cells than an import may"
    c = corpus()
    data = c.tsv([c.HEADER, ("TP53", "0", "2", "NA"), ("EGFR", "-2", "-1.5", "0")])
    total = read(data).cells
    assert total == 3 * 3 + 2 + 1 + 2 * 3 + 2 * 3 == 24
    assert code(data, ImportLimits(import_cells=total)) == "ok"
    with pytest.raises(Refused) as raised:
        read(data, ImportLimits(import_cells=total - 1))
    assert texts(raised.value) == [("onco.TOO_MANY_CELLS", f" {reason}")]
    with pytest.raises(Refused) as raised:
        read(data, ImportLimits(import_cells=total + 4), cells_before=5)
    assert texts(raised.value) == [("onco.TOO_MANY_CELLS", f" {reason}")]
    # the running count: 3 + 1 + 1 after row 2, and 3 + 3 + 1 more after row 3
    with pytest.raises(Refused) as raised:
        read(data, ImportLimits(import_cells=11))
    assert texts(raised.value) == [("onco.TOO_MANY_CELLS", f" line 3: {reason}")]
    with pytest.raises(Refused) as raised:
        read(data, ImportLimits(import_cells=4))
    assert texts(raised.value) == [("onco.TOO_MANY_CELLS", f" line 2: {reason}")]
    # review r2 R34: a count equal to the limit after row 2 passes it; the overflow is row 3's
    with pytest.raises(Refused) as raised:
        read(data, ImportLimits(import_cells=5))
    assert texts(raised.value) == [("onco.TOO_MANY_CELLS", f" line 3: {reason}")]
    header_only = c.tsv([c.HEADER])
    assert read(header_only).cells == 7
    assert code(header_only, ImportLimits(import_cells=7)) == "ok"
    with pytest.raises(Refused) as raised:
        read(header_only, ImportLimits(import_cells=6))
    assert texts(raised.value) == [("onco.TOO_MANY_CELLS", f" {reason}")]


def _core_count(result: Any) -> int:
    """The least ``import_cells`` the core's ``_limits`` passes the result at, by bisection."""
    low, high = 1, 10**7
    while low < high:
        middle = (low + high) // 2
        try:
            core_checks._limits(result, ImportLimits(import_cells=middle))  # pyright: ignore[reportPrivateUsage]
        except Exception:  # the core's refusal, whatever its class
            low = middle + 1
        else:
            high = middle
    return low


def _study_dir(root: Path, files: Mapping[str, Any]) -> Path:
    directory = root / "study"
    directory.mkdir(parents=True)
    for name, content in files.items():
        (directory / name).parent.mkdir(parents=True, exist_ok=True)
        (directory / name).write_bytes(content)
    return directory


def _import(directory: Path, cells: int) -> Any:
    from aibi.core.importers.confine import Confinement
    from aibi.core.schema.pack_api import ImportOptions

    onco = importlib.import_module("aibi.packs.onco")
    confinement = Confinement.of(directory.parent)
    options = ImportOptions(
        dataset="s",
        reader=confinement,
        limits=ImportLimits(import_cells=cells),
        at="2026-01-01T00:00:00Z",
    )
    return onco.PACK.importer.import_source(confinement.confine(directory), options)


def test_the_pack_s_count_is_the_core_s_over_generated_studies(tmp_path: Path) -> None:
    """Review r2 MJ3: over generated matrices (with the clinical files and the case lists before
    them), the least bound the pack accepts the study at is exactly the core's count of its result
    (``checks._limits``), and one below it is the pack's ``TOO_MANY_CELLS`` naming the CNA file,
    never the core's ``LIMIT_EXCEEDED``."""
    c = corpus()
    rng = random.Random(7)
    for index in range(25):
        samples = rng.sample(sorted(SAMPLES), rng.randint(1, 3))
        genes = [f"G{n}" for n in range(rng.randint(0, 5))]
        rows = [[rng.choice(("0", "NA", "2", "-1")) for _ in samples] for _ in genes]
        data = c.tsv(
            [("Hugo_Symbol", *samples), *[(g, *r) for g, r in zip(genes, rows, strict=True)]]
        )
        directory = _study_dir(tmp_path / str(index), c.data(data))
        least = _core_count(_import(directory, 10**7))
        _import(directory, least)
        with pytest.raises(Refused) as raised:
            _import(directory, least - 1)
        (refusal,) = raised.value.refusals
        assert str(refusal.code) == "onco.TOO_MANY_CELLS", index
        assert "data_cna.txt" in [getattr(s, "data", None) for s in refusal.message], index


def test_the_import_counts_the_maf_and_sv_cells_before_the_matrix_s(tmp_path: Path) -> None:
    """``cna.imported`` reads after the clinical files, the case lists, the MAF and the SV file,
    all counted: the least bound the pack accepts a study with a MAF and an SV file at is the
    core's count, and one below it is the pack's refusal naming the CNA file."""
    c = corpus()
    sv = _load("structural_corpus")
    full = c.BASE.study(
        meta_cna_DOT_txt=c.meta(),
        data_cna_DOT_txt=c.VALID,
        case_lists__cases_cna_DOT_txt=c.cna_list(),
        meta_sv_DOT_txt=sv.META.encode(),
        data_sv_DOT_txt=sv.VALID,
    )
    directory = _study_dir(tmp_path, full)
    result = _import(directory, 10**7)
    assert {"mutations", "structural_variants", "cna_calls"} <= set(result.layouts)
    least = _core_count(result)
    _import(directory, least)
    with pytest.raises(Refused) as raised:
        _import(directory, least - 1)
    (refusal,) = raised.value.refusals
    assert str(refusal.code) == "onco.TOO_MANY_CELLS"
    assert "data_cna.txt" in [getattr(s, "data", None) for s in refusal.message]


def test_memory_is_bounded_by_the_limit_not_by_the_file() -> None:
    """Review r2 MJ3: a hostile all-calls matrix is refused at the first row past the bound, so the
    reader's peak follows ``import_cells``, never the file: the same bytes under a small bound peak
    far below their read under a bound that admits them."""
    ids = [f"S{n}" for n in range(1, 1501)]
    samples = frozenset(ids)
    lines = ["\t".join(("Hugo_Symbol", *ids))]
    lines += ["\t".join((f"G{g}", *("2",) * len(ids))) for g in range(200)]
    data = ("\n".join(lines) + "\n").encode()

    def peak(cells: int) -> tuple[int, str]:
        tracemalloc.start()
        try:
            cna().read(data, "m.txt", samples, ImportLimits(import_cells=cells))
            found = "ok"
        except Refused as error:
            found = str(error.refusals[0].code)
        finally:
            _, top = tracemalloc.get_traced_memory()
            tracemalloc.stop()
        return top, found

    small, refused = peak(30_000)
    large, accepted = peak(10**7)
    assert refused == "onco.TOO_MANY_CELLS"
    assert accepted == "ok"
    assert small < 4 * 2**20, small
    assert large > 8 * small, (small, large)


def test_a_matrix_wider_than_table_columns_is_read() -> None:
    """The header's width is bounded by the gene columns and the sample file's samples, never by
    ``table_columns`` (which bounds a laid-out table's columns, three here): 5,000 samples read;
    one name more than the gene columns and the samples is ``TOO_MANY_COLUMNS``, before a split."""
    ids = [f"S{n}" for n in range(5_000)]
    data = "\t".join(("Hugo_Symbol", *ids)) + "\n" + "\t".join(("TP53", *("0",) * 5_000)) + "\n"
    found = cna().read(data.encode(), "m.txt", frozenset(ids), ImportLimits())
    assert found.dropped == 5_000
    assert ImportLimits().table_columns < 5_000
    wide = ("Hugo_Symbol" + "\t" * 4 + "\n").encode()
    with pytest.raises(Refused) as raised:
        cna().read(wide, "m.txt", frozenset({"S1"}), ImportLimits())
    assert str(raised.value.refusals[0].code) == "onco.TOO_MANY_COLUMNS"


# --- The brute forces: each item's predicate against the reader's row check -----------------------

PADDING = (
    " ",
    "\x85",
    "\xa0",
    "\u1680",
    *(chr(point) for point in range(0x2000, 0x200B)),
    "\u2028",
    "\u2029",
    "\u202f",
    "\u205f",
    "\u3000",
)
"""The 20 characters ``str.strip()`` removes that a cell can hold: the 29 it removes less tab,
LF and CR (no cell holds them) and the six the pack refuses as control characters (D445, D446)."""


def test_the_padding_is_every_character_strip_removes_that_a_cell_holds() -> None:
    control = {chr(p) for p in (*range(0x20), 0x7F)} - {"\t", "\n", "\r"}
    stripped = {chr(p) for p in range(sys.maxunicode + 1) if chr(p).strip() == ""}
    assert len(stripped) == 29
    assert set(PADDING) == stripped - control - {"\t", "\n", "\r"}
    assert len(PADDING) == 20


@pytest.mark.skipif(
    unicodedata.unidata_version != "15.0.0",
    reason="the reference's cells were recorded under Unicode 15.0.0; this Python's differ",
)
def test_the_oracle_s_unicode_is_the_reference_s() -> None:
    """Review r2 MJ1 (c): ``str.upper()`` and ``str.strip()`` follow the Python's Unicode tables;
    the reference's cells were recorded under Unicode 15.0.0 (its Python 3.12.3), and this Python
    has the same tables. Under another Python's tables the test is skipped, as ``test_visible``'s
    are (review r1 m6): the pinned Python (``server/.python-version``) runs it."""
    assert unicodedata.unidata_version == oracle().UNICODE == "15.0.0"


def reading(header: Sequence[str]) -> Any:
    found = cna()._Reading("cna.txt", SAMPLES, ImportLimits(), 0)
    assert found.header(1, "\t".join(header), True) is None
    return found


def item_of(failure: Any) -> str | None:
    """The oracle's item a reader's failure is, by its code and reason; a reason it ignores the row
    for (``cna.REASONS``) as itself; ``None`` for a published row."""
    if failure is None or isinstance(failure, str):
        return failure
    _, code_, reason = failure
    matches = [name for name, said in oracle().REASONS.items() if said == f"{code_}|{reason}"]
    assert len(matches) == 1, failure
    return matches[0]


def outcomes(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    """What the reader's row check says of each row, in turn, as ``cna_oracle.kept_rows`` writes
    it: ``published``, ``key`` or ``symbol``, or the refusing item, which ends the list."""
    found = reading(header)
    out: list[str] = []
    for fields in rows:
        item = item_of(found.checked(fields))
        out.append(oracle().PUBLISHED if item is None else item)
        if item not in (None, *cna().REASONS):
            break
    return out


TOKENS = (*corpus().TOKENS[:7], "na", "Na", "N/A", "", "2.0", "+2", "-0", "1e0", "\uff12", "x")


def padded(bases: Sequence[str]) -> list[str]:
    out: list[str] = []
    for pad in PADDING:
        out += [pad, pad + pad]
        for base in bases:
            out += [pad + base, base + pad, pad + base + pad]
    return out


ROW_CLASSES: Mapping[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "plain": (corpus().HEADER, ("TP53",)),
    "entrez": (corpus().HEADER_E, ("TP53", "7157")),
    "skipped": (corpus().HEADER_E, ("TP53", "abc")),
    "nonpositive": (corpus().HEADER_E, ("TP53", "0")),
    "alone": (corpus().HEADER_E, ("", "7157")),
    "padded": (corpus().HEADER, (" TP53",)),
}
"""Each row class: a header and the row's gene fields. ``skipped`` is a row the reference does
not load (its cells never checked), ``nonpositive`` one it refuses, ``alone`` one named by its
Entrez id."""


def test_every_cell_item_follows_its_predicate_on_every_token_and_padding() -> None:
    """The six values, ``NA`` and its spellings, and tokens the reference refuses, each as written
    and padded by each of the 20 characters, in each cell position, on each row class (skipped or
    not), through ``_Reading.checked`` and D446's predicate directly: the same item, or none."""
    tokens = [*TOKENS, *padded(TOKENS)]
    checked = 0
    for name, (header, genes) in ROW_CLASSES.items():
        for token, at in itertools.product(tokens, range(3)):
            cells = ["0", "2", "NA"]
            cells[at] = token
            fields = (*genes, *cells)
            found = item_of(reading(header).checked(fields))
            assert found == oracle().row_item(header, fields), (name, token, at)
            checked += 1
    assert checked > 10_000


SYMBOL_DOMAIN = (
    "TP53",
    "tp53",
    "TP53|x",
    "TP53|",
    "TP53|x|y",
    "|x",
    "|y",
    "|",
    "\xdf",
    "SS",
    "\ufb01",
    "FI",
    "\u0131",
    "I",
    "TP53 |x",
    unicodedata.normalize("NFC", "\xc9X"),
    unicodedata.normalize("NFD", "\xc9X"),
    "P53",
    "7157",
    "",
    " TP53",
    " ",
    "\u3000",
    "\xa0",
)
ENTREZ_DOMAIN = ("7157", "07157", "+7157", "", "999", "abc", " 7157", "0", " ", "\xa0", "\u3000")
"""Review r1 R24: each domain holds whitespace alone (a space, a no-break space, an ideographic
space), which ``str.strip()`` empties: a symbol or an Entrez id of whitespace alone is a missing
key to the reference and padded to the pack."""


def test_every_pair_of_rows_follows_the_one_predicate_over_both_keys() -> None:
    """Review r2 MJ1 (c), as D460 reads it: every ordered pair of rows over a symbol by Entrez
    domain holding the live duplicates (sharp s and ``SS``, the ``fi`` ligature and ``FI``,
    dotless i and ``I``, ``TP53|`` and ``TP53``, ``|x`` and ``|y``) and non-duplicates
    (``TP53 |x`` and ``TP53``, NFC and NFD), with and without an Entrez column, each with the
    second row's cells equal to the first's and other: what becomes of both rows through the
    reader's row check is ``cna_oracle.kept_rows``'s (published, ignored by the key or the symbol,
    or the refusing item, ``collision`` within it), never an exception."""
    pairs = 0
    rows: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
        (corpus().HEADER, (symbol,)) for symbol in SYMBOL_DOMAIN
    ]
    rows += [
        (corpus().HEADER_E, (symbol, entrez))
        for symbol, entrez in itertools.product(SYMBOL_DOMAIN, ENTREZ_DOMAIN)
    ]
    seen: set[str] = set()
    for (header, first), (other, second) in itertools.product(rows, repeat=2):
        if header != other:
            continue
        for later in (("0", "2", "NA"), ("2", "0", "0")):
            two = [(*first, "0", "2", "NA"), (*second, *later)]
            found = outcomes(header, two)
            assert found == oracle().kept_rows(header, two), (first, second, later)
            seen.update(found)
            pairs += 1
    assert pairs > 2_000
    assert {"key", "symbol", "key_crossed", "other_cells"} <= seen


def outcome_of(data: bytes) -> str:
    """The reader's outcome of a matrix, ``ok`` or ``onco.<CODE>|<reason>``, as the judge's."""
    try:
        read(data)
    except Refused as error:
        refusal = error.refusals[0]
        return f"{refusal.code}|{_load('cna_checks').reason_of(refusal.message)}"
    return "ok"


def predicted(data: bytes) -> str:
    found = oracle().read_item(data, SAMPLES)
    return "ok" if found is None else oracle().said(found[0], *found[1])


NAME_MAKERS: tuple[tuple[str, Any], ...] = (
    ("exact", lambda name: name),
    *(
        (f"{where}_{ord(pad):04x}", corpus()._padding(pad, where))
        for pad in (*PADDING, *corpus().NON_STRIPPED, "\t")
        for where in ("pre", "post")
    ),
    ("lower", str.lower),
    ("upper", str.upper),
    ("swapcase", str.swapcase),
    ("title", str.title),
    ("casefold", str.casefold),
    ("snake_upper", lambda name: name.replace("_", "").upper()),
)
"""Review r2 MJ-B: a gene column's name as written and near it: padded before or after by each of
the 20 characters ``str.strip()`` removes that a cell holds, by the three it keeps (zero width
space, byte order mark, word joiner) and by a tab (an empty name beside it), and in five other
cases."""


def test_every_header_name_follows_its_predicate_at_every_position() -> None:
    """Review r2 MJ-B: each gene column's name (``Cytoband``, ``Hugo_Symbol``, ``Entrez_Gene_Id``)
    made near by each of ``NAME_MAKERS``, at each position (first, after a valid gene column,
    among the samples), through the reader and D446's predicate: the same outcome, item and
    reason. A prefix name compared after a strip or a case fold fails here."""
    checked = 0
    for name in ("Cytoband", "Hugo_Symbol", "Entrez_Gene_Id"):
        for (label, made), position in itertools.product(NAME_MAKERS, corpus().NAME_POSITIONS):
            header = corpus().name_header(name, made(name), position)
            row = corpus().name_row(header)
            data = corpus().tsv([header, row])
            assert outcome_of(data) == predicted(data), (name, label, position)
            checked += 1
    assert checked == 3 * len(NAME_MAKERS) * 3


COMPARED_SAMPLES = ("S1", "K1", "ab_1")
"""Sample ids whose spellings the brute force runs: a plain one, one a Kelvin sign spells under
NFC and NFKC, one in lower case with an underscore."""


def outcome_with(data: bytes, samples: frozenset[str]) -> str:
    """The reader's outcome over ``samples``, as ``outcome_of``."""
    try:
        cna().read(data, "cna.txt", samples, ImportLimits())
    except Refused as error:
        refusal = error.refusals[0]
        return f"{refusal.code}|{_load('cna_checks').reason_of(refusal.message)}"
    return "ok"


def predicted_with(data: bytes, samples: frozenset[str]) -> str:
    found = oracle().read_item(data, samples)
    return "ok" if found is None else oracle().said(found[0], *found[1])


def test_every_compared_sample_id_follows_its_predicate() -> None:
    """Review r3 MJ-2: each name the reader compares after reading it, spelt near
    (``cna_corpus.spellings``: the 20 characters ``str.strip()`` removes and the three it keeps,
    before or after; NFC, NFD, a Kelvin sign, full-width; other cases), through the reader and the
    predicates: a header's sample id against the sample file's (unknown, or a sample); and the
    duplicate-column set, a header holding an id and its spelling, both samples. A comparison
    after a normalisation, a strip or a case fold fails here."""
    checked = 0
    for base in COMPARED_SAMPLES:
        for label, spelled in corpus().spellings(base):
            for samples in (frozenset({base}), frozenset({base, spelled})):
                for header in (("Hugo_Symbol", spelled), ("Hugo_Symbol", base, spelled)):
                    if label == "exact" and len(header) == 3:
                        continue
                    row = ("TP53", *("2",) * (len(header) - 1))
                    data = corpus().tsv([header, row])
                    found = outcome_with(data, samples)
                    assert found == predicted_with(data, samples), (base, label, header, samples)
                    checked += 1
    assert checked > 400


def test_the_collision_predicate_holds_the_live_cells() -> None:
    """The reference's live outcomes (``dup:*`` cells), as the predicate states them (D460): one
    key under the reference's rule where ``upper()`` is not one to one and at the first ``|``,
    whose later row it ignores; none where a space precedes the bar, for NFC against NFD, or for
    ``07157`` against ``7157``; a symbol written as an earlier row's Entrez id is one key across
    the two kinds; one symbol with two Entrez ids repeats aibi's key (the symbol as written)."""
    o = oracle()
    for one, two in (("\xdf", "SS"), ("\ufb01", "FI"), ("\u0131", "I"), ("TP53|", "TP53")):
        assert o.collision((one, None), (two, None)) == "key", (one, two)
    assert o.collision(("|x", None), ("|y", None)) == "key"
    assert o.collision(("TP53|x|y", None), ("TP53", None)) == "key"
    assert o.collision(("TP53", None), ("TP53", None)) == "key"
    assert o.collision(("TP53 |x", None), ("TP53", None)) is None
    nfc = unicodedata.normalize("NFC", "\xc9X")
    assert o.collision((nfc, None), (unicodedata.normalize("NFD", nfc), None)) is None
    assert o.collision(("TP53", "7157"), ("TP53", "999")) == "symbol"
    assert o.collision(("TP53", "7157"), ("P53", "07157")) is None
    assert o.collision(("TP53", "abc"), ("TP53x", "abc")) is None
    assert o.collision(("7157", ""), ("P53", "7157")) == "crossed"
    assert o.collision(("P53", "7157"), ("7157", "")) == "crossed"
    reference = json_reference()
    for cell in (
        "dup:sharp_s",
        "dup:ligature",
        "dup:dotless_i",
        "dup:bars",
        "dup:trailing_bar",
        "dup:two_bars",
        "dup:symbol_is_other_entrez",
    ):
        assert reference[cell]["rc"] == 3, cell
        assert REPEATS["corpus"][cell] == [3], cell
    for cell in ("dup:space_before_bar", "dup:nfc_nfd", "dup:leading_zero"):
        assert reference[cell]["errors"] == [], cell
        assert REPEATS["corpus"][cell] == [], cell


@functools.cache
def json_reference() -> Mapping[str, Any]:
    import json

    loaded: Mapping[str, Any] = json.loads((HERE / "cna_reference.json").read_text())
    return loaded


# --- A repeated gene (D460, pack 0.18.0) ------------------------------------------------------

REPEATS: Mapping[str, Any] = json.loads((HERE / "cna_repeats.json").read_text())
"""The live reference's ignored rows (``cna_repeats.json``): every sequence of rows over two
alphabets, each recorded as one study of all the sequences one after the other, each sequence's
values made its own (``_spelt``), and the corpus's repeated-row cells, each by its ignored line
numbers. ``cover`` reaches every branch of D460's rule (a symbol written as an Entrez id, a symbol
repeated under another key with the same and with other cells, an id ``int()`` does not read);
``r1`` is the plan review's first alphabet (cases and ``|``); ``dirty`` (code review 1, minor 1) has
rows with an invalid cell, a padded cell and a padded Entrez id, so that the reference's errors fall
on the rows around an ignored one and "never laxer than the reference" is held on every branch."""
STRICTER_ROW_ITEMS = frozenset(
    {
        "not_integer",
        "key_crossed",
        "other_cells",
        "too_many_repeats",
        "entrez_alone",
        "padded_symbol",
        "padded_entrez",
        "padded_value",
    }
)
"""The row items that refuse what the reference accepts (D446's stricter items, and D460's)."""


def _spelt(symbol: str, entrez: str, index: int) -> tuple[str, str]:
    """A sequence's symbol and Entrez id as the recording wrote them, its ``index`` made part of
    each, so that no two sequences share a key: ``X`` becomes ``X<i>Q``, ``x`` ``x<i>q`` (one
    key with it), ``Y`` ``Y<i>Q``, the symbol ``1`` and the Entrez id ``1`` both
    ``1 + 10 (i + 1)``, the Entrez id ``2`` ``2 + 10 (i + 1)`` and `` 2`` that with a space before
    it; ``abc`` and an empty id as written."""
    offset = 10 * (index + 1)
    if symbol == "1":
        symbol = str(1 + offset)
    else:
        symbol = symbol.replace("X", f"X{index}Q").replace("x", f"x{index}q")
        symbol = symbol.replace("Y", f"Y{index}Q")
    numbered = {"1": str(1 + offset), "2": str(2 + offset), " 2": " " + str(2 + offset)}
    return symbol, numbered.get(entrez, entrez)


def sequences(name: str) -> list[tuple[list[tuple[str, ...]], str]]:
    """Every sequence of the alphabet ``name``, as the recording wrote its rows, with the
    reference's outcome: ``e`` where it reported an error on one of its lines, else the bit mask
    of the rows it ignored."""
    alphabet = REPEATS["alphabets"][name]
    letters = [
        (symbol, entrez, cells)
        for symbol in alphabet["symbols"]
        for entrez in alphabet["entrez"]
        for cells in alphabet["cells"]
    ]
    found: list[tuple[list[tuple[str, ...]], str]] = []
    for index, sequence in enumerate(itertools.product(letters, repeat=alphabet["rows"])):
        rows = [
            (*_spelt(symbol, entrez, index), *REPEATS["cells"][cells])
            for symbol, entrez, cells in sequence
        ]
        found.append((rows, alphabet["ignored"][index]))
    assert len(found) == len(alphabet["ignored"])
    return found


@pytest.mark.parametrize("name", ["cover", "r1", "dirty"])
def test_every_sequence_of_rows_follows_the_live_reference(name: str) -> None:
    """D460's class test (plan review 2, N1): every sequence of three rows over the alphabet,
    recorded on the live reference with its ignored lines. ``cna_oracle.kept_rows`` ignores by the
    key exactly the rows the reference ignores, wherever both accept the rows; it is never laxer
    (it refuses where the reference errs), and where it refuses what the reference accepts the
    item is a stated stricter one, the rows before it read as the reference read them. The
    reader's row check gives each row exactly the oracle's outcome. Every branch is reached."""
    header = corpus().HEADER_E
    seen: dict[str, int] = {}
    errors = 0
    for rows, reference in sequences(name):
        predicted = oracle().kept_rows(header, rows)
        for found in predicted:
            seen[found] = seen.get(found, 0) + 1
        refused = predicted[-1] not in (oracle().PUBLISHED, *oracle().IGNORED)
        if reference == "e":
            assert refused, rows
            assert outcomes(header, rows) == predicted, rows
            errors += 1
            continue
        ignored = {row for row in range(len(rows)) if int(reference) >> row & 1}
        if refused:
            assert predicted[-1] in STRICTER_ROW_ITEMS, (rows, predicted)
            before = range(len(predicted) - 1)
            assert {row for row in before if predicted[row] == "key"} == ignored & set(before)
        else:
            assert {row for row, found in enumerate(predicted) if found == "key"} == ignored, rows
        assert outcomes(header, rows) == predicted, rows
    if name == "cover":
        assert {"published", "key", "symbol", "key_crossed", "other_cells", "not_integer"} <= set(
            seen
        ), seen
    elif name == "dirty":
        assert {"published", "key", "symbol", "other_cells", "padded_value"} <= set(seen), seen
        assert errors > 10_000
    else:
        assert {"published", "key"} <= set(seen), seen
    assert (errors > 0) == (name == "dirty"), errors


def test_each_repeated_row_cell_s_ignored_lines_are_the_reference_s() -> None:
    """Each corpus cell with a repeated row (``dup:*``, ``pair:dup_*``, ``unread:beside_*``) has
    its ignored lines recorded on the live reference, and the oracle ignores by the key exactly
    those of its lines it reads before a refusal (all of them where it refuses none), for every
    ``dup:`` cell and every other cell whose matrix the reference read (it ignored a line: a
    ``pair:`` cell's other fault, a meta's, a header's or a file not UTF-8, may keep it from the
    rows)."""
    cells = {
        cell
        for cell in corpus().CELLS
        if cell.startswith(("dup:", "pair:dup_", "unread:beside_duplicate_gene"))
    }
    assert set(REPEATS["corpus"]) == cells
    held = 0
    for cell in sorted(cells):
        recorded = set(REPEATS["corpus"][cell])
        if not cell.startswith("dup:") and not recorded:
            continue
        lines = oracle().kept_lines(corpus().CELLS[cell][corpus().CNA_FILE])
        keyed = {line for line, found in lines if found == "key"}
        if lines and lines[-1][1] in oracle().ROW_ORDER:
            last = lines[-1][0]
            assert keyed == {line for line in recorded if line < last}, cell
        else:
            assert keyed == recorded, cell
        held += 1
    assert held > 50


def test_the_symbol_repeats_are_bounded() -> None:
    """Stricter (D460): at most ``SYMBOL_REPEATS`` rows ignored by their symbol, each of which adds
    its key to the keys kept; the next is refused, at its line, the bound held by the oracle's
    count too; held here, since a corpus cell would need 10,001 rows (``HELD`` of
    ``test_cna_corpus``)."""
    reason = "the file repeats gene symbols under other keys on more rows than the pack ignores"
    assert cna().SYMBOL_REPEATS == oracle().SYMBOL_REPEATS == 10_000
    c = corpus()
    rows = [c.HEADER_E, ("TP53", "1", "0", "2", "NA")]
    rows += [("TP53", str(2 + n), "0", "2", "NA") for n in range(cna().SYMBOL_REPEATS)]
    found = read(c.tsv(rows))
    assert [(i.reason, i.rows, i.lines) for i in found.ignored] == [
        ("symbol", 10_000, (3, 4, 5, 6, 7))
    ]
    assert found.calls == (("S2", "TP53", "2"),)
    with pytest.raises(Refused) as raised:
        read(c.tsv([*rows, ("TP53", "99999", "0", "2", "NA")]))
    assert texts(raised.value) == [("onco.DUPLICATE_GENE", f" line 10003, column 1: {reason}")]
    assert oracle().kept_rows(c.HEADER_E, rows[1:4], repeats=1)[-1] == ("too_many_repeats")


def test_a_symbol_repeat_is_equal_as_written_not_as_stripped() -> None:
    """D460: the repeat's cells are the published row's, byte for byte as written: `` 0`` against
    ``0`` is another cell, so the repeat is ``DUPLICATE_GENE``, where the same cells stripped
    would be ignored."""
    c = corpus()
    first = ("TP53", "1", "0", "2", "NA")
    assert [
        i.reason for i in read(c.tsv([c.HEADER_E, first, ("TP53", "2", "0", "2", "NA")])).ignored
    ] == ["symbol"]
    for second in (("TP53", "2", " 0", "2", "NA"), ("TP53", "2", "0", "2", "NA ")):
        with pytest.raises(Refused) as raised:
            read(c.tsv([c.HEADER_E, first, second]))
        assert [name for name, _ in texts(raised.value)] == ["onco.DUPLICATE_GENE"]
        assert cna().OTHER_CELLS in texts(raised.value)[0][1]


@pytest.mark.parametrize("final", [True, False])
@pytest.mark.parametrize("end", ["\n", "\r\n", "\r"])
def test_a_symbol_repeat_is_read_to_its_line_end_of_any_kind(end: str, final: bool) -> None:
    """D460: the cells of a row are the bytes after its gene columns to its line end, which is
    ``\\n``, ``\\r\\n`` or ``\\r`` as the file has it, or the end of the file (a last line with no
    end): a repeat in the middle and a repeat last, each of its published row's cells, is
    ignored by its symbol, in each of the six files."""
    c = corpus()
    first = ("TP53", "1", "0", "2", "NA")
    again = ("TP53", "2", "0", "2", "NA")
    for rows, line in (
        ([c.HEADER_E, first, again, ("EGFR", "3", "-2", "0", "NA")], 3),
        ([c.HEADER_E, ("EGFR", "3", "-2", "0", "NA"), first, again], 4),
    ):
        data = c.tsv(rows, end=end)
        if not final:
            data = data.removesuffix(end.encode())
        found = read(data)
        assert [(i.reason, i.rows, i.lines) for i in found.ignored] == [("symbol", 1, (line,))], (
            end,
            final,
        )
        assert set(found.calls) == {("S2", "TP53", "2"), ("S1", "EGFR", "-2")}


def _without(data: bytes, gone: set[int]) -> bytes:
    lines = data.split(b"\n")
    return b"\n".join(line for number, line in enumerate(lines, 1) if number not in gone)


def test_an_ignored_row_is_in_no_table_count_or_coverage() -> None:
    """D460: over generated matrices with repeated genes (symbols in a few cases and with a bar,
    Entrez ids repeated or blank, cells of every level, ``NA`` and ``0``), wherever the oracle
    accepts the file, the reader's result is the result of the file without the rows the oracle
    ignores, field by field (the calls, the coverage, the dropped cells and their digest, the
    empty cells, the ``-1.5`` cells, the count), and its ignored rows are counted by reason with
    their first five line numbers and, for ``key``, their cells other than ``0`` and ``NA``."""
    c = corpus()
    rng = random.Random(460)
    symbols = ("TP53", "tp53", "TP53|x", "EGFR", "P53", "7157")
    entrez = ("", "7157", "1956", "999")
    tokens = ("0", "0", "NA", "2", "-2", "-1.5", "1", "-1")
    accepted = 0
    for _ in range(400):
        rows = [
            (rng.choice(symbols), rng.choice(entrez), *(rng.choice(tokens) for _ in range(3)))
            for _ in range(rng.randint(1, 7))
        ]
        data = c.tsv([c.HEADER_E, *rows])
        predicted = oracle().kept_lines(data)
        if predicted[-1][1] not in ("published", "key", "symbol"):
            assert code(data) == "onco.DUPLICATE_GENE" or code(data) != "ok", rows
            continue
        accepted += 1
        found = read(data)
        gone = {line for line, outcome in predicted if outcome != "published"}
        bare = read(_without(data, gone))
        for name in ("calls", "assignment", "groups", "dropped", "digest", "empty", "halves"):
            assert getattr(found, name) == getattr(bare, name), (name, rows)
        assert found.cells == bare.cells
        assert bare.ignored == ()
        for reason in ("key", "symbol"):
            lines = [line for line, outcome in predicted if outcome == reason]
            cells = sum(
                3 - row[2:].count("0") - row[2:].count("NA")
                for line, row in zip(range(2, 2 + len(rows)), rows, strict=True)
                if line in lines
            )
            want = [(reason, len(lines), tuple(lines[:5]), cells if reason == "key" else 0)]
            got = [
                (i.reason, i.rows, i.lines, i.cells) for i in found.ignored if i.reason == reason
            ]
            assert got == (want if lines else []), (reason, rows)
    assert accepted > 100


def test_the_pack_s_count_is_the_core_s_over_studies_with_repeats(tmp_path: Path) -> None:
    """D460, with review r2 MJ3: the cell bound counts the published rows alone, so over generated
    matrices with ignored rows the least bound the pack accepts the study at is still the core's
    count, and one below it the pack's ``TOO_MANY_CELLS``."""
    c = corpus()
    rng = random.Random(4600)
    for index in range(12):
        genes = [f"G{n}" for n in range(rng.randint(1, 4))]
        rows = []
        for gene in genes:
            rows.append((gene, *(rng.choice(("0", "NA", "2", "-1")) for _ in range(3))))
            for _ in range(rng.randint(1, 3)):
                rows.append((gene.lower(), *(rng.choice(("2", "-2", "x")) for _ in range(3))))
        data = c.tsv([c.HEADER, *rows])
        directory = _study_dir(tmp_path / str(index), c.data(data))
        result = _import(directory, 10**7)
        least = _core_count(result)
        _import(directory, least)
        with pytest.raises(Refused) as raised:
            _import(directory, least - 1)
        (refusal,) = raised.value.refusals
        assert str(refusal.code) == "onco.TOO_MANY_CELLS", index


def test_the_notes_count_the_ignored_rows_by_reason(tmp_path: Path) -> None:
    """D460: one ``not_proposed`` note on ``cna_calls`` per reason, its count the rows, its rows
    their first five line numbers in the file (two ``#`` lines on top, so a file line is not a
    data row), the ``key`` note's text the count of their cells other than ``0`` and ``NA`` as
    written (an invalid ``x`` and an empty cell among them, unchecked), no symbol in either; none
    where nothing is ignored."""
    c = corpus()
    rows = [c.HEADER_E, ("TP53", "7157", "0", "2", "NA")]
    rows += [("P53", "7157", cells[0], cells[1], cells[2]) for cells in KEY_CELLS]
    rows += [("EGFR", "1956", "-2", "0", "NA"), ("EGFR", "998", "-2", "0", "NA")]
    rows += [("EGFR", "999", "-2", "0", "NA")]
    data = c.tsv(rows, top=b"#one\n#two\n")
    result = _import(_study_dir(tmp_path / "both", c.data(data)), 10**6)
    notes = {
        "".join(getattr(segment, "text", "") for segment in note.message): note
        for note in result.notes
        if note.subject == "cna_calls" and note.count is not None
    }
    (key,) = [n for text_, n in notes.items() if "keys as an earlier row's" in text_]
    (symbol,) = [n for text_, n in notes.items() if "under other keys" in text_]
    assert (key.kind, key.count, tuple(key.rows)) == ("not_proposed", 8, (5, 6, 7, 8, 9))
    said = "".join(getattr(segment, "text", "") for segment in key.message)
    lines_said = importlib.import_module("aibi.packs.onco.build").CNA_IGNORED_LINES
    for note in (key, symbol):
        told = "".join(getattr(segment, "text", "") for segment in note.message)
        assert lines_said in told
    assert f"; {KEY_NONZERO} of their cells are other than 0 and NA as written, unchecked" in said
    assert (symbol.kind, symbol.count, tuple(symbol.rows)) == ("not_proposed", 2, (14, 15))
    for note in (key, symbol):
        written = [getattr(segment, "data", None) for segment in note.message]
        assert written == [None, "data_cna.txt", None], written
        assert "P53" not in repr(note.message)
        assert "EGFR" not in repr(note.message)
    plain = _import(_study_dir(tmp_path / "none", c.data(c.tsv([c.HEADER_E, c.E1, c.E2]))), 10**6)
    assert [n for n in plain.notes if n.subject == "cna_calls" and n.count is not None] == []


KEY_CELLS = (
    ("0", "0", "NA"),
    ("2", "x", ""),
    ("NA", "NA", "NA"),
    ("-1.5", "0", "1"),
    (" 2", "0", "0"),
    ("0", "0", "0"),
    ("-2", "-2", "-2"),
    (" 0", "NA ", "0"),
)
"""The eight rows the notes' test ignores by the key, their cells as written."""
KEY_NONZERO = 3 + 2 + 1 + 3 + 2
"""``2``, ``x`` and the empty cell; ``-1.5`` and ``1``; `` 2``; three ``-2``; `` 0`` and ``NA ``,
which are neither ``0`` nor ``NA`` as written, whatever stripping would make of them."""


def test_the_notes_are_any_class_in_the_public_queue(world: Any, registry: PackRegistry) -> None:
    """D460 with D453: the ignored rows' notes are ``not_proposed``, class ``any`` in
    ``NOTE_READS``: served as written with no *k* (count and rows); under *k* the fixed text with
    no count and no rows; and none at all under *k* where a table of the release is withheld (the
    structural variants' site table), whatever their subject."""
    import json

    from aibi.core.catalog.notes import NOTE_READS
    from aibi.core.catalog.service import Catalog
    from aibi.core.catalog.tools import BY_NAME, call
    from aibi.core.engine.worker import Workers
    from aibi.core.schema.limits import QueryLimits

    assert NOTE_READS["not_proposed"] == "any"
    c = corpus()
    sv = _load("structural_corpus")
    matrix = c.tsv([c.HEADER_E, c.E1, c.E2, ("P53", "7157", "2", "2", "2")])
    plain = c.study(data_cna_DOT_txt=matrix)
    withheld = c.study(
        data_cna_DOT_txt=matrix, meta_sv_DOT_txt=sv.META.encode(), data_sv_DOT_txt=sv.VALID
    )

    def ignored(name: str, files: Mapping[str, Any], floor: int | None) -> list[Any]:
        world.publish(name, write(world, name, files), registry, pack="onco")
        catalog = Catalog(
            world.store, registry=registry, workers=Workers(QueryLimits()), floor=floor
        )
        answer = call(
            catalog, BY_NAME["curation_queue"], json.dumps({"dataset": name, "release": 1}).encode()
        )
        assert not isinstance(answer, list), answer
        found: list[Any] = []

        def walk(node: Any) -> None:
            if isinstance(node, dict):
                if "kind" in node and "message" in node:
                    found.append(node)
                    return
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)

        walk(answer.model_dump(mode="json"))
        return [n for n in found if n["kind"] == "not_proposed"]

    shown = [n for n in ignored("p0", plain, None) if "keys as an earlier row" in json.dumps(n)]
    assert [(n["count"], n["rows"]) for n in shown] == [(1, [4])]
    under = ignored("p5", plain, 5)
    assert under
    assert all(n.get("count") is None and not n.get("rows") for n in under)
    assert not any("keys as an earlier row" in json.dumps(n) for n in under)
    assert ignored("w5", withheld, 5) == []


def test_a_half_only_in_an_ignored_row_is_no_level(world: Any, registry: PackRegistry) -> None:
    """D460 with D455: ``-1.5`` only in a row ignored by the key is no cell of the table: the level
    is not listed and the value map has no ``-1.5`` entry, so ``HOMDEL`` is answered unasserted
    (``test_profiled.test_homdel_compiles_where_a_half_is_only_in_an_ignored_row``)."""
    c = corpus()
    data = c.tsv([c.HEADER, ("TP53", "0", "-2", "NA"), ("tp53", "-1.5", "-1.5", "2")])
    assert read(data).halves == 0
    published = world.publish("hh", write(world, "hh", c.data(data)), registry, pack="onco")
    found = {d.id: d for d in world.store.descriptors(published.manifest)}[CNA_LEVEL]
    assert [v.value for v in found.fields.permissible_values.values] == ["-2", "-1", "1", "2"]
    assert found.fields.maps_to.transform.model_dump(mode="json")["value_map"] == FOUR


def test_a_hostile_file_of_ignored_rows_does_not_grow_memory() -> None:
    """D460 (plan review 2, item 7): a row ignored by the key is decided before its cells' codes are
    built and adds nothing, so a file of a million repeated tiny rows costs CPU, bounded by
    ``import_bytes``, and no memory: the read's peak (past the file's bytes, which the import
    holds) over a million is within 64 KiB of its peak over a thousand."""
    head = b"Hugo_Symbol\tEntrez_Gene_Id\tS1\nQ\t1\t2\n"

    def peak(repeats: int) -> int:
        data = head + b"Q\t1\t0\n" * repeats
        tracemalloc.start()
        try:
            found = cna().read(data, "m.txt", frozenset({"S1"}), ImportLimits())
        finally:
            _, top = tracemalloc.get_traced_memory()
            tracemalloc.stop()
        assert [(i.reason, i.rows) for i in found.ignored] == [("key", repeats)]
        return top

    small = peak(1_000)
    large = peak(1_000_000)
    assert large - small < 64 * 2**10, (small, large)


def test_d460_states_the_rule() -> None:
    """D460's row states what the code does, its figures read from the code and the recordings:
    the cap, the three refusals' texts, the notes (the five lines, the cell count as written, the
    file's line numbers), the recordings' sizes, and no scan; the changelog's v0.8.125 line names
    D460."""
    from aibi.packs.onco import build

    text = (HERE.parents[3] / "SPEC.md").read_text(encoding="utf-8")
    (row,) = [line for line in text.splitlines() if line.startswith("| D460 |")]
    cap = cna().SYMBOL_REPEATS
    assert f"past the {cap:,}th (`SYMBOL_REPEATS`;" in row
    assert f"at most {cap:,} (`SYMBOL_REPEATS`) lookups" in row
    for refusal in (cna().KEY_CROSSED, cna().OTHER_CELLS, cna().TOO_MANY_REPEATS):
        assert f"`{refusal}`" in row, refusal
    assert cna().ROWS_SHOWN == 5
    assert "the first five of their line numbers in the file (`rows`" in row
    assert "cells other than `0` and `NA` as written, unchecked" in row
    assert "other than 0 and NA as written, unchecked" in build.CNA_IGNORED_KEY
    assert f"`{build.CNA_IGNORED_LINES.removeprefix('; ')}`" in row
    for name, alphabet in REPEATS["alphabets"].items():
        assert f"{len(alphabet['ignored']):,}" in row, name
    assert f"the validator errs on {REPEATS['alphabets']['dirty']['ignored'].count('e'):,}" in row
    assert f"on {len(REPEATS['corpus'])} corpus cells" in row
    assert "a test counts the passes over the published symbols and their scans" in row
    (log,) = [line for line in text.splitlines() if line.startswith("- **v0.8.125**")]
    assert "D460" in log


class _CountedCodes(Mapping[str, int]):
    """``cna._CODES``, counting the cells whose code is looked up."""

    def __init__(self, inner: Mapping[str, int]) -> None:
        self.inner = inner
        self.lookups = 0

    def get(self, key: str, default: Any = None) -> Any:
        self.lookups += 1
        return self.inner.get(key, default)

    def __getitem__(self, key: str) -> int:
        self.lookups += 1
        return self.inner[key]

    def __iter__(self) -> Any:
        return iter(self.inner)

    def __len__(self) -> int:
        return len(self.inner)


def test_a_repeated_row_is_decided_before_its_cells_codes_are_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D460 (plan review 2, item 7): a row ignored by its key or by its symbol is decided before the
    codes of its cells are built, so a file of repeated rows costs no lookup of a cell: the lookups
    are the published rows' cells alone, however many rows are ignored, and a repeated row's
    cells (an invalid one among them) are never looked at."""
    counted = _CountedCodes(cna()._CODES)
    monkeypatch.setattr(cna(), "_CODES", counted)
    c = corpus()
    rows = [c.HEADER_E, ("TP53", "7157", "0", "2", "NA"), ("EGFR", "1956", "-2", "0", "NA")]
    rows += [("TP53", "7157", "x", "x", "x")] * 20
    rows += [("TP53", str(9000 + n), "0", "2", "NA") for n in range(20)]
    rows += [("EGFR", "1956", " 2", "x", "")] * 20
    found = read(c.tsv(rows))
    assert [(i.reason, i.rows) for i in found.ignored] == [("key", 40), ("symbol", 20)]
    assert counted.lookups == 2 * 3


class _CountedGenes(list[str]):
    """The published symbols, counting the passes over them and the scans for one."""

    passes = 0
    scans = 0

    def __iter__(self) -> Any:
        type(self).passes += 1
        return super().__iter__()

    def index(self, *args: Any) -> int:
        type(self).scans += 1
        return super().index(*args)


def test_a_symbol_repeat_costs_no_scan_of_the_published_symbols(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D460, code review 1 (MJ1): a row repeating a published symbol finds the published row in a
    dict of the symbols' offsets, built by one pass at the first such row and kept up after it,
    never by a scan (a scan each, with the cap and the published rows, is quadratic in a file of
    millions): no scan at all; one pass more than a file without a symbol repeat makes, however
    many repeats there are; and none more for a file whose repeats are of the key alone."""
    original = cna()._Reading.__init__

    def counting(self: Any, *args: Any, **kwargs: Any) -> None:
        original(self, *args, **kwargs)
        self.genes = _CountedGenes()

    monkeypatch.setattr(cna()._Reading, "__init__", counting)
    c = corpus()
    genes = [f"G{n}" for n in range(300)]
    published = [(gene, "", "0", "2", "NA") for gene in genes]

    def work(rows: list[tuple[str, ...]]) -> tuple[int, int]:
        _CountedGenes.passes = _CountedGenes.scans = 0
        read(c.tsv([c.HEADER_E, *published, *rows]))
        return _CountedGenes.passes, _CountedGenes.scans

    base, scans = work([])
    assert (base > 0, scans) == (True, 0)
    key_only = [("G7", "", "0", "2", "NA")] * 50
    assert work(key_only) == (base, 0)
    by_symbol = [(genes[n % 300], str(100 + n), "0", "2", "NA") for n in range(1, 901)]
    assert work(by_symbol[:1]) == (base + 1, 0)
    assert work(by_symbol) == (base + 1, 0)
    assert work(key_only + by_symbol) == (base + 1, 0)
    late = [
        ("G0", "5", "0", "2", "NA"),
        ("NEW", "", "-2", "1", "NA"),
        ("NEW", "6", "-2", "1", "NA"),
    ]
    found = read(c.tsv([c.HEADER_E, *published, *late]))
    assert [(i.reason, i.rows) for i in found.ignored] == [("symbol", 2)]
    # The dict holds each row's own offset, a row published after its build as well: a repeat of
    # ``NEW`` is compared with ``NEW``'s cells, not the first row's.
    other = [*late[:2], ("NEW", "7", "0", "2", "NA")]
    with pytest.raises(Refused) as raised:
        read(c.tsv([c.HEADER_E, *published, *other]))
    assert [name for name, _ in texts(raised.value)] == ["onco.DUPLICATE_GENE"]
    assert cna().OTHER_CELLS in texts(raised.value)[0][1]


# --- Totality -------------------------------------------------------------------------------------


@settings(max_examples=300, deadline=None)
@given(st.binary(max_size=400))
def test_the_reader_is_total_over_any_bytes(data: bytes) -> None:
    with contextlib.suppress(Refused):
        read(data)


PIECES = ("\t", "\n", "\r", "#", " ", "0", "2", "-1.5", "NA", "S1", "S2", "S9", "TP53", "|")
PIECES += (
    "\ufeff",
    "\xa0",
    "Hugo_Symbol",
    "Entrez_Gene_Id",
    "Cytoband",
    "7157",
    "abc",
    "x",
    "\x00",
)
ALPHABET = st.sampled_from(PIECES)


@settings(max_examples=300, deadline=None)
@given(st.lists(ALPHABET, max_size=40))
def test_the_reader_is_total_over_structured_text(pieces: list[str]) -> None:
    data = corpus().VALID + "".join(pieces).encode()
    with contextlib.suppress(Refused):
        read(data)


ATOMS = ("\t", "\n", "\r", "#", " ", "\ufeff", "\xa0", "\x85", "\ufffe", "\u2028", "\x00")
ATOMS += ("NA", "0", " 0", "-1.5", "S1", "S9", "TP53", "|", "7157", "abc", "x")
RAW = (b"\xed\xa0\x80", b"\xff", b"\xc0\xaf", b"\xef\xbb\xbf")


@pytest.mark.parametrize("seed", range(2))
def test_a_structured_fuzz_through_the_publish_is_total(
    seed: int, world: Any, registry: PackRegistry
) -> None:
    """The matrix mutated by up to four insertions or replacements of the tokens the reader splits
    or judges, published through the store and its gate: every outcome is ``ok`` or one ``onco.``
    refusal, never a raw exception, ``PACK_FAILED`` or a gate refusal. 12 cases a seed, seeded."""
    c = corpus()
    rng = random.Random(seed)
    for index in range(12):
        data = c.VALID
        for _ in range(rng.randint(1, 4)):
            at = rng.randint(0, len(data))
            piece = rng.choice(RAW) if rng.random() < 0.1 else rng.choice(ATOMS).encode()
            end = min(len(data), at + rng.randint(1, 10)) if rng.random() < 0.3 else at
            data = data[:at] + piece + data[end:]
        name = f"f{seed}_{index}"
        try:
            world.publish(name, write(world, name, c.data(data)), registry, pack="onco")
        except ImportRefused as error:
            codes = {str(refusal.code) for refusal in error.refusals}
            assert len(codes) == 1, (data, codes)
            assert all(code_.startswith("onco.") for code_ in codes), (data, codes)


def test_a_refusal_names_no_value() -> None:
    """No refusal's text holds a value the matrix holds: a symbol, a sample id or a cell is named
    by its place alone (D400, D446)."""
    c = corpus()
    secret = "SECRETGENE"
    for data in (
        c.tsv([c.HEADER, (secret, "x", "0", "0")]),
        c.tsv([c.HEADER, (" " + secret, "0", "0", "0")]),
        c.tsv([c.HEADER_E, (secret, "7157", "0", "0", "0"), (secret, "999", "2", "0", "0")]),
        c.tsv([c.HEADER_E, (secret, "7157", "0", "0", "0"), ("7157", "", "2", "0", "0")]),
        c.tsv([("Hugo_Symbol", "S1", secret), (secret, "0", "0")]),
        c.tsv([c.HEADER, (secret, "0", "0", " 2" + secret)]),
    ):
        with pytest.raises(Refused) as raised:
            read(data)
        assert secret not in str(texts(raised.value)), data


# --- The one-file rule ---------------------------------------------------------------------------


def test_a_never_imported_meta_naming_the_matrix_is_refused() -> None:
    """Review r1 minor 9 (live ``meta:log2_same_file``: the reference reads a DISCRETE and a LOG2
    meta naming one file): the CNA file joins Reads(S), so a LOG2 meta naming it, exactly or under
    folding, is refused by phase 9's rule (stricter, an existing item)."""
    paths = _load("paths_oracle")
    study = importlib.import_module("aibi.packs.onco.study")
    for name in ("data_cna.txt", "DATA_CNA.txt", "data_CNA.TXT"):
        files = corpus().study(meta_log2_DOT_txt=corpus().LOG2.format(name).encode())
        entries = {
            path: ("file", content)
            for path, content in files.items()
            if "/" not in path and isinstance(content, bytes)
        }
        _, refusal = paths.discover_listing(study, entries)
        assert refusal is not None, name
        said = paths.said(refusal.message)
        assert said == f"\xabmeta_log2.txt\xbb has a data_filename that {paths.READS}", name


# --- What the published table answers, erasure, a re-import ---------------------------------------


def test_what_the_published_table_answers(world: Any, registry: PackRegistry) -> None:
    """``exists`` of a call (gene TP53, level 2) over the samples, by the reference evaluator: TRUE
    where the matrix calls it, FALSE where it holds ``0`` (assessed, neutral, through the grouped
    coverage), UNKNOWN where it holds ``NA`` or the sample is in no group (D401's answers)."""
    from aibi.core.engine.evaluate import evaluate
    from aibi.core.engine.resolve import resolve
    from aibi.core.schema.loading import load_document

    c = corpus()
    data = c.tsv([c.HEADER, ("TP53", "0", "2", "NA"), ("EGFR", "NA", "0", "2")])
    published = world.publish("q", write(world, "q", c.data(data)), registry, pack="onco")
    release = world.store.load(published.manifest)

    def answers(*where: Mapping[str, Any]) -> dict[str, str]:
        clause = {"kind": "exists", "table": "cna_calls", "where": list(where)}
        written = {
            "aibi": "1",
            "dataset": "q",
            "unit": "samples",
            "cohorts": {"c": {"all": [clause]}},
        }
        import json

        loaded = load_document(json.dumps(written))
        assert loaded.document is not None
        resolved = resolve(loaded.document, {"q": release}, loaded.positions, registry=registry)
        assert resolved.refusals == []
        found = evaluate(resolved.cohorts["c"])
        units = release.rows("samples")
        return {
            str(units.cell(row, "sample_id").value): value.value.value
            for row, value in enumerate(found.values)
        }

    def value(column: str, *values: str) -> dict[str, Any]:
        return {"kind": "value", "column": column, "values": list(values)}

    tp53 = answers(value("cna_calls.gene", "TP53"), value("cna_calls.cna", "2"))
    assert tp53 == {"S1": "FALSE", "S2": "TRUE", "S3": "UNKNOWN"}
    egfr = answers(value("cna_calls.gene", "EGFR"), value("cna_calls.cna", "2"))
    assert egfr == {"S1": "UNKNOWN", "S2": "FALSE", "S3": "TRUE"}


def test_a_re_import_of_the_same_bytes_changes_nothing(world: Any, registry: PackRegistry) -> None:
    c = corpus()
    directory = write(world, "r", c.study())
    world.publish("r", directory, registry, pack="onco")
    with pytest.raises(ImportRefused) as raised:
        world.reimport("r", directory, registry, pack="onco")
    assert [str(r.code) for r in raised.value.refusals] == ["NO_CHANGE"]


def test_erasing_a_sample_with_cna_rows(world: Any, registry: PackRegistry) -> None:
    """Erasing S2, which has CNA calls and an assignment row, is refused while a live release holds
    it; a re-import that drops S2 from the samples but keeps it in the matrix is refused by the
    pack (``UNKNOWN_SAMPLE``); once the matrix and its list drop it too, the erasure goes through
    (D408: the assignment table's sample ids are a link into the samples)."""
    c = corpus()
    base = c.BASE
    world.publish("e", write(world, "e", c.study()), registry, pack="onco")
    with pytest.raises(StoreRefused) as blocked:
        erase(world.store, "e", "samples", ["S2"], "operator:Ada")
    assert str(blocked.value.refusal.code) == "ERASURE_BLOCKED"
    samples = base.SAMPLES.replace(b"P2\tS2\n", b"")
    patients = base.PATIENTS.replace(b"P2\tM\n", b"")
    lists = {
        "case_lists__cases_cna_DOT_txt": c.cna_list(("S1", "S3")),
    }
    kept = c.study(
        data_clinical_sample_DOT_txt=samples, data_clinical_patient_DOT_txt=patients, **lists
    )
    with pytest.raises(ImportRefused) as raised:
        world.reimport("e", write(world, "e", kept), registry, pack="onco")
    assert [str(r.code) for r in raised.value.refusals] == ["onco.UNKNOWN_SAMPLE"]
    clean = c.study(
        data_clinical_sample_DOT_txt=samples,
        data_clinical_patient_DOT_txt=patients,
        data_cna_DOT_txt=c.tsv(
            [("Hugo_Symbol", "S1", "S3"), ("TP53", "0", "NA"), ("EGFR", "-2", "0")]
        ),
        **lists,
    )
    world.reimport("e", write(world, "e", clean), registry, pack="onco")
    erased = erase(world.store, "e", "samples", ["S2"], "operator:Ada")
    assert erased.withdrawn


# --- -1.5 only where the file holds it (pack 0.14.0, D446, D455) ---------------------------------

CNA_LEVEL = "cna_calls.cna"
NO_HALF = ("EGFR", "-2", "-2", "0")
"""``R2`` with its ``-1.5`` cell written ``-2``: the twin matrix holds every other level as
before."""


def _descriptors(world: Any, published: Any) -> dict[str, Any]:
    """Each descriptor as written, without its version and its curation entries' times."""
    found = {}
    for d in world.store.descriptors(published.manifest):
        written = d.model_dump(mode="json", exclude={"version"})
        for entry in written.get("curation", {}).values():
            entry.pop("at", None)
        found[d.id] = written
    return found


def test_the_half_level_is_listed_only_where_the_file_holds_it(
    world: Any, registry: PackRegistry
) -> None:
    """Twin studies, one with a ``-1.5`` cell and one with that cell ``-2``: their descriptors are
    one but for the level column's permissible values and value map (and those fields' curation
    entries), which list ``-1.5`` only in the first (option A: an unasserted map cannot hold a
    level the file never has, so ``HOMDEL`` is refused only where the reading matters)."""
    c = corpus()
    # One source directory for both, so that the datasets' sources are written alike.
    first = write(world, "twin", c.study())
    held = _descriptors(world, world.publish("h", first, registry, pack="onco"))
    twin = c.study(data_cna_DOT_txt=c.tsv([c.HEADER, c.R1, NO_HALF]))
    second = write(world, "twin", twin)
    none = _descriptors(world, world.publish("n", second, registry, pack="onco"))
    assert held.keys() == none.keys()
    assert {key for key in held if held[key] != none[key]} == {CNA_LEVEL}
    one, other = held[CNA_LEVEL], none[CNA_LEVEL]
    fields = {k for k in one["fields"] if one["fields"][k] != other["fields"].get(k)}
    assert fields == {"permissible_values", "maps_to"}
    assert [v["value"] for v in other["fields"]["permissible_values"]["values"]] == [
        "-2",
        "-1",
        "1",
        "2",
    ]
    assert other["fields"]["maps_to"]["transform"] == {
        "value_map": {"-1": "-1", "-2": "-2", "1": "1", "2": "2"}
    }
    entries = {k for k in one["curation"] if one["curation"][k] != other["curation"][k]}
    assert entries <= {"/fields/permissible_values", "/fields/maps_to"}


CONFIRM_MAP = {"op": "confirm", "descriptor": CNA_LEVEL, "pointers": ["/fields/maps_to"]}


def _as_0_13_0(monkeypatch: pytest.MonkeyPatch) -> None:
    """The pack as 0.13.0 declared the level column: all five levels whatever the file holds."""
    build = importlib.import_module("aibi.packs.onco.build")
    importer = importlib.import_module("aibi.packs.onco.importer")
    levels = importlib.import_module("aibi.packs.onco.cna").LEVELS
    monkeypatch.setattr(build, "cna_levels", lambda halves: tuple(levels))
    monkeypatch.setattr(importer, "BY", "importer:onco@0.13.0")


def _level(world: Any, published: Any) -> tuple[Any, ...]:
    found = {d.id: d for d in world.store.descriptors(published.manifest)}[CNA_LEVEL]
    fields = found.fields
    entry = found.curation["/fields/maps_to"]
    return (
        [v.value for v in fields.permissible_values.values],
        fields.maps_to.transform.model_dump(mode="json")["value_map"],
        entry.status,
        entry.by,
        sorted(f"{c.pointer} {c.happened}" for c in published.changes if c.descriptor == CNA_LEVEL),
    )


FIVE = {"-1": "-1", "-1.5": "-2", "-2": "-2", "1": "1", "2": "2"}
FOUR = {"-1": "-1", "-2": "-2", "1": "1", "2": "2"}
PROPOSED = ["/fields/maps_to proposed", "/fields/permissible_values proposed"]
KEPT = ["/fields/maps_to kept", "/fields/permissible_values proposed"]
UPGRADES: Mapping[tuple[bool, bool], tuple[Any, ...]] = {
    (True, True): (["-2", "-1.5", "-1", "1", "2"], FIVE, "asserted", "operator:Ada", []),
    (True, False): (["-2", "-1.5", "-1", "1", "2"], FIVE, "imported", "importer:onco@0.13.0", []),
    (False, True): (["-2", "-1", "1", "2"], FIVE, "asserted", "operator:Ada", KEPT),
    (False, False): (["-2", "-1", "1", "2"], FOUR, "imported", "importer:onco@0.18.0", PROPOSED),
}
"""By (the new file holds ``-1.5``, the curator asserted the map on the 0.13.0 release): the level
column after the re-import by 0.14.0 or later. The assertion carries where ``-1.5`` remains (the
inference is the same). Where it is gone the importer maps four, so the map is asked for (D482), and
here is kept: the key that no cell has any more is a dead one (D241 (f))."""


@pytest.mark.parametrize(("half", "asserted"), list(UPGRADES))
def test_a_0_13_0_release_re_imported_by_0_14_0(
    half: bool, asserted: bool, world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``UPGRADES`` through the real session and re-import; a second re-import of the same bytes
    under 0.14.0 is ``NO_CHANGE``."""
    c = corpus()
    with monkeypatch.context() as patched:
        _as_0_13_0(patched)
        old = world.publish("u", write(world, "u", c.study()), registry, pack="onco")
        assert _level(world, old)[:4] == (
            ["-2", "-1.5", "-1", "1", "2"],
            FIVE,
            "imported",
            "importer:onco@0.13.0",
        )
    if asserted:
        world.curate("u", registry, CONFIRM_MAP)
    files = c.study() if half else c.study(data_cna_DOT_txt=c.tsv([c.HEADER, c.R1, NO_HALF]))
    directory = write(world, "u", files)
    send = functools.partial(world.reimport, "u", directory, registry, pack="onco")
    keeps: dict[str, Any] = {}
    if asserted and not half:
        with pytest.raises(ImportRefused) as raised:
            send()
        assert ends(raised.value.refusals[0]) == ["/fields/maps_to"]
        keeps = keeping([each.model_dump(mode="json") for each in raised.value.refusals])
        keeps["expected"] = world.store.latest("u").manifest
    assert _level(world, send(**keeps)) == UPGRADES[(half, asserted)]
    with pytest.raises(ImportRefused) as raised:
        world.reimport("u", directory, registry, pack="onco")
    assert [str(r.code) for r in raised.value.refusals] == ["NO_CHANGE"]
