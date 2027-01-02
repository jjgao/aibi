/**
 * A write that arrives more than once (D477), over every member of the operator's client that writes: the
 * browser, or a proxy, sends one request again by itself, and a restarted server knows nothing of what the one
 * before it was sent. The client's half is held here: each write goes out with an attempt id of its own, never
 * one used before; and a write that may have been made is never told as refused, not made or not sent.
 *
 * The oracle knows what became of each request on the wire and reads no rule of the client's: a write is known
 * not to have been made by the one refusal of the one request that carried it, where that says no more than its
 * own no. `ALREADY_SENT` says that another came before, and `CSRF_REQUIRED` that another process may have had it.
 *
 * Mutants: an id drawn once for a page, or kept for the resend, or missing, or on a read; `ALREADY_SENT` taken
 * for a refusal, for some writes or for all, or at another status; a refusal of the resend told as one, or its
 * 401 that does not lock; a CSRF token that could not be fetched told as not made; the same rules for a read.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createCurator, type Curator, type ImportOutcome, type Outcome, type WriteOutcome } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";
import { hold, stateOf } from "./holds";

const TOKEN = `aibi_${"T0k-_n".repeat(7)}Q`;
const CSRF = `${"CsRf-_".repeat(7)}Z`;
const HANDLE = `ses_${"HaNdLe".repeat(7)}X`;
const DRAFT = `sha256:${"a".repeat(64)}`;
const DRAFT_2 = `sha256:${"b".repeat(64)}`;
const MANIFEST = `sha256:${"c".repeat(64)}`;
const STATE = `{"dataset":"d","latest":2,"labels":[{"label":2,"manifest":"${MANIFEST}","status":"published"}],"session":{"session":7,"base":"${MANIFEST}","draft":"${DRAFT}","opened_by":"operator:Ada"}}`;
const QUEUE = `{"dataset":"d","release":"${MANIFEST}","label":2,"fields":[],"undeclared":[],"proposals":[{"id":4,"descriptor":"t","pointer":"/label","value":"T","remove":false,"proposer":"agent:x","at":"2026-01-01T00:00:00Z","release":"${MANIFEST}","stale":false,"accepted_in_draft":false}],"notes":[],"truncated":0}`;

/** What accepting the queue's one proposal would change: nothing. */
const PREVIEW = `{"dataset":"d","session":7,"draft":"${DRAFT}","proposal":{"id":4,"descriptor":"t","pointer":"/label","value":"T","remove":false,"proposer":"agent:x","at":"2026-01-01T00:00:00Z","release":"${MANIFEST}","stale":false,"accepted_in_draft":false},"state":"${MANIFEST}","content":"${DRAFT_2}","edits_content":"${MANIFEST}","changes":[],"rebuilds":[],"statistics":[],"report_may_change":false,"other_may_change":false,"no_longer_accepted":[],"accepted_again":[]}`;

/** What the session's draft changes: nothing yet. */
const LISTING = `{"dataset":"d","session":7,"base":"${MANIFEST}","draft":"${DRAFT}","state":"${DRAFT_2}","start":0,"total":0,"accepted_total":0,"changes":[],"accepted":[],"cells":[],"statistics":[],"report":false,"other":false}`;

function text(status: number, body: string): Response {
  return new Response(body, { status, headers: { "Content-Type": "application/json" } });
}

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}


interface Request {
  readonly url: string;
  readonly method: string;
  readonly attempt: string | null;
  readonly body: string;
}

let requests: Request[] = [];
let answer: (request: Request) => Response | Promise<Response> = done;

beforeEach(() => {
  requests = [];
  answer = done;
  vi.stubGlobal("fetch", (url: string, init?: RequestInit): Promise<Response> => {
    const request = { url, method: init?.method ?? "GET", attempt: new Headers(init?.headers).get("aibi-attempt"), body: typeof init?.body === "string" ? init.body : "" };
    requests.push(request);
    return Promise.resolve(answer(request));
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

/** What the server answers when it does what it is asked. */
function done(request: Request): Response {
  switch (`${request.method} ${request.url}`) {
    case "GET /operator/csrf":
      return json(200, { csrf: CSRF });
    case "POST /operator/datasets/d/session/open":
      return json(200, { dataset: "d", session: 7, base: MANIFEST, draft: MANIFEST, handle: HANDLE });
    case "POST /operator/datasets/d/session/change":
      return json(200, { dataset: "d", draft: DRAFT_2, accepted: request.body.includes('"accept"') ? [4] : [], edits_content: MANIFEST });
    case `GET /operator/datasets/d/session/proposals/4?draft=${encodeURIComponent(DRAFT)}`:
      return text(200, PREVIEW);
    case "POST /operator/datasets/d/session/publish":
      return json(200, { dataset: "d", session: 7, label: 2, manifest: DRAFT, proposers: { release: null, proposals: [], skipped: [] } });
    case "POST /operator/datasets/d/session/discard":
      return json(200, { dataset: "d", outcome: "discarded" });
    case "POST /operator/datasets/d/withdraw":
      return json(200, { dataset: "d", labels: [] });
    case "GET /operator/datasets/d":
      return text(200, STATE);
    case `GET /operator/datasets/d/session/changes?draft=${encodeURIComponent(DRAFT)}`:
      return text(200, LISTING);
    case `GET /operator/datasets/d/session/descriptors?draft=${encodeURIComponent(DRAFT)}`:
      return json(200, { dataset: "d", session: 7, draft: DRAFT, total: 1, descriptors: [{ descriptor: "t", kind: "table", label: "T" }] });
    case `GET /operator/datasets/d/session/descriptors/t?draft=${encodeURIComponent(DRAFT)}`:
      return json(200, { dataset: "d", session: 7, draft: DRAFT, descriptor: "t", kind: "table", fields: [{ pointer: "/label", held: { value: "T" } }] });
    case "POST /operator/datasets/d/session/preview":
      return json(200, { dataset: "d", session: 7, draft: DRAFT, state: DRAFT_2, edits: (JSON.parse(request.body) as { edits: unknown }).edits, edits_content: MANIFEST, changes: [] });
    case "GET /operator/datasets/d/queue":
    case "GET /operator/datasets/d/queue?release=2":
      return text(200, QUEUE);
    case "POST /operator/datasets/d/session/take-over":
      return json(200, { dataset: "d", session: 7, base: MANIFEST, draft: DRAFT, handle: HANDLE });
    case "POST /operator/datasets/d/uploads?extension=csv":
      return json(200, { dataset: "d", upload: `${"0a".repeat(32)}.csv`, bytes: 4 });
    case "GET /operator/datasets/d/replaces":
      return json(200, { dataset: "d", label: 1, release: MANIFEST, label_held: { value: "D", status: "imported" }, name_held: { value: "D", status: "imported" }, name: "D", min_cell_count: null, allow_row_ids: true, importers: ["aibi.files"], curated: 0, tables: [] });
    case "POST /operator/datasets/d/reimport":
    case "POST /operator/datasets/d/import":
      return json(200, { dataset: "d", label: 1, manifest: MANIFEST, notes: [], changes: [] });
    case "POST /operator/datasets/d/proposals/4/reject":
      return json(200, { dataset: "d", proposal: 4 });
    default:
      return json(200, { datasets: [] });
  }
}

/** A member of a decoded answer's body, by a path of keys. */
function pick(outcome: Outcome, ...keys: (string | number)[]): JsonOut {
  let current: unknown = outcome.kind === "answer" ? outcome.body : null;
  for (const key of keys) {
    current = typeof current === "object" && current !== null ? (Reflect.get(current, key) as unknown) : null;
  }
  return current as JsonOut;
}

interface Write {
  /** The node it sends back from, read before it runs. */
  readonly prepare: (client: Curator) => Promise<JsonOut>;
  readonly run: (client: Curator, node: JsonOut) => Promise<Outcome | WriteOutcome | ImportOutcome>;
}

const state = async (client: Curator): Promise<JsonOut> => pick(await client.dataset("d"));

/** What confirming the label of the draft's one descriptor would change. */
async function previewEdit(client: Curator): Promise<Outcome> {
  const shown = await descriptor(client);
  return client.previewEdit("confirm", pick(shown), pick(shown, "fields", 0), null);
}

/** What confirming all of it would change (D486). */
async function previewWhole(client: Curator): Promise<Outcome> {
  return client.previewWhole("confirm", pick(await descriptor(client)));
}

/** What the label of the draft's one descriptor would become as it is typed (D483). */
async function previewText(client: Curator): Promise<Outcome> {
  return client.previewText("/label", pick(await descriptor(client)), "Typed", "Seen");
}

/** What the key of it would become: none (D489). */
async function previewKey(client: Curator): Promise<Outcome> {
  return client.previewKey(pick(await descriptor(client)), null);
}

async function descriptor(client: Curator): Promise<Outcome> {
  const session = pick(await client.dataset("d"), "session");
  return client.descriptor(session, pick(await client.descriptors(session, null), "descriptors", 0));
}

/** Every member that writes. */
const WRITES: Readonly<Record<string, Write>> = {
  open: { prepare: (client) => stateOf(client, "d", MANIFEST), run: (client, node) => client.open(node) },
  takeOver: { prepare: async (client) => pick(await client.dataset("d"), "session"), run: (client, node) => client.takeOver(node) },
  discard: { prepare: async (client) => pick(await client.changes(pick(await client.dataset("d"), "session"))), run: (client, node) => client.discard(node) },
  acceptProposal: { prepare: async (client) => pick(await client.preview(pick(await client.queue("d"), "proposals", 0))), run: (client, node) => client.acceptProposal(node) },
  rejectProposal: { prepare: async (client) => pick(await client.queue("d"), "proposals", 0), run: (client, node) => client.rejectProposal(node) },
  change: { prepare: async (client) => pick(await previewEdit(client)), run: (client, node) => client.change(node) },
  publish: { prepare: async (client) => pick(await client.changes(pick(await client.dataset("d"), "session"))), run: (client, node) => client.publish(node) },
  withdraw: { prepare: state, run: (client) => client.withdraw("d", MANIFEST) },
  importUploaded: { prepare: async (client) => (await upload(client)).uploaded, run: (client, node) => client.importUploaded(node) },
  "importUploaded, over a release": { prepare: async (client) => (await upload(client, pick(await client.replaces("d")))).uploaded, run: (client, node) => client.importUploaded(node) },
};
const NAMES = Object.keys(WRITES);

/** An upload of a file, the one write that names no attempt: a repeat of it stores the same bytes under the same name,
 * and it imports nothing whatever its answer says (D473). */
async function upload(client: Curator, replaces: JsonOut = null): Promise<{ readonly uploaded: JsonOut }> {
  const file = new File(["a\n1\n"], "a.csv");
  const importing = replaces === null ? { dataset: "d", file, original: "a.csv", name: null } : client.reimporting(replaces, file, "a.csv");
  const outcome = typeof importing === "string" ? { kind: importing } : await client.upload(importing);
  return { uploaded: "uploaded" in outcome ? outcome.uploaded : null };
}

/** Every member that asks the server and writes nothing, and the ones that ask it nothing. */
const READS: Readonly<Record<string, (client: Curator) => Promise<Outcome>>> = {
  datasets: (client) => client.datasets(),
  dataset: (client) => client.dataset("d"),
  queue: (client) => client.queue("d"),
  replaces: (client) => client.replaces("d"),
  queueAt: async (client) => client.queueAt(pick(await client.dataset("d"), "labels", 0)),
  changes: async (client) => client.changes(pick(await client.dataset("d"), "session")),
  preview: async (client) => client.preview(pick(await client.queue("d"), "proposals", 0)),
  descriptors: async (client) => client.descriptors(pick(await client.dataset("d"), "session"), null),
  descriptor,
  previewEdit,
  previewKey,
  previewText,
  previewWhole,
};
const QUIET = ["refuses", "refusesText", "behind", "forget", "held", "install", "recordedAs", "reimporting", "replaceable", "subscribe", "unlock", "view"];

async function ready(): Promise<Curator> {
  const client = createCurator(
    { wall: () => 1_800_000_000_000, monotonic: () => 1000 },
    { set: () => 1, clear: () => undefined },
  );
  expect((await client.unlock(TOKEN, "Ada")).kind).toBe("unlocked");
  await hold(client, "d", { session: 7, base: MANIFEST, draft: DRAFT }, HANDLE);
  return client;
}

const refusal = (status: number, code: string, limit?: string): Response =>
  json(status, { refusals: [{ code, path: null, message: [{ text: "m" }], alternatives: [], ...(limit === undefined ? {} : { limit: { name: limit, max: 1 } }) }] });
const lost = (): Promise<Response> => Promise.reject(new TypeError("Failed to fetch"));

/** What a request can come back as; `no`: whether it says that this request, by itself, did nothing. */
const ANSWERS: Readonly<Record<string, { readonly give: (request: Request) => Response | Promise<Response>; readonly no: boolean }>> = {
  done: { give: done, no: false },
  "ALREADY_SENT": { give: () => refusal(409, "ALREADY_SENT"), no: false },
  "ALREADY_SENT beside another": { give: () => json(409, { refusals: ["CONFLICT", "ALREADY_SENT"].map((code) => ({ code, path: null, message: [{ text: "m" }], alternatives: [] })) }), no: false },
  CSRF_REQUIRED: { give: () => refusal(403, "CSRF_REQUIRED"), no: true },
  CONFLICT: { give: () => refusal(409, "CONFLICT"), no: true },
  NO_SESSION: { give: () => refusal(409, "NO_SESSION"), no: true },
  INVALID_VALUE: { give: () => refusal(422, "INVALID_VALUE"), no: true },
  "the operator's rate": { give: () => refusal(429, "LIMIT_EXCEEDED", "operator_requests"), no: true },
  "too many refused tokens": { give: () => refusal(429, "LIMIT_EXCEEDED", "token_failures"), no: true },
  "a 401": { give: () => refusal(401, "TOKEN_REQUIRED"), no: true },
  "a 500": { give: () => refusal(500, "INTERNAL_ERROR"), no: false },
  "no answer": { give: lost, no: false },
};
const LOCKING = ["too many refused tokens", "a 401"];

/** How the CSRF token's own request can end. */
const TOKENS: Readonly<Record<string, () => Response | Promise<Response>>> = {
  given: () => json(200, { csrf: CSRF }),
  "a 500": () => refusal(500, "INTERNAL_ERROR"),
  "a 401": () => refusal(401, "TOKEN_REQUIRED"),
  "too many refused tokens": () => refusal(429, "LIMIT_EXCEEDED", "token_failures"),
  "no token in it": () => json(200, {}),
  "no answer": lost,
};

interface Way {
  readonly first: string;
  readonly token: string | null;
  readonly second: string | null;
}

/** The ways a write's first request, the CSRF token's and the second can end. */
const WAYS = Object.keys(ANSWERS).flatMap((first): Way[] => {
  if (first !== "CSRF_REQUIRED") {
    return [{ first, token: null, second: null }];
  }
  return Object.keys(TOKENS).flatMap((token): Way[] => (token === "given" ? Object.keys(ANSWERS).map((second) => ({ first, token, second })) : [{ first, token, second: null }]));
});

describe("a write that may have arrived more than once (D477)", () => {
  it("every member of the client writes, reads or asks nothing: none is left out here", async () => {
    const client = await ready();
    expect([...new Set(NAMES.map((name) => name.replace(/,.*$/u, ""))), "upload", ...Object.keys(READS), ...QUIET].sort()).toEqual(Reflect.ownKeys(client).map(String).sort());
    for (const [name, read] of Object.entries(READS)) {
      requests = [];
      expect((await read(client)).kind, name).toBe("answer");
      // Three reads carry a body, so each is a POST, which the server wants an attempt's id of as of every other (D471, D477).
      const posted = requests.filter(({ method }) => method !== "GET").map(({ method, url, attempt }) => [method, url, /^[A-Za-z0-9_-]{43}$/u.test(attempt ?? "")]);
      expect(posted, name).toEqual(["previewEdit", "previewKey", "previewText", "previewWhole"].includes(name) ? [["POST", "/operator/datasets/d/session/preview", true]] : []);
      expect(requests.every(({ method, attempt }) => method !== "GET" || attempt === null), name).toBe(true);
    }
  });

  it.each(NAMES)("%s: is told as refused, not made or locked only where one request carried it and that one's own no is known", async (name) => {
    const write = WRITES[name];
    if (write === undefined) {
      throw new Error(name);
    }
    const ids: (string | null)[] = [];
    const told = new Set<string>();
    for (const { first, token, second } of WAYS) {
      answer = done;
      const client = await ready();
      const node = await write.prepare(client);
      requests = [];
      const given = [first, second].flatMap((way) => (way === null ? [] : [way]));
      const left = given.map((way) => ANSWERS[way]);
      answer = (request) => (request.method === "GET" ? (TOKENS[token ?? "given"]?.() ?? lost()) : (left.shift()?.give(request) ?? lost()));
      const outcome = await write.run(client, node);
      const way = `${first}, ${String(token)}, ${String(second)}`;
      const sent = requests.filter(({ method }) => method !== "GET");
      expect(sent.length, way).toBe(given.length);
      // What is so of the write: made where a request was answered so, and known not to be by its only one's no.
      const made = given.at(-1) === "done";
      const not = given.length === 1 && token === null && ANSWERS[first]?.no === true;
      // (`Outcome` gives any status but a 2xx as `refused`, with its status: a 5xx is told as nothing known.)
      const kind = outcome.kind === "answer" ? "done" : outcome.kind === "refused" && outcome.status > 499 ? "unknown" : outcome.kind;
      told.add(kind);
      if (made) {
        expect(kind, way).toBe("done");
      } else if (not) {
        expect(["refused", "not-made", "locked"], way).toContain(kind);
      } else {
        expect(kind, way).toBe("unknown");
      }
      // A refused token locks, whichever request it answers.
      const locks = LOCKING.some((one) => one === given.at(-1) || one === token);
      expect(client.view().locked, way).toBe(locks);
      // What was read before may be so no longer, but where nothing was done; a lock ends it all.
      expect(client.behind(node), way).toBe(!locks);
      for (const { attempt } of sent) {
        expect(String(attempt), way).toMatch(/^[A-Za-z0-9_-]{43}$/u);
        ids.push(attempt);
      }
      expect(requests.filter(({ method }) => method === "GET").every(({ attempt }) => attempt === null), way).toBe(true);
    }
    expect([...told].sort()).toEqual(name === "withdraw" ? ["done", "locked", "refused", "unknown"] : ["done", "not-made", "refused", "unknown"]);
    // No id was used twice: not for a resend, and not by two pages.
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("upload, which imports nothing, goes with no attempt id, and is told as its last answer says", async () => {
    for (const second of ["CONFLICT", "a 500", "done"]) {
      answer = done;
      const client = await ready();
      requests = [];
      let sent = 0;
      answer = (request) => {
        sent += request.method === "GET" ? 0 : 1;
        return request.method === "GET" ? done(request) : sent === 1 ? refusal(403, "CSRF_REQUIRED") : (ANSWERS[second]?.give(request) ?? lost());
      };
      const outcome = await client.upload({ dataset: "d", file: new File(["a\n1\n"], "a.csv"), original: "a.csv", name: null });
      expect(outcome.kind, second).toBe(second === "done" ? "done" : "refused");
      expect(requests.filter(({ method }) => method !== "GET").map(({ attempt }) => attempt), second).toEqual([null, null]);
    }
  });

  it("ALREADY_SENT is known by its code and its status alone: at another status it is that status's", async () => {
    for (const status of [400, 403, 404, 408, 422]) {
      answer = done;
      const client = await ready();
      answer = () => refusal(status, "ALREADY_SENT");
      expect(await client.withdraw("d", MANIFEST), String(status)).toMatchObject({ kind: "refused", status });
    }
    answer = done;
    const client = await ready();
    answer = () => json(409, { refusals: [{ code: "CONFLICT", path: null, message: [{ text: "ALREADY_SENT" }], alternatives: [] }] });
    expect(await client.withdraw("d", MANIFEST)).toMatchObject({ kind: "refused", codes: ["CONFLICT"] });
  });

  it.each(Object.keys(READS))("%s, a read, is told what the second answer says after CSRF_REQUIRED", async (name) => {
    const client = await ready();
    const read = READS[name];
    let asked = 0;
    answer = (request) => {
      if (request.url === "/operator/csrf") {
        return json(200, { csrf: CSRF });
      }
      asked += 1;
      return done(request);
    };
    await read?.(client);
    // The read's own request is the last of those it makes: refuse that one, and its second sending.
    const own = asked;
    let count = 0;
    answer = (request) => {
      if (request.url === "/operator/csrf") {
        return json(200, { csrf: CSRF });
      }
      count += 1;
      return count < own ? done(request) : refusal(403, "CSRF_REQUIRED");
    };
    expect(await read?.(client)).toMatchObject({ kind: "refused", codes: ["CSRF_REQUIRED"] });
    expect(count).toBe(own + 1);
  });
});
