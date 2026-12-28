/**
 * The first write of the operator screens (D464): an open proposal rejected in the browser, on the real
 * server. Held here, and nowhere else: that what the page says became of a rejection is what the server did,
 * read from its queue and its audit trail; that all of a proposal the server takes can be seen, by a person
 * who scrolls, before its button; and that a proxy's answer, a killed server, a lock and a navigation leave
 * no rejection told as done, refused or not sent that is not.
 */
import net from "node:net";
import { DatabaseSync } from "node:sqlite";

import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, noSecrets, pageTexts, record, SHELL, status, unlock, unlocked } from "./operator-kit";
import { curatorToken, type Served, servers } from "./servers";

const DATASET = "rejects";
const BASE = `/operator/datasets/${DATASET}`;
/** A name that no release and no proposal of the fixture holds. */
const NAME = "e2e rejecting operator";

const DONE = "The proposal was rejected. A queue read before this can still list it.";
const UNKNOWN = "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it. Read the queue again. If it still lists the proposal, this was not made so far, and can still be. If it no longer lists the proposal, that was rejected, or accepted and published, by you or by another operator. If it was accepted, the latest release (the command below) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn.";
const GONE = "The server refused this rejection: the proposal was no longer open. An earlier rejection of yours may be why.";
const REFUSED = "The server refused this rejection, so it was not made.";
const OUT = "The rejection is being sent. Nothing is known of it yet.";
const INTERRUPTED = "A rejection was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the queue again. If it still lists the proposal, this was not made so far, and can still be. If it no longer lists the proposal, that was rejected, or accepted and published, by you or by another operator. If it was accepted, the latest release (aibi show <dataset> <descriptor>, with the id of each) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn.";

const headers = (): Record<string, string> => ({ Authorization: `Bearer ${curatorToken()}`, "Aibi-Operator": "e2e" });

/** The ids of the open proposals, as the server's own queue gives them. */
async function open(request: APIRequestContext, origin: string): Promise<number[]> {
  const queue = (await (await api(request, "GET", `${origin}${BASE}/queue`, { headers: headers() })).json()) as { proposals: { id: number }[] };
  return queue.proposals.map((found) => found.id);
}

/** Propose, as an agent does; the new proposal's id. */
async function propose(request: APIRequestContext, origin: string, data: Readonly<Record<string, unknown>>): Promise<number> {
  const before = new Set(await open(request, origin));
  const proposed = await api(request, "POST", `${origin}/api/tools/propose_descriptor`, { data: { dataset: DATASET, descriptor: "items", pointer: "/definition", agent: "e2e", ...data } });
  expect(proposed.status(), (await proposed.text()).slice(0, 500)).toBe(200);
  const [added, ...more] = (await open(request, origin)).filter((id) => !before.has(id));
  if (added === undefined || more.length > 0) {
    throw new Error("not one new proposal");
  }
  return added;
}

/** The rejections of the server's audit trail that name a proposal, by who made them. */
function rejections(served: Served, proposal: number): string[] {
  const db = new DatabaseSync(served.db, { readOnly: true });
  try {
    return db
      .prepare("SELECT actor, detail FROM audit WHERE dataset = ? AND action LIKE '%reject%' ORDER BY id")
      .all(DATASET)
      .filter((row) => (JSON.parse(String(row["detail"])) as { proposal?: number }).proposal === proposal)
      .map((row) => String(row["actor"]));
  } finally {
    db.close();
  }
}

/** The page unlocked, at the dataset's queue. */
async function atQueue(page: Page, origin: string): Promise<Locator> {
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
  await page.getByRole("button", { name: `Open ${DATASET}`, exact: true }).click();
  await page.locator('section[aria-label="dataset"]').getByRole("button", { name: "Queue", exact: true }).click();
  const queue = page.locator('section[aria-label="curation queue"]');
  await expect(queue.locator(".proposal").first()).toBeVisible();
  return queue;
}

const ask = (page: Page, id: number): Locator => page.getByRole("button", { name: `Reject proposal ${String(id)}…`, exact: true });
const confirmation = (page: Page): Locator => page.getByRole("group", { name: /^Reject proposal \d+ of the dataset .*\?$/u });
const send = (page: Page): Locator => page.getByRole("button", { name: "Reject this proposal", exact: true });
const fate = (page: Page): Locator => page.getByRole("group", { name: /^Rejection of proposal \d+ of the dataset / });

/** Every operator route these tests reach, a rejection of each id among them. */
function routes(ids: readonly number[]): string[] {
  return [BASE, `${BASE}/queue`, ...ids.map((id) => `${BASE}/proposals/${String(id)}/reject`)];
}

test("an operator rejects a proposal: all of it shown, one request, one entry in the audit trail under their name, and the queue without it", async ({ page, context, origin, bundle, watcher, request }) => {
  const id = await propose(request, origin, { value: "Things <b>of note</b>", evidence: "Seen in the README\n\nThis is final: \u202enothing" });
  const consoled = consoleOf(page);
  const recorded = record(context);
  expectOperator(watcher, origin, [], routes([id]));
  await atQueue(page, origin);
  await ask(page, id).press("Enter");
  const asked = confirmation(page);
  await expect(asked.getByRole("heading")).toBeFocused();
  for (const words of ["Things <b>of note</b>", "Seen in the README", "agent:e2e", "/definition", "This is final: this proposal cannot be opened again.", NAME]) {
    await expect(asked).toContainText(words);
  }
  expect(await asked.evaluate((element) => element.textContent)).not.toContain("\u202e");
  // Every part is seen, above the button, at a width of 320 pixels too (400% zoom of a 1280 pixel window),
  // where nothing of the page stands past its side.
  const wide = page.viewportSize();
  for (const width of [wide?.width ?? 1280, 320]) {
    await page.setViewportSize({ width, height: wide?.height ?? 720 });
    const button = (await send(page).boundingBox())?.y ?? 0;
    const items = await asked.locator(".item").all();
    expect(items.length).toBe(15);
    for (const item of items) {
      await expect(item).toBeVisible();
      const box = await item.boundingBox();
      expect((box?.y ?? Infinity) + (box?.height ?? Infinity)).toBeLessThanOrEqual(button);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await page.setViewportSize(wide ?? { width: 1280, height: 720 });
  expect(await asked.locator("b").count()).toBe(0);
  // Cancel gives the focus back, and nothing was sent.
  await asked.getByRole("button", { name: "Cancel" }).press("Enter");
  await expect(ask(page, id)).toBeFocused();
  expect(rejections(servers().bundles[bundle], id)).toEqual([]);
  // By the keyboard alone: open, and on to the button.
  await page.keyboard.press("Enter");
  await expect(asked.getByRole("heading")).toBeFocused();
  for (let tabs = 0; tabs < 20 && !(await send(page).evaluate((button) => button === document.activeElement)); tabs += 1) {
    await page.keyboard.press("Tab");
  }
  await page.keyboard.press("Enter");
  await expect(fate(page).getByRole("status")).toHaveText(DONE);
  await expect(fate(page).getByRole("heading")).toBeFocused();
  // The queue, and the state of the session beside it.
  await expect(page.locator(".behind")).toHaveCount(2);
  expect(await open(request, origin)).not.toContain(id);
  expect(rejections(servers().bundles[bundle], id)).toEqual([`operator:${NAME}`]);
  await fate(page).getByRole("button", { name: "Read the queue again" }).click();
  await expect(page.locator(".behind")).toHaveCount(0);
  await expect(ask(page, id)).toHaveCount(0);
  await fate(page).getByRole("button", { name: "Dismiss this notice" }).click();
  await expect(fate(page)).toHaveCount(0);
  const records = await recorded.all();
  checkCredentials(records, origin, curatorToken());
  const writes = records.filter((found) => found.method === "POST").map((found) => [found.url.slice(origin.length), found.body]);
  expect(writes).toEqual([[`${BASE}/proposals/${String(id)}/reject`, "{}"]]);
  await noSecrets(page, consoled, [curatorToken()]);
  watcher.clean();
});

test("a proposal another rejected meanwhile is told as no longer open, and one a draft accepted meanwhile as refused, then not offered", async ({ page, origin, bundle, watcher, request }) => {
  const [other, taken] = [await propose(request, origin, { value: "Rejected by another" }), await propose(request, origin, { value: "Accepted by another" })];
  const at = (id: number): string => `${BASE}/proposals/${String(id)}/reject`;
  expectOperator(watcher, origin, [[at(other), 404], [at(taken), 409]], routes([other, taken]));
  await atQueue(page, origin);
  expect((await api(request, "POST", `${origin}${at(other)}`, { headers: headers(), data: {} })).status()).toBe(200);
  await ask(page, other).click();
  await send(page).click();
  await expect(fate(page).getByRole("status")).toContainText(GONE);
  expect(rejections(servers().bundles[bundle], other)).toEqual(["operator:e2e"]);
  await fate(page).getByRole("button", { name: "Dismiss this notice" }).click();

  const session = `${origin}${BASE}/session`;
  const opened = (await (await api(request, "POST", `${session}/open`, { headers: headers(), data: {} })).json()) as { handle: string; draft: string };
  const { handle } = opened;
  try {
    const accepted = await api(request, "POST", `${session}/change`, { headers: headers(), data: { handle, expected: opened.draft, edits: [{ op: "accept", proposal: taken }] } });
    expect(accepted.status()).toBe(200);
    await ask(page, taken).click();
    await send(page).click();
    await expect(fate(page).getByRole("status")).toContainText(REFUSED);
    await fate(page).getByRole("button", { name: "Read the queue again" }).click();
    await expect(page.getByText("Not offered for rejection: it is accepted in the open draft")).toBeVisible();
    await expect(ask(page, taken)).toHaveCount(0);
    expect(rejections(servers().bundles[bundle], taken)).toEqual([]);
  } finally {
    await api(request, "POST", `${session}/discard`, { headers: headers(), data: { handle } });
  }
  watcher.clean();
});

test("a proxy's answer in the server's own form is told as unknown, though the server made the rejection", async ({ page, origin, bundle, watcher, request }) => {
  const id = await propose(request, origin, { value: "Behind a proxy" });
  const at = `${BASE}/proposals/${String(id)}/reject`;
  expectOperator(watcher, origin, [[at, 502]], routes([id]));
  await atQueue(page, origin);
  await page.route(`${origin}${at}`, async (route) => {
    await route.fetch();
    await route.fulfill({ status: 502, contentType: "application/json", body: JSON.stringify({ refusals: [{ code: "CONFLICT", path: null, message: [{ text: "Not made, says the proxy" }], alternatives: [] }] }) });
  });
  await ask(page, id).click();
  await send(page).click();
  await expect(fate(page).getByRole("status")).toHaveText(UNKNOWN);
  await expect(fate(page).locator(".command")).toHaveText(`aibi show ${DATASET} items`);
  await expect(page.getByText("Not made, says the proxy")).toHaveCount(0);
  expect(rejections(servers().bundles[bundle], id)).toEqual([`operator:${NAME}`]);
  await fate(page).getByRole("button", { name: "Read the queue again" }).click();
  await expect(ask(page, id)).toHaveCount(0);
  // It is still told, until the person dismisses it.
  await expect(fate(page).getByRole("status")).toHaveText(UNKNOWN);
  watcher.clean();
});

test("while a rejection is out no navigation loses it, another is not sent, and a lock leaves its word alone", async ({ page, origin, bundle, watcher, request }) => {
  const [held, next] = [await propose(request, origin, { value: "Held on its way" }), await propose(request, origin, { value: "The next one" })];
  expectOperator(watcher, origin, [], routes([held, next]));
  await atQueue(page, origin);
  let reached = (): void => undefined;
  const arrived = new Promise<void>((resolve) => (reached = resolve));
  let release = (): void => undefined;
  const released = new Promise<void>((resolve) => (release = resolve));
  await page.route(`${origin}${BASE}/proposals/${String(held)}/reject`, async (route) => {
    const answer = await route.fetch();
    reached();
    await released;
    try {
      await route.fulfill({ response: answer });
    } catch {
      // the lock ended the request: the case under test
    }
  });
  await ask(page, held).click();
  await send(page).click();
  await arrived;
  await expect(fate(page).getByRole("status")).toHaveText(OUT);
  await expect(fate(page).getByRole("button")).toHaveCount(0);
  // Another cannot be sent, and says why.
  await ask(page, next).click();
  await send(page).click();
  await expect(page.getByText("Not sent: another write is still waiting for its answer.")).toBeVisible();
  // Elsewhere, and it stands.
  await page.getByRole("button", { name: "All datasets" }).click();
  await expect(fate(page).getByRole("status")).toHaveText(OUT);
  await page.getByRole("button", { name: "Forget the token" }).click();
  await expect(status(page)).toHaveText(SHELL.forgotten);
  await expect(page.getByText(INTERRUPTED)).toBeVisible();
  const left = (await pageTexts(page)).texts.join("\n");
  for (const text of [DATASET, "Held on its way", "The next one", NAME]) {
    expect(left.split(text).length - 1, text).toBe(0);
  }
  release();
  // The server made it; the page never says that it did not.
  expect(rejections(servers().bundles[bundle], held)).toEqual([`operator:${NAME}`]);
  expect(rejections(servers().bundles[bundle], next)).toEqual([]);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
  await expect(page.getByText(INTERRUPTED)).toBeVisible();
  await page.getByRole("button", { name: "Dismiss this notice" }).click();
  await expect(page.getByText(INTERRUPTED)).toHaveCount(0);
  watcher.clean();
});

/** Proposals an agent can make that are as large as the server takes, by more values than the queue shows of
 * one (200): a list of 8,000 citations, and a whole column with 3,404 permissible values, each a map of one. */
const LARGE: readonly (readonly [string, Readonly<Record<string, unknown>>, string, string])[] = [
  ["8,000 citations", { descriptor: "dataset", pointer: "/fields/citation", value: Array.from({ length: 8000 }, (_, index) => `c${String(index)}`) }, "c7999", "8001"],
  [
    "a whole column of 3,404 permissible values",
    { descriptor: "items.label", pointer: "", value: { kind: "column", id: "items.label", label: "Label", fields: { datatype: "category", permissible_values: { values: Array.from({ length: 3404 }, (_, index) => ({ value: `v${String(index)}` })) } } } },
    "v3403",
    "6816",
  ],
];

for (const [name, data, last, values] of LARGE) {
  test(`all of a proposal as large as the server takes can be seen before its button: ${name}`, async ({ page, origin, bundle, watcher, request }) => {
    const id = await propose(request, origin, data);
    expectOperator(watcher, origin, [], routes([id]));
    await atQueue(page, origin);
    await ask(page, id).click();
    const box = confirmation(page).locator(".scrolls").first();
    expect((await confirmation(page).locator(".size").first().evaluate((element) => element.textContent)).replaceAll(/[^0-9]+/gu, " ").trim().split(" ")[0]).toBe(values);
    // The box is a stop of the keyboard's, and its end brings the last value into sight.
    await box.focus();
    await page.keyboard.press("End");
    const end = box.getByText(last, { exact: false }).last();
    await expect(end).toBeInViewport();
    await send(page).click();
    await expect(fate(page).getByRole("status")).toHaveText(DONE);
    expect(rejections(servers().bundles[bundle], id)).toEqual([`operator:${NAME}`]);
    watcher.clean();
  });
}

test("a server killed under a rejection: nothing is known of it, nothing is sent again, and the server's own trail has none", async ({ page, context, bundle, watcher, request }) => {
  test.skip(bundle !== "prod", "one server of the production build is there to be killed");
  const fallen = servers().falls.reject;
  const id = await propose(request, fallen.origin, { value: "Under a falling server" });
  const recorded = record(context);
  watcher.expect(`${fallen.origin}/favicon.ico`, 404);
  watcher.expect(`${fallen.origin}/favicon.ico`, "failed");
  expectOperator(watcher, fallen.origin, [], routes([id]));
  await atQueue(page, fallen.origin);
  const at = `${fallen.origin}${BASE}/proposals/${String(id)}/reject`;
  await page.route(at, async (route) => {
    try {
      process.kill(fallen.pid, "SIGKILL");
    } catch {
      // already gone
    }
    await expect
      .poll(
        () =>
          new Promise<boolean>((resolve) => {
            const socket = net.connect(fallen.port, "127.0.0.1");
            socket.once("connect", () => {
              socket.destroy();
              resolve(true);
            });
            socket.once("error", () => {
              resolve(false);
            });
          }),
      )
      .toBe(false);
    await route.continue();
  });
  await ask(page, id).click();
  await send(page).click();
  await expect(fate(page).getByRole("status")).toHaveText(UNKNOWN);
  // The queue cannot be read again: that is said of the read, and the fate stands.
  await fate(page).getByRole("button", { name: "Read the queue again" }).click();
  await expect(page.getByText("Nothing is known of this read: no answer came from the server.").first()).toBeVisible();
  await expect(fate(page).getByRole("status")).toHaveText(UNKNOWN);
  expect((await recorded.all()).filter((found) => found.url === at)).toHaveLength(1);
  expect(rejections(fallen, id)).toEqual([]);
  watcher.clean();
});
