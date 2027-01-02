/**
 * What the operator screens' tests share (D462): the operator's answers walked as the seam walks them
 * (`operator-answers.json`, the server's own, or a JSON text of the test's), a fake server the page's
 * own client asks, and the scans of a tree. It installs nothing by itself and holds no hook: a row's
 * test calls what it needs and ends it (`tests/gates/display.ts` refuses a hook in a row's file).
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { act } from "react";
import { vi } from "vitest";

import { BoxedMap, boxText, entriesOf, isServerNumber, readText, ServerText, textOf } from "../../src/api/box";
import { decode } from "../../src/api/decode";
import { OPERATOR_READS, OPERATOR_SHAPES } from "../../src/api/generated/operator-shapes";
import { operator } from "../../src/api/operator";
import { type ReadAnswer, type ReadOperation, readQueue } from "../../src/api/reads";
import { idOf, untoldOf, type Whole, wholeText } from "../../src/api/text";
import { walkWith } from "../../src/api/typed";
import { fates, type Prepared, prepareReject } from "../../src/api/writes";
import { Operator } from "../../src/operator/Operator";
import { render, type Rendered } from "./render";

/** Synthetic secrets of the real ones' forms: none was ever a server's. */
export const TOKEN = `aibi_${"T0k-_n".repeat(7)}Q`;
export const CSRF = `${"CsRf-_".repeat(7)}Z`;
export const HANDLE = `ses_${"hAnd-_x".repeat(6)}Y`;

interface Fixture {
  readonly operation: string;
  readonly method: string;
  readonly path: string;
  readonly status: number;
  readonly body: string;
}

const ANSWERS = (JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/operator-answers.json"), "utf8")) as { answers: Fixture[] }).answers;

/** The server's own body at a path of the fixture. */
export function fixture(at: string, method = "GET"): string {
  const found = ANSWERS.find((answer) => answer.method === method && answer.path === at);
  if (found === undefined) {
    throw new Error(`no fixture ${at}`);
  }
  return found.body;
}

export const DATASETS = fixture("/operator/datasets");
export const STATE = fixture("/operator/datasets/d");
export const QUEUE = fixture("/operator/datasets/d/queue");
/** What a re-import would replace (D475). */
export const REPLACES = fixture("/operator/datasets/d/replaces");
/** What the draft of the state's session changes, as the server answers it (D463). */
export const CHANGES = fixture(`/operator/datasets/d/session/changes?draft=${(JSON.parse(STATE) as { session: { draft: string } }).session.draft}`);
export const WITHDRAWN = fixture("/operator/datasets/d/queue?release=1");

/** What accepting the queue's first proposal into the session's draft would change, as the server answers it (D466). */
export const PREVIEW = fixture(`/operator/datasets/d/session/proposals/2?draft=${(JSON.parse(STATE) as { session: { draft: string } }).session.draft}`);
/** The first part of the list of what that draft holds, and one descriptor of it, as the server answers them (D471). */
export const PART = fixture(`/operator/datasets/d/session/descriptors?draft=${(JSON.parse(STATE) as { session: { draft: string } }).session.draft}`);
export const DESCRIPTOR = fixture(`/operator/datasets/d/session/descriptors/sites?draft=${(JSON.parse(STATE) as { session: { draft: string } }).session.draft}`);
/** What confirming that descriptor's definition would change of the draft, as the server answers it (D471). */
export const EDIT = fixture("/operator/datasets/d/session/preview", "POST");
/** The session the state shows open, for a test that brings the page to hold it (`holds.ts`). */
export const OPEN = (JSON.parse(STATE) as { session: { session: number; base: string; draft: string } }).session;

/** A name that a re-import sends, as its fate keeps it (D475). */
export function sentName(name: string): { readonly shown: Whole; readonly untold: ReturnType<typeof untoldOf> } {
  const text = boxText(name);
  const shown = wholeText(text);
  if (shown === null) {
    throw new Error("a name that is not shown whole");
  }
  return { shown, untold: untoldOf(text) };
}

/** A read's answer, boxed as the seam boxes it (its links apart). */
export function boxed<O extends ReadOperation>(operation: O, json: string): ReadAnswer<O> {
  const found = walkWith({ shapes: OPERATOR_SHAPES }, OPERATOR_READS[operation], decode(json));
  if (!found.ok) {
    throw new Error(`${operation} does not walk: ${json.slice(0, 300)}`);
  }
  return found.value as ReadAnswer<O>;
}

/** A queue of the test's own entries, as the server writes one. */
export function queueJson(parts: { readonly [K in "fields" | "undeclared" | "proposals" | "notes"]?: readonly unknown[] } & { readonly truncated?: number; readonly label?: number }): string {
  return JSON.stringify({ dataset: "orchard", release: `sha256:${"a".repeat(64)}`, label: 7, fields: [], undeclared: [], proposals: [], notes: [], truncated: 0, ...parts });
}

/** An answer of the fixture's dataset `d`, as if of another. */
export const renamed = (json: string, name: string): string => json.replaceAll('"d"', JSON.stringify(name));

/** A proposal of the test's, as the server writes one (D464). */
export const proposal = (over: Readonly<Record<string, unknown>> = {}): Record<string, unknown> => ({
  id: 41,
  descriptor: "tab:trees",
  pointer: "/label",
  value: "The trees",
  remove: false,
  evidence: "The source names it so.",
  proposer: "assistant:proposer",
  at: "2026-12-01T10:00:00Z",
  release: `sha256:${"b".repeat(64)}`,
  stale: false,
  accepted_in_draft: false,
  ...over,
});

/** The server's answer to a rejection of that proposal. */
export const REJECTED = '{"dataset":"orchard","proposal":41}';

/** What the server answers a rejection, by the URL it was asked at: the dataset and the proposal that it names. */
export function rejected(url: string): Response {
  const [, dataset, id] = /^\/operator\/datasets\/([^/]+)\/proposals\/([0-9]+)\/reject$/u.exec(url) ?? [];
  if (dataset === undefined || id === undefined) {
    throw new Error(`no rejection: ${url}`);
  }
  return reply(200, `{"dataset":${JSON.stringify(dataset)},"proposal":${id}}`);
}

/** A refusal's body, of one code. */
export const refusal = (code: string, extra: Readonly<Record<string, unknown>> = {}): string => JSON.stringify({ refusals: [{ code, path: null, message: [{ text: "The server's words." }], alternatives: [], ...extra }] });

export const reply = (status: number, body: string, headers: Readonly<Record<string, string>> = {}): Response => new Response(body, { status, headers: { "Content-Type": "application/json", ...headers } });

export interface Request {
  readonly url: string;
  readonly method: string;
}

/** The fake server: `answer` gives each operator read's reply (the fixtures' by default), and `csrf` the CSRF
 * route's (a token by default; an unlock asks it too, so a test that refuses one sets it after). A reply that never comes is rejected when its request is aborted, as a browser's is. */
export interface Server {
  /** Every request but the CSRF route's, in order. */
  readonly sent: Request[];
  answer: (url: string) => Response | Promise<Response>;
  csrf: () => Response | Promise<Response>;
  end(): void;
}

export function served(url: string): Response {
  const found = ANSWERS.find((one) => (one.method === "GET" || one.operation === "edits_preview") && one.path === decodeURIComponent(url));
  return found === undefined ? reply(404, JSON.stringify({ refusals: [{ code: "UNKNOWN_DATASET", path: null, message: [{ text: "No such dataset" }] }] })) : reply(found.status, found.body);
}

/** The same answers, a queue's cut to the server's own first entry of each section: for a test that
 * opens many of them. */
export function brief(url: string): Response {
  if (!/\/queue$|\/queue\?release=2$/u.test(url)) {
    return served(url);
  }
  const queue = JSON.parse(QUEUE) as Record<string, unknown>;
  return reply(200, JSON.stringify(Object.fromEntries(Object.entries(queue).map(([name, member]) => [name, Array.isArray(member) ? member.slice(0, 1) : member]))));
}

/** A reply that never comes. */
export const never = (): Promise<Response> => new Promise<Response>(() => undefined);

/** The entries `opened` rendered, which `end` unmounts. */
const pages: Rendered[] = [];

/** What the write seam still tells of an earlier test, dismissed. */
export function clearFates(): void {
  act(() => {
    for (const { id } of [...fates.live(), ...fates.past()]) {
      fates.dismiss(id);
    }
  });
}

/** The page's client unlocked with no screen of it, and the queue of `orchard` as the seam reads it: the
 * fake server must give one. */
export async function queueOf(): Promise<ReadAnswer<"queue">> {
  if (operator.view().locked) {
    await act(async () => {
      await operator.unlock(TOKEN, "Ada");
    });
  }
  const dataset = idOf(boxText("orchard"));
  const outcome = dataset === null ? null : await readQueue(dataset);
  if (outcome?.kind !== "ok") {
    throw new Error("no queue");
  }
  return outcome.value;
}

/** The rejection of a queue's `nth` proposal, prepared. */
export function ready(queue: ReadAnswer<"queue">, nth = 0): Prepared {
  const found = queue.proposals[nth];
  const made = found === undefined ? null : prepareReject(queue, found);
  if (made === null || "kind" in made) {
    throw new Error(`not offered: ${made?.why ?? "no proposal"}`);
  }
  return made;
}

export function server(): Server {
  clearFates();
  const made: Server = {
    sent: [],
    answer: served,
    csrf: () => reply(200, JSON.stringify({ csrf: CSRF })),
    end() {
      act(() => {
        operator.forget();
      });
      pages.splice(0).forEach((page) => {
        page.unmount();
      });
      clearFates();
      vi.unstubAllGlobals();
      document.body.replaceChildren();
    },
  };
  vi.stubGlobal("fetch", (url: string, init?: RequestInit): Promise<Response> => {
    if (url === "/operator/csrf") {
      return Promise.resolve(made.csrf());
    }
    made.sent.push({ url, method: init?.method ?? "GET" });
    return new Promise((resolve, reject) => {
      init?.signal?.addEventListener("abort", () => {
        reject(new DOMException("aborted", "AbortError"));
      });
      Promise.resolve(made.answer(url)).then(resolve, reject);
    });
  });
  return made;
}

/** Let everything already on its way arrive. */
export async function settle(turns = 4): Promise<void> {
  await act(async () => {
    for (let turn = 0; turn < turns; turn += 1) {
      await new Promise((resolve) => setTimeout(resolve, 0));
    }
  });
}

/** The operator entry's screen, unlocked, its first read settled. */
export async function opened(): Promise<Rendered> {
  const page = await render(<Operator />);
  pages.push(page);
  await act(async () => {
    const outcome = await operator.unlock(TOKEN, "Ada");
    if (outcome.kind !== "unlocked") {
      throw new Error(`not unlocked: ${outcome.kind}`);
    }
  });
  await settle();
  return page;
}

/** A text without its spaces: what a tree says is compared so, because `Num` isolates a number's digits
 * in nodes of their own, which `words` puts a space between. */
export const bare = (text: string): string => text.replace(/\s+/gu, "");

/** What a tree says, without its spaces. */
export const said = (container: Element): string => bare(container.textContent);

/** The buttons of a tree with exactly these words. */
export function buttons(container: Element, words: string): HTMLButtonElement[] {
  return [...container.querySelectorAll("button")].filter((button) => button.textContent === words);
}

/** The words of the button that asks for a place's reads again, where it stands on the page: one, for a queue
 * and the dataset's session beside it alike (D467). */
export const rereads = (container: Element): string[] => ["Read again"].filter((words) => buttons(container, words).length > 0);

/** Press the one button with these words (or the `nth` of several), and let what it asks arrive. */
export async function press(container: Element, words: string, nth?: number): Promise<void> {
  const found = buttons(container, words);
  const button = nth === undefined ? (found.length === 1 ? found[0] : undefined) : found[nth];
  if (button === undefined) {
    throw new Error(`${String(found.length)} buttons say ${words}`);
  }
  await act(async () => {
    button.click();
    await Promise.resolve();
  });
  await settle();
}

/** Every text a tree's DOM and React's own state of it hold: text nodes and attributes; and each
 * fiber's hooks, props, refs, update queue and key, and what they hold, every box opened (a text's, a
 * number's source, a map's keys and values). A closure is not readable; a value it holds is found by the
 * garbage collector's test (`operator-gc.test.ts`). */
export function heldTexts(container: Element): string[] {
  const found: string[] = [container.outerHTML];
  const seen = new Set<unknown>();
  const scan = (value: unknown): void => {
    if (typeof value === "string") {
      found.push(value);
      return;
    }
    if (typeof value !== "object" || value === null || seen.has(value) || value instanceof Node || value instanceof Window) {
      return;
    }
    seen.add(value);
    if (ServerText.holds(value)) {
      found.push(readText(value));
    } else if (isServerNumber(value)) {
      found.push(textOf(value));
    } else if (BoxedMap.holds(value)) {
      for (const [key, member] of entriesOf(value)) {
        scan(key);
        scan(member);
      }
    } else {
      for (const key of Reflect.ownKeys(value)) {
        const descriptor = Object.getOwnPropertyDescriptor(value, key);
        if (descriptor !== undefined && "value" in descriptor) {
          scan(descriptor.value);
        }
      }
    }
  };
  const root = Object.keys(container).find((name) => name.startsWith("__reactContainer$"));
  const fibers: unknown[] = [root === undefined ? undefined : Reflect.get(container, root)];
  const visited = new Set<unknown>();
  while (fibers.length > 0) {
    const fiber = fibers.pop();
    if (typeof fiber !== "object" || fiber === null || visited.has(fiber)) {
      continue;
    }
    visited.add(fiber);
    for (const part of ["memoizedState", "memoizedProps", "pendingProps", "updateQueue", "dependencies", "ref", "key", "type"]) {
      scan(Reflect.get(fiber, part));
    }
    fibers.push(Reflect.get(fiber, "child"), Reflect.get(fiber, "sibling"), Reflect.get(fiber, "alternate"));
  }
  return found;
}

/** How many of a tree's texts hold `secret`: a count, so that a failure prints none. */
export const holding = (container: Element, secret: string): number => heldTexts(container).filter((text) => text.includes(secret)).length;
