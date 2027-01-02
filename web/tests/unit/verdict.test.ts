/**
 * What an answer says of a write a screen sent, and what the client then holds (D464, D465, D467, D479): one table, written
 * from the rule and reading neither module. Every operation is answered with every status of `STATUSES` and
 * every body of `BODIES`: its own answer, that answer with one member another's, missing, of another type or
 * joined by one the document does not declare, another operation's answer, refusals (of any code: a code this
 * page does not know is still the server's no), a refusal without its message, and no JSON of an object at all.
 * The client sends each write itself, from nodes it decoded, holding the session the write is of (an opening, one
 * that the state shows ended), and what it holds afterwards is asked of what it does (`holds.ts`).
 *
 * The rule, in the test's words: done is the write's own status with its own answer and every member equal to
 * what was sent; refused is a 4xx with refusals in the document's shape; anything else is unknown. A take-over's
 * done, and nothing else, gives a hold; its unknown leaves none; its refusal changes nothing. A discard's done
 * and its unknown leave none, and its refusal does so for `CONFLICT` and `NO_SESSION` alone. A rejection
 * changes no hold, whatever it is answered. An opening is as a take-over, but for its session, which is any
 * number: its base and its draft are both the release it was sent with. An accept is as a discard, but that its
 * done keeps the hold, at the draft it gives, whichever that is; it names the one proposal, and the edits. A publish
 * is as a discard, but that its done names the session and, as its manifest, the draft; its label is any number, and
 * what the packs' proposers did any that is in form, or not there. A withdrawal is as a rejection: it names the manifest and
 * its labels.
 *
 * Mutants: any 2xx taken as done; a 5xx's reason given with it; a member not compared, or compared as a number's value (`3.0` for `3`); a
 * 5xx with refusals taken as refused; a refusal unread taken as refused; a hold made of an answer that is not
 * done, or kept over one that is unknown; one refusal's code read and not the others; an opening's base or its
 * draft alone compared; an accept's list longer than the one proposal; the draft a hold had before its accept; a publish done on another
 * session's answer or another manifest than the draft, or not done where it says nothing of the proposers; a publish
 * that is done without the release it made; the
 * refusal of an import that has no place read as another write's (D473: it is certain of an import alone).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { isServerNumber, readText, ServerText, textOf } from "../../src/api/box";
import { createCurator, type Curator, type PublishOutcome, type WriteOutcome } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";
import { holds } from "./holds";

const TOKEN = `aibi_${"T0k-_n".repeat(7)}Q`;
const CSRF = `${"CsRf-_".repeat(7)}Z`;
const HANDLE = `ses_${"HaNdLe".repeat(7)}X`;
const HANDLE_2 = `ses_${"OtHeR-".repeat(7)}Y`;
const digest = (letter: string): string => `sha256:${letter.repeat(64)}`;

const SESSION = { session: 3, base: digest("a"), draft: digest("b"), opened_by: "operator:Ida Berg" };
const STATE = JSON.stringify({ dataset: "orchard", latest: 2, labels: [], session: SESSION });
const LISTING = JSON.stringify({ dataset: "orchard", session: 3, base: digest("a"), draft: digest("b"), state: digest("c"), total: 0, changes: [], cells: [], statistics: [], report: false, other: false, withdrawn: false, accepted: [] });
const QUEUE = JSON.stringify({ dataset: "orchard", release: digest("a"), label: 2, fields: [], undeclared: [], proposals: [{ id: 41, descriptor: "t", pointer: "/label", value: "T", remove: false, proposer: "agent:x", at: "t", release: digest("a"), stale: false, accepted_in_draft: false }], notes: [], truncated: 0 });

const CLOSED = JSON.stringify({ dataset: "orchard", latest: 2, labels: [{ label: 1, manifest: digest("9"), status: "published" }, { label: 2, manifest: digest("a"), status: "published" }], session: null });
const PREVIEW = JSON.stringify({
  dataset: "orchard",
  session: 3,
  draft: digest("b"),
  state: digest("c"),
  proposal: (JSON.parse(QUEUE) as { proposals: unknown[] }).proposals[0],
  content: digest("d"),
  edits_content: digest("e"),
  changes: [],
  rebuilds: [],
  statistics: [],
  report_may_change: false,
  other_may_change: false,
  no_longer_accepted: [],
  accepted_again: [],
});

const OPERATIONS = ["take_over", "discard", "reject", "open", "accept", "publish", "withdraw"] as const;
type Operation = (typeof OPERATIONS)[number];
type Body = Readonly<Record<string, unknown>>;

/** Each write's own answer to what this test sends. */
const OWN: Readonly<Record<Operation, Body>> = {
  take_over: { dataset: "orchard", session: 3, base: digest("a"), draft: digest("b"), handle: HANDLE_2 },
  discard: { dataset: "orchard", outcome: "discarded" },
  reject: { dataset: "orchard", proposal: 41 },
  open: { dataset: "orchard", session: 8, base: digest("a"), draft: digest("a"), handle: HANDLE_2 },
  accept: { dataset: "orchard", draft: digest("f"), accepted: [41], edits_content: digest("e") },
  publish: { dataset: "orchard", session: 3, label: 5, manifest: digest("b"), proposers: { release: digest("b"), proposals: [], skipped: [] } },
  withdraw: { dataset: "orchard", manifest: digest("a"), labels: [41] },
};
/** What withdrawing the last of the releases would change (D490), which a withdrawal is sent from. */
const WITHDRAWAL = JSON.stringify({ ...OWN.withdraw, latest: { label: 41, manifest: digest("a") }, next: null, disclosure: null, tables: null, described: null, notes: null, state: digest("c") });
/** The members whose own answer may hold any value of their form. */
const FREE: readonly string[] = ["open session", "accept draft", "publish label", "publish proposers"];

/** Values a member of an answer does not have: one of its form first, then others of none. */
function others(key: string, value: unknown): readonly unknown[] {
  if (Array.isArray(value)) {
    return [[42], [41, 41], [41, 42], [], ["41"], 41, null];
  }
  if (key === "proposers") {
    return [{ release: null, proposals: [44], skipped: [] }, { release: null }, 1, null];
  }
  if (typeof value === "number") {
    return [value + 1, String(value), null];
  }
  const text = String(value);
  const form = text.startsWith("sha256:") ? [digest("9"), `${text}x`, text.slice(0, -1), text.toUpperCase()] : [`${text}x`];
  return [...form, ...(key === "handle" ? ["ses_short", `x${HANDLE_2}`] : []), 1, null];
}

/** A boxed answer with its boxes opened. */
function plain(value: unknown): unknown {
  if (ServerText.holds(value)) {
    return readText(value);
  }
  if (isServerNumber(value)) {
    return Number(textOf(value));
  }
  if (Array.isArray(value)) {
    return value.map(plain);
  }
  return typeof value === "object" && value !== null ? Object.fromEntries(Object.entries(value).filter(([, member]) => member !== undefined).map(([key, member]) => [key, plain(member)])) : value;
}

const refusal = (...codes: string[]): Body => ({ refusals: codes.map((code) => ({ code, path: null, message: [{ text: "m" }], alternatives: [] })) });

interface Case {
  readonly name: string;
  readonly text: string;
  /** Whose own answer it is, every member equal to what was sent. */
  readonly own?: Operation;
  /** The codes of its refusals, in the document's shape. */
  readonly refused?: readonly string[];
}

const json = (name: string, body: unknown, rest: Partial<Case> = {}): Case => ({ name, text: JSON.stringify(body), ...rest });

function cases(): Case[] {
  const found: Case[] = [];
  for (const operation of OPERATIONS) {
    const own = OWN[operation];
    found.push(json(operation, own, { own: operation }));
    for (const key of Object.keys(own)) {
      others(key, own[key]).forEach((other, index) => found.push(json(`${operation}, another ${key} ${String(index)}`, { ...own, [key]: other }, index === 0 && FREE.includes(`${operation} ${key}`) ? { own: operation } : {})));
      found.push(json(`${operation} without ${key}`, Object.fromEntries(Object.entries(own).filter(([name]) => name !== key)), key === "proposers" ? { own: operation } : {}));
    }
    found.push({ name: `${operation}, a number spelt another way`, text: JSON.stringify(own).replace(/([:[])(3|8|41)([,}\]])/u, "$1$2.0$3"), ...(operation === "discard" ? { own: operation } : {}) });
    found.push(json(`${operation} in a list`, [own]));
    // The document closes these answers to a member it does not declare; those that hold a handle are read alone.
    found.push(json(`${operation} and a member more`, { ...own, more: 1 }, operation === "take_over" || operation === "open" ? { own: operation } : {}));
  }
  for (const codes of [["CONFLICT"], ["NO_SESSION"], ["DATASET_BUSY"], ["LIMIT_EXCEEDED"], ["DATASET_BUSY", "CONFLICT"], ["NO_SESSION", "INVALID_VALUE"], ["UNKNOWN_DATASET"], ["NO_SUCH_CODE"], ["pack.CONFLICT"]]) {
    found.push(json(`refused ${codes.join(" and ")}`, refusal(...codes), { refused: codes }));
  }
  // The one refusal that is certain at 503, of an import: of these writes it says no more than another (D473).
  const noPlace = { refusals: [{ code: "LIMIT_EXCEEDED", path: null, message: [{ text: "m" }], alternatives: [], limit: { name: "concurrent_imports", max: 2 } }] };
  found.push(json("refused for want of an import's place", noPlace, { refused: ["LIMIT_EXCEEDED"] }));
  found.push(json("a refusal without its message", { refusals: [{ code: "CONFLICT", path: null, alternatives: [] }] }), json("no refusal", { refusals: [] }));
  found.push(json("null", null), json("a text", "discarded"), json("an empty object", {}), { name: "no JSON", text: "<html>" });
  return found;
}

const STATUSES = [200, 201, 202, 204, 400, 403, 404, 409, 422, 429, 500, 502, 503] as const;

let answer: (url: string) => Response | null;
let sent: string[];

beforeEach(() => {
  sent = [];
  vi.stubGlobal("fetch", (url: string, init?: RequestInit): Promise<Response> => {
    if (init?.method === "POST") {
      sent.push(url);
    }
    const reply = (text: string): Response => new Response(text, { status: 200, headers: { "Content-Type": "application/json" } });
    return Promise.resolve(
      answer(url) ?? (url.endsWith("/csrf") ? reply(`{"csrf":"${CSRF}"}`) : url.includes("/session/proposals/") ? reply(PREVIEW) : url.includes("/session/changes") ? reply(LISTING) : url.endsWith("/queue") ? reply(QUEUE) : url.endsWith("/take-over") ? reply(JSON.stringify({ ...OWN.take_over, handle: HANDLE })) : reply(STATE)),
    );
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

async function body(outcome: Promise<unknown>): Promise<Record<string, JsonOut>> {
  const found = (await outcome) as { readonly kind: string; readonly body?: JsonOut };
  if (found.kind !== "answer") {
    throw new Error(found.kind);
  }
  return found.body as Record<string, JsonOut>;
}

/** A client that holds the session, and every node a write is sent from. */
async function ready(client: Curator): Promise<Readonly<Record<Operation, JsonOut>>> {
  answer = () => null;
  await client.unlock(TOKEN, "Ada");
  expect(await client.takeOver((await body(client.dataset("orchard")))["session"] ?? null)).toEqual({ kind: "done" });
  const session = (await body(client.dataset("orchard")))["session"] ?? null;
  const listing: JsonOut = await body(client.changes(session));
  const queue = await body(client.queue("orchard"));
  const reject = (queue["proposals"] as JsonOut[])[0] ?? null;
  const accept: JsonOut = await body(client.preview(reject));
  answer = (url) => (url.endsWith("/datasets/orchard") || url.includes("/withdrawal?") ? new Response(url.endsWith("/datasets/orchard") ? CLOSED : WITHDRAWAL, { status: 200, headers: { "Content-Type": "application/json" } }) : null);
  const open = await body(client.dataset("orchard"));
  const withdraw: JsonOut = await body(client.withdrawal((open["labels"] as JsonOut[])[1] ?? null));
  answer = () => null;
  return { take_over: session, discard: listing, publish: listing, reject, accept, open, withdraw };
}

function send(client: Curator, operation: Operation, node: JsonOut): Promise<WriteOutcome | PublishOutcome> {
  const by = { take_over: client.takeOver, discard: client.discard, publish: client.publish, reject: client.rejectProposal, open: client.open, accept: client.acceptProposal, withdraw: client.withdraw };
  return by[operation](node);
}

describe("what an answer says of a write, and what is held after it", () => {
  const CASES = cases();

  it("the cases are the operations' answers, each with every member wrong in turn, and refusals", () => {
    expect(new Set(CASES.map(({ name }) => name)).size).toBe(CASES.length);
    // Twenty-six members: each without it, and with other values; a dataset's name 3, a number 3, an outcome 3, a digest
    // 6, a handle 5, a list 7, what the proposers did 4; then the lists above.
    expect(CASES.length).toBe(26 + 3 * 7 + 3 * 5 + 3 + 6 * 8 + 5 * 2 + 7 * 2 + 4 + 7 * 4 + 9 + 1 + 2 + 4);
  });

  it.each(OPERATIONS)("%s: every status with every body", async (operation) => {
    const client = createCurator();
    let done = 0;
    let refused = 0;
    for (const status of STATUSES) {
      for (const { name, text, own, refused: codes } of CASES) {
        const what = `${operation} answered ${String(status)} ${name}`;
        const nodes = await ready(client);
        answer = (url) => (url.endsWith("/take-over") || url.endsWith("/discard") || url.endsWith("/publish") || url.endsWith("/reject") || url.endsWith("/open") || url.endsWith("/change") || url.endsWith("/withdraw") ? new Response(status === 204 ? null : text, { status, headers: { "Content-Type": "application/json" } }) : null);
        sent = [];
        const outcome = await send(client, operation, nodes[operation]);
        const held = await holds(client, "orchard");
        const verdict = status === 200 && own === operation ? "done" : status >= 400 && status < 500 && codes !== undefined ? "refused" : "unknown";
        expect(outcome.kind, what).toBe(verdict);
        if (outcome.kind === "unknown") {
          // Nothing more is given of it, a server's reason at 5xx neither: that is an import's alone (D473).
          expect(outcome, what).toEqual({ kind: "unknown" });
        }
        expect(sent, what).toHaveLength(1);
        if (outcome.kind === "refused") {
          expect([outcome.status, outcome.refusals.length], what).toEqual([status, codes?.length]);
          refused += 1;
        }
        const lost = codes?.includes("CONFLICT") === true || codes?.includes("NO_SESSION") === true;
        const keeps = { take_over: verdict !== "unknown", discard: verdict === "refused" && !lost, publish: verdict === "refused" && !lost, reject: true, withdraw: true, open: verdict !== "unknown", accept: verdict === "done" || (verdict === "refused" && !lost) }[operation];
        expect(held, what).toBe(keeps);
        if (outcome.kind === "done" && "released" in outcome) {
          // The answer's own, to the member: what the server did not say is not there.
          expect(plain(outcome.released), what).toEqual(JSON.parse(text));
        }
        expect("released" in outcome, what).toBe(operation === "publish" && verdict === "done");
        done += verdict === "done" ? 1 : 0;
        client.forget();
      }
    }
    // Its own; and a discard's spelt another way, an opening's and an accept's of another number or draft, a
    // publish's of another label, with other proposals and with nothing said of them, and an answer with a handle that has a
    // member more.
    expect([done, refused]).toEqual([{ take_over: 2, discard: 2, reject: 1, open: 3, accept: 2, publish: 4, withdraw: 1 }[operation], 6 * 10]);
  }, 120_000);

  it("an accept's done leaves the hold at the draft it gives, and the next write names that one", async () => {
    const client = createCurator();
    const nodes = await ready(client);
    answer = (url) => (url.endsWith("/change") ? new Response(JSON.stringify(OWN.accept), { status: 200, headers: { "Content-Type": "application/json" } }) : null);
    expect(await client.acceptProposal(nodes.accept)).toEqual({ kind: "done" });
    answer = () => null;
    const urls: string[] = [];
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
      urls.push(decodeURIComponent(url));
      return real(url, init);
    });
    await client.preview(nodes.reject);
    expect(urls).toEqual([`/operator/datasets/orchard/session/proposals/41?draft=${digest("f")}`]);
    // And what was read at the draft before it is not sent again.
    expect([await client.discard(nodes.discard), await client.acceptProposal(nodes.accept)]).toEqual([{ kind: "unsent", why: "not-held" }, { kind: "unsent", why: "spent" }]);
    client.forget();
  });

  it("a take-over's done gives the hold of its own answer, over the one before it; a refusal leaves that one", async () => {
    const client = createCurator();
    for (const [status, text, wanted] of [
      [200, JSON.stringify(OWN.take_over), HANDLE_2],
      [409, JSON.stringify(refusal("CONFLICT")), HANDLE],
    ] as const) {
      const nodes = await ready(client);
      answer = (url) => (url.endsWith("/take-over") ? new Response(text, { status, headers: { "Content-Type": "application/json" } }) : null);
      await client.takeOver(nodes.take_over);
      answer = () => null;
      const listing = await body(client.changes((await body(client.dataset("orchard")))["session"] ?? null));
      const bodies: string[] = [];
      const real = globalThis.fetch;
      vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
        bodies.push(typeof init?.body === "string" ? init.body : "");
        return real(url, init);
      });
      await client.discard(listing);
      vi.stubGlobal("fetch", real);
      expect(JSON.parse(bodies[0] ?? "")).toEqual({ handle: wanted, expected: digest("b"), state: digest("c") });
      client.forget();
    }
  });
});
