/**
 * The operator screens' seam (D462, `src/api/reads.ts`), over the page's own client as the page loads
 * it, against the server's own answers (`tests/fixtures/operator-answers.json`, which a core test
 * holds to the server). Whole domains, each with an oracle that reads no table and no link:
 *
 * - **The answers**: each read's fixture is `ok`, and unboxed it is exactly the JSON the server sent
 *   (`unboxed` throws on a raw string, an unfrozen node or a value of any other kind).
 * - **The outcomes**: every outcome the client has, exhaustively by the types (`REASONS`, `LOCKS` and
 *   `WHATS` are records of the client's own unions, so a reason it gains does not compile until it is
 *   here), at each of the reads; every status with every kind of body.
 * - **The link**: every object of every boxed answer, and every way of copying one, handed to
 *   `readQueueAt`: sent from a dataset state's `labels[]` alone, else refused with the client's own
 *   reason, sending nothing; and the same, for what a draft holds, handed to `readDescriptors` and `readDescriptor`
 *   (D480): an id is taken from the list that named it and from no other answer, of the session's own dataset, and an
 *   answer that is of another dataset, draft or descriptor than was asked for is not shown. A descriptor is asked for by
 *   an entry of the queue or of what the draft changes too (D481).
 * - **Nothing writes**: every read the module exports, called, sends one `GET`, or, of what an edit would change, the one
 *   `POST` that the server answers without changing anything (D471).
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Curator, LockReason, Outcome } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";
import type { HeldDescriptor, HeldList, OpenProposal, OpenSession, ReadOperation, ReadOutcome, ReleaseLabel, ShownDescriptor } from "../../src/api/reads";
import { hold, type Shown } from "./holds";
import { walksEveryPlace } from "./time";

walksEveryPlace();

const TOKEN = `aibi_${"T0k-_n".repeat(7)}Q`;
const CSRF = `${"CsRf-_".repeat(7)}Z`;

interface Fixture {
  readonly operation: string;
  readonly method: string;
  readonly path: string;
  readonly status: number;
  readonly body: string;
}

const ANSWERS = (JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/operator-answers.json"), "utf8")) as { answers: Fixture[] }).answers;

function fixture(at: string, method = "GET"): string {
  const found = ANSWERS.find((answer) => answer.method === method && answer.path === at);
  if (found === undefined) {
    throw new Error(`no fixture ${at}`);
  }
  return found.body;
}

const STATE = fixture("/operator/datasets/d");
const QUEUE = fixture("/operator/datasets/d/queue");
const DATASETS = fixture("/operator/datasets");
const DRAFT = (JSON.parse(STATE) as { session: { draft: string } }).session.draft;
const CHANGES = fixture(`/operator/datasets/d/session/changes?draft=${DRAFT}`);
const PREVIEW = fixture(`/operator/datasets/d/session/proposals/2?draft=${DRAFT}`);
const HOLDS = "/operator/datasets/d/session/descriptors";
const PART = fixture(`${HOLDS}?draft=${DRAFT}`);
const PART_AFTER = fixture(`${HOLDS}?draft=${DRAFT}&after=dataset`);
const DESCRIPTOR = fixture(`${HOLDS}/sites?draft=${DRAFT}`);
const EDIT = fixture("/operator/datasets/d/session/preview", "POST");
/** The manifest of its published release, and what withdrawing that one would change (D490). */
const RELEASE = (JSON.parse(STATE) as { labels: { manifest: string }[] }).labels[1]?.manifest ?? "";
const WITHDRAWAL = fixture(`/operator/datasets/d/withdrawal?release=${RELEASE}`);
const WITHDRAWN = fixture("/operator/datasets/d/queue?release=1");

const HANDLE = `ses_${"h".repeat(43)}`;

/** Each operation's own 200 body. */
const BODIES: Readonly<Record<ReadOperation, string>> = { datasets: DATASETS, dataset_state: STATE, queue: QUEUE, session_changes: CHANGES, accept_preview: PREVIEW, session_descriptors: PART, session_descriptor: DESCRIPTOR, edits_preview: EDIT, withdraw_preview: WITHDRAWAL };

// ---------------------------------------------------------------------------------------------
// The page: its modules, loaded afresh for each test (the client is a module's one).

interface Sent {
  readonly url: string;
  readonly method: string;
}

let sent: Sent[] = [];
let answer: (url: string, body?: string) => Response | Promise<Response>;

const text = (status: number, body: string, headers: Record<string, string> = {}): Response => new Response(status === 204 || status === 205 || status === 304 ? null : body, { status, headers: { "Content-Type": "application/json", ...headers } });

/** What the server answers for a text that is typed (D483): as for the confirmation of the same field, of the edit that was asked. */
const TYPED = JSON.stringify({ ...(JSON.parse(EDIT) as object), edits: [{ op: "set", descriptor: "sites", pointer: "/definition", value: "Typed" }] });
/** And for its key, which has none (D489). */
const KEYED = JSON.stringify({ ...(JSON.parse(EDIT) as object), edits: [{ op: "set", descriptor: "sites", pointer: "/fields/primary_key", value: null }] });
/** And for the confirmation of all of it (D486). */
const ALL = JSON.stringify({ ...(JSON.parse(EDIT) as object), edits: [{ op: "confirm", descriptor: "sites" }] });

/** The server: the fixtures at their paths; any other dataset's answers are `d`'s, under its own name. */
function served(url: string, body = ""): Response {
  if (url === "/operator/csrf") {
    return text(200, JSON.stringify({ csrf: CSRF }));
  }
  const at = decodeURIComponent(url);
  const found = ANSWERS.find((one) => one.path === at && (one.method === "GET" || one.operation === "edits_preview"));
  if (found !== undefined) {
    return text(found.status, body.includes("/fields/primary_key") ? KEYED : body.includes('"op":"set"') ? TYPED : body.includes('"op":"confirm"') && !body.includes('"pointers"') ? ALL : found.body);
  }
  const dataset = /^\/operator\/datasets\/([a-z]+)/u.exec(url)?.[1] ?? "";
  return text(200, (/\/queue(\?|$)/u.test(url) ? QUEUE : /\/changes\?/u.test(url) ? CHANGES : STATE).replace('"dataset":"d"', `"dataset":"${dataset}"`));
}

beforeEach(() => {
  sent = [];
  answer = served;
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit): Promise<Response> => {
    sent.push({ url, method: init?.method ?? "GET" });
    return url === "/operator/csrf" ? served(url) : answer(url, typeof init?.body === "string" ? init.body : "");
  });
});

afterEach(() => {
  vi.doUnmock("../../src/api/operator");
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

type Page = Awaited<ReturnType<typeof load>>;

/** The page's modules, all of one graph: the seam, the boxes it makes, the decoder, the link. */
async function load() {
  return {
    reads: await import("../../src/api/reads"),
    box: await import("../../src/api/box"),
    decoder: await import("../../src/api/decode"),
    link: await import("../../src/api/link"),
    index: await import("../../src/api"),
  };
}

/** The page, with its own client unlocked. */
async function page(): Promise<Page & { readonly operator: Curator }> {
  vi.resetModules();
  const loaded = await load();
  const { operator } = await import("../../src/api/operator");
  expect(await operator.unlock(TOKEN, "Ada")).toEqual({ kind: "unlocked" });
  sent = [];
  return { ...loaded, operator };
}

/** The page with a client whose reads give one outcome: how the seam is given what the client gives. */
async function given(outcome: (loaded: { readonly decode: (text: string) => JsonOut }) => Outcome): Promise<Page> {
  vi.resetModules();
  const held: Outcome[] = [];
  const read = (): Promise<Outcome> => (held[0] === undefined ? Promise.reject(new Error("no outcome")) : Promise.resolve(held[0]));
  vi.doMock("../../src/api/operator", () => ({ operator: { datasets: read, dataset: read, queue: read, queueAt: read, changes: read, preview: read, descriptors: read, descriptor: read, previewEdit: read, previewKey: read, previewText: read, previewWhole: read, withdrawal: read } }));
  const loaded = await load();
  held.push(outcome({ decode: (body) => loaded.decoder.decode(body) }));
  return loaded;
}

/** The dataset `d`'s id, as a screen has it: from the answer's own box, through `idOf`. */
async function idOf(loaded: Page, raw = "d"): Promise<Parameters<Page["reads"]["readQueue"]>[0]> {
  const id = loaded.index.idOfAddress(raw);
  if (id === null) {
    throw new Error(`no id ${raw}`);
  }
  return Promise.resolve(id);
}

/** The value of an outcome that must be `ok`. */
function ok<T>(outcome: ReadOutcome<T>): T {
  if (outcome.kind !== "ok") {
    throw new Error(`no value: ${JSON.stringify(outcome)}`);
  }
  return outcome.value;
}

/** The open session of `d`'s state, as a screen has it. */
async function sessionOf(loaded: Page): Promise<OpenSession> {
  const state = await loaded.reads.readDataset(await idOf(loaded));
  return (state.kind === "ok" && "session" in state.value ? state.value.session : undefined) as OpenSession;
}

/** The descriptor `sites` of the draft of the session that the page holds, as a screen has it. */
async function sitesOf(loaded: Page): Promise<ShownDescriptor> {
  if ("operator" in loaded) {
    await hold(loaded.operator as Curator, "d", (JSON.parse(STATE) as { session: Shown }).session, HANDLE);
  }
  const session = await sessionOf(loaded);
  const first = await loaded.reads.readDescriptors(session, null);
  const part = await loaded.reads.readDescriptors(session, (first.kind === "ok" ? first.value : undefined) as HeldList);
  const shown = await loaded.reads.readDescriptor(session, (part.kind === "ok" && "descriptors" in part.value ? part.value.descriptors[0] : undefined) as HeldDescriptor);
  return (shown.kind === "ok" ? shown.value : undefined) as ShownDescriptor;
}

/** The reads, by name: each with its operation and a call of it from a fresh page. */
const CALLS: Readonly<Record<string, { readonly operation: ReadOperation; readonly url: string; readonly method?: "POST"; readonly call: (loaded: Page) => Promise<ReadOutcome<unknown>> }>> = {
  readDatasets: { operation: "datasets", url: "/operator/datasets", call: ({ reads }) => reads.readDatasets() },
  readDataset: { operation: "dataset_state", url: "/operator/datasets/d", call: async (loaded) => loaded.reads.readDataset(await idOf(loaded)) },
  readQueue: { operation: "queue", url: "/operator/datasets/d/queue", call: async (loaded) => loaded.reads.readQueue(await idOf(loaded)) },
  readQueueAt: {
    operation: "queue",
    url: "/operator/datasets/d/queue?release=2",
    call: async (loaded) => {
      const state = await loaded.reads.readDataset(await idOf(loaded));
      sent = [];
      const label = state.kind === "ok" && "labels" in state.value ? state.value.labels[1] : undefined;
      return loaded.reads.readQueueAt(label as ReleaseLabel);
    },
  },
  readChanges: {
    operation: "session_changes",
    url: `/operator/datasets/d/session/changes?draft=${encodeURIComponent(DRAFT)}`,
    call: async (loaded) => {
      const state = await loaded.reads.readDataset(await idOf(loaded));
      sent = [];
      const session = state.kind === "ok" && "session" in state.value ? state.value.session : undefined;
      return loaded.reads.readChanges(session as OpenSession);
    },
  },
  readDescriptors: {
    operation: "session_descriptors",
    url: `${HOLDS}?draft=${encodeURIComponent(DRAFT)}`,
    call: async (loaded) => {
      const session = await sessionOf(loaded);
      sent = [];
      return loaded.reads.readDescriptors(session, null);
    },
  },
  "readDescriptors, the part after one": {
    operation: "session_descriptors",
    url: `${HOLDS}?draft=${encodeURIComponent(DRAFT)}&after=dataset`,
    call: async (loaded) => {
      const session = await sessionOf(loaded);
      const part = await loaded.reads.readDescriptors(session, null);
      sent = [];
      return loaded.reads.readDescriptors(session, (part.kind === "ok" ? part.value : undefined) as HeldList);
    },
  },
  readDescriptor: {
    operation: "session_descriptor",
    url: `${HOLDS}/sites?draft=${encodeURIComponent(DRAFT)}`,
    call: async (loaded) => {
      const session = await sessionOf(loaded);
      const first = await loaded.reads.readDescriptors(session, null);
      const part = await loaded.reads.readDescriptors(session, (first.kind === "ok" ? first.value : undefined) as HeldList);
      sent = [];
      return loaded.reads.readDescriptor(session, (part.kind === "ok" && "descriptors" in part.value ? part.value.descriptors[0] : undefined) as HeldDescriptor);
    },
  },
  readPreview: {
    operation: "accept_preview",
    url: `/operator/datasets/d/session/proposals/2?draft=${encodeURIComponent(DRAFT)}`,
    call: async (loaded) => {
      const queue = await loaded.reads.readQueue(await idOf(loaded));
      // It is asked in the session the page holds, at its draft.
      if ("operator" in loaded) {
        await hold(loaded.operator as Curator, "d", (JSON.parse(STATE) as { session: Shown }).session, HANDLE);
      }
      sent = [];
      const proposal = queue.kind === "ok" && "proposals" in queue.value ? queue.value.proposals[0] : undefined;
      return loaded.reads.readPreview(proposal as OpenProposal);
    },
  },
  readEdit: {
    operation: "edits_preview",
    url: "/operator/datasets/d/session/preview",
    method: "POST",
    call: async (loaded) => {
      const shown = await sitesOf(loaded);
      sent = [];
      const field = ((shown as ShownDescriptor | undefined)?.fields ?? []).find(({ pointer }) => loaded.box.readText(pointer) === "/definition");
      return loaded.reads.readEdit("confirm", shown, field as ShownDescriptor["fields"][number], null);
    },
  },
  readWhole: {
    operation: "edits_preview",
    url: "/operator/datasets/d/session/preview",
    method: "POST",
    call: async (loaded) => {
      const shown = await sitesOf(loaded);
      sent = [];
      return loaded.reads.readWhole("confirm", shown);
    },
  },
  readText: {
    operation: "edits_preview",
    url: "/operator/datasets/d/session/preview",
    method: "POST",
    call: async (loaded) => {
      const shown = await sitesOf(loaded);
      sent = [];
      // Where the client is a stand-in, no descriptor was read: one without a field, of which the seam finds no value.
      return loaded.reads.readText("/definition", "operator" in loaded ? shown : ({ fields: [] } as unknown as ShownDescriptor), "Typed", null);
    },
  },
  readKey: {
    operation: "edits_preview",
    url: "/operator/datasets/d/session/preview",
    method: "POST",
    call: async (loaded) => {
      const shown = await sitesOf(loaded);
      sent = [];
      return loaded.reads.readKey("operator" in loaded ? shown : ({ fields: [] } as unknown as ShownDescriptor), null);
    },
  },
  readWithdrawal: {
    operation: "withdraw_preview",
    url: `/operator/datasets/d/withdrawal?release=${encodeURIComponent(RELEASE)}`,
    call: async (loaded) => {
      const state = await loaded.reads.readDataset(await idOf(loaded));
      sent = [];
      const label = state.kind === "ok" && "labels" in state.value ? state.value.labels[1] : undefined;
      return loaded.reads.readWithdrawal(label as ReleaseLabel);
    },
  },
};
const NAMES = Object.keys(CALLS);

/** A boxed value as the JSON it was made from: every string from a box, every number from a box; throws
 * on anything raw, unfrozen or unknown. */
function unboxed(value: unknown, loaded: Page): unknown {
  const { box } = loaded;
  if (value === null || typeof value === "boolean") {
    return value;
  }
  if (box.isServerNumber(value)) {
    return Number(box.textOf(value));
  }
  if (box.ServerText.holds(value)) {
    return box.readText(value);
  }
  if (typeof value !== "object" || !Object.isFrozen(value)) {
    throw new Error(`raw, or unfrozen: ${typeof value}`);
  }
  if (Array.isArray(value)) {
    return value.map((item: unknown) => unboxed(item, loaded));
  }
  if (value instanceof box.BoxedMap) {
    return Object.fromEntries(box.entriesOf(value).map(([key, member]) => [box.readText(key), unboxed(member, loaded)]));
  }
  const record = value as Record<string, unknown>;
  const kind = record["kind"];
  if (kind === "text" || kind === "data") {
    // A segment, as the walk normalises it (D399).
    return { [kind]: unboxed(record[kind], loaded), ...(record["truncated"] === true ? { truncated: true } : {}) };
  }
  return Object.fromEntries(Object.entries(record).map(([key, member]) => [key, unboxed(member, loaded)]));
}

// ---------------------------------------------------------------------------------------------

describe("a read of the server's own answer (D462)", () => {
  it.each(NAMES)("%s sends one request to its path, and gives the answer boxed, whole and frozen", async (name) => {
    const loaded = await page();
    const read = CALLS[name];
    const value = ok(await (read?.call(loaded) ?? Promise.reject(new Error("no read"))));
    expect(sent).toEqual([{ url: read?.url, method: read?.method ?? "GET" }]);
    expect(unboxed(value, loaded)).toEqual(JSON.parse(read?.url.endsWith("&after=dataset") === true ? PART_AFTER : name === "readText" ? TYPED : name === "readKey" ? KEYED : name === "readWhole" ? ALL : BODIES[read?.operation ?? "queue"]));
  });

  it("the fixtures hold what the reads are for: two labels, an open session, fields, proposals and notes", () => {
    const state = JSON.parse(STATE) as { labels: unknown[]; session: unknown };
    const queue = JSON.parse(QUEUE) as Record<string, unknown[]>;
    expect([state.labels.length, state.session !== null, queue["proposals"]?.length]).toEqual([2, true, 2]);
    expect(queue["fields"]?.length).toBeGreaterThan(5);
    expect(queue["notes"]?.length).toBeGreaterThan(0);
  });

  it("the queue as of a withdrawn release is its refusal, boxed", async () => {
    const loaded = await page();
    const state = ok(await loaded.reads.readDataset(await idOf(loaded)));
    const outcome = await loaded.reads.readQueueAt(state.labels[0] as ReleaseLabel);
    expect(sent.at(-1)).toEqual({ url: "/operator/datasets/d/queue?release=1", method: "GET" });
    expect(outcome).toMatchObject({ kind: "refused", status: 409, retryAfter: null });
    const refusals = outcome.kind === "refused" ? outcome.refusals : [];
    expect({ refusals: unboxed(refusals, loaded) }).toEqual(JSON.parse(WITHDRAWN));
  });

  it("a dataset's id goes from a boxed answer to the next read through idOf", async () => {
    const loaded = await page();
    const [first] = ok(await loaded.reads.readDatasets()).datasets;
    const id = first === undefined ? null : loaded.index.idOf(first.dataset);
    expect(id === null ? null : (await loaded.reads.readQueue(id)).kind).toBe("ok");
    expect(sent.at(-1)?.url).toBe("/operator/datasets/d/queue");
  });
});

describe("the outcomes: the client's, exhaustively, at each read (D462)", () => {
  type Reason = Extract<Outcome, { readonly kind: "unknown" }>["reason"];
  type What = Extract<Outcome, { readonly kind: "invalid" }>["what"];
  const LOCKS: Readonly<Record<LockReason, true>> = { start: true, forgotten: true, idle: true, token: true, failures: true, page: true, restored: true };
  const REASONS: Readonly<Record<Reason, true>> = { network: true, aborted: true, interrupted: true, tooLarge: true, notJson: true, notUtf8: true, undecodable: true, failed: true, stale: true, repeated: true, session: true };
  const WHATS: Readonly<Record<What, true>> = { token: true, name: true, dataset: true, edits: true, session: true, node: true, origin: true, stale: true, member: true, id: true, busy: true };
  /** How each kind of the client's outcomes but an answer and a refusal comes to a screen. */
  const KINDS: Readonly<Record<Exclude<Outcome["kind"], "answer" | "refused">, readonly (readonly [Outcome, ReadOutcome<never>])[]>> = {
    locked: (Object.keys(LOCKS) as LockReason[]).map((reason) => [{ kind: "locked", reason }, { kind: "locked", reason }]),
    unknown: (Object.keys(REASONS) as Reason[]).map((reason) => [{ kind: "unknown", reason }, { kind: "unknown", reason }]),
    invalid: (Object.keys(WHATS) as What[]).map((what) => [{ kind: "invalid", what }, { kind: "unsent", what }]),
  };

  it.each(NAMES.flatMap((name) => Object.values(KINDS).flat().map(([from, to]) => [name, JSON.stringify(from), from, to] as const)))("%s: %s", async (name, _case, from, to) => {
    const outcome = await CALLS[name]?.call(await given(() => from));
    expect(outcome).toStrictEqual(to);
    expect(Object.isFrozen(outcome)).toBe(true);
  });

  const REFUSAL = '{"refusals":[{"code":"NOT_FOUND","path":null,"message":[{"text":"words"},{"data":"d"},{"data":"cut","truncated":true}]}]}';

  /** Every body an answer may have, by what the seam reads it as at a 200 of `operation` and at a refusal. */
  const SHAPES_OF = (operation: ReadOperation): readonly (readonly [name: string, body: string, at200: "ok" | "unreadable", refused: "refused" | "unreadable"])[] => [
    ["its own component", BODIES[operation], "ok", "unreadable"],
    ...(Object.keys(BODIES) as ReadOperation[]).filter((other) => other !== operation).map((other) => [`${other}'s component`, BODIES[other], "unreadable", "unreadable"] as const),
    ["its component with a member more", BODIES[operation].replace("{", '{"more":1,'), "unreadable", "unreadable"],
    ["refusals", REFUSAL, "unreadable", "refused"],
    ["no refusal in them", '{"refusals":[]}', "unreadable", "unreadable"],
    ["refusals of another shape", '{"refusals":[{"code":"NOT_FOUND"}]}', "unreadable", "unreadable"],
    ["refusals with a member more", REFUSAL.replace("{", '{"more":1,'), "unreadable", "unreadable"],
    ["null", "null", "unreadable", "unreadable"],
    ["a list", "[]", "unreadable", "unreadable"],
  ];
  const OK_STATUSES = [200, 201, 202, 203, 204, 206, 226, 299];
  const REFUSED_STATUSES = [300, 304, 399, 400, 401, 403, 404, 405, 409, 422, 429, 500, 502, 503, 504, 599];

  it.each(NAMES)("%s: every status with every body: `ok` a 200 the walk reads, `refused` a 400 or more that is refusals, else `unreadable`", async (name) => {
    const operation = CALLS[name]?.operation ?? "queue";
    const wrong: string[] = [];
    let judged = 0;
    for (const [shape, body, at200, refused] of SHAPES_OF(operation)) {
      for (const status of [...OK_STATUSES, ...REFUSED_STATUSES]) {
        const answered = status <= 299;
        const retryAfter = status % 2 === 0 ? 7 : null;
        const loaded = await given(({ decode }) => (answered ? { kind: "answer", status, body: decode(body) } : { kind: "refused", status, codes: ["RAW"], body: decode(body), retryAfter }));
        const outcome = await CALLS[name]?.call(loaded);
        const kind = answered ? (status === 200 ? at200 : "unreadable") : status >= 400 ? refused : "unreadable";
        const keys = { ok: "kind,value", refused: "kind,refusals,retryAfter,status", unreadable: "kind" }[kind];
        const right =
          outcome?.kind === kind &&
          Object.isFrozen(outcome) &&
          Object.keys(outcome).sort().join() === keys &&
          (outcome.kind !== "refused" || (outcome.status === status && outcome.retryAfter === retryAfter && JSON.stringify({ refusals: unboxed(outcome.refusals, loaded) }) === body));
        judged += 1;
        if (!right) {
          wrong.push(`${shape} at ${String(status)}: ${String(outcome?.kind)}, not ${kind}`);
        }
      }
    }
    expect(wrong).toEqual([]);
    expect(judged).toBe(16 * 24);
  });

  it.each([
    ["seven seconds", { "Retry-After": "7" }, 7],
    ["none", {}, null],
    ["a date, which the server never sends", { "Retry-After": "Fri, 25 Dec 2026 00:00:00 GMT" }, null],
  ])("a refusal's Retry-After comes through the client: %s", async (_case, headers, expected) => {
    const loaded = await page();
    answer = () => text(429, REFUSAL, headers);
    expect(await loaded.reads.readDatasets()).toMatchObject({ kind: "refused", status: 429, retryAfter: expected });
  });

  it("through the client itself: a 401 locks, a locked client sends nothing, a fetch that fails and an answer that is no JSON are unknown", async () => {
    const loaded = await page();
    answer = () => Promise.reject(new TypeError("Failed to fetch"));
    expect(await loaded.reads.readDatasets()).toEqual({ kind: "unknown", reason: "network" });
    answer = () => new Response("<html>", { status: 502, headers: { "Content-Type": "text/html" } });
    expect(await loaded.reads.readDatasets()).toEqual({ kind: "unknown", reason: "notJson" });
    answer = () => text(401, REFUSAL);
    expect(await loaded.reads.readDatasets()).toEqual({ kind: "locked", reason: "token" });
    sent = [];
    expect(await loaded.reads.readQueue(await idOf(loaded))).toEqual({ kind: "locked", reason: "token" });
    expect(sent).toEqual([]);
  });
});

describe("a list longer than a call can take as arguments (R81: an outcome, never a throw)", () => {
  const LONG = 1_000_000;
  it.each([
    ["dataset_state", "labels"],
    ["queue", "proposals"],
  ] as const)("%s: a 200 whose %s are 1,000,000 elements is unreadable, not a rejection", async (name, member) => {
    const loaded = await page();
    answer = () => text(200, `{"dataset":"d","${member}":[${"0,".repeat(LONG - 1)}0]}`);
    const id = await idOf(loaded);
    expect(await (name === "queue" ? loaded.reads.readQueue(id) : loaded.reads.readDataset(id))).toEqual({ kind: "unreadable" });
  });
});

describe("the link: the queue as of a release is asked with the dataset state's own label alone (D462, D425)", () => {
  /** Every object of a boxed answer, with its path from the root (`a.b[]`). */
  function objects(value: unknown, at = ""): { readonly at: string; readonly value: object }[] {
    if (typeof value !== "object" || value === null) {
      return [];
    }
    const under = Array.isArray(value)
      ? value.flatMap((item: unknown) => objects(item, `${at}[]`))
      : Object.entries(value).flatMap(([key, member]) => objects(member, at === "" ? key : `${at}.${key}`));
    return [{ at, value }, ...under];
  }

  /** What handing over a node at each path comes to, by the plan's own table: the feed is sent, the other
   * feeding paths are of another operation or path, and every other node is none the client knows. */
  const FEEDING: Readonly<Record<string, "ok" | "origin">> = {
    "dataset_state labels[]": "ok",
    "dataset_state session": "origin",
    "queue proposals[]": "origin",
    "session_changes next": "origin",
    // The answer itself, and each dataset of the list, of which the screens ask what the client knows (D465).
    "datasets datasets[]": "origin",
    "dataset_state ": "origin",
    "queue ": "origin",
    "session_changes ": "origin",
    "accept_preview ": "origin",
    "accept_preview proposal": "origin",
    "session_descriptors ": "origin",
    "session_descriptors descriptors[]": "origin",
    "session_descriptor ": "origin",
    "session_descriptor fields[]": "origin",
    "edits_preview ": "origin",
    "withdraw_preview ": "origin",
    // What names a descriptor (D481).
    "queue fields[]": "origin",
    "queue undeclared[]": "origin",
    "session_changes changes[]": "origin",
    "session_changes accepted[]": "origin",
    "session_descriptor columns[]": "origin",
  };

  it.each([
    ["readDatasets", 0, 1],
    ["readDataset", 2, 2],
    ["readQueue", 0, 23],
    ["readQueueAt", 0, 23],
    ["readChanges", 0, 3],
    ["readPreview", 0, 2],
    ["readDescriptors", 0, 2],
    ["readDescriptor", 0, 9],
    ["readEdit", 0, 1],
    ["readWhole", 0, 1],
    ["readText", 0, 1],
    ["readKey", 0, 1],
    ["readWithdrawal", 0, 1],
  ])("every object of %s's answer: %i sent, %i of another origin, every other no node", async (name, ok_, origin) => {
    const loaded = await page();
    const root = ok(await (CALLS[name]?.call(loaded) ?? Promise.reject(new Error("no read"))));
    const operation = CALLS[name]?.operation ?? "queue";
    // What is linked at all is what feeds: the client would refuse the others by itself, a link of theirs or none.
    const linked = objects(root).filter(({ value }) => loaded.link.linkedOf(value) !== null);
    expect(linked.map(({ at }) => `${operation} ${at}`).filter((at) => FEEDING[at] === undefined)).toEqual([]);
    expect(linked).toHaveLength(ok_ + origin);
    const counts = { ok: 0, origin: 0, node: 0 };
    const wrong: string[] = [];
    answer = (url) => (/\/queue\?release=[12]$/u.test(url) ? text(200, QUEUE) : text(500, "{}"));
    for (const { at, value } of objects(root)) {
      sent = [];
      const want = FEEDING[`${operation} ${at}`] ?? "node";
      const outcome = await loaded.reads.readQueueAt(value as ReleaseLabel);
      counts[want] += 1;
      const right = want === "ok" ? outcome.kind === "ok" && sent.length === 1 : outcome.kind === "unsent" && outcome.what === want && sent.length === 0;
      if (!right) {
        wrong.push(`${at}: ${JSON.stringify(outcome.kind)}, ${String(sent.length)} sent, not ${want}`);
      }
    }
    expect(wrong).toEqual([]);
    expect([counts.ok, counts.origin]).toEqual([ok_, origin]);
    expect(counts.node).toBeGreaterThan(3);
  });

  /** Every way a screen could make a value of a boxed label's look: none is one. */
  const COPIES: readonly (readonly [string, (label: ReleaseLabel) => unknown])[] = [
    ["a spread", (label) => ({ ...label })],
    ["a frozen spread", (label) => Object.freeze({ ...label })],
    ["Object.assign", (label) => Object.assign({}, label)],
    ["Object.create", (label) => Object.create(label) as unknown],
    ["Object.create with its members", (label) => Object.create(Object.prototype, Object.getOwnPropertyDescriptors(label)) as unknown],
    ["a Proxy", (label) => new Proxy(label, {})],
    ["a composed node", (label) => ({ label: label.label, manifest: label.manifest, status: label.status })],
    ["a list of it", (label) => [label]],
    ["a record of it", (label) => ({ label })],
    ["its number's box", (label) => label.label],
    ["its text's box", (label) => label.manifest],
    ["Reflect.construct", (label) => Reflect.construct(function made(this: object) {
      Object.assign(this, label);
    }, []) as unknown],
    ["null", () => null],
    ["nothing", () => undefined],
    ["a number", () => 2],
    ["a string", () => "2"],
  ];

  it.each(COPIES)("%s of a label is no node: refused, sending nothing", async (_case, copy) => {
    const loaded = await page();
    const label = ok(await loaded.reads.readDataset(await idOf(loaded))).labels[1] as ReleaseLabel;
    sent = [];
    expect(await loaded.reads.readQueueAt(copy(label) as ReleaseLabel)).toEqual({ kind: "unsent", what: "node" });
    expect(sent).toEqual([]);
    // The control: the label itself, after every copy of it, is sent.
    expect((await loaded.reads.readQueueAt(label)).kind).toBe("ok");
  });

  it("structuredClone of a boxed label itself throws or gives no node", async () => {
    const loaded = await page();
    const label = ok(await loaded.reads.readDataset(await idOf(loaded))).labels[1] as ReleaseLabel;
    const cloned = (): unknown => {
      try {
        return structuredClone(label);
      } catch {
        return null;
      }
    };
    expect(await loaded.reads.readQueueAt(cloned() as ReleaseLabel)).toEqual({ kind: "unsent", what: "node" });
  });

  it("the decoded node itself is no boxed one, and no value a screen holds gives it", async () => {
    const loaded = await page();
    const read = await loaded.operator.dataset("d");
    const labels = read.kind === "answer" ? (read.body as { labels: JsonOut[] }).labels : [];
    expect(await loaded.reads.readQueueAt(labels[1] as never)).toEqual({ kind: "unsent", what: "node" });
    expect((await loaded.operator.queueAt(labels[1] ?? null)).kind).toBe("answer");
  });

  it("a label is asked of the dataset its state was read from, whatever was read since; an answer that says it is another dataset's feeds nothing (D465)", async () => {
    const loaded = await page();
    const e = ok(await loaded.reads.readDataset(await idOf(loaded, "e")));
    expect(loaded.box.readText(e.dataset)).toBe("e");
    ok(await loaded.reads.readDataset(await idOf(loaded, "d")));
    sent = [];
    await loaded.reads.readQueueAt(e.labels[1] as ReleaseLabel);
    expect(sent).toEqual([{ url: "/operator/datasets/e/queue?release=2", method: "GET" }]);
    answer = () => text(200, STATE);
    const wrong = ok(await loaded.reads.readDataset(await idOf(loaded, "e")));
    expect(loaded.box.readText(wrong.dataset)).toBe("d");
    sent = [];
    expect(await loaded.reads.readQueueAt(wrong.labels[1] as ReleaseLabel)).toEqual({ kind: "unsent", what: "node" });
    expect(await loaded.reads.readChanges(wrong.session as OpenSession)).toEqual({ kind: "unsent", what: "node" });
    expect(sent).toEqual([]);
  });

  it("a label of an earlier era is refused as stale: after a lock, an unlock again, and of another page's client", async () => {
    const loaded = await page();
    const label = ok(await loaded.reads.readDataset(await idOf(loaded))).labels[1] as ReleaseLabel;
    loaded.operator.forget();
    sent = [];
    expect(await loaded.reads.readQueueAt(label)).toEqual({ kind: "unsent", what: "stale" });
    expect(await loaded.operator.unlock(TOKEN, "Ada")).toEqual({ kind: "unlocked" });
    sent = [];
    expect(await loaded.reads.readQueueAt(label)).toEqual({ kind: "unsent", what: "stale" });
    const other = await page();
    expect(await other.reads.readQueueAt(label)).toEqual({ kind: "unsent", what: "node" });
    expect(sent).toEqual([]);
  });

  it("the link is to the very node: each label of a state asks for its own release, in any order", async () => {
    const loaded = await page();
    const { labels } = ok(await loaded.reads.readDataset(await idOf(loaded)));
    for (const [index, release] of [[1, 2], [0, 1], [1, 2]] as const) {
      sent = [];
      await loaded.reads.readQueueAt(labels[index] as ReleaseLabel);
      expect(sent.map(({ url }) => url)).toEqual([`/operator/datasets/d/queue?release=${String(release)}`]);
    }
  });

  it("an answer the walk refuses leaves no link behind it: nothing of it is given", async () => {
    const loaded = await page();
    answer = () => text(200, STATE.replace('"published"', '"gone"'));
    expect(await loaded.reads.readDataset(await idOf(loaded))).toStrictEqual({ kind: "unreadable" });
  });
});

type Unboxed<K extends "readQueue" | "readChanges"> = Extract<Awaited<ReturnType<Page["reads"][K]>>, { readonly kind: "ok" }>["value"];

describe("what a draft holds is asked by the list's own nodes alone (D480, D471)", () => {
  /** Every object of a value, and the value of each member that is one. */
  const objects = (value: unknown): readonly object[] =>
    typeof value !== "object" || value === null ? [] : [value, ...(Array.isArray(value) ? value : Object.values(value)).flatMap((member: unknown) => objects(member))];

  it("of every object of every answer, a part of the list alone is taken for the part after it, and for a descriptor an element of one, an entry of the queue or one of what the draft changes (D481); any other, and a copy of either, sends nothing", async () => {
    const loaded = await page();
    const session = await sessionOf(loaded);
    const parts = new Set<object>();
    const listed = new Set<object>();
    const last = new Set<object>();
    const every: object[] = [];
    for (const name of NAMES) {
      const value = ok(await (CALLS[name]?.call(loaded) ?? Promise.reject(new Error("no read")))) as object;
      every.push(...objects(value));
      if (CALLS[name]?.operation === "session_descriptors") {
        const part = value as HeldList;
        parts.add(part);
        part.descriptors.forEach((one) => listed.add(one));
      }
      if (CALLS[name]?.operation === "queue") {
        const queue = value as Unboxed<"readQueue">;
        [...queue.fields, ...queue.undeclared, ...queue.proposals].forEach((one) => listed.add(one));
      }
      if (name === "readChanges") {
        const listing = value as Unboxed<"readChanges">;
        [...listing.changes, ...listing.accepted].forEach((one) => listed.add(one));
      }
    }
    // The last part has no part after it: nothing is asked for.
    answer = () => text(200, PART.replace(/,"next":"[^"]*"/u, ""));
    const end = ok(await loaded.reads.readDescriptors(session, null));
    last.add(end);
    every.push(end);
    answer = served;
    expect([parts.size, listed.size, every.length > 200]).toEqual([2, 2 + 2 * 22 + 1, true]);
    const copies = [...parts, ...listed].flatMap((one) => [{ ...one }, Object.freeze({ ...one }), Object.create(one) as object, new Proxy(one, {}), [one], {}]);
    const wrong: string[] = [];
    const node = (value: object): boolean => loaded.link.linkedOf(value) !== null;
    for (const value of [...every, ...copies]) {
      for (const [taken, own, url, call] of [
        ["part", parts, `${HOLDS}?draft=${encodeURIComponent(DRAFT)}&after=`, () => loaded.reads.readDescriptors(session, value as HeldList)],
        ["element", listed, `${HOLDS}/`, () => loaded.reads.readDescriptor(session, value as HeldDescriptor)],
      ] as const) {
        sent = [];
        const outcome = await call();
        const what = outcome.kind === "unsent" ? outcome.what : outcome.kind;
        const want = last.has(value) && taken === "part" ? "member" : node(value) ? "origin" : "node";
        if (own.has(value) ? sent.length !== 1 || sent[0]?.url.startsWith(url) !== true : sent.length !== 0 || what !== want) {
          wrong.push(`${taken}: ${what}, ${String(sent.length)} sent, not ${want}`);
        }
      }
    }
    expect(wrong).toEqual([]);
  });

  it("the draft is the session's own, and each id is asked for of the dataset the session is of: one of another dataset's list sends nothing", async () => {
    const loaded = await page();
    const session = await sessionOf(loaded);
    const other = ok(await loaded.reads.readDataset(await idOf(loaded, "e"))).session as OpenSession;
    answer = () => text(200, PART.replace('"dataset":"d"', '"dataset":"e"'));
    const theirs = ok(await loaded.reads.readDescriptors(other, null));
    sent = [];
    expect(await loaded.reads.readDescriptors(session, theirs)).toEqual({ kind: "unsent", what: "origin" });
    expect(await loaded.reads.readDescriptor(session, theirs.descriptors[0] as HeldDescriptor)).toEqual({ kind: "unsent", what: "origin" });
    expect(sent).toEqual([]);
    await loaded.reads.readDescriptor(other, theirs.descriptors[0] as HeldDescriptor);
    expect(sent.map(({ url }) => url)).toEqual([`/operator/datasets/e/session/descriptors/dataset?draft=${encodeURIComponent(DRAFT)}`]);
  });

  it.each([
    ["another dataset", ['"dataset":"d"', '"dataset":"e"']],
    ["another draft", [DRAFT, `sha256:${"0".repeat(64)}`]],
    ["another descriptor", ['"descriptor":"sites"', '"descriptor":"visits"']],
  ] as const)("an answer that says it is of %s than was asked for is not shown", async (what, [from, to]) => {
    const loaded = await page();
    const session = await sessionOf(loaded);
    const first = ok(await loaded.reads.readDescriptors(session, null));
    const second = ok(await loaded.reads.readDescriptors(session, first));
    answer = () => text(200, DESCRIPTOR.replaceAll(from, to));
    expect(await loaded.reads.readDescriptor(session, second.descriptors[0] as HeldDescriptor)).toEqual({ kind: "unknown", reason: "undecodable" });
    if (what !== "another descriptor") {
      answer = () => text(200, PART.replaceAll(from, to));
      expect(await loaded.reads.readDescriptors(session, null)).toEqual({ kind: "unknown", reason: "undecodable" });
    }
  });

  it("an answer of another session with the very same draft is not shown, and is told from one of no session: what the draft changes, what it holds, a descriptor and what an accept or an edit would change alike", async () => {
    const loaded = await page();
    const shown = await sitesOf(loaded);
    const field = shown.fields.find(({ pointer }) => loaded.box.readText(pointer) === "/definition") as ShownDescriptor["fields"][number];
    const proposal = ok(await loaded.reads.readQueue(await idOf(loaded))).proposals[0] as OpenProposal;
    const session = await sessionOf(loaded);
    const first = ok(await loaded.reads.readDescriptors(session, null));
    const listed = ok(await loaded.reads.readDescriptors(session, first)).descriptors[0] as HeldDescriptor;
    const reads = [
      [CHANGES, () => loaded.reads.readChanges(session)],
      [PART, () => loaded.reads.readDescriptors(session, null)],
      [DESCRIPTOR, () => loaded.reads.readDescriptor(session, listed)],
      [PREVIEW, () => loaded.reads.readPreview(proposal)],
      [EDIT, () => loaded.reads.readEdit("confirm", shown, field, null)],
    ] as const;
    for (const [body, read] of reads) {
      expect(body).toContain('"session":2,');
      for (const [to, want] of [
        ['"session":2,', { kind: "ok" }],
        ['"session":3,', { kind: "unknown", reason: "session" }],
        ['"session":20,', { kind: "unknown", reason: "session" }],
        ['"session":"2",', { kind: "unknown", reason: "session" }],
        ["", body === PREVIEW || body === EDIT ? { kind: "unknown", reason: "undecodable" } : { kind: "unreadable" }],
      ] as const) {
        answer = () => text(200, body.replace('"session":2,', to));
        expect(await read(), to).toMatchObject(want);
      }
      // Another draft too: it is no answer to this read, whichever session it is of.
      answer = () => text(200, body.replace('"session":2,', '"session":3,').replaceAll(DRAFT, `sha256:${"0".repeat(64)}`));
      expect(await read()).toEqual({ kind: "unknown", reason: "undecodable" });
    }
  });

  it("an id that is not in the document's form is never sent, wherever the server wrote it", async () => {
    const loaded = await page();
    const session = await sessionOf(loaded);
    const part = (id: string): string => JSON.stringify({ ...(JSON.parse(PART) as object), descriptors: [{ descriptor: id, kind: "table", label: "L" }], next: id });
    for (const id of ["", "..", "a/b", "a__b", "Sites", "sites ", "sites\n", "rel:", "x:y", `a.${"b".repeat(65)}`, "a.b.c", `rel:a.b${"+c".repeat(600)}`]) {
      answer = () => text(200, part(id));
      const found = ok(await loaded.reads.readDescriptors(session, null));
      sent = [];
      expect(await loaded.reads.readDescriptors(session, found), id).toEqual({ kind: "unsent", what: "member" });
      expect(await loaded.reads.readDescriptor(session, found.descriptors[0] as HeldDescriptor), id).toEqual({ kind: "unsent", what: "member" });
      expect(sent).toEqual([]);
    }
    for (const id of ["dataset", "a", "a.b", "rel:a.b", "rel:a.b+c", "cov:a.b", "ep:os_months"]) {
      answer = () => text(200, part(id));
      const found = ok(await loaded.reads.readDescriptors(session, null));
      sent = [];
      await loaded.reads.readDescriptors(session, found);
      await loaded.reads.readDescriptor(session, found.descriptors[0] as HeldDescriptor);
      expect([new URL(sent[0]?.url ?? "", "http://x").searchParams.get("after"), decodeURIComponent(new URL(sent[1]?.url ?? "", "http://x").pathname.split("/").at(-1) ?? "")]).toEqual([id, id]);
    }
  });
});

describe("nothing the seam exports writes (D462)", () => {
  it("its run-time exports are thirteen reads, the words' door, what may be edited and what may be typed; and every read, called, sends GETs alone, but for the preview of an edit, which is a POST", async () => {
    const loaded = await page();
    expect(Object.keys(loaded.reads).sort()).toEqual([...new Set(NAMES.map((name) => name.replace(/,.*$/u, ""))), "REMOVABLE", "editOf", "editsOf", "fieldOf", "heldAt", "isStatement", "refusesText", "wordOf"].sort());
    const urls = new Set<string>();
    for (const name of NAMES) {
      sent = [];
      await CALLS[name]?.call(loaded);
      expect(sent.length, name).toBeGreaterThan(0);
      expect(sent.filter(({ method }) => method !== "GET").map(({ url }) => url), name).toEqual(["readEdit", "readWhole", "readText", "readKey"].includes(name) ? ["/operator/datasets/d/session/preview"] : []);
      sent.forEach(({ url }) => urls.add(url));
    }
    expect([...urls].sort()).toEqual([...new Set(Object.values(CALLS).map(({ url }) => url))].sort());
  });
});

describe("the operator's closed words (D462)", () => {
  it("wordOf gives a vocabulary's own word for its text, and null for any other: every vocabulary against every word", async () => {
    vi.resetModules();
    const loaded = await load();
    const { OPERATOR_VOCABULARIES } = await import("../../src/api/generated/operator-shapes");
    const names = Object.keys(OPERATOR_VOCABULARIES) as (keyof typeof OPERATOR_VOCABULARIES)[];
    const words = [...new Set(names.flatMap((name): readonly string[] => OPERATOR_VOCABULARIES[name])), "", "Published", "published ", "block", "constructor", "0"];
    let given_ = 0;
    for (const name of names) {
      const own: readonly string[] = OPERATOR_VOCABULARIES[name];
      for (const word of words) {
        const found = loaded.reads.wordOf(loaded.box.boxText(word), name);
        expect([name, word, found]).toEqual([name, word, own.includes(word) ? word : null]);
        given_ += found === null ? 0 : 1;
      }
    }
    expect(names).toHaveLength(14);
    expect(given_).toBe(names.reduce((sum, name) => sum + OPERATOR_VOCABULARIES[name].length, 0));
  });
});
