/**
 * The publish of a draft on the page (D479; row R102): what is offered under a listing of what the draft changes, what the
 * confirmation shows before its button, where the focus goes, what the page says where it offers none, with the way at the
 * command line, and what its notice says of each way one can end. What a confirmation holds is held to the listing by
 * `publish-writes.test.ts`, its words of what is hidden by `accept-disclosure.test.tsx`.
 *
 * Mutants: a publish offered without the hold, beside changes of before a write, with more pages, for a draft that is its
 * base or a withdrawn release; the label it will have promised; who is served, the proposers or that it cannot be undone
 * left unsaid; a withdrawal said to take back what was read; a way without the dataset, or beside a reason it does not
 * help; a button that sends what no confirmation showed; one press that sends two; an unknown publish said to be made or
 * not made; its manifest left out; a take-over said to stop one that is running; the notice of a refusal that sends a
 * person back to a draft another one holds.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { operator } from "../../src/api/operator";
import { SLOW_MS } from "../../src/api/writes";
import { AGAIN, BEHIND, Fates, TITLES, TOLD, WORDS as FATE } from "../../src/operator/Fate";
import { NO_PUBLISH, Publish } from "../../src/operator/Publish";
import { NO_DISCARD } from "../../src/operator/Session";
import { ACTIONS, SAID } from "../../src/operator/Sure";
import { CLI_WAYS, WORDS as WAYS } from "../../src/operator/Ways";
import { bare, HANDLE, holding as holds, press, refusal, reply, said, type Server, server, settle } from "./operator-support";
import { render } from "./render";
import { answers, change, digest, holding, type Listing, listingOf, publishedJson, readListing, readState, SESSION, stateJson, takeOver } from "./session-support";

const PUBLISH = bare("Publish the draft of the dataset orchard…");
const SAYS = TOLD.publish;
const names = (container: Element): string[] => [...container.querySelectorAll("button")].map((button) => bare(button.textContent));
const posts = (page: Server): string[] => page.sent.filter(({ method }) => method === "POST").map(({ url }) => url.slice(url.lastIndexOf("/") + 1));
/** The way at the command line, each command given the dataset. */
const WAY = bare(`${WAYS.publish} ${CLI_WAYS.publish.map((command) => `${command} orchard`).join(WAYS.then)}.${WAYS.first} ${String(SESSION.session)}${WAYS.whichever}${WAYS.printedHidden}${WAYS.ends}`);

async function open(container: Element, words = PUBLISH): Promise<void> {
  const found = [...container.querySelectorAll("button")].filter((button) => bare(button.textContent) === words);
  await press(container, found[0]?.textContent ?? `no ${words}`);
}

describe("a publish on the page", () => {
  it("R102: offered to the holder alone; it shows what is hidden before and after, every change, what else is stored otherwise, the proposals, the state, and that it publishes the next label at once, to whom, and cannot be undone; one press sends one", async () => {
    expect.hasAssertions();
    const page = server();
    const given = answers(page);
    given.listing = () =>
      reply(200, JSON.stringify(listingOf({ changes: [change(), change({ pointer: "/key", happened: "added", before: undefined, after: { value: ["id"] } })], statistics: ["tab:trees"], accepted: [{ id: 41, descriptor: "tab:trees", pointer: "/label" }] })));
    const early = await render(<Publish listing={await readListing(await readState())} />);
    expect([said(early.container), names(early.container)]).toEqual([bare(NO_PUBLISH["not-held"]), []]);
    early.unmount();

    const { listing } = await holding();
    const shown = await render(<Publish listing={listing} />);
    expect(names(shown.container)).toEqual([PUBLISH]);
    await open(shown.container);
    expect(posts(page)).toEqual(["take-over"]);
    expect(document.activeElement).toBe(shown.container.querySelector("legend h3"));
    const all = said(shown.container);
    for (const part of [
      "Publish the draft of the dataset orchard?",
      "Session: 3",
      `Opened from the release: ${digest("a")}`,
      `Its draft: ${digest("b")}`,
      SAID["publish-sides"],
      SAID["hides-same"],
      'In the release: "Trees"',
      'In the draft: "Fruit trees"',
      "Field: /key",
      "Tables whose statistics differ: tab:trees",
      "Proposal: 41",
      digest("c"),
      SAID.publishes,
      SAID["marks-accepted"],
      SAID["others-stale"],
      SAID["proposers-run"],
      SAID["not-undone"],
      SAID["publish-may-refuse"],
      "It is recorded as made by: Ada",
    ]) {
      expect(all, part).toContain(bare(part));
    }
    // What is hidden stands before the changes: a setting among a thousand changes is read by nobody.
    expect(all.indexOf(bare(SAID["publish-sides"]))).toBeLessThan(all.indexOf(bare("Field: /label")));
    // The label is the server's to give: none is promised.
    expect(SAID.publishes).toContain("the next label, which the server gives");
    expect(all).not.toMatch(/@\d/u);
    // It is said once what a withdrawal does not take back, and where one is made.
    expect(SAID["not-undone"]).toMatch(/^This cannot be undone\./u);
    expect(SAID["not-undone"]).toContain("aibi withdraw");
    expect(SAID["not-undone"].match(/What was read before a withdrawal stays read\./gu)).toHaveLength(1);

    await press(shown.container, ACTIONS.publish.send);
    expect(posts(page)).toEqual(["take-over", "publish"]);
    // Sent: this reading offers neither again.
    expect(names(shown.container)).toEqual([]);
    expect(holds(document.documentElement, HANDLE)).toBe(0);
    shown.unmount();
    page.end();
  });

  it("Cancel sends nothing and gives the focus back; a second press beside the first sends nothing", async () => {
    const page = server();
    const given = answers(page);
    let release: (response: Response) => void = () => undefined;
    given.publish = () => new Promise((resolve) => (release = resolve));
    const { listing } = await holding();
    const [one, two] = [await render(<Publish listing={listing} />), await render(<Publish listing={listing} />)];
    await open(one.container);
    await press(one.container, "Cancel");
    expect([bare(document.activeElement?.textContent ?? ""), posts(page)]).toEqual([PUBLISH, ["take-over"]]);
    await open(one.container);
    await open(two.container);
    await press(one.container, ACTIONS.publish.send);
    await press(two.container, ACTIONS.publish.send);
    expect(posts(page)).toEqual(["take-over", "publish"]);
    release(reply(200, publishedJson()));
    await settle();
    expect(posts(page)).toEqual(["take-over", "publish"]);
    one.unmount();
    two.unmount();
    page.end();
  });

  it("says why it offers none, each reason a person can meet, and the way at the command line, with the dataset, where that can do it alone", async () => {
    const page = server();
    const given = answers(page);
    const shownOf = async (listing: Listing): Promise<string> => {
      const one = await render(<Publish listing={listing} />);
      expect(names(one.container)).toEqual([]);
      const words = said(one.container);
      one.unmount();
      return words;
    };
    const { state, listing } = await holding();
    for (const [over, why, way] of [
      [{ next: { state: digest("c"), start: 1 } }, "more", true],
      [{ changes: [{ descriptor: "t", pointer: "/x", happened: "changed", too_large: 7_000_000 }] }, "not-whole", true],
      [{ total: 2 }, "not-whole", true],
      [{ withdrawn: true }, "withdrawn", false],
      [{ changes: [] }, "no-change", false],
      [{ draft: digest("e") }, "not-held", false],
      [{ session: 4 }, "not-held", false],
    ] as const) {
      // Another draft, or another session, is the one that is open now.
      given.state = () => reply(200, why === "not-held" ? stateJson({ session: { ...SESSION, ...over } }) : stateJson());
      given.listing = () => reply(200, JSON.stringify(listingOf(over)));
      expect(await shownOf(await readListing(await readState())), why).toBe(bare(NO_PUBLISH[why]) + (way ? WAY : ""));
    }
    // Over the bound of a confirmation, which is known once it is prepared: the button stands.
    given.listing = () => reply(200, JSON.stringify(listingOf({ cells: Array.from({ length: 3 }, () => "c".repeat(60_000)) })));
    const over = await render(<Publish listing={await readListing(state)} />);
    await open(over.container);
    expect([over.container.querySelector('[role="alert"]')?.textContent, said(over.container).includes(WAY), names(over.container)]).toEqual([NO_PUBLISH["not-whole"], true, [PUBLISH]]);
    over.unmount();
    // A copy of the listing, and a lock, are found at the press too.
    const copied = await render(<Publish listing={{ ...listing }} />);
    expect(said(copied.container)).toBe(bare(NO_PUBLISH["not-held"]));
    copied.unmount();
    await act(takeOver);
    expect(await shownOf(listing)).toBe(bare(NO_PUBLISH.behind));
    page.end();
  });
});

describe("two lines beside one another", () => {
  it("no reason that a publish is not offered is one that a discard is not, so that each says which it is of", () => {
    const discards: readonly string[] = Object.values(NO_DISCARD);
    expect(Object.values(NO_PUBLISH).filter((text) => discards.includes(text))).toEqual([]);
    for (const why of ["spent", "locked", "node", "behind"] as const) {
      expect([NO_PUBLISH[why].startsWith("The publish is not offered: "), NO_DISCARD[why].startsWith("The discard is not offered: ")], why).toEqual([true, true]);
    }
  });

  it("the changes behind a write are said to be of a draft that may have been published by it, or discarded", () => {
    expect(BEHIND.changes).toBe("These changes were asked for before the last write sent from this page to this dataset ended: the draft can have changed since, or have been published or discarded. Read the dataset again before you go on with the session.");
  });
});

describe("what became of a publish", () => {
  const cases: readonly (readonly [name: string, answer: () => Response | Promise<Response>, told: keyof typeof SAYS, manifest: boolean])[] = [
    ["done", () => reply(200, publishedJson()), "done", true],
    ["nothing to publish", () => reply(409, refusal("NO_CHANGE")), "refused", false],
    ["a pack's refusal", () => reply(422, refusal("onco.MAPPING")), "refused", false],
    ["the draft, the state or the latest release moved", () => reply(409, refusal("CONFLICT")), "gone", false],
    ["no session is open", () => reply(409, refusal("NO_SESSION")), "gone", false],
    ["the server could not say", () => reply(500, refusal("INTERNAL_ERROR")), "unknown", true],
    ["no answer", () => Promise.reject(new TypeError("Failed to fetch")), "unknown", true],
    ["another manifest's answer", () => reply(200, publishedJson({ manifest: digest("9") })), "unknown", true],
  ];

  it("is told as what is known, with the manifest a person can look for where it may have been made, and sends them back to the dataset", async () => {
    const page = server();
    const given = answers(page);
    for (const [name, answer, told, manifest] of cases) {
      given.publish = answer;
      const { listing } = await holding();
      const asked: unknown[] = [];
      const fates = await render(<Fates onAgain={(what) => asked.push(what)} />);
      const shown = await render(<Publish listing={listing} />);
      await open(shown.container);
      await press(shown.container, ACTIONS.publish.send);
      await settle();
      const notice = [...fates.container.querySelectorAll(".fate")].at(-1);
      expect(notice?.querySelector('[role="status"]')?.textContent, name).toBe(SAYS[told]);
      expect(bare(notice?.querySelector("h2")?.textContent ?? ""), name).toBe(bare(`${TITLES.publish} ${FATE.of} orchard`));
      expect(notice?.textContent.includes(SESSION.draft), name).toBe(manifest);
      expect(notice?.textContent.includes(FATE.manifest), name).toBe(told === "unknown");
      await press(notice ?? fates.container, AGAIN.dataset);
      expect(asked, name).toEqual(["dataset"]);
      fates.unmount();
      shown.unmount();
      act(() => {
        operator.forget();
      });
    }
    page.end();
  });

  it("R89: of a publish of which nothing is known the notice gives the session's number, and of one that ended, none", async () => {
    const page = server();
    const given = answers(page);
    for (const [name, answer, numbered] of [
      ["unknown", () => reply(500, "{}"), true],
      ["done", () => reply(200, publishedJson()), false],
      ["refused", () => reply(409, refusal("CONFLICT")), false],
    ] as const) {
      given.publish = answer;
      const { listing } = await holding();
      const fates = await render(<Fates onAgain={() => undefined} />);
      const notices = (): string => said([...fates.container.querySelectorAll(".fate")].at(-1) ?? fates.container);
      // The take-over is done: it was the session's, and its number is not looked for.
      expect(notices(), name).not.toContain(bare(FATE.session));
      const shown = await render(<Publish listing={listing} />);
      await open(shown.container);
      await press(shown.container, ACTIONS.publish.send);
      await settle();
      expect(notices().includes(bare(`${FATE.session} ${String(SESSION.session)}`)), name).toBe(numbered);
      fates.unmount();
      shown.unmount();
      act(() => {
        operator.forget();
      });
    }
    page.end();
  });

  it("R89: the notice of a take-over that was not made gives the session's number too, by which the person can tell it from another's, and what was made gives none", async () => {
    const page = server();
    const given = answers(page);
    const taken = given.takeOver;
    const fates = await render(<Fates onAgain={() => undefined} />);
    for (const [name, answer, told, numbered] of [
      ["refused", () => reply(409, refusal("DATASET_BUSY")), TOLD.take_over.refused, true],
      ["another's", () => reply(409, refusal("CONFLICT")), TOLD.take_over.gone, true],
      ["unknown", () => reply(500, "{}"), TOLD.take_over.unknown, true],
      ["done", undefined, TOLD.take_over.done, false],
    ] as const) {
      given.takeOver = answer ?? taken;
      await takeOver();
      const notice = [...fates.container.querySelectorAll(".fate")].at(-1) ?? fates.container;
      expect(bare(notice.querySelector('[role="status"]')?.textContent ?? ""), name).toBe(bare(told));
      expect(said(notice).includes(bare(`${FATE.session} ${String(SESSION.session)}`)), name).toBe(numbered);
    }
    fates.unmount();
    page.end();
  });

  it("while it is out says so, then that it is slow and may be made already, and names its manifest from the start", async () => {
    const page = server();
    const given = answers(page);
    let release: (response: Response) => void = () => undefined;
    given.publish = () => new Promise((resolve) => (release = resolve));
    const { listing } = await holding();
    const fates = await render(<Fates onAgain={() => undefined} />);
    const shown = await render(<Publish listing={listing} />);
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"], shouldAdvanceTime: true });
    try {
      await open(shown.container);
      await press(shown.container, ACTIONS.publish.send);
      const notice = (): Element | undefined => [...fates.container.querySelectorAll(".fate")].at(-1);
      const line = (): string | undefined => notice()?.querySelector('[role="status"]')?.textContent;
      expect([line(), notice()?.textContent.includes(SESSION.draft)]).toEqual([SAYS.out, true]);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(SLOW_MS);
      });
      expect([line(), notice()?.textContent.includes(SESSION.draft)]).toEqual([SAYS.slow, true]);
      expect(SAYS.slow).toContain(`${String(SLOW_MS / 1000)} seconds`);
      expect(SAYS.slow).toContain("may be published already");
      release(reply(200, publishedJson()));
      await settle();
      expect(line()).toBe(SAYS.done);
    } finally {
      vi.useRealTimers();
    }
    fates.unmount();
    shown.unmount();
    page.end();
  });
});
