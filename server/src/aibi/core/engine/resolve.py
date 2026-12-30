"""A document resolved against its releases, or refused (SPEC §6, §7.2, §7.6).

This is phase 1 of canonicalisation without its last steps: names become descriptor ids, paths
become explicit (§6.1), quantifiers are resolved per down step (§7.2), constants are typed and
predicates normalised (§6.4, §7.6 step 4), existence questions are split into single-step chains
with trailing lookups moved into the last ``where`` (step 5), ``cohort`` leaves are inlined, and
combinators are flattened (step 6). Each rule is applied as the tree is built, bottom up, so the
result is already the fixpoint that repeating steps 4 to 6 would reach. Sorting and hashing are
``canonical``'s (step 8 and the ids, D281).

Packs (steps 1 and 2, D285, D286): the document's ``packs`` are resolved to the installed
versions, and so are those a cohort's dataset lists; a pack leaf is checked against its kind's
schema, compiled by its pack, and its expansion resolved where the leaf is, as one leaf as
written: every node of the expansion has the pack leaf as its origin, and every refusal inside it
is placed at the pack leaf.

Everything §6.5 refuses is refused here too: a scope or filtered column mentioned other than in
a top-level ``values`` conjunct without ``negate`` (and, for a filtered column, with allowed
values only), scope columns under ``every``, ``exclude_self`` that does not return to its row's
table, and unknown scope columns in ``covered``. Refusals point into the document as written.

Refused until later milestones: concept references and cross-dataset cohorts (M6), and a
coverage's ``parent_scope`` holding more than value predicates and combinators.
"""

import math
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence, Set
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta, timezone
from functools import cache, partial
from types import MappingProxyType
from typing import Literal, cast

from packaging.specifiers import SpecifierSet
from pydantic import JsonValue

from aibi.core.engine.assumed import ASSUMED, reached
from aibi.core.engine.data import Release, UnitBar
from aibi.core.engine.graph import PATH_SEARCH_STEPS, Graph, Path, Step, down_steps, render
from aibi.core.engine.resolved import (
    Bounds,
    Constant,
    Deduplicated,
    Lift,
    Predicate,
    Quantifier,
    RAll,
    RAny,
    RClause,
    RCovered,
    RExists,
    RIds,
    RKnown,
    RNot,
    RUnknown,
    RValue,
    Values,
    all_of,
    any_of,
    conjuncts,
    intermediate,
    measure,
    not_of,
    origin_of,
    prefixed,
    value_leaves,
)
from aibi.core.engine.units import convertible
from aibi.core.schema.analyses import EXCLUDE, Aggregate, Variable
from aibi.core.schema.copiers import CompilerRefused, NoExpansion, expansion, segments
from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CoverageDescriptor,
    DatasetDescriptor,
    Descriptor,
    DirectCoverage,
    EndpointDescriptor,
    EntryColumn,
    GroupedCoverage,
    RelationshipDescriptor,
    derived_inputs,
)
from aibi.core.schema.document import (
    AllClause,
    AnyClause,
    ClauseModel,
    CohortLeaf,
    CoveredLeaf,
    Document,
    ExistsLeaf,
    IdsLeaf,
    KnownClause,
    NotClause,
    PackLeaf,
    SomeAtLeast,
    UnitKey,
    UnknownClause,
    ValueLeaf,
    walk,
)
from aibi.core.schema.document import Step as DocStep
from aibi.core.schema.guards import Hook, PackFailed, pack_failed
from aibi.core.schema.ids import DECIMAL_INTEGER_RE, MAX_SAFE_INTEGER
from aibi.core.schema.jsonio import canonical, pointer
from aibi.core.schema.jsonschemas import (
    OUT_OF_STEPS,
    STEPS_BASE,
    STEPS_PER_VALUE,
    UNEVALUABLE,
    WRITE_STEPS_MAX,
    StepBudget,
)
from aibi.core.schema.limits import (
    CLAUSE_DEPTH,
    EXPANSION_VALUES,
    LEAVES,
    MAX_CLAUSE_DEPTH,
    MAX_LEAVES,
    MAX_PATH_STEPS,
    MAX_SUMMARY_SEGMENTS,
    MAX_VALUES,
    PACK_LEAF_STEPS,
    PATH_SEARCH,
    PATH_STEPS,
)
from aibi.core.schema.loading import as_written
from aibi.core.schema.output import Segment, TextSegment, data, text
from aibi.core.schema.pack_api import LeafKind, PackRegistry, UnknownPack
from aibi.core.schema.params import Position
from aibi.core.schema.refusals import Limit, Refusal, RefusalCode, finish_refusals

UNCONFIRMED = frozenset({"imported_default", "proposed", "undeclared"})
"""Curation statuses that raise ``UNCONFIRMED_SEMANTICS`` for a field read (§5.1)."""

_NUMERIC = ("number", "integer", "time_offset")
_MEMBERSHIPS = ("category", "boolean", "list<category>")
"""The datatypes whose categories a variable's ``each`` asks about (D380)."""
_ORDERED = ("number", "integer", "date", "datetime", "time_offset")
_LISTED = 64
"""Alternatives listed in a refusal before the rest are counted."""
_UNIT_BARS: Mapping[UnitBar, tuple[RefusalCode, TextSegment]] = {
    "unknown": (RefusalCode.UNKNOWN_TABLE, text("The release has no table ")),
    "coverage": (
        RefusalCode.INVALID_UNIT,
        text("A coverage table is not in the table graph, so it cannot be the unit: "),
    ),
    "unkeyed": (
        RefusalCode.INVALID_UNIT,
        text("The unit is a table with a declared key; this one has none: "),
    ),
    "withheld": (
        RefusalCode.INVALID_UNIT,
        text(
            "Under a disclosure setting a table that declares withhold_under_k cannot be the "
            "unit, since its rows stand in a fixed ratio to another table's (D451): "
        ),
    ),
}
"""Why a table is not the unit (``Units.bar``): the refusal's code and reason; the refusal
lists the tables that may be (D451)."""
_EXPANSION = "~expansion"
"""The token under a pack leaf's position at which its expansion is resolved; no position of
the document as written has it, and every refusal inside an expansion is placed at the leaf."""

Label = int | Literal["draft"]


class LabelNotShownError(AttributeError):
    """A pack's compiler or caveat rule read a release's label (D285, D287)."""


class DescriptorCopies(Mapping[str, Descriptor]):
    """A release's descriptors as a pack reads them: each a deep copy, made the first time it is
    read and kept for the view's later reads, in a mapping that cannot be changed. What a pack
    does to one reaches neither the release nor another view, and a view costs only the
    descriptors it reads. The release's own descriptors are held only in closures, so that no
    attribute of the view reaches them; it is no sandbox, since a pack's code runs in this
    process (D285, D287)."""

    __slots__ = ("_has", "_keys", "_read", "_size")

    def __init__(self, source: Mapping[str, Descriptor]) -> None:
        copies: dict[str, Descriptor] = {}

        def read(key: str) -> Descriptor:
            found = copies.get(key)
            if found is None:
                found = copies[key] = source[key].model_copy(deep=True)
            return found

        self._read: Callable[[str], Descriptor] = read
        self._has: Callable[[object], bool] = lambda key: key in source
        self._keys: Callable[[], Iterator[str]] = lambda: iter(source)
        self._size = len(source)

    def __getitem__(self, key: str) -> Descriptor:
        return self._read(key)

    def __contains__(self, key: object) -> bool:
        return self._has(key)

    def __iter__(self) -> Iterator[str]:
        return self._keys()

    def __len__(self) -> int:
        return self._size


@dataclass(frozen=True)
class PackView:
    """A ``ReleaseView``: what a pack's leaf compiler and caveat rule read of a release, its
    descriptors and never its data (§10.1). Its label is not shown: an id hashes the manifest,
    not the label, so what a pack makes of a release is the same drafted or published, and one
    id has one digest (D285, D287). A pack that reads it fails (``PACK_FAILED``)."""

    dataset: str
    manifest: str
    packs: Sequence[str]
    descriptors: Mapping[str, Descriptor]
    """Copies of the release's descriptors (``DescriptorCopies``)."""

    @property
    def label(self) -> Label:
        raise LabelNotShownError("a pack's compiler and caveat rule read no release label")

    @classmethod
    def of(cls, release: Release) -> "PackView":
        dataset = release.dataset_descriptor
        packs = () if dataset is None else tuple(dataset.fields.packs or ())
        return cls(release.dataset, release.manifest, packs, DescriptorCopies(release.by_id))


@dataclass(frozen=True)
class LabelledView:
    """A ``ReleaseView`` with its label: what a validator, a proposer and a facet read of a
    release (§10.1), its descriptors copied as they are read (``DescriptorCopies``). A draft's
    label is ``"draft"``, and an import's the label it would be published as."""

    dataset: str
    manifest: str
    label: Label
    packs: Sequence[str]
    descriptors: Mapping[str, Descriptor]


def _packs_of(descriptors: Iterable[Descriptor]) -> tuple[str, ...]:
    for descriptor in descriptors:
        if isinstance(descriptor, DatasetDescriptor):
            return tuple(descriptor.fields.packs or ())
    return ()


class Operation:
    """The views of one operation (an import, a re-import, a session's change or publish, a
    proposers' run, a catalogue read, applicability), made by the caller of the sites whose
    hooks it calls and dropped when it ends (D403). Each pack whose hooks read a release in it
    gets one view of it, keyed by (pack id, manifest hash, label), whose descriptors are copied
    the first time that pack reads them: a pack's write to its copy reaches only its own later
    hooks in the operation, in the core's fixed order, and never another pack's. Only the sites
    whose outputs enter no id, digest or cache, or a cache whose key fixes the calls that share
    the view (the catalogue's facets, by ``basis``), share a view this way; a leaf compiler and a
    caveat rule get a view of their own per call (``PackView.of``, D285, D287). The core never
    reads a view after handing it out."""

    __slots__ = ("_views",)

    def __init__(self) -> None:
        self._views: dict[tuple[str, str, Label | None], LabelledView | PackView] = {}

    def labelled(
        self,
        pack: str,
        dataset: str,
        manifest: str,
        label: Label,
        descriptors: Sequence[Descriptor],
    ) -> LabelledView:
        """``pack``'s view of a release by its label, made the first time it is asked for."""
        key = (pack, manifest, label)
        found = self._views.get(key)
        if not isinstance(found, LabelledView):
            copies = DescriptorCopies({d.id: d for d in descriptors})
            found = LabelledView(dataset, manifest, label, _packs_of(descriptors), copies)
            self._views[key] = found
        return found

    def unlabelled(
        self, pack: str, dataset: str, manifest: str, descriptors: Sequence[Descriptor]
    ) -> "PackView":
        """``pack``'s view of a release without its label (a requirement predicate's)."""
        key = (pack, manifest, None)
        found = self._views.get(key)
        if not isinstance(found, PackView):
            copies = DescriptorCopies({d.id: d for d in descriptors})
            found = PackView(dataset, manifest, _packs_of(descriptors), copies)
            self._views[key] = found
        return found


def identifying(release: Release, descriptor: ColumnDescriptor) -> bool:
    """Whether a column identifies rows or people: declared so (``identifier``), or a key or a
    foreign key, a relationship's column on either side (§5.4)."""
    if descriptor.fields.identifier:
        return True
    table, column = descriptor.id.split(".", 1)
    if column in (release.primary_key(table) or ()):
        return True
    return any(
        (r.fields.child_table == table and column in r.fields.child_columns)
        or (r.fields.parent_table == table and column in r.fields.parent_columns)
        for r in release.relationships
    )


def aggregates_taken(descriptor: ColumnDescriptor) -> tuple[Aggregate, ...]:
    """The aggregates a column of several values per unit takes (§9.2), in the order a refusal
    lists them: ``count`` of any column's rows; ``max`` and ``min`` of numbers and of an ordered
    category; ``mean`` of numbers; ``some`` and ``every`` of a column whose values can be typed;
    and of a list's items ``some`` and ``every`` alone."""
    fields = descriptor.fields
    datatype = fields.datatype
    if datatype is None:
        return ("count",)
    if datatype == "list<category>":
        return ("some", "every")
    allowed = fields.permissible_values
    numeric = datatype in _NUMERIC
    ordered = numeric or (datatype == "category" and allowed is not None and allowed.ordered)
    return (
        "count",
        *(("max", "min") if ordered else ()),
        *(("mean",) if numeric else ()),
        "some",
        "every",
    )


_POOLED: tuple[Aggregate, ...] = ("count", "max", "min", "mean")
_ROWS = 'count: "rows"'
_EACH = 'each: "category"'


def _scope_columns(release: Release, relationship: str) -> tuple[str, ...]:
    """The child's scope columns of a relationship's coverage, in the coverage's order (§5.6):
    none but for direct or grouped ``parents``."""
    descriptor = release.coverage(relationship)
    parents = None if descriptor is None else descriptor.fields.parents
    if isinstance(parents, DirectCoverage):
        return tuple((parents.scope_columns or {}).values())
    if isinstance(parents, GroupedCoverage):
        return tuple((parents.groups.scope_columns or {}).values())
    return ()


def aggregates_over(
    descriptor: ColumnDescriptor, scopes: Sequence[tuple[str, ...]], trailing: bool
) -> tuple[Aggregate, ...]:
    """The aggregates a column of several values per unit takes over its path given with no
    ``where``, as a refusal offers them in place of another form (§9.2, D377, D380): those of
    ``aggregates_taken`` that the path allows, ``scopes`` the scope columns of each down step's
    coverage, outermost first, and ``trailing`` whether lookups follow the last. An aggregate
    that pools rows (``count``, ``max``, ``min``, ``mean``, and so ``count: "rows"``) restricts
    every scope column of its steps in its ``where`` (``OPEN_SCOPE``, ``_closable``), so none is
    offered below a step with scope columns; ``every`` mentions X, and may not where X is a
    scope column of the last step's child row (``SCOPE_COLUMN_MENTION``, ``_mentions``). So
    ``some``, given values, always runs."""
    column = descriptor.id.split(".", 1)[1]
    pooled = not any(scopes)
    mentioned = bool(scopes) and not trailing and column in scopes[-1]
    return tuple(
        name
        for name in aggregates_taken(descriptor)
        if (pooled or name not in _POOLED) and not (mentioned and name == "every")
    )


def _divided(form: Aggregate | Literal["rows"], datatype: str | None) -> bool:
    """Whether a form's values are numbers, which ``bins`` divide (§9.2): ``count``'s, and those
    of ``max``, ``min``, ``mean`` and ``count: "rows"`` of numbers; an ordered category's ``max``
    and ``min``, ``some`` and ``every`` and the rows of categories or booleans give categories."""
    return form == "count" or (form in ("max", "min", "mean", "rows") and datatype in _NUMERIC)


def _scopes(release: Release, path: Path) -> list[tuple[str, ...]]:
    """The scope columns of each down step's coverage along a path, outermost first."""
    return _scopes_of(release, [step.rel for step in path if step.dir == "down"])


def _scopes_of(release: Release, steps: Sequence[str]) -> list[tuple[str, ...]]:
    """The scope columns of the coverage of each down step, its relationship's id, in turn."""
    return [_scope_columns(release, relationship) for relationship in steps]


def aggregates_of(variable: "ResolvedVariable") -> tuple[Aggregate, ...]:
    """The aggregates a multi-valued variable's column takes over its path with no ``where``
    (``aggregates_over``), as a refusal of another form of it offers them (``_offered``), read
    from the variable as resolved (D379, D382): its down steps its chain's (its memberships'
    template, or the rows it pools, ``levels``), and lookups after the last its ``lookup``. So
    what phase 2 offers in place of a form it withholds under a disclosure setting
    (``distribution.forms_under_k``) is what resolution offers there, ``every`` of a scope
    column of the last step's child row left out (``SCOPE_COLUMN_MENTION``)."""
    table, column = variable.column.split(".", 1)
    descriptor = variable.release.column(table, column)
    assert descriptor is not None, "a resolved variable's column is described"
    chain = variable.question if variable.kind == "memberships" else variable.rows
    steps = (
        [node.step.rel for node in levels(cast(RExists, chain), variable.depth)]
        if variable.depth
        else []
    )
    scopes = _scopes_of(variable.release, steps)
    return aggregates_over(descriptor, scopes, bool(variable.depth) and bool(variable.lookup))


GATE_CHECKS: Mapping[tuple[str, str], Literal["unique", "domain", "presence", "none"]] = (
    MappingProxyType(
        {
            ("key", "KEY_NULL"): "presence",
            ("key", "KEY_NOT_UNIQUE"): "unique",
            ("relationship", "KEY_NOT_UNIQUE"): "unique",
            ("relationship", "DANGLING_REFERENCE"): "domain",
            ("relationship", "CARDINALITY_VIOLATED"): "unique",
            ("nulls_in", "COVERAGE_NULL"): "presence",
            ("unknown_parents", "COVERAGE_UNKNOWN"): "domain",
            ("unknown_groups", "COVERAGE_UNKNOWN"): "domain",
            ("record_filter", "OUTSIDE_RECORD_FILTER"): "domain",
            ("record_filter", "NOT_APPLICABLE_IN_FILTER"): "presence",
            ("_drop", "UNKNOWN_DESCRIPTOR"): "none",
            ("absent_rows", "INVALID_VALUE"): "domain",
            ("declarations", "INVALID_VALUE"): "domain",
        }
    )
)
"""Every check of the gate (D230; ``store.gate``, by the function that makes it and its refusal
code) and what it bounds, which ``open_step`` reads: ``unique`` keeps a set of a table's columns
unique among its rows (``unique_columns``), ``domain`` restricts a column's values
(``free_column``), and ``presence`` and ``none`` bound no value, only whether a cell is PRESENT
or which descriptors an import keeps. A check added to the gate is classified here, or a test
fails (D383)."""

FREE_DATATYPES: frozenset[str] = frozenset(
    {"number", "integer", "string", "category", "date", "datetime", "time_offset"}
)
"""The datatypes whose values nothing but a table's rows bounds: the typer takes any value of
them, a category's undeclared values included, whereas a boolean has two values and a list is
no key (§6.2, D383)."""


def unique_columns(release: Release, table: str) -> list[tuple[str, ...]]:
    """Every set of a table's columns that the gate keeps unique among its rows (D230), its
    ``unique`` checks (``GATE_CHECKS``): its declared primary key (``KEY_NOT_UNIQUE``), the
    parent columns of each relationship whose parent is the table (``KEY_NOT_UNIQUE``, whether
    or not they are its key), and the child columns of each one-to-one relationship from it
    (``CARDINALITY_VIOLATED``)."""
    found: list[tuple[str, ...]] = []
    described = release.table(table)
    key = None if described is None else described.fields.primary_key
    if key:
        found.append(tuple(key))
    for other in release.joining(table):
        if other.fields.parent_table == table:
            found.append(tuple(other.fields.parent_columns))
        if other.fields.child_table == table and other.fields.cardinality == "one-to-one":
            found.append(tuple(other.fields.child_columns))
    return found


def _restricted(release: Release, table: str) -> set[str]:
    """The columns of a step's child table whose values a ``domain`` check of the gate restricts
    (``GATE_CHECKS``): the child columns of each relationship from the table
    (``DANGLING_REFERENCE``) and the columns the record filter of a coverage of one names
    (``OUTSIDE_RECORD_FILTER``); and the columns read, directly or through other derivations, by
    a derived column the gate checks (one of those, or in a set the gate keeps unique), whose
    values the derivation may bound (a value missing from a value map is UNKNOWN, §5.7). A
    derivation the gate checks nowhere bounds nothing. ``COVERAGE_UNKNOWN`` restricts only the
    columns of a table a coverage names, which no relationship joins (§5.6), so never a step's
    child. In a table a pack unpivoted (a column with ``absent`` values, D401), that column
    (``absent_rows``) and the table's key, whose cells its coverage lists (``declarations``),
    are restricted too."""
    found = _limited(release, table)
    if any(_absent(release, table, column) for column in release.columns(table)):
        found.update(release.primary_key(table) or ())
    for other in release.joining(table):
        found.update(other.fields.child_columns if other.fields.child_table == table else ())
    return found


def _absent(release: Release, table: str, column: str) -> bool:
    described = release.column(table, column)
    return described is not None and described.fields.absent is not None


def _limited(release: Release, table: str) -> set[str]:
    """The columns of a table whose values its own descriptors may list (``_restricted``): one
    with ``absent`` values, those that the record filter of a coverage of a relationship from it
    names, and those that a derived column the gate checks reads, directly or through others."""
    found = {column for column in release.columns(table) if _absent(release, table, column)}
    checked = {column for unique in unique_columns(release, table) for column in unique}
    for other in release.joining(table):
        if other.fields.child_table != table:
            continue
        checked.update(other.fields.child_columns)
        coverage = release.coverage(other.id)
        filters = None if coverage is None else coverage.fields.record_filter
        found.update(filters or {})
    derivations = {
        column: derived
        for column in release.columns(table)
        if (described := release.column(table, column)) is not None
        and (derived := described.fields.derived) is not None
    }
    pending = [column for column in found | checked if column in derivations]
    seen: set[str] = set()
    while pending:
        column = pending.pop()
        if column in seen:
            continue
        seen.add(column)
        for _, name in derived_inputs(derivations[column]):
            found.add(name)
            if name in derivations:
                pending.append(name)
    return found


def free_column(release: Release, table: str, column: str) -> bool:
    """Whether the descriptors leave a column's values unbounded, so that any number of rows can
    hold distinct values of it (D383): it is described, stored rather than derived, of a free
    datatype (``FREE_DATATYPES``), and neither restricted by a check of the gate nor read by a
    derivation the gate checks (``_restricted``). Every other column is taken as bounded."""
    return _free(release, table, column, _restricted(release, table))


def _free(release: Release, table: str, column: str, restricted: Set[str]) -> bool:
    """``free_column``, given the table's restricted columns (``_restricted``)."""
    described = release.column(table, column)
    if described is None or described.fields.derived is not None:
        return False
    if described.fields.datatype not in FREE_DATATYPES:
        return False
    return column not in restricted


def open_step(release: Release, relationship: str) -> bool:
    """Whether a down step over ``relationship`` is proven to reach any number of child rows per
    parent (D383): every set of the child table's columns the gate keeps unique
    (``unique_columns``) holds a free column (``free_column``), so that rows of one parent that
    differ in their free columns pass every check of the gate (``GATE_CHECKS``); a child table
    of which the gate keeps no set unique is open too. Every other step is taken as bounded:
    some unique set has no free column, so that the descriptors may bound the rows each parent
    reaches by the values of its columns (one where the step's own foreign key holds them all,
    two where a boolean completes it, as many as a record filter lists), and nothing short of
    that proof is taken as open."""
    found = release.relationship(relationship)
    assert found is not None, "a path's relationships are described"
    return _open_table(release, found.fields.child_table)


def _open_table(release: Release, child: str) -> bool:
    """``open_step`` for every relationship from ``child``: it reads nothing of the step but its
    child table. The table's restricted columns are read once, whatever its unique sets."""
    restricted = _restricted(release, child)
    return all(
        any(_free(release, child, column, restricted) for column in unique)
        for unique in unique_columns(release, child)
    )


def open_path(release: Release, path: Path) -> bool:
    """Whether the rows each unit reaches over ``path`` are proven unbounded (D383): the path is
    one down step from the unit table, and that step is open (``open_step``), so that the
    step's parent is the unit and the proof per parent is a proof per unit. A longer path is
    not taken as open: a later child's unique set may lie within columns each unit fixes along
    the path, such as the unit's key carried down a composite foreign key, whatever an earlier
    step allows (round 3 of #74's review, B3); a per-unit proof over several steps is #75's. A
    relationship of the unit table to itself is no open path: its child rows are the units
    themselves, so the view's own population bounds the categories' TRUE counts (round 2 after
    the redesign, m1)."""
    if len(path) != 1 or path[0].dir != "down":
        return False
    found = release.relationship(path[0].rel)
    assert found is not None, "a path's relationships are described"
    return _open_alone(found, partial(_open_table, release))


def _open_alone(found: RelationshipDescriptor, opened: Callable[[str], bool]) -> bool:
    """Whether the down step over ``found`` is an open path by itself: not one of a table to
    itself, and ``opened`` says that its child table is open (``_open_table``)."""
    child = found.fields.child_table
    return child != found.fields.parent_table and opened(child)


def bounded_steps(release: Release) -> frozenset[str]:
    """The relationships whose down step alone is not an open path (``open_path``), by id. Each
    child table is asked once, and reads only the relationships it is in, so that the work grows
    with the relationships, the columns and the columns of the relationships' keys (D468)."""
    opened = cache(partial(_open_table, release))
    return frozenset(found.id for found in release.relationships if not _open_alone(found, opened))


def bounded_rows(release: Release, path: Path, datatype: str | None) -> bool:
    """Whether the descriptors may bound how many categories of a column read over ``path`` each
    unit can hold (D383): the column is not a list, whose items are any number, and the path is
    not proven open (``open_path``). The categories' TRUE counts may then sum to at most some
    number of times the units, so that shown counts bound a hidden one, which the rule of D383
    does not protect; ``summary.distribution`` withholds such memberships under a disclosure
    setting."""
    if datatype == "list<category>":
        return False
    return not open_path(release, path)


def naming_columns(
    release: Release, table: str, apart: Callable[[str], frozenset[str]] | None = None
) -> frozenset[str]:
    """The table's columns whose values tell its rows apart, so that a value names a unit or a
    group of them (§8.4, D484), which an analysis reads out of no output under a disclosure
    setting. By the descriptors alone, never by the rows:

    - an identifier outright: marked ``identifier``, or a column of a relationship on either
      side (a coverage's own table is in no relationship and is no unit, so no variable reads
      its columns);
    - every column of a set the gate keeps unique (``unique_columns``), but where the set also
      holds an identifier outright that any number of rows can differ in (``_varied``), since
      any number of rows can then hold one value of each other column. Where the rows' values
      depend on one another (a cohort that leaves few of that identifier's values, or values
      that nearly the same parents hold), an answer about the others can still place a row
      (§8.4's Limits), as it can in a table that the descriptors bound to a few rows. A set held
      apart by another column alone, which no one marked, is not spared: a condition on it, a
      part of the key and no identifier, leaves each value of the rest to one row, in any
      release;
    - whatever is derived from one of them, or one of them is derived from, through any chain:
      a value map or a formula gives the one back from the other, and a key derived from a
      column makes it unique.

    It is no reading of §5.4's identifier columns (``identifying``), which it neither holds (a
    key's ``kind`` beside the foreign key ``tree``) nor is held by (what a key is derived
    from), and which every other rule reads. ``apart`` is ``_apart`` of the release, given where
    many tables are asked of, so that a parent of several is read once."""
    joining = release.joining(table)
    outright = {
        column
        for column in release.columns(table)
        if (found := release.column(table, column)) is not None and found.fields.identifier
    }
    for other in joining:
        fields = other.fields
        outright.update(fields.child_columns if fields.child_table == table else ())
        outright.update(fields.parent_columns if fields.parent_table == table else ())
    named = set(outright)
    varied = _varied(release, table, outright, apart or cache(partial(_apart, release)))
    for unique in unique_columns(release, table):
        if varied.isdisjoint(unique):
            named.update(unique)
    tied: dict[str, set[str]] = {}
    for column in release.columns(table):
        described = release.column(table, column)
        if described is not None and described.fields.derived is not None:
            for _, read in derived_inputs(described.fields.derived):
                tied.setdefault(column, set()).add(read)
                tied.setdefault(read, set()).add(column)
    pending = list(named)
    while pending:
        reached = tied.get(pending.pop(), set()) - named
        named |= reached
        pending += reached
    return frozenset(named)


def _varied(
    release: Release, table: str, outright: Set[str], apart: Callable[[str], frozenset[str]]
) -> set[str]:
    """The identifiers outright (``naming_columns``) that any number of a table's rows can differ
    in while they agree in every other column, by the descriptors: a stored column of a free
    datatype (``FREE_DATATYPES``) none of whose values the table's own descriptors list
    (``_limited``), which every relationship from the table that holds it takes to a free column
    (``free_column``) of the parent that is in each set of columns the gate keeps unique there.

    Then a row of the table gives any number more: each takes a new value of the column, and for
    each such relationship a copy of the parent's row with that value, which no check of the gate
    refuses, since the value is in no list, and no two copies agree in a unique set. A column that
    one relationship leaves open and another binds (its parent's rows lie in one site by a record
    filter, say) is none of these.

    Each parent is read once, however many relationships and columns lead to it (``_apart``)."""
    limited = _limited(release, table)
    bound: set[str] = set()
    for link in release.joining(table):
        fields = link.fields
        if fields.child_table == table:
            pairs = zip(fields.child_columns, fields.parent_columns, strict=True)
            open_ones = apart(fields.parent_table)
            bound.update(own for own, other in pairs if other not in open_ones)
    return {c for c in outright - bound if _free(release, table, c, limited)}


def _apart(release: Release, table: str) -> frozenset[str]:
    """The free columns of a table (``free_column``) that are in each set of its columns that the
    gate keeps unique, so that any number of its rows can differ in one of them alone."""
    restricted = _restricted(release, table)
    shared = set(release.columns(table)).intersection(*unique_columns(release, table))
    return frozenset(column for column in shared if _free(release, table, column, restricted))


READ_OUT = frozenset({*_MEMBERSHIPS, *_NUMERIC})
"""The datatypes of the columns that ``summary.distribution`` and ``compare.columns`` read values
out of: those they summarise, and a list, whose items ``each`` asks about."""


def read_out_columns(release: Release) -> frozenset[str]:
    """The columns, by descriptor id, whose values ``summary.distribution`` and
    ``compare.columns`` may read out under a disclosure setting for some unit (``Units``) and
    path (D485): of a datatype they read (``READ_OUT``), naming no unit (``naming_columns``), not
    left out because the dataset allows no row ids (``_unread``), in some form that phase 1
    resolves:

    - as it is, in a table that up steps alone reach, the unit's among them;
    - a list by ``each``, over any path whose down steps, a question each, leave room for the
      question of its items (``MAX_CLAUSE_DEPTH``);
    - any other category or boolean by ``each``, over one open down step alone, since it is
      withheld over every other (``bounded_rows``, D383);
    - what ``max`` takes (``aggregates_taken``) by it, over a path whose steps it can close
      (``_pooled_tables``).

    By the descriptors alone. It says again what phase 1 decides (``_pooling``, ``_closable``,
    ``_within_caps``), since a release has more paths than can be asked one by one; tests hold
    it to phase 1 over every path of small releases. The work grows with the release: each parent
    is read once, however many tables refer to it, and each table is walked from at most once for
    each number of down steps."""
    apart = cache(partial(_apart, release))
    opened = cache(partial(_open_table, release))
    units = frozenset(release.units(under_k=True).allowed)
    unread = cache(partial(_unread, release))
    downs = _fewest_downs(release, units, lambda _: True)
    pooled = _pooled_tables(release, units, unread)
    asked_alone = {
        link.fields.child_table
        for link in release.relationships
        if link.fields.parent_table in units and _open_alone(link, opened)
    }
    found: set[str] = set()
    for table, fewest in downs.items():
        left_out = naming_columns(release, table, apart) | unread(table)
        for column in release.columns(table):
            described = release.column(table, column)
            if column in left_out or described is None or described.fields.datatype not in READ_OUT:
                continue
            datatype = described.fields.datatype
            if (
                fewest == 0
                or (datatype == "list<category>" and fewest < MAX_CLAUSE_DEPTH)
                or (datatype in ("category", "boolean") and table in asked_alone)
                or (table in pooled and "max" in aggregates_taken(described))
            ):
                found.add(described.id)
    return frozenset(found)


def _pooled_tables(
    release: Release, units: frozenset[str], unread: Callable[[str], frozenset[str]]
) -> frozenset[str]:
    """The tables whose rows an aggregate can pool over some path from a unit (``_pooling``),
    with those that up steps alone reach, whose columns are read as they are. Such a path has at
    most ``MAX_CLAUSE_DEPTH`` down steps, and a coverage with scope columns only at its last
    step, no lookup after it: the ``where`` there restricts each of them (``_closable``), which
    takes a column that a predicate reads (``_value``), and is one clause more."""

    def scoped(link: RelationshipDescriptor) -> bool:
        return bool(_scope_columns(release, link.id))

    clear = _fewest_downs(release, units, lambda link: not scoped(link), MAX_PATH_STEPS)
    before = _fewest_downs(release, units, lambda link: not scoped(link), MAX_PATH_STEPS - 1)
    last = {
        link.fields.child_table
        for link in release.relationships
        if scoped(link)
        and before.get(link.fields.parent_table, MAX_CLAUSE_DEPTH) + 1 < MAX_CLAUSE_DEPTH
        and all(
            column not in unread(link.fields.child_table)
            and (described := release.column(link.fields.child_table, column)) is not None
            and described.fields.datatype is not None
            for column in _scope_columns(release, link.id)
        )
    }
    return frozenset(clear) | last


def _fewest_downs(
    release: Release,
    units: frozenset[str],
    through: Callable[[RelationshipDescriptor], bool],
    steps: int = MAX_PATH_STEPS,
) -> dict[str, int]:
    """The tables that a path of at most ``steps`` steps from some unit reaches (§6.1), over the
    down steps that ``through`` admits and at most ``MAX_CLAUSE_DEPTH`` of them, each with the
    fewest down steps of such a path: never a coverage table, which is in no path."""
    fewest = dict.fromkeys(units, 0)
    last = fewest
    for _ in range(steps):
        reached: dict[str, int] = {}
        for table, downs in last.items():
            for link in release.joining(table):
                ends: list[tuple[str, int]] = []
                if link.fields.child_table == table:
                    ends.append((link.fields.parent_table, downs))
                if link.fields.parent_table == table and through(link):
                    ends.append((link.fields.child_table, downs + 1))
                for end, count in ends:
                    if end in release.coverage_tables:
                        continue
                    known = min(fewest.get(end, count + 1), reached.get(end, count + 1))
                    if count < known and count <= MAX_CLAUSE_DEPTH:
                        reached[end] = count
        fewest = fewest | reached
        last = reached
    return fewest


def _unread(release: Release, table: str) -> frozenset[str]:
    """The columns of a table that no analysis reads, with a smallest count or without: none
    where the dataset allows row ids, and else its identifier columns (§5.4), each as
    ``identifying`` finds it."""
    if _row_ids(release):
        return frozenset()
    found = {*(release.primary_key(table) or ())}
    for link in release.joining(table):
        fields = link.fields
        found.update(fields.child_columns if fields.child_table == table else ())
        found.update(fields.parent_columns if fields.parent_table == table else ())
    for column in release.columns(table):
        described = release.column(table, column)
        if described is not None and described.fields.identifier:
            found.add(column)
    return frozenset(found)


def _row_ids(release: Release) -> bool:
    """Whether the dataset lets identifier columns be read (§8.4, ``allow_row_ids``)."""
    dataset = release.dataset_descriptor
    disclosure = None if dataset is None else dataset.fields.disclosure
    return disclosure is None or disclosure.allow_row_ids


def names_units(release: Release, column: str) -> bool:
    """Whether a column, by its descriptor id, is one of its table's ``naming_columns``."""
    table, _, name = column.partition(".")
    return name in naming_columns(release, table)


def reads_out(variable: "ResolvedVariable") -> bool:
    """Whether a variable's values are read out of its column: the column's own, an aggregate's,
    its rows' and its categories'. ``count`` reads none, and ``some`` and ``every`` answer about
    the values the document gives."""
    return variable.kind != "question" and variable.function != "count"


def _ordered(descriptor: ColumnDescriptor) -> tuple[str, ...] | None:
    """An ordered category's values in order, which ``max`` and ``min`` compare (§9.2); ``None``
    for any other column."""
    allowed = descriptor.fields.permissible_values
    if descriptor.fields.datatype != "category" or allowed is None or not allowed.ordered:
        return None
    return tuple(entry.value for entry in allowed.values)


def _empty_holds(
    empty: object, function: str, datatype: str | None, order: tuple[str, ...] | None
) -> bool:
    """Whether an aggregate's ``empty`` is ``"exclude"`` or a value of the aggregate (§9.2): a
    number for ``mean``, else of the column's datatype, one of an ordered category's values."""
    if empty is None or empty == EXCLUDE:
        return True
    typed = typed_constant(empty, "number" if function == "mean" else datatype or "")
    return typed is not None and (order is None or typed in order)


@dataclass(frozen=True, order=True)
class FieldRead:
    """A descriptor field that resolution or evaluation reads, with its curation status."""

    descriptor: str
    pointer: str
    status: str


@dataclass(frozen=True)
class Coverage:
    """A relationship's coverage as evaluation reads it (§5.6, §6.5)."""

    relationship: str
    parent_table: str
    child_table: str
    form: Literal["undeclared", "all", "direct", "grouped"]
    proposed: bool
    """``parents`` is ``proposed``: answers that rely on it carry ``COVERAGE_PROPOSED``."""
    parent_scope: RClause | None
    """Resolved on the parent table."""
    record_filter: tuple[tuple[str, frozenset[str]], ...]
    scope_columns: tuple[str, ...]
    """The child's scope columns, in the coverage's order."""
    descriptor: CoverageDescriptor | None


@dataclass(frozen=True)
class ResolvedCohort:
    name: str
    dataset: str
    """The dataset reference as written."""
    release: Release
    unit: str
    clauses: tuple[RClause, ...]
    """The top-level clauses: the members of the canonical cohort's top-level ``all``."""
    leaves: Mapping[Position, frozenset[int]]
    """Each leaf of the cohort as written, and the top-level clauses it became part of (§6.6). A
    cohort leaf is one leaf; the referenced cohort's leaves are in its own map."""
    fields: tuple[FieldRead, ...]
    coverage: Mapping[str, Coverage]
    """Each relationship a question asks about, by id."""
    packs: frozenset[str] = frozenset()
    """The packs whose leaves the cohort's expansion holds, a referenced cohort's included."""
    summaries: Mapping[Position, tuple[Segment, ...]] = field(
        default_factory=dict[Position, tuple[Segment, ...]]
    )
    """Each pack leaf of the cohort as written, and its pack's summary of it (§7.3)."""

    @property
    def tree(self) -> RClause:
        return self.clauses[0] if len(self.clauses) == 1 else RAll(self.clauses)

    @property
    def unconfirmed(self) -> tuple[FieldRead, ...]:
        """The fields that raise ``UNCONFIRMED_SEMANTICS``; a proposed ``parents`` does not,
        since ``COVERAGE_PROPOSED`` reports it where it matters (§5.1)."""
        return tuple(
            read
            for read in self.fields
            if read.status in UNCONFIRMED
            and not (read.pointer == "/fields/parents" and read.status == "proposed")
        )


@dataclass(frozen=True)
class Resolution:
    cohorts: Mapping[str, ResolvedCohort]
    """The cohorts resolved; a cohort with a refusal, or that depends on one, is left out."""
    refusals: list[Refusal]
    predicates: Mapping[str, ResolvedCohort] = field(default_factory=dict[str, ResolvedCohort])
    """The views' predicates resolved, by key; one with a refusal is left out (D317)."""
    variables: Mapping[str, "ResolvedVariable"] = field(
        default_factory=dict[str, "ResolvedVariable"]
    )
    """The views' variables resolved, by key; one with a refusal is left out (D325)."""
    endpoints: Mapping[str, "ResolvedEndpoint"] = field(
        default_factory=dict[str, "ResolvedEndpoint"]
    )
    """The views' endpoints resolved, by key; one with a refusal is left out (D347)."""


@dataclass(frozen=True)
class ViewPredicate:
    """A clause a view's parameters ask of every unit of its cohorts (§7.4, D317): resolved on
    the document's unit table in the release of ``reference``, as a cohort's clauses are, and
    refused where it is written, ``at``."""

    key: str
    reference: str
    """The dataset reference as written of the view's cohorts."""
    at: Position
    clause: ClauseModel


Function = Literal["count", "max", "min", "mean"]
"""A numeric aggregate (§9.2)."""
VariableKind = Literal["column", "aggregate", "question", "rows", "memberships"]


Reads = Callable[["ResolvedVariable", Mapping[str, "ResolvedEndpoint"]], bool]
"""A view's analysis's check of a form a refusal offers in place of another (D377, D380): the
variable as it resolves in that form (``_as_offered``), and the view's endpoints as resolved, by
key; ``True`` where phase 2 refuses nothing of it but its ``bins``."""


@dataclass(frozen=True)
class ViewVariable:
    """A column a view's parameters read, one value per unit of its cohorts (§9.2, D325):
    resolved on the document's unit table in the release of ``reference``, and refused where it
    is written, ``at``."""

    key: str
    reference: str
    at: Position
    variable: Variable
    independent: bool = False
    """Whether the view's analysis reads one value per unit whatever the column: one that assumes
    independent groups (§9.2) or a pack's (D341), so that a multi-valued column of categories
    takes an aggregate as one of numbers does, with no part to come (D335)."""
    reads: "Reads | None" = None
    """Whether the view's analysis reads the column in a form a refusal offers in place of
    another, by its own phase-2 checks of the column and its form; ``None`` reads every form
    (D377, D380)."""


@dataclass(frozen=True)
class ResolvedVariable:
    """A variable resolved (D325), of one of three kinds:

    - ``column``: a column of the unit table, or of the row its up steps ``via`` look up, which
      holds one value per unit;
    - ``aggregate``: ``function`` (``count``, ``max``, ``min`` or ``mean``) of the rows reached at
      the last down step of ``rows``, a chain of ``depth`` single-step ``exists``, each but the
      last with the next as its one ``where`` clause and the variable's ``lift``, the last with
      the variable's conditions and no lift (quantifiers unused), each row's value read from the
      row ``lookup`` looks up from it; ``empty`` the value of a unit whose rows hold none, or
      ``None`` to exclude it (``NO_ROWS``); ``order`` an ordered category's values in order,
      whose positions ``max`` and ``min`` compare;
    - ``question``: ``some`` or ``every`` of the rows (or a list's items), an existence
      question on the unit table whose truth value is the unit's value;
    - ``rows``: ``count: "rows"``, the rows an aggregate of the column would pool, ``rows`` and
      ``depth`` and ``lookup`` as an aggregate's, each row's value read and counted rather than
      aggregated into one per unit (D378); no ``function``, ``empty`` or ``order``;
    - ``memberships``: ``each: "category"``, the unit's memberships of each category of a
      multi-valued categorical column (D380): ``question`` its template, the existence question
      of ``some`` of the rows (or ``any`` of a list's items) over the variable's path, at every
      down step ``some`` with ``min_count`` 1 and the variable's ``lift``, whose value leaf asks
      about no value (``values: []``), ``category_clause`` giving each category's question
      (canonical); ``depth`` its down steps and ``lookup`` the lookups after the last (for a
      list with none, the lookups to it)."""

    key: str
    release: Release
    unit: str
    column: str
    """The column's descriptor id."""
    datatype: str | None
    kind: VariableKind
    via: Path = ()
    function: Function | None = None
    rows: RExists | None = None
    depth: int = 0
    lookup: Path = ()
    empty: Constant | None = None
    order: tuple[str, ...] | None = None
    question: RClause | None = None
    aggregate: Literal["some", "every"] | None = None
    fields: tuple[FieldRead, ...] = ()
    coverage: Mapping[str, Coverage] = field(default_factory=dict[str, Coverage])
    leaves: frozenset[Position] = frozenset()
    """The positions of the leaves of its ``where`` as written."""
    packs: frozenset[str] = frozenset()
    """The packs whose leaves its ``where`` expanded (D345)."""
    summaries: Mapping[Position, tuple[Segment, ...]] = field(
        default_factory=dict[Position, tuple[Segment, ...]]
    )
    """Each pack leaf of its ``where`` as written, by position, and its pack's summary (§7.3)."""

    @property
    def unconfirmed(self) -> tuple[FieldRead, ...]:
        """The fields that raise ``UNCONFIRMED_SEMANTICS``, as ``ResolvedCohort.unconfirmed``
        has them."""
        return tuple(
            read
            for read in self.fields
            if read.status in UNCONFIRMED
            and not (read.pointer == "/fields/parents" and read.status == "proposed")
        )


@dataclass(frozen=True)
class ViewEndpoint:
    """An endpoint a view reads (§5.8, §7.4, D347): the one ``endpoint`` names, or with none the
    one usable endpoint that meets the view's requirement, resolved on the document's unit table
    in the release of ``reference`` and refused at ``at``, where it is or would be written; with
    ``on_unit`` it must be on the unit table itself (§9.1), else it is read through the one path
    of lookups that reaches its table."""

    key: str
    reference: str
    at: Position
    endpoint: str | None
    on_unit: bool = True


@dataclass(frozen=True)
class ResolvedEndpoint:
    """An endpoint resolved (§5.8, D347): its descriptor's id, its time, status and entry
    columns as columns of the unit (``ResolvedVariable``, read through ``via`` when it is on
    another table), its event coding, the units of its time, and the fields its reading read."""

    key: str
    release: Release
    unit: str
    endpoint: str
    time: ResolvedVariable
    status: ResolvedVariable
    entry: ResolvedVariable | None
    """The entry column; ``None`` for an entry at the origin, declared or not (§5.8)."""
    event: tuple[str | bool | int | float, ...]
    censored: tuple[str | bool | int | float, ...]
    units: str | None
    fields: tuple[FieldRead, ...] = ()

    @property
    def variables(self) -> tuple[ResolvedVariable, ...]:
        """Its columns, as a listing reads them: time, status, then entry if it has one."""
        if self.entry is None:
            return (self.time, self.status)
        return (self.time, self.status, self.entry)

    @property
    def unconfirmed(self) -> tuple[FieldRead, ...]:
        """The fields that raise ``UNCONFIRMED_SEMANTICS``, an undeclared ``entry`` among them
        (§5.8)."""
        return tuple(read for read in self.fields if read.status in UNCONFIRMED)

    @property
    def form(self) -> JsonValue:
        """Its canonical form: its id and its time column, on which the view's times are
        constants (D348)."""
        return {"id": self.endpoint, "time": self.time.column}


def usable_endpoint(descriptor: EndpointDescriptor) -> bool:
    """Whether an analysis can use an endpoint: its table, time, status and event coding are
    declared (§5.8, D347)."""
    fields = descriptor.fields
    return None not in (fields.table, fields.time_column, fields.status_column, fields.event_coding)


def resolve(
    document: Document,
    releases: Mapping[str, Release],
    positions: Mapping[Position, str] | None = None,
    *,
    registry: PackRegistry | None = None,
    predicates: Sequence[ViewPredicate] = (),
    variables: Sequence[ViewVariable] = (),
    endpoints: Sequence[ViewEndpoint] = (),
    under_k: frozenset[str] = frozenset(),
) -> Resolution:
    """Resolve a loaded document. ``releases`` maps each dataset reference as written (``d``,
    ``d@3``) to its release; ``positions`` are the loader's, so that refusals point into the
    document as written. ``registry`` holds the packs whose leaves may be expanded.
    ``predicates``, ``variables`` and ``endpoints`` are resolved after the cohorts, in the same
    resolution, so that their pack leaves share the document's budget of steps (D285, D317,
    D325, D347). ``under_k`` holds the references whose releases are under a disclosure setting
    (§8.4), whose variables are offered no ``count: "rows"``, which no analysis gives there
    (D379), and no ``each: "category"`` where the descriptors bound the categories each unit can
    hold, which none gives there either (``bounded_rows``, D383)."""
    resolver = _Resolver(document, releases, positions or {}, registry, under_k)
    return resolver.run(predicates, variables, endpoints)


def check_parent_scopes(release: Release) -> list[Refusal]:
    """Refusals for the parent scopes of a release's coverages that do not resolve against it,
    as ``finish_refusals`` returns them, with paths into the list of descriptors.

    Resolution types a parent scope's constants and checks its paths, which ``check_release``
    cannot do without the engine, so a release is checked by both (§13.2)."""
    graph = Graph.of(release)
    refusals: list[Refusal] = []
    for index, descriptor in enumerate(release.descriptors):
        if not isinstance(descriptor, CoverageDescriptor):
            continue
        link = release.relationship(descriptor.fields.relationship)
        if descriptor.fields.parent_scope is None or link is None:
            continue  # check_release refuses a coverage of an unknown relationship
        table = link.fields.parent_table
        if table not in graph.nodes:
            continue
        context = _Cohort("", release.dataset, release, graph, table)
        _, found, _ = _Resolver.scope_of(context, descriptor, table)
        prefix = pointer([index, "fields"])
        refusals.extend(
            Refusal(
                code=refusal.code,
                path=prefix + (refusal.path or ""),
                message=refusal.message,
                alternatives=refusal.alternatives,
                limit=refusal.limit,
            )
            for refusal in found
        )
    return finish_refusals(refusals)


# --- Constants (§6.4) --------------------------------------------------------------------------

_DATE_RE = re.compile(r"^([0-9]{4})-([0-9]{2})-([0-9]{2})$")
_DATETIME_RE = re.compile(
    r"^([0-9]{4})-([0-9]{2})-([0-9]{2})[Tt]([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]+))?"
    r"([Zz]|[+-][0-9]{2}:[0-9]{2})$"
)
_EXPECTED = {
    "number": "finite numbers, integers beyond ±(2^53 - 1) written as decimal strings",
    "integer": "64-bit integers, those beyond ±(2^53 - 1) written as decimal strings",
    "time_offset": "finite numbers, in the predicate's units",
    "string": "strings",
    "category": "strings",
    "list<category>": "strings",
    "boolean": "true or false",
    "date": "dates written YYYY-MM-DD",
    "datetime": "RFC 3339 date-times with an explicit offset, to the microsecond",
}


def _day(text: str) -> date | None:
    match = _DATE_RE.fullmatch(text)
    if match is None:
        return None
    try:
        day = date(*(int(part) for part in match.groups()))
    except ValueError:
        return None
    return day if day.year > 0 else None


def _instant(text: str) -> datetime | None:
    match = _DATETIME_RE.fullmatch(text)
    if match is None:
        return None
    year, month, day, hour, minute, second, fraction, offset = match.groups()
    digits = fraction or ""
    if len(digits) > 6 and digits[6:].strip("0"):
        return None  # finer than the microsecond datetimes are stored to
    micro = int((digits[:6]).ljust(6, "0")) if digits else 0
    if offset in ("Z", "z"):
        zone = UTC
    else:
        sign = 1 if offset[0] == "+" else -1
        hours, minutes = int(offset[1:3]), int(offset[4:6])
        if hours > 23 or minutes > 59:
            return None
        zone = timezone(sign * timedelta(hours=hours, minutes=minutes))
    try:
        moment = datetime(
            int(year), int(month), int(day), int(hour), int(minute), int(second), micro, zone
        )
    except ValueError:
        return None
    try:
        return moment.astimezone(UTC)
    except OverflowError:
        return None


_INT64 = 2**63


def typed_constant(value: object, datatype: str) -> Constant | None:
    """A document constant as a value of the column's type, or ``None`` (§6.4).

    An integer written as a decimal string is a double for number and time-offset columns, as
    the column's values are and as SQL compares them (D203), and must be finite as one; for an
    integer column it must lie in the 64-bit range the column's values do."""
    if datatype in ("number", "integer", "time_offset"):
        if isinstance(value, bool):
            return None
        if isinstance(value, str):
            if not DECIMAL_INTEGER_RE.fullmatch(value) or len(value.lstrip("-")) > 400:
                return None
            whole = int(value)
            if abs(whole) <= MAX_SAFE_INTEGER:
                return None  # written as a number, not a string (§5.1)
            if datatype == "integer":
                return whole if -_INT64 <= whole < _INT64 else None
            try:
                return float(whole)
            except OverflowError:
                return None
        if isinstance(value, float):
            return None if datatype == "integer" else value
        return value if isinstance(value, int) else None
    if datatype in ("string", "category", "list<category>"):
        return value if isinstance(value, str) else None
    if datatype == "boolean":
        return value if isinstance(value, bool) else None
    if datatype == "date":
        return _day(value) if isinstance(value, str) else None
    if datatype == "datetime":
        return _instant(value) if isinstance(value, str) else None
    return None


_JSON_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")


def _key_constant(text: str, datatype: str) -> Constant | None:
    """A unit key written as text, ``"<dataset>:<key>"``, typed against its key column: a number
    is written as JSON writes one, and an integer in decimal."""
    if datatype in ("number", "integer", "time_offset"):
        if len(text) > 400 or not _JSON_NUMBER.fullmatch(text):
            return None
        if DECIMAL_INTEGER_RE.fullmatch(text):
            whole = int(text)
            if datatype == "integer":
                return whole if -_INT64 <= whole < _INT64 else None
            try:
                return float(whole) if abs(whole) > MAX_SAFE_INTEGER else whole
            except OverflowError:
                return None
        if datatype == "integer":
            return None
        number = float(text)
        return number if math.isfinite(number) else None
    if datatype == "boolean":
        return {"true": True, "false": False}.get(text)
    if datatype in ("string", "category"):
        return text
    return typed_constant(text, datatype)


# --- The resolver ----------------------------------------------------------------------------


@dataclass
class _Cohort:
    """What resolving one cohort accumulates."""

    name: str
    dataset: str
    release: Release
    graph: Graph
    unit: str
    curated: bool = False
    """A coverage's parent scope, written by curators: the row-id rule is for documents."""
    served: bool = False
    """Resolving a ``where`` that a path's trailing lookups serve (§7.6, step 5)."""
    fields: set[FieldRead] = field(default_factory=set[FieldRead])
    coverage: dict[str, Coverage] = field(default_factory=dict[str, Coverage])
    failed: bool = False
    written: set[Position] = field(default_factory=set[Position])
    """The positions of the cohort's leaves as written, cohort leaves included."""
    deduplicated: Deduplicated = field(default_factory=Deduplicated)
    """The cohort's nodes as step 8 leaves them, for mentions and the caps."""
    packs: set[str] = field(default_factory=set[str])
    summaries: dict[Position, tuple[Segment, ...]] = field(
        default_factory=dict[Position, tuple[Segment, ...]]
    )


class _Resolver:
    def __init__(
        self,
        document: Document | None,
        releases: Mapping[str, Release],
        positions: Mapping[Position, str],
        registry: PackRegistry | None = None,
        under_k: frozenset[str] = frozenset(),
    ) -> None:
        self._given = document
        """The document resolved; a release's parent scopes are resolved without one."""
        self.releases = releases
        self.under_k = under_k
        """The references whose releases are under a disclosure setting (§8.4)."""
        self.positions = positions
        self.registry = registry
        self.refusals: list[Refusal] = []
        self.resolved: dict[str, ResolvedCohort | None] = {}
        self.graphs: dict[int, Graph] = {}
        self.unavailable: set[str] = set()
        """Packs the document names that are refused at its ``packs``."""
        self.expanding: tuple[Position, str] | None = None
        """The pack leaf whose expansion is being resolved, and its kind."""
        self.leaf_steps: int | None = None
        """The steps the document's pack leaves may take together, once counted."""
        self.leaf_budget: StepBudget | None = None
        self.expansion_values = MAX_VALUES
        """JSON values the document's expansions may still hold (D285)."""
        self.checked: dict[bytes, list[tuple[Position, str]]] = {}
        """The schema failures of each distinct pack leaf, by its RFC 8785 text."""
        self.compiled: dict[tuple[bytes, str], tuple[list[ClauseModel], JsonValue] | None] = {}
        """Each distinct pack leaf's checked expansion in a release, and its JSON; ``None`` for
        one its compiler refused or gave what the core refuses."""
        self.refused_by_pack: dict[tuple[bytes, str], list[Refusal]] = {}
        """The refusals of each compile that failed: empty for an expansion the core refused."""
        self.raised: set[tuple[bytes, str]] = set()
        """The compiles whose compiler raised what is no refusal."""
        self.summarised: dict[bytes, tuple[Segment, ...] | None] = {}
        self.view_clauses: list[ClauseModel] = []
        """The clauses of the views' predicates and of their variables' ``where``, whose pack
        leaves share the document's budget of steps (D345)."""
        self.ends: dict[str, ResolvedEndpoint] = {}
        """The views' endpoints resolved, by key, before their variables, whose offers an
        analysis checks against them (``ViewVariable.reads``)."""

    @property
    def document(self) -> Document:
        assert self._given is not None, "only a document's resolution reads the document"
        return self._given

    # --- Refusals --------------------------------------------------------------------------

    def refuse(
        self,
        code: RefusalCode | str,
        at: Position,
        *message: Segment,
        alternatives: Iterable[Segment] = (),
        limit: Limit | None = None,
    ) -> None:
        segments = list(message)
        if self.expanding is not None:
            at, kind = self.expanding
            segments = [
                text("In the expansion of the pack leaf "),
                data(kind),
                text(": "),
                *segments,
            ]
        written, parameter = as_written(at, self.positions) if self.positions else (at, None)
        if parameter is not None:
            segments += [text(" (in the value of parameter "), data(parameter), text(")")]
        self.refusals.append(
            Refusal(
                code=code,
                path=pointer(list(written)),
                message=segments,
                alternatives=list(alternatives),
                limit=limit,
            )
        )

    @staticmethod
    def listed(names: Sequence[str]) -> list[Segment]:
        shown: list[Segment] = [data(name) for name in names[:_LISTED]]
        if len(names) > _LISTED:
            shown.append(text(f"and {len(names) - _LISTED} more"))
        return shown

    # --- Documents and cohorts -------------------------------------------------------------

    def run(
        self,
        predicates: Sequence[ViewPredicate] = (),
        variables: Sequence[ViewVariable] = (),
        endpoints: Sequence[ViewEndpoint] = (),
    ) -> Resolution:
        self.view_clauses = [predicate.clause for predicate in predicates] + [
            clause for variable in variables for clause in variable.variable.where or []
        ]
        self._document_packs()
        self._mixed_releases()
        for name in self._order():
            self.resolved[name] = self._cohort(name)
        cohorts = {name: cohort for name, cohort in self.resolved.items() if cohort is not None}
        found: dict[str, ResolvedCohort] = {}
        for predicate in predicates:
            resolved = self._view_predicate(predicate)
            if resolved is not None:
                found[predicate.key] = resolved
        for endpoint in endpoints:
            resolved = self._view_endpoint(endpoint)
            if resolved is not None:
                self.ends[endpoint.key] = resolved
        read: dict[str, ResolvedVariable] = {}
        for variable in variables:
            made = self._view_variable(variable)
            if made is not None:
                read[variable.key] = made
        return Resolution(cohorts, finish_refusals(self.refusals), found, read, dict(self.ends))

    def _order(self) -> list[str]:
        """Cohorts after those they reference, in document order otherwise."""
        cohorts = self.document.cohorts
        references: dict[str, list[str]] = {}
        for name, cohort in cohorts.items():
            found: list[str] = []
            pending: list[ClauseModel] = list(cohort.all)
            while pending:
                clause = pending.pop()
                if isinstance(clause, CohortLeaf):
                    found.append(clause.cohort)
                elif isinstance(clause, AllClause | AnyClause):
                    pending.extend(clause.all if isinstance(clause, AllClause) else clause.any)
                elif isinstance(clause, NotClause):
                    pending.append(clause.not_)
                elif isinstance(clause, KnownClause):
                    pending.append(clause.known)
                elif isinstance(clause, UnknownClause):
                    pending.append(clause.unknown)
            references[name] = found
        # Depth first, without recursion: a nested function that calls itself would keep what
        # it holds in a reference cycle. A cycle among cohorts is the document checks' to refuse.
        ordered: list[str] = []
        started: set[str] = set()
        for first in cohorts:
            stack: list[tuple[str, bool]] = [(first, False)]
            while stack:
                name, done = stack.pop()
                if done:
                    ordered.append(name)
                    continue
                if name in started or name not in cohorts:
                    continue
                started.add(name)
                stack.append((name, True))
                stack.extend((other, False) for other in reversed(references[name]))
        return ordered

    def _reference(self, name: str) -> tuple[str, Position]:
        cohort = self.document.cohorts[name]
        if cohort.dataset is not None:
            return cohort.dataset, ("cohorts", name, "dataset")
        return self.document.dataset or "", ("dataset",)

    def _document_packs(self) -> None:
        """Every pack the document names is installed at a version its specifier admits, a
        pre-release included (§7.6, step 1; D286)."""
        registry = self.registry
        registered = () if registry is None else registry.ids
        for pack_id, specifier in (self.document.packs or {}).items():
            at: Position = ("packs", pack_id)
            if registry is None or pack_id not in registered:
                self.unavailable.add(pack_id)
                self.refuse(
                    RefusalCode.PACK_UNAVAILABLE,
                    at,
                    text("No pack with this id is installed: "),
                    data(pack_id),
                    alternatives=self._installed(),
                )
                continue
            version = registry.manifest(pack_id).version
            if not SpecifierSet(specifier).contains(version, prereleases=True):
                self.unavailable.add(pack_id)
                self.refuse(
                    RefusalCode.PACK_UNAVAILABLE,
                    at,
                    text("The installed version of pack "),
                    data(pack_id),
                    text(", "),
                    data(version),
                    text(", is not one the document's specifier admits: "),
                    data(specifier),
                )

    def _installed(self) -> list[Segment]:
        registry = self.registry
        if registry is None:
            return []
        return self.listed(
            [f"{pack_id} {registry.manifest(pack_id).version}" for pack_id in registry.ids]
        )

    def _dataset_packs(self, release: Release, at: Position) -> bool:
        """Whether every pack the dataset lists is installed: their results versions are part
        of every cohort id over it (§7.6, D286)."""
        dataset = release.dataset_descriptor
        listed = () if dataset is None else dataset.fields.packs or ()
        registered = () if self.registry is None else self.registry.ids
        missing = sorted(pack for pack in listed if pack not in registered)
        if missing:
            self.refuse(
                RefusalCode.PACK_UNAVAILABLE,
                at,
                text("Dataset "),
                data(release.dataset),
                text(" was built with packs that are not installed: "),
                *[data(pack) for pack in missing],
                alternatives=self._installed(),
            )
        return not missing

    def _mixed_releases(self) -> None:
        """A document resolves each dataset to exactly one release (§7.1)."""
        seen: dict[str, str] = {}
        for name in self.document.cohorts:
            reference, at = self._reference(name)
            release = self.releases.get(reference)
            if release is None:
                continue
            first = seen.setdefault(release.dataset, release.manifest)
            if first != release.manifest:
                self.refuse(
                    RefusalCode.MIXED_RELEASES,
                    at,
                    text("This names another release of dataset "),
                    data(release.dataset),
                    text(" than the rest of the document; one document uses one release of each"),
                )

    def _cohort(self, name: str) -> ResolvedCohort | None:
        cohort = self.document.cohorts[name]
        base: Position = ("cohorts", name)
        if cohort.datasets is not None:
            self.refuse(
                RefusalCode.NOT_SUPPORTED,
                (*base, "datasets"),
                text("Cross-dataset cohorts are resolved from M6"),
            )
            return None
        reference, at = self._reference(name)
        if not reference:
            return None  # no dataset: the document checks refuse it
        release = self.releases.get(reference)
        if release is None:
            self.refuse(
                RefusalCode.UNKNOWN_DATASET,
                at,
                text("No release is given for dataset "),
                data(reference),
            )
            return None
        unit = self._unit(release, reference in self.under_k)
        if unit is None or not self._dataset_packs(release, at):
            return None
        written = [(clause, (*base, "all", index)) for index, clause in enumerate(cohort.all)]
        return self._of_clauses(name, reference, release, unit, written, (*base, "all"))

    def _view_predicate(self, predicate: ViewPredicate) -> ResolvedCohort | None:
        """A view's predicate, resolved on the unit table as a cohort of one clause (D317); the
        refusals of its release and unit are its cohorts'."""
        release = self.releases.get(predicate.reference)
        if (
            release is None
            or ":" in self.document.unit
            or release.table(self.document.unit) is None
        ):
            return None
        return self._of_clauses(
            predicate.key,
            predicate.reference,
            release,
            self.document.unit,
            [(predicate.clause, predicate.at)],
            predicate.at,
        )

    def _view_variable(self, given: ViewVariable) -> ResolvedVariable | None:
        """A view's variable, resolved on the unit table (§9.2, D325); the refusals of its
        release and unit are its cohorts'."""
        release = self.releases.get(given.reference)
        unit = self.document.unit
        if release is None or ":" in unit or release.table(unit) is None:
            return None
        graph = self.graphs.get(id(release))
        if graph is None:
            graph = self.graphs[id(release)] = Graph.of(release)
        context = _Cohort(given.key, given.reference, release, graph, unit)
        self._read(context, release.table(unit), unit, "/fields/primary_key")
        made = self._variable(context, given)
        if made is None or context.failed:
            return None
        return replace(
            made,
            fields=tuple(sorted(context.fields)),
            coverage=dict(sorted(context.coverage.items())),
            leaves=frozenset(context.written),
            packs=frozenset(context.packs),
            summaries=dict(context.summaries),
        )

    def _view_endpoint(self, given: ViewEndpoint) -> ResolvedEndpoint | None:
        """A view's endpoint (§5.8, D347): the one it names, or the one usable endpoint that
        meets it, whose table, time, status and event coding are declared and, ``on_unit``, is on
        the unit table itself; its columns read one value per unit, on the unit table or through
        the one path of lookups to its table, their datatypes declared (its time and entry
        columns time offsets in one unit, its status any single value); its fields, and its
        entry's absence, recorded as read. The refusals of its release and unit are its
        cohorts'."""
        release = self.releases.get(given.reference)
        unit = self.document.unit
        if release is None or ":" in unit or release.table(unit) is None:
            return None
        graph = self.graphs.get(id(release))
        if graph is None:
            graph = self.graphs[id(release)] = Graph.of(release)
        context = _Cohort(given.key, given.reference, release, graph, unit)
        self._read(context, release.table(unit), unit, "/fields/primary_key")
        at = given.at
        endpoints = [d for d in release.descriptors if isinstance(d, EndpointDescriptor)]
        if given.endpoint is None:
            fit = [
                d
                for d in endpoints
                if usable_endpoint(d) and (not given.on_unit or d.fields.table == unit)
            ]
            if len(fit) != 1:
                self.refuse(
                    RefusalCode.MISSING_MEMBER,
                    at,
                    text(f"The view names no endpoint, and {len(fit)} usable endpoints are "),
                    text("on the unit table" if given.on_unit else "in the release"),
                    text(": name one"),
                    alternatives=self.listed([d.id for d in fit]),
                )
                return None
            descriptor = fit[0]
        else:
            named = release.by_id.get(given.endpoint)
            if not isinstance(named, EndpointDescriptor):
                self.refuse(
                    RefusalCode.UNKNOWN_DESCRIPTOR,
                    at,
                    text("The release has no endpoint "),
                    data(given.endpoint),
                    alternatives=self.listed([d.id for d in endpoints]),
                )
                return None
            descriptor = named
        fields = descriptor.fields
        missing = [
            name
            for name, value in (
                ("table", fields.table),
                ("time_column", fields.time_column),
                ("status_column", fields.status_column),
                ("event_coding", fields.event_coding),
            )
            if value is None
        ]
        if missing:
            self.refuse(
                RefusalCode.NOT_SUPPORTED,
                at,
                text("An endpoint whose table, time, status or event coding is undeclared "),
                text("cannot be used by an analysis (§5.8); undeclared here: "),
                *self.listed(missing),
            )
            return None
        table = fields.table
        assert table is not None
        if given.on_unit and table != unit:
            self.refuse(
                RefusalCode.INVALID_VALUE,
                at,
                text("The analysis reads an endpoint on the unit table itself (§9.1), and this "),
                text("one is on table "),
                data(table),
            )
            return None
        for member in ("table", "time_column", "status_column", "event_coding"):
            self._read(context, descriptor, descriptor.id, f"/fields/{member}")
        if fields.entry is None:
            context.fields.add(FieldRead(descriptor.id, "/fields/entry", "undeclared"))
        else:
            self._read(context, descriptor, descriptor.id, "/fields/entry")
        path: Path = ()
        if table != unit:
            found = self._path(context, None, at[:-1], unit, table, str(at[-1]))
            if found is None:
                return None
            if down_steps(found):
                self.refuse(
                    RefusalCode.INVALID_VALUE,
                    at,
                    text("An endpoint is read one row per unit, and the path to its table "),
                    data(table),
                    text(" goes below the unit"),
                )
                return None
            path = found
            self._read_path(context, path)
        assert fields.time_column is not None
        assert fields.status_column is not None
        assert fields.event_coding is not None
        time = self._endpoint_column(context, given, table, fields.time_column, path, "time")
        status = self._endpoint_column(context, given, table, fields.status_column, path, "status")
        entry: ResolvedVariable | None = None
        if isinstance(fields.entry, EntryColumn):
            entry = self._endpoint_column(context, given, table, fields.entry.column, path, "entry")
            if entry is None:
                return None
        if time is None or status is None:
            return None
        units = release.by_id.get(time.column)
        time_units = units.fields.units if isinstance(units, ColumnDescriptor) else None
        if entry is not None:
            other = release.by_id.get(entry.column)
            entry_units = other.fields.units if isinstance(other, ColumnDescriptor) else None
            if time_units is not None and entry_units is not None and time_units != entry_units:
                self.refuse(
                    RefusalCode.INVALID_VALUE,
                    at,
                    text("The endpoint's entry is in "),
                    data(entry_units),
                    text(" and its time in "),
                    data(time_units),
                    text(": an entry is on the time's clock (§5.8)"),
                )
                return None
        coding = fields.event_coding
        return ResolvedEndpoint(
            given.key,
            release,
            unit,
            descriptor.id,
            time,
            status,
            entry,
            tuple(coding.event),
            tuple(coding.censored),
            time_units,
            tuple(sorted(context.fields)),
        )

    def _endpoint_column(
        self,
        context: _Cohort,
        given: ViewEndpoint,
        table: str,
        name: str,
        path: Path,
        role: Literal["time", "status", "entry"],
    ) -> ResolvedVariable | None:
        """One of an endpoint's columns, read as a column of the unit (D347): declared, its
        datatype declared, a time offset for its time and entry and any single value for its
        status, not an identifier column where row ids are not allowed."""
        release = context.release
        at = given.at
        descriptor = release.column(table, name)
        if descriptor is None:
            self.refuse(
                RefusalCode.UNKNOWN_COLUMN,
                at,
                text("Table "),
                data(table),
                text(" has no column "),
                data(name),
                text(f", the endpoint's {role} column"),
            )
            return None
        datatype = descriptor.fields.datatype
        if datatype is None:
            self.refuse(
                RefusalCode.UNDECLARED_DATATYPE,
                at,
                text(f"The datatype of the endpoint's {role} column is undeclared, so its values "),
                text("cannot be read: "),
                data(descriptor.id),
            )
            return None
        wrong = datatype != "time_offset" if role != "status" else datatype == "list<category>"
        if wrong:
            self.refuse(
                RefusalCode.INVALID_VALUE,
                at,
                text(
                    f"The endpoint's {role} column is a time offset (§5.8), and this one is not: "
                    if role != "status"
                    else "The endpoint's status column holds one value per row, and this one "
                    "is a list: "
                ),
                data(descriptor.id),
            )
            return None
        if self._identifier(context, descriptor) and not self._row_ids(context):
            self.refuse(
                RefusalCode.ROW_IDS_NOT_ALLOWED,
                at,
                text("The dataset does not allow row ids, so identifier columns are not read "),
                text("(§8.4): "),
                data(descriptor.id),
            )
            return None
        self._read_column(context, descriptor)
        return ResolvedVariable(
            f"{given.key}/{role}", release, context.unit, descriptor.id, datatype, "column", path
        )

    def _variable(self, context: _Cohort, given: ViewVariable) -> ResolvedVariable | None:
        variable, at, unit = given.variable, given.at, context.unit
        if ":" in variable.column:
            self.refuse(
                RefusalCode.NOT_SUPPORTED,
                (*at, "column"),
                text("Concept references are resolved from M6: "),
                data(variable.column),
            )
            return None
        name, column = variable.column.split(".", 1)
        target = self._table(context, name, (*at, "column"))
        if target is None:
            return None
        release = context.release
        descriptor = release.column(target, column)
        if descriptor is None:
            self.refuse(
                RefusalCode.UNKNOWN_COLUMN,
                (*at, "column"),
                text("Table "),
                data(target),
                text(" has no column "),
                data(column),
                alternatives=self.listed(list(release.columns(target))),
            )
            return None
        path = self._path(context, variable.via, at, unit, target, "column")
        if path is None:
            return None
        datatype = descriptor.fields.datatype
        aggregate = variable.aggregate
        counting = aggregate == "count"
        if datatype is None and not counting:
            self.refuse(
                RefusalCode.UNDECLARED_DATATYPE,
                (*at, "column"),
                text("The column's datatype is undeclared, so its values cannot be read: "),
                data(descriptor.id),
            )
            return None
        if not counting and self._identifier(context, descriptor) and not self._row_ids(context):
            self.refuse(
                RefusalCode.ROW_IDS_NOT_ALLOWED,
                (*at, "column"),
                text("The dataset does not allow row ids, so identifier columns are not read "),
                text("(§8.4): "),
                data(descriptor.id),
            )
            return None
        multi = bool(down_steps(path)) or datatype == "list<category>"
        base = ResolvedVariable(given.key, release, unit, descriptor.id, datatype, "column", path)
        if variable.each is not None:
            return self._memberships(context, variable, base, descriptor, path, at, given)
        if variable.count is not None:
            return self._rows(context, given, base, descriptor, path)
        if aggregate is None:
            if multi:
                self._not_single(context, given, base, descriptor, path)
                return None
            self._read_column(context, descriptor)
            self._read_path(context, path)
            return base
        if not multi:
            self.refuse(
                RefusalCode.AGGREGATE_NOT_ALLOWED,
                (*at, "aggregate"),
                text("The column holds one value per unit, so it takes no aggregate: "),
                data(descriptor.id),
            )
            return None
        if aggregate in ("some", "every"):
            return self._question(context, variable, base, at)
        if datatype == "list<category>":
            self.refuse(
                RefusalCode.AGGREGATE_NOT_ALLOWED,
                (*at, "aggregate"),
                text("A list column's items are asked about by some and every, not counted or "),
                text(
                    "compared, without bins, which divide numbers: "
                    if variable.bins is not None
                    else "compared: "
                ),
                data(descriptor.id),
                alternatives=self._offered(context, given, base, descriptor, path),
            )
            return None
        return self._aggregate(context, given, base, descriptor, path)

    def _not_single(
        self,
        context: _Cohort,
        given: ViewVariable,
        base: ResolvedVariable,
        descriptor: ColumnDescriptor,
        path: Path,
    ) -> None:
        """A variable that is multi-valued for the unit, given no aggregate, ``count`` or
        ``each`` (§9.2): ``AGGREGATE_REQUIRED``, listing the forms that run in its place
        (``_offered``): the aggregates its path allows, and in a descriptive analysis
        ``count: "rows"`` (D378) and ``each: "category"`` (D382) where they run; beside ``bins``
        only those whose values are numbers, which the message says."""
        datatype = descriptor.fields.datatype
        categories = datatype in ("category", "boolean")
        alternatives = self._offered(context, given, base, descriptor, path, rows=True, each=True)
        said = {one.text for one in alternatives if isinstance(one, TextSegment)}
        binned = ""
        if given.variable.bins is not None:
            binned = (
                ", and beside bins, which divide numbers, one whose values are numbers"
                if alternatives
                else ", and bins divide numbers, which none of its aggregates gives: leave bins out"
            )
        others = [
            *(['counts its rows (count: "rows")'] if _ROWS in said else []),
            *([f"asks for its memberships of each category ({_EACH})"] if _EACH in said else []),
        ]
        self.refuse(
            RefusalCode.AGGREGATE_REQUIRED,
            (*given.at, "column"),
            text("The column has several values per unit, below it or in a list, so the view "),
            text("gives an aggregate, one value per unit (§9.2"),
            text("; max and min of an ordered category)" if categories else ")"),
            text("".join(f", or {one}" for one in others) + binned + ": "),
            data(descriptor.id),
            alternatives=alternatives,
        )

    def _question(
        self, context: _Cohort, variable: Variable, base: ResolvedVariable, at: Position
    ) -> ResolvedVariable | None:
        """``some`` or ``every``: whether some row, or every row, has a value in ``values``,
        an existence question (§6.5, §9.2): the value leaf of those values over the variable's
        path, its quantifier the aggregate at every down step and, for a list column, ``match``
        ``any`` or ``all`` of its items."""
        aggregate = cast(Literal["some", "every"], variable.aggregate)
        listed = base.datatype == "list<category>"
        members: dict[str, object] = {
            "kind": "value",
            "column": variable.column,
            "values": list(variable.values or []),
            "quantifier": aggregate if down_steps(base.via) else None,
            "match": ("any" if aggregate == "some" else "all") if listed else None,
            "lift": variable.lift,
            "via": variable.via,
        }
        leaf = ValueLeaf.model_validate(
            {name: value for name, value in members.items() if value is not None}
        )
        question = self._value(context, leaf, at, context.unit)
        if question is None:
            return None
        top = self._within_caps(context, at, (question,))
        if top is None:
            return None
        return replace(
            base,
            kind="question",
            via=(),
            question=top[0] if len(top) == 1 else RAll(top),
            aggregate=aggregate,
        )

    def _aggregate(
        self,
        context: _Cohort,
        given: ViewVariable,
        base: ResolvedVariable,
        descriptor: ColumnDescriptor,
        path: Path,
    ) -> ResolvedVariable | None:
        """``count``, ``max``, ``min`` or ``mean`` of the rows reached at the last down step of
        the path (§9.2): their chain of questions, whose last ``where`` holds the variable's
        conditions (resolved on the column's table, the trailing lookups prefixed, as an
        ``exists`` leaf's ``where`` is), and every scope column of their coverage restricted to
        a finite set of values."""
        variable, at = given.variable, given.at
        function = cast(Function, variable.aggregate)
        datatype = base.datatype
        order: tuple[str, ...] | None = None
        if function == "mean" and datatype not in _NUMERIC:
            self._not_aggregated(context, given, base, descriptor, path, "numbers")
            return None
        if function in ("max", "min"):
            order = _ordered(descriptor)
            if order is None and datatype not in _NUMERIC:
                self._not_aggregated(
                    context, given, base, descriptor, path, "numbers and ordered categories"
                )
                return None
        empty: Constant | None = None
        if variable.empty is not None and variable.empty != EXCLUDE:
            kind = "number" if function == "mean" else datatype or ""
            empty = typed_constant(variable.empty, kind)
            if not _empty_holds(variable.empty, function, datatype, order):
                self.refuse(
                    RefusalCode.INVALID_CONSTANT,
                    (*at, "empty"),
                    text('empty is "exclude", or a value of the aggregate: '),
                    text(_EXPECTED.get(kind, "typed") if order is None else "a listed value"),
                    alternatives=self.listed(list(order or ())),
                )
                return None
        chain = self._pooling(context, variable, descriptor, path, at)
        if chain is None:
            return None
        if function != "count":
            self._read_column(context, descriptor)
        return replace(
            base,
            kind="aggregate",
            via=(),
            function=function,
            rows=chain,
            depth=down_steps(path),
            lookup=_trailing(path),
            empty=empty,
            order=order,
        )

    def _rows(
        self,
        context: _Cohort,
        given: ViewVariable,
        base: ResolvedVariable,
        descriptor: ColumnDescriptor,
        path: Path,
    ) -> ResolvedVariable | None:
        """``count: "rows"``: the rows a numeric aggregate of the column would pool (§9.2, D378),
        its chain as ``_pooling`` gives it, each row's value read through the lookups after the
        last down step. A list column's items are no rows to pool (``INVALID_VALUE``, D382),
        offering what runs in its place (``_offered``): ``some`` or ``every``, or its memberships
        of each category, and beside ``bins``, which divide numbers, none, the message saying to
        leave them out; a column with one value per unit has its units for rows."""
        variable, at = given.variable, given.at
        if base.datatype == "list<category>":
            alternatives = self._offered(context, given, base, descriptor, path, each=True)
            each = any(isinstance(one, TextSegment) and one.text == _EACH for one in alternatives)
            self.refuse(
                RefusalCode.INVALID_VALUE,
                (*at, "count"),
                text("A list column's items are not rows that a step pools, so the view gives "),
                text("an aggregate (some or every)"),
                *(
                    [text(f", or asks for its memberships of each category ({_EACH})")]
                    if each
                    else []
                ),
                text(
                    ", without bins, which divide numbers: " if variable.bins is not None else ": "
                ),
                data(descriptor.id),
                alternatives=alternatives,
            )
            return None
        if not down_steps(path):
            self.refuse(
                RefusalCode.INVALID_VALUE,
                (*at, "count"),
                text("The column holds one value per unit, so its rows are its units: leave "),
                text("count out: "),
                data(descriptor.id),
            )
            return None
        chain = self._pooling(context, variable, descriptor, path, at)
        if chain is None:
            return None
        self._read_column(context, descriptor)
        return replace(
            base,
            kind="rows",
            via=(),
            rows=chain,
            depth=down_steps(path),
            lookup=_trailing(path),
        )

    def _memberships(
        self,
        context: _Cohort,
        variable: Variable,
        base: ResolvedVariable,
        descriptor: ColumnDescriptor,
        path: Path,
        at: Position,
        given: ViewVariable,
    ) -> ResolvedVariable | None:
        """``each: "category"``, the memberships of each category (§9.2, D380): the template of
        its categories' questions, the chain ``_question`` gives ``some`` over the path, its value
        leaf of no value (``Values(())``), a list's ``match`` ``any``, with the variable's
        ``lift``. ``ValueList`` requires a value, so the leaf is built here and ``_value``'s
        checks repeated: the datatype and row ids (``_variable``), the list's ``match`` and the
        fields read; the rules on what ``W_C`` mentions (``_chain``) and the caps apply. An
        analysis that reads one value per unit (``ViewVariable.independent``, D335) reads no
        memberships, and a column that is not categorical, or holds one value per unit, has
        none. Each refusal offers what runs in its place: leaving ``each`` out where the column
        holds one value per unit and the analysis reads it as it is (``ViewVariable.reads``),
        else the aggregates that run (``_offered``); where nothing runs, nothing is offered and
        the message says so."""
        at_each: Position = (*at, "each")
        datatype = base.datatype
        listed = datatype == "list<category>"
        downs = down_steps(path)
        single = not downs and not listed
        instead = (
            ([text("leave each out")] if self._reads(given, base) else [])
            if single
            else self._offered(context, given, base, descriptor, path)
        )
        advice = ("leave each out" if single else "give an aggregate") if instead else ""
        if given.independent:
            self.refuse(
                RefusalCode.INVALID_VALUE,
                at_each,
                text("This analysis reads one value per unit of each variable (§9.2, D335), not "),
                text("its memberships"),
                text(f": {advice}" if advice else ", and it reads no form of this column"),
                alternatives=instead,
            )
            return None
        if datatype not in _MEMBERSHIPS:
            self.refuse(
                RefusalCode.INVALID_VALUE,
                at_each,
                text("each asks about the categories of a category, boolean or list column; "),
                data(descriptor.id),
                text(f" is a {datatype} column"),
                text(f": {advice}" if advice else ", and this analysis reads no form of it"),
                alternatives=instead,
            )
            return None
        if single:
            self.refuse(
                RefusalCode.INVALID_VALUE,
                at_each,
                text("The column holds one value per unit, so each unit is in one category: "),
                text("leave each out: " if instead else "this analysis reads no form of it: "),
                data(descriptor.id),
                alternatives=instead,
            )
            return None
        self._read_column(context, descriptor)
        self._read_path(context, path)
        node = RValue(
            descriptor.id, Values(()), (), False, None, "any" if listed else None, frozenset({at})
        )
        if downs:
            quantifiers = [_quantifier("some")] * downs
            chained = self._chain(
                context,
                path,
                quantifiers,
                variable.lift or "strict",
                False,
                (node,),
                at,
                context.unit,
            )
            if chained is None:
                return None
            template: RClause = chained
        else:
            template = replace(node, via=path)
        top = self._within_caps(context, at, (template,))
        if top is None:
            return None
        return replace(
            base,
            kind="memberships",
            via=(),
            question=top[0],
            depth=downs,
            lookup=_trailing(path) if downs else path,
        )

    def _pooling(
        self,
        context: _Cohort,
        variable: Variable,
        descriptor: ColumnDescriptor,
        path: Path,
        at: Position,
    ) -> RExists | None:
        """The chain of questions whose rows an aggregate, or a count of rows, pools (§9.2): its
        last ``where`` the variable's conditions (resolved on the column's table, the trailing
        lookups prefixed, as an ``exists`` leaf's ``where`` is), within a cohort's caps, and every
        step able to close a unit (``_closable``)."""
        trailing = _trailing(path)
        served = context.served
        context.served = bool(trailing)
        try:
            where, failed = self._resolved(
                context, variable.where or [], (*at, "where"), descriptor.id.split(".", 1)[0], True
            )
        finally:
            context.served = served
        quantifiers = [_quantifier("some")] * down_steps(path)
        chain = self._chain(
            context,
            path,
            quantifiers,
            variable.lift or "strict",
            False,
            conjuncts(where),
            at,
            context.unit,
        )
        if failed or not isinstance(chain, RExists):
            return None
        depth = down_steps(path)
        chain = _last_unlifted(chain, depth)
        top = self._within_caps(context, at, (chain,))
        if top is None:
            return None
        chain = cast(RExists, top[0])
        if not self._closable(context, chain, depth, at):
            return None
        return chain

    def _not_aggregated(
        self,
        context: _Cohort,
        given: ViewVariable,
        base: ResolvedVariable,
        descriptor: ColumnDescriptor,
        path: Path,
        takes: str,
    ) -> None:
        """An aggregate the column does not take (§9.2), offering those that run in its place
        (``_offered``)."""
        function = cast(Aggregate, given.variable.aggregate)
        self.refuse(
            RefusalCode.AGGREGATE_NOT_ALLOWED,
            (*given.at, "aggregate"),
            text(f"{function} takes {takes}; "),
            data(descriptor.id),
            text(f" is a {descriptor.fields.datatype} column"),
            alternatives=self._offered(context, given, base, descriptor, path),
        )

    def _offered(
        self,
        context: _Cohort,
        given: ViewVariable,
        base: ResolvedVariable,
        descriptor: ColumnDescriptor,
        path: Path,
        *,
        rows: bool = False,
        each: bool = False,
    ) -> list[Segment]:
        """The forms a refusal of a multi-valued column's form offers in its place, each of
        which runs with the variable's other members (§9.2, D377, D380, D382). The aggregates:
        of those its column takes (``aggregates_taken``), not the one given; with no ``where``,
        those its path allows (``aggregates_over``); beside a ``where``, which ``some`` and
        ``every`` do not take, those that pool rows where they run with it (``_pooled``), their
        rows its conditions; beside an ``empty``, ``max``, ``min`` and ``mean`` alone, where it
        is a value of theirs (``_empty_holds``). Then, asked for, ``count: "rows"`` (``rows``,
        D378) and ``each: "category"`` (``each``, D382), in a descriptive analysis alone
        (``ViewVariable.independent``): the rows under no disclosure setting, which withholds
        them (``under_k``, D379), and the memberships under one too but where the descriptors
        bound the rows each unit reaches (``bounded_rows``, D383), which it withholds there: the
        rows of numbers, categories or booleans below the unit and below no step with scope
        columns, whose rows they pool as ``count`` does; the memberships of categories, booleans
        or a list, where the variable has none of the members they take none of (``where``,
        ``bins``, ``values``, ``empty``). Beside ``bins``, which divide numbers, only the forms
        whose values are numbers (``_divided``). Under a disclosure setting, of a column whose
        values name units (``names_units``, D484), only the forms that read none out
        (``reads_out``): ``count``, ``some`` and ``every``. Of those, the ones the view's
        analysis reads
        (``_reads``), each as it would resolve (``_as_offered``)."""
        variable = given.variable
        scopes = _scopes(context.release, path)
        over = aggregates_over(descriptor, scopes, bool(down_steps(path)) and bool(_trailing(path)))
        order = _ordered(descriptor)
        pooled: RExists | None = None
        if variable.where is not None and down_steps(path):
            pooled = self._pooled(context, variable, descriptor, path, given.at)
        datatype = base.datatype
        binned = variable.bins is not None
        under_k = context.dataset in self.under_k
        named = under_k and names_units(context.release, base.column)
        offered: list[Segment] = []
        for name in aggregates_taken(descriptor):
            if name == variable.aggregate or (binned and not _divided(name, datatype)):
                continue
            if named and name in ("max", "min", "mean"):
                continue
            if variable.where is None:
                if name not in over:
                    continue
            elif name not in _POOLED or pooled is None:
                continue
            if variable.empty is not None and (
                name not in ("max", "min", "mean")
                or not _empty_holds(variable.empty, name, base.datatype, order)
            ):
                continue
            if self._reads(given, _as_offered(base, descriptor, path, name, pooled)):
                offered.append(text(name))
        descriptive = not given.independent and not under_k
        if (
            rows
            and descriptive
            and down_steps(path)
            and not any(scopes)
            and datatype in ("category", "boolean", *_NUMERIC)
            and (not binned or _divided("rows", datatype))
            and self._reads(given, _as_offered(base, descriptor, path, "rows", pooled))
        ):
            offered.append(text(_ROWS))
        if (
            each
            and not given.independent
            and not (under_k and bounded_rows(context.release, path, datatype))
            and not named
            and datatype in _MEMBERSHIPS
            and (down_steps(path) or datatype == "list<category>")
            and all(
                member is None
                for member in (variable.where, variable.bins, variable.values, variable.empty)
            )
            and self._reads(given, _as_offered(base, descriptor, path, "each"))
        ):
            offered.append(text(_EACH))
        return offered

    def _reads(self, given: ViewVariable, variable: ResolvedVariable) -> bool:
        """Whether the view's analysis reads a variable in a form offered in place of another,
        by its phase-2 checks (``ViewVariable.reads``), against the view's endpoints as
        resolved."""
        return given.reads is None or given.reads(variable, self.ends)

    def _pooled(
        self,
        context: _Cohort,
        variable: Variable,
        descriptor: ColumnDescriptor,
        path: Path,
        at: Position,
    ) -> RExists | None:
        """The rows an aggregate that pools them reads over the variable's path with its
        ``where`` (``_pooling``: every step can close a unit), or ``None`` where it refuses them,
        asked of an aggregate offered in place of another: what it refuses is not the variable's
        refusal, and the expansions it counts are given back, since the variable is refused and
        reads none."""
        kept, values, failed = self.refusals, self.expansion_values, context.failed
        self.refusals = []
        try:
            chain = self._pooling(context, variable, descriptor, path, at)
            return None if self.refusals else chain
        finally:
            self.refusals, self.expansion_values, context.failed = kept, values, failed

    def _closable(self, context: _Cohort, chain: RExists, depth: int, at: Position) -> bool:
        """Whether every step of an aggregate's chain can close a unit: a step whose coverage has
        scope columns records its rows only for the listed values of them, so the last step's
        conditions restrict each to a finite set, in a top-level ``values`` conjunct on the row
        itself; an earlier step has no conditions of its own and cannot (§9.2)."""
        for index, node in enumerate(levels(chain, depth)):
            coverage = context.coverage[node.step.rel]
            last = index == depth - 1
            if coverage.scope_columns:
                admitted = _admitted_columns(node) if last else set[str]()
                open_columns = [c for c in coverage.scope_columns if c not in admitted]
                if open_columns:
                    self.refuse(
                        RefusalCode.OPEN_SCOPE,
                        (*at, "where") if last else (*at, "column"),
                        text("The coverage of "),
                        data(coverage.relationship),
                        text(" records rows only for the listed values of its scope columns, so "),
                        text("an aggregate over its rows restricts each to a finite set of "),
                        text("values in a top-level values conjunct of where, and only the last "),
                        text("step's can (§9.2): "),
                        *[data(column) for column in open_columns],
                    )
                    return False
        return True

    def _of_clauses(
        self,
        name: str,
        reference: str,
        release: Release,
        unit: str,
        written: Sequence[tuple[ClauseModel, Position]],
        top_at: Position,
    ) -> ResolvedCohort | None:
        graph = self.graphs.get(id(release))
        if graph is None:
            graph = self.graphs[id(release)] = Graph.of(release)
        context = _Cohort(name, reference, release, graph, unit)
        self._read(context, release.table(unit), unit, "/fields/primary_key")
        clauses: list[RClause] = []
        for clause, position in written:
            resolved = self._clause(context, clause, position, unit, False)
            if resolved is not None:
                clauses.append(resolved)
        if context.failed:
            return None
        top = self._within_caps(context, top_at, tuple(clauses))
        if top is None:
            return None
        # Every leaf of the cohort as written maps to the top-level clauses it became part of;
        # one that became none (a reference to an empty cohort) maps to no clause.
        leaves: dict[Position, list[int]] = {position: [] for position in context.written}
        for index, clause in enumerate(top):
            for position in clause.origin:
                leaves.setdefault(position, []).append(index)
        return ResolvedCohort(
            name,
            reference,
            release,
            unit,
            top,
            _interned(leaves),
            tuple(sorted(context.fields)),
            dict(sorted(context.coverage.items())),
            frozenset(context.packs),
            dict(context.summaries),
        )

    def _within_caps(
        self, context: _Cohort, at: Position, clauses: tuple[RClause, ...]
    ) -> tuple[RClause, ...] | None:
        """The top-level clauses of a cohort's canonical form, duplicates removed, or ``None``
        if it breaks the caps on depth and leaves (§7.1)."""
        members, depth, leaves = measure(clauses, context.deduplicated)
        if depth > MAX_CLAUSE_DEPTH:
            self.refuse(
                RefusalCode.LIMIT_EXCEEDED,
                at,
                text(f"The cohort's canonical form nests clauses {depth} deep, and at most "),
                text(f"{MAX_CLAUSE_DEPTH} may be; each down step of a path is a question of its "),
                text("own, whose where holds the rest of the path (§6.1)"),
                limit=Limit(name=CLAUSE_DEPTH, max=MAX_CLAUSE_DEPTH),
            )
        if leaves > MAX_LEAVES:
            self.refuse(
                RefusalCode.LIMIT_EXCEEDED,
                at,
                text(f"The cohort's canonical form has {leaves} leaves, and at most {MAX_LEAVES} "),
                text("may be, counting those inside every where and those of the cohorts it "),
                text("references; each down step of a path is a leaf of its own (§6.1)"),
                limit=Limit(name=LEAVES, max=MAX_LEAVES),
            )
        return members if depth <= MAX_CLAUSE_DEPTH and leaves <= MAX_LEAVES else None

    def _unit(self, release: Release, under_k: bool) -> str | None:
        """The document's unit, when ``release`` admits it (``Units``, D451): a known table with
        a declared key, no coverage table, and under a disclosure setting (``under_k``) none
        that withholds its statistics. A refusal lists the tables that may be the unit."""
        unit = self.document.unit
        if ":" in unit:
            self.refuse(
                RefusalCode.NOT_SUPPORTED,
                ("unit",),
                text("A concept as the unit is resolved from M6, with cross-dataset queries"),
            )
            return None
        units = release.units(under_k=under_k)
        bar = units.bar(unit)
        if bar is None:
            return unit
        code, reason = _UNIT_BARS[bar]
        self.refuse(
            code,
            ("unit",),
            reason,
            data(unit),
            alternatives=self.listed(sorted(units.allowed)),
        )
        return None

    # --- Fields read (§5.1) ------------------------------------------------------------------

    def _read(
        self,
        context: _Cohort,
        descriptor: Descriptor | None,
        descriptor_id: str,
        at: str,
        *,
        absent_counts: bool = False,
    ) -> None:
        """Record a field read. An absent field is recorded only where its absence changes the
        answer (``absent_counts``), as undeclared."""
        if descriptor is None:
            if absent_counts:
                context.fields.add(FieldRead(descriptor_id, at, "undeclared"))
            return
        entry = descriptor.curation.get(at)
        if entry is not None:
            context.fields.add(FieldRead(descriptor_id, at, entry.status))
        elif absent_counts:
            context.fields.add(FieldRead(descriptor_id, at, "undeclared"))

    def _read_column(self, context: _Cohort, descriptor: ColumnDescriptor) -> None:
        fields = descriptor.fields
        self._read(context, descriptor, descriptor.id, "/fields/datatype")
        if fields.datatype in _NUMERIC:
            # A numeric column without declared units raises UNCONFIRMED_SEMANTICS (§6.4).
            self._read(context, descriptor, descriptor.id, "/fields/units", absent_counts=True)
        if fields.permissible_values is not None:
            self._read(context, descriptor, descriptor.id, "/fields/permissible_values")
        if fields.missing_codes is not None:
            self._read(context, descriptor, descriptor.id, "/fields/missing_codes")
        # A declared assumption, of the column or under its derivation, is read (D450).
        for assumed in reached(descriptor, context.release.column):
            self._read(context, assumed, assumed.id, ASSUMED)

    def _read_path(self, context: _Cohort, path: Path) -> None:
        for step in path:
            relationship = context.release.relationship(step.rel)
            if relationship is not None:
                for at in ("/fields/child_columns", "/fields/parent_columns"):
                    self._read(context, relationship, relationship.id, at)

    # --- Clauses -----------------------------------------------------------------------------

    def _clause(
        self, context: _Cohort, clause: ClauseModel, at: Position, table: str, in_where: bool
    ) -> RClause | None:
        if isinstance(clause, AllClause):
            members = self._members(context, clause.all, (*at, "all"), table, in_where)
            return None if members is None else all_of(members) if members else RAll(())
        if isinstance(clause, AnyClause):
            members = self._members(context, clause.any, (*at, "any"), table, in_where)
            return None if members is None else any_of(members) if members else RAny(())
        if isinstance(clause, NotClause):
            member = self._clause(context, clause.not_, (*at, "not"), table, in_where)
            return None if member is None else not_of(member, frozenset())
        if isinstance(clause, KnownClause):
            member = self._clause(context, clause.known, (*at, "known"), table, in_where)
            return None if member is None else RKnown(member, member.origin)
        if isinstance(clause, UnknownClause):
            member = self._clause(context, clause.unknown, (*at, "unknown"), table, in_where)
            return None if member is None else RUnknown(member, member.origin)
        resolved: RClause | None
        context.written.add(at)
        if isinstance(clause, ValueLeaf):
            resolved = self._value(context, clause, at, table)
        elif isinstance(clause, ExistsLeaf):
            resolved = self._exists(context, clause, at, table)
        elif isinstance(clause, CoveredLeaf):
            resolved = self._covered(context, clause, at, table)
        elif isinstance(clause, IdsLeaf):
            resolved = self._ids(context, clause, at)
        elif isinstance(clause, CohortLeaf):
            resolved = self._inlined(context, clause, at)
        else:
            resolved = self._pack(context, clause, at, table, in_where)
        if resolved is None:
            context.failed = True
        return resolved

    def _members(
        self,
        context: _Cohort,
        clauses: Sequence[ClauseModel],
        at: Position,
        table: str,
        in_where: bool,
    ) -> list[RClause] | None:
        members, failed = self._resolved(context, clauses, at, table, in_where)
        return None if failed else members

    def _resolved(
        self,
        context: _Cohort,
        clauses: Sequence[ClauseModel],
        at: Position,
        table: str,
        in_where: bool,
    ) -> tuple[list[RClause], bool]:
        """The members that resolved, and whether any was refused."""
        members: list[RClause] = []
        failed = False
        for index, clause in enumerate(clauses):
            resolved = self._clause(context, clause, (*at, index), table, in_where)
            if resolved is None:
                failed = True
            else:
                members.append(resolved)
        return members, failed

    # --- Pack leaves (§7.3, D285) --------------------------------------------------------

    def _pack(
        self, context: _Cohort, clause: PackLeaf, at: Position, table: str, in_where: bool
    ) -> RClause | None:
        """A pack leaf, expanded by its pack's compiler and resolved where it is written."""
        kind = clause.kind
        pack_id = kind.partition(".")[0]
        if pack_id in self.unavailable:
            return None  # refused at the document's packs
        registry = self.registry
        compiler: Hook[LeafKind] | None = None
        summarising: Hook[LeafKind] | None = None
        if registry is not None:
            try:
                compiler = registry.leaf_kind(kind)
                summarising = registry.leaf_summary(kind)
            except UnknownPack:
                compiler = summarising = None
        if registry is None or compiler is None or summarising is None:
            self.refuse(
                RefusalCode.UNKNOWN_KIND,
                (*at, "kind"),
                text("No installed pack has the leaf kind "),
                data(kind),
                alternatives=self.listed([] if registry is None else registry.leaf_kinds()),
            )
            return None
        leaf = cast(JsonValue, clause.model_dump(mode="json"))
        key = canonical(leaf)
        if not self._schema_holds(registry, kind, leaf, key, at):
            return None
        version = registry.manifest(pack_id).version
        compiled = self._expansion(key, context.release, pack_id, version, compiler, at)
        summary = self._summary(key, summarising, at)
        if compiled is None or summary is None:
            return None
        expanded, written = compiled
        values = _count_values(written)
        if values > self.expansion_values:
            self.refuse(
                RefusalCode.LIMIT_EXCEEDED,
                at,
                text("The expansions of the document's pack leaves hold more than "),
                text(f"{MAX_VALUES} JSON values together, the most a document may"),
                limit=Limit(name=EXPANSION_VALUES, max=MAX_VALUES),
            )
            return None
        self.expansion_values -= values
        written_before = set(context.written)
        outer, self.expanding = self.expanding, (at, kind)
        try:
            members, failed = self._resolved(context, expanded, (*at, _EXPANSION), table, in_where)
        finally:
            self.expanding = outer
            context.written = written_before
        if failed:
            return None
        context.packs.add(pack_id)
        context.summaries[at] = summary
        origin = frozenset({at})
        marked = [_remarked(member, origin) for member in members]
        if not marked:
            return RAll((), origin)
        return all_of(marked) if len(marked) > 1 else marked[0]

    def _schema_holds(
        self, registry: PackRegistry, kind: str, leaf: JsonValue, key: bytes, at: Position
    ) -> bool:
        """Whether the leaf, ``kind`` included, satisfies its kind's schema as registered. The
        document's pack leaves share one budget of steps; a leaf is checked once however often
        it is written."""
        failures = self.checked.get(key)
        if failures is None:
            if self.leaf_budget is None:
                self.leaf_budget = StepBudget(self._leaf_steps())
            found = registry.leaf_checker(kind).failures(leaf, budget=self.leaf_budget)
            failures = [(failure.path, failure.keyword) for failure in found]
            self.checked[key] = failures
        for path, keyword in failures:
            if keyword == OUT_OF_STEPS:
                self.refuse(
                    RefusalCode.LIMIT_EXCEEDED,
                    at,
                    text("Checking the document's pack leaves against their kinds' schemas "),
                    text("takes more steps than it may; write fewer or smaller pack leaves"),
                    limit=Limit(name=PACK_LEAF_STEPS, max=self._leaf_steps()),
                )
            elif keyword == UNEVALUABLE:
                self.refuse(
                    RefusalCode.INVALID_VALUE,
                    at,
                    text("The schema of leaf kind "),
                    data(kind),
                    text(" cannot evaluate this leaf"),
                )
            else:
                self.refuse(
                    RefusalCode.INVALID_VALUE,
                    (*at, *path),
                    text("The leaf does not satisfy the schema of its kind, "),
                    data(kind),
                    text(": its keyword "),
                    data(keyword),
                    text(" fails here"),
                )
        return not failures

    def _leaf_steps(self) -> int:
        """The steps the document's pack leaves may take together: ``STEPS_BASE`` and
        ``STEPS_PER_VALUE`` per JSON value of every pack leaf, its cohorts', its views'
        predicates' and its variables' ``where`` alike, at most ``WRITE_STEPS_MAX``."""
        if self.leaf_steps is None:
            values = 0
            written = [clause for cohort in self.document.cohorts.values() for clause in cohort.all]
            for clause, _, _ in walk([*written, *self.view_clauses], []):
                if isinstance(clause, PackLeaf):
                    values += _count_values(cast(JsonValue, clause.model_dump(mode="json")))
            self.leaf_steps = min(WRITE_STEPS_MAX, STEPS_BASE + STEPS_PER_VALUE * values)
        return self.leaf_steps

    def _expansion(
        self,
        key: bytes,
        release: Release,
        pack: str,
        version: str,
        compiler: Hook[LeafKind],
        at: Position,
    ) -> tuple[list[ClauseModel], JsonValue] | None:
        """The leaf's expansion in a release, checked: core clauses with no pack, ``ids`` or
        ``cohort`` leaf at any depth, as a document holds them, read back from their JSON
        (``copiers.expansion``). The compiler runs once per distinct leaf and release, through
        its handle's guard (D403), on a leaf of its own built from the leaf's JSON and a view of
        its own (``PackView``), so that what it does to either reaches no other reader, and no
        leaf's expansion depends on what another's compiler did; its refusals (a ``Refused``
        itself, in the pack's own codes) are placed at the leaf, their paths below it, and
        anything else it raises but a passed type (a ``RecursionError`` included) is
        ``PACK_FAILED`` (D285)."""
        cache = (key, release.manifest)
        if cache in self.compiled:
            found = self.compiled[cache]
            if found is None:
                self._refuse_again(cache, at)
            return found
        leaf = PackLeaf.model_validate_json(key)
        view = PackView.of(release)
        try:
            given = compiler.call(lambda h: expansion(h.compile, leaf, view, version, pack=pack))
        except PackFailed:
            self.compiled[cache] = None
            self.raised.add(cache)
            self._refuse_again(cache, at)
            return None
        if isinstance(given, CompilerRefused | NoExpansion):
            self.compiled[cache] = None
            self.refused_by_pack[cache] = (
                list(given.refusals) if isinstance(given, CompilerRefused) else []
            )
            self._refuse_again(cache, at)
            return None
        checked = (list(given.clauses), given.written)
        self.compiled[cache] = checked
        return checked

    def _refuse_again(self, cache: tuple[bytes, str], at: Position) -> None:
        """Place a failed compile's refusals at a leaf: the compiler's, below the leaf, or one
        saying the pack gave what is no expansion."""
        if cache in self.raised:
            self.refuse(
                RefusalCode.PACK_FAILED, at, text("The pack's compiler of this leaf failed")
            )
            return
        refusals = self.refused_by_pack.get(cache, [])
        if not refusals:
            self.refuse(
                RefusalCode.PACK_FAILED,
                at,
                text("The pack's compiler of this leaf gave what is no expansion: core clauses, "),
                text("valid as a document's, with no pack, ids or cohort leaf"),
            )
            return
        for refusal in refusals:
            below = _tokens(refusal.path or "")
            self.refuse(
                refusal.code,
                (*at, *below),
                *refusal.message,
                alternatives=refusal.alternatives,
                limit=refusal.limit,
            )

    def _summary(
        self, key: bytes, summarising: Hook[LeafKind], at: Position
    ) -> tuple[Segment, ...] | None:
        """The pack's summary of the leaf as written, from a leaf of its own, through its
        handle's guard: at most ``MAX_SUMMARY_SEGMENTS`` segments of at most ``MAX_TEXT``
        characters together (``copiers.segments``), kept outside every hash (§7.3); anything
        else, or an exception, is ``PACK_FAILED`` (D285, D403)."""
        if key not in self.summarised:
            leaf = PackLeaf.model_validate_json(key)
            found: tuple[Segment, ...] | None
            try:
                found = summarising.call(lambda h: segments(h.summary, leaf))
            except PackFailed:
                found = None
            self.summarised[key] = found
        summary = self.summarised[key]
        if summary is None:
            self.refuse(
                RefusalCode.PACK_FAILED,
                at,
                text("The pack's summary of this leaf is not a list of at most "),
                text(f"{MAX_SUMMARY_SEGMENTS} segments"),
            )
        return summary

    def _inlined(self, context: _Cohort, clause: CohortLeaf, at: Position) -> RClause | None:
        """The referenced cohort's canonical form, inlined (§7.6, step 3): each of its top-level
        clauses has the reference as written as its origin, not the referenced cohort's leaves."""
        other = self.resolved.get(clause.cohort)
        if other is None:
            return None  # its own refusals, or the document checks', say why
        context.fields.update(other.fields)
        context.coverage.update(other.coverage)
        context.packs.update(other.packs)
        # The cohort leaf is a leaf as written: it maps to every clause its expansion joins, and
        # an empty cohort, an empty all (TRUE), maps to where it is inlined.
        origin = frozenset({at})
        marked = tuple(replace(clause, origin=origin) for clause in other.clauses)
        return marked[0] if len(marked) == 1 else RAll(marked, origin)

    # --- Tables and paths --------------------------------------------------------------------

    def _graph_tables(self, context: _Cohort) -> list[str]:
        return sorted(context.graph.nodes)

    def _table(self, context: _Cohort, name: str, at: Position) -> str | None:
        """A table of the table graph, or refused at ``at``."""
        if ":" in name:
            self.refuse(
                RefusalCode.NOT_SUPPORTED,
                at,
                text("Concept references are resolved from M6: "),
                data(name),
            )
            return None
        release = context.release
        if release.table(name) is None:
            self.refuse(
                RefusalCode.UNKNOWN_TABLE,
                at,
                text("The release has no table "),
                data(name),
                alternatives=self.listed(self._graph_tables(context)),
            )
            return None
        if name not in context.graph.nodes:
            self.refuse(
                RefusalCode.NO_PATH,
                at,
                text("A coverage table is not in the table graph, so no path reaches it: "),
                data(name),
            )
            return None
        return name

    def _steps_from(self, context: _Cohort, table: str) -> list[Segment]:
        """The steps that leave a table, as alternatives."""
        graph = context.graph
        steps = [
            Step(rel, direction)
            for rel in graph.edges
            for direction in ("up", "down")
            if graph.target(table, Step(rel, direction)) is not None
        ]
        return self.listed([render((step,)) for step in sorted(steps)])

    def _path(
        self,
        context: _Cohort,
        via: Sequence[DocStep] | Mapping[str, object] | None,
        at: Position,
        start: str,
        target: str,
        member: str,
    ) -> Path | None:
        """The path from ``start`` to ``target``: ``via`` checked step by step, or the one
        implicit path, refused at ``member`` (§6.1)."""
        if isinstance(via, Mapping):
            self.refuse(
                RefusalCode.NOT_SUPPORTED,
                (*at, "via"),
                text("A via by dataset is for cross-dataset cohorts, resolved from M6"),
            )
            return None
        graph = context.graph
        if via is not None:
            steps: list[Step] = []
            current = start
            for index, given in enumerate(via):
                rel = given.rel
                step = Step(rel, given.dir)
                if context.release.relationship(rel) is None or rel not in graph.edges:
                    self.refuse(
                        RefusalCode.UNKNOWN_RELATIONSHIP,
                        (*at, "via", index, "rel"),
                        text("The release has no relationship "),
                        data(rel),
                        alternatives=self._steps_from(context, current),
                    )
                    return None
                reached = graph.target(current, step)
                if reached is None:
                    self.refuse(
                        RefusalCode.INVALID_PATH,
                        (*at, "via", index),
                        text("This step does not leave table "),
                        data(current),
                        text(", where the path is; the steps that do are listed"),
                        alternatives=self._steps_from(context, current),
                    )
                    return None
                steps.append(step)
                current = reached
            if current != target:
                self.refuse(
                    RefusalCode.INVALID_PATH,
                    (*at, "via"),
                    text("The path ends at table "),
                    data(current),
                    text(", not at "),
                    data(target),
                )
                return None
            return tuple(steps)
        search = graph.paths(start, target, limit=_LISTED + 1)
        if search.exhausted and len(search.paths) < 2:
            self.refuse(
                RefusalCode.LIMIT_EXCEEDED,
                (*at, member),
                text("The search for a path from "),
                data(start),
                text(" to "),
                data(target),
                text(" took too many steps; give the path as via"),
                limit=Limit(name=PATH_SEARCH, max=PATH_SEARCH_STEPS),
            )
            return None
        if search.too_long:
            self.refuse(
                RefusalCode.LIMIT_EXCEEDED,
                (*at, member),
                text("Every path from table "),
                data(start),
                text(" to "),
                data(target),
                text(f" that visits no table twice has more than {MAX_PATH_STEPS} steps, the "),
                text("most a path may have"),
                limit=Limit(name=PATH_STEPS, max=MAX_PATH_STEPS),
            )
            return None
        if not search.paths:
            self.refuse(
                RefusalCode.NO_PATH,
                (*at, member),
                text("No path of relationships leads from table "),
                data(start),
                text(" to "),
                data(target),
            )
            return None
        if len(search.paths) > 1:
            # The search stops after one path more than it lists.
            listing: list[Segment] = [data(render(path)) for path in search.paths[:_LISTED]]
            if len(search.paths) > _LISTED:
                listing.append(text("and more"))
            elif search.exhausted:
                listing.append(text("and perhaps more, which the search stopped before finding"))
            self.refuse(
                RefusalCode.AMBIGUOUS_PATH,
                (*at, member),
                text("Several paths lead from table "),
                data(start),
                text(" to "),
                data(target),
                text("; name one with via"),
                alternatives=listing,
            )
            return None
        return next(iter(search.paths))

    # --- Quantifiers (§7.2) -----------------------------------------------------------------

    def _quantifiers(
        self,
        leaf: ValueLeaf | ExistsLeaf,
        at: Position,
        path: Path,
        min_count: int | None,
    ) -> list[tuple[Quantifier, int | None]] | None:
        count = down_steps(path)
        given = leaf.quantifier
        if given is None:
            quantifiers = [_quantifier("some")] * count
        elif isinstance(given, list):
            if len(given) != count:
                steps = "1 down step" if count == 1 else f"{count} down steps"
                entries = "1 entry" if count == 1 else f"{count} entries"
                self.refuse(
                    RefusalCode.QUANTIFIER_MISMATCH,
                    (*at, "quantifier"),
                    text(f"The resolved path has {steps}, so a quantifier list has {entries}, "),
                    text(f"not {len(given)}; the path is "),
                    data(render(path)),
                )
                return None
            quantifiers = [_quantifier(item) for item in given]
        else:
            quantifiers = [_quantifier(given)] * count
        if min_count is not None and quantifiers:
            quantifiers[-1] = ("some", min_count)
        return quantifiers

    # --- Leaves --------------------------------------------------------------------------------

    def _value(self, context: _Cohort, leaf: ValueLeaf, at: Position, table: str) -> RClause | None:
        if ":" in leaf.column:
            self.refuse(
                RefusalCode.NOT_SUPPORTED,
                (*at, "column"),
                text("Concept references are resolved from M6: "),
                data(leaf.column),
            )
            return None
        name, column = leaf.column.split(".", 1)
        target = self._table(context, name, (*at, "column"))
        if target is None:
            return None
        release = context.release
        descriptor = release.column(target, column)
        if descriptor is None:
            self.refuse(
                RefusalCode.UNKNOWN_COLUMN,
                (*at, "column"),
                text("Table "),
                data(target),
                text(" has no column "),
                data(column),
                alternatives=self.listed(list(release.columns(target))),
            )
            return None
        path = self._path(context, leaf.via, at, table, target, "column")
        if context.curated and path is not None and down_steps(path):
            self.refuse(
                RefusalCode.NOT_SUPPORTED,
                (*at, "via") if leaf.via is not None else (*at, "column"),
                text("This path goes down to rows below the parent table, which asks a "),
                text("question; in v1 a parent scope holds value predicates on the parent row "),
                text("or rows it looks up (D207)"),
            )
            return None
        datatype = descriptor.fields.datatype
        if datatype is None:
            self.refuse(
                RefusalCode.UNDECLARED_DATATYPE,
                (*at, "column"),
                text("The column's datatype is undeclared, so its constants cannot be typed: "),
                data(descriptor.id),
            )
            return None
        ok = path is not None
        if (
            not context.curated
            and self._identifier(context, descriptor)
            and not self._row_ids(context)
        ):
            self.refuse(
                RefusalCode.ROW_IDS_NOT_ALLOWED,
                (*at, "column"),
                text("The dataset does not allow row ids, so predicates on identifier columns "),
                text("are refused (§8.4): "),
                data(descriptor.id),
            )
            ok = False
        typed = self._predicate(context, leaf, at, descriptor)
        units_ok, units = self._units(leaf, at, descriptor)
        match_ok, match = self._match(leaf, at, descriptor)
        if not (ok and units_ok and match_ok) or path is None or typed is None:
            return None
        predicate, negate = typed
        self._read_column(context, descriptor)
        self._read_path(context, path)
        node = RValue(descriptor.id, predicate, (), negate, units, match, frozenset({at}))
        quantifiers = self._quantifiers(leaf, at, path, None)
        if quantifiers is None:
            return None
        if not quantifiers:
            return replace(node, via=path)
        return self._chain(
            context, path, quantifiers, leaf.lift or "strict", False, (node,), at, table
        )

    def _identifier(self, context: _Cohort, descriptor: ColumnDescriptor) -> bool:
        return identifying(context.release, descriptor)

    def _row_ids(self, context: _Cohort) -> bool:
        return _row_ids(context.release)

    def _constant(
        self, value: object, descriptor: ColumnDescriptor, at: Position
    ) -> Constant | None:
        """A constant typed against a column, and within its permissible values (§6.4)."""
        datatype = descriptor.fields.datatype or ""
        typed = typed_constant(value, datatype)
        if typed is None:
            self.refuse(
                RefusalCode.INVALID_CONSTANT,
                at,
                text(f"Constants of {datatype} columns are {_EXPECTED.get(datatype, 'typed')}; "),
                text("the column is "),
                data(descriptor.id),
            )
            return None
        allowed = descriptor.fields.permissible_values
        if allowed is not None and datatype in ("category", "list<category>"):
            names = [entry.value for entry in allowed.values]
            if typed not in names:
                self.refuse(
                    RefusalCode.NOT_PERMISSIBLE,
                    at,
                    text("Not a permissible value of "),
                    data(descriptor.id),
                    text(": "),
                    data(str(typed)),
                    alternatives=self.listed(names),
                )
                return None
        return typed

    def _orderable(self, descriptor: ColumnDescriptor) -> bool:
        datatype = descriptor.fields.datatype
        if datatype in _ORDERED:
            return True
        allowed = descriptor.fields.permissible_values
        return (
            datatype in ("category", "list<category>") and allowed is not None and allowed.ordered
        )

    def _predicate(
        self, context: _Cohort, leaf: ValueLeaf, at: Position, descriptor: ColumnDescriptor
    ) -> tuple[Predicate, bool] | None:
        """The predicate as ``values`` or a range, with ``negate`` (§7.6, step 4)."""
        negate = leaf.negate
        if leaf.values is not None:
            typed = [
                self._constant(value, descriptor, (*at, "values", index))
                for index, value in enumerate(leaf.values)
            ]
            if any(value is None for value in typed):
                return None
            return Values(tuple(cast(list[Constant], typed))), negate
        if leaf.range is not None:
            if not self._orderable(descriptor):
                self._no_range(descriptor, (*at, "range"))
                return None
            bounds: dict[str, Constant | None] = {}
            failed = False
            for name in ("gt", "gte", "lt", "lte"):
                bound = getattr(leaf.range, name)
                if bound is None:
                    continue
                typed_bound = self._constant(bound, descriptor, (*at, "range", name))
                failed = failed or typed_bound is None
                bounds[name] = typed_bound
            return None if failed else (Bounds(**bounds), negate)
        op, value = leaf.op, leaf.value
        if op in ("=", "!="):
            typed_value = self._constant(value, descriptor, (*at, "value"))
            if typed_value is None:
                return None
            return Values((typed_value,)), negate != (op == "!=")
        if not self._orderable(descriptor):
            self._no_range(descriptor, (*at, "op"))
            return None
        typed_value = self._constant(value, descriptor, (*at, "value"))
        if typed_value is None:
            return None
        name = {">": "gt", ">=": "gte", "<": "lt", "<=": "lte"}[cast(str, op)]
        return Bounds(**{name: typed_value}), negate

    def _no_range(self, descriptor: ColumnDescriptor, at: Position) -> None:
        self.refuse(
            RefusalCode.RANGE_NOT_ALLOWED,
            at,
            text(
                "Ranges apply to numbers, dates, datetimes, time offsets and ordered categories; "
            ),
            text("not to "),
            data(descriptor.id),
            text(f", a {descriptor.fields.datatype} column"),
        )

    def _units(
        self, leaf: ValueLeaf, at: Position, descriptor: ColumnDescriptor
    ) -> tuple[bool, str | None]:
        """Whether the units are accepted, and the predicate's units: given, or the column's
        (§6.4)."""
        numeric = descriptor.fields.datatype in _NUMERIC
        column_units = descriptor.fields.units
        if leaf.units is None:
            return True, column_units if numeric else None
        if not numeric:
            self.refuse(
                RefusalCode.MEMBER_NOT_APPLICABLE,
                (*at, "units"),
                text("units apply to number, integer and time_offset columns; "),
                data(descriptor.id),
                text(f" is a {descriptor.fields.datatype} column"),
            )
            return False, None
        if column_units is None:
            self.refuse(
                RefusalCode.UNITS_UNCONVERTIBLE,
                (*at, "units"),
                text("The column's units are undeclared, so no conversion exists from "),
                data(leaf.units),
                text(": "),
                data(descriptor.id),
            )
            return False, None
        if not convertible(leaf.units, column_units):
            self.refuse(
                RefusalCode.UNITS_UNCONVERTIBLE,
                (*at, "units"),
                text("No conversion from "),
                data(leaf.units),
                text(" to the column's units, "),
                data(column_units),
            )
            return False, None
        return True, leaf.units

    def _match(
        self, leaf: ValueLeaf, at: Position, descriptor: ColumnDescriptor
    ) -> tuple[bool, Literal["any", "all"] | None]:
        """Whether ``match`` is accepted, and its value: for list columns only (§6.4)."""
        if descriptor.fields.datatype == "list<category>":
            return True, leaf.match or "any"
        if leaf.match is not None:
            self.refuse(
                RefusalCode.MEMBER_NOT_APPLICABLE,
                (*at, "match"),
                text("match applies to list columns; "),
                data(descriptor.id),
                text(" holds one value per row"),
            )
            return False, None
        return True, None

    def _exists(
        self, context: _Cohort, leaf: ExistsLeaf, at: Position, table: str
    ) -> RClause | None:
        target = self._table(context, leaf.table, (*at, "table"))
        if target is None:
            return None
        path = self._path(context, leaf.via, at, table, target, "table")
        if path is None:
            return None
        where_at: Position = (*at, "where")
        written = (*at, "via") if leaf.via is not None else (*at, "table")
        if not path:
            self.refuse(
                RefusalCode.INVALID_PATH,
                written,
                text("An existence question goes down at least one step; the table is the one "),
                text("the question is asked from, "),
                data(table),
            )
            return None
        if not down_steps(path):
            self.refuse(
                RefusalCode.INVALID_PATH,
                written,
                text(
                    "An existence question goes down at least one step; this path only looks up: "
                ),
                data(render(path)),
            )
            return None
        trailing = _trailing(path)
        if trailing and not leaf.where:
            self.refuse(
                RefusalCode.INVALID_PATH,
                written,
                text("A path that ends with an up step needs a where, which those lookups serve"),
            )
            return None
        quantifiers = self._quantifiers(leaf, at, path, leaf.min_count)
        if quantifiers is None:
            return None
        first = next(index for index, step in enumerate(path) if step.dir == "down")
        if leaf.exclude_self and context.graph.follow(table, path)[first] != table:
            self.refuse(
                RefusalCode.EXCLUDE_SELF_NOT_ALLOWED,
                (*at, "exclude_self"),
                text("exclude_self leaves out the row the path started from, so the first down "),
                text("step enters that row's table, "),
                data(table),
            )
            return None
        if leaf.exclude_self and context.served:
            # Step 5 would start the question at the row before the lookups (D211).
            self.refuse(
                RefusalCode.EXCLUDE_SELF_NOT_ALLOWED,
                (*at, "exclude_self"),
                text("exclude_self is not allowed in a where that a path's trailing lookups "),
                text("serve: canonicalisation asks the question from the row before the "),
                text("lookups, so it would leave out another row. Ask the outer question "),
                text("without the lookups, and look up in this question's via"),
            )
            return None
        served = context.served
        context.served = bool(trailing)
        try:
            where, failed = self._resolved(context, leaf.where or [], where_at, target, True)
        finally:
            context.served = served
        lift = leaf.lift or "strict"
        chained = self._chain(
            context, path, quantifiers, lift, leaf.exclude_self, conjuncts(where), at, table
        )
        # With a member refused, the others are still checked against the coverage.
        return None if failed else chained

    def _chain(
        self,
        context: _Cohort,
        path: Path,
        quantifiers: Sequence[tuple[Quantifier, int | None]],
        lift: Lift,
        exclude_self: bool,
        where: tuple[RClause, ...],
        at: Position,
        table: str,
    ) -> RClause | None:
        """A chain of single-step ``exists`` for a path, the last one's ``where`` holding
        ``where`` with the trailing lookups prefixed (§7.6, step 5)."""
        segments: list[tuple[Path, Step]] = []
        ups: list[Step] = []
        for step in path:
            if step.dir == "up":
                ups.append(step)
            else:
                segments.append((tuple(ups), step))
                ups = []
        reached = context.graph.follow(table, path)
        children = [
            cast(str, table_reached)
            for step, table_reached in zip(path, reached, strict=True)
            if step.dir == "down"
        ]
        node: RClause | None = None
        clauses = prefixed(tuple(ups), where)
        origin = frozenset({at}) | origin_of(where)
        for index in range(len(segments) - 1, -1, -1):
            before, down = segments[index]
            quantifier, count = quantifiers[index]
            inner = clauses if node is None else (node,)
            question = RExists(
                table=children[index],
                via=(*before, down),
                quantifier=quantifier,
                where=inner,
                min_count=count if quantifier == "some" else None,
                lift=lift if intermediate(inner) else None,
                exclude_self=exclude_self and index == 0,
                origin=origin,
            )
            coverage = self._coverage(context, down.rel, at)
            if coverage is None or not self._mentions(context, question, coverage):
                return None
            node = question
        self._read_path(context, path)
        return node

    def _covered(
        self, context: _Cohort, leaf: CoveredLeaf, at: Position, table: str
    ) -> RClause | None:
        target = self._table(context, leaf.table, (*at, "table"))
        if target is None:
            return None
        path = self._path(context, leaf.via, at, table, target, "table")
        if path is None:
            return None
        if not path or path[-1].dir != "down":
            self.refuse(
                RefusalCode.INVALID_PATH,
                (*at, "via") if leaf.via is not None else (*at, "table"),
                text("covered asks about a down step, so its path ends with one: "),
                data(render(path)),
            )
            return None
        coverages: list[Coverage] = []
        for step in path:
            if step.dir == "down":
                coverage = self._coverage(context, step.rel, at)
                if coverage is None:
                    return None
                coverages.append(coverage)
        last = coverages[-1]
        scope: list[tuple[str, tuple[Constant, ...]]] | None = None
        if leaf.scope is not None:
            scope = []
            failed = False
            for column, values in leaf.scope.items():
                if column not in last.scope_columns:
                    self.refuse(
                        RefusalCode.UNKNOWN_SCOPE_COLUMN,
                        (*at, "scope", column),
                        text("Not a scope column of the coverage of "),
                        data(last.relationship),
                        text(": "),
                        data(column),
                        alternatives=self.listed(list(last.scope_columns)),
                    )
                    failed = True
                    continue
                descriptor = context.release.column(target, column)
                if descriptor is None or descriptor.fields.datatype is None:
                    self.refuse(
                        RefusalCode.UNDECLARED_DATATYPE,
                        (*at, "scope", column),
                        text("The scope column's datatype is undeclared: "),
                        data(f"{target}.{column}"),
                    )
                    failed = True
                    continue
                self._read_column(context, descriptor)
                typed = [
                    self._constant(value, descriptor, (*at, "scope", column, index))
                    for index, value in enumerate(values)
                ]
                if any(value is None for value in typed):
                    failed = True
                    continue
                scope.append((column, tuple(cast(list[Constant], typed))))
            if failed:
                return None
        self._read_path(context, path)
        lift = (leaf.lift or "strict") if down_steps(path) > 1 else None
        return RCovered(
            target, path, None if scope is None else tuple(scope), lift, frozenset({at})
        )

    def _ids(self, context: _Cohort, leaf: IdsLeaf, at: Position) -> RClause | None:
        release = context.release
        if not self._row_ids(context):
            self.refuse(
                RefusalCode.ROW_IDS_NOT_ALLOWED,
                at,
                text("The dataset does not allow row ids, so ids leaves are refused (§8.4)"),
            )
            return None
        columns = release.primary_key(context.unit) or ()
        descriptors = [release.column(context.unit, column) for column in columns]
        undeclared = [
            f"{context.unit}.{column}"
            for column, descriptor in zip(columns, descriptors, strict=True)
            if descriptor is None or descriptor.fields.datatype is None
        ]
        if undeclared:
            self.refuse(
                RefusalCode.UNDECLARED_DATATYPE,
                (*at, "ids"),
                text("The datatype of the unit's key is undeclared, so its keys cannot be typed: "),
                *[data(name) for name in undeclared],
            )
            return None
        for descriptor in descriptors:
            assert descriptor is not None
            self._read_column(context, descriptor)
        datatypes = [
            cast(str, descriptor.fields.datatype) for descriptor in descriptors if descriptor
        ]
        keys: list[tuple[str, tuple[Constant, ...]]] = []
        failed = False
        for index, member in enumerate(leaf.ids):
            member_at: Position = (*at, "ids", index)
            if isinstance(member, UnitKey):
                dataset, given = member.dataset, list(member.key)
                typed: list[Constant | None] = (
                    [
                        typed_constant(part, datatype)
                        for part, datatype in zip(given, datatypes, strict=True)
                    ]
                    if len(given) == len(columns)
                    else []
                )
            else:
                dataset, _, key = member.partition(":")
                if len(columns) != 1:
                    self.refuse(
                        RefusalCode.INVALID_KEY,
                        member_at,
                        text("The text form is for single-column keys; the unit's key has "),
                        text(f'{len(columns)} columns, so give {{"dataset", "key": [...]}}'),
                        alternatives=[data(column) for column in columns],
                    )
                    failed = True
                    continue
                typed = [_key_constant(key, datatypes[0])]
            if dataset != release.dataset:
                self.refuse(
                    RefusalCode.UNKNOWN_DATASET,
                    member_at,
                    text("A unit key of this cohort is in dataset "),
                    data(release.dataset),
                    text(", not "),
                    data(dataset),
                )
                failed = True
                continue
            if len(typed) != len(columns) or any(part is None for part in typed):
                self.refuse(
                    RefusalCode.INVALID_KEY,
                    member_at,
                    text("A unit key has one value of its column's type per key column, in key "),
                    text("order"),
                    alternatives=[data(column) for column in columns],
                )
                failed = True
                continue
            keys.append((release.manifest, tuple(cast(list[Constant], typed))))
        if failed:
            return None
        return RIds(tuple(keys), frozenset({at}))

    # --- Coverage (§5.6, §6.5) ---------------------------------------------------------------

    def _coverage(self, context: _Cohort, relationship: str, at: Position) -> Coverage | None:
        found = context.coverage.get(relationship)
        if found is not None:
            return found
        release = context.release
        link = release.relationship(relationship)
        assert link is not None, "a path's steps are the release's relationships"
        descriptor = release.coverage(relationship)
        coverage_id = "cov:" + relationship.removeprefix("rel:")
        parents = None if descriptor is None else descriptor.fields.parents
        # A proposed parents is reported through COVERAGE_PROPOSED only (§5.1).
        self._read(context, descriptor, coverage_id, "/fields/parents", absent_counts=True)
        status = None
        if descriptor is not None and "/fields/parents" in descriptor.curation:
            status = descriptor.curation["/fields/parents"].status
        form: Literal["undeclared", "all", "direct", "grouped"] = "undeclared"
        if parents == "all":
            form = "all"
        elif isinstance(parents, DirectCoverage):
            form = "direct"
        elif isinstance(parents, GroupedCoverage):
            form = "grouped"
        record_filter: tuple[tuple[str, frozenset[str]], ...] = ()
        parent_scope: RClause | None = None
        if descriptor is not None:
            filters = descriptor.fields.record_filter
            if filters is not None:
                self._read(context, descriptor, coverage_id, "/fields/record_filter")
                for column in sorted(filters):
                    filtered = release.column(link.fields.child_table, column)
                    if filtered is not None:
                        self._read_column(context, filtered)
                record_filter = tuple(
                    (column, frozenset(values)) for column, values in sorted(filters.items())
                )
            if descriptor.fields.parent_scope is not None:
                self._read(context, descriptor, coverage_id, "/fields/parent_scope")
                parent_scope = self._parent_scope(context, descriptor, link.fields.parent_table, at)
                if parent_scope is None:
                    return None
        coverage = Coverage(
            relationship,
            link.fields.parent_table,
            link.fields.child_table,
            form,
            status == "proposed",
            parent_scope,
            record_filter,
            _scope_columns(release, relationship),
            descriptor,
        )
        context.coverage[relationship] = coverage
        return coverage

    def _parent_scope(
        self, context: _Cohort, descriptor: CoverageDescriptor, table: str, at: Position
    ) -> RClause | None:
        """A coverage's parent scope, resolved on the parent table; its first problem is
        reported at the leaf that asks about the relationship."""
        resolved, refusals, fields = self.scope_of(context, descriptor, table)
        if refusals:
            cause = refusals[0]
            self.refuse(
                cause.code if isinstance(cause.code, RefusalCode) else RefusalCode.INVALID_VALUE,
                at,
                text("The parent_scope of "),
                data(descriptor.id),
                text(" does not resolve against the release, at "),
                data(cause.path or ""),
                text(": "),
                *cause.message,
                alternatives=cause.alternatives,
                limit=cause.limit,
            )
            return None
        context.fields.update(fields)
        return resolved

    @staticmethod
    def scope_of(
        context: "_Cohort", descriptor: CoverageDescriptor, table: str
    ) -> tuple[RClause | None, list[Refusal], set[FieldRead]]:
        """A coverage's parent scope resolved on its parent table, the refusals of its leaves (paths
        from ``/parent_scope``) and the fields resolving it read. In v1 a parent scope holds value
        predicates on the parent row or rows it looks up, and combinators (D207)."""
        clause = descriptor.fields.parent_scope
        assert clause is not None
        inner = _Resolver(None, {}, {})
        scope_context = _Cohort(
            context.name, context.dataset, context.release, context.graph, table, curated=True
        )
        top: Position = ("parent_scope",)
        pending: list[tuple[ClauseModel, Position]] = [(clause, top)]
        while pending:
            current, at = pending.pop()
            if isinstance(current, ExistsLeaf | CoveredLeaf | IdsLeaf | CohortLeaf | PackLeaf):
                inner.refuse(
                    RefusalCode.NOT_SUPPORTED,
                    at,
                    text("In v1 a parent scope holds value predicates and combinators; the leaf "),
                    data(current.kind),
                    text(" asks a question"),
                )
            elif isinstance(current, AllClause | AnyClause):
                key, members = (
                    ("all", current.all)
                    if isinstance(current, AllClause)
                    else (
                        "any",
                        current.any,
                    )
                )
                pending.extend((member, (*at, key, index)) for index, member in enumerate(members))
            elif isinstance(current, NotClause):
                pending.append((current.not_, (*at, "not")))
            elif isinstance(current, KnownClause):
                pending.append((current.known, (*at, "known")))
            elif isinstance(current, UnknownClause):
                pending.append((current.unknown, (*at, "unknown")))
        if inner.refusals:
            return None, finish_refusals(inner.refusals), set()
        resolved = inner._clause(scope_context, clause, top, table, False)
        refusals = finish_refusals(inner.refusals)
        return (None if refusals else resolved), refusals, scope_context.fields

    def _mentions(self, context: _Cohort, question: RExists, coverage: Coverage) -> bool:
        """§6.5's rules on what ``W_C`` may say about filtered and scope columns: a column is
        mentioned by a value leaf on the child row itself (no ``via``), outside nested
        questions. They read the ``where`` as step 8 of §7.6 leaves it, duplicates removed,
        as evaluation does: ``any: [x, x]`` is ``x`` (D205)."""
        ok = True
        allowed = dict(coverage.record_filter)
        scope = set(coverage.scope_columns)
        table = coverage.child_table
        for leaf, top in value_leaves(context.deduplicated.conjunction(question.where)):
            if leaf.via:
                continue
            owner, column = leaf.column.split(".", 1)
            if owner != table:
                continue
            simple = top and isinstance(leaf.predicate, Values) and not leaf.negate
            at = min(leaf.origin, key=in_document_order, default=())
            if column in allowed:
                values = leaf.predicate.values if isinstance(leaf.predicate, Values) else ()
                if not simple or not set(cast(tuple[str, ...], values)) <= allowed[column]:
                    self.refuse(
                        RefusalCode.FILTER_COLUMN_MENTION,
                        at,
                        text("The coverage of "),
                        data(coverage.relationship),
                        text(" says the table holds only some kinds of rows in "),
                        data(column),
                        text("; ask about them only in a top-level values conjunct without "),
                        text("negate, with the values listed"),
                        alternatives=self.listed(sorted(allowed[column])),
                    )
                    ok = False
            if column in scope:
                if question.quantifier == "every":
                    self.refuse(
                        RefusalCode.SCOPE_COLUMN_MENTION,
                        at,
                        text("every over "),
                        data(coverage.relationship),
                        text(" may not mention its scope column "),
                        data(column),
                        text(" (§6.5)"),
                    )
                    ok = False
                elif not simple:
                    self.refuse(
                        RefusalCode.SCOPE_COLUMN_MENTION,
                        at,
                        text("The scope column "),
                        data(column),
                        text(" of "),
                        data(coverage.relationship),
                        text(" may be mentioned only in a top-level values conjunct without "),
                        text("negate, such as a list of its values (§6.5)"),
                    )
                    ok = False
        return ok


def _remarked(node: RClause, origin: frozenset[Position]) -> RClause:
    """The node, and every node below it, with ``origin`` as its origin: an expansion's nodes
    all come from its pack leaf, which is one leaf as written (§6.6, D285)."""
    if isinstance(node, RExists):
        where = tuple(_remarked(clause, origin) for clause in node.where)
        return replace(node, where=where, origin=origin)
    if isinstance(node, RAll | RAny):
        members = tuple(_remarked(member, origin) for member in node.members)
        return replace(node, members=members, origin=origin)
    if isinstance(node, RNot | RKnown | RUnknown):
        return replace(node, member=_remarked(node.member, origin), origin=origin)
    return replace(node, origin=origin)


def _count_values(value: JsonValue) -> int:
    """The JSON values in a value, itself included."""
    count = 0
    pending: list[JsonValue] = [value]
    while pending:
        current = pending.pop()
        count += 1
        if isinstance(current, dict):
            pending.extend(current.values())
        elif isinstance(current, list):
            pending.extend(current)
    return count


def _tokens(path: str) -> tuple[str | int, ...]:
    """The tokens of a JSON Pointer, list indexes as numbers."""
    if not path:
        return ()
    tokens: list[str | int] = []
    for raw in path[1:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        is_index = token.isascii() and token.isdigit() and (token == "0" or token[0] != "0")
        tokens.append(int(token) if is_index else token)
    return tuple(tokens)


def in_document_order(position: Position) -> tuple[tuple[int, int, str], ...]:
    """A sort key that puts positions in the order of the document as written: list indexes
    as numbers, so that ``10`` comes after ``9``."""
    return tuple((0, part, "") if isinstance(part, int) else (1, 0, part) for part in position)


def _interned(leaves: dict[Position, list[int]]) -> dict[Position, frozenset[int]]:
    """The leaf map with equal sets shared: the leaves of a cohort inlined many times map to
    the same clauses, and one set of them is kept."""
    shared: dict[frozenset[int], frozenset[int]] = {}
    interned: dict[Position, frozenset[int]] = {}
    for position, found in leaves.items():
        clauses = frozenset(found)
        interned[position] = shared.setdefault(clauses, clauses)
    return interned


def levels(chain: RExists, depth: int) -> list[RExists]:
    """An aggregate's chain as its questions, outermost first: each but the last has the next as
    its one ``where`` clause."""
    found = [chain]
    while len(found) < depth:
        found.append(cast(RExists, found[-1].where[0]))
    return found


def _last_unlifted(chain: RExists, depth: int) -> RExists:
    """The chain with no lift on its last question, whose rows an aggregate reads: the lift is
    the rule of the steps before it (§9.2)."""
    found = levels(chain, depth)
    node = replace(found[-1], lift=None)
    for outer in reversed(found[:-1]):
        node = replace(outer, where=(node,))
    return node


def _admitted_columns(node: RExists) -> set[str]:
    """The columns of a question's child table that a top-level ``values`` conjunct without
    ``negate`` restricts, on the child row itself (§6.5)."""
    return {
        clause.column.split(".", 1)[1]
        for clause in node.where
        if isinstance(clause, RValue)
        and not clause.via
        and not clause.negate
        and isinstance(clause.predicate, Values)
        and clause.column.split(".", 1)[0] == node.table
    }


def _as_offered(
    base: ResolvedVariable,
    descriptor: ColumnDescriptor,
    path: Path,
    form: Aggregate | Literal["rows", "each"],
    rows: RExists | None = None,
) -> ResolvedVariable:
    """A multi-valued column's variable as it resolves in a form a refusal offers in place of
    another (D377, D380, D382): ``some`` or ``every`` of it; an aggregate that pools its rows, or
    ``count: "rows"`` of them, ``rows`` the chain of the variable's ``where`` (``_pooled``), with
    none none; or its memberships (``each``), of no template; what the view's analysis checks of
    it in phase 2 (``ViewVariable.reads``). The column read as it is resolves to ``base``
    itself."""
    downs = down_steps(path)
    if form in ("some", "every"):
        return replace(base, kind="question", via=(), aggregate=form)
    if form == "each":
        return replace(
            base, kind="memberships", via=(), depth=downs, lookup=_trailing(path) if downs else path
        )
    lookup = _trailing(path) if downs else ()
    if form == "rows":
        return replace(base, kind="rows", via=(), rows=rows, depth=downs, lookup=lookup)
    return replace(
        base,
        kind="aggregate",
        via=(),
        function=form,
        rows=rows,
        depth=downs,
        lookup=lookup,
        order=_ordered(descriptor) if form in ("max", "min") else None,
    )


def _trailing(path: Path) -> Path:
    """The up steps after the last down step."""
    last = max(index for index, step in enumerate(path) if step.dir == "down")
    return path[last + 1 :]


def _quantifier(given: object) -> tuple[Quantifier, int | None]:
    if isinstance(given, SomeAtLeast):
        return "some", given.some
    return ("every", None) if given == "every" else ("some", 1)


__all__ = [
    "FREE_DATATYPES",
    "GATE_CHECKS",
    "UNCONFIRMED",
    "Coverage",
    "FieldRead",
    "Function",
    "Label",
    "LabelNotShownError",
    "LabelledView",
    "Operation",
    "PackView",
    "Resolution",
    "ResolvedCohort",
    "ResolvedEndpoint",
    "ResolvedVariable",
    "VariableKind",
    "ViewEndpoint",
    "ViewPredicate",
    "ViewVariable",
    "aggregates_of",
    "aggregates_over",
    "aggregates_taken",
    "bounded_rows",
    "bounded_steps",
    "check_parent_scopes",
    "free_column",
    "identifying",
    "levels",
    "names_units",
    "naming_columns",
    "open_path",
    "open_step",
    "pack_failed",
    "read_out_columns",
    "reads_out",
    "resolve",
    "typed_constant",
    "unique_columns",
    "usable_endpoint",
]
