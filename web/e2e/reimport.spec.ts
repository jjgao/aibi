/**
 * The import of a file as the next release of a dataset that is there, through the operator's own screen (D475, R88a), on the
 * real server, in both builds: `docs/ui-scenarios.md`'s S40 (a zip without one of its tables). Held here, and nowhere else: that
 * the release which readers are then served is the one that the confirmation tells of, with the table gone; that the one table of a
 * release is found again under its own name by a file that a browser renamed, and is not where the person says so; that a release
 * published since is not replaced; that a question of the server's publishes nothing, and that the command which the page names
 * answers it; that a cut connection and a lock are told as what they are; and that it is done by the keyboard, at 320 pixels.
 */
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { zipOf } from "./archives";
import { CutProxy } from "./cut-proxy";
import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, noSecrets, record, unlock, unlocked } from "./operator-kit";
import { seenProblems } from "./seen";
import { curatorToken, servers } from "./servers";
import { CommandLine, headers } from "./session-kit";

const NAME = "e2e reimport operator";
const NEXT = "Show what will be sent…";
const SEND = "Send the file and publish it as the next release";
const DONE = "The file was imported, and its release is published";
const KEPT = /^A new version of the table/u;
const OWN = /^Another table, named after the file:/u;

/** An id of this run's own: a server outlives a run that is tried again. */
const stamped = (name: string): string => `${name}_${Date.now().toString(36)}`;
const entry = (dataset: string): string => `Import a file as the next release of the dataset ${dataset}…`;
const button = (page: Page, name: string): Locator => page.getByRole("button", { name, exact: true });
const form = (page: Page): Locator => page.getByRole("group", { name: /^Import a file as the next release of the dataset [a-z0-9_]+$/u });
const asking = (page: Page): Locator => page.getByRole("group", { name: /^Import this file as the next release of the dataset .*\?$/u });
const fate = (page: Page): Locator => page.locator(".fate");
const file = (page: Page): Locator => page.getByLabel(/^The file: one/u);
/** An item of the confirmation, by what it is. */
const item = (page: Page, label: string): Locator => asking(page).locator(".item", { hasText: label });

const paths = (dataset: string, extension: string): string[] => [`/operator/datasets/${dataset}`, `/operator/datasets/${dataset}/replaces`, `/operator/datasets/${dataset}/uploads?extension=${extension}`, `/operator/datasets/${dataset}/reimport`];
const csv = (name: string, text: string): { name: string; mimeType: string; buffer: Buffer } => ({ name, mimeType: "application/octet-stream", buffer: Buffer.from(text) });

interface Published {
  readonly label: number;
  readonly manifest: string;
}

/** A file published by another operator's request, as a new dataset or as the release after `expected`. */
async function publishes(request: APIRequestContext, origin: string, dataset: string, original: string, buffer: Buffer, expected?: string): Promise<Published> {
  const at = `${origin}/operator/datasets/${dataset}`;
  const uploaded = await api(request, "POST", `${at}/uploads?extension=${original.slice(original.lastIndexOf(".") + 1)}`, { headers: { ...headers(), "Content-Type": "application/octet-stream" }, data: buffer });
  const { upload } = (await uploaded.json()) as { upload: string };
  const made = await api(request, "POST", `${at}/${expected === undefined ? "import" : "reimport"}`, { headers: headers(), data: { source: { upload }, original_name: original, name: "The orchard", ...(expected === undefined ? {} : { expected }) } });
  expect(made.status(), await made.text()).toBe(200);
  return (await made.json()) as Published;
}

/** One setting published as the next release, by another operator at the command line. */
function sets(origin: string, dataset: string, ...given: readonly string[]): void {
  const line = new CommandLine(origin);
  try {
    line.run(["session", "open", dataset]);
    line.run(["session", "set", dataset, ...given]);
    line.run(["session", "publish", dataset]);
  } finally {
    line.end();
  }
}

/** The labels of a dataset's releases, as the server has them. */
async function labels(request: APIRequestContext, origin: string, dataset: string): Promise<number[]> {
  const answer = await api(request, "GET", `${origin}/operator/datasets/${dataset}`, { headers: headers() });
  return ((await answer.json()) as { labels: { label: number }[] }).labels.map(({ label }) => label).sort();
}

/** What a public tool gives anyone, with no token. */
async function described(request: APIRequestContext, origin: string, dataset: string, more: object = {}): Promise<{ text: string; tables: string[] }> {
  const answer = await api(request, "POST", `${origin}/api/tools/describe_dataset`, { headers: { "Content-Type": "application/json", "Sec-Fetch-Site": "same-origin" }, data: JSON.stringify({ dataset, ...more }) });
  const text = await answer.text();
  expect(answer.status(), text.slice(0, 500)).toBe(200);
  return { text, tables: (JSON.parse(text) as { tables: { id: string }[] }).tables.map(({ id }) => id).sort() };
}

/** The form of a re-import of the dataset, in a page unlocked for it. */
async function atForm(page: Page, origin: string, dataset: string): Promise<void> {
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
  await button(page, `Open ${dataset}`).click();
  await button(page, entry(dataset)).click();
  await expect(form(page)).toBeVisible();
}

const TREES = "tree_id,plot_id,height\noak,p1,3\nelm,p1,5\nash,p2,8\n";
const PLOTS = "plot_id,soil\np1,clay\np2,sand\n";

test("S40: a zip without one of its tables takes it out, with what names it: above the button it is said, after it the changes list it, and readers are served the release without it and the one before by its number", async ({ page, context, origin, watcher, request }) => {
  const dataset = stamped("s40");
  const consoled = consoleOf(page);
  const recorded = record(context);
  expectOperator(watcher, origin, [], paths(dataset, "zip"));
  await publishes(request, origin, dataset, "all.zip", zipOf({ "trees.csv": TREES, "plots.csv": PLOTS }));
  expect((await described(request, origin, dataset)).tables).toEqual(["plots", "trees"]);
  await atForm(page, origin, dataset);
  await file(page).setInputFiles({ name: "all.zip", mimeType: "application/zip", buffer: zipOf({ "trees.csv": TREES }) });
  await button(page, NEXT).click();
  for (const words of ["@1", "Table: plots", "Table: trees", "What is not in the file goes, with the relationships, coverages and endpoints that name it, and with any label or definition set there.", "can still be read by its number until it is withdrawn", "The orchard", NAME]) {
    await expect(asking(page)).toContainText(words);
  }
  await button(page, SEND).click();
  await expect(fate(page)).toContainText(DONE);
  await expect(fate(page)).toContainText(/Published as release @2 · manifest sha256:[0-9a-f]{64}/u);
  const changed = (await fate(page).locator(".changed").allTextContents()).map((one) => one.replaceAll(/\s+/gu, " ").trim());
  expect(changed.filter((one) => one.startsWith("plots: "))).toEqual(["plots: the descriptor itselfgone, with what the file does not have"]);
  expect(changed.filter((one) => one.startsWith("rel:"))).toHaveLength(1);
  expect(await seenProblems(page.locator("main"), "operator")).toEqual([]);
  expect((await described(request, origin, dataset)).tables).toEqual(["trees"]);
  expect((await described(request, origin, dataset, { release: 1 })).tables).toEqual(["plots", "trees"]);
  const records = await recorded.all();
  const sent = records.filter(({ method }) => method === "POST");
  expect(sent.map(({ url }) => url.slice(origin.length))).toEqual(paths(dataset, "zip").slice(2));
  const body = JSON.parse(sent[1]?.body ?? "null") as Record<string, unknown>;
  expect(Object.keys(body).sort()).toEqual(["expected", "name", "original_name", "source"]);
  expect([body["name"], body["original_name"]]).toEqual(["The orchard", "all.zip"]);
  checkCredentials(records, origin, curatorToken());
  await fate(page).getByRole("button", { name: "Read the dataset again" }).click();
  await expect(page.locator('section[aria-label="dataset"] .release')).toHaveCount(2);
  await noSecrets(page, consoled, [curatorToken(), ...records.flatMap((one) => one.headers["aibi-csrf"] ?? [])]);
  watcher.clean();
});

for (const [which, choice, tables] of [
  ["a new version of the table, whose id and definition stay", KEPT, ["patients"]],
  ["another table, which takes the first one's place", OWN, ["patients_1"]],
] as const) {
  test(`a file that a browser renamed is ${which}, as the person says, and as neither before`, async ({ page, origin, watcher, request }) => {
    const dataset = stamped(choice === KEPT ? "kept" : "own");
    expectOperator(watcher, origin, [], paths(dataset, "csv"));
    await publishes(request, origin, dataset, "patients.csv", Buffer.from("patient_id,age\na,1\nb,2\n"));
    sets(origin, dataset, "patients", "/definition", "--text", "Those who came in spring");
    await atForm(page, origin, dataset);
    await file(page).setInputFiles(csv("patients (1).csv", "patient_id,age\na,1\nb,2\nc,3\n"));
    await expect(form(page).getByRole("radio")).toHaveCount(2);
    await expect(form(page).getByRole("radio", { checked: true })).toHaveCount(0);
    await button(page, NEXT).click();
    await expect(form(page).getByRole("alert")).toHaveText("Choose first whether the file is a new version of the table or another table.");
    await form(page).getByRole("radio", { name: choice }).check();
    await button(page, NEXT).click();
    await expect(item(page, "Its name, as the server is given it")).toContainText(choice === KEPT ? "patients.csv" : "patients (1).csv");
    await button(page, SEND).click();
    await expect(fate(page)).toContainText(DONE);
    const now = await described(request, origin, dataset);
    expect(now.tables).toEqual(tables);
    expect(now.text.includes("Those who came in spring")).toBe(choice === KEPT);
    watcher.clean();
  });
}

test("a release published since the form was read is not replaced: the server refuses, and the page says that the latest is another", async ({ page, origin, watcher, request }) => {
  const dataset = stamped("meanwhile");
  const [, , , made = ""] = paths(dataset, "csv");
  expectOperator(watcher, origin, [[made, 409]], paths(dataset, "csv"));
  const first = await publishes(request, origin, dataset, "trees.csv", Buffer.from(TREES));
  await atForm(page, origin, dataset);
  await file(page).setInputFiles(csv("trees.csv", `${TREES}fir,p1,2\n`));
  await button(page, NEXT).click();
  await expect(item(page, "That release's manifest")).toContainText(first.manifest);
  await publishes(request, origin, dataset, "trees.csv", Buffer.from(`${TREES}yew,p2,9\n`), first.manifest);
  await button(page, SEND).click();
  await expect(fate(page)).toContainText("The server refused this, so nothing was published: the latest release is no longer the one this page showed, or there is none. Read the dataset again.");
  expect(await labels(request, origin, dataset)).toEqual([1, 2]);
  watcher.clean();
});

test("a question of the server's publishes nothing, and the command that the page names, with the values under it, answers it", async ({ page, origin, watcher, request, bundle }) => {
  const dataset = stamped("asked");
  const [, , , made = ""] = paths(dataset, "csv");
  expectOperator(watcher, origin, [[made, 409]], paths(dataset, "csv"));
  await publishes(request, origin, dataset, "trees.csv", Buffer.from(TREES));
  sets(origin, dataset, "trees.height", "/fields/identifier", "true");
  await atForm(page, origin, dataset);
  const text = "tree_id,plot_id\noak,p1\nelm,p1\nash,p2\n";
  await file(page).setInputFiles(csv("trees.csv", text));
  await button(page, NEXT).click();
  await expect(asking(page)).toContainText("If something that an operator set here, and that can hide something, would end, the server asks first and publishes nothing.");
  await button(page, SEND).click();
  await expect(fate(page)).toContainText("Nothing was published. The server asks about something that an operator set here, and this page cannot answer.");
  await expect(fate(page)).toContainText("trees.height");
  expect(await seenProblems(page.locator("main"), "operator")).toEqual([]);
  expect(await labels(request, origin, dataset)).toEqual([1, 2]);
  // At the command line, as the page has it: each place is filled with the value that stands beside it.
  const way = fate(page).locator(".way");
  const command = (await way.locator(".command").textContent()) ?? "";
  const values = await way.locator("bdi").allTextContents();
  const folder = mkdtempSync(path.join(tmpdir(), "aibi-e2e-"));
  const line = new CommandLine(`http://127.0.0.1:${String(servers().bundles[bundle].port)}`);
  try {
    const here = path.join(folder, "trees downloaded.csv");
    writeFileSync(here, text);
    const given: Record<string, string> = { "<file name>": values[0] ?? "", "<dataset's name>": values[1] ?? "", "<manifest>": values[2] ?? "", "<dataset>": values[3] ?? "", "<file>": here };
    const argv = (command.match(/(?:<[^>]+>|[^ ])+/gu) ?? []).slice(1).map((word) => word.replace(/<[^>]+>/gu, (place) => given[place] ?? "no such place"));
    const again = line.tried(argv);
    expect([again.status, again.said], "asked again there").toEqual([1, expect.stringContaining("trees.height")]);
    expect(await labels(request, origin, dataset)).toEqual([1, 2]);
    // And there it is answered.
    line.run(line.last(again.said, "aibi reimport"));
    expect(await labels(request, origin, dataset)).toEqual([1, 2, 3]);
    expect((await described(request, origin, dataset)).text).not.toContain("trees.height");
  } finally {
    line.end();
    rmSync(folder, { recursive: true, force: true });
  }
  watcher.clean();
});

test("a re-import whose answer a cut connection loses is one of which nothing is known, and one that a lock interrupts is told so after unlocking; each is published once", async ({ page, watcher, request, bundle }) => {
  const dataset = stamped("cut");
  const served = servers().bundles[bundle];
  const at = `http://127.0.0.1:${String(served.port)}`;
  const first = await publishes(request, at, dataset, "trees.csv", Buffer.from(TREES));
  const proxy = await CutProxy.to(served.port, headers());
  const [, , , made = ""] = paths(dataset, "csv");
  try {
    watcher.expect(`${proxy.origin}/favicon.ico`, 404);
    expectOperator(watcher, proxy.origin, [[made, 409]], paths(dataset, "csv"));
    await atForm(page, proxy.origin, dataset);
    await file(page).setInputFiles(csv("trees.csv", `${TREES}fir,p1,2\n`));
    await button(page, NEXT).click();
    proxy.cut(made, "answered");
    await button(page, SEND).click();
    await expect(fate(page)).toContainText("Nothing is known of this re-import. Read the dataset again, and compare its latest release with the one that was to be replaced, named below.");
    await expect(fate(page)).toContainText(first.manifest);
    expect(await labels(request, at, dataset)).toEqual([1, 2]);
    await fate(page).getByRole("button", { name: "Read the dataset again" }).click();
    await expect(page.locator('section[aria-label="dataset"] .release')).toHaveCount(2);
    // Locked while the next one is made.
    await button(page, entry(dataset)).click();
    await file(page).setInputFiles(csv("trees.csv", `${TREES}yew,p2,9\n`));
    await button(page, NEXT).click();
    let free = (): void => undefined;
    const held = new Promise<void>((resolve) => {
      free = resolve;
    });
    const reached = new Promise<void>((resolve) => {
      void page.route(`${proxy.origin}${made}`, async (route) => {
        resolve();
        await held;
        await route.continue().catch(() => undefined);
      });
    });
    await button(page, SEND).click();
    await reached;
    await page.getByRole("button", { name: "Forget the token", exact: true }).click();
    free();
    await expect(page.locator("main")).toContainText("A re-import was out when the page locked, and nothing is known of it.");
    await expect(page.locator("main")).not.toContainText(dataset);
    watcher.clean();
  } finally {
    await proxy.end();
  }
});

test("by the keyboard alone, at 320 pixels: the choice, the confirmation with all of it above its button, and the sending", async ({ page, origin, watcher, request }) => {
  const dataset = stamped("keys");
  expectOperator(watcher, origin, [], paths(dataset, "csv"));
  await publishes(request, origin, dataset, "patients.csv", Buffer.from("patient_id,age\na,1\nb,2\n"));
  await page.setViewportSize({ width: 320, height: 720 });
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
  await button(page, `Open ${dataset}`).press("Enter");
  await button(page, entry(dataset)).press("Enter");
  await expect(page.getByRole("heading", { name: `Next release of ${dataset}` })).toBeFocused();
  await expect(form(page)).toBeVisible();
  await file(page).setInputFiles(csv("patients (1).csv", "patient_id,age\na,1\nb,2\nc,3\n"));
  await file(page).focus();
  // A group of two, neither chosen: the first is where the keyboard comes, and a space chooses it.
  await page.keyboard.press("Tab");
  await expect(form(page).getByRole("radio", { name: KEPT })).toBeFocused();
  await expect(form(page).getByRole("radio", { checked: true })).toHaveCount(0);
  // The choice stands in the line of its words.
  const kept = form(page).locator("label", { has: page.getByRole("radio", { name: KEPT }) });
  const [mark, words] = [await kept.getByRole("radio").boundingBox(), await kept.locator(".data").boundingBox()];
  const middle = (mark?.y ?? Infinity) + (mark?.height ?? 0) / 2;
  expect(middle).toBeGreaterThan(words?.y ?? Infinity);
  expect(middle).toBeLessThan((words?.y ?? 0) + (words?.height ?? 0));
  await page.keyboard.press("Space");
  await expect(form(page).getByRole("radio", { name: KEPT })).toBeChecked();
  expect(await seenProblems(page.locator("main"), "operator")).toEqual([]);
  await page.keyboard.press("Tab");
  await expect(button(page, NEXT)).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(asking(page).getByRole("heading").first()).toBeFocused();
  const at = (await button(page, SEND).boundingBox())?.y ?? 0;
  const items = await asking(page).locator(".item").all();
  expect(items.length).toBeGreaterThan(25);
  for (const one of items) {
    const box = await one.boundingBox();
    expect((box?.y ?? Infinity) + (box?.height ?? Infinity)).toBeLessThanOrEqual(at);
  }
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  expect(await seenProblems(page.locator("main"), "operator")).toEqual([]);
  await page.keyboard.press("Tab");
  await expect(button(page, SEND)).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(fate(page)).toContainText(DONE);
  await expect(fate(page).getByRole("heading").first()).toBeFocused();
  expect((await described(request, origin, dataset)).tables).toEqual(["patients"]);
  expect(await labels(request, origin, dataset)).toEqual([1, 2]);
  watcher.clean();
});
