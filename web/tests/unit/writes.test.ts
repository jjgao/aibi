/**
 * The write seam (D464): what a write's answer is made of, what a rejection shows and when it is not
 * offered, that a write is sent once and one at a time, and that no fate is lost or says what is not known.
 *
 * - **Outcomes.** Every status 200 to 599 a `Response` can have, by eight kinds of body, against a table of
 *   this file (`oracle`) that reads nothing of `writes.ts` or `curator.ts`.
 * - **Orders.** Every order of the steps a person, the server and a lock can take, six long, against a small
 *   model of this file: with a server whose request ends at a lock and one that answers late all the same.
 * - **Prepared.** Every part of a proposal, by role; nothing that is a copy.
 *
 * Mutants: a status of a 5xx read as refused; a 201 or a body of another dataset read as done; a refusal the
 * walk does not read read as refused; a lock that drops a fate or keeps a box; a late answer that turns an
 * interrupted write done; `busy` freed at a lock; a second sending of a node; a dismissal of what is out; an
 * item left out; an answer of another proposal's number, or of none, read as done; an ending of which nothing
 * is known, or a refusal, that leaves no queue behind; a write to one dataset that leaves another's queue
 * behind while it is out; a client that throws told as not made; a part over the bound shown cut; a proposal of another queue taken.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { boxText, isServerNumber, readText, ServerText, textOf } from "../../src/api/box";
import { operator } from "../../src/api/operator";
import { type ReadAnswer, readDataset, readQueue, readQueueAt } from "../../src/api/reads";
import { idOf, shownWhole, WholeValue } from "../../src/api/text";
import { FORGED_WRITE, fates, type Fate, type Group, type Item, type Prepared, prepareReject, type Sending, sendPrepared, SLOW_MS } from "../../src/api/writes";
import { CSRF, proposal, queueJson, refusal, REJECTED, rejected, renamed, reply, STATE, TOKEN } from "./operator-support";

type Queue = ReadAnswer<"queue">;

const NAME = "Ada Example";
const D = idOf(boxText("orchard"));

const RELEASE = `sha256:${"b".repeat(64)}`;

interface Call {
  readonly url: string;
  readonly method: string;
  readonly headers: Readonly<Record<string, string>>;
  readonly body: string | null;
}

let calls: Call[] = [];
let queue = "";
let post: (call: Call) => Response | Promise<Response> = (call) => rejected(call.url);
let csrf: () => Response | Promise<Response> = () => reply(200, JSON.stringify({ csrf: CSRF }));
let datasets: () => Response = () => reply(200, '{"datasets":[]}');
/** Whether a request ends when it is aborted, as a browser's does. */
let aborts = true;

const posts = (): Call[] => calls.filter((call) => call.method === "POST");

beforeEach(() => {
  calls = [];
  queue = queueJson({ proposals: [proposal(), proposal({ id: 42, descriptor: "trees.kind", pointer: "/definition" })] });
  post = (call) => rejected(call.url);
  csrf = () => reply(200, JSON.stringify({ csrf: CSRF }));
  datasets = () => reply(200, '{"datasets":[]}');
  aborts = true;
  vi.stubGlobal("fetch", (url: string, init?: RequestInit): Promise<Response> => {
    const headers: Record<string, string> = {};
    new Headers(init?.headers).forEach((value, name) => {
      headers[name] = value;
    });
    const call = { url, method: init?.method ?? "GET", headers, body: typeof init?.body === "string" ? init.body : null };
    calls.push(call);
    return new Promise((resolve, reject) => {
      if (aborts) {
        init?.signal?.addEventListener("abort", () => {
          reject(new DOMException("aborted", "AbortError"));
        });
      }
      const answer = call.method === "POST" ? post(call) : url === "/operator/csrf" ? csrf() : url === "/operator/datasets" ? datasets() : url.includes("/queue") ? reply(200, queue) : reply(200, renamed(STATE, "orchard"));
      Promise.resolve(answer).then(resolve, reject);
    });
  });
});

/** Everything the store holds, dropped. */
function empty(): void {
  operator.forget();
  for (const { id } of [...fates.live(), ...fates.past()]) {
    fates.dismiss(id);
  }
}

afterEach(async () => {
  empty();
  await settle();
  empty();
  expect([fates.live(), fates.past()]).toEqual([[], []]);
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

/** Let everything on its way arrive. */
async function settle(): Promise<void> {
  for (let turn = 0; turn < 3; turn += 1) {
    await new Promise((resolve) => {
      setImmediate(resolve);
    });
  }
}

async function unlock(): Promise<void> {
  expect((await operator.unlock(TOKEN, NAME)).kind).toBe("unlocked");
}

async function read(): Promise<Queue> {
  if (D === null) {
    throw new Error("no id");
  }
  const outcome = await readQueue(D);
  if (outcome.kind !== "ok") {
    throw new Error(`no queue: ${outcome.kind}`);
  }
  return outcome.value;
}

function nth(answer: Queue, index = 0): Queue["proposals"][number] {
  const found = answer.proposals[index];
  if (found === undefined) {
    throw new Error("no proposal");
  }
  return found;
}

/** What `prepareReject` gives where it is offered. */
function ready(answer: Queue, index = 0): Prepared {
  const found = prepareReject(answer, nth(answer, index));
  if ("kind" in found) {
    throw new Error(`not offered: ${found.why}`);
  }
  return found;
}

/** The proposal a fate names: a rejection's alone has one. */
function proposalOf(fate: Fate | undefined): string {
  if (fate?.operation !== "reject") {
    throw new Error("no rejection");
  }
  return textOf(fate.proposal);
}

const states = (): string[] => fates.live().map((fate) => fate.state.kind);
const pasts = (): string[] => fates.past().map((fate) => fate.state);

// ---------------------------------------------------------------------------------------------

describe("what a rejection shows", () => {
  /** A tree with its boxes opened. */
  const plain = (value: unknown): unknown =>
    ServerText.holds(value) ? readText(value) : isServerNumber(value) ? textOf(value) : Array.isArray(value) ? value.map(plain) : typeof value === "object" && value !== null ? Object.fromEntries(Object.entries(value).map(([key, member]) => [key, plain(member)])) : value;

  /** What an item shows, in the test's own reading of it. */
  function shown(item: Item): string {
    if (item.kind === "number") {
      return `#${textOf(item.shown)}`;
    }
    if (item.kind === "word") {
      return `<${item.shown}>`;
    }
    if (item.kind === "items" || item.kind === "size") {
      throw new Error("a rejection lists nothing and sends no file");
    }
    const whole = shownWhole(item.shown);
    return whole.kind === "text" ? readText(whole.text) : `json ${JSON.stringify(plain(whole.tree))}`;
  }
  const all = (groups: readonly Group[]): (readonly [string, (readonly [string, string])[]])[] => groups.map((group) => [group.role, group.items.map((item) => [item.role, shown(item)] as const)] as const);

  it("where, the proposal, what it would do, its evidence and the effect: each part, whole, in this order", async () => {
    await unlock();
    const made = ready(await read());
    expect(made.operation).toBe("reject");
    expect(all(made.groups)).toEqual([
      ["where", [["dataset", "orchard"], ["label", "#7"], ["manifest", `sha256:${"a".repeat(64)}`]]],
      ["proposal", [["number", "#41"], ["proposer", "assistant:proposer"], ["time", "2026-12-01T10:00:00Z"], ["against", RELEASE], ["standing", "<current>"]]],
      ["change", [["descriptor", "tab:trees"], ["pointer", "/label"], ["value", 'json {"kind":"text","text":"The trees"}']]],
      ["evidence", [["evidence", "The source names it so."]]],
      ["effect", [["effect", "<rejection-final>"], ["effect", "<nothing-changes>"], ["recorded-as", NAME]]],
    ]);
    for (const value of [made, made.groups, ...made.groups, ...made.groups.flatMap((group) => [group.items, ...group.items])]) {
      expect(Object.isFrozen(value)).toBe(true);
    }
    // Nothing of its request, of the client or of a secret is a member of it.
    expect(Reflect.ownKeys(made)).toEqual([]);
  });

  it("the name it says is recorded is the one that is sent, code point by code point: the spaces around it, and a letter with its mark apart", async () => {
    const name = "  Zoe\u0308 Example \u00a0";
    expect(name.trim().normalize("NFC")).toBe("Zo\u00eb Example");
    expect((await operator.unlock(TOKEN, name)).kind).toBe("unlocked");
    const made = ready(await read());
    expect(made.groups.flatMap((group) => group.items).filter((item) => item.role === "recorded-as").map(shown)).toEqual([name]);
    await sendPrepared(made);
    expect(posts().map((call) => decodeURIComponent(call.headers["aibi-operator"] ?? ""))).toEqual([name]);
  });

  it.each([
    ["a field set to null", { value: null }, [["descriptor", "tab:trees"], ["pointer", "/label"], ["value", 'json {"kind":"null"}']]],
    ["a removal of a field", { value: null, remove: true }, [["descriptor", "tab:trees"], ["pointer", "/label"], ["removes", "<removes-field>"]]],
    ["a removal of the whole descriptor", { pointer: "", value: null, remove: true }, [["descriptor", "tab:trees"], ["pointer", "<whole-descriptor>"], ["removes", "<removes-descriptor>"]]],
    [
      "a removal that carries a value: both, and that they contradict each other",
      { value: 5, remove: true },
      [["descriptor", "tab:trees"], ["pointer", "/label"], ["removes", "<removes-field>"], ["value", 'json {"kind":"number","number":"5"}'], ["contradicts", "<contradicts>"]],
    ],
  ])("%s", async (_what, over, change) => {
    queue = queueJson({ proposals: [proposal(over)] });
    await unlock();
    expect(all(ready(await read()).groups)[2]).toEqual(["change", change]);
  });

  it("a stale proposal, and one with no evidence, say so", async () => {
    const bare = proposal({ stale: true });
    delete bare["evidence"];
    queue = queueJson({ proposals: [bare] });
    await unlock();
    const groups = all(ready(await read()).groups);
    expect(groups[1]?.[1].at(-1)).toEqual(["standing", "<stale>"]);
    expect(groups[3]).toEqual(["evidence", [["evidence", "<no-evidence>"]]]);
  });

  it("a proposal of the queue as of a release is offered with that queue's release", async () => {
    await unlock();
    if (D === null) {
      throw new Error("no id");
    }
    const found = await readDataset(D);
    const label = found.kind === "ok" ? found.value.labels[1] : undefined;
    if (label === undefined) {
      throw new Error("no label");
    }
    const at = await readQueueAt(label);
    // The state's own dataset is the one it was asked of; the queue the server gives says the same.
    expect(at.kind).toBe("ok");
    if (at.kind === "ok") {
      expect(all(ready(at.value).groups)[0]?.[1][1]).toEqual(["label", "#7"]);
    }
  });
});

describe("a rejection that is not offered", () => {
  const over = "a".repeat(65_537);
  it.each([
    ["a value over the bound", { value: over }],
    ["a value nested past the bound", { value: JSON.parse(`${"[".repeat(65)}${"]".repeat(65)}`) as unknown }],
    ["evidence", { evidence: over }],
    ["a proposer", { proposer: over }],
    ["a descriptor", { descriptor: over }],
    ["a pointer", { pointer: `/${over}` }],
    ["a time", { at: over }],
    ["the release it was made against", { release: over }],
    ["the value of a removal that contradicts itself", { remove: true, value: over }],
  ])("not-whole: %s that cannot be shown whole", async (_what, given) => {
    queue = queueJson({ proposals: [proposal(given)] });
    await unlock();
    const answer = await read();
    expect(prepareReject(answer, nth(answer))).toEqual({ kind: "not-offered", why: "not-whole" });
  });

  it("not-whole: the queue's own release that cannot be", async () => {
    queue = queueJson({ proposals: [proposal()] }).replace(/"release":"sha256:a+"/u, `"release":"${over}"`);
    await unlock();
    const answer = await read();
    expect(prepareReject(answer, nth(answer))).toEqual({ kind: "not-offered", why: "not-whole" });
  });

  it("accepted in the open draft", async () => {
    queue = queueJson({ proposals: [proposal({ accepted_in_draft: true })] });
    await unlock();
    const answer = await read();
    expect(prepareReject(answer, nth(answer))).toEqual({ kind: "not-offered", why: "accepted" });
  });

  it("node: a copy of the proposal or of the queue, a proposal of another reading, of another dataset's queue", async () => {
    await unlock();
    const answer = await read();
    const again = await read();
    const NODE = { kind: "not-offered", why: "node" };
    const first = nth(answer);
    for (const copy of [{ ...first }, Object.freeze({ ...first }), Object.create(first) as typeof first, new Proxy(first, {}), nth(again)]) {
      expect(prepareReject(answer, copy)).toEqual(NODE);
    }
    for (const other of [{ ...answer }, new Proxy(answer, {}), Object.create(answer) as Queue, { ...answer, proposals: [first] }, again]) {
      expect(prepareReject(other, first)).toEqual(NODE);
    }
    expect("groups" in prepareReject(answer, first)).toBe(true);
    // A queue that says it is another dataset's than the one asked for: the client sends nothing back of it.
    queue = queue.replace('"dataset":"orchard"', '"dataset":"meadow"');
    const lying = await read();
    const made = prepareReject(lying, nth(lying));
    expect("groups" in made && (await sendPrepared(made))).toEqual({ kind: "unsent", why: "refused" });
    expect([posts(), states()]).toEqual([[], []]);
  });

  it("locked: the page holds no name to record", async () => {
    await unlock();
    const answer = await read();
    operator.forget();
    expect(prepareReject(answer, nth(answer))).toEqual({ kind: "not-offered", why: "locked" });
  });
});

// ---------------------------------------------------------------------------------------------

/** The bodies of the grid, by what they are. */
const BODIES = {
  own: REJECTED,
  "another dataset's": '{"dataset":"meadow","proposal":41}',
  "another proposal's": '{"dataset":"orchard","proposal":42}',
  "no number": '{"dataset":"orchard"}',
  "a refusal": refusal("CONFLICT"),
  "refusals with none in them": '{"refusals":[]}',
  "not JSON": "<html>",
  empty: "",
} as const;

/** What a write's fate is, by the status and the body alone: written from D464, reading none of the code. */
function oracle(status: number, body: keyof typeof BODIES): string {
  if (status === 401) {
    return "not-made";
  }
  if (status === 200 && body === "own") {
    return "done";
  }
  return status >= 400 && status < 500 && body === "a refusal" ? "refused" : "unknown";
}

describe("what an answer makes of a write", () => {
  it("every status 200 to 599, by eight kinds of body", async () => {
    const wrong: string[] = [];
    let seen = 0;
    const counts: Record<string, number> = {};
    for (let status = 200; status <= 599; status += 1) {
      for (const [kind, body] of Object.entries(BODIES) as [keyof typeof BODIES, string][]) {
        const bodiless = status === 204 || status === 205 || status === 304;
        if (bodiless && kind !== "empty") {
          continue;
        }
        post = () => new Response(bodiless ? null : body, { status, headers: { "Content-Type": "application/json" } });
        if (operator.view().locked) {
          await unlock();
        }
        const before = posts().length;
        const made = ready(await read());
        expect(await sendPrepared(made)).toEqual({ kind: "sent", made: oracle(status, kind) === "done" });
        seen += 1;
        const want = oracle(status, kind);
        const got = [...states(), ...pasts()];
        counts[want] = (counts[want] ?? 0) + 1;
        if (JSON.stringify(got) !== JSON.stringify([want]) || posts().length !== before + 1 || operator.view().locked !== (status === 401)) {
          wrong.push(`${String(status)} ${kind}: ${got.join()} for ${want}`);
        }
        for (const { id } of [...fates.live(), ...fates.past()]) {
          fates.dismiss(id);
        }
      }
    }
    expect(wrong).toEqual([]);
    expect(seen).toBe(397 * 8 + 3);
    expect(counts).toEqual({ done: 1, "not-made": 8, refused: 99, unknown: 397 * 8 + 3 - 108 });
  }, 120_000);

  it.each([
    ["a member too many", '{"dataset":"orchard","proposal":41,"more":1}'],
    ["a member too few", '{"proposal":41}'],
    ["a number that is a text", '{"dataset":"orchard","proposal":"41"}'],
    ["a number that is no request id", '{"dataset":"orchard","proposal":41.0}'],
    ["a number so written that it is 41", '{"dataset":"orchard","proposal":4.1e1}'],
    ["a number that starts with the one sent", '{"dataset":"orchard","proposal":410}'],
    ["a list", "[]"],
    ["null", "null"],
    ["cut off", '{"dataset":"orch'],
  ])("a 200 the walk does not read, or that names another write, is unknown, never done: %s", async (_what, body) => {
    post = () => reply(200, body);
    await unlock();
    await sendPrepared(ready(await read()));
    expect(states()).toEqual(["unknown"]);
  });

  it("a lost answer, one of another type and one too large are unknown", async () => {
    const large = new Response(new Blob([new Uint8Array(9 * 1024 * 1024)]), { status: 200, headers: { "Content-Type": "application/json" } });
    const html = new Response(REJECTED, { status: 200, headers: { "Content-Type": "text/html" } });
    await unlock();
    for (const answer of [() => Promise.reject(new TypeError("Failed to fetch")), () => html, () => large]) {
      post = answer;
      await sendPrepared(ready(await read()));
    }
    // Each is kept: nothing is known of any of the three.
    expect(states()).toEqual(["unknown", "unknown", "unknown"]);
  });

  it("a 429 of token_failures locks and was not made; another limit's is the server's refusal, with its Retry-After", async () => {
    await unlock();
    post = () => reply(429, refusal("LIMIT_EXCEEDED", { limit: { name: "requests", max: 5 } }), { "Retry-After": "12" });
    await sendPrepared(ready(await read()));
    expect(fates.live().map((fate) => fate.state)).toMatchObject([{ kind: "refused", status: 429, retryAfter: 12 }]);
    post = () => reply(429, refusal("LIMIT_EXCEEDED", { limit: { name: "token_failures", max: 5 } }));
    await sendPrepared(ready(await read()));
    expect([operator.view().reason, states(), pasts()]).toEqual(["failures", [], ["not-made"]]);
  });

  it("refused since the server holds no such proposal open is gone, whatever stands beside that; then a word of its own", async () => {
    const gone = JSON.parse(refusal("UNKNOWN_PROPOSAL")) as { refusals: unknown[] };
    const other = JSON.parse(refusal("CONFLICT")) as { refusals: unknown[] };
    const cases: readonly (readonly [readonly unknown[], boolean, string])[] = [
      [gone.refusals, true, "gone"],
      [[...gone.refusals, ...other.refusals], true, "gone"],
      [[...other.refusals, ...gone.refusals], true, "gone"],
      [other.refusals, false, "refused"],
    ];
    for (const [refusals, says, word] of cases) {
      await unlock();
      post = () => reply(404, JSON.stringify({ refusals }));
      await sendPrepared(ready(await read()));
      const [found] = fates.live();
      expect(found?.state.kind === "refused" && found.state.gone).toBe(says);
      operator.forget();
      expect(pasts()).toEqual([word]);
      empty();
    }
  });

  describe("a CSRF token the server refuses", () => {
    /** Refuse the first `times` POSTs for their CSRF token. */
    const refusing = (times: number): void => {
      let left = times;
      post = () => {
        left -= 1;
        return left >= 0 ? reply(403, refusal("CSRF_REQUIRED")) : reply(200, REJECTED);
      };
    };

    it("is fetched again and the write sent once more; refused twice, nothing is known of it (D477)", async () => {
      await unlock();
      refusing(1);
      await sendPrepared(ready(await read()));
      expect([states(), posts().length]).toEqual([["done"], 2]);
      refusing(9);
      await sendPrepared(ready(await read()));
      expect([states(), posts().length]).toEqual([["done", "unknown"], 4]);
    });

    it.each([
      ["no answer", () => Promise.reject(new TypeError("Failed to fetch")), "unknown", false],
      ["a 500", () => reply(500, refusal("INTERNAL_ERROR")), "unknown", false],
      ["a 200 with no token in it", () => reply(200, "{}"), "unknown", false],
      ["a 401", () => reply(401, refusal("TOKEN_REQUIRED")), "interrupted", true],
      ["too many refused tokens", () => reply(429, refusal("LIMIT_EXCEEDED", { limit: { name: "token_failures", max: 5 } })), "interrupted", true],
    ])("not fetched again, %s: nothing is known of the write, and no second one is sent", async (_what, answer, want, locks) => {
      await unlock();
      const made = ready(await read());
      refusing(9);
      csrf = answer;
      expect(await sendPrepared(made)).toEqual({ kind: "sent", made: false });
      expect([...states(), ...pasts()]).toEqual([want]);
      expect([posts().length, operator.view().locked]).toEqual([1, locks]);
    });

    it("a lock while it is fetched again: nothing is known, and no second was sent", async () => {
      await unlock();
      const made = ready(await read());
      refusing(9);
      csrf = () => new Promise<Response>(() => undefined);
      const running = sendPrepared(made);
      await settle();
      operator.forget();
      expect(await running).toEqual({ kind: "sent", made: false });
      expect([pasts(), posts().length]).toEqual([["interrupted"], 1]);
    });
  });
});

// ---------------------------------------------------------------------------------------------

describe("sending", () => {
  it("sends the one request, for the proposal shown, with the unlock's name and nothing in its body", async () => {
    await unlock();
    const answer = await read();
    await sendPrepared(ready(answer, 1));
    expect(posts().map((call) => [call.url, call.body, call.headers["aibi-operator"]])).toEqual([["/operator/datasets/orchard/proposals/42/reject", "{}", "Ada%20Example"]]);
    expect(fates.live().map((fate) => [fate.operation, readText(fate.dataset), proposalOf(fate), fate.state.kind])).toEqual([["reject", "orchard", "42", "done"]]);
    // The descriptor that its notice has a person look at is the proposal's own (D481).
    expect(fates.live().map((fate) => ("descriptor" in fate ? readText(fate.descriptor) : null))).toEqual(["trees.kind"]);
  });

  it("a prepared write is sent once; another of the same reading is spent; one of a later reading is not", async () => {
    await unlock();
    post = () => reply(409, refusal("CONFLICT"));
    const answer = await read();
    const [one, two] = [ready(answer), ready(answer)];
    expect(one.serial).not.toBe(two.serial);
    expect(await sendPrepared(one)).toEqual({ kind: "sent", made: false });
    expect(await sendPrepared(one)).toEqual({ kind: "unsent", why: "spent" });
    expect(await sendPrepared(two)).toEqual({ kind: "unsent", why: "spent" });
    expect(prepareReject(answer, nth(answer))).toEqual({ kind: "not-offered", why: "spent" });
    expect(posts()).toHaveLength(1);
    // Dismissing the fate changes nothing of it.
    fates.dismiss(fates.live()[0]?.id ?? 0);
    expect(await sendPrepared(two)).toEqual({ kind: "unsent", why: "spent" });
    expect(await sendPrepared(ready(await read()))).toEqual({ kind: "sent", made: false });
    expect(posts()).toHaveLength(2);
  });

  it("one at a time: another is busy until the first has its end, and can be sent then", async () => {
    await unlock();
    const answer = await read();
    let release: (response: Response) => void = () => undefined;
    post = () => new Promise((resolve) => (release = resolve));
    const running = sendPrepared(ready(answer, 0));
    const other = ready(answer, 1);
    expect(await sendPrepared(other)).toEqual({ kind: "unsent", why: "busy" });
    expect([states(), posts().length]).toEqual([["out"], 1]);
    release(reply(200, REJECTED));
    await running;
    post = (call) => rejected(call.url);
    expect(await sendPrepared(other)).toEqual({ kind: "sent", made: true });
    // Of the fates that are known, the latest alone stays.
    expect(fates.live().map((fate) => [proposalOf(fate), fate.state.kind])).toEqual([["42", "done"]]);
  });

  it("locked, or its node of before a lock: nothing is sent and no fate is told", async () => {
    await unlock();
    const made = ready(await read());
    operator.forget();
    expect(await sendPrepared(made)).toEqual({ kind: "unsent", why: "locked" });
    await unlock();
    expect(await sendPrepared(made)).toEqual({ kind: "unsent", why: "refused" });
    expect([posts(), states(), pasts()]).toEqual([[], [], []]);
  });

  it("the idle limit passed as it is sent: it was not sent, and the page says so after the lock", async () => {
    await unlock();
    const made = ready(await read());
    const now = Date.now();
    const clock = vi.spyOn(Date, "now").mockReturnValue(now + 10 * 60 * 1000);
    expect(await sendPrepared(made)).toEqual({ kind: "unsent", why: "locked" });
    clock.mockRestore();
    expect([operator.view().reason, posts(), states(), pasts()]).toEqual(["idle", [], [], ["unsent"]]);
  });

  it("a client whose method throws leaves nothing known of the write: it may have gone out", async () => {
    vi.resetModules();
    const real = await import("../../src/api/operator");
    vi.doMock("../../src/api/operator", () => ({ ...real, operator: { ...real.operator, rejectProposal: () => Promise.reject(new Error("a mistake of the client's")) } }));
    try {
      const reads = await import("../../src/api/reads");
      const seam = await import("../../src/api/writes");
      expect((await real.operator.unlock(TOKEN, NAME)).kind).toBe("unlocked");
      const answer = D === null ? null : await reads.readQueue(D);
      const [first] = answer?.kind === "ok" ? answer.value.proposals : [];
      if (answer?.kind !== "ok" || first === undefined) {
        throw new Error("no queue");
      }
      const made = seam.prepareReject(answer.value, first);
      if ("kind" in made) {
        throw new Error(made.why);
      }
      expect(await seam.sendPrepared(made)).toEqual({ kind: "sent", made: false });
      expect(seam.fates.live().map((fate) => fate.state.kind)).toEqual(["unknown"]);
      real.operator.forget();
    } finally {
      vi.doUnmock("../../src/api/operator");
      vi.resetModules();
    }
  });

  it("no forged Prepared is sent: a copy, a proxy, a literal, a construction", async () => {
    await unlock();
    const made = ready(await read());
    const Loose = made.constructor as unknown as new (...given: readonly unknown[]) => Prepared;
    expect(() => new Loose(Symbol("aibi.prepared"), [], {})).toThrow(FORGED_WRITE);
    for (const forged of [Object.create(made) as Prepared, new Proxy(made, {}), { groups: made.groups, serial: 1, operation: "reject" } as unknown as Prepared]) {
      await expect(sendPrepared(forged)).rejects.toThrow(TypeError);
    }
    expect([posts(), states()]).toEqual([[], []]);
  });

  it("a write 45 seconds without an answer is slow, and stays the one that is out; its end ends that", async () => {
    await unlock();
    const answer = await read();
    let release: (response: Response) => void = () => undefined;
    post = () => new Promise((resolve) => (release = resolve));
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    const heard = vi.fn();
    const stop = fates.subscribe(heard);
    const running = sendPrepared(ready(answer));
    vi.advanceTimersByTime(SLOW_MS - 1);
    expect(fates.live()[0]?.state).toEqual({ kind: "out", slow: false });
    const before = heard.mock.calls.length;
    vi.advanceTimersByTime(1);
    expect(fates.live()[0]?.state).toEqual({ kind: "out", slow: true });
    expect(heard.mock.calls.length).toBe(before + 1);
    expect(SLOW_MS).toBe(45_000);
    expect(await sendPrepared(ready(answer, 1))).toEqual({ kind: "unsent", why: "busy" });
    release(reply(200, REJECTED));
    await running;
    expect(states()).toEqual(["done"]);
    vi.advanceTimersByTime(SLOW_MS);
    expect(states()).toEqual(["done"]);
    stop();
  });
});

// ---------------------------------------------------------------------------------------------

describe("the fates", () => {
  it("a snapshot is the same one until something changes, and a listener is told of each change until it stops", async () => {
    await unlock();
    const answer = await read();
    const heard = vi.fn();
    const stop = fates.subscribe(heard);
    const [live, past] = [fates.live(), fates.past()];
    expect([fates.live(), fates.past()]).toEqual([live, past]);
    expect(fates.live()).toBe(live);
    await sendPrepared(ready(answer));
    expect(heard).toHaveBeenCalledTimes(2);
    expect(fates.live()).not.toBe(live);
    expect(fates.live()).toBe(fates.live());
    expect(fates.past()).toBe(past);
    stop();
    fates.dismiss(fates.live()[0]?.id ?? 0);
    expect(heard).toHaveBeenCalledTimes(2);
  });

  it("at a lock nothing the server gave stays: a word and a state alone", async () => {
    await unlock();
    post = () => reply(409, refusal("CONFLICT"));
    await sendPrepared(ready(await read()));
    operator.forget();
    expect(fates.live()).toEqual([]);
    const [found] = fates.past();
    expect(Object.keys(found ?? {}).sort()).toEqual(["id", "operation", "state"]);
    expect([found?.operation, found?.state, typeof found?.id]).toEqual(["reject", "refused", "number"]);
  });

  it("a queue is behind while a write to its dataset is out, and from its end on; one read after it is not, nor another dataset's", async () => {
    await unlock();
    const before = await read();
    const elsewhere = elsewhereOf(before, "meadow");
    expect([fates.behind(before), fates.behind(elsewhere)]).toEqual([false, false]);
    let release: (response: Response) => void = () => undefined;
    post = () => new Promise((resolve) => (release = resolve));
    const running = sendPrepared(ready(before));
    expect([fates.behind(before), fates.behind(elsewhere)]).toEqual([true, false]);
    const during = await read();
    expect(fates.behind(during)).toBe(true);
    release(reply(200, REJECTED));
    await running;
    expect([fates.behind(before), fates.behind(during)]).toEqual([true, true]);
    fates.dismiss(fates.live()[0]?.id ?? 0);
    expect(fates.behind(before)).toBe(true);
    expect(fates.behind(await read())).toBe(false);
    expect(fates.behind(elsewhere)).toBe(false);
  });

  it.each([
    ["unknown", (): Response => reply(500, "{}")],
    ["refused", (): Response => reply(409, refusal("CONFLICT"))],
    ["done", (): Response => reply(200, REJECTED)],
  ])("a queue read before one that ended %s is behind, during and after it, and one read after its end is not", async (want, answers) => {
    await unlock();
    const [before, unsent] = [await read(), await read()];
    expect([fates.behind(before), fates.behind(unsent)]).toEqual([false, false]);
    post = answers;
    await sendPrepared(ready(before));
    expect([states(), fates.behind(before), fates.behind(unsent)]).toEqual([[want], true, true]);
    fates.dismiss(fates.live()[0]?.id ?? 0);
    expect([fates.behind(before), fates.behind(await read())]).toEqual([true, false]);
  });

  it("a write refused for its CSRF token, with no other to be had, leaves the queue behind (D477)", async () => {
    await unlock();
    const answer = await read();
    expect(fates.behind(answer)).toBe(false);
    post = () => reply(403, refusal("CSRF_REQUIRED"));
    csrf = () => reply(500, "{}");
    await sendPrepared(ready(answer));
    expect([states(), fates.behind(answer)]).toEqual([["unknown"], true]);
  });

  /** A queue of another dataset, for `behind`, which reads its `dataset` alone. */
  const elsewhereOf = (queueOf: Queue, name: string): Queue => {
    return { ...queueOf, dataset: boxText(name) };
  };
});

// ---------------------------------------------------------------------------------------------
// Every order.

type Step = "send" | "answer" | "fail" | "read 401" | "forget" | "unlock refused" | "unlock" | "dismiss" | "read again";

/** What the model knows: written from D464 alone. */
interface Model {
  locked: boolean;
  /** Whether the queue the page holds is of this unlock, and whether its proposal was sent. */
  queue: "none" | "fresh" | "spent";
  /** The write the server has not answered, and whether a lock came since. */
  pending: null | { late: boolean };
  live: string[];
  past: string[];
  sent: number;
}

const KNOWN = ["done", "refused", "not-made", "unsent"];
const latest = (all: string[]): string[] => all.filter((state, index) => !KNOWN.includes(state) || index === all.findLastIndex((other) => KNOWN.includes(other)));

/** The steps that do anything in a state. */
function steps(model: Model): Step[] {
  const found: Step[] = [];
  if (model.locked) {
    found.push("unlock refused", "unlock");
  } else {
    found.push("read again", "read 401", "forget");
    if (model.queue !== "none") {
      found.push("send");
    }
  }
  if (model.pending !== null) {
    found.push("answer", "fail");
  }
  if (model.live.some((state) => state !== "out") || model.past.length > 0) {
    found.push("dismiss");
  }
  return found;
}

function after(model: Model, step: Step, ends: boolean): Model {
  const next: Model = { ...model, live: [...model.live], past: [...model.past], pending: model.pending === null ? null : { ...model.pending } };
  const lock = (): void => {
    next.locked = true;
    next.queue = "none";
    next.past = latest([...next.past, ...next.live.map((state) => (state === "out" ? "interrupted" : state))]);
    next.live = [];
    next.pending = next.pending === null || ends ? null : { late: true };
  };
  const end = (state: string): void => {
    if (next.pending?.late === false) {
      next.live = latest(next.live.map((one) => (one === "out" ? state : one)));
    }
    next.pending = null;
  };
  switch (step) {
    case "send":
      if (next.pending === null && next.queue === "fresh") {
        next.queue = "spent";
        next.live.push("out");
        next.pending = { late: false };
        next.sent += 1;
      }
      break;
    case "answer":
      end("done");
      break;
    case "fail":
      end("unknown");
      break;
    case "read 401":
    case "forget":
      lock();
      break;
    case "unlock refused":
      break;
    case "unlock":
      next.locked = false;
      next.queue = "fresh";
      break;
    case "read again":
      next.queue = "fresh";
      break;
    case "dismiss":
      next.live = next.live.filter((state) => state === "out");
      next.past = next.past.filter((state) => state === "interrupted" && next.pending?.late === true);
      break;
  }
  return next;
}

describe("every order of the steps, six long, against a model", () => {
  it.each([
    ["a request ends at a lock, as a browser's does", true],
    ["the server answers after a lock all the same", false],
  ])("%s", async (_what, ends) => {
    aborts = ends;
    queue = queueJson({ proposals: [proposal()] });
    const wrong: string[] = [];
    let runs = 0;
    const reached = new Set<string>();
    let held: Queue | null = null;
    const waiting: ((response: Response | Error) => void)[] = [];
    const running: Promise<Sending>[] = [];

    const act = async (step: Step): Promise<void> => {
      switch (step) {
        case "send": {
          if (held === null) {
            throw new Error("no queue");
          }
          const made = prepareReject(held, nth(held));
          if ("groups" in made) {
            running.push(sendPrepared(made));
          }
          break;
        }
        case "answer":
          waiting.pop()?.(reply(200, REJECTED));
          break;
        case "fail":
          waiting.pop()?.(new TypeError("Failed to fetch"));
          break;
        case "read 401":
          datasets = () => reply(401, refusal("TOKEN_REQUIRED"));
          await operator.datasets();
          break;
        case "forget":
          operator.forget();
          break;
        case "unlock refused":
          csrf = () => reply(401, refusal("TOKEN_REQUIRED"));
          await operator.unlock(TOKEN, NAME);
          break;
        case "unlock":
          csrf = () => reply(200, JSON.stringify({ csrf: CSRF }));
          await unlock();
          held = await read();
          break;
        case "read again":
          held = await read();
          break;
        case "dismiss":
          for (const { id } of [...fates.live(), ...fates.past()]) {
            fates.dismiss(id);
          }
          break;
      }
      await settle();
    };

    const run = async (order: readonly Step[]): Promise<void> => {
      let model: Model = { locked: false, queue: "fresh", pending: null, live: [], past: [], sent: 0 };
      calls = [];
      waiting.length = 0;
      post = () =>
        new Promise<Response>((resolve, reject) => {
          waiting.push((response) => {
            if (response instanceof Error) {
              reject(response);
            } else {
              resolve(response);
            }
          });
        });
      await act("unlock");
      for (const step of order) {
        await act(step);
        model = after(model, step, ends);
        const found = { live: states(), past: pasts(), sent: posts().length, locked: operator.view().locked };
        const want = { live: model.live, past: model.past, sent: model.sent, locked: model.locked };
        reached.add([...model.live, "|", ...model.past].join(" "));
        if (JSON.stringify(found) !== JSON.stringify(want)) {
          wrong.push(`${order.join(", ")} at ${step}: ${JSON.stringify(found)} for ${JSON.stringify(want)}`);
          break;
        }
      }
      operator.forget();
      waiting.pop()?.(new TypeError("ended"));
      await Promise.all(running.splice(0));
      empty();
      expect([fates.live(), fates.past()]).toEqual([[], []]);
      runs += 1;
    };

    const walk = async (order: readonly Step[], model: Model): Promise<void> => {
      if (order.length === 6) {
        await run(order);
        return;
      }
      for (const step of steps(model)) {
        await walk([...order, step], after(model, step, ends));
      }
    };
    await walk(["send"], after({ locked: false, queue: "fresh", pending: null, live: [], past: [], sent: 0 }, "send", ends));
    expect(wrong.slice(0, 5)).toEqual([]);
    expect(runs).toBeGreaterThan(1000);
    // The states worth telling apart were reached.
    for (const state of ["out |", "done |", "unknown |", "| interrupted", "unknown out |", "| unknown", "| done", "out | interrupted"]) {
      expect([...reached], state).toContain(state);
    }
  }, 600_000);
});

it("a whole value is what each text and value of a write is held in (the type is no promise of its own)", async () => {
  await unlock();
  const wholes = ready(await read()).groups.flatMap((group) => group.items.filter((item) => item.kind === "whole"));
  expect(wholes).toHaveLength(10);
  expect(wholes.every((item) => WholeValue.holds(item.shown))).toBe(true);
});
