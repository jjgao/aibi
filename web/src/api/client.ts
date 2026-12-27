/**
 * The app's one place of I/O (D419): `fetch`, `Response` and `Request` are named here alone (the
 * lint refuses them, `XMLHttpRequest`, `EventSource`, `WebSocket` and every `.json()` anywhere
 * else in `src/`), and every response body the app reads goes through `readCapped` and then
 * `decode`, the one decoder. `exchange` sends without a credential; `send` is the operator's
 * client's (`curator.ts`, D423), the one function that sets the curator token, the operator's name,
 * the CSRF token and a write's attempt id, on this origin's `/operator/` alone, and the one that sends a file (D473): the `File`
 * itself is the request's body, so that the browser reads it as it sends it and no script of the page does.
 *
 * **The cap.** The server bounds no response (only requests, `max_body_bytes`), and
 * `response.text()` buffers the whole body before any bound applies, so the client states its
 * own: 8 MiB of the body as it arrives, a client policy and no server rule (D419; the largest
 * golden envelope is far below it, which a test holds). The reader always counts the bytes the
 * stream gives (after any content coding), and cancels the stream the moment they pass the cap;
 * a `Content-Length` above it only refuses earlier. **One operation has a cap of its own (D462):** the
 * operator's curation queue, whose items alone the server fills to 8 MiB of their JSON, so that a
 * full queue's body, its separators and its envelope with them, is above 8 MiB: it is read to
 * `QUEUE_CAP_BYTES`, 1 MiB more. The bytes are decoded as UTF-8 as they come
 * (`TextDecoder`, `stream: true`, `fatal`: a malformed body is refused, not repaired).
 *
 * **The oracle.** `start` makes every body reader of this realm's `Response.prototype` and
 * `Request.prototype` but the stream (`json`, `text`, `arrayBuffer`, `blob`, `bytes`,
 * `formData`) throw, for good (not writable, not configurable), so that a body read through them
 * anywhere but here fails at run time; the end-to-end matrix checks that every `/api` and
 * `/operator` response a page received was decoded (but a 401 to the operator's client, given up
 * unread, D423). What the seal does not stop, the lint does
 * (D419): a body's stream (`response.body`, which the client reads itself), another realm's
 * `fetch` (an `about:blank` iframe has readers of its own), `XMLHttpRequest`, a JSON module
 * import (`import(url, { with: { type: "json" } })`) and the Cache API (`caches`) are refused by
 * name, as written out, in the app's source, and not at run time. A member of an alias of the
 * global object named by a computed expression (`w[k]`, a literal key in a variable included) is
 * not seen by the lint and stopped by nothing at run time: the box protects numbers alone, and
 * this is a documented residual outside the threat model (a component's accident and a lazy
 * hand, D419). The seal's
 * mark is identity with the module's own `sealed` function, compared with `===` and read back
 * after it is defined, so a reader another script fixed there is not mistaken for it and a
 * definition that did not take refuses the start. Patching a builtin before `start` is out of
 * scope (deliberate code). `start` also refuses to start an
 * engine without JSON source text (`context.source`) or `JSON.rawJSON`, which the client needs to
 * read and send numbers exactly, or without symbols as `WeakMap` keys (ES2023), which the document
 * seam keys an answer's choices by (D432).
 */
import { decode, DecodeError, sourceTextSupported } from "./decode";
import type { operations } from "./generated/openapi";
import type { JsonOut } from "./json";
import { recorder } from "./provenance";
import { datasetOf, type OperationId, type Route, urlOf } from "./route";

/** The client's bound on a response body: 8 MiB, a client policy (no server rule is behind it). */
export const RESPONSE_CAP_BYTES = 8 * 1024 * 1024;

/**
 * The bound on the body of the operator's curation queue (`GET /operator/datasets/{dataset}/queue`)
 * and of nothing else (D462). The server bounds a queue's items: at most 10,000 of them
 * (`MAX_QUEUE_ITEMS`), and at most 8 MiB of their JSON (`MAX_QUEUE_BYTES`, which counts each item's
 * bytes and nothing between them). The body holds besides a comma between two items (at most 9,999
 * bytes) and the envelope (the member names, a dataset's id, a manifest, two numbers): far under the
 * 1 MiB allowed here, which `server/tests/core/store/test_queue_envelope.py` measures.
 */
export const QUEUE_CAP_BYTES = 9 * 1024 * 1024;

/** The bound on an operation's body. */
function capOf(operation: OperationId): number {
  return operation === "queue" ? QUEUE_CAP_BYTES : RESPONSE_CAP_BYTES;
}

/** The words of each refusal: fixed, and never any text of the request or the answer. (Frozen, as
 * is every data object this module exports: `readonly` is not held through an alias.) */
export const REFUSALS = Object.freeze({
  tooLarge: "The server's answer is larger than this client reads (8 MiB; 9 MiB for the operator's curation queue).",
  notJson: "The server's answer is not JSON.",
  notUtf8: "The server's answer is not UTF-8 text.",
  interrupted: "The server's answer was cut off before its end.",
  notARoute: "A request goes to a route the client made, on this origin.",
  notFinite: "A request holds a number that is not finite.",
  notAChoice: "A document holds the choices and values of its own draft (D432).",
  notAResult: "The values of a result are read from the result the typed answers gave (D434).",
  notCredential: "A credential the operator's client sends is not in its form; it was not sent.",
  sealed: "A body is read by the client's decoder alone (D419).",
  unsupported:
    "This browser cannot run this app: it lacks JSON source text access, which reads the server's numbers exactly, or symbols as WeakMap keys. Use a current Chromium, Edge or Chrome.",
} as const);

export type Refusal = keyof typeof REFUSALS;

/** A refusal of the client's own: its words are `REFUSALS[refusal]`, fixed, and `refusal` names
 * which (what `send` decides on: never the words). */
export class ClientError extends Error {
  readonly refusal: Refusal;

  constructor(refusal: Refusal) {
    super(REFUSALS[refusal]);
    this.name = "ClientError";
    this.refusal = refusal;
  }
}

/** The body readers `start` seals: every one of the Fetch API's but the stream. */
export const SEALED_READERS = Object.freeze(["json", "text", "arrayBuffer", "blob", "bytes", "formData"] as const);

function sealed(): never {
  throw new TypeError(REFUSALS.sealed);
}

/** Whether a property is this module's own sealed reader: fixed to `sealed` by identity, not
 * writable, not configurable (a comparison, no builtin called: nothing a script that ran before
 * `start` patched can answer for it). */
function holdsSeal(prototype: object, name: string): boolean {
  const found = Object.getOwnPropertyDescriptor(prototype, name);
  return found?.value === sealed && found.writable === false && found.configurable === false;
}

/** Seal the body readers of `Response.prototype` and `Request.prototype`; `false` if one cannot
 * be (it is already fixed to something else, or the definition did not take: each descriptor is
 * read again after it is defined). Idempotent: a reader that is already this module's sealed one
 * is left as it is. */
export function sealBodyReaders(): boolean {
  for (const prototype of [Response.prototype, Request.prototype]) {
    for (const name of SEALED_READERS) {
      if (holdsSeal(prototype, name)) {
        continue;
      }
      if (Object.getOwnPropertyDescriptor(prototype, name)?.configurable === false) {
        return false;
      }
      Object.defineProperty(prototype, name, { value: sealed, writable: false, configurable: false, enumerable: false });
      if (!holdsSeal(prototype, name)) {
        return false;
      }
    }
  }
  return true;
}

/** Whether this engine takes a symbol as a `WeakMap` key (ES2023): the document seam keys one by
 * the token of an answer (`document.ts`, D432). Probed by doing it, as the engine's own refusal is
 * a `TypeError`. */
function symbolKeysSupported(): boolean {
  try {
    new WeakMap<symbol, true>().set(Symbol("aibi.probe"), true);
    return true;
  } catch {
    return false;
  }
}

/** Whether this engine can run the app: JSON source text access, `JSON.rawJSON`, and symbols as
 * `WeakMap` keys. */
export function supported(): boolean {
  return sourceTextSupported() && "rawJSON" in JSON && typeof JSON.rawJSON === "function" && symbolKeysSupported();
}

/** Start the client before anything renders: `false` (and nothing sealed) if the engine lacks
 * what the client needs, or if a body reader cannot be sealed, for the entry to show
 * `REFUSALS.unsupported` alone. (`engine` is the
 * check, a parameter for the tests.) */
export function start(engine: () => boolean = supported): boolean {
  if (!engine()) {
    return false;
  }
  return sealBodyReaders();
}

/** Give up a body unread. A stream that had already failed rejects its cancel with the engine's error,
 * which must not take the place of the refusal the caller is about to give. */
async function dropped(body: ReadableStream<Uint8Array> | null): Promise<void> {
  await body?.cancel().catch(() => undefined);
}

/** A body's text, read from its stream under `cap`; the stream is cancelled when refused. */
export async function readCapped(response: Response, cap: number = RESPONSE_CAP_BYTES): Promise<string> {
  const body = response.body;
  const declared = response.headers.get("Content-Length");
  if (declared !== null && /^[0-9]{1,16}$/u.test(declared) && Number(declared) > cap) {
    await dropped(body);
    throw new ClientError("tooLarge");
  }
  if (body === null) {
    return "";
  }
  const reader = body.getReader();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let total = 0;
  let text = "";
  try {
    for (;;) {
      const read = await reader.read().catch(() => {
        throw new ClientError("interrupted");
      });
      if (read.done) {
        break;
      }
      total += read.value.byteLength;
      if (total > cap) {
        throw new ClientError("tooLarge");
      }
      text += utf8(decoder, read.value, { stream: true });
    }
    text += utf8(decoder);
  } catch (error) {
    await reader.cancel().catch(() => undefined);
    throw error;
  } finally {
    reader.releaseLock();
  }
  return text;
}

/** One step of the UTF-8 decoder, a malformed sequence refused in fixed words. */
function utf8(decoder: TextDecoder, bytes?: Uint8Array, options?: TextDecodeOptions): string {
  try {
    return decoder.decode(bytes, options);
  } catch {
    throw new ClientError("notUtf8");
  }
}

/** A request's JSON text; a number that is not finite (which `JSON.stringify` writes as `null`)
 * is refused. The type of what it is given is the operation's (`RequestBody`). */
function encode(body: unknown): string {
  return JSON.stringify(body, (_key, value: unknown) => {
    if (typeof value === "number" && !Number.isFinite(value)) {
      throw new ClientError("notFinite");
    }
    return value;
  });
}

/** The JSON body an operation takes, as the generated types say (`never`: it takes none, or one
 * that is no JSON, an upload's, which `send` alone sends: `Carried`). */
export type RequestBody<O extends OperationId> = operations[O] extends {
  readonly requestBody: { readonly content: { readonly "application/json": infer B } };
}
  ? B
  : never;

/** `exchange`'s body argument: the operation's JSON body, or nothing for an operation without
 * one. */
export type BodyArgument<O extends OperationId> = [RequestBody<O>] extends [never] ? [] : [body: RequestBody<O>];

/** `send`'s body argument: `exchange`'s, or an upload's file. */
export type Carried<O extends OperationId> = [O] extends ["upload"] ? [file: File] : BodyArgument<O>;

/** An answer: its HTTP status, its decoded body, and its `Retry-After` in whole seconds (D422: a
 * 429 and a 503 may carry one), `null` without one or with one in another form (an HTTP date, which
 * the server never sends): parsed, never the header's text. */
export interface Answer<O extends OperationId = OperationId> {
  readonly operation: O;
  readonly status: number;
  readonly body: JsonOut;
  readonly retryAfter: number | null;
}

/** A `Retry-After` header's whole seconds (`delay-seconds`, at most ten digits), or `null`. */
export function retryAfterOf(value: string | null): number | null {
  return value !== null && /^[0-9]{1,10}$/u.test(value) ? Number(value) : null;
}

/** A request's `RequestInit`: the method, no ambient credential (`omit`: the server sets no
 * cookie and asks no HTTP authentication of a browser), no redirect followed, nothing cached, and
 * the JSON body encoded here, as a string made afresh for each request (a refused number is
 * refused before anything is sent). */
function prepared(route: Route, headers: Headers, body: unknown): RequestInit {
  headers.set("Accept", "application/json");
  const init: RequestInit = { method: route.method, headers, credentials: "omit", cache: "no-store", redirect: "error" };
  if (body !== undefined) {
    headers.set("Content-Type", "application/json");
    init.body = encode(body);
  }
  return init;
}

/** An upload's `RequestInit` (D473): the file's own bytes, under the one type the route takes, whatever type the
 * browser guessed of its name. The body is the `File`, never its text: a file that changed or went since it was
 * chosen fails the `fetch`, and no request of it arrives. */
function carrying(route: Route, headers: Headers, file: File): RequestInit {
  const init = prepared(route, headers, undefined);
  headers.set("Content-Type", "application/octet-stream");
  init.body = file;
  return init;
}

/** What the operator's client says of a request beside its credentials: its era (D425), and the turn of its
 * clock at which the request leaves (D465). */
export interface Asked {
  readonly era: object;
  readonly turn: number;
}

/** The hook that records the provenance of an answer's nodes (D425): for a 2xx answer that
 * `send` read (`asked` given), `provenance.ts`'s recorder of the route's operation and of the dataset the
 * route names, if it names one; for anything else none, so that an answer `exchange` read, or one of any
 * other status, carries no origin. */
function recording(route: Route, status: number, asked: Asked | null): ((root: JsonOut) => void) | undefined {
  if (asked === null || status < 200 || status > 299) {
    return undefined;
  }
  return recorder(route.operation, { dataset: datasetOf(route), era: asked.era, turn: asked.turn }) ?? undefined;
}

/** The answer to a sent request: refused unread if it is not JSON (by its type), else read
 * through the cap and the decoder (`asked`: `send`'s, the operator client's era and turn, under which a 2xx
 * answer's feeding nodes are recorded; `null` for `exchange`'s). */
async function received<O extends OperationId>(route: Route<O>, response: Response, asked: Asked | null): Promise<Answer<O>> {
  const type = response.headers.get("Content-Type");
  if (type === null || !/^application\/json\s*(?:;|$)/iu.test(type)) {
    await dropped(response.body);
    throw new ClientError("notJson");
  }
  const text = await readCapped(response, capOf(route.operation));
  const body = decode(text, recording(route, response.status, asked));
  return { operation: route.operation, status: response.status, body, retryAfter: retryAfterOf(response.headers.get("Retry-After")) };
}

/** Send a request to a route `routes.ts` made, with the operation's JSON body (its type the
 * generated one: a request integer is a JS number, which no `ServerNumber` is) or none, and read
 * the answer through the cap and the decoder. No credential goes with it: the curator token, the
 * operator's name and the CSRF token are `send`'s alone, which the operator's client
 * (`curator.ts`) calls and nothing else may (the lint, the import-graph test and the build's
 * gate). An answer that is not JSON (by its type) is refused unread. */
export async function exchange<O extends OperationId>(route: Route<O>, ...given: BodyArgument<O>): Promise<Answer<O>> {
  const url = urlOf(route);
  if (url === null || !/^\/(?:api|operator)\/[^\\]*$/u.test(url) || url.includes("//")) {
    throw new ClientError("notARoute");
  }
  const [body] = given;
  const init = prepared(route, new Headers(), body);
  return received(route, await fetch(url, init), null);
}

/** What the operator's client sends beside a request (D423): the curator token (as
 * `Authorization: Bearer`), the operator's name as the `Aibi-Operator` header carries it
 * (percent-encoded, `curator.ts`'s `operatorHeader`), and the CSRF token (`Aibi-CSRF`; `null` for
 * `GET /operator/csrf`, which needs none). */
export interface Credentials {
  readonly token: string;
  readonly operator: string;
  readonly csrf: string | null;
}

/** The curator token's form (D261): `aibi_` and 43 base64url characters. */
export const TOKEN_FORM = Object.freeze(/^aibi_[A-Za-z0-9_-]{43}$/u);

/** An `Aibi-Operator` value's form (D262), upper-case hexadecimal alone (the one encoding the
 * server accepts). */
export const OPERATOR_FORM = Object.freeze(/^(?:[A-Za-z0-9._~-]|%[0-9A-F]{2})+$/u);

/** A CSRF token's form (D263): base64url of an HMAC-SHA256, 43 characters. */
export const CSRF_FORM = Object.freeze(/^[A-Za-z0-9_-]{43}$/u);

/** Why the outcome of a request that may have reached the server is unknown (D423): its `fetch`
 * failed (`network`: no answer came, which says nothing of whether the server acted), the client
 * aborted it (`aborted`: a lock or a forget), or its answer could not be read (`interrupted`,
 * `tooLarge`, `notJson`, `notUtf8`, `undecodable`; `failed` for any other error, which is a fault of
 * this page's own). The operator's client never sends such a
 * request again by itself; the person reads the state afresh. */
export type Unknown = "network" | "aborted" | "interrupted" | "tooLarge" | "notJson" | "notUtf8" | "undecodable" | "failed";

/** The refusals of the client's own that come from reading an answer: an unknown outcome each. */
const UNREAD: ReadonlyMap<Refusal, Unknown> = new Map([
  ["interrupted", "interrupted"],
  ["tooLarge", "tooLarge"],
  ["notJson", "notJson"],
  ["notUtf8", "notUtf8"],
]);

/** Whether an error of `exchange` is no answer arriving, as against an answer this client does not
 * read: a `fetch` that failed or was aborted (anything but the client's own refusals and the
 * decoder's), or an answer cut off (`interrupted`). `typed.ts`'s `invalid` outcome tells its two
 * causes by it. */
export function noAnswer(error: unknown): boolean {
  if (error instanceof ClientError) {
    return error.refusal === "interrupted";
  }
  return !(error instanceof DecodeError);
}

/** What `send` gives: the answer; that the server refused the token (`unauthorized`: a 401, known by its
 * status alone, its body given up unread, so that one that is no JSON or never ends says it as well,
 * D423); or why the outcome is unknown. */
export type Sent<O extends OperationId = OperationId> =
  | { readonly kind: "answer"; readonly answer: Answer<O> }
  | { readonly kind: "unauthorized" }
  | { readonly kind: "unknown"; readonly reason: Unknown };

/** Whether a route's URL is a path under this origin's `/operator/` that no URL parser can move
 * (D423, defence in depth: `routes.ts` makes only such URLs): a single-slash absolute path of
 * printable ASCII, with no backslash, no `//` and no dot segment, plain or percent-encoded (`.`,
 * `..`, `%2e` in any case and mixes of them, which `fetch` removes or climbs). */
function underOperator(url: string): boolean {
  if (!/^\/operator\/[\x21-\x5b\x5d-\x7e]*$/u.test(url) || url.includes("//")) {
    return false;
  }
  const path = url.split(/[?#]/u, 1)[0] ?? "";
  return !path.split("/").some((part) => /^(?:\.|%2e){1,2}$/iu.test(part));
}

/** An attempt id (`Aibi-Attempt`, D477): 256 random bits as 43 base64url characters, one for each `fetch` of
 * a write. A browser sends a write again by itself when a connection closes before its answer, or after a 408
 * or a 421, any number of times, and gives the page the last answer alone; the server runs the first of an
 * id and answers every other `ALREADY_SENT`. No secret. (`crypto.randomUUID` is missing on a plain-HTTP
 * origin that is not this computer's.) */
function attemptId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  return btoa(String.fromCharCode(...bytes)).replaceAll("+", "-").replaceAll("/", "_").replace("=", "");
}

/** Send an operator request (D423): to a route `routes.ts` made under this origin's `/operator/`
 * alone, with the credentials as headers (each refused unsent if it is not in its form, in fixed
 * words that hold none of it), aborted with `signal`. A 2xx answer's nodes that feed a request id
 * are recorded under the route's dataset and `asked`, the operator client's (D425, D465). Never throws once the request may have
 * left: a 401 is `unauthorized`, its body given up unread; a failed `fetch`, an abort, an answer that
 * cannot be read and a fault of the page's own at reading one (`failed`) are an unknown outcome,
 * `{kind: "unknown"}`, which the caller never sends again by itself. A route elsewhere, a
 * credential not in its form and a body with a number that is not finite throw, sending
 * nothing. The body is encoded afresh on each call; an upload's is its file. A write (any request but a `GET`)
 * carries an attempt id drawn for that call alone (`attemptId`), but an upload, whose repeat stores the same
 * bytes under the same name (D477). */
export async function send<O extends OperationId>(
  route: Route<O>,
  credentials: Credentials,
  signal: AbortSignal,
  asked: Asked,
  ...given: Carried<O>
): Promise<Sent<O>> {
  const url = urlOf(route);
  if (url === null || !underOperator(url)) {
    throw new ClientError("notARoute");
  }
  const { token, operator, csrf } = credentials;
  if (!TOKEN_FORM.test(token) || !OPERATOR_FORM.test(operator) || (csrf !== null && !CSRF_FORM.test(csrf))) {
    throw new ClientError("notCredential");
  }
  const headers = new Headers({ Authorization: `Bearer ${token}`, "Aibi-Operator": operator });
  if (csrf !== null) {
    headers.set("Aibi-CSRF", csrf);
  }
  const [body] = given;
  if (route.method !== "GET" && !(body instanceof File)) {
    headers.set("Aibi-Attempt", attemptId());
  }
  const init = body instanceof File ? carrying(route, headers, body) : prepared(route, headers, body);
  init.signal = signal;
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch {
    return { kind: "unknown", reason: signal.aborted ? "aborted" : "network" };
  }
  if (response.status === 401) {
    void dropped(response.body);
    return { kind: "unauthorized" };
  }
  try {
    return { kind: "answer", answer: await received(route, response, asked) };
  } catch (error) {
    if (signal.aborted) {
      return { kind: "unknown", reason: "aborted" };
    }
    const unread = error instanceof ClientError ? UNREAD.get(error.refusal) : undefined;
    return { kind: "unknown", reason: error instanceof DecodeError ? "undecodable" : (unread ?? "failed") };
  }
}
