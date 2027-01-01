/**
 * A field of a session's draft confirmed as it stands, and one removed, in the browser (D481), on the real server, against the
 * real command line. Held here, and nowhere else: that what the page says became of either is what the server did, read from
 * its state and its audit trail; that each is sent as the server said it would change the draft, so that one of a page that is
 * behind is refused and the draft is as it was; that an answer that is lost, and a lock, leave neither told as made, refused
 * or not sent; that the way the notice tells then shows what became of it; and that the queue, and what the draft changes,
 * lead to the descriptor as the draft holds it. And the same of a relationship and a coverage confirmed whole (D486), on a
 * dataset whose relationship the server inferred.
 */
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
  written: "The draft holds the text you typed now, as stated by you. What is published does not change before the session is published.",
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
    await button(page, "Write this text into the draft").press("Enter");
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
