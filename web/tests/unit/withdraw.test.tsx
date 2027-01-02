/**
 * The withdrawal of a release on the page (D490; row R102a): where a dataset's own state offers it, what the confirmation says
 * before its button, what the page says where it offers none, with the way at the command line, and what its notice says of
 * each way one can end. What a confirmation holds is held to the preview by `withdraw-writes.test.ts`, and its words of what
 * is hidden by `accept-disclosure.test.tsx`; every other sentence of it is the server's test's too
 * (`disclosure-words.json`, `test_disclosure_words.py`), held here word for word to where it must stand.
 *
 * Mutants: a withdrawal offered in the list, with a session open, of a withdrawn release, or from a state that is behind a
 * write; one press on a release that withdraws it; a sentence of the file left out, changed, or said of another kind of
 * release; the erasure not told before the button; a label shown without its `@`; a refusal of the preview told without that
 * asking withdrew nothing, or as if nothing were withdrawn, or a busy server's asked again by itself; the way at the command line left out where no reading here
 * gives a button (a failure of the server's among them), or given beside one that does; an unknown withdrawal said to be made or not made; the manifest left out.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { act } from "react";
import { describe, expect, it } from "vitest";

import { CHANGES_MAX } from "../../src/api/writes";
import { TITLES, TOLD, WORDS as FATE } from "../../src/operator/Fate";
import { ACTIONS, SAID } from "../../src/operator/Sure";
import { CLI_WITHDRAW, WITHDRAW } from "../../src/operator/Ways";
import { NO_WITHDRAW, REFUSED, Withdraw } from "../../src/operator/Withdraw";
import { bare, opened, press, refusal, reply, said, type Server, server, settle } from "./operator-support";
import { render, type Rendered } from "./render";
import { answers, type Answers, digest, disclosureOf, LAST, OLDER, readTheWithdrawal, released, SESSION, threeJson, withdrawalOf, withdrawnJson } from "./session-support";

type Json = Readonly<Record<string, unknown>>;
const HELD = JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/disclosure-words.json"), "utf8")) as Readonly<Record<string, string>>;
const names = (container: Element): string[] => [...container.querySelectorAll("button")].map((button) => bare(button.textContent)).filter((name) => name.startsWith("Withdraw"));
const posts = (page: Server): string[] => page.sent.filter(({ method }) => method === "POST").map(({ url }) => url.slice(url.lastIndexOf("/") + 1));
const ASK = bare("Withdraw release @3…");
const SEND = ACTIONS.withdraw.send;
const SAYS = TOLD.withdraw;
/** The way at the command line, with the dataset and the manifest: with its list of what would change, and without. */
const way = (manifest: string): string => bare(`${WITHDRAW["not-shown"]} ${CLI_WITHDRAW[0]} orchard ${manifest} ${CLI_WITHDRAW[1]}. ${WITHDRAW.ends}`);
/** The way without a preview, by what the server answered in place of it. */
const unlisted = (why: "too-large" | "failed", manifest: string): string => bare(`${WITHDRAW[why]} ${CLI_WITHDRAW[0]} orchard ${manifest}.`);

/** The page at the dataset, of three published releases but for what is given. */
async function atDataset(given: Answers, over: Json = {}): Promise<Rendered> {
  given.state = () => reply(200, threeJson(over));
  const shown = await opened();
  await press(shown.container, "Open orchard");
  return shown;
}

async function go(shown: Rendered, words: string): Promise<void> {
  const found = [...shown.container.querySelectorAll("button")].filter((button) => bare(button.textContent) === bare(words));
  expect(found, words).toHaveLength(1);
  await press(shown.container, found[0]?.textContent ?? words);
}

describe("where a withdrawal is offered", () => {
  it("on each published release of a dataset's own state with no session open, and nowhere else", async () => {
    for (const [name, over, wanted] of [
      ["three published", {}, [3, 2, 1]],
      ["one withdrawn", { latest: 2, labels: [1, 2, 3].map((label) => ({ ...released(label), status: label === 3 ? "withdrawn" : "published" })) }, [2, 1]],
      ["all withdrawn", { latest: null, labels: [1, 2].map((label) => ({ ...released(label), status: "withdrawn" })) }, []],
      ["a status it does not know", { labels: [{ ...released(3), status: "Published" }] }, []],
      ["a session open", { session: SESSION }, []],
    ] as const) {
      const page = server();
      const shown = await atDataset(answers(page), over);
      expect(names(shown.container), name).toEqual(wanted.map((label) => bare(`Withdraw release @${String(label)}…`)));
      await press(shown.container, "All datasets");
      expect(names(shown.container), name).toEqual([]);
      page.end();
    }
  });

  it("not from a state that is behind a write; and a press on it withdraws nothing: it asks what the withdrawal would change", async () => {
    const page = server();
    const given = answers(page);
    const shown = await atDataset(given);
    await go(shown, "Withdraw release @3…");
    expect(page.sent.at(-1)).toEqual({ url: `/operator/datasets/orchard/withdrawal?release=${encodeURIComponent(released(3).manifest)}`, method: "GET" });
    expect([posts(page), bare(shown.container.querySelector(".curation h2")?.textContent ?? "")]).toEqual([[], bare("Withdraw release @3 of orchard")]);
    // Cancel goes back to the dataset, and sends nothing.
    await press(shown.container, "Cancel");
    expect([posts(page), bare(shown.container.querySelector(".curation h2")?.textContent ?? ""), names(shown.container).length]).toEqual([[], bare("Dataset orchard"), 3]);
    // A write of the page's ends while the dataset stands: what its state offered is gone, until it is read again.
    given.open = () => reply(409, refusal("DATASET_BUSY"));
    await go(shown, "Open a curation session on the dataset orchard…");
    await press(shown.container, ACTIONS.open.send);
    expect(names(shown.container)).toEqual([]);
    await press(shown.container, "Read again");
    expect(names(shown.container)).toHaveLength(3);
    page.end();
  });
});

describe("the confirmation of a withdrawal", () => {
  /** The sentences of the file that must stand on the confirmation, by what the withdrawal is of: written from D490 by hand. */
  const ALWAYS = ["withdraws", "withdraw-final", "withdraw-erases-none"];
  const LEFT = ["withdraw-next", "withdraw-others"];
  const DIFFERS = ["withdraw-tables-on", "withdraw-tables-off", "withdraw-tables-otherwise", "withdraw-words", "withdraw-notes"];
  const KINDS: readonly (readonly [string, Json, readonly string[]])[] = [
    ["the latest", {}, [...ALWAYS, ...LEFT, "withdraw-sides", ...DIFFERS]],
    ["the latest, and nothing differs", { disclosure: disclosureOf(), tables: { on: [], off: [], otherwise: [] }, described: [], notes: false }, [...ALWAYS, ...LEFT, "withdraw-sides"]],
    ["the last", LAST, [...ALWAYS, "withdraw-none"]],
    ["an older one", OLDER, [...ALWAYS, ...LEFT]],
  ];

  it("R102a: says every sentence that the server's tests bear out, word for word, each of the kind of release it is of and of no other, before the button", async () => {
    expect.hasAssertions();
    const sentences = Object.keys(HELD).filter((name) => name.startsWith("withdraw"));
    const met = new Set<string>();
    for (const [kind, over, wanted] of KINDS) {
      const page = server();
      const shown = await render(<Withdraw preview={await readTheWithdrawal(answers(page), withdrawalOf(over))} onCancel={() => undefined} />);
      const all = said(shown.container);
      const button = all.lastIndexOf(bare(SEND)); // the heading begins with the same words
      for (const name of sentences) {
        const at = all.indexOf(bare(HELD[name] ?? ""));
        expect([name, at >= 0], kind).toEqual([name, wanted.includes(name)]);
        expect(at, kind).toBeLessThan(button);
      }
      wanted.forEach((name) => met.add(name));
      expect(posts(page), kind).toEqual([]);
      shown.unmount();
      page.end();
    }
    expect([...met].sort()).toEqual(sentences.sort());
  });

  it("names the release by every label and its manifest, and what is served now and next, each label as it is written, before what differs", async () => {
    const page = server();
    const shown = await render(<Withdraw preview={await readTheWithdrawal(answers(page), withdrawalOf({ labels: [2, 3], next: released(1) }))} onCancel={() => undefined} />);
    const all = said(shown.container);
    let from = 0;
    for (const part of ["Withdraw this release of the dataset orchard?", "Label: @2", "Label: @3", digest("3"), "Now: @3", digest("3"), "Afterwards: @1", digest("1"), SAID["withdraw-sides"], "Table: tab:plots", SAID["withdraw-tables-on"], "Table: tab:sites", SAID["withdraw-words"], "col:trees.height", digest("c"), SAID.withdraws, SAID["withdraw-erases-none"], "It is recorded as made by: Ada", SEND]) {
      const at = all.indexOf(bare(part), from);
      expect(at, part).toBeGreaterThanOrEqual(from);
      from = at + bare(part).length;
    }
    shown.unmount();
    page.end();
  });

  it("one press sends one, with the focus told of it, and this reading offers no other", async () => {
    const page = server();
    const given = answers(page);
    const shown = await atDataset(given);
    await go(shown, "Withdraw release @3…");
    let release: (response: Response) => void = () => undefined;
    given.withdraw = () => new Promise((resolve) => (release = resolve));
    await press(shown.container, SEND);
    expect([posts(page), names(shown.container)]).toEqual([["withdraw"], []]);
    release(reply(200, withdrawnJson()));
    await settle();
    expect(said(shown.container)).toContain(bare(SAYS.done));
    expect([posts(page), names(shown.container)]).toEqual([["withdraw"], []]);
    expect(said(shown.container.querySelector("section.curation") ?? shown.container)).toContain(bare(NO_WITHDRAW.behind));
    page.end();
  });
});

describe("what the page says where it offers no withdrawal", () => {
  it("of a preview it cannot show whole, with the way at the command line; of every other reason, without", async () => {
    const page = server();
    const given = answers(page);
    for (const over of [{ described: Array.from({ length: CHANGES_MAX }, (_, index) => `tab:t${String(index)}`) }, { described: ["d".repeat(150_000)] }, { tables: null }]) {
      const shown = await render(<Withdraw preview={await readTheWithdrawal(given, withdrawalOf(over))} onCancel={() => undefined} />);
      expect([names(shown.container), said(shown.container)]).toEqual([[], bare(NO_WITHDRAW["not-whole"]) + way(digest("3"))]);
      shown.unmount();
    }
    const copy = await render(<Withdraw preview={{ ...(await readTheWithdrawal(given)) }} onCancel={() => undefined} />);
    expect([names(copy.container), said(copy.container)]).toEqual([[], bare(NO_WITHDRAW.node)]);
    copy.unmount();
    page.end();
  });

  it("where the server refuses to work it out, or fails: that asking withdrew nothing; that a busy one is not asked again by itself; the way where its list is over the bound or it failed, each in its own words; and the dataset where the release is gone", async () => {
    const page = server();
    const given = answers(page);
    const shown = await atDataset(given);
    const [dataset, again] = ["Read the dataset again", "Read again"];
    const cases = [
      [503, "LIMIT_EXCEEDED", REFUSED.busy, "", again],
      [422, "LIMIT_EXCEEDED", REFUSED.no, unlisted("too-large", digest("3")), again],
      [409, "DATASET_BUSY", REFUSED.no, "", again],
      [409, "RELEASE_WITHDRAWN", REFUSED.no, "", dataset],
      [404, "UNKNOWN_RELEASE", REFUSED.no, "", dataset],
      [500, "INTERNAL_ERROR", REFUSED.no, unlisted("failed", digest("3")), again],
    ] as const;
    for (const [status, code, words, beside, button] of cases) {
      given.withdrawal = () => reply(status, refusal(code));
      await go(shown, "Withdraw release @3…");
      const asked = page.sent.length;
      const all = said(shown.container);
      expect(all, code).toContain(bare(`The server's words.`));
      expect([all.includes(bare(words)), all.includes(beside)], `${String(status)} ${code}`).toEqual([true, true]);
      const ways = Object.entries(WITHDRAW).flatMap(([why, way]) => (all.includes(bare(way)) ? [why] : []));
      expect(ways, `${String(status)} ${code}`).toEqual(status === 422 ? ["too-large"] : status === 500 ? ["failed"] : []);
      expect([again, dataset].filter((one) => names(shown.container).length === 0 && [...shown.container.querySelectorAll("button")].some(({ textContent }) => textContent === one)), code).toEqual([button]);
      await settle(20);
      expect(page.sent.length, code).toBe(asked);
      await press(shown.container, button === dataset ? dataset : "This dataset");
      expect(names(shown.container), code).toContain(ASK);
    }
    expect(posts(page)).toEqual([]);
    for (const words of Object.values(REFUSED)) {
      // Of this request alone: the release may be withdrawn already, as the server's words beside it then say.
      expect(words).toContain("Asking this withdrew nothing.");
      expect(words).not.toMatch(/nothing was withdrawn/i);
    }
    page.end();
  });
});

describe("what became of a withdrawal", () => {
  it("is told as what is known, with the release's manifest in every state, and sends the person back to the dataset", async () => {
    const cases: readonly (readonly [name: string, answer: () => Response | Promise<Response>, told: keyof typeof SAYS])[] = [
      ["done", () => reply(200, withdrawnJson()), "done"],
      ["a session was opened since", () => reply(409, refusal("DATASET_BUSY")), "refused"],
      ["a release was published since", () => reply(409, refusal("CONFLICT")), "gone"],
      ["withdrawn already", () => reply(409, refusal("RELEASE_WITHDRAWN")), "refused"],
      ["the server could not say", () => reply(500, refusal("INTERNAL_ERROR")), "unknown"],
      ["no answer", () => Promise.reject(new TypeError("Failed to fetch")), "unknown"],
      ["another release's answer", () => reply(200, withdrawnJson({ manifest: digest("9") })), "unknown"],
    ];
    for (const [name, answer, told] of cases) {
      const page = server();
      const given = answers(page);
      const shown = await atDataset(given);
      await go(shown, "Withdraw release @3…");
      given.withdraw = answer;
      await press(shown.container, SEND);
      const notice = shown.container.querySelector(".fate");
      const words = said(notice ?? document.body);
      expect([words.includes(bare(SAYS[told])), words.includes(bare(TITLES.withdraw)), words.includes(bare(`${FATE.release} ${digest("3")}`))], name).toEqual([true, true, true]);
      // The release and the releases after it, as the server has them then.
      given.state = () => reply(200, told === "done" ? threeJson({ latest: 2, labels: [1, 2, 3].map((label) => ({ ...released(label), status: label === 3 ? "withdrawn" : "published" })) }) : threeJson());
      await act(async () => {
        notice?.querySelector<HTMLButtonElement>("button")?.click();
        await Promise.resolve();
      });
      await settle();
      expect(bare(shown.container.querySelector(".curation h2")?.textContent ?? ""), name).toBe(bare("Dataset orchard"));
      expect(names(shown.container), name).toHaveLength(told === "done" ? 2 : 3);
      page.end();
    }
  });
});
