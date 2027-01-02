/**
 * A release withdrawn in the browser (D490, R102a), on the real server, against the real command line and the public tools.
 * Held here, and nowhere else: that what the page says a withdrawal would change of what is hidden, which words come
 * back and that the notes of an import do, is what the public tools serve otherwise once it is made, to who names no
 * release, and that who names another is served what they were; that it is refused once the dataset has other releases
 * than the page showed; that every label shown goes, where a re-import gave one release two; that one cut on its way or
 * locked is told as neither made nor refused, with what finds it out, and is made once; and that the way to the command
 * line works as its sentence says.
 */
import { mkdirSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";

import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { CutProxy } from "./cut-proxy";
import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, listings, noSecrets, pageTexts, record, SHELL, status, unlock, unlocked } from "./operator-kit";
import { curatorToken, type Served, servers } from "./servers";
import { CommandLine, commandsOf, headers } from "./session-kit";

const NAME = "e2e withdraw operator";

const TOLD = {
  done: "The release was withdrawn, with every label it had.",
  out: "The withdrawal is being sent. Nothing is known of it yet.",
  gone: "The server refused this withdrawal, so this request withdrew nothing: a release of the dataset was published or withdrawn since this page asked what the withdrawal would change. The release may be withdrawn already, by an earlier request of yours or by another operator. Read the dataset again.",
  unknown:
    "Nothing is known of this withdrawal: it may have been made, and if not, the request may still arrive and make it. Read the dataset again. If the release with the manifest below is withdrawn there, nothing is left to do: this request did it, or another. If it is published there, it can be withdrawn again from there, which is safe: once a release of the dataset was published or withdrawn, this request withdraws nothing more.",
  locked:
    "A withdrawal of a release was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the release is withdrawn there, nothing is left to do: this request did it, or another. If it is published there, it can be withdrawn again from there, which is safe: once a release of the dataset was published or withdrawn, this request withdraws nothing more.",
  none: "No release is left.",
} as const;

const NOTES = "The curation queue then takes its notes of the import from the release served next, and may list some that it does not list for this one.";

interface Label {
  readonly label: number;
  readonly manifest: string;
  readonly status: string;
}

// Its own server: one works out one such preview at a time, and another file's test would take the place by chance (D466).
test.use({
  origin: async ({ bundle }, use) => {
    await use(servers().withdrawals[bundle].origin);
  },
});

const routes = (dataset: string): string[] => ["", "/withdraw"].map((end) => `/operator/datasets/${dataset}${end}`);
const button = (page: Page, name: string): Locator => page.getByRole("button", { name, exact: true });
const ask = (page: Page, label: number): Locator => button(page, `Withdraw release @${String(label)}…`);
const place = (page: Page): Locator => page.locator('section[aria-label="what a withdrawal would change"]');
const confirmation = (page: Page, dataset: string): Locator => page.getByRole("group", { name: `Withdraw this release of the dataset ${dataset}?`, exact: true });
const send = (page: Page): Locator => button(page, "Withdraw this release");
const fate = (page: Page): Locator => page.getByRole("group", { name: /^Withdrawal of a release/u });
const releases = (page: Page): Locator => page.locator('section[aria-label="dataset"] .release');

const ROWS = "id,label\n1,a\n2,b\n3,c\n";
const SHORT = "id,label\n1,a\n";

/** A directory on the server with the items' file, for an import or a re-import. */
function source(served: Served, name: string, rows: string): string {
  const at = path.join(path.dirname(path.dirname(served.db)), "imports", name);
  mkdirSync(at, { recursive: true });
  writeFileSync(path.join(at, "items.csv"), rows);
  return at;
}

let line: CommandLine;
const session = (dataset: string, ...edits: readonly Readonly<Record<string, unknown>>[]): void => {
  line.run(["session", "open", dataset]);
  line.run(["session", "change", dataset, "-"], JSON.stringify({ edits }));
  line.run(["session", "publish", dataset]);
};
const label = (value: string): Readonly<Record<string, unknown>> => ({ op: "set", descriptor: "items", pointer: "/label", value });

async function labelsOf(request: APIRequestContext, origin: string, dataset: string): Promise<readonly Label[]> {
  return ((await (await api(request, "GET", `${origin}/operator/datasets/${dataset}`, { headers: headers() })).json()) as { labels: readonly Label[] }).labels;
}

/** What a public client without a token is served of the items: of the release named, or of none. */
async function served(request: APIRequestContext, origin: string, dataset: string, release: number | null = null): Promise<unknown> {
  const answer = await api(request, "POST", `${origin}/api/tools/describe_dataset`, { data: { dataset, ...(release === null ? {} : { release }) } });
  if (answer.status() !== 200) {
    return ((await answer.json()) as { refusals: { code: string }[] }).refusals.map(({ code }) => code);
  }
  const { tables, release: named } = (await answer.json()) as { release: { label: number; manifest: string }; tables: { id: string; label?: unknown; rows: { count: unknown } }[] };
  const items = tables.find(({ id }) => id === "items");
  return { rows: items?.rows.count ?? null, label: JSON.stringify(items?.label ?? null), release: named.label, manifest: named.manifest };
}

async function atDataset(page: Page, origin: string, dataset: string): Promise<void> {
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
  await button(page, `Open ${dataset}`).click();
  await expect(releases(page).first()).toBeVisible();
}

test.beforeEach(({ origin }) => {
  line = new CommandLine(origin);
});

test.afterEach(() => {
  line.end();
});

test("the latest release is withdrawn by the keyboard alone, with everything of it above its button; the public tools serve then what the page said, and the other releases what they served", async ({ page, context, origin, bundle, watcher, request }) => {
  const DATASET = "keyboard";
  line.run(["import", DATASET, source(servers().withdrawals[bundle], DATASET, ROWS)]);
  session(DATASET, { op: "set", descriptor: "dataset", pointer: "/fields/disclosure", value: { min_cell_count: 2 } }, label("Of <b>Jane Roe</b>"));
  session(DATASET, { op: "set", descriptor: "items", pointer: "/fields/withhold_under_k", value: true }, label("Things"), { op: "set", descriptor: "items.id", pointer: "/fields/range", value: { min: 1, max: 3 } }, { op: "set", descriptor: "items.id", pointer: "/label", value: "Number" });
  const before = await labelsOf(request, origin, DATASET);
  const [first, second] = [await served(request, origin, DATASET, 1), await served(request, origin, DATASET, 2)];
  expect(await served(request, origin, DATASET)).toMatchObject({ rows: null, release: 3 });

  const consoled = consoleOf(page);
  const recorded = record(context);
  expectOperator(watcher, origin, [], routes(DATASET));
  listings(watcher, context);
  await atDataset(page, origin, DATASET);
  await ask(page, 3).press("Enter");
  // The place's heading has the focus, and the confirmation is there.
  await expect(place(page).getByRole("heading", { level: 2 })).toBeFocused();
  const asked = confirmation(page, DATASET);
  await expect(send(page)).toBeVisible();
  const hidden = asked.getByRole("region", { name: "What is hidden, before and after" });
  await expect(hidden.locator(".item")).toHaveText([
    "Before is this release, the latest published one. After is the one served next, which readers who name no release are then served.",
    /^\s*These tables are set to be withheld \(withhold_under_k\) before, and not after\. What that hides of them may be shown:$/u,
    "Table: items",
    /^\s*These may be counted otherwise after, /u,
    "Descriptor: items.id",
    "min_cell_count before: 2",
    "min_cell_count after: 2",
    "Row ids before: allowed",
    "Row ids after: allowed",
  ]);
  // The notes of the import are the same: a session changes none.
  await expect(asked).not.toContainText(NOTES);
  for (const words of ["Label: @3", before[2]?.manifest ?? "none", before[1]?.manifest ?? "none", "Afterwards: @2", "Readers are then served what the release served next says, also where that was corrected or taken out since:", "This cannot be undone", "If somebody is to be erased, do not withdraw first", NAME]) {
    await expect(asked).toContainText(words);
  }
  // A descriptor that may be counted otherwise is among those of which something else is said, too.
  await expect(asked.getByRole("region", { name: "What else is served otherwise afterwards" }).locator(".item", { hasText: "items" })).toHaveText(["Descriptor: items", "Descriptor: items.id"]);
  // Cancelled, nothing was sent, and the dataset is there again.
  await asked.getByRole("button", { name: "Cancel" }).press("Enter");
  await ask(page, 3).press("Enter");
  await expect(send(page)).toBeVisible();
  const wide = page.viewportSize() ?? { width: 1280, height: 720 };
  for (const width of [wide.width, 320]) {
    await page.setViewportSize({ width, height: wide.height });
    const at = (await send(page).boundingBox())?.y ?? 0;
    for (const part of await asked.locator("section, .item").all()) {
      const box = await part.boundingBox();
      expect((box?.y ?? Infinity) + (box?.height ?? Infinity)).toBeLessThanOrEqual(at);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  expect(await labelsOf(request, origin, DATASET)).toEqual(before);

  await send(page).press("Enter");
  await expect(fate(page).getByRole("status")).toHaveText(TOLD.done);
  await expect(fate(page).getByRole("heading")).toBeFocused();
  await expect(fate(page)).toContainText(before[2]?.manifest ?? "none");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);

  // Who names no release is served @2 as it was, its rows and its words; the others are as they were, and @3 is refused.
  expect(await labelsOf(request, origin, DATASET)).toEqual(before.map((one) => (one.label === 3 ? { ...one, status: "withdrawn" } : one)));
  expect(second).toMatchObject({ rows: 3, release: 2, label: expect.stringContaining("Jane Roe") });
  expect([await served(request, origin, DATASET), await served(request, origin, DATASET, 1), await served(request, origin, DATASET, 2), await served(request, origin, DATASET, 3)]).toEqual([second, first, second, ["RELEASE_WITHDRAWN"]]);

  await fate(page).getByRole("button", { name: "Read the dataset again" }).press("Enter");
  await expect(releases(page).filter({ hasText: before[2]?.manifest ?? "none" })).toContainText("withdrawn");
  await expect(page.getByRole("button", { name: /^Withdraw release/u })).toHaveText(["Withdraw release @2…", "Withdraw release @1…"]);
  const records = await recorded.all();
  checkCredentials(records, origin, curatorToken());
  const bodies = records.filter(({ method, url }) => method === "POST" && url.startsWith(`${origin}/operator/datasets/`)).map(({ url, body }) => [url.slice(url.lastIndexOf("/")), Object.keys(JSON.parse(body ?? "{}") as object), (JSON.parse(body ?? "{}") as Record<string, unknown>)["release"]]);
  expect(bodies).toEqual([["/withdraw", ["release", "state"], before[2]?.manifest]]);
  await noSecrets(page, consoled, [curatorToken(), ...records.flatMap((sent) => sent.headers["aibi-csrf"] ?? [])]);
  watcher.clean();
});

test("two labels of one release, by a re-import of an earlier file, are both shown and both go; and of the last release the page says that none is left, and then offers none", async ({ page, context, origin, bundle, watcher, request }) => {
  const DATASET = "twice";
  const at = servers().withdrawals[bundle];
  line.run(["import", DATASET, source(at, DATASET, ROWS)]);
  // A file that the import skips, and that is taken out since: its name is in a note of @2 alone.
  const skipped = path.join(source(at, DATASET, SHORT), "Jane Roe <left>.docx");
  writeFileSync(skipped, "x");
  line.run(["reimport", DATASET, source(at, DATASET, SHORT)]);
  rmSync(skipped);
  line.run(["reimport", DATASET, source(at, DATASET, ROWS)]);
  const noted = async (): Promise<boolean> => (await (await api(request, "POST", `${origin}/api/tools/curation_queue`, { data: { dataset: DATASET } })).text()).includes("Jane Roe <left>.docx");
  expect(await noted()).toBe(false);
  const [one, two, three] = await labelsOf(request, origin, DATASET);
  expect(three?.manifest).toBe(one?.manifest);
  expectOperator(watcher, origin, [], routes(DATASET));
  listings(watcher, context);
  await atDataset(page, origin, DATASET);
  await ask(page, 1).click();
  const asked = confirmation(page, DATASET);
  for (const words of ["Label: @1", "Label: @3", "Afterwards: @2", two?.manifest ?? "none", "The rows of these tables are stored otherwise", NOTES]) {
    await expect(asked).toContainText(words);
  }
  await send(page).click();
  await expect(fate(page).getByRole("status")).toHaveText(TOLD.done);
  expect((await labelsOf(request, origin, DATASET)).map(({ status: is }) => is)).toEqual(["withdrawn", "published", "withdrawn"]);
  expect(await served(request, origin, DATASET)).toMatchObject({ rows: 1, release: 2 });
  expect(await noted()).toBe(true);

  await fate(page).getByRole("button", { name: "Read the dataset again" }).click();
  await ask(page, 2).click();
  await expect(asked).toContainText(TOLD.none);
  await expect(asked).not.toContainText(NOTES);
  await expect(asked.getByRole("region", { name: "What is hidden, before and after" })).toHaveCount(0);
  await send(page).click();
  // The one before may stand beside it until this one is done: each names its own release.
  const last = fate(page).filter({ hasText: two?.manifest ?? "none" });
  await expect(last.getByRole("status")).toHaveText(TOLD.done);
  expect(await served(request, origin, DATASET)).toEqual(["UNKNOWN_RELEASE"]);
  await last.getByRole("button", { name: "Read the dataset again" }).click();
  await expect(releases(page)).toHaveCount(3);
  await expect(page.getByRole("button", { name: /^Withdraw release/u })).toHaveCount(0);
  watcher.clean();
});

test("a release published between showing and pressing: the withdrawal is refused, and nothing is withdrawn; with a session open the dataset offers none", async ({ page, context, origin, bundle, watcher, request }) => {
  const DATASET = "moved";
  line.run(["import", DATASET, source(servers().withdrawals[bundle], DATASET, ROWS)]);
  session(DATASET, label("Second"));
  const withdraw = `/operator/datasets/${DATASET}/withdraw`;
  expectOperator(watcher, origin, [[withdraw, 409]], routes(DATASET));
  listings(watcher, context);
  await atDataset(page, origin, DATASET);
  await ask(page, 2).click();
  await expect(send(page)).toBeVisible();
  session(DATASET, label("Third"));
  const before = await labelsOf(request, origin, DATASET);
  await send(page).click();
  await expect(fate(page).getByRole("status")).toHaveText(TOLD.gone);
  await expect(fate(page)).toContainText("The request was refused.");
  expect(await labelsOf(request, origin, DATASET)).toEqual(before);
  line.run(["session", "open", DATASET]);
  await fate(page).getByRole("button", { name: "Read the dataset again" }).click();
  await expect(releases(page)).toHaveCount(3);
  await expect(page.getByRole("button", { name: /^Withdraw release/u })).toHaveCount(0);
  watcher.clean();
});

test("a withdrawal whose connection is cut is told as unknown where it was made, with the manifest that finds it, and as done where it never arrived; it is made once", async ({ page, context, bundle, watcher, request }) => {
  const at = servers().cuts[bundle].withdraws;
  const DATASET = "withdraws";
  const proxy = await CutProxy.to(at.port, headers());
  line.end();
  line = new CommandLine(at.origin);
  try {
    const { origin } = proxy;
    const withdraw = `/operator/datasets/${DATASET}/withdraw`;
    watcher.expect(`${origin}/favicon.ico`, 404);
    // The browser sends it again by itself (D477), and the server refuses that one: it made the first.
    expectOperator(watcher, origin, [[withdraw, 409]], routes(DATASET));
    listings(watcher, context);
    session(DATASET, label("Second"));
    session(DATASET, label("Third"));
    await atDataset(page, origin, DATASET);
    for (const [release, cut, told, answers] of [
      [3, "idle", TOLD.done, [null, 200]],
      [2, "answered", TOLD.unknown, [200, 409]],
    ] as const) {
      const manifest = (await labelsOf(request, at.origin, DATASET)).find((one) => one.label === release)?.manifest ?? "none";
      await ask(page, release).click();
      await expect(send(page)).toBeVisible();
      proxy.cut(withdraw, cut);
      await send(page).click();
      // The notice of the one before stands beside an unknown one: each names its own release.
      const notice = fate(page).filter({ hasText: manifest });
      await expect(notice.getByRole("status"), cut).toHaveText(told);
      expect(proxy.posts, cut).toEqual(answers);
      // What it says to look for is there: the release is withdrawn, and not offered again.
      await notice.getByRole("button", { name: "Read the dataset again" }).click();
      await expect(releases(page).filter({ hasText: manifest })).toContainText("withdrawn");
      await expect(ask(page, release)).toHaveCount(0);
      await expect(ask(page, 1)).toBeVisible();
    }
    expect((await labelsOf(request, at.origin, DATASET)).map(({ status: is }) => is)).toEqual(["published", "withdrawn", "withdrawn"]);
    watcher.clean();
  } finally {
    await proxy.end();
  }
});

test("a lock while a withdrawal is out: nothing of it is known or left on the page, and the dataset says what became of it", async ({ page, context, origin, bundle, watcher, request }) => {
  const DATASET = "locked";
  line.run(["import", DATASET, source(servers().withdrawals[bundle], DATASET, ROWS)]);
  const [only] = await labelsOf(request, origin, DATASET);
  const withdraw = `${origin}/operator/datasets/${DATASET}/withdraw`;
  expectOperator(watcher, origin, [], routes(DATASET));
  listings(watcher, context);
  await atDataset(page, origin, DATASET);
  await ask(page, 1).click();
  let reached = (): void => undefined;
  const arrived = new Promise<void>((resolve) => (reached = resolve));
  let release = (): void => undefined;
  const released = new Promise<void>((resolve) => (release = resolve));
  await page.route(withdraw, async (route) => {
    const answer = await route.fetch();
    reached();
    await released;
    try {
      await route.fulfill({ response: answer });
    } catch {
      // the lock ended the request: the case under test
    }
  });
  await send(page).click();
  await arrived;
  await expect(fate(page).getByRole("status")).toHaveText(TOLD.out);
  await button(page, "Forget the token").click();
  await expect(status(page)).toHaveText(SHELL.forgotten);
  await expect(page.getByText(TOLD.locked)).toBeVisible();
  const left = (await pageTexts(page)).texts.join("\n");
  for (const text of [`dataset ${DATASET}`, NAME, only?.manifest ?? "none"]) {
    expect(left.split(text).length - 1, text).toBe(0);
  }
  release();
  await page.unroute(withdraw);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
  await button(page, `Open ${DATASET}`).click();
  await expect(page.getByText(TOLD.locked)).toBeVisible();
  await expect(releases(page).filter({ hasText: only?.manifest ?? "none" })).toContainText("withdrawn");
  watcher.clean();
});

test("where one confirmation cannot show all of it, no withdrawal is offered, and the way to the command line withdraws the release, run as it is given", async ({ page, context, origin, bundle, watcher, request }) => {
  const DATASET = "listed";
  line.run(["import", DATASET, source(servers().withdrawals[bundle], DATASET, ROWS)]);
  session(DATASET, label("Second"));
  expectOperator(watcher, origin, [], routes(DATASET));
  listings(watcher, context);
  // The server's own answer, with more descriptors named than one confirmation shows.
  await page.route(`${origin}/operator/datasets/${DATASET}/withdrawal?*`, async (route) => {
    const answer = await route.fetch();
    await route.fulfill({ response: answer, json: { ...((await answer.json()) as object), described: Array.from({ length: 1_001 }, (_, index) => `items.c${String(index)}`) } });
  });
  await atDataset(page, origin, DATASET);
  await ask(page, 2).click();
  await expect(place(page)).toContainText("is more than this page shows for one confirmation");
  await expect(send(page)).toHaveCount(0);
  const commands = await commandsOf(place(page));
  const [, two] = await labelsOf(request, origin, DATASET);
  expect(commands).toEqual([`aibi withdraw ${DATASET} ${two?.manifest ?? "none"} --preview`]);
  const printed = line.run((commands[0] ?? "").split(" ").slice(1));
  expect(printed).toContain("This cannot be undone");
  expect((await labelsOf(request, origin, DATASET)).map(({ status: is }) => is)).toEqual(["published", "published"]);
  line.run(line.ending(printed, `aibi withdraw ${DATASET} ${two?.manifest ?? "none"} --state`));
  expect((await labelsOf(request, origin, DATASET)).map(({ status: is }) => is)).toEqual(["published", "withdrawn"]);
  watcher.clean();
});
