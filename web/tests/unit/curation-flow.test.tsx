/**
 * Where the person goes in the operator screens, and what is asked on the way (D462): every place reached
 * through the page's own client and seam, each request by its URL, in order and once; what each of a
 * queue's two reads shows alone; and that an earlier read's answer never reaches a later place.
 *
 * Mutants: a queue opened without its state, or the state read twice; the latest queue for a chosen
 * release, or another release's; a re-read that asks both; a place kept by its component when it
 * changes (an earlier answer shown for the next); one read's failure hiding the other's answer; the queue
 * as of a release read from the list's node; the deadline read as an answer; the shell keeping the screens
 * mounted through a lock (a read answered just before it settles as read just after it).
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { operator } from "../../src/api/operator";
import { readDatasets } from "../../src/api/reads";
import { DEADLINE_MS } from "../../src/catalogue/load";
import { WORDS as HELD } from "../../src/operator/Descriptors";
import { bare, brief, buttons, DATASETS, holding, never, opened, press, refusal, reply, server, settle, STATE, TOKEN, WITHDRAWN } from "./operator-support";
import { acceptedJson, answers, digest, previewOf, proposalOf, queueOf, stateJson } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

const LIST = "/operator/datasets";
const DATASET = "/operator/datasets/d";
const QUEUE = "/operator/datasets/d/queue";
const AT = "/operator/datasets/d/queue?release=2";
/** What the draft changes, asked for with the draft the state's session names. */
const DRAFT = `draft=${encodeURIComponent((JSON.parse(STATE) as { session: { draft: string } }).session.draft)}`;
const CHANGES = `/operator/datasets/d/session/changes?${DRAFT}`;
/** What the draft holds, and one descriptor of it (D480). */
const HOLDS = "/operator/datasets/d/session/descriptors";
const BESIDE = bare("The dataset's session Read separately from this queue; it may have changed in between:");
const SESSION = bare("opened by operator:Ada Lovelace");
const SHOWN = bare("Its values are this release's, not an open draft's.");
const PENDING = "Reading…";

const count = (text: string, part: string): number => text.split(part).length - 1;

describe("where the person goes", () => {
  it("asks for each place's reads once, by its URL, and offers each place's ways on", async () => {
    const page = server();
    const shown = await opened();
    const asked = (): string[] => page.sent.splice(0).map(({ url, method }) => `${method} ${url}`);
    const ways = (): string[] => [...shown.container.querySelectorAll(".curation button")].map((button) => button.textContent);
    const at = (): string => shown.container.querySelector("h2")?.textContent ?? "";
    expect([at(), asked(), ways()]).toEqual(["Datasets", [`GET ${LIST}`], ["Import a file as a new dataset…", "Open d", "Read again"]]);
    await press(shown.container, "Read again");
    expect([at(), asked()]).toEqual(["Datasets", [`GET ${LIST}`]]);
    await press(shown.container, "Open d");
    expect([at(), asked(), ways()]).toEqual(["Dataset d", [`GET ${DATASET}`], ["All datasets", "Queue", "What the draft changes", "What the draft holds", "Take over the session of the dataset d…", "Queue as of release @2", "Read again"]]);
    await press(shown.container, "Read again");
    expect(asked()).toEqual([`GET ${DATASET}`]);
    await press(shown.container, "Queue");
    expect([at(), asked().sort()]).toEqual(["Curation queue of d", [`GET ${DATASET}`, `GET ${QUEUE}`]]);
    expect(ways().filter((words) => !/^Show|^Open .+ in the draft$/u.test(words))).toEqual(["All datasets", "This dataset", "Reject proposal 2…", "Read again"]);
    expect(bare(shown.words())).not.toContain(bare("This queue is as of a release you chose."));
    // One press asks for both again (D467).
    await press(shown.container, "Read again");
    expect(asked().sort()).toEqual([`GET ${DATASET}`, `GET ${QUEUE}`]);
    await press(shown.container, "This dataset");
    expect([at(), asked()]).toEqual(["Dataset d", [`GET ${DATASET}`]]);
    await press(shown.container, "Queue as of release @2");
    expect([at(), asked().sort()]).toEqual(["Curation queue of d, as of release @2", [`GET ${DATASET}`, `GET ${AT}`]]);
    expect(bare(shown.words())).toContain(bare("This queue is as of a release you chose."));
    await press(shown.container, "Read again");
    expect(asked().sort()).toEqual([`GET ${DATASET}`, `GET ${AT}`]);
    await press(shown.container, "This dataset");
    expect([at(), asked()]).toEqual(["Dataset d", [`GET ${DATASET}`]]);
    await press(shown.container, "What the draft changes");
    expect([at(), asked(), ways()]).toEqual(["What the draft changes in session 2 of d", [`GET ${CHANGES}`], ["All datasets", "This dataset", "Open sites in the draft", "Read again"]]);
    await press(shown.container, "Read again");
    expect(asked()).toEqual([`GET ${CHANGES}`]);
    // What it holds, a part at a time, and one descriptor, from which the way back leads to that part (D480).
    await press(shown.container, "This dataset");
    asked();
    await press(shown.container, "What the draft holds");
    expect([at(), asked(), ways()]).toEqual(["What the draft holds in session 2 of d", [`GET ${HOLDS}?${DRAFT}`], ["All datasets", "This dataset", "Open dataset", "Next part of the list", "Read again"]]);
    expect(shown.words()).toContain(HELD.begins);
    await press(shown.container, "Next part of the list");
    expect([at(), asked(), ways()]).toEqual(["What the draft holds in session 2 of d", [`GET ${HOLDS}?${DRAFT}&after=dataset`], ["All datasets", "This dataset", "First part of the list", "Open sites", "Next part of the list, with any more columns of sites", "Read again"]]);
    expect(shown.words()).toContain(HELD.middle);
    await press(shown.container, "Read again");
    expect(asked()).toEqual([`GET ${HOLDS}?${DRAFT}&after=dataset`]);
    await press(shown.container, "Open sites");
    expect([at(), asked(), ways()]).toEqual(["Descriptor sites in the draft of d", [`GET ${HOLDS}/sites?${DRAFT}`], ["All datasets", "This dataset", "Back to what the draft holds", "Read again"]]);
    await press(shown.container, "Read again");
    expect(asked()).toEqual([`GET ${HOLDS}/sites?${DRAFT}`]);
    await press(shown.container, "Back to what the draft holds");
    expect([at(), asked()]).toEqual(["What the draft holds in session 2 of d", [`GET ${HOLDS}?${DRAFT}&after=dataset`]]);
    await press(shown.container, "First part of the list");
    expect([at(), asked()]).toEqual(["What the draft holds in session 2 of d", [`GET ${HOLDS}?${DRAFT}`]]);
    await press(shown.container, "All datasets");
    expect([at(), asked()]).toEqual(["Datasets", [`GET ${LIST}`]]);
    page.end();
  });

  it("an entry of a queue, a proposal of it and a change of the draft each lead to their descriptor in the open session's draft, and back to where the person came from, read anew (D481)", async () => {
    const page = server();
    page.answer = brief;
    const shown = await opened();
    const asked = (): string[] => page.sent.splice(0).map(({ url, method }) => `${method} ${url}`);
    const at = (): string => shown.container.querySelector("h2")?.textContent ?? "";
    const own = (words: string): HTMLButtonElement[] => [...shown.container.querySelectorAll<HTMLButtonElement>(`${words} button`)].filter((button) => button.textContent.endsWith("in the draft"));
    await press(shown.container, "Open d");
    for (const [way, back, heading, reads, entries] of [
      ["Queue", "Back to the queue", "Curation queue of d", [`GET ${DATASET}`, `GET ${QUEUE}`], ['[aria-label="fields not confirmed"]', '[aria-label="open proposals"]']],
      // The queue as of a release goes back to that release's.
      ["Queue as of release @2", "Back to the queue", "Curation queue of d, as of release @2", [`GET ${DATASET}`, `GET ${AT}`], ['[aria-label="open proposals"]']],
      ["What the draft changes", "Back to what the draft changes", "What the draft changes in session 2 of d", [`GET ${CHANGES}`], [".change"]],
    ] as const) {
      await press(shown.container, way);
      asked();
      // What nobody declared is no descriptor at all here, so that there is nothing to lead to.
      expect([...shown.container.querySelectorAll(".undeclared")].length, way).toBe(way === "What the draft changes" ? 0 : 1);
      expect(own(".undeclared"), way).toEqual([]);
      for (const entry of entries) {
        const [button] = own(entry);
        const id = /^Open (.+) in the draft$/u.exec(button?.textContent ?? "")?.[1] ?? "none";
        act(() => {
          button?.click();
        });
        await settle();
        expect([at(), asked()], `${way}, ${entry}`).toEqual([`Descriptor ${id} in the draft of d`, [`GET ${HOLDS}/${encodeURIComponent(id)}?${DRAFT}`]]);
        await press(shown.container, back);
        expect([at(), asked().sort()], `${way}, ${entry}`).toEqual([heading, reads]);
      }
      await press(shown.container, "This dataset");
    }
    page.end();
  });

  it("a descriptor that the draft does not hold is said to be that, with every way that it can come to be, beside the server's own refusal; another refusal says nothing of it (D481)", async () => {
    const gone = "The draft holds no such descriptor. It may have been removed in this session, be only in the release, or be in neither: a proposal of a new descriptor adds it only once it is accepted.";
    for (const [status, code, wanted] of [
      [404, "NOT_FOUND", true],
      [409, "CONFLICT", false],
    ] as const) {
      const page = server();
      page.answer = (url) => (url.startsWith(`${HOLDS}/`) ? reply(status, refusal(code)) : brief(url));
      const shown = await opened();
      await press(shown.container, "Open d");
      await press(shown.container, "Queue");
      const lead = [...shown.container.querySelectorAll("button")].find((button) => button.textContent.endsWith("in the draft"));
      act(() => {
        lead?.click();
      });
      await settle();
      expect([shown.container.textContent.includes(gone), shown.container.textContent.includes(code)]).toEqual([wanted, true]);
      page.end();
    }
  });

  it("a queue leads to no draft where no session is open, or where it is not known that one is", async () => {
    for (const state of [() => reply(200, STATE.replace(/"session":\{[^}]*\}/u, '"session":null')), never, () => reply(200, "{}")]) {
      const page = server();
      page.answer = brief;
      const shown = await opened();
      await press(shown.container, "Open d");
      page.answer = (url) => (url === DATASET ? state() : brief(url));
      await press(shown.container, "Queue");
      expect(shown.words()).toContain("Reject proposal");
      expect(shown.words()).not.toContain("in the draft");
      page.end();
    }
  });

  it("shows each of a queue's two reads where it stands, whatever became of the other", async () => {
    const outcomes = {
      read: brief,
      pending: never,
      refused: () => reply(409, WITHDRAWN),
      unreadable: () => reply(200, "{}"),
      unknown: () => Promise.reject(new TypeError("Failed to fetch")),
    } as const;
    const WORDS = {
      read: "",
      pending: PENDING,
      refused: bare("The request was refused."),
      unreadable: bare("this page cannot read the answer"),
      unknown: bare("Nothing is known of this read: no answer came from the server."),
    } as const;
    const names = Object.keys(outcomes) as (keyof typeof outcomes)[];
    for (const state of names) {
      for (const queue of names) {
        const page = server();
        page.answer = brief;
        const shown = await opened();
        await press(shown.container, "Open d");
        page.answer = (url) => outcomes[url === DATASET ? state : queue](url);
        await press(shown.container, "Queue");
        const beside = bare(shown.container.querySelector(".beside")?.textContent ?? "");
        const whole = bare(shown.container.querySelector(".curation")?.textContent ?? "");
        const rest = whole.replace(beside, "");
        const at = `the state ${state}, the queue ${queue}`;
        expect(beside.startsWith(BESIDE), at).toBe(true);
        expect([beside.includes(SESSION), beside.includes(SHOWN), beside.includes(WORDS[state])], at).toEqual([state === "read", false, true]);
        expect([rest.includes(SHOWN), rest.includes(SESSION), rest.includes(WORDS[queue])], at).toEqual([queue === "read", false, true]);
        page.end();
      }
    }
  });

  it("an answer of an earlier place never reaches a later one, nor an earlier read a later one of the same place", async () => {
    const page = server();
    page.answer = brief;
    const shown = await opened();
    // The dataset's first read waits; the person leaves for the list, comes back, and a new read answers.
    const waiting: ((response: Response) => void)[] = [];
    page.answer = () => new Promise((resolve) => waiting.push(resolve));
    await press(shown.container, "Open d");
    expect(waiting).toHaveLength(1);
    page.answer = brief;
    await press(shown.container, "All datasets");
    await act(async () => {
      waiting[0]?.(reply(200, STATE.replace("Ada Lovelace", "Late Answer")));
      await Promise.resolve();
    });
    await settle();
    expect(shown.words()).not.toContain("Late Answer");
    expect(shown.container.querySelector("h2")?.textContent).toBe("Datasets");
    // The same place, opened again while its earlier read still waits.
    page.answer = () => new Promise((resolve) => waiting.push(resolve));
    await press(shown.container, "Open d");
    page.answer = brief;
    await press(shown.container, "All datasets");
    await press(shown.container, "Open d");
    expect(shown.words()).toContain("Ada Lovelace");
    await act(async () => {
      waiting[1]?.(reply(200, STATE.replace("Ada Lovelace", "Late Answer")));
      await Promise.resolve();
    });
    await settle();
    expect(waiting).toHaveLength(2);
    expect(shown.words()).toContain("Ada Lovelace");
    expect(shown.words()).not.toContain("Late Answer");
    page.end();
  });

  it("a lock at any point between an answer's arrival and its render leaves nothing of the answer, in the page or in its state", async () => {
    // The client may still settle a read as read for a few microtasks after a lock, when its answer
    // came just before: the screens are what drops it, by being unmounted. So the lock is made after
    // each number of microtasks, from the answer's arrival to well past its settling.
    const LATE = "Late Answer";
    expect(DATASETS).toContain("Ada Lovelace");
    const late = (): Response => reply(200, DATASETS.replaceAll("Ada Lovelace", LATE));
    let settledReadAfterTheLock = 0;
    let settledReadBefore = 0;
    for (let turns = 0; turns <= 80; turns += 1) {
      const page = server();
      const waiting: ((response: Response) => void)[] = [];
      page.answer = () => new Promise((resolve) => waiting.push(resolve));
      const shown = await opened();
      let locked = false;
      // The control: the same read beside the screens' own, answered with it.
      const beside = readDatasets().then(({ kind }) => {
        if (kind === "ok") {
          settledReadAfterTheLock += locked ? 1 : 0;
          settledReadBefore += locked ? 0 : 1;
        }
      });
      await settle(1);
      expect(waiting).toHaveLength(2);
      await act(async () => {
        waiting.forEach((resolve) => {
          resolve(late());
        });
        for (let turn = 0; turn < turns; turn += 1) {
          await Promise.resolve();
        }
        operator.forget();
        locked = true;
      });
      await beside;
      await settle(1);
      expect(shown.words(), `${String(turns)} microtasks`).toContain("The token is forgotten.");
      expect(shown.container.querySelectorAll(".curation"), `${String(turns)} microtasks`).toHaveLength(0);
      expect(holding(shown.container, LATE), `${String(turns)} microtasks`).toBe(0);
      // Unlocked again, the screens ask again and show nothing until they are answered.
      await act(async () => {
        await operator.unlock(TOKEN, "Ada");
      });
      await settle(1);
      expect(shown.words(), `${String(turns)} microtasks`).toContain(PENDING);
      expect(holding(shown.container, LATE), `${String(turns)} microtasks`).toBe(0);
      page.end();
    }
    expect(settledReadAfterTheLock, "the sweep reaches a read that settles as read after the lock").toBeGreaterThan(0);
    expect(settledReadBefore, "the sweep reaches past the read's settling").toBeGreaterThan(0);
  });

  it("keeps a place's paging to its mount: a re-read starts from the first step", async () => {
    const page = server();
    const many = JSON.stringify({ dataset: "d", latest: 1, labels: Array.from({ length: 150 }, (_, index) => ({ label: index + 1, manifest: `sha256:${"e".repeat(64)}`, status: "withdrawn" })), session: null });
    page.answer = (url) => (url === DATASET ? reply(200, many) : brief(url));
    const shown = await opened();
    await press(shown.container, "Open d");
    await press(shown.container, "Show 100 more releases of d");
    expect(shown.container.querySelectorAll(".release")).toHaveLength(150);
    await press(shown.container, "Read again");
    expect(shown.container.querySelectorAll(".release")).toHaveLength(100);
    page.end();
  });

  it("a queue whose two reads both stall says so after the deadline, a third read waits for them, and a forget frees both places", async () => {
    const page = server();
    page.answer = brief;
    const shown = await opened();
    await press(shown.container, "Open d");
    page.answer = never;
    page.sent.splice(0);
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    try {
      await act(async () => {
        buttons(shown.container, "Queue")[0]?.click();
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(count(shown.words(), PENDING)).toBe(2);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(DEADLINE_MS - 1);
      });
      expect(count(shown.words(), PENDING)).toBe(2);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1);
      });
      expect(count(shown.words(), "No answer came within 45 seconds. Nothing is known of this read.")).toBe(2);
      expect(page.sent).toHaveLength(2);
      // Both places of the tab's queue are taken: no other read is sent.
      await act(async () => {
        buttons(shown.container, "Read again")[0]?.click();
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(page.sent).toHaveLength(2);
      expect(count(shown.words(), PENDING)).toBe(2);
    } finally {
      vi.useRealTimers();
    }
    await press(shown.container, "Forget the token");
    expect(shown.words()).toContain("The token is forgotten.");
    // Unlocked again, two reads at a time are sent and answered: neither place is still taken.
    page.answer = brief;
    page.sent.splice(0);
    const again = await opened();
    await press(again.container, "Open d");
    await press(again.container, "Queue");
    expect(page.sent.map(({ url }) => url).filter((url) => url === QUEUE)).toHaveLength(1);
    expect(bare(again.words())).toContain(SHOWN);
    expect(bare(again.words())).toContain(SESSION);
    page.end();
  });

  it("from no session to two proposals accepted: each press, what it asks, and that a place asked for shows its confirmation at once, one press from sending it (D467)", async () => {
    const page = server();
    const sent = (): string[] => page.sent.splice(0).map(({ url, method }) => `${method} ${decodeURIComponent(url).replace("/operator/datasets/orchard", "")}`);
    const shown = await opened();
    const given = answers(page);
    given.queue = () => reply(200, JSON.stringify(queueOf(proposalOf(), proposalOf({ id: 42 }))));
    given.state = () => reply(200, stateJson({ session: null }));
    const go = async (words: string): Promise<string[]> => {
      const [button] = [...shown.container.querySelectorAll("button")].filter((one) => bare(one.textContent) === bare(words));
      await press(shown.container, button?.textContent ?? `no ${words}`);
      return sent();
    };
    await go("Read again");
    expect(await go("Open orchard")).toEqual(["GET "]);
    expect(await go("Open a curation session on the dataset orchard…")).toEqual([]);
    expect(await go("Open the session")).toEqual(["POST /session/open"]);
    let draft = digest("a");
    given.state = () => reply(200, stateJson({ session: { session: 4, base: digest("a"), draft, opened_by: "operator:Ada" } }));
    expect(await go("Read the dataset again")).toEqual(["GET "]);
    expect(bare(shown.words())).toContain(bare("This page holds this session."));
    expect(bare(shown.words())).toContain(bare("To accept a proposal into its draft, go to the queue of the latest release."));
    expect((await go("Queue")).sort()).toEqual(["GET ", "GET /queue"]);
    for (const [id, next] of [
      [41, digest("f")],
      [42, digest("7")],
    ] as const) {
      const at = draft;
      given.preview = () => reply(200, JSON.stringify(previewOf({ session: 4, draft: at, proposal: proposalOf({ id }) })));
      given.change = () => reply(200, acceptedJson({ draft: next, accepted: [id] }));
      expect(await go(`Accept proposal ${String(id)}…`)).toEqual([`GET /session/proposals/${String(id)}?draft=${at}`]);
      expect(shown.container.querySelector(".curation h2")?.textContent.replace(/\s+/gu, " ")).toContain("Accept proposal");
      expect(document.activeElement).toBe(shown.container.querySelector(".curation h2"));
      expect(await go("Accept this proposal into the draft")).toEqual(["POST /session/change"]);
      draft = next;
      expect((await go("Read the queue again")).sort()).toEqual(["GET ", "GET /queue"]);
    }
    page.end();
  });

  it("a dataset with releases all withdrawn is listed and opened, and has no queue to ask for", async () => {
    const page = server();
    const gone = JSON.stringify({ dataset: "gone", latest: null, labels: [{ label: 1, manifest: `sha256:${"f".repeat(64)}`, status: "withdrawn" }], session: null });
    page.answer = (url) => reply(200, url === LIST ? `{"datasets":[${gone}]}` : gone);
    const shown = await opened();
    expect(bare(shown.words())).toContain(bare("gone No published release. Open gone No open session. @1 withdrawn"));
    await press(shown.container, "Open gone");
    expect(page.sent.map(({ url }) => url)).toEqual([LIST, "/operator/datasets/gone"]);
    expect(bare(shown.words())).toContain(bare("Without one there is no curation queue."));
    expect(buttons(shown.container, "Queue")).toHaveLength(0);
    expect([...shown.container.querySelectorAll(".curation button")].map((button) => button.textContent)).toEqual(["All datasets", "Read again"]);
    page.end();
  });
});
