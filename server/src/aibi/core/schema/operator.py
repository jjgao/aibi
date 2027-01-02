"""What the operator router and the server's own routes exchange (SPEC §11.2, §14, D260–D269).

**Requests** are strict, closed and frozen, as ``curation``'s are: a member a model does not name
is refused (``UNKNOWN_MEMBER``), and every list and string is bounded. A body is read by
``loading.load_request``, the bounded JSON parser of documents followed by these models, never by
the web framework, so duplicate keys, nesting and value counts are refused as in documents
(D260). Every union is chosen by a function, so that a refusal names the member a client gave
rather than the union's alternatives one by one.

**Secrets** never travel in a URL: a session handle is in bodies only (``SessionChange``,
``SessionEnd`` and ``SessionOpened``), and an erasure key in ``EraseRequest`` only; neither is
shown by a ``repr``, and no validation error of these models quotes its input (D267, D269).
``by`` is never part of a request: the server attributes every operator request to the operator
its header names (§5.1, D262). Nor does a request store a secret: text the server keeps from a
request (an import's ``name`` and ``original_name``, and a change's values, evidence and whole
descriptors put, member names included) that holds a token's or a handle's shape standing alone
(``SECRET_ALONE_RE``), as written or percent-decoded, or the configured curator token anywhere
(``holds_token_of``), is refused (``stored_secrets``, ``INVALID_VALUE``), since it would otherwise
be published in a release that every reader sees (D262, D265); a longer word that holds the shape,
such as an ordinary long column name, is kept.

**Outputs** are ``Output``s (§8.1). A dataset's state shows its open session's id, base, draft and
opener, never its handle; a draft's changes (``DraftChanges``, D463) show the first three, and what
an accept or other edits would change of it (``AcceptPreview``, D466; ``EditsPreview``, D471) its id
and draft, as do its descriptors, listed and one by one (``DraftDescriptors``,
``DraftDescriptorShown``). A draft's changes and the previews, that of a withdrawal among them
(``WithdrawPreview``, D490), say what they change of disclosure (``DisclosureChange``, D468), so
that no reader works it out from the changes.
"""

from collections.abc import Iterator, Sequence
from typing import Annotated, Literal, Self, cast

from pydantic import (
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    JsonValue,
    StrictBool,
    StringConstraints,
    Tag,
    model_validator,
)

from aibi.core.schema.catalog import ProposeDescriptor
from aibi.core.schema.cohorts import (
    ENGINE_RE,
    TIME_RE,
    CountCohort,
    DataObject,
    RecordJson,
)
from aibi.core.schema.curation import (
    ChangeRequest,
    DescriptorId,
    DraftEdit,
    QueueNote,
    QueueProposal,
    QueueText,
    QueueValue,
    ReleaseKind,
)
from aibi.core.schema.descriptors import (
    By,
    CurationPointer,
    DataScalar,
    Label,
    PositiveInt,
    Status,
    String,
    Timestamp,
)
from aibi.core.schema.errors import Problems, problem
from aibi.core.schema.ids import (
    MAX_COLUMNS,
    ColumnId,
    ColumnRef,
    DatasetId,
    DerivationId,
    Identifier,
    IssuanceId,
    PackId,
    RelationshipId,
    SettingRef,
    Sha256,
    SourceRef,
    TableId,
)
from aibi.core.schema.jsonio import escape_token
from aibi.core.schema.limits import (
    CHANGE_EDITS,
    GIVEN_UP,
    KEY_COLUMNS,
    MAX_CHANGE_EDITS,
    MAX_GIVEN_UP,
    MAX_NAME,
    MAX_NAMED_BY,
    MAX_POINTER,
    MAX_REPLACED_IMPORTERS,
    MAX_SAME_IDS,
    MAX_STRING,
    SAME_IDS,
    STRING_CHARACTERS,
    LimitName,
)
from aibi.core.schema.output import DATA_MARK, Count, FiniteJsonObject, Output, TextSegment, text
from aibi.core.schema.refusals import (
    SECRET_BLANK,
    Refusal,
    RefusalCode,
    blank_secrets,
    finish_refusals,
    holds_secret,
    holds_token_of,
)

HANDLE_RE = r"^ses_[A-Za-z0-9_-]{43}$"
"""A session handle (D244): ``ses_`` and 43 base64url characters."""
UPLOAD_EXTENSIONS = ("csv", "tsv", "txt", "xlsx", "xlsm", "ods", "parquet", "zip")
"""The extensions of the upload area (D234): those the file importer reads."""
UPLOAD_NAME_RE = rf"^[0-9a-f]{{64}}\.(?:{'|'.join(UPLOAD_EXTENSIONS)})$"
"""An upload's name in the upload area: its SHA-256 in hexadecimal and its extension."""

_HIDDEN = ConfigDict(hide_input_in_errors=True)


class _Request(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)


Handle = Annotated[str, StringConstraints(pattern=HANDLE_RE)]
"""A session handle as a request carries it; the store decides whether it is the current one
(``CONFLICT``)."""
UploadName = Annotated[str, StringConstraints(pattern=UPLOAD_NAME_RE)]


class PathSource(_Request):
    """An absolute path on the server, inside the upload area or an import directory (D232)."""

    path: Annotated[
        str,
        StringConstraints(min_length=1, max_length=MAX_STRING),
        LimitName(STRING_CHARACTERS),
    ]


class UploadSource(_Request):
    """An upload of the same dataset, by its name in the upload area (D234)."""

    upload: UploadName


class ConnectionSource(_Request):
    """A named connection of the server's configuration, by its name (§14, D305): never a
    host, a path or a credential."""

    connection: Identifier


_SOURCES = {"path": PathSource, "upload": UploadSource, "connection": ConnectionSource}


def _source(value: object) -> str | None:
    if isinstance(value, dict):
        given = [tag for tag in _SOURCES if tag in cast(dict[str, object], value)]
        return given[0] if len(given) == 1 else None
    return next((tag for tag, model in _SOURCES.items() if isinstance(value, model)), None)


Source = Annotated[
    Annotated[PathSource, Tag("path")]
    | Annotated[UploadSource, Tag("upload")]
    | Annotated[ConnectionSource, Tag("connection")],
    Discriminator(
        _source,
        custom_error_type="unknown_kind",
        custom_error_message=(
            "A source is a path on the server (path), an upload (upload) or a named connection "
            "(connection)"
        ),
    ),
]


class _Importing(_Request):
    """What an import and a re-import have both (D266). ``original_name`` is an upload's file
    name, which names the dataset and its tables (D226); ``pack`` names the pack whose importer
    reads the source, never a named connection's (D305). The limits are the server's, never a
    request's (D253)."""

    source: Source
    name: Label | None = None
    original_name: String | None = None
    pack: PackId | None = None


class ImportRequest(_Importing):
    """An import. ``after_withdrawal`` says that every release of the dataset was withdrawn and
    that this one starts without what they declared: without it such an import is refused
    (``PROTECTION_LOST``), and given where nothing was withdrawn it is refused too (D472)."""

    after_withdrawal: StrictBool = False


ALL = "all"
"""What a refusal names, and ``gives_up.settings`` gives, where all that is set on an id ends."""
ANY_OF = "gives_up.settings, any one of"
"""Before what a refusal names of which any may be why a release does not hold (D482)."""
TRIED = "given up already, and not enough"
"""Before what the request gave up, without which it does not hold either."""
Ended = Annotated[
    list[Annotated[str, Field(pattern="^(?:all|/.+)$", max_length=MAX_POINTER)]],
    Field(min_length=1, max_length=MAX_GIVEN_UP),
    LimitName(GIVEN_UP),
]
"""What ends, or is kept, of what is set on an id: fields' pointers, each once, or ``all``."""


class GivesUp(_Request):
    """What a re-import may lose of what keeps small counts hidden (D472): the ``tables`` whose
    ``withhold_under_k`` it drops, or lets go to another table (D476), and those that are not
    withheld and may have a withheld one's rows, by id and each once, and, with ``disclosure``, the
    dataset's ``min_cell_count`` lowered or gone, or row ids allowed. ``settings`` gives, by the id
    that the re-import asks about, what the refusal named: of a table or a column that is gone,
    ``all``, whatever is set on it, on a column of it, or names it, which is left behind (D476); of
    what is there still, a relationship, a coverage or an endpoint too, the pointers of the fields
    that are not to be kept, or cannot be, or ``all`` where the refusal names that: of what ends
    whole. Any of it that is enough for a release that does not hold will do, and where more would
    end than is given, the re-import asks again (D482). Either can show what it hid, now or in a
    later release. An id that is not asked about is refused, and ``all`` of what ends by field."""

    tables: Annotated[
        list[TableId],
        Field(max_length=MAX_GIVEN_UP, json_schema_extra={"uniqueItems": True}),
        LimitName(GIVEN_UP),
    ] = Field(default_factory=list[TableId])
    disclosure: StrictBool = False
    settings: Annotated[
        dict[SettingRef, Ended],
        Field(max_length=MAX_GIVEN_UP),
        LimitName(GIVEN_UP),
    ] = Field(default_factory=dict[SettingRef, Ended])

    @model_validator(mode="after")
    def _check(self) -> Self:
        found = Problems("GivesUp")
        for identifier, ended in self.settings.items():
            for index, each in _again(ended):
                error = problem("duplicate_entry", "A field is given up twice: ", shown=each)
                found.add(("settings", identifier, index), error)
        for index, table in _again(self.tables):
            error = problem("duplicate_entry", "A table is given up twice: ", shown=table)
            found.add(("tables", index), error)
        found.raise_any()
        return self


def _again(ids: Sequence[str]) -> Iterator[tuple[int, str]]:
    """Each id that comes a further time, with its place."""
    seen: set[str] = set()
    for index, each in enumerate(ids):
        if each in seen:
            yield index, each
        seen.add(each)


class ReimportRequest(_Importing):
    """A re-import. ``expected`` is the manifest of the release that was shown as the dataset's
    latest: given, nothing is read and nothing is published (``CONFLICT``) over another (D470).
    A browser's request must give it, and so must one that gives ``same``, ``keeps`` or
    ``gives_up``, which answer what was asked of that release; any other may leave it out.
    ``gives_up`` names what the new release loses of what keeps small counts hidden: without it
    nothing is published that loses any (``PROTECTION_LOST``, D472).
    ``same`` names the ids, of tables and of columns, that the re-import asks about and that are of
    the same table or column still: what is set on one that is not named, or names it, is given to
    no other (``CURATION_MOVED``, D476). ``keeps`` gives, by the id that the re-import asks about,
    the fields, or ``all``, whose setting stays over what the importer infers now, which is recorded
    with it (D482). ``read`` is the digest that each of these refusals names of the source as it was
    read, by which importer: ``same``, ``keeps`` and ``gives_up`` answer about that source alone,
    and of another, or without it, nothing of them is taken and nothing is published: all is asked
    about again, or, where nothing is asked, the answer is refused (``CONFLICT``, D488)."""

    expected: Sha256 | None = None
    gives_up: GivesUp | None = None
    keeps: Annotated[
        dict[SettingRef, Ended],
        Field(max_length=MAX_GIVEN_UP),
        LimitName(GIVEN_UP),
    ] = Field(default_factory=dict[SettingRef, Ended])
    read: Sha256 | None = None
    same: Annotated[
        list[SourceRef],
        Field(max_length=MAX_SAME_IDS, json_schema_extra={"uniqueItems": True}),
        LimitName(SAME_IDS),
    ] = Field(default_factory=list[SourceRef])

    @model_validator(mode="after")
    def _check(self) -> Self:
        found = Problems("ReimportRequest")
        for index, each in _again(self.same):
            error = problem("duplicate_entry", "An id is named twice: ", shown=each)
            found.add(("same", index), error)
        if self.read and not (self.keeps or self.same or self.gives_up not in (None, GivesUp())):
            says = "read is given with the answer that it is of: same, keeps or gives_up"
            found.add(("read",), problem("read_alone", says))
        ends = self.gives_up.settings if self.gives_up else {}
        for identifier, kept in self.keeps.items():
            for index, each in _again(kept):
                error = problem("duplicate_entry", "A field is kept twice: ", shown=each)
                found.add(("keeps", identifier, index), error)
            also = ends.get(identifier, ())
            if also and (ALL in (*also, *kept) or {*also} & {*kept}):
                error = problem("kept_and_given_up", "Both kept and given up: ", shown=identifier)
                found.add(("keeps", identifier), error)
        found.raise_any()
        return self


def _release(value: object) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return "label"
    return "manifest" if isinstance(value, str) else None


ReleaseRef = Annotated[
    Annotated[PositiveInt, Tag("label")] | Annotated[Sha256, Tag("manifest")],
    Discriminator(
        _release,
        custom_error_type="release_type",
        custom_error_message="A release is a label, a positive integer, or a manifest hash",
    ),
]


class WithdrawRequest(_Request):
    """The withdrawal of a release, of every label of its manifest. ``state`` is the one that
    ``WithdrawPreview`` gave: given, nothing is withdrawn (``CONFLICT``) once a release of the
    dataset was published or withdrawn since (D490). A browser's must give it, and a client that is
    not a browser, such as the operator CLI, may leave it out."""

    release: ReleaseRef
    state: Sha256 | None = None


class EraseRequest(_Request):
    """An erasure (D223, D269): the person's key in ``table``, its values in the key's order."""

    table: TableId
    key: Annotated[
        list[DataScalar], Field(min_length=1, max_length=MAX_COLUMNS), LimitName(KEY_COLUMNS)
    ] = Field(repr=False)
    redact_only: StrictBool = False


class Empty(_Request):
    """A body with nothing to say: ``{}``."""


class RejectProposals(_Request):
    """A rejection of every open proposal of one ``proposer``, or of every proposer of a
    ``kind``: exactly one of the two (D277)."""

    proposer: By | None = None
    kind: Literal["agent", "model", "importer"] | None = None


class IssuanceRequest(_Request):
    """An issuance of the derivation log, by its id, which the body carries so that no URL,
    and so no access log, holds it (D302)."""

    id: IssuanceId


class PruneRequest(_Request):
    """A pruning of every issuance recorded before ``before``, an RFC 3339 time with its offset;
    without it, of those of counts and of results before their configured periods
    (``keep_count_issuances_days``, ``keep_result_issuances_days``; D300, D318)."""

    before: Annotated[str, StringConstraints(max_length=64)] | None = None


class OpenRequest(_Request):
    """The opening of a session. ``release`` is the manifest of the release that was shown as the
    dataset's latest: given, no session is opened (``CONFLICT``) from another (D466). A browser's
    must give it (D467), and a client that is not a browser, such as the operator CLI, may leave it
    out."""

    release: Sha256 | None = None


class SessionChange(ChangeRequest):
    """A change to the draft (D245), with the session's handle and the draft it expects, and what
    names the edits that were shown (``edits_content``, as ``AcceptPreview`` and ``DraftChanged``
    have it): given, the change is refused (``INVALID_VALUE``) where its own are others (D466).
    ``state`` is the session's where they were shown (``AcceptPreview``, ``DraftChanges``): given,
    the change is refused (``CONFLICT``) at another. The draft alone does not say which proposals
    are accepted in the session, and so not which of them an accept would open again. A browser's
    change that accepts a proposal must give it (D467)."""

    model_config = _HIDDEN

    handle: Handle = Field(repr=False)
    expected: Sha256
    edits_content: Sha256 | None = None
    state: Sha256 | None = None


class EditsPreviewRequest(_Request):
    """What a change by ``edits`` would do to the open session's draft, which must be ``draft``
    (D471): the edits of a ``SessionChange``, but ``accept``, and no handle, since nothing is
    written. Their text is refused for a secret's shape as a change's is (``stored_secrets``)."""

    model_config = _HIDDEN

    draft: Sha256
    edits: Annotated[
        list[DraftEdit], Field(min_length=1, max_length=MAX_CHANGE_EDITS), LimitName(CHANGE_EDITS)
    ]


class SessionEnd(_Request):
    """A publish or a discard, with the session's handle and the draft it expects, and the
    ``state`` its changes were listed at (``DraftChanges``), where they were: the draft alone
    does not say which proposals a publish accepts. Without a ``state`` a publish accepts every
    proposal accepted in the session that the draft still holds then, and a discard ends the
    session as it is then, listed to the operator or not (D463): a browser's publish and its
    discard must give it (D465, D468), and a client that is not a browser, such as the operator CLI,
    may leave it out."""

    handle: Handle = Field(repr=False)
    expected: Sha256
    state: Sha256 | None = None


class TakeOver(_Request):
    """A take-over, with the open session and the draft it was shown (``GET …/datasets/{d}``),
    compared under the session's slot (D415): both, which a browser's request must give, or
    neither, which only a client that is not a browser, such as the operator CLI, may."""

    session: PositiveInt | None = None
    expected: Sha256 | None = None


_STORED_MESSAGE = (
    "Text the server keeps holds no token or handle, as written or percent-decoded; the value "
    "is not repeated here"
)


def _secret_pointers(value: JsonValue, at: str, digest: bytes | None) -> Iterator[str]:
    if isinstance(value, str):
        if _holds(value, digest):
            yield at
    elif isinstance(value, list):
        for index, member in enumerate(value):
            yield from _secret_pointers(member, f"{at}/{index}", digest)
    elif isinstance(value, dict):
        for key, member in value.items():
            secret = _holds(key, digest)
            where = f"{at}/{SECRET_BLANK if secret else escape_token(key)}"
            if secret:
                yield where
            yield from _secret_pointers(member, where, digest)


def _holds(value: str, digest: bytes | None) -> bool:
    return holds_secret(value) or (digest is not None and holds_token_of(value, digest))


def _stored(request: BaseModel) -> Iterator[tuple[str, JsonValue]]:
    """The text a request gives that the server keeps, by its pointer: an import's names, a
    change's values, evidence and whole descriptors put, a proposal's value and evidence, and the
    document a count records in the derivation log (D300). A preview of edits keeps nothing, and is
    read as the change it is of (D471)."""
    if isinstance(request, CountCohort):
        yield "/document", cast(JsonValue, dict(request.document))
    elif isinstance(request, _Importing):
        for member in ("name", "original_name"):
            given = cast(str | None, getattr(request, member))
            if given is not None:
                yield f"/{member}", given
    elif isinstance(request, ProposeDescriptor):
        written = cast(dict[str, JsonValue], request.model_dump(mode="json", exclude_unset=True))
        for member in ("value", "evidence"):
            if member in written:
                yield f"/{member}", written[member]
    elif isinstance(request, SessionChange | EditsPreviewRequest):
        for index, edit in enumerate(request.edits):
            written = cast(dict[str, JsonValue], edit.model_dump(mode="json", exclude_unset=True))
            kept = ["value", "evidence", *(["descriptor"] if written.get("op") == "put" else [])]
            for member in kept:
                if member in written:
                    yield f"/edits/{index}/{member}", written[member]


def stored_secrets(request: BaseModel, digest: bytes | None = None) -> list[Refusal]:
    """A refusal (``INVALID_VALUE``) at each string or member name of the text a request gives
    that the server keeps, that holds a token's or a handle's shape standing alone, as written
    or percent-decoded (``holds_secret``, D262, D265), or, given the configured hash's
    ``digest``, the curator token anywhere (``holds_token_of``); a member name so refused is written
    ``<secret>`` in the path, and no value is quoted. Pointers and ids, which name what exists,
    are the services' to refuse."""
    found = [
        Refusal(code=RefusalCode.INVALID_VALUE, path=where, message=[text(_STORED_MESSAGE)])
        for at, value in _stored(request)
        for where in _secret_pointers(value, at, digest)
    ]
    return [blank_secrets(refusal) for refusal in finish_refusals(found)]


# --- Outputs ---------------------------------------------------------------------------------


class Health(Output):
    status: Literal["ok"]


class Csrf(Output):
    """The CSRF token a browser's operator requests carry (D263)."""

    csrf: str


class LabelState(Output):
    label: PositiveInt
    manifest: Sha256
    status: Literal["published", "withdrawn"]


class OpenSession(Output):
    """A dataset's open curation session, without its handle."""

    session: PositiveInt
    base: Sha256
    draft: Sha256
    opened_by: By


class DatasetState(Output):
    dataset: DatasetId
    latest: PositiveInt | None
    """The latest published release; ``null`` when every release was withdrawn."""
    labels: list[LabelState]
    session: OpenSession | None


class Datasets(Output):
    datasets: list[DatasetState]


class HeldText(Output):
    """A curated text of the dataset: its value, and its entry's status; both ``null`` where the
    release has none."""

    value: QueueText | None
    status: Status | None


ImporterName = Annotated[
    str, StringConstraints(pattern=rf"^[A-Za-z0-9_.-]{{1,{MAX_NAME}}}$"), Field(max_length=MAX_NAME)
]
"""An importer by its name alone, as entries' ``by`` has it before the version: ``aibi.files``,
``aibi.databases`` or a pack's id."""


class ReplacedTable(Output):
    """One table of the release a re-import would replace."""

    id: TableId
    label: QueueText
    kind: Literal["file", "sheet", "database", "pack"] | None
    """What it was read from, as its importer inferred it, whatever an operator wrote over that;
    ``null`` where it inferred nothing."""
    original_name: QueueText | None
    """The name it had there: a file's whole name, a sheet's or a database table's, inferred as
    ``kind`` is; ``null`` where that is."""
    name: QueueText | None
    """The name by which a re-import finds it again (D238), which its label may differ from: a
    file's name without the extension, a sheet's where the source was one workbook, or that
    workbook's and the sheet's beside other files. Tables may share one, and are then told apart by
    their order in the source. ``null`` where the release has none."""
    withheld: StrictBool
    """Whether it declares ``withhold_under_k``, whether or not a ``min_cell_count`` applies."""
    curated: Count
    """The entries that an operator asserted on the table and on each of its columns."""


class Replaces(Output):
    """What a re-import of the dataset would replace (D472): the latest published release, read as
    of one moment. It names tables and settings, and holds no row and no count of one."""

    dataset: DatasetId
    label: PositiveInt
    release: Sha256
    """The release's manifest, which a re-import's ``expected`` takes."""
    label_held: HeldText
    """The dataset's ``/label``."""
    name_held: HeldText
    """The dataset's ``/fields/name``."""
    name: QueueText | None
    """The ``name`` that a re-import by the core's importers sends so that both stay as they are;
    ``null`` where no one name keeps both."""
    min_cell_count: PositiveInt | None
    """As the dataset declares it: the deployment's floor is not part of it."""
    allow_row_ids: StrictBool
    importers: Annotated[list[ImporterName], Field(max_length=MAX_REPLACED_IMPORTERS)]
    """Those that set an entry of the release, each once, in the order of their names."""
    curated: Count
    """The entries that an operator asserted on relationships, coverages and endpoints."""
    tables: list[ReplacedTable]
    """By id: at most ``MAX_QUEUE_ITEMS``, and ``REPLACES_TABLES_BYTES`` of their JSON."""
    tables_truncated: Count | None = None
    """The tables that ``tables`` leaves out; absent where there are none."""


class Uploaded(Output):
    dataset: DatasetId
    upload: UploadName
    """What an import names as its ``upload`` source."""
    bytes: Count


class ChangeNote(Output):
    """What a re-import changed (D239), as its notes describe it (D242)."""

    descriptor: DescriptorId
    pointer: CurationPointer
    """``""`` for a whole descriptor."""
    happened: Literal["proposed", "removed", "returned", "added", "gone", "dropped", "kept"]


class SkippedProposal(Output):
    """A pack's proposal that was not recorded, or a proposer that failed (no ``descriptor``),
    with the codes of why (D249). A name is the pack's text, which is data, or, where the core
    does not show what the pack gave, the core's own words as a segment of its own
    (``TextSegment``), which no name a pack gives can be (D403)."""

    pack: PackId
    descriptor: QueueText | TextSegment | None = None
    pointer: QueueText | TextSegment | None = None
    codes: list[str]


class ProposersRan(Output):
    """What the curation proposers did. Each list is a prefix, in the order the proposers ran, and
    the count of what it leaves out is absent where that is nothing (D470)."""

    release: Sha256 | None
    """The manifest of the release that the proposers read; ``null`` where no proposer ran, since no
    release was left or no pack that the dataset lists has one. After a publish it is the latest
    release once the publish has ended, which can be another than the one published. The proposals
    are not of it: each is recorded against the latest release of its own moment, which the queue
    gives (D248, D468)."""
    proposals: list[PositiveInt]
    """The proposals recorded, or found open already: at most ``MAX_QUEUE_ITEMS``."""
    proposals_truncated: Count | None = None
    """The proposals recorded, or found open already, that ``proposals`` leaves out."""
    skipped: list[SkippedProposal]
    """At most ``MAX_QUEUE_ITEMS``, and ``PUBLISHED_SKIPPED_BYTES`` of their JSON."""
    truncated: Count | None = None
    """The skipped that ``skipped`` leaves out."""


class ImportPublished(Output):
    """A release an import or a re-import published. Its lists are prefixes, so that the whole
    answer is at most ``MAX_PUBLISHED_BYTES``, and the count of what one leaves out is absent
    where that is nothing (D470)."""

    dataset: DatasetId
    label: PositiveInt
    manifest: Sha256
    notes: list[QueueNote]
    """The import report's notes (D231), as the report orders them: at most ``MAX_QUEUE_ITEMS``,
    and ``PUBLISHED_NOTES_BYTES`` of their JSON."""
    notes_truncated: Count | None = None
    """The notes of the report that ``notes`` leaves out."""
    changes: list[ChangeNote]
    """What a re-import changed, by descriptor and pointer; empty for an import. At most
    ``MAX_QUEUE_ITEMS``, and ``PUBLISHED_CHANGES_BYTES`` of their JSON."""
    changes_truncated: Count | None = None
    """The changes that ``changes`` leaves out."""
    proposers: ProposersRan | None = None


class Withdrawn(Output):
    """A withdrawal done: the release's manifest, and every label of it."""

    dataset: DatasetId
    manifest: Sha256
    labels: list[PositiveInt]


class ErasedOut(Output):
    """An erasure done (D223): no key, only what was withdrawn and counted."""

    dataset: DatasetId
    withdrawn: list[PositiveInt]
    terms: Count
    redacted: bool
    """Whether the app DB was redacted and checkpointed now, rather than once no pin holds it."""
    uploads_pending: bool


class SessionOpened(Output):
    """A session opened or taken over: its handle, returned this once (D244, D267)."""

    model_config = _HIDDEN

    dataset: DatasetId
    session: PositiveInt
    base: Sha256
    draft: Sha256
    handle: Handle = Field(repr=False)


class DraftChanged(Output):
    dataset: DatasetId
    draft: Sha256
    accepted: list[PositiveInt]
    """The proposals this change accepted, by id, so that the answer names the write it is of; empty
    where it accepted none (D466)."""
    edits_content: Sha256
    """What names the edits the server made: ``sha256:`` of the RFC 8785 bytes of their list, each
    without the members that are left at their defaults (D466)."""


class DraftValue(Output):
    """A value in a member of its own, so that a value of ``null`` is not read as none."""

    value: QueueValue


class DraftEntry(Output):
    """A field's curation entry (§5.1); its ``inferred`` is absent where the entry has none."""

    status: Status
    by: By
    at: Timestamp
    evidence: QueueText | None = None
    inferred: DraftValue | None = None


class DraftSide(Output):
    """What a member of a descriptor holds in the base, or in the draft: its value, which may be
    ``null``, and its curation entry, where it is a curated field."""

    value: QueueValue
    entry: DraftEntry | None = None


class DraftTombstone(Output):
    """A tombstone of the member (§12.3): the importer's inference it keeps out (at ``""``, the
    descriptor's inferences by pointer; absent where it inferred nothing) and the descriptor's
    version when it was removed."""

    inferred: DraftValue | None = None
    version: PositiveInt


class DraftChange(Output):
    """One member of a descriptor that the draft holds otherwise than its base (D463).

    ``pointer`` names a curated field (``/label``, ``/definition``, ``/fields/<name>``,
    ``/extensions/<pack>/<name>``), another member of the descriptor (``/provenance``), a member
    that is there and empty (``/extensions/<pack>``, ``/extensions``, ``/fields``), or, as ``""``,
    the descriptor itself, listed where it is added or removed or its own tombstone differs; its
    members follow, each a change of its own. The descriptor's ``version`` is not listed: it
    follows from the rest (D243)."""

    descriptor: DescriptorId
    pointer: CurationPointer
    kind: ReleaseKind | None = None
    """The descriptor's in the draft, or else in the base; absent where neither has the
    descriptor and only its tombstones differ."""
    happened: Literal["added", "removed", "changed", "curation", "tombstone"]
    """``changed`` where the value differs, ``curation`` where the curation entry alone does, and
    ``tombstone`` where nothing but a tombstone does."""
    before: DraftSide | None = None
    """The base's; absent where the base has none, and always at ``""``."""
    after: DraftSide | None = None
    """The draft's; absent where the draft has none, and always at ``""``."""
    tombstone_before: DraftTombstone | None = None
    tombstone_after: DraftTombstone | None = None
    too_large: Count | None = None
    """The change's size in bytes, where it is larger than ``MAX_CHANGES_BYTES`` by itself: it is
    sent without ``before``, ``after`` and its tombstones, and cannot be shown whole here."""


class DraftAccepted(Output):
    """A proposal the session accepted and the draft still holds: a publish of the draft marks it
    ``accepted`` (D248)."""

    id: PositiveInt
    descriptor: DescriptorId
    pointer: CurationPointer


class DraftNext(Output):
    """What the request for the next page names, together: the state of this one, and how many
    items the pages so far gave."""

    state: Sha256
    start: PositiveInt


class CellCountChange(Output):
    """``min_cell_count`` as the dataset declares it on each side: ``null`` where it is off."""

    before: PositiveInt | None
    after: PositiveInt | None


class RowIdsChange(Output):
    """``allow_row_ids`` as the dataset declares it on each side, its default written out."""

    before: StrictBool
    after: StrictBool


class WithheldChange(Output):
    """The tables that declare ``withhold_under_k`` on one side alone, by id."""

    on: list[TableId]
    """Those that declare it after alone. Fewer answers may show or use their rows; it does not hide
    them from every answer."""
    off: list[TableId]
    """Those that declared it before alone: what that hides of them may be shown."""


class IdentifiersChange(Output):
    """The identifier columns of one side alone, by id: those declared ``identifier``, and those of
    a key, a relationship or a coverage (§5.4)."""

    on: list[ColumnRef]
    """Those of after alone. Fewer answers may show their values; it does not hide them from every
    answer."""
    off: list[ColumnRef]
    """Those of before alone, a column that is gone among them: the values of one that is still
    there may be shown."""


class MembershipsChange(Output):
    """The relationships of one side alone whose descriptors may bound the rows each unit reaches,
    by a key, a cardinality, a record filter, a datatype or a derivation, by id: under a
    smallest count the distribution of units over the categories of their rows may be refused (§8.4,
    D383)."""

    on: list[RelationshipId]
    """Those of after alone, a relationship that is new among them. Fewer answers may show the
    memberships over it; it does not hide them from every answer."""
    off: list[RelationshipId]
    """Those of before alone, one that is gone among them: the memberships over one that is still
    there may be shown."""


class ReadOutChange(Output):
    """The columns whose values ``summary.distribution`` and ``compare.columns`` withhold under a
    smallest count, on one side alone, for what the values tell: they name a unit (§8.4, D484), or
    the column is an identifier (§5.4) where the dataset allows no row ids (D485). By id, whichever
    descriptor makes the difference: ``identifier`` of another column of the key, a key, a
    relationship. Only a column that both sides have, of a datatype these analyses read on both. It
    does not say that some form of the column runs, and does not name one that a change lets be
    read for another reason, such as a coverage or a list of values: ``counting``, ``withheld``,
    ``memberships`` or ``identifiers`` has the descriptor that changed."""

    on: list[ColumnRef]
    """Those of before alone, which may be shown after."""
    off: list[ColumnRef]
    """Those of after alone. Fewer answers may show their values; it does not hide them from every
    answer."""


class DisclosureChange(Output):
    """What one set of descriptors declares of disclosure and what another does (D468), each side's
    settings written out whether or not they differ. It is what the dataset declares: the
    deployment's floor is not part of it, and applies besides. Releases that are published already
    keep serving by what they declare."""

    min_cell_count: CellCountChange
    allow_row_ids: RowIdsChange
    withheld: WithheldChange
    """Whether or not a ``min_cell_count`` is declared: without one, and without a floor, no table
    is withheld on that side."""
    identifiers: IdentifiersChange
    memberships: MembershipsChange
    """Whether or not a ``min_cell_count`` is declared, as ``withheld``."""
    read_out: ReadOutChange
    """Whether or not a ``min_cell_count`` is declared, as ``withheld``. Here ``on`` is what may be
    shown after, where ``on`` of the members above is what may not."""
    counting: list[DescriptorId]
    """The descriptors that may be counted otherwise, by id: those of one side alone, and those of
    which any member differs but the ones that only describe (a label, a definition, a citation) and
    the settings above. After such a change (a range, the values a column may have, a missing code,
    a key, a coverage, how a table's file is read) a count, a bin or a category that is hidden
    before may be served after. It says that it may, never that it is: a descriptor is named
    whatever its rows hold. So a table that the change builds or counts again is always told of:
    itself, or a column of it, is here or in ``identifiers``."""


class DraftChanges(Output):
    """A page of what an open session's draft changes against its base (D463): the changes, by
    descriptor and pointer, then the proposals accepted, by id. The last page is the one without
    ``next``, and only it says that nothing follows."""

    dataset: DatasetId
    session: PositiveInt
    base: Sha256
    draft: Sha256
    state: Sha256
    """What names the changes and the proposals ``accepted`` of every page together, and nothing
    else a publish does: the session, its draft, the proposals decided in it that are open still
    and the erasures' redactions that wait. It is the same on every page, and a publish or a
    discard given it is refused once it is no longer the session's."""
    total: Count
    """The changes of every page together, the proposals accepted not counted."""
    changes: list[DraftChange]
    cells: list[TableId] | None = None
    """On the first page alone: the tables whose cells are stored otherwise than the base's, or
    which one side lacks. It follows from the changes and says what is stored otherwise, as
    ``statistics``, ``report`` and ``other`` do; what readers are served of it follows from
    ``disclosure`` too."""
    statistics: list[TableId] | None = None
    """On the first page alone: the tables whose catalogue statistics differ, as they are counted
    before any disclosure setting applies (D270)."""
    disclosure: DisclosureChange | None = None
    """On the first page alone: what the base declares of disclosure, and what the draft does. It
    follows from the changes, and with no other flag set it can make a publish serve what the base
    hides (D468)."""
    report: bool
    """Whether the import report's notes differ; a change carries its base's report."""
    other: bool
    """Whether anything else in the releases' manifests differs."""
    withdrawn: bool
    """Whether the draft is, byte for byte, a release that was withdrawn, which is never published
    again (§12.3): a publish of it is refused (``RELEASE_WITHDRAWN``) until it is changed. It stays
    so while the session is open at this draft (D468)."""
    accepted: list[DraftAccepted]
    """This page's; the pages give them after the last change."""
    next: DraftNext | None = None


class AcceptPreview(Output):
    """What accepting one open proposal into an open session's draft would change (D466), worked out
    by what a change itself runs, and not written.

    A change is refused here for what refuses it before its tables are built. The build, the
    validation gate over the data and the packs' validators are not run: a change shown here may
    still be refused by them."""

    dataset: DatasetId
    session: PositiveInt
    draft: Sha256
    state: Sha256
    """What names the draft and the proposals accepted in the session, as ``DraftChanges`` gives it
    (D463). ``no_longer_accepted`` and ``accepted_again`` follow from it and from the proposal: a
    change that gives it is refused once either could be another."""
    proposal: QueueProposal
    """The proposal as the curation queue lists it."""
    content: Sha256
    """What the proposal proposes: ``sha256:`` of the RFC 8785 bytes of its ``descriptor``,
    ``pointer``, ``value`` (``null`` for a removal) and ``remove``. An ``accept`` edit that gives it
    is refused once the proposal proposes something else. Its evidence and its proposer are not
    named, since an accept writes neither."""
    edits_content: Sha256
    """What names the change that was worked out, the one edit that accepts the proposal and gives
    ``content``: ``DraftChanged.edits_content`` of that change is the same."""
    changes: list[DraftChange]
    """Every change of the draft, as ``DraftChanges`` lists them, ``before`` being the draft's and
    ``after`` what the accept writes; none is ``too_large``. In an entry the accept would write,
    ``by`` is whoever asked and ``at`` the time of this answer: the accept writes its own. Empty
    where the draft holds all of it already: accepting changes nothing of the draft then."""
    rebuilds: list[TableId]
    """The tables whose cells are read again from their source: their values, missing cells and
    statistics may change."""
    statistics: list[TableId]
    """The other tables whose statistics are counted again: these, and which columns show their
    values in them, may change, and no cell does."""
    report_may_change: bool
    """Whether the import report may change, as ``DraftChanges.report`` then says: the accept writes
    its note on a column's declared assumption, drops it or counts its cells again. The count may be
    what it was."""
    other_may_change: bool
    """Whether anything else in the release's manifest may change, as ``DraftChanges.other`` then
    says: the accept may check the coverage of a table that an importer reshaped again, and a digest
    of what that check read is kept there (D401)."""
    disclosure: DisclosureChange
    """What the draft declares of disclosure, and what it would once the proposal is accepted, as
    ``DraftChanges.disclosure`` has it (D468)."""
    no_longer_accepted: list[PositiveInt]
    """The proposals accepted in this session, by id, that the draft holds and would hold no longer:
    they would be open again, and a publish would not mark them accepted (D248)."""
    accepted_again: list[PositiveInt]
    """The other proposals accepted in this session, by id, that the draft was edited away from and
    would hold again: a publish would mark them accepted too."""


class ServedRelease(Output):
    """A release that a request naming none is served: its label and its manifest."""

    label: PositiveInt
    manifest: Sha256


class TablesChange(Output):
    """The tables that two releases store otherwise, by id. It does not say which rows."""

    on: list[TableId]
    """Those of after alone."""
    off: list[TableId]
    """Those of before alone."""
    otherwise: list[TableId]
    """Those of both, whose cells are others: after may have rows, columns or values that before
    has not."""


class WithdrawPreview(Output):
    """What withdrawing a published release would change (D490), and nothing written. It reads the
    labels as one moment, which ``state`` names."""

    dataset: DatasetId
    manifest: Sha256
    """The release asked about."""
    labels: list[PositiveInt]
    """Every label of that manifest: a withdrawal withdraws them all (§12.3)."""
    latest: ServedRelease
    """What a request that names no release is served now."""
    next: ServedRelease | None
    """What one is served once the release is withdrawn: ``latest`` where that is another release,
    and ``null`` where no release is left."""
    disclosure: DisclosureChange | None
    """What ``latest`` declares of disclosure, and what ``next`` does, as ``DraftChanges`` has it
    (D468); ``null`` where they are one release, or ``next`` is ``null``. ``counting`` has every
    table whose cells or statistics differ too, by its own id, whatever else is named of it: the
    two may differ by a re-import, whose rows no descriptor accounts for."""
    tables: TablesChange | None
    """Whose cells are others; ``null`` with ``disclosure``."""
    described: list[DescriptorId] | None
    """The descriptors, by id, that one of the two alone has or that differ in any member but
    ``version``, who stated a thing and whether it is confirmed included: a label, a definition,
    terms of use. One that ``disclosure.counting`` names is here too, since that says nothing of
    its words. ``null`` with ``disclosure``."""
    notes: bool | None
    """Whether the curation queue of ``next`` may list notes of the import that ``latest``'s does
    not: the notes of their import reports differ, or a table of ``latest`` is withheld and the
    queue leaves notes out for a withdrawn release before it, as it would not for ``next`` (D453).
    It does not say which. ``null`` with ``disclosure``."""
    state: Sha256
    """What names the dataset's releases: ``sha256:`` of the RFC 8785 bytes of its labels in order,
    each ``label``, ``manifest`` and ``status`` as ``DatasetState`` gives them. A withdrawal given
    it is refused once one was published or withdrawn since."""


class EditsPreview(Output):
    """What a change by these edits would do to an open session's draft (D471), worked out by what a
    change itself runs, and not written.

    A change is refused here for what refuses it before its tables are built, at the same places.
    The build, the validation gate over the data and the packs' validators are not run: a change
    shown here may still be refused by them."""

    dataset: DatasetId
    session: PositiveInt
    draft: Sha256
    state: Sha256
    """What names the draft and the proposals accepted in the session, as ``DraftChanges`` gives it
    (D463). A change that gives it is refused once ``no_longer_accepted`` or ``accepted_again``
    could be another."""
    edits: list[QueueValue]
    """The edits as the server read them, in order, each without the members that are left at their
    defaults: ``edits_content`` is ``sha256:`` of the RFC 8785 bytes of this list. An edit whose
    effect a later one replaces is here alone, and not among ``changes``."""
    edits_content: Sha256
    """What names the edits: ``DraftChanged.edits_content`` of a change by them is the same, and a
    change that gives it is refused where its own edits are others."""
    changes: list[DraftChange]
    """Every change of the draft by all of the edits together, as ``DraftChanges`` lists them,
    ``before`` being the draft's and ``after`` what the change writes; none is ``too_large``. In an
    entry the change would write, ``by`` is whoever asked and ``at`` the time of this answer: the
    change writes its own. Empty where the edits leave the draft as it is."""
    rebuilds: list[TableId]
    """As ``AcceptPreview.rebuilds``."""
    statistics: list[TableId]
    """As ``AcceptPreview.statistics``."""
    report_may_change: bool
    """As ``AcceptPreview.report_may_change``."""
    other_may_change: bool
    """As ``AcceptPreview.other_may_change``."""
    disclosure: DisclosureChange
    """What the draft declares of disclosure, and what it would once the change is made, as
    ``DraftChanges.disclosure`` has it (D468)."""
    no_longer_accepted: list[PositiveInt]
    """The proposals accepted in this session, by id, that the draft holds and would hold no longer:
    they would be open again, and a publish would not mark them accepted (D248)."""
    accepted_again: list[PositiveInt]
    """The proposals accepted in this session, by id, that the draft was edited away from and would
    hold again: a publish would mark them accepted."""


class DraftDescriptor(Output):
    """A descriptor of a draft, as a list of them names it."""

    descriptor: DescriptorId
    kind: ReleaseKind
    label: QueueText


class DraftDescriptors(Output):
    """A page of the descriptors that an open session's draft holds (D471): the dataset, each table
    by id with its columns by id after it, then the relationships, the coverages and the endpoints,
    each by id. The draft names the whole list, so the pages of one draft are of one list; the last
    is the one without ``next``."""

    dataset: DatasetId
    session: PositiveInt
    draft: Sha256
    total: Count
    """The descriptors of every page together."""
    descriptors: list[DraftDescriptor]
    next: DescriptorId | None = None
    """The last descriptor given, which the request for the next page names (``after``)."""


class DraftField(Output):
    """One member of a descriptor that a draft holds, at the ``pointer`` that ``DraftChange`` gives
    it."""

    pointer: CurationPointer
    held: DraftSide | None = None
    """Its value and its curation entry, as ``DraftChange`` gives a side; absent where the draft
    holds a tombstone of it alone."""
    tombstone: DraftTombstone | None = None


class NamedBy(Output):
    """What names a descriptor of a draft, so that the draft would not be one without it (D487)."""

    descriptors: Annotated[list[DraftDescriptor], Field(max_length=MAX_NAMED_BY)]
    """Each descriptor that ``check_release`` refuses once this one is gone, in the order of the
    draft's list (``DraftDescriptors``): the first ``MAX_NAMED_BY``."""
    more: bool
    """Whether there are more."""


class TableColumn(Output):
    """A column of a table, by its name within it, as a key names one."""

    name: ColumnId


class DraftDescriptorShown(Output):
    """One descriptor of an open session's draft, whole: every member, by pointer (D471). Its
    ``version`` is not among them: it follows from the rest (D243)."""

    dataset: DatasetId
    session: PositiveInt
    draft: Sha256
    descriptor: DescriptorId
    kind: ReleaseKind
    named_by: NamedBy | None = None
    """What has to change before ``remove_descriptor`` can take it out: none where the list is
    empty, unless the gate or a pack's validator refuses. Absent where no edit removes it: the
    dataset, a table and a source's column."""
    columns: list[TableColumn] | None = None
    """Of a table, each of its columns in the draft, in the order of their ids: what its key can be
    made of. Absent for any other kind."""
    fields: list[DraftField]


class SessionPublishedOut(Output):
    """What a publish did, as the transaction that published it wrote it (D468)."""

    dataset: DatasetId
    session: PositiveInt
    """The session that was published, which has ended."""
    label: PositiveInt
    manifest: Sha256
    """The release published: the draft's manifest."""
    proposers: ProposersRan | None = None
    """What the curation proposers did afterwards; absent where that is not known, since their run
    was refused, which the release's publish was not (and in an application without a pack
    registry, which ``aibi-server`` always has)."""


class SessionEnded(Output):
    dataset: DatasetId
    outcome: Literal["discarded"]


class Rejected(Output):
    dataset: DatasetId
    proposal: PositiveInt


class ProposalsRejected(Output):
    """What a rejection of a proposer's open proposals did: those rejected, and those kept
    because the open draft accepted and holds them (D277)."""

    dataset: DatasetId
    rejected: Count
    kept: Count


class DescriptorShown(Output):
    """One descriptor of a release or of the draft, as stored: data (A6)."""

    dataset: DatasetId
    release: Sha256
    label: PositiveInt | Literal["draft"]
    descriptor: Annotated[FiniteJsonObject, Field(json_schema_extra=DATA_MARK)]


class Pruned(Output):
    """What a pruning of the derivation log did (§12.2, D300, D318): the issuances it removed,
    the time before which it removed those of counts (``before``) and those of results
    (``results_before``), each absent when they are kept until an operator prunes, and the
    bytes the log holds now (``log_bytes``)."""

    pruned: Count
    before: Annotated[str, StringConstraints(pattern=TIME_RE)] | None = None
    log_bytes: Count
    results_before: Annotated[str, StringConstraints(pattern=TIME_RE)] | None = None


class LoggedIssuance(Output):
    """One issuance as the log holds it, its request included: the document as written and the
    parameters used, which ``explain`` never gives (D302). Everything from a document is data
    (A6)."""

    id: IssuanceId
    derivation: DerivationId
    tool: Literal["count_cohort", "run_analysis"]
    document: RecordJson
    params: RecordJson
    sql: RecordJson | None = None
    values_from: IssuanceId
    engine: Annotated[str, StringConstraints(pattern=ENGINE_RE)]
    packs: DataObject
    at: Annotated[str, StringConstraints(pattern=TIME_RE)]


class Refusals(Output):
    """Every error response over HTTP (§8.6, D265)."""

    refusals: Annotated[list[Refusal], Field(min_length=1)]


__all__ = [
    "ALL",
    "HANDLE_RE",
    "UPLOAD_EXTENSIONS",
    "UPLOAD_NAME_RE",
    "AcceptPreview",
    "CellCountChange",
    "ChangeNote",
    "ConnectionSource",
    "Csrf",
    "DatasetState",
    "Datasets",
    "DescriptorShown",
    "DisclosureChange",
    "DraftAccepted",
    "DraftChange",
    "DraftChanged",
    "DraftChanges",
    "DraftDescriptor",
    "DraftDescriptorShown",
    "DraftDescriptors",
    "DraftEntry",
    "DraftField",
    "DraftNext",
    "DraftSide",
    "DraftTombstone",
    "DraftValue",
    "EditsPreview",
    "EditsPreviewRequest",
    "Empty",
    "EraseRequest",
    "ErasedOut",
    "GivesUp",
    "Handle",
    "Health",
    "HeldText",
    "IdentifiersChange",
    "ImportPublished",
    "ImportRequest",
    "ImporterName",
    "IssuanceRequest",
    "LabelState",
    "LoggedIssuance",
    "MembershipsChange",
    "NamedBy",
    "OpenRequest",
    "OpenSession",
    "PathSource",
    "ProposalsRejected",
    "ProposersRan",
    "PruneRequest",
    "Pruned",
    "ReadOutChange",
    "Refusals",
    "ReimportRequest",
    "RejectProposals",
    "Rejected",
    "ReleaseRef",
    "ReplacedTable",
    "Replaces",
    "RowIdsChange",
    "SessionChange",
    "SessionEnd",
    "SessionEnded",
    "SessionOpened",
    "SessionPublishedOut",
    "SkippedProposal",
    "Source",
    "TakeOver",
    "UploadSource",
    "Uploaded",
    "WithdrawRequest",
    "Withdrawn",
    "WithheldChange",
    "stored_secrets",
]
