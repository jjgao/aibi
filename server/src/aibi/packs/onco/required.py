"""Class rule A (SPEC D456, D458): the members the ``onco.genomic`` leaf requires, read by one
reader over one declared list.

A required member is a descriptor extension member the importer always writes and the leaf reads
to answer a term: from pack 0.15.0 the mutations table's ``variant_classification_filter``
(``FILTER``); from pack 0.17.0 the ``all_assessed`` flags, one per data type, on the table its
profiled term asks of (``MUT_ASSESSED`` on ``mutations``, ``SV_ASSESSED`` on
``structural_variant_sites``). One member name may be required on several tables, each entry its
own (the flags). A release may lack one (imported by an earlier pack version, or the member
removed in an operator's session, which leaves a tombstone a re-import does not undo), and a
session may write one the pack would not; the leaf then refuses **only the terms that read the
member**, with the member's code and one text naming both remedies, never reads a default in its
place. A later member joins by registration in ``REQUIRED``, and the class test drives every entry
through the same states (written fresh; absent, before and after a re-import; removed in a
session; edited to an invalid value; carried through a re-import).

- ``read`` gives a member's value where it is present and ``check`` accepts it, else ``None``;
- the validator (``validators``) refuses a member ``check`` does not accept, and the member on any
  table but those ``REQUIRED`` names for it, so that a session never publishes either.

The filter is declared by the source's own metadata, never counted from the rows (D271), so it is
served under every *k*. A flag is derived from the gene panel matrix's cells and the sample file,
never from a measurement row (the site table's least of all, D452); it equals the comparison of
the assignment's and the samples' row counts. It adds no served information where the catalogue
serves both, and is a served bit where the sample table has 1 to *k* - 1 rows or an operator
withholds the sample table or an assignment table: a stated gap, listed in D451's residual
(D458).
"""

from collections.abc import Callable
from dataclasses import dataclass

from pydantic import JsonValue

from aibi.core.schema.pack_api import ReleaseView
from aibi.packs.onco.build import (
    ASSESSED_MEMBER,
    FILTER_MEMBER,
    MUTATIONS,
    STRUCTURAL_VARIANT_SITES,
)
from aibi.packs.onco.facets import PACK_ID
from aibi.packs.onco.meta import FILTER_MOST, filter_item


def filter_checked(value: object) -> bool:
    """Whether ``value`` is a ``variant_classification_filter`` the pack could have written:
    ``{"default": true}``, or ``{"listed": [...]}`` of at most ``FILTER_MOST`` classes
    (``meta.filter_item``: printable ASCII, none of ``,`` or a backslash, no space at an edge, the
    importer's own rule), sorted, with no repeat: the value iff the importer would write it."""
    if type(value) is not dict:
        return False
    if list(value) == ["default"]:
        return value["default"] is True
    if list(value) != ["listed"]:
        return False
    listed = value["listed"]
    return (
        type(listed) is list
        and len(listed) <= FILTER_MOST
        and all(filter_item(item) for item in listed)
        and listed == sorted(set(listed))
    )


def assessed_checked(value: object) -> bool:
    """Whether ``value`` is an ``all_assessed`` flag the pack could have written: a boolean."""
    return type(value) is bool


@dataclass(frozen=True)
class Required:
    """A member the leaf requires: the table and the member, the refusal code of a release that
    lacks it (``onco.<absent>``, the compiler's), the validator's code of a value it refuses
    (``onco.<invalid>``), the terms that read it, in the leaf's words, its check, and the words
    of its refusals: what the member says (``says``), the pack version that first writes it
    (``since``) and the values the pack writes (``written``)."""

    table: str
    member: str
    absent: str
    invalid: str
    reads: str
    check: Callable[[object], bool]
    says: str
    since: str
    written: str


FILTER = Required(
    MUTATIONS,
    FILTER_MEMBER,
    "GENOMIC_FILTER_UNKNOWN",
    "FILTER_MEMBER",
    "a mutation term",
    filter_checked,
    "which classes the study's loader skips",
    "0.15.0",
    "default true, or a sorted list of distinct classes of printable ASCII, none holding a comma "
    "or a backslash",
)
MUT_ASSESSED = Required(
    MUTATIONS,
    ASSESSED_MEMBER,
    "GENOMIC_ASSESSED_UNKNOWN",
    "ASSESSED_MEMBER",
    "MUT_PROFILED",
    assessed_checked,
    "whether every sample of the study was assessed for its mutations",
    "0.17.0",
    "true or false",
)
SV_ASSESSED = Required(
    STRUCTURAL_VARIANT_SITES,
    ASSESSED_MEMBER,
    "GENOMIC_ASSESSED_UNKNOWN",
    "ASSESSED_MEMBER",
    "SV_PROFILED",
    assessed_checked,
    "whether every sample of the study was assessed for its structural variants",
    "0.17.0",
    "true or false",
)
REQUIRED: tuple[Required, ...] = (FILTER, MUT_ASSESSED, SV_ASSESSED)
"""Every member the leaf requires (slice 2a: the study's filter; slice 2c: the two flags)."""


def tables(member: str) -> tuple[str, ...]:
    """The tables ``member`` is required on, in ``REQUIRED``'s order: the only tables that may
    hold it."""
    return tuple(r.table for r in REQUIRED if r.member == member)


def read(release: ReleaseView, required: Required) -> JsonValue:
    """The member's value in ``release`` where it is present and its check accepts it, else
    ``None`` (no table, no member, or a value the pack would not write)."""
    descriptor = release.descriptors.get(required.table)
    if descriptor is None:
        return None
    members = descriptor.extensions.get(PACK_ID)
    if members is None or required.member not in members:
        return None
    value = members[required.member]
    if not required.check(value):
        return None
    return value


__all__ = [
    "FILTER",
    "MUT_ASSESSED",
    "REQUIRED",
    "SV_ASSESSED",
    "Required",
    "assessed_checked",
    "filter_checked",
    "read",
    "tables",
]
