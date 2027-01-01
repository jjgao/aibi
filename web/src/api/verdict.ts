/**
 * What an answer says of a write a screen sent (D464, D465, D467, D473, D479, D490): the one place that is judged, for
 * `curator.ts` alone, which asks in the step of its epoch check and makes, keeps or drops its hold of a
 * session from what is said here and from nothing else. `writes.ts` tells it to the screens and judges
 * nothing.
 *
 * - `done`: the write's own status, a body that is the operation's own answer, and every member of it that
 *   names what the write was of equal to what was shown and sent: the dataset the request named, and of the
 *   node it was sent from a rejection's `proposal`, a take-over's `session`, `base` and `draft`, an opening's
 *   release, which is the new session's `base` and its `draft` alike, and of an accept the one proposal
 *   `accepted` and what names its edits; of an edit no proposal `accepted` and what names it (D481); and of a publish the session of its listing and a `manifest` that is the
 *   listing's `draft`, so that a release it did not show is never told as the one it published (D479); and of a withdrawal the `manifest` and every one of the `labels` of its preview, in their order (D490). A number is compared by `sameId`, which gives a boolean and no digit.
 *   An upload's names the dataset, a name of the extension it was sent with, and as many bytes as the file has
 *   (`isCountOf`, a boolean too). **Of an import only the dataset, the shape and a manifest's form can be held:** its answer names
 *   neither the upload nor anything else of the request (D473).
 * - `refused`: a 4xx with refusals the walk reads: the server's own no. Of an upload a 5xx with such refusals too
 *   (no place is free, the disk is full): nothing is imported by an upload, whatever became of it (D473).
 *   Of an import, one 5xx: the server's own of an import that it has no place for (`NO_PLACE`), which it gives before
 *   anything of it begins and never after (D473).
 * - `unknown`: anything else, any other 5xx whatever its body. The write may have been made: nothing says it was not.
 *   Of an import, `said` holds the refusals of such a 5xx, which are what the server has to say of it (D473).
 *
 * **The answer to an opening and to a take-over holds the handle**, so no walk boxes it and nothing gives any
 * of it on: its five members are read here, on the body itself. One without a well-formed handle is `unknown`:
 * the server may have opened the session, or given it away, and this page cannot use it. `holdOf` gives
 * `curator.ts` what it keeps of such an answer.
 *
 * **The answers to an import and to a publish are given on** (`publishedOf`, D473; `releasedOf`, D479): boxed by the
 * walk, so that the release, an import's report notes and what the packs' proposers did can be shown once either is done.
 */
import { OPERATOR_SHAPES, OPERATOR_WRITES } from "./generated/operator-shapes";
import { isServerNumber } from "./box";
import type { components } from "./generated/openapi";
import type { JsonOut } from "./json";
import { isCountOf } from "./numbers";
import { DIGEST_FORM, sameId, UPLOAD_FORM } from "./provenance";
import { type Boxed, type BoxedRefusals, refusalsOf, walkWith } from "./typed";

/** A session's handle (D267). */
const HANDLE_FORM = /^ses_[A-Za-z0-9_-]{43}$/u;

/** A write a screen can send, by its operation in the document; `accept`, the `change` that accepts one
 * proposal; `confirm`, `remove` and `remove_descriptor`, the `change` by that one edit (D481, D487); `import_dataset`, an import with the upload before it, which is no write of its own (D473). */
export type WriteOperation = Exclude<keyof typeof OPERATOR_WRITES, "change" | "upload"> | "accept" | "confirm" | "remove" | "remove_descriptor" | "set" | "open" | "take_over";

/** A write as it was sent: its operation, the dataset its route named, and the decoded node it was sent
 * from (a proposal, a dataset state's session or its latest release, a listing of a draft's changes, a preview
 * of an accept, an edit or a withdrawal, the answer to an import's upload); of an upload, the extension and the size of its file. */
export type Written =
  | { readonly operation: WriteOperation; readonly dataset: string; readonly node: JsonOut }
  | { readonly operation: "upload"; readonly dataset: string; readonly extension: string; readonly size: number };

/** The release an import published, as its answer says it, boxed (D473). */
export type Published = Boxed<components["schemas"]["ImportPublished"]>;

/** The release a session's publish made, as its answer says it, boxed (D479). */
export type Released = Boxed<components["schemas"]["SessionPublishedOut"]>;

/** What an answer says of it. */
export type Verdict = { readonly kind: "done" } | RefusedWrite | { readonly kind: "unknown"; readonly said?: RefusedWrite };

/** An answer's refusals, as the walk reads them. */
export interface RefusedWrite {
  readonly kind: "refused";
  readonly status: number;
  readonly refusals: BoxedRefusals;
  readonly retryAfter: number | null;
}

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

/** Whether a change's answer says that it is of the edits its node names, a preview of them, and that it accepted the one
 * proposal that the preview is of, or, of an edit, none. */
function changed(body: JsonOut, node: JsonOut, accepts: boolean): boolean {
  const listed = member(body, "accepted");
  const draft = member(body, "draft");
  const same = isList(listed) && (accepts ? listed.length === 1 && sameId(member(member(node, "proposal"), "id"), listed[0] ?? null) : listed.length === 0);
  return same && sameMember(body, node, "edits_content") && typeof draft === "string" && DIGEST_FORM.test(draft);
}

/** The seam's unchecked step, as `typed.ts`'s: the walked value as the answer's `Boxed` type. */
function isPublished(value: unknown): value is Published {
  return typeof value === "object" && value !== null;
}

/** The release an import's answer says it published, or `null` where the walk does not read it. */
export function publishedOf(body: JsonOut): Published | null {
  const walked = walkWith({ shapes: OPERATOR_SHAPES }, OPERATOR_WRITES.import_dataset.component, body);
  return walked.ok && isPublished(walked.value) ? walked.value : null;
}

function isReleased(value: unknown): value is Released {
  return typeof value === "object" && value !== null;
}

/** The release a publish's answer says it made, or `null` where the walk does not read it. */
export function releasedOf(body: JsonOut): Released | null {
  const walked = walkWith({ shapes: OPERATOR_SHAPES }, OPERATOR_WRITES.publish.component, body);
  return walked.ok && isReleased(walked.value) ? walked.value : null;
}

/** Whether two lists hold the same numbers, in one order. */
function sameIds(a: JsonOut, b: JsonOut): boolean {
  return isList(a) && isList(b) && a.length === b.length && a.every((one, at) => sameId(one, b[at] ?? null));
}

/** Whether a 2xx answer says that this write was done. */
function says(write: Written, status: number, body: JsonOut): boolean {
  const { operation, dataset } = write;
  if (member(body, "dataset") !== dataset) {
    return false;
  }
  if (operation === "upload") {
    const { status: own, component } = OPERATOR_WRITES.upload;
    const upload = member(body, "upload");
    const bytes = member(body, "bytes");
    return (
      status === own &&
      walkWith({ shapes: OPERATOR_SHAPES }, component, body).ok &&
      typeof upload === "string" &&
      UPLOAD_FORM.test(upload) &&
      upload.endsWith(`.${write.extension}`) &&
      isServerNumber(bytes) &&
      isCountOf(bytes, write.size)
    );
  }
  if (operation === "import_dataset") {
    const manifest = member(body, "manifest");
    return status === OPERATOR_WRITES.import_dataset.status && publishedOf(body) !== null && typeof manifest === "string" && DIGEST_FORM.test(manifest);
  }
  const { node } = write;
  if (operation === "take_over") {
    return status === 200 && holdOf(body) !== null && sameId(member(body, "session"), member(node, "session")) && sameMember(body, node, "base") && sameMember(body, node, "draft");
  }
  if (operation === "open") {
    const release = member(node, "manifest");
    return status === 200 && holdOf(body) !== null && typeof release === "string" && member(body, "base") === release && member(body, "draft") === release;
  }
  const changes = operation === "accept" || operation === "confirm" || operation === "remove" || operation === "remove_descriptor" || operation === "set";
  const own = OPERATOR_WRITES[changes ? "change" : operation];
  if (status !== own.status || !walkWith({ shapes: OPERATOR_SHAPES }, own.component, body).ok) {
    return false;
  }
  if (operation === "publish") {
    const manifest = member(body, "manifest");
    return sameId(member(body, "session"), member(node, "session")) && typeof manifest === "string" && manifest === member(node, "draft");
  }
  if (operation === "withdraw") {
    return sameMember(body, node, "manifest") && sameIds(member(body, "labels"), member(node, "labels"));
  }
  // The walk holds a discard's `outcome` to its one word.
  return operation === "discard" || (changes ? changed(body, node, operation === "accept") : sameId(member(body, "proposal"), member(node, "id")));
}

/** The one refusal at 5xx that the server gives an import before anything of it begins, and never later (D473, D266):
 * every place for uploads and imports is taken. `tests/core/operator/test_import_refusals.py` holds it to the server. */
export const NO_PLACE = Object.freeze({ status: 503, code: "LIMIT_EXCEEDED", limit: "concurrent_imports" } as const);

/** Whether an answer is that refusal, and no other beside it. */
function hasNoPlace(status: number, body: JsonOut): boolean {
  const listed = member(body, "refusals");
  const [only] = isList(listed) ? listed : [];
  return status === NO_PLACE.status && isList(listed) && listed.length === 1 && only !== undefined && member(only, "code") === NO_PLACE.code && member(member(only, "limit"), "name") === NO_PLACE.limit;
}

/** What an answer that came in time says of a write. */
export function verdictOf(write: Written, status: number, body: JsonOut, retryAfter: number | null): Verdict {
  if (status >= 200 && status <= 299) {
    return says(write, status, body) ? DONE : UNKNOWN;
  }
  const refusals = refusalsOf(status, body);
  if (refusals === null) {
    return UNKNOWN;
  }
  const refused: RefusedWrite = Object.freeze({ kind: "refused", status, refusals, retryAfter });
  if (status <= 499 || write.operation === "upload") {
    return refused;
  }
  if (write.operation !== "import_dataset") {
    return UNKNOWN;
  }
  return hasNoPlace(status, body) ? refused : Object.freeze({ kind: "unknown", said: refused });
}
