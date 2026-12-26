/**
 * The operator screens' write seam (D464), beside `reads.ts`: what a write would do, made to be shown whole
 * before it is sent (`prepareReject`), the one way to send it (`sendPrepared`), and what became of every
 * write this tab sent (`fates`). Its importers are named: the module that offers a write
 * (`src/operator/Reject.tsx`), the one that confirms it (`Sure.tsx`) and the two that tell its fate
 * (`Fate.tsx`, `LockedFate.tsx`), each of its own names alone (a lint row, the import-graph test). It gives
 * no client, no raw part of an answer and no number's or text's own characters.
 *
 * **What a write shows.** A `Prepared` holds, in private fields, its request and its `groups`: every part of
 * what the write would do, the text and the values each a `Whole` (`text.tsx`), so that nothing of it is
 * cut. It is made here alone, from the nodes the queue's walk made: a queue and a proposal of it
 * (`linkedOf`: a copy of either, or a proposal of another answer, is `node`). Where a part cannot be shown
 * whole there is no `Prepared` but `not-offered`, with why. What this holds, exactly: no write is sent but
 * one whose groups were given to the component that can send it; `tests/unit/sure.test.tsx` holds that
 * component to show every item of every group before its button.
 *
 * **Sending.** One write at a time in the tab (`busy`, until the write's own end), a `Prepared` once and a
 * proposal once from one reading of the queue (`spent`; the client holds it too, by its era), and never
 * again by itself, but for D423's one resend after `CSRF_REQUIRED`.
 *
 * **What became of it** (`FateState`):
 * - `out`: sent, no answer yet; `slow` once 45 seconds have passed;
 * - `done`: the write's own status (`OPERATOR_WRITES`) with a body the walk reads, each of whose members that
 *   names the write (a rejection's `dataset` and `proposal`) is what was shown and sent;
 * - `refused`: a 4xx with refusals the walk reads: the server's own no; `gone` where one says that it holds
 *   no such proposal open;
 * - `not-made`: refused before anything ran, for its CSRF token (its own 401 and too many refused tokens
 *   lock the page, and are told after the lock);
 * - `unknown`: anything else. It may have been made: nothing says it was not.
 *
 * **Where that is kept.** In this module, not in a component, so that no navigation, new reading or lock
 * loses one. While the page is unlocked a fate holds the dataset's id and the proposal's number as the
 * server gave them (`fates.live`); at a lock both go (R97), with every other box, and what stays is the
 * operation's word and its state (`fates.past`), which outlives failed unlocks. A person dismisses a fate,
 * never one that is `out`; the store keeps every one of which nothing is known, and of the others the
 * latest. All of it ends with the document. Dismissing one changes no rule of sending.
 */
import type { ServerNumber, ServerText } from "./box";
import type { WriteOutcome } from "./curator";
import type { operations } from "./generated/openapi";
import { OPERATOR_SHAPES, OPERATOR_WRITES } from "./generated/operator-shapes";
import type { JsonOut } from "./json";
import { linkedOf } from "./link";
import { operator } from "./operator";
import { nodesAt, sameId } from "./provenance";
import type { ReadAnswer } from "./reads";
import { isWhole, kindOf, sameText, type Whole, wholeJson, wholeText } from "./text";
import { type Boxed, type BoxedRefusals, refusalsOf, walkWith } from "./typed";

/** A write a screen can send, by its operation in the document. */
export type WriteOperation = keyof typeof OPERATOR_WRITES;

type Queue = ReadAnswer<"queue">;
type Proposal = Queue["proposals"][number];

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
  | "nothing-changes";

/** One thing to be shown: a text or a value whole, a number of the server's, or a fixed word. */
export type Item =
  | {
      readonly role: "dataset" | "manifest" | "proposer" | "time" | "against" | "descriptor" | "pointer" | "value" | "evidence" | "recorded-as";
      readonly kind: "whole";
      readonly shown: Whole;
    }
  | { readonly role: "label" | "number"; readonly kind: "number"; readonly shown: ServerNumber }
  | { readonly role: "standing" | "pointer" | "removes" | "contradicts" | "evidence" | "effect"; readonly kind: "word"; readonly shown: Word };

/** The items of one part of a write, in the order they are read. */
export interface Group {
  readonly role: "where" | "proposal" | "change" | "evidence" | "effect";
  readonly items: readonly Item[];
}

/** What a `Prepared` sends, and what its fate says of it. */
interface Writing {
  readonly operation: WriteOperation;
  readonly queue: Queue;
  readonly proposal: Proposal;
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
    return this.#request.operation;
  }

  /** The dataset and the proposal it is of, for the confirmation's heading: the request's own, whatever is on
   * the page beside it. */
  get dataset(): ServerText {
    return this.#request.queue.dataset;
  }

  get proposal(): ServerNumber {
    return this.#request.proposal.id;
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

/** Why a write is not offered: a part of it cannot be shown whole (`not-whole`); the proposal is accepted
 * in the open draft, where the server refuses to reject it (`accepted`); a rejection was sent from this
 * reading of the queue already (`spent`); the page holds no operator's name to record (`locked`); or the
 * proposal is not one of the queue it was given with, or not one the walk made (`node`). */
export type NotOffered = { readonly kind: "not-offered"; readonly why: "not-whole" | "accepted" | "spent" | "locked" | "node" };

const notOffered = (why: NotOffered["why"]): NotOffered => Object.freeze({ kind: "not-offered", why });

/** The proposals a rejection was sent for, by their boxed nodes. */
const SENT = new WeakSet();

/** An item of a text or a value to be shown whole, or `null` where it cannot be. */
function item(role: Extract<Item, { readonly kind: "whole" }>["role"], shown: Whole | null): Item | null {
  return shown === null ? null : { role, kind: "whole", shown };
}

/** The groups, each frozen, or `null` where an item of one cannot be shown whole. */
function groupsOf(groups: readonly { readonly role: Group["role"]; readonly items: readonly (Item | null)[] }[]): readonly Group[] | null {
  const made: Group[] = [];
  for (const { role, items } of groups) {
    const whole = items.filter((one) => one !== null);
    if (whole.length !== items.length) {
      return null;
    }
    made.push(Object.freeze({ role, items: Object.freeze(whole.map((one) => Object.freeze(one))) }));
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

/** The rejection of an open proposal of a queue, with all it shows, or why it is not offered. Both are the
 * queue seam's own nodes (`readQueue`, `readQueueAt`): the queue names the dataset and the release. */
export function prepareReject(queue: Queue, proposal: Proposal): Prepared | NotOffered {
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
    {
      role: "proposal",
      items: [
        { role: "number", kind: "number", shown: proposal.id },
        item("proposer", wholeText(proposal.proposer)),
        item("time", wholeText(proposal.at)),
        item("against", wholeText(proposal.release)),
        { role: "standing", kind: "word", shown: proposal.stale ? "stale" : "current" },
      ],
    },
    { role: "change", items: changeOf(proposal) },
    {
      role: "evidence",
      items: [proposal.evidence === undefined ? { role: "evidence", kind: "word", shown: "no-evidence" } : item("evidence", wholeText(proposal.evidence))],
    },
    {
      role: "effect",
      items: [{ role: "effect", kind: "word", shown: "rejection-final" }, { role: "effect", kind: "word", shown: "nothing-changes" }, item("recorded-as", name)],
    },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { operation: "reject", queue, proposal, node });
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
export interface Fate {
  readonly id: number;
  readonly operation: WriteOperation;
  readonly dataset: ServerText;
  readonly proposal: ServerNumber;
  readonly state: FateState;
}

/** A write sent before a lock: its operation and its state in one word, and nothing the server gave.
 * `gone`: refused, since the server held no such proposal open; `interrupted`: it was out at the lock, and
 * nothing is known of it; `unsent`: the lock came first. */
export interface PastFate {
  readonly id: number;
  readonly operation: WriteOperation;
  readonly state: "done" | "refused" | "gone" | "not-made" | "unknown" | "interrupted" | "unsent";
}

/** What became of the writes, as the screens read it. `behind`: whether a queue was read before the end of
 * a write to its dataset, or one is out, so that it may list what is open no longer. */
export interface Fates {
  readonly subscribe: (listener: () => void) => () => void;
  readonly live: () => readonly Fate[];
  readonly past: () => readonly PastFate[];
  readonly behind: (queue: Queue) => boolean;
  readonly dismiss: (id: number) => void;
}

const NONE: readonly never[] = Object.freeze([]);

let live: readonly Fate[] = NONE;
let past: readonly PastFate[] = NONE;
let ids = 0;

/** The write that is out: its fate's id, until its own end. */
let out: number | null = null;

/** The turns of the store: one more at each start and end of a write. A queue's is the one it was first
 * shown at, and an end's the one it came at, by dataset; none is kept past a lock. */
let turn = 0;
let first = new WeakMap<object, number>();
let ends: readonly { readonly dataset: ServerText; readonly turn: number }[] = NONE;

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

/** What is left at a lock: of the fates a word and a state, and of every box this module held, nothing,
 * whether or not a fate still stands (a person can dismiss one whose end is kept). */
function atLock(): void {
  if (!operator.view().locked) {
    return;
  }
  first = new WeakMap();
  ends = NONE;
  if (live.length === 0) {
    return;
  }
  past = kept([...past, ...live.map(({ id, operation, state }) => Object.freeze({ id, operation, state: pastOf(state) }))], (one) => one.state);
  live = NONE;
  tell();
}

operator.subscribe(atLock);

/** A write goes out: its fate. */
function begin({ operation, queue, proposal }: Writing): Fate {
  ids += 1;
  turn += 1;
  const fate: Fate = Object.freeze({ id: ids, operation, dataset: queue.dataset, proposal: proposal.id, state: Object.freeze({ kind: "out", slow: false }) });
  out = fate.id;
  live = Object.freeze([...live, fate]);
  tell();
  return fate;
}

/** A fate's new state, where it still stands. */
function state(id: number, next: FateState): void {
  live = Object.freeze(live.map((fate) => (fate.id === id ? Object.freeze({ ...fate, state: Object.freeze(next) }) : fate)));
}

/** A write's own end: what became of it, before or after a lock; `null`, nothing was sent. */
function end(fate: Fate, next: FateState | null): void {
  out = null;
  turn += 1;
  const { id, dataset } = fate;
  if (live.some((one) => one.id === id)) {
    if (next === null) {
      live = Object.freeze(live.filter((one) => one.id !== id));
    } else {
      state(id, next);
      live = kept(live, (one) => one.state.kind);
      if (next.kind !== "not-made") {
        ends = Object.freeze([...ends.filter((one) => !sameText(one.dataset, dataset)), Object.freeze({ dataset, turn })]);
      }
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
  behind(queue: Queue) {
    const seen = first.get(queue) ?? turn;
    first.set(queue, seen);
    return (
      live.some((fate) => fate.state.kind === "out" && sameText(fate.dataset, queue.dataset)) ||
      ends.some((one) => one.turn > seen && sameText(one.dataset, queue.dataset))
    );
  },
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

type Rejected = Boxed<operations["reject"]["responses"][200]["content"]["application/json"]>;

/** The seam's one unchecked step (as `reads.ts`'s `isRead`): a body the walk read as the write's component. */
function isRejected(value: unknown): value is Rejected {
  return typeof value === "object" && value !== null;
}

/** Whether an answer says that this write was done: its own status, and a body the walk reads whose every
 * member that names a write names this one, as it was shown and sent. */
function says({ operation, queue, proposal }: Writing, status: number, body: JsonOut): boolean {
  const own = OPERATOR_WRITES[operation];
  if (status !== own.status) {
    return false;
  }
  const found = walkWith({ shapes: OPERATOR_SHAPES }, own.component, body);
  return found.ok && isRejected(found.value) && sameText(found.value.dataset, queue.dataset) && sameId(found.value.proposal, proposal.id);
}

/** What the client's outcome makes of a write's fate; `null`, nothing was sent. */
function fateOf(request: Writing, outcome: WriteOutcome): FateState | null {
  switch (outcome.kind) {
    case "answered":
      return says(request, outcome.status, outcome.body) ? { kind: "done" } : { kind: "unknown" };
    case "refused": {
      const refusals = refusalsOf(outcome.status, outcome.body);
      if (refusals === null) {
        return { kind: "unknown" };
      }
      const gone = refusals.some((refusal) => kindOf(refusal.code, "RefusalCode") === "UNKNOWN_PROPOSAL");
      return { kind: "refused", status: outcome.status, refusals, retryAfter: outcome.retryAfter, gone };
    }
    case "unknown":
      return { kind: "unknown" };
    case "not-made":
      return { kind: "not-made" };
    case "unsent":
      return null;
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
  if (SENT.has(request.proposal)) {
    return unsent("spent");
  }
  SENT.add(request.proposal);
  const fate = begin(request);
  const slow = setTimeout(() => {
    state(fate.id, { kind: "out", slow: true });
    tell();
  }, SLOW_MS);
  let outcome: WriteOutcome;
  try {
    outcome = await operator.rejectProposal(request.node);
  } catch {
    // The client gives an outcome and never throws; if it did, the write may have gone out.
    outcome = { kind: "unknown" };
  }
  clearTimeout(slow);
  end(fate, fateOf(request, outcome));
  return outcome.kind === "unsent" ? unsent(outcome.why === "locked" || outcome.why === "spent" ? outcome.why : "refused") : Object.freeze({ kind: "sent" });
}
