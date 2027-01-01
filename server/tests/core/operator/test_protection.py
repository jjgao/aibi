"""A re-import that would lose what keeps small counts hidden, and an import after every release was
withdrawn (SPEC D472, D451, D237, D239, D470): refused unless the request says exactly what is lost.

**The class.** A base release has one table that declares ``withhold_under_k`` in each way that a
release can (asserted by an operator, imported or proposed by a pack's importer) or not at all, and
one of six disclosure settings, by the pack, by an operator, or by an operator over the pack's. A
new source brings the table under its name, under another (the ``(1)`` of a browser's second copy),
not at all, or not while another table comes, and its importer infers of the flag and of the
settings each of a list of values. ``SETTINGS`` and ``brought`` say by hand what each loses. The
tables and the settings meet in one refusal only by being listed together, so the two halves are
each walked whole against a part of the other: 288 pairs of a base and a source.

What the oracle shares with the rule: nothing of ``disclosure_between``, ``lost`` or
``withheld_tables``. A re-import that was published without ``gives_up`` is held to what the
catalogue's tools serve under a floor, and so is one that gave the table up, which serves its rows,
so that the comparison has something to tell apart.

**What the gate can drop.** The rule reads the release as built. No descriptor of this class is one
that the gate drops: it drops a proposed key (with its grain and role), a proposed member of a
coverage, and a proposed relationship with its coverage (``gate._drop``), and never a table, a
table's flag or the dataset's settings. So no source tells the carry's result from the built one,
and a spy holds which of the two is given
(``test_what_is_judged_is_the_release_as_it_was_built``).

Mutants: ``off`` read as ``on``; ``<`` as ``<=`` on *k*; a *k* that is gone taken as no loss; row
ids the other way round; what is named and not lost let through; one table named taken for all; the
check before ``NO_CHANGE``, before the packs' validators, or after the commit; no check for a pack's
import; ``after_withdrawal`` ignored where nothing was withdrawn; every first import refused; the
flag read only where a *k* is in effect; one path for every table.
"""

import itertools
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
from tests.core.importers.asking import OF_SOURCE, STALE
from tests.core.operator.harness import ADA

import aibi
from aibi.core.catalog.service import Catalog
from aibi.core.importers import run as importing
from aibi.core.importers.files import FileImporter
from aibi.core.schema.catalog import DescribeColumn, DescribeDataset, ListAnalyses
from aibi.core.schema.descriptors import (
    DatasetDescriptor,
    Descriptor,
    TableDescriptor,
    TableSource,
)
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.output import DataSegment, text
from aibi.core.schema.pack_api import (
    ConfinedPath,
    ImportOptions,
    ImportResult,
    Pack,
    PackManifest,
    PackRegistry,
    ReleaseView,
)
from aibi.core.schema.refusals import Refusal
from aibi.core.store.build import Built
from aibi.core.store.manifest import Manifest
from aibi.core.store.protection import Held, unsaid

Server = Any
MakeServer = Any
Json = dict[str, Any]

FLAG = "/fields/withhold_under_k"
AT_K = "/descriptors/dataset/fields/disclosure/min_cell_count"
AT_ROWS = "/descriptors/dataset/fields/disclosure/allow_row_ids"
FLOOR = 5
BY = "importer:ledger@1.0.0"


def route(operation: str, dataset: str = "d") -> str:
    return f"/operator/datasets/{dataset}/{operation}"


def codes(response: Any) -> list[tuple[str, str | None]]:
    return [(refusal["code"], refusal["path"]) for refusal in response.json()["refusals"]]


def words(refusal: Json) -> str:
    return "".join(part.get("text", f"[{part.get('data')}]") for part in refusal["message"])


def labels(server: Server, dataset: str = "d") -> list[tuple[int, bool]]:
    return [(found.label, found.withdrawn) for found in server.store.labels(dataset)]


def set_(descriptor: str, pointer: str, value: Any) -> Json:
    return {"op": "set", "descriptor": descriptor, "pointer": pointer, "value": value}


# --- A pack that infers the flag and the settings ------------------------------------------------


@dataclass
class Ledger:
    """The core's file importer, with a flag for each table named here and the dataset's settings,
    each as this pack's own inference; ``refusing`` makes its validator refuse a release."""

    flags: dict[str, tuple[bool, str]] = field(default_factory=dict[str, tuple[bool, str]])
    """By table: the value, and the status it is inferred with."""
    settings: Json | None = None
    refusing: bool = False

    def import_source(self, source: ConfinedPath, options: ImportOptions) -> ImportResult:
        result = FileImporter().import_source(source, options)
        return replace(result, descriptors=[self.told(d, options.at) for d in result.descriptors])

    def told(self, descriptor: Descriptor, at: str) -> Descriptor:
        written: Json = descriptor.model_dump(mode="json", exclude_unset=True)

        def infer(name: str, value: Any, status: str = "imported") -> None:
            written["fields"][name] = value
            entry = {"status": status, "by": BY, "at": at, "inferred": value}
            written["curation"][f"/fields/{name}"] = entry

        if isinstance(descriptor, DatasetDescriptor):
            infer("packs", ["ledger"])
            if self.settings is not None:
                infer("disclosure", self.settings)
            return DatasetDescriptor.model_validate(written)
        if isinstance(descriptor, TableDescriptor) and descriptor.id in self.flags:
            infer("withhold_under_k", *self.flags[descriptor.id])
            return TableDescriptor.model_validate(written)
        return descriptor

    def validate_source(self, source: Any, result: ImportResult) -> list[Refusal]:
        return []

    def validate_descriptors(self, release: ReleaseView) -> list[Refusal]:
        if not self.refusing:
            return []
        return [Refusal(code="ledger.UNBALANCED", path=None, message=[text("Unbalanced")])]


def registry(ledger: Ledger) -> PackRegistry:
    pack = Pack(
        manifest=PackManifest(
            id="ledger", version="1.0.0", results_version=1, requires_core=">=0.0.1"
        ),
        importer=ledger,
        validator=ledger,
    )
    return PackRegistry([pack], core_version=aibi.__version__)


@dataclass
class Desk:
    """A server with the pack, and a source of ``sites`` and any other tables, each written anew
    with rows of its own so that no two re-imports give one release."""

    server: Server
    ledger: Ledger
    turn: Iterator[int] = field(default_factory=itertools.count)

    def source(self, **tables: str) -> Json:
        """A directory of ``sites.csv`` and ``tables``, by file name: ``visits`` or ``crews``."""
        number = next(self.turn)
        directory = self.server.imports / f"source{number}"
        directory.mkdir()
        rows = "".join(f"s{n},Site {n % 3} {number},{n}\n" for n in range(8))
        (directory / "sites.csv").write_text("site_id,name,plots\n" + rows)
        for name, what in tables.items():
            written = VISITS if what == "visits" else CREWS
            (directory / f"{NAMED.get(name, name)}.csv").write_text(written)
        return {"source": {"path": str(directory)}, "pack": "ledger"}

    def send(self, body: Json, operation: str = "reimport") -> Any:
        return self.server.post(route(operation), body)


VISITS = "visit_id,site_id,mood\n" + "".join(f"v{n},s{n % 8},{'ab'[n % 2]}\n" for n in range(12))
CREWS = "crew_id,size\n" + "".join(f"c{n},{n % 4}\n" for n in range(9))
NAMED = {"visits_1": "visits (1)"}
"""The file of each table that does not have the table's name."""


@pytest.fixture
def desk(make_server: MakeServer) -> Desk:
    ledger = Ledger()
    return Desk(make_server(registry=registry(ledger)), ledger)


# --- The class, enumerated -----------------------------------------------------------------------

FLAGS: tuple[str, ...] = ("none", "asserted", "imported", "proposed")
"""How the base's table ``visits`` declares ``withhold_under_k: true``."""
K5, K5_NO_ROWS = {"min_cell_count": 5}, {"min_cell_count": 5, "allow_row_ids": False}
INFERRED: dict[str, Json | None] = {
    "silent": None,
    "3": {"min_cell_count": 3},
    "4": {"min_cell_count": 4},
    "5": K5,
    "10": {"min_cell_count": 10},
    "5 without row ids": K5_NO_ROWS,
}
"""What the importer infers of the settings from a new source."""
BASES: dict[str, tuple[Json | None, Json | None]] = {
    "unset": (None, None),
    "pack's 5": (K5, None),
    "pack's 5 without row ids": (K5_NO_ROWS, None),
    "operator's 5": (None, K5),
    "operator's 5 without row ids": (None, K5_NO_ROWS),
    "operator's 10 over the pack's 5": (K5, {"min_cell_count": 10}),
}
"""The base's settings: what the pack inferred, and what an operator then set."""
SETTINGS: dict[str, tuple[str, ...]] = {
    # The new source's importer says:  silent       3         4         5       10     5, no row ids
    "unset": ("", "", "", "", "", ""),
    "pack's 5": ("k", "k", "k", "", "", ""),
    "pack's 5 without row ids": ("k rows", "k rows", "k rows", "rows", "rows", ""),
    "operator's 5": ("", "", "", "", "", ""),
    "operator's 5 without row ids": ("", "", "", "", "", ""),
    "operator's 10 over the pack's 5": ("k", "k", "k", "", "", "k"),
}
"""What is lost of the settings, by hand from D239: an operator's own setting, which no importer
inferred, is carried; another is carried where the inference is the one before, and is replaced or
removed where it is not, whatever an operator set over it."""
BROUGHT: dict[str, dict[str, str]] = {
    "the same": {"visits": "visits"},
    "renamed": {"visits_1": "visits"},
    "gone": {},
    "another": {"crews": "crews"},
}
"""The tables of a new source beside ``sites``."""
PROPOSED: tuple[bool | None, ...] = (None, True, False)
"""What the importer infers of the flag on the table that the new source brings."""


COMES = {"renamed": "visits_1", "another": "crews"}
"""The table that comes in place of the withheld one, by id: the same rows, or any others."""


def names(flag: str, brought: str, proposed: bool | None) -> list[str]:
    """What has to be named: a table that is lost, and what comes in its place unless the importer
    withholds that, since nothing says that it is not the lost one's."""
    if not loses(flag, brought):
        return []
    return ["visits", *([COMES[brought]] if brought in COMES and proposed is not True else [])]


def loses(flag: str, brought: str) -> bool:
    """Whether the table is lost: it was flagged, and the source has no table of its name. Of the
    same name it keeps the flag whatever the importer infers now (D451)."""
    return flag != "none" and brought != "the same"


Pair = tuple[str, str, str, bool | None, str]
_TABLES = [
    (brought, proposed)
    for brought in BROUGHT
    for proposed in (PROPOSED if BROUGHT[brought] else PROPOSED[:1])
]
PAIRS: list[Pair] = list(
    dict.fromkeys(
        [
            (flag, base, brought, proposed, inferred)
            for flag, (brought, proposed) in itertools.product(FLAGS, _TABLES)
            for base, inferred in (
                ("unset", "silent"),
                ("pack's 5", "5"),
                ("pack's 5", "3"),
                ("pack's 5 without row ids", "silent"),
            )
        ]
        + [
            (flag, base, brought, None, inferred)
            for flag, brought in itertools.product(("none", "asserted"), ("the same", "renamed"))
            for base, inferred in itertools.product(BASES, INFERRED)
        ]
    )
)
GROUPS = sorted({(flag, base) for flag, base, *_ in PAIRS})


def based(desk: Desk, flag: str, base: str) -> None:
    """Publish the base: ``visits`` flagged as ``flag`` says, and the settings ``base``."""
    inferred, by_operator = BASES[base]
    desk.ledger.settings = inferred
    desk.ledger.flags = {} if flag in ("none", "asserted") else {"visits": (True, flag)}
    assert desk.send(desk.source(visits="visits"), "import").status_code == 200
    edits: list[Json] = []
    if flag == "asserted":
        edits.append(set_("visits", FLAG, True))
    if by_operator is not None:
        edits.append(set_("dataset", "/fields/disclosure", by_operator))
    if edits:
        desk.server.curate("d", *edits)


@dataclass(frozen=True)
class Served:
    """What the catalogue's tools serve under a floor of the visits' table, whatever its id is: the
    parts of its answers that hold a count or a value of its rows."""

    counted: bool
    distributed: bool
    unit: bool


def served(server: Server, packs: PackRegistry) -> dict[str, Served]:
    """By table that has the visits' columns; found by the columns and not by the flag."""
    catalog = Catalog(server.store, registry=packs, floor=FLOOR)
    found: dict[str, Served] = {}
    for table in catalog.describe_dataset(DescribeDataset(dataset="d")).tables:
        columns = [column.id for column in table.columns]
        if f"{table.id}.mood" not in columns:
            continue
        shown = [
            catalog.describe_column(DescribeColumn(dataset="d", column=column)).statistics
            for column in columns
        ]
        listed = catalog.list_analyses(ListAnalyses(dataset="d", unit=table.id)).applicable
        assert listed
        found[table.id] = Served(
            table.rows.count is not None,
            any(each.distribution.kind != "none" for each in shown),
            any("unit" not in each.missing for each in listed),
        )
    return found


HIDDEN, SHOWN = Served(False, False, False), Served(True, True, True)


def exact(tables: list[str], disclosure: bool) -> Json:
    return {"gives_up": {"tables": tables, "disclosure": disclosure}}


@pytest.mark.parametrize(("flag", "base"), GROUPS, ids=lambda given: str(given))
def test_a_loss_is_published_only_where_the_request_says_exactly_what_it_is(
    desk: Desk, flag: str, base: str
) -> None:
    packs = desk.server.services.registry
    based(desk, flag, base)
    before = served(desk.server, packs)
    assert before == {"visits": SHOWN if flag == "none" else HIDDEN}
    for _, _, brought, proposed, inferred in (p for p in PAIRS if p[:2] == (flag, base)):
        what = SETTINGS[base][list(INFERRED).index(inferred)]
        table = loses(flag, brought)
        desk.ledger.settings = INFERRED[inferred]
        came = next(iter(BROUGHT[brought]), None)
        desk.ledger.flags = (
            {} if came is None or proposed is None else {came: (proposed, "imported")}
        )
        body = desk.source(**BROUGHT[brought])
        lost: list[tuple[str, str | None]] = []
        if "rows" in what.split():
            lost.append(("PROTECTION_LOST", AT_ROWS))
        if "k" in what.split():
            lost.append(("PROTECTION_LOST", AT_K))
        if table:
            named = names(flag, brought, proposed)
            flags = [("PROTECTION_LOST", f"/descriptors/{each}{FLAG}") for each in sorted(named)]
            lost = sorted([*lost, *flags], key=lambda each: str(each[1]))
        else:
            named = list[str]()
        asked: list[tuple[Json, list[tuple[str, str | None]]]] = []
        published_so_far = labels(desk.server)
        if lost:
            asked += [(body, lost), ({**body, "gives_up": {}}, lost)]
        # Too little: one of the two losses alone.
        settings = [each for each in lost if each[1] in (AT_K, AT_ROWS)]
        if table and what:
            asked += [
                ({**body, **exact(named, False)}, settings),
                ({**body, **exact([], True)}, [each for each in lost if each not in settings]),
            ]
        # Too much: a table that is not lost, or the settings where none is.
        spare = "sites" if table or flag == "none" else "visits"
        extra = ("INVALID_VALUE", f"/gives_up/tables/{len(named)}")
        asked.append(({**body, **exact([*named, spare], bool(what))}, [extra]))
        if not what:
            extra = ("INVALID_VALUE", "/gives_up/disclosure")
            asked.append(({**body, **exact(named, True)}, [extra]))
        at = (brought, proposed, inferred)
        for given, expected in asked:
            refused = desk.send(given)
            assert (refused.status_code, codes(refused)) == (
                409 if expected[0][0] == "PROTECTION_LOST" else 422,
                expected,
            ), at
        assert labels(desk.server) == published_so_far, at
        said = {**body, **exact(named, bool(what))} if lost else body
        published = desk.send(said)
        assert published.status_code == 200, (at, published.text)
        after = served(desk.server, packs)
        kept = HIDDEN if flag != "none" or proposed is True else SHOWN
        if brought == "the same":
            assert after == {"visits": kept}, at
        elif brought == "renamed":
            assert after == {"visits_1": HIDDEN if proposed is True else SHOWN}, at
        else:
            assert after == {}, at
        if not lost and flag != "none":
            assert set(after.values()) == {HIDDEN}, at
        # The base is the latest again: a withdrawal of what replaced it.
        withdrawal = {"release": published.json()["label"]}
        assert desk.server.post(route("withdraw"), withdrawal).status_code == 200


def test_the_class_is_whole() -> None:
    """Every state of each half is in it, and every outcome."""
    assert len(PAIRS) == 288
    for position, domain in enumerate((FLAGS, BASES, BROUGHT, PROPOSED, INFERRED)):
        assert {pair[position] for pair in PAIRS} == set(domain)
    found = {
        (loses(flag, brought), SETTINGS[base][list(INFERRED).index(inferred)])
        for flag, base, brought, _, inferred in PAIRS
    }
    assert found == set(itertools.product((True, False), ("", "k", "rows", "k rows")))


# --- The core's importer, and whatever k is in effect --------------------------------------------


def test_a_flag_is_lost_where_no_count_is_hidden_yet(server: Server, sites: Path) -> None:
    """No *k*, no floor: nothing is withheld now, and the flag still counts once one is set."""
    server.import_("d", sites)
    server.curate("d", set_("visits", FLAG, True))
    assert server.services.registry is None
    (sites / "visits.csv").rename(sites / "visits (1).csv")
    body = {"source": {"path": str(sites)}}
    refused = server.post(route("reimport"), body)
    assert (refused.status_code, codes(refused)) == (
        409,
        [("PROTECTION_LOST", f"/descriptors/{each}{FLAG}") for each in ("visits", "visits_1")],
    )
    published = server.post(route("reimport"), {**body, **exact(["visits", "visits_1"], False)})
    assert published.status_code == 200, published.text


def test_what_is_judged_is_the_release_as_it_was_built(
    server: Server, sites: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The gate drops nothing of this class (the module's docstring), so a spy holds which of the
    carry's descriptors and the built release's is given: those of the release, by identity."""
    built: list[Built] = []
    given: list[Any] = []
    making = server.store.import_release

    def import_release(*args: Any, **named: Any) -> Built:
        built.append(making(*args, **named))
        return built[-1]

    def judged(before: Any, after: Any, *others: Any) -> list[Refusal]:
        given.append(after)
        return unsaid(before, after, *others)

    server.import_("d", sites)
    monkeypatch.setattr(server.store, "import_release", import_release)
    monkeypatch.setattr(importing, "unsaid", judged)
    (sites / "more.csv").write_bytes(b"more_id\n1\n")
    assert server.post(route("reimport"), {"source": {"path": str(sites)}}).status_code == 200
    assert len(given) == len(built) == 1
    assert given[0].descriptors is built[0].descriptors
    assert given[0].manifest is built[0].manifest


# --- The words -----------------------------------------------------------------------------------

KEPT = "A table that comes under another name is not withheld. To publish without it, name it in "
NAMES: dict[str, tuple[TableSource | None, str | None, str]] = {
    "file": (
        TableSource(kind="file", name="t", original_name="Visits.csv"),
        "Visits",
        "A table is found again by its name, here [Visits], which is that of its file, "
        "[Visits.csv], without the extension: give the file that name to keep the table and its "
        "setting. ",
    ),
    "sheet of the only workbook": (
        TableSource(kind="sheet", name="t", original_name="Visits 2026"),
        "Visits 2026",
        "A table is found again by its name, here [Visits 2026], which is its sheet's, in a "
        "workbook that is the whole source: send the workbook alone, with that name for the "
        "sheet, to keep the table and its setting. ",
    ),
    "sheet beside other files": (
        TableSource(kind="sheet", name="t", original_name="Visits 2026"),
        "study Visits 2026",
        "A table is found again by its name, here [study Visits 2026], which is its workbook's "
        "name without the extension, and then its sheet's, in a source of more than one file. "
        "The sheet was [Visits 2026]: give both the names they had, and send the workbook with "
        "another file, to keep the table and its setting. ",
    ),
    "database": (
        TableSource(kind="database", name="t", original_name="VISITS"),
        "VISITS",
        "A table is found again by its name, here [VISITS], which it has in the database: give "
        "it that name there to keep the table and its setting. ",
    ),
    "pack": (
        TableSource(kind="pack", name="t", original_name="visits block"),
        "Visits",
        "A table is found again by its name, and this one came from [visits block] of what a pack "
        "read: give it that name there to keep the table and its setting. ",
    ),
    "no source": (None, "Visits", ""),
    "no name": (TableSource(kind="file", name="t", original_name="Visits.csv"), None, ""),
}


def table(
    identifier: str, source: TableSource | None, *, flag: bool | None, name: str | None = None
) -> TableDescriptor:
    entry: Json = {"status": "imported", "by": BY, "at": "2026-01-01T00:00:00Z"}
    named = entry if name is None else {**entry, "inferred": name}
    fields: Json = {}
    if source is not None:
        fields["source"] = source.model_dump(mode="json", exclude_unset=True)
    if flag is not None:
        fields["withhold_under_k"] = flag
    return TableDescriptor.model_validate(
        {
            "kind": "table",
            "id": identifier,
            "version": 1,
            "label": identifier,
            "fields": fields,
            "curation": {
                "/label": named,
                **{f"/fields/{each}": {**entry, "inferred": fields[each]} for each in fields},
            },
        }
    )


def told(
    before: list[TableDescriptor], built: list[TableDescriptor], given: GivesUp | None = None
) -> list[Refusal]:
    """The rule's refusals between two releases of descriptors alone."""
    manifest = Manifest(dataset="d", descriptors="0" * 64)
    return unsaid(Held(before, manifest), Held(built, manifest), given or GivesUp(), {})


def said(refusal: Refusal) -> str:
    return "".join(
        f"[{part.data}]" if isinstance(part, DataSegment) else part.text for part in refusal.message
    )


@pytest.mark.parametrize("kind", NAMES)
def test_a_table_that_is_gone_is_told_with_the_name_that_keeps_it_first(kind: str) -> None:
    """By the name that a re-import matches, its ``/label`` inference, and not by its label."""
    source, name, keeps = NAMES[kind]
    [refusal] = told([table("t", source, flag=True, name=name)], [])
    assert (refusal.code, refusal.path) == ("PROTECTION_LOST", f"/descriptors/t{FLAG}")
    assert said(refusal) == (
        "The release this replaces withholds the table [t] whole under a disclosure setting, and "
        f"the re-import has no table of that id. {keeps}{KEPT}gives_up.tables. Nothing was "
        "published"
    )


@pytest.mark.parametrize("flag", [None, False])
def test_a_table_that_is_there_without_its_flag_is_told_so(flag: bool | None) -> None:
    """No re-import makes one today, since the carry keeps the flag (D451): the rule reads the
    release and does not rest on that."""
    source = NAMES["file"][0]
    [refusal] = told([table("t", source, flag=True)], [table("t", source, flag=flag)])
    assert said(refusal) == (
        "The release this replaces withholds the table [t] whole under a disclosure setting, and "
        "the re-import's does not declare it. An operator sets it in a curation session. To "
        "publish without it, name it in gives_up.tables. Nothing was published"
    )


def test_a_flag_off_a_shared_name_is_one_refusal_for_each_table() -> None:
    """The table that lost its flag is told so, once, and the other of its name by itself."""
    source = NAMES["file"][0]
    before = [table("t", source, flag=True, name="Visits")]
    built = [table(name, source, flag=None, name="Visits") for name in ("t", "t_2")]
    found = {refusal.path: said(refusal) for refusal in told(before, built)}
    assert list(found) == [f"/descriptors/{name}{FLAG}" for name in ("t", "t_2")]
    assert "does not declare it" in found[f"/descriptors/t{FLAG}"]
    assert "here [Visits.csv], which would have the id [t_2]" in found[f"/descriptors/t_2{FLAG}"]
    assert told(before, built, GivesUp(tables=["t_2", "t"])) == []
    # Of a name that no other has, a table that comes beside it is named all the same.
    own = table("own", source, flag=None, name="own")
    found = {refusal.path: said(refusal) for refusal in told(before, [built[0], own])}
    assert list(found) == [f"/descriptors/{name}{FLAG}" for name in ("t", "own")]
    assert "the re-import's does not declare it. So any" in found[f"/descriptors/own{FLAG}"]


def test_all_of_a_name_withheld_are_not_asked_to_be_withheld() -> None:
    """Of two of a name, both withheld, in a source whose places are not recorded: a table that
    comes with them is named, and what is said is to send it after them."""
    source = NAMES["file"][0]
    before = [table(each, source, flag=True, name="Visits") for each in ("t", "t_2")]
    assert told(before, before) == []
    new = table("own", source, flag=None, name="own")
    [refusal] = told(before, [*before, new])
    assert "in a curation session" not in said(refusal)
    assert "send the source again" not in said(refusal)
    assert "had, and what is new in a re-import after. " in said(refusal)


@pytest.mark.parametrize("kind", ["file", "pack"])
def test_a_source_that_kept_its_name_is_not_asked_for_it(kind: str) -> None:
    """A pack that gives a table another label at each re-import: what it came from is there under
    the name it had, so the words do not ask for that name; where it is not there, they do."""
    source, _, keeps = NAMES[kind]
    before = [table("t", source, flag=True, name="week 1")]
    [gone] = told(before, [table("u", source, flag=True, name="week 2")])
    assert "to keep the table and its setting" not in said(gone)
    [moved] = told(before, [table("t", source, flag=True, name="2"), table("u", None, flag=None)])
    assert source is not None
    assert f"[{source.original_name}] would have that id" in said(moved)
    assert "to keep the table and its setting" not in said(moved)
    [other] = told(before, [table("u", NAMES["database"][0], flag=True, name="week 2")])
    assert keeps.partition(", which")[2] in said(other)
    assert "to keep the table and its setting" in said(other)


def test_the_withheld_table_that_a_refusal_is_about() -> None:
    """Of two that are not accounted for, the one of the new table's own name, and else the
    first; a table that nothing was read from is nobody's copy."""
    source = NAMES["file"][0]
    before = [table(each, source, flag=True, name=name) for each, name in (("a", "A"), ("b", "B"))]
    built = [table(each, source, flag=None, name=name) for each, name in (("x", "B"), ("y", "Y"))]
    about = {
        refusal.path: next(part.data for part in refusal.message if isinstance(part, DataSegment))
        for refusal in told(before, built, GivesUp(tables=["a", "b"]))
    }
    assert about == {f"/descriptors/x{FLAG}": "b", f"/descriptors/y{FLAG}": "a"}
    # Nor is it one that was shown because another was that nothing was read from.
    shown = table("s", source, flag=None, name="S")
    found = told([*before, shown], [*built, shown], GivesUp(tables=["a", "b"]))
    assert [refusal.path for refusal in found] == list(about)


def test_the_words_of_the_settings_and_of_a_name_that_loses_nothing(desk: Desk) -> None:
    based(desk, "asserted", "pack's 5 without row ids")
    desk.ledger.settings = {"min_cell_count": 3}
    lowered = {found["path"]: words(found) for found in desk.send(desk.source()).json()["refusals"]}
    assert lowered.pop(f"/descriptors/visits{FLAG}")
    assert lowered == {
        AT_K: "The dataset's min_cell_count is [5] in the release this replaces and would be [3]. "
        "To publish so, give gives_up.disclosure. Nothing was published" + OF_SOURCE,
        AT_ROWS: "The release this replaces does not allow row ids, and this one would. To publish "
        "so, give gives_up.disclosure. Nothing was published" + OF_SOURCE,
    }
    desk.ledger.settings = None
    gone = desk.send(desk.source(visits="visits")).json()["refusals"]
    [k] = [words(found) for found in gone if found["path"] == AT_K]
    assert "is [5] in the release this replaces and would not be set. " in k
    desk.ledger.settings = K5_NO_ROWS
    idle = desk.send({**desk.source(visits="visits"), **exact(["visits"], True)})
    assert {found["path"]: words(found) for found in idle.json()["refusals"]} == {
        "/gives_up/tables/0": "The re-import does not lose the table's withhold_under_k: "
        "[visits]. Name only what is given up. Nothing was published",
        "/gives_up/disclosure": "The re-import neither lowers the dataset's min_cell_count nor "
        "allows its row ids. Name only what is given up. Nothing was published",
    }


# --- The request ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("given", "found"),
    [
        ({"tables": ["a", "b", "a", "a"]}, [("DUPLICATE_ENTRY", 2), ("DUPLICATE_ENTRY", 3)]),
        ({"tables": ["Visits"]}, [("INVALID_VALUE", 0)]),
        ({"tables": "visits"}, [("WRONG_TYPE", None)]),
        ({"tables": [f"t{n}" for n in range(10_001)]}, [("LIMIT_EXCEEDED", None)]),
    ],
    ids=["twice", "no id", "no list", "too many"],
)
def test_the_tables_given_up_are_a_list_of_ids_each_once(
    server: Server, sites: Path, given: Json, found: list[tuple[str, int | None]]
) -> None:
    server.import_("d", sites)
    refused = server.post(route("reimport"), {"source": {"path": str(sites)}, "gives_up": given})
    at = "/gives_up/tables"
    assert refused.status_code == 422
    assert codes(refused) == [(code, at if n is None else f"{at}/{n}") for code, n in found]


def test_each_request_takes_its_own_member_alone(server: Server, sites: Path) -> None:
    source = {"source": {"path": str(sites)}}
    refused = server.post(route("import"), {**source, "gives_up": {}})
    assert codes(refused) == [("UNKNOWN_MEMBER", "/gives_up")]
    server.import_("d", sites)
    refused = server.post(route("reimport"), {**source, "after_withdrawal": False})
    assert codes(refused) == [("UNKNOWN_MEMBER", "/after_withdrawal")]
    for member, value in (("disclosure", "true"), ("disclosure", 1), ("disclosures", True)):
        refused = server.post(route("reimport"), {**source, "gives_up": {member: value}})
        assert [path for _, path in codes(refused)] == [f"/gives_up/{member}"]
    for value in ("true", 1):
        refused = server.post(route("import", "e"), {**source, "after_withdrawal": value})
        assert [path for _, path in codes(refused)] == ["/after_withdrawal"]


# --- An import after a withdrawal ----------------------------------------------------------------

ANEW: dict[str, tuple[tuple[int, Any], tuple[int, Any]]] = {
    # The dataset:        without after_withdrawal            with it
    "never published": (
        (200, 1),
        (422, [("INVALID_VALUE", "/after_withdrawal")]),
    ),
    "published": (
        (409, [("DATASET_EXISTS", None)]),
        (409, [("DATASET_EXISTS", None)]),
    ),
    "one of two withdrawn": (
        (409, [("DATASET_EXISTS", None)]),
        (409, [("DATASET_EXISTS", None)]),
    ),
    "all withdrawn": (
        (409, [("PROTECTION_LOST", "/after_withdrawal")]),
        (200, 4),
    ),
}


@pytest.mark.parametrize("said_so", [False, True])
@pytest.mark.parametrize("dataset", ANEW)
def test_an_import_says_whether_every_release_was_withdrawn(
    server: Server, sites: Path, dataset: str, said_so: bool
) -> None:
    """Imported so, the dataset has neither the count nor the flag that its releases had."""
    if dataset != "never published":
        server.import_("d", sites)
    if dataset in ("one of two withdrawn", "all withdrawn"):
        server.curate("d", set_("visits", FLAG, True))
        server.curate("d", set_("dataset", "/fields/disclosure", K5_NO_ROWS))
        assert server.post(route("withdraw"), {"release": 1}).status_code == 200
    if dataset == "all withdrawn":
        for label in (2, 3):
            assert server.post(route("withdraw"), {"release": label}).status_code == 200
    body: Json = {"source": {"path": str(sites)}}
    before = labels(server)
    answer = server.post(route("import"), {**body, "after_withdrawal": True} if said_so else body)
    status, expected = ANEW[dataset][said_so]
    assert answer.status_code == status, answer.text
    if status != 200:
        assert codes(answer) == expected
        assert labels(server) == before
        return
    assert answer.json()["label"] == expected
    held = server.store.descriptors(server.store.latest("d").manifest)
    declared = {name for found in held for name in found.curation}
    assert not declared & {FLAG, "/fields/disclosure"}
    [detail] = audited(server, "import")[-1:]
    assert detail.get("after_withdrawal") == (True if said_so else None)
    assert ("after_withdrawal" in detail) == said_so


def test_the_words_of_an_import_that_does_not_say_so(server: Server, sites: Path) -> None:
    body = {"source": {"path": str(sites)}}
    refused = server.post(route("import"), {**body, "after_withdrawal": True})
    assert words(refused.json()["refusals"][0]) == (
        "The dataset has no withdrawn release. Nothing was published"
    )
    server.import_("d", sites)
    assert server.post(route("withdraw"), {"release": 1}).status_code == 200
    refused = server.post(route("import"), body)
    assert words(refused.json()["refusals"][0]) == (
        "Every release of the dataset was withdrawn. An import starts anew: without their "
        "curation, min_cell_count and withheld tables, which the server does not keep. To import "
        "so, give after_withdrawal. Nothing was published"
    )


# --- The order of the refusals -------------------------------------------------------------------


@pytest.fixture
def reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Every read of a source, by the dataset it was for."""
    found: list[str] = []
    reading = FileImporter.read_source

    def read_source(self: FileImporter, source: Any, options: Any) -> Any:
        found.append(options.dataset)
        return reading(self, source, options)

    monkeypatch.setattr(FileImporter, "read_source", read_source)
    return found


def test_each_refusal_of_a_re_import_stands_before_the_next(desk: Desk, reads: list[str]) -> None:
    """Two of each neighbouring pair hold at once, and the first is the one that is told: the
    conflict; what the base alone makes false; the source; the carry; ``NO_CHANGE``; the packs'
    validators; what is lost; then the commit (D470's list before the first). What the carry cannot
    keep of what an operator set is told with what is lost, in one answer (D482)."""
    based(desk, "asserted", "pack's 5")
    server = desk.server
    other = "sha256:" + "0" * 64
    unread = server.imports / "sites.bin"
    unread.write_bytes(b"\x00\x01")
    unreadable = {"source": {"path": str(unread)}}
    named = {**exact(["visits"], True), "read": other}
    reads.clear()
    assert codes(desk.send({**unreadable, **named, "expected": other})) == [("CONFLICT", None)]
    assert reads == []
    assert codes(desk.send({**unreadable, **named})) == [("UNSUPPORTED_FORMAT", None)]
    assert reads == ["d"]
    # The carry cannot keep a column whose id a source column takes, and the table's flag is lost.
    derived = {
        "op": "put",
        "descriptor": {
            "kind": "column",
            "id": "sites.size",
            "label": "Size",
            "fields": {
                "datatype": "number",
                "derived": {"op": "arith", "operator": "*", "args": ["plots", 2]},
            },
        },
    }
    made = put_derived(server, derived)
    taken = desk.source()
    directory = Path(taken["source"]["path"])
    (directory / "sites.csv").write_text("site_id,name,plots,size\ns1,North,3,6\n")
    assert codes(desk.send(taken)) == [
        ("CURATION_MOVED", "/descriptors/sites.size"),
        ("PROTECTION_LOST", "/descriptors/visits/fields/withhold_under_k"),
    ]
    assert server.post(route("withdraw"), {"release": made}).status_code == 200


@pytest.mark.parametrize("disclosure", [False, True])
@pytest.mark.parametrize("tables", [(), ("sites",), ("visits_2", "visits")], ids=str)
@pytest.mark.parametrize("base", ["unset", "pack's 5"])
@pytest.mark.parametrize("flag", ["none", "asserted"])
def test_what_the_base_alone_makes_false_is_refused_before_the_source_is_read(
    desk: Desk, reads: list[str], flag: str, base: str, tables: tuple[str, ...], disclosure: bool
) -> None:
    """The settings, where the release replaced declares none; and any table, where it withholds
    none. Where it withholds one, a new table of its name can come under any id, so none is false
    before the source is read. Both, and a source that cannot be read, hold at once."""
    based(desk, flag, base)
    unread = desk.server.imports / "sites.bin"
    unread.write_bytes(b"\x00\x01")
    other = "sha256:" + "0" * 64
    body = {"source": {"path": str(unread)}, **exact(list(tables), disclosure)}
    body |= {"read": other} if tables or disclosure else {}
    false = [f"/gives_up/tables/{n}" for n in range(len(tables)) if flag == "none"]
    if disclosure and base == "unset":
        false.insert(0, "/gives_up/disclosure")
    reads.clear()
    assert codes(desk.send({**body, "expected": other})) == [("CONFLICT", None)]
    found = codes(desk.send(body))
    if false:
        assert found == [("INVALID_VALUE", path) for path in false]
    else:
        assert found == [("UNSUPPORTED_FORMAT", None)]
    assert reads == ([] if false else ["d"])


def put_derived(server: Server, edit: Json) -> int:
    opened = server.open("d")
    changed = server.change("d", opened, edit)
    assert changed.status_code == 200, changed.text
    label = server.end("d", opened, changed.json()["draft"], "publish").json()["label"]
    return int(label)


def test_a_release_that_would_not_be_published_asks_for_nothing_to_be_given_up(
    desk: Desk,
) -> None:
    """``NO_CHANGE`` before a name that loses nothing; a validator before a loss; a loss before a
    release that was withdrawn, which the commit alone refuses."""
    based(desk, "asserted", "pack's 5")
    server = desk.server
    # One moment for every write from here, so that the same source gives the same release.
    moment = server.store.clock()
    server.store.clock = lambda: moment
    first = desk.source(visits="visits")
    assert desk.send(first).status_code == 200
    unchanged = desk.send({**first, **exact(["visits"], True)})
    assert codes(unchanged) == [("NO_CHANGE", None)]
    renamed = desk.source(visits_1="visits")
    desk.ledger.refusing = True
    assert codes(desk.send(renamed)) == [("ledger.UNBALANCED", None)]
    desk.ledger.refusing = False
    named = ["visits", "visits_1"]
    lost = [("PROTECTION_LOST", f"/descriptors/{each}{FLAG}") for each in named]
    assert codes(desk.send(renamed)) == lost
    published = desk.send({**renamed, **exact(named, False)})
    assert published.status_code == 200, published.text
    label = published.json()["label"]
    assert server.post(route("withdraw"), {"release": label}).status_code == 200
    assert codes(desk.send(renamed)) == lost
    again = desk.send({**renamed, **exact(named, False)})
    assert codes(again) == [("RELEASE_WITHDRAWN", None)]


def test_each_refusal_of_an_import_stands_before_the_next(
    server: Server, sites: Path, reads: list[str]
) -> None:
    """A busy dataset; one that has a release; ``after_withdrawal``, both ways; the source."""
    unread = server.imports / "sites.bin"
    unread.write_bytes(b"\x00\x01")
    body = {"source": {"path": str(unread)}}
    says = {**body, "after_withdrawal": True}
    path = route("import")
    with server.store.exclusive("d", "withdraw"):
        assert codes(server.post(path, says)) == [("DATASET_BUSY", None)]
    assert codes(server.post(path, says)) == [("INVALID_VALUE", "/after_withdrawal")]
    server.import_("d", sites)
    reads.clear()
    assert codes(server.post(path, says)) == [("DATASET_EXISTS", None)]
    assert server.post(route("withdraw"), {"release": 1}).status_code == 200
    assert codes(server.post(path, body)) == [("PROTECTION_LOST", "/after_withdrawal")]
    assert reads == []
    assert codes(server.post(path, says)) == [("UNSUPPORTED_FORMAT", None)]


# --- Nothing is published, and what is written down ----------------------------------------------


def audited(server: Server, action: str) -> list[Json]:
    rows = server.store.db.connection.execute(
        "SELECT detail FROM audit WHERE action = ? ORDER BY id", (action,)
    )
    return [json.loads(detail) for (detail,) in rows]


def test_a_refusal_publishes_nothing_and_leaves_the_slot_and_the_place(
    make_server: MakeServer,
) -> None:
    ledger = Ledger()
    server = make_server(registry=registry(ledger), imports={"concurrent": 1})
    desk = Desk(server, ledger)
    based(desk, "asserted", "pack's 5")
    desk.ledger.settings = None

    def state() -> tuple[str, set[str]]:
        dump = "\n".join(server.store.db.connection.iterdump())
        return dump, set(server.store.blobs.digests())

    before = state()
    renamed = desk.source(visits_1="visits")
    named = ["visits", "visits_1"]
    for given in ({}, exact(named, False), exact([], True), exact(["sites"], True)):
        assert desk.send({**renamed, **given}).status_code in (409, 422)
        assert state() == before

    with server.store.exclusive("d", "withdraw"):
        pass
    published = desk.send({**renamed, **exact(named, True)})
    assert published.status_code == 200, published.text


def test_what_was_given_up_is_audited_as_it_was_sent(desk: Desk) -> None:
    based(desk, "asserted", "pack's 5")
    base = desk.server.store.latest("d").manifest
    assert desk.send({**desk.source(visits="visits"), "gives_up": {}}).status_code == 200
    second = desk.server.store.latest("d").manifest
    desk.ledger.settings = None
    body = {**desk.source(visits_1="visits"), **exact(["visits_1", "visits"], True)}
    assert desk.send(body).status_code == 200
    details = audited(desk.server, "reimport")
    assert [detail["base"] for detail in details] == [base, second]
    assert [detail.get("gives_up") for detail in details] == [
        None,
        {"tables": ["visits_1", "visits"], "disclosure": True, "settings": {}},
    ]
    actors = desk.server.store.db.connection.execute(
        "SELECT DISTINCT actor FROM audit WHERE action = 'reimport'"
    ).fetchall()
    assert [actor for (actor,) in actors] == [f"operator:{ADA}"]


def test_an_erased_word_leaves_the_tables_given_up_as_they_were(
    server: Server, sites: Path
) -> None:
    """The ids of a release's tables hold no person's data, as its edits' descriptors do not."""
    server.import_("d", sites)
    server.curate("d", set_("visits", FLAG, True))
    (sites / "visits.csv").unlink()
    (sites / "sites.csv").write_bytes(b"site_id,name\ns2,South\ns3,East\nvisits,North\n")
    body = {"source": {"path": str(sites)}}
    assert server.post(route("reimport"), {**body, **exact(["visits"], False)}).status_code == 200
    (sites / "sites.csv").write_bytes(b"site_id,name\ns2,South\ns3,East\n")
    assert server.post(route("reimport"), body).status_code == 200
    erased = server.post(route("erase"), {"table": "sites", "key": ["visits"]})
    assert erased.status_code == 200, erased.text
    assert erased.json()["redacted"]
    given = [detail.get("gives_up") for detail in audited(server, "reimport")]
    assert given == [{"tables": ["visits"], "disclosure": False, "settings": {}}, None]


@pytest.mark.parametrize("word", ["gives_up", "after_withdrawal"])
def test_an_erased_word_that_is_a_member_s_name_leaves_the_audit_s_members(
    server: Server, sites: Path, word: str
) -> None:
    """A person whose key is the name of either member: the trail says what was given still."""
    body = {"source": {"path": str(sites)}}
    keyed = f"site_id,name\ns2,South\ns3,East\n{word},North\n".encode()
    (sites / "sites.csv").write_bytes(keyed)
    (sites / "visits.csv").unlink()
    server.import_("d", sites)
    assert server.post(route("withdraw"), {"release": 1}).status_code == 200
    # The time of an import is in its release, so this one is another than the withdrawn.
    assert server.post(route("import"), {**body, "after_withdrawal": True}).status_code == 200
    server.curate("d", set_("sites", FLAG, True))
    (sites / "sites.csv").rename(sites / "places.csv")
    named = ["sites", "places"]
    assert server.post(route("reimport"), {**body, **exact(named, False)}).status_code == 200
    (sites / "places.csv").write_bytes(b"site_id,name\ns2,South\ns3,East\n")
    assert server.post(route("reimport"), body).status_code == 200
    erased = server.post(route("erase"), {"table": "places", "key": [word]})
    assert erased.status_code == 200, erased.text
    assert erased.json()["redacted"]
    assert [detail.get("after_withdrawal") for detail in audited(server, "import")] == [None, True]
    given = [detail.get("gives_up") for detail in audited(server, "reimport")]
    assert given == [{"tables": ["sites", "places"], "disclosure": False, "settings": {}}, None]


# --- Many tables ---------------------------------------------------------------------------------


@pytest.mark.parametrize("named", [(), ("a",), ("b",), ("b", "a")], ids=str)
def test_a_table_that_is_given_up_gives_up_no_other(named: tuple[str, ...]) -> None:
    before = [table(name, None, flag=True) for name in ("a", "b")]
    refusals = told(before, [], GivesUp(tables=list(named)))
    assert [(found.code, found.path) for found in refusals] == [
        ("PROTECTION_LOST", f"/descriptors/{name}{FLAG}")
        for name in ("a", "b")
        if name not in named
    ]


def test_each_table_is_a_refusal_of_its_own_and_past_a_thousand_they_are_counted() -> None:
    source = NAMES["file"][0]
    tables = [table(f"t{n:04}", source, flag=True) for n in range(1_100)]
    two = importing.ImportRefused(told(tables[:2], [])).refusals
    assert [refusal.path for refusal in two] == [f"/descriptors/t000{n}{FLAG}" for n in (0, 1)]
    many = importing.ImportRefused(told(tables, [])).refusals
    assert len(many) == 1_001
    assert [refusal.path for refusal in many[:1_000]] == [
        f"/descriptors/t{n:04}{FLAG}" for n in range(1_000)
    ]
    assert (many[-1].code, said(many[-1])) == ("LIMIT_EXCEEDED", "100 more refusals were left out")


# --- The CLI -------------------------------------------------------------------------------------


def test_the_cli_sends_what_its_flags_say_and_says_what_was_given_up(
    desk: Desk, make_cli: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_cli = make_cli(desk.server, tmp_path / "state")
    based(desk, "asserted", "pack's 5")
    sent: list[Json] = []
    post = desk.server.client.send

    def send(request: Any, **given: Any) -> Any:
        if request.method == "POST":
            sent.append(json.loads(request.content))
        return post(request, **given)

    monkeypatch.setattr(desk.server.client, "send", send)

    def ran(source: Json, *flags: str) -> Any:
        path = source["source"]["path"]
        return run_cli("reimport", "d", path, "--pack", "ledger", *flags)

    def of(refused: Any) -> list[str]:
        """The release and the source that it asked about, as its alternatives end."""
        [found] = {*re.findall(r"expected, (sha256:\w{64}), read, (sha256:\w{64})", refused.err)}
        return [f"--{name}={each}" for name, each in zip(("expected", "read"), found, strict=True)]

    same, renamed = desk.source(visits="visits"), desk.source(visits_1="visits")
    refused = ran(renamed)
    assert (refused.code, refused.out) == (1, "")
    assert refused.err.startswith(
        f"refused: PROTECTION_LOST at /descriptors/visits{FLAG}: The release this replaces "
        "withholds the table visits whole under a disclosure setting, and the re-import has no "
        "table of that id. A table is found again by its name, here visits, which is that of "
        "its file, visits.csv, without the extension: give the file that name to keep the table "
        "and its setting. "
    )
    assert "--gives-up" not in refused.err
    assert len(sent) == 1, "it tried again by itself"
    plain = ran(same)
    assert plain.code == 0
    assert "given up" not in plain.out
    up = ("--gives-up", "visits", "--gives-up", "visits_1")
    refused = ran(renamed)
    unnamed = ran(renamed, *up, of(refused)[0])
    assert unnamed.code == 1, "which source it is of is not said"
    assert STALE in unnamed.err
    named = ran(renamed, *up, *of(refused))
    assert named.code == 0, named.err
    assert "  given up, as asked: withhold_under_k of visits, visits_1\n" in named.out
    desk.ledger.settings = None
    source = desk.source(visits="visits")
    asks = ran(source)
    lowered = ran(source, "--gives-up-disclosure", *of(asks))
    assert lowered.code == 0
    assert "  given up, as asked: the dataset's disclosure setting\n" in lowered.out
    assert [body.get("gives_up", "absent") for body in sent] == [
        "absent",
        "absent",
        "absent",
        *[{"tables": ["visits", "visits_1"], "disclosure": False}] * 2,
        "absent",
        {"tables": [], "disclosure": True},
    ]
    desk.ledger.flags = dict.fromkeys(("sites", "visits"), (True, "imported"))
    desk.ledger.settings = {"min_cell_count": 7}
    assert ran(desk.source(visits="visits")).code == 0
    desk.ledger.settings, desk.ledger.flags = None, {}
    alone = desk.server.imports / "crews.csv"
    alone.write_text(CREWS)
    asks = run_cli("reimport", "d", str(alone), "--pack", "ledger")
    both = run_cli(
        "--json", "reimport", "d", str(alone), "--pack", "ledger", "--gives-up", "visits",
        "--gives-up-disclosure", "--gives-up", "sites", "--gives-up", "crews", *of(asks),
    )  # fmt: skip
    assert both.code == 0, both.err
    assert "given up" not in both.out
    assert set(json.loads(both.out)) >= {"dataset", "label", "manifest"}
    assert sent[-1]["gives_up"] == {"tables": ["visits", "sites", "crews"], "disclosure": True}


def test_the_cli_imports_after_a_withdrawal_only_where_told(
    server: Server, sites: Path, run_cli: Any
) -> None:
    assert run_cli("import", "d", str(sites)).code == 0
    assert run_cli("withdraw", "d", "1").code == 0
    refused = run_cli("import", "d", str(sites))
    assert (refused.code, refused.out) == (1, "")
    assert refused.err.startswith("refused: PROTECTION_LOST at /after_withdrawal: Every release")
    done = run_cli("import", "d", str(sites), "--after-withdrawal", "--name", "Sites")
    assert (done.code, done.err) == (0, "")
    assert done.out.startswith("Published d @2 ")


@pytest.mark.parametrize(
    "argv",
    [
        ("import", "--gives-up", "visits"),
        ("import", "--gives-up-disclosure"),
        ("reimport", "--after-withdrawal"),
        ("reimport", "--give-up", "visits"),
        ("reimport", "--gives-up"),
        ("reimport", "--gives", "visits"),
    ],
    ids=" ".join,
)
def test_a_flag_that_the_command_does_not_have_is_a_usage_error(
    server: Server, run_cli: Any, monkeypatch: pytest.MonkeyPatch, argv: tuple[str, ...]
) -> None:
    def send(*_: Any, **__: Any) -> Any:
        raise AssertionError("a request was sent")

    monkeypatch.setattr(server.client, "send", send)
    command, *flags = argv
    assert run_cli(command, "d", "/x.csv", *flags).code == 2


def test_a_secrets_shape_in_a_table_given_up_is_written_nowhere(
    server: Server, sites: Path, run_cli: Any
) -> None:
    """An id takes no capital letter and no dash, but one that holds a handle's shape can be told
    from none; a value that is no id is refused without being repeated."""
    server.import_("d", sites)
    held = "ses_" + "Xy" * 21 + "z"
    body = {"source": {"path": str(sites)}, "gives_up": {"tables": [held]}}
    refused = server.post(route("reimport"), body)
    assert (refused.status_code, codes(refused)) == (422, [("INVALID_VALUE", "/gives_up/tables/0")])
    assert held not in refused.text
    small = "ses_" + "x" * 43
    refused = server.post(
        route("reimport"), {"source": {"path": str(sites)}, "gives_up": {"tables": [small]}}
    )
    assert refused.status_code == 422
    assert small not in refused.text
    ran = run_cli("reimport", "d", str(sites), "--gives-up", held)
    assert ran.code == 2
    assert held not in ran.out + ran.err
