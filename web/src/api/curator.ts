/**
 * The operator's client (D423): the curator token, the operator's name, the CSRF token and the
 * session handles, held in this module's closures and sent by `client.ts`'s `send` alone, to this
 * origin's `/operator/` alone. `createCurator` makes one; `operator.ts` makes the page's one and
 * installs its listeners (this module has no side effect, so that the tests make as many as they
 * need).
 *
 * **What it holds, and where.** The token, the CSRF token and each dataset's session handle live
 * in a closure of `createCurator`, never in storage, a URL, the history, the DOM, a log or an
 * error's message: nothing this module returns holds one (an answer to `open` or `takeOver` is given as its
 * verdict alone; the CSRF answer is not given at all). **Locked, the client holds no secret:** a lock
 * (idle, a refused token, too many refused tokens, the page hidden or restored) and the forget
 * action drop the token, the CSRF token and every handle alike. A session that was open stays
 * open on the server: its handle is gone with the lock, and `takeOver` takes it over again from
 * a fresh dataset state (D425), as the CLI can.
 *
 * **The hold (D465).** Of a session this client was given it keeps, by dataset, the handle, the session's
 * number and its draft (`verdict.ts`'s `Hold`). It is made from the `done` of an opening or a take-over; its
 * draft becomes the answer's at the `done` of an accept (D467) or an edit (D481); and it is dropped at a lock, at the `done` or
 * `unknown` of a discard or a publish, at the `unknown` of an accept or an edit, or of an opening or a take-over of its dataset, and at a
 * `CONFLICT` or `NO_SESSION` to a write that carried it; every other refusal keeps it, and so does whatever
 * becomes of a preview. `held` says of a node of this era, a dataset state's session, a listing of a draft's
 * changes, a descriptor of it or a preview of an accept or an edit, whether it is the session and the draft held. Whether another
 * has taken the session over since is not known here: the server refuses the next write then.
 *
 * **The clock (D465).** A turn is counted at the end of each write that may have changed something (every
 * one but those that never left or were refused by their own 401 or their own `token_failures`), in the step
 * that settles it. A request carries the turn at which it leaves, which `send` stamps on its answer's nodes, so
 * `behind` can say of one whether a write to its dataset ended after it was asked for, or is out.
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
 * (`isTrusted`: a key, a pointer, a wheel, a touch, a text put into a field), never a request or a timer, and an event that
 * comes once the limit is past locks rather than counting. `pagehide` locks; a `pageshow` that
 * restores the page from the back/forward cache (`persisted`) locks too.
 *
 * **The answers.** A `401` locks (`token`), its body unread; a `429` whose refusal names the limit
 * `token_failures` locks (`failures`), and one naming another limit does not; `CSRF_REQUIRED`
 * fetches the CSRF token again and sends the request once more, once, and no other refusal is
 * ever sent again; a `CONFLICT` or `NO_SESSION` answer to a change, publish or discard drops that
 * dataset's hold (a stale handle and a stale `expected` are both `CONFLICT`, which only the
 * message tells apart). Every decision reads the status, a refusal's `code` or its `limit.name`,
 * never its message. A request whose outcome is unknown (`Lost`) is never sent again by the client.
 *
 * **A write that arrives more than once (D477).** A browser, or a proxy, sends one request again by itself, and the
 * page is given the last answer alone. Two rules keep a write that may have been made from being told as
 * refused, each decided here once, for every member that writes, as the unknown outcome `repeated`:
 * - a 409 whose refusals name `ALREADY_SENT`: the server did not run this one, and what became of the first
 *   is not said (`perform`);
 * - after `CSRF_REQUIRED` to a write, another process answers than the one the page unlocked with, and it
 *   does not know what the first process was sent. So the write sent once more is done if its answer says so,
 *   and nothing is known after any refusal of it, a lock before it or a CSRF token that could not be fetched
 *   (`write`). It costs a needless "unknown" for one refused write after a restart. A read and a
 *   preview change nothing, and keep the answer they are given.
 *
 * **The requests.** Typed per operation, and none takes a number from its caller (D423, D425):
 * `withdraw` takes a release's manifest, never its label. Erase is not wired.
 *
 * **An edit (D481)** is two requests, each a member of its own. `previewEdit` asks what confirming or removing one field
 * would change of the draft held, by the nodes of what that draft holds of its descriptor (`descriptor`), and is given an
 * answer only where it is of that dataset, session, draft and edit; `previewWhole` asks the same of the confirmation of every
 * field at once, which names no field (D486). The edit is kept here, frozen, beside the answer's node.
 * `change` takes that node and nothing else, once, and sends the edit kept for it, so that what is sent is what the answer
 * is of. No caller gives an id; the one value a caller gives is a text that a person typed (`previewText`, D483), for the
 * label or the definition, which this module names itself (a key is made of the columns that the descriptor lists, by their nodes, `previewKey`, D489), and the evidence for either or for a confirmation. Each is refused
 * before anything is sent where the server would refuse it whatever the draft holds (`refusesText`), so that a token pasted
 * into the wrong field leaves by no request; what it would then store is compared with what was typed, as every edit is. A session's node read before a write of this page's to the held session
 * ended is read at the draft which that write left (`draftAt`), so that a person goes on from where they are.
 *
 * **An import (D473)** is two requests, each a member of its own. `upload` sends a chosen `File` to a dataset's
 * upload area, once for one `Importing`, after it fetched a CSRF token, so that a token the server drew anew does
 * not cost the file twice; `importUploaded` takes the root node of that answer and nothing else, once, and sends
 * the import of it. The import carries an attempt id and the upload none, since a repeat of it stores the same bytes
 * under the same name (D477). The upload's name is read from that node (`uploadAt`), in the era it was given in, so an import
 * never leaves after a lock, a new unlock included. The names that go with it are the ones `upload` was given,
 * kept here beside the node. The body has an upload's source, the file's name and, where a person gave one, the
 * release's: never `pack`, a path or a connection. An upload changes nothing that a read shows, so it is no turn of the
 * clock; an import is.
 *
 * **A re-import (D475)** is the same two requests, of an `Importing` that `reimporting` makes from what the file would
 * replace (`replaces`): that node alone names the dataset, the release that is replaced (`expected`) and the dataset's name,
 * and, where the file is to keep the one table's, the file's name too. The server publishes nothing over another release. The
 * body has these and the upload's source, and no answer to anything that a re-import asks: this page gives none.
 *
 * **The ones that send an id or a digest back, by provenance (D425, D465, D467).** `open`, `takeOver`,
 * `rejectProposal`, `preview`, `acceptProposal`, `change`, `queueAt`, `changes`, `publish` and `discard` each take one decoded node,
 * the one the id lives in (a dataset's state, its `session`, a queue's `proposals[]` element, a dataset state's
 * `labels[]` element, a listing of a draft's changes, a preview of an accept or an edit), and nothing else: no dataset, no
 * handle, no number. Each reads the node's `Origin` (`origin.ts`, stamped by `send` as the answer was decoded)
 * and refuses, sending nothing, a node without one (`node`: a copy, a literal, a node `exchange` decoded), one
 * of another operation or path (`origin`), or one of an earlier era (`stale`: decoded before a lock, a forget
 * or an unlock, or by another client); then reads the id from the member its feed names (`member`: no box
 * there), through the grammar (`id`: `ids.ts`'s `requestId`, the one maker of a `RequestId`): all of that is
 * `provenance.ts`'s `idAt`, **the one function that gives an id from a box's text** (`digestAt`, a digest),
 * which this module imports and calls alone, with the name of the flow's position (`"path:proposal"`), never a
 * feed (it imports no `textOf`, `requestId` or `originOf`: the lint refuses it, so that no member of this
 * closure, whatever is added, reads a box's digits). The route and the body are built here, under the dataset
 * the node's origin names. An opening's `release` is the manifest of the state's latest release; the
 * take-over's `expected` is the node's own `draft`; a discard's and a publish's `state` is its listing's, and its handle and
 * `expected` the hold's, which the listing must be of; an accept's proposal, its `content` and what names its
 * edits are its preview's, and its handle and `expected` the hold's, which the preview must be of; a preview's
 * `draft` is the hold's, and an answer of another session, draft or proposal is no answer; a handle goes to the
 * closure in the step of the epoch check, and never to the caller. A write whose outcome is unknown is never
 * sent again. One preview is out at a time in an era: the server works out one at a time for everyone (D466),
 * so that a second would be refused there.
 *
 * **What a write a screen sends answers (D464, D465).** `rejectProposal`, `open`, `takeOver`, `discard`, `publish`,
 * `change` and `acceptProposal` give a
 * `WriteOutcome`, whose words say what is known of the write itself and never of the client alone: `done`,
 * `refused`, `unknown` (`verdict.ts` judges the answer), `not-made`, `unsent`. No body of one is given. An import's
 * `done` and a publish's (D479) give besides the release it published, boxed by the walk; an upload's its answer's node (D473).
 * Each sends its node once at most in an era (`spent`): one more attempt needs a node of a later read. `withdraw` keeps
 * `Outcome`, and no screen reaches it until M5.5-act-c2 gives it this one (D464's split of M5.5-act;
 * `tests/gates/operator-seam.test.ts` holds the list).
 *
 * **The operator's name** is held as it was typed too, to be shown before a write that records it
 * (`recordedAs`): a `Whole`, made by `text.tsx`'s `wholeName`, dropped at a lock with the token.
 */
import { isServerNumber } from "./box";
import { type Carried, CSRF_FORM, type Credentials, send, type Sent, TOKEN_FORM, type Unknown } from "./client";
import type { components } from "./generated/openapi";
import * as routes from "./generated/routes";
import type { JsonOut } from "./json";
import { askedAt, descriptorAt, DIGEST_FORM, digestAt, extensionOf, idAt, latestOf, nameAt, nodesAt, pointerAt, sameId, uploadAt } from "./provenance";
import type { OperationId, Route } from "./route";
import { idOfAddress, kindOf, type Whole, wholeName } from "./text";
import { type Hold, holdOf, type Published, publishedOf, type Released, releasedOf, UNKNOWN, type Verdict, verdictOf, type Written } from "./verdict";

type Schemas = components["schemas"];

/** How long without a trusted input event locks the client: ten minutes, a client rule (D412,
 * D423; the server has no idle timeout). */
export const IDLE_LIMIT_MS = 10 * 60 * 1000;

/** How often the timer looks at the clocks while the client is unlocked: so that the lock shows
 * without a request (the check before every request is what holds the rule). */
export const IDLE_CHECK_MS = 15 * 1000;

/** The longest operator name, in code points (§5.1, D262). */
export const NAME_LIMIT = 200;

/** The longest name an import carries, the file's or the release's, in code points (the server's
 * `ImportRequest`). */
export const IMPORT_NAME_LIMIT = 4096;

/** The trusted input events that are activity: `input` too, since dictation and an input method's own window give text
 * without a key (D483). */
export const ACTIVITY_EVENTS = Object.freeze(["keydown", "pointerdown", "wheel", "touchstart", "input"] as const);

/** Why the client is locked: never unlocked yet, forgotten, idle, its token refused, too many
 * refused tokens from this address, the page hidden, or the page restored from the cache. */
export type LockReason = "start" | "forgotten" | "idle" | "token" | "failures" | "page" | "restored";

/** What the client refused before sending anything. For the flows that send an id or a digest back
 * (D425, D465): `node`, a value the client did not decode and stamp (a copy of a node, a literal, a
 * node `exchange` decoded, a box); `origin`, a node of another operation or path than the flow's
 * feed; `stale`, a node of an earlier era; `member`, a node without the box (or the
 * digest) the flow reads; `id`, a box whose text is no request id. `session`: a preview or a change
 * with no session held, or an opening where one is open; `busy`: a preview while another is out (D467). */
export type Invalid = "token" | "name" | "dataset" | "manifest" | "edits" | "session" | "busy" | "node" | "origin" | "stale" | "member" | "id";

/** Why the outcome of a request is not known: `client.ts`'s `Unknown`; `stale`, its answer came in a later
 * epoch; `repeated`, a write that may have arrived more than once (module docstring, D477); `session`, its answer
 * is of another curation session than the one it was asked of (D480). */
export type Lost = Unknown | "stale" | "repeated" | "session";

/** What the client refuses of an import before it sends anything (D473): `dataset`, an id not in its form;
 * `extension`, a file whose name ends in no format the server reads; `empty`, one of no bytes; `original`, `label`:
 * the file's name or the release's is one the server would refuse. */
export type NotImportable = "dataset" | "extension" | "empty" | "original" | "label";

/** An operation's outcome. `answer`: a 2xx and its decoded body; `refused`: any other status, with its refusals' codes, its body (for the screens'
 * words) and its `Retry-After` in whole seconds or `null` (D462); `locked`: the client is locked (nothing was sent, or the answer locked it); `unknown`:
 * the request may have reached the server and what it did is not known; `invalid`: refused
 * before sending. */
export type Outcome =
  | { readonly kind: "answer"; readonly status: number; readonly body: JsonOut }
  | { readonly kind: "refused"; readonly status: number; readonly codes: readonly string[]; readonly body: JsonOut; readonly retryAfter: number | null }
  | { readonly kind: "locked"; readonly reason: LockReason }
  | { readonly kind: "unknown"; readonly reason: Lost }
  | { readonly kind: "invalid"; readonly what: Invalid };

/** What is known of a write a screen sent (D464, D465): what its answer says (`verdict.ts`: `done`,
 * `refused` or `unknown`), and nothing of its body but a refusal's own words. `unknown` too where no answer
 * came in time (a lost, late, cut or oversized one, a lock while it was out) and where it may have arrived twice
 * (`Lost`, D477); `not-made`: it reached the server and was refused before anything ran, which locked the client
 * (`token`, its own 401; `failures`, too many refused tokens); `unsent`: nothing left the page (the client locked, a node sent once
 * already, one the client refuses, a discard, a publish or an accept of a session or a draft it does not hold, or one
 * whose node was asked for before a write ended). */
export type WriteOutcome =
  | Verdict
  | { readonly kind: "not-made"; readonly why: "token" | "failures" }
  | { readonly kind: "unsent"; readonly why: "locked" | "spent" | "not-held" | "behind" | Invalid | NotImportable };

/** What an import is of (D473): the dataset it makes, the file, the name the server is given for the file (its table
 * is named after it, and it is public) and the release's name, `null` where a person gave none. The file's own name says
 * the format alone, by its extension. */
export interface Importing {
  readonly dataset: string;
  readonly file: File;
  readonly original: string;
  readonly name: string | null;
}

/** What a re-import is of (D475): an import's, and `replaces`, the client's own node of what it would replace, which
 * names the dataset, the release it is to replace and the dataset's name. `reimporting` alone makes one that is offered. */
export interface Reimporting extends Importing {
  readonly name: string;
  readonly replaces: JsonOut;
}

/** Why the client makes no re-import over a release, whatever the file (D475): `node`, no node of this era of
 * what one would replace; `behind`; `importers`, an entry of the release names another importer than the core's own, and
 * `no-importer`, none names any; `not-whole`, the server left some of its tables out; `no-name`, no one name keeps the
 * dataset's label and name. */
export type NotReplaceable = "node" | "behind" | "importers" | "no-importer" | "not-whole" | "no-name";

/** Why it makes none of a file, beside that and what it refuses of any import: `table`, there is no one table whose name the
 * file could keep. */
export type NotReimportable = NotImportable | NotReplaceable | "table";

/** The importer of an uploaded file, as the entries of a release name it: the one a re-import from this page is by. */
const OWN_IMPORTER = "aibi.files";

/** What is known of an upload: a write's outcome, and once it is done the root node of its answer, which
 * `importUploaded` takes; `changed`: the server has as many bytes, and the browser no longer reads the file it was
 * given (`stillReads`), so that they may be of two versions of it. Whatever it is, nothing was imported. */
export type UploadOutcome = Exclude<WriteOutcome, { readonly kind: "done" }> | { readonly kind: "changed" } | { readonly kind: "done"; readonly uploaded: JsonOut };

/** What is known of an import: a write's outcome, and once it is done the release it published, boxed. */
export type ImportOutcome = Exclude<WriteOutcome, { readonly kind: "done" }> | { readonly kind: "done"; readonly published: Published };

/** What is known of a publish: a write's outcome, and once it is done the release it made, boxed (D479). */
export type PublishOutcome = Exclude<WriteOutcome, { readonly kind: "done" }> | { readonly kind: "done"; readonly released: Released };

/** An unlock's outcome: unlocked, or why not (the CSRF answer is never given). */
export type Unlocked =
  | { readonly kind: "unlocked" }
  | { readonly kind: "refused"; readonly status: number; readonly codes: readonly string[] }
  | { readonly kind: "locked"; readonly reason: LockReason }
  | { readonly kind: "unknown"; readonly reason: Lost }
  | { readonly kind: "invalid"; readonly what: Invalid };

/** The edits a browser's change carries (D481), one at a time and each made here alone, from what a draft holds: a removal
 * and a confirmation of one field, a confirmation of every field of a descriptor, which names none (D486), and a label or a
 * definition that a person typed (D483), or a table's key, chosen from its columns (D489). `remove_descriptor` is asked for as a whole confirmation is (D487), and an accept goes through `acceptProposal` alone, which takes the preview's node (D425, D467). */
type Edit = Schemas["RemoveField"] | Schemas["RemoveDescriptor"] | Schemas["Confirm"] | (Schemas["SetField"] & ({ readonly pointer: TypedPointer; readonly value: string } | { readonly pointer: typeof KEY; readonly value: readonly string[] | null }));

/** The field of a table that has its key (D489). */
const KEY = "/fields/primary_key";

/** The fields whose text a person types here (D483), and the most code points of each, and of an evidence: the server's own. */
export const TYPED_LIMITS = Object.freeze({ "/label": 4096, "/definition": 10_000, evidence: 10_000 } as const);
export type TypedPointer = Exclude<keyof typeof TYPED_LIMITS, "evidence">;

/** Why the server would refuse a typed text, whatever the draft holds: `empty`; `long`, over its bound; `code`, one that holds
 * half a character or one that Unicode keeps for no text; `secret`, one that holds a token's or a handle's form. */
export type Untypable = "empty" | "long" | "code" | "secret";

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

/** Whether a text is one that `found` finds, as written or percent-decoded up to three times (the server's
 * `_decodings`). */
function decodedHolds(text: string, found: (value: string) => boolean): boolean {
  let value = text;
  for (let step = 0; step <= SECRET_DECODINGS; step += 1) {
    if (found(value)) {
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

/** Whether a text holds a token's or a handle's shape standing alone (the server's `holds_secret`). */
const holdsSecret = (text: string): boolean => decodedHolds(text, (value) => SECRET_ALONE.test(value));

/** Why a text that a person gave is not one the server takes, or `null`: it takes 1 to `limit` code points, no lone surrogate
 * and no noncharacter (its `is_text`), no secret's shape, and not the token held, inside a longer word either (its
 * `holds_token_of`). Anything else, a line feed or a bidi control, it takes as it is. */
function untypable(text: string, limit: number, token: string | null): Untypable | null {
  if (text === "") {
    return "empty";
  }
  if (holdsSecret(text) || (token !== null && decodedHolds(text, (value) => value.includes(token)))) {
    return "secret";
  }
  return /[\p{Surrogate}\p{Noncharacter_Code_Point}]/u.test(text) ? "code" : Array.from(text).length > limit ? "long" : null;
}

/** Whether a name an import carries is one the server takes. */
const validImportName = (name: string, token: string | null): boolean => untypable(name, IMPORT_NAME_LIMIT, token) === null;

/** The name with the file's extension after it, where it does not end so: the server names the file's table after the
 * name less its last ending, puts the extension there and bounds that too. This is never shorter than that. */
const withExtension = (original: string, extension: string): string => (original.toLowerCase().endsWith(`.${extension}`) ? original : `${original}.${extension}`);

/** What of an import the client refuses before it sends anything, or `null`: a gigabyte is not sent for a name that
 * the server refuses afterwards. `token` is the one held, if any. */
function refusedOf({ dataset, file, original, name }: Importing, token: string | null): NotImportable | null {
  if (idOfAddress(dataset) === null) {
    return "dataset";
  }
  const extension = extensionOf(file.name);
  if (extension === null) {
    return "extension";
  }
  if (file.size === 0) {
    return "empty";
  }
  if (!validImportName(original, token) || !validImportName(withExtension(original, extension), token)) {
    return "original";
  }
  return name === null || validImportName(name, token) ? null : "label";
}

/** Whether the browser still reads the file as it was chosen, asked by a byte of it; `false` too once `signal` has
 * ended the wait. The browser compares the file's time with the one it had when it was chosen each time it opens it,
 * and not while it reads it, so that a file overwritten in place while it was sent has been read as a mixture of its
 * two versions, of the size it had, and is told apart only by opening it once more. Not one whose time did not move: it was put back, or a program wrote
 * through a memory map. */
async function stillReads(file: File, signal: AbortSignal): Promise<boolean> {
  const ended = new Promise<boolean>((resolve) => {
    signal.addEventListener("abort", () => {
      resolve(false);
    });
  });
  const read = file.slice(0, 1).arrayBuffer();
  return !signal.aborted && Promise.race([ended, read.then(() => true, () => false)]);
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

/** Whether a verdict says that a hold its write carried is the session's no more, or may not be. */
const loses = (verdict: Verdict): boolean => verdict.kind === "unknown" || (verdict.kind === "refused" && verdict.refusals.some((refusal) => LOST.includes(kindOf(refusal.code, "RefusalCode"))));

/** Whether the edits that an answer is of are this one alone, member for member. */
function isOf(edit: Edit, listed: JsonOut | undefined): boolean {
  const [only = null] = isList(listed) && listed.length === 1 ? listed : [];
  const asked = Object.entries(edit);
  const same = (given: JsonOut | undefined, value: string | readonly string[] | null): boolean => (value === null || typeof value === "string" ? given === value : isList(given) && given.length === value.length && value.every((one, index) => given[index] === one));
  return typeof only === "object" && only !== null && Object.keys(only).length === asked.length && asked.every(([name, value]) => same(member(only, name), value));
}

/** That nothing was sent, and why. */
const unsent = <Why extends Extract<WriteOutcome, { readonly kind: "unsent" }>["why"]>(why: Why): { readonly kind: "unsent"; readonly why: Why } => ({ kind: "unsent", why });

/** What a rejection's verdict makes of a hold: nothing. */
const keep = (): void => undefined;

/** The refusals that say that the hold a write carried is no longer the session's. */
const LOST: readonly (string | null)[] = ["CONFLICT", "NO_SESSION"];

/** What `perform` gives for each way a request can end, each made in the step of the epoch check. */
interface Ends<Given> {
  /** An answer, of this epoch: the one place an operation writes to the closure. `again`: it is to the
   * request sent once more after `CSRF_REQUIRED`. */
  readonly answered: (sent: Exclude<Sent, { readonly kind: "unknown" }>, again: boolean) => Given;
  /** No answer, one of an earlier epoch, or that the write came before. */
  readonly unknown: (reason: Lost) => Given;
  /** Locked before anything was sent. */
  readonly locked: (reason: LockReason) => Given;
  /** The CSRF token was refused and no other was fetched: why. */
  readonly unfetched: (outcome: Outcome) => Given;
  /** A write's refusal of the request sent again: nothing is known of it, yet it still says what it says of
   * the hold (D423, D465). */
  readonly refusedAgain?: Commit;
}

/** The ends of a write: a CSRF token that was not fetched is an unknown outcome (`write`). */
type WriteEnds<Given> = Omit<Ends<Given>, "unfetched">;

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
  /** Whether the client holds the session a node shows, at the draft it shows (never the handle): the
   * `session` of a dataset state, a listing of a draft's changes, a descriptor of it or a preview of an accept or an edit,
   * of this era (D465, D481). */
  readonly held: (node: JsonOut) => boolean;
  /** Whether a write to a node's dataset ended after the node was asked for, or is out (D465); `false` for a
   * value that is no node of this era. */
  readonly behind: (node: JsonOut) => boolean;
  /** Listen on the page: the idle lock's events, `pagehide` and `pageshow`. */
  readonly install: (targets: Targets) => void;
  readonly datasets: () => Promise<Outcome>;
  readonly dataset: (dataset: string) => Promise<Outcome>;
  readonly queue: (dataset: string) => Promise<Outcome>;
  /** Open a curation session on a dataset (D467): `state` is a dataset state this client read (`dataset`) that
   * shows no session, once in an era; the request names the manifest of its latest release. */
  readonly open: (state: JsonOut) => Promise<WriteOutcome>;
  /** Read what the open session's draft changes (D463), its first page: `session` is the `session` node of a
   * dataset state this client read. */
  readonly changes: (session: JsonOut) => Promise<Outcome>;
  /** Read which descriptors the open session's draft holds (D471, D480): the first part of the list, or the one after
   * `before`, a part this client read; `session` as `changes` takes it. */
  readonly descriptors: (session: JsonOut, before: JsonOut) => Promise<Outcome>;
  /** Read one of them, whole (D471, D480): `listed` is an element of the `descriptors` of a part this client read, or one of a
   * queue or of a draft's changes that names a descriptor (D481). */
  readonly descriptor: (session: JsonOut, listed: JsonOut) => Promise<Outcome>;
  /** End the session this client holds, publishing nothing (D465): `listing` is a listing of its draft's
   * changes this client read (`changes`), once in an era. */
  readonly discard: (listing: JsonOut) => Promise<WriteOutcome>;
  /** Publish the draft of the session this client holds as the dataset's next release (D479): `listing` is a listing
   * of its draft's changes this client read (`changes`), once in an era. It is sent with the listing's `state`, so that
   * the server publishes nothing but what was listed (D468). */
  readonly publish: (listing: JsonOut) => Promise<PublishOutcome>;
  readonly withdraw: (dataset: string, manifest: string) => Promise<Outcome>;
  /** Take over the open session of a dataset (D415, D425): `session` is the `session` node of a
   * dataset state this client read (`dataset`), the freshest it has, once in an era; the request names its
   * id and the draft it shows. A 409 is the outcome, never sent again: read the state afresh. */
  readonly takeOver: (session: JsonOut) => Promise<WriteOutcome>;
  /** Reject an open proposal: an element of a queue's `proposals` this client read, once in an era. */
  readonly rejectProposal: (proposal: JsonOut) => Promise<WriteOutcome>;
  /** Read what accepting a proposal into the session this client holds would change of its draft (D466): an
   * element of a queue's `proposals` this client read. One at a time. */
  readonly preview: (proposal: JsonOut) => Promise<Outcome>;
  /** Accept a proposal into the session this client holds (D467): `preview` is what `preview` gave, once in an
   * era, of the session and the draft held. */
  readonly acceptProposal: (preview: JsonOut) => Promise<WriteOutcome>;
  /** Read what confirming or removing a field would change of the draft of the session this client holds (D471, D481):
   * `shown` is a descriptor of that draft this client read (`descriptor`), and `field` an element of its `fields`; `evidence`
   * is what a person typed for a confirmation, `null` for none (D483). One at a time, with `preview`. */
  readonly previewEdit: (op: "confirm" | "remove", shown: JsonOut, field: JsonOut, evidence: string | null) => Promise<Outcome>;
  /** The same of the confirmation of every field of a descriptor at once (D486). */
  readonly previewWhole: (op: "confirm" | "remove_descriptor", shown: JsonOut) => Promise<Outcome>;
  /** The same of a label or a definition that a person typed, `text`, with evidence or none (D483). */
  readonly previewText: (pointer: "/label" | "/definition", shown: JsonOut, text: string, evidence: string | null) => Promise<Outcome>;
  /** The same of a table's key (D489): of the `columns` that a descriptor of the draft lists, each once and in this order, or
   * `null`, that the table has none. */
  readonly previewKey: (shown: JsonOut, columns: readonly JsonOut[] | null) => Promise<Outcome>;
  /** Why the server would refuse a typed text, whatever the draft holds, `null` for nothing (D483): `previewEdit` and
   * `previewText` ask the same. */
  readonly refusesText: (of: keyof typeof TYPED_LIMITS, text: string) => Untypable | null;
  /** Change the draft by the one edit a preview is of (D481): `preview` is what `previewEdit`, `previewWhole`, `previewText` or `previewKey` gave, once in an era, of
   * the session and the draft held. */
  readonly change: (preview: JsonOut) => Promise<WriteOutcome>;
  /** What the client would refuse of an import before it sends anything, `null` for nothing (D473): `upload` asks the
   * same. */
  readonly refuses: (importing: Importing) => NotImportable | null;
  /** Read what a re-import of a dataset would replace (D472): its latest published release, as of one moment. */
  readonly replaces: (dataset: string) => Promise<Outcome>;
  /** Why no file is re-imported over the release that `replaces`, an answer of this era, shows, whatever the file (D475); `null`
   * where one can be. */
  readonly replaceable: (replaces: JsonOut) => NotReplaceable | null;
  /** The re-import of a file over the release that `replaces`, an answer of this era, shows (D475), or why there is none:
   * of its dataset, under the one name that keeps that dataset's label and name, with the file's name for the server, which
   * is shown and sent as it is given here: `original`, or for `null` the release's one table's and the file's ending. */
  readonly reimporting: (replaces: JsonOut, file: File, original: string | null) => Reimporting | NotReimportable;
  /** Send a file to a dataset's upload area, the first half of an import (D473), once for one `Importing` in an
   * era: `uploaded` is what `importUploaded` takes. */
  readonly upload: (importing: Importing | Reimporting) => Promise<UploadOutcome>;
  /** Import what was uploaded, publishing a release of the dataset (D473), or the one after the release that what it was
   * uploaded for would replace (D475): `uploaded` is the `uploaded` of an `upload` of this era, once. Its request leaves in the step that calls this, or not at all. */
  readonly importUploaded: (uploaded: JsonOut) => Promise<ImportOutcome>;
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
  const sessions = new Map<string, Hold>();
  let epoch = 0;
  // The era: an object each epoch replaces, which `send` records a 2xx answer's feeding nodes
  // under, so that a node of an earlier epoch (or of another client) is never this era's (D425).
  let era: object = Object.freeze({});
  // The nodes a write was sent with in this era: each once.
  let spent = new WeakSet();
  // The names each upload of this era was sent with, by its answer's node.
  let uploads = new WeakMap<object, Pick<Importing, "original" | "name"> & { readonly replaces: JsonOut }>();
  // The edit each answer of this era to what one would change is of, by the answer's node.
  let previewed = new WeakMap<object, Edit>();
  // The preview that is out in this era, by a mark of its own.
  let previewing: object | null = null;
  // The clock (module docstring): the turn, each write that is out, and the turn of the last end of a write
  // to each dataset.
  let turn = 0;
  const outs = new Set<{ readonly dataset: string }>();
  const ended = new Map<string, number>();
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
    uploads = new WeakMap();
    previewed = new WeakMap();
    previewing = null;
    controller.abort();
    controller = new AbortController();
  }

  function lock(reason: LockReason): void {
    nextEpoch();
    held = null;
    sessions.clear();
    ended.clear();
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

  /** The ends of a request whose caller is given an `Outcome`: `commit` writes to the closure. */
  function outcomes(commit: Commit): Ends<Outcome> {
    return {
      answered: (sent) => commit(settled(sent)),
      unknown: (reason) => ({ kind: "unknown", reason }),
      locked: (reason) => ({ kind: "locked", reason }),
      unfetched: (outcome) => outcome,
      refusedAgain: commit,
    };
  }

  /** The ends of a write a screen sent (D464, D465): `settled` decides the locks (its own 401, its own
   * `token_failures`), `verdictOf` the rest, and `commit` is what the verdict makes of the hold, given the
   * answer's body, in the same step; a write of an earlier epoch commits nothing. */
  function written(write: Written, commit: (verdict: Verdict, body: JsonOut) => void): WriteEnds<WriteOutcome> {
    const at = epoch;
    return {
      answered: (sent) => {
        const outcome = settled(sent);
        if (outcome.kind === "locked") {
          return { kind: "not-made", why: outcome.reason === "token" ? "token" : "failures" };
        }
        const verdict = outcome.kind === "answer" || outcome.kind === "refused" ? verdictOf(write, outcome.status, outcome.body, outcome.kind === "refused" ? outcome.retryAfter : null) : UNKNOWN;
        commit(verdict, outcome.kind === "answer" ? outcome.body : null);
        return verdict;
      },
      unknown: () => {
        if (at === epoch) {
          commit(UNKNOWN, null);
        }
        return UNKNOWN;
      },
      locked: () => ({ kind: "unsent", why: "locked" }),
    };
  }

  /** An upload whose CSRF token was not fetched, before it was sent or once the server refused the one it had: it made
   * nothing, so what stopped it is told, as the upload's own answer would be (D473). */
  function unfetchedUpload(write: Written, stopped: Outcome): Exclude<WriteOutcome, { readonly kind: "done" }> {
    if (stopped.kind === "locked" && (stopped.reason === "token" || stopped.reason === "failures")) {
      return { kind: "not-made", why: stopped.reason };
    }
    const verdict = stopped.kind === "refused" ? verdictOf(write, stopped.status, stopped.body, stopped.retryAfter) : UNKNOWN;
    return verdict.kind === "done" ? { kind: "unknown" } : verdict;
  }

  /** `perform`, for a write (module docstring, the clock): it is out until its end, and its end is a turn
   * where it may have changed something, both in the step that settles it. Sent once more after `CSRF_REQUIRED`,
   * only its being done is known (module docstring, D477): a refusal still locks where one does (`settled`), and
   * a change's `CONFLICT` or `NO_SESSION` still drops the hold. */
  async function write<O extends OperationId, Given extends { readonly kind: string }>(route: Route<O>, dataset: string, ends: WriteEnds<Given>, ...given: Carried<O>): Promise<Given> {
    const mark = Object.freeze({ dataset });
    const end = (found: Given, changed: boolean): Given => {
      outs.delete(mark);
      if (changed) {
        turn += 1;
        // Locked, the page has no node of this era, and none that a later unlock reads was asked for before.
        if (held !== null) {
          ended.set(dataset, turn);
        }
      }
      return found;
    };
    outs.add(mark);
    try {
      return await perform(
        route,
        {
          answered: (sent, again) => {
            if (again && (sent.kind === "unauthorized" || sent.answer.status < 200 || sent.answer.status > 299)) {
              // Called first: it locks, with or without a hold to see to.
              const refused = settled(sent);
              ends.refusedAgain?.(refused);
              return end(ends.unknown("repeated"), true);
            }
            const found = ends.answered(sent, again);
            return end(found, found.kind !== "locked" && found.kind !== "not-made");
          },
          unknown: (reason) => end(ends.unknown(reason), true),
          locked: (reason) => end(ends.locked(reason), false),
          unfetched: (outcome) => end(ends.unknown(outcome.kind === "unknown" ? outcome.reason : "repeated"), true),
        },
        ...given,
      );
    } finally {
      outs.delete(mark);
    }
  }

  /** The CSRF token, fetched with `found`'s token and name, in epoch `at`: the token, or the
   * outcome that stopped it. `commit` is given the token in the same step as the epoch check (no
   * `await` between them), and is the one place it is written to the closure. */
  async function fetchCsrf(
    found: { readonly token: string; readonly operator: string },
    at: number,
    signal: AbortSignal,
    commit: (csrf: string) => void,
  ): Promise<string | Outcome> {
    const sent = await send(routes.csrf(), { token: found.token, operator: found.operator, csrf: null }, signal, { era, turn });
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
   * token again and send it once more, under another attempt id. An answer of an earlier epoch is dropped,
   * unread, and `ALREADY_SENT` says that nothing is known (module docstring, D477). Every
   * other answer goes through `ends.answered` in the same step as the epoch check (no `await` between
   * them), and that is the one place an operation writes to the closure (a handle, a draft),
   * so that no lock can come between the check and the write. */
  async function perform<O extends OperationId, Given>(route: Route<O>, ends: Ends<Given>, ...given: Carried<O>): Promise<Given> {
    const found = held;
    if (found === null || checkIdle()) {
      return ends.locked(current.reason ?? "start");
    }
    const at = epoch;
    const tag = era;
    const { signal } = controller;
    let sent = await send(route, credentialsOf(found, found.csrf), signal, { era: tag, turn }, ...given);
    for (let attempt = 0; ; attempt += 1) {
      if (at !== epoch) {
        return ends.unknown(sent.kind === "unknown" ? sent.reason : "stale");
      }
      if (sent.kind === "unknown") {
        return ends.unknown(sent.reason);
      }
      if (sent.kind === "answer" && sent.answer.status === 409 && refusals(sent.answer.body).codes.includes("ALREADY_SENT")) {
        return ends.unknown("repeated");
      }
      if (attempt > 0 || sent.kind === "unauthorized" || sent.answer.status !== 403 || !refusals(sent.answer.body).codes.includes("CSRF_REQUIRED")) {
        return ends.answered(sent, attempt > 0);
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
      sent = await send(route, credentialsOf(found, fresh), signal, { era: tag, turn }, ...given);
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

  /** Drop a dataset's hold if it is still `session` (not one made since). */
  function drop(dataset: string, session: Hold): void {
    if (sessions.get(dataset) === session) {
      sessions.delete(dataset);
    }
  }

  /** The hold a node shows, by its session's number and its draft, or `null` (`held`). */
  function holding(node: JsonOut): Hold | null {
    const positions = ["TakeOver.expected", "SessionEnd.expected", "SessionChange.expected", "EditsPreviewRequest.draft"] as const;
    for (const position of positions) {
      const shown = digestAt(node, position, era);
      if (typeof shown !== "string") {
        const hold = sessions.get(shown.dataset);
        return hold?.draft === shown.digest && sameId(member(shown.node, "session") ?? null, hold.session) ? hold : null;
      }
    }
    return null;
  }

  /** Whether a write to a node's dataset ended after the node's request left, or is out (`behind`). */
  function isBehind(node: JsonOut): boolean {
    const asked = askedAt(node, era);
    return asked !== null && ((ended.get(asked.dataset) ?? 0) > asked.turn || [...outs].some((one) => one.dataset === asked.dataset));
  }

  /** What a re-import is sent with, from what it would replace (D475): the release's manifest and the dataset's name; or why
   * it is not sent. */
  function replacing(replaces: JsonOut) {
    const release = digestAt(replaces, "ReimportRequest.expected", era);
    if (typeof release === "string") {
      return release;
    }
    const named = nameAt(replaces, "ReimportRequest.name", era);
    return isBehind(replaces) ? "behind" : typeof named === "string" ? "no-name" : { dataset: release.dataset, expected: release.digest, name: named.name };
  }

  /** The same of a release that a file can replace whole, from this page (D475): of the core's own importer, and with every table of
   * it in the answer. What it came from is asked before its name, which would not be the way to go on with another importer's. */
  function replacingAll(replaces: JsonOut) {
    const sent = replacing(replaces);
    if (typeof sent === "string" && sent !== "no-name") {
      return sent === "behind" ? sent : "node";
    }
    const importers = member(replaces, "importers");
    if (!Array.isArray(importers) || importers.length !== 1 || importers[0] !== OWN_IMPORTER) {
      return Array.isArray(importers) && importers.length === 0 ? "no-importer" : "importers";
    }
    return member(replaces, "tables_truncated") === undefined ? sent : "not-whole";
  }

  /** What a write that ends the session held is sent with, from a listing of its draft's changes: the dataset and the
   * node it is of, the body, and what its verdict makes of the hold; or why nothing is sent. */
  function ending(listing: JsonOut) {
    const found = digestAt(listing, "SessionEnd.state", era);
    if (typeof found === "string") {
      return unsent(found);
    }
    const { dataset, digest: state, node } = found;
    if (spent.has(node)) {
      return unsent("spent");
    }
    const hold = holding(listing);
    if (hold === null) {
      return unsent("not-held");
    }
    if (isBehind(listing)) {
      return unsent("behind");
    }
    const settle = (verdict: Verdict): void => {
      if (verdict.kind === "done" || loses(verdict)) {
        drop(dataset, hold);
      }
    };
    return { kind: "ending", dataset, node, settle, body: { handle: hold.handle, expected: hold.draft, state } } as const;
  }

  /** A read; an answer that names another of the `asked` members than was asked for is not that read's, and nothing of it
   * is given (one that names none is no answer of its shape, which the walk says). */
  async function read(make: () => Route, asked: Readonly<Record<string, string>> = {}, of: JsonOut = null): Promise<Outcome> {
    const other = (body: JsonOut): boolean => Object.entries(asked).some(([name, value]) => (member(body, name) ?? value) !== value);
    // Two sessions can have one draft: one that has changed nothing has its base's.
    const elsewhere = (body: JsonOut): boolean => {
      const asking = member(of, "session");
      return asking !== undefined && !sameId(member(body, "session") ?? asking, asking);
    };
    const route = routed(make);
    return route === null
      ? { kind: "invalid", what: "dataset" }
      : perform(
          route,
          outcomes((outcome) => (outcome.kind !== "answer" ? outcome : other(outcome.body) ? { kind: "unknown", reason: "undecodable" } : elsewhere(outcome.body) ? { kind: "unknown", reason: "session" } : outcome)),
        );
  }

  /** What a change of the draft held is sent with, from a preview of it: the dataset and the node it is of, the digests it
   * names, the hold, and what its verdict makes of that: a change that was made gives the hold its draft; or why nothing
   * is sent. */
  function changing(preview: JsonOut) {
    const edits = digestAt(preview, "SessionChange.edits_content", era);
    const state = digestAt(preview, "SessionChange.state", era);
    if (typeof edits === "string") {
      return unsent(edits);
    }
    if (typeof state === "string") {
      return unsent(state);
    }
    const { dataset, node } = state;
    if (spent.has(node)) {
      return unsent("spent");
    }
    const hold = holding(preview);
    if (hold === null) {
      return unsent("not-held");
    }
    if (isBehind(preview)) {
      return unsent("behind");
    }
    const route = routed(() => routes.change({ dataset }));
    if (route === null) {
      return unsent("dataset");
    }
    const settle = (verdict: Verdict, body: JsonOut): void => {
      const draft = verdict.kind === "done" ? text(body, "draft", DIGEST_FORM) : null;
      if (draft !== null) {
        hold.draft = draft;
      } else if (loses(verdict)) {
        drop(dataset, hold);
      }
    };
    return { kind: "changing", dataset, node, route, settle, body: { handle: hold.handle, expected: hold.draft, state: state.digest, edits_content: edits.digest } } as const;
  }

  /** Ask what a change would do to the draft held, one such question at a time; an answer that is not `same` as was asked
   * is no answer, nor is one of another session than the one held, which is said (`read`). */
  async function ask<O extends "accept_preview" | "edits_preview">(route: Route<O> | null, session: JsonOut, same: (body: JsonOut) => boolean, ...given: Carried<O>): Promise<Outcome> {
    if (previewing !== null) {
      return { kind: "invalid", what: "busy" };
    }
    if (route === null) {
      return { kind: "invalid", what: "dataset" };
    }
    const mark = Object.freeze({});
    previewing = mark;
    try {
      return await perform(route, outcomes((outcome) => (outcome.kind !== "answer" ? outcome : !same(outcome.body) || member(outcome.body, "session") === undefined ? { kind: "unknown", reason: "undecodable" } : sameId(member(outcome.body, "session") ?? null, session) ? outcome : { kind: "unknown", reason: "session" })), ...given);
    } finally {
      if (previewing === mark) {
        previewing = null;
      }
    }
  }

  const refusedText = (of: keyof typeof TYPED_LIMITS, text: string): Untypable | null => untypable(text, TYPED_LIMITS[of], held?.token ?? null);

  /** Ask what one edit of a descriptor of the draft held would change; `make` builds it of the descriptor's id. */
  async function askEdit(shown: JsonOut, evidence: string | null, make: (descriptor: string) => Edit): Promise<Outcome> {
    const of = descriptorAt(shown, "Edit.descriptor", era);
    const drafted = digestAt(shown, "EditsPreviewRequest.draft", era);
    if (typeof of === "string") {
      return { kind: "invalid", what: of };
    }
    if (typeof drafted === "string") {
      return { kind: "invalid", what: drafted };
    }
    const hold = holding(shown);
    if (hold === null) {
      return { kind: "invalid", what: "session" };
    }
    const { dataset, descriptor } = of;
    const { session, draft } = hold;
    const made = make(descriptor);
    const removes = made.op === "remove" || made.op === "remove_descriptor";
    if (evidence !== null && (removes || refusedText("evidence", evidence) !== null)) {
      return { kind: "invalid", what: "edits" };
    }
    const edit: Edit = Object.freeze(evidence === null || removes ? made : { ...made, evidence });
    return ask(
      routed(() => routes.edits_preview({ dataset })),
      session,
      (body) => {
        const same = member(body, "dataset") === dataset && member(body, "draft") === draft && isOf(edit, member(body, "edits"));
        if (same && typeof body === "object" && body !== null) {
          previewed.set(body, edit);
        }
        return same;
      },
      { draft, edits: [edit] },
    );
  }

  /** The draft a session's node is read at: the one it shows, or, where this page holds that session and a write of its own
   * ended since, the one that write left, so that a person goes on from there (D481). */
  function draftAt(found: { readonly dataset: string; readonly digest: string; readonly node: JsonOut }): string {
    const hold = sessions.get(found.dataset);
    return hold !== undefined && isBehind(found.node) && sameId(member(found.node, "session") ?? null, hold.session) ? hold.draft : found.digest;
  }

  /** What the verdict on an opening or a take-over makes of a dataset's hold: the one its answer gives; none
   * where nothing is known, since the session may be one this page has no handle of. */
  function handed(dataset: string): (verdict: Verdict, body: JsonOut) => void {
    return (verdict, body) => {
      const hold = verdict.kind === "done" ? holdOf(body) : null;
      if (hold !== null) {
        sessions.set(dataset, hold);
      } else if (verdict.kind === "unknown") {
        sessions.delete(dataset);
      }
    };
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
    held: (node) => holding(node) !== null,
    behind: isBehind,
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
    replaces: (dataset) => read(() => routes.replaces({ dataset }), { dataset }),
    queue: (dataset) => read(() => routes.queue({ dataset }, {})),
    async open(state) {
      const release = latestOf(state);
      const found = digestAt(release, "OpenRequest.release", era);
      // A state of this era alone: a copy of one could say of its session what it liked.
      const known = askedAt(state, era) !== null;
      if (typeof found === "string") {
        return { kind: "unsent", why: known && release === null ? "member" : found };
      }
      if (!known) {
        return { kind: "unsent", why: "node" };
      }
      const { dataset, digest, node } = found;
      if (spent.has(node)) {
        return { kind: "unsent", why: "spent" };
      }
      if (member(state, "session") !== null) {
        return { kind: "unsent", why: "session" };
      }
      if (isBehind(state)) {
        return { kind: "unsent", why: "behind" };
      }
      const route = routed(() => routes.open_session({ dataset }));
      if (route === null) {
        return { kind: "unsent", why: "dataset" };
      }
      spent.add(node);
      return write(route, dataset, written({ operation: "open", dataset, node }, handed(dataset)), { release: digest });
    },
    async changes(session) {
      const found = digestAt(session, "query:draft", era);
      if (typeof found === "string") {
        return { kind: "invalid", what: found };
      }
      const { dataset } = found;
      const draft = draftAt(found);
      return read(() => routes.session_changes({ dataset }, { draft }), { dataset, draft }, found.node);
    },
    async descriptors(session, before) {
      const found = digestAt(session, "query:draft", era);
      if (typeof found === "string") {
        return { kind: "invalid", what: found };
      }
      const after = before === null ? null : descriptorAt(before, "query:after", era);
      if (typeof after === "string") {
        return { kind: "invalid", what: after };
      }
      const { dataset } = found;
      const draft = draftAt(found);
      if (after !== null && after.dataset !== dataset) {
        return { kind: "invalid", what: "origin" };
      }
      const query = after === null ? { draft } : { draft, after: after.descriptor };
      return read(() => routes.session_descriptors({ dataset }, query), { dataset, draft }, found.node);
    },
    async descriptor(session, listed) {
      const found = digestAt(session, "query:draft", era);
      if (typeof found === "string") {
        return { kind: "invalid", what: found };
      }
      const named = descriptorAt(listed, "path:descriptor", era);
      if (typeof named === "string") {
        return { kind: "invalid", what: named };
      }
      const { dataset } = found;
      const draft = draftAt(found);
      const { descriptor } = named;
      if (named.dataset !== dataset) {
        return { kind: "invalid", what: "origin" };
      }
      return read(() => routes.session_descriptor({ dataset, descriptor }, { draft }), { dataset, draft, descriptor }, found.node);
    },
    async discard(listing) {
      const end = ending(listing);
      if (end.kind === "unsent") {
        return end;
      }
      const { dataset, node, settle, body } = end;
      const route = routed(() => routes.discard({ dataset }));
      if (route === null) {
        return unsent("dataset");
      }
      spent.add(node);
      return write(route, dataset, written({ operation: "discard", dataset, node }, settle), body);
    },
    async publish(listing) {
      const end = ending(listing);
      if (end.kind === "unsent") {
        return end;
      }
      const { dataset, node, settle, body } = end;
      const route = routed(() => routes.publish({ dataset }));
      if (route === null) {
        return unsent("dataset");
      }
      spent.add(node);
      const kept: { released: Released | null } = { released: null };
      const commit = (verdict: Verdict, answer: JsonOut): void => {
        kept.released = verdict.kind === "done" ? releasedOf(answer) : null;
        settle(verdict);
      };
      const outcome = await write(route, dataset, written({ operation: "publish", dataset, node }, commit), body);
      if (outcome.kind !== "done") {
        return outcome;
      }
      return kept.released === null ? { kind: "unknown" } : { kind: "done", released: kept.released };
    },
    async withdraw(dataset, manifest) {
      const route = routed(() => routes.withdraw({ dataset }));
      if (route === null) {
        return { kind: "invalid", what: "dataset" };
      }
      if (!isText(manifest) || !DIGEST_FORM.test(manifest)) {
        return { kind: "invalid", what: "manifest" };
      }
      return write(route, dataset, outcomes(asIs), { release: manifest });
    },
    async takeOver(session) {
      const found = idAt(session, "TakeOver.session", era);
      if (typeof found === "string") {
        return { kind: "unsent", why: found };
      }
      const shown = digestAt(session, "TakeOver.expected", era);
      if (typeof shown === "string") {
        return { kind: "unsent", why: shown };
      }
      const { dataset, id, node } = found;
      const route = routed(() => routes.take_over({ dataset }));
      if (route === null) {
        return { kind: "unsent", why: "dataset" };
      }
      if (spent.has(node)) {
        return { kind: "unsent", why: "spent" };
      }
      if (isBehind(session)) {
        return { kind: "unsent", why: "behind" };
      }
      spent.add(node);
      return write(route, dataset, written({ operation: "take_over", dataset, node }, handed(dataset)), { session: id, expected: shown.digest });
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
      return write(route, dataset, written({ operation: "reject", dataset, node }, keep), {});
    },
    async preview(proposal) {
      const found = idAt(proposal, "path:proposal", era);
      if (typeof found === "string") {
        return { kind: "invalid", what: found };
      }
      const { dataset, id, node } = found;
      const hold = sessions.get(dataset);
      if (hold === undefined) {
        return { kind: "invalid", what: "session" };
      }
      const { session, draft } = hold;
      return ask(
        routed(() => routes.accept_preview({ dataset, proposal: id }, { draft })),
        session,
        (body) => member(body, "dataset") === dataset && member(body, "draft") === draft && sameId(member(member(body, "proposal"), "id") ?? null, node["id"] ?? null),
      );
    },
    async acceptProposal(preview) {
      const found = idAt(member(preview, "proposal") ?? null, "Accept.proposal", era);
      const content = digestAt(preview, "Accept.content", era);
      if (typeof found === "string") {
        return unsent(found);
      }
      if (typeof content === "string") {
        return unsent(content);
      }
      const change = changing(preview);
      if (change.kind === "unsent") {
        return change;
      }
      const { dataset, node, route, settle, body } = change;
      spent.add(node);
      return write(route, dataset, written({ operation: "accept", dataset, node }, settle), { ...body, edits: [{ op: "accept", proposal: found.id, content: content.digest }] });
    },
    async previewEdit(op, shown, field, evidence) {
      const at = pointerAt(field, era);
      if (typeof at === "string") {
        return { kind: "invalid", what: at };
      }
      if (!nodesAt(shown, "fields[]").includes(at.node)) {
        return { kind: "invalid", what: "origin" };
      }
      return askEdit(shown, evidence, (descriptor) => (op === "confirm" ? { op, descriptor, pointers: Object.freeze([at.pointer]) } : { op, descriptor, pointer: at.pointer }));
    },
    async previewWhole(op, shown) {
      return askEdit(shown, null, (descriptor) => ({ op, descriptor }));
    },
    async previewText(pointer, shown, text, evidence) {
      return refusedText(pointer, text) === null ? askEdit(shown, evidence, (descriptor) => ({ op: "set", descriptor, pointer, value: text })) : { kind: "invalid", what: "edits" };
    },
    async previewKey(shown, columns) {
      const names: string[] = [];
      for (const column of columns ?? []) {
        const at = descriptorAt(column, "Edit.value", era);
        if (typeof at === "string") {
          return { kind: "invalid", what: at };
        }
        if (!nodesAt(shown, "columns[]").includes(at.node)) {
          return { kind: "invalid", what: "origin" };
        }
        names.push(at.descriptor);
      }
      const value = columns === null ? null : Object.freeze(names);
      return value !== null && (names.length === 0 || new Set(names).size < names.length) ? { kind: "invalid", what: "edits" } : askEdit(shown, null, (descriptor) => ({ op: "set", descriptor, pointer: KEY, value }));
    },
    refusesText: refusedText,
    async change(preview) {
      const change = changing(preview);
      if (change.kind === "unsent") {
        return change;
      }
      const { dataset, node, route, settle, body } = change;
      const edit = previewed.get(node);
      if (edit === undefined) {
        return unsent("origin");
      }
      spent.add(node);
      return write(route, dataset, written({ operation: edit.op, dataset, node }, settle), { ...body, edits: [edit] });
    },
    refuses: (importing) => refusedOf(importing, held?.token ?? null),
    replaceable(replaces) {
      const found = replacingAll(replaces);
      return typeof found === "string" ? found : null;
    },
    reimporting(replaces, file, original) {
      const sent = replacingAll(replaces);
      if (typeof sent === "string") {
        return sent;
      }
      const [table, ...others] = nodesAt(replaces, "tables[]");
      const kept = table === undefined || others.length > 0 ? "member" : nameAt(table, "ReimportRequest.original_name", era);
      const given = original ?? (typeof kept === "string" ? null : `${kept.name}.${extensionOf(file.name) ?? ""}`);
      if (given === null) {
        return "table";
      }
      const made = { dataset: sent.dataset, file, original: given, name: sent.name, replaces };
      return refusedOf(made, held?.token ?? null) ?? Object.freeze(made);
    },
    async upload(importing) {
      // A member that is there makes it a re-import, whatever it holds: none is sent as an import for want of its node.
      const { replaces = null }: Importing & Partial<Pick<Reimporting, "replaces">> = importing;
      const sent = Object.hasOwn(importing, "replaces") ? replacing(replaces) : null;
      if (typeof sent === "string") {
        return { kind: "unsent", why: sent === "no-name" ? "member" : sent };
      }
      if (sent !== null && (sent.dataset !== importing.dataset || sent.name !== importing.name)) {
        return { kind: "unsent", why: "origin" };
      }
      const refused = refusedOf(importing, held?.token ?? null);
      if (refused !== null) {
        return { kind: "unsent", why: refused };
      }
      if (spent.has(importing)) {
        return { kind: "unsent", why: "spent" };
      }
      const { dataset, file, original, name } = importing;
      const extension = extensionOf(file.name) ?? "";
      const route = routed(() => routes.upload({ dataset }, { extension }));
      if (route === null) {
        return { kind: "unsent", why: "dataset" };
      }
      const found = held;
      if (found === null || checkIdle()) {
        return { kind: "unsent", why: "locked" };
      }
      spent.add(importing);
      const at = epoch;
      const { signal } = controller;
      const fresh = await fetchCsrf(found, at, signal, (csrf) => {
        found.csrf = csrf;
      });
      if (at !== epoch) {
        return { kind: "unsent", why: "locked" };
      }
      const sending = { operation: "upload", dataset, extension, size: file.size } as const;
      if (typeof fresh !== "string") {
        return unfetchedUpload(sending, fresh);
      }
      const kept: { node: JsonOut } = { node: null };
      const commit = (verdict: Verdict, body: JsonOut): void => {
        const given = verdict.kind === "done" ? uploadAt(body, era) : "node";
        if (typeof given !== "string") {
          uploads.set(given.node, { original, name, replaces });
          kept.node = given.node;
        }
      };
      const outcome = await perform(route, { ...written(sending, commit), unfetched: (stopped) => unfetchedUpload(sending, stopped) }, file);
      if (outcome.kind !== "done") {
        return outcome;
      }
      const reads = await stillReads(file, signal);
      if (at !== epoch || kept.node === null) {
        return { kind: "unknown" };
      }
      return reads ? { kind: "done", uploaded: kept.node } : { kind: "changed" };
    },
    async importUploaded(uploaded) {
      const found = uploadAt(uploaded, era);
      if (typeof found === "string") {
        return { kind: "unsent", why: found };
      }
      const { dataset, upload, node } = found;
      const names = uploads.get(node);
      if (names === undefined) {
        return { kind: "unsent", why: "node" };
      }
      if (spent.has(node)) {
        return { kind: "unsent", why: "spent" };
      }
      const expected = names.replaces === null ? null : digestAt(names.replaces, "ReimportRequest.expected", era);
      if (typeof expected === "string") {
        return { kind: "unsent", why: expected };
      }
      const route = routed(() => routes.import_dataset({ dataset }));
      const over = routed(() => routes.reimport({ dataset }));
      if (route === null || over === null) {
        return { kind: "unsent", why: "dataset" };
      }
      spent.add(node);
      const kept: { published: Published | null } = { published: null };
      const commit = (verdict: Verdict, body: JsonOut): void => {
        kept.published = verdict.kind === "done" ? publishedOf(body) : null;
      };
      const body = { source: { upload }, original_name: names.original, ...(names.name === null ? {} : { name: names.name }) };
      const outcome = await (expected === null
        ? write(route, dataset, written({ operation: "import_dataset", dataset, node }, commit), body)
        : write(over, dataset, written({ operation: "reimport", dataset, node }, commit), { ...body, expected: expected.digest }));
      if (outcome.kind !== "done") {
        return outcome;
      }
      return kept.published === null ? { kind: "unknown" } : { kind: "done", published: kept.published };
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
