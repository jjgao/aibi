"""Class rule A (SPEC D456): the members the ``onco.genomic`` leaf requires, read by one reader over
one declared list.

A required member is a descriptor extension member the importer always writes and the leaf reads
to answer a term: from pack 0.15.0 the mutations table's ``variant_classification_filter``
(``FILTER``). A release may lack one (imported by an earlier pack version, or the member removed in
an operator's session, which leaves a tombstone a re-import does not undo), and a session may write
one the pack would not; the leaf then refuses **only the terms that read the member**, with the
member's code and one text naming both remedies, never reads a default in its place. A later
member joins by registration in ``REQUIRED``, and ``test_required`` drives every entry through the
same states (written fresh; absent, before and after a re-import; removed in a session; edited to
an invalid value; carried through a re-import).

- ``read`` gives a member's value where it is present and ``check`` accepts it, else ``None``;
- the validator (``validators``) refuses a member ``check`` does not accept, and the member on any
  table but the one ``REQUIRED`` names, so that a session never publishes either.

What a member holds is declared by the source's own metadata, never counted from the rows (D271),
so it is served under every *k*, and D451's list of row-derived fields does not grow.
"""

from collections.abc import Callable
from dataclasses import dataclass

from pydantic import JsonValue

from aibi.core.schema.pack_api import ReleaseView
from aibi.packs.onco.build import FILTER_MEMBER, MUTATIONS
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


@dataclass(frozen=True)
class Required:
    """A member the leaf requires: the table and the member, the refusal code of a release that
    lacks it (``onco.<absent>``, the compiler's), the validator's code of a value it refuses
    (``onco.<invalid>``), the terms that read it, in the leaf's words, and its check."""

    table: str
    member: str
    absent: str
    invalid: str
    reads: str
    check: Callable[[object], bool]


FILTER = Required(
    MUTATIONS,
    FILTER_MEMBER,
    "GENOMIC_FILTER_UNKNOWN",
    "FILTER_MEMBER",
    "a mutation term",
    filter_checked,
)
REQUIRED: tuple[Required, ...] = (FILTER,)
"""Every member the leaf requires (slice 2a: the study's filter)."""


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


__all__ = ["FILTER", "REQUIRED", "Required", "filter_checked", "read"]
