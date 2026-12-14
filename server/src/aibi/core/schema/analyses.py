"""The parameters and values of the core's analyses (SPEC §8.1, §8.2, §9.1, §9.2, §9.5; D319,
D325, D328, D330, D336).

An analysis's parameters are a view's ``params`` after substitution (§7.4): objects with fixed
keys, whose clauses are the document's own. Its values are the ``values`` of its result
envelope, per position in view order and for the view as a whole, made of the core's numbers
(``numbers``): proportions, effect sizes and tests, each with its ``not_estimable`` map. Both
are generated into the analysis's registry entry as JSON Schemas (``params``, ``returns``).

``compare.existence`` (D319) takes ``predicates``, from one to ``MAX_PREDICATES`` clauses asked
of every unit of the view's cohorts, and ``level``, the level of every interval. Its values:

- per position, per predicate in parameter order, the proportion of the cohort's units for
  which the predicate is TRUE among those for which it is known, with its Wilson interval, and
  ``lift_differs``, the cohort's units whose answer the other lift rule would change;
- for the view, per predicate, the test across the cohorts that have units for which it is
  known (Fisher's exact test for two, chi-squared for more), and the risk difference and the
  risk ratio of every other position versus the reference; and the Benjamini–Hochberg family of
  those tests, with how many left it.

A **variable** (``Variable``, D325) is a column a view reads one value per unit of: a column of the
unit table or of a row it looks up, or an aggregate of the rows below it (§9.2): ``count``,
``max``, ``min`` or ``mean`` of the rows reached at the last down step of its path (``where``
their conditions, ``lift`` the rule of every earlier step, ``empty`` the value of a unit with no
row to aggregate), or ``some`` or ``every`` with a ``values`` set, an existence question; or,
with ``count: "rows"``, the rows themselves that a numeric aggregate pools, each row's value
counted, for ``summary.distribution`` (D378); or, with ``each: "category"``, the unit's
memberships: for each category of a multi-valued categorical column, whether some row (or
item) has it (D380).

``summary.distribution`` (D328) takes ``columns``, one to ``MAX_VARIABLES`` variables. Its
values, per position and column in parameter order: for categories, the cohort's units per
category over those for which the value is known, categories merged under a disclosure setting
and a category column's undeclared values one ``other_values`` row there (D329); for numbers, n,
mean, standard deviation, median, quartiles, minimum, maximum and a histogram, and under a
disclosure setting only the histogram's merged bins and the quartiles' bins. A variable that
counts rows (``count: "rows"``) gives the same over the rows it pools, with the rows excluded by
reason (``CategoryRows``, ``NumberRows``), and is withheld under any disclosure setting (D378,
D379); so are a variable's memberships (``each: "category"``), each category's units over those
for which it is known, a unit counting in each it holds (``MembershipDistribution``, D380, D382).

``compare.columns`` (D336) takes ``columns``, one to ``MAX_VARIABLES`` variables, and ``level``.
Its values, per position and column: for categories, the cohort's units per category over those
with a value, as ``summary.distribution`` gives them; for numbers, n, mean, standard deviation and
median. For the view, per column: for categories, the test of the cohort-by-category table and, per
row of it, the difference in proportions of each other position versus the reference; for
numbers, Welch's test and a rank test, and the differences in means and in medians versus the
reference; and the Benjamini–Hochberg family of the primary tests. Under a disclosure setting a
number shows only its units, and categories only what their shown rows give (D337).

``summary.members`` (D331) takes ``offset`` and ``limit``, a page of the unit keys of the view's one
cohort. Its values, at its one position: the unit table's key columns, and at most ``limit`` of
its members' keys from the ``offset``-th, each its values in key order as they are stored, in the
canonical form's order (§7.6, step 8), and whether more follow. It lists no key under a disclosure
setting (D332).

``survival.cox`` (D366) takes an ``endpoint``, ``covariates``, zero to ``MAX_VARIABLES``
variables, a ``stratum``, a variable or none, and ``level``. Its values, per position: the events
among its complete cases and each covariate's, the stratum's and the endpoint's counts; for the
view, the model's terms (``CoxTerm``), each covariate's joint test and the test of proportional
hazards (D365).

A view of a **pack's analysis** (``PackParams``, D341) takes ``columns``, the variables each of its
entry's ``column`` requirements takes, by role, and ``options``, which its entry's ``params``
schema checks. Its values are what the pack's ``run`` gives, checked against the entry's
``returns`` schema (D343).
"""

from enum import StrEnum
from itertools import pairwise
from typing import Annotated, Literal, Self, cast

from pydantic import (
    AfterValidator,
    Discriminator,
    Field,
    StrictBool,
    StrictInt,
    Tag,
    model_validator,
)
from pydantic_core import PydanticCustomError

from aibi.core.schema.document import (
    Clause,
    ClauseList,
    ColumnOrConcept,
    DocModel,
    DocumentJson,
    Lift,
    ParamKey,
    Scalar,
    ValueList,
    Via,
)
from aibi.core.schema.ids import DECIMAL_INTEGER_RE, MAX_SAFE_INTEGER, EndpointId, Identifier
from aibi.core.schema.limits import (
    BIN_EDGES,
    GRID_TIMES,
    LANDMARKS,
    MAX_BINS,
    MAX_CATEGORIES,
    MAX_COHORTS,
    MAX_COLUMNS,
    MAX_CURVE_STEPS,
    MAX_GRID,
    MAX_LANDMARKS,
    MAX_MEMBERS,
    MAX_PREDICATES,
    MAX_VARIABLES,
    MEMBERS_PAGE,
    PREDICATES,
    VARIABLES,
    LimitName,
    map_cap,
)
from aibi.core.schema.numbers import (
    ComputedCount,
    EffectSize,
    Estimable,
    ExclusionCounts,
    HypothesisTest,
    Interval,
    Level,
    NotEstimableReason,
    Number,
    Position,
    Probability,
    Proportion,
)
from aibi.core.schema.output import COMPUTED, LAX, Count, Data, Finite, NonNegativeFinite, Output
from aibi.core.schema.results import AnalysedCounts

MAX_LEVEL = 1 - 1e-9
"""The highest level of an interval of the core's analyses: the normal quantile of a level within
2⁻⁵³ of 1 is infinite, since (1 + level) / 2 rounds to 1 (D319)."""


class ExistenceParams(DocModel):
    """``compare.existence``'s parameters (D319)."""

    predicates: Annotated[
        list[Clause],
        Field(min_length=1, max_length=MAX_PREDICATES),
        LimitName(PREDICATES),
    ]
    """The questions asked of each unit, in the order the values give them."""
    level: Annotated[Level, Field(le=MAX_LEVEL)] = 0.95
    """The level of every interval, at most ``MAX_LEVEL``."""


class PredicateShare(Estimable):
    """One predicate at one position (D319)."""

    proportion: Proportion
    """The units of the cohort for which the predicate is TRUE, over those for which it is known;
    ``excluded`` counts those for which it is UNKNOWN, by reason."""
    lift_differs: ComputedCount
    """The units of the cohort whose answer to the predicate the other lift rule would change: 0
    for a predicate without a lift; ``null`` only when suppressed (§8.4)."""


class ExistencePosition(Output):
    predicates: Annotated[list[PredicateShare], Field(min_length=1, max_length=MAX_PREDICATES)]


class PredicateContrast(Output):
    """One predicate across the view's cohorts (D319)."""

    test: HypothesisTest | None = None
    """Absent for a view of one cohort."""
    effects: Annotated[list[EffectSize], Field(max_length=2 * (MAX_COHORTS - 1))]
    """The risk difference and the risk ratio of each other position versus the reference, in
    view order."""


class Family(Output):
    """The Benjamini–Hochberg family of a view's primary tests (§9.5): those left out were not
    estimable or were suppressed (§8.4)."""

    tests: Count
    """The tests in the family, whose q-values it gives."""
    not_computed: Count
    """The tests that could not be computed (not estimable), which left it."""
    suppressed: Count
    """The tests the disclosure settings suppressed, which left it (§8.4)."""


class ExistenceView(Output):
    predicates: Annotated[list[PredicateContrast], Field(min_length=1, max_length=MAX_PREDICATES)]
    family: Family | None = None
    """Absent for a view of one cohort."""


class ExistenceValues(Output):
    """``compare.existence``'s ``values`` (§8.1): ``positions`` in view order, and ``view``."""

    positions: Annotated[list[ExistencePosition], Field(min_length=1, max_length=MAX_COHORTS)]
    view: ExistenceView


# --- Variables (§9.2; D325) --------------------------------------------------------------------

Aggregate = Literal["count", "max", "min", "mean", "some", "every"]
"""How a variable takes one value per unit of the rows below it (§9.2): ``count``, ``max``,
``min`` or ``mean`` of the rows its path reaches, or whether ``some`` or ``every`` row has a
value in ``values``."""
NUMERIC_AGGREGATES: tuple[Aggregate, ...] = ("count", "max", "min", "mean")
EXISTENCE_AGGREGATES: tuple[Aggregate, ...] = ("some", "every")
EXCLUDE = "exclude"
"""``empty``'s default: a unit with no row to aggregate is excluded (``NO_ROWS``, §9.2)."""


def _edges(value: list[float]) -> list[float]:
    if any(later <= earlier for earlier, later in pairwise(value)):
        raise PydanticCustomError("bins_order", "Histogram edges are strictly increasing")
    return value


Edges = Annotated[
    list[Finite],
    Field(min_length=2, max_length=MAX_BINS + 1),
    LimitName(BIN_EDGES),
    AfterValidator(_edges),
]
"""A histogram's edges, e₀ < e₁ < … < e_B: bins [eᵢ, eᵢ₊₁), the last closed (§8.4)."""


class Variable(DocModel):
    """A column a view reads, one value per unit (§9.2; D325)."""

    column: ColumnOrConcept
    via: Via | None = None
    """The path from the unit table to the column's table (§6.1)."""
    aggregate: Aggregate | None = None
    """Required for a column below the unit or a list column (§9.2)."""
    values: ValueList | None = None
    """With ``some`` and ``every``, and only with them."""
    where: ClauseList | None = None
    """With ``count``, ``max``, ``min`` and ``mean``, and with ``count: "rows"``: the conditions
    a row reached at the last down step must meet to be aggregated or counted, on the column's
    table as an ``exists`` leaf's ``where`` is (§6.5)."""
    lift: Lift | None = None
    """The rule of every intermediate step, ``strict`` by default (§6.5, §9.2)."""
    empty: Scalar | None = None
    """With ``max``, ``min`` and ``mean``: the value of a unit whose rows hold none, or
    ``"exclude"`` (the default), which leaves it out (``NO_ROWS``)."""
    bins: Edges | None = None
    """For numbers: a histogram's edges; without them, the column's declared ``range`` in
    ``BINS`` equal bins, or, without a disclosure setting, the data's."""
    count: Literal["rows"] | None = None
    """``"rows"`` counts the rows a numeric aggregate would pool, each once for every path and
    unit that reaches it, rather than units (§9.2, D378): without an ``aggregate``, ``values`` or
    ``empty``, in a descriptive analysis alone, and withheld under any disclosure setting
    (D379)."""
    each: Literal["category"] | None = None
    """``"category"`` asks, for each category of a multi-valued categorical column, whether some
    row (or item) of the unit has it, an existence question per category whose units are counted
    over those for which it is known (§9.2, D380): without an ``aggregate``, ``values``,
    ``empty``, ``count``, ``where`` or ``bins``, in a descriptive analysis alone, and withheld
    under any disclosure setting (D382)."""

    @model_validator(mode="after")
    def _check_members(self) -> Self:
        aggregate = self.aggregate
        rows = self.count is not None
        if self.each is not None and (
            aggregate is not None
            or self.values is not None
            or self.empty is not None
            or rows
            or self.where is not None
            or self.bins is not None
        ):
            raise PydanticCustomError(
                "conflicting_members",
                'each "category" asks of every category whether some row has it, so it takes no '
                "aggregate, values, empty, count, where or bins; for rows with conditions, ask a "
                "compare.existence predicate",
            )
        if rows and (aggregate is not None or self.values is not None or self.empty is not None):
            raise PydanticCustomError(
                "conflicting_members",
                'count "rows" counts the rows themselves, so it takes no aggregate, values or '
                "empty",
            )
        if self.values is not None and aggregate not in EXISTENCE_AGGREGATES:
            raise PydanticCustomError(
                "conflicting_members", 'values goes with aggregate "some" or "every"'
            )
        if aggregate in EXISTENCE_AGGREGATES and self.values is None:
            raise PydanticCustomError(
                "conflicting_members", 'aggregate "some" or "every" asks about values: give them'
            )
        if self.where is not None and aggregate not in NUMERIC_AGGREGATES and not rows:
            raise PydanticCustomError(
                "conflicting_members",
                'where goes with aggregate "count", "max", "min" or "mean", or with count "rows"; '
                'for "some" and "every", ask the question as a compare.existence predicate',
            )
        if self.empty is not None and aggregate not in ("max", "min", "mean"):
            raise PydanticCustomError(
                "conflicting_members", 'empty goes with aggregate "max", "min" or "mean"'
            )
        return self


# --- summary.distribution (D328) ----------------------------------------------------------------

BINS_OF_A_RANGE = 10
"""*B*: the equal bins a declared ``range``, or without a disclosure setting the data, is
divided into when a variable gives no ``bins`` (§8.4)."""


class DistributionParams(DocModel):
    """``summary.distribution``'s parameters (D328)."""

    columns: Annotated[
        list[Variable], Field(min_length=1, max_length=MAX_VARIABLES), LimitName(VARIABLES)
    ]
    """The variables, in the order the values give them."""


class CategoryShare(Output):
    """One category at one position, or under a disclosure setting several merged into one row
    (§8.4, D329): its units, over the units for which the value is known."""

    values: Annotated[list[Data], Field(max_length=MAX_CATEGORIES)]
    """The category as data (a value of the column; ``"false"`` or ``"true"`` for a boolean one
    or a ``some`` or ``every`` aggregate), or the categories merged, in their listed order."""
    other_values: Literal[True] | None = None
    """Under a disclosure setting, a category column's values that it does not declare, one row
    that names none of them (D329), merged as the categories are; absent otherwise."""
    proportion: Proportion

    @model_validator(mode="after")
    def _check_named(self) -> Self:
        if not self.values and self.other_values is None:
            raise PydanticCustomError("empty_row", "A row names a category or holds other values")
        return self


class CategoryDistribution(Estimable):
    """A categorical variable at one position (D328, D329). ``categories`` lists the declared
    permissible values in their order, zeros included, then the other values in canonical order,
    or under a disclosure setting one row of them that names none (``other_values``), the rows
    the disclosure settings merged in one row each; ``null`` when suppressed."""

    kind: Literal["categories"]
    categories: Annotated[list[CategoryShare] | None, COMPUTED, Field(max_length=MAX_CATEGORIES)]


class HistogramBin(Output):
    """A bin [low, high), or [low, high] for the last; ``low`` is ``null`` for the open bin
    below the first edge and ``high`` for the one above the last."""

    low: Finite | None
    high: Finite | None
    includes_low: StrictBool
    includes_high: StrictBool
    count: Count


class Histogram(Output):
    edges_from: Literal["params", "range", "data"]
    """Where its edges came from: the view's ``bins``, the column's declared ``range``, or,
    without a disclosure setting, the data (§8.4)."""
    bins: Annotated[list[HistogramBin], Field(min_length=1, max_length=MAX_BINS + 2)]


BinIndex = Annotated[StrictInt, Field(ge=0, le=MAX_BINS + 1)]


class NumberDistribution(Estimable):
    """A numeric variable at one position (D328, D329). Under a disclosure setting the minimum
    and maximum are suppressed, the quartiles are given as the (merged) bin that holds each
    (``q1_bin``, ``median_bin``, ``q3_bin``), and no statistic of the values themselves (mean,
    standard deviation, median, quartiles) is shown."""

    kind: Literal["numbers"]
    n: ComputedCount
    mean: Number
    sd: Number
    median: Number
    q1: Number
    q3: Number
    min: Number
    max: Number
    histogram: Annotated[Histogram | None, COMPUTED]
    q1_bin: Annotated[BinIndex | None, COMPUTED] = None
    median_bin: Annotated[BinIndex | None, COMPUTED] = None
    q3_bin: Annotated[BinIndex | None, COMPUTED] = None
    """Given only under a disclosure setting: the index of the bin that holds each, ``null``
    (``suppressed``) where the two values the quantile lies between are in two bins (D329)."""


class CategoryRows(Output):
    """A categorical variable that counts rows (``count: "rows"``) at one position (D378): the
    rows it pools in each category over the rows with a value (``counts: "rows"``), listed as
    ``CategoryDistribution`` lists categories without a disclosure setting, and the pooled rows
    whose value is not PRESENT by reason (``excluded_rows``, every reason, zeros included). It is
    never under a disclosure setting (D379), so nothing is merged or suppressed."""

    kind: Literal["category_rows"]
    categories: Annotated[list[CategoryShare], Field(max_length=MAX_CATEGORIES)]
    excluded_rows: ExclusionCounts


class NumberRows(Estimable):
    """A numeric variable that counts rows (``count: "rows"``) at one position (D378): ``n``
    the rows it pools with a value, their mean, standard deviation, median, quartiles, minimum,
    maximum and histogram as ``NumberDistribution`` gives a unit's without a disclosure setting,
    and the pooled rows whose value is not PRESENT by reason (``excluded_rows``). It is never
    under a disclosure setting (D379)."""

    kind: Literal["number_rows"]
    n: Count
    excluded_rows: ExclusionCounts
    mean: Number
    sd: Number
    median: Number
    q1: Number
    q3: Number
    min: Number
    max: Number
    histogram: Annotated[Histogram | None, COMPUTED]


class MembershipDistribution(Output):
    """A variable's memberships (``each: "category"``) at one position (D380, D382): for each
    category listed over the cohort (the declared values in their order, zeros included, then
    the others in UTF-16 order, or a filtered column's allowed values), the units for which some
    row (or item) has it over the units for which that is known, its UNKNOWN units in the
    proportion's ``excluded`` by reason and its ``denominator_definition`` naming the category's
    leaf key (``counts: "known"``). A unit may count in several categories, so the proportions
    need not sum to 1 (``multi_membership``); nothing is listed where no category is. Under a
    disclosure setting (D383, D384) only the declared categories are listed, each row's counts
    as the pass shows them (``null`` where suppressed), its ``excluded`` always ``null``, and no
    row is merged."""

    kind: Literal["memberships"]
    multi_membership: Literal[True]
    """A unit may be a member of several categories, and each category has its own
    denominator (§9.2)."""
    categories: Annotated[list[CategoryShare], Field(max_length=MAX_CATEGORIES)]

    @model_validator(mode="after")
    def _check_rows(self) -> Self:
        for share in self.categories:
            if len(share.values) != 1 or share.other_values is not None:
                raise PydanticCustomError(
                    "membership_row", "A membership's row names one category and no other values"
                )
        return self


_KINDS = ("categories", "numbers")
_POSITION_KINDS = (*_KINDS, "category_rows", "number_rows", "memberships")


def _kind(value: object) -> object:
    return (
        cast(dict[str, object], value).get("kind")
        if isinstance(value, dict)
        else getattr(value, "kind", None)
    )


def _distribution_kind(value: object) -> str | None:
    kind = _kind(value)
    return kind if isinstance(kind, str) and kind in _KINDS else None


def _position_kind(value: object) -> str | None:
    kind = _kind(value)
    return kind if isinstance(kind, str) and kind in _POSITION_KINDS else None


ColumnDistribution = Annotated[
    Annotated[CategoryDistribution, Tag("categories")]
    | Annotated[NumberDistribution, Tag("numbers")]
    | Annotated[CategoryRows, Tag("category_rows")]
    | Annotated[NumberRows, Tag("number_rows")]
    | Annotated[MembershipDistribution, Tag("memberships")],
    Discriminator(
        _position_kind,
        custom_error_type="wrong_type",
        custom_error_message=(
            'A column\'s distribution is of kind "categories", "numbers", "category_rows", '
            '"number_rows" or "memberships"'
        ),
    ),
]


class DistributionPosition(Output):
    columns: Annotated[list[ColumnDistribution], Field(min_length=1, max_length=MAX_VARIABLES)]


class NoViewValues(Output):
    """The values of a view as a whole, for an analysis that gives none: descriptive only."""


class DistributionValues(Output):
    """``summary.distribution``'s ``values`` (§8.1): ``positions`` in view order."""

    positions: Annotated[list[DistributionPosition], Field(min_length=1, max_length=MAX_COHORTS)]
    view: NoViewValues


# --- compare.columns (D336) -----------------------------------------------------------------------


class ColumnsParams(DocModel):
    """``compare.columns``' parameters (D336)."""

    columns: Annotated[
        list[Variable], Field(min_length=1, max_length=MAX_VARIABLES), LimitName(VARIABLES)
    ]
    """The variables, in the order the values give them."""
    level: Annotated[Level, Field(le=MAX_LEVEL)] = 0.95
    """The level of every interval, at most ``MAX_LEVEL``."""


class NumberSummary(Estimable):
    """A numeric variable at one position of ``compare.columns`` (D336): its units with a value,
    their mean, standard deviation and median; under a disclosure setting ``n`` alone (D337)."""

    kind: Literal["numbers"]
    n: ComputedCount
    mean: Number
    sd: Number
    median: Number


ColumnSummary = Annotated[
    Annotated[CategoryDistribution, Tag("categories")] | Annotated[NumberSummary, Tag("numbers")],
    Discriminator(
        _distribution_kind,
        custom_error_type="wrong_type",
        custom_error_message='A column\'s summary is of kind "categories" or "numbers"',
    ),
]


class ColumnsPosition(Output):
    columns: Annotated[list[ColumnSummary], Field(min_length=1, max_length=MAX_VARIABLES)]


class CategoryContrast(Output):
    """One row of a categorical variable's table across the view's cohorts (D336, D337): the
    categories it holds, and the difference in the proportion of units in it of each other
    position versus the reference, in view order."""

    values: Annotated[list[Data], Field(max_length=MAX_CATEGORIES)]
    """The categories of the row, in their listed order."""
    other_values: Literal[True] | None = None
    """Under a disclosure setting, whether the row holds a category column's undeclared
    values (D329)."""
    effects: Annotated[list[EffectSize], Field(max_length=MAX_COHORTS - 1)]

    @model_validator(mode="after")
    def _check_named(self) -> Self:
        if not self.values and self.other_values is None:
            raise PydanticCustomError("empty_row", "A row names a category or holds other values")
        return self


class CategoryComparison(Output):
    """A categorical variable across the view's cohorts (D336): the test of the table of
    cohorts by categories, absent for one cohort, and its rows, each with its effects."""

    kind: Literal["categories"]
    test: HypothesisTest | None = None
    categories: Annotated[list[CategoryContrast], Field(max_length=MAX_CATEGORIES)]


class NumberComparison(Output):
    """A numeric variable across the view's cohorts (D336): the primary test (Welch's *t* or
    Welch's one-way test) and the secondary one (Mann–Whitney or Kruskal–Wallis), both absent
    for one cohort, and the difference in means and in medians of each other position versus
    the reference, in view order."""

    kind: Literal["numbers"]
    test: HypothesisTest | None = None
    secondary: HypothesisTest | None = None
    """Reported unadjusted: it is not in the family (§9.5)."""
    effects: Annotated[list[EffectSize], Field(max_length=2 * (MAX_COHORTS - 1))]


ColumnComparison = Annotated[
    Annotated[CategoryComparison, Tag("categories")] | Annotated[NumberComparison, Tag("numbers")],
    Discriminator(
        _distribution_kind,
        custom_error_type="wrong_type",
        custom_error_message='A column\'s comparison is of kind "categories" or "numbers"',
    ),
]


class ColumnsView(Output):
    columns: Annotated[list[ColumnComparison], Field(min_length=1, max_length=MAX_VARIABLES)]
    family: Family | None = None
    """The Benjamini–Hochberg family of the primary tests; absent for a view of one cohort."""


class ColumnsValues(Output):
    """``compare.columns``' ``values`` (§8.1): ``positions`` in view order, and ``view``."""

    positions: Annotated[list[ColumnsPosition], Field(min_length=1, max_length=MAX_COHORTS)]
    view: ColumnsView


# --- summary.members (D331) --------------------------------------------------------------------


class MembersParams(DocModel):
    """``summary.members``'s parameters (D331): a page of the cohort's keys."""

    offset: Annotated[StrictInt, Field(ge=0, le=MAX_SAFE_INTEGER)] = 0
    """The members passed over, in the keys' order, before the page's first."""
    limit: Annotated[StrictInt, Field(ge=1, le=MAX_MEMBERS)] = MEMBERS_PAGE
    """The most keys the page lists, at most ``MAX_MEMBERS``."""


def _large_integer(value: str) -> str:
    if not DECIMAL_INTEGER_RE.fullmatch(value) or abs(int(value)) <= MAX_SAFE_INTEGER:
        raise PydanticCustomError(
            "large_integer", "A decimal string holds an integer beyond ±(2^53 - 1) alone"
        )
    return value


LargeInteger = Annotated[str, AfterValidator(_large_integer)]
"""An integer beyond ±(2^53 − 1), as a decimal string (§5.1, §8.2)."""

KeyPart = (
    StrictBool
    | Annotated[StrictInt, Field(ge=-MAX_SAFE_INTEGER, le=MAX_SAFE_INTEGER)]
    | (Finite | LargeInteger | Data)
)
"""One value of a unit key, as its column stores it (D331): a boolean, an integer (beyond
±(2^53 − 1) a decimal string), a double (an integral one written as an integer, as the canonical
form writes it), or text, a date or a datetime as data, as the canonical form writes them."""


class MembersPosition(Output):
    """``summary.members`` at its one position (D331)."""

    columns: Annotated[list[Data], Field(min_length=1, max_length=MAX_COLUMNS)]
    """The unit table's key columns, by descriptor id, in key order."""
    keys: Annotated[
        list[Annotated[list[KeyPart], Field(min_length=1, max_length=MAX_COLUMNS)]],
        Field(max_length=MAX_MEMBERS),
    ]
    """The page: members' keys, each its values in key order, in the canonical form's order."""
    offset: Count
    """The members passed over before the page's first key."""
    more: StrictBool
    """Whether members follow the page's last key."""

    @model_validator(mode="after")
    def _check_widths(self) -> Self:
        if any(len(key) != len(self.columns) for key in self.keys):
            raise PydanticCustomError("key_width", "Each key has a value per key column")
        return self


class MembersValues(Output):
    """``summary.members``'s ``values`` (§8.1): its one position, and nothing for the view."""

    positions: Annotated[list[MembersPosition], Field(min_length=1, max_length=1)]
    view: NoViewValues


# --- survival.km (D348) --------------------------------------------------------------------------


def _times(value: list[float]) -> list[float]:
    if any(later <= earlier for earlier, later in pairwise(value)):
        raise PydanticCustomError("times_order", "Times are strictly increasing")
    return value


Time = NonNegativeFinite
"""A time since the origin, in the units of the endpoint's time (§5.8)."""
Times = Annotated[list[Time], AfterValidator(_times)]


class SurvivalParams(DocModel):
    """``survival.km``'s parameters (D348)."""

    endpoint: EndpointId | None = None
    """The endpoint (§5.8); without one, the one usable endpoint on the unit table."""
    landmarks: Annotated[Times, Field(max_length=MAX_LANDMARKS), LimitName(LANDMARKS)] | None = None
    """Times at which each curve's value is given with its interval; none by default."""
    grid: (
        Annotated[Times, Field(min_length=1, max_length=MAX_GRID), LimitName(GRID_TIMES)] | None
    ) = None
    """Times at which the curves are reported, with the units at risk and the follow-ups that
    ended since the time before; without them, every time at which a follow-up ends."""
    level: Annotated[Level, Field(le=MAX_LEVEL)] = 0.95
    """The level of every interval, at most ``MAX_LEVEL``."""


class CurveStep(Estimable):
    """A curve at one time (D348): the units at risk there, the follow-ups that ended there (or,
    at a grid time, since the grid time before) in an event or censored, and the curve's value
    with its pointwise log-log interval; after the cohort's last follow-up its value is
    ``beyond_follow_up``."""

    time: Time
    at_risk: Count
    events: Count
    censored: Count
    survival: Number
    ci: Interval


class Curve(Output):
    times_from: Literal["data", "grid"]
    """Whether the steps are at each time a follow-up ends, or at the view's ``grid``."""
    steps: Annotated[list[CurveStep], Field(max_length=MAX_CURVE_STEPS)]


class SurvivalMedian(Estimable):
    """A curve's median and its Brookmeyer–Crowley interval (§9.5); ``not_reached`` where the
    curve, or a bound's curve, does not reach ½."""

    estimate: Number
    ci: Interval


class Landmark(Estimable):
    """A curve's value at a landmark time, with its pointwise log-log interval."""

    time: Time
    estimate: Number
    ci: Interval


class SurvivalPosition(Estimable):
    """``survival.km`` at one position (D348): the events among the units analysed, the last
    time at which a follow-up ended, the curve, its median and its landmarks."""

    events: Count
    last_follow_up: Number
    curve: Curve
    median: SurvivalMedian
    landmarks: Annotated[list[Landmark], Field(max_length=MAX_LANDMARKS)]


class SurvivalView(Output):
    """``survival.km`` across the view's cohorts (D348, D355): the log-rank test and the test of
    proportional hazards, absent for a view of one cohort, and of each other position versus the
    reference, in view order, the difference in medians and then the hazard ratio."""

    test: HypothesisTest | None = None
    effects: Annotated[list[EffectSize], Field(max_length=2 * (MAX_COHORTS - 1))]
    proportional_hazards: HypothesisTest | None = None


class SurvivalValues(Output):
    """``survival.km``'s ``values`` (§8.1): ``positions`` in view order, and ``view``."""

    positions: Annotated[list[SurvivalPosition], Field(min_length=1, max_length=MAX_COHORTS)]
    view: SurvivalView


# --- survival.cox (D366) ----------------------------------------------------------------------


class PredicateCovariate(DocModel):
    """A covariate that is a predicate (D370): the clause's truth for each unit, 1 where it is
    TRUE against 0 where it is FALSE, a unit for which it is UNKNOWN left out by its reasons."""

    predicate: Clause


def _covariate_form(value: object) -> str | None:
    """A covariate's form (D366, D370): ``predicate`` where it has a ``predicate`` member,
    ``column`` otherwise, and none where it has both, which no form takes."""
    if isinstance(value, dict):
        members = cast(dict[str, object], value)
        if "predicate" in members and "column" in members:
            return None
        return "predicate" if "predicate" in members else "column"
    return "predicate" if isinstance(value, PredicateCovariate) else "column"


CovariateForm = Annotated[
    Annotated[Variable, Tag("column")] | Annotated[PredicateCovariate, Tag("predicate")],
    Discriminator(
        _covariate_form,
        custom_error_type="conflicting_members",
        custom_error_message="A covariate is a variable, with a column, or a predicate, not both",
    ),
]
"""A covariate as written (D366, D370): a variable (§9.2), told by its ``column``, or a predicate,
told by its ``predicate``, so that a variable is written with no tag."""


class CoxParams(DocModel):
    """``survival.cox``'s parameters (D366)."""

    endpoint: EndpointId | None = None
    """The endpoint (§5.8); without one, the one usable endpoint on the unit table (D347)."""
    covariates: Annotated[
        list[CovariateForm], Field(max_length=MAX_VARIABLES), LimitName(VARIABLES)
    ] = Field(default_factory=list[CovariateForm])
    """The covariates, in the order the terms give them: variables (§9.2), one value per unit,
    and predicates (D370); none by default."""
    stratum: Variable | None = None
    """The variable whose levels stratify the model; none by default."""
    level: Annotated[Level, Field(le=MAX_LEVEL)] = 0.95
    """The level of every interval, at most ``MAX_LEVEL``."""


MAX_COX_TERMS = MAX_COHORTS - 1 + 2 * MAX_VARIABLES
"""The most terms a ``survival.cox`` view has: a cohort term per position but the reference,
and its covariates' terms, at most ``MAX_VARIABLES`` parameters and a term with no level for
each covariate that has one level among the complete cases (D365)."""


class Direction(StrEnum):
    """Where a separated term's hazard ratio runs (D360, D365): to infinity or to zero."""

    INFINITY = "infinity"
    ZERO = "zero"


class CoxTerm(Estimable):
    """A term of ``survival.cox``'s model (D365): a cohort (``position``, versus the reference)
    or a covariate (``covariate``, its index in the parameters; for a categorical or boolean one,
    ``level`` against ``baseline``, as data), its hazard ratio, Wald interval and Wald p-value,
    and, where the likelihood sends it to infinity or zero exactly, ``direction``."""

    kind: Literal["cohort", "covariate"]
    position: Position | None = None
    covariate: Annotated[StrictInt, Field(ge=0, lt=MAX_VARIABLES)] | None = None
    level: Data | None = None
    baseline: Data | None = None
    estimate: Number
    ci: Interval
    p: Annotated[Probability | None, COMPUTED]
    direction: Annotated[Direction, LAX] | None = None

    @model_validator(mode="after")
    def _check_term(self) -> Self:
        if self.kind == "cohort":
            if self.position is None or self.covariate is not None:
                raise PydanticCustomError("cox_term", "A cohort term names a position alone")
            if self.level is not None or self.baseline is not None:
                raise PydanticCustomError("cox_term", "A cohort term has no level")
        else:
            if self.covariate is None or self.position is not None:
                raise PydanticCustomError("cox_term", "A covariate term names a covariate alone")
            if (self.level is None) != (self.baseline is None):
                raise PydanticCustomError("cox_term", "A level is given against its baseline")
        if self.direction is not None and self.reasons().get("/estimate") != (
            NotEstimableReason.SEPARATION
        ):
            raise PydanticCustomError("cox_term", "Only a separated term has a direction")
        return self


class ModelTest(Estimable):
    """A test of ``survival.cox``'s model (D365): ``method`` as the entry names it, and the
    indices in ``view.terms`` of the terms it tested, in order, none where it was not
    computed."""

    method: Identifier
    terms: Annotated[list[Annotated[StrictInt, Field(ge=0)]], Field(max_length=MAX_COX_TERMS)]
    statistic: Annotated[Finite | None, COMPUTED] = None
    df: Annotated[StrictInt, Field(ge=1, le=MAX_COX_TERMS)] | None = None
    p: Annotated[Probability | None, COMPUTED]

    @model_validator(mode="after")
    def _check_model_test(self) -> Self:
        if self.terms != sorted(set(self.terms)):
            raise PydanticCustomError("model_test", "A test's terms are distinct, in order")
        if self.p is not None and not self.terms:
            raise PydanticCustomError("model_test", "A computed test tested some term")
        if self.p is not None and self.df != len(self.terms):
            raise PydanticCustomError("model_test", "A test's degrees of freedom are its terms")
        if self.p is None and self.terms:
            raise PydanticCustomError("model_test", "A test that was not computed tested none")
        return self


class CovariateTest(Estimable):
    """The joint Wald test of a covariate with two or more parameters (D365): ``covariate``, its
    index in the parameters, its statistic, degrees of freedom and p-value."""

    covariate: Annotated[StrictInt, Field(ge=0, lt=MAX_VARIABLES)]
    statistic: Annotated[Finite | None, COMPUTED] = None
    df: Annotated[StrictInt, Field(ge=2, le=MAX_VARIABLES)]
    p: Annotated[Probability | None, COMPUTED]


class CoxLift(Output):
    """A predicate covariate that holds a lift, at one position (D323, D371): ``covariate`` its
    index, and the position's members whose truth the other lift rule changes."""

    covariate: Annotated[StrictInt, Field(ge=0, lt=MAX_VARIABLES)]
    lift_differs: Count


class CoxPosition(Output):
    """``survival.cox`` at one position (D365): the events among its complete cases, and per
    covariate, then the stratum, then the endpoint, in that order, the units for which it has a
    value, each counted over every member."""

    events: Count
    variables: Annotated[list[AnalysedCounts], Field(min_length=1, max_length=MAX_VARIABLES + 2)]
    lifts: Annotated[list[CoxLift], Field(min_length=1, max_length=MAX_VARIABLES)] | None = None
    """Each predicate covariate that holds a lift, in order; none where no covariate does."""


class CoxView(Output):
    """``survival.cox`` across the view (D365): its terms (the cohort terms in view order, then
    each covariate's in parameter order, a categorical one's levels in its order), each
    covariate's joint test where it has two or more parameters, and the test of proportional
    hazards of the estimated terms."""

    terms: Annotated[list[CoxTerm], Field(max_length=MAX_COX_TERMS)]
    covariate_tests: Annotated[list[CovariateTest], Field(max_length=MAX_VARIABLES)]
    proportional_hazards: ModelTest


class CoxValues(Output):
    """``survival.cox``'s ``values`` (§8.1): ``positions`` in view order, and ``view``."""

    positions: Annotated[list[CoxPosition], Field(min_length=1, max_length=MAX_COHORTS)]
    view: CoxView


# --- A pack's analysis (D341) -------------------------------------------------------------------


class PackParams(DocModel):
    """The parameters of a view of a pack's analysis (D341): the variables each of its ``column``
    requirements takes, by role, at most ``MAX_VARIABLES`` in all, and its ``options``, which
    the schema its entry declares as ``params`` checks as they are written."""

    columns: (
        Annotated[
            dict[
                Identifier,
                Annotated[
                    list[Variable],
                    Field(min_length=1, max_length=MAX_VARIABLES),
                    LimitName(VARIABLES),
                ],
            ],
            Field(max_length=MAX_VARIABLES),
            LimitName(VARIABLES),
            map_cap(MAX_VARIABLES),
        ]
        | None
    ) = None
    """The variables of each ``column`` requirement, in the order its inputs give them."""
    endpoints: (
        Annotated[
            dict[Identifier, EndpointId],
            Field(max_length=MAX_VARIABLES),
            LimitName(VARIABLES),
            map_cap(MAX_VARIABLES),
        ]
        | None
    ) = None
    """The endpoint each of its ``endpoint`` requirements reads, by role; a role not given reads
    the one usable endpoint that meets it (D352)."""
    options: dict[ParamKey, DocumentJson] | None = None
    """What else the analysis takes, as its entry's ``params`` schema has it."""


__all__ = [
    "BINS_OF_A_RANGE",
    "EXCLUDE",
    "EXISTENCE_AGGREGATES",
    "MAX_COX_TERMS",
    "NUMERIC_AGGREGATES",
    "Aggregate",
    "CategoryComparison",
    "CategoryContrast",
    "CategoryDistribution",
    "CategoryRows",
    "CategoryShare",
    "ColumnComparison",
    "ColumnDistribution",
    "ColumnSummary",
    "ColumnsParams",
    "ColumnsPosition",
    "ColumnsValues",
    "ColumnsView",
    "CovariateForm",
    "CovariateTest",
    "CoxLift",
    "CoxParams",
    "CoxPosition",
    "CoxTerm",
    "CoxValues",
    "CoxView",
    "Curve",
    "CurveStep",
    "Direction",
    "DistributionParams",
    "DistributionPosition",
    "DistributionValues",
    "Edges",
    "ExistenceParams",
    "ExistencePosition",
    "ExistenceValues",
    "ExistenceView",
    "Family",
    "Histogram",
    "HistogramBin",
    "KeyPart",
    "Landmark",
    "LargeInteger",
    "MembersParams",
    "MembersPosition",
    "MembersValues",
    "MembershipDistribution",
    "ModelTest",
    "NoViewValues",
    "NumberComparison",
    "NumberDistribution",
    "NumberRows",
    "NumberSummary",
    "PackParams",
    "PredicateContrast",
    "PredicateCovariate",
    "PredicateShare",
    "SurvivalMedian",
    "SurvivalParams",
    "SurvivalPosition",
    "SurvivalValues",
    "SurvivalView",
    "Time",
    "Variable",
]
