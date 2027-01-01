/**
 * The operator screens' seam (D462): the one module of `src/api/`, beside the index, that a module of
 * `src/operator/` other than the shell may import (a lint row, the import-graph test). It gives the
 * operator's reads alone: the datasets (`readDatasets`), a dataset's state (`readDataset`), its
 * queue (`readQueue`), the queue as of a release (`readQueueAt`), what its open session's draft changes
 * (`readChanges`, D465), which descriptors that draft holds (`readDescriptors`) and one of them (`readDescriptor`, D480),
 * what accepting a proposal into it would change (`readPreview`, D467) and what an edit of one field would
 * (`readEdit`, D481), or the confirmation of a whole descriptor (`readWhole`, D486), a text that a person typed for one too (`readText`, D483, with why the server would refuse one,
 * `refusesText`), or a table's key (`readKey`, D489), what withdrawing a release would (`readWithdrawal`, D490), which fields may be edited so (`editsOf`), which descriptors are confirmed whole (`isStatement`), what the draft holds of a label or a definition (`heldAt`), and the door to their closed words (`wordOf`). Nothing it exports writes, and none of its exports gives the operator's client,
 * a raw body or a refusal's raw code: it names the client only to call one of its thirteen reads, and to ask why a text would be refused
 * (`tests/gates/operator-seam.test.ts` holds each).
 *
 * **What a read gives.** The client's answer is walked at full depth, by `typed.ts`'s walk, against
 * the operator's own table (`generated/operator-shapes.ts`), and the screen is given the boxed copy.
 * The outcome is closed (`ReadOutcome`):
 *
 * - `ok`: a 200 the walk reads, boxed;
 * - `refused`: a status of 400 or more whose body is well-formed refusals, at least one, boxed, with
 *   its `Retry-After` in whole seconds or `null` (`typed.ts`'s rule, `refusalsOf`);
 * - `unreadable`: an answer that is neither, and nothing of it;
 * - `locked`, with why: the client is locked, or the answer locked it (nothing of it is given);
 * - `unknown`, with the client's reason: no answer that can be read came;
 * - `unsent`, with what the client refused before sending. The last three check their node
 *   before they look at the lock, so one read before a lock is `unsent` (`stale`) on a locked client, not
 *   `locked`.
 *
 * **The queue as of a release, a draft's changes and a preview of an accept** send an id or a digest back, so
 * each takes the boxed node it is read from and nothing else: an element of a dataset state's `labels[]`, its
 * `session`, and an element of a queue's `proposals[]`; so do the two reads of what a draft holds, which take the state's
 * `session` for the draft and a part of the list, or an element of one, for a descriptor's id, which an entry of a queue or
 * of a draft's changes gives too (D481). The draft a preview is asked at is the client's own, of
 * the session this page holds, and an edit's is asked by the descriptor it holds and the field of it: without one nothing is asked (`session`), nor while another preview is out
 * (`busy`). As an
 * answer is walked, each boxed node at a path the client stamps (`provenance.ts`'s `pathsOf`: a feed's,
 * the root, or a dataset of the list) is linked to the decoded node it was made from (`link.ts`), and
 * the read hands the client that node, `null` for a value that has none: the client's own check
 * (D425: `node`, `origin`, `stale`, `member`, `id`) decides, and names the dataset by the node's
 * origin. A dataset of the list (`readDatasets`) is no dataset's state: its labels are not linked,
 * because D425 records no origin there, and are refused as `node`.
 *
 * The roots are linked for `writes.ts` (D464, D465): it holds that the proposal it is given to
 * reject is one of the queue it is shown with, asks of a state (one of the list's too), a listing or a preview
 * whether it is behind a write, and sends a discard or an accept from the one it shows.
 *
 * This module imports the page's operator client, so it is the operator entry's alone, as its table is
 * (the build's gate).
 */
import type { LockReason, Outcome, TypedPointer, Untypable } from "./curator";
import type { operations } from "./generated/openapi";
import { OPERATOR_READS, OPERATOR_SHAPES, OPERATOR_VOCABULARIES } from "./generated/operator-shapes";
import type { JsonOut } from "./json";
import { link, linkedOf } from "./link";
import { operator } from "./operator";
import { nodesAt, pathsOf } from "./provenance";
import type { ServerText } from "./box";
import { type DatasetId, isCurated, memberIn } from "./text";
import { type Boxed, type BoxedRefusals, refusalsOf, walkWith } from "./typed";

/** A read of the operator's, by its operation in the document. */
export type ReadOperation = keyof typeof OPERATOR_READS;

/** A read's 200 answer, boxed. */
export type ReadAnswer<O extends ReadOperation> = Boxed<operations[O]["responses"][200]["content"]["application/json"]>;

/** A release of a dataset, as its state lists it: what `readQueueAt` takes. */
export type ReleaseLabel = ReadAnswer<"dataset_state">["labels"][number];

/** The open session of a dataset, as its state gives it: what `readChanges` takes. */
export type OpenSession = NonNullable<ReadAnswer<"dataset_state">["session"]>;

/** An open proposal of a queue: what `readPreview` takes. */
export type OpenProposal = ReadAnswer<"queue">["proposals"][number];

/** A part of the list of what a draft holds: what `readDescriptors` takes for the part after it. */
export type HeldList = ReadAnswer<"session_descriptors">;

/** A descriptor as that list names it. */
export type HeldDescriptor = HeldList["descriptors"][number];

/** What names a descriptor, and `readDescriptor` takes: an element of that list, of a queue, of what a draft
 * changes or of what names another (D487). */
export type NamedDescriptor =
  | HeldDescriptor
  | ReadAnswer<"queue">["fields" | "undeclared" | "proposals"][number]
  | ReadAnswer<"session_changes">["changes" | "accepted"][number];

/** One of them, whole, and a field of it: what `readEdit` takes. */
export type ShownDescriptor = ReadAnswer<"session_descriptor">;
export type ShownField = ShownDescriptor["fields"][number];

/** A column of a table that it shows: what `readKey` takes (D489). */
export type ShownColumn = NonNullable<ShownDescriptor["columns"]>[number];

/** A read's outcome. */
export type ReadOutcome<T> =
  | { readonly kind: "ok"; readonly value: T }
  | { readonly kind: "refused"; readonly status: number; readonly refusals: BoxedRefusals; readonly retryAfter: number | null }
  | { readonly kind: "unreadable" }
  | { readonly kind: "locked"; readonly reason: LockReason }
  | { readonly kind: "unknown"; readonly reason: Extract<Outcome, { readonly kind: "unknown" }>["reason"] }
  | { readonly kind: "unsent"; readonly what: Extract<Outcome, { readonly kind: "invalid" }>["what"] };

const UNREADABLE = Object.freeze({ kind: "unreadable" } as const);

/** The seam's one unchecked step (as `typed.ts`'s `isAnswered`): a body the walk read as an
 * operation's component, as its `Boxed` type. The table and the types are one document's. */
function isRead<O extends ReadOperation>(_operation: O, value: unknown): value is ReadAnswer<O> {
  return typeof value === "object" && value !== null;
}

/** A 200's body, walked and boxed, each boxed node at a path the client stamps linked to the
 * decoded node it was made from. */
function walked<O extends ReadOperation>(operation: O, body: JsonOut): ReadOutcome<ReadAnswer<O>> {
  const feeding = new Map<object, JsonOut>(pathsOf(operation).flatMap((path) => nodesAt(body, path).map((node) => [node, node] as const)));
  const made = (record: object, from: object): void => {
    const node = feeding.get(from);
    if (node !== undefined) {
      link(record, node);
    }
  };
  const found = walkWith({ shapes: OPERATOR_SHAPES, made }, OPERATOR_READS[operation], body);
  return found.ok && isRead(operation, found.value) ? Object.freeze({ kind: "ok", value: found.value }) : UNREADABLE;
}

/** What a screen is given of the client's outcome: nothing raw of it, whatever its kind. */
function outcomeOf<O extends ReadOperation>(operation: O, outcome: Outcome): ReadOutcome<ReadAnswer<O>> {
  switch (outcome.kind) {
    case "answer":
      return outcome.status === 200 ? walked(operation, outcome.body) : UNREADABLE;
    case "refused": {
      const refusals = refusalsOf(outcome.status, outcome.body);
      return refusals === null ? UNREADABLE : Object.freeze({ kind: "refused", status: outcome.status, refusals, retryAfter: outcome.retryAfter });
    }
    case "locked":
      return Object.freeze({ kind: "locked", reason: outcome.reason });
    case "unknown":
      return Object.freeze({ kind: "unknown", reason: outcome.reason });
    case "invalid":
      return Object.freeze({ kind: "unsent", what: outcome.what });
  }
}

/** Every dataset and its releases. */
export async function readDatasets(): Promise<ReadOutcome<ReadAnswer<"datasets">>> {
  return outcomeOf("datasets", await operator.datasets());
}

/** A dataset's state: its releases, the latest one and the open session, if any. */
export async function readDataset(dataset: DatasetId): Promise<ReadOutcome<ReadAnswer<"dataset_state">>> {
  return outcomeOf("dataset_state", await operator.dataset(dataset));
}

/** The curation queue of a dataset's latest release. */
export async function readQueue(dataset: DatasetId): Promise<ReadOutcome<ReadAnswer<"queue">>> {
  return outcomeOf("queue", await operator.queue(dataset));
}

/** The curation queue as of a release: `label` is the element of a dataset state's `labels[]`
 * (`readDataset`'s), and the dataset is the one that state was read from. */
export async function readQueueAt(label: ReleaseLabel): Promise<ReadOutcome<ReadAnswer<"queue">>> {
  return outcomeOf("queue", await operator.queueAt(linkedOf(label)));
}

/** What a dataset's open session changes, by its draft (D463): `session` is a dataset state's own
 * (`readDataset`'s). The first page, which is all of it where the answer has no `next`. */
export async function readChanges(session: OpenSession): Promise<ReadOutcome<ReadAnswer<"session_changes">>> {
  return outcomeOf("session_changes", await operator.changes(linkedOf(session)));
}

/** Which descriptors a dataset's open session's draft holds (D471), a part of the list: the first, or the one after
 * `before`, which is the part this seam gave before it; `session` as `readChanges` takes it. */
export async function readDescriptors(session: OpenSession, before: HeldList | null): Promise<ReadOutcome<ReadAnswer<"session_descriptors">>> {
  // A part that is no node of the seam's is refused (`node`), and never read as none.
  return outcomeOf("session_descriptors", await operator.descriptors(linkedOf(session), before === null ? null : (linkedOf(before) ?? false)));
}

/** One of them, whole, as the draft holds it (D471): `listed` names it. */
export async function readDescriptor(session: OpenSession, listed: NamedDescriptor): Promise<ReadOutcome<ReadAnswer<"session_descriptor">>> {
  return outcomeOf("session_descriptor", await operator.descriptor(linkedOf(session), linkedOf(listed)));
}

/** What accepting a proposal into the session this page holds would change of its draft (D466): `proposal` is an
 * element of a queue's `proposals[]` (`readQueue`'s). */
export async function readPreview(proposal: OpenProposal): Promise<ReadOutcome<ReadAnswer<"accept_preview">>> {
  return outcomeOf("accept_preview", await operator.preview(linkedOf(proposal)));
}

/** What withdrawing a release would change (D490): `label` is an element of a dataset state's `labels[]`
 * (`readDataset`'s), and the release is the one of its manifest, every label of it. */
export async function readWithdrawal(label: ReleaseLabel): Promise<ReadOutcome<ReadAnswer<"withdraw_preview">>> {
  return outcomeOf("withdraw_preview", await operator.withdrawal(linkedOf(label)));
}

/** What confirming or removing a field would change of the draft of the session this page holds (D471, D481): `shown` is a
 * descriptor of it (`readDescriptor`'s), `field` an element of its `fields[]`, and `evidence` what a person typed for a
 * confirmation, `null` for none (D483). */
export async function readEdit(op: "confirm" | "remove", shown: ShownDescriptor, field: ShownField, evidence: string | null): Promise<ReadOutcome<ReadAnswer<"edits_preview">>> {
  return asked({ op, shown, field, evidence: evidence !== null }, await operator.previewEdit(op, linkedOf(shown), linkedOf(field), evidence));
}

/** The same of the confirmation of every field of a descriptor at once (D486), or of its removal (D487). */
export async function readWhole(op: "confirm" | "remove_descriptor", shown: ShownDescriptor): Promise<ReadOutcome<ReadAnswer<"edits_preview">>> {
  return asked({ op, shown, field: null, evidence: false }, await operator.previewWhole(op, linkedOf(shown)));
}

/** The same of a label or a definition that a person typed, with evidence or none (D483). */
export async function readText(pointer: TypedPointer, shown: ShownDescriptor, text: string, evidence: string | null): Promise<ReadOutcome<ReadAnswer<"edits_preview">>> {
  return asked({ op: "set", shown, field: heldAt(shown, pointer), evidence: evidence !== null }, await operator.previewText(pointer, linkedOf(shown), text, evidence));
}

/** The same of a table's key (D489): `columns` of those that `shown` lists, in the order of the key, or `null` for no key. */
export async function readKey(shown: ShownDescriptor, columns: readonly ShownColumn[] | null): Promise<ReadOutcome<ReadAnswer<"edits_preview">>> {
  const field = shown.fields.find((one) => fieldOf(one.pointer) === "/fields/primary_key") ?? null;
  return asked({ op: "set", shown, field, evidence: false }, await operator.previewKey(linkedOf(shown), columns === null ? null : columns.map(linkedOf)));
}

/** Why the server would refuse a typed text whatever the draft holds, or `null` (D483). */
export const refusesText = (of: TypedPointer | "evidence", text: string): Untypable | null => operator.refusesText(of, text);

/** What a draft holds of a descriptor's label or definition, its tombstone too; `null` for nothing. */
export const heldAt = ({ fields }: ShownDescriptor, pointer: TypedPointer): ShownField | null => fields.find((one) => fieldOf(one.pointer) === pointer) ?? null;

/** An answer to what an edit would change, with the edit it was asked about kept beside it. */
function asked(edit: AskedEdit, given: Outcome): ReadOutcome<ReadAnswer<"edits_preview">> {
  const outcome = outcomeOf("edits_preview", given);
  if (outcome.kind === "ok") {
    ASKED.set(outcome.value, Object.freeze(edit));
  }
  return outcome;
}

/** An edit as it was asked about: what it does, to which field of what a draft holds (`null`, a text where it holds
 * nothing, or a confirmation or a removal of all of it), and whether a person gave evidence. */
export interface AskedEdit {
  readonly op: "confirm" | "remove" | "remove_descriptor" | "set";
  readonly shown: ShownDescriptor;
  readonly field: ShownField | null;
  readonly evidence: boolean;
}

const ASKED = new WeakMap<object, AskedEdit>();

/** The edit an answer of `readEdit`, `readWhole`, `readText` or `readKey` is of, which the client held the answer to; `null` for any other value. */
export const editOf = (preview: ReadAnswer<"edits_preview">): AskedEdit | null => ASKED.get(preview) ?? null;

/** The fields that a screen tells apart (D481): those that no count, result, build, statistic or rule of disclosure reads,
 * by the kind of the descriptor, which are the ones this page offers to remove; and those of which a confirmation says
 * something of its own (`editWords`, `writes.ts`). `tests/core/catalog/test_removable_fields.py` holds the first to the
 * server. */
const REMOVED = Object.freeze({
  dataset: Object.freeze(["/definition", "/fields/name", "/fields/description", "/fields/license", "/fields/domain_tags", "/fields/citation", "/fields/references"] as const),
  table: Object.freeze(["/definition", "/fields/grain"] as const),
  column: Object.freeze(["/definition", "/fields/concepts"] as const),
  relationship: Object.freeze(["/definition"] as const),
  coverage: Object.freeze(["/definition"] as const),
  endpoint: Object.freeze(["/definition"] as const),
} as const);
const TOLD_APART = Object.freeze(["/label", "/fields/maps_to", "/fields/packs", "/fields/withhold_under_k", "/fields/source", "/fields/time_origin", "/fields/completeness", "/fields/primary_key"] as const);
type FieldName = (typeof REMOVED)[keyof typeof REMOVED][number] | (typeof TOLD_APART)[number];
export const REMOVABLE: {
  readonly dataset: readonly FieldName[];
  readonly table: readonly FieldName[];
  readonly column: readonly FieldName[];
  readonly relationship: readonly FieldName[];
  readonly coverage: readonly FieldName[];
  readonly endpoint: readonly FieldName[];
} = REMOVED;
const FIELDS: readonly FieldName[] = Object.freeze([...new Set<FieldName>([...Object.values(REMOVABLE).flat(), ...TOLD_APART])]);

/** Which of them a pointer names, or `null`. */
export const fieldOf = (pointer: ServerText): FieldName | null => memberIn(pointer, FIELDS);

/** Whether a descriptor is one statement (D486): a relationship, a coverage and an endpoint say one thing by all their
 * fields together, so they are confirmed whole. */
export function isStatement({ kind }: ShownDescriptor): boolean {
  const word = wordOf(kind, "DraftDescriptorShown.kind");
  return word === "relationship" || word === "coverage" || word === "endpoint";
}

/** What this page offers to do to a field of a descriptor that a draft holds (D481): to confirm it, where it is a curated
 * one with a value, and to remove it, where it is one of `REMOVABLE`; of a statement, by itself, its label and its
 * definition alone. */
export function editsOf(shown: ShownDescriptor, { pointer, held }: ShownField): { readonly confirm: boolean; readonly remove: boolean } {
  const word = wordOf(shown.kind, "DraftDescriptorShown.kind");
  const field = fieldOf(pointer);
  const confirm = word !== null && held !== undefined && isCurated(pointer) && (!isStatement(shown) || field === "/label" || field === "/definition");
  return { confirm, remove: confirm && field !== null && REMOVABLE[word].includes(field) };
}

/** The name of a closed vocabulary of the reads' answers, by its place in the document. */
export type OperatorVocabulary = keyof typeof OPERATOR_VOCABULARIES;

/** A word of one. */
export type WordOf<K extends OperatorVocabulary> = (typeof OPERATOR_VOCABULARIES)[K][number];

/** The word of a closed vocabulary of the operator's answers that a text is, the code's own literal,
 * or `null` for any other text. */
export function wordOf<K extends OperatorVocabulary>(text: ServerText, vocabulary: K): WordOf<K> | null {
  const words: readonly WordOf<K>[] = OPERATOR_VOCABULARIES[vocabulary];
  return memberIn(text, words);
}
