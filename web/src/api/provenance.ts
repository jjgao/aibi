/**
 * Which response positions feed the four request ids and the one request position, where a page of a
 * draft's changes starts (D425, D463), and which feed the digests a request takes back (D465); the
 * recording of their nodes' provenance as an answer is
 * decoded, and `idAt`, **the one function that gives an id from a box's text** (MA3 of round 3). `FEEDS` is
 * `classes.json`'s `from` for the five positions (a gate holds the two equal, and the server's core
 * test holds `from` to the document): each names the operation whose 2xx answer holds the node,
 * the node's path from the answer's root (`labels[]`: each element of the root's `labels`), and
 * the member of the node that holds the number (`read`). `TEXT_FEEDS` is `digests.json`'s `from` in the
 * same way, for the digests: a draft, and the state its changes were listed at, each from the node that
 * showed it, so that no request asserts one the page took from somewhere else.
 *
 * `recorder` gives `decode` the hook it calls before it freezes what it made (`client.ts`'s
 * `received`, for a 2xx answer that `send` read alone: an answer of `exchange`, which the public
 * pages read, or of any other status is recorded nowhere): the nodes at the feeds' paths of that
 * operation, and its root, and only those, are stamped with their `Origin` (the operation, the path, the
 * dataset the request's route named, the client's era and the turn at which the request left). An answer
 * whose own `dataset` is not the one its request named is stamped nowhere (D464, D465). The list of every
 * dataset feeds nothing and its route names none: each element of it is stamped with the dataset that the
 * element itself names, so that a session shown from it is known to be behind a write as any other is (D465).
 * Recording only there keeps the cost off
 * every other answer and off every other node (the queue's notes, a field's counts) and shrinks
 * what a mistake could stamp. `recorder` is `client.ts`'s alone (the lint's table of the
 * internals of `src/api/`).
 *
 * **`idIn`: the one reader of a box's text.** The text of a box is read by `decode.ts` and here,
 * and nowhere else: `textOf`, `requestId` (the grammar's one maker of a `RequestId`) and `originOf`
 * are this module's (and, for `textOf`, `decode.ts`'s) by lint rows and the import-graph test, so
 * that no member of the operator client's closure, however added, can read a box's digits and hand
 * them out. `idAt` reads one only from a node the recorder stamped for the feed's operation and
 * path, in the caller's era, from the member the feed names: an id, or where the next page starts,
 * never a count of data. `idAt` takes a position's name (`FeedName`) and looks its feed up in
 * `FEEDS`, which is frozen, so no caller names the member read. `digestAt` does the same for `TEXT_FEEDS`, and
 * `uploadAt` for the one name of an upload (`UPLOAD_FEEDS`, D473), and `descriptorAt` for a descriptor's id
 * (`DESCRIPTOR_FEEDS`, D480), and `pointerAt` for a field's pointer (`POINTER_FEEDS`, D481). A position that more
 * than one answer feeds has a list of feeds, and a node is any one's. `curator.ts`'s flows are the only importers of any
 * of them, and each is given a decoded node and nothing else. `sameId` compares two boxes' ids and gives a boolean
 * (`curator.ts`'s and `verdict.ts`'s, D464, D465); `latestOf` gives a state's node of its latest release, and
 * no text of it (`curator.ts`'s and `writes.ts`'s, D467); `askedAt` gives what a node's request was of and when it
 * left, for `curator.ts`'s `behind`. This module's exports are held exactly
 * (`request-half.test.ts` (h)); `textOf` and `requestId` are each called once, inside `idIn`,
 * which `idAt` and `sameId` alone call, and `originOf` once, inside `fedBy` and once inside `askedAt`: no
 * other function of it reads a box or an origin.
 */
import { isServerNumber, type ServerNumber, textOf } from "./box";
import { type RequestId, requestId } from "./ids";
import type { JsonOut } from "./json";
import { type Origin, originOf, stamp } from "./origin";
import type { OperationId } from "./route";

/** A response position that feeds a request id. */
export interface Feed {
  readonly operation: OperationId;
  readonly path: string;
  readonly read: string;
}

/** The feeds of one position: one, or a list of them, each of another answer (D481). */
type Feeds = Feed | readonly Feed[];

/** The four request ids' feeds and the one position's (`query:start`, which no flow sends: the page asks for
 * the first page of a draft's changes alone, since a listing of more pages than one is over what one
 * confirmation shows, D465), by position (`classes.json`'s `from`), frozen through and through: `readonly` is not
 * held through an alias (m14 of round 4), so a feed that a body could write through one
 * (`loose.read = "value"`) is a feed that cannot be written. `idAt` takes a position's name, never
 * a feed, and looks the feed up here. */
export const FEEDS = Object.freeze({
  "Accept.proposal": Object.freeze({ operation: "accept_preview", path: "proposal", read: "id" }),
  "TakeOver.session": Object.freeze({ operation: "dataset_state", path: "session", read: "session" }),
  "path:proposal": Object.freeze({ operation: "queue", path: "proposals[]", read: "id" }),
  "query:release": Object.freeze({ operation: "dataset_state", path: "labels[]", read: "label" }),
  "query:start": Object.freeze({ operation: "session_changes", path: "next", read: "start" }),
} as const satisfies Readonly<Record<string, Feed>>);

/** A position of `FEEDS`, by its name: what `idAt` is given in place of a feed. */
export type FeedName = keyof typeof FEEDS;

/** The two feeds of what a change of a draft is sent with: the preview of an accept, and of an edit (D481). */
const previewed = <Read extends string>(read: Read) => Object.freeze([Object.freeze({ operation: "accept_preview", path: "", read } as const), Object.freeze({ operation: "edits_preview", path: "", read } as const)] as const);

/** The digests' feeds, by position (`digests.json`'s `from`), frozen as `FEEDS` is: the draft a session was
 * shown at; of a listing of its changes, the draft and the state it was listed at; of what an accept would
 * change, its draft, the session's state, what the proposal proposes and what names the change (D467), and the like of
 * what an edit would (D481); of a descriptor of a draft, the draft; the manifest of a release; and of what a withdrawal
 * would change, the manifest and what names the releases it was worked out from (D490). */
export const TEXT_FEEDS = Object.freeze({
  "Accept.content": Object.freeze({ operation: "accept_preview", path: "", read: "content" }),
  "EditsPreviewRequest.draft": Object.freeze({ operation: "session_descriptor", path: "", read: "draft" }),
  "OpenRequest.release": Object.freeze({ operation: "dataset_state", path: "labels[]", read: "manifest" }),
  "SessionChange.edits_content": previewed("edits_content"),
  "SessionChange.expected": previewed("draft"),
  "SessionChange.state": previewed("state"),
  "SessionEnd.expected": Object.freeze({ operation: "session_changes", path: "", read: "draft" }),
  "SessionEnd.state": Object.freeze({ operation: "session_changes", path: "", read: "state" }),
  "TakeOver.expected": Object.freeze({ operation: "dataset_state", path: "session", read: "draft" }),
  "WithdrawRequest.release": Object.freeze({ operation: "withdraw_preview", path: "", read: "manifest" }),
  "WithdrawRequest.state": Object.freeze({ operation: "withdraw_preview", path: "", read: "state" }),
  "query:draft": Object.freeze({ operation: "dataset_state", path: "session", read: "draft" }),
  "query:release": Object.freeze({ operation: "dataset_state", path: "labels[]", read: "manifest" }),
} as const satisfies Readonly<Record<string, Feeds>>);

/** A position of `TEXT_FEEDS`, by its name: what `digestAt` is given in place of a feed. */
export type TextFeedName = keyof typeof TEXT_FEEDS;

/** A release's manifest, a draft's id or a listing's state: `sha256:` and 64 lower-case hexadecimal digits. */
export const DIGEST_FORM = Object.freeze(/^sha256:[0-9a-f]{64}$/u);

/** The one feed of an upload's name (D473): `source.upload` of an import, from the root of the answer to the upload
 * itself. It is no digest, so it has a grammar and a table of its own, both held to the document
 * (`request-half.test.ts`): every request position of an upload's name is here, and so is the one answer that gives one. */
export const UPLOAD_FEEDS = Object.freeze({
  "UploadSource.upload": Object.freeze({ operation: "upload", path: "", read: "upload" }),
} as const satisfies Readonly<Record<string, Feed>>);

/** An upload's name (D234): the SHA-256 of its bytes and the extension it was sent with, which is the format it is
 * read as. */
export const UPLOAD_FORM = Object.freeze(/^[0-9a-f]{64}\.(?:csv|tsv|txt|xlsx|xlsm|ods|parquet|zip)$/u);

/** The feeds of a descriptor's id (D480, D481): which of a draft's is asked for, from the element that names it, in the list
 * of what the draft holds, in a queue or among the draft's changes, or among those that name another
 * (D487); which part of the list follows, from the part before; and which one an edit is of, from what the draft holds of it,
 * which gives the names of a table's columns too, each in the form of a table's id, for a key made of them (D489).
 * It is neither a digest nor a number, so it has a table and a grammar of its own, held to the document (`request-half.test.ts`), as an upload's name has. */
export const DESCRIPTOR_FEEDS = Object.freeze({
  "Edit.descriptor": Object.freeze({ operation: "session_descriptor", path: "", read: "descriptor" }),
  "Edit.value": Object.freeze({ operation: "session_descriptor", path: "columns[]", read: "name" }),
  "path:descriptor": Object.freeze([
    Object.freeze({ operation: "session_descriptors", path: "descriptors[]", read: "descriptor" }),
    Object.freeze({ operation: "queue", path: "fields[]", read: "descriptor" }),
    Object.freeze({ operation: "queue", path: "undeclared[]", read: "descriptor" }),
    Object.freeze({ operation: "queue", path: "proposals[]", read: "descriptor" }),
    Object.freeze({ operation: "session_changes", path: "changes[]", read: "descriptor" }),
    Object.freeze({ operation: "session_changes", path: "accepted[]", read: "descriptor" }),
    Object.freeze({ operation: "session_descriptor", path: "named_by.descriptors[]", read: "descriptor" }),
  ] as const),
  "query:after": Object.freeze({ operation: "session_descriptors", path: "", read: "next" }),
} as const satisfies Readonly<Record<string, Feeds>>);

/** The one feed of a field's pointer (D481): the field an edit is of, from what a draft holds of its descriptor. */
export const POINTER_FEEDS = Object.freeze({
  "Edit.pointer": Object.freeze({ operation: "session_descriptor", path: "fields[]", read: "pointer" }),
} as const satisfies Readonly<Record<string, Feed>>);

/** A curation pointer (`CurationPointer`): its pattern and its longest. */
export const POINTER_FORM = Object.freeze({ pattern: Object.freeze(/^(?:\/(?:[^~/]|~[01])*)*$/u), longest: 4096 });

/** A descriptor's id (`DescriptorId`): its pattern, what it may not hold, and its longest. */
export const DESCRIPTOR_FORM = Object.freeze({
  pattern: Object.freeze(/^(?:[a-z][a-z0-9_]{0,63}(?:\.[a-z][a-z0-9_]{0,63})?|(?:rel|cov):[a-z][a-z0-9_]{0,63}\.[a-z][a-z0-9_]{0,63}(?:\+[a-z][a-z0-9_]{0,63})*|ep:[a-z][a-z0-9_]{0,63})$/u),
  not: "__",
  longest: 1109,
});

/** The extension a file is uploaded with: its name's last, in lower case, or `null` where that is none the server
 * reads (`UPLOAD_FORM`, the one list of them). */
export function extensionOf(name: string): string | null {
  const extension = name.slice(name.lastIndexOf(".") + 1).toLowerCase();
  return name.includes(".") && UPLOAD_FORM.test(`${"0".repeat(64)}.${extension}`) ? extension : null;
}

/** What `send` knows of a request beside its answer: the dataset its route named, `null` where it named none,
 * the client's era and the turn at which it left (`Origin`). */
export type Tag = Omit<Origin, "operation" | "path" | "dataset"> & { readonly dataset: string | null };

type JsonRecord = { readonly [member: string]: JsonOut };

function isRecord(value: JsonOut | undefined): value is JsonRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value) && !isServerNumber(value);
}

/** The nodes at a path from a root: the root itself for `""`, or each step a member the node owns (`name`), or
 * each element of one (`name[]`); the nodes at the end that are objects (not a list, not a box). Rooted: a node of
 * the same name deeper down is not at the path. */
export function nodesAt(root: JsonOut, path: string): JsonRecord[] {
  let current: JsonOut[] = [root];
  for (const step of path === "" ? [] : path.split(".")) {
    const each = step.endsWith("[]");
    const name = each ? step.slice(0, -2) : step;
    const next: JsonOut[] = [];
    for (const node of current) {
      if (!isRecord(node) || !Object.hasOwn(node, name)) {
        continue;
      }
      const found = node[name];
      if (!each) {
        next.push(found ?? null);
      } else if (Array.isArray(found)) {
        const items: readonly JsonOut[] = found;
        // One at a time: a list spread into a call's arguments overflows the stack when it is long.
        for (const item of items) {
          next.push(item);
        }
      }
    }
    current = next;
  }
  return current.filter(isRecord);
}

/** The paths an operation's answer is stamped at, each once: its feeds', of the five tables, and its root; of the
 * list of datasets each element, which feeds nothing and is asked whether it is behind a write; none for any other operation that feeds nothing. */
export function pathsOf(operation: OperationId): readonly string[] {
  if (operation === "datasets") {
    return ["datasets[]"];
  }
  const feeds: readonly Feed[] = [FEEDS, TEXT_FEEDS, UPLOAD_FEEDS, DESCRIPTOR_FEEDS, POINTER_FEEDS].flatMap((table) => Object.values<Feeds>(table).flat());
  const paths = feeds.filter((feed) => feed.operation === operation).map((feed) => feed.path);
  return paths.length === 0 ? [] : [...new Set(["", ...paths])];
}

/** The dataset a node names, `null` where it owns none. */
function ownDataset(node: JsonOut): string | null {
  const own = isRecord(node) && Object.hasOwn(node, "dataset") ? node["dataset"] : null;
  return typeof own === "string" ? own : null;
}

/** The hook that stamps an answer's nodes at the paths of its operation (`pathsOf`), `null` for an
 * operation that has none (no hook, no cost). An answer whose own `dataset` is not the one its
 * request named is not stamped at all (D464, D465): its nodes feed writes, which go to the dataset asked for
 * while the screen that confirms one shows the answer's. Where the request named none, so must the
 * answer; each node is stamped with the dataset it names itself, and one that names none is not stamped. */
export function recorder(operation: OperationId, tag: Tag): ((root: JsonOut) => void) | null {
  const paths = pathsOf(operation);
  if (paths.length === 0) {
    return null;
  }
  return (root) => {
    const { dataset: asked, era, turn } = tag;
    if (ownDataset(root) !== asked) {
      return;
    }
    for (const path of paths) {
      for (const node of nodesAt(root, path)) {
        const dataset = asked ?? ownDataset(node);
        if (dataset !== null) {
          stamp(node, { operation, path, dataset, era, turn });
        }
      }
    }
  };
}

/** Why `idAt` or `digestAt` refused a node (an `Invalid` of the operator client): `node`, a value the client
 * did not decode and stamp (a copy of a node, a literal, a node `exchange` decoded, a box); `origin`, a
 * node of another operation or path than the feed's; `stale`, a node of another era; `member`, a
 * node without a box, or a digest, at the member the feed reads; `id`, a box whose text is no request id. */
export type Refusal = "node" | "origin" | "stale" | "member" | "id";

/** What a flow sends back from a node: the dataset its origin names, the request id read from it,
 * and the node. */
export interface Fed {
  readonly dataset: string;
  readonly id: RequestId;
  readonly node: JsonRecord;
}

/** What a flow sends back of a digest: the dataset the node's origin names, the digest, and the node. */
export interface FedText {
  readonly dataset: string;
  readonly digest: string;
  readonly node: JsonRecord;
}

/** What one of a position's feeds reads of a node: the member, `undefined` where the node does not own it, or why the node
 * is refused. The node must be one the recorder stamped (`originOf`), for the operation and path of one of them, in
 * this era. */
function fedBy(node: JsonOut, feeds: Feeds, era: object): { readonly dataset: string; readonly found: JsonOut | undefined; readonly node: JsonRecord } | Refusal {
  const origin = originOf(node);
  if (origin === null || !isRecord(node)) {
    return "node";
  }
  const feed = [feeds].flat().find(({ operation, path }) => operation === origin.operation && path === origin.path);
  if (feed === undefined) {
    return "origin";
  }
  if (origin.era !== era) {
    return "stale";
  }
  return { dataset: origin.dataset, found: Object.hasOwn(node, feed.read) ? node[feed.read] : undefined, node };
}

/** The request id a box's text spells, or `null`: this module's alone, for `idAt` and `sameId`. */
function idIn(box: ServerNumber): RequestId | null {
  return requestId(textOf(box));
}

/** Whether two boxes hold the same request id (D464): what a write's answer says it did against what was
 * sent. `false` where either is no box or its text is no request id, so that two of those are never the
 * same; it gives a boolean, never an id or a text. `curator.ts`'s and `verdict.ts`'s. */
export function sameId(a: JsonOut, b: JsonOut): boolean {
  const id = isServerNumber(a) ? idIn(a) : null;
  return id !== null && isServerNumber(b) && idIn(b) === id;
}

/** The request id a decoded node holds at a position of `FEEDS`, in an era: the only function that gives
 * one of a box's text. It takes the position's *name* and looks the feed up itself (m14 of round 4: given a
 * feed, a caller could name the member read, and so read a box that is no id), so the node must be
 * one the recorder stamped for that feed's operation and path, in this era (`fedBy`), and own
 * the member the feed reads, holding a box whose text is a request id (`requestId`); anything else
 * is refused, and nothing of a box is given but the id. */
export function idAt(node: JsonOut, position: FeedName, era: object): Fed | Refusal {
  const fed = fedBy(node, FEEDS[position], era);
  if (typeof fed === "string") {
    return fed;
  }
  if (!isServerNumber(fed.found)) {
    return "member";
  }
  const id = idIn(fed.found);
  return id === null ? "id" : { dataset: fed.dataset, id, node: fed.node };
}

/** The digest a decoded node holds at a position of `TEXT_FEEDS`, in an era, refused as `idAt` refuses. */
export function digestAt(node: JsonOut, position: TextFeedName, era: object): FedText | Refusal {
  const fed = fedBy(node, TEXT_FEEDS[position], era);
  if (typeof fed === "string") {
    return fed;
  }
  const { dataset, found } = fed;
  return typeof found === "string" && DIGEST_FORM.test(found) ? { dataset, digest: found, node: fed.node } : "member";
}

/** The name of an upload, from the answer that gave it, in an era (D473), refused as `idAt` refuses: `stale` where the
 * page locked since, so that an import never leaves under another unlock than its upload's. */
export function uploadAt(node: JsonOut, era: object): { readonly dataset: string; readonly upload: string; readonly node: JsonRecord } | Refusal {
  const fed = fedBy(node, UPLOAD_FEEDS["UploadSource.upload"], era);
  if (typeof fed === "string") {
    return fed;
  }
  const { dataset, found } = fed;
  return typeof found === "string" && UPLOAD_FORM.test(found) ? { dataset, upload: found, node: fed.node } : "member";
}

/** A descriptor's id, from the node that named it, in an era (D480), refused as `idAt` refuses. */
export function descriptorAt(node: JsonOut, position: keyof typeof DESCRIPTOR_FEEDS, era: object): { readonly dataset: string; readonly descriptor: string; readonly node: JsonRecord } | Refusal {
  const fed = fedBy(node, DESCRIPTOR_FEEDS[position], era);
  if (typeof fed === "string") {
    return fed;
  }
  const { dataset, found } = fed;
  const { pattern, not, longest } = DESCRIPTOR_FORM;
  return typeof found === "string" && found.length <= longest && pattern.test(found) && !found.includes(not) ? { dataset, descriptor: found, node: fed.node } : "member";
}

/** A field's pointer, from what a draft holds of its descriptor, in an era (D481), refused as `idAt` refuses. */
export function pointerAt(node: JsonOut, era: object): { readonly pointer: string; readonly node: JsonRecord } | Refusal {
  const fed = fedBy(node, POINTER_FEEDS["Edit.pointer"], era);
  if (typeof fed === "string") {
    return fed;
  }
  const { found } = fed;
  return typeof found === "string" && found.length <= POINTER_FORM.longest && POINTER_FORM.pattern.test(found) ? { pointer: found, node: fed.node } : "member";
}

/** The node of a dataset's latest published release in its state, `null` where it has none or the state does not
 * list it (D467): the element of its `labels` whose number is the state's `latest`. */
export function latestOf(state: JsonOut): JsonOut {
  const latest = isRecord(state) && Object.hasOwn(state, "latest") ? (state["latest"] ?? null) : null;
  return nodesAt(state, "labels[]").find((label) => sameId(label["label"] ?? null, latest) && label["status"] === "published") ?? null;
}

/** Which release a preview of a withdrawal is of (D490): the `latest`, with another to be served next, which the preview
 * compares it to; the `last` one published, with none left; or an `older` one, after whose withdrawal the same is served as
 * before. `null` where its members do not agree on one of the three. */
export function withdrawnOf(preview: JsonOut): "latest" | "last" | "older" | null {
  const [root] = nodesAt(preview, "");
  const [now] = nodesAt(preview, "latest");
  const [next] = nodesAt(preview, "next");
  if (root === undefined || now === undefined) {
    return null;
  }
  const compared = ["disclosure", "tables", "described", "notes"].filter((member) => root[member] !== null).length;
  if (now["manifest"] === root["manifest"]) {
    return next === undefined ? (compared === 0 ? "last" : null) : compared === 4 && next["manifest"] !== root["manifest"] ? "latest" : null;
  }
  return next !== undefined && compared === 0 && next["manifest"] === now["manifest"] && sameId(next["label"] ?? null, now["label"] ?? null) ? "older" : null;
}

/** What a node of this era was read from: the dataset its request named (or, of the list of datasets, the one it
 * names) and the turn at which the request left; `null` for any other value (D465). */
export function askedAt(node: JsonOut, era: object): { readonly dataset: string; readonly turn: number } | null {
  const origin = originOf(node);
  return origin?.era === era ? { dataset: origin.dataset, turn: origin.turn } : null;
}
