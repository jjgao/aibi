/**
 * After a lock nothing holds an operator's answer: the cases (D462, R97), which `operator-gc.test.ts` runs in
 * a process started with `--expose-gc` and which no other run collects (the name is no test's). A `WeakRef`
 * to every node of what each place shows, and to every element that shows it (a kept heading would hold
 * the dataset's id as its text), taken while it is shown; then the lock, a forced collection, and every one
 * of them is gone. The headings and the entries that took the focus are among them, and are counted. It is the half no scan can see: a closure, a store, the tab's queue of
 * calls, the link of a release to its decoded node.
 *
 * A text that a person typed is a string, to which nothing can hold a `WeakRef`: it is looked for in a snapshot of the whole
 * heap, by its characters, after a leave, a lock and a write that was made (D483).
 *
 * The controls: a typed text is found while it stands in the form; an answer kept in a module's variable, all of which is held; and one release kept from a
 * dataset's state, which is held alone, with its decoded node and what the two hold.
 */
import { act } from "react";
import { getHeapSnapshot } from "node:v8";
import { describe, expect, it, vi } from "vitest";

import { idOfAddress } from "../../src/api";
import { BoxedMap, entriesOf, isServerNumber, ServerText } from "../../src/api/box";
import { linkedOf } from "../../src/api/link";
import { operator } from "../../src/api/operator";
import { readDataset, type ReleaseLabel } from "../../src/api/reads";
import { fates } from "../../src/api/writes";
import { WORDS } from "../../src/operator/Fate";
import { WORDS as SESSION } from "../../src/operator/Session";
import { ACTIONS } from "../../src/operator/Sure";
import { WORDS as TYPED } from "../../src/operator/Typed";
import { buttons, CHANGES, clearFates, EDIT as EDITING, fixture, HANDLE, never, opened, press, PREVIEW, queueJson, refusal, rereads, reply, served, server, settle } from "./operator-support";
import { DEFINITION, SHOW, typeInto } from "./typing-support";

/** The forced collection: `--expose-gc`'s, without which nothing here means anything. */
const gc: unknown = Reflect.get(globalThis, "gc");
if (typeof gc !== "function") {
  throw new Error("these cases are run by operator-gc.test.ts, with --expose-gc");
}
const collect: () => unknown = () => Reflect.apply(gc, undefined, []) as unknown;

/** The control's module variable. */
let kept: unknown = null;

/** Every object an answer is made of, from a value that holds it: the records, the lists, the boxes, and
 * the decoded node each linked record was made from. */
function parts(value: unknown, found = new Set<object>()): Set<object> {
  if (typeof value !== "object" || value === null || found.has(value) || value instanceof Node || value instanceof Window) {
    return found;
  }
  found.add(value);
  if (ServerText.holds(value) || isServerNumber(value)) {
    return found;
  }
  if (BoxedMap.holds(value)) {
    for (const [key, member] of entriesOf(value)) {
      parts(key, found);
      parts(member, found);
    }
    return found;
  }
  const node = linkedOf(value);
  if (typeof node === "object" && node !== null) {
    parts(node, found);
  }
  // A prepared write's parts are behind its getter.
  parts(Reflect.get(value, "groups"), found);
  Object.values(value).forEach((member) => parts(member, found));
  return found;
}

/** The answers the screens of a page were given: what their `answer`, `state`, `listing`, `session`,
 * `value` and `label` props hold, a queue's and a proposal's, what an accept or an edit would change
 * (`preview`), what a draft holds (`part`, `shown`, `field`), and a
 * prepared write (`prepared`) and what became of one (`fate`). */
function answersOf(container: Element): object[] {
  const key = Object.keys(container).find((name) => name.startsWith("__reactContainer$"));
  const found = new Set<object>();
  const fibers: unknown[] = [key === undefined ? undefined : Reflect.get(container, key)];
  const visited = new Set<unknown>();
  while (fibers.length > 0) {
    const fiber = fibers.pop();
    if (typeof fiber !== "object" || fiber === null || visited.has(fiber)) {
      continue;
    }
    visited.add(fiber);
    const props: unknown = Reflect.get(fiber, "memoizedProps");
    if (typeof props === "object" && props !== null && typeof Reflect.get(fiber, "type") === "function") {
      for (const name of ["answer", "state", "listing", "session", "value", "label", "prepared", "fate", "preview", "queue", "beside", "proposal", "part", "shown", "field"]) {
        parts(Reflect.get(props, name), found);
      }
    }
    fibers.push(Reflect.get(fiber, "child"), Reflect.get(fiber, "sibling"), Reflect.get(fiber, "alternate"));
  }
  return [...found];
}

/** Force the collector until nothing more goes, and count the references still alive. */
async function alive(references: readonly WeakRef<object>[]): Promise<number> {
  let last = -1;
  for (let round = 0; round < 20; round += 1) {
    // A `deref` keeps its target until the job ends: count, then let the job end, then collect.
    await new Promise((resolve) => setTimeout(resolve, 5));
    collect();
    await new Promise((resolve) => setTimeout(resolve, 5));
    const now = references.reduce((count, reference) => count + (reference.deref() === undefined ? 0 : 1), 0);
    if (now === last && round > 5) {
      break;
    }
    last = now;
  }
  return last;
}

/** Give jsdom another element to hold: its document keeps the last pressed, the last focused and the last
 * selected node for its selectors and its selection, and no browser's page can read them there. */
function elsewhere(): void {
  const other = document.body.appendChild(document.createElement("button"));
  other.focus();
  other.click();
  document.querySelector("button:focus");
  getSelection()?.removeAllRanges();
  other.remove();
}

const ASKED = "that is asked for";
const TAKE = "Take over the session of the dataset d…";
const DISCARD = "Discard the session and its draft of the dataset d…";

const OPEN = "Open a curation session on the dataset d…";

const PLACES: Readonly<Record<string, readonly string[]>> = {
  list: [],
  dataset: ["Open d"],
  queue: ["Open d", "Queue"],
  "queue as of a release": ["Open d", "Queue as of release @2"],
  "a queue's later entries": ["Open d", "Queue", "Show 20 more open proposals"],
  "what the draft changes": ["Open d", "What the draft changes"],
  "what the draft holds": ["Open d", "What the draft holds", "Next part of the list"],
  "a descriptor of the draft": ["Open d", "What the draft holds", "Next part of the list", "Open sites"],
};

/** Which change of the draft a case sends: an accept, or an edit of one field. */
let changing: "accept" | "edit" = "accept";

/** What the server answers each write of dataset `d`, done: a take-over's names the fixture's own session. */
function done(url: string): Response {
  if (url.endsWith("/take-over")) {
    const { session } = JSON.parse(fixture("/operator/datasets/d")) as { session: { session: number; base: string; draft: string } };
    return reply(200, JSON.stringify({ dataset: "d", session: session.session, base: session.base, draft: session.draft, handle: HANDLE }));
  }
  if (url.endsWith("/session/open")) {
    const { labels } = JSON.parse(fixture("/operator/datasets/d")) as { labels: { manifest: string }[] };
    const release = labels.at(-1)?.manifest;
    return reply(200, JSON.stringify({ dataset: "d", session: 9, base: release, draft: release, handle: HANDLE }));
  }
  if (url.endsWith("/session/change")) {
    const { draft, edits_content } = JSON.parse(changing === "accept" ? PREVIEW : EDITING) as { draft: string; edits_content: string };
    return reply(200, JSON.stringify({ dataset: "d", draft, accepted: changing === "accept" ? [1] : [], edits_content }));
  }
  if (url.endsWith("/withdraw")) {
    const { labels } = JSON.parse(fixture("/operator/datasets/d")) as { labels: { label: number; manifest: string }[] };
    return reply(200, JSON.stringify({ dataset: "d", manifest: labels.at(-1)?.manifest, labels: [labels.at(-1)?.label] }));
  }
  return reply(200, url.endsWith("/discard") ? '{"dataset":"d","outcome":"discarded"}' : '{"dataset":"d","proposal":1}');
}

/** A queue of 25 proposals, of which the page shows 20: the server's own first proposal, again and again. */
function long(url: string): Response {
  if (/\/(?:take-over|discard|session\/open|session\/change|withdraw)$/u.test(url)) {
    return done(url);
  }
  if (url.includes("/session/changes")) {
    // The server's own page, as the last one: a discard is offered beside no other.
    const page = JSON.parse(CHANGES) as { readonly changes: readonly unknown[] };
    return reply(200, JSON.stringify({ ...page, next: undefined, total: page.changes.length }));
  }
  if (url.includes("/session/proposals/")) {
    const preview = JSON.parse(PREVIEW) as { readonly proposal: object };
    return reply(200, JSON.stringify({ ...preview, proposal: { ...preview.proposal, id: 1 } }));
  }
  if (!url.endsWith("/queue")) {
    return served(url);
  }
  const [first] = (JSON.parse(fixture("/operator/datasets/d/queue")) as { proposals: Record<string, unknown>[] }).proposals;
  return reply(200, queueJson({ proposals: Array.from({ length: 25 }, (_, index) => ({ ...first, id: index + 1 })) }).replaceAll('"orchard"', '"d"'));
}

/** What a write is answered, by its case: every state a fate can have. */
const REJECTIONS: Readonly<Record<string, { readonly state: string; readonly post: (url: string) => Response | Promise<Response>; readonly csrf?: () => Response }>> = {
  "being sent": { state: "out", post: never },
  done: { state: "done", post: done },
  refused: { state: "refused", post: () => reply(429, refusal("LIMIT_EXCEEDED")) },
  "of one no longer open": { state: "gone", post: (url) => (url.endsWith("/reject") ? reply(404, refusal("UNKNOWN_PROPOSAL")) : reply(409, refusal("CONFLICT"))) },
  "refused for its CSRF token": { state: "unknown", post: () => reply(403, refusal("CSRF_REQUIRED")), csrf: () => reply(500, "{}") },
  "of which nothing is known": { state: "unknown", post: () => reply(502, refusal("CONFLICT")) },
};

/** What the live fates say: words alone, so that nothing of a fate is held by a test that asks; empty, there is none. */
const states = (): string => fates.live().map(({ state }) => (state.kind === "refused" && state.gone ? "gone" : state.kind)).join();

/** The elements of the screens, found by a walk: jsdom keeps what a selector found, by the selector. */
function elementsOf(container: Element): Element[] {
  const found: Element[] = [];
  const walk = (element: Element, inside: boolean): void => {
    const within = inside || element.classList.contains("curation") || element.classList.contains("fate");
    if (within) {
      found.push(element);
    }
    for (let child = element.firstElementChild; child !== null; child = child.nextElementSibling) {
      walk(child, within);
    }
  };
  walk(container, false);
  return found;
}

/** A place opened, then its lock: how many parts of the answers shown there, and at every place on the way
 * (a release chosen at the dataset is what the queue as of it was asked with), and how many are held
 * after it. `keep` sees the last place's answers while they are shown. */
async function locked(place: string, pending: boolean, keep: (answers: readonly object[]) => void = () => undefined, rejection: readonly [state: string, to: string, ...ways: string[]] | null = null): Promise<{ readonly taken: number; readonly left: number; readonly focused: readonly string[]; readonly elements: number; readonly elementsLeft: number; readonly reached: readonly string[] }> {
  const page = server();
  if (place === "a queue's later entries" || rejection !== null) {
    page.answer = long;
  }
  if (rejection?.[1] === "/session/open" || rejection?.[1] === "/withdraw") {
    // An opening and a withdrawal are offered where no session is open.
    page.answer = (url) => (url === "/operator/datasets/d" ? reply(200, JSON.stringify({ ...(JSON.parse(fixture(url)) as object), session: null })) : long(url));
  }
  const inner = page.answer;
  const shown = await opened();
  const references: WeakRef<object>[] = [];
  // Each object once: the dataset's id is shown at every place, in the node the list gave.
  const counted = new WeakSet<object>();
  // The page's elements, and which of them took the focus, by their tag and the way they were reached.
  const elements: WeakRef<object>[] = [];
  const focused: string[] = [];
  const take = (keeps: (answers: readonly object[]) => void): void => {
    const answers = answersOf(shown.container);
    keeps(answers);
    for (const answer of answers) {
      if (!counted.has(answer)) {
        counted.add(answer);
        references.push(new WeakRef(answer));
      }
    }
    for (const element of elementsOf(shown.container)) {
      if (!counted.has(element)) {
        counted.add(element);
        elements.push(new WeakRef(element));
        if (element === document.activeElement) {
          focused.push(element.tagName);
        }
      }
    }
  };
  const ways = [...(PLACES[place] ?? []), ...(rejection?.slice(2) ?? [])];
  const reached: string[] = [];
  const answer = REJECTIONS[rejection?.[0] ?? ""];
  if (answer !== undefined) {
    page.answer = (url) => (url.endsWith(rejection?.[1] ?? "") ? answer.post(url) : inner(url));
    // The page has the token of its unlock: this route is asked for another.
    page.csrf = answer.csrf ?? page.csrf;
  }
  for (const words of ways) {
    take(() => undefined);
    await press(shown.container, words);
    reached.push(states());
  }
  take(keep);
  if (pending) {
    page.answer = never;
    act(() => {
      buttons(shown.container, rereads(shown.container)[0] ?? "")[0]?.click();
    });
    await settle();
  }
  act(() => {
    operator.forget();
  });
  await settle();
  elsewhere();
  const left = await alive(references);
  const elementsLeft = await alive(elements);
  page.end();
  clearFates();
  return { taken: references.length, left, focused, elements: elements.length, elementsLeft, reached };
}

describe("what a lock leaves for the collector", () => {
  for (const place of Object.keys(PLACES)) {
    for (const pending of [false, true]) {
      it(`${place}, ${pending ? "with a read pending" : "read"}: nothing of an answer is held`, async () => {
        const { taken, left, focused, elements, elementsLeft } = await locked(place, pending);
        // The list's one dataset: its record, its lists, its releases and their texts, their decoded nodes.
        expect(taken).toBeGreaterThanOrEqual(19);
        expect(left).toBe(0);
        // Each place's heading took the focus as it was reached (the list's does not, as the page is unlocked),
        // and the first of the later entries did.
        expect(focused).toEqual((PLACES[place] ?? []).map((words) => (words.startsWith("Show ") ? "DIV" : "H2")));
        expect(elements).toBeGreaterThan(10);
        expect(elementsLeft).toBe(0);
      });
    }
  }

  // The confirmation holds all of a proposal, made anew to be shown whole; a fate, the dataset's id and the
  // proposal's number. What a lock leaves of either is a word (`fates.past`), and of one that was dismissed
  // before it, whose end the queue on the page is still measured by, nothing. A queue with no fate at all is
  // among the places above. What is out cannot be dismissed.
  for (const [name, ways, tags] of [
    ["a rejection that is asked for", ["Reject proposal 1…"], ["H2", "H2", "H3"]],
    ...Object.keys(REJECTIONS).map((state) => [`a rejection ${state}`, ["Reject proposal 1…", "Reject this proposal"], ["H2", "H2", "H3", "H2"]] as const),
    ...Object.keys(REJECTIONS)
      .filter((state) => state !== "being sent")
      .map((state) => [`a rejection ${state}, dismissed`, ["Reject proposal 1…", "Reject this proposal", WORDS.dismiss], ["H2", "H2", "H3", "H2"]] as const),
  ] as const) {
    it(`${name}: nothing of it is held`, async () => {
      const state = name.replace("a rejection ", "").replace(", dismissed", "");
      const { taken, left, focused, elementsLeft, reached } = await locked("queue", false, () => undefined, [state, "/reject", ...ways]);
      // The case is of the state that it names: at the queue, with the confirmation open, sent, dismissed.
      expect(reached).toEqual(["", "", "", REJECTIONS[state]?.state, ""].slice(0, 2 + ways.length));
      expect(taken).toBeGreaterThan(40);
      expect(left).toBe(0);
      expect(focused).toEqual(tags);
      expect(elementsLeft).toBe(0);
    });
  }

  /** What the fates say at last: a discard, an accept and an edit come after a take-over that is done, which stands until the end of
   * another write of which something is known. */
  const lastly = (write: string, state: string): string => {
    const own = REJECTIONS[state]?.state;
    const before = ["a discard", "an accept", "an edit"].includes(write) && (own === undefined || own === "out" || own === "unknown") ? ["done"] : [];
    return [...before, ...(own === undefined ? [] : [own])].join();
  };
  // A session's writes (D465, D467): the confirmations hold the state's session or its latest release, every
  // change of the draft or of what an accept would make of it, the
  // client the handle, the session's number and its draft, and which readings are of before a write's end.
  for (const [write, to, ways, tags] of [
    ["a take-over", "/take-over", [TAKE, ACTIONS.take_over.send], ["H2", "H3", "H2"]],
    ["a discard", "/discard", [TAKE, ACTIONS.take_over.send, "Read again", SESSION.changes, DISCARD, ACTIONS.discard.send], ["H2", "H3", "H2", "H2", "H2", "H3", "H2"]],
    ["an opening", "/session/open", [OPEN, ACTIONS.open.send], ["H2", "H3", "H2"]],
    ["a withdrawal", "/withdraw", ["Withdraw release @2…", ACTIONS.withdraw.send], ["H2", "H2", "H2"]],
    ["an accept", "/session/change", [TAKE, ACTIONS.take_over.send, "Read again", "Queue", "Accept proposal 1…", ACTIONS.accept.send], ["H2", "H3", "H2", "H2", "H2", "H2", "H2"]],
    ["an edit", "/session/change", [TAKE, ACTIONS.take_over.send, "Read again", "What the draft holds", "Next part of the list", "Open sites", "Confirm /definition…", ACTIONS.confirm.send], ["H2", "H3", "H2", "H2", "H2", "H2", "H2", "H2", "H2"]],
  ] as const) {
    for (const state of [ASKED, ...Object.keys(REJECTIONS)]) {
      it(`${write} ${state}: nothing of it is held`, async () => {
        changing = write === "an edit" ? "edit" : "accept";
        const { taken, left, focused, elementsLeft, reached } = await locked("dataset", false, () => undefined, [state, to, ...(state === ASKED ? ways.slice(0, -1) : ways)]);
        // The case is of the state that it names: the last way sends this write.
        expect(reached.at(-1)).toBe(lastly(write, state));
        expect(taken).toBeGreaterThan(25);
        expect(left).toBe(0);
        expect(focused).toEqual(state === ASKED ? tags.slice(0, -1) : tags);
        expect(elementsLeft).toBe(0);
      });
    }
  }

  /** What is typed, made anew at each use, so that no source and no variable here holds it whole. */
  const typed = (what: string): string => ["quinces", what, "of", "the", "north"].join("~");

  /** How often the typed text and the typed evidence stand in the heap, once what can go has gone. */
  async function standing(): Promise<readonly number[]> {
    await alive([]);
    const pieces: Buffer[] = [];
    // The snapshot is taken by the call: what is made after it, the needles too, is not in it.
    for await (const piece of getHeapSnapshot()) {
      pieces.push(piece as Buffer);
    }
    const heap = Buffer.concat(pieces);
    return ["text", "evidence"].map((what) => {
      let found = 0;
      for (let at = heap.indexOf(typed(what)); at >= 0; at = heap.indexOf(typed(what), at + 1)) {
        found += 1;
      }
      return found;
    });
  }

  // What is typed goes with the form, or once the server has it, in whatever state the form is.
  for (const [name, away] of [
    ["left", ["Back to the descriptor", TYPED.leave]],
    ["left, with what it would change", [SHOW, "Back to the descriptor", TYPED.leave]],
    ["locked", []],
    ["locked, with what it would change", [SHOW]],
    ["made, and its form left", [SHOW, ACTIONS.set.send, "Back to the descriptor"]],
  ] as const) {
    it(`a typed text and its evidence, ${name}: neither is anywhere in the heap`, async () => {
      changing = "edit";
      const page = server();
      page.answer = long;
      const inner = globalThis.fetch;
      vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
        if (url.endsWith("/session/preview") && typeof init?.body === "string") {
          const { edits } = JSON.parse(init.body) as { edits: unknown };
          return Promise.resolve(reply(200, JSON.stringify({ ...(JSON.parse(EDITING) as object), edits })));
        }
        // The fake server keeps what it is given for as long as the request could be aborted; a browser keeps no body.
        return inner(url, { ...init, body: null });
      });
      const shown = await opened();
      for (const words of ["Open d", TAKE, ACTIONS.take_over.send, "Read again", "What the draft holds", "Next part of the list", "Open sites", DEFINITION]) {
        await press(shown.container, words);
      }
      elementsOf(shown.container)
        .filter((element) => element instanceof HTMLTextAreaElement)
        .forEach((field, nth) => {
          typeInto(field, typed(nth === 0 ? "text" : "evidence"));
        });
      expect((await standing()).map((found) => found > 0)).toEqual([true, true]);
      for (const words of away) {
        await press(shown.container, words);
      }
      // Each was at the end that it names.
      expect(states()).toBe("done");
      if (name.startsWith("locked")) {
        act(() => {
          operator.forget();
        });
        await settle();
      }
      elsewhere();
      expect(await standing()).toEqual([0, 0]);
      page.end();
      clearFates();
    }, 30_000); // two snapshots of the heap: about 3 s alone, more on a loaded machine
  }

  it("control: an answer kept in a module's variable is held, all of it", async () => {
    const { taken, left } = await locked("queue", false, (answers) => {
      kept = answers;
    });
    // Of the last place: what was shown on the way there is gone.
    expect(left).toBe((kept as object[]).length);
    expect(taken).toBeGreaterThan(left);
    expect(kept).not.toBeNull();
    kept = null;
  });

  it("control: a heading that took the focus, kept, is held, and let go is gone", async () => {
    const page = server();
    const shown = await opened();
    await press(shown.container, "Open d");
    // In a function of its own, so that nothing here holds the node but the variable.
    const reference = ((): WeakRef<object>[] => {
      kept = document.activeElement;
      return kept instanceof HTMLHeadingElement && kept.textContent === "Dataset d" ? [new WeakRef(kept)] : [];
    })();
    act(() => {
      operator.forget();
    });
    await settle();
    elsewhere();
    expect(await alive(reference)).toBe(1);
    kept = null;
    expect(await alive(reference)).toBe(0);
    page.end();
  });

  it("control: one release kept is held with its decoded node, and nothing else", async () => {
    const page = server();
    await opened();
    const id = idOfAddress("d");
    const answer = id === null ? null : await readDataset(id);
    const label = answer?.kind === "ok" ? answer.value.labels[0] : undefined;
    if (label === undefined) {
      throw new Error("no release");
    }
    const own = parts(label).size;
    page.end();
    const { taken, left } = await locked("dataset", false, (answers) => {
      kept = answers.find((one) => "manifest" in one && linkedOf(one as ReleaseLabel) !== null);
    });
    expect(kept).toBeDefined();
    // The release, its number, its manifest and status, and the decoded node, which holds the same number.
    expect(own).toBe(5);
    expect(left).toBe(own);
    expect(taken).toBeGreaterThan(own);
    kept = null;
  });
});
