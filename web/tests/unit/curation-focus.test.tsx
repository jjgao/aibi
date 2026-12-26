/**
 * What a person who does not see the operator screens is told, and where the keyboard's focus goes (D462):
 * each place's heading names it whatever became of its read; no two buttons of a screen have one name; the
 * focus goes to the new place's heading after a move and to the heading of what is read again; and one
 * line, the same node at every place, says what has become of the place's reads.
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
import { bare, brief, buttons, never, opened, press, queueJson, reply, rereads, server, settle, WITHDRAWN } from "./operator-support";
import type { Rendered } from "./render";
import { walksEveryPlace } from "./time";

walksEveryPlace();

const SESSION = "Read the session again";
const AGAIN = "Read again";

/** Each place: the presses that lead to it from the list, its heading, and what the line calls its read. */
const PLACES = {
  list: { by: [], heading: "Datasets", title: "Datasets", reads: [AGAIN] },
  dataset: { by: ["Open d"], heading: "Dataset d", title: "Dataset", reads: [AGAIN] },
  queue: { by: ["Open d", "Queue"], heading: "Curation queue of d", title: "Curation queue", reads: [SESSION, AGAIN] },
  "queue as of a release": { by: ["Open d", "Queue as of release @2"], heading: "Curation queue of d, as of release @2", title: "Curation queue", reads: [SESSION, AGAIN] },
  "what the draft changes": { by: ["Open d", "What the draft changes"], heading: "What the draft changes in session 2 of d", title: "What the draft changes", reads: [AGAIN] },
} as const;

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

describe("the operator screens, told and not seen", () => {
  it("each place names itself in its heading, and the line says what became of its reads, whatever that is", async () => {
    for (const { by, heading: named, title, reads } of Object.values(PLACES)) {
      const page = server();
      page.answer = brief;
      const shown = await opened();
      for (const words of by) {
        await press(shown.container, words);
      }
      const [standing] = lines(shown);
      expect(standing?.getAttribute("role")).toBe("status");
      const session = reads.length === 2 ? [READ] : [];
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
    for (const words of ["Open d", "Queue", SESSION, AGAIN, "This dataset", "Queue as of release @2", "All datasets"]) {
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
    const moves = ["Open d", "All datasets", "Open d", "Queue", "This dataset", "Queue as of release @2", "This dataset", "Queue", "All datasets"];
    for (const words of moves) {
      buttons(shown.container, words)[0]?.focus();
      await press(shown.container, words);
      expect(document.activeElement, words).toBe(heading(shown));
      // It takes the focus when it is given it, and is no stop of the tab key's.
      expect(document.activeElement?.getAttribute("tabindex"), words).toBe("-1");
    }
    for (const { by, reads } of Object.values(PLACES)) {
      for (const words of by) {
        await press(shown.container, words);
      }
      const session = shown.container.querySelector(".beside h3");
      // Each twice in a row, and one after the other: every press asks once and takes the focus there.
      for (const words of [...reads, ...reads].flatMap((one) => [one, one])) {
        const sent = page.sent.length;
        buttons(shown.container, words)[0]?.focus();
        await press(shown.container, words);
        expect(page.sent.length - sent, words).toBe(1);
        expect(document.activeElement, words).toBe(words === SESSION ? shown.container.querySelector(".beside h3") : heading(shown));
        expect(document.activeElement?.isConnected).toBe(true);
        expect(document.activeElement?.getAttribute("tabindex")).toBe("-1");
      }
      expect(session === null).toBe(reads.length === 1);
      if (by.length > 0) {
        await press(shown.container, "All datasets");
      }
    }
    page.end();
  });

  it("no two buttons of a screen have one name, whatever stands on it", async () => {
    const digest = (letter: string): string => `sha256:${letter.repeat(64)}`;
    const session = { session: 3, base: digest("a"), draft: digest("b"), opened_by: "operator:Ada Lovelace" };
    const labels = Array.from({ length: 130 }, (_, index) => ({ label: index + 1, manifest: `sha256:${"e".repeat(64)}`, status: "published" }));
    const state = (dataset: string) => ({ dataset, latest: 130, labels, session: dataset === "d" ? session : null });
    const many = Array.from({ length: 21 }, () => ({}));
    const queue = queueJson({
      fields: many.map(() => ({ descriptor: "t", kind: "table", pointer: "/x", status: "proposed", by: "b", at: "a", value: 1 })),
      undeclared: many.map(() => ({ descriptor: "t", kind: "table", pointer: "/x" })),
      proposals: many.map((_, index) => ({ id: index + 1, descriptor: "t", pointer: "/x", value: 1, remove: false, proposer: "b", at: "a", release: "r", stale: false, accepted_in_draft: false })),
      notes: many.map(() => ({ kind: "gap", message: [{ text: "Rows" }] })),
    });
    const changes = JSON.stringify({ dataset: "d", session: 3, base: digest("a"), draft: digest("b"), state: digest("c"), total: 21, changes: many.map(() => ({ descriptor: "t", pointer: "/x", kind: "table", happened: "added", after: { value: 1 } })), cells: [], statistics: [], report: false, other: false, accepted: many.map((_, index) => ({ id: index + 1, descriptor: "t", pointer: "/x" })) });
    const page = server();
    page.answer = (url) => reply(200, url.includes("/session/changes") ? changes : url.includes("/queue") ? queue : url === "/operator/datasets" ? JSON.stringify({ datasets: Array.from({ length: 101 }, (_, index) => state(index === 0 ? "d" : `d${String(index)}`)) }) : JSON.stringify(state("d")));
    const shown = await opened();
    const counted: number[] = [];
    for (const { by } of Object.values(PLACES)) {
      for (const words of by) {
        await press(shown.container, words);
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
        // A button's name is its words: none has a label or a title of its own.
        const found = [...shown.container.querySelectorAll("button")];
        expect(found.filter((button) => [...button.attributes].some(({ name }) => name !== "type"))).toEqual([]);
        const names = found.map((button) => bare(button.textContent));
        expect(names.filter((name, index) => names.indexOf(name) !== index)).toEqual([]);
        counted.push(names.length);
      }
      if (by.length > 0) {
        await press(shown.container, "All datasets");
      }
      await press(shown.container, AGAIN);
    }
    // Forget; the datasets, their releases and more of them; a dataset's releases; a queue's four sections,
    // with a rejection offered at each of the twenty proposals shown (D464); what the draft changes and its
    // accepted proposals, each longer than a step, and what a dataset's session is offered (D465).
    expect(counted).toEqual([1 + 100 + 100 + 1 + 1, 2, 1 + 1 + 1 + 2 + 100 + 1 + 1, 3, 1 + 2 + 2 + 4 + 20, 5, 1 + 2 + 2 + 4 + 20, 5, 1 + 2 + 2 + 1, 4]);
    await settle();
    page.end();
  });
});
