/**
 * The epoch against every timing (D423; n1 of the review of the request half's plan): a brute
 * force over where a lock falls relative to a late answer, for each operation that writes to the
 * client's closure (`unlock`, `open`, `change`, `publish`, `discard`, and the request half's
 * `takeOver` and `acceptProposal`, D425) and those that do not (`withdraw`, `rejectProposal`,
 * `queueAt`); the request half's take the node they send back from, read before the late
 * request. The answer is late and ignores the abort (a server that answers anyway); the lock
 * is a forget, a `pagehide`, the idle timer past the limit, or a 401 to another request of the
 * same epoch (for `unlock`, a forget or a `pagehide`: the client is locked while it unlocks, so
 * neither the idle timer nor another request of its epoch exists); it falls before the answer arrives, or after it, at every microtask from 0 to 80,
 * or after a macrotask. Whatever the timing, once the lock has happened the client is locked and
 * holds nothing (no handle, nothing it would send), and unlocked again it holds no handle either. A `commit` run in a later step than the epoch
 * check (an `await` between them) fails here.
 *
 * Also (n8): a 2xx answer's body given to a caller is the decoded root itself (identity: a later
 * provenance tag keyed on it holds), and an opening's is not given at all; and the idle lock before each
 * operation sends nothing.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createCurator, type Curator, IDLE_LIMIT_MS, type Outcome, type WriteOutcome } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";
import { editOf, EDITS, hold, holds, stateOf, withdrawalOf, withdrawnJson } from "./holds";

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
  /** Whether it is a change by an edit of a field, not by an accept. */
  readonly edits: boolean;
}

/** The fake server: each request is answered by `answer` at once, or held (`hold` names it by
 * `METHOD url`) until the test releases it with a response, whatever the abort says. */
let requests: Request[] = [];
let held = new Map<string, (response: Response) => void>();
let holding = new Set<string>();
let answer: (request: Request) => Response = () => json(404, {});

beforeEach(() => {
  requests = [];
  held = new Map();
  holding = new Set();
  vi.stubGlobal("fetch", (url: string, init?: RequestInit): Promise<Response> => {
    const request = { url, method: init?.method ?? "GET", edits: typeof init?.body === "string" && init.body.includes('"confirm"') };
    requests.push(request);
    const key = `${request.method} ${url}`;
    if (holding.has(key)) {
      holding.delete(key);
      return new Promise<Response>((resolve) => {
        held.set(key, resolve);
      });
    }
    return Promise.resolve(answer(request));
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

function server(request: Request): Response {
  switch (`${request.method} ${request.url}`) {
    case "GET /operator/csrf":
      return json(200, { csrf: CSRF });
    case "POST /operator/datasets/d/session/open":
      return json(200, { dataset: "d", session: 7, base: MANIFEST, draft: MANIFEST, handle: HANDLE });
    case "POST /operator/datasets/d/session/change":
      return json(200, { dataset: "d", draft: DRAFT_2, accepted: request.edits ? [] : [4], edits_content: request.edits ? EDITS : MANIFEST });
    case `GET /operator/datasets/d/session/proposals/4?draft=${encodeURIComponent(DRAFT)}`:
      return text(200, PREVIEW);
    case "POST /operator/datasets/d/session/publish":
      return json(200, { dataset: "d", session: 7, label: 2, manifest: DRAFT, proposers: { release: null, proposals: [], skipped: [] } });
    case "POST /operator/datasets/d/session/discard":
      return json(200, { dataset: "d", outcome: "discarded" });
    case "POST /operator/datasets/d/withdraw":
      return json(200, withdrawnJson("d", MANIFEST));
    case "GET /operator/datasets/d":
      return text(200, STATE);
    case `GET /operator/datasets/d/session/changes?draft=${encodeURIComponent(DRAFT)}`:
      return text(200, LISTING);
    case "GET /operator/datasets/d/queue":
    case "GET /operator/datasets/d/queue?release=2":
      return text(200, QUEUE);
    case "POST /operator/datasets/d/session/take-over":
      return json(200, { dataset: "d", session: 7, base: MANIFEST, draft: DRAFT, handle: HANDLE });
    case "POST /operator/datasets/d/proposals/4/reject":
      return json(200, { dataset: "d", proposal: 4 });
    default:
      return json(200, { datasets: [] });
  }
}

class Target {
  readonly listeners = new Map<string, ((event: Event) => void)[]>();
  addEventListener(type: string, listener: (event: Event) => void): void {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }
  removeEventListener(): void {
    // never called
  }
  dispatchEvent(): boolean {
    return true;
  }
  fire(type: string): void {
    for (const listener of this.listeners.get(type) ?? []) {
      listener({ type, isTrusted: false } as unknown as Event);
    }
  }
}

interface Rig {
  readonly client: Curator;
  readonly window: Target;
  readonly idle: () => void;
}

function rig(): Rig {
  let wall = 1_800_000_000_000;
  let monotonic = 1000;
  const timers: (() => void)[] = [];
  const client = createCurator(
    { wall: () => wall, monotonic: () => monotonic },
    {
      set: (run) => {
        timers.push(run);
        return timers.length;
      },
      clear: () => undefined,
    },
  );
  const window = new Target();
  client.install({ window, document: new Target() });
  return {
    client,
    window,
    idle: () => {
      wall += IDLE_LIMIT_MS;
      monotonic += IDLE_LIMIT_MS;
      for (const run of [...timers]) {
        run();
      }
    },
  };
}

type Operation = "unlock" | "open" | "change" | "publish" | "discard" | "withdraw" | "takeOver" | "rejectProposal" | "acceptProposal" | "queueAt";
type Lock = "forget" | "pagehide" | "idle" | "401";

/** A member of a decoded answer's body, by a path of keys. */
function pick(outcome: Outcome, ...keys: (string | number)[]): JsonOut {
  let current: unknown = outcome.kind === "answer" ? outcome.body : null;
  for (const key of keys) {
    current = typeof current === "object" && current !== null ? (Reflect.get(current, key) as unknown) : null;
  }
  return current as JsonOut;
}

interface Plan {
  readonly key: string;
  readonly session: boolean;
  /** What the operation sends back from, read before it runs (the request half's). */
  readonly prepare?: (client: Curator) => Promise<JsonOut>;
  readonly run: (client: Curator, node: JsonOut) => Promise<unknown>;
}

const OPERATIONS: Readonly<Record<Operation, Plan>> = {
  unlock: { key: "GET /operator/csrf", session: false, run: (client) => client.unlock(TOKEN, "Ada") },
  open: { key: "POST /operator/datasets/d/session/open", session: false, prepare: (client) => stateOf(client, "d", MANIFEST), run: (client, node) => client.open(node) },
  change: { key: "POST /operator/datasets/d/session/change", session: true, prepare: (client) => editOf(client, "d", { session: 7, base: MANIFEST, draft: DRAFT }), run: (client, node) => client.change(node) },
  publish: {
    key: "POST /operator/datasets/d/session/publish",
    session: true,
    prepare: async (client) => pick(await client.changes(pick(await client.dataset("d"), "session"))),
    run: (client, node) => client.publish(node),
  },
  discard: {
    key: "POST /operator/datasets/d/session/discard",
    session: true,
    prepare: async (client) => pick(await client.changes(pick(await client.dataset("d"), "session"))),
    run: (client, node) => client.discard(node),
  },
  withdraw: { key: "POST /operator/datasets/d/withdraw", session: false, prepare: (client) => withdrawalOf(client, "d", MANIFEST), run: (client, node) => client.withdraw(node) },
  takeOver: {
    key: "POST /operator/datasets/d/session/take-over",
    session: false,
    prepare: async (client) => pick(await client.dataset("d"), "session"),
    run: (client, node) => client.takeOver(node),
  },
  rejectProposal: {
    key: "POST /operator/datasets/d/proposals/4/reject",
    session: false,
    prepare: async (client) => pick(await client.queue("d"), "proposals", 0),
    run: (client, node) => client.rejectProposal(node),
  },
  acceptProposal: {
    key: "POST /operator/datasets/d/session/change",
    session: true,
    prepare: async (client) => pick(await client.preview(pick(await client.queue("d"), "proposals", 0))),
    run: (client, node) => client.acceptProposal(node),
  },
  queueAt: {
    key: "GET /operator/datasets/d/queue?release=2",
    session: false,
    prepare: async (client) => pick(await client.dataset("d"), "labels", 0),
    run: (client, node) => client.queueAt(node),
  },
};

/** The session a case's client holds. */
const holdOne = (client: Curator): Promise<void> => hold(client, "d", { session: 7, base: MANIFEST, draft: DRAFT }, HANDLE);

const LOCKS: readonly Lock[] = ["forget", "pagehide", "idle", "401"];

/** Where the lock falls: before the late answer, after it at a microtask, or after a macrotask. */
const TIMINGS: readonly (number | "before" | "macrotask")[] = ["before", ...Array.from({ length: 81 }, (_, index) => index), "macrotask"];

async function microtasks(count: number): Promise<void> {
  for (let step = 0; step < count; step += 1) {
    await Promise.resolve();
  }
}

/** One case: what the client holds once the operation and the lock are both done. */
async function trial(operation: Operation, lock: Lock, timing: number | "before" | "macrotask"): Promise<{ locked: boolean; holds: boolean; sent: number }> {
  answer = server;
  const { client, window, idle } = rig();
  const plan = OPERATIONS[operation];
  if (operation !== "unlock") {
    await client.unlock(TOKEN, "Ada");
  }
  if (plan.session) {
    await holdOne(client);
  }
  const node = plan.prepare === undefined ? null : await plan.prepare(client);
  let other: Promise<unknown> = Promise.resolve();
  if (lock === "401") {
    holding.add("GET /operator/datasets");
    other = client.datasets();
  }
  holding.add(plan.key);
  const running = plan.run(client, node);
  await vi.waitFor(() => {
    expect(held.has(plan.key)).toBe(true);
  });
  const fire = (): void => {
    switch (lock) {
      case "forget":
        client.forget();
        break;
      case "pagehide":
        window.fire("pagehide");
        break;
      case "idle":
        idle();
        break;
      case "401":
        held.get("GET /operator/datasets")?.(json(401, { refusals: [{ code: "TOKEN_REQUIRED", path: null, message: [], alternatives: [] }] }));
        break;
    }
  };
  if (timing === "before") {
    fire();
  }
  held.get(plan.key)?.(server({ url: plan.key.split(" ")[1] ?? "", method: plan.key.split(" ")[0] ?? "", edits: operation === "change" }));
  if (timing === "macrotask") {
    await new Promise((resolve) => setTimeout(resolve, 0));
    fire();
  } else if (timing !== "before") {
    await microtasks(timing);
    fire();
  }
  await running;
  await other;
  await new Promise((resolve) => setTimeout(resolve, 0));
  const before = requests.length;
  const after = await client.datasets();
  const sent = requests.length - before;
  const locked = client.view().locked && after.kind === "locked";
  // A handle kept through the lock would be sent after the next unlock.
  await client.unlock(TOKEN, "Ada");
  return { locked, holds: client.view().locked || (await holds(client, "d")), sent };
}

describe("a lock against a late answer, at every timing", () => {
  it.each((Object.keys(OPERATIONS) as Operation[]).flatMap((operation) => LOCKS.filter((lock) => operation !== "unlock" || lock === "forget" || lock === "pagehide").map((lock) => [operation, lock] as const)))(
    "%s, and a lock by %s: once both are done, locked and holding nothing",
    async (operation, lock) => {
      const wrong: string[] = [];
      for (const timing of TIMINGS) {
        const found = await trial(operation, lock, timing);
        if (!found.locked || found.holds || found.sent !== 0) {
          wrong.push(`${String(timing)}: ${JSON.stringify(found)}`);
        }
      }
      expect(wrong).toEqual([]);
    },
    60_000,
  );

  it("would see a write after the check: with no lock at all, the operations do hold (the trial's control)", async () => {
    answer = server;
    const { client } = rig();
    await client.unlock(TOKEN, "Ada");
    expect((await client.open(await stateOf(client, "d", MANIFEST))).kind).toBe("done");
    expect([client.view().locked, await holds(client, "d")]).toEqual([false, true]);
  });
});

describe("what a caller is given (n8)", () => {
  it("a 2xx body is the decoded root itself; an opening's and a change's are not given", async () => {
    vi.resetModules();
    const parse = vi.spyOn(JSON, "parse");
    try {
      const fresh = await import("../../src/api/curator");
      answer = server;
      const client = fresh.createCurator();
      await client.unlock(TOKEN, "Ada");
      const roots = (): unknown[] => parse.mock.results.map((result) => result.value as unknown);
      for (const [name, run] of [
        ["datasets", () => client.datasets()],
        ["dataset", () => client.dataset("d")],
        ["queue", () => client.queue("d")],
      ] as const) {
        const outcome: Outcome = await run();
        expect(outcome.kind, name).toBe("answer");
        expect(outcome.kind === "answer" && outcome.body === roots().at(-1), name).toBe(true);
      }
      expect(await client.withdraw(await withdrawalOf(client, "d", MANIFEST))).toEqual({ kind: "done" });
      expect(await client.open(await stateOf(client, "d", MANIFEST))).toEqual({ kind: "done" });
      expect(await client.change(await editOf(client, "d", { session: 7, base: MANIFEST, draft: MANIFEST }))).toEqual({ kind: "done" });
    } finally {
      parse.mockRestore();
    }
  });

  it.each(Object.keys(OPERATIONS).filter((name) => name !== "unlock"))("the idle lock before %s sends nothing", async (operation) => {
    answer = server;
    const { client, idle } = rig();
    await client.unlock(TOKEN, "Ada");
    const plan = OPERATIONS[operation as Operation];
    if (plan.session) {
      await holdOne(client);
    }
    const node = plan.prepare === undefined ? null : await plan.prepare(client);
    idle();
    const before = requests.length;
    const outcome = (await plan.run(client, node)) as Outcome | WriteOutcome;
    // The timer's lock starts an era: a node read before it is stale (D425); a write a screen sends says so in
    // its own words (`WriteOutcome`, D464).
    expect((outcome.kind === "unsent" && outcome.why === "stale") || outcome.kind === "locked" || (outcome.kind === "invalid" && (outcome.what === "session" || outcome.what === "stale"))).toBe(true);
    expect(requests.length).toBe(before);
    expect(client.view()).toEqual({ locked: true, reason: "idle" });
  });

  it.each(["datasets", "dataset", "queue", "open", "withdraw"] as const)("the idle lock checked before %s itself: past the limit with no timer run, nothing is sent", async (operation) => {
    answer = server;
    let wall = 1_800_000_000_000;
    const client = createCurator({ wall: () => wall, monotonic: () => 0 }, { set: () => 0, clear: () => undefined });
    await client.unlock(TOKEN, "Ada");
    const state = await stateOf(client, "d", MANIFEST);
    const withdrawal = await withdrawalOf(client, "d", MANIFEST);
    wall += IDLE_LIMIT_MS;
    const before = requests.length;
    const run = { datasets: () => client.datasets(), dataset: () => client.dataset("d"), queue: () => client.queue("d"), open: () => client.open(state), withdraw: () => client.withdraw(withdrawal) }[operation];
    expect(await run()).toEqual(operation === "open" || operation === "withdraw" ? { kind: "unsent", why: "locked" } : { kind: "locked", reason: "idle" });
    expect(requests.length).toBe(before);
  });
});
