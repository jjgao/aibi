/**
 * Data never passes for the page's words on the operator screens (D462, A6), in the built bundles: a text
 * that spells the page's own lines, line feeds and all, at every position the operator's answers have a
 * text, is told from the words beside it by a mark on every line it takes and by a block of its own; with
 * the browser's colours forced too. The document, its policy, its styles and the way to each screen are the
 * real server's; the one answer a screen is about is made here, from the table, since the server would
 * refuse most of these texts. `screens.spec.ts` sends one such text through the server itself.
 *
 * The control is the same check with the rule taken out of the page's stylesheet, at each position.
 */
import type { Locator, Page } from "@playwright/test";

import { expect, test } from "./fixtures";
import { hostile, type Hostile, marks, without } from "./marks";
import { expectOperator, unlock, unlocked } from "./operator-kit";
import { curatorToken } from "./servers";

/** The positions of each answer that its screen does not show: a session's two manifests, and a note's
 * statistic reference (R84). */
const HIDDEN: Readonly<Record<string, readonly string[]>> = {
  datasets: ["datasets.datasets[].session.base", "datasets.datasets[].session.draft"],
  dataset_state: ["dataset_state.session.base", "dataset_state.session.draft"],
  queue: ["queue.notes[].reference"],
};

const PATHS = { datasets: "/operator/datasets", dataset_state: "/operator/datasets/queued", queue: "/operator/datasets/queued/queue" } as const;

/** Unlock the page and go to the screen of a read whose answer is `made`'s. */
async function shown(page: Page, origin: string, read: keyof typeof PATHS, made: Hostile): Promise<Locator> {
  const answer = async (): Promise<void> => {
    await page.route(`${origin}${PATHS[read]}`, (route) => route.fulfill({ status: 200, headers: { "Content-Type": "application/json", "Cache-Control": "no-store" }, body: made.body }));
  };
  if (read === "datasets") {
    await answer();
  }
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken());
  await unlocked(page);
  if (read !== "datasets") {
    await page.getByRole("button", { name: "Open queued", exact: true }).click();
    const dataset = page.locator('section[aria-label="dataset"]');
    await expect(dataset.locator(".release")).toHaveCount(1);
    await answer();
    await dataset.getByRole("button", { name: read === "queue" ? "Queue" : "Read again", exact: true }).click();
  }
  await expect(page.locator(".curation").filter({ hasText: "[0] " })).toHaveCount(1);
  return page.locator(".curation");
}

for (const read of ["datasets", "dataset_state", "queue"] as const) {
  test(`a text that spells the page's lines is told from them at every position of ${read}, on every line`, async ({ page, origin, watcher }) => {
    expectOperator(watcher, origin, [], Object.values(PATHS));
    const made = hostile(read);
    const screen = await shown(page, origin, read, made);

    const coloured = await marks(screen);
    expect(coloured.filter(({ problems }) => problems.length > 0)).toEqual([]);
    const at = (place: number): string => made.places[place] ?? "";
    const positions = new Set(coloured.map(({ place }) => at(place)));
    expect([...new Set(made.places)].filter((place) => !positions.has(place)).sort()).toEqual(HIDDEN[read]);
    // The words of a note's message are the server's, not data: its block tells them from the page's.
    expect(new Set(coloured.filter(({ data }) => !data).map(({ place }) => at(place)))).toEqual(new Set(read === "queue" ? ["queue.notes[].message{words}"] : []));
    // A text with no place to break breaks anywhere: the page is no wider for it.
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

    await page.emulateMedia({ forcedColors: "active" });
    const forced = await marks(screen, true);
    expect(forced.filter(({ problems }) => problems.length > 0)).toEqual([]);
    expect(forced).toHaveLength(coloured.length);

    // The controls: without the rule, the same check fails at every position the rule is for.
    const failing = async (problem: string, inForced = false): Promise<number> => (await marks(screen, inForced)).filter(({ problems }) => problems.some((one) => one.includes(problem))).length;
    const data = coloured.filter((mark) => mark.data).length;
    expect(await without(page, ".data", true)).toBe(1);
    expect(await failing("no border on its lines", true)).toBe(data);
    await page.emulateMedia({ forcedColors: null });
    expect(await failing("")).toBe(0);
    expect(await without(page, ".block")).toBe(1);
    expect(await failing("a block without a border")).toBe(coloured.length);
    expect(await without(page, ".data")).toBe(1);
    expect(await failing("the page's own background")).toBe(coloured.length);
    expect(await failing("a mark that is not on every line")).toBe(data);
    watcher.clean();
  });
}

test("a text with no place to break and no line feed breaks anywhere, in the page's own lines too", async ({ page, origin, watcher }) => {
  expectOperator(watcher, origin, [], Object.values(PATHS));
  const screen = await shown(page, origin, "queue", hostile("queue", "W".repeat(1500)));
  await expect(screen.locator(".place .data").first()).toBeVisible();
  expect(await screen.locator(".place .block").count()).toBe(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  watcher.clean();
});
