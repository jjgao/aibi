"""The SV site table's coverage (SPEC D454, M4.2b-2c-2): what the pack builds, what it notes, what
it refuses and in which order, its cells at their bounds, re-imports, erasure, and the documents
it answers otherwise.

- **What is built**: ``structural_variant_assignment(sample_id, panel)`` from the gene panel
  matrix's ``structural_variants`` cells (never its ``mutations`` cells, which differ here per
  sample), ``structural_variant_groups(panel, gene)`` from every definition, and
  ``cov:structural_variant_sites.sample_id`` on the site table's relationship, scope ``gene``, no
  row-kind filter; their concepts and the SV meta pair.
- **No coverage, and why**: no ``structural_variants`` column (the SV meta's ``gene_panel`` key
  never read), no sample assigned, no definitions, no SV file: the study imports.
- **Notes**: the samples left out by reason and the definitions no SV-assigned sample uses, from
  the matrix and the definitions alone; none from the site rows (two studies that differ only in
  their sites give the pack's same notes).
- **``GENE_SPELLING``** on a site's symbol, at site 1 and site 2, with its line (top lines, CRLF)
  and column, only where the coverage is built; a spelling of no value, an Entrez-only site and an
  alias never refuse.
- **Cells**: each table's bound at one cell either side, counted after the site table's with the
  MAF's and the SV file's, before the CNA matrix's.
- **The order of the refusals**, a test per adjacent pair: the MAF's spelling, the SV reader, the
  site table's cells, the sites' spelling, the coverage's cells, the CNA file.
- **Re-imports and erasure**, and the **document shapes** the coverage refuses
  (``SCOPE_COLUMN_MENTION``) or answers otherwise.
"""

import functools
import importlib
import importlib.util
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.descriptors import CoverageDescriptor, TableDescriptor
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.output import TextSegment
from aibi.core.schema.pack_api import ImportResult, PackRegistry, Refused

HERE = Path(__file__).resolve().parent
COVERAGE = "cov:structural_variant_sites.sample_id"
ASSIGNMENT = "structural_variant_assignment"
GROUPS = "structural_variant_groups"
SITES = "structural_variant_sites"
MISSPELLED = (
    "the gene symbol is a defined gene's but for case, width or invisible code points, and not as "
    "the definition writes it"
)


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"{name}_svcov", HERE / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def panels_corpus() -> ModuleType:
    return _load("panels_corpus")


@functools.cache
def sv_corpus() -> ModuleType:
    return _load("structural_corpus")


def definition(stable: str, genes: Sequence[str]) -> bytes:
    return f"stable_id: {stable}\ndescription: a panel\ngene_list: {chr(9).join(genes)}\n".encode()


DEFINITIONS = {"P1": ("TP53", "KRAS", "ALK", "EML4"), "P2": ("TP53", "KRAS", "ALK")}
MATRIX = (("S1", "P1", "P2"), ("S2", "P2", "P1"), ("S3", "NA", "P1"))
"""Each sample's ``mutations`` and ``structural_variants`` cells, which differ for each."""


def matrix(rows: Sequence[Sequence[str]], header: Sequence[str] | None = None) -> bytes:
    names = header or ("SAMPLE_ID", "mutations", "structural_variants")
    return panels_corpus().tsv([tuple(names), *rows])


def events(*rows: Mapping[str, str], top: bytes = b"", end: str = "\n") -> bytes:
    s = sv_corpus()
    return s.sv([s.row(**row) for row in rows], top=top, end=end)


EML4_ALK: Mapping[str, str] = {"Sample_Id": "S1"}
"""The corpus's first event (EML4 at site 1, ALK at site 2), in S1."""


def study(
    sv: bytes | None = None,
    panels: Mapping[str, Sequence[str]] | None = None,
    rows: Sequence[Sequence[str]] = MATRIX,
    header: Sequence[str] | None = None,
    **over: Any,
) -> dict[str, Any]:
    """The matrix study (S1-S3, the corpus's MAF of two rows) with an SV file (``sv``, by default
    the EML4-ALK event in S1), the matrix ``rows`` under ``header`` and the definitions
    ``panels``."""
    files: dict[str, Any] = {
        "meta_sv_DOT_txt": sv_corpus().META.encode(),
        "data_sv_DOT_txt": events(EML4_ALK) if sv is None else sv,
        "data_gene_panel_matrix_DOT_txt": matrix(rows, header),
    }
    for stable, genes in (DEFINITIONS if panels is None else panels).items():
        files[f"gene_panels__data_gene_panel_{stable}_DOT_txt"] = definition(stable, genes)
    files.update(over)
    return panels_corpus().study(**files)


def directory(root: Path, files: Mapping[str, Any]) -> Path:
    found = root / "study"
    for name, content in files.items():
        target = found / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content if isinstance(content, bytes) else content.encode())
    return found


def message(error: Refused | ImportRefused) -> tuple[str, str]:
    (refusal,) = error.refusals
    said = "".join(
        getattr(s, "text", None) or f"«{getattr(s, 'data', '')}»" for s in refusal.message
    )
    return str(refusal.code), said


def imported(root: Path, files: Mapping[str, Any], limits: ImportLimits | None = None) -> Any:
    """The pack's importer's result for the study ``files``, or its refusal's code and message."""
    from aibi.core.importers.confine import Confinement
    from aibi.core.schema.pack_api import ImportOptions

    onco = importlib.import_module("aibi.packs.onco")
    found = directory(root, files)
    confinement = Confinement.of(root)
    options = ImportOptions(
        dataset="s", reader=confinement, limits=limits or ImportLimits(), at="2026-01-01T00:00:00Z"
    )
    try:
        return onco.PACK.importer.import_source(confinement.confine(found), options)
    except (Refused, ImportRefused) as error:
        return message(error)


def ok(found: Any) -> ImportResult:
    assert not isinstance(found, tuple), found
    return found


def said(note: Any) -> str:
    return "".join(s.text if isinstance(s, TextSegment) else f"<{s.data}>" for s in note.message)


def notes(result: ImportResult) -> list[tuple[str, str | None, str, int | None]]:
    return [(n.kind, n.subject, said(n), n.count) for n in result.notes]


def rows_of(result: ImportResult, table: str) -> tuple[tuple[Any, ...], ...]:
    return result.sources[table].rows  # pyright: ignore[reportAttributeAccessIssue]


def write(world: Any, name: str, files: Mapping[str, Any]) -> Path:
    import shutil

    found = world.root / "imports" / name
    if found.exists():
        shutil.rmtree(found)
    for path, content in files.items():
        target = found / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content if isinstance(content, bytes) else content.encode())
    return found


def descriptors(world: Any, manifest: str) -> dict[str, Any]:
    return {d.id: d for d in world.store.descriptors(manifest)}


# --- What is built --------------------------------------------------------------------------------


def test_the_coverage_its_tables_and_descriptor(world: Any, registry: PackRegistry) -> None:
    """D454: the assignment from the ``structural_variants`` cells (S1 on P2, S2 on P1, S3 on P1,
    where the ``mutations`` cells give S1 P1, S2 P2 and S3 none), the groups every definition's
    genes, both ``coverage`` tables of text columns with their concepts and the SV meta pair, and
    the coverage on the site table's relationship at ``imported``, scope ``gene``, no filter, its
    label ``imported_default`` as the MAF's and the CNA matrix's coverages' (review n1)."""
    published = world.publish("c", write(world, "c", study()), registry, pack="onco")
    found = descriptors(world, published.manifest)
    coverage = found[COVERAGE]
    assert isinstance(coverage, CoverageDescriptor)
    dumped = coverage.model_dump(mode="json")
    assert dumped["fields"] == {
        "relationship": f"rel:{SITES}.sample_id",
        "parents": {
            "assignment": {
                "table": ASSIGNMENT,
                "parent_columns": {"sample_id": "sample_id"},
                "group_column": "panel",
            },
            "groups": {"table": GROUPS, "group_column": "panel", "scope_columns": {"gene": "gene"}},
        },
    }
    evidence = (
        "The study's gene panel definitions (gene_panels/), each sample assigned the panel its "
        "gene panel matrix structural_variants cell names, and the genes each panel lists (D454)"
    )
    for field in ("relationship", "parents"):
        entry = coverage.curation[f"/fields/{field}"]
        assert (entry.status, entry.evidence) == ("imported", evidence)
    assert coverage.label == f"{SITES}.sample_id coverage"
    assert coverage.curation["/label"].status == "imported_default"
    assert set(coverage.curation) == {"/label", "/fields/relationship", "/fields/parents"}
    for table, concept, label in (
        (ASSIGNMENT, "onco:structural_variant_assignment", "Structural variant panel assignments"),
        (GROUPS, "onco:structural_variant_group", "Structural variant panel genes"),
    ):
        descriptor = found[table]
        assert isinstance(descriptor, TableDescriptor)
        assert descriptor.label == label
        assert descriptor.fields.role == "coverage"
        assert descriptor.fields.primary_key is None
        assert descriptor.fields.maps_to is not None
        assert descriptor.fields.maps_to.concept == concept
        assert descriptor.fields.withhold_under_k is None
        assert descriptor.extensions["onco"] == {"meta": "STRUCTURAL_VARIANT:SV"}
        source = descriptor.model_dump(mode="json")["fields"]["source"]
        assert source == {"kind": "pack", "name": table, "original_name": "gene_panels"}
    for column in ("sample_id", "panel"):
        assert found[f"{ASSIGNMENT}.{column}"].fields.datatype == "string"
    for column in ("panel", "gene"):
        assert found[f"{GROUPS}.{column}"].fields.datatype == "string"
    release = world.store.load(published.manifest)

    def rows(table: str) -> list[tuple[str, ...]]:
        return [tuple(str(v.value) for v in r.values()) for r in release.tables[table].rows]

    assert rows(ASSIGNMENT) == [("S1", "P2"), ("S2", "P1"), ("S3", "P1")]
    assert rows("mutation_assignment") == [("S1", "P1"), ("S2", "P2")]
    assert rows(GROUPS) == [(p, g) for p, genes in DEFINITIONS.items() for g in genes]
    assert rows(GROUPS) == rows("mutation_groups")
    assert found["mutation_groups"].fields.maps_to.concept == "onco:mutation_group"


def test_the_left_out_samples_and_the_unused_definitions_are_noted(tmp_path: Path) -> None:
    """D7's reasons over the ``structural_variants`` cells, each counted in a note on the
    assignment table, and the definitions no SV-assigned sample uses, in a note on the groups
    table (the ``mutations`` cells assign P1 and P2, so the MAF's notes are not these). The groups
    are every definition's genes, the unused P2 and P3 included (D454, review n2), and the pack's
    least admitted limit is the core's count of them."""
    c = panels_corpus()
    samples = b"#P\tS\n#p\ts\n#STRING\tSTRING\n#1\t1\nPATIENT_ID\tSAMPLE_ID\n" + b"".join(
        f"P1\tS{i}\n".encode() for i in range(1, 8)
    )
    rows = [
        ("S1", "P1", "P1"),
        ("S2", "P2", "NA"),
        ("S3", "P1", "NA"),
        ("S4", "P2", "WXS"),
        ("S5", "P1", "p1"),
        ("S6", "P2", "P9"),
        ("S7", "NA", "WXS/WGS"),
    ]
    files = study(
        rows=rows,
        panels={**DEFINITIONS, "P3": ("BRAF",)},
        data_clinical_sample_DOT_txt=samples,
        case_lists__cases_sequenced_DOT_txt=c.BASE.case_list(
            "sequenced", [f"S{i}" for i in range(1, 8)]
        ),
    )
    found = ok(imported(tmp_path, files))
    sv = [n for n in notes(found) if n[1] in (ASSIGNMENT, GROUPS, SITES)]
    assert sv == [
        (
            "not_proposed",
            ASSIGNMENT,
            "Samples whose gene panel matrix structural_variants cell is NA, which gives no panel",
            2,
        ),
        (
            "not_proposed",
            ASSIGNMENT,
            "Samples whose gene panel matrix structural_variants cell is WGS, WXS or WXS/WGS, "
            "which cBioPortal reads as every gene and the pack has no definition of",
            2,
        ),
        (
            "not_proposed",
            ASSIGNMENT,
            "Samples whose gene panel matrix structural_variants cell differs from a defined "
            "panel's stable_id only in case, which the pack reads as no definition",
            1,
        ),
        (
            "not_proposed",
            ASSIGNMENT,
            "Samples whose gene panel matrix structural_variants cell names no defined panel",
            1,
        ),
        (
            "not_proposed",
            GROUPS,
            "Gene panel definitions no sample's gene panel matrix structural_variants cell names",
            2,
        ),
    ]
    panels = {**DEFINITIONS, "P3": ("BRAF",)}
    assert rows_of(found, ASSIGNMENT) == (("S1", "P1"),)
    assert rows_of(found, GROUPS) == tuple((p, g) for p, genes in panels.items() for g in genes)
    total = core_count(found)
    ok(imported(tmp_path / "at", files, cells(total)))
    refused = imported(tmp_path / "under", files, cells(total - 1))
    assert refused == (
        "onco.TOO_MANY_CELLS",
        f"«{GROUPS}» takes the study's files past the cells an import may",
    )
    assert rows_of(found, ASSIGNMENT) == (("S1", "P1"),)
    maf = [n for n in notes(found) if n[1] in ("mutation_assignment", "mutation_groups")]
    assert [n[3] for n in maf] == [1, 1]


NO_COLUMN = (
    "The study's gene panel definitions are read, and the structural variant sites have no "
    "coverage: the gene panel matrix has no structural_variants column, so no sample is assigned "
    "a panel for them (a gene_panel key of the SV meta file is never read)"
)
NO_SAMPLE = (
    "The study's gene panel definitions are read, and the structural variant sites have no "
    "coverage: no sample's gene panel matrix structural_variants cell is a defined stable_id, so "
    "no sample is assigned a panel for them"
)


def test_no_column_no_sample_or_no_definitions_gives_no_coverage(tmp_path: Path) -> None:
    """A matrix with no ``structural_variants`` column (with or without a ``gene_panel`` key in
    the SV meta), or no sample's SV cell a defined id, imports with the MAF's coverage and none of
    the sites, and one note says why, naming no value; with no definitions, or no SV file, there
    is no note of it. Never a refusal (decision 2)."""
    no_column = study(header=("SAMPLE_ID", "mutations"), rows=[r[:2] for r in MATRIX])
    keyed = {
        **no_column,
        "meta_sv.txt": sv_corpus().META.encode() + b"gene_panel: P1\n",
    }
    for index, files in enumerate((no_column, keyed)):
        found = ok(imported(tmp_path / f"n{index}", files))
        ids = {d.id for d in found.descriptors}
        assert {COVERAGE, ASSIGNMENT, GROUPS} & ids == set()
        assert {"cov:mutations.tumor_sample_barcode", SITES} <= ids
        assert [n for n in notes(found) if n[1] == SITES] == [
            ("not_proposed", SITES, NO_COLUMN, None)
        ]
    nobody = study(rows=[("S1", "P1", "NA"), ("S2", "P2", "p2"), ("S3", "NA", "NA")])
    found = ok(imported(tmp_path / "nobody", nobody))
    assert COVERAGE not in {d.id for d in found.descriptors}
    assert [n for n in notes(found) if n[1] in (SITES, ASSIGNMENT, GROUPS)] == [
        (
            "not_proposed",
            ASSIGNMENT,
            "Samples whose gene panel matrix structural_variants cell is NA, which gives no panel",
            2,
        ),
        (
            "not_proposed",
            ASSIGNMENT,
            "Samples whose gene panel matrix structural_variants cell differs from a defined "
            "panel's stable_id only in case, which the pack reads as no definition",
            1,
        ),
        ("not_proposed", SITES, NO_SAMPLE, None),
    ]
    bare = {k: v for k, v in study().items() if not k.startswith("gene_panels")}
    found = ok(imported(tmp_path / "bare", bare))
    assert {COVERAGE, ASSIGNMENT, "cov:mutations.tumor_sample_barcode"} & {
        d.id for d in found.descriptors
    } == set()
    assert not [n for n in notes(found) if n[1] in (SITES, ASSIGNMENT, GROUPS)]
    no_sv = study(header=("SAMPLE_ID", "mutations"), rows=[r[:2] for r in MATRIX])
    del no_sv["meta_sv.txt"], no_sv["data_sv.txt"]
    found = ok(imported(tmp_path / "nosv", no_sv))
    assert not [n for n in notes(found) if n[1] in (SITES, ASSIGNMENT, GROUPS)]
    assert SITES not in {d.id for d in found.descriptors}


def test_no_note_follows_the_site_rows(tmp_path: Path) -> None:
    """D451's pack duty: studies that differ only in their sites (none, on panel, off panel, in an
    unassigned sample, spelled as no value, Entrez-only, a germline or missing status) give the
    pack's importer the same notes and the same descriptors but the event table's D228 datatypes
    (which the event table, not the site table, serves), and the same coverage tables; so do
    they where the coverage is absent (no ``structural_variants`` column, no sample assigned)."""
    variants = [
        [EML4_ALK],
        [{"Sample_Id": "S2", "Site1_Hugo_Symbol": "RET", "Site2_Hugo_Symbol": "KIF5B"}],
        [{"Sample_Id": "S3", "Site1_Hugo_Symbol": "", "SV_Status": "NA"}],
        [{"Sample_Id": "S1", "Site2_Hugo_Symbol": "Unknown", "SV_Status": "GERMLINE"}],
        [EML4_ALK, {"Sample_Id": "S2", "Site1_Hugo_Symbol": "0", "SV_Status": ""}],
        [EML4_ALK, EML4_ALK, {"Sample_Id": "S3", "Site2_Hugo_Symbol": "RET"}],
    ]
    shapes = {
        "built": {},
        "narrow": {"header": ("SAMPLE_ID", "mutations"), "rows": [r[:2] for r in MATRIX]},
        "nobody": {"rows": [(s, m, "NA") for s, m, _ in MATRIX]},
    }
    for shape, over in shapes.items():
        seen = []
        for index, rows in enumerate(variants):
            files = study(sv=events(*rows), **over)
            found = ok(imported(tmp_path / shape / f"v{index}", files))
            coverage = {t: rows_of(found, t) for t in (ASSIGNMENT, GROUPS) if t in found.sources}
            kept = [
                d.model_dump(mode="json", exclude={"curation"})
                for d in found.descriptors
                if not d.id.startswith("structural_variants.")
            ]
            seen.append((notes(found), coverage, kept))
        assert all(item == seen[0] for item in seen[1:]), shape
        assert bool(seen[0][1]) == (shape == "built"), shape


# --- GENE_SPELLING on the sites -------------------------------------------------------------------


def columns() -> tuple[str, ...]:
    return sv_corpus().COLUMNS


def test_a_site_spelled_otherwise_refuses_a_built_coverage(tmp_path: Path) -> None:
    """A site whose symbol is a defined gene's but for case, width or invisible code points
    refuses ``GENE_SPELLING`` where the coverage is built, whether or not the assignment lists its
    sample (S3 with an ``NA`` cell, or in no row of the matrix: the check is on the file's
    symbols), naming the event's data line (after the
    top lines and the header, whatever the line ends) and the site's symbol column; the first in
    the file's order (site 1 before site 2, an earlier event before a later)."""
    site1 = columns().index("Site1_Hugo_Symbol") + 1
    site2 = columns().index("Site2_Hugo_Symbol") + 1
    other = {"Sample_Id": "S2", "Site1_Hugo_Symbol": "TP53", "Site2_Hugo_Symbol": "KRAS"}
    cases = [
        ("alk at site 2", events({"Site2_Hugo_Symbol": "alk"}), 2, site2),
        ("eml4 at site 1", events({"Site1_Hugo_Symbol": "eml4"}), 2, site1),
        ("fullwidth", events(other, {"Site1_Hugo_Symbol": "\uff21\uff2c\uff2b"}), 3, site1),
        ("zero width", events(other, other, {"Site2_Hugo_Symbol": "AL\u200bK"}), 4, site2),
        ("top lines", events(other, {"Site2_Hugo_Symbol": "Alk"}, top=b"#a\n#b\n"), 5, site2),
        ("crlf", events(other, {"Site2_Hugo_Symbol": "Alk"}, end="\r\n"), 3, site2),
        ("cr", events(other, other, {"Site1_Hugo_Symbol": "tp53"}, end="\r"), 4, site1),
        (
            "first of two",
            events({"Site2_Hugo_Symbol": "aLK"}, {"Site1_Hugo_Symbol": "eml4"}),
            2,
            site2,
        ),
        (
            "site 1 first",
            events({"Site1_Hugo_Symbol": "Eml4", "Site2_Hugo_Symbol": "aLK"}),
            2,
            site1,
        ),
    ]
    for index, (name, data, line, column) in enumerate(cases):
        found = imported(tmp_path / f"c{index}", study(sv=data))
        expected = f"«data_sv.txt» line {line}, column {column}: {MISSPELLED}"
        assert found == ("onco.GENE_SPELLING", expected), name
    in_s3 = events(other, {"Sample_Id": "S3", "Site2_Hugo_Symbol": "alk"})
    left_out = [
        ("S3's cell NA", study(sv=in_s3, rows=LEFT_OUT_MATRIX)),
        ("S3 in no matrix row", study(sv=in_s3, rows=MATRIX[:2])),
    ]
    for index, (name, files) in enumerate(left_out):
        found = imported(tmp_path / f"l{index}", files)
        expected = f"«data_sv.txt» line 3, column {site2}: {MISSPELLED}"
        assert found == ("onco.GENE_SPELLING", expected), name
    alias_like = [
        {"Site2_Hugo_Symbol": "ALKX"},
        {"Site2_Hugo_Symbol": "MLL2"},
        {"Site1_Hugo_Symbol": "NA", "Site1_Entrez_Gene_Id": "27436"},
        {"Site1_Hugo_Symbol": "Unknown"},
        {"Site1_Hugo_Symbol": "0"},
        {"Site1_Hugo_Symbol": "", "Site1_Entrez_Gene_Id": "27436"},
    ]
    for index, row in enumerate(alias_like):
        ok(imported(tmp_path / f"a{index}", study(sv=events(row))))
    misspelled = events({"Site2_Hugo_Symbol": "alk"})
    absent = study(sv=misspelled, header=("SAMPLE_ID", "mutations"), rows=[r[:2] for r in MATRIX])
    ok(imported(tmp_path / "absent", absent))
    nobody = study(sv=misspelled, rows=[(s, m, "NA") for s, m, _ in MATRIX])
    ok(imported(tmp_path / "nobody", nobody))
    bare = {k: v for k, v in study(sv=misspelled).items() if not k.startswith("gene_panels")}
    ok(imported(tmp_path / "bare", bare))


LEFT_OUT_MATRIX = (("S1", "P1", "P2"), ("S2", "P2", "P1"), ("S3", "P1", "NA"))
"""S1 and S2 SV-assigned; S3's ``structural_variants`` cell is ``NA``, so the assignment leaves it
out; a fourth sample, S9, is in no row of the matrix."""


def captured(root: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, ...]:
    """The arguments the importer hands ``genepanels.sv_coverage`` for the study of
    ``LEFT_OUT_MATRIX`` (one correctly spelled event in S1, the coverage built)."""
    genepanels = importlib.import_module("aibi.packs.onco.genepanels")
    original = genepanels.sv_coverage
    found: list[tuple[Any, ...]] = []

    def keep(*args: Any) -> Any:
        found.append(args)
        return original(*args)

    with monkeypatch.context() as patched:
        patched.setattr(genepanels, "sv_coverage", keep)
        ok(imported(root, study(rows=LEFT_OUT_MATRIX)))
    (args,) = found
    return args


def test_the_sites_spelling_over_the_symbol_model_s_classes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, symbol_model: ModuleType
) -> None:
    """A brute force of ``GENE_SPELLING`` on the sites (D454, review m1, m2), calling
    ``genepanels.sv_coverage`` directly with the arguments of one real import and synthetic site
    rows: a code point of every class of the symbol model at four places around a defined gene
    (before, after, inside, after its lower case), sampled over the whole code space (every code
    point below U+3000, then a stride), with case and width variants, at site 1 and site 2, in an
    assigned sample, a sample the assignment leaves out (``NA``) and a sample the matrix does not
    list. It refuses exactly where the symbol is no defined gene as written and the model's N of it
    is a defined gene's lower case, naming the event's line (after one correct event) and the
    site's symbol column; else the coverage is built."""
    from dataclasses import replace

    genepanels = importlib.import_module("aibi.packs.onco.genepanels")
    found, matrix, files, sites, limits, before = captured(tmp_path / "c", monkeypatch)
    defined = found.defined
    lowered = {gene.lower() for gene in defined.listed}
    names = [column.name for column in files[1].columns]
    line = files[1].settings.skip_rows + 3
    correct = sites.rows[:2]
    removed = frozenset(
        p
        for p in range(symbol_model.LAST + 1)
        if not 0xD800 <= p <= 0xDFFF and symbol_model.removable(p)
    )
    points = [p for p in range(0x3000) if not 0xD800 <= p <= 0xDFFF]
    points += list(range(0x3000, symbol_model.LAST + 1, 97))
    points += [
        0x2800,
        0x200B,
        0xFEFF,
        0xAD,
        0x034F,
        0xFE0F,
        0xE0100,
        0x3164,
        0x212A,
        0x0301,
        0xE0001,
    ]
    points = [p for p in points if not 0xD800 <= p <= 0xDFFF]
    places = ("{c}ALK", "ALK{c}", "AL{c}K", "alk{c}")
    symbols = [place.format(c=chr(p)) for p in points for place in places]
    symbols += ["alk", "Alk", "aLK", "eml4", "Eml4", "tp53", "\uff21\uff2c\uff2b", "ALK", "EML4"]
    symbols += ["ALK ", " ALK", "\u00a0ALK", "ALKX", "MLL2", "", "NA", "Unknown", "0", "na"]
    samples = ("S1", "S3", "S9")
    counts = {"refused": 0, "built": 0}
    refused: set[tuple[str, int]] = set()
    for index, symbol in enumerate(symbols):
        site = 1 + index % 2
        sample = samples[(index // 2) % 3]
        pair = (symbol, "KRAS") if site == 1 else ("KRAS", symbol)
        rows = (*correct, (sample, 1, pair[0], "SOMATIC"), (sample, 2, pair[1], "SOMATIC"))
        expected = symbol not in defined.listed and symbol_model.normal(symbol, removed) in lowered
        try:
            genepanels.sv_coverage(found, matrix, files, replace(sites, rows=rows), limits, before)
        except Exception as error:
            code, said = message(error)  # pyright: ignore[reportArgumentType]
            column = names.index(f"Site{site}_Hugo_Symbol") + 1
            assert (code, said) == (
                "onco.GENE_SPELLING",
                f"\u00ab{files[1].name}\u00bb line {line}, column {column}: {MISSPELLED}",
            ), (symbol, sample, site)
            assert expected, (symbol, sample, site)
            counts["refused"] += 1
            refused.add((sample, site))
        else:
            assert not expected, (symbol, sample, site)
            counts["built"] += 1
    assert refused == {(sample, site) for sample in samples for site in (1, 2)}
    assert counts["refused"] > 500
    assert counts["built"] > 50000


def test_a_padded_symbol_the_reader_accepts_is_read_folded(tmp_path: Path) -> None:
    """D445 reads a padded symbol as written where its trimmed value is a value; folded (edge
    spaces and invisible code points trimmed) it is a defined gene's, so the coverage refuses it,
    as D454 states."""
    found = imported(tmp_path / "p", study(sv=events({"Site2_Hugo_Symbol": "ALK "})))
    assert found == (
        "onco.GENE_SPELLING",
        f"«data_sv.txt» line 2, column {columns().index('Site2_Hugo_Symbol') + 1}: {MISSPELLED}",
    )


# --- Cells ----------------------------------------------------------------------------------------


def cells(count: int) -> ImportLimits:
    return ImportLimits(import_cells=count)


def core_count(found: ImportResult) -> int:
    """The least ``import_cells`` the core's own count admits for the result."""
    from aibi.core.importers import checks as core_checks

    low, high = 1, 10**6
    while low < high:
        middle = (low + high) // 2
        try:
            core_checks._limits(found, cells(middle))  # pyright: ignore[reportPrivateUsage]
        except Exception:
            low = middle + 1
        else:
            high = middle
    return low


def test_each_table_s_cells_at_its_bound(tmp_path: Path) -> None:
    """The pack counts the coverage's cells as the core does (two a row of each table), after the
    site table's with the MAF's and the SV file's: at the study's total the import passes, one
    under it the groups table is ``TOO_MANY_CELLS``; at the total less the groups' cells the
    groups table still is, one under that the assignment table is (each bound at one either
    side, so that a count that leaves out the MAF's, the SV file's or the site table's cells, or
    either table's, reads otherwise)."""
    files = study()
    whole = ok(imported(tmp_path / "w", files, cells(10**6)))
    total = core_count(whole)
    groups = 2 * sum(len(g) for g in DEFINITIONS.values())
    assignment = 2 * len(MATRIX)
    assert (len(rows_of(whole, GROUPS)), len(rows_of(whole, ASSIGNMENT))) == (7, 3)
    ok(imported(tmp_path / "at", files, cells(total)))
    named = "takes the study's files past the cells an import may"
    assert imported(tmp_path / "g", files, cells(total - 1)) == (
        "onco.TOO_MANY_CELLS",
        f"«{GROUPS}» {named}",
    )
    assert imported(tmp_path / "g2", files, cells(total - groups)) == (
        "onco.TOO_MANY_CELLS",
        f"«{GROUPS}» {named}",
    )
    assert imported(tmp_path / "s", files, cells(total - groups - 1)) == (
        "onco.TOO_MANY_CELLS",
        f"«{ASSIGNMENT}» {named}",
    )
    assert imported(tmp_path / "s2", files, cells(total - groups - assignment)) == (
        "onco.TOO_MANY_CELLS",
        f"«{ASSIGNMENT}» {named}",
    )
    found = imported(tmp_path / "s3", files, cells(total - groups - assignment - 1))
    assert found[0] == "onco.TOO_MANY_CELLS"
    assert found[1].startswith("«data_sv.txt»"), found
    absent = study(header=("SAMPLE_ID", "mutations"), rows=[r[:2] for r in MATRIX])
    without = core_count(ok(imported(tmp_path / "x", absent, cells(10**6))))
    assert without == total - groups - assignment - len(MATRIX)  # the matrix's own column


def test_the_coverage_s_cells_come_before_the_cna_matrix_s(tmp_path: Path) -> None:
    """With a CNA file, the limit one under the study's total refuses the CNA reader
    (``TOO_MANY_CELLS`` naming its file), the coverage's cells counted before its own."""
    c = panels_corpus()
    files = study(
        meta_cna_DOT_txt=c.CNA_META,
        data_cna_DOT_txt=c.CNA,
        case_lists__cases_cna_DOT_txt=c.CNA_LIST,
    )
    whole = ok(imported(tmp_path / "w", files, cells(10**6)))
    low, high = 1, 10**6
    while low < high:
        middle = (low + high) // 2
        if isinstance(imported(tmp_path / f"t{middle}", files, cells(middle)), tuple):
            low = middle + 1
        else:
            high = middle
    assert low == core_count(whole)
    found = imported(tmp_path / "under", files, cells(low - 1))
    assert found[0] == "onco.TOO_MANY_CELLS"
    assert found[1].startswith("«data_cna.txt»"), found


def test_an_absent_coverage_counts_no_cells(tmp_path: Path) -> None:
    """Where the coverage is absent (no ``structural_variants`` column, or no sample assigned),
    its tables are not built and the pack counts none of their cells before the CNA matrix's: the
    least limit the importer admits is the core's own count of what it returns."""
    c = panels_corpus()
    cna = {
        "meta_cna_DOT_txt": c.CNA_META,
        "data_cna_DOT_txt": c.CNA,
        "case_lists__cases_cna_DOT_txt": c.CNA_LIST,
    }
    narrow = study(header=("SAMPLE_ID", "mutations"), rows=[r[:2] for r in MATRIX], **cna)
    nobody = study(rows=[(s, m, "NA") for s, m, _ in MATRIX], **cna)
    for name, files in (("narrow", narrow), ("nobody", nobody)):
        whole = ok(imported(tmp_path / name / "w", files, cells(10**6)))
        assert COVERAGE not in {d.id for d in whole.descriptors}, name
        total = core_count(whole)
        ok(imported(tmp_path / name / "at", files, cells(total)))
        found = imported(tmp_path / name / "under", files, cells(total - 1))
        assert found[0] == "onco.TOO_MANY_CELLS", (name, found)
        assert found[1].startswith("«data_cna.txt»"), (name, found)


# --- The order of the refusals --------------------------------------------------------------------


def test_the_order_of_the_refusals(tmp_path: Path) -> None:
    """A test per adjacent pair of D454's order: the MAF's ``GENE_SPELLING`` before the SV
    reader's refusal; the SV reader's before the sites' spelling; the site table's cells before
    the sites' spelling; the sites' spelling before the coverage's cells; the coverage's cells
    before the CNA reader's; the sites' spelling before a CNA file's refusal."""
    c = panels_corpus()
    misspelled = events({"Site2_Hugo_Symbol": "alk"})
    maf_corpus = c.BASE
    bad_maf = maf_corpus.maf([maf_corpus.R1, {**maf_corpus.R2, "Hugo_Symbol": "kras"}])
    unknown = events({"Sample_Id": "S9"})
    found = imported(tmp_path / "a", study(sv=unknown, data_mutations_DOT_txt=bad_maf))
    assert found[0] == "onco.GENE_SPELLING", found
    assert "data_mutations.txt" in found[1], found
    both = events({"Site2_Hugo_Symbol": "alk"}, {"Sample_Id": "S9"})
    assert imported(tmp_path / "b", study(sv=both))[0] == "onco.UNKNOWN_SAMPLE"
    plain = ok(imported(tmp_path / "p", study(), cells(10**6)))
    total = core_count(plain)
    coverage = 2 * len(MATRIX) + 2 * sum(len(g) for g in DEFINITIONS.values())
    site_cells = 4 * 2
    found = imported(tmp_path / "c", study(sv=misspelled), cells(total - coverage - 1))
    assert found[0] == "onco.TOO_MANY_CELLS", found
    assert found[1].startswith("«data_sv.txt»"), found
    found = imported(tmp_path / "c2", study(sv=misspelled), cells(total - coverage))
    assert found[0] == "onco.GENE_SPELLING", found
    found = imported(tmp_path / "d", study(sv=misspelled), cells(total - 1))
    assert found[0] == "onco.GENE_SPELLING", found
    assert site_cells < coverage
    cna = {
        "meta_cna_DOT_txt": c.CNA_META,
        "case_lists__cases_cna_DOT_txt": c.CNA_LIST,
    }
    with_cna = study(data_cna_DOT_txt=c.CNA, **cna)
    full = core_count(ok(imported(tmp_path / "f", with_cna, cells(10**6))))
    cna_cells = full - total
    found = imported(tmp_path / "e", with_cna, cells(full - cna_cells - 1))
    assert found == (
        "onco.TOO_MANY_CELLS",
        f"«{GROUPS}» takes the study's files past the cells an import may",
    )
    broken = study(sv=misspelled, data_cna_DOT_txt=b"Hugo_Symbol\tS1\nTP53\tx\n", **cna)
    assert imported(tmp_path / "g", broken)[0] == "onco.GENE_SPELLING"
    assert imported(tmp_path / "h", study(data_cna_DOT_txt=b"Hugo_Symbol\tS1\nTP53\tx\n", **cna))[
        0
    ].startswith("onco.")


# --- Re-imports, erasure --------------------------------------------------------------------------


def as_pack_0120(monkeypatch: pytest.MonkeyPatch) -> None:
    """The pack as 0.12.0 imported a study: the site table, no coverage of it."""
    genepanels = importlib.import_module("aibi.packs.onco.genepanels")
    importer = importlib.import_module("aibi.packs.onco.importer")
    monkeypatch.setattr(genepanels, "sv_coverage", lambda *args: None)
    monkeypatch.setattr(importer, "BY", "importer:onco@0.12.0")


def test_the_re_import_paths(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Through the real ``reimport_dataset``: a study 0.12.0 imported, re-imported by 0.13.0 on
    the same bytes, gains the coverage and its two tables (new, taken as new); the same bytes
    again are ``NO_CHANGE``; one whose coverage an operator relabelled, re-imported without the
    ``structural_variants`` column, keeps no coverage of the sites and the MAF's; without the SV
    file, and with the withheld site table given up by name (D472), no site table, no coverage, no
    assignment."""
    files = study()
    with monkeypatch.context() as patched:
        as_pack_0120(patched)
        first = world.publish("r", write(world, "r", files), registry, pack="onco")
    assert COVERAGE not in descriptors(world, first.manifest)
    gained = world.reimport("r", write(world, "r", files), registry, pack="onco")
    found = descriptors(world, gained.manifest)
    assert {COVERAGE, ASSIGNMENT, GROUPS} <= set(found)
    assert found[COVERAGE].curation["/fields/parents"].status == "imported"
    with pytest.raises(ImportRefused) as same:
        world.reimport("r", write(world, "r", files), registry, pack="onco")
    assert [str(r.code) for r in same.value.refusals] == ["NO_CHANGE"]
    world.curate(
        "r",
        registry,
        {"op": "set", "descriptor": COVERAGE, "pointer": "/label", "value": "SV coverage"},
    )
    latest = world.store.latest("r")
    assert latest is not None
    assert descriptors(world, latest.manifest)[COVERAGE].label == "SV coverage"
    narrow = study(header=("SAMPLE_ID", "mutations"), rows=[r[:2] for r in MATRIX])
    dropped = world.reimport("r", write(world, "r", narrow), registry, pack="onco")
    found = descriptors(world, dropped.manifest)
    assert {COVERAGE, ASSIGNMENT, GROUPS} & set(found) == set()
    assert {"cov:mutations.tumor_sample_barcode", SITES} <= set(found)
    world.reimport("r", write(world, "r", files), registry, pack="onco")
    no_sv = {k: v for k, v in narrow.items() if k not in ("meta_sv.txt", "data_sv.txt")}
    gone = world.reimport("r", write(world, "r", no_sv), registry, pack="onco", gives_up=[SITES])
    found = descriptors(world, gone.manifest)
    assert {COVERAGE, ASSIGNMENT, GROUPS, SITES} & set(found) == set()
    assert "cov:mutations.tumor_sample_barcode" in found


def test_equal_assignments_are_not_a_copy_of_one_that_is_withheld(
    world: Any, registry: PackRegistry
) -> None:
    """A panel study whose samples have one panel for mutations and structural variants: its two
    assignment tables have the same bytes, before and after they change. With either withheld, a
    re-import asks for nothing (D472): the other one had those rows before, and showed them."""
    from aibi.packs.onco import genepanels

    equal = genepanels.MUTATION_ASSIGNMENT, ASSIGNMENT

    def read(manifest: str) -> tuple[str, str]:
        held = world.store.manifest(manifest)
        hashes = {source.name: source.hash for source in held.sources}
        found = {table.id: hashes[table.source] for table in held.tables if table.id in equal}
        return found[equal[0]], found[equal[1]]

    first = study(rows=(("S1", "P1", "P1"), ("S2", "P2", "P2")))
    then = study(rows=(("S1", "P2", "P2"), ("S2", "P2", "P2")))
    for name, table in zip(("m", "s"), equal, strict=True):
        before = world.publish(name, write(world, name, first), registry, pack="onco")
        flag = {"op": "set", "descriptor": table, "pointer": "/fields/withhold_under_k"}
        world.curate(name, registry, {**flag, "value": True})
        after = world.reimport(name, write(world, name, then), registry, pack="onco")
        (one, other), (changed, too) = read(before.manifest), read(after.manifest)
        assert one == other != changed == too
        found = descriptors(world, after.manifest)
        assert [found[each].fields.withhold_under_k for each in equal] == [
            True if each == table else None for each in equal
        ]


def test_erasing_a_sample_with_an_assignment_row(world: Any, registry: PackRegistry) -> None:
    """The assignment's ``sample_id`` links to the samples (D408): erasing S3 (SV-assigned, its
    ``mutations`` cell ``NA``, no site) is refused while a release holds it; once a re-import
    drops S3 from the samples, the matrix and the list, the erasure goes through. The groups'
    ``gene`` links nothing."""
    from aibi.core.store.erasure import erase
    from aibi.core.store.store import StoreRefused

    c = panels_corpus()
    world.publish("e", write(world, "e", study()), registry, pack="onco")
    with pytest.raises(StoreRefused) as blocked:
        erase(world.store, "e", "samples", ["S3"], "operator:Ada")
    assert str(blocked.value.refusal.code) == "ERASURE_BLOCKED"
    cleaned = study(
        rows=MATRIX[:2],
        data_clinical_sample_DOT_txt=c.BASE.SAMPLES.replace(b"P3\tS3\n", b""),
        data_clinical_patient_DOT_txt=c.BASE.PATIENTS.replace(b"P3\tF\n", b""),
        case_lists__cases_sequenced_DOT_txt=c.BASE.case_list("sequenced", ["S1", "S2"]),
    )
    world.reimport("e", write(world, "e", cleaned), registry, pack="onco")
    assert erase(world.store, "e", "samples", ["S3"], "operator:Ada").withdrawn


# --- The documents the coverage refuses or answers otherwise --------------------------------------


def counts(release: Any, clause: Mapping[str, Any], registry: PackRegistry) -> str:
    """A cohort of one clause at the samples: ``T<n> F<n> U<n>``, or its refusal codes."""
    from aibi.core.engine.evaluate import evaluate
    from aibi.core.engine.resolve import resolve
    from aibi.core.schema.loading import load_document

    written = {"aibi": "1", "dataset": "d", "unit": "samples", "cohorts": {"c": {"all": [clause]}}}
    loaded = load_document(json.dumps(written))
    assert loaded.document is not None, loaded.refusals
    found = resolve(loaded.document, {"d": release}, loaded.positions, registry=registry)
    if found.refusals:
        return ",".join(sorted({str(r.code) for r in found.refusals}))
    values = [v.value.value for v in evaluate(found.cohorts["c"]).values]
    return f"T{values.count('TRUE')} F{values.count('FALSE')} U{values.count('UNKNOWN')}"


def gene(values: Sequence[str], negate: bool = False) -> dict[str, Any]:
    found: dict[str, Any] = {"kind": "value", "column": f"{SITES}.gene", "values": list(values)}
    if negate:
        found["negate"] = True
    return found


def exists(where: list[Any], **more: Any) -> dict[str, Any]:
    return {"kind": "exists", "table": SITES, "where": where, **more}


SHAPES: Mapping[str, tuple[dict[str, Any], str, str]] = {
    "an any of gene clauses": (
        exists([{"any": [gene(["TP53"]), gene(["ALK"])]}]),
        "T1 F0 U2",
        "SCOPE_COLUMN_MENTION",
    ),
    "a negated gene": (exists([gene(["TP53"], negate=True)]), "T1 F0 U2", "SCOPE_COLUMN_MENTION"),
    "not a gene": (exists([{"not": gene(["TP53"])}]), "T1 F0 U2", "SCOPE_COLUMN_MENTION"),
    "every with a gene": (
        exists([gene(["ALK"])], quantifier="every"),
        "T0 F1 U2",
        "SCOPE_COLUMN_MENTION",
    ),
    "its rewrite, one list": (exists([gene(["TP53", "ALK"])]), "T1 F0 U2", "T1 F2 U0"),
    "min_count 2": (exists([gene(["ALK"])], min_count=2), "T0 F0 U3", "T0 F3 U0"),
    "no gene": (exists([]), "T1 F0 U2", "T1 F2 U0"),
}
"""Each shape over the site table (one EML4-ALK event in S1; every sample SV-assigned), its counts
at 0.12.0 and its counts or refusal at 0.13.0 (D454's list, review M4)."""


def test_the_document_shapes_the_coverage_refuses_or_answers_otherwise(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Four shapes 0.12.0 answers are refused ``SCOPE_COLUMN_MENTION`` once the coverage exists
    (an ``any`` of gene clauses, a negated gene, ``not`` a gene, ``every`` with a gene), each with
    its rewrite answered; ``min_count`` counts site rows and closes FALSE; a question naming no
    gene closes FALSE (``SCOPE_PARTIAL``) on assigned samples with no row."""
    with monkeypatch.context() as patched:
        as_pack_0120(patched)
        before = world.publish("o", write(world, "o", study()), registry, pack="onco")
    after = world.publish("n", write(world, "n", study()), registry, pack="onco")
    old, new = world.store.load(before.manifest), world.store.load(after.manifest)
    for name, (clause, was, now) in SHAPES.items():
        assert (counts(old, clause, registry), counts(new, clause, registry)) == (was, now), name
