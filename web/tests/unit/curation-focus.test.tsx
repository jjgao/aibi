/**
 * What a person who does not see the operator screens is told, and where the keyboard's focus goes (D462):
 * each place's heading names it whatever became of its read; no two buttons of a screen have one name; the
 * focus goes to the new place's heading after a move and to the heading of what is read again; and one
 * line, the same node at every place, says what has become of the place's reads. The buttons that read a descriptor in the
 * draft are the one exception to the names: each entry that is of a descriptor has one, all of one name go to one place.
 *
 * Mutants: a heading of the place's kind alone, or of the answer's dataset; the release left out of it; a
 * button named without its dataset, release or list; the session's button named as the place's; the focus
 * left to the body, taken as the screens are first shown, given to the place's heading for the session's
 * read, or taken once and not at the second press; the line without `role="status"`, made anew at a place,
 * or silent about an outcome; a second press of a button that does nothing.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { DEADLINE_MS } from "../../src/catalogue/load";
import { bare, brief as answered, buttons, DATASETS, never, opened, press, queueJson, renamed, reply, rereads, server, settle, STATE, WITHDRAWAL, WITHDRAWN } from "./operator-support";
import type { Rendered } from "./render";
import { answers, proposalOf, queueOf, takeOver } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

const AGAIN = "Read again";

/** Each place: the presses that lead to it from the list, its heading, and what the line calls its read. */
const PLACES = {
  list: { by: [], heading: "Datasets", title: "Datasets", reads: [AGAIN] },
  dataset: { by: ["Open d"], heading: "Dataset d", title: "Dataset", reads: [AGAIN] },
  queue: { by: ["Open d", "Queue"], heading: "Curation queue of d", title: "Curation queue", reads: [AGAIN] },
  "queue as of a release": { by: ["Open d", "Queue as of release @2"], heading: "Curation queue of d, as of release @2", title: "Curation queue", reads: [AGAIN] },
  "what the draft changes": { by: ["Open d", "What the draft changes"], heading: "What the draft changes in session 2 of d", title: "What the draft changes", reads: [AGAIN] },
  "what the draft holds": { by: ["Open d", "What the draft holds"], heading: "What the draft holds in session 2 of d", title: "What the draft holds", reads: [AGAIN] },
  "a descriptor of the draft": { by: ["Open d", "What the draft holds", "Next part of the list", "Open sites"], heading: "Descriptor sites in the draft of d", title: "The descriptor", reads: [AGAIN] },
  "what a withdrawal would change": { by: ["Open e", "Withdraw release @2…"], heading: "Withdraw release @2 of e", title: "What the withdrawal would change", reads: [AGAIN] },
} as const;

/** A second dataset, with no session open, as a withdrawal needs it (D490): the first one's answers, under its name. */
const ENDED = JSON.stringify({ ...(JSON.parse(renamed(STATE, "e")) as object), session: null });
const brief: typeof answered = (url) =>
  url === "/operator/datasets"
    ? reply(200, JSON.stringify({ datasets: [...(JSON.parse(DATASETS) as { datasets: unknown[] }).datasets, JSON.parse(ENDED) as unknown] }))
    : url === "/operator/datasets/e"
      ? reply(200, ENDED)
      : url.startsWith("/operator/datasets/e/withdrawal?")
        ? reply(200, renamed(WITHDRAWAL, "e"))
        : answered(url);

const OUTCOMES: Readonly<Record<string, readonly [() => Response | Promise<Response>, string]>> = {
  pending: [never, "being read."],
  refused: [() => reply(409, WITHDRAWN), "the server refused the read."],
  unreadable: [() => reply(200, "{}"), "the answer cannot be read."],
  unknown: [() => Promise.reject(new TypeError("Failed to fetch")), "no answer to show."],
  tooLarge: [() => reply(200, "{}", { "Content-Length": String(10 * 1024 * 1024) }), "no answer to show."],
};
const READ = "read, and shown below.";

const heading = (page: Rendered): Element | null => page.container.querySelector(".curation h2");
/** The lines that say something of the screens: the shell's and an empty region (`LockedFate.tsx`'s, which
 * stands before its words do) aside. */
const lines = (page: Rendered): Element[] => [...page.container.querySelectorAll('.told, [role="status"]')].filter((line) => line.closest('section[aria-label="token"]') === null && (line.classList.contains("told") || line.childNodes.length > 0));

/** What the line says when each of a place's reads holds what `told` says: the place's own, the session's. */
const line = (title: string, told: string, session?: string): string => bare(`${title}: ${told}${session === undefined ? "" : ` The dataset's session: ${session}`}`);

/** The names that more than one button of a screen has. An entry of a queue or of a draft's changes leads to its descriptor
 * (D481), as every other entry of that descriptor does: those of one name do one thing. */
const repeated = (container: Element): string[] => {
  const names = [...container.querySelectorAll("button")].map((button) => bare(button.textContent)).filter((name) => !/^Open.+inthedraft$/u.test(name));
  return names.filter((name, index) => names.indexOf(name) !== index);
};

describe("the operator screens, told and not seen", () => {
  it("each place names itself in its heading, and the line says what became of its reads, whatever that is", async () => {
    for (const { by, heading: named, title } of Object.values(PLACES)) {
      const page = server();
      page.answer = brief;
      const shown = await opened();
      for (const words of by) {
        await press(shown.container, words);
      }
      const [standing] = lines(shown);
      expect(standing?.getAttribute("role")).toBe("status");
      const session = title === "Curation queue" ? [READ] : [];
      expect(bare(standing?.textContent ?? "")).toBe(line(title, READ, ...session));
      for (const [name, [answer, told]] of Object.entries(OUTCOMES)) {
        page.answer = brief;
        const fresh = await opened();
        for (const words of by.slice(0, -1)) {
          await press(fresh.container, words);
        }
        page.answer = answer;
        // The way in itself is answered so (the list's own first read: asked again).
        await press(fresh.container, by[by.length - 1] ?? AGAIN);
        expect(bare(heading(fresh)?.textContent ?? ""), `${named}: ${name}`).toBe(bare(named));
        const found = lines(fresh);
        expect(found).toHaveLength(1);
        expect(bare(found[0]?.textContent ?? ""), `${named}: ${name}`).toBe(line(title, told, ...session.map(() => told)));
      }
      page.end();
    }
  });

  it("the line is one node at every place, and says each outcome in turn, the deadline's too", async () => {
    const page = server();
    page.answer = brief;
    const shown = await opened();
    const [standing] = lines(shown);
    for (const words of ["Open d", "Queue", AGAIN, "This dataset", "Queue as of release @2", "All datasets"]) {
      await press(shown.container, words);
      expect(lines(shown)).toEqual([standing]);
      expect(standing?.isConnected).toBe(true);
    }
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      page.answer = never;
      await act(async () => {
        buttons(shown.container, AGAIN)[0]?.click();
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(standing?.textContent).toBe("Datasets: being read.");
      await act(async () => {
        await vi.advanceTimersByTimeAsync(DEADLINE_MS);
      });
      expect(standing?.textContent).toBe("Datasets: no answer came in time.");
    } finally {
      vi.useRealTimers();
    }
    page.end();
  });

  it("the focus goes to the new place's heading after each move, and to what is read again, at each press", async () => {
    const page = server();
    page.answer = brief;
    const shown = await opened();
    expect(document.activeElement).toBe(document.body);
    const moves = ["Open d", "All datasets", "Open d", "Queue", "This dataset", "Queue as of release @2", "This dataset", "Queue", "This dataset", "What the draft holds", "Next part of the list", "First part of the list", "Open dataset", "Back to what the draft holds", "All datasets"];
    for (const words of moves) {
      buttons(shown.container, words)[0]?.focus();
      await press(shown.container, words);
      expect(document.activeElement, words).toBe(heading(shown));
      // It takes the focus when it is given it, and is no stop of the tab key's.
      expect(document.activeElement?.getAttribute("tabindex"), words).toBe("-1");
    }
    for (const { by, reads, title } of Object.values(PLACES)) {
      for (const words of by) {
        await press(shown.container, words);
      }
      // Twice in a row: every press asks once for each of the place's reads (a queue's and the state's beside it,
      // D467) and takes the focus to its heading.
      for (const words of [...reads, ...reads]) {
        const sent = page.sent.length;
        buttons(shown.container, words)[0]?.focus();
        await press(shown.container, words);
        expect(page.sent.length - sent, words).toBe(title === "Curation queue" ? 2 : 1);
        expect(document.activeElement, words).toBe(heading(shown));
        expect(document.activeElement?.isConnected).toBe(true);
        expect(document.activeElement?.getAttribute("tabindex")).toBe("-1");
      }
      if (by.length > 0) {
        await press(shown.container, "All datasets");
      }
    }
    page.end();
  });

  it("the place of an accept, reached from a queue of the session this page holds, is named, told and given the focus as the others are, whatever became of its read (D467)", async () => {
    const page = server();
    const given = answers(page);
    given.queue = () => reply(200, JSON.stringify(queueOf(proposalOf(), proposalOf({ id: 42 }), proposalOf({ id: 43 }))));
    const answer = given.preview;
    const shown = await opened();
    await takeOver();
    await press(shown.container, "Open orchard");
    const named = (): void => {
      expect(repeated(shown.container)).toEqual([]);
    };
    // The line of the places, beside the notice of the take-over.
    const toldOf = (): Element[] => [...shown.container.querySelectorAll(".told")];
    const [standing] = toldOf();
    // The one that never comes, last: the page asks for one preview at a time.
    // An answer that is not of what was asked is none to the client, before its shape is looked at.
    const { pending, unreadable, ...others } = OUTCOMES;
    expect([pending, unreadable].includes(undefined)).toBe(false);
    const outcomes = { ok: [answer, READ], ...others, "of another": [() => reply(200, "{}"), "no answer to show."], pending: [never, "being read."] } as const;
    for (const [name, [made, told]] of Object.entries(outcomes)) {
      await press(shown.container, "Queue");
      named();
      given.preview = made;
      const words = [...shown.container.querySelectorAll("button")].find((button) => bare(button.textContent) === bare("Accept proposal 41…"))?.textContent ?? "no button";
      buttons(shown.container, words)[0]?.focus();
      await press(shown.container, words);
      expect(bare(heading(shown)?.textContent ?? ""), name).toBe(bare("Accept proposal 41 of orchard"));
      expect(toldOf(), name).toEqual([standing]);
      expect(bare(standing?.textContent ?? ""), name).toBe(line("What accepting the proposal would change", told));
      expect(document.activeElement, name).toBe(heading(shown));
      named();
      if (name === "ok" || name === "refused") {
        const sent = page.sent.length;
        await press(shown.container, AGAIN);
        expect([page.sent.length - sent, document.activeElement === heading(shown)], name).toEqual([1, true]);
      }
      await press(shown.container, "This dataset");
      expect(document.activeElement, name).toBe(heading(shown));
    }
    page.end();
  });

  it("the place of an edit, reached from a descriptor of the session this page holds, is named, told and given the focus as the others are, whatever became of its read (D481)", async () => {
    const page = server();
    const given = answers(page);
    const answer = given.edits;
    const shown = await opened();
    await takeOver();
    for (const words of ["Open orchard", "What the draft holds", "Open trees"]) {
      await press(shown.container, words);
    }
    const [standing] = shown.container.querySelectorAll(".told");
    const outcomes = { ok: [answer, READ], ...OUTCOMES, unreadable: [() => reply(200, "{}"), "no answer to show."], pending: [never, "being read."] } as const;
    for (const [name, [made, told]] of [...Object.entries(outcomes).filter(([one]) => one !== "pending"), ["pending", outcomes.pending] as const]) {
      expect(repeated(shown.container), name).toEqual([]);
      given.edits = made;
      const words = [...shown.container.querySelectorAll("button")].find((button) => bare(button.textContent) === bare("Confirm /label…"))?.textContent ?? "no button";
      buttons(shown.container, words)[0]?.focus();
      await press(shown.container, words);
      expect(bare(heading(shown)?.textContent ?? ""), name).toBe(bare("Confirm /label of trees in the draft of the dataset orchard"));
      expect([...shown.container.querySelectorAll(".told")], name).toEqual([standing]);
      expect(bare(standing?.textContent ?? ""), name).toBe(line("What the edit would change", told));
      expect(document.activeElement, name).toBe(heading(shown));
      expect(repeated(shown.container), name).toEqual([]);
      if (name === "ok" || name === "refused") {
        const sent = page.sent.length;
        await press(shown.container, AGAIN);
        expect([page.sent.length - sent, document.activeElement === heading(shown)], name).toEqual([1, true]);
      }
      await press(shown.container, "Back to the descriptor");
      expect(document.activeElement, name).toBe(heading(shown));
    }
    page.end();
  });

  it("no two buttons of a screen have one name, whatever stands on it", async () => {
    const digest = (letter: string): string => `sha256:${letter.repeat(64)}`;
    const session = { session: 3, base: digest("a"), draft: digest("b"), opened_by: "operator:Ada Lovelace" };
    const labels = Array.from({ length: 130 }, (_, index) => ({ label: index + 1, manifest: `sha256:${"e".repeat(64)}`, status: "published" }));
    const state = (dataset: string, whole: boolean) => ({ dataset, latest: 130, labels: whole ? labels : labels.slice(128), session: dataset === "d" ? session : null });
    const many = Array.from({ length: 21 }, () => ({}));
    const queue = queueJson({
      fields: many.map(() => ({ descriptor: "t", kind: "table", pointer: "/x", status: "proposed", by: "b", at: "a", value: 1 })),
      undeclared: many.map(() => ({ descriptor: "t", kind: "table", pointer: "/x" })),
      proposals: many.map((_, index) => ({ id: index + 1, descriptor: "t", pointer: "/x", value: 1, remove: false, proposer: "b", at: "a", release: "r", stale: false, accepted_in_draft: false })),
      notes: many.map(() => ({ kind: "gap", message: [{ text: "Rows" }] })),
    });
    const changes = JSON.stringify({ dataset: "d", session: 3, base: digest("a"), draft: digest("b"), state: digest("c"), total: 21, changes: many.map(() => ({ descriptor: "t", pointer: "/x", kind: "table", happened: "added", after: { value: 1 } })), cells: [], statistics: [], report: false, other: false, withdrawn: false, accepted: many.map((_, index) => ({ id: index + 1, descriptor: "t", pointer: "/x" })) });
    // Two tables wider than a step, their columns shown, and the ways on (D480).
    const wide = (table: string): object[] => [{ descriptor: table, kind: "table", label: "T" }, ...Array.from({ length: 101 }, (_, index) => ({ descriptor: `${table}.c${String(index)}`, kind: "column", label: "C" }))];
    const holds = JSON.stringify({ dataset: "d", session: 3, draft: digest("b"), total: 999, descriptors: [...wide("sites"), ...wide("visits"), ...Array.from({ length: 101 }, (_, index) => ({ descriptor: `ep:e${String(index)}`, kind: "endpoint", label: "E" }))], next: "ep:e100" });
    const descriptor = JSON.stringify({ dataset: "d", session: 3, draft: digest("b"), descriptor: "sites", kind: "table", fields: Array.from({ length: 101 }, () => ({ pointer: "/x", held: { value: 1 } })) });
    const withdrawal = renamed(WITHDRAWAL, "e").replace(/"manifest":"sha256:[0-9a-f]{64}"/gu, `"manifest":"sha256:${"e".repeat(64)}"`);
    // The list and the dataset's releases are long at their own place, and as short as the way through them needs at
    // every later one: a screen's names stand against each other alone, and a long list is made anew at each way back.
    let at: string = PLACES.list.title;
    const page = server();
    page.answer = (url) => reply(200, url.includes("/session/changes") ? changes : url.includes("/descriptors?") ? holds : url.includes("/descriptors/") ? descriptor : url.includes("/queue") ? queue : url === "/operator/datasets" ? JSON.stringify({ datasets: Array.from({ length: at === "Datasets" ? 101 : 2 }, (_, index) => state(index === 0 ? "d" : index === 1 ? "e" : `d${String(index)}`, at === "Datasets")) }) : url.includes("/withdrawal?") ? withdrawal : JSON.stringify(state(url.endsWith("/e") ? "e" : "d", at === "Dataset")));
    const shown = await opened();
    const counted: number[] = [];
    for (const { by, title } of Object.values(PLACES)) {
      at = title;
      for (const words of by) {
        await press(shown.container, words.replace("@2", "@129")); // the newest hundred of 130 releases are the first step
      }
      for (const outcome of [null, () => reply(409, WITHDRAWN)]) {
        const before = page.answer;
        if (outcome !== null) {
          page.answer = outcome;
          for (const words of rereads(shown.container)) {
            await press(shown.container, words);
          }
          page.answer = before;
        }
        for (const folded of shown.container.querySelectorAll('button[aria-expanded="false"]')) {
          await press(shown.container, folded.textContent);
        }
        // A button's name is its words: none has a label or a title of its own (one says whether what it shows stands).
        const found = [...shown.container.querySelectorAll("button")];
        expect(found.filter((button) => [...button.attributes].some(({ name }) => name !== "type" && name !== "aria-expanded"))).toEqual([]);
        expect(repeated(shown.container)).toEqual([]);
        counted.push(found.length);
      }
      at = "";
      if (by.length > 0) {
        await press(shown.container, "All datasets");
      }
      await press(shown.container, AGAIN);
    }
    // Forget and the import of a file (D474); the datasets, their releases and more of them; a dataset's releases; a queue's four sections,
    // with a rejection offered at each of the twenty proposals shown (D464); what the draft changes and its
    // accepted proposals, each longer than a step, and what a dataset's session is offered (D465); what the draft holds,
    // its two tables with a step of the columns of each, and one descriptor (D480). Each entry that is of a descriptor leads to
    // it in the open session's draft: sixty of a queue, forty of what the draft changes (D481). And what a withdrawal would
    // change, with its button and its Cancel (D490).
    expect(counted).toEqual([1 + 1 + 100 + 100 + 1 + 1, 2, 1 + 1 + 1 + 3 + 100 + 1 + 1, 3, 1 + 2 + 1 + 4 + 20 + 60, 4, 1 + 2 + 1 + 4 + 20 + 60, 4, 1 + 2 + 2 + 1 + 40, 4, 1 + 2 + 100 + 2 + 200 + 3 + 1 + 1, 4, 1 + 3 + 1 + 1, 5, 1 + 2 + 2 + 1, 4]);
    await settle();
    page.end();
  });
});
