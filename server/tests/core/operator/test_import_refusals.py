"""What a refusal of an import says of it (SPEC D473, D266): the table the browser's client reads
an import's answer by (``web/src/api/verdict.ts``), held to the server.

An import publishes at once, so an answer at 5xx may follow one that was made. One does not: the
server's own refusal of an import that it has no place for, given before anything of it begins and
by nothing else. Held here:

- every 5xx the server answers a refusal with is in ``AT_5XX``, so a new one has to be classed;
- an import without a place is answered with that refusal alone, with nothing of it begun;
- whatever fails at each step of an import that has a place, and after its release is committed,
  is answered with another refusal: a 4xx where nothing is published (no step after the commit
  refuses, ``run_proposers``), and a 500 of both, which is why a 500 says nothing."""

import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from aibi.core.api import errors
from aibi.core.importers import run as run_module
from aibi.core.operator import router as router_module
from aibi.core.schema.limits import (
    CLIENT_TOOL_CALLS,
    CONCURRENT_IMPORTS,
    CONCURRENT_PREVIEWS,
    TOOL_CALLS,
    TOOL_SECONDS,
)
from aibi.core.schema.pack_api import PackRegistry
from aibi.core.schema.refusals import RefusalCode
from aibi.core.store.store import Store, StoreRefused

Server = Any
MakeServer = Any
SRC = Path(router_module.__file__).parents[1]
WEB = Path(__file__).resolve().parents[4] / "web" / "src" / "api" / "verdict.ts"

AT_5XX = {
    (503, CONCURRENT_IMPORTS): "an import's, before it begins",
    (503, CONCURRENT_PREVIEWS): "a preview's",
    (503, TOOL_CALLS): "a tool's",
    (503, CLIENT_TOOL_CALLS): "a tool's",
    (503, TOOL_SECONDS): "a tool's",
    (500, RefusalCode.INTERNAL_ERROR): "anything's, at any moment",
}
"""Every refusal answered at 5xx, by its status and its limit or its code: whose it is, and when."""


def _import(server: Server, dataset: str, operation: str = "import") -> Any:
    source = {"source": {"path": str(server.imports / "trees.csv")}}
    return server.post(f"/operator/datasets/{dataset}/{operation}", source)


def _served(make_server: MakeServer, **given: Any) -> Server:
    server = make_server(raise_server_exceptions=False, **given)
    (server.imports / "trees.csv").write_bytes(b"tree_id,height\noak,3\nelm,5\n")
    return server


def test_every_refusal_at_5xx_is_classed() -> None:
    limits = {(status, name) for name, status in errors._LIMITS.items() if status >= 500}  # pyright: ignore[reportPrivateUsage]
    codes = {(status, code) for code, status in errors._STATUS.items() if status >= 500}  # pyright: ignore[reportPrivateUsage]
    assert limits | codes == set(AT_5XX)


def test_the_client_reads_the_one_that_comes_before_an_import_begins() -> None:
    [(status, limit)] = [at for at, when in AT_5XX.items() if when.startswith("an import's")]
    found = re.search(
        r'NO_PLACE = Object\.freeze\(\{ status: (\d+), code: "(\w+)", limit: "(\w+)" \} as const\)',
        WEB.read_text(encoding="utf-8"),
    )
    assert found is not None
    assert found.groups() == (str(status), RefusalCode.LIMIT_EXCEEDED, limit)


def test_one_function_refuses_for_want_of_a_place() -> None:
    """The limit's name is given to a refusal in one place of the server, as an operation of its
    kind asks for its place: no importer, store or pack names it."""
    named = {
        str(path.relative_to(SRC)): path.read_text(encoding="utf-8").count("CONCURRENT_IMPORTS")
        for path in SRC.rglob("*.py")
    }
    # The router imports it and refuses with it; ``errors`` imports it and gives it its status.
    assert {path: count for path, count in named.items() if count} == {
        "operator/router.py": 2,
        "api/errors.py": 2,
        "schema/limits.py": named["schema/limits.py"],
        "api/config.py": named["api/config.py"],
    }


def test_an_import_without_a_place_is_refused_so_and_nothing_of_it_began(
    make_server: MakeServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = _served(make_server, imports={"concurrent": 1})
    entered, release = threading.Event(), threading.Event()
    begun: list[str] = []
    real, confinement = router_module.import_dataset, router_module.Confinement.of

    def held(store: Store, source: Any, options: Any, *args: Any, **kwargs: Any) -> Any:
        begun.append(options.dataset)
        entered.set()
        assert release.wait(10)
        return real(store, source, options, *args, **kwargs)

    def confining(*args: Any) -> Any:
        begun.append("confined")
        return confinement(*args)

    monkeypatch.setattr(router_module, "import_dataset", held)
    monkeypatch.setattr(router_module.Confinement, "of", confining)
    first: list[Any] = []
    thread = threading.Thread(target=lambda: first.append(_import(server, "a")))
    thread.start()
    try:
        assert entered.wait(10)
        refused = _import(server, "b")
    finally:
        release.set()
        thread.join(10)
    assert refused.status_code == 503
    [found] = refused.json()["refusals"]
    assert (found["code"], found["limit"]["name"]) == ("LIMIT_EXCEEDED", CONCURRENT_IMPORTS)
    assert first[0].status_code == 200, first[0].text
    assert begun == ["confined", "a"]
    assert server.store.labels("b") == []
    assert _import(server, "b").status_code == 200


def _after(real: Callable[..., Any], failure: Exception) -> Callable[..., Any]:
    """``real``, which then fails."""

    def failing(*args: Any, **kwargs: Any) -> Any:
        real(*args, **kwargs)
        raise failure

    return failing


def _before(real: Callable[..., Any], failure: Exception) -> Callable[..., Any]:
    """``real``, which fails instead."""

    def failing(*args: Any, **kwargs: Any) -> Any:
        raise failure

    return failing


STEPS = [
    (router_module.Confinement, "of"),
    (router_module, "import_dataset"),
    (Store, "now"),
    (Store, "exclusive"),
    (Store, "latest"),
    (Store, "labels"),
    (run_module, "_read"),
    (run_module, "check_writes"),
    (Store, "import_release"),
    (run_module, "_check"),
    (Store, "commit_label"),
    (run_module, "_publish"),
    (run_module, "run_proposers"),
    (router_module, "_published"),
    (router_module, "_json"),
]
"""The steps of an import that has its place, in their order."""
AGAIN: list[tuple[Any, str]] = [
    (router_module, "reimport_dataset") if name == "import_dataset" else (owner, name)
    for owner, name in STEPS
    if name != "labels"
]
"""A re-import's (D475): it asks for the latest release, and never whether there is one."""

FAILURES: dict[str, Callable[[], Exception]] = {
    "a fault": lambda: RuntimeError("a fault"),
    "a full disk": lambda: OSError(28, "No space left on device"),
    "no memory": MemoryError,
    "a refusal": lambda: StoreRefused(RefusalCode.DATASET_BUSY, "Busy"),
}
PUBLISHED = {"run_proposers", "_published", "_json"}
"""The steps after the release is committed."""
LAST = {"import_dataset", "reimport_dataset", "_publish"}
"""The steps that have committed it once they end; the store's own is rolled back."""


@pytest.mark.parametrize("operation", ["import", "reimport"])
@pytest.mark.parametrize("how", [_before, _after])
@pytest.mark.parametrize("failure", FAILURES)
def test_what_fails_once_an_import_has_its_place_is_never_that_refusal(
    make_server: MakeServer, failure: str, how: Any, operation: str
) -> None:
    server = _served(make_server, registry=PackRegistry((), core_version="0.0.1"))
    at_500: set[bool] = set()
    again = operation == "reimport"
    for number, (owner, name) in enumerate(AGAIN if again else STEPS):
        dataset = f"d{number}"
        if again:
            (server.imports / "trees.csv").write_bytes(b"tree_id,height\noak,3\n")
            assert _import(server, dataset).status_code == 200
            (server.imports / "trees.csv").write_bytes(b"tree_id,height\noak,3\nelm,5\n")
        with pytest.MonkeyPatch.context() as patched:
            patched.setattr(owner, name, how(getattr(owner, name), FAILURES[failure]()))
            answer = _import(server, dataset, operation)
        published = len(server.store.labels(dataset)) == (2 if again else 1)
        assert answer.status_code != 200, name
        assert published == (name in PUBLISHED or (how is _after and name in LAST)), name
        for found in answer.json()["refusals"]:
            assert (found.get("limit") or {}).get("name") != CONCURRENT_IMPORTS, name
        if answer.status_code == 500:
            at_500.add(published)
        elif failure != "a refusal":
            # Only a refusal made up here, where no step gives one, follows a release at 4xx.
            assert not published, name
    if failure == "a fault":
        assert at_500 == {False, True}
