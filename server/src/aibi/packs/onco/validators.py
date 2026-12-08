"""The oncology pack's validator (SPEC §10.1, D407, D409).

- ``validate_source`` refuses nothing: discovery and the clinical files' reader refuse what they
  must as the importer reads, and the core gives this validator every import that consults the
  pack, another importer's included, so it reads none of them.
- ``validate_descriptors`` refuses ``onco.TYPE_OF_CANCER`` at
  ``/dataset/extensions/onco/type_of_cancer`` when the dataset's member is present and not a code
  the ``OncoTree`` validator accepts (``ontology.oncotree``: its form, as written, any case); and,
  for each member the ``onco.genomic`` leaf requires (``required.REQUIRED``, D456), its code
  (``onco.FILTER_MEMBER`` for the mutations table's ``variant_classification_filter``) at
  ``/<descriptor id>/extensions/onco/<member>`` where a descriptor other than the member's table
  holds the member, or the table holds a value its check refuses. It binds an operator's edit in a
  session as well as an import. The dataset's member is served as written (D407): the study's own
  spelling, ``mixed`` or ``MIXED``, is kept.

Both are total: they read only exact built-in values, and catch nothing.
"""

from aibi.core.schema.descriptors import DatasetDescriptor
from aibi.core.schema.jsonio import escape_token
from aibi.core.schema.output import text
from aibi.core.schema.pack_api import ImportResult, ImportSource, Refusals, ReleaseView
from aibi.core.schema.refusals import Refusal
from aibi.packs.onco.facets import PACK_ID
from aibi.packs.onco.ontology import oncotree
from aibi.packs.onco.required import REQUIRED

TYPE_OF_CANCER = "type_of_cancer"
POINTER = f"/dataset/extensions/{PACK_ID}/{TYPE_OF_CANCER}"


class OncoValidator:
    """``PACK.validator`` (the module's docstring)."""

    def validate_source(self, source: ImportSource, result: ImportResult) -> Refusals:
        return []

    def validate_descriptors(self, release: ReleaseView) -> Refusals:
        return [*self._type_of_cancer(release), *_required(release)]

    def _type_of_cancer(self, release: ReleaseView) -> Refusals:
        dataset = release.descriptors.get("dataset")
        if not isinstance(dataset, DatasetDescriptor):
            return []
        members = dataset.extensions.get(PACK_ID)
        if members is None or TYPE_OF_CANCER not in members:
            return []
        value = members[TYPE_OF_CANCER]
        if type(value) is str and oncotree(value):
            return []
        return [
            Refusal(
                code=f"{PACK_ID}.TYPE_OF_CANCER",
                path=POINTER,
                message=[text("The type of cancer is not an OncoTree code by its form")],
            )
        ]


def _required(release: ReleaseView) -> Refusals:
    """The members the leaf requires (``required.REQUIRED``): on their own table alone, each a
    value its check accepts."""
    found: list[Refusal] = []
    for key in sorted(release.descriptors):
        members = release.descriptors[key].extensions.get(PACK_ID)
        if members is None:
            continue
        for required in REQUIRED:
            if required.member not in members:
                continue
            if key != required.table:
                why = f"The {required.member} member belongs to the {required.table} table alone"
            elif not required.check(members[required.member]):
                why = (
                    f"The {required.member} member is not one the pack writes: "
                    "default true, or a sorted list of distinct classes of printable ASCII, "
                    "none holding a comma or a backslash"
                )
            else:
                continue
            pointer = f"/{escape_token(key)}/extensions/{PACK_ID}/{required.member}"
            found.append(
                Refusal(code=f"{PACK_ID}.{required.invalid}", path=pointer, message=[text(why)])
            )
    return found


__all__ = ["POINTER", "OncoValidator"]
