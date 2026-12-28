"""Curation sessions (SPEC §11.2, §12.3, D236, D243–D246, D251, D252).

A dataset has at most one open session. Opening one makes a draft that starts as the latest
published release's manifest, and returns a **handle**: ``ses_`` and 43 base64url characters from
``secrets``, returned once. Only its SHA-256 is stored, and it is compared in constant time; a
handle never appears in the app DB, the audit trail, a refusal or a ``repr``. Every change,
publish and discard carries the handle and the draft manifest hash it expects: a handle that is
not the current one (wrong, or replaced by a takeover), or a hash other than the draft's, is a
``CONFLICT``, and no open session is ``NO_SESSION``. Taking over needs no handle and issues a new
one, invalidating the old; given the session and the draft the operator was shown, it is a
``CONFLICT`` unless the open session is that one and its draft that draft, compared while the
session's slot is held, so that no change, discard or new session in between is taken over unseen
(D415). A publish and a discard may also carry the **state** the draft's changes were listed at
(``proposals.session_state``, D463), compared in the same slot, after the handle and the draft, and
by a publish again in the transaction that marks the proposals: the draft's hash does not say which
proposals a publish accepts. Without a state a publish accepts every proposal accepted in the
session that the draft still holds then.

An opening may name the release it was shown as the dataset's latest, and is a ``CONFLICT`` where
another is (D466): a withdrawal, an import and an erasure hold the slot it is compared in.

A **change** applies its edits (``edits``, D245), sets versions against the session's base (D243),
and checks the result in this order, the first stage that fails refusing it with all its refusals
(D246): the descriptors' models; ``check_release``; the pack checks (``writes.check_writes``, within
the ceiling of an operator's write) on the descriptors it adds or changes; the build, which rebuilds
only the tables whose parsing changed and refuses other source columns; the validation gate in
change mode over every table; and the validators of the dataset's packs (``validate_descriptors``)
on a view labelled ``"draft"``. Refusal paths point at ``/draft/<descriptor id>/…``. A change reads
only the proposals its ``accept`` edits name, and one the draft accepted and still holds cannot be
accepted again. None is accepted while a redaction of the dataset waits (``DATASET_BUSY``): it would
be read before the redaction rewrites it, and what an erasure removes would be in a release. One
that nothing holds off, because it failed or the erasure ended before it, is run first. No erasure
starts while a session is open, so none is added to those that wait between that check and the
change's commit. The new draft, its state in ``drafts``, the proposals it accepted and the audit
entry are then written in one transaction, and the previous draft's blobs are swept once its pin is
released. The stages before the build are one function, ``applied``, and what the build refuses
before it reads a source is two (``build.same_tables``, ``build.same_columns``): what an accept
would change (``changes.accept_preview``, D466) is worked out by the three, so that it is what the
change does.

**Publish** is refused as a ``CONFLICT`` when the session's base is no longer the latest published
release, and ``NO_CHANGE`` when the draft equals it. It then runs the pack checks on every
descriptor of the draft, and the validators of the dataset's packs, against the registry it is
given, refused as a change is: a change checks only what it touches, and a pack removed or upgraded
since a descriptor was written would otherwise publish what the running registry refuses (D247).
Otherwise one transaction labels the draft, ends the session and marks ``accepted`` the proposals it
accepted and still holds (D248); the curation proposers of the dataset's packs then run, and what
they proposed or skipped is returned with the session, the label and the manifest (D249, D468). What
follows the commit cannot refuse the publish: a refusal there is logged, and the release is told as
published (``_afterwards``). **Discard** ends the session in one
transaction, leaving its accepted proposals open. Both then sweep. Every operation holds the
dataset's operation slot, and the operator's name is the audit trail's actor (Q7).
"""

import hashlib
import hmac
import logging
import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from functools import partial

from pydantic import JsonValue

from aibi.core.engine.resolve import Operation
from aibi.core.schema.curation import Accept, ChangeRequest, Edit
from aibi.core.schema.descriptors import Descriptor
from aibi.core.schema.jsonschemas import WRITE_STEPS_MAX
from aibi.core.schema.pack_api import PackRegistry
from aibi.core.schema.refusals import RefusalCode
from aibi.core.schema.release import check_release
from aibi.core.store.appdb import Session
from aibi.core.store.build import BuildRefused
from aibi.core.store.edits import Applied, EditRefused, apply
from aibi.core.store.proposals import ProposersRun, check_state, holding, run_proposers
from aibi.core.store.store import Store, StoreRefused
from aibi.core.store.writes import (
    attributed,
    by_id,
    changed,
    check_writes,
    packs_of,
    rooted,
    validated,
    validators,
    versions,
)

HANDLE_PREFIX = "ses_"


_log = logging.getLogger(__name__)


@dataclass(frozen=True)
class SessionPublished:
    session: int
    label: int
    manifest: str
    """The release published: the draft the session had when it was labelled."""
    proposers: ProposersRun | None = None
    """What the curation proposers proposed on the dataset's latest release then, given a registry
    (D249); ``None`` too where their run was refused, which the publish is not (``_afterwards``)."""


@dataclass(frozen=True)
class Opened:
    session: int
    handle: str = field(repr=False)
    """Returned once; only its hash is stored."""
    base: str
    draft: str


def _hash(handle: str) -> str:
    return hashlib.sha256(handle.encode("utf-8", "surrogatepass")).hexdigest()


def _new_handle() -> tuple[str, str]:
    handle = HANDLE_PREFIX + secrets.token_urlsafe(32)
    return handle, _hash(handle)


def operator(by: str) -> str:
    """``by`` if it is an operator's attribution (§5.1); refused otherwise."""
    if not attributed(by, ("operator",)):
        raise StoreRefused(
            RefusalCode.INVALID_VALUE,
            "Curation is an operator's: the actor is operator:<name>, as the server attributes it",
        )
    return by


def _open(store: Store, dataset: str) -> Session:
    session = store.db.open_session_of(dataset)
    if session is None:
        raise StoreRefused(RefusalCode.NO_SESSION, "No curation session is open on the dataset")
    return session


def _checked(
    store: Store, dataset: str, handle: str, expected: str, state: str | None = None
) -> Session:
    """The open session, if ``handle`` is its handle, ``expected`` its draft and ``state``, where
    one is given, its state (``session_state``), in this order; the caller holds the slot."""
    session = _open(store, dataset)
    if not hmac.compare_digest(_hash(handle), session.handle_hash):
        raise StoreRefused(
            RefusalCode.CONFLICT,
            *store.whose(session),
            "The handle is not its current one: the session was taken over, or the handle is of "
            "one that has ended, or it is wrong",
        )
    if expected != session.draft:
        raise StoreRefused(
            RefusalCode.CONFLICT,
            "The draft is not at the state expected: another change came first",
        )
    if state is not None:
        check_state(store, session, state)
    return session


def open_session(store: Store, dataset: str, by: str, *, release: str | None = None) -> Opened:
    """Open a curation session on the dataset's latest published release: given ``release``, the
    one that was shown, a ``CONFLICT`` unless its manifest is that, decided in the slot (D466)."""
    operator(by)
    with store.exclusive(dataset, "session"):
        there = store.db.open_session_of(dataset)
        if there is not None:
            raise StoreRefused(
                RefusalCode.DATASET_BUSY,
                *store.whose(there),
                "No other is opened until it has ended",
            )
        latest = store.latest(dataset)
        if latest is None:
            raise StoreRefused(RefusalCode.UNKNOWN_RELEASE, "The dataset has no published release")
        if release is not None and latest.manifest != release:
            raise StoreRefused(
                RefusalCode.CONFLICT,
                "The latest published release is not the one shown: another was published, or it "
                "was withdrawn",
            )
        handle, hashed = _new_handle()
        at = store.now()
        with store.db.transaction() as db:
            session = store.db.open_session(db, dataset, hashed, latest.manifest, at, by)
            store.db.record_draft(db, session, latest.manifest, at)
            detail: JsonValue = {
                "label": latest.label,
                "base": latest.manifest,
                "draft": latest.manifest,
            }
            store.db.audit(db, at, dataset, by, "open", detail, session)
    return Opened(session, handle, latest.manifest, latest.manifest)


def cleared(store: Store, dataset: str) -> None:
    """Refuse (``DATASET_BUSY``) to read a proposal for an accept while an erasure's redaction of
    the dataset waits, which would rewrite it (D223, D248)."""
    if store.waiting_redactions(dataset):
        store.run_pending_redactions()  # one that failed or never began waits for nothing
    if store.waiting_redactions(dataset):
        raise StoreRefused(
            RefusalCode.DATASET_BUSY,
            "An erasure has not cleared the dataset's proposals yet, because something "
            "still reads a withdrawn release: accept a proposal once that has ended",
        )


def applied(
    store: Store,
    session: Session,
    edits: Sequence[Edit],
    by: str,
    at: str,
    registry: PackRegistry | None,
) -> Applied:
    """The session's draft after ``edits`` by ``by`` at ``at``, its descriptors at the versions the
    server sets, through every check of a change that comes before its build (D246). It writes
    nothing. The caller has pinned the draft and the base. Raises ``StoreRefused`` or
    ``EditRefused``."""
    before = store.descriptors(session.draft)
    named = sorted({e.proposal for e in edits if isinstance(e, Accept)})
    if named:
        cleared(store, session.dataset)
    held = holding(store, session, before, ids=named)
    proposals = {
        p.id: p for p in store.db.proposals(session.dataset, ids=named) if p.id not in held
    }
    found = apply(before, store.tombstones(session.draft), edits, by=by, at=at, proposals=proposals)
    descriptors = versions(
        store.descriptors(session.base), found.descriptors, store.tombstones(session.base)
    )
    only = changed(before, descriptors)
    checked = (
        check_release(descriptors),
        check_writes(descriptors, registry, only=only, ceiling=WRITE_STEPS_MAX),
    )
    for refusals in checked:
        if refusals:
            raise EditRefused(by_id(refusals, descriptors, "draft"))
    return replace(found, descriptors=descriptors)


def change(
    store: Store,
    dataset: str,
    handle: str,
    expected: str,
    request: ChangeRequest,
    by: str,
    *,
    state: str | None = None,
    registry: PackRegistry | None = None,
) -> str:
    """Apply a change to the draft; returns the new draft's manifest hash. Given ``state``, the one
    that what was shown of the change was worked out at, the session is still at it: the same
    proposals are accepted in it, so an accept opens again, or accepts again, those that
    ``accept_preview`` named (D466). Raises ``StoreRefused`` or ``EditRefused``."""
    operator(by)
    with store.exclusive(dataset, "session"):
        session = _checked(store, dataset, handle, expected, state)
        with store.pin() as pin:
            pin.manifest(session.draft)
            pin.manifest(session.base)
            made = applied(store, session, request.edits, by, store.now(), registry)
            descriptors = made.descriptors
            try:
                built = store.change_release(
                    pin, session.draft, descriptors, tombstones=made.tombstones
                )
            except BuildRefused as error:
                raise EditRefused(by_id(error.refusals, descriptors, "draft")) from None
            draft = built.manifest.hash
            found = validators(registry, packs_of(descriptors))
            refusals = validated(found, Operation(), dataset, draft, "draft", descriptors)
            if refusals:
                raise EditRefused(rooted(refusals, "draft"))
            at = store.now()
            with store.db.transaction() as db:
                accepted = store.db.proposals(dataset, ids=list(made.accepted))
                if len(accepted) != len(made.accepted):
                    raise StoreRefused(
                        RefusalCode.CONFLICT,
                        "A proposal the change accepts was decided meanwhile",
                    )
                store.db.set_draft(db, session.id, draft)
                store.db.record_draft(db, session.id, draft, at)
                for proposal in made.accepted:
                    store.db.decide_in_session(db, session.id, proposal)
                detail: JsonValue = {
                    "base": session.base,
                    "previous": session.draft,
                    "draft": draft,
                    "edits": [[identifier, written] for identifier, written in made.touched],
                    "proposals": list(made.accepted),
                }
                store.db.audit(db, at, dataset, by, "change", detail, session.id)
    return draft


def _registered(
    dataset: str,
    draft: str,
    descriptors: tuple[Descriptor, ...],
    registry: PackRegistry | None,
    operation: Operation,
) -> None:
    """Refuse a draft that the running registry refuses: the pack checks on every descriptor and
    the validators of the dataset's packs, as a change runs them (D246, D247), on their packs'
    views of the draft in the publish's ``operation`` (D403)."""
    refusals = check_writes(descriptors, registry, ceiling=WRITE_STEPS_MAX)
    if refusals:
        raise EditRefused(by_id(refusals, descriptors, "draft"))
    checking = validators(registry, packs_of(descriptors))
    found = validated(checking, operation, dataset, draft, "draft", descriptors)
    if found:
        raise EditRefused(rooted(found, "draft"))


def _afterwards[T](step: Callable[[], T]) -> T | None:
    """What ``step`` gives, which follows a publish that is committed; ``None`` where it is refused.
    A refusal of it would be answered as the publish's own (4xx), of a release that readers have
    already (D468); it is logged by its code. An error that is no refusal is raised: it is answered
    500, which says nothing of the publish."""
    try:
        return step()
    except StoreRefused as error:
        codes = str(error.refusal.code)
    except (EditRefused, BuildRefused) as error:
        codes = ", ".join(sorted({str(refusal.code) for refusal in error.refusals}))
    _log.warning("a step after a session's publish was refused: %s", codes)
    return None


def publish(
    store: Store,
    dataset: str,
    handle: str,
    expected: str,
    by: str,
    *,
    state: str | None = None,
    registry: PackRegistry | None = None,
) -> SessionPublished:
    """Publish the draft as the dataset's next label, and end the session; raises
    ``StoreRefused`` or ``EditRefused``. Given ``state``, the one the draft's changes were listed
    at, it marks accepted exactly the proposals listed; without it, those accepted in the session
    that the draft still holds, listed to anybody or not (D463). The curation proposers of the
    dataset's packs then run on it, given a registry, and what they did is returned with the
    label (D249)."""
    operator(by)
    operation = Operation()
    with store.exclusive(dataset, "session"):
        session = _checked(store, dataset, handle, expected, state)
        latest = store.latest(dataset)
        if latest is None or latest.manifest != session.base:
            raise StoreRefused(
                RefusalCode.CONFLICT,
                "The release the session was opened from is no longer the latest published one",
            )
        if session.draft == latest.manifest:
            raise StoreRefused(
                RefusalCode.NO_CHANGE, "The draft equals the latest published release"
            )
        with store.pin() as pin:
            pin.manifest(session.draft)
            descriptors = store.descriptors(session.draft)
            _registered(dataset, session.draft, descriptors, registry, operation)
            accepted = holding(store, session, descriptors)
        at = store.now()
        with store.db.transaction() as db:
            if state is not None:
                # What ``holding`` read may have moved since the first comparison: a rejection and
                # an erasure's redaction take no slot. From here on the store's lock keeps it.
                check_state(store, session, state)
            detail: dict[str, JsonValue] = {"base": session.base, "draft": session.draft}
            label = store.commit_label(
                db, dataset, session.draft, by, "publish", detail, session.id
            )
            store.db.end_session(db, session.id, "published", at)
            for proposal in sorted(accepted):
                store.db.decide(db, proposal, "accepted", at, by)
        _afterwards(store.sweep)
    proposers = None
    if registry is not None:
        proposers = _afterwards(partial(run_proposers, store, dataset, registry, operation))
    return SessionPublished(session.id, label, session.draft, proposers)


def discard(
    store: Store, dataset: str, handle: str, expected: str, by: str, *, state: str | None = None
) -> None:
    """End the session without a release; the proposals its draft accepted stay open. Given
    ``state``, what is discarded is what was listed at it (D463)."""
    operator(by)
    with store.exclusive(dataset, "session"):
        session = _checked(store, dataset, handle, expected, state)
        at = store.now()
        with store.db.transaction() as db:
            store.db.end_session(db, session.id, "discarded", at)
            detail: JsonValue = {"base": session.base, "draft": session.draft}
            store.db.audit(db, at, dataset, by, "discard", detail, session.id)
        store.sweep()


def take_over(
    store: Store,
    dataset: str,
    by: str,
    *,
    session: int | None = None,
    expected: str | None = None,
) -> Opened:
    """Issue a new handle for the open session, invalidating the old one; the draft is kept.
    Given ``session`` or ``expected``, the session and draft shown, a ``CONFLICT`` unless the
    open session is that one with that draft, decided under the session's slot (D415)."""
    operator(by)
    with store.exclusive(dataset, "session"):
        found = _open(store, dataset)
        if session is not None and found.id != session:
            raise StoreRefused(
                RefusalCode.CONFLICT,
                *store.whose(found),
                "It is not the one shown, which has ended",
            )
        if expected is not None and found.draft != expected:
            raise StoreRefused(
                RefusalCode.CONFLICT,
                *store.whose(found),
                "Its draft is not at the state shown: a change came first",
            )
        handle, hashed = _new_handle()
        with store.db.transaction() as db:
            store.db.set_handle(db, found.id, hashed)
            detail: JsonValue = {"base": found.base, "draft": found.draft}
            store.db.audit(db, store.now(), dataset, by, "take_over", detail, found.id)
    return Opened(found.id, handle, found.base, found.draft)


__all__ = [
    "HANDLE_PREFIX",
    "Opened",
    "SessionPublished",
    "applied",
    "change",
    "cleared",
    "discard",
    "open_session",
    "operator",
    "publish",
    "take_over",
]
