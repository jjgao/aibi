"""The oncology pack's importer of a cBioPortal study directory (SPEC §10.1, §13.1, D409, D444,
D445, D446, D452, D454; M4.2a-1b, M4.2b-1b, M4.2b-4, M4.2b-3, M4.2b-2c-1, M4.2b-2c-2).

``OncoImporter.import_source`` is ``PACK.importer``'s: it discovers the study (``study.discover``,
D409's phases, which refuse or let the reader's refusal out), reads the patient file, when the
study has one, then the sample file, each once through the import's reader at the operator's
``import_bytes`` and by its listing entry (``clinical.read``), then the case lists when the study
has a ``case_lists`` directory (``caselists.read``), then the MAF when it has a mutation meta
(``mutation.read``, at ``import_bytes``), then the SV file when it has an SV meta
(``structural.imported``, which holds every check of it, D445), then the SV file's sites, read
again from its bytes into a table of two rows an event (``structural_sites.imported``, whose one
check is the cell bound, D452), then the site table's coverage (``genepanels.sv_coverage``, D454),
then the discrete copy-number
matrix when it has a discrete CNA meta (``cna.imported``, which holds every check of it and of the
``<study>_cna`` case list it needs, D446), and describes them (``build.describe``), the matrix's
table with what it dropped (``ImportResult.reshaped``, D401). A study with a
MAF must have the case list ``<study>_sequenced`` (V:5034-5040), found by its exact
``stable_id``, else ``NO_SEQUENCED_LIST``; no coverage is declared from it (D444). The gene panel
matrix, when the study has a matrix meta, is read after that check and before the MAF, as the
reference validates it after the case lists and before every other data file (V:5579-5586;
``panels.imported``, which holds every check of it, D447); the MAF's read waits for it, and its
cells are counted before the MAF's, the SV file's and the CNA matrix's. A study's ``gene_panels``
directory (D448) is read after the matrix and before the MAF (``genepanels.definitions``), whose
reader compares each symbol with the defined genes; the MAF's coverage is decided after the MAF
(``genepanels.coverage``: built, withheld, or refused), and its cells are counted before the SV
file's and the CNA matrix's, so that the pack's ``TOO_MANY_CELLS`` comes before the core's; the
site table's cells are counted after the SV file's and before the CNA matrix's. The site table's
coverage from the same definitions and the matrix's ``structural_variants`` cells
(``genepanels.sv_coverage``, D454: built, absent, or refused) is decided after the site table, and
its cells are counted before the CNA matrix's.
Every note, discovery's first, goes through one ``notes.Budget``. It returns the importer's
result, which the core checks (``importers.checks``), or raises ``Refused`` with one of
``refusals.CODES``; what the reader refuses passes out as the reader's instance.

A clinical data file's name becomes its table's ``original_name``, a descriptor's string: one that
is not Unicode text (a noncharacter, which a meta file's UTF-8 value can hold) is refused,
``DATA_FILE`` naming the meta file (stricter than cBioPortal, D409). The dataset's ``source``
records the reader's location of the study's directory where it is Unicode text of at most a
descriptor string's characters; where it is not, the dataset records no source and a note says so.
"""

import os

from aibi.core.schema.jsonio import is_text
from aibi.core.schema.limits import MAX_STRING
from aibi.core.schema.output import text
from aibi.core.schema.pack_api import (
    ConfinedPath,
    ImportNote,
    ImportOptions,
    ImportResult,
    SourceReader,
)
from aibi.packs.onco import (
    caselists,
    cna,
    genepanels,
    mutation,
    panels,
    structural,
    structural_sites,
)
from aibi.packs.onco.build import describe, list_cells
from aibi.packs.onco.clinical import Clinical, Role, read
from aibi.packs.onco.facets import PACK_ID
from aibi.packs.onco.notes import Budget
from aibi.packs.onco.refusals import entry_refused
from aibi.packs.onco.study import ClinicalMeta, MutationMeta, discover

VERSION = "0.14.0"
"""The pack's version, which its manifest states and its curation entries name."""
BY = f"importer:{PACK_ID}@{VERSION}"
NO_LOCATION = (
    "the study's directory has a name that is not Unicode text or is too long, so the dataset "
    "records no source location"
)


def _file(
    reader: SourceReader,
    clinical: ClinicalMeta,
    role: Role,
    options: ImportOptions,
    cells_before: int,
    patient: Clinical | None,
) -> Clinical:
    entry = clinical.data
    if entry.path is None or len(entry.name) > MAX_STRING or not is_text(entry.name):
        raise entry_refused(
            "DATA_FILE",
            clinical.meta,
            "has a data_filename that names a file whose name is not Unicode text",
        )
    data = reader.read(entry.path, options.limits.import_bytes)
    return read(data, entry.name, role, options.limits, cells_before=cells_before, patient=patient)


def _maf(
    reader: SourceReader,
    meta: MutationMeta,
    samples: frozenset[str],
    options: ImportOptions,
    cells_before: int,
    defined: mutation.Defined | None,
) -> mutation.Maf:
    entry = meta.data
    if entry.path is None or len(entry.name) > MAX_STRING or not is_text(entry.name):
        raise entry_refused(
            "DATA_FILE",
            meta.meta,
            "has a data_filename that names a MAF whose name is not Unicode text",
        )
    data = reader.read(entry.path, options.limits.import_bytes)
    return mutation.read(
        data,
        entry.name,
        samples,
        meta.fields,
        options.limits,
        cells_before=cells_before,
        defined=defined,
    )


class OncoImporter:
    """``PACK.importer``: a cBioPortal study directory's clinical files (the module's
    docstring)."""

    def import_source(self, source: ConfinedPath, options: ImportOptions) -> ImportResult:
        reader = options.reader
        study = discover(reader, source, options.limits)
        files: list[Clinical] = []
        patient = None
        if study.patient is not None:
            patient = _file(reader, study.patient, "patient", options, 0, None)
            files.append(patient)
        cells = patient.cells if patient is not None else 0
        sample = _file(reader, study.sample, "sample", options, cells, patient)
        files.append(sample)
        cells += sample.cells
        identifier = study.fields.cancer_study_identifier
        lists: tuple[caselists.CaseList, ...] = ()
        if study.case_lists:
            lists = caselists.read(
                reader,
                source,
                identifier,
                sample.samples,
                options.limits,
                cells_before=cells,
                global_list=study.fields.add_global_case_list,
            )
            cells += list_cells(lists)
        mafs: tuple[MutationMeta, ...] = ()
        if study.mutation is not None:
            sequenced = identifier + caselists.SEQUENCED
            if not any(found.stable_id == sequenced for found in lists):
                raise entry_refused(
                    "NO_SEQUENCED_LIST",
                    study.mutation.meta,
                    "is a mutation meta file, and no case list's stable_id is the study id "
                    "followed by _sequenced",
                )
            mafs = (study.mutation,)
        matrix = panels.imported(
            reader,
            study.panels,
            sample.samples,
            options.limits,
            cells,
            lists,
            identifier,
            study.mutation,
            options.previous,
            study.structural,
        )
        cells += panels.counted(matrix)
        definitions = genepanels.definitions(
            reader, source, study.gene_panels, study.mutation, matrix, options.limits
        )
        defined = genepanels.genes(definitions)
        maf = next(
            (_maf(reader, found, sample.samples, options, cells, defined) for found in mafs), None
        )
        covered = genepanels.coverage(definitions, maf, options.limits, cells)
        cells += genepanels.covered(covered)
        sv = structural.imported(
            reader, study.structural, sample.samples, options.limits, cells, maf
        )
        sites = structural_sites.imported((maf, sv), options.limits, cells)
        cells += structural_sites.counted(sites)
        sv_covered = genepanels.sv_coverage(
            definitions, matrix, (maf, sv), sites, options.limits, cells
        )
        cells += genepanels.covered(sv_covered)
        copies = cna.imported(
            reader, study.cna, sample.samples, options.limits, cells, (maf, sv), lists, identifier
        )
        location = reader.location(source)
        if location == ".":
            location = os.path.basename(source)
        shown = len(location) <= MAX_STRING and is_text(location) and location != ""
        described = describe(
            study.fields,
            files,
            by=BY,
            at=options.at,
            location=location if shown else None,
            name=options.name,
            previous=options.previous,
            maf=maf,
            lists=lists,
            sv=sv,
            sites=sites,
            copy_number=copies,
            matrix=matrix,
            coverage=covered,
            sv_coverage=sv_covered,
        )
        budget = Budget()
        budget.add(study.notes)
        if not shown:
            budget.add([ImportNote("not_proposed", None, [text(NO_LOCATION)])])
        budget.add(described.notes)
        return ImportResult(
            sources=described.sources,
            layouts=described.layouts,
            descriptors=described.descriptors,
            notes=budget.notes,
            reshaped=described.reshaped,
        )


__all__ = ["BY", "VERSION", "OncoImporter"]
