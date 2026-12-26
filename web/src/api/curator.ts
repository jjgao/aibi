/**
 * The operator's client (D423): the curator token, the operator's name, the CSRF token and the
 * session handles, held in this module's closures and sent by `client.ts`'s `send` alone, to this
 * origin's `/operator/` alone. `createCurator` makes one; `operator.ts` makes the page's one and
 * installs its listeners (this module has no side effect, so that the tests make as many as they
 * need).
 *
 * **What it holds, and where.** The token, the CSRF token and each dataset's session handle live
 * in a closure of `createCurator`, never in storage, a URL, the history, the DOM, a log or an
 * error's message: nothing this module returns holds one (an answer to `open` is given without its
 * `handle`; the CSRF answer is not given at all). **Locked, the client holds no secret:** a lock
 * (idle, a refused token, too many refused tokens, the page hidden or restored) and the forget
 * action drop the token, the CSRF token and every handle alike. A session that was open stays
 * open on the server: its handle is gone with the lock, and `takeOver` takes it over again from
 * a fresh dataset state (D425), as the CLI can.
 *
 * **The epoch.** Each lock, forget and unlock starts an epoch: it aborts every request in flight
 * (one `AbortController` an epoch) and an answer that comes back in a later epoch than its
 * request's is dropped, unread for any decision (a late `open` never refills the handles), as an
 * unknown outcome (`stale`). Every write an answer makes to the closure (the CSRF token, the
 * unlocked state, a handle, a draft, a dropped handle) is made by a `commit` that runs in the same
 * step as the epoch check, with no `await` between them, so that no lock, forget or 401 can come
 * between the check and the write: locked, the client holds nothing, whatever the timing.
 *
 * **The idle lock.** Before every request, and on `visibilitychange`, `pageshow`, each trusted
 * input event and a timer, the client compares the wall clock (`Date.now`) and the monotonic
 * clock (`performance.now`) with the last activity: ten minutes or more on either, or a wall
 * clock earlier than the last activity, locks (a suspended laptop's timers do not run and its
 * monotonic clock may not advance; its wall clock does). Activity is a trusted input event alone
 * (`isTrusted`: a key, a pointer, a wheel, a touch), never a request or a timer, and an event that
 * comes once the limit is past locks rather than counting. `pagehide` locks; a `pageshow` that
 * restores the page from the back/forward cache (`persisted`) locks too.
 *
 * **The answers.** A `401` locks (`token`), its body unread; a `429` whose refusal names the limit
 * `token_failures` locks (`failures`), and one naming another limit does not; `CSRF_REQUIRED`
 * fetches the CSRF token again and sends the request once more, once, and no other refusal is
 * ever sent again; a `CONFLICT` or `NO_SESSION` answer to a change, publish or discard drops that
 * dataset's handle (a stale handle and a stale `expected` are both `CONFLICT`, which only the
 * message tells apart). Every decision reads the status, a refusal's `code` or its `limit.name`,
 * never its message. A request whose outcome is unknown (`client.ts`'s `Unknown`, or `stale`) is
 * never sent again by the client.
 *
 * **The requests.** Typed per operation, and none takes a number from its caller (D423, D425):
 * `change` takes the three edits that carry no number (`remove`, `confirm`, `remove_descriptor`),
 * checked again at run time, member by member, and rebuilt; `withdraw` takes a release's manifest,
 * never its label. Upload and erase are not wired.
 *
 * **The four that send an id back, by provenance (D425).** `takeOver`, `rejectProposal`,
 * `acceptProposal` and `queueAt` each take one decoded node, the one the id lives in (a dataset
 * state's `session`, a queue's `proposals[]` element, a dataset state's `labels[]` element), and
 * nothing else: no dataset, no handle, no number. Each reads the node's `Origin` (`origin.ts`,
 * stamped by `send` as the answer was decoded) and refuses, sending nothing, a node without one
 * (`node`: a copy, a literal, a node `exchange` decoded), one of another operation or path
 * (`origin`), or one of an earlier era (`stale`: decoded before a lock, a forget or an unlock, or
 * by another client); then reads the id from the member its feed names (`member`: no box there),
 * through the grammar (`id`: `ids.ts`'s `requestId`, the one maker of a `RequestId`): all of that
 * is `provenance.ts`'s `idAt`, **the one function that reads a box's text**, which this module
 * imports and calls alone, with the name of the flow's position (`"path:proposal"`), never a feed
 * (it imports no `textOf`, `requestId` or `originOf`: the lint refuses it, so that no member of this closure, whatever is added, reads a box's digits). The route and the
 * body are built here, under the dataset the node's origin names. The take-over's
 * `expected` is the node's own `draft`; the accept's handle and `expected` are the closure's, as a
 * change's; the take-over's handle goes to the closure through the same `commit` as an open's, and
 * never to the caller. A take-over or an accept whose outcome is unknown is never sent again.
 *
 * **What a write a screen sends answers (D464).** `rejectProposal` gives a `WriteOutcome`, whose words say
 * what is known of the write itself and never of the client alone: `answered`, `refused`, `unknown`,
 * `not-made`, `unsent` (`settledWrite`). It sends a proposal's node once at most in an era (`spent`): one
 * more attempt needs a node of a later read. The other writes keep `Outcome`, and no screen reaches them
 * until the PR that shows what they do gives them this one (D464's split of M5.5-act): `takeOver` and
 * `discard` with M5.5-act-b2, `open` and `acceptProposal` with -b3, `change` with -b4, `publish` and
 * `withdraw` with M5.5-act-c (`tests/gates/operator-seam.test.ts` holds the list).
 *
 * **The operator's name** is held as it was typed too, to be shown before a write that records it
 * (`recordedAs`): a `Whole`, made by `text.tsx`'s `wholeName`, dropped at a lock with the token.
 */
import { isServerNumber } from "./box";
import { type BodyArgument, CSRF_FORM, type Credentials, send, type Sent, TOKEN_FORM, type Unknown } from "./client";
import type { components } from "./generated/openapi";
import * as routes from "./generated/routes";
import type { JsonOut } from "./json";
import { idAt } from "./provenance";
import type { OperationId, Route } from "./route";
import { type Whole, wholeName } from "./text";

type Schemas = components["schemas"];

/** How long without a trusted input event locks the client: ten minutes, a client rule (D412,
 * D423; the server has no idle timeout). */
export const IDLE_LIMIT_MS = 10 * 60 * 1000;

/** How often the timer looks at the clocks while the client is unlocked: so that the lock shows
 * without a request (the check before every request is what holds the rule). */
export const IDLE_CHECK_MS = 15 * 1000;

/** The longest operator name, in code points (§5.1, D262). */
export const NAME_LIMIT = 200;

/** The most edits a change carries (the server's `MAX_CHANGE_EDITS`). */
export const EDIT_LIMIT = 256;

/** The trusted input events that are activity. */
export const ACTIVITY_EVENTS = Object.freeze(["keydown", "pointerdown", "wheel", "touchstart"] as const);

/** A session handle's form (D267). */
const HANDLE_FORM = /^ses_[A-Za-z0-9_-]{43}$/u;

/** A release's manifest or a draft's id: `sha256:` and 64 lower-case hexadecimal digits. */
const DIGEST_FORM = /^sha256:[0-9a-f]{64}$/u;

/** Why the client is locked: never unlocked yet, forgotten, idle, its token refused, too many
 * refused tokens from this address, the page hidden, or the page restored from the cache. */
export type LockReason = "start" | "forgotten" | "idle" | "token" | "failures" | "page" | "restored";

/** What the client refused before sending anything. For the four flows that send an id back
 * (D425): `node`, a value the client did not decode and stamp (a copy of a node, a literal, a
 * node `exchange` decoded, a box); `origin`, a node of another operation or path than the flow's
 * feed; `stale`, a node of an earlier era; `member`, a node without the box (or, for a
 * take-over, the draft) the flow reads; `id`, a box whose text is no request id. */
export type Invalid = "token" | "name" | "dataset" | "manifest" | "edits" | "session" | "node" | "origin" | "stale" | "member" | "id";

/** An operation's outcome. `answer`: a 2xx and its decoded body (an `open`'s without its
 * handle); `refused`: any other status, with its refusals' codes, its body (for the screens'
 * words) and its `Retry-After` in whole seconds or `null` (D462); `locked`: the client is locked (nothing was sent, or the answer locked it); `unknown`:
 * the request may have reached the server and what it did is not known; `invalid`: refused
 * before sending. */
export type Outcome =
  | { readonly kind: "answer"; readonly status: number; readonly body: JsonOut }
  | { readonly kind: "refused"; readonly status: number; readonly codes: readonly string[]; readonly body: JsonOut; readonly retryAfter: number | null }
  | { readonly kind: "locked"; readonly reason: LockReason }
  | { readonly kind: "unknown"; readonly reason: Unknown | "stale" }
  | { readonly kind: "invalid"; readonly what: Invalid };

/** What is known of a write a screen sent (D464). `answered`: a 2xx and its decoded body, which
 * `writes.ts` holds to the operation's own; `refused`: a 4xx, the server's own answer, with its body;
 * `unknown`: the write may have been made (a 5xx whatever its body, any other status, a lost, late, cut
 * or oversized answer, a lock while it was out); `not-made`: it reached the server and was refused before
 * anything ran (`token`, its own 401; `failures`, too many refused tokens; `csrf`, its CSRF token was
 * refused and no other was fetched); `unsent`: nothing left the page (the client locked, a node sent once
 * already, or one the client refuses). */
export type WriteOutcome =
  | { readonly kind: "answered"; readonly status: number; readonly body: JsonOut }
  | { readonly kind: "refused"; readonly status: number; readonly body: JsonOut; readonly retryAfter: number | null }
  | { readonly kind: "unknown" }
  | { readonly kind: "not-made"; readonly why: "token" | "failures" | "csrf" }
  | { readonly kind: "unsent"; readonly why: "locked" | "spent" | Invalid };

/** An unlock's outcome: unlocked, or why not (the CSRF answer is never given). */
export type Unlocked =
  | { readonly kind: "unlocked" }
  | { readonly kind: "refused"; readonly status: number; readonly codes: readonly string[] }
  | { readonly kind: "locked"; readonly reason: LockReason }
  | { readonly kind: "unknown"; readonly reason: Unknown | "stale" }
  | { readonly kind: "invalid"; readonly what: Invalid };

/** The edits a browser's change carries: those with no number in them (D423). `set` and `put`
 * carry a JSON value (`DescriptorJson`, which can hold a number taken back from a response) and
 * `accept` a proposal's id: `set` and `put` wait for M5.5-act-b4's and -b5's plans (D462, D464), and an accept goes through
 * `acceptProposal` alone, which takes the proposal's node (D425). */
export type Edit = Schemas["RemoveField"] | Schemas["Confirm"] | Schemas["RemoveDescriptor"];

/** What the shell shows: whether the client is locked, and why. */
export interface View {
  readonly locked: boolean;
  readonly reason: LockReason | null;
}

/** The clocks the client reads; the page's are `Date.now` and `performance.now`. */
export interface Clocks {
  readonly wall: () => number;
  readonly monotonic: () => number;
}

/** The timer the client sets while unlocked. */
export interface Timers {
  readonly set: (run: () => void, every: number) => unknown;
  readonly clear: (timer: unknown) => void;
}

/** What the client listens with: the page's `addEventListener`, not the object itself (the lint
 * refuses an alias of the window or the document, D423). */
export interface Listens {
  addEventListener(type: string, listener: (event: Event) => void, options?: AddEventListenerOptions): void;
}

/** Where the client listens: the window (input, `pagehide`, `pageshow`) and the document
 * (`visibilitychange`). */
export interface Targets {
  readonly window: Listens;
  readonly document: Listens;
}

const PAGE_CLOCKS: Clocks = { wall: () => Date.now(), monotonic: () => performance.now() };

const PAGE_TIMERS: Timers = {
  set: (run, every) => setInterval(run, every),
  clear: (timer) => {
    if (typeof timer === "number") {
      clearInterval(timer);
    }
  },
};

// ---------------------------------------------------------------------------------------------
// The operator's name (D262): what `aibi.core.operator.auth.valid_name` accepts, and the header
// `encode_operator` makes of it. `tests/fixtures/operator-names.json`, which the server's
// `scripts/export_operator_names.py` writes from those functions, holds the two equal.

/** The bidi formatting characters (D262). */
const BIDI_FORMATTING: ReadonlySet<number> = new Set([0x061c, 0x200e, 0x200f, 0x202a, 0x202b, 0x202c, 0x202d, 0x202e, 0x2066, 0x2067, 0x2068, 0x2069]);

/** Whether a code point may not stand in a name: a C0 control, DEL, a C1 control, a line or
 * paragraph separator, a bidi formatting character, a surrogate (a lone one: a pair is one code
 * point) or a noncharacter (U+FDD0 to U+FDEF, and the last two of each plane). */
function forbidden(point: number): boolean {
  return (
    point <= 0x1f ||
    (point >= 0x7f && point <= 0x9f) ||
    point === 0x2028 ||
    point === 0x2029 ||
    BIDI_FORMATTING.has(point) ||
    (point >= 0xd800 && point <= 0xdfff) ||
    (point >= 0xfdd0 && point <= 0xfdef) ||
    point % 0x10000 >= 0xfffe
  );
}

/** A token or a handle standing alone: no base64url character touching either end (D265). */
const SECRET_ALONE = /(?<![A-Za-z0-9_-])(?:aibi|ses)_[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])/u;

/** How many times a name is percent-decoded when a secret is looked for in it (the server's
 * `SECRET_DECODINGS`). */
const SECRET_DECODINGS = 3;

const HEX = /^[0-9A-Fa-f]{2}/u;

/** A run of ASCII text percent-decoded to bytes, as Python's `_unquote_impl`: each `%` followed
 * by two hexadecimal digits is a byte, any other `%` stays. */
function unquotedBytes(text: string): Uint8Array {
  const bytes: number[] = [];
  const [first = "", ...rest] = text.split("%");
  for (const character of first) {
    bytes.push(character.charCodeAt(0));
  }
  for (const item of rest) {
    const pair = HEX.exec(item);
    const tail = pair === null ? `%${item}` : item.slice(2);
    if (pair !== null) {
      bytes.push(Number.parseInt(pair[0], 16));
    }
    for (const character of tail) {
      bytes.push(character.charCodeAt(0));
    }
  }
  return Uint8Array.from(bytes);
}

/** Python's `urllib.parse.unquote(text)` (UTF-8, `errors="replace"`): each run of ASCII
 * percent-decoded and its bytes decoded as UTF-8 with U+FFFD for a malformed sequence (a BOM
 * kept), every other character kept as it is. */
export function unquote(text: string): string {
  if (!text.includes("%")) {
    return text;
  }
  const decoder = new TextDecoder("utf-8", { ignoreBOM: true });
  let out = "";
  let ascii = "";
  for (const character of text) {
    if (character.charCodeAt(0) <= 0x7f) {
      ascii += character;
    } else {
      out += decoder.decode(unquotedBytes(ascii)) + character;
      ascii = "";
    }
  }
  return out + decoder.decode(unquotedBytes(ascii));
}

/** Whether a text holds a token's or a handle's shape standing alone, as written or
 * percent-decoded up to three times (the server's `holds_secret`). */
function holdsSecret(text: string): boolean {
  let value = text;
  for (let step = 0; step <= SECRET_DECODINGS; step += 1) {
    if (SECRET_ALONE.test(value)) {
      return true;
    }
    const decoded = unquote(value);
    if (decoded === value) {
      return false;
    }
    value = decoded;
  }
  return false;
}

/** Whether a name is one the server accepts (`valid_name`): 1 to 200 code points, none
 * `forbidden`, holding no secret's shape. */
export function validName(name: string): boolean {
  const points = Array.from(name);
  if (points.length < 1 || points.length > NAME_LIMIT) {
    return false;
  }
  for (const point of points) {
    if (forbidden(point.codePointAt(0) ?? 0)) {
      return false;
    }
  }
  return !holdsSecret(name);
}

/** A text percent-encoded as Python's `quote(text, safe="")` encodes it: UTF-8, everything but
 * `[A-Za-z0-9._~-]` encoded in upper-case hexadecimal (`encodeURIComponent` leaves `!`, `'`, `(`,
 * `)` and `*`, which are encoded here); `null` for a text holding a lone surrogate, which UTF-8
 * cannot encode (`encodeURIComponent` throws on it). */
export function percentEncode(text: string): string | null {
  let encoded: string;
  try {
    encoded = encodeURIComponent(text);
  } catch {
    return null;
  }
  return encoded.replace(/[!'()*]/gu, (character) => `%${character.charCodeAt(0).toString(16).toUpperCase()}`);
}

/** A name as the `Aibi-Operator` header carries it (the server's `encode_operator`), `null` for
 * a name `validName` refuses: the client never sends a name the server would refuse, and never a
 * token pasted where the name goes. */
export function operatorHeader(name: string): string | null {
  return validName(name) ? percentEncode(name) : null;
}

// ---------------------------------------------------------------------------------------------
// Reading answers: the status, a refusal's code and its limit's name, and the strings the client
// holds (a handle, a draft, the CSRF token). Never a refusal's message.

type JsonRecord = { readonly [member: string]: JsonOut };

function isList(value: JsonOut | undefined): value is readonly JsonOut[] {
  return Array.isArray(value);
}

function isRecord(value: JsonOut | undefined): value is JsonRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value) && !isServerNumber(value);
}

/** A member of an object, `undefined` for anything else or a member it does not own. */
function member(value: JsonOut | undefined, key: string): JsonOut | undefined {
  return isRecord(value) && Object.hasOwn(value, key) ? value[key] : undefined;
}

/** A string member, `null` if it is none or not in `form`. */
function text(value: JsonOut | undefined, key: string, form: RegExp): string | null {
  const found = member(value, key);
  return typeof found === "string" && form.test(found) ? found : null;
}

/** The refusals of a body: their codes and their limits' names (an object's members, never its
 * message). */
function refusals(body: JsonOut): { readonly codes: readonly string[]; readonly limits: readonly string[] } {
  const listed = member(body, "refusals");
  const codes: string[] = [];
  const limits: string[] = [];
  for (const refusal of isList(listed) ? listed : []) {
    const code = member(refusal, "code");
    if (typeof code === "string") {
      codes.push(code);
    }
    const name = member(member(refusal, "limit"), "name");
    if (typeof name === "string") {
      limits.push(name);
    }
  }
  return { codes, limits };
}

/** The members of an `open` answer that reach the caller (`SessionOpened`, but its `handle`): an
 * allow-list, so that a member the schema gains is not given until it is read here. */
const OPENED_MEMBERS: readonly string[] = ["dataset", "session", "base", "draft"];

/** A copy of the members of a record that `keep` names, each without a `handle` at any depth. */
function copied(record: JsonRecord, keep: (key: string) => boolean): JsonOut {
  const members: [string, JsonOut][] = [];
  for (const [key, found] of Object.entries(record)) {
    if (keep(key)) {
      members.push([key, scrubbed(found)]);
    }
  }
  return Object.freeze(Object.fromEntries(members));
}

/** A value without any member named `handle`, at any depth (a number's box is no record here). */
function scrubbed(value: JsonOut): JsonOut {
  if (isList(value)) {
    return Object.freeze(value.map(scrubbed));
  }
  return isRecord(value) ? copied(value, (key) => key !== "handle") : value;
}

/** What `open` gives a caller: a frozen copy of the answer's allow-listed members, each without a
 * `handle` at any depth; anything else, the `handle` included, is dropped. */
function withoutHandle(body: JsonOut): JsonOut {
  return isRecord(body) ? copied(body, (key) => OPENED_MEMBERS.includes(key)) : body;
}

// ---------------------------------------------------------------------------------------------
// Edits: the three kinds without a number, member by member, rebuilt.

/** The members each kind of edit may have: every one a string, but `confirm`'s `pointers`, a list
 * of strings. */
const EDIT_MEMBERS: ReadonlyMap<string, readonly string[]> = new Map([
  ["remove", ["op", "descriptor", "pointer"]],
  ["confirm", ["op", "descriptor", "evidence", "pointers"]],
  ["remove_descriptor", ["op", "descriptor"]],
]);

/** A list of strings, copied, or `null`. */
function strings(value: unknown): readonly string[] | null {
  if (!Array.isArray(value)) {
    return null;
  }
  const list: readonly unknown[] = value;
  const found = list.filter((item): item is string => typeof item === "string");
  return found.length === list.length ? Object.freeze(found) : null;
}

/** An edit rebuilt from its own enumerable members, each read once (`Object.entries`), `null` if
 * it is not one of the three kinds exactly: a member its kind does not have, a value that is not
 * a string (or, for `pointers`, a list of strings), a required member missing. A number, a box or
 * any other value never reaches the request. */
function rebuilt(edit: unknown): Edit | null {
  if (typeof edit !== "object" || edit === null || Array.isArray(edit)) {
    return null;
  }
  const members = new Map<string, unknown>(Object.entries(edit));
  const op = members.get("op");
  const allowed = typeof op === "string" ? EDIT_MEMBERS.get(op) : undefined;
  if (allowed === undefined || [...members.keys()].some((key) => !allowed.includes(key))) {
    return null;
  }
  const descriptor = members.get("descriptor");
  if (typeof descriptor !== "string") {
    return null;
  }
  if (op === "remove") {
    const pointer = members.get("pointer");
    return typeof pointer === "string" ? Object.freeze({ op, descriptor, pointer }) : null;
  }
  if (op === "remove_descriptor") {
    return Object.freeze({ op, descriptor });
  }
  const evidence = members.get("evidence");
  const pointers = members.has("pointers") ? strings(members.get("pointers")) : undefined;
  if ((evidence !== undefined && typeof evidence !== "string") || pointers === null) {
    return null;
  }
  return Object.freeze({
    op: "confirm",
    descriptor,
    ...(evidence === undefined ? {} : { evidence }),
    ...(pointers === undefined ? {} : { pointers }),
  });
}

/** Whether a value is a string: for a check at run time of what the types already say. */
function isText(value: unknown): value is string {
  return typeof value === "string";
}

// ---------------------------------------------------------------------------------------------
// The client.

/** What the client holds while unlocked. */
interface Held {
  readonly token: string;
  readonly operator: string;
  /** The name as it was typed, for `recordedAs`. */
  readonly name: Whole | null;
  csrf: string;
}

/** What an operation writes to the closure from an answer, given the outcome in the same step as
 * the epoch check; it gives the outcome the caller sees. */
type Commit = (outcome: Outcome) => Outcome;

const asIs: Commit = (outcome) => outcome;

/** What `perform` gives for each way a request can end, each made in the step of the epoch check. */
interface Ends<Given> {
  /** An answer, of this epoch: the one place an operation writes to the closure. */
  readonly answered: (sent: Exclude<Sent, { readonly kind: "unknown" }>) => Given;
  /** No answer, or one of an earlier epoch. */
  readonly unknown: (reason: Unknown | "stale") => Given;
  /** Locked before anything was sent. */
  readonly locked: (reason: LockReason) => Given;
  /** The CSRF token was refused and no other was fetched: why. */
  readonly unfetched: (outcome: Outcome) => Given;
}

/** A dataset's open session, as this client opened it: its handle and the draft it last saw. */
interface Session {
  readonly handle: string;
  draft: string;
}

/** The operator's client. Every member is a read-only property, and the object is frozen
 * (`createCurator`): a member a caller could write is a place the caller hands the client a value,
 * which the surface gate holds to its allow-list as it holds a parameter (`tests/gates/surface.ts`,
 * D425); the type checker does not hold `readonly` through an alias, the freeze does. */
export interface Curator {
  /** Unlock with a token and a name: the token is checked for its form, the name encoded, and
   * the CSRF token fetched with them; neither is kept unless the server accepts the token.
   * `cancel` aborts the request (an unknown outcome, `aborted`) and leaves the client locked,
   * holding nothing. */
  readonly unlock: (token: string, name: string, cancel?: AbortSignal) => Promise<Unlocked>;
  /** Forget the token, the CSRF token and every handle, and abort every request in flight. */
  readonly forget: () => void;
  /** What the shell shows. */
  readonly view: () => View;
  /** Listen for a change of `view`; gives the function that stops listening. */
  readonly subscribe: (listener: () => void) => () => void;
  /** Whether the client holds a session handle for a dataset (never the handle). */
  readonly holds: (dataset: string) => boolean;
  /** Listen on the page: the idle lock's events, `pagehide` and `pageshow`. */
  readonly install: (targets: Targets) => void;
  readonly datasets: () => Promise<Outcome>;
  readonly dataset: (dataset: string) => Promise<Outcome>;
  readonly queue: (dataset: string) => Promise<Outcome>;
  readonly open: (dataset: string) => Promise<Outcome>;
  readonly change: (dataset: string, edits: readonly Edit[]) => Promise<Outcome>;
  readonly publish: (dataset: string) => Promise<Outcome>;
  readonly discard: (dataset: string) => Promise<Outcome>;
  readonly withdraw: (dataset: string, manifest: string) => Promise<Outcome>;
  /** Take over the open session of a dataset (D415, D425): `session` is the `session` node of a
   * dataset state this client read (`dataset`), the freshest it has; the request names its id and
   * the draft it shows. A 409 is the outcome, never sent again: read the state afresh. */
  readonly takeOver: (session: JsonOut) => Promise<Outcome>;
  /** Reject an open proposal: an element of a queue's `proposals` this client read, once in an era. */
  readonly rejectProposal: (proposal: JsonOut) => Promise<WriteOutcome>;
  /** Accept a proposal into this client's open session of its dataset: an element of a queue's
   * `proposals` this client read; the handle and `expected` are the client's own. */
  readonly acceptProposal: (proposal: JsonOut) => Promise<Outcome>;
  /** Read the queue as of a release: an element of a dataset state's `labels` this client read. */
  readonly queueAt: (label: JsonOut) => Promise<Outcome>;
  /** The operator's name as it was typed at the unlock, to be shown whole before a write that records it
   * (D464); `null` while the client is locked. */
  readonly recordedAs: () => Whole | null;
}

/** The operator's client (module docstring). `clocks` and `timers` are the page's but in the
 * tests. */
export function createCurator(clocks: Clocks = PAGE_CLOCKS, timers: Timers = PAGE_TIMERS): Curator {
  let held: Held | null = null;
  const sessions = new Map<string, Session>();
  let epoch = 0;
  // The era: an object each epoch replaces, which `send` records a 2xx answer's feeding nodes
  // under, so that a node of an earlier epoch (or of another client) is never this era's (D425).
  let era: object = Object.freeze({});
  // The nodes a write was sent with in this era (`rejectProposal`): each once.
  let spent = new WeakSet();
  let controller = new AbortController();
  let current: View = Object.freeze({ locked: true, reason: "start" });
  const listeners = new Set<() => void>();
  let lastWall = 0;
  let lastMonotonic = 0;
  let timer: unknown = null;

  function show(next: View): void {
    current = Object.freeze(next);
    for (const listener of [...listeners]) {
      listener();
    }
  }

  /** Start a new epoch: abort what is in flight, so that its answers are dropped. */
  function nextEpoch(): void {
    epoch += 1;
    era = Object.freeze({});
    spent = new WeakSet();
    controller.abort();
    controller = new AbortController();
  }

  function lock(reason: LockReason): void {
    nextEpoch();
    held = null;
    sessions.clear();
    if (timer !== null) {
      timers.clear(timer);
      timer = null;
    }
    show({ locked: true, reason });
  }

  /** Whether the idle limit is past: on either clock, or the wall clock went backwards. */
  function expired(): boolean {
    const wall = clocks.wall();
    const monotonic = clocks.monotonic();
    return wall < lastWall || wall - lastWall >= IDLE_LIMIT_MS || monotonic - lastMonotonic >= IDLE_LIMIT_MS;
  }

  /** Lock if unlocked and idle; whether the client is (now) locked. */
  function checkIdle(): boolean {
    if (held === null) {
      return true;
    }
    if (expired()) {
      lock("idle");
      return true;
    }
    return false;
  }

  function activity(event: Event): void {
    if (!event.isTrusted || checkIdle()) {
      return;
    }
    lastWall = clocks.wall();
    lastMonotonic = clocks.monotonic();
  }

  function credentialsOf(found: Held, csrf: string | null): Credentials {
    return { token: found.token, operator: found.operator, csrf };
  }

  /** What an answer decides, beside its body: a 401 locks; a 429 naming `token_failures` locks;
   * any other status is the answer's, or a refusal. */
  function settled(sent: Exclude<Sent, { readonly kind: "unknown" }>): Outcome {
    if (sent.kind === "unauthorized") {
      lock("token");
      return { kind: "locked", reason: "token" };
    }
    const { status, body, retryAfter } = sent.answer;
    const { codes, limits } = refusals(body);
    if (status === 429 && limits.includes("token_failures")) {
      lock("failures");
      return { kind: "locked", reason: "failures" };
    }
    if (status >= 200 && status <= 299) {
      return { kind: "answer", status, body };
    }
    return { kind: "refused", status, codes, body, retryAfter };
  }

  /** What an answer says of a write a screen sent (D464), by its status: `settled` decides the locks (its
   * own 401, its own `token_failures`), and any other status than a 2xx or a 4xx says nothing. */
  function settledWrite(sent: Exclude<Sent, { readonly kind: "unknown" }>): WriteOutcome {
    const outcome = settled(sent);
    switch (outcome.kind) {
      case "answer":
        return { kind: "answered", status: outcome.status, body: outcome.body };
      case "refused":
        return outcome.status >= 400 && outcome.status <= 499
          ? { kind: "refused", status: outcome.status, body: outcome.body, retryAfter: outcome.retryAfter }
          : { kind: "unknown" };
      case "locked":
        return { kind: "not-made", why: outcome.reason === "token" ? "token" : "failures" };
      default:
        return { kind: "unknown" };
    }
  }

  /** The ends of a request whose caller is given an `Outcome`: `commit` writes to the closure. */
  function outcomes(commit: Commit): Ends<Outcome> {
    return {
      answered: (sent) => commit(settled(sent)),
      unknown: (reason) => ({ kind: "unknown", reason }),
      locked: (reason) => ({ kind: "locked", reason }),
      unfetched: (outcome) => outcome,
    };
  }

  /** The ends of a write a screen sent (D464). After `CSRF_REQUIRED` the first request was refused before
   * anything ran, and the second was never sent: whatever stopped it, the write was not made. */
  const written: Ends<WriteOutcome> = {
    answered: settledWrite,
    unknown: () => ({ kind: "unknown" }),
    locked: () => ({ kind: "unsent", why: "locked" }),
    unfetched: (outcome) => ({ kind: "not-made", why: outcome.kind === "locked" && (outcome.reason === "token" || outcome.reason === "failures") ? outcome.reason : "csrf" }),
  };

  /** The CSRF token, fetched with `found`'s token and name, in epoch `at`: the token, or the
   * outcome that stopped it. `commit` is given the token in the same step as the epoch check (no
   * `await` between them), and is the one place it is written to the closure. */
  async function fetchCsrf(
    found: { readonly token: string; readonly operator: string },
    at: number,
    signal: AbortSignal,
    commit: (csrf: string) => void,
  ): Promise<string | Outcome> {
    const sent = await send(routes.csrf(), { token: found.token, operator: found.operator, csrf: null }, signal, era);
    if (at !== epoch) {
      return { kind: "unknown", reason: sent.kind === "unknown" ? sent.reason : "stale" };
    }
    if (sent.kind === "unknown") {
      return sent;
    }
    if (signal.aborted) {
      // Cancelled (`unlock`'s `cancel`) after the answer came, before it was written: not kept.
      return { kind: "unknown", reason: "aborted" };
    }
    const outcome = settled(sent);
    if (outcome.kind !== "answer") {
      return outcome;
    }
    const csrf = text(outcome.body, "csrf", CSRF_FORM);
    if (csrf === null) {
      return { kind: "unknown", reason: "undecodable" };
    }
    commit(csrf);
    return csrf;
  }

  /** Send an operation's request while unlocked and not idle; on `CSRF_REQUIRED`, fetch the CSRF
   * token again and send it once more. An answer of an earlier epoch is dropped, unread. Every
   * other answer goes through `ends.answered` in the same step as the epoch check (no `await` between
   * them), and that is the one place an operation writes to the closure (a handle, a draft),
   * so that no lock can come between the check and the write. */
  async function perform<O extends OperationId, Given>(route: Route<O>, ends: Ends<Given>, ...given: BodyArgument<O>): Promise<Given> {
    const found = held;
    if (found === null || checkIdle()) {
      return ends.locked(current.reason ?? "start");
    }
    const at = epoch;
    const tag = era;
    const { signal } = controller;
    let sent = await send(route, credentialsOf(found, found.csrf), signal, tag, ...given);
    for (let attempt = 0; ; attempt += 1) {
      if (at !== epoch) {
        return ends.unknown(sent.kind === "unknown" ? sent.reason : "stale");
      }
      if (sent.kind === "unknown") {
        return ends.unknown(sent.reason);
      }
      if (attempt > 0 || sent.kind === "unauthorized" || sent.answer.status !== 403 || !refusals(sent.answer.body).codes.includes("CSRF_REQUIRED")) {
        return ends.answered(sent);
      }
      if (checkIdle()) {
        return ends.unfetched({ kind: "locked", reason: current.reason ?? "start" });
      }
      const fresh = await fetchCsrf(found, at, signal, (csrf) => {
        found.csrf = csrf;
      });
      if (typeof fresh !== "string") {
        return ends.unfetched(fresh);
      }
      if (checkIdle()) {
        return ends.unfetched({ kind: "locked", reason: current.reason ?? "start" });
      }
      sent = await send(route, credentialsOf(found, fresh), signal, tag, ...given);
    }
  }

  /** A dataset's route, or `null` for a name no route can carry (`segment` refuses it). */
  function routed<O extends OperationId>(make: () => Route<O>): Route<O> | null {
    try {
      return make();
    } catch {
      return null;
    }
  }

  /** Drop a dataset's session if it is still `session` (not one opened since). */
  function drop(dataset: string, session: Session): void {
    if (sessions.get(dataset) === session) {
      sessions.delete(dataset);
    }
  }

  /** After a change, a publish or a discard: a `CONFLICT` or `NO_SESSION` drops the handle. */
  function dropOnConflict(dataset: string, session: Session, outcome: Outcome): Outcome {
    if (outcome.kind === "refused" && (outcome.codes.includes("CONFLICT") || outcome.codes.includes("NO_SESSION"))) {
      drop(dataset, session);
    }
    return outcome;
  }

  async function end(dataset: string, kind: "publish" | "discard"): Promise<Outcome> {
    const route = routed(() => routes[kind]({ dataset }));
    if (route === null) {
      return { kind: "invalid", what: "dataset" };
    }
    const session = sessions.get(dataset);
    if (session === undefined) {
      return { kind: "invalid", what: "session" };
    }
    return perform(
      route,
      outcomes((outcome) => {
        if (outcome.kind === "answer") {
          drop(dataset, session);
        }
        return dropOnConflict(dataset, session, outcome);
      }),
      { handle: session.handle, expected: session.draft },
    );
  }

  async function read(make: () => Route): Promise<Outcome> {
    const route = routed(make);
    return route === null ? { kind: "invalid", what: "dataset" } : perform(route, outcomes(asIs));
  }

  /** The commit of an answer that opens a session (an open, a take-over): its handle and draft to
   * the closure, and the answer to the caller without the handle. */
  function opened(dataset: string, outcome: Outcome): Outcome {
    if (outcome.kind !== "answer") {
      return outcome;
    }
    const handle = text(outcome.body, "handle", HANDLE_FORM);
    const draft = text(outcome.body, "draft", DIGEST_FORM);
    if (handle === null || draft === null) {
      return { kind: "unknown", reason: "undecodable" };
    }
    sessions.set(dataset, { handle, draft });
    return { kind: "answer", status: outcome.status, body: withoutHandle(outcome.body) };
  }

  /** The commit of an answer to a change (an accept included): its draft becomes the session's. */
  function changed(dataset: string, session: Session, outcome: Outcome): Outcome {
    if (outcome.kind === "answer") {
      const draft = text(outcome.body, "draft", DIGEST_FORM);
      if (draft === null) {
        drop(dataset, session);
        return { kind: "unknown", reason: "undecodable" };
      }
      session.draft = draft;
    }
    return dropOnConflict(dataset, session, outcome);
  }

  const client: Curator = {
    async unlock(token, name, cancel) {
      lock("forgotten");
      if (!TOKEN_FORM.test(token)) {
        return { kind: "invalid", what: "token" };
      }
      const operator = operatorHeader(name);
      if (operator === null) {
        return { kind: "invalid", what: "name" };
      }
      const signal = cancel === undefined ? controller.signal : AbortSignal.any([controller.signal, cancel]);
      const fresh = await fetchCsrf({ token, operator }, epoch, signal, (csrf) => {
        held = { token, operator, name: wholeName(name), csrf };
        lastWall = clocks.wall();
        lastMonotonic = clocks.monotonic();
        timer = timers.set(() => {
          checkIdle();
        }, IDLE_CHECK_MS);
        show({ locked: false, reason: null });
      });
      if (typeof fresh !== "string") {
        return fresh.kind === "answer" ? { kind: "unknown", reason: "undecodable" } : fresh.kind === "refused" ? { kind: "refused", status: fresh.status, codes: fresh.codes } : fresh;
      }
      // A subscriber told of the unlock may have locked (or forgotten) in turn: it holds nothing.
      return held === null ? { kind: "locked", reason: current.reason ?? "start" } : { kind: "unlocked" };
    },
    forget() {
      lock("forgotten");
    },
    view: () => current,
    subscribe(listener) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    holds: (dataset) => sessions.has(dataset),
    install(targets) {
      for (const name of ACTIVITY_EVENTS) {
        targets.window.addEventListener(name, activity, { capture: true, passive: true });
      }
      targets.window.addEventListener("pagehide", () => {
        lock("page");
      });
      targets.window.addEventListener("pageshow", (event) => {
        if ("persisted" in event && event.persisted === true) {
          lock("restored");
        } else {
          checkIdle();
        }
      });
      targets.document.addEventListener("visibilitychange", () => {
        checkIdle();
      });
    },
    datasets: () => read(() => routes.datasets()),
    dataset: (dataset) => read(() => routes.dataset_state({ dataset })),
    queue: (dataset) => read(() => routes.queue({ dataset }, {})),
    async open(dataset) {
      const route = routed(() => routes.open_session({ dataset }));
      if (route === null) {
        return { kind: "invalid", what: "dataset" };
      }
      return perform(route, outcomes((outcome) => opened(dataset, outcome)), {});
    },
    async change(dataset, edits) {
      const route = routed(() => routes.change({ dataset }));
      if (route === null) {
        return { kind: "invalid", what: "dataset" };
      }
      const given: unknown = edits;
      const list: readonly unknown[] = Array.isArray(given) ? given : [];
      const kept = list.map(rebuilt);
      const valid = kept.filter((edit) => edit !== null);
      if (valid.length < 1 || valid.length > EDIT_LIMIT || valid.length !== kept.length) {
        return { kind: "invalid", what: "edits" };
      }
      const session = sessions.get(dataset);
      if (session === undefined) {
        return { kind: "invalid", what: "session" };
      }
      return perform(route, outcomes((outcome) => changed(dataset, session, outcome)), { handle: session.handle, expected: session.draft, edits: valid });
    },
    publish: (dataset) => end(dataset, "publish"),
    discard: (dataset) => end(dataset, "discard"),
    async withdraw(dataset, manifest) {
      const route = routed(() => routes.withdraw({ dataset }));
      if (route === null) {
        return { kind: "invalid", what: "dataset" };
      }
      if (!isText(manifest) || !DIGEST_FORM.test(manifest)) {
        return { kind: "invalid", what: "manifest" };
      }
      return perform(route, outcomes(asIs), { release: manifest });
    },
    async takeOver(session) {
      const found = idAt(session, "TakeOver.session", era);
      if (typeof found === "string") {
        return { kind: "invalid", what: found };
      }
      const expected = text(found.node, "draft", DIGEST_FORM);
      if (expected === null) {
        return { kind: "invalid", what: "member" };
      }
      const { dataset, id } = found;
      const route = routed(() => routes.take_over({ dataset }));
      if (route === null) {
        return { kind: "invalid", what: "dataset" };
      }
      return perform(route, outcomes((outcome) => opened(dataset, outcome)), { session: id, expected });
    },
    async rejectProposal(proposal) {
      const found = idAt(proposal, "path:proposal", era);
      if (typeof found === "string") {
        return { kind: "unsent", why: found };
      }
      const { dataset, id, node } = found;
      const route = routed(() => routes.reject({ dataset, proposal: id }));
      if (route === null) {
        return { kind: "unsent", why: "dataset" };
      }
      if (spent.has(node)) {
        return { kind: "unsent", why: "spent" };
      }
      spent.add(node);
      return perform(route, written, {});
    },
    async acceptProposal(proposal) {
      const found = idAt(proposal, "Accept.proposal", era);
      if (typeof found === "string") {
        return { kind: "invalid", what: found };
      }
      const { dataset, id } = found;
      const route = routed(() => routes.change({ dataset }));
      if (route === null) {
        return { kind: "invalid", what: "dataset" };
      }
      const session = sessions.get(dataset);
      if (session === undefined) {
        return { kind: "invalid", what: "session" };
      }
      return perform(route, outcomes((outcome) => changed(dataset, session, outcome)), {
        handle: session.handle,
        expected: session.draft,
        edits: [{ op: "accept", proposal: id }],
      });
    },
    async queueAt(label) {
      const found = idAt(label, "query:release", era);
      if (typeof found === "string") {
        return { kind: "invalid", what: found };
      }
      const { dataset, id } = found;
      const route = routed(() => routes.queue({ dataset }, { release: id }));
      return route === null ? { kind: "invalid", what: "dataset" } : perform(route, outcomes(asIs));
    },
    recordedAs: () => held?.name ?? null,
  };
  // Frozen, so that a member (a read-only property, which the type checker lets a caller write
  // through an alias) is never replaced (m10 of round 3): the one thing the client retains and
  // hands out, its view, is frozen already.
  return Object.freeze(client);
}
