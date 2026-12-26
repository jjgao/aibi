/**
 * An answer that shows a session says that it is behind a write, wherever a person has gone (D465, R89): at each
 * place of the operator screens, for a write that goes out before the place is read and ends after its reads have
 * been shown. The dataset is `orchard`; `meadow` stands beside it in the list, with no write of its own.
 *
 * Mutants: a place that shows the session with no word of it (the list; the session beside a queue; a dataset
 * whose session has ended); the word at a dataset that no write was to; the word lost at the write's end, kept
 * once the place is read again, or said after a write that was never made.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { BEHIND } from "../../src/operator/Fate";
import { ACTIONS } from "../../src/operator/Sure";
import { bare, opened, press, queueJson, refusal, reply, rereads, type Server, server, settle } from "./operator-support";
import type { Rendered } from "./render";
import { answers, digest, ENDED, stateJson } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

/** Each place: the presses that lead to it from the draft's changes, and what is behind there, in order: each
 * with the dataset it stands at, where the place shows more than one. */
const PLACES: Readonly<Record<string, { readonly by: readonly string[]; readonly behind: readonly (readonly [keyof typeof BEHIND, string | null])[] }>> = {
  "the draft's changes": { by: [], behind: [["changes", null]] },
  list: { by: ["All datasets"], behind: [["state", "orchard"]] },
  dataset: { by: ["This dataset"], behind: [["state", null]] },
  queue: { by: ["This dataset", "Queue"], behind: [["state", null], ["queue", null]] },
  "queue as of a release": { by: ["This dataset", "Queue as of release @2"], behind: [["state", null], ["queue", null]] },
};

/** How the write ends: whether the server may have changed something by it. */
const ENDS: Readonly<Record<string, readonly [() => Response, boolean]>> = {
  done: [() => reply(200, ENDED), true],
  "not known": [() => reply(500, "{}"), true],
  refused: [() => reply(409, refusal("DATASET_BUSY")), true],
  "not made": [() => reply(403, refusal("CSRF_REQUIRED")), false],
};

/** Press the one button with these words, whatever isolates stand in them. */
async function go(shown: Rendered, words: string): Promise<void> {
  const found = [...shown.container.querySelectorAll("button")].filter((button) => bare(button.textContent) === bare(words));
  expect(found, words).toHaveLength(1);
  await press(shown.container, found[0]?.textContent ?? words);
}

/** What the places say is behind, and at which dataset of a list. */
const behind = (shown: Rendered): (readonly [string, string | null])[] =>
  [...shown.container.querySelectorAll(".curation .behind")].map((one) => [one.textContent, one.closest(".dataset")?.querySelector("h3")?.textContent ?? null]);

/** The page at the draft's changes of a session it holds, whose discard is out; and what lets its answer come. */
async function discarding(page: Server): Promise<{ readonly shown: Rendered; readonly release: (response: Response) => void }> {
  let release: (response: Response) => void = () => undefined;
  answers(page, { discard: () => new Promise((resolve) => (release = resolve)) });
  const inner = page.answer;
  const meadow = JSON.stringify({ dataset: "meadow", latest: 1, labels: [], session: { session: 9, base: digest("a"), draft: digest("b"), opened_by: "operator:Bo" } });
  page.answer = (url) => (url === "/operator/datasets" ? reply(200, `{"datasets":[${stateJson()},${meadow}]}`) : url.includes("/queue") ? reply(200, queueJson({ label: 2 })) : inner(url));
  const shown = await opened();
  for (const words of ["Open orchard", "Take over the session of the dataset orchard…", ACTIONS.take_over.send, "Read the dataset again", "What the draft changes", "Discard the session and its draft of the dataset orchard…"]) {
    await go(shown, words);
  }
  expect(behind(shown)).toEqual([]);
  await go(shown, ACTIONS.discard.send);
  return { shown, release: (response) => { release(response); } };
}

describe("an answer behind a write", () => {
  it.each(Object.keys(ENDS))("is said to be at every place that shows a session, while the write is out and after it, until the place is read again: %s", async (name) => {
    const [answer, changed] = ENDS[name] ?? [() => reply(500, "{}"), true];
    for (const [place, { by, behind: which }] of Object.entries(PLACES)) {
      const page = server();
      const { shown, release } = await discarding(page);
      for (const words of by) {
        await go(shown, words);
      }
      const wanted = which.map(([what, at]) => [BEHIND[what], at]);
      expect(behind(shown), `${place}, while it is out`).toEqual(wanted);
      const real = globalThis.fetch;
      // The page gets no other CSRF token: a write refused for its own is then not made.
      vi.stubGlobal("fetch", (url: string, init?: RequestInit) => (url === "/operator/csrf" ? Promise.resolve(reply(500, "{}")) : real(url, init)));
      await act(async () => {
        release(answer());
        await Promise.resolve();
      });
      await settle();
      vi.stubGlobal("fetch", real);
      expect(behind(shown), `${place}, after its end`).toEqual(changed ? wanted : []);
      for (const words of rereads(shown.container)) {
        await press(shown.container, words);
      }
      expect(behind(shown), `${place}, read again`).toEqual([]);
      page.end();
    }
  });

  it("a session that has ended is said by an answer of before the write too: no open session, and behind", async () => {
    const page = server();
    const { shown, release } = await discarding(page);
    const inner = page.answer;
    page.answer = (url) => (url === "/operator/datasets/orchard" ? reply(200, stateJson({ session: null })) : inner(url));
    await go(shown, "This dataset");
    await act(async () => {
      release(reply(200, ENDED));
      await Promise.resolve();
    });
    await settle();
    expect(shown.container.querySelector(".session")?.textContent).toBe("No open session.");
    expect(behind(shown)).toEqual([[BEHIND.state, null]]);
    page.end();
  });
});
