"""The MAF's ``Mutation_Status`` of ``NA`` or empty, read as the owner's assumed ``Somatic`` (SPEC
D450, D444, D448, M4.2b-2b-ii slice C2, pack 0.11.0).

What this module holds, each part by class, from the test's own model and never from the pack's
code read back:

- **the one decision** (``mutation.status_reading``): a category status declares
  ``assumed {value, tokens: ["", "NA", "Na", "nA", "na"]}``, ``imported``, with the other 148
  spellings as missing codes and the assumed value in its filter; a string status declares the
  152 and no assumption, as pack 0.10.0; the value is the file's single case variant of
  ``somatic`` by ``str.lower()``, else exact ``Somatic``;
- **the twins**: files that differ in one status cell spelled ``NA``, empty, ``Unknown``, ``N/A``
  or ``na``, or not written at all, give the same descriptors, with and without gene panel
  definitions, over every short file of a few values and at D228's boundaries (the decision is a
  function of the observed values, never of how many cells are ``NA`` or empty); the import
  report's notes differ only in the status's unset note, whose presence is a one-bit fact of the
  file's cells (stated, D448), and show no count under *k*;
- **the bound**: fifty observed statuses other than the assumed value withhold the coverage once
  the assumed value is counted, forty-nine build it;
- **look-alikes**: no code point look-alike of ``Somatic`` becomes the assumed value; each stays
  its own value.

The pack is imported inside the test bodies alone (``conftest.py``).
"""

import functools
import importlib
import importlib.util
import itertools
import json
import shutil
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from tests.core.importers.asking import given_up

from aibi.core.importers.errors import ImportRefused
from aibi.core.schema.limits import ImportLimits
from aibi.core.schema.pack_api import PackRegistry

HERE = Path(__file__).resolve().parent
WORDS = ("unknown", "na", "n/a", "null")
FAMILY = frozenset(
    "".join(spelled)
    for word in WORDS
    for spelled in itertools.product(*({c.lower(), c.upper()} for c in word))
)
"""The 152 spellings, the test's own: every ASCII case of each word."""
TOKENS = ("", "NA", "Na", "nA", "na")
"""The assumption's tokens, the test's own: the empty cell and every ASCII case of ``na``."""
CODES = FAMILY - frozenset(TOKENS)
"""The 148 missing codes of a status that declares its assumption."""
STATUS = "mutations.mutation_status"
COVERAGE = "cov:mutations.tumor_sample_barcode"
TWINS: tuple[str | None, ...] = ("NA", "", "Unknown", "N/A", "na", None)
"""The twin cell: a token, a missing code, or no row at all."""
VALUES = ("Somatic", "Germline", "SOMATIC")
"""The values a short file's statuses are drawn from: two case variants of somatic and another."""
BOUNDARY_VALUES = 50
"""D228's category bound, the test's own (``CATEGORY_VALUES``)."""
SPELLED_EVIDENCE = (
    "The spellings the pack reads as no value in this column, whatever the rows hold: every ASCII "
    "case of unknown, NA, N/A and null (D444); cBioPortal's validator reads them as values"
)
"""The evidence of a column's 152 missing codes (the class's, and a string status's), literal."""
STATUS_CODES_EVIDENCE = (
    "The spellings the pack reads as no value in this column, whatever the rows hold: every ASCII "
    "case of unknown, N/A and null (D444); its NA and empty cells are assumed (D450); cBioPortal's "
    "validator reads them as values"
)
"""The evidence of a category status's 148 missing codes, literal."""
ASSUMED_EVIDENCE = (
    "The owner's decision (D450): a mutation status of NA, in any case, or empty is read as "
    "Somatic, as the file writes it, and counted in every output that reads the column"
)
"""The evidence of the status's assumption, literal."""


def _load(name: str, file: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.cache
def corpus() -> ModuleType:
    return _load("panels_corpus_status", "panels_corpus.py")


def mutation() -> Any:
    return importlib.import_module("aibi.packs.onco.mutation")


DEFINITION = b"stable_id: IMPACT1\ndescription: A panel\ngene_list: TP53\tKRAS\tBRAF"


def study(statuses: Sequence[str], definitions: bool) -> dict[str, Any]:
    """The matrix study (S1, S2 on ``IMPACT1``, S3 ``NA``), its MAF's rows alternating TP53 on
    S1 and KRAS on S2, one a status of ``statuses``, with or without the definition."""
    c = corpus()
    rows = [
        {
            **(c.BASE.R1 if i % 2 == 0 else c.BASE.R2),
            "Start_Position": str(1000 + i),
            "End_Position": str(1000 + i),
            "Mutation_Status": status,
        }
        for i, status in enumerate(statuses)
    ]
    files: dict[str, Any] = {"data_mutations_DOT_txt": c.BASE.maf(rows)}
    if definitions:
        files["gene_panels__data_gene_panel_impact1_DOT_txt"] = DEFINITION
    return c.study(**files)


def imported(root: Path, files: Mapping[str, Any]) -> Any:
    """The pack's importer's result for ``files``, written to one directory, replaced each call,
    so that twins differ in nothing but their bytes."""
    from aibi.core.importers.confine import Confinement
    from aibi.core.schema.pack_api import ImportOptions

    onco = importlib.import_module("aibi.packs.onco")
    found = root / "study"
    if found.exists():
        shutil.rmtree(found)
    for name, content in files.items():
        target = found / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content if isinstance(content, bytes) else content.encode())
    confinement = Confinement.of(root)
    options = ImportOptions(
        dataset="s", reader=confinement, limits=ImportLimits(), at="2026-01-01T00:00:00Z"
    )
    return onco.PACK.importer.import_source(confinement.confine(found), options)


def model(statuses: Sequence[str]) -> dict[str, Any]:
    """The status column as the test's model reads it: D228's flag over the present cells (not
    empty, not of the 152), the assumed value (the single case variant of ``somatic`` among the
    observed values by ``str.lower()``, else ``Somatic``), the codes and the filter's values."""
    present = [s for s in statuses if s != "" and s not in FAMILY]
    distinct = set(present)
    category = 0 < len(distinct) <= BOUNDARY_VALUES and 2 * len(distinct) <= len(present)
    if not category:
        return {"datatype": "string", "codes": FAMILY, "assumed": None, "filter": distinct}
    variants = [v for v in distinct if v.lower() == "somatic"]
    value = variants[0] if len(variants) == 1 else "Somatic"
    return {
        "datatype": "category",
        "codes": CODES,
        "assumed": value,
        "filter": distinct | {value},
    }


def built(statuses: Sequence[str]) -> bool:
    """Whether the coverage is built over a file of these statuses (the class is a category on
    every row): the status a category, at most fifty values with the assumed one, each a token,
    none two equal in lower case."""
    found = model(statuses)
    values = found["filter"]
    return (
        found["datatype"] == "category"
        and len(values) <= BOUNDARY_VALUES
        and len({v.lower() for v in values}) == len(values)
    )


def dumped(result: Any) -> dict[str, Any]:
    return {d.id: d.model_dump(mode="json") for d in result.descriptors}


def bases() -> list[tuple[str, ...]]:
    """Every file of two or three statuses drawn from ``VALUES``; a lower-case ``somatic`` alone
    and beside another value, and two case variants, each a category (four cells); and D228's
    boundaries: 49, 50 and 51 distinct values other than somatic, each twice, and 49 of them with
    ``Somatic``."""
    found: list[tuple[str, ...]] = [
        cells for size in (2, 3) for cells in itertools.product(VALUES, repeat=size)
    ]
    found += [
        ("somatic", "somatic"),
        ("somatic", "somatic", "Germline", "Germline"),
        ("Somatic", "Somatic", "SOMATIC", "SOMATIC"),
        ("SOMATIC", "SOMATIC", "somatic", "somatic"),
    ]
    for count in (BOUNDARY_VALUES - 1, BOUNDARY_VALUES, BOUNDARY_VALUES + 1):
        found.append(tuple(f"V{i:02d}" for i in range(count) for _ in range(2)))
    found.append(
        (*(f"V{i:02d}" for i in range(BOUNDARY_VALUES - 1) for _ in range(2)), "Somatic", "Somatic")
    )
    return found


def twin(base: tuple[str, ...], cell: str | None) -> tuple[str, ...]:
    return base if cell is None else (*base, cell)


def test_the_reading_of_a_status() -> None:
    """``status_reading``'s table, literals: a string declares the 152 and no assumption, its
    filter the observed values; a category the 148, the tokens' value the single case variant
    (``SOMATIC`` alone stays ``SOMATIC``), else ``Somatic`` (none, or two variants), in the
    filter beside the observed values."""
    found = mutation()
    assert found.STATUS_TOKENS == TOKENS
    assert found.STATUS_CODES == CODES
    assert len(found.STATUS_CODES) == 148
    assert found.MISSING_SPELLINGS["Mutation_Status"] == FAMILY
    cases = {
        (False, ("Germline", "LOH")): ("string", FAMILY, None, ("Germline", "LOH")),
        (False, ()): ("string", FAMILY, None, ()),
        (True, ("Germline",)): ("category", CODES, "Somatic", ("Germline", "Somatic")),
        (True, ("SOMATIC", "LOH")): ("category", CODES, "SOMATIC", ("LOH", "SOMATIC")),
        (True, ("somatic",)): ("category", CODES, "somatic", ("somatic",)),
        (True, ("Somatic", "SOMATIC")): ("category", CODES, "Somatic", ("SOMATIC", "Somatic")),
        (True, ("somatic", "SOMATIC")): (
            "category",
            CODES,
            "Somatic",
            ("SOMATIC", "Somatic", "somatic"),
        ),
    }
    for (category, observed), wanted in cases.items():
        reading = found.status_reading(category, observed)
        got = (reading.datatype, reading.missing_codes, reading.assumed, reading.filter_values)
        assert got == wanted, (category, observed)


LOOK_ALIKES = (
    "\uff33omatic",  # a fullwidth S
    "\u00a0Somatic",  # a no-break space before
    "Somatic\u00a0",  # and after
    "\ufeffSomatic",  # a byte order mark inside the cell
    "\u200bSomatic",  # a zero-width space
    "\u017fomatic",  # a long s, which casefold() makes s
    "So\u0301matic",  # a combining accent
    "Somatic ",  # a space after
)


def read_rows(rows: Sequence[Mapping[str, str]]) -> Any:
    """The reader's result (``Maf``) over a MAF of ``rows``, with no definitions."""
    c = corpus()
    meta = importlib.import_module("aibi.packs.onco.meta")
    return mutation().read(
        c.BASE.maf(list(rows)),
        "m.txt",
        frozenset({"S1", "S2"}),
        meta.MutationFields(None, None, (), "GRCh37"),
        ImportLimits(),
    )


def test_each_filtered_column_counts_its_own_unset_cells() -> None:
    """``MafFilter.unset`` of each filtered column, cell by cell over the empty cell and each of
    the 152 spellings (the test's own set), both columns holding the cell on a skipped row (an
    empty class is refused on a validated one): the class counts the empty cell and all 152; the
    status counts its 148 codes alone, its empty and ``NA`` cells being the assumed value (D450);
    and no such cell is among the values."""
    c = corpus()
    skipped = {**c.BASE.R1, "Hugo_Symbol": "Unknown", "Entrez_Gene_Id": "0"}
    for cell in ("", *sorted(FAMILY)):
        read = read_rows(
            [c.BASE.R2, {**skipped, "Variant_Classification": cell, "Mutation_Status": cell}]
        )
        counts = {f.name: f.unset for f in read.filters}
        assert counts == {
            "Variant_Classification": 1,
            "Mutation_Status": int(cell in CODES),
        }, repr(cell)
        values = {f.name: f.values for f in read.filters}
        assert cell not in values["Variant_Classification"], repr(cell)
        assert cell not in values["Mutation_Status"], repr(cell)


@pytest.mark.parametrize("variant", LOOK_ALIKES)
def test_no_look_alike_of_somatic_becomes_the_assumed_value(variant: str) -> None:
    """A code point look-alike of ``Somatic`` (none of which ``str.lower()`` makes ``somatic``;
    the long s is one ``casefold()`` would) is its own value: the assumed value stays exact
    ``Somatic``, and the filter holds both apart (the coverage is then withheld for the
    look-alike, not a token, as before)."""
    c = corpus()
    read = read_rows(
        [
            {**c.BASE.R1, "Mutation_Status": variant},
            {**c.BASE.R2, "Mutation_Status": variant},
            {**c.BASE.R1, "Start_Position": "9", "End_Position": "9", "Mutation_Status": "NA"},
        ]
    )
    assert read.status is not None
    assert read.status.assumed == "Somatic"
    [status] = [f for f in read.filters if f.name == "Mutation_Status"]
    assert status.values == tuple(sorted({variant, "Somatic"}))


def test_twins_read_the_same_descriptors(tmp_path: Path) -> None:
    """Every file of ``bases``, with one more status cell from ``TWINS`` or none, with and without
    the definition: the descriptors are the same across the five twins of one more cell, and the
    status's and the coverage's are the same with no such row (whose absence moves the other
    columns' D228 counts, not the status's); the status's are the
    model's (datatype, codes, assumption, ``imported``), as is the coverage's filter where it is
    built; the notes differ only in the status's unset note, present exactly where the twin cell
    is a missing code and the coverage is built."""
    started = time.monotonic()
    checked = 0
    for definitions in (False, True):
        for base in bases():
            first: dict[str, Any] | None = None
            notes: dict[str | None, list[tuple[str, str | None, int | None]]] = {}
            for cell in TWINS:
                cells = twin(base, cell)
                result = imported(tmp_path, study(cells, definitions))
                found = dumped(result)
                if first is None:
                    first = found
                    wanted = model(cells)
                    status = found[STATUS]["fields"]
                    assert status["datatype"] == wanted["datatype"], base
                    assert set(status["missing_codes"]) == wanted["codes"], base
                    assumed = status.get("assumed")
                    if wanted["assumed"] is None:
                        assert assumed is None, base
                    else:
                        assert assumed == {"value": wanted["assumed"], "tokens": list(TOKENS)}
                        entry = found[STATUS]["curation"]["/fields/assumed"]
                        assert entry["status"] == "imported"
                    if definitions and built(cells):
                        record = found[COVERAGE]["fields"]["record_filter"]
                        assert record["mutation_status"] == sorted(wanted["filter"]), base
                        assert record["variant_classification"] == ["Missense_Mutation"], base
                    else:
                        assert COVERAGE not in found, base
                elif cell is None:
                    for key in (STATUS, COVERAGE):
                        assert found.get(key) == first.get(key), (definitions, base, key)
                else:
                    assert found == first, (definitions, base, cell)
                notes[cell] = [(n.kind, n.subject, n.count) for n in result.notes]
                checked += 1
            unset = [n for n in notes["Unknown"] if n[1] == STATUS]
            for cell, written in notes.items():
                others = [n for n in written if n[1] != STATUS]
                assert others == [n for n in notes[None] if n[1] != STATUS], (base, cell)
                mine = [n for n in written if n[1] == STATUS]
                coded = cell in ("Unknown", "N/A")
                if definitions and built(base) and coded:
                    assert [(k, s) for k, s, _ in mine] == [("not_proposed", STATUS)], (base, cell)
                elif not coded:
                    assert mine == [n for n in notes[None] if n[1] == STATUS], (base, cell)
            assert not (definitions and built(base)) or unset, base
    seconds = time.monotonic() - started
    print(f"status twins: {checked} imports in {seconds:.1f} s")
    assert checked == 2 * len(bases()) * len(TWINS)


def withheld_reason(result: Any) -> list[str]:
    return [
        "".join(getattr(s, "text", None) or getattr(s, "data", "") for s in n.message)
        for n in result.notes
        if n.subject == "mutations"
    ]


@pytest.mark.parametrize("count", [BOUNDARY_VALUES - 1, BOUNDARY_VALUES, BOUNDARY_VALUES + 1])
def test_the_assumed_value_counts_toward_the_category_bound(tmp_path: Path, count: int) -> None:
    """A category status of 49 distinct values other than somatic builds the coverage, its filter
    the 49 and ``Somatic``; of 50, the assumed value is the 51st and the coverage is withheld,
    saying so (not that a value is no identifier); of 51 the status is no category (D228) and the
    coverage is withheld for that, with no assumption declared."""
    cells = (*(f"V{i:02d}" for i in range(count) for _ in range(2)), "NA")
    result = imported(tmp_path, study(cells, True))
    found = dumped(result)
    reasons = withheld_reason(result)
    status = found[STATUS]["fields"]
    if count == BOUNDARY_VALUES - 1:
        assert reasons == []
        values = found[COVERAGE]["fields"]["record_filter"]["mutation_status"]
        assert values == sorted({*cells[:-1], "Somatic"})
        assert len(values) == BOUNDARY_VALUES
    elif count == BOUNDARY_VALUES:
        assert COVERAGE not in found
        assert status["assumed"] == {"value": "Somatic", "tokens": list(TOKENS)}
        assert len(reasons) == 1
        assert reasons == [
            "The study's gene panel definitions are read, and the mutations' coverage is "
            "withheld: the column Mutation_Status has more values than a category may once the "
            "assumed value is counted"
        ]
        assert "not an identifier" not in reasons[0]
    else:
        assert COVERAGE not in found
        assert status.get("assumed") is None
        assert status["datatype"] == "string"
        assert len(reasons) == 1
        assert "is not a category by D228's rule" in reasons[0]


def test_fifty_values_with_somatic_among_them_build(tmp_path: Path) -> None:
    """Fifty statuses, ``Somatic`` one of them: the assumed value is already counted, the filter
    holds the fifty and the coverage is built."""
    cells = tuple(f"V{i:02d}" for i in range(BOUNDARY_VALUES - 1) for _ in range(2))
    cells += ("Somatic", "Somatic", "")
    found = dumped(imported(tmp_path, study(cells, True)))
    assert len(found[COVERAGE]["fields"]["record_filter"]["mutation_status"]) == BOUNDARY_VALUES


def test_a_category_status_can_hold_fifty_one_present_values(
    world: Any, registry: PackRegistry
) -> None:
    """D228 says at most 50 distinct values, counted over the file's present cells; the assumed
    value is a present one in the typed column, so a category status of fifty statuses and one
    ``NA`` cell holds 51 distinct present values there (the coverage is then withheld, and the
    status stays a category; D448, D450). The typed column's distinct count at the boundary."""
    from aibi.core.schema.semantics import ObservationState

    cells = (*(f"V{i:02d}" for i in range(BOUNDARY_VALUES) for _ in range(2)), "NA")
    directory = world.root / "imports" / "fifty"
    for path, content in study(cells, False).items():
        target = directory / path.replace("__", "/").replace("_DOT_", ".")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content if isinstance(content, bytes) else content.encode())
    published = world.publish("fifty", directory, registry, pack="onco")
    descriptor = {d.id: d for d in world.store.descriptors(published.manifest)}[STATUS]
    assert descriptor.fields.datatype == "category"
    table = world.store.load(published.manifest).rows("mutations")
    present = {
        c.value
        for c in (table.cell(r, "mutation_status") for r in range(len(table)))
        if c.state == ObservationState.PRESENT
    }
    assert len(present) == BOUNDARY_VALUES + 1
    assert present == {*cells[:-1], "Somatic"}


TWIN_BASE = ("Germline", "Germline", "LOH", "LOH")
"""A category status with no somatic cell: the assumed value is exact ``Somatic``."""


def test_twins_publish_the_same_cells_and_notes_under_k(world: Any, registry: PackRegistry) -> None:
    """The twins through the real publish, with the definition: a token cell is PRESENT
    ``Somatic`` and a missing code UNKNOWN; the filter is the typed column's present values and
    ``Somatic``; the column's assumed total, with no *k*, counts the token cells; and the import
    report's notes
    through ``curation_queue`` under *k* = 5 are the same across the twins but for the status's
    unset note, which only a missing-coded twin has, and show no count."""
    from aibi.core.catalog.service import Catalog
    from aibi.core.catalog.tools import BY_NAME, call
    from aibi.core.engine.worker import Workers
    from aibi.core.schema.limits import QueryLimits
    from aibi.core.schema.semantics import ObservationState

    queues: dict[str | None, list[Any]] = {}
    for index, cell in enumerate(TWINS):
        name = f"t{index}"
        directory = world.root / "imports" / name
        for path, content in study(twin(TWIN_BASE, cell), True).items():
            target = directory / path.replace("__", "/").replace("_DOT_", ".")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content if isinstance(content, bytes) else content.encode())
        published = world.publish(name, directory, registry, pack="onco")
        table = world.store.load(published.manifest).rows("mutations")
        cells = [table.cell(r, "mutation_status") for r in range(len(table))]
        present = {c.value for c in cells if c.state == ObservationState.PRESENT}
        if cell is not None:
            last = cells[-1]
            if cell in TOKENS:
                assert (last.state, last.value) == (ObservationState.PRESENT, "Somatic")
            else:
                assert (last.state, last.value) == (ObservationState.UNKNOWN, None)
        descriptors = {d.id: d for d in world.store.descriptors(published.manifest)}
        record = descriptors[COVERAGE].model_dump(mode="json")["fields"]["record_filter"]
        assert set(record["mutation_status"]) == present | {"Somatic"}
        catalog = Catalog(world.store, registry=registry, workers=Workers(QueryLimits()), floor=5)
        answer = call(
            catalog,
            BY_NAME["curation_queue"],
            json.dumps({"dataset": name, "release": 1}).encode(),
        )
        assert not isinstance(answer, list), answer
        queues[cell] = json.loads(json.dumps(answer.model_dump(mode="json")).replace(name, "T"))
        shown = Catalog(world.store, registry=registry, workers=Workers(QueryLimits()))
        full = call(
            shown,
            BY_NAME["curation_queue"],
            json.dumps({"dataset": name, "release": 1}).encode(),
        )
        assert not isinstance(full, list), full
        [total] = [
            n["count"] for n in _notes(full.model_dump(mode="json")) if n["kind"] == "assumed"
        ]
        assert total == sum(1 for c in twin(TWIN_BASE, cell) if c in TOKENS), cell
    notes = {cell: _notes(queue) for cell, queue in queues.items()}
    for cell, written in notes.items():
        status = [n for n in written if STATUS in json.dumps(n) and "assumed" not in json.dumps(n)]
        others = [n for n in written if n not in status]
        assert others == [n for n in notes[None] if n not in _unset(notes[None])], cell
        assert bool(status) == (cell in ("Unknown", "N/A")), cell
        assert "count" not in json.dumps(written) or all(n.get("count") is None for n in written), (
            cell
        )


def _notes(queue: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []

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

    walk(queue)
    return [{k: v for k, v in n.items() if k != "reference"} for n in found]


def _unset(notes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [n for n in notes if STATUS in json.dumps(n) and "assumed" not in json.dumps(n)]


# --- The carry (D241, D450): a 0.10.0 release re-imported by 0.11.0 ----------------------------


def as_pack_0100(monkeypatch: pytest.MonkeyPatch) -> None:
    """The pack as 0.10.0 read the status: D228's datatype, the 152 codes and no assumption, the
    filter the observed values, and its unset count the empty cell and all 152."""
    found = mutation()

    def reading(category: bool, observed: Any) -> Any:
        datatype = "category" if category else "string"
        values = tuple(sorted(set(observed)))
        return found.StatusReading(datatype, found.MISSING_FAMILY, None, values)

    monkeypatch.setattr(found, "status_reading", reading)
    monkeypatch.setattr(found, "STATUS_CODES", found.MISSING_FAMILY | {""})


SHAPES: Mapping[str, tuple[str, ...]] = {
    "somatic": ("Somatic",) * 3 + ("Germline",) * 3 + ("NA", "na"),
    "none": ("Germline",) * 3 + ("LOH",) * 3 + ("NA", ""),
    "somatic, one more row": ("Somatic",) * 3 + ("Germline",) * 3 + ("NA", "na", "Somatic"),
}
"""Category statuses with ``NA`` cells: one with ``Somatic`` among its values, one without."""


def set_field(field: str, value: Any) -> dict[str, Any]:
    return {"op": "set", "descriptor": STATUS, "pointer": f"/fields/{field}", "value": value}


def remove_field(field: str) -> dict[str, Any]:
    return {"op": "remove", "descriptor": STATUS, "pointer": f"/fields/{field}"}


def put_study(world: Any, name: str, shape: str, definitions: bool) -> Path:
    directory = world.root / "imports" / name
    if directory.exists():
        shutil.rmtree(directory)
    for path, content in study(SHAPES[shape], definitions).items():
        target = directory / path.replace("__", "/").replace("_DOT_", ".")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content if isinstance(content, bytes) else content.encode())
    return directory


def carried(
    world: Any,
    registry: PackRegistry,
    monkeypatch: pytest.MonkeyPatch,
    shape: str,
    *sessions: Sequence[Mapping[str, Any]],
    definitions: bool = False,
) -> tuple[Path, Any]:
    """A study of ``shape`` published as 0.10.0 read it and curated with each of ``sessions``,
    then re-imported by the pack as it is: its directory and the re-import's result, or its
    refusal."""
    directory = put_study(world, "c", shape, definitions)
    with monkeypatch.context() as patched:
        as_pack_0100(patched)
        world.publish("c", directory, registry, pack="onco")
        before = {d.id: d for d in world.store.descriptors(world.store.latest("c").manifest)}
        assert before[STATUS].fields.assumed is None
        assert len(before[STATUS].fields.missing_codes or {}) == len(FAMILY)
    for edits in sessions:
        world.curate("c", registry, *edits)
    again = functools.partial(world.reimport, "c", directory, registry, pack="onco")
    found, ENDED["last"] = given_up(world.store, "c", again)
    return directory, found


ENDED: dict[str, Any] = {}
"""What the last re-import of ``carried`` asked for and was given up (D482)."""


def summary(world: Any, found: Any) -> dict[str, Any]:
    """What a re-import made of the status: its datatype, codes (their number), assumption, the
    curation status of each, the changes reported of it and its cells; and what the re-import asked
    for first, which was given up."""
    descriptor = {d.id: d for d in world.store.descriptors(found.manifest)}[STATUS]
    fields = descriptor.fields
    table = world.store.load(found.manifest).rows("mutations")
    assumed = fields.assumed
    return {
        **({"ended": ENDED["last"]} if ENDED["last"] else {}),
        "datatype": (fields.datatype, descriptor.curation["/fields/datatype"].status),
        "codes": (
            len(fields.missing_codes or {}),
            descriptor.curation["/fields/missing_codes"].status,
        ),
        "assumed": None
        if assumed is None
        else (assumed.value, descriptor.curation["/fields/assumed"].status),
        "changes": sorted(
            f"{c.pointer} {c.happened}" for c in found.changes if c.descriptor == STATUS
        ),
        "cells": [table.cell(r, "mutation_status").value for r in range(len(table))],
    }


OPERATOR_ASSUMED = (
    set_field("datatype", "category"),
    set_field("assumed", {"value": "Somatic", "tokens": [""]}),
)
"""An operator's assumption on a 0.10.0 release, before the pack declared one: the empty cell
alone (the ``NA`` family is a code there)."""
PLAIN = {
    "datatype": ("category", "proposed"),
    "codes": (148, "imported"),
    "assumed": ("Somatic", "imported"),
    "changes": ["/fields/assumed proposed", "/fields/missing_codes proposed"],
    "cells": ["Somatic"] * 3 + ["Germline"] * 3 + ["Somatic", "Somatic"],
}
CARRIES: Mapping[str, tuple[str, tuple[tuple[Mapping[str, Any], ...], ...], Any]] = {
    "no curation": ("somatic", (), PLAIN),
    "asserted string": (
        "somatic",
        ((set_field("datatype", "string"),),),
        {
            **PLAIN,
            "ended": {STATUS: {"datatype"}},
            "changes": [
                "/fields/assumed proposed",
                "/fields/datatype proposed",
                "/fields/missing_codes proposed",
            ],
        },
    ),
    "permissible values without the value": (
        "none",
        (
            (
                set_field("datatype", "category"),
                set_field(
                    "permissible_values", {"values": [{"value": "Germline"}, {"value": "LOH"}]}
                ),
            ),
        ),
        {
            **PLAIN,
            "ended": {STATUS: {"permissible_values"}},
            "datatype": ("category", "asserted"),
            "changes": [
                "/fields/assumed proposed",
                "/fields/missing_codes proposed",
                "/fields/permissible_values removed",
            ],
            "cells": ["Germline"] * 3 + ["LOH"] * 3 + ["Somatic", "Somatic"],
        },
    ),
    "identifier": (
        "somatic",
        ((set_field("identifier", True),),),
        {
            **PLAIN,
            "ended": {STATUS: {"identifier"}},
            "changes": [
                "/fields/assumed proposed",
                "/fields/identifier removed",
                "/fields/missing_codes proposed",
            ],
        },
    ),
    "asserted 152 codes": (
        "somatic",
        ((set_field("missing_codes", dict.fromkeys(sorted(FAMILY), "UNKNOWN")),),),
        {**PLAIN, "ended": {STATUS: {"missing_codes"}}},
    ),
    "operator's assumption": (
        "somatic",
        (OPERATOR_ASSUMED,),
        {**PLAIN, "ended": {STATUS: {"assumed"}}, "datatype": ("category", "asserted")},
    ),
    "operator's assumption, removed before the re-import": (
        "somatic",
        (OPERATOR_ASSUMED, (remove_field("assumed"),)),
        {**PLAIN, "datatype": ("category", "asserted")},
    ),
    "operator's assumption, re-tokened before the re-import": (
        "somatic",
        (
            OPERATOR_ASSUMED,
            (
                set_field("missing_codes", dict.fromkeys(sorted(CODES), "UNKNOWN")),
                set_field("assumed", {"value": "Somatic", "tokens": list(TOKENS)}),
            ),
        ),
        "NO_CHANGE",
    ),
}
"""D241's cases of the upgrade, each outcome a literal: with no curation the re-import takes the
codes' and the assumption's proposals; an operator's ``string``, permissible values without the
assumed value, ``identifier`` or asserted 152 codes, of which four are tokens now, do not hold with
the assumption, and are asked for and given up (``ended``, D482); so is an operator's own assumption
of the empty cell, which, carried over the pack's while the codes shrink, would make ``NA`` and
``na`` plain values (slice C1b); removed in a session first, the re-import takes the pack's;
re-tokened first (the four moved from the codes into the tokens in one session), the pack says what
the release has, and the re-import of the same study is ``NO_CHANGE``."""


@pytest.mark.parametrize("case", list(CARRIES))
def test_a_0_10_0_release_re_imported(
    case: str, world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``CARRIES``, through the real session and the real re-import of a study published as pack
    0.10.0 read it."""
    shape, sessions, wanted = CARRIES[case]
    if wanted == "NO_CHANGE":
        with pytest.raises(ImportRefused, match=wanted):
            carried(world, registry, monkeypatch, shape, *sessions)
        latest = world.store.descriptors(world.store.latest("c").manifest)
        [fields] = [each.fields for each in latest if each.id == STATUS]
        assert (len(fields.missing_codes), fields.assumed.value) == (148, "Somatic")
        return
    _, found = carried(world, registry, monkeypatch, shape, *sessions)
    assert summary(world, found) == wanted


def test_an_operator_s_assumption_is_asked_for_before_the_gate_with_a_coverage(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With the definition and the coverage built, the operator's assumption of the empty cell
    is asked for (slice C1b), before the gate's record filter: nothing else ends."""
    _, found = carried(world, registry, monkeypatch, "somatic", OPERATOR_ASSUMED, definitions=True)
    assert summary(world, found)["ended"] == {STATUS: {"assumed"}}


def test_no_assumption_after_the_upgrade_is_stable(
    world: Any, registry: PackRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An operator who wants no assumption after the upgrade removes it and asserts the 152 codes
    in one session; the next re-import carries both (the codes' inference unchanged, the
    assumption's removal kept) when the file changes, so the ``NA`` cells stay UNKNOWN."""
    directory, found = carried(world, registry, monkeypatch, "somatic")
    assert summary(world, found) == PLAIN
    world.curate(
        "c",
        registry,
        remove_field("assumed"),
        set_field("missing_codes", dict.fromkeys(sorted(FAMILY), "UNKNOWN")),
    )
    again = world.reimport(
        "c", put_study(world, "c", "somatic, one more row", False), registry, pack="onco"
    )
    got = summary(world, again)
    assert got["assumed"] is None
    assert got["codes"] == (152, "asserted")
    assert got["cells"] == ["Somatic"] * 3 + ["Germline"] * 3 + [None, None, "Somatic"]
    assert directory.exists()


def test_a_string_status_declares_nothing(world: Any, registry: PackRegistry) -> None:
    """A status D228 makes a string (two values of two present cells) declares the 152 and no
    assumption, as 0.10.0: its ``NA`` and empty cells are UNKNOWN, and the import report has no
    ``assumed`` note; a category status's report has one, of its token cells."""
    from aibi.core.schema.semantics import ObservationState

    kinds: dict[str, list[tuple[str, str | None, int | None]]] = {}
    for name, statuses in (
        ("string", ("Germline", "LOH", "NA", "")),
        ("category", ("Germline", "Germline", "NA", "")),
    ):
        directory = world.root / "imports" / name
        for path, content in study(statuses, False).items():
            target = directory / path.replace("__", "/").replace("_DOT_", ".")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content if isinstance(content, bytes) else content.encode())
        published = world.publish(name, directory, registry, pack="onco")
        table = world.store.load(published.manifest).rows("mutations")
        cells = [table.cell(r, "mutation_status") for r in range(len(table))]
        descriptor = {d.id: d for d in world.store.descriptors(published.manifest)}[STATUS]
        if name == "string":
            assert descriptor.fields.assumed is None
            assert "/fields/assumed" not in descriptor.curation
            assert set(descriptor.fields.missing_codes or {}) == FAMILY
            codes = descriptor.curation["/fields/missing_codes"]
            assert (codes.status, codes.evidence) == ("imported", SPELLED_EVIDENCE)
            assert [c.state for c in cells[2:]] == [ObservationState.UNKNOWN] * 2
        else:
            assert descriptor.fields.assumed is not None
            codes = descriptor.curation["/fields/missing_codes"]
            assert (codes.status, codes.evidence) == ("imported", STATUS_CODES_EVIDENCE)
            assumption = descriptor.curation["/fields/assumed"]
            assert (assumption.status, assumption.evidence) == ("imported", ASSUMED_EVIDENCE)
            assert [(c.state, c.value) for c in cells[2:]] == [
                (ObservationState.PRESENT, "Somatic")
            ] * 2
        kinds[name] = [(n.kind, n.subject, n.count) for n in published.notes if n.kind == "assumed"]
    assert kinds == {"string": [], "category": [("assumed", STATUS, 2)]}
