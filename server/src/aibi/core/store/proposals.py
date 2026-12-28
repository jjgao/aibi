"""The proposal queue and the curation queue (SPEC §10.1, §11.1, §12.3, §14, D248–D250).

**Proposals.** ``propose_descriptor`` records a proposal against the latest published release: a
value for a curated field, or at the pointer ``""`` a whole descriptor, or its removal, with
evidence of at most 10,000 characters; a value has at most ``MAX_PROPOSAL_BYTES`` in RFC 8785 form
(``LIMIT_EXCEEDED``, ``proposal_bytes``), less than a descriptor field can hold (a long
``permissible_values`` list), which an operator's session or an importer writes instead (D248).
``by`` is the server's attribution and must be a model's, an agent's or an importer's (§5.1): an
operator edits a draft instead. The proposal is checked by applying it, as ``proposed``, to the
latest release's descriptors (their models, ``check_release`` and the pack checks; no data is read),
refused with those refusals, paths at ``/descriptors/<id>/…``. It changes no release. An open
proposal that is the same (descriptor, pointer, value, proposer and evidence) is returned rather
than recorded twice, and then counts as made against the latest release; a dataset has at most
``MAX_OPEN_PROPOSALS`` open (``LIMIT_EXCEEDED``), of which agents, who propose through the public
tools without a token, hold at most ``MAX_AGENT_PROPOSALS`` (``agent_proposals``, D277), so that the
importers' and models' proposals always have room, and the agents of one client (its address as the
rates key it, which the caller gives) at most ``MAX_CLIENT_PROPOSALS`` (``client_proposals``). These
are checked before the proposal is applied, so that repeats and spam cost no release check; the pack
checks evaluate the descriptors the proposal adds or changes, within a proposal's step ceiling
(``STEPS_MAX``), and a session's publish checks the others against the running registry (D247).
Accepting one is a draft edit (``edits``); it becomes ``accepted`` when that session publishes, if
the draft still holds what it proposes (``holding``): a later edit of the same field or descriptor
leaves it open. ``reject_proposal`` needs no session, is audited, and is refused for a proposal the
open draft accepted and still holds; ``reject_proposals`` rejects at once every open proposal of one
proposer, or of every proposer of a kind (``agent``), keeping those the open draft accepted and
holds, so that an operator takes the agents' share back in one step (D277). A rejection takes no
pin, so it runs no redaction: one that waits is run as D223 says (D248).

**Proposers.** ``run_proposers`` runs the curation proposers of the packs the dataset lists on a
view of its latest release, after every publish and on request (D249), each through its handle's
guard on its pack's view (D403); their proposals, copied as the core's (``copiers.proposals``),
enter the queue by ``importer:<pack id>@<pack version>``, and one that is invalid
(``INVALID_VALUE``) or whose reading raises (``PACK_FAILED``), or a proposer that fails
(``PACK_FAILED``, never its type's name), is skipped and reported, never raised. A proposal the
same proposer made before and an operator rejected is not made again.

**The curation queue** (D250) lists, for the latest release or a given label: every curated field
whose status is ``imported_default`` or ``proposed``; the fields nobody declared from a fixed list
(a table's ``role``, ``primary_key`` and ``grain``, a column's ``datatype``, the ``units`` of a
number or time offset column, a coverage's ``parents``, and a relationship without coverage); the
open proposals, marked ``stale`` when made against another release than the latest and
``accepted_in_draft`` when the open session's draft accepted them and still holds them; and the
import report's notes, counts and row references without values (the public queue leaves out
the notes a withheld table's rows can decide, before they are numbered, D453). It holds its items
in that order until ``MAX_QUEUE_ITEMS`` items or ``MAX_QUEUE_BYTES`` bytes of them in JSON, and
says how many it left out (``truncated``); it reads the open proposals a page at a time and stops
once it is full, so that 10,000 of 64 KiB each cost no more than a full queue. The release and the
open session's draft are read and pinned under the store's lock.
"""

import hashlib
import sqlite3
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal, cast

from pydantic import JsonValue, ValidationError

from aibi.core.engine.resolve import LabelledView, Operation
from aibi.core.schema import guards
from aibi.core.schema.copiers import ProposalItem, ShownName, proposals
from aibi.core.schema.curation import (
    CurationQueue,
    ProposalInput,
    QueueField,
    QueueNote,
    QueueProposal,
    QueueUndeclared,
    ReleaseKind,
)
from aibi.core.schema.descriptors import (
    ColumnDescriptor,
    CoverageDescriptor,
    Descriptor,
    RelationshipDescriptor,
    TableDescriptor,
)
from aibi.core.schema.guards import Hook, PackFailed
from aibi.core.schema.jsonio import canonical, lookup
from aibi.core.schema.limits import (
    AGENT_PROPOSALS,
    CLIENT_PROPOSALS,
    JSON_VALUES,
    MAX_AGENT_PROPOSALS,
    MAX_CLIENT_PROPOSALS,
    MAX_DOCUMENT_BYTES,
    MAX_OPEN_PROPOSALS,
    MAX_PROPOSAL_BYTES,
    MAX_QUEUE_BYTES,
    MAX_QUEUE_ITEMS,
    MAX_VALUES,
    OPEN_PROPOSALS,
    PROPOSAL_BYTES,
)
from aibi.core.schema.output import Boundary, Output, admitted_at
from aibi.core.schema.pack_api import PackRegistry, Proposer
from aibi.core.schema.refusals import Limit, RefusalCode
from aibi.core.schema.release import check_release
from aibi.core.store.appdb import Session, StoredProposal
from aibi.core.store.build import importers_own, read_report
from aibi.core.store.edits import EditRefused, holds, propose
from aibi.core.store.store import Label, Store, StoreRefused
from aibi.core.store.writes import (
    attributed,
    by_id,
    changed,
    check_writes,
    packs_of,
    versions,
)


@dataclass(frozen=True)
class Skipped:
    """A pack's proposal that was not recorded, or a proposer that failed (``descriptor``
    ``None``), with why; a name the core does not show is its own words, ``copiers.UNSHOWN``."""

    pack: str
    descriptor: ShownName | None
    pointer: ShownName | None
    codes: tuple[str, ...]


@dataclass(frozen=True)
class ProposersRun:
    proposals: tuple[int, ...]
    """The ids of the proposals recorded or found open already."""
    skipped: tuple[Skipped, ...]
    """The first ``MAX_QUEUE_ITEMS`` skipped, in the order the proposers ran."""
    truncated: int = 0
    """The skipped left out past ``MAX_QUEUE_ITEMS``."""
    release: str | None = None
    """The manifest of the release that the proposers read; ``None`` where no proposer ran, since no
    release was left or no pack that the dataset lists has one. Each proposal is recorded against
    the latest release of its own moment, which can be another (D248)."""


def propose_descriptor(
    store: Store,
    dataset: str,
    proposal: ProposalInput,
    by: str,
    *,
    registry: PackRegistry | None = None,
    client: str | None = None,
) -> int:
    """Record a proposal; returns its id. Raises ``StoreRefused`` or ``EditRefused``. ``client``
    is the key of the client an agent's proposal came from, by which agents' share is shared
    (D277).

    The cheap checks come first: an open proposal that is the same, made against the latest
    release, is returned at once, and the cap is checked before the proposal is applied to the
    release. The same proposal open against an earlier release is checked again, and then counts
    as made against the latest (``stale`` no longer)."""
    if not attributed(by, ("model", "agent", "importer")):
        raise StoreRefused(
            RefusalCode.INVALID_VALUE,
            "Proposals come from a model, an agent or an importer; an operator edits a draft",
        )
    if not proposal.remove and len(canonical(proposal.value)) > MAX_PROPOSAL_BYTES:
        raise StoreRefused(
            RefusalCode.LIMIT_EXCEEDED,
            f"The proposed value has more than {MAX_PROPOSAL_BYTES} bytes in RFC 8785 form; an "
            "operator can set a larger one in a curation session",
            limit=Limit(name=PROPOSAL_BYTES, max=MAX_PROPOSAL_BYTES),
        )
    latest = store.latest(dataset)
    if latest is None:
        raise StoreRefused(RefusalCode.UNKNOWN_RELEASE, "The dataset has no published release")
    stored = StoredProposal(
        id=0,
        dataset=dataset,
        release=latest.manifest,
        descriptor=proposal.descriptor,
        pointer=proposal.pointer,
        value=None if proposal.remove else proposal.value,
        remove=proposal.remove,
        proposer=by,
        evidence=proposal.evidence,
        at=store.now(),
        status="open",
    )
    with store.db.transaction() as db:
        found = _like(store, db, stored)
        if found is not None and found[1] == latest.manifest:
            return found[0]
        if found is None:
            _capped(store, db, dataset, by, client)
    with store.pin() as pin:
        pin.manifest(latest.manifest)
        descriptors = store.descriptors(latest.manifest)
        tombstones = store.tombstones(latest.manifest)
        applied = propose(descriptors, tombstones, stored)
        proposed = versions(descriptors, applied.descriptors, tombstones)
        only = changed(descriptors, proposed)
        for refusals in (
            check_release(proposed),
            importers_own(descriptors, proposed),
            check_writes(proposed, registry, only=only),
        ):
            if refusals:
                raise EditRefused(by_id(refusals, proposed, "descriptors"))
    with store.db.transaction() as db:
        found = _like(store, db, stored)
        if found is not None:
            store.db.restate(db, found[0], latest.manifest)
            return found[0]
        _capped(store, db, dataset, by, client)
        return store.db.add_proposal(
            db,
            dataset=dataset,
            release=stored.release,
            descriptor=stored.descriptor,
            pointer=stored.pointer,
            value=stored.value,
            remove=stored.remove,
            proposer=by,
            evidence=stored.evidence,
            at=stored.at,
            client=client if by.startswith("agent:") else None,
        )


def _like(
    store: Store,
    db: sqlite3.Connection,
    stored: StoredProposal,
    status: Literal["open", "rejected"] = "open",
) -> tuple[int, str] | None:
    return store.db.proposal_like(
        db,
        dataset=stored.dataset,
        descriptor=stored.descriptor,
        pointer=stored.pointer,
        value=stored.value,
        remove=stored.remove,
        proposer=stored.proposer,
        evidence=stored.evidence,
        status=status,
    )


def _capped(
    store: Store, db: sqlite3.Connection, dataset: str, by: str, client: str | None
) -> None:
    if store.db.open_proposals(db, dataset) >= MAX_OPEN_PROPOSALS:
        raise StoreRefused(
            RefusalCode.LIMIT_EXCEEDED,
            f"The dataset has {MAX_OPEN_PROPOSALS} open proposals: decide some first",
            limit=Limit(name=OPEN_PROPOSALS, max=MAX_OPEN_PROPOSALS),
        )
    if by.startswith("agent:") and (
        store.db.open_proposals(db, dataset, kind="agent") >= MAX_AGENT_PROPOSALS
    ):
        raise StoreRefused(
            RefusalCode.LIMIT_EXCEEDED,
            f"Agents have {MAX_AGENT_PROPOSALS} open proposals of the dataset, their share: an "
            "operator decides some first",
            limit=Limit(name=AGENT_PROPOSALS, max=MAX_AGENT_PROPOSALS),
        )
    if (
        by.startswith("agent:")
        and client is not None
        and store.db.open_proposals(db, dataset, kind="agent", client=client)
        >= MAX_CLIENT_PROPOSALS
    ):
        raise StoreRefused(
            RefusalCode.LIMIT_EXCEEDED,
            f"Agents at this client's address have {MAX_CLIENT_PROPOSALS} open proposals of the "
            "dataset, a client's share: an operator decides some first",
            limit=Limit(name=CLIENT_PROPOSALS, max=MAX_CLIENT_PROPOSALS),
        )


def _rejected(store: Store, dataset: str, proposal: ProposalInput, by: str) -> bool:
    """Whether the proposer made the same proposal before and an operator rejected it."""
    stored = StoredProposal(
        id=0,
        dataset=dataset,
        release="",
        descriptor=proposal.descriptor,
        pointer=proposal.pointer,
        value=None if proposal.remove else proposal.value,
        remove=proposal.remove,
        proposer=by,
        evidence=proposal.evidence,
        at="",
        status="rejected",
    )
    with store.db.transaction() as db:
        return _like(store, db, stored, "rejected") is not None


_PAGE = 100
"""Open proposals read at a time, so that the queue stops reading once it is full and no reader
holds many proposals' values at once."""


def holding(
    store: Store,
    session: Session,
    draft: Sequence[Descriptor],
    *,
    ids: Sequence[int] | None = None,
) -> set[int]:
    """The open proposals, among ``ids`` or of every id, that the session's draft accepted and
    still holds (D248): an ``accept`` edit applied them and ``draft``, its descriptors, still
    holds what they propose. One the draft was edited away from is not accepted, and a later
    ``accept`` may apply it again."""
    wanted = set(store.db.session_decisions(session.id))
    if ids is not None:
        wanted &= set(ids)
    return {proposal.id for proposal in held(store, session.dataset, draft, sorted(wanted))}


def held(
    store: Store,
    dataset: str,
    draft: Sequence[Descriptor],
    decided: Sequence[int],
    *,
    about: Collection[str] | None = None,
) -> Iterator[StoredProposal]:
    """The open proposals among ``decided``, those a session's ``accept`` edits applied, that
    ``draft`` still holds, by id; given ``about``, only those of these descriptors. They are read a
    page at a time and each is replayed, so a caller that lists them does it without the store's
    lock (D463). Whether one is held follows from its own descriptor alone (``edits.holds``), so
    two drafts hold the same proposals of every descriptor that is the same in both."""
    if not decided or (about is not None and not about):
        return
    by_id = {descriptor.id: descriptor for descriptor in draft}
    ids, after = list(decided), 0
    while True:
        page = store.db.proposals(dataset, ids=ids, about=about, after=after, limit=_PAGE)
        yield from (proposal for proposal in page if holds(by_id, proposal))
        if len(page) < _PAGE:
            return
        after = page[-1].id


def session_state(store: Store, session: Session) -> str:
    """What names the changes an open session's draft makes and the proposals a publish of it now
    would mark accepted (D463): ``sha256:`` of the canonical bytes of its id, its draft, the
    proposals decided in it that are open still, and the dataset's redactions that wait. It names
    nothing else a publish does (its packs' proposers run then).

    The draft alone does not name what a publish accepts: edited away and back, it has the same
    bytes while a proposal was accepted or rejected in between.

    The ids of the redactions are a second defence. ``holds`` reads the proposals' values, which an
    erasure's redaction rewrites whenever the last query that reads a withdrawn release ends, and
    without the dataset's slot. No proposal is accepted while one waits (``sessions.cleared``), and
    no erasure starts while a session is open (``erasure``, under the store's lock), so none that
    waits is left to rewrite a proposal accepted in the session. Were either to change, the state
    would still tell: a redaction that runs leaves ``pending_redactions`` in the transaction that
    rewrites the proposals (``Store.run_pending_redactions``), and its id is never used again, so
    the values are the same wherever the ids are. ``test_proposal_writers.py`` holds every
    statement that writes a proposal to the columns read here.

    Two moments of equal state therefore have the same changes, and a publish at either marks
    the same proposals (``holding``). Read under the store's lock, as one moment."""
    with store.lock:
        stated: list[JsonValue] = [
            session.id,
            session.draft,
            [*store.db.open_decisions(session.id)],
            [*store.waiting_redactions(session.dataset)],
        ]
    return "sha256:" + hashlib.sha256(canonical(stated)).hexdigest()


def check_state(store: Store, session: Session, state: str) -> None:
    """Refuse (``CONFLICT``) a ``state`` that is not the session's: the reader was shown another."""
    if state != session_state(store, session):
        raise StoreRefused(
            RefusalCode.CONFLICT,
            "The session is not at the state shown: its draft or the proposals accepted in it "
            "may have changed since; list the draft's changes again",
        )


def reject_proposal(store: Store, dataset: str, proposal: int, by: str) -> None:
    """Reject an open proposal, as the operator ``by``."""
    if not attributed(by, ("operator",)):
        raise StoreRefused(
            RefusalCode.INVALID_VALUE, "Rejecting a proposal is an operator's: operator:<name>"
        )
    at = store.now()
    # No pin: the transaction holds the store's lock from BEGIN to COMMIT, so no sweep comes
    # between, and an open session's draft is live.
    with store.db.transaction() as db:
        if not store.db.proposals(dataset, ids=[proposal]):
            raise StoreRefused(
                RefusalCode.UNKNOWN_PROPOSAL,
                f"No open proposal of the dataset has the id {proposal}",
            )
        session = store.db.open_session_of(dataset)
        if session is not None:
            draft = store.descriptors(session.draft)
            if holding(store, session, draft, ids=[proposal]):
                raise StoreRefused(
                    RefusalCode.CONFLICT,
                    *store.whose(session),
                    "The proposal was accepted in it and its draft holds it, so it cannot be "
                    "rejected while that is so",
                )
        store.db.decide(db, proposal, "rejected", at, by)
        detail: JsonValue = {"proposal": proposal}
        store.db.audit(db, at, dataset, by, "reject_proposal", detail)


PROPOSER_KINDS = ("agent", "model", "importer")
"""The proposers whose open proposals ``reject_proposals`` rejects by kind."""


def reject_proposals(
    store: Store, dataset: str, by: str, *, proposer: str | None = None, kind: str | None = None
) -> tuple[int, int]:
    """Reject, as the operator ``by``, every open proposal of the dataset by ``proposer`` (one
    attribution, such as ``agent:<name>``) or by every proposer of ``kind`` (``agent``,
    ``model`` or ``importer``), exactly one of them given; returns how many were rejected and
    how many were kept because the open draft accepted and holds them (D277). One audit entry
    records the proposer or the kind and the counts."""
    if not attributed(by, ("operator",)):
        raise StoreRefused(
            RefusalCode.INVALID_VALUE, "Rejecting a proposal is an operator's: operator:<name>"
        )
    if (
        (proposer is None) == (kind is None)
        or (kind is not None and kind not in PROPOSER_KINDS)
        or (proposer is not None and not attributed(proposer, PROPOSER_KINDS))
    ):
        raise StoreRefused(
            RefusalCode.INVALID_VALUE,
            "Name one proposer (agent:<name>, model:<identifier> or importer:<name>@<version>), "
            "or one kind of proposer (agent, model or importer), not both",
        )
    at = store.now()
    with store.db.transaction() as db:  # no pin, as for one (``reject_proposal``)
        ids = store.db.open_ids(db, dataset, kind=kind, proposer=proposer)
        kept: set[int] = set()
        session = store.db.open_session_of(dataset)
        if session is not None and ids:
            draft = store.descriptors(session.draft)
            kept = holding(store, session, draft, ids=ids)
        rejected = [found for found in ids if found not in kept]
        for found in rejected:
            store.db.decide(db, found, "rejected", at, by)
        named: JsonValue = proposer if proposer is not None else f"{kind}:*"
        detail: JsonValue = {"proposer": named, "rejected": len(rejected), "kept": len(kept)}
        store.db.audit(db, at, dataset, by, "reject_proposals", detail)
    return len(rejected), len(kept)


def run_proposers(
    store: Store, dataset: str, registry: PackRegistry, operation: Operation | None = None
) -> ProposersRun:
    """Run the curation proposers of the registered packs the dataset lists, on its latest
    release (D249), each through its handle's guard on its pack's view of it in ``operation``
    (D403). Whatever a proposer or one of its proposals does, it is skipped and reported, never
    raised: this runs after a publish has committed. A proposal the same proposer made before
    and an operator rejected is not made again. The report holds at most ``MAX_QUEUE_ITEMS``
    skipped, and counts the rest (``truncated``); each proposer gives at most
    ``MAX_QUEUE_ITEMS`` proposals (``copiers.proposals``).

    The release stays pinned until the last proposal is recorded. A re-import and an erasure may
    withdraw it while a proposer works: the erasure's redaction then waits for the pin, and
    rewrites the proposals made from what the release said of the erased person. A proposer that
    never returns holds the redaction off, and every accept of the dataset with it, until the
    server is started again. The pin's release leaves the redaction to the store's housekeeping
    thread, so that neither its time nor its failure is the committed publish's."""
    with store.pin(background=True) as pin:
        with store.lock:
            latest = store.latest(dataset)
            if latest is None:
                return ProposersRun((), ())
            pin.manifest(latest.manifest)
        views = Operation() if operation is None else operation
        return _run_proposers(store, dataset, registry, latest, views)


def _run_proposers(
    store: Store, dataset: str, registry: PackRegistry, latest: Label, views: Operation
) -> ProposersRun:
    """``run_proposers`` on ``latest``, which the caller keeps pinned until this returns."""
    descriptors = store.descriptors(latest.manifest)
    packs = [pack for pack in packs_of(descriptors) if pack in registry.ids]
    ids: list[int] = []
    skipped: list[Skipped] = []
    left_out = 0

    def skip(item: Skipped) -> None:
        nonlocal left_out
        if len(skipped) < MAX_QUEUE_ITEMS:
            skipped.append(item)
        else:
            left_out += 1

    proposers = registry.proposers(packs)
    for proposer in proposers:
        pack = proposer.pack
        view = views.labelled(pack, dataset, latest.manifest, latest.label, descriptors)
        found = _proposed(proposer, view)
        if found is None:
            skip(Skipped(pack, None, None, (RefusalCode.PACK_FAILED.value,)))
            continue
        by = f"importer:{pack}@{registry.pack(pack).manifest.version}"
        for item in found:
            shown = (item.descriptor, item.pointer)
            if item.proposal is None:
                skip(Skipped(pack, *shown, (item.code or _INVALID,)))
                continue
            try:
                if _rejected(store, dataset, item.proposal, by):
                    continue
                ids.append(propose_descriptor(store, dataset, item.proposal, by, registry=registry))
            except ValidationError:
                skip(Skipped(pack, *shown, (_INVALID,)))
            except EditRefused as error:
                codes = tuple(sorted({str(refusal.code) for refusal in error.refusals}))
                skip(Skipped(pack, *shown, codes))
            except StoreRefused as error:
                skip(Skipped(pack, *shown, (str(error.refusal.code),)))
            except Exception as error:  # the core's own, after the proposal was copied
                skip(Skipped(pack, *shown, (type(error).__name__,)))
    read = latest.manifest if proposers else None
    return ProposersRun(tuple(ids), tuple(skipped), left_out, read)


_INVALID = RefusalCode.INVALID_VALUE.value


def _proposed(proposer: Hook[Proposer], view: LabelledView) -> tuple[ProposalItem, ...] | None:
    """One proposer's proposals, copied (``copiers.proposals``), each item read under its own
    guard and given an allowance of its own; ``None`` when the proposer fails."""
    pack = proposer.pack
    allowances = guards.allowances(
        MAX_VALUES,
        MAX_DOCUMENT_BYTES,
        MAX_DOCUMENT_BYTES,
        (JSON_VALUES, PROPOSAL_BYTES, PROPOSAL_BYTES),
    )
    try:
        return proposer.call(lambda h: proposals(h, view, pack=pack, allowances=allowances))
    except PackFailed:
        return None


# --- The curation queue (D250) ---------------------------------------------------------------


def _fields(descriptors: Sequence[Descriptor]) -> Iterator[QueueField]:
    for descriptor in descriptors:
        dumped: JsonValue = None
        for written, entry in sorted(descriptor.curation.items()):
            if entry.status not in ("imported_default", "proposed"):
                continue
            if dumped is None:
                dumped = cast(JsonValue, descriptor.model_dump(mode="json"))
            yield QueueField(
                descriptor=descriptor.id,
                kind=cast(ReleaseKind, descriptor.kind),
                pointer=written,
                status=entry.status,
                by=entry.by,
                at=entry.at,
                evidence=entry.evidence,
                value=cast(JsonValue, lookup(dumped, written)),
            )


def _undeclared(descriptors: Sequence[Descriptor]) -> Iterator[QueueUndeclared]:
    covered = {d.fields.relationship for d in descriptors if isinstance(d, CoverageDescriptor)}
    for descriptor in descriptors:
        given = cast(set[str], descriptor.__dict__["fields"].model_fields_set)
        missing: list[str] = []
        if isinstance(descriptor, TableDescriptor):
            missing = [name for name in ("role", "primary_key", "grain") if name not in given]
        elif isinstance(descriptor, ColumnDescriptor):
            datatype = descriptor.fields.datatype
            if datatype is None:
                missing = ["datatype"]
            elif datatype in ("number", "time_offset") and descriptor.fields.units is None:
                missing = ["units"]
        elif isinstance(descriptor, CoverageDescriptor):
            missing = [] if descriptor.fields.parents is not None else ["parents"]
        elif isinstance(descriptor, RelationshipDescriptor) and descriptor.id not in covered:
            coverage = "cov:" + descriptor.id.removeprefix("rel:")
            yield QueueUndeclared(descriptor=coverage, kind="coverage", pointer="")
        for name in missing:
            yield QueueUndeclared(
                descriptor=descriptor.id,
                kind=cast(ReleaseKind, descriptor.kind),
                pointer=f"/fields/{name}",
            )


def _open_proposals(store: Store, dataset: str) -> Iterator[StoredProposal]:
    after = 0
    while True:
        page = store.db.proposals(dataset, after=after, limit=_PAGE)
        yield from page
        if len(page) < _PAGE:
            return
        after = page[-1].id


def queued(proposal: StoredProposal, latest: str | None, *, accepted: bool) -> QueueProposal:
    """An open proposal as the queue lists it, ``latest`` being the manifest of the dataset's
    latest published release and ``accepted`` whether the open session's draft holds it."""
    return QueueProposal(
        id=proposal.id,
        descriptor=proposal.descriptor,
        pointer=proposal.pointer,
        value=proposal.value,
        remove=proposal.remove,
        proposer=proposal.proposer,
        evidence=proposal.evidence,
        at=proposal.at,
        release=proposal.release,
        stale=proposal.release != latest,
        accepted_in_draft=accepted,
    )


def _bytes(item: Output) -> int:
    return len(item.model_dump_json().encode("utf-8", "surrogatepass"))


Shown = Callable[[str, int, Output], Output]
"""What the queue holds of an item, given its kind (``fields``, ``undeclared``, ``proposals`` or
``notes``) and its position among the items of that kind, a note's being its rank among the
notes the queue lists (D272, D453)."""

Omit = Callable[[Mapping[str, JsonValue], Sequence[Descriptor]], bool]
"""Whether the queue leaves a note of the import report out, given the note as the report holds
it and the release's descriptors (the public queue's ``catalog.notes.omits``, D453)."""


class _Filling:
    """The queue's items, in order, until ``MAX_QUEUE_ITEMS`` of them or ``MAX_QUEUE_BYTES`` of
    their JSON; the first that does not fit and every item after it are left out, and counted."""

    def __init__(self, shown: Shown | None) -> None:
        self.shown = shown
        self.items: dict[str, list[Output]] = {
            "fields": [],
            "undeclared": [],
            "proposals": [],
            "notes": [],
        }
        self.counted = 0
        self.size = 0
        self.truncated = 0
        self.full = False

    def add(self, kind: str, position: int, item: Output) -> None:
        if not self.full:
            if self.shown is not None:
                item = self.shown(kind, position, item)
            cost = _bytes(item)
            if self.counted < MAX_QUEUE_ITEMS and self.size + cost <= MAX_QUEUE_BYTES:
                self.counted += 1
                self.size += cost
                self.items[kind].append(item)
                return
            self.full = True
        self.truncated += 1


def curation_queue(
    store: Store,
    dataset: str,
    *,
    release: int | None = None,
    shown: Shown | None = None,
    omit: Omit | None = None,
) -> CurationQueue:
    """The curation queue of the latest published release, or of the published label
    ``release``. The release, the open session and its draft are read, and pinned, under the
    store's lock, so that no change, discard or withdrawal sweeps them in between. ``shown``
    gives what the queue holds of each item, before the item is counted against
    ``MAX_QUEUE_BYTES``, so that a reader who is shown less gets as many items as fit (D277).
    ``omit`` leaves notes of the import report out before any is numbered or counted, so that a
    note's position is its rank among the notes listed and no hole, budget or ``truncated``
    count shows what was left out (D453); without it the report is listed as written."""
    with store.pin() as pin:
        with store.lock:
            latest = store.latest(dataset)
            if release is None:
                if latest is None:
                    raise StoreRefused(
                        RefusalCode.UNKNOWN_RELEASE, "The dataset has no published release"
                    )
                manifest, label = latest.manifest, latest.label
            else:
                resolved = store.resolve(dataset, release)
                if resolved.status == "withdrawn":
                    raise StoreRefused(
                        RefusalCode.RELEASE_WITHDRAWN, f"Release @{release} was withdrawn"
                    )
                manifest, label = resolved.manifest, release
            found = pin.manifest(manifest)
            session = store.db.open_session_of(dataset)
            accepted: set[int] = set()
            if session is not None:
                pin.manifest(session.draft)
                accepted = holding(store, session, store.descriptors(session.draft))
        descriptors = store.descriptors(manifest)
        notes = [] if found.report is None else read_report(store.blobs.read(found.report))
    current = latest.manifest if latest is not None else None
    queue = _Filling(shown)
    for position, field in enumerate(_fields(descriptors)):
        queue.add("fields", position, field)
    for position, undeclared in enumerate(_undeclared(descriptors)):
        queue.add("undeclared", position, undeclared)
    last = 0
    proposals = () if queue.full else _open_proposals(store, dataset)
    for position, proposal in enumerate(proposals):
        last = proposal.id
        item = queued(proposal, current, accepted=proposal.id in accepted)
        queue.add("proposals", position, item)
        if queue.full:
            break
    if queue.full:
        with store.lock:
            queue.truncated += store.db.open_proposals(store.db.connection, dataset, after=last)
    listed = notes if omit is None else [note for note in notes if not omit(note, descriptors)]
    for position, note in enumerate(listed):
        made = QueueNote.model_validate(note, context=admitted_at(Boundary.REPORT_NOTES))
        queue.add("notes", position, made)
    return CurationQueue(
        dataset=dataset,
        release=manifest,
        label=label,
        fields=cast(list[QueueField], queue.items["fields"]),
        undeclared=cast(list[QueueUndeclared], queue.items["undeclared"]),
        proposals=cast(list[QueueProposal], queue.items["proposals"]),
        notes=cast(list[QueueNote], queue.items["notes"]),
        truncated=queue.truncated,
    )


__all__ = [
    "PROPOSER_KINDS",
    "Omit",
    "ProposersRun",
    "Shown",
    "Skipped",
    "check_state",
    "curation_queue",
    "held",
    "holding",
    "propose_descriptor",
    "queued",
    "reject_proposal",
    "reject_proposals",
    "run_proposers",
    "session_state",
]
