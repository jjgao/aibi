"""The operator router (SPEC §11.2, D264–D267, D269).

The application mounts it at ``/operator``, behind request protection, and the MCP transport never
does. Request protection checks every operator request's curator token and operator name and
records the attribution in its scope; the router's own dependency (``require_operator``) refuses a
request without it, so the router fails closed wherever it is mounted.

**Reads** are ``GET``: the CSRF token, the datasets, one dataset, its curation queue, one
descriptor of a release or of the draft, what the open session's draft changes against its base (a
page of it, for the draft named, D463), the descriptors of that draft, listed and one by one
(D471), what accepting an open proposal would change of the draft named (D466), what a re-import
would replace (the latest release, the names it goes by, its settings and its tables with the names
their sources had, D472), and one issuance of the derivation log with its request, the document as
written and the parameters used, which ``explain`` never gives a client (D302), and what
withdrawing a release, named by its manifest, would change (D490). They change no
release, label, session, proposal or audit entry; the store's housekeeping when a pin is released
may still run, as for any read. Two reads are ``POST``, since what they are asked is no part of a
URL: an issuance (its id, D302), and what other edits would change of the draft named, which gives
them in its body and changes as little (D471). A dataset's state names its open session, never the
session's handle. A dataset with no label is ``UNKNOWN_DATASET`` on every route that names one, but
an upload and an import, which make it; the route checks this once it has read the body and taken
its place, so that a body refused, or one place too many, is answered as on any dataset.

**Changes** are ``POST``: uploads, imports and re-imports, withdrawals, erasures, running the
curation proposers, rejecting a proposal or every open proposal of one proposer or kind of proposer
(D277), pruning the derivation log's ``count_cohort`` issuances (D300), and opening, changing,
publishing, discarding and taking over a session (accepting a proposal is an ``accept`` edit, D248;
one may name the content that was shown, and an opening the release, each compared by the store, and
a change the edits that were shown, compared here before the slot is taken, and the session's
``state``, compared in it, D466). A take-over carries ``{session, expected}``, the session and the
draft the operator was shown, which the store compares under the session's slot (D415): a browser's
must (request protection's record says whether a browser sent it, ``classify``), and a client that
is not a browser, such as the CLI, may send ``{}``. A browser's publish and its discard must
likewise carry the ``state`` the draft's changes were listed at (D465, D468), its withdrawal the
``state`` of the releases it was shown, compared in the transaction that withdraws (D490), its
opening of a session the ``release`` it was shown as the latest, its accept the ``content`` it was
shown and the ``state`` it was shown at (D467), and its re-import the manifest of the release it was
shown as the latest (``expected``, D470), each of which a CLI's may leave out, but for the last
where the re-import answers what was asked of that release (D488); the importer compares it under
the dataset's slot, before anything of the source is read. A re-import of anyone's names in
``gives_up`` what it loses of what keeps small counts hidden, and in ``same`` the ids it asks about
that are of the same table or column still (``CURATION_MOVED`` otherwise, D476), and an import after
every release was withdrawn says ``after_withdrawal`` (``PROTECTION_LOST`` otherwise, D472). Each is
one synchronous request whose service call runs in a worker thread, which a dropped connection does
not cancel. A body is a JSON object (``{}`` when empty), received within the deadlines of an upload
(below, its length at most ``max_body_bytes`` when it declares none) and read by ``load_request`` in
a worker thread, so that parsing a large body never holds up the event loop, and never by the
framework; a body refused, or one whose stored text holds a secret's shape (``stored_secrets``), is
answered 422 with its refusals. The service functions raise the core's refusals, which
``api.errors`` answers.

Uploads, imports, re-imports and erasures each take one of ``concurrent_imports`` places, and one
more is refused at once, never queued (``LIMIT_EXCEEDED`` naming ``concurrent_imports``, D266): each
holds a worker thread while it runs, which the reads and the other operations share. A preview, of
an accept, of other edits or of a withdrawal, takes the one place of its own before the store is
asked anything, and gives it back when it is worked out, whether or not the client still waits
(``LIMIT_EXCEEDED`` naming ``concurrent_previews``, D466, D471, D490): one that a CLI asks for, in
any dataset, keeps a browser from the next meanwhile.

An import's source is an absolute path on the server, confined by a fresh ``Confinement`` of the
upload area and the import directories (D232), an upload of the same dataset, or a named connection
of the configuration (``INVALID_VALUE``, listing the connections, for a name it does not have),
resolved when the import runs (``databases.resolve``, D305); its limits and its ``at`` are the
server's. An upload declares its length in one ``Content-Length``, without ``Transfer-Encoding``
(``LENGTH_REQUIRED``, 411, otherwise), and streams its body into the upload area (D234), never
holding it in memory; a body that sends nothing for ``upload_idle_seconds`` is refused
(``LIMIT_EXCEEDED`` naming ``upload_idle_seconds``, 408), and so is one that has not ended by its
deadline, ``upload_idle_seconds`` and its declared length at ``upload_min_bytes_per_second`` after
it began (``LIMIT_EXCEEDED`` naming ``upload_seconds``, 408): either frees its place and its thread.
A slow upload that keeps sending is never refused for its gaps alone, and a trickle cannot hold a
place for longer than its deadline.

What an import, a re-import, a session's publish and a run of the proposers answer is bounded once
the release is committed (``_prefix``, D470), so that a browser that reads 8 MiB at most can read
that it was: a list that is cut says how many it leaves out. The import report is stored whole.
"""

import threading
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Annotated, cast

import anyio
import anyio.from_thread
import anyio.to_thread
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi import Path as PathParameter
from pydantic import BaseModel, JsonValue
from starlette.responses import Response

from aibi.core.bodies import Deadlines, declared_length
from aibi.core.classify import classified
from aibi.core.importers.confine import Confinement
from aibi.core.importers.databases import Connection, Resolved, resolve
from aibi.core.importers.errors import refused
from aibi.core.importers.run import Published, import_dataset, reimport_dataset
from aibi.core.importers.uploads import UploadArea
from aibi.core.operator.auth import CSRF_KEY, OPERATOR_KEY, OPERATOR_PREFIX, valid_name
from aibi.core.schema.curation import Accept, CurationQueue, QueueNote
from aibi.core.schema.ids import MAX_SAFE_INTEGER
from aibi.core.schema.limits import (
    CONCURRENT_IMPORTS,
    CONCURRENT_PREVIEWS,
    MAX_BODY_BYTES,
    MAX_CONCURRENT_PREVIEWS,
    MAX_IDENTIFIER,
    MAX_QUEUE_ITEMS,
    PUBLISHED_CHANGES_BYTES,
    PUBLISHED_NOTES_BYTES,
    PUBLISHED_SKIPPED_BYTES,
    REPLACES_TABLES_BYTES,
    ImportLimits,
)
from aibi.core.schema.loading import load_request
from aibi.core.schema.operator import (
    AcceptPreview,
    ChangeNote,
    ConnectionSource,
    Csrf,
    Datasets,
    DatasetState,
    DescriptorShown,
    DraftChanged,
    DraftChanges,
    DraftDescriptors,
    DraftDescriptorShown,
    EditsPreview,
    EditsPreviewRequest,
    Empty,
    ErasedOut,
    EraseRequest,
    ImportPublished,
    ImportRequest,
    IssuanceRequest,
    LabelState,
    LoggedIssuance,
    OpenRequest,
    OpenSession,
    PathSource,
    ProposalsRejected,
    ProposersRan,
    Pruned,
    PruneRequest,
    Refusals,
    ReimportRequest,
    Rejected,
    RejectProposals,
    Replaces,
    SessionChange,
    SessionEnd,
    SessionEnded,
    SessionOpened,
    SessionPublishedOut,
    SkippedProposal,
    TakeOver,
    Uploaded,
    Withdrawn,
    WithdrawPreview,
    WithdrawRequest,
    stored_secrets,
)
from aibi.core.schema.output import Output, data, text
from aibi.core.schema.pack_api import ConfinedPath, ImportNote, ImportOptions, PackRegistry
from aibi.core.schema.refusals import Limit, Refusal, RefusalCode
from aibi.core.store import sessions
from aibi.core.store.carry import Change
from aibi.core.store.changes import (
    accept_preview,
    draft_changes,
    draft_descriptor,
    draft_descriptors,
    edits_preview,
    withdraw_preview,
)
from aibi.core.store.derivations import utc
from aibi.core.store.edits import EditRefused, edits_content
from aibi.core.store.erasure import erase
from aibi.core.store.proposals import (
    ProposersRun,
    Skipped,
    curation_queue,
    reject_proposal,
    reject_proposals,
    run_proposers,
)
from aibi.core.store.protection import Replaced, replaced
from aibi.core.store.sessions import Opened
from aibi.core.store.store import Store, StoreRefused, latest_of

DATASET_PATTERN = r"^[a-z](?:_?[a-z0-9])*_?$"
"""A dataset id in a path: an identifier, which never holds ``__`` (§5.1)."""
_DESCRIPTOR_CHARACTERS = 4 + MAX_IDENTIFIER + 1 + 16 * (MAX_IDENTIFIER + 1)

DatasetParameter = Annotated[str, PathParameter(pattern=DATASET_PATTERN, max_length=MAX_IDENTIFIER)]
DescriptorParameter = Annotated[str, PathParameter(max_length=_DESCRIPTOR_CHARACTERS)]
AfterQuery = Annotated[str | None, Query(max_length=_DESCRIPTOR_CHARACTERS)]
ProposalParameter = Annotated[int, PathParameter(ge=1, le=MAX_SAFE_INTEGER)]
ReleaseQuery = Annotated[
    str | None, Query(pattern=r"^(?:[1-9][0-9]{0,15}|draft|sha256:[0-9a-f]{64})$")
]
LabelQuery = Annotated[int | None, Query(ge=1, le=MAX_SAFE_INTEGER)]
DraftQuery = Annotated[str, Query(pattern=r"^sha256:[0-9a-f]{64}$")]
ManifestQuery = Annotated[str, Query(pattern=r"^sha256:[0-9a-f]{64}$")]
StateQuery = Annotated[str | None, Query(pattern=r"^sha256:[0-9a-f]{64}$")]
StartQuery = Annotated[int | None, Query(ge=1, le=MAX_SAFE_INTEGER)]
ExtensionQuery = Annotated[str, Query(min_length=1, max_length=16)]


@dataclass(frozen=True)
class Services:
    """What the operator router calls: the store, the upload area, the import directories
    (real paths, checked at start) and the server's import limits (D253)."""

    store: Store
    uploads: UploadArea
    import_directories: tuple[Path, ...]
    limits: ImportLimits
    registry: PackRegistry | None = None
    concurrent_imports: int = 2
    """Uploads, imports, re-imports and erasures that run at once (D266)."""
    upload_idle_seconds: float = 60
    """How long an upload, or a JSON body, may send nothing before it is refused (D266)."""
    upload_min_bytes_per_second: int = 32 * 1024
    """The slowest an upload, or a JSON body, may average, after ``upload_idle_seconds``
    (D266)."""
    max_body_bytes: int = MAX_BODY_BYTES
    """The largest JSON body request protection lets through (D260): with the slowest rate, the
    deadline of a body that does not declare its length."""
    token_digest: bytes | None = field(default=None, repr=False)
    """The configured curator token's SHA-256, which stored text may not hold anywhere (D265)."""
    connections: Mapping[str, Connection] = field(default_factory=dict[str, Connection])
    """The named database connections of the configuration, by name (D253, D305)."""


UPLOAD_OPERATION = "upload"
"""The operation id of an upload, whose body is the file's bytes (``application/octet-stream``)."""


@dataclass(frozen=True)
class OperatorBody[M: BaseModel]:
    """An operator route's JSON body, declared once: the model ``_body`` reads it as, the route's
    name (its handler's), its operation id and its summary, which the route and the OpenAPI
    document take from here (``api.openapi``)."""

    model: type[M]
    name: str
    operation: str

    @property
    def summary(self) -> str:
        """The route's summary in the OpenAPI document: its name as words, without the trailing
        underscore a handler's name takes to avoid a keyword or a builtin."""
        return self.name.strip("_").replace("_", " ").title()


IMPORT_BODY = OperatorBody(ImportRequest, "import_", "import_dataset")
REIMPORT_BODY = OperatorBody(ReimportRequest, "reimport", "reimport")
WITHDRAW_BODY = OperatorBody(WithdrawRequest, "withdraw", "withdraw")
ERASE_BODY = OperatorBody(EraseRequest, "erase_", "erase_dataset")
PROPOSERS_BODY = OperatorBody(Empty, "proposers", "proposers")
REJECT_BODY = OperatorBody(Empty, "reject", "reject")
REJECT_ALL_BODY = OperatorBody(RejectProposals, "reject_all", "reject_all")
ISSUANCE_BODY = OperatorBody(IssuanceRequest, "issuance", "issuance")
PRUNE_BODY = OperatorBody(PruneRequest, "prune", "prune")
OPEN_BODY = OperatorBody(OpenRequest, "open_", "open_session")
CHANGE_BODY = OperatorBody(SessionChange, "change", "change")
PREVIEW_BODY = OperatorBody(EditsPreviewRequest, "preview_edits", "edits_preview")
PUBLISH_BODY = OperatorBody(SessionEnd, "publish", "publish")
DISCARD_BODY = OperatorBody(SessionEnd, "discard", "discard")
TAKE_OVER_BODY = OperatorBody(TakeOver, "take_over", "take_over")
OPERATOR_BODIES: tuple[OperatorBody[BaseModel], ...] = (
    IMPORT_BODY,
    REIMPORT_BODY,
    WITHDRAW_BODY,
    ERASE_BODY,
    PROPOSERS_BODY,
    REJECT_BODY,
    REJECT_ALL_BODY,
    ISSUANCE_BODY,
    PRUNE_BODY,
    OPEN_BODY,
    CHANGE_BODY,
    PREVIEW_BODY,
    PUBLISH_BODY,
    DISCARD_BODY,
    TAKE_OVER_BODY,
)
"""Every operator route with a JSON body; a test reads ``_body``'s calls from this source."""


def require_operator(request: Request) -> str:
    """The request's attribution, ``operator:<name>``, which request protection recorded; a
    request without one is refused as one without the curator token."""
    found = request.scope.get(OPERATOR_KEY)
    if not isinstance(found, str):
        raise HTTPException(status_code=401)
    kind, _, name = found.partition(":")
    if kind != "operator" or not valid_name(name):
        raise HTTPException(status_code=401)
    return found


Operator = Annotated[str, Depends(require_operator)]


def _by_a_browser(request: Request) -> bool:
    """Whether a browser sent it, as request protection's record says; so taken without one."""
    found = classified(request.scope)
    return found is None or found.browser


def _unnamed(path: str) -> Refusal:
    """The refusal of a browser's accept that does not name the content it was shown, or the
    session's state it was shown at (D467)."""
    return Refusal(
        code=RefusalCode.INVALID_VALUE,
        path=path,
        message=[
            text(
                "A browser's accept names the content of the proposal it was shown, and the "
                "session's state it was shown at (GET "
                "/operator/datasets/<dataset>/session/proposals/<proposal>)"
            )
        ],
    )


_NEEDS_LISTING = (
    "A browser's publish or discard names the state the draft's changes were listed at "
    "(GET /operator/datasets/<dataset>/session/changes)"
)
_NEEDS_PREVIEW = (
    "A browser's withdrawal names the state of the dataset's releases that it was shown at "
    "(GET /operator/datasets/<dataset>/withdrawal)"
)


def _shown_to_a_browser(request: Request, state: str | None, needed: str) -> None:
    """Refuse a browser's request, with ``needed``, that does not give the ``state`` it was shown
    at, before the store is asked anything: a publish or a discard (D465, D468), a withdrawal
    (D490)."""
    if state is None and _by_a_browser(request):
        raise StoreRefused(RefusalCode.INVALID_VALUE, needed)


def _json(output: Output) -> Response:
    return Response(output.model_dump_json(), media_type="application/json")


def _loaded[M: BaseModel](source: bytes, model: type[M], digest: bytes | None) -> M | Response:
    loaded = load_request(source, model)
    refused = loaded.refusals
    if loaded.value is not None:
        refused = stored_secrets(loaded.value, digest)
        if not refused:
            return loaded.value
    body = Refusals(refusals=refused).model_dump_json()
    return Response(body, status_code=422, media_type="application/json")


async def _body[M: BaseModel](
    services: Services, request: Request, expected: OperatorBody[M]
) -> M | Response:
    """The body, received within its deadlines (``bodies.Deadlines``) and read as the route's
    model in a worker thread, or the response that refuses it (422)."""
    length = declared_length(request.headers.raw)
    deadlines = _deadlines(services, services.max_body_bytes if length is None else length)
    stream = request.stream()
    try:
        source = await deadlines.read(stream)
    finally:
        await stream.aclose()
    return await anyio.to_thread.run_sync(_loaded, source, expected.model, services.token_digest)


def _note(note: ImportNote) -> QueueNote:
    return QueueNote(
        kind=note.kind,
        subject=note.subject,
        message=list(note.message),
        count=note.count,
        rows=list(note.rows),
    )


def _change(change: Change) -> ChangeNote:
    return ChangeNote(
        descriptor=change.descriptor, pointer=change.pointer, happened=change.happened
    )


def _skipped(skipped: Skipped) -> SkippedProposal:
    return SkippedProposal(
        pack=skipped.pack,
        descriptor=skipped.descriptor,
        pointer=skipped.pointer,
        codes=list(skipped.codes),
    )


def _prefix[T, M: Output](
    items: Sequence[T], made: Callable[[T], M], most_bytes: int
) -> tuple[list[M], int]:
    """The items an answer gives, as ``made`` makes each, and how many it leaves out (D470): in
    order, until ``MAX_QUEUE_ITEMS`` of them or ``most_bytes`` of their JSON, a comma for each
    counted. The first that does not fit ends the list, and none after it is made."""
    listed: list[M] = []
    size = 0
    for item in items:
        if len(listed) == MAX_QUEUE_ITEMS:
            break
        output = made(item)
        size += len(output.model_dump_json().encode()) + 1
        if size > most_bytes:
            break
        listed.append(output)
    return listed, len(items) - len(listed)


def _ran(run: ProposersRun | None) -> ProposersRan | None:
    if run is None:
        return None
    proposals = run.proposals[:MAX_QUEUE_ITEMS]
    skipped, left_out = _prefix(run.skipped, _skipped, PUBLISHED_SKIPPED_BYTES)
    return ProposersRan(
        release=run.release,
        proposals=list(proposals),
        proposals_truncated=(len(run.proposals) - len(proposals)) or None,
        skipped=skipped,
        truncated=(run.truncated + left_out) or None,
    )


def _published(dataset: str, published: Published) -> ImportPublished:
    """What an import or a re-import published, bounded (D470): the report itself is stored whole,
    and nothing here can undo the publish."""
    notes, notes_left_out = _prefix(published.notes, _note, PUBLISHED_NOTES_BYTES)
    changes, changes_left_out = _prefix(published.changes, _change, PUBLISHED_CHANGES_BYTES)
    return ImportPublished(
        dataset=dataset,
        label=published.label,
        manifest=published.manifest,
        notes=notes,
        notes_truncated=notes_left_out or None,
        changes=changes,
        changes_truncated=changes_left_out or None,
        proposers=_ran(published.proposers),
    )


def _replaces(dataset: str, found: Replaced) -> Replaces:
    """What a re-import would replace, its tables a prefix as D470's lists are (D472)."""
    tables, left_out = _prefix(found.tables, lambda table: table, REPLACES_TABLES_BYTES)
    return Replaces(
        dataset=dataset,
        label=found.label,
        release=found.release,
        label_held=found.label_held,
        name_held=found.name_held,
        name=found.name,
        min_cell_count=found.min_cell_count,
        allow_row_ids=found.allow_row_ids,
        importers=list(found.importers),
        curated=found.curated,
        tables=tables,
        tables_truncated=left_out or None,
    )


def _opened(dataset: str, opened: Opened) -> SessionOpened:
    return SessionOpened(
        dataset=dataset,
        session=opened.session,
        base=opened.base,
        draft=opened.draft,
        handle=opened.handle,
    )


def _known(store: Store, dataset: str) -> None:
    if not store.labels(dataset):
        raise StoreRefused(RefusalCode.UNKNOWN_DATASET, "No release of the dataset was published")


def _deadlines(services: Services, length: int) -> Deadlines:
    return Deadlines.of(services.upload_idle_seconds, services.upload_min_bytes_per_second, length)


def _state(store: Store, dataset: str) -> DatasetState:
    """A dataset's labels and its open session, read as one moment under the store's lock, and
    ``latest`` from those same labels, so that no answer mixes two (D468)."""
    with store.lock:
        _known(store, dataset)
        labels = store.labels(dataset)
        session = store.db.open_session_of(dataset)
    latest = latest_of(labels)
    return DatasetState(
        dataset=dataset,
        latest=None if latest is None else latest.label,
        labels=[
            LabelState(
                label=label.label,
                manifest=label.manifest,
                status="withdrawn" if label.withdrawn else "published",
            )
            for label in labels
        ],
        session=None
        if session is None
        else OpenSession(
            session=session.id, base=session.base, draft=session.draft, opened_by=session.opened_by
        ),
    )


class _Places:
    """The places of what runs at once: the uploads, imports, re-imports and erasures (D266), or
    the previews (D466, D471, D490). ``refusal`` makes the refusal of one more."""

    def __init__(self, count: int, refusal: Callable[[], StoreRefused]) -> None:
        self._refusal = refusal
        self._free = threading.BoundedSemaphore(count)

    @contextmanager
    def taken(self) -> Generator[None]:
        if not self._free.acquire(blocking=False):
            raise self._refusal()
        try:
            yield
        finally:
            self._free.release()


def _no_place(count: int) -> StoreRefused:
    return StoreRefused(
        RefusalCode.LIMIT_EXCEEDED,
        f"{count} uploads, imports, re-imports or erasures are running; try again once one ends",
        limit=Limit(name=CONCURRENT_IMPORTS, max=count),
    )


def _previewing() -> StoreRefused:
    return StoreRefused(
        RefusalCode.LIMIT_EXCEEDED,
        "Another preview of what a change would do is being worked out, and only one is at a "
        "time; try again in a moment",
        limit=Limit(name=CONCURRENT_PREVIEWS, max=MAX_CONCURRENT_PREVIEWS),
    )


def operator_router(services: Services) -> APIRouter:
    """The router, at ``/operator``, every route behind ``require_operator``."""
    router = APIRouter(prefix=OPERATOR_PREFIX, dependencies=[Depends(require_operator)])
    store = services.store
    places = _Places(services.concurrent_imports, partial(_no_place, services.concurrent_imports))
    previews = _Places(MAX_CONCURRENT_PREVIEWS, _previewing)

    async def answered(call: Callable[[], Output]) -> Response:
        """What ``call`` gives, made and written in a worker thread, whatever its size, never on the
        event loop (D471). A route that is a coroutine answers through this or ``working_out``, and
        the others run in a thread, as the handlers of what is refused do (``api.errors``); a test
        holds each to it."""
        return await anyio.to_thread.run_sync(lambda: _json(call()))

    async def answered_known(dataset: str, call: Callable[[], Output]) -> Response:
        def known() -> Output:
            _known(store, dataset)
            return call()

        return await answered(known)

    # --- Reads ---------------------------------------------------------------------------

    @router.get("/csrf", response_model=Csrf, operation_id="csrf")
    def csrf(request: Request) -> Response:
        token = request.scope.get(CSRF_KEY)
        if not isinstance(token, str):
            raise HTTPException(status_code=401)
        return _json(Csrf(csrf=token))

    @router.get("/datasets", response_model=Datasets, operation_id="datasets")
    def datasets() -> Response:
        return _json(Datasets(datasets=[_state(store, found) for found in store.datasets()]))

    @router.get("/datasets/{dataset}", response_model=DatasetState, operation_id="dataset_state")
    def dataset_state(dataset: DatasetParameter) -> Response:
        return _json(_state(store, dataset))

    @router.get("/datasets/{dataset}/queue", response_model=CurationQueue, operation_id="queue")
    def queue(dataset: DatasetParameter, release: LabelQuery = None) -> Response:
        _known(store, dataset)
        return _json(curation_queue(store, dataset, release=release))

    @router.get(
        "/datasets/{dataset}/descriptors/{descriptor}",
        response_model=DescriptorShown,
        operation_id="descriptor",
    )
    def descriptor(
        dataset: DatasetParameter, descriptor: DescriptorParameter, release: ReleaseQuery = None
    ) -> Response:
        _known(store, dataset)
        pinned: int | str | None = release
        if release is not None and release.isdigit():
            pinned = int(release)
        resolution = store.resolve(dataset, pinned)
        if resolution.status == "withdrawn":
            raise StoreRefused(
                RefusalCode.RELEASE_WITHDRAWN,
                "The release was withdrawn: its descriptors are not kept",
            )
        if resolution.status == "discarded" or resolution.label is None:
            raise StoreRefused(RefusalCode.UNKNOWN_RELEASE, "That draft state was discarded")
        with store.pin() as pin:
            pin.manifest(resolution.manifest)
            held = store.descriptors(resolution.manifest)
        found = next((item for item in held if item.id == descriptor), None)
        if found is None:
            raise StoreRefused(RefusalCode.NOT_FOUND, "The release holds no descriptor of that id")
        shown = DescriptorShown(
            dataset=dataset,
            release=resolution.manifest,
            label=resolution.label,
            descriptor=found.model_dump(mode="json"),
        )
        return _json(shown)

    @router.get(
        "/datasets/{dataset}/session/changes",
        response_model=DraftChanges,
        operation_id="session_changes",
    )
    def session_changes(
        dataset: DatasetParameter,
        draft: DraftQuery,
        state: StateQuery = None,
        start: StartQuery = None,
    ) -> Response:
        _known(store, dataset)
        return _json(draft_changes(store, dataset, draft, state=state, start=start))

    @router.get(
        "/datasets/{dataset}/session/proposals/{proposal}",
        response_model=AcceptPreview,
        operation_id="accept_preview",
        name="accept_preview",
    )
    def preview(
        dataset: DatasetParameter, proposal: ProposalParameter, draft: DraftQuery, by: Operator
    ) -> Response:
        with previews.taken():
            _known(store, dataset)
            found = accept_preview(store, dataset, draft, proposal, by, registry=services.registry)
            return _json(found)

    @router.get(
        "/datasets/{dataset}/session/descriptors",
        response_model=DraftDescriptors,
        operation_id="session_descriptors",
    )
    def session_descriptors(
        dataset: DatasetParameter, draft: DraftQuery, after: AfterQuery = None
    ) -> Response:
        _known(store, dataset)
        return _json(draft_descriptors(store, dataset, draft, after=after))

    @router.get(
        "/datasets/{dataset}/session/descriptors/{descriptor}",
        response_model=DraftDescriptorShown,
        operation_id="session_descriptor",
    )
    def session_descriptor(
        dataset: DatasetParameter, descriptor: DescriptorParameter, draft: DraftQuery
    ) -> Response:
        _known(store, dataset)
        return _json(draft_descriptor(store, dataset, draft, descriptor))

    @router.get("/datasets/{dataset}/replaces", response_model=Replaces, operation_id="replaces")
    def replaces(dataset: DatasetParameter) -> Response:
        _known(store, dataset)
        found = replaced(store, dataset, token_digest=services.token_digest)
        return _json(_replaces(dataset, found))

    @router.get(
        "/datasets/{dataset}/withdrawal",
        response_model=WithdrawPreview,
        operation_id="withdraw_preview",
    )
    def withdrawal(dataset: DatasetParameter, release: ManifestQuery) -> Response:
        with previews.taken():
            _known(store, dataset)
            return _json(withdraw_preview(store, dataset, release))

    # --- Uploads and imports -------------------------------------------------------------

    @router.post(
        "/datasets/{dataset}/uploads", response_model=Uploaded, operation_id=UPLOAD_OPERATION
    )
    async def upload(
        dataset: DatasetParameter, extension: ExtensionQuery, request: Request
    ) -> Response:
        length = declared_length(request.headers.raw)
        if length is None:
            raise StoreRefused(
                RefusalCode.LENGTH_REQUIRED,
                "An upload declares its length in one Content-Length header, without "
                "Transfer-Encoding",
            )
        deadlines = _deadlines(services, length)
        stream = request.stream()
        size = 0

        def chunks() -> Iterator[bytes]:
            nonlocal size
            while (chunk := anyio.from_thread.run(deadlines.next_chunk, stream)) is not None:
                size += len(chunk)
                yield chunk

        def put() -> Uploaded:
            with places.taken():
                stored = services.uploads.put(
                    dataset, chunks(), extension, limit=services.limits.import_bytes
                )
            return Uploaded(dataset=dataset, upload=stored.name, bytes=size)

        try:
            return await answered(put)
        finally:
            await stream.aclose()

    def source_of(
        confinement: Confinement, dataset: str, request: ImportRequest | ReimportRequest
    ) -> ConfinedPath | Resolved:
        given = request.source
        if isinstance(given, PathSource):
            return confinement.confine(given.path)
        if isinstance(given, ConnectionSource):
            connection = services.connections.get(given.connection)
            if connection is None:
                raise refused(
                    RefusalCode.INVALID_VALUE,
                    "The server has no connection named ",
                    data(given.connection),
                    alternatives=[data(name) for name in sorted(services.connections)],
                )
            return resolve(connection, confinement)
        digest, _, extension = given.upload.partition(".")
        return confinement.confine(services.uploads.path(dataset, digest, extension))

    def importing(dataset: str, request: ImportRequest | ReimportRequest, by: str) -> Output:
        with places.taken():
            if isinstance(request, ReimportRequest):
                _known(store, dataset)
            confinement = Confinement.of(services.uploads.root, *services.import_directories)
            source = source_of(confinement, dataset, request)
            options = ImportOptions(
                dataset=dataset,
                reader=confinement,
                limits=services.limits,
                at=store.now(),
                name=request.name,
                original_name=request.original_name,
            )
            operation = (
                partial(
                    reimport_dataset,
                    expected=request.expected,
                    gives_up=request.gives_up,
                    same=request.same,
                    keeps=request.keeps,
                    read=request.read,
                )
                if isinstance(request, ReimportRequest)
                else partial(import_dataset, after_withdrawal=request.after_withdrawal)
            )
            published = operation(
                store, source, options, by, registry=services.registry, pack=request.pack
            )
        return _published(dataset, published)

    @router.post(
        "/datasets/{dataset}/import",
        response_model=ImportPublished,
        name=IMPORT_BODY.name,
        operation_id=IMPORT_BODY.operation,
        summary=IMPORT_BODY.summary,
    )
    async def import_(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, IMPORT_BODY)
        if isinstance(body, Response):
            return body
        return await answered(partial(importing, dataset, body, by))

    @router.post(
        "/datasets/{dataset}/reimport",
        response_model=ImportPublished,
        name=REIMPORT_BODY.name,
        operation_id=REIMPORT_BODY.operation,
    )
    async def reimport(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, REIMPORT_BODY)
        if isinstance(body, Response):
            return body
        if _by_a_browser(request) and body.expected is None:
            raise StoreRefused(
                RefusalCode.INVALID_VALUE,
                "A browser's re-import names the release it was shown (expected, the manifest "
                "GET /operator/datasets/<dataset> gives the latest)",
            )
        return await answered(partial(importing, dataset, body, by))

    # --- Withdrawal, erasure and proposers -----------------------------------------------

    def withdrawing(dataset: str, request: WithdrawRequest, by: str) -> Withdrawn:
        done = store.withdraw(dataset, request.release, by, state=request.state)
        return Withdrawn(dataset=dataset, manifest=done.manifest, labels=list(done.labels))

    @router.post(
        "/datasets/{dataset}/withdraw",
        response_model=Withdrawn,
        name=WITHDRAW_BODY.name,
        operation_id=WITHDRAW_BODY.operation,
    )
    async def withdraw(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, WITHDRAW_BODY)
        if isinstance(body, Response):
            return body
        _shown_to_a_browser(request, body.state, _NEEDS_PREVIEW)
        return await answered_known(dataset, partial(withdrawing, dataset, body, by))

    def erasing(dataset: str, request: EraseRequest, by: str) -> ErasedOut:
        with places.taken():
            _known(store, dataset)
            erased = erase(
                store,
                dataset,
                request.table,
                list(request.key),
                by,
                uploads=services.uploads.delete_dataset,
                redact_only=request.redact_only,
            )
        return ErasedOut(
            dataset=dataset,
            withdrawn=list(erased.withdrawn),
            terms=erased.terms,
            redacted=erased.redacted,
            uploads_pending=erased.uploads_pending,
        )

    @router.post(
        "/datasets/{dataset}/erase",
        response_model=ErasedOut,
        name=ERASE_BODY.name,
        operation_id=ERASE_BODY.operation,
        summary=ERASE_BODY.summary,
    )
    async def erase_(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, ERASE_BODY)
        if isinstance(body, Response):
            return body
        return await answered(partial(erasing, dataset, body, by))

    def proposing(dataset: str) -> ProposersRan:
        if store.latest(dataset) is None:
            raise StoreRefused(RefusalCode.UNKNOWN_RELEASE, "The dataset has no published release")
        if services.registry is None:
            return ProposersRan(release=None, proposals=[], skipped=[])
        ran = _ran(run_proposers(store, dataset, services.registry))
        assert ran is not None
        return ran

    @router.post(
        "/datasets/{dataset}/proposers",
        response_model=ProposersRan,
        name=PROPOSERS_BODY.name,
        operation_id=PROPOSERS_BODY.operation,
    )
    async def proposers(dataset: DatasetParameter, request: Request) -> Response:
        body = await _body(services, request, PROPOSERS_BODY)
        if isinstance(body, Response):
            return body
        return await answered_known(dataset, partial(proposing, dataset))

    def rejecting_one(dataset: str, proposal: int, by: str) -> Rejected:
        reject_proposal(store, dataset, proposal, by)
        return Rejected(dataset=dataset, proposal=proposal)

    @router.post(
        "/datasets/{dataset}/proposals/{proposal}/reject",
        response_model=Rejected,
        name=REJECT_BODY.name,
        operation_id=REJECT_BODY.operation,
    )
    async def reject(
        dataset: DatasetParameter, proposal: ProposalParameter, request: Request, by: Operator
    ) -> Response:
        body = await _body(services, request, REJECT_BODY)
        if isinstance(body, Response):
            return body
        return await answered_known(dataset, partial(rejecting_one, dataset, proposal, by))

    def rejecting(dataset: str, request: RejectProposals, by: str) -> ProposalsRejected:
        rejected, kept = reject_proposals(
            store, dataset, by, proposer=request.proposer, kind=request.kind
        )
        return ProposalsRejected(dataset=dataset, rejected=rejected, kept=kept)

    @router.post(
        "/datasets/{dataset}/proposals/reject",
        response_model=ProposalsRejected,
        name=REJECT_ALL_BODY.name,
        operation_id=REJECT_ALL_BODY.operation,
    )
    async def reject_all(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, REJECT_ALL_BODY)
        if isinstance(body, Response):
            return body
        return await answered_known(dataset, partial(rejecting, dataset, body, by))

    # --- The derivation log --------------------------------------------------------------

    def logged(request: IssuanceRequest) -> LoggedIssuance:
        found = store.derivations.issuance(request.id)
        if found is None:
            raise StoreRefused(RefusalCode.NOT_FOUND, "The log holds no issuance of that id")
        return LoggedIssuance(
            id=found.id,
            derivation=found.derivation,
            tool=found.tool,
            document=found.written,
            params=found.params,
            sql=found.sql,
            values_from=found.values_from,
            engine=found.engine,
            packs=cast(dict[str, JsonValue], found.packs),
            at=found.at,
        )

    @router.post(
        "/log/issuance",
        response_model=LoggedIssuance,
        name=ISSUANCE_BODY.name,
        operation_id=ISSUANCE_BODY.operation,
    )
    async def issuance(request: Request) -> Response:
        body = await _body(services, request, ISSUANCE_BODY)
        if isinstance(body, Response):
            return body
        return await answered(partial(logged, body))

    def pruning(request: PruneRequest) -> Pruned:
        log = store.derivations
        if request.before is None:
            before, results = log.expired("cohort"), log.expired("result")
            if before is None and results is None:
                raise StoreRefused(
                    RefusalCode.MISSING_MEMBER,
                    "The configuration keeps every issuance until an operator prunes: give "
                    "before, the time to prune every issuance before",
                )
        else:
            before = results = request.before
        try:
            cutoff = None if before is None else utc(before)
            results = None if results is None else utc(results)
        except ValueError:
            raise StoreRefused(
                RefusalCode.INVALID_VALUE, "before is an RFC 3339 time with its offset"
            ) from None
        pruned = log.prune(cutoff, results_before=results)
        return Pruned(pruned=pruned, before=cutoff, results_before=results, log_bytes=log.usage())

    @router.post(
        "/log/prune", response_model=Pruned, name=PRUNE_BODY.name, operation_id=PRUNE_BODY.operation
    )
    async def prune(request: Request) -> Response:
        body = await _body(services, request, PRUNE_BODY)
        if isinstance(body, Response):
            return body
        return await answered(partial(pruning, body))

    # --- Sessions ------------------------------------------------------------------------

    def opening(dataset: str, request: OpenRequest, by: str) -> SessionOpened:
        opened = sessions.open_session(store, dataset, by, release=request.release)
        return _opened(dataset, opened)

    @router.post(
        "/datasets/{dataset}/session/open",
        response_model=SessionOpened,
        name=OPEN_BODY.name,
        operation_id=OPEN_BODY.operation,
        summary=OPEN_BODY.summary,
    )
    async def open_(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, OPEN_BODY)
        if isinstance(body, Response):
            return body
        if body.release is None and _by_a_browser(request):
            raise StoreRefused(
                RefusalCode.INVALID_VALUE,
                "A browser's opening of a session names the release it was shown as the latest "
                "(GET /operator/datasets/<dataset>)",
            )
        return await answered_known(dataset, partial(opening, dataset, body, by))

    def changing(dataset: str, request: SessionChange, by: str) -> DraftChanged:
        content = edits_content(request.edits)
        if request.edits_content is not None and request.edits_content != content:
            raise EditRefused(
                [
                    Refusal(
                        code=RefusalCode.INVALID_VALUE,
                        path="/edits_content",
                        message=[text("The edits are not those that were shown")],
                    )
                ]
            )
        given = (store, dataset, request.handle, request.expected, request, by)
        draft = sessions.change(*given, state=request.state, registry=services.registry)
        # A change is made whole or not at all (D245), so every accept of its edits was.
        accepted = sorted(edit.proposal for edit in request.edits if isinstance(edit, Accept))
        return DraftChanged(dataset=dataset, draft=draft, accepted=accepted, edits_content=content)

    @router.post(
        "/datasets/{dataset}/session/change",
        response_model=DraftChanged,
        name=CHANGE_BODY.name,
        operation_id=CHANGE_BODY.operation,
    )
    async def change(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, CHANGE_BODY)
        if isinstance(body, Response):
            return body
        accepts = [(at, edit) for at, edit in enumerate(body.edits) if isinstance(edit, Accept)]
        unnamed = [f"/edits/{at}/content" for at, edit in accepts if edit.content is None]
        unnamed += ["/state"] if accepts and body.state is None else []
        if unnamed and _by_a_browser(request):
            raise EditRefused([_unnamed(path) for path in unnamed])
        return await answered_known(dataset, partial(changing, dataset, body, by))

    def working_out(dataset: str, request: EditsPreviewRequest, by: str) -> Response:
        with previews.taken():
            _known(store, dataset)
            given = (store, dataset, request.draft, request.edits, by)
            return _json(edits_preview(*given, registry=services.registry))

    @router.post(
        "/datasets/{dataset}/session/preview",
        response_model=EditsPreview,
        name=PREVIEW_BODY.name,
        operation_id=PREVIEW_BODY.operation,
    )
    async def preview_edits(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, PREVIEW_BODY)
        if isinstance(body, Response):
            return body
        return await anyio.to_thread.run_sync(working_out, dataset, body, by)

    def publishing(dataset: str, request: SessionEnd, by: str) -> SessionPublishedOut:
        given = (store, dataset, request.handle, request.expected, by)
        published = sessions.publish(*given, state=request.state, registry=services.registry)
        return SessionPublishedOut(
            dataset=dataset,
            session=published.session,
            label=published.label,
            manifest=published.manifest,
            proposers=_ran(published.proposers),
        )

    @router.post(
        "/datasets/{dataset}/session/publish",
        response_model=SessionPublishedOut,
        name=PUBLISH_BODY.name,
        operation_id=PUBLISH_BODY.operation,
    )
    async def publish(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, PUBLISH_BODY)
        if isinstance(body, Response):
            return body
        _shown_to_a_browser(request, body.state, _NEEDS_LISTING)
        return await answered_known(dataset, partial(publishing, dataset, body, by))

    def discarding(dataset: str, request: SessionEnd, by: str) -> SessionEnded:
        given = (store, dataset, request.handle, request.expected, by)
        sessions.discard(*given, state=request.state)
        return SessionEnded(dataset=dataset, outcome="discarded")

    @router.post(
        "/datasets/{dataset}/session/discard",
        response_model=SessionEnded,
        name=DISCARD_BODY.name,
        operation_id=DISCARD_BODY.operation,
    )
    async def discard(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, DISCARD_BODY)
        if isinstance(body, Response):
            return body
        _shown_to_a_browser(request, body.state, _NEEDS_LISTING)
        return await answered_known(dataset, partial(discarding, dataset, body, by))

    def taking(dataset: str, request: TakeOver, by: str) -> SessionOpened:
        session, expected = request.session, request.expected
        opened = sessions.take_over(store, dataset, by, session=session, expected=expected)
        return _opened(dataset, opened)

    @router.post(
        "/datasets/{dataset}/session/take-over",
        response_model=SessionOpened,
        name=TAKE_OVER_BODY.name,
        operation_id=TAKE_OVER_BODY.operation,
    )
    async def take_over(dataset: DatasetParameter, request: Request, by: Operator) -> Response:
        body = await _body(services, request, TAKE_OVER_BODY)
        if isinstance(body, Response):
            return body
        browser = _by_a_browser(request)
        if (body.session is None) != (body.expected is None) or (browser and body.session is None):
            raise StoreRefused(
                RefusalCode.INVALID_VALUE,
                "A take-over names the session and the draft it was shown (GET "
                "/operator/datasets/<dataset>), both or neither, and a browser's names both",
            )
        return await answered_known(dataset, partial(taking, dataset, body, by))

    return router


__all__ = [
    "DATASET_PATTERN",
    "OPERATOR_BODIES",
    "UPLOAD_OPERATION",
    "Operator",
    "OperatorBody",
    "Services",
    "operator_router",
    "require_operator",
]
