/**
 * What an answer says of a write a screen sent (D464, D465, D467): the one place that is judged, for
 * `curator.ts` alone, which asks in the step of its epoch check and makes, keeps or drops its hold of a
 * session from what is said here and from nothing else. `writes.ts` tells it to the screens and judges
 * nothing.
 *
 * - `done`: the write's own status, a body that is the operation's own answer, and every member of it that
 *   names what the write was of equal to what was shown and sent: the dataset the request named, and of the
 *   node it was sent from a rejection's `proposal`, a take-over's `session`, `base` and `draft`, an opening's
 *   release, which is the new session's `base` and its `draft` alike, and of an accept the one proposal
 *   `accepted` and what names its edits. A number is compared by `sameId`, which gives a boolean and no digit.
 * - `refused`: a 4xx with refusals the walk reads: the server's own no.
 * - `unknown`: anything else, a 5xx whatever its body. The write may have been made: nothing says it was not.
 *
 * **The answer to an opening and to a take-over holds the handle**, so no walk boxes it and nothing gives any
 * of it on: its five members are read here, on the body itself. One without a well-formed handle is `unknown`:
 * the server may have opened the session, or given it away, and this page cannot use it. `holdOf` gives
 * `curator.ts` what it keeps of such an answer.
 */
import { OPERATOR_SHAPES, OPERATOR_WRITES } from "./generated/operator-shapes";
import { isServerNumber } from "./box";
import type { JsonOut } from "./json";
import { DIGEST_FORM, sameId } from "./provenance";
import { type BoxedRefusals, refusalsOf, walkWith } from "./typed";

/** A session's handle (D267). */
const HANDLE_FORM = /^ses_[A-Za-z0-9_-]{43}$/u;

/** A write a screen can send, by its operation in the document; `accept`, the `change` that accepts one
 * proposal. */
export type WriteOperation = Exclude<keyof typeof OPERATOR_WRITES, "change"> | "accept" | "open" | "take_over";

/** A write as it was sent: its operation, the dataset its route named, and the decoded node it was sent
 * from (a proposal, a dataset state's session or its latest release, a listing of a draft's changes, a preview
 * of an accept). */
export interface Written {
  readonly operation: WriteOperation;
  readonly dataset: string;
  readonly node: JsonOut;
}

/** What an answer says of it. */
export type Verdict =
  | { readonly kind: "done" }
  | { readonly kind: "refused"; readonly status: number; readonly refusals: BoxedRefusals; readonly retryAfter: number | null }
  | { readonly kind: "unknown" };

/** What the client keeps of a session it was given: the handle, the session's number, boxed, and the draft. */
export interface Hold {
  readonly handle: string;
  readonly session: JsonOut;
  draft: string;
}

const DONE: Verdict = Object.freeze({ kind: "done" });
/** The verdict on no answer, too. */
export const UNKNOWN: Verdict = Object.freeze({ kind: "unknown" });

function isRecord(value: JsonOut): value is { readonly [member: string]: JsonOut } {
  return typeof value === "object" && value !== null && !Array.isArray(value) && !isServerNumber(value);
}

function isList(value: JsonOut): value is readonly JsonOut[] {
  return Array.isArray(value);
}

/** A member of an object, `null` for anything else or a member it does not own. */
function member(value: JsonOut, key: string): JsonOut {
  return isRecord(value) && Object.hasOwn(value, key) ? (value[key] ?? null) : null;
}

/** What `SessionOpened` gives to keep, or `null` where its handle, its number or its draft is not in its form. */
export function holdOf(body: JsonOut): Hold | null {
  const handle = member(body, "handle");
  const session = member(body, "session");
  const draft = member(body, "draft");
  return typeof handle === "string" && HANDLE_FORM.test(handle) && typeof draft === "string" && DIGEST_FORM.test(draft) && sameId(session, session) ? { handle, session, draft } : null;
}

/** Whether a member of the answer is the text a member of the node is. */
function sameMember(body: JsonOut, node: JsonOut, key: string): boolean {
  const found = member(body, key);
  return typeof found === "string" && found === member(node, key);
}

/** Whether a change's answer says that it accepted the one proposal its node is a preview of, by the edits that
 * the node names. */
function accepted(body: JsonOut, node: JsonOut): boolean {
  const listed = member(body, "accepted");
  const draft = member(body, "draft");
  return isList(listed) && listed.length === 1 && sameId(member(member(node, "proposal"), "id"), listed[0] ?? null) && sameMember(body, node, "edits_content") && typeof draft === "string" && DIGEST_FORM.test(draft);
}

/** Whether a 2xx answer says that this write was done. */
function says({ operation, dataset, node }: Written, status: number, body: JsonOut): boolean {
  if (member(body, "dataset") !== dataset) {
    return false;
  }
  if (operation === "take_over") {
    return status === 200 && holdOf(body) !== null && sameId(member(body, "session"), member(node, "session")) && sameMember(body, node, "base") && sameMember(body, node, "draft");
  }
  if (operation === "open") {
    const release = member(node, "manifest");
    return status === 200 && holdOf(body) !== null && typeof release === "string" && member(body, "base") === release && member(body, "draft") === release;
  }
  const own = OPERATOR_WRITES[operation === "accept" ? "change" : operation];
  if (status !== own.status || !walkWith({ shapes: OPERATOR_SHAPES }, own.component, body).ok) {
    return false;
  }
  // The walk holds a discard's `outcome` to its one word.
  return operation === "discard" || (operation === "accept" ? accepted(body, node) : sameId(member(body, "proposal"), member(node, "id")));
}

/** What an answer that came in time says of a write. */
export function verdictOf(write: Written, status: number, body: JsonOut, retryAfter: number | null): Verdict {
  if (status >= 200 && status <= 299) {
    return says(write, status, body) ? DONE : UNKNOWN;
  }
  const refusals = status >= 400 && status <= 499 ? refusalsOf(status, body) : null;
  return refusals === null ? UNKNOWN : Object.freeze({ kind: "refused", status, refusals, retryAfter });
}
