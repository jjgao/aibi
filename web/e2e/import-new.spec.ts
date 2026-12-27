/**
 * The import of a file as a new dataset through the operator's own screen (D474, R88), on the real server, in both
 * builds: `docs/ui-scenarios.md`'s S22 and S23 (a CSV, its dataset then in the catalogue) and S36 (a workbook, each
 * sheet that is not empty a table). Held here, and nowhere else: that what the confirmation says readers will see is
 * what the public tools and the catalogue then give anyone, a hidden sheet, row and column and the names of what the
 * import leaves out included; that the whole of it is above its button and within the page at 320 pixels; that it is
 * done by the keyboard; and that an import whose answer a cut connection loses is told as one of which nothing is
 * known, from a list that says it may lack it, and is there once when the list is read again.
 *
 * The one step no keyboard here can make is the browser's own dialog for the file, which Playwright answers.
 */
import { createHash } from "node:crypto";

import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { workbookOf, zipOf } from "./archives";
import { CutProxy } from "./cut-proxy";
import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, noSecrets, record, unlock, unlocked } from "./operator-kit";
import { seenProblems } from "./seen";
import { curatorToken, servers } from "./servers";
import { headers } from "./session-kit";

const NAME = "e2e import operator";
const ENTRY = "Import a file as a new dataset…";
const SEND = "Send the file, import it and publish it";
const DONE = "The file was imported, and its release is published";
const LACKS = "so it may lack that import's dataset";

/** An id of this run's own: a server outlives a run that is tried again. */
const stamped = (name: string): string => `${name}_${Date.now().toString(36)}`;

const button = (page: Page, name: string): Locator => page.getByRole("button", { name, exact: true });
const form = (page: Page): Locator => page.getByRole("group", { name: "Import a file as a new dataset", exact: true });
const asking = (page: Page): Locator => page.getByRole("group", { name: /^Import this file as the new dataset .*\?$/u });
const fate = (page: Page): Locator => page.locator(".fate");
const list = (page: Page): Locator => page.locator('section[aria-label="datasets"]');
const FIELDS = { file: /^The file: one/u, dataset: /^Id of the new dataset/u, original: /^The file's name for the server/u, name: /^Name of the dataset/u } as const;
const field = (page: Page, which: keyof typeof FIELDS): Locator => page.getByLabel(FIELDS[which]);

const paths = (dataset: string, extension: string): string[] => [`/operator/datasets/${dataset}`, `/operator/datasets/${dataset}/uploads?extension=${extension}`, `/operator/datasets/${dataset}/import`];

async function atList(page: Page, origin: string): Promise<void> {
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
}

/** The form filled in and the confirmation asked for. */
async function asked(page: Page, file: { readonly name: string; readonly buffer: Buffer }, dataset: string): Promise<void> {
  await button(page, ENTRY).click();
  await field(page, "file").setInputFiles({ ...file, mimeType: "application/octet-stream" });
  await field(page, "dataset").fill(dataset);
  await button(page, "Show what will be sent…").click();
  await expect(button(page, SEND)).toBeVisible();
}

/** What a public tool gives anyone, with no token. */
async function open(request: APIRequestContext, origin: string, tool: string, given: Readonly<Record<string, unknown>>): Promise<string> {
  const answer = await api(request, "POST", `${origin}/api/tools/${tool}`, { headers: { "Content-Type": "application/json", "Sec-Fetch-Site": "same-origin" }, data: JSON.stringify(given) });
  const text = await answer.text();
  expect(answer.status(), text.slice(0, 500)).toBe(200);
  return text;
}

/** The names of a dataset's tables, as anyone reads them. */
const tablesOf = (described: string): unknown[] => (JSON.parse(described) as { tables: { label: { data?: string } }[] }).tables.map(({ label }) => label.data);

test("a CSV is imported by the keyboard, all that is sent and made public above its button at 320 pixels too, and the catalogue then shows its release", async ({ page, context, origin, watcher, request }) => {
  const dataset = stamped("grove");
  const consoled = consoleOf(page);
  const recorded = record(context);
  expectOperator(watcher, origin, [], paths(dataset, "csv"));
  await atList(page, origin);
  await button(page, ENTRY).press("Enter");
  await expect(form(page).getByRole("heading").first()).toBeFocused();
  await expect(form(page)).toContainText("An import is published as soon as it is done: readers can see the dataset then.");
  await page.keyboard.press("Tab");
  await expect(field(page, "file")).toBeFocused();
  const buffer = Buffer.from("tree_id,height_m\noak,3\nelm,5\nash,8\n");
  await field(page, "file").setInputFiles({ name: "Ada's private plot 7.CSV", mimeType: "text/csv", buffer });
  await expect(field(page, "original")).toHaveValue("Ada's private plot 7");
  await field(page, "file").focus();
  await page.keyboard.press("Tab");
  await expect(field(page, "dataset")).toBeFocused();
  await page.keyboard.type(dataset);
  await page.keyboard.press("Tab");
  await expect(field(page, "original")).toBeFocused();
  await page.keyboard.press("ControlOrMeta+a");
  await page.keyboard.type("Trees of 2026");
  await page.keyboard.press("Tab");
  await expect(field(page, "name")).toBeFocused();
  await page.keyboard.type("The grove");
  await page.keyboard.press("Tab");
  await expect(button(page, "Show what will be sent…")).toBeFocused();
  await page.keyboard.press("Enter");

  await expect(asking(page).getByRole("heading").first()).toBeFocused();
  const digest = createHash("sha256").update(buffer).digest("hex");
  for (const words of [dataset, "Ada's private plot 7.CSV", `${String(buffer.length)} bytes`, "Trees of 2026.csv", "The dataset gets one table, which takes this name. Readers see it.", "The grove", NAME, "published at once: readers see it", "the ids of its rows", "SHA-256", "The import sets no limit on what readers see."]) {
    await expect(asking(page)).toContainText(words);
  }
  const wide = page.viewportSize() ?? { width: 1280, height: 720 };
  for (const width of [wide.width, 320]) {
    await page.setViewportSize({ width, height: wide.height });
    const at = (await button(page, SEND).boundingBox())?.y ?? 0;
    const items = await asking(page).locator(".item").all();
    expect(items.length).toBeGreaterThan(11);
    for (const item of items) {
      const box = await item.boundingBox();
      expect((box?.y ?? Infinity) + (box?.height ?? Infinity)).toBeLessThanOrEqual(at);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    // The form and the confirmation show what their DOM holds (`seen.ts`).
    expect(await seenProblems(page.locator("main"), "operator")).toEqual([]);
  }
  await page.setViewportSize(wide);
  expect((await recorded.all()).filter(({ method }) => method === "POST")).toEqual([]);

  await page.keyboard.press("Tab");
  await expect(button(page, SEND)).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(fate(page)).toContainText(DONE);
  await expect(fate(page).getByRole("heading").first()).toBeFocused();
  await expect(fate(page)).toContainText(/Published as release @1 · manifest sha256:[0-9a-f]{64}/u);
  expect(await seenProblems(page.locator("main"), "operator")).toEqual([]);
  await expect(form(page)).toHaveCount(0);
  await expect(list(page)).toContainText(LACKS);
  await expect(button(page, ENTRY)).toHaveCount(0);
  await expect(button(page, `Open ${dataset}`)).toHaveCount(0);
  // The page's own two requests, and nothing of the name that was changed in either.
  const records = await recorded.all();
  const sent = records.filter(({ method }) => method === "POST");
  expect(sent.map(({ url }) => url.slice(origin.length))).toEqual(paths(dataset, "csv").slice(1));
  expect(JSON.parse(sent[1]?.body ?? "null")).toEqual({ source: { upload: `${digest}.csv` }, original_name: "Trees of 2026.csv", name: "The grove" });
  checkCredentials(records, origin, curatorToken());
  // The way on is the dataset, whose place has its queue.
  await fate(page).getByRole("button", { name: "Read the dataset again" }).press("Enter");
  await expect(page.locator('section[aria-label="dataset"] .release')).toHaveCount(1);
  await expect(page.locator('section[aria-label="dataset"]').getByRole("button", { name: "Queue", exact: true })).toBeVisible();
  await noSecrets(page, consoled, [curatorToken(), ...records.flatMap((one) => one.headers["aibi-csrf"] ?? [])]);

  // What anyone reads of it: the names said, the file's digest and nothing of the name on the person's disk.
  const described = await open(request, origin, "describe_dataset", { dataset });
  expect(tablesOf(described)).toEqual(["Trees of 2026"]);
  expect(described).toContain(digest);
  expect(described).not.toContain("private");
  // And in the catalogue.
  await page.goto(`${origin}/`);
  const hit = page.locator("section.hit", { hasText: `Dataset ${dataset}, release` });
  await expect(hit).toContainText("@1");
  await hit.getByRole("link", { name: "The grove", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: `Dataset ${dataset}` })).toBeVisible();
  await expect(page.locator("main")).toContainText("Table trees_of_2026 (Trees of 2026)");
  await expect(page.locator("main")).toContainText("Disclosure: none (no minimum cell count applies).");
  await expect(page.locator("main")).toContainText("height_m");
  watcher.clean();
});

test("a workbook: each sheet that is not empty is a table that readers see, a hidden sheet, row and column too, and the empty one's name", async ({ page, origin, watcher, request }) => {
  const dataset = stamped("plots");
  expectOperator(watcher, origin, [], paths(dataset, "xlsx"));
  await atList(page, origin);
  const buffer = workbookOf({
    Trees: { rows: [["tree_id", "note_shown", "note_hidden"], ["oak", "a", "in a hidden column"], ["row_hidden", "b", "c"]], hiddenRow: 3, hiddenColumn: 3 },
    Salaries: { rows: [["person_id", "pay"], ["p1", "3"], ["p2", "5"]], hidden: true },
    Nothing: { rows: [] },
  });
  await asked(page, { name: "Plots.xlsx", buffer }, dataset);
  await expect(asking(page)).toContainText("Each sheet that is not empty becomes a table named after the sheet, hidden sheets, rows and columns included. Readers see the names of all its sheets.");
  await button(page, SEND).click();
  await expect(fate(page)).toContainText(DONE);
  await expect(fate(page)).toContainText("Nothing");
  const described = await open(request, origin, "describe_dataset", { dataset });
  expect(tablesOf(described).sort()).toEqual(["Salaries", "Trees"]);
  const { tables } = JSON.parse(described) as { tables: { label: { data: string }; rows: { count: number } }[] };
  expect(tables.map(({ rows }) => rows.count)).toEqual([2, 2]);
  expect(described).toContain("note_hidden");
  expect(await open(request, origin, "curation_queue", { dataset })).toContain("Nothing");
  watcher.clean();
});

test("an archive: each file that is read is a table, and readers see the names of those left out", async ({ page, origin, watcher, request }) => {
  const dataset = stamped("archive");
  expectOperator(watcher, origin, [], paths(dataset, "zip"));
  await atList(page, origin);
  const buffer = zipOf({ "trees.csv": "tree_id\noak\nelm\n", "notes for Bo.docx": "x", "sheets.xlsx": workbookOf({ Harvests: { rows: [["harvest_id"], ["h1"], ["h2"]], hidden: true } }) });
  await asked(page, { name: "All of it.zip", buffer }, dataset);
  await expect(asking(page)).toContainText("Readers see the names of all of them, of files left out too.");
  await button(page, SEND).click();
  await expect(fate(page)).toContainText(DONE);
  await expect(fate(page)).toContainText("notes for Bo.docx");
  expect(tablesOf(await open(request, origin, "describe_dataset", { dataset })).sort()).toEqual(["sheets Harvests", "trees"]);
  expect(await open(request, origin, "curation_queue", { dataset })).toContain("notes for Bo.docx");
  watcher.clean();
});

test("a dataset made since the list was read: the server refuses the import, the page says so, and the list read again shows it", async ({ page, origin, watcher, request, bundle }) => {
  const dataset = stamped("taken");
  const { port } = servers().bundles[bundle];
  const [, , made = ""] = paths(dataset, "csv");
  expectOperator(watcher, origin, [[made, 409]], paths(dataset, "csv"));
  await atList(page, origin);
  await asked(page, { name: "trees.csv", buffer: Buffer.from("tree_id\noak\n") }, dataset);
  // Another operator imports under the same id meanwhile.
  const other = `http://127.0.0.1:${String(port)}/operator/datasets/${dataset}`;
  const uploaded = await api(request, "POST", `${other}/uploads?extension=csv`, { headers: { ...headers(), "Content-Type": "application/octet-stream" }, data: Buffer.from("theirs\n1\n") });
  const { upload } = (await uploaded.json()) as { upload: string };
  expect((await api(request, "POST", `${other}/import`, { headers: headers(), data: { source: { upload } } })).status()).toBe(200);
  await button(page, SEND).click();
  await expect(fate(page)).toContainText("The server refused this import");
  await expect(list(page)).toContainText(LACKS);
  await list(page).getByRole("button", { name: "Read again", exact: true }).click();
  await expect(button(page, `Open ${dataset}`)).toBeVisible();
  await expect(list(page)).not.toContainText(LACKS);
  // The id is taken now, and is not offered.
  await button(page, ENTRY).click();
  await field(page, "file").setInputFiles({ name: "trees.csv", mimeType: "text/csv", buffer: Buffer.from("tree_id\noak\n") });
  await field(page, "dataset").fill(dataset);
  await button(page, "Show what will be sent…").click();
  await expect(form(page).getByRole("alert")).toHaveText("Not offered: the list has a dataset with this id already. Give another id.");
  expect(await open(request, origin, "describe_dataset", { dataset })).toContain("theirs");
  watcher.clean();
});

test("a dataset whose every release was withdrawn since the list was read: the server refuses the import, nothing is published, and the list read again sends the person to the command line (D472)", async ({ page, origin, watcher, request, bundle }) => {
  const dataset = stamped("gone_since");
  const { port } = servers().bundles[bundle];
  const [, , made = ""] = paths(dataset, "csv");
  expectOperator(watcher, origin, [[made, 409]], paths(dataset, "csv"));
  await atList(page, origin);
  await asked(page, { name: "trees.csv", buffer: Buffer.from("tree_id\noak\n") }, dataset);
  // Another operator imports under the same id meanwhile, and withdraws what they imported.
  const other = `http://127.0.0.1:${String(port)}/operator/datasets/${dataset}`;
  const uploaded = await api(request, "POST", `${other}/uploads?extension=csv`, { headers: { ...headers(), "Content-Type": "application/octet-stream" }, data: Buffer.from("theirs\n1\n") });
  const { upload } = (await uploaded.json()) as { upload: string };
  const published = await api(request, "POST", `${other}/import`, { headers: headers(), data: { source: { upload } } });
  const { manifest } = (await published.json()) as { manifest: string };
  expect((await api(request, "POST", `${other}/withdraw`, { headers: headers(), data: { release: manifest } })).status()).toBe(200);
  // The words the page has to show, from the same import asked of the server directly: the browser may have let go of
  // the body of its own answer by the time a test asks for it.
  const refused = await api(request, "POST", `${other}/import`, { headers: headers(), data: { source: { upload } } });
  expect(refused.status()).toBe(409);
  const { refusals } = (await refused.json()) as { refusals: { code: string; path: string; message: { text?: string }[] }[] };
  expect(refusals.map(({ code, path }) => [code, path])).toEqual([["PROTECTION_LOST", "/after_withdrawal"]]);
  await button(page, SEND).click();
  await expect(fate(page)).toContainText("The server refused this import");
  await expect(fate(page)).toContainText(refusals[0]?.message[0]?.text?.trim() ?? "no words");
  await expect(fate(page)).not.toContainText(DONE);
  const state = (await (await api(request, "GET", other, { headers: headers() })).json()) as { labels: { status: string }[] };
  expect(state.labels.map(({ status }) => status)).toEqual(["withdrawn"]);
  // Refused, this import made nothing that the list lacks; read again, the list has the id.
  await list(page).getByRole("button", { name: "Read again", exact: true }).click();
  await expect(button(page, `Open ${dataset}`)).toBeVisible();
  await button(page, ENTRY).click();
  await field(page, "file").setInputFiles({ name: "trees.csv", mimeType: "text/csv", buffer: Buffer.from("tree_id\noak\n") });
  await field(page, "dataset").fill(dataset);
  await button(page, "Show what will be sent…").click();
  await expect(form(page).getByRole("alert")).toContainText("every release of it was withdrawn. Give another id, or import it again from the command line.");
  watcher.clean();
});

test("a connection cut as the import is answered: nothing is known of it, the list says that it may lack the dataset, and read again it has it, published once", async ({ page, watcher, request, bundle }) => {
  test.setTimeout(90_000);
  const served = servers().bundles[bundle];
  const dataset = stamped("cut");
  const [state = "", upload = "", made = ""] = paths(dataset, "csv");
  const proxy = await CutProxy.to(served.port, headers());
  try {
    const { origin } = proxy;
    watcher.expect(`${origin}/favicon.ico`, 404);
    // The browser sends it again by itself, and the server says that it was sent already (D477).
    expectOperator(watcher, origin, [[made, 409]], [state, upload, made]);
    await atList(page, origin);
    await asked(page, { name: "trees.csv", buffer: Buffer.from("tree_id\noak\nelm\n") }, dataset);
    proxy.cut(made, "answered");
    await button(page, SEND).click();
    await expect(fate(page)).toContainText("Nothing is known of this import.");
    await expect(fate(page)).not.toContainText(DONE);
    await expect(list(page)).toContainText(LACKS);
    await expect(button(page, ENTRY)).toHaveCount(0);
    expect(proxy.posts).toEqual([200, 200, 409]);
    await list(page).getByRole("button", { name: "Read again", exact: true }).click();
    await expect(button(page, `Open ${dataset}`)).toBeVisible();
    await expect(button(page, ENTRY)).toBeVisible();
    const found = (await (await api(request, "GET", `${served.origin}${state}`, { headers: headers() })).json()) as { labels: unknown[] };
    expect(found.labels).toHaveLength(1);
    watcher.clean();
  } finally {
    await proxy.end();
  }
});
