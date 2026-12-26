/**
 * What an answer says of a write a screen sent, and what the client then holds (D464, D465): one table, written
 * from the rule and reading neither module. Every operation is answered with every status of `STATUSES` and
 * every body of `BODIES`: its own answer, that answer with one member another's, missing, of another type or
 * joined by one the document does not declare, another operation's answer, refusals (of any code: a code this
 * page does not know is still the server's no), a refusal without its message, and no JSON of an object at all. The client sends each write itself, from nodes it decoded, holding
 * the session the write is of, and what it holds afterwards is asked of what it does (`holds.ts`).
 *
 * The rule, in the test's words: done is the write's own status with its own answer and every member equal to
 * what was sent; refused is a 4xx with refusals in the document's shape; anything else is unknown. A take-over's
 * done, and nothing else, gives a hold; its unknown leaves none; its refusal changes nothing. A discard's done
 * and its unknown leave none, and its refusal does so for `CONFLICT` and `NO_SESSION` alone. A rejection
 * changes no hold, whatever it is answered.
 *
 * Mutants: any 2xx taken as done; a member not compared, or compared as a number's value (`3.0` for `3`); a
 * 5xx with refusals taken as refused; a refusal unread taken as refused; a hold made of an answer that is not
 * done, or kept over one that is unknown; one refusal's code read and not the others.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createCurator, type Curator, type WriteOutcome } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";
import { holds } from "./holds";

const TOKEN = `aibi_${"T0k-_n".repeat(7)}Q`;
const CSRF = `${"CsRf-_".repeat(7)}Z`;
const HANDLE = `ses_${"HaNdLe".repeat(7)}X`;
const HANDLE_2 = `ses_${"OtHeR-".repeat(7)}Y`;
const digest = (letter: string): string => `sha256:${letter.repeat(64)}`;

const SESSION = { session: 3, base: digest("a"), draft: digest("b"), opened_by: "operator:Ida Berg" };
const STATE = JSON.stringify({ dataset: "orchard", latest: 2, labels: [], session: SESSION });
const LISTING = JSON.stringify({ dataset: "orchard", session: 3, base: digest("a"), draft: digest("b"), state: digest("c"), total: 0, changes: [], cells: [], statistics: [], report: false, other: false, accepted: [] });
const QUEUE = JSON.stringify({ dataset: "orchard", release: digest("a"), label: 2, fields: [], undeclared: [], proposals: [{ id: 41, descriptor: "t", pointer: "/label", value: "T", remove: false, proposer: "agent:x", at: "t", release: digest("a"), stale: false, accepted_in_draft: false }], notes: [], truncated: 0 });

const OPERATIONS = ["take_over", "discard", "reject"] as const;
type Operation = (typeof OPERATIONS)[number];
type Body = Readonly<Record<string, unknown>>;

/** Each write's own answer to what this test sends. */
const OWN: Readonly<Record<Operation, Body>> = {
  take_over: { dataset: "orchard", session: 3, base: digest("a"), draft: digest("b"), handle: HANDLE_2 },
  discard: { dataset: "orchard", outcome: "discarded" },
  reject: { dataset: "orchard", proposal: 41 },
};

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
      const value = own[key];
      const others = typeof value === "number" ? [value + 1, String(value), null] : [...(key === "handle" ? ["ses_short", `x${HANDLE_2}`] : []), key === "base" || key === "draft" ? digest("9") : `${String(value)}x`, 1, null];
      others.forEach((other, index) => found.push(json(`${operation}, another ${key} ${String(index)}`, { ...own, [key]: other })));
      found.push(json(`${operation} without ${key}`, Object.fromEntries(Object.entries(own).filter(([name]) => name !== key))));
    }
    found.push({ name: `${operation}, a number spelt another way`, text: JSON.stringify(own).replace(/:(3|41)([,}])/u, ":$1.0$2"), ...(operation === "discard" ? { own: operation } : {}) });
    found.push(json(`${operation} in a list`, [own]));
    // The document closes these answers to a member it does not declare; a take-over's members are read alone.
    found.push(json(`${operation} and a member more`, { ...own, more: 1 }, operation === "take_over" ? { own: operation } : {}));
  }
  for (const codes of [["CONFLICT"], ["NO_SESSION"], ["DATASET_BUSY"], ["LIMIT_EXCEEDED"], ["DATASET_BUSY", "CONFLICT"], ["NO_SESSION", "INVALID_VALUE"], ["UNKNOWN_DATASET"], ["NO_SUCH_CODE"], ["pack.CONFLICT"]]) {
    found.push(json(`refused ${codes.join(" and ")}`, refusal(...codes), { refused: codes }));
  }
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
      answer(url) ?? (url.endsWith("/csrf") ? reply(`{"csrf":"${CSRF}"}`) : url.includes("/session/changes") ? reply(LISTING) : url.endsWith("/queue") ? reply(QUEUE) : url.endsWith("/take-over") ? reply(JSON.stringify({ ...OWN.take_over, handle: HANDLE })) : reply(STATE)),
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
  return { take_over: session, discard: listing, reject: (queue["proposals"] as JsonOut[])[0] ?? null };
}

function send(client: Curator, operation: Operation, node: JsonOut): Promise<WriteOutcome> {
  return operation === "take_over" ? client.takeOver(node) : operation === "discard" ? client.discard(node) : client.rejectProposal(node);
}

describe("what an answer says of a write, and what is held after it", () => {
  const CASES = cases();

  it("the cases are the operations' answers, each with every member wrong in turn, and refusals", () => {
    expect(new Set(CASES.map(({ name }) => name)).size).toBe(CASES.length);
    // Nine members, each with three other values (the handle with two more) and without it; then the lists above.
    expect(CASES.length).toBe(9 * 4 + 2 + 4 * 3 + 9 + 2 + 4);
  });

  it.each(OPERATIONS)("%s: every status with every body", async (operation) => {
    const client = createCurator();
    let done = 0;
    let refused = 0;
    for (const status of STATUSES) {
      for (const { name, text, own, refused: codes } of CASES) {
        const what = `${operation} answered ${String(status)} ${name}`;
        const nodes = await ready(client);
        answer = (url) => (url.endsWith("/take-over") || url.endsWith("/discard") || url.endsWith("/reject") ? new Response(status === 204 ? null : text, { status, headers: { "Content-Type": "application/json" } }) : null);
        sent = [];
        const outcome = await send(client, operation, nodes[operation]);
        const held = await holds(client, "orchard");
        const verdict = status === 200 && own === operation ? "done" : status >= 400 && status < 500 && codes !== undefined ? "refused" : "unknown";
        expect(outcome.kind, what).toBe(verdict);
        expect(sent, what).toHaveLength(1);
        if (outcome.kind === "refused") {
          expect([outcome.status, outcome.refusals.length], what).toEqual([status, codes?.length]);
          refused += 1;
        }
        const lost = codes?.includes("CONFLICT") === true || codes?.includes("NO_SESSION") === true;
        const keeps = { take_over: verdict !== "unknown", discard: verdict === "refused" && !lost, reject: true }[operation];
        expect(held, what).toBe(keeps);
        done += verdict === "done" ? 1 : 0;
        client.forget();
      }
    }
    expect([done, refused]).toEqual([operation === "reject" ? 1 : 2, 6 * 9]);
  }, 120_000);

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
