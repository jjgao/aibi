/**
 * A field of a session's draft confirmed as it stands, and one removed, in the browser (D481), on the real server, against the
 * real command line. Held here, and nowhere else: that what the page says became of either is what the server did, read from
 * its state and its audit trail; that each is sent as the server said it would change the draft, so that one of a page that is
 * behind is refused and the draft is as it was; that an answer that is lost, and a lock, leave neither told as made, refused
 * or not sent; that the way the notice tells then shows what became of it; and that the queue, and what the draft changes,
 * lead to the descriptor as the draft holds it. And the same of a relationship and a coverage confirmed whole (D486), on a
 * dataset whose relationship the server inferred. And a relationship, a coverage and a derived column removed (D487), under a
 * smallest count too, where what the page says may be shown is asked of the public tool before and after; and so a table's key,
 * chosen from its columns (D489).
 */
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";

import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, noSecrets, pageTexts, record, SHELL, status, unlock, unlocked } from "./operator-kit";
import { curatorToken, servers } from "./servers";
import { CLI, CommandLine, commandsOf, headers, sessionsOf } from "./session-kit";

const DATASET = "amends";
const BASE = `/operator/datasets/${DATASET}`;
const CHANGE = `${BASE}/session/change`;
const PREVIEW = `${BASE}/session/preview`;
/** A name that no release of the fixture holds. */
const NAME = "e2e edit operator";
const LABEL = "Things <b>of note</b>\u202e";
const EVIDENCE = "Seen in the README";
const DEFINITION = "One thing a row.";

const TOLD = {
  confirmed: "The draft holds what you confirmed as stated by you now. What is published does not change before the session is published.",
  written: "The draft holds what you gave it, as stated by you. What is published does not change before the session is published.",
  removed: "The draft no longer holds the field. What is published does not change before the session is published.",
  gone: "The server refused this confirmation, so it was not made: the session or its draft is no longer the one this page showed, or no session is open. This page no longer holds the session. Read the dataset again.",
  unknown: "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it. Read the dataset again. If the session with the number below is still open there, take it over:",
  locked: "A confirmation was being sent when this page locked. Nothing is known of it:",
  over: "If that session is no longer open, it has ended, and nothing more can go into its draft; but this confirmation may have been made before that. Look at the latest release then (the command below). If it says there that you stated what this confirms, and at the time you sent this, it was made and published.",
  no: "So this page does not offer the change. Nothing was changed. Read the dataset again before you go on.",
  notHeld: "To write, confirm or remove a field, this page has to hold the open session, at this draft. It may be another operator's: this dataset's own page says who opened it.",
} as const;

const { stateOf, ended, trail } = sessionsOf(DATASET);

test.use({
  origin: async ({ bundle }, use) => {
    await use(servers().edits[bundle].origin);
  },
});

const dataset = (page: Page): Locator => page.locator('section[aria-label="dataset"]');
const shown = (page: Page): Locator => page.locator('section[aria-label="a descriptor of the draft"]');
const place = (page: Page): Locator => page.locator('section[aria-label="what an edit of the draft would change"]');
const button = (page: Page, name: string): Locator => page.getByRole("button", { name, exact: true });
const confirmation = (page: Page): Locator => page.getByRole("group", { name: /^(?:Confirm|Remove) .*\?$/u });
const sendConfirm = (page: Page): Locator => button(page, "Confirm this field in the draft");
const sendRemove = (page: Page): Locator => button(page, "Remove this field from the draft");
const fate = (page: Page, of: "Confirmation" | "Removal"): Locator => page.getByRole("group", { name: new RegExp(`^${of} of`, "u") });

interface Held {
  readonly value: unknown;
  readonly entry?: { readonly status: string; readonly by: string; readonly evidence?: string };
}

/** What the draft of the open session holds of the items, by its field. */
async function heldOf(request: APIRequestContext, origin: string): Promise<ReadonlyMap<string, Held | undefined>> {
  const { session } = await stateOf(request, origin);
  const answer = await api(request, "GET", `${origin}${BASE}/session/descriptors/items?draft=${session?.draft ?? ""}`, { headers: headers() });
  expect(answer.status(), (await answer.text()).slice(0, 500)).toBe(200);
  const { fields } = (await answer.json()) as { fields: { pointer: string; held?: Held }[] };
  return new Map(fields.map(({ pointer, held }) => [pointer, held]));
}

async function atDataset(page: Page, origin: string): Promise<void> {
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
  await button(page, `Open ${DATASET}`).click();
  await expect(dataset(page).locator(".release").first()).toBeVisible();
}

/** The open session taken over in the page. */
async function takenOver(page: Page): Promise<void> {
  await button(page, `Take over the session of the dataset ${DATASET}…`).click();
  await button(page, "Take over this session").click();
  await page.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
}

/** From the dataset to the items as the draft holds them. */
async function atItems(page: Page): Promise<void> {
  await button(page, "What the draft holds").click();
  await button(page, "Open items").click();
  await expect(shown(page).locator(".member").first()).toBeVisible();
}

const routes = (): string[] => [BASE, `${BASE}/queue`, PREVIEW, CHANGE, `${BASE}/session/take-over`];

let line: CommandLine;

test.beforeEach(async ({ request, origin, context, watcher }) => {
  await ended(request, origin);
  line = new CommandLine(origin);
  line.run(["session", "open", DATASET]);
  const edits = [
    { op: "set", descriptor: "items", pointer: "/label", value: LABEL, evidence: EVIDENCE },
    { op: "set", descriptor: "items", pointer: "/definition", value: DEFINITION },
  ];
  line.run(["session", "change", DATASET, "-"], JSON.stringify({ edits }));
  // The browser may abandon a read of the draft, as any operator answer (`expectOperator`): each names a draft no test knows.
  context.on("request", (sent) => {
    if (sent.method() === "GET" && new URL(sent.url()).pathname.startsWith(`${BASE}/session/`)) {
      watcher.expect(sent.url(), "failed");
    }
  });
});

test.afterEach(async ({ request, origin }) => {
  line.end();
  await ended(request, origin);
});

test("a field is confirmed and another removed, by the keyboard and with everything of each above its button, and the server holds what the page said", async ({ page, context, origin, bundle, watcher, request }) => {
  const from = trail(servers().edits[bundle]).length;
  const consoled = consoleOf(page);
  const recorded = record(context);
  expectOperator(watcher, origin, [], routes());
  await atDataset(page, origin);
  // Who does not hold the session is offered no edit of it, and is told why.
  await atItems(page);
  await expect(shown(page)).toContainText(TOLD.notHeld);
  await expect(button(page, "Confirm /label…")).toHaveCount(0);
  await button(page, "This dataset").click();
  await takenOver(page);
  await atItems(page);
  const { session } = await stateOf(request, origin);
  // Every field can be confirmed, and few removed: no key, no label and no setting of disclosure is one.
  const stated = [...(await heldOf(request, origin))].flatMap(([pointer, held]) => (held?.entry === undefined ? [] : [`Confirm ${pointer}…`, `Confirm ${pointer} with evidence…`]));
  expect(stated).toContain("Confirm /fields/primary_key…");
  expect(await shown(page).getByRole("button", { name: /^Confirm /u }).allTextContents()).toEqual(stated);
  expect(await shown(page).getByRole("button", { name: /^Remove /u }).allTextContents()).toEqual(["Remove /definition…", "Remove /fields/grain…"]);

  // Asked about, and gone back from: nothing is sent, and the focus is where the page goes.
  await button(page, "Confirm /label…").press("Enter");
  await expect(place(page).getByRole("heading", { level: 2 })).toBeFocused();
  await confirmation(page).getByRole("button", { name: "Cancel" }).press("Enter");
  await expect(shown(page).getByRole("heading", { level: 2 })).toBeFocused();
  expect((await stateOf(request, origin)).session?.draft).toBe(session?.draft);

  // The confirmation, whole, at 320 pixels too, and nothing past the page's side.
  await button(page, "Confirm /label…").press("Enter");
  const asked = confirmation(page);
  await expect(sendConfirm(page)).toBeVisible();
  for (const words of ["Things <b>of note</b>", EVIDENCE, `operator:${CLI}`, `operator:${NAME}`, NAME, session?.draft ?? "none", "In the draft now:", "Afterwards:", "Their name is replaced by the one below.", "The evidence it has now is not kept."]) {
    await expect(asked).toContainText(words);
  }
  expect(await asked.locator("b").count()).toBe(0);
  expect(await asked.evaluate((element) => element.textContent)).not.toContain("\u202e");
  await expect(asked.getByRole("region").nth(1)).toHaveAttribute("aria-label", "What is hidden, before and after");
  const wide = page.viewportSize() ?? { width: 1280, height: 720 };
  for (const width of [wide.width, 320]) {
    await page.setViewportSize({ width, height: wide.height });
    const at = (await sendConfirm(page).boundingBox())?.y ?? 0;
    const items = await asked.locator(".item").all();
    expect(items.length).toBeGreaterThan(20);
    for (const item of items) {
      const box = await item.boundingBox();
      expect((box?.y ?? Infinity) + (box?.height ?? Infinity)).toBeLessThanOrEqual(at);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await page.setViewportSize(wide);
  await sendConfirm(page).press("Enter");
  await expect(fate(page, "Confirmation").getByRole("status")).toHaveText(TOLD.confirmed);
  await expect(fate(page, "Confirmation").getByRole("heading")).toBeFocused();
  await expect(sendConfirm(page)).toHaveCount(0);
  const confirmed = (await heldOf(request, origin)).get("/label");
  expect([confirmed?.value, confirmed?.entry?.by, confirmed?.entry?.status, confirmed?.entry?.evidence]).toEqual([LABEL, `operator:${NAME}`, "asserted", undefined]);

  // The next edit goes on from the draft the first left, with no take-over between.
  await button(page, "Back to the descriptor").click();
  await button(page, "Remove /definition…").press("Enter");
  await expect(confirmation(page)).toContainText(DEFINITION);
  await sendRemove(page).press("Enter");
  await expect(fate(page, "Removal").getByRole("status")).toHaveText(TOLD.removed);
  const left = await heldOf(request, origin);
  expect([left.get("/definition"), left.get("/label")]).toEqual([undefined, confirmed]);
  await button(page, "Back to the descriptor").click();
  await expect(shown(page).locator(".member").first()).toBeVisible();
  await expect(shown(page)).not.toContainText(DEFINITION);
  expect(trail(servers().edits[bundle], from).slice(-3)).toEqual([`operator:${NAME} take_over`, `operator:${NAME} change`, `operator:${NAME} change`]);

  const records = await recorded.all();
  checkCredentials(records, origin, curatorToken());
  const changes = records.filter((found) => found.url === `${origin}${CHANGE}`).map((found) => JSON.parse(found.body ?? "null") as Record<string, unknown>);
  expect(changes.map((body) => Object.keys(body))).toEqual([0, 1].map(() => ["handle", "expected", "state", "edits_content", "edits"]));
  expect(changes.map((body) => body["edits"])).toEqual([[{ op: "confirm", descriptor: "items", pointers: ["/label"] }], [{ op: "remove", descriptor: "items", pointer: "/definition" }]]);
  await noSecrets(page, consoled, [curatorToken(), String(changes[0]?.["handle"])]);
  watcher.clean();
});

test("a draft that moved on after the page showed what a confirmation would change: it is refused, the draft is as it was", async ({ page, origin, watcher, request }) => {
  expectOperator(watcher, origin, [[CHANGE, 409]], routes());
  await atDataset(page, origin);
  await takenOver(page);
  await atItems(page);
  await button(page, "Confirm /label…").click();
  await expect(sendConfirm(page)).toBeVisible();
  // Another holds the session now, and sets the field that would have been confirmed.
  line.run(["session", "take-over", DATASET]);
  line.run(["session", "set", DATASET, "items", "/label", "--text", "Moved on"]);
  const before = await stateOf(request, origin);
  await sendConfirm(page).click();
  await expect(fate(page, "Confirmation").getByRole("status")).toHaveText(TOLD.gone);
  expect(await stateOf(request, origin)).toEqual(before);
  const held = (await heldOf(request, origin)).get("/label");
  expect([held?.value, held?.entry?.by]).toEqual(["Moved on", `operator:${CLI}`]);
  watcher.clean();
});

test("what an edit would change, asked of a draft that moved on, is refused in the server's words and the page's, and nothing is offered but the dataset", async ({ page, origin, watcher }) => {
  expectOperator(watcher, origin, [[PREVIEW, 409]], routes());
  await atDataset(page, origin);
  await takenOver(page);
  await atItems(page);
  line.run(["session", "take-over", DATASET]);
  line.run(["session", "set", DATASET, "items", "/label", "--text", "Moved on"]);
  await button(page, "Confirm /label…").click();
  await expect(place(page)).toContainText("CONFLICT");
  await expect(place(page)).toContainText(TOLD.no);
  await expect(sendConfirm(page)).toHaveCount(0);
  await expect(button(page, "Read again")).toHaveCount(0);
  await place(page).getByRole("button", { name: "Read the dataset again" }).click();
  await expect(button(page, `Take over the session of the dataset ${DATASET}…`)).toBeVisible();
  watcher.clean();
});

test("an answer to a confirmation that is lost: nothing is known of it and nothing is sent again, and the way the notice tells shows that it was made", async ({ page, context, origin, watcher, request }) => {
  const recorded = record(context);
  expectOperator(watcher, origin, [], routes());
  await atDataset(page, origin);
  await takenOver(page);
  await atItems(page);
  await button(page, "Confirm /label…").click();
  const url = `${origin}${CHANGE}`;
  await page.route(url, async (route) => {
    expect((await route.fetch()).status()).toBe(200);
    await route.abort("connectionreset");
  });
  await sendConfirm(page).click();
  await expect(fate(page, "Confirmation").getByRole("status")).toContainText(TOLD.unknown);
  expect((await recorded.all()).filter((found) => found.url === url)).toHaveLength(1);
  await page.unroute(url);
  const { session } = await stateOf(request, origin);
  await expect(fate(page, "Confirmation")).toContainText(`The session has this number: ${String(session?.session)}`);
  await fate(page, "Confirmation").getByRole("button", { name: "Read the dataset again" }).click();
  await button(page, `Take over the session of the dataset ${DATASET}…`).click();
  await button(page, "Take over this session").click();
  await page.locator(".fate", { hasText: "This page took over the session." }).getByRole("button", { name: "Read the dataset again" }).click();
  await atItems(page);
  await expect(shown(page).locator(".member").filter({ has: page.locator(".place", { hasText: /^\/label$/u }) })).toContainText(`operator:${NAME}`);
  watcher.clean();
});

test("a lock while a confirmation is out: nothing of it is known, the page keeps nothing of it, and the server has made it", async ({ page, origin, watcher, request }) => {
  expectOperator(watcher, origin, [], routes());
  await atDataset(page, origin);
  await takenOver(page);
  await atItems(page);
  await button(page, "Confirm /label…").click();
  let reached = (): void => undefined;
  const arrived = new Promise<void>((resolve) => (reached = resolve));
  let release = (): void => undefined;
  const released = new Promise<void>((resolve) => (release = resolve));
  await page.route(`${origin}${CHANGE}`, async (route) => {
    const answer = await route.fetch();
    reached();
    await released;
    try {
      await route.fulfill({ response: answer });
    } catch {
      // the lock ended the request: the case under test
    }
  });
  await sendConfirm(page).click();
  await arrived;
  await expect(fate(page, "Confirmation").getByRole("status")).toContainText("is being sent. Nothing is known of it yet.");
  await button(page, "Forget the token").click();
  await expect(status(page)).toHaveText(SHELL.forgotten);
  await expect(page.getByText(TOLD.locked)).toBeVisible();
  const left = (await pageTexts(page)).texts.join("\n");
  for (const text of [DATASET, "Things", ">/label", NAME, CLI]) {
    expect(left.split(text).length - 1, text).toBe(0);
  }
  release();
  const held = (await heldOf(request, origin)).get("/label");
  expect([held?.value, held?.entry?.by]).toEqual([LABEL, `operator:${NAME}`]);
  watcher.clean();
});

test("the queue and what the draft changes lead to the descriptor as the draft holds it, and each back to where it was", async ({ page, origin, watcher }) => {
  expectOperator(watcher, origin, [], routes());
  await atDataset(page, origin);
  await takenOver(page);
  for (const [through, back] of [["What the draft changes", "Back to what the draft changes"], ["Queue", "Back to the queue"]] as const) {
    await button(page, through).click();
    await button(page, "Open items in the draft").first().click();
    await expect(page.getByRole("heading", { name: `Descriptor items in the draft of ${DATASET}` })).toBeFocused();
    // The draft's value, which the release the queue is of has not.
    await expect(shown(page)).toContainText("Things <b>of note</b>");
    await expect(button(page, "Confirm /label…")).toBeVisible();
    await button(page, back).click();
    await expect(button(page, "Open items in the draft").first()).toBeVisible();
    await button(page, "This dataset").click();
  }
  watcher.clean();
});

test("a confirmation whose answer is lost and whose draft another operator then publishes, and withdraws: the notice says that it may have been made, where it is seen, and why it may not be", async ({ page, origin, watcher, request }) => {
  expectOperator(watcher, origin, [], routes());
  await atDataset(page, origin);
  await takenOver(page);
  await atItems(page);
  await button(page, "Confirm /label…").click();
  const url = `${origin}${CHANGE}`;
  await page.route(url, async (route) => {
    expect((await route.fetch()).status()).toBe(200);
    await route.abort("connectionreset");
  });
  await sendConfirm(page).click();
  await expect(fate(page, "Confirmation").getByRole("status")).toContainText(TOLD.over);
  await page.unroute(url);
  line.run(["session", "take-over", DATASET]);
  line.run(line.ending(line.run(["changes", DATASET]), `aibi session publish ${DATASET} --state`, 2));
  const { session, labels } = await stateOf(request, origin);
  // The command as the notice gives it, which is of the descriptor that was written.
  const [show = ""] = await commandsOf(fate(page, "Confirmation"));
  expect(show).toBe(`aibi show ${DATASET} items`);
  const stated = (): readonly unknown[] => {
    const said = line.run(show.split(" ").slice(1));
    const { curation } = JSON.parse(said.slice(said.indexOf("{"))) as { curation: Readonly<Record<string, Held["entry"]>> };
    return [curation["/label"]?.status, curation["/label"]?.by];
  };
  try {
    await fate(page, "Confirmation").getByRole("button", { name: "Read the dataset again" }).click();
    await expect(dataset(page).locator(".release")).toHaveCount(labels.length);
    expect(session).toBeNull();
    await expect(fate(page, "Confirmation").getByRole("status")).toContainText(TOLD.over);
    expect(stated()).toEqual(["asserted", `operator:${NAME}`]);
  } finally {
    // The other tests begin from the release that was the latest before.
    line.run(["withdraw", DATASET, String(Math.max(...labels.map(({ label }) => label)))]);
  }
  // Then the latest release has nothing of it, though it was made and published.
  expect(stated()).not.toEqual(["asserted", `operator:${NAME}`]);
  await expect(fate(page, "Confirmation").getByRole("status")).toContainText("If it does not, this was not made, or the draft was discarded, or what it confirmed was changed after it, or the release that held it was withdrawn.");
  watcher.clean();
});

test.describe("a relationship and a coverage (D486)", () => {
  const ORCHARD = "orchard";
  const AT = `/operator/datasets/${ORCHARD}`;
  const REL = "rel:harvests.tree_id";
  const COV = "cov:harvests.tree_id";
  const WRITTEN = "Who was picked from <i>which</i> tree";
  const ofOrchard = sessionsOf(ORCHARD);
  const whole = (page: Page): Locator => button(page, "Confirm the whole descriptor in the draft");
  const paths = (): string[] => [AT, `${AT}/queue`, `${AT}/session/preview`, `${AT}/session/change`, `${AT}/session/take-over`];

  /** What the draft of the open session holds of a descriptor, by its field. */
  async function held(request: APIRequestContext, origin: string, descriptor: string): Promise<Readonly<Record<string, Held | undefined>>> {
    const { session } = await ofOrchard.stateOf(request, origin);
    const answer = await api(request, "GET", `${origin}${AT}/session/descriptors/${descriptor}?draft=${session?.draft ?? ""}`, { headers: headers() });
    expect(answer.status(), (await answer.text()).slice(0, 500)).toBe(200);
    const { fields } = (await answer.json()) as { fields: { pointer: string; held?: Held }[] };
    return Object.fromEntries(fields.map(({ pointer, held: one }) => [pointer, one]));
  }

  async function taken(page: Page): Promise<void> {
    await button(page, `Take over the session of the dataset ${ORCHARD}…`).click();
    await button(page, "Take over this session").click();
    await page.locator(".fate", { hasText: "This page took over the session." }).getByRole("button", { name: "Read the dataset again" }).click();
  }

  async function at(page: Page, descriptor: string): Promise<void> {
    await button(page, "What the draft holds").click();
    await button(page, `Open ${descriptor}`).click();
    await expect(shown(page).locator(".member").first()).toBeVisible();
  }

  /** The page with the session taken over, at a descriptor of its draft. */
  async function begun(page: Page, origin: string, descriptor: string): Promise<void> {
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken(), NAME);
    await unlocked(page);
    await button(page, `Open ${ORCHARD}`).click();
    await taken(page);
    await at(page, descriptor);
  }

  test.beforeEach(async ({ request, origin, context, watcher }) => {
    await ofOrchard.ended(request, origin);
    line.run(["session", "open", ORCHARD]);
    const edits = [
      { op: "confirm", descriptor: REL, pointers: ["/fields/cardinality"], evidence: EVIDENCE },
      { op: "put", descriptor: { kind: "coverage", id: COV, label: "Every harvest", fields: { relationship: REL, parents: "all" } } },
    ];
    line.run(["session", "change", ORCHARD, "-"], JSON.stringify({ edits }));
    context.on("request", (sent) => {
      if (sent.method() === "GET" && new URL(sent.url()).pathname.startsWith(`${AT}/session/`)) {
        watcher.expect(sent.url(), "failed");
      }
    });
  });

  test.afterEach(async ({ request, origin }) => {
    await ofOrchard.ended(request, origin);
  });

  test("an inferred relationship, one field of it stated with evidence, is confirmed whole by the keyboard, and its definition written and removed; the server holds each as the page said", async ({ page, context, origin, watcher, request }) => {
    const consoled = consoleOf(page);
    const recorded = record(context);
    expectOperator(watcher, origin, [], paths());
    await begun(page, origin, REL);
    const before = await held(request, origin, REL);
    const fields = Object.keys(before).filter((pointer) => before[pointer]?.entry !== undefined);
    expect(fields).toHaveLength(6);
    expect(fields.filter((pointer) => before[pointer]?.entry?.status === "asserted")).toEqual(["/fields/cardinality"]);
    // No field but its label, of those that it has, is confirmed by itself.
    expect(await shown(page).getByRole("button", { name: /^(?:Confirm|Remove) /u }).allTextContents()).toEqual(["Confirm all…", "Confirm /label…", "Confirm /label with evidence…"]);
    await button(page, "Confirm all…").press("Enter");
    await expect(place(page).getByRole("heading", { level: 2 })).toBeFocused();
    await expect(whole(page)).toBeVisible();
    const asked = confirmation(page);
    const words = (await asked.innerText()).replace(/\s+/gu, " ");
    for (const one of ["harvests", "trees", "tree_id", EVIDENCE, `operator:${CLI}`, `operator:${NAME}`, "the whole descriptor", ...fields]) {
      expect(words).toContain(one);
    }
    expect(words).toMatch(/Somebody stated these fields already\. Their name is replaced by the one below: \S* ?\/fields\/cardinality/u);
    const wide = page.viewportSize() ?? { width: 1280, height: 720 };
    for (const width of [wide.width, 320]) {
      await page.setViewportSize({ width, height: wide.height });
      const end = (await whole(page).boundingBox())?.y ?? 0;
      for (const item of await asked.locator(".item").all()) {
        const box = await item.boundingBox();
        expect((box?.y ?? Infinity) + (box?.height ?? Infinity)).toBeLessThanOrEqual(end);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    }
    await page.setViewportSize(wide);
    await whole(page).press("Enter");
    await expect(fate(page, "Confirmation").getByRole("status")).toHaveText(TOLD.confirmed);
    await expect(fate(page, "Confirmation").getByRole("heading")).toBeFocused();
    const after = await held(request, origin, REL);
    expect(Object.keys(after).sort()).toEqual(Object.keys(before).sort());
    for (const pointer of fields) {
      const { value, entry } = after[pointer] ?? {};
      expect([value, entry?.status, entry?.by, entry?.evidence], pointer).toEqual([before[pointer]?.value, "asserted", `operator:${NAME}`, undefined]);
    }

    await button(page, "Back to the descriptor").click();
    await button(page, "Change the definition…").press("Enter");
    await page.getByRole("textbox", { name: /^The new text/u }).fill(WRITTEN);
    await button(page, "Show what this would change…").press("Enter");
    await button(page, "Write this into the draft").press("Enter");
    await expect(page.locator(".fate").last().getByRole("status")).toHaveText(TOLD.written);
    expect((await held(request, origin, REL))["/definition"]?.value).toBe(WRITTEN);
    await button(page, "Back to the descriptor").click();
    await button(page, "Remove /definition…").press("Enter");
    await expect(confirmation(page)).toContainText(WRITTEN);
    expect(await confirmation(page).locator("i").count()).toBe(0);
    await sendRemove(page).press("Enter");
    await expect(fate(page, "Removal").getByRole("status")).toHaveText(TOLD.removed);
    expect((await held(request, origin, REL))["/definition"]).toBeUndefined();

    const records = await recorded.all();
    checkCredentials(records, origin, curatorToken());
    const changes = records.filter((found) => found.url === `${origin}${AT}/session/change`).map((found) => JSON.parse(found.body ?? "null") as Record<string, unknown>);
    expect(changes.map((body) => body["edits"])).toEqual([[{ op: "confirm", descriptor: REL }], [{ op: "set", descriptor: REL, pointer: "/definition", value: WRITTEN }], [{ op: "remove", descriptor: REL, pointer: "/definition" }]]);
    await noSecrets(page, consoled, [curatorToken(), String(changes[0]?.["handle"])]);
    watcher.clean();
  });

  test("a coverage's confirmation names its relationship, which says the tables and is one step from there; of a draft that moved on since, it is refused and the draft is as it was", async ({ page, origin, watcher, request }) => {
    expectOperator(watcher, origin, [[`${AT}/session/change`, 409]], paths());
    await begun(page, origin, COV);
    await button(page, "Confirm all…").click();
    await expect(confirmation(page)).toContainText(REL);
    await expect(confirmation(page)).toContainText("is said by its relationship, which is named above, and not here.");
    await button(page, "Back to the descriptor").click();
    await button(page, "Back to what the draft holds").click();
    await button(page, `Open ${REL}`).click();
    await expect(shown(page)).toContainText("/fields/parent_table");
    await button(page, "Back to what the draft holds").click();
    await button(page, `Open ${COV}`).click();
    await button(page, "Confirm all…").click();
    await expect(whole(page)).toBeVisible();
    line.run(["session", "take-over", ORCHARD]);
    line.run(["session", "set", ORCHARD, COV, "/label", "--text", "Moved on"]);
    const before = await ofOrchard.stateOf(request, origin);
    await whole(page).click();
    await expect(fate(page, "Confirmation").getByRole("status")).toHaveText(TOLD.gone);
    expect(await ofOrchard.stateOf(request, origin)).toEqual(before);
    watcher.clean();
  });

  test("an answer that is lost: nothing is known, nothing is sent again, and the descriptor read again shows that it was made", async ({ page, origin, watcher, request }) => {
    expectOperator(watcher, origin, [], paths());
    await begun(page, origin, REL);
    await button(page, "Confirm all…").click();
    const url = `${origin}${AT}/session/change`;
    let times = 0;
    await page.route(url, async (route) => {
      times += 1;
      expect((await route.fetch()).status()).toBe(200);
      await route.abort("connectionreset");
    });
    await whole(page).click();
    await expect(fate(page, "Confirmation").getByRole("status")).toContainText(TOLD.unknown);
    await expect(fate(page, "Confirmation")).toContainText(REL);
    await page.unroute(url);
    expect(times).toBe(1);
    await fate(page, "Confirmation").getByRole("button", { name: "Read the dataset again" }).click();
    await taken(page);
    await at(page, REL);
    for (const pointer of Object.keys(await held(request, origin, REL)).filter((one) => one !== "/provenance")) {
      await expect(shown(page).locator(".member").filter({ has: page.locator(".place", { hasText: new RegExp(`^${pointer}$`, "u") }) }), pointer).toContainText(`operator:${NAME}`);
    }
    watcher.clean();
  });

  test("a lock while it is out: the page keeps nothing of it, and the server has made it", async ({ page, origin, watcher, request }) => {
    expectOperator(watcher, origin, [], paths());
    await begun(page, origin, REL);
    await button(page, "Confirm all…").click();
    let reached = (): void => undefined;
    const arrived = new Promise<void>((resolve) => (reached = resolve));
    let release = (): void => undefined;
    const released = new Promise<void>((resolve) => (release = resolve));
    await page.route(`${origin}${AT}/session/change`, async (route) => {
      const answer = await route.fetch();
      reached();
      await released;
      try {
        await route.fulfill({ response: answer });
      } catch {
        // the lock ended the request: the case under test
      }
    });
    await whole(page).click();
    await arrived;
    await button(page, "Forget the token").click();
    await expect(status(page)).toHaveText(SHELL.forgotten);
    await expect(page.getByText(TOLD.locked)).toBeVisible();
    const left = (await pageTexts(page)).texts.join("\n");
    for (const text of [ORCHARD, REL, "cardinality", NAME, CLI]) {
      expect(left.split(text).length - 1, text).toBe(0);
    }
    release();
    expect((await held(request, origin, REL))["/label"]?.entry?.by).toBe(`operator:${NAME}`);
    watcher.clean();
  });
});

test.describe("the removal of a whole descriptor (D487), and a table's key (D489)", () => {
  const REL = "rel:harvests.tree_id";
  const COV = "cov:harvests.tree_id";
  const TALL = "trees.tall";
  const GONE = "The draft no longer holds the descriptor. What is published does not change before the session is published.";
  const send = (page: Page): Locator => button(page, "Remove the whole descriptor from the draft");
  const removal = (page: Page): Locator => fate(page, "Removal").last();
  const paths = (dataset: string): string[] => ["", "/queue", "/session/preview", "/session/change", "/session/take-over"].map((end) => `/operator/datasets/${dataset}${end}`);
  const LINKS = { child_columns: ["bed_id"], cardinality: "many-to-one" };

  /** The ids that the draft of the open session holds. */
  async function ids(request: APIRequestContext, origin: string, of: string): Promise<readonly string[]> {
    const { session } = await sessionsOf(of).stateOf(request, origin);
    const answer = await api(request, "GET", `${origin}/operator/datasets/${of}/session/descriptors?draft=${session?.draft ?? ""}`, { headers: headers() });
    expect(answer.status()).toBe(200);
    return ((await answer.json()) as { descriptors: { descriptor: string }[] }).descriptors.map(({ descriptor }) => descriptor);
  }

  /** A session of a dataset, opened and edited at the command line. */
  async function opened(request: APIRequestContext, origin: string, of: string, edits: readonly object[]): Promise<void> {
    await sessionsOf(of).ended(request, origin);
    line.run(["session", "open", of]);
    line.run(["session", "change", of, "-"], JSON.stringify({ edits }));
  }

  /** Taken over in the page, once more or for the first time: the notice of an earlier time stands there until this one has
   * ended, and has no focus. */
  async function taken(page: Page, of: string): Promise<void> {
    await button(page, `Take over the session of the dataset ${of}…`).click();
    await button(page, "Take over this session").click();
    await expect(page.locator("h2:focus", { hasText: "Take-over of the session" })).toHaveCount(1);
    const told = page.locator(".fate").last();
    await expect(told.getByRole("status")).toContainText("This page took over the session.");
    await told.getByRole("button", { name: "Read the dataset again" }).click();
  }

  /** The page with the session taken over, at a descriptor of its draft. */
  async function begun(page: Page, origin: string, of: string, descriptor: string): Promise<void> {
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken(), NAME);
    await unlocked(page);
    await button(page, `Open ${of}`).click();
    await taken(page, of);
    await button(page, "What the draft holds").click();
    if (!descriptor.includes(":") && descriptor.includes(".")) {
      await page.locator('section[aria-label="what the draft holds"]').locator('button[aria-expanded="false"]').filter({ hasText: descriptor.split(".")[0] ?? "" }).first().click();
    }
    await button(page, `Open ${descriptor}`).click();
    await expect(shown(page).locator(".member").first()).toBeVisible();
  }

  const COVERAGE = { op: "put", descriptor: { kind: "coverage", id: COV, label: "Every harvest", fields: { relationship: REL, parents: "all" } } };
  const DERIVED = { op: "put", descriptor: { kind: "column", id: TALL, label: "Tall", fields: { datatype: "category", derived: { op: "value_map", input: "variety", map: { pear: "yes" } } } } };

  test.beforeEach(({ context, watcher }) => {
    context.on("request", (sent) => {
      if (sent.method() === "GET" && /^\/operator\/datasets\/\w+\/session\//u.test(new URL(sent.url()).pathname)) {
        watcher.expect(sent.url(), "failed");
      }
    });
  });

  test.afterEach(async ({ request, origin }) => {
    for (const of of ["orchard", "beds"]) {
      await sessionsOf(of).ended(request, origin);
    }
  });

  test("a relationship that a coverage names, by the keyboard: the coverage first, then the relationship, then a derived column; each confirmation shows every member with what it had, and the draft and its changes are without the three", async ({ page, context, origin, watcher, request }) => {
    const consoled = consoleOf(page);
    const recorded = record(context);
    expectOperator(watcher, origin, [], paths("orchard"));
    await opened(request, origin, "orchard", [COVERAGE, DERIVED]);
    const at = `/operator/datasets/orchard/session`;
    const draft = async (): Promise<string> => (await sessionsOf("orchard").stateOf(request, origin)).session?.draft ?? "";
    const members = async (descriptor: string): Promise<readonly string[]> => {
      const answer = await api(request, "GET", `${origin}${at}/descriptors/${descriptor}?draft=${await draft()}`, { headers: headers() });
      return ((await answer.json()) as { fields: { pointer: string; held?: unknown }[] }).fields.filter(({ held }) => held !== undefined).map(({ pointer }) => pointer);
    };
    await begun(page, origin, "orchard", REL);
    await expect(shown(page)).toContainText("It cannot be removed yet. These name it, and have to change first:");
    expect(await shown(page).getByRole("button", { name: /^Remove this/u }).count()).toBe(0);
    await shown(page).getByRole("button", { name: COV, exact: true }).press("Enter");
    await expect(page.getByRole("heading", { level: 2, name: `Descriptor ${COV} in the draft of orchard` })).toBeFocused();
    const done: string[] = [];
    for (const [descriptor, words] of [[COV, "Remove this coverage…"], [REL, "Remove this relationship…"], [TALL, "Remove this derived column…"]] as const) {
      if (descriptor !== COV) {
        await button(page, "This dataset").click();
        await button(page, "What the draft holds").click();
        if (descriptor === TALL) {
          await page.locator('section[aria-label="what the draft holds"]').locator('button[aria-expanded="false"]').filter({ hasText: "trees" }).first().click();
        }
        await button(page, `Open ${descriptor}`).click();
      }
      const had = await members(descriptor);
      await button(page, words).press("Enter");
      await expect(place(page).getByRole("heading", { level: 2 })).toBeFocused();
      await expect(send(page)).toBeVisible();
      const asked = confirmation(page);
      for (const pointer of had) {
        await expect(asked).toContainText(pointer);
      }
      await expect(asked).toContainText("Otherwise this page cannot write it anew. The command line can, from a file that says all of it.");
      const wide = page.viewportSize() ?? { width: 1280, height: 720 };
      await page.setViewportSize({ width: 320, height: wide.height });
      const end = (await send(page).boundingBox())?.y ?? 0;
      for (const item of await asked.locator(".item").all()) {
        const box = await item.boundingBox();
        expect((box?.y ?? Infinity) + (box?.height ?? Infinity)).toBeLessThanOrEqual(end);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
      await page.setViewportSize(wide);
      await send(page).press("Enter");
      await expect(removal(page).getByRole("status")).toHaveText(GONE);
      await expect(removal(page).getByRole("heading")).toBeFocused();
      done.push(descriptor);
      expect((await ids(request, origin, "orchard")).filter((id) => done.includes(id))).toEqual([]);
      // On to what the draft changes, which lists what an import had given, whole; the other two came and went in the draft.
      await button(page, "Read what the draft changes").press("Enter");
      await expect(page.getByRole("heading", { level: 2, name: /^What the draft changes/u })).toBeFocused();
      if (descriptor === REL) {
        for (const pointer of had) {
          await expect(page.locator("main")).toContainText(pointer);
        }
      }
    }
    const records = await recorded.all();
    checkCredentials(records, origin, curatorToken());
    const changes = records.filter((found) => found.url === `${origin}${at}/change`).map((found) => JSON.parse(found.body ?? "null") as Record<string, unknown>);
    expect(changes.map((body) => body["edits"])).toEqual(done.map((descriptor) => [{ op: "remove_descriptor", descriptor }]));
    await noSecrets(page, consoled, [curatorToken(), String(changes[0]?.["handle"])]);
    watcher.clean();
  });

  test("under a smallest count, a column that is withheld before stands by name above the button, and the public tool answers for it after: of a relationship, where no table that the edit names has it, a coverage and a derived column", async ({ page, origin, watcher, request }) => {
    expectOperator(watcher, origin, [], paths("beds"));
    const put = (id: string, kind: string, fields: object): object => ({ op: "put", descriptor: { kind, id, label: id, fields } });
    const category = (descriptor: string): object => ({ op: "set", descriptor, pointer: "/fields/datatype", value: "category" });
    const keyed = [
      { op: "set", descriptor: "dataset", pointer: "/fields/disclosure", value: { min_cell_count: 2 } },
      category("picks.bed_id"),
      category("beds.bed_id"),
      category("plans.plan_id"),
      { op: "set", descriptor: "picks", pointer: "/fields/primary_key", value: ["bed_id", "kind"] },
      put("rel:picks.picked", "relationship", { ...LINKS, child_table: "picks", parent_table: "beds", parent_columns: ["bed_id"], role: "picked" }),
    ];
    const covering = (record_filter: object): object => put("cov:picks.picked", "coverage", { relationship: "rel:picks.picked", parents: "all", record_filter });
    const planned = put("rel:beds.planned", "relationship", { ...LINKS, child_table: "beds", parent_table: "plans", parent_columns: ["plan_id"], role: "planned" });
    const cases = [
      ["rel:beds.planned", "picks.kind", "Remove this relationship…", [...keyed, covering({ kind: ["fig", "pear", "plum"] }), planned]],
      ["cov:picks.picked", "picks.kind", "Remove this coverage…", [...keyed, covering({ bed_id: ["b1", "b2", "b3", "b4", "b5", "b6"] })]],
      ["beds.wet", "beds.soil", "Remove this derived column…", [...keyed, put("beds.wet", "column", { datatype: "category", identifier: true, derived: { op: "value_map", input: "soil", map: { clay: "wet" } } })]],
    ] as const;
    for (const [descriptor, column, words, edits] of cases) {
      await opened(request, origin, "beds", edits);
      /** What the public tool says of the column, over the rows of its own table. */
      const said = async (): Promise<string> => {
        const document = { aibi: "1", dataset: "beds@draft", unit: column.split(".")[0], cohorts: { every: { all: [] } }, views: [{ analysis: "summary.distribution", cohorts: ["every"], params: { columns: [{ column }] } }] };
        const answer = await request.post(`${origin}/api/tools/run_analysis`, { data: { document } });
        const body = (await answer.json()) as { refusals?: { code: string; path: string }[] };
        return body.refusals === undefined ? "answered" : body.refusals.map(({ code, path }) => `${code} ${path}`).join(", ");
      };
      expect(await said(), descriptor).toBe("WITHHELD_UNDER_K /views/0/params/columns/0/column");
      await begun(page, origin, "beds", descriptor);
      await button(page, words).click();
      await expect(send(page)).toBeVisible();
      const asked = (await confirmation(page).innerText()).replace(/\s+/gu, " ");
      const sentence = "Under a smallest count, a distribution or a comparison withholds the values of these columns before, because they may tell records apart, and not after. They may be shown:";
      const [, after = ""] = asked.split(sentence);
      expect(after.trim().startsWith(`Column: ${column}`), `${descriptor}: ${asked.slice(0, 1_500)}`).toBe(true);
      expect(asked.indexOf(sentence)).toBeLessThan(asked.indexOf("the whole descriptor"));
      expect(await said(), descriptor).toBe("WITHHELD_UNDER_K /views/0/params/columns/0/column");
      await send(page).click();
      await expect(removal(page).getByRole("status")).toHaveText(GONE);
      expect(await said(), descriptor).toBe("answered");
      await button(page, "Forget the token").click();
      await expect(status(page)).toHaveText(SHELL.forgotten);
    }
    watcher.clean();
  });

  test("a table's key, by the keyboard, under a smallest count (D489): one that two rows have is refused and the choice stands; another of two columns, in the order they are pressed, uncovers a column, which stands by name above the button; then none; what the draft holds and the public tool answers after each", async ({ page, context, origin, watcher, request }) => {
    const recorded = record(context);
    const at = "/operator/datasets/beds/session";
    expectOperator(watcher, origin, [[`${at}/change`, 422]], paths("beds"));
    await opened(request, origin, "beds", [
      { op: "set", descriptor: "dataset", pointer: "/fields/disclosure", value: { min_cell_count: 2 } },
      { op: "set", descriptor: "picks.bed_id", pointer: "/fields/datatype", value: "category" },
      { op: "set", descriptor: "picks", pointer: "/fields/primary_key", value: ["bed_id", "kind"] },
    ]);
    const said = async (): Promise<string> => {
      const document = { aibi: "1", dataset: "beds@draft", unit: "picks", cohorts: { every: { all: [] } }, views: [{ analysis: "summary.distribution", cohorts: ["every"], params: { columns: [{ column: "picks.bed_id" }] } }] };
      const body = (await (await request.post(`${origin}/api/tools/run_analysis`, { data: { document } })).json()) as { refusals?: { code: string }[] };
      return body.refusals?.map(({ code }) => code).join(", ") ?? "answered";
    };
    const key = async (): Promise<unknown> => {
      const { session } = await sessionsOf("beds").stateOf(request, origin);
      const answer = await api(request, "GET", `${origin}${at}/descriptors/picks?draft=${session?.draft ?? ""}`, { headers: headers() });
      return ((await answer.json()) as { fields: { pointer: string; held?: { value: unknown } }[] }).fields.find(({ pointer }) => pointer === "/fields/primary_key")?.held?.value;
    };
    const form = page.locator('section[aria-label="a key that you choose for the draft"]');
    const chosen = form.getByRole("status").getByRole("listitem");
    const asked = page.getByRole("group", { name: /^Change .*\?$/u });
    const write = button(page, "Write this into the draft");
    const told = page.locator(".fate").last();
    expect([await said(), await key()]).toEqual(["WITHHELD_UNDER_K", ["bed_id", "kind"]]);
    await begun(page, origin, "beds", "picks");
    await button(page, "Choose its key…").press("Enter");
    await expect(page.getByRole("heading", { level: 2, name: "Choose the key of picks in the draft of the dataset beds" })).toBeFocused();
    await expect(form.getByRole("button", { name: /^Add /u })).toHaveText([/bed_id/u, /kind/u, /weight/u]);
    await button(page, "Add weight").press("Enter");
    await button(page, "Show what this would change…").press("Enter");
    await write.press("Enter");
    await expect(told.getByRole("status")).toContainText("The server refused this change, so it was not made and the draft is as it was.");
    await expect(told).toContainText("KEY_NOT_UNIQUE");
    expect(await key()).toEqual(["bed_id", "kind"]);
    await expect(chosen).toHaveText(["weight"]);

    await button(page, "Add kind").press("Enter");
    await expect(chosen).toHaveText(["weight", "kind"]);
    await button(page, "Show what this would change…").press("Enter");
    await expect(write).toBeVisible();
    const words = (await asked.innerText()).replace(/\s+/gu, " ");
    const places = ["because they may tell records apart, and not after. They may be shown: Column: picks.bed_id", "it is given this key, its columns in this order, in place of any that it has now: Value: a list: \"weight\" \"kind\"", "An erasure finds a row by the key", "The rows are read only when this is sent."].map((part) => words.indexOf(part));
    expect(places, words.slice(0, 2_000)).toEqual([...places].sort((a, b) => a - b));
    expect(places[0]).toBeGreaterThan(-1);
    const wide = page.viewportSize() ?? { width: 1280, height: 720 };
    await page.setViewportSize({ width: 320, height: wide.height });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    await page.setViewportSize(wide);
    expect(await said()).toBe("WITHHELD_UNDER_K");
    await write.press("Enter");
    await expect(told.getByRole("status")).toHaveText(TOLD.written);
    expect([await said(), await key()]).toEqual(["answered", ["weight", "kind"]]);

    await button(page, "Back to the descriptor").press("Enter");
    await button(page, "Choose its key…").press("Enter");
    await button(page, "Show what it would change to say that the table has no key…").press("Enter");
    await expect(asked).toContainText("it is said to have no key, in place of any that it has now");
    await write.press("Enter");
    await expect(told.getByRole("status")).toHaveText(TOLD.written);
    expect([await said(), await key()]).toEqual(["INVALID_UNIT", null]);
    const changes = (await recorded.all()).filter((found) => found.url === `${origin}${at}/change`).map((found) => (JSON.parse(found.body ?? "null") as { edits: unknown }).edits);
    expect(changes).toEqual([["weight"], ["weight", "kind"], null].map((value) => [{ op: "set", descriptor: "picks", pointer: "/fields/primary_key", value }]));
    watcher.clean();
  });

  test("a table that a relationship leads to cannot be said to have no key: the server says so before there is a button, and the draft is as it was (D489)", async ({ page, origin, watcher, request }) => {
    expectOperator(watcher, origin, [["/operator/datasets/orchard/session/preview", 422]], paths("orchard"));
    await opened(request, origin, "orchard", [COVERAGE]);
    const before = await sessionsOf("orchard").stateOf(request, origin);
    await begun(page, origin, "orchard", "trees");
    await button(page, "Choose its key…").click();
    await button(page, "Show what it would change to say that the table has no key…").click();
    await expect(page.locator("main")).toContainText(REL);
    await expect(button(page, "Write this into the draft")).toHaveCount(0);
    // The page points to the choice, and to nothing that drops it.
    const under = page.locator('section[aria-label="what the key would change"]');
    await expect(under).toContainText("What you gave still stands: go back to it above, change it, and ask again.");
    await expect(under.getByRole("button")).toHaveText(["Change what you chose"]);
    expect((await sessionsOf("orchard").stateOf(request, origin)).session?.draft).toBe(before.session?.draft);
    watcher.clean();
  });

  test("a draft that moved on: it is refused and the draft is as it was; an answer that is lost: nothing is sent again, and the way the notice tells shows that it was made", async ({ page, origin, watcher, request }) => {
    const change = "/operator/datasets/orchard/session/change";
    expectOperator(watcher, origin, [[change, 409]], paths("orchard"));
    await opened(request, origin, "orchard", [COVERAGE]);
    await begun(page, origin, "orchard", COV);
    await button(page, "Remove this coverage…").click();
    await expect(send(page)).toBeVisible();
    line.run(["session", "take-over", "orchard"]);
    line.run(["session", "set", "orchard", COV, "/label", "--text", "Moved on"]);
    const before = await sessionsOf("orchard").stateOf(request, origin);
    await send(page).click();
    await expect(removal(page).getByRole("status")).toHaveText("The server refused this removal, so it was not made: the session or its draft is no longer the one this page showed, or no session is open. This page no longer holds the session. Read the dataset again.");
    expect(await sessionsOf("orchard").stateOf(request, origin)).toEqual(before);

    await removal(page).getByRole("button", { name: "Read the dataset again" }).click();
    await taken(page, "orchard");
    await button(page, "What the draft holds").click();
    await button(page, `Open ${COV}`).click();
    await button(page, "Remove this coverage…").click();
    let times = 0;
    await page.route(`${origin}${change}`, async (route) => {
      times += 1;
      expect((await route.fetch()).status()).toBe(200);
      await route.abort("connectionreset");
    });
    await send(page).click();
    await expect(removal(page).getByRole("status")).toContainText("Then read what its draft holds: the descriptor is not among it if this was made.");
    await page.unroute(`${origin}${change}`);
    expect(times).toBe(1);
    await removal(page).getByRole("button", { name: "Read the dataset again" }).click();
    await taken(page, "orchard");
    await button(page, "What the draft holds").click();
    await expect(button(page, `Open ${REL}`)).toBeVisible();
    await expect(button(page, `Open ${COV}`)).toHaveCount(0);
    watcher.clean();
  });

  test("a lock while it is out: the page keeps nothing of it, and the server has made it; the command line writes it anew", async ({ page, origin, watcher, request }) => {
    expectOperator(watcher, origin, [], paths("orchard"));
    await opened(request, origin, "orchard", [COVERAGE]);
    await begun(page, origin, "orchard", COV);
    await button(page, "Remove this coverage…").click();
    const number = String((await sessionsOf("orchard").stateOf(request, origin)).session?.session);
    await expect(place(page)).toContainText("To write a descriptor anew from a file, use the command line:");
    await expect(place(page)).toContainText(number);
    let reached = (): void => undefined;
    const arrived = new Promise<void>((resolve) => (reached = resolve));
    let release = (): void => undefined;
    const released = new Promise<void>((resolve) => (release = resolve));
    await page.route(`${origin}/operator/datasets/orchard/session/change`, async (route) => {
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
    await button(page, "Forget the token").click();
    await expect(status(page)).toHaveText(SHELL.forgotten);
    await expect(page.getByText("A removal of a whole descriptor was being sent when this page locked. Nothing is known of it:")).toBeVisible();
    const left = (await pageTexts(page)).texts.join("\n");
    for (const text of ["orchard", COV, "Every harvest", NAME, CLI]) {
      expect(left.split(text).length - 1, text).toBe(0);
    }
    release();
    expect(await ids(request, origin, "orchard")).not.toContain(COV);
    // The way that the page names, in its order.
    line.run(["status"]);
    line.run(["session", "take-over", "orchard"]);
    const file = path.join(mkdtempSync(path.join(os.tmpdir(), "aibi-e2e-put-")), "coverage.json");
    writeFileSync(file, JSON.stringify(COVERAGE.descriptor));
    line.run(["session", "put", "orchard", file]);
    rmSync(path.dirname(file), { recursive: true });
    expect(await ids(request, origin, "orchard")).toContain(COV);
    watcher.clean();
  });
});
