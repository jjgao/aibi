/**
 * What the operator's screens show is what their DOM holds (D462, D435's `seen`): the list, an open dataset
 * and a full queue, each with every optional part an answer may have, texts with escapes and texts that are
 * cut, in both builds. The answers are made from the generated table (`marks.ts`); the documents, their
 * policy and their styles are the real server's.
 *
 * The controls are rules put into the page's stylesheets, each of which hides, shrinks or moves away a word
 * of the page's or of the data's: the check fails on each alone.
 */
import { expect, test } from "./fixtures";
import { hostile, ruled } from "./marks";
import { expectOperator, injected, PATHS } from "./operator-kit";
import { seenProblems } from "./seen";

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
  ".block { margin: 0; }",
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
      const added = await ruled(page, [rule]);
      if ((await seenProblems(screen)).length === 0) {
        missed.push(rule);
      }
      await added.removed();
    }
    expect(missed).toEqual([]);
    expect(await seenProblems(screen)).toEqual([]);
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
    ".scrolls { overflow: hidden; }",
    ".scrolls { max-height: 1em; }",
    ".scrolls .escape { color: #e6eefb; }",
  ],
  fate: [".fate { display: none; }", ".fate p { margin-top: -2em; }", ".fate h2 { color: white; }", ".behind { font-size: 1px; }"],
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
      const added = await ruled(page, [rule]);
      if ((await seenProblems(screen)).length === 0) {
        missed.push(rule);
      }
      await added.removed();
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
