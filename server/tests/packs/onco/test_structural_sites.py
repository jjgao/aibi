"""The structural variant site table (M4.2b-2c-1, SPEC D452): two rows an event, made by a second
pass over the SV file's bytes (``structural_sites``), declared from the format and withheld under
*k* (D451).

- **Fidelity:** an independent byte-level model of the table over generated SV files; ordered
  parity with the event table the core publishes (rows ``2i`` and ``2i + 1`` are event ``i``'s
  site 1 and site 2) over the structural corpus's accepted cells, a fuzz and published
  releases; the two rows of an event share their sample id and status objects; the spellings of
  no value, padded and whitespace-only genes and a header without a site's symbol.
- **What is declared:** the table, its columns, relationship, concept, flag and curation entries
  (a literal of the six descriptors), the event table unflagged and a site-less build's, and the
  notes, which say nothing of it.
- **Disclosure:** the class test (every whole served surface under *k* = 2 to 5) is in
  ``siteclass/``, under its own marker and CI job; the notes and the descriptors are here.
- **Cells, order and re-imports:** every bound below a study's least is the pack's refusal, the
  least the core's own count and the site pass's band its table's cells; the site cells counted
  before the CNA file's; the site pass's
  refusal after every SV reader refusal and before the CNA file's; re-imports from 0.11.0, of the
  same bytes, without the SV file, and the flag kept (D451) against importers that drop it.
"""

import functools
import importlib
import importlib.util
import itertools
import json
import random
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from aibi.core.importers.checks import _cells as core_cells  # pyright: ignore[reportPrivateUsage]
from aibi.core.importers.checks import run_importer
from aibi.core.importers.confine import Confinement
from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    Descriptor,
    RelationshipDescriptor,
    TableDescriptor,
)
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.output import TextSegment
from aibi.core.schema.pack_api import ImportOptions, ImportResult, PackRegistry, Refused
from aibi.core.store.sources import TextSource, TypedSource, parse_text

HERE = Path(__file__).resolve().parent
AT = "2026-01-01T00:00:00Z"
SITES = "structural_variant_sites"
EVENTS = "structural_variants"
NULL = frozenset({"", "NA", "Unknown", "0"})
"""The four spellings of no value (D445), the test's own copy."""
CODES = dict.fromkeys(sorted(NULL), "UNKNOWN")


def _load_path(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"{name}_sites", HERE / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def corpus() -> ModuleType:
    return _load("structural_corpus")


@functools.cache
def cna_corpus() -> ModuleType:
    return _load("cna_corpus")


def structural() -> Any:
    return importlib.import_module("aibi.packs.onco.structural")


def sites() -> Any:
    return importlib.import_module("aibi.packs.onco.structural_sites")


SAMPLES = frozenset({"S1", "S2", "S3"})
Row = tuple[Any, ...]


def read_sv(data: bytes) -> Any:
    module = structural()
    return module.read(data, "sv.txt", SAMPLES, module.StructuralFields(()), ImportLimits())


# --- The independent model ------------------------------------------------------------------------

LINE_END = re.compile(rb"\r\n|\n|\r")


def model(data: bytes) -> list[Row]:
    """The site table of an SV file the reader accepts, from its bytes alone: its lines at
    ``\\r\\n``, ``\\n`` or ``\\r``, a byte order mark at the start of the first passed, the top
    lines (``#``) and the header passed, each later line an event, its fields at tabs; two rows an
    event, site 1 then site 2: the sample id, the site, the site's symbol as written (``''`` where
    the header has no such column) and the status."""
    pieces = LINE_END.split(data)
    if pieces and pieces[-1] == b"":
        pieces.pop()
    lines = [piece.decode("utf-8") for piece in pieces]
    if lines and lines[0].startswith("\ufeff"):
        lines[0] = lines[0][1:]
    at = 0
    while lines[at].startswith("#"):
        at += 1
    names = lines[at].split("\t")
    out: list[Row] = []
    for line in lines[at + 1 :]:
        fields = dict(zip(names, line.split("\t"), strict=True))
        for site in (1, 2):
            gene = fields.get(f"Site{site}_Hugo_Symbol", "")
            out.append((fields["Sample_Id"], site, gene, fields["SV_Status"]))
    return out


GENES = (
    "EML4", "ALK", " EML4", "EML4 ", "NA", "", "0", "Unknown", "x\x85y", "a\u2028b", "c\u2029d",
    "e\xa0f", "g\ufeffh", "i#j", 'k"l', "TP53", "eml4", "\uff25ML4", "\u3000EML4",
)  # fmt: skip
STATUSES = ("SOMATIC", "Germline", "NA", "", "Unknown", "somatic", " SOMATIC", "GERMLINE\xa0")
OTHER = ("x", "y\x85z", "a\u2028b", '"q"', "#h", "\xa0", "")
EOLS = ("\n", "\r\n", "\r")


def grid_file(rng: random.Random) -> bytes:
    """An SV file of the grid: a byte order mark or not, top lines or not, the two symbol columns
    each present or not (the Entrez ids then present), columns shuffled, up to six events, line
    ends mixed, a last line end or not."""
    names = ["Sample_Id", "SV_Status", "Event_Info"]
    hugo = [rng.random() < 0.8, rng.random() < 0.8]
    for site, present in zip((1, 2), hugo, strict=True):
        if present:
            names.append(f"Site{site}_Hugo_Symbol")
        if not present or rng.random() < 0.5:
            names.append(f"Site{site}_Entrez_Gene_Id")
    rng.shuffle(names)
    rows: list[dict[str, str]] = []
    for _ in range(rng.randint(0, 6)):
        row = {
            "Sample_Id": rng.choice(sorted(SAMPLES)),
            "SV_Status": rng.choice(STATUSES),
            "Event_Info": rng.choice(OTHER),
        }
        for site in (1, 2):
            row[f"Site{site}_Hugo_Symbol"] = rng.choice(GENES)
            row[f"Site{site}_Entrez_Gene_Id"] = rng.choice(("238", "", "NA"))
        named = [n for n in names if n.endswith(("_Hugo_Symbol", "_Entrez_Gene_Id"))]
        if all(row[n].strip() in NULL for n in named):
            row[named[0]] = "238" if named[0].endswith("Id") else "TP53"
        rows.append(row)
    lines = ["\t".join(names), *("\t".join(row[n] for n in names) for row in rows)]
    top = "".join(f"#top {k}" + rng.choice(EOLS) for k in range(rng.choice((0, 0, 1, 2))))
    bom = "\ufeff" if rng.random() < 0.3 else ""
    out = bom + top
    for index, line in enumerate(lines):
        out += line
        if index < len(lines) - 1 or rng.random() < 0.8:
            out += rng.choice(EOLS)
    return out.encode()


def accepted(data: bytes) -> Any | None:
    try:
        return read_sv(data)
    except Refused:
        return None


def test_the_site_table_is_the_model_s_over_the_grid() -> None:
    """Every accepted file of 3,000 of the grid: the site pass's rows are the model's, in order,
    and the two rows of an event hold one sample id object and one status object."""
    rng = random.Random(452)
    module = sites()
    seen = {"accepted": 0, "no_hugo": 0, "events": 0, "separators": 0}
    for _ in range(3_000):
        data = grid_file(rng)
        found = accepted(data)
        if found is None:
            continue
        table = module.read(found, ImportLimits())
        assert table.name == found.name
        rows = table.rows
        assert list(rows) == model(data), data
        for first, second in itertools.batched(rows, 2):
            assert first[0] is second[0]
            assert first[3] is second[3]
            assert (first[1], second[1]) == (1, 2)
        seen["accepted"] += 1
        seen["no_hugo"] += b"Site2_Hugo_Symbol" not in data or b"Site1_Hugo_Symbol" not in data
        seen["events"] += len(rows) // 2
        seen["separators"] += any(s in data.decode() for s in ("\x85", "\u2028", "\u2029"))
    assert seen["accepted"] > 1_000, seen
    assert seen["no_hugo"] > 200, seen
    assert seen["separators"] > 300, seen


def test_a_byte_order_mark_is_passed_at_the_file_s_start_alone() -> None:
    """A U+FEFF that begins an event line is the first field's, as the core's parse keeps it: only
    the file's own byte order mark is passed, never one at the start of a later line."""
    data = (
        "﻿Site1_Hugo_Symbol\tSV_Status\tSample_Id\tSite2_Hugo_Symbol\n"
        "﻿EML4\tSOMATIC\tS1\tALK\n"
        "TP53\tGERMLINE\tS2\t﻿ALK\r\n"
    ).encode()
    found = accepted(data)
    assert found is not None
    rows = list(sites().read(found, ImportLimits()).rows)
    assert rows == model(data)
    assert rows[0] == ("S1", 1, "﻿EML4", "SOMATIC")
    assert rows[3] == ("S2", 2, "﻿ALK", "GERMLINE")


# --- Ordered parity with the event table the core publishes -------------------------------------


def expected_from_events(result: ImportResult) -> list[Row]:
    """The site rows the published event table gives: the core's own parse of its snapshot, with
    the table's parse settings, site ``n``'s row ``(sample, n, SiteN_Hugo_Symbol or '',
    status)``."""
    table = next(d for d in result.descriptors if d.id == EVENTS)
    assert isinstance(table, TableDescriptor)
    assert table.fields.source is not None
    settings = table.fields.source.parse
    assert settings is not None
    raw = result.sources[EVENTS]
    assert isinstance(raw, TextSource)
    parsed = parse_text(raw.data, settings)
    at = {name: index for index, name in enumerate(parsed.names)}
    out: list[Row] = []
    for row in parsed.rows:
        for site in (1, 2):
            symbol = f"Site{site}_Hugo_Symbol"
            gene = row[at[symbol]] if symbol in at else ""
            out.append((row[at["Sample_Id"]], site, gene, row[at["SV_Status"]]))
    return out


def site_rows(result: ImportResult) -> list[Row] | None:
    raw = result.sources.get(SITES)
    if raw is None:
        return None
    assert isinstance(raw, TypedSource)
    assert raw.columns == ("sample_id", "site", "gene", "sv_status")
    return [tuple(row) for row in raw.rows]


def put(root: Path, files: Mapping[str, Any]) -> Path:
    directory = root / "imports" / "study"
    if directory.exists():
        shutil.rmtree(directory)
    for name, content in files.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        elif isinstance(content, str):
            path.write_bytes(content.encode())
        else:
            path.mkdir(exist_ok=True)
    return directory


def checked(directory: Path, limits: ImportLimits | None = None) -> ImportResult:
    onco = importlib.import_module("aibi.packs.onco")
    confinement = Confinement.of(directory.parent)
    options = ImportOptions(
        dataset="study", reader=confinement, limits=limits or ImportLimits(), at=AT
    )
    return run_importer(onco.PACK.importer, "onco", confinement.confine(directory), options)


def original_names(result: ImportResult) -> dict[str, str | None]:
    """The ``source.original_name`` of the event table and the site table, by table."""
    out: dict[str, str | None] = {}
    for descriptor in result.descriptors:
        if descriptor.id in (EVENTS, SITES):
            assert isinstance(descriptor, TableDescriptor)
            assert descriptor.fields.source is not None
            out[descriptor.id] = descriptor.fields.source.original_name
    return out


def parity(result: ImportResult) -> None:
    """The site rows are the event table's, in order, and the site table's one field taken from
    the input, its source's ``original_name``, is the event table's."""
    found = site_rows(result)
    if EVENTS not in result.sources:
        assert found is None
        assert original_names(result) == {}
        return
    assert found is not None
    assert found == expected_from_events(result)
    names = original_names(result)
    assert names[SITES] == names[EVENTS], names
    assert names[SITES] is not None
    for index in range(0, len(found), 2):
        assert found[index][0] is found[index + 1][0]
        assert found[index][3] is found[index + 1][3]


def test_ordered_parity_over_the_corpus_s_accepted_cells(tmp_path: Path) -> None:
    """Every cell of the structural corpus the pack accepts (272 of 804), checked by the core:
    the site table is the event table's sites, in order, cell for cell."""
    outcomes = json.loads((HERE / "structural_outcomes.json").read_text())
    cells = [cell for cell, found in outcomes.items() if found == "ok"]
    assert len(cells) == 272
    with_sites = 0
    for index, cell in enumerate(cells):
        files = {
            name: content
            for name, content in corpus().CELLS[cell].items()
            if not isinstance(content, tuple)
        }
        result = checked(put(tmp_path / str(index), files))
        parity(result)
        with_sites += SITES in result.sources
    assert with_sites > 250


FUZZ_ATOMS = ("\t", "\n", "\r", "#", " ", "\ufeff", "\xa0", "\x85", "\ufffe", "\u2028", "\x00")
FUZZ_ATOMS += ("NA", "0", " 0", "Unknown", "S1", "S9", "1e3", "-1", "GRCh38", "germline", "x")
FUZZ_RAW = (b"\xed\xa0\x80", b"\xff", b"\xc0\xaf", b"\xef\xbb\xbf")


def test_ordered_parity_over_a_fuzz_s_accepted_files(tmp_path: Path) -> None:
    """``test_structural``'s structured fuzz (its seeds and 20 more), each accepted file checked
    by the core: the site table is the event table's sites, in order."""
    c = corpus()
    ok = 0
    for seed in range(22):
        rng = random.Random(seed)
        for index in range(12):
            data = c.VALID
            for _ in range(rng.randint(1, 4)):
                at = rng.randint(0, len(data))
                piece = (
                    rng.choice(FUZZ_RAW) if rng.random() < 0.1 else rng.choice(FUZZ_ATOMS).encode()
                )
                end = min(len(data), at + rng.randint(1, 10)) if rng.random() < 0.3 else at
                data = data[:at] + piece + data[end:]
            try:
                result = checked(put(tmp_path / f"{seed}_{index}", c.data(data)))
            except ImportRefused:
                continue
            parity(result)
            ok += 1
    assert ok > 40


def test_ordered_parity_in_published_releases(world: Any, registry: PackRegistry) -> None:
    """Grid files published through the store: each site row's cells are the published event
    table's (state and value), rows ``2i`` and ``2i + 1`` event ``i``'s sites 1 and 2; a header
    without a site's symbol gives that site's every gene the state of no value, never a value."""
    c = corpus()
    rng = random.Random(7)
    published = 0
    while published < 25:
        data = grid_file(rng)
        if accepted(data) is None:
            continue
        name = f"g{published}"
        directory = put(world.root / name, c.data(data))
        found = world.publish(name, directory, registry, pack="onco")
        release = world.store.load(found.manifest)
        events, site = release.rows(EVENTS), release.rows(SITES)
        assert len(site) == 2 * len(events)
        columns = {d.id for d in release.descriptors if d.id.startswith(EVENTS + ".")}
        for i in range(len(events)):
            for n in (1, 2):
                r = 2 * i + n - 1
                assert site.cell(r, "sample_id") == events.cell(i, "sample_id")
                assert site.cell(r, "site").value == n
                assert site.cell(r, "sv_status") == events.cell(i, "sv_status")
                symbol = f"{EVENTS}.site{n}_hugo_symbol"
                if symbol in columns:
                    assert site.cell(r, "gene") == events.cell(i, f"site{n}_hugo_symbol")
                else:
                    assert site.cell(r, "gene").state.value == "UNKNOWN"
        published += 1


# --- Tokens ---------------------------------------------------------------------------------------


def test_a_site_with_no_symbol_keeps_its_row_with_its_gene_unknown(
    world: Any, registry: PackRegistry
) -> None:
    """The owner's decision (2026-12-01, D452): a site whose symbol is ``''``, ``NA``,
    ``Unknown`` or ``0`` keeps its row, its gene the raw token, a declared missing code (UNKNOWN,
    never a gene named ``0``); a padded symbol is read as written; two sites of one gene give two
    rows; the Entrez id is never read as the gene."""
    c = corpus()
    rows = [
        c.row(Site1_Hugo_Symbol="", Site2_Hugo_Symbol="NA"),
        c.row(Sample_Id="S2", Site1_Hugo_Symbol="Unknown", Site2_Hugo_Symbol="0"),
        c.row(Sample_Id="S3", Site1_Hugo_Symbol=" EML4", Site2_Hugo_Symbol="EML4 "),
        c.row(Site1_Hugo_Symbol="EML4", Site2_Hugo_Symbol="EML4", SV_Status="NA"),
    ]
    found = world.publish("t", put(world.root / "t", c.data(c.sv(rows))), registry, pack="onco")
    table = world.store.load(found.manifest).rows(SITES)
    cells = [
        (table.cell(r, "gene").state.value, table.cell(r, "gene").value) for r in range(len(table))
    ]
    assert cells == [
        ("UNKNOWN", None),
        ("UNKNOWN", None),
        ("UNKNOWN", None),
        ("UNKNOWN", None),
        ("PRESENT", " EML4"),
        ("PRESENT", "EML4 "),
        ("PRESENT", "EML4"),
        ("PRESENT", "EML4"),
    ]
    statuses = [table.cell(r, "sv_status").state.value for r in range(len(table))]
    assert statuses == ["PRESENT"] * 6 + ["UNKNOWN"] * 2


@pytest.mark.parametrize("token", [" ", "\xa0", "\u3000", " NA", "NA "])
def test_a_whitespace_only_or_padded_null_symbol_is_refused_not_a_missing_gene(
    token: str, tmp_path: Path
) -> None:
    """Review r2 minor 5: the reader refuses it (``PADDED_VALUE``), so it never reaches the site
    pass as a site with no gene."""
    c = corpus()
    data = c.sv([c.row(Site2_Hugo_Symbol=token)])
    with pytest.raises(ImportRefused) as raised:
        checked(put(tmp_path, c.data(data)))
    assert [str(r.code) for r in raised.value.refusals] == ["onco.PADDED_VALUE"]


def test_a_header_without_a_site_s_symbol_makes_its_genes_unknown_never_its_entrez_id() -> None:
    c = corpus()
    columns = tuple(name for name in c.COLUMNS if name != "Site2_Hugo_Symbol")
    found = read_sv(c.sv([c.R1, c.R2], columns=columns))
    rows = sites().read(found, ImportLimits()).rows
    assert rows == (
        ("S1", 1, "EML4", "SOMATIC"),
        ("S1", 2, "", "SOMATIC"),
        ("S2", 1, "TMPRSS2", "SOMATIC"),
        ("S2", 2, "", "SOMATIC"),
    )
    columns = tuple(name for name in c.COLUMNS if name != "Site1_Hugo_Symbol")
    rows = sites().read(read_sv(c.sv([c.R1], columns=columns)), ImportLimits()).rows
    assert rows == (("S1", 1, "", "SOMATIC"), ("S1", 2, "ALK", "SOMATIC"))


def test_a_file_of_no_event_publishes_an_empty_site_table(
    world: Any, registry: PackRegistry
) -> None:
    """The table is the file's, whatever its rows: a header alone gives the table, flagged, with no
    row, as one of many rows does."""
    c = corpus()
    found = world.publish("z", put(world.root / "z", c.data(c.sv([]))), registry, pack="onco")
    assert len(world.store.load(found.manifest).rows(SITES)) == 0
    table = {d.id: d for d in world.store.descriptors(found.manifest)}[SITES]
    assert isinstance(table, TableDescriptor)
    assert table.fields.withhold_under_k is True


def test_the_demo_study_s_three_events_give_six_rows(world: Any, registry: PackRegistry) -> None:
    demo = HERE.parents[3] / "fixtures" / "onco" / "demo_study"
    target = world.root / "imports" / "demo"
    shutil.copytree(demo, target)
    found = world.publish("demo", target, registry, pack="onco")
    table = world.store.load(found.manifest).rows(SITES)
    rows = [
        tuple(table.cell(r, c).value for c in ("sample_id", "site", "gene", "sv_status"))
        for r in range(len(table))
    ]
    assert rows == [
        ("S01", 1, "EML4", "SOMATIC"),
        ("S01", 2, "ALK", "SOMATIC"),
        ("S03", 1, "TMPRSS2", "SOMATIC"),
        ("S03", 2, "ERG", "SOMATIC"),
        ("S04", 1, "KIAA1549", "SOMATIC"),
        ("S04", 2, "BRAF", "SOMATIC"),
    ]


# --- What is declared -----------------------------------------------------------------------------

FORMAT = (
    "cBioPortal's structural variant file format, read again: two rows an event, its site 1 then "
    "its site 2, in the file's order, each with the event's sample and status (D452)"
)
WITHHELD = (
    "Two rows an event of the structural variants table: its statistics stand in fixed ratio to "
    "that table's, so they are withheld wherever a disclosure setting applies (D451, D452)"
)
STATUS_FORMAT = (
    "cBioPortal's structural variant format: the event's SV_Status, a column its validator checks "
    "against a list of two kinds, so a category whatever the rows (D452)"
)
SHAPE_ROWS = [
    {"SV_Status": "NA", "Site2_Hugo_Symbol": ""},
    {"Sample_Id": "S2", "SV_Status": "", "Site1_Hugo_Symbol": "Unknown"},
    {"Sample_Id": "S3", "SV_Status": "GERMLINE", "Site2_Hugo_Symbol": "0"},
]


def notes_said(notes: Any) -> list[str]:
    return [
        f"{n.kind} {n.subject}: "
        + "".join(s.text if isinstance(s, TextSegment) else f"«{s.data}»" for s in n.message)
        + ("" if n.count is None else f" ({n.count})")
        for n in notes
    ]


def test_the_table_is_declared_from_the_format(world: Any, registry: PackRegistry) -> None:
    """D452: a keyless measurement table, ``onco:structural_variant_site``, a pack's typed source
    (D401: nothing reshaped), the ``meta`` extension its siblings carry, flagged
    ``withhold_under_k`` (``imported``, D451); ``sample_id`` an identifier and the child of an
    imported many-to-one relationship to the samples, ``site`` an integer with no range, ``gene`` a
    string mapped to ``onco:gene_symbol`` with the four spellings of no value, ``sv_status`` a
    category (``imported``, the format's evidence, never D228's) with them too; no coverage, no
    note about it, over a file with every kind of missing gene and status."""
    c = corpus()
    rows = [c.row(**changes) for changes in SHAPE_ROWS]
    published = world.publish("s", put(world.root / "s", c.data(c.sv(rows))), registry, pack="onco")
    found = {d.id: d for d in world.store.descriptors(published.manifest)}
    table = found[SITES]
    assert isinstance(table, TableDescriptor)
    assert table.label == "Structural variant sites"
    assert table.fields.role == "measurement"
    assert table.fields.primary_key is None
    assert table.fields.maps_to is not None
    assert table.fields.maps_to.concept == "onco:structural_variant_site"
    assert table.fields.withhold_under_k is True
    assert table.extensions["onco"] == {"meta": "STRUCTURAL_VARIANT:SV", "all_assessed": False}
    assert table.fields.source is not None
    source = table.fields.source.model_dump(mode="json", exclude_none=True)
    assert source == {"kind": "pack", "name": SITES, "original_name": "data_sv.txt"}
    flag = table.curation["/fields/withhold_under_k"]
    assert (flag.status, flag.evidence) == ("imported", WITHHELD)
    for field in ("grain", "role", "maps_to"):
        entry = table.curation[f"/fields/{field}"]
        assert (entry.status, entry.evidence) == ("imported", FORMAT), field
    columns = {
        d.id[len(SITES) + 1 :]: d
        for d in found.values()
        if isinstance(d, ColumnDescriptor) and d.id.startswith(SITES + ".")
    }
    assert sorted(columns) == ["gene", "sample_id", "site", "sv_status"]
    assert {k: v.fields.datatype for k, v in columns.items()} == {
        "sample_id": "string",
        "site": "integer",
        "gene": "string",
        "sv_status": "category",
    }
    for column in columns.values():
        assert column.fields.range is None
        assert column.fields.permissible_values is None
        assert all(entry.status == "imported" for entry in column.curation.values()), column.id
    assert columns["sample_id"].fields.identifier is True
    assert columns["sample_id"].fields.missing_codes is None
    assert columns["site"].fields.missing_codes is None
    assert columns["gene"].fields.missing_codes == CODES
    assert columns["sv_status"].fields.missing_codes == CODES
    gene = columns["gene"].fields.maps_to
    assert gene is not None
    assert gene.concept == "onco:gene_symbol"
    status = columns["sv_status"].curation["/fields/datatype"]
    assert (status.status, status.evidence) == ("imported", STATUS_FORMAT)
    relationship = found[f"rel:{SITES}.sample_id"]
    assert isinstance(relationship, RelationshipDescriptor)
    assert relationship.fields.child_table == SITES
    assert relationship.fields.child_columns == ["sample_id"]
    assert relationship.fields.parent_table == "samples"
    assert relationship.fields.parent_columns == ["sample_id"]
    assert relationship.fields.cardinality == "many-to-one"
    for field in ("child_table", "child_columns", "parent_table", "parent_columns", "cardinality"):
        assert relationship.curation[f"/fields/{field}"].status == "imported", field
    assert not any(
        d.kind == "coverage" and SITES in json.dumps(d.model_dump(mode="json"))
        for d in found.values()
    )
    assert notes_said(published.notes) == NOTES


NOTES: list[str] = []
"""The study's notes: none, with every kind of missing gene and status among its sites (the
same as a site-less build's, ``test_the_notes_are_a_site_less_build_s``)."""


def test_the_notes_are_a_site_less_build_s(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No note says anything of the site table (review r2 MAJOR 1): the same study's notes with
    and without it are equal, as are those of a study whose sites have no missing value."""
    c = corpus()
    for name, rows in (("m", [c.row(**x) for x in SHAPE_ROWS]), ("p", [c.R1, c.R2])):
        files = c.data(c.sv(rows))
        found = world.publish(name, put(world.root / name, files), registry, pack="onco")
        with monkeypatch.context() as patched:
            as_pack_0110(patched)
            before = world.publish(
                name + "o", put(world.root / (name + "o"), files), registry, pack="onco"
            )
        assert notes_said(found.notes) == notes_said(before.notes), name
        assert not any(SITES in said for said in notes_said(found.notes))


ASSESSED = (
    "Whether every sample of the sample file is assigned a defined gene panel by its gene panel "
    "matrix structural_variants cell (none NA, WGS, WXS, WXS/WGS or an id with no definition, "
    "none missing from the matrix), read from the matrix and the sample file, never from a site "
    "row (D458)"
)
SAMPLE_ID_FORMAT = "cBioPortal's structural variant format: a sample's id"
SITE_FORMAT = (
    "cBioPortal's structural variant format: the event's site the row is, 1 for its Site1 columns "
    "and 2 for its Site2 columns (D452)"
)
GENE_FORMAT = (
    "cBioPortal's structural variant format: the site's SiteN_Hugo_Symbol, as written, and a "
    "spelling of no value where the file has no such column (D452)"
)
MISSING_FORMAT = "The spellings cBioPortal's validator reads as no value in this column (D445)"
RELATIONSHIP = (
    "A structural variant file's Sample_Id names the sample of each of its event's sites (D445, "
    "D452)"
)
# The site table's six descriptors as the importer gives them: each one's dump without its
# curation, and its curation entries' status and evidence (``by`` and ``at`` checked apart).
SITE_DESCRIPTORS: dict[str, tuple[dict[str, Any], dict[str, tuple[str, str | None]]]] = {
    "structural_variant_sites": (
        {
            "label": "Structural variant sites",
            "extensions": {"onco": {"meta": "STRUCTURAL_VARIANT:SV", "all_assessed": False}},
            "kind": "table",
            "id": "structural_variant_sites",
            "version": 1,
            "fields": {
                "grain": "One row per site of a structural variant event",
                "role": "measurement",
                "maps_to": {"concept": "onco:structural_variant_site"},
                "source": {
                    "kind": "pack",
                    "name": "structural_variant_sites",
                    "original_name": "data_sv.txt",
                },
                "withhold_under_k": True,
            },
        },
        {
            "/extensions/onco/all_assessed": ("imported", ASSESSED),
            "/extensions/onco/meta": ("imported", None),
            "/fields/grain": ("imported", FORMAT),
            "/fields/maps_to": ("imported", FORMAT),
            "/fields/role": ("imported", FORMAT),
            "/fields/source": ("imported_default", FORMAT),
            "/fields/withhold_under_k": ("imported", WITHHELD),
            "/label": ("imported_default", None),
        },
    ),
    "structural_variant_sites.sample_id": (
        {
            "label": "Sample id",
            "kind": "column",
            "id": "structural_variant_sites.sample_id",
            "version": 1,
            "fields": {
                "datatype": "string",
                "identifier": True,
                "source": {"original_name": "sample_id"},
            },
        },
        {
            "/fields/datatype": ("imported", SAMPLE_ID_FORMAT),
            "/fields/identifier": ("imported", SAMPLE_ID_FORMAT),
            "/fields/source": ("imported", None),
            "/label": ("imported", None),
        },
    ),
    "structural_variant_sites.site": (
        {
            "label": "Site",
            "kind": "column",
            "id": "structural_variant_sites.site",
            "version": 1,
            "fields": {"datatype": "integer", "source": {"original_name": "site"}},
        },
        {
            "/fields/datatype": ("imported", SITE_FORMAT),
            "/fields/source": ("imported", None),
            "/label": ("imported", None),
        },
    ),
    "structural_variant_sites.gene": (
        {
            "label": "Gene",
            "kind": "column",
            "id": "structural_variant_sites.gene",
            "version": 1,
            "fields": {
                "datatype": "string",
                "missing_codes": {
                    "": "UNKNOWN",
                    "0": "UNKNOWN",
                    "NA": "UNKNOWN",
                    "Unknown": "UNKNOWN",
                },
                "maps_to": {"concept": "onco:gene_symbol"},
                "source": {"original_name": "gene"},
            },
        },
        {
            "/fields/datatype": ("imported", GENE_FORMAT),
            "/fields/maps_to": ("imported", GENE_FORMAT),
            "/fields/missing_codes": ("imported", MISSING_FORMAT),
            "/fields/source": ("imported", None),
            "/label": ("imported", None),
        },
    ),
    "structural_variant_sites.sv_status": (
        {
            "label": "SV status",
            "kind": "column",
            "id": "structural_variant_sites.sv_status",
            "version": 1,
            "fields": {
                "datatype": "category",
                "missing_codes": {
                    "": "UNKNOWN",
                    "0": "UNKNOWN",
                    "NA": "UNKNOWN",
                    "Unknown": "UNKNOWN",
                },
                "source": {"original_name": "sv_status"},
            },
        },
        {
            "/fields/datatype": ("imported", STATUS_FORMAT),
            "/fields/missing_codes": ("imported", MISSING_FORMAT),
            "/fields/source": ("imported", None),
            "/label": ("imported", None),
        },
    ),
    "rel:structural_variant_sites.sample_id": (
        {
            "label": "structural_variant_sites.sample_id to samples",
            "kind": "relationship",
            "id": "rel:structural_variant_sites.sample_id",
            "version": 1,
            "fields": {
                "child_table": "structural_variant_sites",
                "child_columns": ["sample_id"],
                "parent_table": "samples",
                "parent_columns": ["sample_id"],
                "cardinality": "many-to-one",
            },
        },
        {
            "/fields/cardinality": ("imported", RELATIONSHIP),
            "/fields/child_columns": ("imported", RELATIONSHIP),
            "/fields/child_table": ("imported", RELATIONSHIP),
            "/fields/parent_columns": ("imported", RELATIONSHIP),
            "/fields/parent_table": ("imported", RELATIONSHIP),
            "/label": ("imported_default", None),
        },
    ),
}


def _entries(result: ImportResult, ids: Callable[[str], bool]) -> dict[str, Any]:
    """The descriptors of ``result`` whose ids ``ids`` takes: each one's dump without its curation,
    and its curation entries' status and evidence, every entry by the pack at the import's time."""
    out: dict[str, Any] = {}
    for descriptor in result.descriptors:
        if not ids(descriptor.id):
            continue
        dump = descriptor.model_dump(mode="json", exclude_none=True)
        curation: dict[str, Any] = dump.pop("curation")
        entries: dict[str, tuple[str, str | None]] = {}
        for path, entry in curation.items():
            assert entry["at"] == AT, (descriptor.id, path)
            assert entry["by"].startswith("importer:onco@"), (descriptor.id, path)
            entries[path] = (entry["status"], entry.get("evidence"))
        out[descriptor.id] = (dump, entries)
    return out


def _site_id(found: str) -> bool:
    return found == SITES or found.startswith((SITES + ".", f"rel:{SITES}."))


def test_the_site_table_s_six_descriptors_are_pinned(tmp_path: Path) -> None:
    """Every field and curation entry of the site table, its four columns and its relationship,
    as a literal: nothing of them depends on the rows, so the literal holds for any study of the
    corpus (none with a gene panel matrix, so the table's ``all_assessed`` is false, D458)."""
    c = corpus()
    for name, rows in (("m", [c.row(**x) for x in SHAPE_ROWS]), ("e", []), ("p", [c.R1])):
        result = checked(put(tmp_path / name, c.data(c.sv(rows))))
        assert _entries(result, _site_id) == SITE_DESCRIPTORS, name
        for descriptor in result.descriptors:
            if _site_id(descriptor.id):
                assert {e.by for e in descriptor.curation.values()} == {"importer:onco@0.18.0"}


SV_NAMES = ("data_structural_variants.txt", "Data_SV.tsv", "data sv.txt", "data sv \u00e9.txt")
"""SV file names a meta may give, other than the corpus's ``data_sv.txt``: another stem, mixed case
with another extension, a space, a non-ASCII letter."""


@pytest.mark.parametrize("name", SV_NAMES)
def test_the_site_table_s_source_names_the_file_the_meta_names(tmp_path: Path, name: str) -> None:
    """The site table's source names the SV file its meta names, as written, as the event table's
    does; the rest of the six descriptors are the pin's."""
    c = corpus()
    files = c.study()
    files[c.SV_META] = c.META.replace(c.SV_FILE, name).encode()
    files[name] = files.pop(c.SV_FILE)
    result = checked(put(tmp_path, files))
    parity(result)
    assert original_names(result) == {EVENTS: name, SITES: name}
    found = _entries(result, _site_id)
    dump, entries = found[SITES]
    assert dump["fields"]["source"] == {"kind": "pack", "name": SITES, "original_name": name}
    pinned, pinned_entries = SITE_DESCRIPTORS[SITES]
    assert entries == pinned_entries
    source = {**pinned["fields"]["source"], "original_name": name}
    assert dump == {**pinned, "fields": {**pinned["fields"], "source": source}}
    assert {k: v for k, v in found.items() if k != SITES} == {
        k: v for k, v in SITE_DESCRIPTORS.items() if k != SITES
    }


def test_the_event_table_is_unflagged_and_a_site_less_build_s(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D452 leaves the event table as D445 holds it: ``structural_variants`` carries no
    ``withhold_under_k``, and every descriptor but the site table's six is the site-less build's
    (pack 0.11.0's, but for the version its entries name)."""
    c = corpus()
    files = c.data(c.sv([c.row(**x) for x in SHAPE_ROWS]))
    found = checked(put(tmp_path / "n", files))
    events = next(d for d in found.descriptors if d.id == EVENTS)
    assert isinstance(events, TableDescriptor)
    assert events.fields.withhold_under_k is None
    assert not any("withhold_under_k" in path for path in events.curation)
    with monkeypatch.context() as patched:
        as_pack_0110(patched)
        before = checked(put(tmp_path / "o", files))
    others = _entries(found, lambda x: not _site_id(x))
    assert others == _entries(before, lambda x: True)
    assert EVENTS in others


# --- The emulators --------------------------------------------------------------------------------


def as_pack_0110(monkeypatch: pytest.MonkeyPatch) -> None:
    """The pack as 0.11.0 imported a study: no site table (and its entries' version)."""
    onco_importer = importlib.import_module("aibi.packs.onco.importer")
    monkeypatch.setattr(sites(), "imported", lambda *args: None)
    monkeypatch.setattr(onco_importer, "BY", "importer:onco@0.11.0")


def with_flag(monkeypatch: pytest.MonkeyPatch, flag: tuple[Any, str] | None) -> None:
    """A later pack's importer that builds the site table with the flag ``flag`` (value and
    status) in place of its own, or without it (``None``), as an importer that no longer infers it
    or infers ``false`` would."""
    build = importlib.import_module("aibi.packs.onco.build")
    original = build._structural_variant_sites

    def made(*args: Any) -> Any:
        descriptors, raw, layout = original(*args)
        out: list[Descriptor] = []
        for descriptor in descriptors:
            if descriptor.id == SITES:
                written = descriptor.model_dump(mode="json", exclude_none=True)
                del written["fields"]["withhold_under_k"]
                entry = written["curation"].pop("/fields/withhold_under_k")
                if flag is not None:
                    written["fields"]["withhold_under_k"] = flag[0]
                    written["curation"]["/fields/withhold_under_k"] = {**entry, "status": flag[1]}
                descriptor = type(descriptor).model_validate(written)
            out.append(descriptor)
        return out, raw, layout

    monkeypatch.setattr(build, "_structural_variant_sites", made)


# --- Cells and the order of the refusals ----------------------------------------------------------


def with_cna(files: dict[str, Any], cna: bytes | None = None) -> dict[str, Any]:
    cc = cna_corpus()
    return {
        **files,
        cc.CNA_META: cc.meta(),
        cc.CNA_FILE: cna if cna is not None else cc.VALID,
        cc.CNA_LIST: cc.cna_list(),
    }


def test_the_site_cells_are_counted_before_the_cna_file_s(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The CNA reader is given the site table's cells among those before it: the count the site
    pass started from, the MAF's, the SV file's and the site table's own."""
    c = corpus()
    module = sites()
    cna = importlib.import_module("aibi.packs.onco.cna")
    seen: dict[str, Any] = {}
    read_sites, read_cna = module.read, cna.read

    def sites_read(sv: Any, limits: ImportLimits, *, cells_before: int = 0) -> Any:
        found = read_sites(sv, limits, cells_before=cells_before)
        seen["sites"] = (cells_before, found.cells, sv.cells)
        return found

    def cna_read(*args: Any, cells_before: int = 0, **kwargs: Any) -> Any:
        seen["cna"] = cells_before
        return read_cna(*args, cells_before=cells_before, **kwargs)

    monkeypatch.setattr(module, "read", sites_read)
    monkeypatch.setattr(cna, "read", cna_read)
    checked(put(tmp_path, with_cna(c.data(c.sv([c.R1, c.R2, c.R1])))))
    before, own, sv_cells = seen["sites"]
    assert own == 4 * 6
    assert sv_cells == 13 * 3
    assert seen["cna"] == before + own


def _least(root: Path, files: Mapping[str, Any]) -> int:
    low, high = 1, 4_000
    while low < high:
        middle = (low + high) // 2
        try:
            checked(put(root / str(middle), files), ImportLimits(import_cells=middle))
            high = middle
        except ImportRefused:
            low = middle + 1
    return low


def test_the_site_table_raises_the_least_bound_by_its_cells(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """At the bound, one below and one above it: 0.12.0 needs the site table's 8 cells an event
    more than 0.11.0 (4 for a file of no event), and one below its bound is the site pass's
    ``TOO_MANY_CELLS``."""
    c = corpus()
    for rows in ([], [c.R1], [c.R1, c.R2, c.R1]):
        files = c.data(c.sv(rows))
        least = _least(tmp_path / f"n{len(rows)}", files)
        with monkeypatch.context() as patched:
            as_pack_0110(patched)
            before = _least(tmp_path / f"o{len(rows)}", files)
        assert least - before == 4 * max(1, 2 * len(rows)), rows
        checked(put(tmp_path / "at", files), ImportLimits(import_cells=least))
        checked(put(tmp_path / "above", files), ImportLimits(import_cells=least + 1))
        with pytest.raises(ImportRefused) as raised:
            checked(put(tmp_path / "below", files), ImportLimits(import_cells=least - 1))
        (refusal,) = raised.value.refusals
        assert str(refusal.code) == "onco.TOO_MANY_CELLS"
        said = "".join(getattr(s, "text", "") for s in refusal.message)
        assert said.endswith(sites().TOO_MANY), said


def _core_cells(result: ImportResult) -> int:
    """The cells the core counts of an accepted result (``checks._cells``, then the reshaped
    tables' dropped and empty cells), as its ``_limits`` does."""
    settings = {
        d.id: d.fields.source.parse
        for d in result.descriptors
        if isinstance(d, TableDescriptor) and d.fields.source is not None
    }
    total = 0
    for table, layout in sorted(result.layouts.items()):
        total += core_cells(
            result.sources[layout.source], settings.get(table), ImportLimits(), total
        )
    for _, declaration in sorted(result.reshaped.items()):
        total += declaration.dropped + declaration.empty
    return total


def _refused_by(directory: Path, cells: int) -> str:
    """``ok``, or the code of the one refusal at ``import_cells`` ``cells``, with `` sites`` where
    it is the site pass's."""
    try:
        checked(directory, ImportLimits(import_cells=cells))
    except ImportRefused as raised:
        (refusal,) = raised.refusals
        said = "".join(getattr(s, "text", "") for s in refusal.message)
        return str(refusal.code) + (" sites" if said.endswith(sites().TOO_MANY) else "")
    return "ok"


@pytest.mark.parametrize("events", [0, 1, 3])
@pytest.mark.parametrize("cna", [False, True], ids=["no_cna", "cna"])
@pytest.mark.parametrize("maf", [False, True], ids=["no_maf", "maf"])
def test_every_bound_below_the_least_is_the_pack_s_refusal(
    tmp_path: Path, events: int, cna: bool, maf: bool
) -> None:
    """Over every ``import_cells`` from well below the study's least bound to one above it: the
    study is accepted exactly from the least bound, which is the core's own count of the accepted
    result's cells; every refusal below it is the pack's ``TOO_MANY_CELLS``, never the core's
    ``LIMIT_EXCEEDED`` (so the CNA reader is given the site table's cells as the core counts them,
    a file of no event's one row too); and the bounds the site pass refuses are exactly its table's
    ``4 * max(1, 2R)`` cells, directly below the least bound or below the CNA reader's band."""
    c = corpus()
    rows = [c.R1, c.R2, c.R1][:events]
    files: dict[str, Any] = (
        {**c.BASE.study(), c.SV_META: c.META.encode(), c.SV_FILE: c.sv(rows)}
        if maf
        else c.data(c.sv(rows))
    )
    if cna:
        files = with_cna(files)
    directory = put(tmp_path, files)
    least = _least(tmp_path / "least", files)
    assert _core_cells(checked(directory)) == least
    width = 4 * max(1, 2 * events)
    bands: list[list[Any]] = []
    for cells in range(max(1, least - width - 30), least + 2):
        code = _refused_by(directory, cells)
        assert (code == "ok") == (cells >= least), (cells, code)
        assert code in {"ok", "onco.TOO_MANY_CELLS", "onco.TOO_MANY_CELLS sites"}, (cells, code)
        if bands and bands[-1][0] == code:
            bands[-1][2] = cells
        else:
            bands.append([code, cells, cells])
    (band,) = [b for b in bands if b[0].endswith(" sites")]
    assert band[2] - band[1] + 1 == width, bands
    above = bands[bands.index(band) + 1]
    assert above[0] == ("onco.TOO_MANY_CELLS" if cna else "ok"), bands
    assert above[1] == band[2] + 1


def test_the_site_pass_refuses_after_every_sv_reader_refusal(tmp_path: Path) -> None:
    """A file the SV reader refuses at its last row is refused by the reader at a bound where the
    site table would not pass: the site pass reads only what the reader accepted."""
    c = corpus()
    good = c.data(c.sv([c.R1, c.R2, c.row(Sample_Id="S3")]))
    bad = c.data(c.sv([c.R1, c.R2, c.row(Sample_Id="S9")]))
    least = _least(tmp_path / "a", good)
    limits = ImportLimits(import_cells=least - 1)
    with pytest.raises(ImportRefused) as raised:
        checked(put(tmp_path / "b", good), limits)
    (refusal,) = raised.value.refusals
    assert "".join(getattr(s, "text", "") for s in refusal.message).endswith(sites().TOO_MANY)
    with pytest.raises(ImportRefused) as raised:
        checked(put(tmp_path / "c", bad), limits)
    assert [str(r.code) for r in raised.value.refusals] == ["onco.UNKNOWN_SAMPLE"]


def test_the_site_pass_refuses_before_the_cna_file_is_read(tmp_path: Path) -> None:
    """A study whose CNA file the CNA reader refuses (a byte order mark) is refused by the site
    pass first where the site table passes the cell bound, and by the CNA reader otherwise."""
    c = corpus()
    cc = cna_corpus()
    files = with_cna(c.data(c.sv([c.R1, c.R2])), cc.BOM + cc.VALID)
    with pytest.raises(ImportRefused) as raised:
        checked(put(tmp_path / "a", files))
    assert [str(r.code) for r in raised.value.refusals] == ["onco.BYTE_ORDER_MARK"]
    without = c.data(c.sv([c.R1, c.R2]))
    least = _least(tmp_path / "b", without)
    with pytest.raises(ImportRefused) as raised:
        checked(put(tmp_path / "c", files), ImportLimits(import_cells=least - 1))
    (refusal,) = raised.value.refusals
    assert str(refusal.code) == "onco.TOO_MANY_CELLS"
    assert "".join(getattr(s, "text", "") for s in refusal.message).endswith(sites().TOO_MANY)


# --- Re-imports (D239, D241, D451) ---------------------------------------------------------------


def _table(world: Any, dataset: str) -> TableDescriptor | None:
    latest = world.store.latest(dataset)
    found = {d.id: d for d in world.store.descriptors(latest.manifest)}
    table = found.get(SITES)
    assert table is None or isinstance(table, TableDescriptor)
    return table


def test_a_0110_release_re_imported_gains_the_table_flagged(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same bytes: the table, its columns, its relationship and its flag are new, taken as
    new; a second re-import of the same bytes is ``NO_CHANGE``."""
    c = corpus()
    directory = put(world.root / "r", c.study())
    with monkeypatch.context() as patched:
        as_pack_0110(patched)
        world.publish("r", directory, registry, pack="onco")
    assert _table(world, "r") is None
    found = world.reimport("r", directory, registry, pack="onco")
    table = _table(world, "r")
    assert table is not None
    assert table.fields.withhold_under_k is True
    assert table.curation["/fields/withhold_under_k"].status == "imported"
    added = {change.descriptor for change in found.changes if change.happened == "added"}
    assert {SITES, f"rel:{SITES}.sample_id", f"{SITES}.gene"} <= added
    assert not any(change.happened == "kept" for change in found.changes)
    with pytest.raises(ImportRefused) as raised:
        world.reimport("r", directory, registry, pack="onco")
    assert [str(r.code) for r in raised.value.refusals] == ["NO_CHANGE"]


def test_a_re_import_without_the_sv_file_removes_both_tables(
    world: Any, registry: PackRegistry
) -> None:
    """The site table is withheld under a *k*, so its loss is given up by name (D472)."""
    c = corpus()
    world.publish("d", put(world.root / "d", c.study()), registry, pack="onco")
    assert _table(world, "d") is not None
    without = put(world.root / "d", c.study(meta_sv_DOT_txt=None, data_sv_DOT_txt=None))
    with pytest.raises(ImportRefused) as refused:
        world.reimport("d", without, registry, pack="onco")
    [refusal] = refused.value.refusals
    at = f"/descriptors/{SITES}/fields/withhold_under_k"
    assert (refusal.code, refusal.path) == ("PROTECTION_LOST", at)
    world.reimport("d", without, registry, pack="onco", gives_up=[SITES])
    latest = world.store.latest("d")
    ids = {d.id for d in world.store.descriptors(latest.manifest)}
    assert not {SITES, EVENTS, f"rel:{SITES}.sample_id"} & ids


@pytest.mark.parametrize("flag", [None, (False, "imported")])
def test_the_flag_is_kept_against_a_later_importer_that_drops_it(
    flag: tuple[Any, str] | None,
    world: Any,
    registry: PackRegistry,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D451's narrowing field: a later importer that builds the site table without the flag, or
    with ``false``, re-importing changed bytes, keeps the stored ``true`` and its entry verbatim
    (``kept``); the table itself stays."""
    c = corpus()
    world.publish("k", put(world.root / "k", c.study()), registry, pack="onco")
    before = _table(world, "k")
    assert before is not None
    with monkeypatch.context() as patched:
        with_flag(patched, flag)
        found = world.reimport(
            "k", put(world.root / "k", c.data(c.sv([c.R1, c.R2, c.R1]))), registry, pack="onco"
        )
    table = _table(world, "k")
    assert table is not None
    assert table.fields.withhold_under_k is True
    assert table.curation["/fields/withhold_under_k"] == before.curation["/fields/withhold_under_k"]
    kept = [(c.descriptor, c.pointer) for c in found.changes if c.happened == "kept"]
    assert kept == [(SITES, "/fields/withhold_under_k")]


@pytest.mark.parametrize("status", ["proposed", "imported_default"])
def test_a_flag_of_any_status_is_honoured(
    status: str, world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The restrictive direction (D451): an importer that sets the flag ``proposed`` or
    ``imported_default`` has its table withheld under *k* all the same."""
    from aibi.core.catalog.service import Catalog
    from aibi.core.schema.catalog import DescribeColumn

    c = corpus()
    with monkeypatch.context() as patched:
        with_flag(patched, (True, status))
        world.publish("h", put(world.root / "h", c.study()), registry, pack="onco")
    table = _table(world, "h")
    assert table is not None
    assert table.curation["/fields/withhold_under_k"].status == status
    catalog = Catalog(world.store, floor=3, registry=registry)
    column = DescribeColumn.model_validate({"dataset": "h", "column": f"{SITES}.gene"})
    served = catalog.describe_column(column).model_dump(mode="json")
    assert "SUPPRESSED" in json.dumps(served)


# --- Erasure (D445, D452) ------------------------------------------------------------------------


def test_erasing_a_sample_with_site_rows_follows_the_site_table_s_relationship(
    world: Any, registry: PackRegistry
) -> None:
    """The site table's relationship is one erasure follows: with the event table's own
    relationship gone (an operator's edit), erasing S1 is still blocked while a site row holds
    it."""
    from aibi.core.store.erasure import erase
    from aibi.core.store.store import StoreRefused

    c = corpus()
    world.publish("e", put(world.root / "e", c.study()), registry, pack="onco")
    world.curate(
        "e", registry, {"op": "remove_descriptor", "descriptor": f"rel:{EVENTS}.sample_id"}
    )
    latest = world.store.latest("e")
    ids = {d.id for d in world.store.descriptors(latest.manifest)}
    assert f"rel:{EVENTS}.sample_id" not in ids
    with pytest.raises(StoreRefused) as blocked:
        erase(world.store, "e", "samples", ["S1"], "operator:Ada")
    assert str(blocked.value.refusal.code) == "ERASURE_BLOCKED"


# --- The siteclass job's report check ------------------------------------------------------------

SERVER = HERE.parents[2]
REPORT = SERVER.parent / ".github" / "scripts" / "siteclass_report.py"
CLASS_TEST = "test_no_surface_under_k_splits_what_a_site_less_build_serves_alike"
COVERAGE_CLASS_TEST = "test_no_surface_under_k_splits_what_a_coverage_less_build_serves_alike"
FLAG_CLASS_TEST = "test_the_flag_and_sv_profiled_serve_no_site_row_under_k"
"""The site table's class test (D452), its coverage's (D454) and its flag's (D458), named apart so
that the report check sees each."""


def _report_xml(path: Path, cases: Sequence[tuple[str, str]]) -> Path:
    """A junit report of ``cases``, each a test name and the body of its case."""
    body = "".join(
        f"<testcase classname='x' name='{name}'>{inner}</testcase>" for name, inner in cases
    )
    path.write_text(f"<testsuites><testsuite>{body}</testsuite></testsuites>")
    return path


def test_the_siteclass_job_s_report_check_refuses_all_but_a_whole_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``siteclass_report.py``, run from ``server/`` as the job runs it: it expects every test
    function of ``tests/packs/onco/siteclass`` (the site table's class test, its coverage's and its
    flag's), and passes a report of all three passed; it fails (exit 1) on one or two of them
    alone, a skipped, failed or errored case, a pass with a teardown error, an empty report,
    another test's name or the name with a suffix, and a missing report."""
    script = _load_path(REPORT, "siteclass_report")
    monkeypatch.chdir(SERVER)
    assert script.expected() == {CLASS_TEST, COVERAGE_CLASS_TEST, FLAG_CLASS_TEST}
    other = (COVERAGE_CLASS_TEST, "")
    flag = (FLAG_CLASS_TEST, "")
    passed = (CLASS_TEST, "")
    assert script.main(str(_report_xml(tmp_path / "pass.xml", [passed, other, flag]))) == 0
    assert script.main(str(_report_xml(tmp_path / "one.xml", [passed]))) == 1
    assert script.main(str(_report_xml(tmp_path / "other.xml", [other, flag]))) == 1
    assert script.main(str(_report_xml(tmp_path / "two.xml", [passed, other]))) == 1
    broken = {
        "skipped": [(CLASS_TEST, "<skipped/>"), other, flag],
        "failed": [(CLASS_TEST, "<failure/>"), other, flag],
        "errored": [(CLASS_TEST, "<error/>"), other, flag],
        "a pass and a teardown error": [passed, other, flag, (CLASS_TEST, "<error/>")],
        "empty": [],
        "another test": [("test_something_else", ""), other, flag],
        "a suffix": [(CLASS_TEST + "_suffix", ""), other, flag],
    }
    for name, cases in broken.items():
        assert script.main(str(_report_xml(tmp_path / "broken.xml", cases))) == 1, name
    ran = subprocess.run(
        [sys.executable, str(REPORT), str(tmp_path / "missing.xml")],
        cwd=SERVER,
        capture_output=True,
        check=False,
    )
    assert ran.returncode == 1
