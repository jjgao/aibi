/**
 * The operator screens' write seam (D464, D465, D467), beside `reads.ts`: what a write would do, made to be shown
 * whole before it is sent (`prepareReject`, `prepareOpen`, `prepareTakeOver`, `prepareDiscard`, `prepareAccept`),
 * the one way to send it (`sendPrepared`), and what became of every write this tab sent (`fates`). Its importers
 * are named: the modules that offer a write (`src/operator/Reject.tsx`, `Open.tsx`, `Session.tsx`, `Accept.tsx`),
 * the one that confirms it (`Sure.tsx`) and the two that tell its fate (`Fate.tsx`, `LockedFate.tsx`), each of its
 * own names alone (a lint row, the import-graph test). It gives no client, no raw part of an answer and no
 * number's or text's own characters.
 *
 * **What a write shows.** A `Prepared` holds, in private fields, its request and its `groups`: every part of
 * what the write would do, the text and the values each a `Whole` (`text.tsx`), so that nothing of it is
 * cut. It is made here alone, from the nodes a read's walk made: a queue and a proposal of it, a dataset's
 * state and its session or its latest release, a listing of a draft's changes, or a preview of an accept
 * (`linkedOf`: a copy of one, or a proposal of another answer, is `node`). Where a part cannot be shown
 * whole, or all of a discard's or an accept's are more than one confirmation shows (`CHANGES_MAX`, `VALUES_MAX`,
 * `POINTS_MAX`), there is no `Prepared` but `not-offered`, with why. What this holds, exactly: no write is sent
 * but one whose groups were given to the component that can send it; `tests/unit/sure.test.tsx` holds that
 * component to show every item of every group before its button.
 *
 * **Sending.** One write at a time in the tab (`busy`, until the write's own end), a `Prepared` once and what
 * it is of once from one reading of it (`spent`; the client holds it too, by its era), and never
 * again by itself, but for D423's one resend after `CSRF_REQUIRED`.
 *
 * **What became of it** (`FateState`):
 * - `out`: sent, no answer yet; `slow` once 45 seconds have passed;
 * - `done`: the write's own status and answer, each of whose members that names the write is what was shown
 *   and sent (`verdict.ts`, which alone judges an answer: this module tells what it says);
 * - `refused`: a 4xx with refusals the walk reads: the server's own no; `gone` where one says that what was
 *   shown is not so any more (`GONE`: no such proposal open, another session or draft, or none);
 * - `not-made`: refused before anything ran, for its token. Its own 401 and too many refused tokens lock the
 *   page, so that it is told after the lock;
 * - `unknown`: anything else, and a write that may have arrived twice (D477). It may have been made: nothing
 *   says it was not.
 *
 * **Where that is kept.** In this module, not in a component, so that no navigation, new reading or lock
 * loses one. While the page is unlocked a fate holds the dataset's id and the proposal's number as the
 * server gave them (`fates.live`); at a lock both go (R97), with every other box, and what stays is the
 * operation's word and its state (`fates.past`), which outlives failed unlocks. A person dismisses a fate,
 * never one that is `out`; the store keeps every one of which nothing is known, and of the others the
 * latest. All of it ends with the document. Dismissing one changes no rule of sending.
 *
 * **What the client knows** is read through the same subscription, which tells after every write's end:
 * whether an answer was asked for before a write to its dataset ended (`fates.behind`), and whether this page
 * holds the session an answer shows (`fates.held`, D465).
 */
import type { ServerNumber, ServerText } from "./box";
import type { WriteOutcome } from "./curator";
import type { JsonOut } from "./json";
import { linkedOf } from "./link";
import { listsAll, movedOf } from "./numbers";
import { operator } from "./operator";
import { latestOf, nodesAt } from "./provenance";
import { type OpenSession, type ReadAnswer, wordOf } from "./reads";
import { isWhole, kindOf, sizeOf, type Whole, wholeJson, wholeText } from "./text";
import type { BoxedJson, BoxedRefusals } from "./typed";
import type { WriteOperation } from "./verdict";

export type { WriteOperation } from "./verdict";

type Queue = ReadAnswer<"queue">;
type Proposal = Queue["proposals"][number];
type State = ReadAnswer<"dataset_state">;
type Listing = ReadAnswer<"session_changes">;
type Preview = ReadAnswer<"accept_preview">;
type Change = Listing["changes"][number];
type Side = NonNullable<Change["before"]>;
/** What one set of descriptors declares of disclosure and another does (D468): of a preview, or of a listing. */
type Hiding = Preview["disclosure"];

/** The bounds of what the confirmation of a discard or an accept shows (D465, D467), over all its groups
 * together: the changes and the proposals accepted (of an accept, the tables, the other proposals and what
 * `disclosure` names too), the values of its JSON values (each list and map counted), and the code points of its texts. Measured: at
 * each bound Chromium shows the slowest confirmation tried within four seconds; at twice the points,
 * right-to-left letters and escapes by turns took it over six. The other writes show one thing each, which
 * `text.tsx` bounds. */
export const CHANGES_MAX = 1_000;
export const VALUES_MAX = 32_768;
export const POINTS_MAX = 65_536;

// ---------------------------------------------------------------------------------------------
// What a write shows.

/** A fixed word of an item, which the screen says in words of its own. */
export type Word =
  | "current"
  | "stale"
  | "whole-descriptor"
  | "removes-field"
  | "removes-descriptor"
  | "contradicts"
  | "no-evidence"
  | "rejection-final"
  | "nothing-changes"
  | "the-descriptor"
  | "added"
  | "removed"
  | "changed"
  | "curation"
  | "tombstone"
  | "not-there"
  | "no-entry"
  | "none"
  | "differs"
  | "same"
  | "takes-over"
  | "ends"
  | "opens"
  | "readers"
  | "removes-some"
  | "curation-replaced"
  | "curation-given"
  | "holds-it"
  | "evidence-not-written"
  | "rebuilds"
  | "no-rebuilds"
  | "counts-again"
  | "no-counts"
  | "report-may"
  | "report-same"
  | "other-may"
  | "other-same"
  | "others-stay"
  | "others-change"
  | "accepts"
  | "accepts-nothing"
  | "asserts"
  | "may-refuse"
  | HidingWord;

/** What is said of what is hidden before and after a write (`hidingItems`). */
type HidingWord =
  | "accept-sides"
  | "accept-serves"
  | "count-lower"
  | "count-off"
  | "count-higher"
  | "count-on"
  | "count-none"
  | "row-ids-on"
  | "row-ids-off"
  | "allowed"
  | "not-allowed"
  | "withheld-off"
  | "withheld-on"
  | "identifiers-off"
  | "identifiers-on"
  | "memberships-off"
  | "memberships-on"
  | "counted-otherwise"
  | "hides-same";

/** What a change of a draft stands between, and what is said of a member in each: the release its session was
 * opened from and the draft, or the draft as it is now and as it would be once a proposal is accepted. */
type SideName = "base" | "draft" | "now" | "after";
type SideRole = `${SideName}-${"value" | "status" | "by" | "time" | "evidence" | "inferred" | "tombstone" | "tombstone-version"}`;

/** One thing to be shown: a text or a value whole, a number of the server's, or a fixed word. */
export type Item =
  | {
      readonly role:
        | "dataset"
        | "manifest"
        | "proposer"
        | "time"
        | "against"
        | "descriptor"
        | "pointer"
        | "value"
        | "evidence"
        | "recorded-as"
        | "opened-by"
        | "base"
        | "draft"
        | "kind"
        | "cells"
        | "statistics"
        | "table"
        | "column"
        | "relationship"
        | "content"
        | "edits-content"
        | "state"
        | SideRole;
      readonly kind: "whole";
      readonly shown: Whole;
    }
  | { readonly role: "label" | "latest" | "number" | "session" | "reopened" | "held-again" | "count-before" | "count-after" | SideRole; readonly kind: "number"; readonly shown: ServerNumber }
  | {
      readonly role: "standing" | "pointer" | "removes" | "contradicts" | "evidence" | "effect" | "happened" | "cells" | "statistics" | "report" | "other" | "entry" | "count-before" | "count-after" | "row-ids-before" | "row-ids-after" | SideRole;
      readonly kind: "word";
      readonly shown: Word;
    }
  /** One of a list, a change or a proposal accepted: its own items. */
  | { readonly role: "entry"; readonly kind: "items"; readonly shown: readonly Item[] };

/** The items of one part of a write, in the order they are read. */
export interface Group {
  readonly role: "where" | "proposal" | "change" | "evidence" | "effect" | "session" | "changes" | "flags" | "accepted" | "release" | "accepting" | "tables" | "disclosure" | "others" | "names" | "consequence";
  readonly items: readonly Item[];
}

/** What a write is, and what of the server's its fate names beside the dataset: a rejection's or an accept's
 * proposal. */
export type About = { readonly operation: "reject" | "accept"; readonly proposal: ServerNumber } | { readonly operation: Exclude<WriteOperation, "reject" | "accept"> };

/** What a `Prepared` sends, and what its fate says of it: `of`, the boxed node it is of (a write is sent once
 * from one), and `node`, the decoded one the client is given. */
interface Writing {
  readonly about: About;
  readonly dataset: ServerText;
  readonly of: Proposal | State | OpenSession | Listing | Preview;
  readonly node: JsonOut;
}

/** The words of a refused construction: fixed. */
export const FORGED_WRITE = "A write is prepared by this module alone (D464).";

const TOKEN: unique symbol = Symbol("aibi.prepared");

let make: (groups: readonly Group[], request: Writing) => Prepared;
let requestOf: (prepared: Prepared) => Writing;

/** How many writes were prepared: each one's serial number. */
let prepared = 0;

/** A write that can be sent, with all it would do. No module is given the class: its type alone is exported. */
class PreparedWrite {
  readonly #groups: readonly Group[];
  readonly #request: Writing;
  readonly #serial: number;

  private constructor(token: typeof TOKEN, groups: readonly Group[], request: Writing) {
    if (token !== TOKEN) {
      throw new TypeError(FORGED_WRITE);
    }
    prepared += 1;
    this.#groups = groups;
    this.#request = Object.freeze(request);
    this.#serial = prepared;
    Object.freeze(this);
  }

  static {
    make = (groups, request) => new PreparedWrite(TOKEN, groups, request);
    requestOf = (given) => given.#request;
  }

  /** Which write it is: what `Sure` is sent. */
  get operation(): WriteOperation {
    return this.#request.about.operation;
  }

  /** The dataset and, of a rejection or an accept, the proposal it is of, for the confirmation's heading: the
   * request's own, whatever is on the page beside it. */
  get dataset(): ServerText {
    return this.#request.dataset;
  }

  get proposal(): ServerNumber | null {
    const { about } = this.#request;
    return "proposal" in about ? about.proposal : null;
  }

  /** All of what must be shown. */
  get groups(): readonly Group[] {
    return this.#groups;
  }

  /** Its number among the writes this page prepared: the key of the component that confirms it, so that
   * another write put in its place starts unconfirmed. */
  get serial(): number {
    return this.#serial;
  }
}

Object.freeze(PreparedWrite.prototype);
Object.freeze(PreparedWrite);

export type Prepared = PreparedWrite;

/** Why each write is not offered: a part of it cannot be shown whole, or all of a discard or an accept is more
 * than one confirmation shows, or a listing has not as many changes as the server counts (`not-whole`); the
 * proposal is accepted in the open draft, where the server refuses both (`accepted`); one was sent from this
 * reading already (`spent`); the page holds no operator's name to record (`locked`); what it is of is not one
 * the walk made, or a proposal not one of the queue it was given with (`node`); the answer was asked for
 * before a write to its dataset ended, or one is out (`behind`); this page does not hold the session a
 * listing or a preview is of, at that draft (`not-held`); the server has more pages of the listing (`more`); the
 * dataset has no published release to open a session from (`no-release`); or a session is open already
 * (`held-by`). */
interface Whys {
  readonly open: "not-whole" | "spent" | "locked" | "node" | "behind" | "no-release" | "held-by";
  readonly accept: "not-whole" | "accepted" | "spent" | "locked" | "node" | "behind" | "not-held";
  readonly reject: "not-whole" | "accepted" | "spent" | "locked" | "node";
  readonly take_over: "not-whole" | "spent" | "locked" | "node" | "behind";
  readonly discard: "not-whole" | "spent" | "locked" | "node" | "behind" | "not-held" | "more";
}

/** Why a write of one operation is not offered. */
export interface NotOffered<O extends WriteOperation = WriteOperation> {
  readonly kind: "not-offered";
  readonly why: Whys[O];
}

const notOffered = <Why extends Whys[WriteOperation]>(why: Why): { readonly kind: "not-offered"; readonly why: Why } => Object.freeze({ kind: "not-offered", why });

/** What a write was sent from, by its boxed nodes: a proposal, a state, a session, a listing, a preview. */
const SENT = new WeakSet();

/** An item of a text or a value to be shown whole, or `null` where it cannot be. */
function item(role: Extract<Item, { readonly kind: "whole" }>["role"], shown: Whole | null): Item | null {
  return shown === null ? null : { role, kind: "whole", shown };
}

/** Items, each frozen, or `null` where one of them cannot be shown whole. */
function itemsOf(items: readonly (Item | null)[]): readonly Item[] | null {
  const whole = items.filter((one) => one !== null);
  return whole.length === items.length ? Object.freeze(whole.map((one) => Object.freeze(one))) : null;
}

/** One of a list, with its own items, or `null` where one of them cannot be shown whole. */
function entry(items: readonly (Item | null)[]): Item | null {
  const shown = itemsOf(items);
  return shown === null ? null : { role: "entry", kind: "items", shown };
}

/** What some items take of a confirmation's bounds. */
interface Taken {
  values: number;
  points: number;
}

/** Count items into `taken`: whether all of them are still within the bounds of one confirmation. */
function within(items: readonly Item[], taken: Taken): boolean {
  return items.every((one) => {
    if (one.kind === "whole") {
      const { values, points } = sizeOf(one.shown);
      taken.values += values ?? 0;
      taken.points += points;
    } else if (one.kind === "items") {
      return within(one.shown, taken);
    }
    return taken.values <= VALUES_MAX && taken.points <= POINTS_MAX;
  });
}

/** The groups, each frozen, or `null` where an item of one cannot be shown whole. */
function groupsOf(groups: readonly { readonly role: Group["role"]; readonly items: readonly (Item | null)[] }[]): readonly Group[] | null {
  const made: Group[] = [];
  for (const { role, items } of groups) {
    const whole = itemsOf(items);
    if (whole === null) {
      return null;
    }
    made.push(Object.freeze({ role, items: whole }));
  }
  return Object.freeze(made);
}

/** What a proposal says it would do: both members of one that contradicts itself (a removal that carries a
 * value). */
function changeOf(proposal: Proposal): readonly (Item | null)[] {
  const whole = isWhole(proposal.pointer);
  const removes: Item = { role: "removes", kind: "word", shown: whole ? "removes-descriptor" : "removes-field" };
  const value = item("value", wholeJson(proposal.value));
  return [
    item("descriptor", wholeText(proposal.descriptor)),
    whole ? { role: "pointer", kind: "word", shown: "whole-descriptor" } : item("pointer", wholeText(proposal.pointer)),
    ...(!proposal.remove ? [value] : proposal.value === null ? [removes] : [removes, value, { role: "contradicts", kind: "word", shown: "contradicts" } as const]),
  ];
}

/** What a proposal is, but what it proposes. */
function proposalItems(proposal: Proposal): readonly (Item | null)[] {
  return [
    { role: "number", kind: "number", shown: proposal.id },
    item("proposer", wholeText(proposal.proposer)),
    item("time", wholeText(proposal.at)),
    item("against", wholeText(proposal.release)),
    { role: "standing", kind: "word", shown: proposal.stale ? "stale" : "current" },
  ];
}

/** The evidence a proposal gives, or that it gives none. */
const evidenceItem = (proposal: Proposal): Item | null => (proposal.evidence === undefined ? { role: "evidence", kind: "word", shown: "no-evidence" } : item("evidence", wholeText(proposal.evidence)));

/** The rejection of an open proposal of a queue, with all it shows, or why it is not offered. Both are the
 * queue seam's own nodes (`readQueue`, `readQueueAt`): the queue names the dataset and the release. */
export function prepareReject(queue: Queue, proposal: Proposal): Prepared | NotOffered<"reject"> {
  const node = linkedOf(proposal);
  if (node === null || !nodesAt(linkedOf(queue), "proposals[]").some((one) => one === node)) {
    return notOffered("node");
  }
  if (proposal.accepted_in_draft) {
    return notOffered("accepted");
  }
  if (SENT.has(proposal)) {
    return notOffered("spent");
  }
  const name = operator.recordedAs();
  if (name === null) {
    return notOffered("locked");
  }
  const groups = groupsOf([
    {
      role: "where",
      items: [item("dataset", wholeText(queue.dataset)), { role: "label", kind: "number", shown: queue.label }, item("manifest", wholeText(queue.release))],
    },
    { role: "proposal", items: proposalItems(proposal) },
    { role: "change", items: changeOf(proposal) },
    { role: "evidence", items: [evidenceItem(proposal)] },
    {
      role: "effect",
      items: [{ role: "effect", kind: "word", shown: "rejection-final" }, { role: "effect", kind: "word", shown: "nothing-changes" }, item("recorded-as", name)],
    },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "reject", proposal: proposal.id }), dataset: queue.dataset, of: proposal, node });
}

/** A session, as every write to it says which it is, with what the answer the write is of says of it besides:
 * whose it is, and the release it was opened from. */
function sessionItems(dataset: ServerText, { session, base, draft, opened_by }: Pick<OpenSession, "session" | "draft"> & { readonly base?: ServerText; readonly opened_by?: ServerText }): readonly (Item | null)[] {
  return [
    item("dataset", wholeText(dataset)),
    { role: "session", kind: "number", shown: session },
    ...(opened_by === undefined ? [] : [item("opened-by", wholeText(opened_by))]),
    ...(base === undefined ? [] : [item("base", wholeText(base))]),
    item("draft", wholeText(draft)),
  ];
}

/** The opening of a session on a dataset, from the dataset's own state (`readDataset`), with all it shows, or
 * why it is not offered (D467): it is of the state's latest published release, which the request names. */
export function prepareOpen(state: State): Prepared | NotOffered<"open"> {
  const node = linkedOf(state);
  if (node === null) {
    return notOffered("node");
  }
  if (SENT.has(state)) {
    return notOffered("spent");
  }
  if (state.session !== null) {
    return notOffered("held-by");
  }
  if (fates.behind(state)) {
    return notOffered("behind");
  }
  const latest = latestOf(node);
  const release = state.labels.find((label) => latest !== null && linkedOf(label) === latest);
  if (release === undefined) {
    return notOffered("no-release");
  }
  const name = operator.recordedAs();
  if (name === null) {
    return notOffered("locked");
  }
  const groups = groupsOf([
    { role: "release", items: [item("dataset", wholeText(state.dataset)), { role: "latest", kind: "number", shown: release.label }, item("manifest", wholeText(release.manifest))] },
    {
      role: "consequence",
      items: [{ role: "effect", kind: "word", shown: "opens" }, { role: "effect", kind: "word", shown: "readers" }, item("recorded-as", name)],
    },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "open" }), dataset: state.dataset, of: state, node });
}

/** The take-over of the open session of a dataset, from the dataset's own state (`readDataset`), with all it
 * shows, or why it is not offered (D465). */
export function prepareTakeOver(state: State): Prepared | NotOffered<"take_over"> {
  const { session } = state;
  const node = linkedOf(session);
  if (session === null || node === null || !nodesAt(linkedOf(state), "session").some((one) => one === node)) {
    return notOffered("node");
  }
  if (SENT.has(session)) {
    return notOffered("spent");
  }
  if (fates.behind(state)) {
    return notOffered("behind");
  }
  const name = operator.recordedAs();
  if (name === null) {
    return notOffered("locked");
  }
  const groups = groupsOf([
    { role: "session", items: sessionItems(state.dataset, session) },
    { role: "consequence", items: [{ role: "effect", kind: "word", shown: "takes-over" }, item("recorded-as", name)] },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "take_over" }), dataset: state.dataset, of: session, node });
}

/** A JSON value of a side of a change. */
const sideJson = (role: SideRole, value: BoxedJson): Item | null => item(role, wholeJson(value));

/** What a member of a descriptor holds in one of the two releases, value and curation entry. */
function sideItems(name: SideName, side: Side | undefined): readonly (Item | null)[] {
  if (side === undefined) {
    return [{ role: `${name}-value`, kind: "word", shown: "not-there" }];
  }
  const { value, entry: curated } = side;
  if (curated === undefined) {
    return [sideJson(`${name}-value`, value), { role: `${name}-status`, kind: "word", shown: "no-entry" }];
  }
  return [
    sideJson(`${name}-value`, value),
    item(`${name}-status`, wholeText(curated.status)),
    item(`${name}-by`, wholeText(curated.by)),
    item(`${name}-time`, wholeText(curated.at)),
    curated.evidence === undefined ? { role: `${name}-evidence`, kind: "word", shown: "no-evidence" } : item(`${name}-evidence`, wholeText(curated.evidence)),
    ...(curated.inferred === undefined ? [] : [sideJson(`${name}-inferred`, curated.inferred.value)]),
  ];
}

/** The tombstone of a member in one of the two releases, where it has one. */
function tombstoneItems(name: SideName, tombstone: Change["tombstone_before"]): readonly (Item | null)[] {
  return tombstone === undefined ? [] : [sideJson(`${name}-tombstone`, tombstone.inferred.value), { role: `${name}-tombstone-version`, kind: "number", shown: tombstone.version }];
}

/** The field a change or an accepted proposal is of, or that it is of the descriptor itself. */
const pointerItem = (pointer: ServerText): Item | null => (isWhole(pointer) ? { role: "pointer", kind: "word", shown: "the-descriptor" } : item("pointer", wholeText(pointer)));

/** What happens to a member, in a word: of what an accept would write where the value stays, whether it
 * replaces a curation entry or gives one where there is none. */
function happenedOf(change: Change, to: SideName): Word | null {
  const happened = wordOf(change.happened, "DraftChange.happened");
  if (happened !== "curation" || to !== "after" || change.after?.entry === undefined) {
    return happened;
  }
  return change.before?.entry === undefined ? "curation-given" : "curation-replaced";
}

/** One change of a draft, all of it, `from` one side `to` the other, or `null` where the server did not send all
 * of it (`too_large`) or a part of it cannot be shown whole. */
function draftChange(change: Change, from: SideName, to: SideName): Item | null {
  const happened = happenedOf(change, to);
  if (change.too_large !== undefined || happened === null) {
    return null;
  }
  return entry([
    item("descriptor", wholeText(change.descriptor)),
    ...(change.kind === undefined ? [] : [item("kind", wholeText(change.kind))]),
    pointerItem(change.pointer),
    { role: "happened", kind: "word", shown: happened },
    // At the descriptor itself the server gives neither side: its members follow, each a change of its own.
    ...(isWhole(change.pointer) && change.before === undefined && change.after === undefined ? [] : [...sideItems(from, change.before), ...sideItems(to, change.after)]),
    ...tombstoneItems(from, change.tombstone_before),
    ...tombstoneItems(to, change.tombstone_after),
  ]);
}

/** The tables a flag of a listing names, or that there is none; `null` in it where the server did not send the
 * flag. */
function tableItems(role: "cells" | "statistics", tables: readonly ServerText[] | undefined): readonly (Item | null)[] {
  if (tables === undefined) {
    return [null];
  }
  return tables.length === 0 ? [{ role, kind: "word", shown: "none" }] : tables.map((table) => item(role, wholeText(table)));
}

/** The entries of a list, or that it has none. */
const listed = (entries: readonly (Item | null)[]): readonly (Item | null)[] => (entries.length === 0 ? [{ role: "entry", kind: "word", shown: "none" }] : entries);

/** The discard of the session this page holds, from a listing of all its draft changes (`readChanges`), with
 * all it shows, or why it is not offered (D465). */
export function prepareDiscard(listing: Listing): Prepared | NotOffered<"discard"> {
  const node = linkedOf(listing);
  if (node === null) {
    return notOffered("node");
  }
  if (SENT.has(listing)) {
    return notOffered("spent");
  }
  const name = operator.recordedAs();
  if (name === null) {
    return notOffered("locked");
  }
  if (!fates.held(listing)) {
    return notOffered("not-held");
  }
  if (fates.behind(listing)) {
    return notOffered("behind");
  }
  if (listing.next !== undefined) {
    return notOffered("more");
  }
  const { changes, accepted } = listing;
  if (!listsAll(listing) || changes.length + accepted.length > CHANGES_MAX) {
    return notOffered("not-whole");
  }
  const groups = groupsOf([
    { role: "session", items: sessionItems(listing.dataset, listing) },
    { role: "changes", items: listed(changes.map((change) => draftChange(change, "base", "draft"))) },
    {
      role: "flags",
      items: [
        ...tableItems("cells", listing.cells),
        ...tableItems("statistics", listing.statistics),
        { role: "report", kind: "word", shown: listing.report ? "differs" : "same" },
        { role: "other", kind: "word", shown: listing.other ? "differs" : "same" },
      ],
    },
    {
      role: "accepted",
      items: listed(accepted.map((one) => entry([{ role: "number", kind: "number", shown: one.id }, item("descriptor", wholeText(one.descriptor)), pointerItem(one.pointer)]))),
    },
    { role: "consequence", items: [{ role: "effect", kind: "word", shown: "ends" }, item("recorded-as", name)] },
  ]);
  const taken: Taken = { values: 0, points: 0 };
  return groups?.every(({ items }) => within(items, taken)) !== true ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "discard" }), dataset: listing.dataset, of: listing, node });
}

/** The tables of a list, after the word that says what an accept makes of them, or the word that there is
 * none. */
const tablesOf = (tables: readonly ServerText[], some: Word, none: Word): readonly (Item | null)[] => [
  { role: "effect", kind: "word", shown: tables.length === 0 ? none : some },
  ...tables.map((table) => item("table", wholeText(table))),
];

/** What a write changes of what is hidden (D468), `before` and `after` being the two sides that `sides` says, and
 * `serves` who is served by which: what may show more first, then what shows less, then the settings that stay. A
 * count that moves is among the first, whichever way it goes: a higher one pools the small counts otherwise, so
 * what a lower one hides may be shown. An id is named with what D468 says of its member and no more, and only where
 * no setting moves and nothing is named is it said that nothing named could show what is hidden. The part is of any
 * answer that has a `disclosure`. */
function hidingItems({ min_cell_count: count, allow_row_ids: rows, withheld, identifiers, memberships, counting }: Hiding, { sides, serves }: Readonly<Record<"sides" | "serves", HidingWord>>): readonly (Item | null)[] {
  const moved = movedOf(count);
  if (moved === null) {
    return [null];
  }
  const say = (shown: HidingWord): Item => ({ role: "effect", kind: "word", shown });
  const smallest = (role: "count-before" | "count-after", shown: ServerNumber | null): Item => (shown === null ? { role, kind: "word", shown: "none" } : { role, kind: "number", shown });
  const counts = [smallest("count-before", count.before), smallest("count-after", count.after)];
  const allowed = (["before", "after"] as const).map((side): Item => ({ role: `row-ids-${side}`, kind: "word", shown: rows[side] ? "allowed" : "not-allowed" }));
  const named = (word: HidingWord, role: "table" | "column" | "relationship" | "descriptor", ids: readonly ServerText[]): readonly (Item | null)[] => (ids.length === 0 ? [] : [say(word), ...ids.map((id) => item(role, wholeText(id)))]);
  const more = [
    ...(moved === "same" || moved === "none" ? [] : [say(`count-${moved}`), ...counts]),
    ...(rows.after && !rows.before ? [say("row-ids-on"), ...allowed] : []),
    ...named("withheld-off", "table", withheld.off),
    ...named("identifiers-off", "column", identifiers.off),
    ...named("memberships-off", "relationship", memberships.off),
    ...named("counted-otherwise", "descriptor", counting),
  ];
  const less = [
    ...(rows.before && !rows.after ? [say("row-ids-off"), ...allowed] : []),
    ...named("withheld-on", "table", withheld.on),
    ...named("identifiers-on", "column", identifiers.on),
    ...named("memberships-on", "relationship", memberships.on),
  ];
  const stays = [...(moved === "same" || moved === "none" ? counts : []), ...(rows.before === rows.after ? allowed : [])];
  if (more.length + less.length === 0) {
    return [say(sides), say("hides-same"), ...stays];
  }
  return [say(sides), ...more, ...less, ...(moved === "none" ? [say("count-none")] : []), ...stays, say(serves)];
}

/** How many ids what a write changes of what is hidden names: entries of its confirmation. */
const hidingEntries = ({ withheld, identifiers, memberships, counting }: Hiding): number => [withheld, identifiers, memberships].reduce((sum, { on, off }) => sum + on.length + off.length, counting.length);

/** Whether an accept would write a curation entry that says `asserted` at a change. */
function asserts(change: Change): boolean {
  const entry = change.after?.entry;
  return entry !== undefined && wordOf(change.happened, "DraftChange.happened") !== "tombstone" && wordOf(entry.status, "DraftEntry.status") === "asserted";
}

/** What an accept would change of the draft: the removals first, and said, since what goes is what a list of
 * what comes hides (D467); or that the draft holds all of it already. */
function acceptingItems(changes: readonly Change[]): readonly (Item | null)[] {
  if (changes.length === 0) {
    return [{ role: "effect", kind: "word", shown: "holds-it" }];
  }
  const removed = changes.filter((change) => wordOf(change.happened, "DraftChange.happened") === "removed");
  const others = changes.filter((change) => !removed.includes(change));
  const shown = [...removed, ...others].map((change) => draftChange(change, "now", "after"));
  return removed.length === 0 ? shown : [{ role: "effect", kind: "word", shown: "removes-some" }, ...shown];
}

/** The accept of a proposal into the session this page holds, from what it would change (`readPreview`), with
 * all it shows, or why it is not offered (D467). */
export function prepareAccept(preview: Preview): Prepared | NotOffered<"accept"> {
  const node = linkedOf(preview);
  const { proposal, changes, rebuilds, statistics, disclosure, no_longer_accepted: reopened, accepted_again: heldAgain } = preview;
  if (node === null || !nodesAt(node, "proposal").some((one) => one === linkedOf(proposal))) {
    return notOffered("node");
  }
  if (proposal.accepted_in_draft) {
    return notOffered("accepted");
  }
  if (SENT.has(preview)) {
    return notOffered("spent");
  }
  const name = operator.recordedAs();
  if (name === null) {
    return notOffered("locked");
  }
  if (!fates.held(preview)) {
    return notOffered("not-held");
  }
  if (fates.behind(preview)) {
    return notOffered("behind");
  }
  if (changes.length + rebuilds.length + statistics.length + reopened.length + heldAgain.length + hidingEntries(disclosure) > CHANGES_MAX) {
    return notOffered("not-whole");
  }
  const groups = groupsOf([
    { role: "session", items: sessionItems(preview.dataset, { session: preview.session, draft: preview.draft }) },
    { role: "proposal", items: proposalItems(proposal) },
    { role: "change", items: changeOf(proposal) },
    { role: "evidence", items: [evidenceItem(proposal), { role: "effect", kind: "word", shown: "evidence-not-written" }] },
    { role: "accepting", items: acceptingItems(changes) },
    {
      role: "tables",
      items: [
        ...tablesOf(rebuilds, "rebuilds", "no-rebuilds"),
        ...tablesOf(statistics, "counts-again", "no-counts"),
        { role: "effect", kind: "word", shown: preview.report_may_change ? "report-may" : "report-same" },
        { role: "effect", kind: "word", shown: preview.other_may_change ? "other-may" : "other-same" },
      ],
    },
    { role: "disclosure", items: hidingItems(disclosure, { sides: "accept-sides", serves: "accept-serves" }) },
    {
      role: "others",
      items: [
        { role: "effect", kind: "word", shown: reopened.length + heldAgain.length === 0 ? "others-stay" : "others-change" },
        ...reopened.map((id) => ({ role: "reopened", kind: "number", shown: id }) as const),
        ...heldAgain.map((id) => ({ role: "held-again", kind: "number", shown: id }) as const),
      ],
    },
    { role: "names", items: [item("state", wholeText(preview.state)), item("content", wholeText(preview.content)), item("edits-content", wholeText(preview.edits_content))] },
    {
      role: "consequence",
      items: [
        { role: "effect", kind: "word", shown: changes.length === 0 ? "accepts-nothing" : "accepts" },
        { role: "effect", kind: "word", shown: "readers" },
        ...(changes.some(asserts) ? [{ role: "effect", kind: "word", shown: "asserts" } as const] : []),
        { role: "effect", kind: "word", shown: "may-refuse" },
        item("recorded-as", name),
      ],
    },
  ]);
  const taken: Taken = { values: 0, points: 0 };
  return groups?.every(({ items }) => within(items, taken)) !== true ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "accept", proposal: proposal.id }), dataset: preview.dataset, of: preview, node });
}

// ---------------------------------------------------------------------------------------------
// What became of the writes.

/** How long without an answer a write is said to be `slow`: as long as a read waits (`load.ts`). */
export const SLOW_MS = 45_000;

/** What became of a write (module docstring). */
export type FateState =
  | { readonly kind: "out"; readonly slow: boolean }
  | { readonly kind: "done" }
  | { readonly kind: "refused"; readonly status: number; readonly refusals: BoxedRefusals; readonly retryAfter: number | null; readonly gone: boolean }
  | { readonly kind: "not-made" }
  | { readonly kind: "unknown" };

/** A write this tab sent, while the page is unlocked: what it was, and what became of it. */
export type Fate = About & {
  readonly id: number;
  readonly dataset: ServerText;
  readonly state: FateState;
};

/** A write sent before a lock: its operation and its state in one word, and nothing the server gave.
 * `gone`: refused, since what was shown was not so any more; `interrupted`: it was out at the lock, and
 * nothing is known of it; `unsent`: the lock came first. */
export interface PastFate {
  readonly id: number;
  readonly operation: WriteOperation;
  readonly state: "done" | "refused" | "gone" | "not-made" | "unknown" | "interrupted" | "unsent";
}

/** What became of the writes, as the screens read it. `behind`: whether an answer was asked for before the end
 * of a write to its dataset, or one is out, so that it may show what is so no longer; `held`: whether this page
 * holds the session an answer shows, at the draft it shows (both the client's own, D465). */
export interface Fates {
  readonly subscribe: (listener: () => void) => () => void;
  readonly live: () => readonly Fate[];
  readonly past: () => readonly PastFate[];
  readonly behind: (answer: Queue | State | Listing | Preview) => boolean;
  readonly held: (shown: OpenSession | Listing | Preview) => boolean;
  readonly dismiss: (id: number) => void;
}

const NONE: readonly never[] = Object.freeze([]);

let live: readonly Fate[] = NONE;
let past: readonly PastFate[] = NONE;
let ids = 0;

/** The write that is out: its fate's id, until its own end. */
let out: number | null = null;

const listeners = new Set<() => void>();

function tell(): void {
  for (const listener of [...listeners]) {
    listener();
  }
}

/** The states of which nothing is known: every fate in one is kept until a person dismisses it. */
const UNKNOWN: readonly string[] = ["unknown", "interrupted"];

/** The fates that stay once a write has ended or the page has locked, so that none is out, in the order their
 * writes were sent: each of which nothing is known, and the latest of the others. */
function kept<One>(all: readonly One[], stateOf: (one: One) => string): readonly One[] {
  const others = all.filter((one) => !UNKNOWN.includes(stateOf(one)));
  return Object.freeze(all.filter((one) => !others.includes(one) || one === others.at(-1)));
}

/** A fate's word once the page is locked. */
function pastOf(state: FateState): PastFate["state"] {
  if (state.kind === "out") {
    return "interrupted";
  }
  return state.kind === "refused" && state.gone ? "gone" : state.kind;
}

/** What is left at a lock: of the fates a word and a state, and of every box this module held, nothing. */
function atLock(): void {
  if (!operator.view().locked || live.length === 0) {
    return;
  }
  past = kept([...past, ...live.map(({ id, operation, state }) => Object.freeze({ id, operation, state: pastOf(state) }))], (one) => one.state);
  live = NONE;
  tell();
}

operator.subscribe(atLock);

/** A write goes out: its fate, which `sendPrepared` tells once the client has the write. */
function begin({ about, dataset }: Writing): Fate {
  ids += 1;
  const fate: Fate = Object.freeze({ ...about, id: ids, dataset, state: Object.freeze({ kind: "out", slow: false }) });
  out = fate.id;
  live = Object.freeze([...live, fate]);
  return fate;
}

/** A fate's new state, where it still stands. */
function state(id: number, next: FateState): void {
  live = Object.freeze(live.map((fate) => (fate.id === id ? Object.freeze({ ...fate, state: Object.freeze(next) }) : fate)));
}

/** A write's own end: what became of it, before or after a lock; `null`, nothing was sent. */
function end(fate: Fate, next: FateState | null): void {
  out = null;
  const { id } = fate;
  if (live.some((one) => one.id === id)) {
    if (next === null) {
      live = Object.freeze(live.filter((one) => one.id !== id));
    } else {
      state(id, next);
      live = kept(live, (one) => one.state.kind);
    }
  } else {
    // Locked while it was out. An answer that came in time says more than the lock did.
    past = Object.freeze(past.map((one) => (one.id === id && next?.kind !== "unknown" ? Object.freeze({ ...one, state: next === null ? "unsent" : pastOf(next) }) : one)));
    past = kept(past, (one) => one.state);
  }
  tell();
}

export const fates: Fates = Object.freeze({
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  },
  live: () => live,
  past: () => past,
  behind: (answer: Queue | State | Listing | Preview) => operator.behind(linkedOf(answer)),
  held: (shown: OpenSession | Listing | Preview) => operator.held(linkedOf(shown)),
  dismiss(id: number) {
    if (id === out) {
      return;
    }
    live = Object.freeze(live.filter((fate) => fate.id !== id));
    past = Object.freeze(past.filter((fate) => fate.id !== id));
    tell();
  },
});

// ---------------------------------------------------------------------------------------------
// Sending.

/** Whether a write was sent, or why not: another is still out (`busy`), it was sent already (`spent`), the
 * page is locked, or the client refused its node (`refused`). What became of a sent one is its fate's. */
export type Sending = { readonly kind: "sent" } | { readonly kind: "unsent"; readonly why: "busy" | "spent" | "locked" | "refused" };

const unsent = (why: Extract<Sending, { readonly kind: "unsent" }>["why"]): Sending => Object.freeze({ kind: "unsent", why });

/** The refusals of each write that say that what it was of, as it was shown, is not so any more: no such
 * proposal open; the session, its draft or its changes, what the proposal proposes or the latest release no
 * longer the ones shown, or no session open. */
const GONE = {
  reject: ["UNKNOWN_PROPOSAL"],
  open: ["CONFLICT"],
  accept: ["CONFLICT", "NO_SESSION", "UNKNOWN_PROPOSAL"],
  take_over: ["CONFLICT", "NO_SESSION"],
  discard: ["CONFLICT", "NO_SESSION"],
} as const satisfies Readonly<Record<WriteOperation, readonly string[]>>;

/** What the client's outcome makes of a write's fate; `null`, nothing was sent. */
function fateOf(operation: WriteOperation, outcome: WriteOutcome): FateState | null {
  if (outcome.kind === "unsent") {
    return null;
  }
  if (outcome.kind !== "refused") {
    return { kind: outcome.kind };
  }
  const gone: readonly (string | null)[] = GONE[operation];
  return { ...outcome, gone: outcome.refusals.some((refusal) => gone.includes(kindOf(refusal.code, "RefusalCode"))) };
}

/** The client's own flow of each write, given the node the write is of. */
function flow({ about, node }: Writing): Promise<WriteOutcome> {
  switch (about.operation) {
    case "reject":
      return operator.rejectProposal(node);
    case "open":
      return operator.open(node);
    case "accept":
      return operator.acceptProposal(node);
    case "take_over":
      return operator.takeOver(node);
    case "discard":
      return operator.discard(node);
  }
}

/** Send a write that was prepared, once: `Sure.tsx`'s alone. It ends with the write's own end, and its fate
 * is told from the moment it goes out. */
export async function sendPrepared(given: Prepared): Promise<Sending> {
  const request = requestOf(given);
  if (out !== null) {
    return unsent("busy");
  }
  if (operator.view().locked) {
    return unsent("locked");
  }
  if (SENT.has(request.of)) {
    return unsent("spent");
  }
  SENT.add(request.of);
  const fate = begin(request);
  const slow = setTimeout(() => {
    state(fate.id, { kind: "out", slow: true });
    tell();
  }, SLOW_MS);
  let outcome: WriteOutcome;
  try {
    const sending = flow(request);
    // Told once the client has it, so that who asks then whether an answer is behind is told that it is.
    tell();
    outcome = await sending;
  } catch {
    // The client gives an outcome and never throws; if it did, the write may have gone out.
    outcome = { kind: "unknown" };
  }
  clearTimeout(slow);
  end(fate, fateOf(request.about.operation, outcome));
  return outcome.kind === "unsent" ? unsent(outcome.why === "locked" || outcome.why === "spent" ? outcome.why : "refused") : Object.freeze({ kind: "sent" });
}
