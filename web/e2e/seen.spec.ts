/**
 * What the operator's screens show is what their DOM holds (D462, D435's `seen`): the list, an open dataset
 * and a full queue, each with every optional part an answer may have, texts with escapes and texts that are
 * cut, in both builds. The answers are made from the generated table (`marks.ts`); the documents, their
 * policy and their styles are the real server's.
 *
 * The controls are rules put into the page's stylesheets, each of which hides, covers, clips, shrinks or moves
 * away a word of the page's or of the data's, or takes a mark of the visible form away: the check fails on each
 * alone, by the layer it is said to (the rule as it is declared, the page as it is laid out) or by both.
 */
import type { Locator, Page } from "@playwright/test";

import { expect, test } from "./fixtures";
import { hostile, ruled } from "./marks";
import { expectOperator, injected, PATHS } from "./operator-kit";
import { seenLayers, seenProblems } from "./seen";

/** Rules whose every declaration is one that any selector may have, and which change the visible form's own
 * marks: held by the page as it is laid out alone (`FORMS`). */
const MARKING: readonly string[] = [".block { margin: 0; }", ".block { margin: 2em; }", ".data { margin: 0 1em; }", ".cut { color: #555; }", ".escape { border-style: solid; }"];

/** Rules that leave every size, colour and place that the check measures as it was, and cover, clip or shrink a
 * text all the same: held by the declaration alone (`SCOPED`). The first five and the filled image passed before
 * act-b1's code round 1. */
const COVERING: readonly string[] = [
  ".data { outline: 3em solid black; outline-offset: -3em; }",
  ".data { border-image: linear-gradient(black, black) 1 fill; border-image-outset: 2em; }",
  ".data { border-top: 3em solid #ccc; }",
  ".data { padding: 1em 0; }",
  ".data { border-radius: 3em; }",
  ".data { font-size-adjust: 0.01; }",
  ".data { font-weight: bold !important; }",
  ".data { --x: 40em; border-top: var(--x) solid; }",
  ".block { max-height: 20em; overflow: auto; }",
  ".curation p, .scrolls .json-list { min-width: 12em; }",
  ".scrolls .json-list, .curation p { min-width: 12em; }",
  "@media all { .data { color: #555; } }",
  "@font-face { font-family: serif; src: local('x'); }",
  "@layer x { .data { color: #555; } }",
  ".curation { .data { color: #555; } }",
];

/** A text with escapes in it, past the cut, which wraps and holds a line feed. */
const LONG = `a\u202eb \u200b\n${"and nobody declared this ".repeat(100)}`;

/** Rules that hide, shrink, lay over or move away what the page or the data says. */
const HIDING: readonly string[] = [
  ".as-of, .truncated, .accepted, .told, .rest { display: none; }",
  ".escape { color: #e6eefb; }",
  ".cut { color: #e6eefb; }",
  ".cut { font-size: 0; }",
  ".token { border-bottom: none; }",
  ".block { margin: -1.5em 0; }",
  ".block { display: inline; }",
  ".data { font-size: 1px; }",
  ".data { font-size: 0.9em; }",
  ".data { margin-left: -100em; }",
  ".data { color: transparent; }",
  ".data { color: #ddd; }",
  ".data { display: block; }",
  ".escape { font-size: 0.1em; }",
  ".curation p { margin-top: -2em; }",
  ".curation .status { color: white; }",
  ".curation .status, .curation .title { font-size: 1px; }",
];

type Layer = "declared" | "laid";

/** The layers, of those said to fail on a rule, that it gets past. */
async function missedBy(page: Page, screen: Locator, rule: string, layers: readonly Layer[]): Promise<string[]> {
  const added = await ruled(page, [rule]);
  const found = await seenLayers(screen);
  await added.removed();
  return layers.filter((layer) => found[layer].length === 0).map((layer) => `${layer}: ${rule}`);
}

for (const read of ["datasets", "dataset_state", "queue"] as const) {
  test(`the screen of ${read} shows every word its DOM holds, at its size, in its colour and in its place`, async ({ page, origin, watcher }) => {
    expectOperator(watcher, origin, [], Object.values(PATHS));
    await injected(page, origin, read, hostile(read, LONG));
    // The whole page, with the line that says what became of the reads.
    const screen = page.locator("main");
    for (const part of [".data", ".cut", ".escape", ".block", ".told", ...(read === "queue" ? [".truncated", ".accepted", ".rest", ".stale", ".token"] : [])]) {
      expect(await screen.locator(part).count(), part).toBeGreaterThan(0);
    }
    expect(await seenProblems(screen)).toEqual([]);
    const missed: string[] = [];
    for (const rule of HIDING) {
      // A rule of the queue's parts alone hides nothing of the other screens.
      if (read !== "queue" && rule.startsWith(".token")) {
        continue;
      }
      missed.push(...(await missedBy(page, screen, rule, ["declared", "laid"])));
    }
    for (const rule of MARKING) {
      missed.push(...(await missedBy(page, screen, rule, ["laid"])));
    }
    for (const rule of COVERING) {
      missed.push(...(await missedBy(page, screen, rule, ["declared"])));
    }
    expect(missed).toEqual([]);
    expect(await seenProblems(screen)).toEqual([]);
    // What stands in no stylesheet of the document's: an element's own style, and a sheet that a script adopts.
    await screen.evaluate((root) => {
      root.querySelector("p")?.style.setProperty("min-width", "12em");
    });
    expect((await seenLayers(screen)).declared).toEqual([expect.stringMatching(/^P\..* has a style of its own: min-width: 12em;$/u)]);
    await screen.evaluate((root) => {
      root.querySelector("[style]")?.removeAttribute("style");
      const sheet = new CSSStyleSheet();
      sheet.insertRule(".data { min-width: 12em; }");
      document.adoptedStyleSheets = [sheet];
    });
    expect((await seenLayers(screen)).declared).toEqual([".data declares min-width: 12em"]);
    watcher.clean();
  });
}

/** Rules that hide what a rejection would do, or what became of it. */
const HIDING_WRITES: Readonly<Record<"asking" | "fate", readonly string[]>> = {
  asking: [
    ".asking .item { display: none; }",
    ".asking .title { font-size: 1px; }",
    ".asking h3 { color: white; }",
    ".size { display: none; }",
    ".scrolls { display: none; }",
    ".scrolls .escape { color: #e6eefb; }",
  ],
  fate: [".fate { display: none; }", ".fate p { margin-top: -2em; }", ".fate h2 { color: white; }", ".behind { font-size: 1px; }"],
};

/** Those that cover, clip or move what is not measured (`COVERING`). */
const COVERING_WRITES: Readonly<Record<"asking" | "fate", readonly string[]>> = {
  asking: [
    ".asking .item { outline: 40em solid black; outline-offset: -40em; }",
    ".asking section { max-height: 20em; }",
    ".asking .item { max-height: 20em; }",
    ".asking { max-height: 20em; overflow: auto; }",
    ".asking .item { border-top: 40em solid #ccc; }",
    ".asking .item { margin-top: 400em; }",
    ".scrolls { overflow: hidden; }",
    ".scrolls { max-height: 1em; }",
    ".scrolls { border-radius: 20em; }",
    ".scrolls:focus-visible { outline-offset: -20em; }",
    ".scrolls .json-list { min-width: 400em; }",
    ".lines { display: inline; }",
    ".lines > span { background-color: black; }",
  ],
  fate: [".fate { outline: 40em solid black; }", ".fate { max-height: 20em; overflow: auto; }"],
};

test("the confirmation of a rejection, and what became of it, show every word their DOM holds (D464)", async ({ page, origin, watcher }) => {
  const reject = `${PATHS.queue.replace(/queue$/u, "proposals")}/1/reject`;
  expectOperator(watcher, origin, [[reject, 409]], [...Object.values(PATHS), reject]);
  const made = hostile("queue", LONG);
  // Of the dataset it was asked of, or nothing of it is sent back; every other text is hostile.
  const body = JSON.stringify({ ...(JSON.parse(made.body) as Readonly<Record<string, unknown>>), dataset: "queued", release: `[0] ${LONG}` });
  await injected(page, origin, "queue", { ...made, body });
  await page.route(`${origin}${reject}`, (route) => route.fulfill({ status: 409, contentType: "application/json", body: JSON.stringify({ refusals: [{ code: "CONFLICT", path: null, message: [{ text: "Not this one: " }, { data: LONG }], alternatives: [] }] }) }));
  const screen = page.locator("main");
  const held = async (which: keyof typeof HIDING_WRITES, parts: readonly string[]): Promise<void> => {
    for (const part of parts) {
      expect(await screen.locator(part).count(), part).toBeGreaterThan(0);
    }
    expect(await seenProblems(screen)).toEqual([]);
    const missed: string[] = [];
    for (const rule of HIDING_WRITES[which]) {
      missed.push(...(await missedBy(page, screen, rule, ["declared", "laid"])));
    }
    for (const rule of COVERING_WRITES[which]) {
      missed.push(...(await missedBy(page, screen, rule, ["declared"])));
    }
    expect(missed).toEqual([]);
  };
  await page.getByRole("button", { name: "Reject proposal 1…", exact: true }).click();
  await held("asking", [".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
  await page.getByRole("button", { name: "Reject this proposal", exact: true }).click();
  await expect(page.locator(".fate").getByRole("button")).toHaveCount(2);
  await held("fate", [".fate .data", ".behind"]);
  watcher.clean();
});

test("a text of many lines, in blocks of them, is laid out as in one: no line more, none less, each with data's mark (D464)", async ({ page, origin, watcher }) => {
  expectOperator(watcher, origin, [], Object.values(PATHS));
  const made = hostile("queue", LONG);
  const answer = JSON.parse(made.body) as { proposals: Record<string, unknown>[] };
  const body = JSON.stringify({ ...answer, dataset: "queued", release: "[0] ", proposals: answer.proposals.map((proposal) => ({ ...proposal, value: Array.from({ length: 1000 }, (_, index) => (index % 3 === 0 ? "" : `line ${String(index)}`)).join("\n"), remove: false })) });
  await injected(page, origin, "queue", { ...made, body });
  await page.getByRole("button", { name: "Reject proposal 1…", exact: true }).click();
  const text = page.locator(".asking bdi.data").filter({ hasText: "line 998" });
  await expect(text).toHaveCount(1);
  const found = await text.evaluate((data) => {
    const height = (element: Element): number => element.getBoundingClientRect().height;
    const block = data.parentElement;
    const blocks = [...data.querySelectorAll(".lines")];
    const marked = (element: Element): string[] => {
      const style = getComputedStyle(element);
      return [style.backgroundColor, style.borderBottomWidth, style.borderBottomStyle, style.borderBottomColor, style.whiteSpace, style.overflowWrap];
    };
    if (block === null) {
      return null;
    }
    const grouped = height(block);
    const marks = blocks.every((one) => getComputedStyle(one).display === "block" && one.firstElementChild !== null && JSON.stringify(marked(one.firstElementChild)) === JSON.stringify(marked(data)));
    const one = document.createElement("bdi");
    one.className = "data";
    one.textContent = data.textContent;
    data.replaceWith(one);
    return { blocks: blocks.length, marks, grouped, one: height(block) };
  });
  expect(found).toMatchObject({ blocks: 4, marks: true });
  expect(found?.grouped).toBe(found?.one);
  expect(found?.grouped).toBeGreaterThan(10_000);
  watcher.clean();
});
