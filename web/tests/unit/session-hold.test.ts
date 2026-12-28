/**
 * The hold of a session and the clock (D465, D467), against a model: what the client holds, which readings are of
 * before a write, and what it sends, over every order of what can happen to them.
 *
 * **The model** is written here from the rule and reads neither the client nor `provenance.ts`. A reading is
 * of its era and of the instant it was asked for. A hold is one session at one draft, given by a take-over or an
 * opening that was done, and moved on by an accept that was; `STEPS` is everything that can happen: each of
 * those, a discard and a publish with each way one can end, a state, a listing and a preview of an accept read at once, or
 * a state asked for now and answered later, a state that shows another draft, another session or none, an edit
 * of the draft by this page, of an answer read for it, with each way it can end (D481), a lock and an unlock. A listing
 * asked for by a state of before a write is of the draft held, where the session is.
 *
 * **Every order of `TAKING`, to length 6, from three starts** (nothing held; another's session shown and
 * nothing held; a session held with a fresh listing), **and of `OPENING`, to length 6, from two** (nothing
 * held; a session held with a fresh preview): the two share the model, and the random orders are of all the
 * steps. Two orders that bring the model to one state are one: each state the model reaches is reached once in
 * the client, by a shortest order, and every step is taken from it, the outcome, the requests (the handle and
 * the digests in each), `held` and `behind` of every node being those of the model. Where the client's own
 * state is finer than the model's, that merging could hide a difference, so 600 random orders of length 12 are
 * run whole besides.
 *
 * Mutants: a hold kept at a lock, at a discard or a publish done or unknown, at an unknown take-over, or at a lost session's
 * refusal; one dropped at another refusal, at a write not made, or by a state read; `held` that compares the
 * session or the draft alone; a clock that ticks when a request leaves, at a read, or not at an unknown; a
 * reading stamped as it is answered and not as it is asked for; `behind` for a reading of an earlier era; a
 * node sent twice; a take-over, a discard, a publish, an opening or an accept sent from a reading of before a write; an
 * opening beside an open session; an accept from a preview at another draft; a hold left at its draft by an
 * accept or an edit, or moved by one refused or unknown; a preview asked for with nothing held; a state of before a write
 * read at the draft it shows, or of another session's at the draft held.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createCurator, type Curator } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";
import { CONFIRM, editedJson, editOf, EDITS, hold, stateOf } from "./holds";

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
/** What an opening gives: a session of its own, whose draft is its release. */
const OPENED: Shown = { session: 9, draft: BASE };
/** What a state can show: the session, it at another draft, another session at the same draft, none, the one this
 * page opened, and the session at the draft an accept made. */
const SHOWN = { same: MINE, "other draft": { session: 3, draft: digest("d") }, "other session": { session: 4, draft: digest("b") }, none: null, opened: OPENED, accepted: { session: 3, draft: digest("f") } } as const satisfies Readonly<Record<string, Shown | null>>;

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
  readonly preview: Reading | null;
  /** A state asked for and not answered yet. */
  readonly late: Reading | null;
}

const START: Model = { locked: false, era: 1, now: 0, hold: null, given: 0, state: null, listing: null, preview: null, late: null };

const isBehind = (model: Model, reading: Reading): boolean => !model.locked && reading.era === model.era && reading.asked < model.now;
const isHeld = (model: Model, reading: Reading): boolean =>
  reading.era === model.era && reading.shows !== null && model.hold !== null && reading.shows.session === model.hold.session && reading.shows.draft === model.hold.draft;

/** The draft a state's session is read at: the one it shows, or, of a reading of before a write, of the session held, the
 * one the hold has now (D481). */
const draftOf = (model: Model, reading: Reading): string => (model.hold !== null && reading.shows?.session === model.hold.session && isBehind(model, reading) ? model.hold.draft : (reading.shows?.draft ?? ""));

/** How a write can end: the server's answer, and what the page is told. */
const ENDS = { done: "done", CONFLICT: "refused", NO_SESSION: "refused", DATASET_BUSY: "refused", restarted: "unknown", unknown: "unknown", unanswered: "unknown" } as const;
type End = keyof typeof ENDS;

type Step =
  | { readonly step: "take-over" | "discard" | "publish" | "open" | "accept" | "change"; readonly end: End }
  | { readonly step: "state"; readonly shows: keyof typeof SHOWN }
  | { readonly step: "ask" | "arrive" | "listing" | "preview" | "lock" | "unlock" };

const ending = (...steps: readonly Extract<Step, { readonly end: End }>["step"][]): readonly Step[] => steps.flatMap((step) => (Object.keys(ENDS) as End[]).map((end) => ({ step, end })));
const TAKING: readonly Step[] = [
  ...ending("take-over", "discard", "publish", "change"),
  ...(["same", "other draft", "other session", "none"] as const).map((shows) => ({ step: "state" as const, shows })),
  ...(["ask", "arrive", "listing", "lock", "unlock"] as const).map((step) => ({ step })),
];
const OPENING: readonly Step[] = [
  ...ending("open", "accept", "change"),
  { step: "take-over", end: "done" },
  ...(["same", "none", "opened"] as const).map((shows) => ({ step: "state" as const, shows })),
  ...(["preview", "lock", "unlock"] as const).map((step) => ({ step })),
];
const STEPS: readonly Step[] = [...new Map([...TAKING, ...OPENING, { step: "state", shows: "accepted" } as const].map((step) => [JSON.stringify(step), step])).values()];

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
      return model.locked || model.state === null || model.state.shows === null || model.state.era !== model.era ? none : quiet({ listing: fresh({ ...model.state.shows, draft: draftOf(model, model.state) }) });
    case "change": {
      // An edit of a field, of what it would change, read now at the hold's own draft (D481): it moves that draft on, and
      // a hold it lost, or of which nothing is known, is dropped.
      if (model.locked || model.hold === null) {
        return none;
      }
      const { end } = step;
      const lost = ENDS[end] === "unknown" || end === "CONFLICT" || end === "NO_SESSION";
      const hold = lost ? null : { ...model.hold, draft: end === "done" ? digest("d") : model.hold.draft };
      return { model: { ...model, now: model.now + 1, hold }, outcome: ENDS[end], sent: [{ to: "change", body: { handle: model.hold.handle, expected: model.hold.draft, state: EDITS, edits_content: EDITS, edits: [CONFIRM] } }] };
    }
    case "preview":
      // Of a proposal of a queue read now: asked in the session held, at its draft, whatever any state shows.
      return model.locked ? none : model.hold === null ? quiet({}, "invalid session") : quiet({ preview: fresh({ session: model.hold.session, draft: model.hold.draft }) });
    case "open": {
      const reading = model.state;
      if (reading === null) {
        return none;
      }
      if (reading.era !== model.era || model.locked) {
        return quiet({}, "unsent stale");
      }
      if (reading.sent && reading.shows === null) {
        return quiet({}, "unsent spent");
      }
      if (reading.shows !== null) {
        return quiet({}, "unsent session");
      }
      if (isBehind(model, reading)) {
        return quiet({}, "unsent behind");
      }
      const { end } = step;
      const given = model.given + (end === "done" ? 1 : 0);
      const hold = end === "done" ? { ...OPENED, handle: given } : ENDS[end] === "unknown" ? null : model.hold;
      return { model: { ...model, now: model.now + 1, given, hold, state: { ...reading, sent: true } }, outcome: ENDS[end], sent: [{ to: "open", body: { release: BASE } }] };
    }
    case "take-over":
    case "accept":
    case "publish":
    case "discard": {
      const taking = step.step === "take-over";
      const accepting = step.step === "accept";
      const reading = taking ? model.state : accepting ? model.preview : model.listing;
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
      const now = model.now + 1;
      const spent = { ...reading, sent: true };
      const given = model.given + (taking && end === "done" ? 1 : 0);
      const lost = end === "CONFLICT" || end === "NO_SESSION";
      const ended = (end === "done" && !accepting) || ENDS[end] === "unknown" || lost;
      const hold = taking ? (end === "done" ? { ...reading.shows, handle: given } : ENDS[end] === "unknown" ? null : model.hold) : ended || model.hold === null ? null : { ...model.hold, draft: end === "done" ? digest("f") : model.hold.draft };
      const body = accepting ? { handle: model.hold?.handle, expected: reading.shows.draft, state: digest("8"), edits_content: digest("e"), edits: [{ op: "accept", proposal: 41, content: digest("9") }] } : taking ? { session: reading.shows.session, expected: reading.shows.draft } : { handle: model.hold?.handle, expected: reading.shows.draft, state: digest("c") };
      // A write refused for its CSRF token is sent no second time where the page has no other, and may have been made (D477).
      return { model: { ...model, now, given, hold, ...(taking ? { state: spent } : accepting ? { preview: spent } : { listing: spent }) }, outcome: ENDS[end], sent: [{ to: accepting ? "change" : step.step, body }] };
    }
  }
}

/** A state of the model, whatever its count of eras, instants and handles. */
function keyOf(model: Model): string {
  const of = (reading: Reading | null): unknown => (reading === null ? null : [reading.shows, reading.era === model.era, isBehind(model, reading), reading.sent, isHeld(model, reading)]);
  return JSON.stringify([model.locked, model.hold === null ? null : [model.hold.session, model.hold.draft], of(model.state), of(model.listing), of(model.preview), of(model.late)]);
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
const stateBody = (shows: Shown | null): unknown => ({ dataset: "orchard", latest: 1, labels: [{ label: 1, manifest: BASE, status: "published" }], session: shows === null ? null : { ...shows, base: BASE, opened_by: "operator:Ida" } });
const PROPOSAL = { id: 41, descriptor: "t", pointer: "/label", value: "T", remove: false, proposer: "p", at: "t", release: BASE, stale: false, accepted_in_draft: false };
const QUEUE = { dataset: "orchard", release: BASE, label: 1, fields: [], undeclared: [], proposals: [PROPOSAL], notes: [], truncated: 0 };

class Run {
  readonly client: Curator = createCurator();
  private state: JsonOut = null;
  private root: JsonOut = null;
  private listing: JsonOut = null;
  private preview: JsonOut = null;
  /** The session the client was given last, and its draft now: what the server would work a preview out at. */
  private mine: Shown | null = null;
  private shown: Shown | null = null;
  /** What the listing read last is of. */
  private listed: Shown | null = null;
  private late: Promise<{ readonly kind: string; readonly body?: JsonOut }> | null = null;
  private release: (response: Response) => void = () => undefined;
  private given = 0;
  private sent: Sent[] = [];

  private answer(over: Readonly<Record<string, (url: string) => Response | Promise<Response>>>): void {
    server = (url, body) => {
      const to = url.endsWith("/take-over") ? "take-over" : url.endsWith("/discard") ? "discard" : url.endsWith("/publish") ? "publish" : url.endsWith("/change") ? "change" : url.endsWith("/open") ? "open" : null;
      if (to !== null && body !== null) {
        const given = JSON.parse(body) as Record<string, unknown>;
        this.sent.push({ to, body: typeof given["handle"] === "string" ? { ...given, handle: Number(given["handle"].slice(4)) } : given });
      }
      const name = to ?? (url.endsWith("/csrf") ? "csrf" : url.includes("/session/changes") ? "listing" : url.includes("/session/proposals/") ? "preview" : url.endsWith("/queue") ? "queue" : "state");
      return over[name]?.(url) ?? (name === "csrf" ? reply(200, { csrf: CSRF }) : reply(500, {}));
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

  private keeps(root: Record<string, JsonOut>): void {
    this.root = root;
    this.state = root["session"] ?? null;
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
        this.keeps(Run.read(await this.client.dataset("orchard")));
        return "ok";
      case "ask":
        this.answer({ state: () => new Promise<Response>((resolve) => { this.release = resolve; }) });
        this.late = this.client.dataset("orchard");
        return Promise.resolve("ok");
      case "arrive": {
        this.release(reply(200, stateBody(MINE)));
        this.shown = MINE;
        this.keeps(Run.read(await (this.late ?? Promise.reject(new Error("none asked")))));
        this.late = null;
        return "ok";
      }
      case "listing": {
        // The server lists the draft it is asked for.
        this.answer({ listing: (url) => reply(200, { dataset: "orchard", ...(this.listed = this.shown === null ? null : { session: this.shown.session, draft: decodeURIComponent(url.split("?draft=")[1] ?? "") }), base: BASE, state: digest("c"), total: 0, changes: [], cells: [], statistics: [], report: false, other: false, withdrawn: false, accepted: [] }) });
        this.listing = Run.read(await this.client.changes(this.state));
        return "ok";
      }
      case "preview": {
        this.answer({
          queue: () => reply(200, QUEUE),
          preview: () => reply(200, { dataset: "orchard", ...this.mine, proposal: PROPOSAL, state: digest("8"), content: digest("9"), edits_content: digest("e"), changes: [], rebuilds: [], statistics: [], report_may_change: false, other_may_change: false, no_longer_accepted: [], accepted_again: [] }),
        });
        const queue = Run.read(await this.client.queue("orchard"));
        const outcome = await this.client.preview((queue["proposals"] as JsonOut[])[0] ?? null);
        if (outcome.kind === "invalid") {
          return `invalid ${outcome.what}`;
        }
        this.preview = Run.read(outcome);
        return "ok";
      }
      case "take-over":
      case "open":
      case "accept":
      case "change":
      case "publish":
      case "discard": {
        const { end } = step;
        const asked = step.step === "change" && this.mine !== null ? await editOf(this.client, "orchard", { ...this.mine, base: BASE }) : null;
        const done = (): Response => {
          if (step.step === "change") {
            this.mine = this.mine === null ? null : { ...this.mine, draft: digest("d") };
            return reply(200, editedJson("orchard", digest("d")));
          }
          if (step.step === "discard") {
            return reply(200, { dataset: "orchard", outcome: "discarded" });
          }
          if (step.step === "publish") {
            return reply(200, { dataset: "orchard", session: this.listed?.session, label: 2, manifest: this.listed?.draft });
          }
          if (step.step === "accept") {
            this.mine = this.mine === null ? null : { ...this.mine, draft: digest("f") };
            return reply(200, { dataset: "orchard", draft: digest("f"), accepted: [41], edits_content: digest("e") });
          }
          this.mine = step.step === "open" ? OPENED : this.shown;
          return reply(200, { dataset: "orchard", ...this.mine, base: BASE, handle: handleOf((this.given += 1)) });
        };
        const given = (): Response | Promise<Response> => (end === "done" ? done() : end === "unanswered" ? Promise.reject(new TypeError("lost")) : end === "unknown" ? reply(503, {}) : end === "restarted" ? reply(403, refused("CSRF_REQUIRED")) : reply(409, refused(end)));
        this.answer({ "take-over": given, discard: given, publish: given, open: given, ...(step.step === "accept" || step.step === "change" ? { change: given } : {}), ...(end === "restarted" ? { csrf: () => reply(500, {}) } : {}) });
        const { client } = this;
        const found = await { discard: () => client.discard(this.listing), publish: () => client.publish(this.listing), "take-over": () => client.takeOver(this.state), open: () => client.open(this.root), accept: () => client.acceptProposal(this.preview), change: () => client.change(asked) }[step.step]();
        return found.kind === "unsent" ? `unsent ${found.why}` : found.kind;
      }
    }
  }

  /** What the client says of each reading. */
  says(): unknown {
    const of = (node: JsonOut): unknown => (node === null ? null : [this.client.held(node), this.client.behind(node)]);
    return [of(this.state), of(this.listing), of(this.preview)];
  }
}

const saysOf = (model: Model): unknown => {
  const of = (reading: Reading | null): unknown => (reading === null || reading.shows === null ? null : [isHeld(model, reading), isBehind(model, reading)]);
  return [of(model.state), of(model.listing), of(model.preview)];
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
const HOLDING: readonly Step[] = [{ step: "state", shows: "same" }, { step: "take-over", end: "done" }, { step: "preview" }];
const ORDERS: readonly (readonly [name: string, start: readonly Step[], steps: readonly Step[], outcomes: readonly string[]])[] = [
  ...Object.entries(STARTS).map(([name, start]) => [`a take-over, a discard and a publish, from ${name}`, start, TAKING, ["done", "ok", "refused", "unknown", "unsent behind", "unsent not-held", "unsent spent", "unsent stale"]] as const),
  ...([["nothing held", []], ["a session held, with a fresh preview", HOLDING]] as const).map(
    ([name, start]) => [`an opening and an accept, from ${name}`, start, OPENING, ["done", "invalid session", "ok", "refused", "unknown", "unsent behind", "unsent not-held", "unsent session", "unsent spent", "unsent stale"]] as const,
  ),
];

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
  it.each(ORDERS)("every order to length 6: %s", async (_name, start, alphabet, wanted) => {
    const first = (await through(start)).model;
    const seen = new Set([keyOf(first)]);
    let edge: readonly (readonly Step[])[] = [start];
    let steps = 0;
    const outcomes = new Set<string>();
    for (let length = 1; length <= 6; length += 1) {
      const next: (readonly Step[])[] = [];
      for (const path of edge) {
        for (const step of alphabet) {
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
    expect([...outcomes].sort()).toEqual(wanted);
  }, 600_000);

  it("600 random orders of length 12, whole", async () => {
    let seed = 465;
    const next = (below: number): number => {
      seed = (seed * 48_271) % 2_147_483_647;
      return seed % below;
    };
    for (let round = 0; round < 600; round += 1) {
      const start = [...Object.values(STARTS), HOLDING][round % 4] ?? [];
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
          ? reply(200, { dataset: "orchard", ...MINE, base: BASE, state: digest("c"), total: 0, changes: [], cells: [], statistics: [], report: false, other: false, withdrawn: false, accepted: [] })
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

  it("a take-over lost only after a lock: nothing that gives a session is sent until its end, and one sent then is not dropped by it", async () => {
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
      return url.endsWith("/csrf") ? reply(200, { csrf: CSRF }) : url.endsWith("/take-over") ? reply(200, { dataset: "orchard", ...MINE, base: BASE, handle: handleOf(2) }) : reply(200, stateBody(shows));
    };
    let shows: Shown | null = MINE;
    const root = async (): Promise<JsonOut> => ((await client.dataset("orchard")) as { body: JsonOut }).body;
    const read = async (): Promise<JsonOut> => ((await root()) as Record<string, JsonOut>)["session"] ?? null;
    await client.unlock(TOKEN, "Ada");
    const out = client.takeOver(await read());
    await vi.waitFor(() => {
      expect(first).toBe(false);
    });
    client.forget();
    await client.unlock(TOKEN, "Ada");
    // It is out still, whatever the lock was: a state read now is of before its end.
    expect(await client.takeOver(await read())).toEqual({ kind: "unsent", why: "behind" });
    shows = null;
    expect(await client.open(await root())).toEqual({ kind: "unsent", why: "behind" });
    shows = MINE;
    lose(new TypeError("lost"));
    expect(await out).toEqual({ kind: "unknown" });
    expect(await client.takeOver(await read())).toEqual({ kind: "done" });
    expect(client.held(await read())).toBe(true);
  });

  it("one preview is asked for at a time: another is not sent until its answer, its loss or a lock; the one given up at a lock ends nothing of the next", async () => {
    const { run } = await through(HOLDING);
    const { client } = run;
    const waiting: { readonly resolve: (response: Response) => void; readonly reject: (error: Error) => void }[] = [];
    let asked = 0;
    const answer = (): Response => reply(200, { dataset: "orchard", ...MINE, proposal: PROPOSAL, state: digest("8"), content: digest("9"), edits_content: digest("e"), changes: [], rebuilds: [], statistics: [], report_may_change: false, other_may_change: false, no_longer_accepted: [], accepted_again: [] });
    server = (url) => {
      if (url.includes("/session/proposals/")) {
        asked += 1;
        return new Promise<Response>((resolve, reject) => {
          waiting.push({ resolve, reject });
        });
      }
      return url.endsWith("/csrf") ? reply(200, { csrf: CSRF }) : url.endsWith("/take-over") ? reply(200, { dataset: "orchard", ...MINE, base: BASE, handle: handleOf(7) }) : url.endsWith("/queue") ? reply(200, QUEUE) : reply(200, stateBody(MINE));
    };
    const proposal = async (): Promise<JsonOut> => ((await client.queue("orchard")) as unknown as { body: { proposals: JsonOut[] } }).body.proposals[0] ?? null;
    const first = await proposal();
    const busy = { kind: "invalid", what: "busy" };
    for (const end of ["answer", "lost"] as const) {
      const out = client.preview(first);
      expect([await client.preview(first), asked]).toEqual([busy, end === "answer" ? 1 : 2]);
      const at = waiting.at(-1);
      if (end === "answer") {
        at?.resolve(answer());
      } else {
        at?.reject(new TypeError("lost"));
      }
      expect((await out).kind).toBe(end === "answer" ? "answer" : "unknown");
    }
    // A lock gives the place up, though the page's request has not ended: the next era's preview is sent, and that
    // one's end, when it comes, does not free the place under it.
    const given = client.preview(first);
    const behind = waiting.at(-1);
    const inner = server;
    client.forget();
    await run.unlock();
    server = inner;
    expect(await client.takeOver(((await client.dataset("orchard")) as unknown as { body: Record<string, JsonOut> }).body["session"] ?? null)).toEqual({ kind: "done" });
    const second = await proposal();
    const out = client.preview(second);
    expect(asked).toBe(4);
    behind?.resolve(answer());
    expect((await given).kind).not.toBe("answer");
    expect([await client.preview(second), asked]).toEqual([busy, 4]);
    waiting.at(-1)?.resolve(answer());
    expect((await out).kind).toBe("answer");
  });

  it("a session read before a write ended is read at the draft that the write left, and another session's at its own, whatever this page holds by then (D481)", async () => {
    const client = createCurator();
    const urls: string[] = [];
    const second = { session: 4, base: BASE, draft: digest("d") };
    server = (url) => {
      urls.push(url);
      return url.endsWith("/csrf") ? reply(200, { csrf: CSRF }) : url.endsWith("/change") ? reply(200, editedJson("orchard", digest("f"))) : reply(200, stateBody(null));
    };
    await client.unlock(TOKEN, "Ada");
    const sessionOf = async (shown: typeof second): Promise<JsonOut> => ((await stateOf(client, "orchard", BASE, shown)) as { readonly session: JsonOut }).session;
    const old = await sessionOf({ ...second, ...MINE });
    // The other session ended, and this page holds the next one, whose draft a change of its own then moved on.
    await hold(client, "orchard", second, handleOf(1));
    const mine = await sessionOf(second);
    expect(await client.change(await editOf(client, "orchard", second))).toMatchObject({ kind: "done" });
    expect([client.behind(old), client.behind(mine)]).toEqual([true, true]);
    for (const [node, draft] of [[old, MINE.draft], [mine, digest("f")]] as const) {
      urls.length = 0;
      await client.changes(node);
      await client.descriptors(node, null);
      expect(urls.map((url) => new URL(url, "http://page").searchParams.get("draft"))).toEqual([draft, draft]);
    }
  });

  it("a session given by an opening is held at its release, and every reading of before it is behind", async () => {
    const client = createCurator();
    let shows: Shown | null = null;
    server = (url) => (url.endsWith("/csrf") ? reply(200, { csrf: CSRF }) : url.endsWith("/session/open") ? reply(200, { dataset: "orchard", ...OPENED, base: BASE, handle: handleOf(1) }) : reply(200, stateBody(shows)));
    await client.unlock(TOKEN, "Ada");
    const root = async (): Promise<JsonOut> => ((await client.dataset("orchard")) as { body: JsonOut }).body;
    const before = await root();
    expect(client.behind(before)).toBe(false);
    expect(await client.open(before)).toEqual({ kind: "done" });
    shows = OPENED;
    const after = await root();
    const session = (after as Record<string, JsonOut>)["session"] ?? null;
    expect([client.behind(before), client.behind(after), client.held(session), client.behind(session)]).toEqual([true, false, true, false]);
  });
});
