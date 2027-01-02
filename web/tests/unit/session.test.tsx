/**
 * A session taken over and discarded, on the page (D465; row R87a): what is offered beside a dataset's state
 * and beside a listing of what its draft changes, what each confirmation shows before its button, where the
 * focus goes, and what the page says where it offers neither. What a confirmation holds is held to the answer
 * by `session-writes.test.ts`; that it is all rendered, by `sure.test.tsx`.
 *
 * Mutants: a take-over offered for the session this page holds, or beside a state of before a write; a discard
 * offered without the hold, beside changes of before a write, with more pages, or with a change not listed; a
 * word that calls the draft published, or hidden from readers; a reason or a way left out, or another's, or
 * what waits for the session left out beside the way to end it; a confirmation headed by what stands beside it;
 * the focus left behind, or not given back at Cancel; a button that sends what no confirmation showed; a hold
 * said that a refusal has ended.
 */
import { act } from "react";
import { describe, expect, it } from "vitest";

import { boxText } from "../../src/api/box";
import { operator } from "../../src/api/operator";
import { fates } from "../../src/api/writes";
import { AGAIN, Fates, WORDS as FATE } from "../../src/operator/Fate";
import { Discard, NO_DISCARD, NO_TAKE_OVER, SessionActs, WORDS } from "../../src/operator/Session";
import { ACTIONS, SAID } from "../../src/operator/Sure";
import { CLI_WAYS, WAITS, WORDS as WAYS } from "../../src/operator/Ways";
import { bare, buttons, HANDLE, holding as holds, press, refusal, reply, said, type Server, server } from "./operator-support";
import { render, type Rendered } from "./render";
import { answers, change, digest, ENDED, holding, type Listing, listingOf, readListing, readState, SESSION, type State, stateJson, takeOver } from "./session-support";

const TAKE = bare("Take over the session of the dataset orchard…");
const DISCARD = bare("Discard the session and its draft of the dataset orchard…");
const names = (container: Element): string[] => [...container.querySelectorAll("button")].map((button) => bare(button.textContent));
const alert = (container: Element): string | undefined => container.querySelector('[role="alert"]')?.textContent;
const posts = (page: Server): string[] => page.sent.filter(({ method }) => method === "POST").map(({ url }) => url.slice(url.lastIndexOf("/") + 1));

/** Every way's sentence, as the page says it: its words and its commands, in order, each with the dataset but
 * where it needs more than that. */
const way = (to: keyof typeof CLI_WAYS): string => bare(`${WAYS[to]} ${CLI_WAYS[to].map((command) => (to === "change" ? command : `${command} orchard`)).join(WAYS.then)}.${to === "list" ? "" : `${WAYS.first} ${String(SESSION.session)}${WAYS.whichever}`}${to === "discard" ? WAYS.printed : to === "publish" ? WAYS.printedHidden : ""}${to === "list" ? "" : WAYS.ends}`);

function acts(state: State, onChanges: () => void = () => undefined): Promise<Rendered> {
  if (state.session === null) {
    throw new Error("no session");
  }
  return render(<SessionActs state={state} session={state.session} onChanges={onChanges} onHolds={() => undefined} />);
}

/** Press the button whose words start so. */
async function open(container: Element, words: string): Promise<void> {
  const found = [...container.querySelectorAll("button")].filter((button) => bare(button.textContent) === words);
  await press(container, found[0]?.textContent ?? `no ${words}`);
}

describe("a session on the page", () => {
  it("R87a: a take-over shows who opened the session, its base and its draft and what its holder loses; a discard, offered to the holder alone, every change against the base, what else differs, the proposals accepted and that it cannot be undone; the draft is called one, and never published", async () => {
    expect.hasAssertions();
    const page = server();
    const given = answers(page);
    given.listing = () => reply(200, JSON.stringify(listingOf({ changes: [change(), change({ pointer: "/key", happened: "added", before: undefined, after: { value: ["id"] } })], statistics: ["tab:trees"], accepted: [{ id: 41, descriptor: "tab:trees", pointer: "/label" }] })));

    // Not held: the take-over is offered, and nothing is discarded from here.
    const state = await readState();
    const shown = await acts(state);
    expect(names(shown.container)).toEqual([bare(WORDS.changes), bare(WORDS.holds), TAKE]);
    const early = await render(<Discard listing={await readListing(state)} />);
    expect([early.container.textContent, names(early.container)]).toEqual([NO_DISCARD["not-held"], []]);
    early.unmount();

    await open(shown.container, TAKE);
    expect(posts(page)).toEqual([]);
    const words = said(shown.container);
    for (const part of ["Take over the session of the dataset orchard?", "Dataset: orchard", "Session: 3", "Opened by: operator:Ida Berg", `Opened from the release: ${digest("a")}`, `Its draft: ${digest("b")}`, SAID["takes-over"], "It is recorded as made by: Ada"]) {
      expect(words, part).toContain(bare(part));
    }
    await press(shown.container, ACTIONS.take_over.send);
    expect(posts(page)).toEqual(["take-over"]);
    shown.unmount();

    // Held: said, with what is not known of it; the discard is offered from a listing read now.
    const now = await readState();
    const held = await acts(now);
    expect(names(held.container)).toEqual([bare(WORDS.changes), bare(WORDS.holds)]);
    expect(said(held.container)).toBe(bare(`${WORDS.changes}${WORDS.holds}${WORDS.held}${WORDS.queue}`) + way("change"));
    held.unmount();
    const discard = await render(<Discard listing={await readListing(now)} />);
    expect([said(discard.container), names(discard.container)]).toEqual([bare(WORDS.held) + DISCARD, [DISCARD]]);
    await open(discard.container, DISCARD);
    const all = said(discard.container);
    for (const part of [
      "Discard the session and its draft of the dataset orchard?",
      "Session: 3",
      `Opened from the release: ${digest("a")}`,
      `Its draft: ${digest("b")}`,
      "Descriptor: tab:trees",
      "Field: /label",
      `What happened: ${SAID.changed}`,
      'In the release: "Trees"',
      "In the release, set by: importer:aibi",
      'In the draft: "Fruit trees"',
      "In the draft, set by: operator:Ada",
      "Field: /key",
      `In the release: ${SAID["not-there"]}`,
      `Tables whose cells differ: ${SAID.none}`,
      "Tables whose statistics differ: tab:trees",
      "Proposal: 41",
      SAID.ends,
      "It is recorded as made by: Ada",
    ]) {
      expect(all, part).toContain(bare(part));
    }
    expect(SAID.ends).toContain("This cannot be undone.");
    await press(discard.container, ACTIONS.discard.send);
    expect(posts(page)).toEqual(["take-over", "discard"]);
    expect(said(discard.container)).not.toContain(DISCARD);
    discard.unmount();

    // No text of these screens calls a draft published, but to say that it never is (the words of an import are of no draft, D473, D474, and those of a re-import are of what one publishes, D481) and where a
    // publish says what it would make of it (D479); none says that no reader sees it.
    const PUBLISHING = [SAID.publishes, SAID["others-stale"], SAID["not-undone"], SAID["proposers-run"], SAID["publish-may-refuse"], SAID["publish-serves"]];
    // Those of a withdrawal are of releases that are published already, and call no draft so (D490).
    const WITHDRAWING = [SAID["withdraw-sides"], SAID.withdraws, SAID["withdraw-final"], SAID["withdraw-others"], SAID["withdraw-erases-none"]];
    const texts = [...Object.values(WORDS), ...Object.values(NO_TAKE_OVER), ...Object.values(NO_DISCARD), ...Object.values(SAID), ...Object.values(ACTIONS).flatMap((one) => Object.values(one)), ...Object.values(WAYS)];
    expect(texts.filter((text) => /publish/iu.test(text)).sort()).toEqual([SAID.current, SAID.stale, SAID["takes-over"], SAID.ends, SAID.accepts, SAID["accepts-nothing"], SAID["others-change"], SAID.imports, SAID["accept-sides"], SAID["edit-sides"], SAID["edit-serves"], SAID.edits, SAID.maps, SAID["import-stays-out"], SAID["import-brings"], SAID["search-loses-all"], SAID["import-asks"], SAID["import-replaces"], SAID["import-yields"], SAID["import-holds"], SAID["import-returns"], SAID["import-gives"], SAID["import-typed"], SAID["search-loses"], SAID["search-reads"], SAID["typed-seen"], SAID["accept-serves"], SAID["count-none"], ...PUBLISHING, ...WITHDRAWING, SAID["publish-sides"], SAID["no-limit"], ACTIONS.import_dataset.send, NO_DISCARD.spent, ACTIONS.publish.send, ACTIONS.publish.out, WAYS.publish].sort());
    // It is said who sees a draft, where one is made or changed, and by which settings who asks for one is served (D467).
    const unseen = texts.filter((text) => /reader|hidden|hides|nobody|no one/iu.test(text));
    expect(unseen.filter((text) => /draft/iu.test(text))).toEqual([SAID.readers, SAID.publishes, SAID["accept-serves"], SAID["edit-serves"], SAID["typed-seen"], WAYS.printedHidden]);
    // What else is said to be hidden is a count or a value of before or after an accept or an edit (a category that a key lets be shown, D489), and no draft; and of an import, that readers see it, and what (D473, D474), or that what it puts back nobody confirmed (D481); and of an evidence, who sees it (D483); and of a withdrawal, what readers are served after it, and that it erases nobody (D490).
    expect(unseen.filter((text) => !/draft/iu.test(text)).sort()).toEqual([SAID.imports, SAID["count-moves"], SAID["count-off"], SAID["count-on"], SAID["count-none"], SAID["withheld-off"], SAID["counted-otherwise"], SAID["new-unit"], SAID["import-brings"], SAID["import-fills"], SAID["hides-same"], SAID["not-undone"], SAID["publish-serves"], SAID["publish-count-on"], SAID["publish-count-off"], SAID["readers-see"], SAID["no-limit"], SAID["names-table"], SAID["names-sheets"], SAID["names-files"], SAID["import-yields"], SAID["import-returns"], SAID["import-gives"], SAID["evidence-seen"], SAID["withdraw-sides"], SAID["withdraw-words"], SAID["withdraw-erases-none"]].sort());
    page.end();
  });

  it("says why it offers no take-over, each reason that a person can meet here", async () => {
    const page = server();
    const given = answers(page);
    // Beside a state of before a write: neither the take-over nor the changes, until the state is read again.
    const before = await readState();
    const shown = await acts(before);
    await act(takeOver);
    expect(names(shown.container)).toEqual([]);
    shown.unmount();
    operator.forget();
    // Larger than the page shows for one confirmation.
    given.state = () => reply(200, stateJson({ session: { ...SESSION, opened_by: "o".repeat(65_537) } }));
    const long = await acts(await readState());
    await open(long.container, TAKE);
    expect([alert(long.container), names(long.container)]).toEqual([NO_TAKE_OVER["not-whole"], [bare(WORDS.changes), bare(WORDS.holds), TAKE]]);
    long.unmount();
    // Tried from this reading already, and refused by the client (an answer of another dataset than was asked
    // for): after Cancel the button stands, and says so.
    given.state = () => reply(200, stateJson({ dataset: "meadow" }));
    const spent = await acts(await readState());
    await open(spent.container, TAKE.replace("orchard", "meadow"));
    const asked = posts(page).length;
    await press(spent.container, ACTIONS.take_over.send);
    expect(posts(page)).toHaveLength(asked);
    await press(spent.container, "Cancel");
    await open(spent.container, TAKE.replace("orchard", "meadow"));
    expect(alert(spent.container)).toBe(NO_TAKE_OVER.spent);
    spent.unmount();
    given.state = () => reply(200, stateJson());
    const state = await readState();
    const copied = await acts({ ...state });
    await open(copied.container, TAKE);
    expect(alert(copied.container)).toBe(NO_TAKE_OVER.node);
    copied.unmount();
    operator.forget();
    const locked = await acts(state);
    await open(locked.container, TAKE);
    expect(alert(locked.container)).toBe(NO_TAKE_OVER.locked);
    locked.unmount();
    page.end();
  });

  it("says why it offers no discard, and the way at the command line where that can do what the page does not", async () => {
    const page = server();
    const given = answers(page);
    const shownOf = async (listing: Listing): Promise<string> => {
      const one = await render(<Discard listing={listing} />);
      expect(names(one.container)).toEqual([]);
      const words = said(one.container);
      one.unmount();
      return words;
    };
    const { state, listing } = await holding();
    given.listing = () => reply(200, JSON.stringify(listingOf({ next: { state: digest("c"), start: 1 } })));
    expect(await shownOf(await readListing(state))).toBe(bare(WORDS.held + NO_DISCARD.more + WAITS) + way("discard"));
    given.listing = () => reply(200, JSON.stringify(listingOf({ changes: [{ descriptor: "t", pointer: "/x", happened: "changed", too_large: 7_000_000 }] })));
    expect(await shownOf(await readListing(state))).toBe(bare(WORDS.held + NO_DISCARD["not-whole"] + WAITS) + way("discard"));
    // As many changes as it lists, or the server counts others.
    given.listing = () => reply(200, JSON.stringify(listingOf({ total: 2 })));
    expect(await shownOf(await readListing(state))).toBe(bare(WORDS.held + NO_DISCARD["not-whole"] + WAITS) + way("discard"));
    // Over the bound of a confirmation, which is known once it is prepared: the button stands.
    given.listing = () => reply(200, JSON.stringify(listingOf({ cells: Array.from({ length: 3 }, () => "c".repeat(60_000)) })));
    const over = await render(<Discard listing={await readListing(state)} />);
    await open(over.container, DISCARD);
    expect(alert(over.container)).toBe(NO_DISCARD["not-whole"]);
    expect(said(over.container)).toContain(bare(WAITS) + way("discard"));
    over.unmount();
    // Another draft, or another session, which is open now: not this page's to end.
    for (const other of [{ draft: digest("e") }, { session: 4 }]) {
      given.state = () => reply(200, stateJson({ session: { ...SESSION, ...other } }));
      given.listing = () => reply(200, JSON.stringify(listingOf(other)));
      expect(await shownOf(await readListing(await readState()))).toBe(bare(NO_DISCARD["not-held"]));
    }
    await act(takeOver);
    expect(await shownOf(listing)).toBe(bare(NO_DISCARD.behind));
    page.end();
  });

  it("a refusal that the session is another's ends the hold on the page at once, and a busy dataset does not", async () => {
    const page = server();
    const given = answers(page);
    for (const [code, status, kept] of [
      ["DATASET_BUSY", 409, true],
      ["CONFLICT", 409, false],
      ["NO_SESSION", 409, false],
    ] as const) {
      const { state, listing } = await holding();
      const shown = await render(<Discard listing={listing} />);
      const beside = await acts(state);
      given.discard = () => reply(status, refusal(code));
      await open(shown.container, DISCARD);
      await press(shown.container, ACTIONS.discard.send);
      // Whatever it was refused for, both were read before it ended.
      expect([names(shown.container), names(beside.container)], code).toEqual([[], []]);
      const now = await readState();
      const after = await acts(now);
      expect([names(after.container).includes(TAKE), said(after.container).includes(bare(WORDS.held))], code).toEqual([!kept, kept]);
      for (const one of [shown, beside, after]) {
        one.unmount();
      }
      operator.forget();
    }
    page.end();
  });

  it("each confirmation is headed by what was prepared, whatever is put beside it, takes the focus as it opens and gives it back at Cancel", async () => {
    const page = server();
    answers(page);
    const { listing } = await holding();
    const state = await readState();
    operator.forget();
    const again = await readState();
    const taking = await acts(again);
    await open(taking.container, TAKE);
    expect(document.activeElement).toBe(taking.container.querySelector("legend h3"));
    await act(async () => {
      taking.root.render(<SessionActs state={{ ...again, dataset: boxText("meadow") }} session={again.session ?? (() => { throw new Error("no session"); })()} onChanges={() => undefined} onHolds={() => undefined} />);
      await Promise.resolve();
    });
    expect(bare(taking.container.querySelector("legend h3")?.textContent ?? "")).toBe(bare("Take over the session of the dataset orchard?"));
    expect([taking.container.querySelector("legend")?.parentElement?.tagName, said(taking.container).includes("meadow")]).toEqual(["FIELDSET", false]);
    await press(taking.container, "Cancel");
    expect([document.activeElement?.tagName, bare(document.activeElement?.textContent ?? "")]).toEqual(["BUTTON", bare("Take over the session of the dataset meadow…")]);
    taking.unmount();
    expect([state.session === null, listing.next]).toEqual([false, undefined]);

    const { listing: mine } = await holding();
    const discarding = await render(<Discard listing={mine} />);
    expect(document.activeElement).toBe(document.body);
    await open(discarding.container, DISCARD);
    expect(document.activeElement).toBe(discarding.container.querySelector("legend h3"));
    await press(discarding.container, "Cancel");
    expect([document.activeElement?.tagName, bare(document.activeElement?.textContent ?? ""), names(discarding.container)]).toEqual(["BUTTON", DISCARD, [DISCARD]]);
    expect(posts(page).filter((one) => one === "discard")).toEqual([]);
    discarding.unmount();
    page.end();
  });

  it("what became of either sends a person back to the dataset, not to its queue", async () => {
    const page = server();
    const given = answers(page);
    given.discard = () => reply(200, ENDED);
    const asked: unknown[] = [];
    const told = async (operation: "take_over" | "discard"): Promise<void> => {
      const shown = await render(<Fates onAgain={(what) => asked.push([operation, what])} />);
      expect(names(shown.container)).toEqual([bare(AGAIN.dataset), bare(FATE.dismiss)]);
      await press(shown.container, AGAIN.dataset);
      shown.unmount();
    };
    const { listing } = await holding();
    await told("take_over");
    const shown = await render(<Discard listing={listing} />);
    await open(shown.container, DISCARD);
    await press(shown.container, ACTIONS.discard.send);
    shown.unmount();
    await told("discard");
    expect(asked).toEqual([["take_over", "dataset"], ["discard", "dataset"]]);
    page.end();
  });

  it("the changes are asked for by their button, and nothing by showing it", async () => {
    const page = server();
    answers(page);
    let asked = 0;
    const shown = await acts(await readState(), () => {
      asked += 1;
    });
    const sent = page.sent.length;
    expect(asked).toBe(0);
    await press(shown.container, WORDS.changes);
    expect([asked, page.sent.length]).toEqual([1, sent]);
    shown.unmount();
    page.end();
  });

  it("what the server gives with a session's handle reaches no fate, no text and no attribute", async () => {
    const page = server();
    const given = answers(page);
    given.discard = () => reply(200, ENDED);
    const { state, listing } = await holding();
    const shown = await acts(state);
    const other = await render(<Discard listing={listing} />);
    for (const one of [shown, other]) {
      expect(holds(one.container, HANDLE)).toBe(0);
    }
    // The session's number, by which a notice names it (D479), and nothing else of what the server gave.
    expect(fates.live().map((fate) => Object.keys(fate).sort())).toEqual([["dataset", "id", "operation", "session", "state"]]);
    expect(document.documentElement.outerHTML).not.toContain(HANDLE);
    expect(buttons(shown.container, WORDS.changes)).toHaveLength(1);
    shown.unmount();
    other.unmount();
    page.end();
  });
});
