"""What an operator hid in one of several tables of one name stays hidden over re-imports through
the operator's router (SPEC §5.1, §8.4, D238), whichever code made the release: what the catalogue
serves at a floor of 5 holds no value of the hidden table.

A table is marked: its ``postcode`` holds two values that start with the mark, and it has a column
more for each word after that. A changed file has other values, which start with its mark too.

An archive's places are not recorded, so where files change the operator is asked whether each id is
of the same table still, or whether another table of the name is the hidden one (D472, D476). Each
is answered yes and no in turn, which is true where the ids are given right: what this tests."""

import zipfile
from functools import partial
from typing import Any

import pytest
from tests.core.importers import older
from tests.core.importers.asking import sent

from aibi.core.catalog.service import Catalog
from aibi.core.schema.catalog import DescribeColumn, DescribeDataset

Server = Any
Files = dict[str, str]


def _content(told: str) -> str:
    """Twelve rows of each value: more than the floor."""
    mark, *more = told.split()
    rows = [",".join([f"r{n}", f"{mark}{n % 2}", *("w" for _ in more)]) for n in range(24)]
    return "\n".join([",".join(["pid", "postcode", *more]), *rows, ""])


def _send(server: Server, step: str, files: Files) -> None:
    at = server.imports / f"{step}.zip"
    with zipfile.ZipFile(at, "w") as archive:
        for path, told in files.items():
            archive.writestr(path, _content(told))
    route = "import" if server.store.latest("d") is None else "reimport"
    body: dict[str, Any] = {"source": {"path": str(at)}}
    answer = server.post(f"/operator/datasets/d/{route}", body)
    asked: dict[str, list[str]] = {}
    for refusal in answer.json().get("refusals", []):
        asked.setdefault(refusal["code"], []).extend((refusal["path"] or "").split("/")[2:3])
    unchanged = answer.status_code == 409 and [*asked] == ["NO_CHANGE"]
    if asked and not unchanged:
        assert asked.keys() <= {"CURATION_MOVED", "PROTECTION_LOST"}, answer.text
        same, lost = asked.get("CURATION_MOVED"), asked.get("PROTECTION_LOST")
        answers: dict[str, Any] = {}
        if same:
            answers = {"same": same, "expected": server.store.latest("d").manifest}
        answers |= {"gives_up": {"tables": lost}} if lost else {}
        answer = sent(partial(server.post, f"/operator/datasets/d/{route}"), body | answers)
    assert answer.status_code == 200 or unchanged, answer.text


def _hide(server: Server, mark: str, setting: str) -> None:
    release = server.store.load(server.store.latest("d").manifest)
    [table] = [
        name
        for name, held in release.tables.items()
        if str(held.rows[0]["postcode"].value).startswith(mark)
    ]
    descriptor = f"{table}.postcode" if setting == "identifier" else table
    edit = {"op": "set", "descriptor": descriptor, "pointer": f"/fields/{setting}", "value": True}
    server.curate("d", edit)


def _served(server: Server) -> str:
    """All that the catalogue says of the dataset's tables and columns."""
    catalog = Catalog(server.store, registry=None, floor=5)
    found = catalog.describe_dataset(DescribeDataset(dataset="d"))
    columns = [column.id for table in found.tables for column in table.columns]
    told = [catalog.describe_column(DescribeColumn(dataset="d", column=name)) for name in columns]
    return "".join(answer.model_dump_json() for answer in [found, *told])


@pytest.mark.parametrize("setting", ["identifier", "withhold_under_k"])
@pytest.mark.parametrize(
    ("code", "made", "hidden", "then"),
    [
        pytest.param(
            "older",
            [
                {"0/a_2.csv": "gone", "1/a.csv": "ash", "2/a.csv": "elm"},
                {"1/a.csv": "ash", "2/a.csv": "elm", "3/a.csv": "fir"},
            ],
            "elm",
            [
                {"1/a.csv": "ash", "2/a.csv": "elm", "3/a.csv": "fir"},
                {"1/a.csv": "ash", "2/a.csv": "elm", "3/a.csv": "oak"},
                {"1/a.csv": "bay", "2/a.csv": "ash", "3/a.csv": "elm", "4/a.csv": "oak"},
            ],
            id="a third table took a suffix between those of the others",
        ),
        pytest.param(
            "older",
            [{"0/t_2.csv": "gone", "1/患.csv": "ash"}, {"1/患.csv": "ash", "2/患.csv": "elm"}],
            "ash",
            [
                {"1/患.csv": "ash", "2/患.csv": "elm"},
                {"1/患.csv": "ash", "2/患.csv": "oak"},
                {"1/患.csv": "oak", "2/患.csv": "ash"},
            ],
            id="neither order of the ids is the release's",
        ),
        pytest.param(
            "this",
            [{"1/a.csv": "ash", "2/a.csv": "elm ward"}],
            "ash",
            [{"1/a.csv": "ashen ward", "2/a.csv": "elms ward visit"}, {"1/a.csv": "ashes ward"}],
            id="each file gains a column, then the last goes",
        ),
        pytest.param(
            "this",
            [{"1/a.csv": "ash", "2/a.csv": "elm ward"}],
            "ash",
            [{"1/a.csv": "ashen ward"}],
            id="one file gains a column as the other goes",
        ),
        pytest.param(
            "this",
            [{"1/患.csv": "bay", "2/t_4.csv": "oak", "3/患.csv": "elm ward", "4/患.csv": "ash"}],
            "ash",
            [{"1/患.csv": "bay", "2/t_4.csv": "oak", "3/患.csv": "ash", "5/患.csv": "elm ward"}],
            id="two files of a release of this code change places",
        ),
    ],
)
def test_hidden_values_stay_hidden(
    server: Server, code: str, made: list[Files], hidden: str, then: list[Files], setting: str
) -> None:
    with pytest.MonkeyPatch.context() as patch:
        if code == "older":
            older.install(patch)
        for number, files in enumerate(made):
            _send(server, f"made-{number}", files)
    assert f'"{hidden}0"' in _served(server)
    _hide(server, hidden, setting)
    for number, files in enumerate(then):
        _send(server, f"then-{number}", files)
        served = _served(server)
        assert f'"{hidden}' not in served, number
        others = {told.split()[0] for told in files.values()}
        assert all(f'"{mark}0"' in served for mark in others if not mark.startswith(hidden))
