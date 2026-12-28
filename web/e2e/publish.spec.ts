/**
 * A curation session's draft published in the browser (D479), on the real server, against the real command line and the
 * public tools. Held here, and nowhere else: that what the page says a publish would change of what is hidden is what the
 * public tools serve otherwise once it is made, to who names no release, and that who names the one from before is served
 * what they were; that the notice's label and manifest are the server's; that nothing is published where what the draft
 * holds, its session or its state is another than what the page listed; that a publish cut on its way, killed or locked is
 * told as neither made nor refused, with the manifest by which the person finds out, and is made once at most; that a
 * take-over stops one that has not arrived; and that the way to the command line works as its sentence says.
 */
import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { CutProxy } from "./cut-proxy";
import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, listings, noSecrets, pageTexts, record, SHELL, status, unlock, unlocked } from "./operator-kit";
import { curatorToken, servers } from "./servers";
import { CLI, CommandLine, commandsOf, follow, headers, numberOf, sessionsOf, type State } from "./session-kit";

const DATASET = "publishes";
const BASE = `/operator/datasets/${DATASET}`;
const TAKE = `${BASE}/session/take-over`;
const PUBLISH = `${BASE}/session/publish`;
/** Names that no release and no proposal of the fixture holds. */
const NAME = "e2e publish operator";
const MADE = `operator:${NAME} publish`;

const TOLD = {
  done: "The draft was published as a release, and the session has ended. Readers who name no release are served the dataset's latest one.",
  out: "The publish is being sent. Nothing is known of it yet.",
  gone: "The server refused this publish, so nothing was published. One of these is so: the session is no longer this page's; what its draft changes is no longer what this page showed; the release it was opened from is no longer the latest; or no session is open. This page no longer holds the session. Read the dataset again.",
  unknown:
    "Nothing is known of this publish: it may have been made, and if not, the request may still arrive and make it. Read the dataset again, and look at its releases first. If a new one with the manifest below is listed there, the draft was published. If there is none, and the session with the number below is still open, take that one over: once the server says that it is taken over, this publish can no longer be made. If the server says that the dataset is busy, the publish may be running: read the dataset again. If there is neither that release nor that session, the publish was not made, and can no longer be. Another session can be open there: this notice is no reason to take that one over.",
  locked:
    "A publish of a draft was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again, and look at its releases first, whether or not a session is open. A new one may be this publish's or another operator's: if it holds your changes, the draft was published. One that was withdrawn since can have been it, and shows nothing of what it held. If there is none, and the session you published from is still open, take that one over: once the server says that it is taken over, this publish can no longer be made. If the server says that the dataset is busy, the publish may be running: read the dataset again. If that session is no longer open, and no new release holds your changes or was withdrawn, the publish was not made, and can no longer be. Another session can be open there: this notice is no reason to take that one over.",
  large: "The draft's changes are more than this page shows for one confirmation",
} as const;

const { stateOf, ended, trail } = sessionsOf(DATASET);

const dataset = (page: Page): Locator => page.locator('section[aria-label="dataset"]');
const changes = (page: Page): Locator => page.locator('section[aria-label="what the draft changes"]');
const button = (page: Page, name: string): Locator => page.getByRole("button", { name, exact: true });
const askPublish = (page: Page): Locator => button(page, `Publish the draft of the dataset ${DATASET}…`);
const confirmation = (page: Page): Locator => page.getByRole("group", { name: `Publish the draft of the dataset ${DATASET}?`, exact: true });
const send = (page: Page): Locator => button(page, "Publish this draft as a release");
const fate = (page: Page): Locator => page.getByRole("group", { name: /^Publish of the draft/u });

async function atDataset(page: Page, origin: string): Promise<void> {
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
  await button(page, `Open ${DATASET}`).click();
  await expect(dataset(page).locator(".release").first()).toBeVisible();
}

/** From the dataset to the confirmation of a publish: the session taken over in the page, and its changes read. */
async function atPublish(page: Page): Promise<void> {
  await button(page, `Take over the session of the dataset ${DATASET}…`).click();
  await button(page, "Take over this session").click();
  const taken = page.getByRole("group", { name: /^Take-over of the session/u });
  await expect(taken.getByRole("status")).toHaveText("This page took over the session. Read the dataset again to go on with it.");
  await taken.getByRole("button", { name: "Read the dataset again" }).click();
  await expect(page.getByText("This page holds this session.")).toBeVisible();
  await button(page, "What the draft changes").click();
  await expect(changes(page).locator(".change").first()).toBeVisible();
}

/** The rows of the items, as a public client without a token is served them: of the release named, or of none. */
async function served(request: APIRequestContext, origin: string, release: number | null = null): Promise<unknown> {
  const answer = await api(request, "POST", `${origin}/api/tools/describe_dataset`, { data: { dataset: DATASET, ...(release === null ? {} : { release }) } });
  expect(answer.status(), (await answer.text()).slice(0, 500)).toBe(200);
  const { tables, release: named } = (await answer.json()) as { release: { label: number; manifest: string }; tables: { id: string; label?: unknown; rows: { count: unknown } }[] };
  const items = tables.find(({ id }) => id === "items");
  return { rows: items?.rows.count, label: JSON.stringify(items?.label ?? null), release: named.label, manifest: named.manifest };
}

/** The open proposals of the dataset, as its queue lists them: each by its id, whether it is not of the latest release. */
async function stale(request: APIRequestContext, origin: string): Promise<Map<number, boolean>> {
  const found = (await (await api(request, "GET", `${origin}${BASE}/queue`, { headers: headers() })).json()) as { proposals: { id: number; stale: boolean }[] };
  return new Map(found.proposals.map((one) => [one.id, one.stale]));
}

/** An agent's proposal of the items' label, and its id. */
async function proposed(request: APIRequestContext, origin: string, value: string): Promise<number> {
  const given = { dataset: DATASET, agent: "e2e", descriptor: "items", pointer: "/label", value, evidence: "Seen in the README" };
  expect((await api(request, "POST", `${origin}/api/tools/propose_descriptor`, { data: given })).status()).toBe(200);
  return Math.max(...(await stale(request, origin)).keys());
}

/** The names of the page's headings, from the browser's own accessibility tree. */
async function headings(page: Page): Promise<string[]> {
  const session = await page.context().newCDPSession(page);
  const { nodes } = await session.send("Accessibility.getFullAXTree");
  await session.detach();
  return nodes.filter(({ role }) => role?.value === "heading").map(({ name }) => String(name?.value));
}

const latestOf = (state: State): State["labels"][number] => state.labels.reduce((one, other) => (one.label > other.label ? one : other), { label: 0, manifest: "" });

/** A proposal of a label, accepted into the session that the command line holds. */
async function accepted(request: APIRequestContext, origin: string, value: string): Promise<number> {
  const id = await proposed(request, origin, value);
  edit({ op: "accept", proposal: id });
  return id;
}

const routes = (): string[] => [BASE, `${BASE}/queue`, `${BASE}/session/changes`, TAKE, PUBLISH];

let line: CommandLine;
/** Edits of the draft, by the command line, which holds the session. */
const edit = (...edits: readonly Readonly<Record<string, unknown>>[]): string => line.run(["session", "change", DATASET, "-"], JSON.stringify({ edits }));
const setting = (min_cell_count: number | null): Readonly<Record<string, unknown>> => ({ op: "set", descriptor: "dataset", pointer: "/fields/disclosure", value: { min_cell_count } });
const withheld = (value: boolean): Readonly<Record<string, unknown>> => ({ op: "set", descriptor: "items", pointer: "/fields/withhold_under_k", value });
let turn = 0;
/** A session of the command line's whose draft holds a label no release has. */
function drafted(): string {
  turn += 1;
  const label = `Things ${String(Date.now())} ${String(turn)}`;
  line.run(["session", "open", DATASET]);
  edit({ op: "set", descriptor: "items", pointer: "/label", value: label });
  return label;
}

test.beforeEach(async ({ request, origin }) => {
  await ended(request, origin);
  line = new CommandLine(origin);
});

test.afterEach(async ({ request, origin }) => {
  line.end();
  await ended(request, origin);
});

test("a draft is published by the keyboard alone, with everything of it above its button; the public tools serve then what the page said, and the release from before what it served", async ({ page, context, origin, bundle, watcher, request }) => {
  // A release that hides the items, whose rows the draft shows.
  line.run(["session", "open", DATASET]);
  edit(setting(2), withheld(true), { op: "set", descriptor: "items", pointer: "/label", value: `Hidden ${String(Date.now())}` });
  line.run(["session", "publish", DATASET]);
  const first = latestOf(await stateOf(request, origin));
  line.run(["session", "open", DATASET]);
  edit(withheld(false));
  const value = "Things <b>of note</b>";
  const id = await accepted(request, origin, value);
  const left = await proposed(request, origin, `Left open ${String(Date.now())}`);
  const { session } = await stateOf(request, origin);
  const before = (await served(request, origin)) as { rows: unknown };
  expect(before.rows ?? null).toBeNull();
  const from = trail(servers().bundles[bundle]).length;

  const consoled = consoleOf(page);
  const recorded = record(context);
  expectOperator(watcher, origin, [], routes());
  listings(watcher, context);
  await atDataset(page, origin);
  await atPublish(page);

  await askPublish(page).press("Enter");
  const asked = confirmation(page);
  await expect(asked.getByRole("heading").first()).toBeFocused();
  const hidden = asked.getByRole("region", { name: "What is hidden, before and after" });
  await expect(hidden.locator(".item")).toHaveText([
    "Before is the latest published release, which the session was opened from. After is the draft, as the next release.",
    /^\s*These tables are set to be withheld \(withhold_under_k\) before, and not after\. What that hides of them may be shown:$/u,
    "Table: items",
    "min_cell_count before: 2",
    "min_cell_count after: 2",
    "Row ids before: allowed",
    "Row ids after: allowed",
    "Once this is published, readers who name no release are served by what holds after. Releases that are published already go on serving what they serve now.",
  ]);
  for (const words of [value, first.manifest, session?.draft ?? "none", `Proposal: ${String(id)}`, "This cannot be undone.", "What was read before a withdrawal stays read.", "Every other open proposal stays open. It is then listed as not made against the latest published release", NAME]) {
    await expect(asked).toContainText(words);
  }
  expect(await asked.locator("b").count()).toBe(0);
  // Cancelled, the focus is on its button; nothing was sent.
  await asked.getByRole("button", { name: "Cancel" }).press("Enter");
  await expect(askPublish(page)).toBeFocused();
  await page.keyboard.press("Enter");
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
  expect(trail(servers().bundles[bundle], from).filter((entry) => entry === MADE)).toEqual([]);

  expect((await stale(request, origin)).get(left)).toBe(false);
  await send(page).press("Enter");
  await expect(fate(page).getByRole("status")).toHaveText(TOLD.done);
  expect(await headings(page)).toContain(`Publish of the draft of the dataset ${DATASET}`);
  await expect(fate(page).getByRole("heading")).toBeFocused();
  // At 320 pixels, where the heading wraps, it is under the box's upper edge, whole. A legend that is laid out on that
  // edge starts where the box does, and the edge is drawn halfway down it.
  const box = await fate(page).boundingBox();
  const heading = await fate(page).locator("legend").boundingBox();
  expect(heading?.y ?? 0).toBeGreaterThanOrEqual((box?.y ?? Infinity) + 2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
  await page.setViewportSize(wide);

  // The server's own state is what the notice says, and the proposal is closed.
  const now = await stateOf(request, origin);
  const latest = latestOf(now);
  expect([now.session, latest]).toMatchObject([null, { label: first.label + 1, manifest: session?.draft }]);
  await expect(fate(page)).toContainText(`Published as @${String(latest.label)}. Its manifest: ${latest.manifest}`);
  expect(trail(servers().bundles[bundle], from)).toEqual([`operator:${NAME} take_over`, MADE]);
  // The other open proposal is what its confirmation said: open still, and not of the latest release.
  const open = await stale(request, origin);
  expect([open.has(id), open.get(left)]).toEqual([false, true]);
  // Who names no release is served the rows; who names the one from before, what they were.
  expect(await served(request, origin)).toMatchObject({ rows: 3, release: latest.label, manifest: latest.manifest });
  expect(await served(request, origin, first.label)).toEqual(before);

  // What it is sent back to: the release is listed, and no session is open.
  await fate(page).getByRole("button", { name: "Read the dataset again" }).press("Enter");
  await expect(dataset(page).locator(".release").filter({ hasText: latest.manifest })).toHaveCount(1);
  await expect(button(page, `Open a curation session on the dataset ${DATASET}…`)).toBeVisible();
  const records = await recorded.all();
  checkCredentials(records, origin, curatorToken());
  const bodies = records.filter(({ url }) => url === `${origin}${PUBLISH}`).map(({ body }) => JSON.parse(body ?? "{}") as Record<string, unknown>);
  expect(bodies.map((body) => Object.keys(body))).toEqual([["handle", "expected", "state"]]);
  const handles = records.flatMap((sent) => [...(sent.body ?? "").matchAll(/ses_[A-Za-z0-9_-]{43}/gu)].map((found) => found[0]));
  await noSecrets(page, consoled, [curatorToken(), ...handles, ...records.flatMap((sent) => sent.headers["aibi-csrf"] ?? [])]);
  watcher.clean();
});

for (const [moved, how] of [
  // One it accepted and then set over, which is not the draft's own: the draft stays, and its state moves.
  ["a proposal it accepted was rejected", (id: number) => line.run(["reject", DATASET, String(id)])],
  [
    "the session was taken over and its draft changed",
    () => {
      line.run(["session", "take-over", DATASET]);
      return edit({ op: "set", descriptor: "items.label", pointer: "/definition", value: "Changed behind the page" });
    },
  ],
] as const) {
  test(`the draft changed between showing and pressing, since ${moved}: the publish is refused, nothing is published, and the page no longer holds the session`, async ({ page, context, origin, watcher, request }) => {
    drafted();
    const id = await accepted(request, origin, `Accepted ${String(Date.now())}`);
    edit({ op: "set", descriptor: "items", pointer: "/label", value: "Set over it" });
    expectOperator(watcher, origin, [[PUBLISH, 409]], routes());
    listings(watcher, context);
    await atDataset(page, origin);
    await atPublish(page);
    await askPublish(page).click();
    await expect(send(page)).toBeVisible();
    how(id);
    const before = await stateOf(request, origin);
    await send(page).click();
    await expect(fate(page).getByRole("status")).toHaveText(TOLD.gone);
    await expect(fate(page)).toContainText("The request was refused.");
    expect(await stateOf(request, origin)).toEqual(before);
    await fate(page).getByRole("button", { name: "Read the dataset again" }).click();
    await expect(button(page, `Take over the session of the dataset ${DATASET}…`)).toBeVisible();
    watcher.clean();
  });
}

test("a publish whose connection is cut is told as unknown where it was made, with the manifest that finds it, and as done where it never arrived; it is made once; and one that arrives after a take-over is refused", async ({ page, context, bundle, watcher, request }) => {
  test.setTimeout(120_000);
  const at = servers().cuts[bundle].publishes;
  const proxy = await CutProxy.to(at.port, headers());
  line.end();
  line = new CommandLine(at.origin);
  try {
    const { origin } = proxy;
    watcher.expect(`${origin}/favicon.ico`, 404);
    expectOperator(watcher, origin, [[PUBLISH, 409]], routes());
    listings(watcher, context);
    const recorded = record(context);
    await ended(request, at.origin);
    const asked = async (): Promise<string> => {
      drafted();
      const { session } = await stateOf(request, at.origin);
      await atDataset(page, origin);
      await atPublish(page);
      await askPublish(page).click();
      return session?.draft ?? "none";
    };
    for (const [cut, told, answers] of [
      ["idle", TOLD.done, [null, 200]],
      ["answered", TOLD.unknown, [200, 409]],
    ] as const) {
      const draft = await asked();
      const from = trail(at).length;
      proxy.cut(PUBLISH, cut);
      await send(page).click();
      await expect(fate(page).getByRole("status"), cut).toHaveText(told);
      expect(proxy.posts, cut).toEqual(answers);
      expect(trail(at, from), cut).toEqual([MADE]);
      // The manifest it names is that of the release the server lists: how the person finds out.
      await expect(fate(page)).toContainText(draft);
      const now = await stateOf(request, at.origin);
      expect([now.session, latestOf(now).manifest]).toEqual([null, draft]);
      await fate(page).getByRole("button", { name: "Read the dataset again" }).click();
      await expect(dataset(page).locator(".release").filter({ hasText: draft })).toHaveCount(1);
    }
    // On its way still as the session is taken over: refused as it arrives, and nothing is published.
    await asked();
    const before = await stateOf(request, at.origin);
    proxy.at(PUBLISH, "arrived", () => line.run(["session", "take-over", DATASET]));
    await send(page).click();
    await expect(fate(page).getByRole("status")).toHaveText(TOLD.gone);
    expect(await stateOf(request, at.origin)).toEqual(before);
    // Cut once more, with the operator's rate used up before the browser sends it again: unknown, never refused. The
    // last, since the rate comes back slowly.
    await ended(request, at.origin);
    const draft = await asked();
    const from = trail(at).length;
    proxy.cut(PUBLISH, "drained");
    await send(page).click();
    await expect(fate(page).getByRole("status")).toHaveText(TOLD.unknown);
    expect(proxy.posts).toEqual([200, 409]);
    expect(trail(at, from)).toEqual([MADE]);
    await expect(fate(page)).toContainText(draft);
    await expect(fate(page)).toContainText("The session has this number:");
    checkCredentials(await recorded.all(), origin, curatorToken());
    watcher.clean();
  } finally {
    await proxy.end();
  }
});

test("a lock while a publish is out: nothing of it is known, and the server has made it", async ({ page, context, origin, bundle, watcher, request }) => {
  const label = drafted();
  const { session } = await stateOf(request, origin);
  const from = trail(servers().bundles[bundle]).length;
  expectOperator(watcher, origin, [], routes());
  listings(watcher, context);
  await atDataset(page, origin);
  await atPublish(page);
  await askPublish(page).click();
  let reached = (): void => undefined;
  const arrived = new Promise<void>((resolve) => (reached = resolve));
  let release = (): void => undefined;
  const released = new Promise<void>((resolve) => (release = resolve));
  await page.route(`${origin}${PUBLISH}`, async (route) => {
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
  await expect(fate(page)).toContainText(session?.draft ?? "none");
  await button(page, "Forget the token").click();
  await expect(status(page)).toHaveText(SHELL.forgotten);
  await expect(page.getByText(TOLD.locked)).toBeVisible();
  const left = (await pageTexts(page)).texts.join("\n");
  for (const text of [DATASET, label, NAME, CLI, session?.draft ?? "none"]) {
    expect(left.split(text).length - 1, text).toBe(0);
  }
  release();
  expect(trail(servers().bundles[bundle], from).at(-1)).toBe(MADE);
  // Another operator opens the next session before this one reads the dataset again.
  line.run(["session", "open", DATASET]);
  await page.unroute(`${origin}${PUBLISH}`);
  await unlock(page, curatorToken(), NAME);
  await unlocked(page);
  await button(page, `Open ${DATASET}`).click();
  await expect(page.getByText(TOLD.locked)).toBeVisible();
  // The notice sends them to the releases, where it is, before any session; and the session that is open is another's.
  await expect(dataset(page).locator(".release").filter({ hasText: session?.draft ?? "none" })).toHaveCount(1);
  await expect(dataset(page)).toContainText(`opened by operator:${CLI}`);
  expect((await stateOf(request, origin)).session?.session).not.toBe(session?.session);
  watcher.clean();
});

test("a double press sends one publish, and its second click presses nothing that has come under the pointer", async ({ page, context, origin, bundle, watcher }) => {
  drafted();
  const from = trail(servers().bundles[bundle]).length;
  expectOperator(watcher, origin, [], routes());
  listings(watcher, context);
  await atDataset(page, origin);
  await atPublish(page);
  await askPublish(page).click();
  await send(page).dblclick();
  await expect(fate(page).getByRole("status")).toHaveText(TOLD.done);
  expect(trail(servers().bundles[bundle], from)).toEqual([`operator:${NAME} take_over`, MADE]);
  await expect(changes(page)).toBeVisible();
  // Its second press gave no button and no link that came under the pointer the focus, so the next key presses nothing. (On a text
  // it leaves the focus on nothing, which D479 states.)
  await expect(page.locator("button:focus, a:focus")).toHaveCount(0);
  await page.keyboard.press("Space");
  await expect(changes(page)).toBeVisible();
  // The second click of a double, put on each button in turn: none is pressed or focused, and a first click presses it.
  await button(page, "This dataset").focus();
  for (const name of ["Forget the token", "Dismiss this notice", "Read the dataset again"]) {
    await button(page, name).last().scrollIntoViewIfNeeded();
    const box = await button(page, name).last().boundingBox();
    await page.mouse.move((box?.x ?? 0) + (box?.width ?? 0) / 2, (box?.y ?? 0) + (box?.height ?? 0) / 2);
    await page.mouse.down({ clickCount: 2 });
    await page.mouse.up({ clickCount: 2 });
    await expect(button(page, "This dataset"), name).toBeFocused();
  }
  await expect(changes(page)).toBeVisible();
  await expect(fate(page)).toBeVisible();
  await button(page, "Forget the token").click();
  await expect(status(page)).toHaveText(SHELL.forgotten);
  watcher.clean();
});

test("a server killed under a publish: nothing is known of it, and nothing is sent again", async ({ page, context, bundle, watcher, request }) => {
  test.skip(bundle !== "prod", "one server of the production build is there to be killed for each write");
  const fallen = servers().falls.publish;
  line.end();
  line = new CommandLine(fallen.origin);
  drafted();
  const { session } = await stateOf(request, fallen.origin);
  const recorded = record(context);
  watcher.expect(`${fallen.origin}/favicon.ico`, 404);
  watcher.expect(`${fallen.origin}/favicon.ico`, "failed");
  expectOperator(watcher, fallen.origin, [], routes());
  listings(watcher, context);
  await atDataset(page, fallen.origin);
  await atPublish(page);
  await askPublish(page).click();
  const from = trail(fallen).length;
  await page.route(`${fallen.origin}${PUBLISH}`, async (route) => {
    process.kill(fallen.pid, "SIGKILL");
    await expect.poll(async () => await request.fetch(`${fallen.origin}/`, { failOnStatusCode: false }).then(() => "up", () => "down")).toBe("down");
    await route.continue();
  });
  await send(page).click();
  await expect(fate(page).getByRole("status")).toHaveText(TOLD.unknown);
  await expect(fate(page)).toContainText(session?.draft ?? "none");
  expect((await recorded.all()).filter((found) => found.url === `${fallen.origin}${PUBLISH}`)).toHaveLength(1);
  expect(trail(fallen, from)).toEqual([]);
  watcher.clean();
});

test("a draft of more than one confirmation shows is not offered, and the way to the command line publishes it as its sentence says", async ({ page, context, origin, watcher, request }) => {
  drafted();
  edit({ op: "set", descriptor: "dataset", pointer: "/fields/citation", value: Array.from({ length: 9_000 }, (_, index) => `citation ${String(index).padStart(7, "0")}`) });
  const { session } = await stateOf(request, origin);
  expectOperator(watcher, origin, [], routes());
  listings(watcher, context);
  await atDataset(page, origin);
  await atPublish(page);
  await askPublish(page).click();
  await expect(changes(page).getByRole("alert")).toContainText(TOLD.large);
  await expect(send(page)).toHaveCount(0);
  const elsewhere = changes(page).locator('section[aria-label="publish"]');
  const commands = await commandsOf(elsewhere);
  expect(commands).toEqual(["aibi status", "aibi session take-over", "aibi changes", "aibi session publish"].map((command) => `${command} ${DATASET}`));
  follow(line, commands, DATASET, await numberOf(elsewhere));
  const now = await stateOf(request, origin);
  expect([now.session, latestOf(now).manifest]).toEqual([null, session?.draft]);
  // Small again for the tests after this one.
  line.run(["session", "open", DATASET]);
  edit({ op: "remove", descriptor: "dataset", pointer: "/fields/citation" });
  line.run(["session", "publish", DATASET]);
  watcher.clean();
});
