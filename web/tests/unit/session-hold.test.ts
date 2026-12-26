/**
 * The hold of a session and the clock (D465), against a model: what the client holds, which readings are of
 * before a write, and what it sends, over every order of what can happen to them.
 *
 * **The model** is written here from the rule and reads neither the client nor `provenance.ts`. A reading is
 * of its era and of the instant it was asked for. A hold is one session at one draft, given by a take-over that
 * was done; `STEPS` is everything that can happen: a take-over and a discard with each way one can end, a state
 * and a listing read at once, or asked for now and answered later, a state that shows another draft, another
 * session or none, a change of the draft by a write of this page, a lock and an unlock.
 *
 * **Every order, to length 6, from three starts** (nothing held; another's session shown and nothing held; a
 * session held with a fresh listing). Two orders that bring the model to one state are one: each state the
 * model reaches is reached once in the client, by a shortest order, and every step is taken from it, the
 * outcome, the requests (the handle and the digests in each), `held` and `behind` of every node being those of
 * the model. Where the client's own state is finer than the model's, that merging could hide a difference, so
 * 600 random orders of length 12 are run whole besides.
 *
 * Mutants: a hold kept at a lock, at a discard done or unknown, at an unknown take-over, or at a lost session's
 * refusal; one dropped at another refusal, at a write not made, or by a state read; `held` that compares the
 * session or the draft alone; a clock that ticks when a request leaves, at a read, or not at an unknown; a
 * reading stamped as it is answered and not as it is asked for; `behind` for a reading of an earlier era; a
 * node sent twice; a take-over, or a discard, sent from a reading of before a write.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createCurator, type Curator } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";

const TOKEN = `aibi_${"T0k-_n".repeat(7)}Q`;
const CSRF = `${"CsRf-_".repeat(7)}Z`;
const digest = (letter: string): string => `sha256:${letter.repeat(64)}`;
const BASE = digest("a");
const handleOf = (number: number): string => `ses_${String(number).padStart(43, "0")}`;

interface Shown {
  readonly session: number;
  readonly draft: string;
}

const MINE: Shown = { session: 3, draft: digest("b") };
/** What a state can show: the session, it at another draft, another session at the same draft, none. */
const SHOWN = { same: MINE, "other draft": { session: 3, draft: digest("d") }, "other session": { session: 4, draft: digest("b") }, none: null } as const satisfies Readonly<Record<string, Shown | null>>;

// ---------------------------------------------------------------------------------------------
// The model.

/** A reading, by what it shows, the era it is of, the instant it was asked for and whether a write was sent of it. */
interface Reading {
  readonly shows: Shown | null;
  readonly era: number;
  readonly asked: number;
  readonly sent: boolean;
}

interface Model {
  readonly locked: boolean;
  readonly era: number;
  /** The instant: one more at each end of a write that may have changed something. */
  readonly now: number;
  readonly hold: (Shown & { readonly handle: number }) | null;
  /** How many handles the server gave. */
  readonly given: number;
  readonly state: Reading | null;
  readonly listing: Reading | null;
  /** A state asked for and not answered yet. */
  readonly late: Reading | null;
}

const START: Model = { locked: false, era: 1, now: 0, hold: null, given: 0, state: null, listing: null, late: null };

const isBehind = (model: Model, reading: Reading): boolean => !model.locked && reading.era === model.era && reading.asked < model.now;
const isHeld = (model: Model, reading: Reading): boolean =>
  reading.era === model.era && reading.shows !== null && model.hold !== null && reading.shows.session === model.hold.session && reading.shows.draft === model.hold.draft;

/** How a write can end: the server's answer, and what the page is told. */
const ENDS = { done: "done", CONFLICT: "refused", NO_SESSION: "refused", DATASET_BUSY: "refused", "not-made": "not-made", unknown: "unknown", unanswered: "unknown" } as const;
type End = keyof typeof ENDS;

type Step =
  | { readonly step: "take-over" | "discard"; readonly end: End }
  | { readonly step: "state"; readonly shows: keyof typeof SHOWN }
  | { readonly step: "ask" | "arrive" | "listing" | "change" | "lock" | "unlock" };

const STEPS: readonly Step[] = [
  ...(["take-over", "discard"] as const).flatMap((step) => (Object.keys(ENDS) as End[]).map((end) => ({ step, end }))),
  ...(Object.keys(SHOWN) as (keyof typeof SHOWN)[]).map((shows) => ({ step: "state" as const, shows })),
  ...(["ask", "arrive", "listing", "change", "lock", "unlock"] as const).map((step) => ({ step })),
];

interface Sent {
  readonly to: string;
  readonly body: unknown;
}

interface Told {
  readonly model: Model;
  /** What the step gives its caller; `null` where the step cannot be taken here. */
  readonly outcome: string | null;
  readonly sent: readonly Sent[];
}

/** What the rule says of a step. */
function told(model: Model, step: Step): Told {
  const none = { model, outcome: null, sent: [] };
  const quiet = (next: Partial<Model>, outcome = "ok"): Told => ({ model: { ...model, ...next }, outcome, sent: [] });
  const fresh = (shows: Shown | null): Reading => ({ shows, era: model.era, asked: model.now, sent: false });
  switch (step.step) {
    case "lock":
      return model.locked ? none : quiet({ locked: true, era: model.era + 1, hold: null, late: null });
    case "unlock":
      return model.locked ? quiet({ locked: false, era: model.era + 1 }) : none;
    case "state":
      return model.locked ? none : quiet({ state: fresh(SHOWN[step.shows]) });
    case "ask":
      return model.locked || model.late !== null ? none : quiet({ late: fresh(MINE) });
    case "arrive":
      return model.late === null ? none : quiet({ state: model.late, late: null });
    case "listing":
      return model.locked || model.state === null || model.state.shows === null || model.state.era !== model.era ? none : quiet({ listing: fresh(model.state.shows) });
    case "change":
      // Of this page's own hold: it moves its draft on, and nothing is asked of a node.
      return model.locked || model.hold === null ? none : { model: { ...model, now: model.now + 1, hold: { ...model.hold, draft: digest("d") } }, outcome: "answer", sent: [{ to: "change", body: { handle: model.hold.handle, expected: model.hold.draft } }] };
    case "take-over":
    case "discard": {
      const taking = step.step === "take-over";
      const reading = taking ? model.state : model.listing;
      if (reading?.shows == null) {
        return none;
      }
      if (reading.era !== model.era || model.locked) {
        return quiet({}, "unsent stale");
      }
      if (reading.sent) {
        return quiet({}, "unsent spent");
      }
      if (!taking && !isHeld(model, reading)) {
        return quiet({}, "unsent not-held");
      }
      if (isBehind(model, reading)) {
        return quiet({}, "unsent behind");
      }
      const { end } = step;
      const now = model.now + (end === "not-made" ? 0 : 1);
      const spent = { ...reading, sent: true };
      const given = model.given + (taking && end === "done" ? 1 : 0);
      const lost = end === "CONFLICT" || end === "NO_SESSION";
      const hold = taking ? (end === "done" ? { ...reading.shows, handle: given } : ENDS[end] === "unknown" ? null : model.hold) : end === "done" || ENDS[end] === "unknown" || lost ? null : model.hold;
      const body = taking ? { session: reading.shows.session, expected: reading.shows.draft } : { handle: model.hold?.handle, expected: reading.shows.draft, state: digest("c") };
      // A write refused for its CSRF token is sent no second time where the page has no other.
      return { model: { ...model, now, given, hold, ...(taking ? { state: spent } : { listing: spent }) }, outcome: ENDS[end], sent: [{ to: step.step, body }] };
    }
  }
}

/** A state of the model, whatever its count of eras, instants and handles. */
function keyOf(model: Model): string {
  const of = (reading: Reading | null): unknown => (reading === null ? null : [reading.shows, reading.era === model.era, isBehind(model, reading), reading.sent, isHeld(model, reading)]);
  return JSON.stringify([model.locked, model.hold === null ? null : [model.hold.session, model.hold.draft], of(model.state), of(model.listing), of(model.late)]);
}

// ---------------------------------------------------------------------------------------------
// The client under the steps.

let server: (url: string, body: string | null) => Response | Promise<Response>;

beforeEach(() => {
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => Promise.resolve(server(url, typeof init?.body === "string" ? init.body : null)));
});

afterEach(() => {
  vi.unstubAllGlobals();
});

const reply = (status: number, body: unknown): Response => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const refused = (code: string): unknown => ({ refusals: [{ code, path: null, message: [{ text: "m" }], alternatives: [] }] });
const stateBody = (shows: Shown | null): unknown => ({ dataset: "orchard", latest: 1, labels: [], session: shows === null ? null : { ...shows, base: BASE, opened_by: "operator:Ida" } });

class Run {
  readonly client: Curator = createCurator();
  private state: JsonOut = null;
  private listing: JsonOut = null;
  private shown: Shown | null = null;
  private late: Promise<{ readonly kind: string; readonly body?: JsonOut }> | null = null;
  private release: (response: Response) => void = () => undefined;
  private given = 0;
  private sent: Sent[] = [];

  private answer(over: Readonly<Record<string, () => Response | Promise<Response>>>): void {
    server = (url, body) => {
      const to = url.endsWith("/take-over") ? "take-over" : url.endsWith("/discard") ? "discard" : url.endsWith("/change") ? "change" : null;
      if (to !== null && body !== null) {
        const given = JSON.parse(body) as Record<string, unknown>;
        delete given["edits"];
        this.sent.push({ to, body: typeof given["handle"] === "string" ? { ...given, handle: Number(given["handle"].slice(4)) } : given });
      }
      const name = to ?? (url.endsWith("/csrf") ? "csrf" : url.includes("/session/changes") ? "listing" : "state");
      return over[name]?.() ?? (name === "csrf" ? reply(200, { csrf: CSRF }) : reply(500, {}));
    };
  }

  async unlock(): Promise<string> {
    this.answer({});
    return (await this.client.unlock(TOKEN, "Ada")).kind;
  }

  private static read(outcome: { readonly kind: string; readonly body?: JsonOut }): Record<string, JsonOut> {
    if (outcome.kind !== "answer") {
      throw new Error(outcome.kind);
    }
    return outcome.body as Record<string, JsonOut>;
  }

  /** Take a step: what it gives, and what was sent. */
  async take(step: Step): Promise<{ readonly outcome: string; readonly sent: readonly Sent[] }> {
    this.sent = [];
    const outcome = await this.taken(step);
    return { outcome, sent: this.sent };
  }

  private async taken(step: Step): Promise<string> {
    switch (step.step) {
      case "lock":
        this.client.forget();
        this.late = null;
        return "ok";
      case "unlock":
        return (await this.unlock()) === "unlocked" ? "ok" : "locked";
      case "state":
        this.answer({ state: () => reply(200, stateBody(SHOWN[step.shows])) });
        this.shown = SHOWN[step.shows];
        this.state = Run.read(await this.client.dataset("orchard"))["session"] ?? null;
        return "ok";
      case "ask":
        this.answer({ state: () => new Promise<Response>((resolve) => { this.release = resolve; }) });
        this.late = this.client.dataset("orchard");
        return Promise.resolve("ok");
      case "arrive": {
        this.release(reply(200, stateBody(MINE)));
        this.shown = MINE;
        this.state = Run.read(await (this.late ?? Promise.reject(new Error("none asked"))))["session"] ?? null;
        this.late = null;
        return "ok";
      }
      case "listing": {
        const shown = this.shown;
        this.answer({ listing: () => reply(200, { dataset: "orchard", ...shown, base: BASE, state: digest("c"), total: 0, changes: [], cells: [], statistics: [], report: false, other: false, accepted: [] }) });
        this.listing = Run.read(await this.client.changes(this.state));
        return "ok";
      }
      case "change":
        this.answer({ change: () => reply(200, { dataset: "orchard", session: 3, draft: digest("d") }) });
        return (await this.client.change("orchard", [{ op: "remove_descriptor", descriptor: "t" }])).kind;
      case "take-over":
      case "discard": {
        const { end } = step;
        const done = (): Response =>
          step.step === "discard" ? reply(200, { dataset: "orchard", outcome: "discarded" }) : reply(200, { dataset: "orchard", ...this.shown, base: BASE, handle: handleOf((this.given += 1)) });
        const given = (): Response | Promise<Response> => (end === "done" ? done() : end === "unanswered" ? Promise.reject(new TypeError("lost")) : end === "unknown" ? reply(503, {}) : end === "not-made" ? reply(403, refused("CSRF_REQUIRED")) : reply(409, refused(end)));
        this.answer({ "take-over": given, discard: given, ...(end === "not-made" ? { csrf: () => reply(500, {}) } : {}) });
        const found = await (step.step === "discard" ? this.client.discard(this.listing) : this.client.takeOver(this.state));
        return found.kind === "unsent" ? `unsent ${found.why}` : found.kind;
      }
    }
  }

  /** What the client says of each reading. */
  says(): unknown {
    const of = (node: JsonOut): unknown => (node === null ? null : [this.client.held(node), this.client.behind(node)]);
    return [of(this.state), of(this.listing)];
  }
}

const saysOf = (model: Model): unknown => {
  const of = (reading: Reading | null): unknown => (reading === null || reading.shows === null ? null : [isHeld(model, reading), isBehind(model, reading)]);
  return [of(model.state), of(model.listing)];
};

const named = (steps: readonly Step[]): string => steps.map((step) => Object.values(step).join(" ")).join(", ");

/** Take a step in both, and compare. `false` where it cannot be taken here. */
async function both(run: Run, model: Model, step: Step, before: () => string): Promise<Model | null> {
  const wanted = told(model, step);
  if (wanted.outcome === null) {
    return null;
  }
  const found = await run.take(step);
  const what = (): string => `${before()} | ${named([step])}`;
  if (JSON.stringify([found.outcome, run.says()]) !== JSON.stringify([wanted.outcome, saysOf(wanted.model)]) || found.sent.length !== wanted.sent.length) {
    expect([found, run.says()], what()).toEqual([{ outcome: wanted.outcome, sent: wanted.sent }, saysOf(wanted.model)]);
  }
  expect(found.sent, what()).toEqual(wanted.sent);
  return wanted.model;
}

const STARTS: Readonly<Record<string, readonly Step[]>> = {
  "nothing held": [],
  "another's session shown": [{ step: "state", shows: "same" }],
  "held, with a fresh listing": [{ step: "state", shows: "same" }, { step: "take-over", end: "done" }, { step: "state", shows: "same" }, { step: "listing" }],
};

/** A client brought through steps, and its model. */
async function through(steps: readonly Step[]): Promise<{ readonly run: Run; readonly model: Model }> {
  const run = new Run();
  await run.unlock();
  let model = START;
  for (const [index, step] of steps.entries()) {
    const next = await both(run, model, step, () => named(steps.slice(0, index)));
    if (next === null) {
      throw new Error(`${named([step])} cannot be taken after ${named(steps.slice(0, index))}`);
    }
    model = next;
  }
  return { run, model };
}

describe("the hold and the clock", () => {
  it.each(Object.entries(STARTS))("every order to length 6, from: %s", async (_name, start) => {
    const first = (await through(start)).model;
    const seen = new Set([keyOf(first)]);
    let edge: readonly (readonly Step[])[] = [start];
    let steps = 0;
    const outcomes = new Set<string>();
    for (let length = 1; length <= 6; length += 1) {
      const next: (readonly Step[])[] = [];
      for (const path of edge) {
        for (const step of STEPS) {
          const { run, model } = await through(path);
          const after = await both(run, model, step, () => named(path));
          if (after === null) {
            continue;
          }
          steps += 1;
          outcomes.add(told(model, step).outcome ?? "");
          if (!seen.has(keyOf(after))) {
            seen.add(keyOf(after));
            next.push([...path, step]);
          }
        }
      }
      edge = next;
    }
    // The model was not a small one, and every outcome was met.
    expect(seen.size).toBeGreaterThan(300);
    expect(steps).toBeGreaterThan(3_000);
    expect([...outcomes].sort()).toEqual(["answer", "done", "not-made", "ok", "refused", "unknown", "unsent behind", "unsent not-held", "unsent spent", "unsent stale"]);
  }, 600_000);

  it("600 random orders of length 12, whole", async () => {
    let seed = 465;
    const next = (below: number): number => {
      seed = (seed * 48_271) % 2_147_483_647;
      return seed % below;
    };
    for (let round = 0; round < 600; round += 1) {
      const start = Object.values(STARTS)[round % 3] ?? [];
      const { run, model: first } = await through(start);
      let model = first;
      const path = [...start];
      for (let length = 0; length < 12; length += 1) {
        const step = STEPS[next(STEPS.length)];
        const after = step === undefined ? null : await both(run, model, step, () => named(path));
        if (step !== undefined && after !== null) {
          path.push(step);
          model = after;
        }
      }
    }
  }, 600_000);
});

describe("while a write is out", () => {
  it("every reading of its dataset is behind, another dataset's is not, and no other write of it is sent; a lock then ends it unknown, with nothing held", async () => {
    const { run } = await through(STARTS["held, with a fresh listing"] ?? []);
    const { client } = run;
    let release: (response: Response) => void = () => undefined;
    server = (url) =>
      url.endsWith("/discard")
        ? new Promise<Response>((resolve) => {
            release = resolve;
          })
        : url.includes("/session/changes")
          ? reply(200, { dataset: "orchard", ...MINE, base: BASE, state: digest("c"), total: 0, changes: [], cells: [], statistics: [], report: false, other: false, accepted: [] })
          : reply(200, { ...(stateBody(MINE) as object), dataset: url.endsWith("meadow") ? "meadow" : "orchard" });
    const read = async (dataset: string): Promise<JsonOut> => {
      const outcome = await client.dataset(dataset);
      return outcome.kind === "answer" ? ((outcome.body as Record<string, JsonOut>)["session"] ?? null) : null;
    };
    const listing = async (session: JsonOut): Promise<JsonOut> => {
      const outcome = await client.changes(session);
      return outcome.kind === "answer" ? outcome.body : null;
    };
    const mine = await read("orchard");
    const other = await read("meadow");
    const [first, second] = [await listing(mine), await listing(mine)];
    expect([mine, other, first, second].map(client.behind)).toEqual([false, false, false, false]);
    const out = client.discard(first);
    expect([mine, other, first, second].map(client.behind)).toEqual([true, false, true, true]);
    expect(await client.discard(second)).toEqual({ kind: "unsent", why: "behind" });
    // One asked for while it is out is of before its end, whenever it is answered.
    const during = await read("orchard");
    client.forget();
    release(reply(200, { dataset: "orchard", outcome: "discarded" }));
    expect(await out).toEqual({ kind: "unknown" });
    expect([mine, during, first].map(client.behind)).toEqual([false, false, false]);
    await run.unlock();
    server = (url) => (url.endsWith("/csrf") ? reply(200, { csrf: CSRF }) : reply(200, stateBody(MINE)));
    expect(client.held(await read("orchard"))).toBe(false);
  });

  it("the end of a write to one dataset leaves another's readings as they are, those asked for before it too", async () => {
    const client = createCurator();
    server = (url) => {
      const dataset = url.includes("/meadow") ? "meadow" : "orchard";
      return url.endsWith("/csrf") ? reply(200, { csrf: CSRF }) : url.endsWith("/take-over") ? reply(200, { dataset, ...MINE, base: BASE, handle: handleOf(1) }) : reply(200, { ...(stateBody(MINE) as object), dataset });
    };
    await client.unlock(TOKEN, "Ada");
    const read = async (dataset: string): Promise<JsonOut> => ((await client.dataset(dataset)) as { body: Record<string, JsonOut> }).body["session"] ?? null;
    const [mine, other] = [await read("orchard"), await read("meadow")];
    expect(await client.takeOver(mine)).toEqual({ kind: "done" });
    expect([mine, other].map((node) => [client.held(node), client.behind(node)])).toEqual([[true, true], [false, false]]);
    // Nor is it held for having the same number and the same draft.
    expect(await client.takeOver(other)).toEqual({ kind: "done" });
    expect([mine, other].map((node) => [client.held(node), client.behind(node)])).toEqual([[true, true], [true, true]]);
  });

  it("a take-over lost only after a lock drops nothing of the session given since, and no other is sent until its end", async () => {
    const client = createCurator();
    let lose: (error: Error) => void = () => undefined;
    let first = true;
    // It does not listen to the page's abort.
    server = (url) => {
      if (url.endsWith("/take-over") && first) {
        first = false;
        return new Promise<Response>((_resolve, reject) => {
          lose = reject;
        });
      }
      return url.endsWith("/csrf") ? reply(200, { csrf: CSRF }) : url.endsWith("/session/open") ? reply(200, { dataset: "orchard", ...MINE, base: BASE, handle: handleOf(2) }) : reply(200, stateBody(MINE));
    };
    const read = async (): Promise<JsonOut> => ((await client.dataset("orchard")) as { body: Record<string, JsonOut> }).body["session"] ?? null;
    await client.unlock(TOKEN, "Ada");
    const out = client.takeOver(await read());
    await vi.waitFor(() => {
      expect(first).toBe(false);
    });
    client.forget();
    await client.unlock(TOKEN, "Ada");
    // It is out still, whatever the lock was: a state read now is of before its end.
    expect(await client.takeOver(await read())).toEqual({ kind: "unsent", why: "behind" });
    expect((await client.open("orchard")).kind).toBe("answer");
    lose(new TypeError("lost"));
    expect(await out).toEqual({ kind: "unknown" });
    expect(client.held(await read())).toBe(true);
  });

  it("a session given by an open is held as one taken over is", async () => {
    const client = createCurator();
    server = (url) => (url.endsWith("/csrf") ? reply(200, { csrf: CSRF }) : url.endsWith("/session/open") ? reply(200, { dataset: "orchard", ...MINE, base: BASE, handle: handleOf(1) }) : reply(200, stateBody(MINE)));
    await client.unlock(TOKEN, "Ada");
    const before = ((await client.dataset("orchard")) as { body: Record<string, JsonOut> }).body["session"] ?? null;
    expect([client.held(before), client.behind(before)]).toEqual([false, false]);
    await client.open("orchard");
    expect([client.held(before), client.behind(before)]).toEqual([true, true]);
  });
});
