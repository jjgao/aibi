"""What ends of what is set where a table's rows would be counted that the importer's own reading
makes a coverage's (``store.keeping``, SPEC D482), beside what is the operator's own there:
that accounts for nothing, and does not hide what does. The rest is held through the server
(``tests/core/operator/test_keep_hiding*.py``).

Mutants: the coverage left out of what makes a table no unit; its relationship out of what it is
about; what nothing accounts for shown in silence; an operator's derived columns left out of what
names rows; asked again of what is derived from an identifier since before; that a parent, its
columns, a relationship or a coverage tell whether a column does."""

import pytest
from tests.core.store.test_carry import asserted, column, described, release, table

from aibi.core.engine.data import PRESENT
from aibi.core.schema.descriptors import Descriptor
from aibi.core.store.build import Built
from aibi.core.store.keeping import Settings
from aibi.core.store.manifest import Manifest
from aibi.core.store.tables import ColumnReport
from aibi.core.store.tombstones import Tombstone

LISTED = {
    "relationship": "rel:c.p_id",
    "parents": {"table": "listed", "parent_columns": {"id": "p_id"}},
}
AGE, EMPTY = (
    asserted(column("p.age", "date"), "/fields/datatype", "number"),
    ColumnReport({}, {}, ()),
)
"""Something that is moved, on a column without a cell: it accounts for nothing."""


def _links(name: str, parent: str = "id") -> Descriptor:
    fields = {"child_table": "p", "child_columns": [name], "parent_table": "q"}
    fields |= {"parent_columns": [parent], "cardinality": "many-to-one"}
    return described("relationship", f"rel:p.{name}", fields)


@pytest.mark.parametrize("removed", ["cov:c.p_id", "rel:c.p_id"])
@pytest.mark.parametrize("moved", [True, False])
def test_what_makes_a_table_no_unit_is_asked_for_beside_what_does_not(
    removed: str, moved: bool
) -> None:
    listed = table("listed", ["p_id"])
    imported = release(
        listed,
        column("listed.p_id"),
        column("listed.more"),
        described("coverage", "cov:c.p_id", LISTED),
    )
    own = asserted(listed, "/fields/primary_key", ["p_id", "more"])
    built = [
        own if each.id == "listed" else AGE if each.id == "p.age" else each
        for each in imported
        if each.id not in (removed, "cov:c.p_id")
    ]
    [gone] = [each for each in imported if each.id == removed]
    inferred = {pointer: entry.inferred for pointer, entry in gone.curation.items()}
    if moved:
        field = "/fields/parents" if removed.startswith("cov") else "/fields/cardinality"
        inferred[field] = "another"
    tombstone = Tombstone(removed, "", inferred, 1)
    settings = Settings(built, [tombstone], imported)
    report = ColumnReport({PRESENT: 3}, {}, ())
    reports = {"listed": {"p_id": report, "more": report}, "p": {"age": EMPTY}}
    manifest = Manifest.model_construct()
    assert settings.shows(Built(manifest, reports, frozenset(), tuple(built)), [tombstone]) is moved
    assert [*settings.ends] == ([removed] if moved else [])


def test_where_nothing_set_accounts_for_what_is_shown_all_that_is_moved_ends() -> None:
    """The gate dropped the relationship that hides ``c.p_id``, say, for a reason nobody foresaw. A
    relationship ends whole."""
    link = _links("q_id")
    linked = [link, column("p.q_id"), table("q", ["id"]), column("q.id"), column("q.name")]
    imported = linked + [
        column(each.id, "integer") if each.id in ("c.p_id", "p.age") else each for each in release()
    ]
    built = [
        asserted(column("p.age", "date"), "/fields/datatype", "number")
        if each.id == "p.age"
        else each
        for each in imported
        if each.id != "rel:c.p_id"
    ]
    held = asserted(_links("q_id", "code"), "/fields/parent_columns", ["name"])
    built = [held if each is link else each for each in built]
    settings = Settings(built, [], imported)
    reports = {
        "p": {"age": EMPTY},
        "c": {"p_id": ColumnReport({PRESENT: 3}, {}, ())},
    }
    assert settings.shows(Built(Manifest.model_construct(), reports, frozenset(), tuple(built)), [])
    assert {*settings.ends} == {"p.age/fields/datatype", "rel:p.q_id"}


def test_what_is_derived_from_a_column_that_names_rows_is_asked_for() -> None:
    """The importer's key is of two columns now, so that a value of either tells rows apart, and of
    what an operator derived from one of them (D484). They kept another key, of which it says
    nothing."""
    parts = [column("c.site"), column("c.kind")]
    keyed = [table("c", ["site", "kind"], role="event")]
    imported = [each for each in release(*parts) if each.id != "c"] + keyed
    derived = {"op": "value_map", "input": "kind", "map": {"a": "b"}}
    group = asserted(
        described("column", "c.group", {"datatype": "category"}, inferred=False),
        "/fields/derived",
        derived,
    )
    kept = asserted(table("c", ["site"], role="event"), "/fields/primary_key", ["id"])
    built = [*(kept if each.id == "c" else each for each in imported), group]
    report = ColumnReport({PRESENT: 3}, {}, ())
    reports = {"c": {"site": report, "kind": report, "group": report}}
    settings = Settings(built, [], imported)
    assert settings.shows(Built(Manifest.model_construct(), reports, frozenset(), tuple(built)), [])
    assert [*settings.ends] == ["c/fields/primary_key"]


@pytest.mark.parametrize("says", ["p.id/fields/datatype", "rel:p.id", "cov:p.q_id"])
@pytest.mark.parametrize("moved", [True, False])
def test_what_makes_a_part_of_a_key_name_rows_is_asked_for_beside_what_does_not(
    says: str, moved: bool
) -> None:
    """``c`` is keyed by its parent and a kind. A kind names rows where only some parents can be
    (D484): the parent's column, a relationship of the parent or a coverage of one says so. An
    operator said otherwise, or removed what does. The role that they gave ``c`` has no part."""
    covered = {"relationship": "rel:p.q_id", "parents": "all", "record_filter": {"id": ["a"]}}
    said = {
        "p.id": column("p.id", "boolean"),
        "rel:p.id": _links("id"),
        "cov:p.q_id": described("coverage", "cov:p.q_id", covered),
    }
    name, _, field = says.partition("/")
    child = table("c", ["p_id", "kind"], role="event")
    given = [child if each.id == "c" else each for each in release(column("c.kind", "category"))]
    given += [table("q", ["id"]), column("q.id"), column("p.q_id"), _links("q_id")]
    imported = [each for each in given if each.id != name] + [said[name]]
    built = [
        asserted(each, "/fields/role", "entity")
        if each.id == "c"
        else asserted(column(name, "date" if moved else "boolean"), "/" + field, "string")
        if each.id == name
        else each
        for each in given
    ]
    tombstones: list[Tombstone] = []
    if not field:
        held = {pointer: entry.inferred for pointer, entry in said[name].curation.items()}
        if moved:
            held["/fields/cardinality" if name == "rel:p.id" else "/fields/parents"] = "another"
        tombstones = [Tombstone(name, "", held, 1)]
    report = ColumnReport({PRESENT: 3}, {}, ())
    reports = {"c": {"p_id": report, "kind": report}}
    settings = Settings(built, tombstones, imported)
    made = Built(Manifest.model_construct(), reports, frozenset(), tuple(built))
    assert settings.shows(made, tombstones) is moved
    assert [*settings.ends] == ([says] if moved else [])


@pytest.mark.parametrize("before", [True, False])
def test_what_was_derived_from_an_identifier_is_not_asked_for_again(before: bool) -> None:
    """Only once the column that it is derived from is an identifier, and was none."""
    derived = {"op": "value_map", "input": "kind", "map": {"a": "b"}}
    group = described("column", "c.group", {"datatype": "category"}, inferred=False)
    own = asserted(group, "/fields/derived", derived)
    kept = [column("c.kind", identifier=True), own]
    was = release(*(kept if before else [column("c.kind"), own]))
    imported, built = release(column("c.kind", identifier=True)), release(*kept)
    report = ColumnReport({PRESENT: 3}, {}, ())
    reports = {"c": {"kind": report, "group": report}}
    settings = Settings(was, [], imported)
    made = Built(Manifest.model_construct(), reports, frozenset(), tuple(built))
    assert settings.shows(made, []) is not before
    assert [*settings.ends] == ([] if before else ["c.group"])
