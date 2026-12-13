"""A cBioPortal study's descriptors, raw snapshots and layouts (SPEC §5, §10.1, §12.2, D407, D409).

``describe`` turns what discovery found and the clinical files the reader read into what the
pack's importer returns. Everything it writes is declared by the study (its meta files and the
clinical files' header rows) or fixed by the format, never computed from the rows (§10.1, D271),
but for four things the rows decide, each by a rule the core's own importers keep: whether a
``STRING`` column is a category (D228), a column's added missing spellings (D437), whether the
relationship from the samples to the patients is imported or proposed (D230, D241), and the
notes, whose counts D277 suppresses under *k*.

- **The dataset:** its ``name`` (the operator's, else the study meta's ``name``, else its
  ``cancer_study_identifier``, ``imported_default``), the study meta's ``description``,
  ``citation`` and ``references`` (``PMID:<id>`` for each id of ``pmid``), the source's location,
  the pack, and the ``onco`` extension's ``cancer_study_identifier``, ``type_of_cancer`` and
  ``reference_genome``, each as written (D407).
- **The tables** ``patients`` and ``samples``: entities, mapped to ``onco:patient`` and
  ``onco:sample``, keyed by ``PATIENT_ID`` and ``SAMPLE_ID``, each a text snapshot of its file's
  bytes read with ``clinical.SETTINGS``, with its meta pair as the ``meta`` member.
- **The columns**, in source order: label and definition from header rows 1 and 2, the header
  name as the original name, the priority row as ``attribute_priority``; a key is a ``string``
  and an identifier, with no missing codes; any other column has ``FIXED`` and its additions
  (``imported`` with none, ``imported_default`` with some), and the datatype its row declares:
  ``number``, ``boolean``, or for ``STRING`` a ``category`` (``proposed``) or a ``string``; the
  four survival times are a ``time_offset`` in months (``attributes.TIME_OFFSETS``).
- **The relationship** ``rel:samples.<patient id>``, many-to-one to the patients' key:
  ``imported`` when every sample's patient has a row, ``proposed`` otherwise, so that the gate
  drops it (D230), with a note of the samples whose patient has none; and beside it **the patient
  coverage** ``cov:samples.<patient id>``, ``parents: "all"`` (D457: every patient of the patient
  file has a sample in the sample file), declared only where no patient lacks a sample (a
  proposed coverage that holds survives the gate, so it is left out, with a note of the count of
  the patients with no sample), with the relationship's status, so that the gate drops it with a
  dangling relationship. No ``parent_scope``.

Every entry is ``importer:onco@<version>`` at the import's ``at``; the core writes each entry's
``inferred`` (``carry.with_inferences``). Ids come from ``normalise_names`` with the previous
release's names (D238); the tables' ids are fixed.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from pydantic import JsonValue, TypeAdapter

from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.ids import normalise_names
from aibi.core.schema.output import Segment, data, text
from aibi.core.schema.pack_api import ImportNote, Previous, Reshaped
from aibi.core.store.build import Layout
from aibi.core.store.sources import RawSource, SourceValue, TextSource, TypedSource
from aibi.packs.onco import cna, genepanels, panels, structural, structural_sites
from aibi.packs.onco.attributes import MONTHS_UNITS, PATIENT_ID, SAMPLE_ID, TIME_OFFSETS
from aibi.packs.onco.caselists import CaseList
from aibi.packs.onco.clinical import SETTINGS, Clinical, Column
from aibi.packs.onco.facets import PACK_ID
from aibi.packs.onco.meta import PATIENT, SAMPLE, StudyFields
from aibi.packs.onco.missing import FIXED
from aibi.packs.onco.mutation import (
    AMINO_ACID,
    BARCODE,
    COUNTS,
    ENTREZ,
    HUGO,
    IDENTIFIERS,
    MISSING_SPELLINGS,
    POSITIONS,
    STATUS,
    STATUS_TOKENS,
    Maf,
    MafColumn,
    StatusReading,
)
from aibi.packs.onco.refusals import shown

Status = Literal["imported", "imported_default", "proposed"]
Entry = tuple[JsonValue, Status, str | None]

_ADAPTER: TypeAdapter[Descriptor] = TypeAdapter(Descriptor)

PATIENTS = "patients"
SAMPLES = "samples"
MUTATIONS = "mutations"
CASE_LISTS = "case_lists"
MEMBERS = "case_list_members"
STRUCTURAL_VARIANTS = "structural_variants"
STRUCTURAL_VARIANT_SITES = "structural_variant_sites"
CNA_CALLS = "cna_calls"
CNA_ASSIGNMENT = "cna_assignment"
CNA_GROUPS = "cna_groups"
GENE_PANEL_MATRIX = "gene_panel_matrix"
TABLES: Mapping[str, tuple[str, str, str, str]] = MappingProxyType(
    {
        PATIENTS: ("Patients", "One row per patient", "onco:patient", f"CLINICAL:{PATIENT}"),
        SAMPLES: ("Samples", "One row per sample", "onco:sample", f"CLINICAL:{SAMPLE}"),
    }
)
"""Each table's label, grain, table concept and ``meta`` pair."""
KEYS: Mapping[str, str] = MappingProxyType({PATIENTS: PATIENT_ID, SAMPLES: SAMPLE_ID})

FORMAT = "cBioPortal's clinical file format: four header rows, then tab-separated fields"
DECLARED = "The clinical file's datatype row declares it"
CATEGORY = "A STRING column with few distinct values, at most 50 and at most half (D228)"
KEY = "The clinical file's key column (cBioPortal's clinical file format)"
FIXED_ONLY = "cBioPortal's null words, as its importer defines them (MissingAttributeValues)"
WITH_ADDITIONS = FIXED_ONLY + ", and spellings of them that occur in this column (D437)"
MONTHS = "cBioPortal's clinical file format: the survival time in months"
RELATIONSHIP = "A sample file's PATIENT_ID names the sample's patient"
PATIENT_COVERAGE = "Every patient of the patient file has a sample in the sample file (D457)"
PADDED = (
    " has cells with spaces around them, read as written; cBioPortal trims them, and trimming is "
    "not proposed"
)
DANGLING_RELATIONSHIP = (
    "samples whose patient has no row in the patient file; the relationship is proposed and the "
    "gate drops it; it returns when the patient file holds every sample's patient. If an operator "
    "removed it in a session, only putting it back in a session restores it"
)
DANGLING = (
    "samples whose patient has no row in the patient file; the relationship and the patient "
    "coverage are proposed and the gate drops them; they return when the patient file holds every "
    "sample's patient. If an operator removed either in a session, only putting it back in a "
    "session restores it"
)
UNSAMPLED = (
    "patients that have no sample in the sample file; the patient coverage is not declared by the "
    "importer (a question through the samples is not closed FALSE at a patient unless an operator "
    "declares it in a session); it is declared when every patient has a sample"
)
NO_PATIENTS = "the study has no patient file, so there is no patients table and no relationship"


class _Curation:
    def __init__(self, by: str, at: str) -> None:
        self.by = by
        self.at = at

    def entry(self, status: Status, evidence: str | None) -> dict[str, JsonValue]:
        found: dict[str, JsonValue] = {"status": status, "by": self.by, "at": self.at}
        if evidence is not None:
            found["evidence"] = evidence
        return found

    def descriptor(
        self,
        kind: str,
        id: str,
        label: tuple[str, Status],
        fields: Mapping[str, Entry],
        definition: str | None = None,
        extensions: Mapping[str, Entry] | None = None,
    ) -> Descriptor:
        curation: dict[str, JsonValue] = {"/label": self.entry(label[1], None)}
        written: dict[str, JsonValue] = {
            "kind": kind,
            "id": id,
            "version": 1,
            "label": label[0],
        }
        if definition is not None:
            written["definition"] = definition
            curation["/definition"] = self.entry("imported", None)
        members: dict[str, JsonValue] = {}
        for name, (value, status, evidence) in fields.items():
            members[name] = value
            curation[f"/fields/{name}"] = self.entry(status, evidence)
        written["fields"] = members
        if extensions:
            own: dict[str, JsonValue] = {}
            for name, (value, status, evidence) in extensions.items():
                own[name] = value
                curation[f"/extensions/{PACK_ID}/{name}"] = self.entry(status, evidence)
            written["extensions"] = {PACK_ID: own}
        written["curation"] = curation
        return _ADAPTER.validate_python(written)


def _dataset(
    curation: _Curation, fields: StudyFields, name: str | None, location: str | None
) -> Descriptor:
    title: tuple[str, Status]
    if name is not None:
        title = (name, "imported")
    elif fields.name is not None:
        title = (fields.name, "imported")
    else:
        title = (fields.cancer_study_identifier, "imported_default")
    members: dict[str, Entry] = {"name": (title[0], title[1], None)}
    if fields.description is not None:
        members["description"] = (fields.description, "imported", None)
    if fields.citation is not None:
        members["citation"] = ([fields.citation], "imported", None)
    if fields.pmid is not None:
        references: list[JsonValue] = [f"PMID:{token.strip()}" for token in fields.pmid.split(",")]
        members["references"] = (references, "imported", None)
    if location is not None:
        members["source"] = ({"kind": "files", "location": location}, "imported", None)
    members["packs"] = ([PACK_ID], "imported", None)
    extensions: dict[str, Entry] = {
        "cancer_study_identifier": (fields.cancer_study_identifier, "imported", None),
        "type_of_cancer": (fields.type_of_cancer, "imported", None),
    }
    if fields.reference_genome is not None:
        extensions["reference_genome"] = (fields.reference_genome, "imported", None)
    return curation.descriptor("dataset", "dataset", title, members, extensions=extensions)


def _datatype(column: Column) -> tuple[Entry, Entry | None]:
    """A column's datatype entry, and its units' where it has units."""
    if column.key:
        return ("string", "imported", KEY), None
    if column.declared == "NUMBER":
        timed = TIME_OFFSETS.get(column.name)
        if timed is not None:
            return ("time_offset", timed, MONTHS), (MONTHS_UNITS, timed, MONTHS)
        return ("number", "imported", DECLARED), None
    if column.declared == "BOOLEAN":
        return ("boolean", "imported", DECLARED), None
    if column.category:
        return ("category", "proposed", CATEGORY), None
    return ("string", "imported", DECLARED), None


def _column(curation: _Curation, table: str, id: str, column: Column) -> Descriptor:
    datatype, units = _datatype(column)
    fields: dict[str, Entry] = {"datatype": datatype}
    if units is not None:
        fields["units"] = units
    if column.key:
        fields["identifier"] = (True, "imported", KEY)
    else:
        codes: dict[str, JsonValue] = {**FIXED, **column.additions}
        ordered: dict[str, JsonValue] = dict(sorted(codes.items()))
        status: Status = "imported_default" if column.additions else "imported"
        evidence = WITH_ADDITIONS if column.additions else FIXED_ONLY
        fields["missing_codes"] = (ordered, status, evidence)
    fields["source"] = ({"original_name": column.name}, "imported", None)
    extensions: dict[str, Entry] = {"attribute_priority": (column.priority, "imported", None)}
    return curation.descriptor(
        "column",
        f"{table}.{id}",
        (column.label, "imported"),
        fields,
        definition=column.definition,
        extensions=extensions,
    )


def _table(curation: _Curation, table: str, file: Clinical, key: str) -> Descriptor:
    label, grain, concept, meta = TABLES[table]
    source: dict[str, JsonValue] = {
        "kind": "file",
        "name": table,
        "original_name": file.name,
        "parse": SETTINGS.model_dump(mode="json"),
    }
    fields: dict[str, Entry] = {
        "grain": (grain, "imported", FORMAT),
        "role": ("entity", "imported", FORMAT),
        "primary_key": ([key], "imported", FORMAT),
        "maps_to": ({"concept": concept}, "imported", FORMAT),
        "source": (source, "imported_default", FORMAT),
    }
    extensions: dict[str, Entry] = {"meta": (meta, "imported", None)}
    return curation.descriptor(
        "table", table, (label, "imported_default"), fields, extensions=extensions
    )


def _renamed(subject: str, original: str) -> ImportNote:
    return ImportNote("renamed", subject, [text("The original name was "), data(original)])


def _padded(subject: str, column: Column) -> ImportNote:
    message: list[Segment] = [text("The column "), data(column.name), text(PADDED)]
    return ImportNote(
        "not_proposed", subject, message, count=column.padded, rows=column.padded_rows
    )


MAF_FORMAT = "cBioPortal's mutation file format (MAF): tab-separated, a line of column names"
MAF_INTEGER = "cBioPortal's validator reads this column as an integer"
MAF_MISSING = "The spellings cBioPortal's validator reads as no value in this column"
MAF_CATEGORY = "A MAF column whose values the format lists, with few distinct values (D228)"
MAF_TEXT = "A MAF column the pack has no rule for, read as text"
MAF_GENE = "cBioPortal's mutation file format: the gene's symbol, as written"
MAF_SAMPLE = "cBioPortal's mutation file format: a sample's id"
MUTATION_RELATIONSHIP = "A MAF's Tumor_Sample_Barcode names the sample (D444: every barcode is one)"
CASE_LIST_FORMAT = "cBioPortal's case list format: one file a list, read as keys and values"
MEMBER_RELATIONSHIP = "A case list's case_list_ids name samples of the sample file"
LIST_RELATIONSHIP = "A member row belongs to the case list it was read from"
MAF_MISSING_CODES: Mapping[str, Mapping[str, str]] = MappingProxyType(
    {
        ENTREZ: MappingProxyType({"0": "UNKNOWN", "NA": "UNKNOWN"}),
        **{column: MappingProxyType({"NA": "UNKNOWN"}) for column in POSITIONS},
        **{column: MappingProxyType({".": "UNKNOWN"}) for column in COUNTS},
    }
)
"""The spellings the reference reads as no value in an integer column: ``0`` and ``NA`` as an
Entrez id (V:1813-1816), ``NA`` as a position (V:1876, V:2388), ``.`` as a count (V:2244)."""
MAF_TEXT_MISSING_CODES: Mapping[str, Mapping[str, str]] = MappingProxyType(
    {
        HUGO: MappingProxyType({"NA": "UNKNOWN", "Unknown": "UNKNOWN"}),
        **{column: MappingProxyType({"NA": "UNKNOWN", "NULL": "UNKNOWN"}) for column in AMINO_ACID},
    }
)
"""The spellings the reference reads as no value in a text column, exactly as written: ``NA`` and
``Unknown`` as a gene symbol (V:1806-1810), ``NULL`` and ``NA`` as an amino-acid change
(V:1637). A padded ``NA`` or ``Unknown`` symbol, which the reference strips first, is refused on
a validated row (``PADDED_VALUE``, D444)."""
MAF_SPELLED_MISSING = (
    "The spellings the pack reads as no value in this column, whatever the rows hold: every ASCII "
    "case of unknown, NA, N/A and null (D444); cBioPortal's validator reads them as values"
)
MAF_SPELLED_MISSING_CODES: Mapping[str, Mapping[str, str]] = MappingProxyType(
    {
        column: MappingProxyType(dict.fromkeys(sorted(spellings), "UNKNOWN"))
        for column, spellings in MISSING_SPELLINGS.items()
    }
)
"""``Variant_Classification``'s and ``Mutation_Status``'s missing codes, each of the 152 spellings
of ``mutation.MISSING_FAMILY`` (D444, M4.2b-2b-ii): declared in every MAF study, ``imported``. A
look-alike of one (``UNKNOWN `` padded, a fullwidth ``NA``, a blank-looking cell) is refused
(``MISSING_SPELLING``). A status that declares its assumption has the 148 of
``mutation.STATUS_CODES`` instead (``status_reading``, D450)."""
MAF_STATUS_MISSING = (
    "The spellings the pack reads as no value in this column, whatever the rows hold: every ASCII "
    "case of unknown, N/A and null (D444); its NA and empty cells are assumed (D450); cBioPortal's "
    "validator reads them as values"
)
MAF_ASSUMED = (
    "The owner's decision (D450): a mutation status of NA, in any case, or empty is read as "
    "Somatic, as the file writes it, and counted in every output that reads the column"
)


def _status_fields(fields: dict[str, Entry], reading: StatusReading) -> None:
    """The status's datatype, missing codes and assumption, from the one decision the reader made
    (``mutation.status_reading``, D450)."""
    if reading.datatype == "category":
        fields["datatype"] = ("category", "proposed", MAF_CATEGORY)
    else:
        fields["datatype"] = ("string", "imported", MAF_TEXT)
    codes: dict[str, JsonValue] = dict.fromkeys(sorted(reading.missing_codes), "UNKNOWN")
    if reading.assumed is None:
        fields["missing_codes"] = (codes, "imported", MAF_SPELLED_MISSING)
        return
    fields["missing_codes"] = (codes, "imported", MAF_STATUS_MISSING)
    value: dict[str, JsonValue] = {"value": reading.assumed, "tokens": list(STATUS_TOKENS)}
    fields["assumed"] = (value, "imported", MAF_ASSUMED)


def _maf_column(
    curation: "_Curation", id: str, column: MafColumn, status: StatusReading | None = None
) -> Descriptor:
    fields: dict[str, Entry] = {}
    codes = MAF_MISSING_CODES.get(column.name)
    text_codes = MAF_TEXT_MISSING_CODES.get(column.name)
    if codes is not None:
        fields["datatype"] = ("integer", "imported", MAF_INTEGER)
        written: dict[str, JsonValue] = dict(sorted(codes.items()))
        fields["missing_codes"] = (written, "imported", MAF_MISSING)
    elif column.category:
        fields["datatype"] = ("category", "proposed", MAF_CATEGORY)
    else:
        fields["datatype"] = ("string", "imported", MAF_TEXT)
    if text_codes is not None:
        found: dict[str, JsonValue] = dict(sorted(text_codes.items()))
        fields["missing_codes"] = (found, "imported", MAF_MISSING)
    spelled = MAF_SPELLED_MISSING_CODES.get(column.name)
    if spelled is not None:
        family: dict[str, JsonValue] = dict(spelled)
        fields["missing_codes"] = (family, "imported", MAF_SPELLED_MISSING)
        if status is not None and column.name == STATUS:  # None guards the default argument
            _status_fields(fields, status)
    if column.name in IDENTIFIERS:
        fields["identifier"] = (True, "imported", MAF_SAMPLE)
    if column.name == HUGO:
        fields["maps_to"] = ({"concept": "onco:gene_symbol"}, "imported", MAF_GENE)
    fields["source"] = ({"original_name": column.name}, "imported", None)
    return curation.descriptor(
        "column", f"{MUTATIONS}.{id}", (column.name, "imported_default"), fields
    )


def _relationship(
    curation: "_Curation",
    child: str,
    column: str,
    parent: str,
    key: str,
    evidence: str,
    cardinality: str = "many-to-one",
) -> Descriptor:
    return curation.descriptor(
        "relationship",
        f"rel:{child}.{column}",
        (f"{child}.{column} to {parent}", "imported_default"),
        {
            "child_table": (child, "imported", evidence),
            "child_columns": ([column], "imported", evidence),
            "parent_table": (parent, "imported", evidence),
            "parent_columns": ([key], "imported", evidence),
            "cardinality": (cardinality, "imported", evidence),
        },
    )


def _plain_table(
    curation: "_Curation",
    table: str,
    label_grain: tuple[str, str],
    role: str,
    key: list[JsonValue] | None,
    concept: str,
    source: dict[str, JsonValue],
    evidence: str,
    extensions: Mapping[str, Entry] | None = None,
    more: Mapping[str, Entry] | None = None,
) -> Descriptor:
    label, grain = label_grain
    fields: dict[str, Entry] = {
        "grain": (grain, "imported", evidence),
        "role": (role, "imported", evidence),
    }
    if key is not None:
        fields["primary_key"] = (key, "imported", evidence)
    fields["maps_to"] = ({"concept": concept}, "imported", evidence)
    fields["source"] = (source, "imported_default", evidence)
    fields.update(more or {})
    return curation.descriptor(
        "table", table, (label, "imported_default"), fields, extensions=extensions
    )


def _text_column(
    curation: "_Curation", table: str, id: str, label: str, identifier: bool = False
) -> Descriptor:
    fields: dict[str, Entry] = {"datatype": ("string", "imported", CASE_LIST_FORMAT)}
    if identifier:
        fields["identifier"] = (True, "imported", CASE_LIST_FORMAT)
    fields["source"] = ({"original_name": id}, "imported", None)
    return curation.descriptor("column", f"{table}.{id}", (label, "imported"), fields)


FILTER_MEMBER = "variant_classification_filter"
"""The mutations table's member that states the mutation meta's skip set (D456)."""
FILTER_EVIDENCE = (
    "The mutation meta's variant_classification_filter as cBioPortal's loader reads it, or the "
    "loader's default where the meta has none (D456)"
)


ASSESSED_MEMBER = "all_assessed"
"""The member of the ``mutations`` and the ``structural_variant_sites`` tables that says whether
every sample of the study was assessed for that data type (D458)."""
MUT_ASSESSED_EVIDENCE = (
    "Whether every sample of the sample file is assigned a defined gene panel by its gene panel "
    "matrix mutations cell (none NA, WGS, WXS, WXS/WGS or an id with no definition, none missing "
    "from the matrix), read from the matrix and the sample file, never from a row (D458)"
)
SV_ASSESSED_EVIDENCE = (
    "Whether every sample of the sample file is assigned a defined gene panel by its gene panel "
    "matrix structural_variants cell (none NA, WGS, WXS, WXS/WGS or an id with no definition, "
    "none missing from the matrix), read from the matrix and the sample file, never from a site "
    "row (D458)"
)


def mutations_assessed(coverage: genepanels.Coverage | None, samples: frozenset[str]) -> bool:
    """The ``mutations`` table's ``all_assessed`` (D458): the study's definitions assign every
    sample of the sample file a defined panel by its ``mutations`` cell; ``False`` where the study
    has no definitions. A coverage withheld for its filter does not change it: the flag and the
    coverage are separate fields."""
    if coverage is None:
        return False
    return genepanels.all_assessed(coverage.definitions.assignment, samples)


def sites_assessed(coverage: genepanels.SvCoverage | None, samples: frozenset[str]) -> bool:
    """The site table's ``all_assessed`` (D458): every sample of the sample file is assigned a
    defined panel by its ``structural_variants`` cell; ``False`` where the study has no
    definitions or the matrix no such column. From the matrix and the sample file alone, never
    from a site row (D451's pack duty, D452)."""
    if coverage is None:
        return False
    return genepanels.all_assessed(coverage.assignment, samples)


def skip_member(listed: Sequence[str] | None) -> dict[str, JsonValue]:
    """The ``variant_classification_filter`` member: ``{"default": true}`` where the mutation meta
    has no filter, else ``{"listed": [...]}``, its classes as the loader reads them (D456)."""
    if listed is None:
        return {"default": True}
    return {"listed": list[JsonValue](listed)}


def _mutations(
    curation: "_Curation", maf: Maf, previous: Previous | None, sample_key: str, assessed: bool
) -> tuple[list[Descriptor], RawSource, Layout, list[ImportNote]]:
    before = previous.columns.get(MUTATIONS) if previous is not None else None
    names = [column.name for column in maf.columns]
    ids = normalise_names(names, "column", before)
    source: dict[str, JsonValue] = {
        "kind": "file",
        "name": MUTATIONS,
        "original_name": maf.name,
        "parse": maf.settings.model_dump(mode="json"),
    }
    descriptors = [
        _plain_table(
            curation,
            MUTATIONS,
            ("Mutations", "One row per mutation call of the MAF"),
            "measurement",
            None,
            "onco:mutation",
            source,
            MAF_FORMAT,
            {
                "meta": ("MUTATION_EXTENDED:MAF", "imported", None),
                FILTER_MEMBER: (skip_member(maf.listed), "imported", FILTER_EVIDENCE),
                ASSESSED_MEMBER: (assessed, "imported", MUT_ASSESSED_EVIDENCE),
            },
        )
    ]
    notes: list[ImportNote] = []
    for id, column in zip(ids, maf.columns, strict=True):
        descriptors.append(_maf_column(curation, id, column, maf.status))
        if id != column.name.lower():
            notes.append(_renamed(f"{MUTATIONS}.{id}", column.name))
    barcode = ids[names.index(BARCODE)]
    descriptors.append(
        _relationship(curation, MUTATIONS, barcode, SAMPLES, sample_key, MUTATION_RELATIONSHIP)
    )
    layout = Layout(MUTATIONS, tuple(zip(ids, names, strict=True)))
    return descriptors, TextSource(maf.data), layout, notes


SV_FORMAT = (
    "cBioPortal's structural variant file format: tab-separated, a line of column names, one row "
    "per event as the file holds it (D445)"
)
SV_INTEGER = "cBioPortal's structural variant format writes this column as an integer"
SV_MISSING = "The spellings cBioPortal's validator reads as no value in this column (D445)"
SV_CATEGORY = (
    "A column cBioPortal's validator checks against a list, with few distinct values (D228)"
)
SV_TEXT = "A structural variant column the pack has no rule for, read as text"
SV_GENE = "cBioPortal's structural variant format: a site's gene symbol, as written"
SV_SAMPLE_ID = "cBioPortal's structural variant format: a sample's id"
SV_RELATIONSHIP = "A structural variant file's Sample_Id names the sample (D445: every one is one)"
SV_MISSING_CODES: Mapping[str, str] = MappingProxyType(
    dict.fromkeys(sorted(structural.NULL), "UNKNOWN")
)
"""The spellings the reference reads as no value in its seven columns, after ``str.strip()``
(V:3220): ``''``, ``NA``, ``Unknown`` and ``0``, declared for the status, the build and each
site's symbol and Entrez id (``structural.NULL_COLUMNS``), so that none is published as a value.
A spelling with whitespace around it is refused (``PADDED_VALUE``, D445)."""


def _sv_column(curation: "_Curation", id: str, column: structural.SvColumn) -> Descriptor:
    fields: dict[str, Entry] = {}
    if column.name in structural.INTEGERS:
        fields["datatype"] = ("integer", "imported", SV_INTEGER)
    elif column.category:
        fields["datatype"] = ("category", "proposed", SV_CATEGORY)
    else:
        fields["datatype"] = ("string", "imported", SV_TEXT)
    if column.name in structural.NULL_COLUMNS:
        codes: dict[str, JsonValue] = dict(SV_MISSING_CODES)
        fields["missing_codes"] = (codes, "imported", SV_MISSING)
    if column.name == structural.SAMPLE:
        fields["identifier"] = (True, "imported", SV_SAMPLE_ID)
    if column.name in structural.HUGO:
        fields["maps_to"] = ({"concept": "onco:gene_symbol"}, "imported", SV_GENE)
    fields["source"] = ({"original_name": column.name}, "imported", None)
    return curation.descriptor(
        "column", f"{STRUCTURAL_VARIANTS}.{id}", (column.name, "imported_default"), fields
    )


def _structural_variants(
    curation: "_Curation", sv: structural.Structural, previous: Previous | None, sample_key: str
) -> tuple[list[Descriptor], RawSource, Layout, list[ImportNote]]:
    before = previous.columns.get(STRUCTURAL_VARIANTS) if previous is not None else None
    names = [column.name for column in sv.columns]
    ids = normalise_names(names, "column", before)
    source: dict[str, JsonValue] = {
        "kind": "file",
        "name": STRUCTURAL_VARIANTS,
        "original_name": sv.name,
        "parse": sv.settings.model_dump(mode="json"),
    }
    descriptors = [
        _plain_table(
            curation,
            STRUCTURAL_VARIANTS,
            ("Structural variants", "One row per structural variant event, as the file holds it"),
            "measurement",
            None,
            "onco:structural_variant",
            source,
            SV_FORMAT,
            {"meta": ("STRUCTURAL_VARIANT:SV", "imported", None)},
        )
    ]
    notes: list[ImportNote] = []
    for id, column in zip(ids, sv.columns, strict=True):
        descriptors.append(_sv_column(curation, id, column))
        if id != column.name.lower():
            notes.append(_renamed(f"{STRUCTURAL_VARIANTS}.{id}", column.name))
    sample = ids[names.index(structural.SAMPLE)]
    descriptors.append(
        _relationship(curation, STRUCTURAL_VARIANTS, sample, SAMPLES, sample_key, SV_RELATIONSHIP)
    )
    layout = Layout(STRUCTURAL_VARIANTS, tuple(zip(ids, names, strict=True)))
    return descriptors, TextSource(sv.data), layout, notes


SITES_FORMAT = (
    "cBioPortal's structural variant file format, read again: two rows an event, its site 1 then "
    "its site 2, in the file's order, each with the event's sample and status (D452)"
)
SITES_WITHHELD = (
    "Two rows an event of the structural variants table: its statistics stand in fixed ratio to "
    "that table's, so they are withheld wherever a disclosure setting applies (D451, D452)"
)
SITES_SITE = (
    "cBioPortal's structural variant format: the event's site the row is, 1 for its Site1 columns "
    "and 2 for its Site2 columns (D452)"
)
SITES_GENE = (
    "cBioPortal's structural variant format: the site's SiteN_Hugo_Symbol, as written, and a "
    "spelling of no value where the file has no such column (D452)"
)
SITES_STATUS = (
    "cBioPortal's structural variant format: the event's SV_Status, a column its validator checks "
    "against a list of two kinds, so a category whatever the rows (D452)"
)
SITES_RELATIONSHIP = (
    "A structural variant file's Sample_Id names the sample of each of its event's sites (D445, "
    "D452)"
)


def _structural_variant_sites(
    curation: "_Curation", sites: structural_sites.Sites, sample_key: str, assessed: bool
) -> tuple[list[Descriptor], RawSource, Layout]:
    """The site table (D452): every field declared from the format, none from the rows, the
    table withheld under *k* (D451); its ``all_assessed`` from the matrix and the sample file
    (D458)."""
    table = STRUCTURAL_VARIANT_SITES
    source: dict[str, JsonValue] = {"kind": "pack", "name": table, "original_name": sites.name}
    codes: dict[str, JsonValue] = dict(SV_MISSING_CODES)
    descriptors = [
        _plain_table(
            curation,
            table,
            ("Structural variant sites", "One row per site of a structural variant event"),
            "measurement",
            None,
            "onco:structural_variant_site",
            source,
            SITES_FORMAT,
            {
                "meta": ("STRUCTURAL_VARIANT:SV", "imported", None),
                ASSESSED_MEMBER: (assessed, "imported", SV_ASSESSED_EVIDENCE),
            },
            {"withhold_under_k": (True, "imported", SITES_WITHHELD)},
        ),
        _cna_column(
            curation,
            table,
            "sample_id",
            "Sample id",
            SV_SAMPLE_ID,
            {"identifier": (True, "imported", SV_SAMPLE_ID)},
        ),
        curation.descriptor(
            "column",
            f"{table}.site",
            ("Site", "imported"),
            {
                "datatype": ("integer", "imported", SITES_SITE),
                "source": ({"original_name": "site"}, "imported", None),
            },
        ),
        _cna_column(
            curation,
            table,
            "gene",
            "Gene",
            SITES_GENE,
            {
                "missing_codes": (codes, "imported", SV_MISSING),
                "maps_to": ({"concept": "onco:gene_symbol"}, "imported", SITES_GENE),
            },
        ),
        curation.descriptor(
            "column",
            f"{table}.sv_status",
            ("SV status", "imported"),
            {
                "datatype": ("category", "imported", SITES_STATUS),
                "missing_codes": (dict(codes), "imported", SV_MISSING),
                "source": ({"original_name": "sv_status"}, "imported", None),
            },
        ),
        _relationship(curation, table, "sample_id", SAMPLES, sample_key, SITES_RELATIONSHIP),
    ]
    columns = structural_sites.COLUMNS
    layout = Layout(table, tuple((name, name) for name in columns))
    return descriptors, TypedSource(columns, sites.rows), layout


CNA_FORMAT = (
    "cBioPortal's discrete copy-number format: a matrix of genes by samples, unpivoted into one "
    "row per call; a 0 (neutral) is dropped and counted, an NA (not assessed) is empty (D401, "
    "D446)"
)
CNA_COVERAGE = (
    "The samples' patterns of NA in the discrete copy-number matrix: a group per distinct pattern, "
    "and the genes it assessed (D446)"
)
CNA_LEVELS = (
    "cBioPortal's discrete copy-number format: its calls other than 0, the absent value, which "
    "the column never holds, and -1.5 only where the file holds it (D401, D407, D446)"
)
CNA_MAP = (
    "cBioPortal's discrete copy-number levels; -1.5 as -2, as cBioPortal's loader is said to read "
    "it, which the pinned reference does not show (D446)"
)
CNA_GENE = "cBioPortal's discrete copy-number format: a row's Hugo_Symbol, as written"
CNA_SAMPLE = "cBioPortal's discrete copy-number format: a sample's id, a column of the matrix"
CNA_GROUP = "A pattern's id: the digest of the genes it assessed (D446)"
CNA_RELATIONSHIP = (
    "A discrete copy-number matrix's columns are samples of the sample file (D446: every one is "
    "one)"
)
CNA_HALVES = (
    " holds -1.5, as the matrix writes it; cBioPortal's loader is said to read it as -2 (not "
    "verified against its source), which the column's value map states, for a curator to assert"
)

CNA_IGNORED_KEY = (
    " repeats genes on rows that cBioPortal keys as an earlier row's (by the Entrez gene id, else "
    "the symbol): it keeps the earlier row and ignores these, reading none of their cells, and so "
    "does the pack (D460); {cells} of their cells are other than 0 and NA as written, unchecked"
)
CNA_IGNORED_SYMBOL = (
    " repeats gene symbols under other keys on rows whose values are an earlier row's: cBioPortal "
    "keeps both rows, the table, keyed by the symbol, one, so the pack ignores these, losing no "
    "value (D460)"
)
CNA_IGNORED_LINES = (
    "; the rows listed are lines of the file, counted from 1, not data rows as other notes' are"
)
"""Said after each ignored-rows note: its ``rows`` are the file's own line numbers."""


def _cna_column(
    curation: "_Curation",
    table: str,
    id: str,
    label: str,
    evidence: str,
    more: Mapping[str, Entry] | None = None,
) -> Descriptor:
    fields: dict[str, Entry] = {"datatype": ("string", "imported", evidence), **(more or {})}
    fields["source"] = ({"original_name": id}, "imported", None)
    return curation.descriptor("column", f"{table}.{id}", (label, "imported"), fields)


def cna_levels(halves: int) -> tuple[str, ...]:
    """The ``cna`` column's levels: ``cna.LEVELS``, ``-1.5`` only where a published row holds a
    ``-1.5`` cell (``halves`` of them; pack 0.14.0, D446, D455; a row ignored as a repeat, D460,
    holds none that counts). It is a one-bit fact of the cells, which
    lets the ``onco.genomic`` leaf see whether ``HOMDEL`` needs a curator's assertion of the value
    map; the value map keeps the entries of these. The permissible values are served under every
    *k*, so where the table is withheld under *k* they still give that bit away: D451's stated gap
    of descriptor fields derived from rows, not a bit served elsewhere already (D455)."""
    return tuple(level for level in cna.LEVELS if level != cna.HALF or halves)


def _cna(
    curation: "_Curation", found: cna.Cna, sample_key: str
) -> tuple[list[Descriptor], dict[str, RawSource], dict[str, Layout], list[ImportNote], Reshaped]:
    def source(table: str) -> dict[str, JsonValue]:
        return {"kind": "pack", "name": table, "original_name": found.name}

    held = cna_levels(found.halves)
    levels: dict[str, JsonValue] = {
        "values": [{"value": level} for level in held],
        "ordered": True,
    }
    value_map = {raw: level for raw, level in cna.VALUE_MAP.items() if raw in held}
    mapping: dict[str, JsonValue] = {
        "concept": "onco:cna_level",
        "transform": {"value_map": dict(value_map)},
    }
    meta: Mapping[str, Entry] = {"meta": ("COPY_NUMBER_ALTERATION:DISCRETE", "imported", None)}
    descriptors = [
        _plain_table(
            curation,
            CNA_CALLS,
            (
                "Copy-number calls",
                "One row per sample and gene the matrix calls other than 0 or NA",
            ),
            "measurement",
            ["sample_id", "gene"],
            "onco:cna_call",
            source(CNA_CALLS),
            CNA_FORMAT,
            meta,
        ),
        _cna_column(
            curation,
            CNA_CALLS,
            "sample_id",
            "Sample id",
            CNA_SAMPLE,
            {"identifier": (True, "imported", CNA_SAMPLE)},
        ),
        _cna_column(
            curation,
            CNA_CALLS,
            "gene",
            "Gene",
            CNA_GENE,
            {"maps_to": ({"concept": "onco:gene_symbol"}, "imported", CNA_GENE)},
        ),
        curation.descriptor(
            "column",
            f"{CNA_CALLS}.cna",
            ("Copy-number level", "imported"),
            {
                "datatype": ("category", "imported", CNA_LEVELS),
                "permissible_values": (levels, "imported", CNA_LEVELS),
                "maps_to": (mapping, "imported", CNA_MAP),
                "source": ({"original_name": "cna"}, "imported", None),
            },
        ),
        _plain_table(
            curation,
            CNA_ASSIGNMENT,
            ("Copy-number assignments", "One row per sample the matrix assessed at some gene"),
            "coverage",
            None,
            "onco:cna_assignment",
            source(CNA_ASSIGNMENT),
            CNA_COVERAGE,
            meta,
        ),
        _cna_column(curation, CNA_ASSIGNMENT, "sample_id", "Sample id", CNA_SAMPLE),
        _cna_column(curation, CNA_ASSIGNMENT, "group", "Group", CNA_GROUP),
        _plain_table(
            curation,
            CNA_GROUPS,
            ("Copy-number groups", "One row per group and gene its samples were assessed at"),
            "coverage",
            None,
            "onco:cna_group",
            source(CNA_GROUPS),
            CNA_COVERAGE,
            meta,
        ),
        _cna_column(curation, CNA_GROUPS, "group", "Group", CNA_GROUP),
        _cna_column(curation, CNA_GROUPS, "gene", "Gene", CNA_GENE),
        _relationship(curation, CNA_CALLS, "sample_id", SAMPLES, sample_key, CNA_RELATIONSHIP),
    ]
    parents: dict[str, JsonValue] = {
        "assignment": {
            "table": CNA_ASSIGNMENT,
            "parent_columns": {"sample_id": sample_key},
            "group_column": "group",
        },
        "groups": {
            "table": CNA_GROUPS,
            "group_column": "group",
            "scope_columns": {"gene": "gene"},
        },
    }
    descriptors.append(
        curation.descriptor(
            "coverage",
            f"cov:{CNA_CALLS}.sample_id",
            (f"{CNA_CALLS}.sample_id coverage", "imported_default"),
            {
                "relationship": (f"rel:{CNA_CALLS}.sample_id", "imported", CNA_COVERAGE),
                "parents": (parents, "imported", CNA_COVERAGE),
            },
        )
    )
    columns = {
        CNA_CALLS: ("sample_id", "gene", "cna"),
        CNA_ASSIGNMENT: ("sample_id", "group"),
        CNA_GROUPS: ("group", "gene"),
    }
    rows: dict[str, tuple[tuple[SourceValue, ...], ...]] = {
        CNA_CALLS: found.calls,
        CNA_ASSIGNMENT: found.assignment,
        CNA_GROUPS: found.groups,
    }
    sources: dict[str, RawSource] = {
        table: TypedSource(names, rows[table]) for table, names in columns.items()
    }
    layouts = {
        table: Layout(table, tuple((name, name) for name in names))
        for table, names in columns.items()
    }
    notes: list[ImportNote] = []
    if found.halves:
        message: list[Segment] = [text("The column "), data("cna"), text(CNA_HALVES)]
        notes.append(ImportNote("not_proposed", f"{CNA_CALLS}.cna", message, count=found.halves))
    if found.unread:
        said: list[Segment] = [text("The discrete copy-number file ")]
        said.extend(shown(found.name))
        said.append(text(" has gene columns the pack does not import: "))
        for index, column in enumerate(found.unread):
            said.extend([text(", " if index else ""), data(column)])
        notes.append(ImportNote("not_proposed", CNA_CALLS, said))
    for ignored in found.ignored:
        told: list[Segment] = [text("The discrete copy-number file ")]
        told.extend(shown(found.name))
        if ignored.reason == cna.KEY:
            told.append(text(CNA_IGNORED_KEY.format(cells=ignored.cells) + CNA_IGNORED_LINES))
        else:
            told.append(text(CNA_IGNORED_SYMBOL + CNA_IGNORED_LINES))
        notes.append(
            ImportNote("not_proposed", CNA_CALLS, told, count=ignored.rows, rows=ignored.lines)
        )
    reshaped = Reshaped(
        column="cna",
        absent=(cna.ABSENT,),
        dropped=found.dropped,
        digest=found.digest,
        empty=found.empty,
    )
    return descriptors, sources, layouts, notes, reshaped


MATRIX_FORMAT = (
    "cBioPortal's gene panel matrix format: tab-separated, a line of column names, SAMPLE_ID and "
    "one column a profile's stable_id, one row a sample (D447)"
)
MATRIX_SAMPLE = "cBioPortal's gene panel matrix format: a sample's id, once a file"
MATRIX_PANEL = (
    "cBioPortal's gene panel matrix format: the gene panel the sample was profiled with for the "
    "column's profile, as written; the pack reads no panel's definition (D447)"
)
MATRIX_CATEGORY = "A gene panel matrix column with few distinct panels (D228)"
MATRIX_MISSING = (
    "cBioPortal's gene panel matrix format: NA gives no panel, so whether the sample was profiled "
    "is unknown (D437, D447)"
)
MATRIX_RELATIONSHIP = (
    "A gene panel matrix's SAMPLE_ID names a sample of the sample file, once (D447: every one is "
    "one)"
)
MATRIX_MISSING_CODES: Mapping[str, str] = MappingProxyType({panels.NA: "UNKNOWN"})
"""The gene panel matrix's one missing spelling, ``NA`` exactly as written (V:3420): no panel is
given (D447)."""


def _matrix_column(
    curation: "_Curation", id: str, column: panels.MatrixColumn, key: bool
) -> Descriptor:
    fields: dict[str, Entry] = {}
    if key:
        fields["datatype"] = ("string", "imported", MATRIX_SAMPLE)
        fields["identifier"] = (True, "imported", MATRIX_SAMPLE)
    else:
        if column.category:
            fields["datatype"] = ("category", "proposed", MATRIX_CATEGORY)
        else:
            fields["datatype"] = ("string", "imported", MATRIX_PANEL)
        codes: dict[str, JsonValue] = dict(MATRIX_MISSING_CODES)
        fields["missing_codes"] = (codes, "imported", MATRIX_MISSING)
    fields["source"] = ({"original_name": column.name}, "imported", None)
    return curation.descriptor(
        "column", f"{GENE_PANEL_MATRIX}.{id}", (column.name, "imported_default"), fields
    )


def _gene_panel_matrix(
    curation: "_Curation", matrix: panels.Matrix, previous: Previous | None, sample_key: str
) -> tuple[list[Descriptor], RawSource, Layout, list[ImportNote]]:
    before = previous.columns.get(GENE_PANEL_MATRIX) if previous is not None else None
    names = [column.name for column in matrix.columns]
    ids = normalise_names(names, "column", before)
    source: dict[str, JsonValue] = {
        "kind": "file",
        "name": GENE_PANEL_MATRIX,
        "original_name": matrix.name,
        "parse": matrix.settings.model_dump(mode="json"),
    }
    descriptors = [
        _plain_table(
            curation,
            GENE_PANEL_MATRIX,
            ("Gene panel matrix", "One row per sample the gene panel matrix lists"),
            "measurement",
            [ids[0]],
            "onco:gene_panel_matrix",
            source,
            MATRIX_FORMAT,
            {"meta": ("GENE_PANEL_MATRIX:GENE_PANEL_MATRIX", "imported", None)},
        )
    ]
    notes: list[ImportNote] = []
    for index, (id, column) in enumerate(zip(ids, matrix.columns, strict=True)):
        descriptors.append(_matrix_column(curation, id, column, index == 0))
        if id != column.name.lower():
            notes.append(_renamed(f"{GENE_PANEL_MATRIX}.{id}", column.name))
    descriptors.append(
        _relationship(
            curation,
            GENE_PANEL_MATRIX,
            ids[0],
            SAMPLES,
            sample_key,
            MATRIX_RELATIONSHIP,
            "one-to-one",
        )
    )
    layout = Layout(GENE_PANEL_MATRIX, tuple(zip(ids, names, strict=True)))
    return descriptors, TextSource(matrix.data), layout, notes


MUTATION_COVERAGE = (
    "The study's gene panel definitions (gene_panels/), each sample assigned the panel its gene "
    "panel matrix mutations cell names, and the genes each panel lists (D448)"
)
MUTATION_FILTER = (
    "The MAF's variant classifications and mutation statuses, each as the file writes it: the "
    "kinds of row the coverage speaks for (D448)"
)
MUTATION_PANEL = "A gene panel definition's stable_id, as written (D448)"
MUTATION_GENE = "A gene panel definition's gene_list: a gene symbol, as written (D448)"
MUTATION_WITHHELD = (
    "The study's gene panel definitions are read, and the mutations' coverage is withheld: "
)
MUTATION_UNUSED = "Gene panel definitions no sample's gene panel matrix mutations cell names"
MUTATION_UNSET = (
    " has cells that are empty or a spelling of no value: a row of one is UNKNOWN to a question "
    "the coverage closes, never a closed FALSE"
)
MUTATION_STATUS_UNSET = (
    " has cells that are a spelling of no value (unknown, N/A or null, in any case; an empty or NA "
    "cell is the assumed value, D450): a row of one is UNKNOWN to a question the coverage closes, "
    "never a closed FALSE"
)
MUTATION_OUTSIDE = (
    "Values of the mutations' row-kind filter that are not a variant classification or mutation "
    "status the MAF format names; two spellings of one kind are read as two kinds (D448)"
)
MUTATION_UNLISTED = (
    "Mutation rows whose gene symbol no gene panel definition lists, by an alias or a symbol "
    "outside the panels; each is evidence where it is, and a definition's gene is never read "
    "through it (D448)"
)


def _mutation_coverage(
    curation: "_Curation",
    found: genepanels.Coverage,
    ids: Mapping[str, str],
    sample_key: str,
) -> tuple[list[Descriptor], dict[str, RawSource], dict[str, Layout], list[ImportNote]]:
    """The MAF's coverage (D448): its two tables, their columns and the coverage descriptor, or a
    note of why it is withheld; and the notes of the samples it leaves out and of what it reads
    of the MAF."""
    definitions = found.definitions
    notes: list[ImportNote] = [
        ImportNote(
            "not_proposed",
            genepanels.MUTATION_ASSIGNMENT,
            [text(genepanels.LEFT_OUT[reason])],
            count=count,
        )
        for reason, count in definitions.left
    ]
    if definitions.unused:
        notes.append(
            ImportNote(
                "not_proposed",
                genepanels.MUTATION_GROUPS,
                [text(MUTATION_UNUSED)],
                count=definitions.unused,
            )
        )
    if found.withheld is not None:
        notes.append(
            ImportNote("not_proposed", MUTATIONS, [text(MUTATION_WITHHELD + found.withheld)])
        )
        return [], {}, {}, notes

    def source(table: str) -> dict[str, JsonValue]:
        return {"kind": "pack", "name": table, "original_name": genepanels.GENE_PANELS}

    meta: Mapping[str, Entry] = {"meta": ("MUTATION_EXTENDED:MAF", "imported", None)}
    assignment, groups = genepanels.MUTATION_ASSIGNMENT, genepanels.MUTATION_GROUPS
    descriptors = [
        _plain_table(
            curation,
            assignment,
            ("Mutation panel assignments", "One row per sample assigned a defined gene panel"),
            "coverage",
            None,
            "onco:mutation_assignment",
            source(assignment),
            MUTATION_COVERAGE,
            meta,
        ),
        _cna_column(curation, assignment, "sample_id", "Sample id", MATRIX_SAMPLE),
        _cna_column(curation, assignment, "panel", "Panel", MUTATION_PANEL),
        _plain_table(
            curation,
            groups,
            ("Mutation panel genes", "One row per defined gene panel and gene it lists"),
            "coverage",
            None,
            "onco:mutation_group",
            source(groups),
            MUTATION_COVERAGE,
            meta,
        ),
        _cna_column(curation, groups, "panel", "Panel", MUTATION_PANEL),
        _cna_column(curation, groups, "gene", "Gene", MUTATION_GENE),
    ]
    barcode = ids[BARCODE]
    parents: dict[str, JsonValue] = {
        "assignment": {
            "table": assignment,
            "parent_columns": {"sample_id": sample_key},
            "group_column": "panel",
        },
        "groups": {
            "table": groups,
            "group_column": "panel",
            "scope_columns": {"gene": ids[HUGO]},
        },
    }
    record_filter: dict[str, JsonValue] = {
        ids[name]: list(values) for name, values in found.record_filter
    }
    descriptors.append(
        curation.descriptor(
            "coverage",
            f"cov:{MUTATIONS}.{barcode}",
            (f"{MUTATIONS}.{barcode} coverage", "imported_default"),
            {
                "relationship": (f"rel:{MUTATIONS}.{barcode}", "imported", MUTATION_COVERAGE),
                "parents": (parents, "imported", MUTATION_COVERAGE),
                "record_filter": (record_filter, "imported", MUTATION_FILTER),
            },
        )
    )
    columns = {assignment: ("sample_id", "panel"), groups: ("panel", "gene")}
    rows: dict[str, tuple[tuple[SourceValue, ...], ...]] = {
        assignment: definitions.assignment,
        groups: definitions.groups,
    }
    sources: dict[str, RawSource] = {
        table: TypedSource(names, rows[table]) for table, names in columns.items()
    }
    layouts = {
        table: Layout(table, tuple((name, name) for name in names))
        for table, names in columns.items()
    }
    for name, count in found.unset:
        unset = MUTATION_STATUS_UNSET if name == STATUS else MUTATION_UNSET
        said: list[Segment] = [text("The column "), data(name), text(unset)]
        notes.append(ImportNote("not_proposed", f"{MUTATIONS}.{ids[name]}", said, count=count))
    if found.outside:
        notes.append(
            ImportNote(
                "not_proposed",
                f"cov:{MUTATIONS}.{barcode}",
                [text(MUTATION_OUTSIDE)],
                count=found.outside,
            )
        )
    return descriptors, sources, layouts, notes


SV_COVERAGE = (
    "The study's gene panel definitions (gene_panels/), each sample assigned the panel its gene "
    "panel matrix structural_variants cell names, and the genes each panel lists (D454)"
)
SV_NO_COVERAGE = (
    "The study's gene panel definitions are read, and the structural variant sites have no "
    "coverage: "
)
SV_UNUSED = "Gene panel definitions no sample's gene panel matrix structural_variants cell names"


def _sv_coverage(
    curation: "_Curation", found: genepanels.SvCoverage, sample_key: str
) -> tuple[list[Descriptor], dict[str, RawSource], dict[str, Layout], list[ImportNote]]:
    """The SV site table's coverage (D454): its two tables, their columns and the coverage
    descriptor of the site table's relationship, scope ``gene``, no row-kind filter; or a note of
    why there is none. Every note follows the matrix and the definitions, none the site rows
    (D451's pack duty)."""
    assignment, groups = genepanels.SV_ASSIGNMENT, genepanels.SV_GROUPS
    notes: list[ImportNote] = [
        ImportNote("not_proposed", assignment, [text(genepanels.SV_LEFT_OUT[reason])], count=count)
        for reason, count in found.left
    ]
    if found.absent is not None:
        notes.append(
            ImportNote(
                "not_proposed",
                STRUCTURAL_VARIANT_SITES,
                [text(SV_NO_COVERAGE + found.absent)],
            )
        )
        return [], {}, {}, notes
    if found.unused:
        notes.append(ImportNote("not_proposed", groups, [text(SV_UNUSED)], count=found.unused))

    def source(table: str) -> dict[str, JsonValue]:
        return {"kind": "pack", "name": table, "original_name": genepanels.GENE_PANELS}

    meta: Mapping[str, Entry] = {"meta": ("STRUCTURAL_VARIANT:SV", "imported", None)}
    descriptors = [
        _plain_table(
            curation,
            assignment,
            (
                "Structural variant panel assignments",
                "One row per sample assigned a defined gene panel for its structural variants",
            ),
            "coverage",
            None,
            "onco:structural_variant_assignment",
            source(assignment),
            SV_COVERAGE,
            meta,
        ),
        _cna_column(curation, assignment, "sample_id", "Sample id", MATRIX_SAMPLE),
        _cna_column(curation, assignment, "panel", "Panel", MUTATION_PANEL),
        _plain_table(
            curation,
            groups,
            (
                "Structural variant panel genes",
                "One row per defined gene panel and gene it lists",
            ),
            "coverage",
            None,
            "onco:structural_variant_group",
            source(groups),
            SV_COVERAGE,
            meta,
        ),
        _cna_column(curation, groups, "panel", "Panel", MUTATION_PANEL),
        _cna_column(curation, groups, "gene", "Gene", MUTATION_GENE),
    ]
    parents: dict[str, JsonValue] = {
        "assignment": {
            "table": assignment,
            "parent_columns": {"sample_id": sample_key},
            "group_column": "panel",
        },
        "groups": {
            "table": groups,
            "group_column": "panel",
            "scope_columns": {"gene": "gene"},
        },
    }
    child = STRUCTURAL_VARIANT_SITES
    descriptors.append(
        curation.descriptor(
            "coverage",
            f"cov:{child}.sample_id",
            (f"{child}.sample_id coverage", "imported_default"),
            {
                "relationship": (f"rel:{child}.sample_id", "imported", SV_COVERAGE),
                "parents": (parents, "imported", SV_COVERAGE),
            },
        )
    )
    columns = {assignment: ("sample_id", "panel"), groups: ("panel", "gene")}
    rows: dict[str, tuple[tuple[SourceValue, ...], ...]] = {
        assignment: found.assignment,
        groups: found.definitions.groups,
    }
    sources: dict[str, RawSource] = {
        table: TypedSource(names, rows[table]) for table, names in columns.items()
    }
    layouts = {
        table: Layout(table, tuple((name, name) for name in names))
        for table, names in columns.items()
    }
    return descriptors, sources, layouts, notes


LIST_COLUMNS = ("stable_id", "name", "description", "category")
MEMBER_COLUMNS = ("case_list", "sample_id")


def _case_lists(
    curation: "_Curation", lists: Sequence[CaseList], sample_key: str
) -> tuple[list[Descriptor], dict[str, RawSource], dict[str, Layout]]:
    def source(table: str) -> dict[str, JsonValue]:
        return {"kind": "pack", "name": table, "original_name": "case_lists"}

    descriptors = [
        _plain_table(
            curation,
            CASE_LISTS,
            ("Case lists", "One row per case list of the study"),
            "entity",
            ["stable_id"],
            "onco:case_list",
            source(CASE_LISTS),
            CASE_LIST_FORMAT,
        ),
        _text_column(curation, CASE_LISTS, "stable_id", "Stable id"),
        _text_column(curation, CASE_LISTS, "name", "Name"),
        _text_column(curation, CASE_LISTS, "description", "Description"),
        _text_column(curation, CASE_LISTS, "category", "Category"),
        _plain_table(
            curation,
            MEMBERS,
            ("Case list members", "One row per sample id a case list names, repeats kept"),
            "link",
            None,
            "onco:case_list_member",
            source(MEMBERS),
            CASE_LIST_FORMAT,
        ),
        _text_column(curation, MEMBERS, "case_list", "Case list"),
        _text_column(curation, MEMBERS, "sample_id", "Sample id", identifier=True),
        _relationship(curation, MEMBERS, "case_list", CASE_LISTS, "stable_id", LIST_RELATIONSHIP),
        _relationship(curation, MEMBERS, "sample_id", SAMPLES, sample_key, MEMBER_RELATIONSHIP),
    ]
    rows: list[tuple[SourceValue, ...]] = [
        (found.stable_id, found.name, found.description, found.category) for found in lists
    ]
    members: list[tuple[SourceValue, ...]] = [
        (found.stable_id, sample) for found in lists for sample in found.ids
    ]
    sources: dict[str, RawSource] = {
        CASE_LISTS: TypedSource(LIST_COLUMNS, tuple(rows)),
        MEMBERS: TypedSource(MEMBER_COLUMNS, tuple(members)),
    }
    layouts = {
        CASE_LISTS: Layout(CASE_LISTS, tuple((name, name) for name in LIST_COLUMNS)),
        MEMBERS: Layout(MEMBERS, tuple((name, name) for name in MEMBER_COLUMNS)),
    }
    return descriptors, sources, layouts


def list_cells(lists: Sequence[CaseList]) -> int:
    """The cells the core counts for the two case-list tables (columns times rows, at least one
    row each), when the study has any list."""
    if not lists:
        return 0
    members = sum(len(found.ids) for found in lists)
    return len(LIST_COLUMNS) * max(1, len(lists)) + len(MEMBER_COLUMNS) * max(1, members)


@dataclass(frozen=True)
class Described:
    """What ``describe`` gives: the importer's result's parts, and the notes, in order."""

    descriptors: list[Descriptor]
    sources: dict[str, RawSource]
    layouts: dict[str, Layout]
    notes: list[ImportNote]
    reshaped: dict[str, Reshaped]


def describe(
    fields: StudyFields,
    files: Sequence[Clinical],
    *,
    by: str,
    at: str,
    location: str | None,
    name: str | None = None,
    previous: Previous | None = None,
    maf: Maf | None = None,
    lists: Sequence[CaseList] = (),
    sv: structural.Structural | None = None,
    sites: structural_sites.Sites | None = None,
    copy_number: cna.Cna | None = None,
    matrix: panels.Matrix | None = None,
    coverage: genepanels.Coverage | None = None,
    sv_coverage: genepanels.SvCoverage | None = None,
) -> Described:
    """The study's descriptors, snapshots, layouts and notes: ``files`` are the clinical files,
    the patient file first where there is one; ``maf`` the study's MAF, read, and ``lists`` its
    case lists (D444); ``sv`` its structural variant file, read (D445), and ``sites`` its sites'
    table (D452); ``copy_number`` its discrete
    copy-number matrix, read, whose table's dropped cells are declared (D401, D446); ``matrix`` its
    gene panel matrix, read (D447); ``coverage`` the MAF's coverage from the study's gene panel
    definitions, built or withheld (D448); ``sv_coverage`` the site table's from the same
    definitions, built or absent (D454)."""
    curation = _Curation(by, at)
    descriptors: list[Descriptor] = [_dataset(curation, fields, name, location)]
    sources: dict[str, RawSource] = {}
    layouts: dict[str, Layout] = {}
    notes: list[ImportNote] = []
    ids_of: dict[str, list[str]] = {}
    for file in files:
        table = PATIENTS if file.role == "patient" else SAMPLES
        before = previous.columns.get(table) if previous is not None else None
        ids = normalise_names([column.name for column in file.columns], "column", before)
        ids_of[table] = ids
        key = ids[[column.name for column in file.columns].index(KEYS[table])]
        descriptors.append(_table(curation, table, file, key))
        for id, column in zip(ids, file.columns, strict=True):
            subject = f"{table}.{id}"
            descriptors.append(_column(curation, table, id, column))
            if id != column.name.lower():
                notes.append(_renamed(subject, column.name))
        for id, column in zip(ids, file.columns, strict=True):
            if column.padded:
                notes.append(_padded(f"{table}.{id}", column))
        sources[table] = TextSource(file.data)
        layouts[table] = Layout(
            table, tuple((id, column.name) for id, column in zip(ids, file.columns, strict=True))
        )
    sample = next(file for file in files if file.role == "sample")
    if PATIENTS in ids_of:
        child = ids_of[SAMPLES][[column.name for column in sample.columns].index(PATIENT_ID)]
        parent = ids_of[PATIENTS][[column.name for column in files[0].columns].index(PATIENT_ID)]
        status: Status = "proposed" if sample.dangling else "imported"
        relationship = f"rel:{SAMPLES}.{child}"
        descriptors.append(
            curation.descriptor(
                "relationship",
                relationship,
                (f"{SAMPLES}.{child} to {PATIENTS}", "imported_default"),
                {
                    "child_table": (SAMPLES, status, RELATIONSHIP),
                    "child_columns": ([child], status, RELATIONSHIP),
                    "parent_table": (PATIENTS, status, RELATIONSHIP),
                    "parent_columns": ([parent], status, RELATIONSHIP),
                    "cardinality": ("many-to-one", status, RELATIONSHIP),
                },
            )
        )
        if sample.unsampled:
            notes.append(
                ImportNote("not_proposed", relationship, [text(UNSAMPLED)], count=sample.unsampled)
            )
        else:
            descriptors.append(
                curation.descriptor(
                    "coverage",
                    f"cov:{SAMPLES}.{child}",
                    (f"{SAMPLES}.{child} coverage", "imported_default"),
                    {
                        "relationship": (relationship, status, PATIENT_COVERAGE),
                        "parents": ("all", status, PATIENT_COVERAGE),
                    },
                )
            )
        if sample.dangling:
            notes.append(
                ImportNote(
                    "not_proposed",
                    relationship,
                    [text(DANGLING_RELATIONSHIP if sample.unsampled else DANGLING)],
                    count=sample.dangling,
                    rows=sample.dangling_rows,
                )
            )
    else:
        notes.append(ImportNote("not_proposed", None, [text(NO_PATIENTS)]))
    sample_key = ids_of[SAMPLES][[column.name for column in sample.columns].index(SAMPLE_ID)]
    if maf is not None:
        assessed = mutations_assessed(coverage, sample.samples)
        found, raw, layout, renamed = _mutations(curation, maf, previous, sample_key, assessed)
        descriptors.extend(found)
        sources[MUTATIONS] = raw
        layouts[MUTATIONS] = layout
        notes.extend(renamed)
        if coverage is not None:
            ids = {name: id for id, name in layout.columns}
            more, raws, laid, said = _mutation_coverage(curation, coverage, ids, sample_key)
            descriptors.extend(more)
            sources.update(raws)
            layouts.update(laid)
            notes.extend(said)
            if maf.unlisted and coverage.withheld is None:
                notes.append(
                    ImportNote(
                        "not_proposed",
                        f"{MUTATIONS}.{ids[HUGO]}",
                        [text(MUTATION_UNLISTED)],
                        count=maf.unlisted,
                    )
                )
    if lists:
        more, raws, laid = _case_lists(curation, lists, sample_key)
        descriptors.extend(more)
        sources.update(raws)
        layouts.update(laid)
    if sv is not None:
        found, raw, layout, renamed = _structural_variants(curation, sv, previous, sample_key)
        descriptors.extend(found)
        sources[STRUCTURAL_VARIANTS] = raw
        layouts[STRUCTURAL_VARIANTS] = layout
        notes.extend(renamed)
    if sites is not None:
        assessed = sites_assessed(sv_coverage, sample.samples)
        found, raw, layout = _structural_variant_sites(curation, sites, sample_key, assessed)
        descriptors.extend(found)
        sources[STRUCTURAL_VARIANT_SITES] = raw
        layouts[STRUCTURAL_VARIANT_SITES] = layout
        if sv_coverage is not None:
            more, raws, laid, said = _sv_coverage(curation, sv_coverage, sample_key)
            descriptors.extend(more)
            sources.update(raws)
            layouts.update(laid)
            notes.extend(said)
    reshaped: dict[str, Reshaped] = {}
    if copy_number is not None:
        more, raws, laid, said, declared = _cna(curation, copy_number, sample_key)
        descriptors.extend(more)
        sources.update(raws)
        layouts.update(laid)
        notes.extend(said)
        reshaped[CNA_CALLS] = declared
    if matrix is not None:
        found, raw, layout, renamed = _gene_panel_matrix(curation, matrix, previous, sample_key)
        descriptors.extend(found)
        sources[GENE_PANEL_MATRIX] = raw
        layouts[GENE_PANEL_MATRIX] = layout
        notes.extend(renamed)
    return Described(descriptors, sources, layouts, notes, reshaped)


__all__ = [
    "ASSESSED_MEMBER",
    "CASE_LISTS",
    "CNA_ASSIGNMENT",
    "CNA_CALLS",
    "CNA_GROUPS",
    "FILTER_MEMBER",
    "GENE_PANEL_MATRIX",
    "MEMBERS",
    "MUTATIONS",
    "PATIENTS",
    "SAMPLES",
    "STRUCTURAL_VARIANTS",
    "STRUCTURAL_VARIANT_SITES",
    "Described",
    "describe",
    "list_cells",
    "mutations_assessed",
    "sites_assessed",
    "skip_member",
]
