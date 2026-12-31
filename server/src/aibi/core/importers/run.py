"""Imports and re-imports, from the importer to a published release (SPEC §10.1, §12.3, §13,
D235–D242).

``build_import`` builds a release without publishing it:

1. The importer reads the source: the core's ``FileImporter``, or the importer of the pack the
   operator names, through the same ``Importer`` protocol and ``ImportOptions``, whose reader is
   the only way either opens a file (§14), a pack's result checked by the core, which also
   contains what its importer raises (``checks``, D400); or, for a named connection resolved by
   ``databases.resolve``, the core's ``DatabaseImporter``, and never a pack's (a pack named with
   one is ``CONFLICTING_MEMBERS``, D305). An entry by the importer without an ``inferred`` value
   takes its field's value as one, as the core's importer writes it (D227, D239).
2. The validators of the importing pack and of the packs in the dataset's ``packs`` check the
   source (``validate_source``, given a database's ``DatabaseSource``); any refusal stops the
   import.
3. The descriptors pass the pack checks of every descriptor write (``check_writes``, D247), within
   the step ceiling of an importer's write, refused at ``/descriptors/<id>/…``.
4. The store builds the release through the gate (§13.2), with the importer's notes in its import
   report; a structural error stops the import, and a failing proposal is dropped.
5. The same validators check the release built (``validate_descriptors``), through a view whose
   label is the one it would be published as. Any refusal stops the import, its path, which
   points into the view's descriptors by id, under ``/descriptors`` (D246).

``import_dataset`` publishes it as the dataset's next label (``@1``, or the highest ever issued plus
one when every earlier release was withdrawn), and is refused (``DATASET_EXISTS``) while the dataset
has a published release (D237). Where every release was withdrawn it starts without what they
declared, so the caller says so (``after_withdrawal``), and it is refused otherwise
(``PROTECTION_LOST``); said where nothing was withdrawn, it is refused too (D472).
``reimport_dataset`` builds the next release from the latest one: the importer gets the latest
release's names (``ImportOptions.previous``, D238), and its descriptors are carried forward
(``carry.carry_forward``, D239), with the latest release's tombstones, the gate in import mode
(D241), versions set against the latest release (D243), and a note in the report for every change
(``reimported``, D242). It is refused (``NO_CHANGE``) when its manifest equals the latest's but for
the report and statistics, and (``RELEASE_WITHDRAWN``) when it equals a withdrawn one. Given
``expected``, the manifest of the release that was shown as the latest, it is refused (``CONFLICT``)
before anything of the source is read where the latest is another (D470). A release that would lose
what keeps small counts hidden is refused (``PROTECTION_LOST``) unless ``gives_up`` names exactly
what is lost (``store.protection``, D472): judged last of all, of the release built, so that nobody
is asked to give anything up for a release that would not be published, and only what the release
replaced can never lose is refused before the source is read. At the same place, and in one answer
with that, it is refused (``CURATION_MOVED``) where an id that something is set on would go to a
table or a column that is not known to be the same, unless ``same`` names it, or where what hides
values would leave with a table or a column that is gone, unless ``gives_up.settings`` names that
(``store.moves``, D476); and where something set that hides values, on what is there still, does not
hold with the new data, or was set over another inference than the importer's now, unless that is
named so too, or kept in the last case (``store.keeping``, D482). For this the release is built
again without what an operator set that a check or the gate refuses, a turn for each time that
something new does, and after ``ROUNDS`` of them without all that may be to blame; a refusal that
nothing set is at fault for, a pack's fault and a limit among them, is the import's, as it was.
Both hold the dataset's operation slot throughout, refused while another operation runs or a
session is open (D236), audit themselves as ``import`` and ``reimport``, and then run the curation
proposers of the dataset's packs (D249).
Every refusal is raised as ``ImportRefused``. The server running out of memory (a ``MemoryError``)
while the importer reads is ``LIMIT_EXCEEDED`` naming ``import_bytes``, or ``decoded_bytes`` for a
database snapshot, whose cells it bounds (D309; the worker names ``decoded_bytes`` while an answer
is received or unpickled), and while the store encodes and builds, ``decoded_bytes`` when any table
is a typed source and ``import_bytes`` otherwise: the limits that bound what is held (D225).
"""

import os
from collections.abc import Collection, Generator, Mapping, Sequence, Set
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Literal

from pydantic import JsonValue

from aibi.core.engine.resolve import Operation
from aibi.core.importers.checks import for_validator, run_importer
from aibi.core.importers.databases import DatabaseImporter, Resolved
from aibi.core.importers.errors import ImportRefused, out_of_memory, refused
from aibi.core.importers.files import FileImporter
from aibi.core.importers.reshaped import declared, owned, undeclared
from aibi.core.importers.reshaped import notes as reshaped_notes
from aibi.core.schema.copiers import pack_refusals
from aibi.core.schema.descriptors import Descriptor, TableDescriptor
from aibi.core.schema.guards import Hook, PackFailed
from aibi.core.schema.ids import Rows, assignment_order
from aibi.core.schema.jsonschemas import WRITE_STEPS_MAX
from aibi.core.schema.limits import DECODED_BYTES, IMPORT_BYTES
from aibi.core.schema.operator import GivesUp
from aibi.core.schema.output import data, text
from aibi.core.schema.pack_api import (
    ConfinedPath,
    DatabaseSource,
    Importer,
    ImportNote,
    ImportOptions,
    ImportResult,
    ImportSource,
    PackRegistry,
    Previous,
    UnknownPack,
    Validator,
)
from aibi.core.schema.refusals import Refusal, RefusalCode
from aibi.core.store.build import BuildRefused, Built
from aibi.core.store.carry import Carried, CarryRefused, Change, carry_forward, with_inferences
from aibi.core.store.identity import Held
from aibi.core.store.keeping import Settings, asked, outside, read_digest, unset
from aibi.core.store.manifest import Manifest
from aibi.core.store.moves import moves, unanswered
from aibi.core.store.proposals import ProposersRun, run_proposers
from aibi.core.store.protection import impossible, unsaid
from aibi.core.store.sessions import operator
from aibi.core.store.sources import TypedSource
from aibi.core.store.store import Pin, Store, StoreRefused
from aibi.core.store.tombstones import Tombstone
from aibi.core.store.writes import (
    by_id,
    check_writes,
    failed,
    packs_of,
    rooted,
    validated,
    versions,
)


@dataclass(frozen=True)
class Imported:
    built: Built
    result: ImportResult
    """What the importer returned, before the gate dropped anything."""
    notes: tuple[ImportNote, ...]
    """The import report's notes."""


@dataclass(frozen=True)
class Published:
    label: int
    manifest: str
    notes: tuple[ImportNote, ...]
    """The import report's notes."""
    changes: tuple[Change, ...] = ()
    """What a re-import changed (D239)."""
    proposers: ProposersRun | None = None
    """What the curation proposers proposed on the release, given a registry."""


_HAPPENED = {
    "proposed": "The field takes the importer's new proposal: its inference changed, or the guess "
    "carried from the previous release no longer holds",
    "removed": "Removed: the importer no longer infers this, or the guess carried from the "
    "previous release no longer holds and the importer proposes nothing in its place",
    "returned": "The importer's inference differs from the one recorded when this was removed, "
    "so its new proposal returns",
    "added": "New in this import",
    "gone": "What this names is gone from the source, so it was removed",
    "kept": "Kept as the previous release has it, against what the importer infers now: what an "
    "operator set, or what withholds a table, only an operator changes",
    "dropped": "The importer's proposal was dropped: it does not hold against the carried "
    "curation, or it names a descriptor whose removal stands or that was dropped",
}

_GIVEN_UP = (
    "What was set here was given up, as the request says: the "
    "importer's proposal is taken, or nothing where it has none"
)


def reimported_notes(
    changes: Sequence[Change], given_up: Set[str] = frozenset()
) -> list[ImportNote]:
    """A report note for each change a re-import made (D242): its subject, and a message by what
    happened, without values. ``given_up`` is what was set and ends (D482)."""
    return [
        ImportNote(
            "reimported",
            change.descriptor + change.pointer,
            [
                text(
                    _GIVEN_UP
                    if change.descriptor in given_up
                    or change.descriptor + change.pointer in given_up
                    else _HAPPENED[change.happened]
                )
            ],
        )
        for change in changes
    ]


ROUNDS = 8
"""How many times a release is built with what is set that no refusal yet named. A pack's check may
name one thing at a time."""


class _Unheld(Exception):  # noqa: N818 - a refusal of one round, never raised out of a re-import
    """Why a release could not be built with what is set, and whether a ``pack``'s check says so."""

    def __init__(self, refusals: Sequence[Refusal], *, pack: bool = False) -> None:
        super().__init__()
        self.refusals, self.pack = refusals, pack


def previous_names(descriptors: Sequence[Descriptor], manifest: Manifest) -> Previous:
    """The names a re-import keeps the ids of (D238): each table's ``/label`` inference, ordered
    by that name and, within one name, in the order its ids were assigned
    (``ids.assignment_order``), each table's source columns, and what each was read from."""
    tables: list[tuple[str, str]] = []
    for descriptor in descriptors:
        if not isinstance(descriptor, TableDescriptor):
            continue
        entry = descriptor.curation.get("/label")
        if entry is not None and isinstance(entry.inferred, str):
            tables.append((entry.inferred, descriptor.id))
    tables.sort(key=lambda pair: (pair[0], assignment_order(pair[0], pair[1], "table")))
    columns = {
        entry.id: tuple((column.name, column.id) for column in entry.columns)
        for entry in manifest.tables
    }
    sources = {source.name: (source.kind, source.hash) for source in manifest.sources}
    rows = {
        entry.id: Rows(*sources[entry.source], tuple(column.name for column in entry.columns))
        for entry in manifest.tables
    }
    return Previous(tuple(tables), columns, rows)


@contextmanager
def _slot(store: Store, dataset: str, kind: Literal["import", "reimport"]) -> Generator[None]:
    try:
        with store.exclusive(dataset, kind):
            yield
    except StoreRefused as error:
        raise ImportRefused([error.refusal]) from None


def _importer(registry: PackRegistry | None, pack: str) -> Hook[Importer]:
    found = None
    try:
        found = None if registry is None else registry.importer(pack)
    except UnknownPack:
        found = None
    if found is None:
        raise refused(RefusalCode.INVALID_VALUE, "No registered pack imports as ", data(pack))
    return found


def _validators(registry: PackRegistry | None, consulted: set[str]) -> list[Hook[Validator]]:
    if registry is None or not consulted:
        return []
    try:
        return registry.validators(consulted)
    except UnknownPack as error:
        raise refused(
            RefusalCode.INVALID_VALUE,
            "The dataset lists a pack that is not registered: ",
            data(str(error)),
        ) from None


def _read(
    source: ConfinedPath | Resolved,
    options: ImportOptions,
    registry: PackRegistry | None,
    pack: str | None,
    packs: Sequence[str] = (),
) -> tuple[ImportResult, list[Hook[Validator]], Mapping[str, tuple[str, ...]]]:
    """What the importer read, with an inference in every entry of its own, once the validators
    of the importing pack and the dataset's packs accept the source, and where in the source the
    core's file importer read each table (``FileImporter.read_source``; empty for another
    importer). A pack's importer is called through its own guard (``run_importer``, D400), which
    its handle enters (D403)."""
    places: Mapping[str, tuple[str, ...]] = {}
    try:
        if isinstance(source, Resolved):
            if pack is not None:
                raise refused(
                    RefusalCode.CONFLICTING_MEMBERS,
                    "A named connection is read by the core's importer, never a pack's: name no "
                    "pack with it (D305)",
                )
            try:
                read = DatabaseImporter().import_database(source, options)
            except MemoryError:
                raise out_of_memory(DECODED_BYTES, options.limits.decoded_bytes) from None
        elif pack is None:
            read, places = FileImporter().read_source(source, options)
        else:
            importer = _importer(registry, pack)
            confined = source
            read = importer.enter(lambda h: run_importer(h, pack, confined, options))
            if read.reshaped:
                assert registry is not None
                version = registry.pack(pack).manifest.version
                read = declared(read, f"importer:{pack}@{version}", options.at)
    except MemoryError:
        raise out_of_memory(IMPORT_BYTES, options.limits.import_bytes) from None
    result = replace(read, descriptors=tuple(with_inferences(read.descriptors)))
    consulted = {*packs_of(result.descriptors), *packs, *([pack] if pack is not None else [])}
    found = _validators(registry, consulted)
    given = source.source if isinstance(source, Resolved) else source
    refusals = [r for validator in found for r in _source_refusals(validator, given, result)]
    if refusals:
        raise ImportRefused(refusals)
    return result, found, places


def _source_refusals(
    validator: Hook[Validator], source: ImportSource, result: ImportResult
) -> list[Refusal]:
    """One validator's refusals of a source, through its handle's guard (D403): it is given a
    copy of its own of the source and of what was read (``for_validator``); a validator that
    fails refuses the import (``PACK_FAILED``)."""
    pack = validator.pack
    source_copy = _source_copy(source)
    result_copy = for_validator(result)
    try:
        return list(
            validator.call(
                lambda h: pack_refusals(h.validate_source, source_copy, result_copy, pack=pack)
            )
        )
    except PackFailed:
        return [failed(pack, "validator")]


def _source_copy(source: ImportSource) -> ImportSource:
    """A copy of the core's source for one validator: a confined path made anew from its text,
    or a database snapshot's source made anew from its fields."""
    if isinstance(source, DatabaseSource):
        return DatabaseSource(source.connection, source.kind, source.location)
    return ConfinedPath(Path(os.fspath(source)))


def _out_of_memory(result: ImportResult, options: ImportOptions) -> ImportRefused:
    """The refusal of the server running out of memory while the store encodes and builds:
    ``decoded_bytes`` when a table is a typed source, ``import_bytes`` otherwise (D225)."""
    if any(isinstance(raw, TypedSource) for raw in result.sources.values()):
        return out_of_memory(DECODED_BYTES, options.limits.decoded_bytes)
    return out_of_memory(IMPORT_BYTES, options.limits.import_bytes)


def _check(
    store: Store,
    dataset: str,
    built: Built,
    validators: Sequence[Hook[Validator]],
    operation: Operation,
) -> None:
    label = max((label.label for label in store.labels(dataset)), default=0) + 1
    hashed = built.manifest.hash
    refusals = validated(validators, operation, dataset, hashed, label, built.descriptors)
    if refusals:
        raise ImportRefused(rooted(refusals, "descriptors"))


def build_import(
    store: Store,
    pin: Pin,
    source: ConfinedPath | Resolved,
    options: ImportOptions,
    *,
    registry: PackRegistry | None = None,
    pack: str | None = None,
    operation: Operation | None = None,
) -> Imported:
    """Import ``source`` as a new, unpublished release of ``options.dataset``, with the core's
    file importer, its database importer for a named connection, or the importer of ``pack`` in
    ``registry``; its blobs stay pinned by ``pin``, and its validators read their packs' views
    in ``operation``. Raises ``ImportRefused``."""
    result, validators, _ = _read(source, options, registry, pack)
    refusals = check_writes(result.descriptors, registry, ceiling=WRITE_STEPS_MAX)
    if refusals:
        raise ImportRefused(by_id(refusals, result.descriptors, "descriptors"))
    try:
        built = store.import_release(
            pin,
            options.dataset,
            result.descriptors,
            result.sources,
            result.layouts,
            notes=[*result.notes, *reshaped_notes(result.reshaped)],
            reshaped=result.reshaped,
        )
    except BuildRefused as error:
        raise ImportRefused(error.refusals) from None
    except MemoryError:
        raise _out_of_memory(result, options) from None
    _check(store, options.dataset, built, validators, operation or Operation())
    return Imported(built, result, built.notes)


def _publish(
    store: Store,
    dataset: str,
    built: Built,
    by: str,
    action: Literal["import", "reimport"],
    detail: Mapping[str, JsonValue],
) -> int:
    try:
        with store.db.transaction() as db:
            return store.commit_label(db, dataset, built.manifest.hash, by, action, detail)
    except StoreRefused as error:
        raise ImportRefused([error.refusal]) from None


def _proposers(
    store: Store, dataset: str, registry: PackRegistry | None, operation: Operation
) -> ProposersRun | None:
    return None if registry is None else run_proposers(store, dataset, registry, operation)


def _by(by: str) -> None:
    try:
        operator(by)
    except StoreRefused as error:
        raise ImportRefused([error.refusal]) from None


def _starts_anew(withdrawn: bool, said: bool) -> None:
    """Refuse an import of a dataset without a published release that does not say whether it had
    one (D472): ``withdrawn`` is whether every release it had was withdrawn."""
    if withdrawn and not said:
        code = RefusalCode.PROTECTION_LOST
        message = text(
            "Every release of the dataset was withdrawn. An import starts anew: without their "
            "curation, min_cell_count and withheld tables, which the server does not keep. To "
            "import so, give after_withdrawal. Nothing was published"
        )
    elif said and not withdrawn:
        code = RefusalCode.INVALID_VALUE
        message = text("The dataset has no withdrawn release. Nothing was published")
    else:
        return
    raise ImportRefused([Refusal(code=code, path="/after_withdrawal", message=[message])])


def import_dataset(
    store: Store,
    source: ConfinedPath | Resolved,
    options: ImportOptions,
    by: str,
    *,
    registry: PackRegistry | None = None,
    pack: str | None = None,
    after_withdrawal: bool = False,
) -> Published:
    """Import ``source`` as a new dataset and publish it, as the operator ``by`` (D237);
    ``after_withdrawal`` exactly where every release of the dataset was withdrawn (D472). Raises
    ``ImportRefused``."""
    _by(by)
    dataset = options.dataset
    operation = Operation()
    with _slot(store, dataset, "import"):
        if store.latest(dataset) is not None:
            raise refused(
                RefusalCode.DATASET_EXISTS,
                "The dataset has a published release: re-import it instead",
            )
        _starts_anew(bool(store.labels(dataset)), after_withdrawal)
        with store.pin() as pin:
            imported = build_import(
                store, pin, source, options, registry=registry, pack=pack, operation=operation
            )
            detail: dict[str, JsonValue] = {"after_withdrawal": True} if after_withdrawal else {}
            label = _publish(store, dataset, imported.built, by, "import", detail)
    manifest = imported.built.manifest.hash
    proposers = _proposers(store, dataset, registry, operation)
    return Published(label, manifest, imported.notes, (), proposers)


def _unchanged(new: Manifest, latest: Manifest) -> bool:
    """Whether two manifests are the same but for their reports, statistics and the digests of
    what a reshaped table's coverage check last read (D241, D401): a re-import always checks the
    coverage again, and a digest that differs only by the check's version changes no content."""
    return _compared(new).hash == _compared(latest).hash


def _compared(manifest: Manifest) -> Manifest:
    tables = tuple(
        table
        if table.reshaped is None
        else table.model_copy(
            update={"reshaped": table.reshaped.model_copy(update={"checked": None})}
        )
        for table in manifest.tables
    )
    return manifest.model_copy(update={"report": None, "statistics": None, "tables": tables})


def _there(
    changes: Sequence[Change], built: Built, tombstones: Sequence[Tombstone]
) -> tuple[Change, ...]:
    """The changes of what the release has: a descriptor that the gate dropped is said to be
    dropped, whatever the carry did with it, but one whose removal stands."""
    has = {each.id for each in built.descriptors}
    has |= {each.descriptor for each in tombstones if not each.pointer}
    lost = {
        each.descriptor
        for each in changes
        if each.descriptor not in has and each.happened not in ("removed", "gone")
    }
    said = [each for each in changes if each.descriptor not in lost]
    return tuple(
        sorted(
            [*said, *(Change(each, "", "dropped") for each in lost)],
            key=lambda each: (each.descriptor, each.pointer),
        )
    )


def _unbound(latest: str) -> Refusal:
    """The refusal of an answer that does not say which release it was asked about (D476)."""
    return Refusal(
        code=RefusalCode.INVALID_VALUE,
        path="/expected",
        message=[
            text(
                "same, keeps and gives_up.settings answer what was asked about one release: give "
                "its manifest, which the refusal that asked names, as expected. The latest is now "
            ),
            data(latest),
            text(". If another was asked about, ask again without them. Nothing was published"),
        ],
    )


def reimport_dataset(
    store: Store,
    source: ConfinedPath | Resolved,
    options: ImportOptions,
    by: str,
    *,
    registry: PackRegistry | None = None,
    pack: str | None = None,
    expected: str | None = None,
    gives_up: GivesUp | None = None,
    same: Sequence[str] = (),
    keeps: Mapping[str, Collection[str]] | None = None,
    read: str | None = None,
) -> Published:
    """Re-import ``source`` as the dataset's next release, carrying its curation forward, as the
    operator ``by`` (§12.3, D238–D242), over the latest release, whose manifest is ``expected``
    where that is given (D470). ``gives_up`` names what the new release loses of what keeps small
    counts hidden: any other loss, and a name that loses nothing, is refused (D472). ``same`` names
    the ids that the re-import would otherwise refuse to give what is set on them, and
    ``gives_up.settings`` those whose settings it would refuse to lose; ``keeps`` has what of these
    stays over what the importer infers now, of the source whose digest is ``read`` alone (D482).
    Any other name is refused, and each is without ``expected`` (D476). Raises ``ImportRefused``."""
    _by(by)
    giving = gives_up or GivesUp()
    dataset = options.dataset
    operation = Operation()
    with _slot(store, dataset, "reimport"), store.pin() as pin:
        latest = store.latest(dataset)
        if latest is None:
            raise refused(
                RefusalCode.UNKNOWN_RELEASE, "The dataset has no published release to re-import"
            )
        if expected is not None and expected != latest.manifest:
            raise refused(
                RefusalCode.CONFLICT,
                "The latest published release is not the one named: it is now "
                f"@{latest.label}. Nothing was published",
            )
        if expected is None and (same or giving.settings or keeps):
            raise ImportRefused([_unbound(latest.manifest)])
        base = pin.manifest(latest.manifest)
        before = store.descriptors(latest.manifest)
        if refusals := impossible(before, giving):
            raise ImportRefused(refusals)
        tombstones = store.tombstones(latest.manifest)
        given = replace(options, previous=previous_names(before, base))
        result, validators, places = _read(source, given, registry, pack, packs_of(before))
        if pack is not None and (tables := undeclared(before, result)):
            raise refused(
                RefusalCode.PACK_FAILED,
                "The importer of the pack ",
                data(pack),
                " re-imported a table it unpivoted without declaring what it dropped (D401): ",
                data(tables[0]),
            )
        mine = owned(before, tombstones, result.descriptors, result.reshaped)
        read_as = (before, tombstones, result.descriptors, mine.pointers)
        settings = Settings(*read_as, keeps, giving.settings)

        def revise(found: tuple[Descriptor, ...]) -> Sequence[Descriptor]:
            return versions(before, found, tombstones)

        def build() -> tuple[Carried, Built]:
            """The release with what is set, but what ends."""
            try:
                base_of = settings.over(mine.descriptors, mine.tombstones)
                carried = carry_forward(*base_of, result.descriptors, settings.ends)
            except CarryRefused as error:
                raise _Unheld(error.refusals) from None
            changes = [*dict.fromkeys([*carried.changes, *settings.reported()])]
            found = check_writes(carried.descriptors, registry, ceiling=WRITE_STEPS_MAX)
            if found:
                found = by_id(found, carried.descriptors, "descriptors")
                raise _Unheld(found, pack=True)
            try:
                built = store.import_release(
                    pin,
                    dataset,
                    carried.descriptors,
                    result.sources,
                    result.layouts,
                    notes=[
                        *result.notes,
                        *reshaped_notes(result.reshaped),
                        *mine.notes,
                        *reimported_notes(changes, settings.ends),
                    ],
                    reshaped=result.reshaped,
                    tombstones=carried.tombstones,
                    revise=revise,
                )
            except BuildRefused as error:
                found = by_id(error.refusals, carried.descriptors, "descriptors")
                raise _Unheld(found) from None
            except MemoryError:
                raise _out_of_memory(result, given) from None
            if _unchanged(built.manifest, base):
                raise refused(
                    RefusalCode.NO_CHANGE,
                    "The re-import gives the latest published release again: nothing changed",
                )
            try:
                _check(store, dataset, built, validators, operation)
            except ImportRefused as error:
                raise _Unheld(error.refusals, pack=True) from None
            return replace(carried, changes=_there(changes, built, carried.tombstones)), built

        turn = 0
        while True:
            turn += 1
            try:
                carried, built = build()
                digest = read_digest(built.manifest, result.descriptors)
                if not keeps or digest == read or settings.stale:
                    break
                # Another source than was asked about: nothing of it is kept in answer.
                settings = Settings(*read_as, gives=giving.settings)
                settings.stale, turn = True, 0
            except _Unheld as error:
                # What the request gives up goes first, so that any answer that is enough is. Each
                # turn then ends one thing more that is set, or refuses; the last, all of them.
                if outside(error.refusals) or not settings.blamed(
                    error.refusals, pack=error.pack, last=turn >= ROUNDS
                ):
                    raise ImportRefused(error.refusals) from None
        replaces = Held(
            before,
            base,
            partial(store.empty, latest.manifest),
            partial(store.rows, latest.manifest),
        )
        builds = Held(
            built.descriptors, built.manifest, rows=partial(store.rows, built.manifest.hash)
        )
        moved = moves(replaces, builds, places, tombstones, result.descriptors, same)
        lost = settings.lost(built.descriptors, carried.tombstones)
        refusals = [
            *unsaid(replaces, builds, giving, places, moved.withheld(same)),
            *unanswered(moved, same, giving, lost),
            *unset(settings, lost, giving, {} if settings.stale else keeps or {}),
            *asked(settings, lost, built.descriptors, giving.settings, latest.manifest, digest),
        ]
        if refusals:
            raise ImportRefused(refusals)
        detail: dict[str, JsonValue] = {"base": latest.manifest}
        if giving != GivesUp():
            detail["gives_up"] = giving.model_dump(mode="json")
        if settings.kept:
            detail["keeps"] = {at: [*fields] for at, fields in (keeps or {}).items()}
        if same:
            detail["same"] = [*same]
        label = _publish(store, dataset, built, by, "reimport", detail)
    proposers = _proposers(store, dataset, registry, operation)
    return Published(label, built.manifest.hash, built.notes, carried.changes, proposers)


__all__ = [
    "Imported",
    "Published",
    "build_import",
    "import_dataset",
    "previous_names",
    "reimport_dataset",
    "reimported_notes",
]
