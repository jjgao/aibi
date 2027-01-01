"""The operator tests' server and CLI, as classes a module can import by name (a conftest is
pytest's, not a module to import): ``Server`` is the whole application in process over a store,
with the operator's headers and the requests most tests make, and ``Cli`` runs ``aibi`` in
process against it; ``surveys_registry`` holds the test-only pack ``surveys``, with a proposer of
the test's own where one is given. ``conftest.py`` builds them (``make_server``, ``run_cli``,
``surveys``)."""

import io
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import httpx
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import JsonValue
from tests.core.importers.asking import read_in, read_of

import aibi
from aibi.core.api.config import ServerConfig
from aibi.core.importers.files import FileImporter
from aibi.core.operator import cli
from aibi.core.operator.auth import encode_operator
from aibi.core.operator.router import Services
from aibi.core.schema.descriptors import DatasetDescriptor, Descriptor, TableDescriptor
from aibi.core.schema.pack_api import (
    ConfinedPath,
    ImportOptions,
    ImportResult,
    Pack,
    PackManifest,
    PackRegistry,
    Proposal,
    ReleaseView,
)
from aibi.core.store.store import Store

ADA = "Ada Lovelace"
BASE_URL = "http://127.0.0.1:8000"


@dataclass
class Server:
    root: Path
    imports: Path
    store: Store
    token: str
    config: ServerConfig
    services: Services
    app: FastAPI
    client: TestClient
    others: list[TestClient] = field(default_factory=list[TestClient])
    asked: dict[str, str] = field(default_factory=dict[str, str])
    """The ``read`` of each source that a re-import has asked about, by the dataset and where the
    source is: an answer that names none is of that, so a test that has changed the file there since
    fails (``post``)."""

    def headers(self, operator: str = ADA, **extra: str) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.token}",
            "Aibi-Operator": encode_operator(operator),
            **extra,
        }

    def get(self, path: str, *, operator: str = ADA, **given: Any) -> httpx.Response:
        headers = {**self.headers(operator), **given.pop("headers", {})}
        return self.client.get(path, headers=headers, **given)

    def post(
        self, path: str, body: JsonValue = None, *, operator: str = ADA, **given: Any
    ) -> httpx.Response:
        """A post, with an attempt id of its own where the headers are a browser's, as the page
        draws one for each write (D477); a test of the id itself gives its own."""
        headers = {**self.headers(operator), **given.pop("headers", {})}
        if any(name == "Origin" or name.startswith("Sec-Fetch-") for name in headers):
            headers = {"Aibi-Attempt": secrets.token_urlsafe(32), **headers}
        at = f"{path} {body.get('source')}" if isinstance(body, dict) else path
        said = body if path.endswith("/reimport") and isinstance(body, dict) else {}
        given_up = said.get("gives_up")
        gives = given_up.values() if isinstance(given_up, dict) else (given_up,)
        if any((said.get("same"), said.get("keeps"), *gives)):
            # An answer is of the latest release and of the source as it is, unless the test says of
            # which (D488).
            latest = self.store.latest(unquote(path.split("/")[-2]))
            body = said = {**({"expected": latest.manifest} if latest else {}), **said}
            if "read" not in said:
                ask = partial(self.client.post, path, json=body, headers=headers, **given)
                read = read_of(ask)
                if read and at in self.asked:
                    changed = "the source is another than was asked about: say which this is of"
                    assert read["read"] == self.asked[at], changed
                body = {**said, **read}
        sent = self.client.post(path, json={} if body is None else body, headers=headers, **given)
        if path.endswith("/reimport"):
            self.asked.pop(at, None)
            if read := read_in(sent):
                self.asked[at] = read
        return sent

    def import_(self, dataset: str, source: Path, **given: JsonValue) -> dict[str, Any]:
        response = self.post(
            f"/operator/datasets/{dataset}/import", {"source": {"path": str(source)}, **given}
        )
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    def open(self, dataset: str, operator: str = ADA) -> dict[str, Any]:
        response = self.post(f"/operator/datasets/{dataset}/session/open", operator=operator)
        assert response.status_code == 200, response.text
        found: dict[str, Any] = response.json()
        return found

    def change(
        self,
        dataset: str,
        opened: dict[str, Any],
        *edits: dict[str, Any],
        expected: str | None = None,
    ) -> httpx.Response:
        body = {
            "handle": opened["handle"],
            "expected": expected or opened["draft"],
            "edits": list(edits),
        }
        return self.post(f"/operator/datasets/{dataset}/session/change", body)

    def end(self, dataset: str, opened: dict[str, Any], draft: str, action: str) -> httpx.Response:
        body = {"handle": opened["handle"], "expected": draft}
        return self.post(f"/operator/datasets/{dataset}/session/{action}", body)

    def curate(self, dataset: str, *edits: dict[str, Any]) -> int:
        """Open a session, apply one change and publish it; the label published."""
        opened = self.open(dataset)
        changed = self.change(dataset, opened, *edits)
        assert changed.status_code == 200, changed.text
        published = self.end(dataset, opened, changed.json()["draft"], "publish")
        assert published.status_code == 200, published.text
        label: int = published.json()["label"]
        return label

    def with_client(self, **given: Any) -> TestClient:
        """Another client of the application, closed with the server."""
        other = TestClient(self.app, base_url=given.pop("base_url", BASE_URL), **given)
        other.__enter__()
        self.others.append(other)
        return other


# --- The surveys pack -----------------------------------------------------------------------------

SURVEYS_BY = "importer:surveys@1.0.0"


def _listing(descriptor: Descriptor, at: str) -> Descriptor:
    written: dict[str, Any] = descriptor.model_dump(mode="json")
    written["fields"]["packs"] = ["surveys"]
    written["curation"]["/fields/packs"] = {
        "status": "imported",
        "by": SURVEYS_BY,
        "at": at,
        "inferred": ["surveys"],
    }
    return DatasetDescriptor.model_validate(written)


class SurveyImporter:
    """The core's file importer, whose dataset lists the surveys pack."""

    def import_source(self, source: ConfinedPath, options: ImportOptions) -> ImportResult:
        result = FileImporter().import_source(source, options)
        descriptors = [
            _listing(d, options.at) if isinstance(d, DatasetDescriptor) else d
            for d in result.descriptors
        ]
        return replace(result, descriptors=descriptors)


def propose_definitions(release: ReleaseView) -> list[Proposal]:
    return [
        Proposal(
            descriptor.id,
            "/definition",
            f"The survey's {descriptor.id}",
            evidence="The surveys pack defines every table",
        )
        for descriptor in release.descriptors.values()
        if isinstance(descriptor, TableDescriptor) and descriptor.definition is None
    ]


def surveys_registry(
    proposer: Callable[[ReleaseView], Sequence[Proposal]] | None = propose_definitions,
) -> PackRegistry:
    pack = Pack(
        manifest=PackManifest(
            id="surveys", version="1.0.0", results_version=1, requires_core=">=0.0.1"
        ),
        importer=SurveyImporter(),
        proposer=proposer,
    )
    return PackRegistry([pack], core_version=aibi.__version__)


# --- The CLI ------------------------------------------------------------------------------------

THE_SERVER: Any = object()
"""The CLI's client is the server's ``TestClient``."""


@dataclass(frozen=True)
class Ran:
    code: int
    out: str
    err: str


AIBI = f"aibi --server {BASE_URL} --operator '{ADA}'"
"""How a command line that the CLI prints begins, with the operator that ``Cli`` gives and the
server that is the default (``BASE_URL`` is the CLI's own, which a test holds)."""


@dataclass
class Cli:
    server: Server
    state: Path
    operator: str = ADA

    def __call__(
        self,
        *argv: str,
        operator: str | None = "",
        token: str | None = None,
        stdin: str = "",
        client: Any = THE_SERVER,
        **environ: str,
    ) -> Ran:
        """Run ``aibi``; ``client=None`` lets it make its own HTTP client."""
        given = {"XDG_STATE_HOME": str(self.state), **environ}
        if operator is not None:
            given["AIBI_OPERATOR"] = operator or self.operator
        given["AIBI_TOKEN"] = self.server.token if token is None else token
        if token == "":
            del given["AIBI_TOKEN"]
        out, err = io.StringIO(), io.StringIO()
        code = cli.main(
            list(argv),
            client=self.server.client if client is THE_SERVER else client,
            environ=given,
            stdin=io.StringIO(stdin),
            stdout=out,
            stderr=err,
        )
        return Ran(code, out.getvalue(), err.getvalue())

    @property
    def state_file(self) -> Path:
        return self.state / "aibi" / "sessions.json"
