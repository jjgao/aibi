/**
 * An open proposal accepted, on the page (D467; row R87b): where the accept is offered in a queue, what the page
 * says where it is not, what its place shows before its button, and what it says of a preview the server refused,
 * or gave too late. What the confirmation holds is held to the answer by `accept-writes.test.ts`; that it is all
 * rendered, by `sure.test.tsx`; the way there and back, by `curation-flow.test.tsx`.
 *
 * Mutants: an accept offered without the hold, beside a queue or a state of before a write, or while the state is
 * being read; of a proposal the draft holds; the reason given once for each proposal, or where there is none; an
 * accept not offered where the state comes after the queue; an accept prepared again after it was sent; a part of
 * the confirmation left out; a refusal said to be a lack of a place, or the reverse; a preview asked for again by
 * the page itself; the way at the command line left out, or named where reading again helps.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { operator } from "../../src/api/operator";
import { fates } from "../../src/api/writes";
import { Accept, type Beside, NO_ACCEPT, NO_OFFER, REFUSED, WORDS } from "../../src/operator/Accept";
import { Curation } from "../../src/operator/Curation";
import { AGAIN, Fates, TOLD } from "../../src/operator/Fate";
import { Queue } from "../../src/operator/Queue";
import { ACTIONS } from "../../src/operator/Sure";
import { CLI_WAYS, WORDS as WAYS } from "../../src/operator/Ways";
import { bare, HANDLE, holding as holds, press, refusal, reply, said, type Server, server, settle } from "./operator-support";
import { render, type Rendered } from "./render";
import { acceptedJson, answers, type Answers, change, curated, digest, previewOf, proposalOf, queueOf, readState, readThePreview, readTheQueue, SESSION, stateJson, takeOver } from "./session-support";

const names = (container: Element): string[] => [...container.querySelectorAll("button")].map((button) => bare(button.textContent));
const posts = (page: Server): string[] => page.sent.filter(({ method }) => method === "POST").map(({ url }) => url.slice(url.lastIndexOf("/") + 1));
const accepts = (container: Element): string[] => names(container).filter((name) => name.startsWith(bare(WORDS.action)));
const offers = (container: Element): string[] => [...container.querySelectorAll(".offer")].map((one) => one.textContent);
const WAY = bare(`${WAYS.accept} ${CLI_WAYS.accept.join(WAYS.then)}.${WAYS.first} ${String(SESSION.session)}${WAYS.whichever}${WAYS.shown}${WAYS.ends}`);

/** The queue with the state it was read beside. */
async function queued(beside: Beside, onAccept: (id: unknown) => void = () => undefined): Promise<Rendered> {
  return render(<Queue onDescriptor={() => undefined} answer={await readTheQueue()} asOf={false} beside={beside} onAccept={onAccept} />);
}

describe("an accept in the queue", () => {
  it("is offered at each open proposal that the draft does not hold, where this page holds the session at the draft both were read at; else what to do is said once", async () => {
    const page = server();
    const given = answers(page);
    given.queue = () => reply(200, JSON.stringify(queueOf(proposalOf(), proposalOf({ id: 42, accepted_in_draft: true }), proposalOf({ id: 43 }))));
    const cases = async (beside: Beside, wanted: readonly string[], offer: readonly string[]): Promise<void> => {
      const shown = await queued(beside);
      expect([accepts(shown.container), offers(shown.container)]).toEqual([wanted, offer]);
      shown.unmount();
    };
    await cases(await readState(), [], [NO_OFFER["not-held"]]);
    given.state = () => reply(200, stateJson({ session: null }));
    await cases(await readState(), [], [NO_OFFER["no-session"]]);
    await cases(null, [], [NO_OFFER.unread]);
    await cases("pending", [], []);
    given.state = () => reply(200, stateJson());
    const before = await readState();
    const early = await queued(before);
    await takeOver();
    // Both were read before the take-over ended, and say so now; then the queue alone is; then neither.
    expect([accepts(early.container), offers(early.container)]).toEqual([[], [NO_OFFER.behind]]);
    early.unmount();
    await cases(before, [], [NO_OFFER.behind]);
    const old = await readTheQueue();
    await takeOver();
    const late = await render(<Queue onDescriptor={() => undefined} answer={old} asOf={false} beside={await readState()} onAccept={() => undefined} />);
    expect([accepts(late.container), offers(late.container)]).toEqual([[], [NO_OFFER.behind]]);
    late.unmount();
    await cases(await readState(), [bare("Accept proposal 41…"), bare("Accept proposal 43…")], []);
    // The session at another draft than the page's hold, as after a change in another window.
    given.state = () => reply(200, stateJson({ session: { ...SESSION, draft: digest("7") } }));
    await cases(await readState(), [], [NO_OFFER["not-held"]]);
    page.end();
  });

  it("is offered whichever of the queue and the state beside it is answered first, in the queue it stands in", async () => {
    for (const first of ["queue", "state"] as const) {
      const page = server();
      const given = answers(page);
      await takeOver();
      const shown = await render(<Curation />);
      await settle();
      await press(shown.container, "Open orchard");
      await settle();
      const waiting: (() => void)[] = [];
      const slow = first === "queue" ? "state" : "queue";
      const answer = given[slow];
      given[slow] = () =>
        new Promise((resolve) => {
          waiting.push(() => {
            resolve(answer());
          });
        });
      await press(shown.container, "Queue");
      await settle();
      expect([waiting.length, accepts(shown.container), offers(shown.container)], first).toEqual([1, [], []]);
      await act(async () => {
        waiting[0]?.();
        await Promise.resolve();
      });
      await settle();
      expect([accepts(shown.container), offers(shown.container)], first).toEqual([[bare("Accept proposal 41…")], []]);
      shown.unmount();
      page.end();
    }
  });

  it("nothing is said of accepting where no proposal is open", async () => {
    const page = server();
    const given = answers(page);
    given.queue = () => reply(200, JSON.stringify({ ...queueOf(), proposals: [] }));
    const shown = await queued(await readState());
    expect([accepts(shown.container), offers(shown.container)]).toEqual([[], []]);
    shown.unmount();
    page.end();
  });

  it("the button hands on the proposal it stands at, and sends nothing", async () => {
    const page = server();
    const given = answers(page);
    given.queue = () => reply(200, JSON.stringify(queueOf(proposalOf(), proposalOf({ id: 43 }))));
    await takeOver();
    const asked: unknown[] = [];
    const queue = await readTheQueue();
    const shown = await render(<Queue onDescriptor={() => undefined} answer={queue} asOf={false} beside={await readState()} onAccept={(proposal) => asked.push(proposal)} />);
    const sent = page.sent.length;
    const [, second] = [...shown.container.querySelectorAll("button")].filter((button) => button.textContent.startsWith(WORDS.action));
    await press(shown.container, second?.textContent ?? "no button");
    expect([asked.length, asked[0] === queue.proposals[1], page.sent.length]).toEqual([1, true, sent]);
    shown.unmount();
    page.end();
  });
});

/** The screens brought to the place of an accept, by a person's presses. */
async function atAccept(page: Server, over: Partial<Answers> = {}): Promise<{ readonly shown: Rendered; readonly given: Answers }> {
  const given = answers(page, over);
  await takeOver();
  const shown = await render(<Curation />);
  await settle();
  await go(shown);
  return { shown, given };
}

async function go(shown: Rendered): Promise<void> {
  for (const words of ["Open orchard", "Queue", "Accept proposal 41…"]) {
    const [button] = [...shown.container.querySelectorAll("button")].filter((one) => bare(one.textContent) === bare(words));
    await press(shown.container, button?.textContent ?? `no ${words}`);
  }
}

const FULL = previewOf({
  proposal: proposalOf({ evidence: undefined, stale: true }),
  changes: [change({ after: { value: "Fruit trees", entry: curated({ evidence: undefined }) } }), change({ pointer: "/definition", happened: "removed", before: { value: "Old words", entry: curated({ status: "asserted", by: "operator:Bo" }) }, after: undefined })],
  rebuilds: ["tab:trees"],
  statistics: ["tab:plots"],
  report_may_change: true,
  other_may_change: true,
  disclosure: { min_cell_count: { before: 5, after: 5 }, allow_row_ids: { before: true, after: true }, withheld: { on: ["fruits"], off: ["trees"] }, identifiers: { on: [], off: [] }, memberships: { on: [], off: [] }, read_out: { on: [], off: [] }, counting: ["trees.height"] },
  no_longer_accepted: [7],
  accepted_again: [8],
});

describe("the place of an accept", () => {
  it("R87b: an accept shows, from the server's answer for the draft this page holds, the session, the proposal, every change of the draft with the removals first, the tables, what is hidden before and after with what may show more first, the other proposals, what the request names, and what it does and does not do, before its button; and is sent by that press alone", async () => {
    expect.hasAssertions();
    const page = server();
    const { shown, given } = await atAccept(page, { preview: () => reply(200, JSON.stringify(FULL)) });
    expect(page.sent.map(({ url }) => decodeURIComponent(url)).filter((url) => url.includes("/proposals/"))).toEqual([`/operator/datasets/orchard/session/proposals/41?draft=${SESSION.draft}`]);
    const text = said(shown.container);
    let from = 0;
    // Written by hand from D466 and D467, never from the tables the page reads.
    for (const part of [
      "Accept proposal 41 of orchard",
      "Accept proposal 41 of the dataset orchard?",
      "Dataset: orchard",
      "Session: 3",
      `Its draft: ${digest("b")}`,
      "Proposal: 41",
      "agent:helper",
      "2026-12-01T08:00:00Z",
      digest("a"),
      "not made against the latest published release",
      "tab:trees",
      "/label",
      '"Fruit trees"',
      "none given",
      "The accept writes neither the proposal's evidence nor its proposer into the draft.",
      "This takes something out of the draft. What it takes out is listed first.",
      "Field: /definition",
      "What happened: removed",
      'In the draft now: "Old words"',
      "In the draft now, its status: asserted",
      "In the draft now, set by: operator:Bo",
      "Afterwards: nothing there",
      "Field: /label",
      "What happened: its value is changed",
      'In the draft now: "Trees"',
      "In the draft now, set by: importer:aibi",
      'Afterwards: "Fruit trees"',
      "Afterwards, its status: asserted",
      "Afterwards, set by: operator:Ada",
      "Afterwards, its evidence: none given",
      "The cells of these tables are read again from their source. Their values, missing cells and statistics may change:",
      "tab:trees",
      "The statistics of these tables are counted again, and which columns show their values may change:",
      "tab:plots",
      "The import report may change: a note on a column's declared assumption is written, dropped or counted again.",
      "The coverage of a table that an importer reshaped may be checked again, and a digest of what that check reads, which the draft keeps, may change.",
      "What is hidden, before and after",
      "The accept publishes nothing.",
      "These tables are set to be withheld (withhold_under_k) before, and not after. What that hides of them may be shown:",
      "Table: trees",
      "These may be counted otherwise after, so a count, a bin or a category that is hidden before may be shown.",
      "Descriptor: trees.height",
      "These tables are set to be withheld (withhold_under_k) after, and not before. Fewer answers may show or use their rows; this does not hide them from every answer:",
      "Table: fruits",
      "min_cell_count before: 5",
      "min_cell_count after: 5",
      "Row ids before: allowed",
      "Row ids after: allowed",
      "whoever asks for the draft is served by what holds after",
      "Which of them the draft holds changes. A publish marks accepted the ones the draft holds then; one that it does not hold is open again.",
      "Held by the draft now, and no longer afterwards: proposal 7",
      "Not held by the draft now, and held again afterwards: proposal 8",
      `What the proposal proposes, as the request names it: ${digest("d")}`,
      `This change, as the request names it: ${digest("e")}`,
      "This is written into the session's draft, and nowhere else: the published release does not change.",
      "The proposal is marked accepted when the session is published, if the draft still holds it; if the session is discarded, the proposal stays open.",
      "Readers see the draft only if they ask for it (as @draft, or by its hash), from now until the session ends.",
      "Each value written is recorded as asserted, under the name below, at the time the server writes it: the time shown for it above is that of this reading.",
      "The server checks the data, and runs the packs' checks, when this is sent, and may still refuse it. If it refuses, the draft stays as it is.",
      "It is recorded as made by: Ada",
      "Accept this proposal into the draft",
    ]) {
      const at = text.indexOf(bare(part), from);
      expect(at, `${part} after ${String(from)}`).toBeGreaterThanOrEqual(0);
      from = at + bare(part).length;
    }
    expect(posts(page)).toEqual(["take-over"]);
    let release: (response: Response) => void = () => undefined;
    given.change = () => new Promise<Response>((resolve) => (release = resolve));
    await press(shown.container, ACTIONS.accept.send);
    expect(posts(page)).toEqual(["take-over", "change"]);
    expect(names(shown.container)).not.toContain(bare(ACTIONS.accept.send));
    release(reply(200, acceptedJson()));
    await settle();
    expect(shown.container.querySelector(".fate [role='status']")?.textContent).toBe(TOLD.accept.done);
    // The same reading offers no second one, and says that it is of before the first.
    expect(said(shown.container)).toContain(bare(NO_ACCEPT.behind));
    expect(names(shown.container)).not.toContain(bare(ACTIONS.accept.send));
    expect(posts(page)).toEqual(["take-over", "change"]);
    expect(holds(shown.container, HANDLE)).toBe(0);
    page.end();
  });

  it("an accept that changes nothing says so, and that the proposal is then marked only by a publish of something else", async () => {
    const page = server();
    const { shown } = await atAccept(page, { preview: () => reply(200, JSON.stringify(previewOf({ changes: [] }))) });
    const text = said(shown.container);
    for (const part of ["The draft holds this already: no descriptor of it changes.", "The proposal is marked accepted only if the session is published, which needs a draft that differs from its release.", "The cells of no table are read again.", "The statistics of no other table are counted again.", "The import report does not change.", "Nothing else of the draft changes.", "Neither setting changes, and nothing is named beside them that could show what is hidden before.", "The draft holds the ones it holds now, and no other."]) {
      expect(text, part).toContain(bare(part));
    }
    expect(text).not.toContain(bare("recorded as asserted"));
    page.end();
  });

  it("where all of it cannot be shown there is no button, the page says why, and names the way at the command line, there alone", async () => {
    const page = server();
    const { shown } = await atAccept(page, { preview: () => reply(200, JSON.stringify(previewOf({ changes: [{ descriptor: "t", pointer: "/x", happened: "changed", too_large: 7_000_000 }] }))) });
    expect(said(shown.container)).toContain(bare(NO_ACCEPT["not-whole"]) + WAY);
    expect(names(shown.container)).not.toContain(bare(ACTIONS.accept.send));
    shown.unmount();
    page.end();
    const other = server();
    const second = await atAccept(other, { preview: () => reply(200, JSON.stringify(previewOf({ proposal: proposalOf({ accepted_in_draft: true }) }))) });
    expect(said(second.shown.container)).toContain(bare(NO_ACCEPT.accepted));
    expect(said(second.shown.container)).not.toContain(WAY);
    other.end();
  });

  it("a preview refused for want of a place is said to be that, with the server's words, and is asked again by a press alone; another refusal says that the accept is not offered", async () => {
    const page = server();
    const { shown, given } = await atAccept(page, { preview: () => reply(503, refusal("LIMIT_EXCEEDED"), { "Retry-After": "2" }) });
    const previews = (): number => page.sent.filter(({ url }) => url.includes("/proposals/")).length;
    expect([said(shown.container).includes(bare(REFUSED.busy)), said(shown.container).includes(bare(REFUSED.no)), previews()]).toEqual([true, false, 1]);
    expect(shown.container.textContent).toContain("LIMIT_EXCEEDED");
    // The page waits for no time to pass, and asks nothing by itself.
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "Date"] });
    try {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(60_000);
      });
    } finally {
      vi.useRealTimers();
    }
    expect(previews()).toBe(1);
    given.preview = () => reply(200, JSON.stringify(previewOf()));
    await press(shown.container, "Read again");
    expect(previews()).toBe(2);
    expect(names(shown.container)).toContain(bare(ACTIONS.accept.send));
    for (const [status, code] of [
      [409, "CONFLICT"],
      [404, "UNKNOWN_PROPOSAL"],
      [422, "INVALID_VALUE"],
      // Only a 503 says that the one place for a preview is taken.
      [429, "LIMIT_EXCEEDED"],
      [500, "INTERNAL_ERROR"],
    ] as const) {
      given.preview = () => reply(status, refusal(code));
      if (shown.container.textContent.includes("Read again")) {
        await press(shown.container, "Read again");
      } else {
        // The last refusal was for good (D480): the way on is the dataset.
        await press(shown.container, "All datasets");
        await go(shown);
      }
      expect([said(shown.container).includes(bare(REFUSED.busy)), said(shown.container).includes(bare(REFUSED.no)), shown.container.textContent.includes(code)], code).toEqual([false, true, true]);
      expect(names(shown.container)).not.toContain(bare(ACTIONS.accept.send));
    }
    // A preview is a read: whatever it was refused for, the page holds the session as before.
    const { session } = await readState();
    expect(session !== null && fates.held(session)).toBe(true);
    page.end();
  });

  it("Cancel sends nothing and goes to the queue, read again", async () => {
    const page = server();
    const { shown } = await atAccept(page);
    await press(shown.container, "Cancel");
    expect(bare(shown.container.querySelector(".curation h2")?.textContent ?? "")).toBe(bare("Curation queue of orchard"));
    expect(posts(page)).toEqual(["take-over"]);
    expect(document.activeElement).toBe(shown.container.querySelector(".curation h2"));
    page.end();
  });

  it("a session lost while the preview was read, or a write that ended meanwhile, offers no accept", async () => {
    const page = server();
    const given = answers(page);
    await takeOver();
    const preview = await readThePreview();
    const first = await render(<Accept preview={preview} onCancel={() => undefined} />);
    expect(names(first.container)).toContain(bare(ACTIONS.accept.send));
    first.unmount();
    // Taken over again at the same draft: the same hold, but the preview is of before it.
    await takeOver();
    const behind = await render(<Accept preview={preview} onCancel={() => undefined} />);
    expect([said(behind.container), names(behind.container)]).toEqual([bare(NO_ACCEPT.behind), []]);
    behind.unmount();
    const other = await readThePreview();
    given.takeOver = () => reply(500, "{}");
    await takeOver();
    const lost = await render(<Accept preview={other} onCancel={() => undefined} />);
    expect([said(lost.container), names(lost.container)]).toEqual([bare(NO_ACCEPT["not-held"]), []]);
    lost.unmount();
    page.end();
  });

  it("what became of an accept is told at the top, whatever the answer; the page keeps its hold but where nothing is known or the session is another's", async () => {
    const page = server();
    const given = answers(page);
    const cases: readonly (readonly [string, () => Response | Promise<Response>, string, "queue" | "dataset", boolean])[] = [
      ["done", () => reply(200, acceptedJson()), TOLD.accept.done, "queue", true],
      ["another proposal's", () => reply(200, acceptedJson({ accepted: [42] })), TOLD.accept.unknown, "dataset", false],
      ["other edits", () => reply(200, acceptedJson({ edits_content: digest("9") })), TOLD.accept.unknown, "dataset", false],
      ["a refusal of the data", () => reply(422, refusal("INVALID_VALUE")), TOLD.accept.refused, "queue", true],
      ["busy", () => reply(409, refusal("DATASET_BUSY")), TOLD.accept.refused, "queue", true],
      ["another draft", () => reply(409, refusal("CONFLICT")), TOLD.accept.gone, "dataset", false],
      ["no session", () => reply(409, refusal("NO_SESSION")), TOLD.accept.gone, "dataset", false],
      ["no such proposal open", () => reply(404, refusal("UNKNOWN_PROPOSAL")), TOLD.accept.gone, "dataset", true],
      ["lost", () => Promise.reject(new TypeError("lost")), TOLD.accept.unknown, "dataset", false],
      ["a failure", () => reply(500, "{}"), TOLD.accept.unknown, "dataset", false],
    ];
    for (const [name, answer, words, to, kept] of cases) {
      given.state = () => reply(200, stateJson());
      await takeOver();
      given.change = answer;
      const asked: unknown[] = [];
      const top = await render(<Fates onAgain={(what) => asked.push(what)} />);
      const place = await render(<Accept preview={await readThePreview()} onCancel={() => undefined} />);
      await press(place.container, ACTIONS.accept.send);
      const fate = [...top.container.querySelectorAll(".fate")].at(-1);
      expect(fate?.querySelector("[role='status']")?.textContent, name).toBe(words);
      expect(bare(fate?.querySelector("h2")?.textContent ?? ""), name).toBe(bare("Accept of proposal 41 of the dataset orchard"));
      const buttons = [...(fate?.querySelectorAll("button") ?? [])];
      expect(buttons[0]?.textContent, name).toBe(AGAIN[to]);
      act(() => {
        buttons[0]?.click();
      });
      expect(asked, name).toEqual([to]);
      if (name === "done") {
        given.state = () => reply(200, stateJson({ session: { ...SESSION, draft: digest("f") } }));
      }
      const { session } = await readState();
      expect(session !== null && fates.held(session), name).toBe(kept);
      top.unmount();
      place.unmount();
      operator.forget();
    }
    page.end();
  });
});
