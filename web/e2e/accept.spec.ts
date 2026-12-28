/**
 * A curation session opened and proposals accepted into it in the browser (D467), on the real server, against
 * the real command line. Held here, and nowhere else: that what the page says became of an opening and of an
 * accept is what the server did, read from its state and its audit trail; that each names what the page showed
 * (the release, the session, the draft, what the proposal proposes and what the accept would send), so that the
 * server refuses one of a page that is behind, whether a second tab, the command line or a publish went before;
 * that a killed server and a lock leave neither write told as done, refused or not sent that is not; that a
 * server with no place for a preview is asked again by nobody but the person; that what an accept is said to
 * change of what is hidden is what the public tools serve otherwise of the draft, and of no release; and that the way to the command
 * line, where the page offers no accept, names commands that work there, in the order it gives them.
 */
import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, noSecrets, pageTexts, record, SHELL, status, unlock, unlocked } from "./operator-kit";
import { curatorToken, servers } from "./servers";
import { CLI, CommandLine, commandsOf, headers, numberOf, sessionsOf } from "./session-kit";

const DATASET = "accepts";
const BASE = `/operator/datasets/${DATASET}`;
const OPEN = `${BASE}/session/open`;
const CHANGE = `${BASE}/session/change`;
/** A name that no release and no proposal of the fixture holds. */
const NAME = "e2e accept operator";

const TOLD = {
  opened: "The session is open, and this page holds it. Read the dataset again to go on with it.",
  openOut: "The opening is being sent. Nothing is known of it yet.",
  openUnknown: "Nothing is known of this. Read the dataset again. A session shown there under your name may be the one: take it over to go on. One opened under another name is another operator's: this notice is no reason to take it over. If none is shown under your name, the request may still arrive and open one.",
  openRefused: "The server refused this opening, so no session was opened. To try again, read the dataset again and open a session from there, once none is open.",
  openGone: "The server refused this opening, so no session was opened: the latest release is no longer the one this page showed. Read the dataset again.",
  openLocked:
    "An opening of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again. A session shown there under your name may be the one: take it over to go on. One opened under another name is another operator's: this notice is no reason to take it over. If none is shown under your name, the request may still arrive and open one.",
  accepted: "The draft holds the proposal now. It is marked accepted when the session is published. Read the queue again to go on.",
  acceptUnknown: "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it. Read the dataset again. If the session with the number below is still open there, take it over: once the server says that it is taken over, this accept can no longer be made. Then read what the draft changes: the proposal is listed there if the draft holds it. If that session is no longer open, it has ended, and nothing more can go into its draft; but this accept may have been made before that. Read the queue then. If it still lists the proposal, this was not made, or the draft was discarded, or it was published without it. If it no longer lists the proposal, that was accepted and published, or rejected, by you or by another operator. If it was accepted, the latest release (the command below) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
  acceptGone:
    "The server refused this accept, so it was not made. One of these is so: the session or its draft is no longer the one this page showed; no session is open; the proposal proposes something else now; it is not open, or the draft accepted it already. Read the dataset again before you go on.",
  acceptLocked: "An accept of a proposal was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you accepted it in is still open there, take it over: once the server says that it is taken over, this accept can no longer be made. Then read what the draft changes: the proposal is listed there if the draft holds it. If that session is no longer open, it has ended, and nothing more can go into its draft; but this accept may have been made before that. Read the queue then. If it still lists the proposal, this was not made, or the draft was discarded, or it was published without it. If it no longer lists the proposal, that was accepted and published, or rejected, by you or by another operator. If it was accepted, the latest release (aibi show <dataset> <descriptor>, with the id of each) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
  busy: "The server works out one such answer at a time, for everyone, and had no place for this one. Nothing was changed. Read again when you want to ask once more: this page does not ask by itself.",
  refused: "So this page does not offer to accept the proposal. Nothing was changed. Read the dataset again before you go on.",
  large: "What accepting this proposal would change is more than this page shows for one confirmation",
} as const;

const { stateOf, ended, trail } = sessionsOf(DATASET);

// Its own server: one works out one preview at a time, and another file's test would take the place by chance.
test.use({
  origin: async ({ bundle }, use) => {
    await use(servers().previews[bundle].origin);
  },
});

const dataset = (page: Page): Locator => page.locator('section[aria-label="dataset"]');
const queue = (page: Page): Locator => page.locator('section[aria-label="curation queue"]');
const place = (page: Page): Locator => page.locator('section[aria-label="what accepting a proposal would change"]');
const button = (page: Page, name: string): Locator => page.getByRole("button", { name, exact: true });
const askOpen = (page: Page): Locator => button(page, `Open a curation session on the dataset ${DATASET}…`);
const askAccept = (page: Page, id: number): Locator => button(page, `Accept proposal ${String(id)}…`);
const confirmation = (page: Page): Locator => page.getByRole("group", { name: /^(?:Open a curation session on|Accept proposal \d+ of) the dataset .*\?$/u });
const sendOpen = (page: Page): Locator => button(page, "Open the session");
const sendAccept = (page: Page): Locator => button(page, "Accept this proposal into the draft");
const fate = (page: Page, of: "Opening" | "Accept"): Locator => page.getByRole("group", { name: of === "Opening" ? /^Opening of a session/u : /^Accept of proposal/u });

/** An agent's proposal, and its id. */
async function propose(request: APIRequestContext, origin: string, over: Readonly<Record<string, unknown>>): Promise<number> {
  const given = { descriptor: "items", pointer: "/label", value: "Proposed", evidence: "Seen in the README", ...over };
  const proposed = await api(request, "POST", `${origin}/api/tools/propose_descriptor`, { data: { dataset: DATASET, agent: "e2e", ...given } });
  expect(proposed.status(), (await proposed.text()).slice(0, 500)).toBe(200);
  return (await openProposals(request, origin)).at(-1) ?? 0;
}

async function openProposals(request: APIRequestContext, origin: string): Promise<number[]> {
  const found = (await (await api(request, "GET", `${origin}${BASE}/queue`, { headers: headers() })).json()) as { proposals: { id: number }[] };
  return found.proposals.map(({ id }) => id).sort((one, other) => one - other);
}

/** What the draft of the open session holds of the items' label, and which proposals the session holds. */
async function heldBy(request: APIRequestContext, origin: string): Promise<{ readonly after: readonly unknown[]; readonly accepted: readonly number[] }> {
  const { session } = await stateOf(request, origin);
  const listing = (await (await api(request, "GET", `${origin}${BASE}/session/changes?draft=${session?.draft ?? ""}`, { headers: headers() })).json()) as {
    accepted: { id: number }[];
    changes: { after: { value: unknown } | null }[];
  };
  return { after: listing.changes.map(({ after }) => after?.value), accepted: listing.accepted.map(({ id }) => id) };
}

async function atDataset(page: Page, origin: string, name = NAME): Promise<void> {
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken(), name);
  await unlocked(page);
  await button(page, `Open ${DATASET}`).click();
  await expect(dataset(page).locator(".release").first()).toBeVisible();
}

/** A session opened in the page. */
async function opened(page: Page): Promise<void> {
  await askOpen(page).click();
  await sendOpen(page).click();
  await expect(fate(page, "Opening").getByRole("status")).toHaveText(TOLD.opened);
}

/** From the notice of an opening to what accepting a proposal would change. */
async function atAccept(page: Page, id: number): Promise<void> {
  await fate(page, "Opening").getByRole("button", { name: "Read the dataset again" }).click();
  await dataset(page).getByRole("button", { name: "Queue", exact: true }).click();
  await askAccept(page, id).click();
  await expect(sendAccept(page)).toBeVisible();
}

const routes = (): string[] => [BASE, `${BASE}/queue`, OPEN, CHANGE, `${BASE}/session/take-over`];

let line: CommandLine;

test.beforeEach(async ({ request, origin, context, watcher }) => {
  await ended(request, origin);
  line = new CommandLine(origin);
  // The browser may abandon a preview, as any operator answer (`expectOperator`): each names a draft no test knows.
  context.on("request", (sent) => {
    if (/\/session\/proposals\/\d+$/u.test(new URL(sent.url()).pathname)) {
      watcher.expect(sent.url(), "failed");
    }
  });
});

test.afterEach(async ({ request, origin }) => {
  line.end();
  await ended(request, origin);
  for (const id of await openProposals(request, origin)) {
    expect((await api(request, "POST", `${origin}${BASE}/proposals/${String(id)}/reject`, { headers: headers(), data: {} })).status()).toBe(200);
  }
});

test("a session is opened and two proposals are accepted into it, by the keyboard and with everything of each above its button, and the server holds what the page said", async ({ page, context, origin, bundle, watcher, request }) => {
  const served = servers().previews[bundle];
  const from = trail(served).length;
  const first = await propose(request, origin, { value: "Things <b>of note</b>\u202e" });
  const second = await propose(request, origin, { value: "Things of note, again", evidence: "Seen again" });
  const consoled = consoleOf(page);
  const recorded = record(context);
  expectOperator(watcher, origin, [], routes());
  await atDataset(page, origin);

  // The opening: nothing is sent before its own button.
  await askOpen(page).press("Enter");
  await expect(confirmation(page).getByRole("heading").first()).toBeFocused();
  const release = await dataset(page).locator(".release .data").first().textContent();
  for (const words of [release ?? "none", NAME, "Until the session ends, imports, re-imports, withdrawals and erasures of this dataset are refused."]) {
    await expect(confirmation(page)).toContainText(words);
  }
  await confirmation(page).getByRole("button", { name: "Cancel" }).press("Enter");
  await expect(askOpen(page)).toBeFocused();
  expect(trail(served, from)).toEqual([]);
  await page.keyboard.press("Enter");
  await sendOpen(page).press("Enter");
  await expect(fate(page, "Opening").getByRole("status")).toHaveText(TOLD.opened);
  await expect(fate(page, "Opening").getByRole("heading")).toBeFocused();
  const { session } = await stateOf(request, origin);
  expect([session?.base, session?.opened_by]).toEqual([release, `operator:${NAME}`]);

  // The first accept: whole, at 320 pixels too, and nothing past the page's side.
  await atAccept(page, first);
  await expect(place(page).getByRole("heading", { level: 2 })).toBeFocused();
  const asked = confirmation(page);
  for (const words of ["Things <b>of note</b>", "Seen in the README", "agent:e2e", session?.draft ?? "none", NAME, "In the draft now:", "Afterwards:"]) {
    await expect(asked).toContainText(words);
  }
  expect(await asked.locator("b").count()).toBe(0);
  expect(await asked.evaluate((element) => element.textContent)).not.toContain("\u202e");
  const wide = page.viewportSize() ?? { width: 1280, height: 720 };
  for (const width of [wide.width, 320]) {
    await page.setViewportSize({ width, height: wide.height });
    const at = (await sendAccept(page).boundingBox())?.y ?? 0;
    const items = await asked.locator(".item").all();
    expect(items.length).toBeGreaterThan(25);
    for (const item of items) {
      const box = await item.boundingBox();
      expect((box?.y ?? Infinity) + (box?.height ?? Infinity)).toBeLessThanOrEqual(at);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await page.setViewportSize(wide);
  await sendAccept(page).press("Enter");
  await expect(fate(page, "Accept").getByRole("status")).toHaveText(TOLD.accepted);
  await expect(sendAccept(page)).toHaveCount(0);
  expect(await heldBy(request, origin)).toEqual({ after: ["Things <b>of note</b>\u202e"], accepted: [first] });

  // The second, with one press between: it takes the first's place, and says so.
  await fate(page, "Accept").getByRole("button", { name: "Read the queue again" }).click();
  await expect(queue(page)).toContainText("accepted in the open draft, not published");
  await expect(askAccept(page, first)).toHaveCount(0);
  await askAccept(page, second).click();
  await expect(confirmation(page)).toContainText(`Held by the draft now, and no longer afterwards: proposal ${String(first)}`);
  await sendAccept(page).click();
  await expect(fate(page, "Accept").last().getByRole("status")).toHaveText(TOLD.accepted);
  expect(await heldBy(request, origin)).toEqual({ after: ["Things of note, again"], accepted: [second] });
  expect(trail(served, from)).toEqual([`operator:${NAME} open`, `operator:${NAME} change`, `operator:${NAME} change`]);

  const records = await recorded.all();
  checkCredentials(records, origin, curatorToken());
  const writes = records.filter((found) => found.method === "POST").map((found) => [found.url.slice(origin.length), JSON.parse(found.body ?? "null") as Record<string, unknown>] as const);
  expect(writes.map(([url, body]) => [url, Object.keys(body)])).toEqual([
    [OPEN, ["release"]],
    [CHANGE, ["handle", "expected", "state", "edits_content", "edits"]],
    [CHANGE, ["handle", "expected", "state", "edits_content", "edits"]],
  ]);
  expect(writes[0]?.[1]).toEqual({ release });
  expect(writes.slice(1).map(([, body]) => (body["edits"] as Record<string, unknown>[]).map((edit) => [Object.keys(edit), edit["op"], edit["proposal"]]))).toEqual([first, second].map((id) => [[["op", "proposal", "content"], "accept", id]]));
  await noSecrets(page, consoled, [curatorToken(), String(writes[1]?.[1]["handle"])]);
  watcher.clean();
});

test("an opening from a release that is no longer the latest is refused, and says so", async ({ page, origin, watcher, request }) => {
  expectOperator(watcher, origin, [[OPEN, 409]], routes());
  await atDataset(page, origin);
  await askOpen(page).click();
  line.run(["session", "open", DATASET]);
  line.run(["session", "set", DATASET, "items", "/definition", "--text", `Published ${String(Date.now())}`]);
  line.run(["session", "publish", DATASET]);
  await sendOpen(page).click();
  await expect(fate(page, "Opening").getByRole("status")).toHaveText(TOLD.openGone);
  expect((await stateOf(request, origin)).session).toBeNull();
  // Read again, it is opened from the release that is the latest now.
  await fate(page, "Opening").getByRole("button", { name: "Read the dataset again" }).click();
  await askOpen(page).click();
  await sendOpen(page).click();
  await expect(fate(page, "Opening").last().getByRole("status")).toHaveText(TOLD.opened);
  watcher.clean();
});

test("an opening that a colleague's session comes before is refused: the notice says whose session is open and since when, and tells nobody to take it over or to end it, and the colleague goes on", async ({ page, origin, watcher, request }) => {
  expectOperator(watcher, origin, [[OPEN, 409]], routes());
  await atDataset(page, origin);
  await askOpen(page).click();
  line.run(["session", "open", DATASET]);
  line.run(["session", "set", DATASET, "items", "/definition", "--text", `A colleague's ${String(Date.now())}`]);
  const before = await stateOf(request, origin);
  await sendOpen(page).click();
  const notice = fate(page, "Opening");
  await expect(notice.getByRole("status")).toHaveText(TOLD.openRefused);
  const told = (await notice.innerText()).replace(/\s+/gu, " ");
  expect(told).toMatch(new RegExp(`Curation session ${String(before.session?.session)} is open on the dataset, opened by operator:${CLI} at 20\\d\\d-\\d\\d-\\d\\dT[\\d:.]+Z\\. It may be a colleague's, with work in it that is not published\\. No other is opened until it has ended`, "u"));
  expect(told).not.toMatch(/\btake (?:it|that|the)\b|\bpublish or\b|\bdiscard\b/iu);
  expect(await stateOf(request, origin)).toEqual(before);
  // What the notice offers is the dataset, which says who opened the session; the colleague's own command still publishes it.
  await notice.getByRole("button", { name: "Read the dataset again" }).click();
  await expect(dataset(page)).toContainText(`opened by operator:${CLI}`);
  line.run(["session", "publish", DATASET]);
  expect((await stateOf(request, origin)).session).toBeNull();
  watcher.clean();
});

test("two tabs: the second takes the session over from the first, whose accept is refused, and whose hold ends with that", async ({ page, context, origin, watcher, request }) => {
  const id = await propose(request, origin, {});
  expectOperator(watcher, origin, [[CHANGE, 409]], routes());
  await atDataset(page, origin);
  await opened(page);
  await atAccept(page, id);
  const second = await context.newPage();
  await atDataset(second, origin, "e2e second tab");
  await button(second, `Take over the session of the dataset ${DATASET}…`).click();
  await button(second, "Take over this session").click();
  await expect(second.getByText("This page took over the session.")).toBeVisible();
  const before = await stateOf(request, origin);
  await sendAccept(page).click();
  await expect(fate(page, "Accept").getByRole("status")).toHaveText(TOLD.acceptGone);
  expect(await stateOf(request, origin)).toEqual(before);
  await fate(page, "Accept").getByRole("button", { name: "Read the dataset again" }).click();
  await expect(button(page, `Take over the session of the dataset ${DATASET}…`)).toBeVisible();
  // The second tab holds it, and accepts.
  await second.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
  await dataset(second).getByRole("button", { name: "Queue", exact: true }).click();
  await askAccept(second, id).click();
  await sendAccept(second).click();
  await expect(fate(second, "Accept").getByRole("status")).toHaveText(TOLD.accepted);
  expect((await heldBy(request, origin)).accepted).toEqual([id]);
  watcher.clean();
});

test("a proposal rejected at the command line after the page showed what accepting it would change: the accept is refused, and the draft is as it was", async ({ page, origin, watcher, request }) => {
  const id = await propose(request, origin, {});
  expectOperator(watcher, origin, [[CHANGE, 404], [CHANGE, 409]], routes());
  await atDataset(page, origin);
  await opened(page);
  await atAccept(page, id);
  const before = await stateOf(request, origin);
  line.run(["reject", DATASET, String(id)]);
  await sendAccept(page).click();
  await expect(fate(page, "Accept").getByRole("status")).toHaveText(TOLD.acceptGone);
  expect(await stateOf(request, origin)).toEqual(before);
  watcher.clean();
});

test("a preview of a draft that moved on is refused in the server's words and the page's, with the page's hold kept and nothing offered", async ({ page, origin, watcher, request }) => {
  const id = await propose(request, origin, {});
  expectOperator(watcher, origin, [], routes());
  await atDataset(page, origin);
  await opened(page);
  await fate(page, "Opening").getByRole("button", { name: "Read the dataset again" }).click();
  await dataset(page).getByRole("button", { name: "Queue", exact: true }).click();
  const draft = (await stateOf(request, origin)).session?.draft ?? "";
  await expect(askAccept(page, id)).toBeVisible();
  line.run(["session", "take-over", DATASET]);
  line.run(["session", "set", DATASET, "items", "/label", "--text", "Moved on"]);
  watcher.expect(`${origin}${BASE}/session/proposals/${String(id)}?draft=${encodeURIComponent(draft)}`, 409);
  await askAccept(page, id).click();
  await expect(place(page)).toContainText(TOLD.refused);
  await expect(sendAccept(page)).toHaveCount(0);
  watcher.clean();
});

test("a server with no place for a preview: the page says so, asks nothing by itself, and reads it when the person asks", async ({ page, context, origin, watcher, request }) => {
  const id = await propose(request, origin, {});
  const recorded = record(context);
  expectOperator(watcher, origin, [], routes());
  await atDataset(page, origin);
  await opened(page);
  await fate(page, "Opening").getByRole("button", { name: "Read the dataset again" }).click();
  await dataset(page).getByRole("button", { name: "Queue", exact: true }).click();
  const draft = (await stateOf(request, origin)).session?.draft ?? "";
  const url = `${origin}${BASE}/session/proposals/${String(id)}?draft=${encodeURIComponent(draft)}`;
  watcher.expect(url, 503);
  await page.route(url, (route) => route.fulfill({ status: 503, headers: { "Content-Type": "application/json", "Cache-Control": "no-store", "Retry-After": "1" }, body: JSON.stringify({ refusals: [{ code: "LIMIT_EXCEEDED", path: null, message: [{ text: "Another preview is being worked out" }], alternatives: [] }] }) }), { times: 1 });
  await askAccept(page, id).click();
  await expect(place(page)).toContainText(TOLD.busy);
  // Past the time the server named, twice over: a wait, since what is held is that nothing happens.
  await page.waitForTimeout(2_500);
  expect((await recorded.all()).filter((found) => found.url === url)).toHaveLength(1);
  await place(page).getByRole("button", { name: "Read again", exact: true }).click();
  await expect(sendAccept(page)).toBeVisible();
  expect((await recorded.all()).filter((found) => found.url === url)).toHaveLength(2);
  watcher.clean();
});

for (const write of ["open", "accept"] as const) {
  const what = { open: "an opening", accept: "an accept" }[write];
  const url = { open: OPEN, accept: CHANGE }[write];
  const kind = ({ open: "Opening", accept: "Accept" } as const)[write];
  const send = { open: sendOpen, accept: sendAccept }[write];
  const VALUE = "Under a lock or a falling server";
  /** The page at the write's own button. */
  const ready = async (page: Page, origin: string, id: number): Promise<void> => {
    await atDataset(page, origin);
    if (write === "accept") {
      await opened(page);
      await atAccept(page, id);
    } else {
      await askOpen(page).click();
    }
  };

  test(`a lock while ${what} is out: nothing of it is known, the page holds no session, and the server has made it`, async ({ page, origin, bundle, watcher, request }) => {
    const from = trail(servers().previews[bundle]).length;
    const id = await propose(request, origin, { value: VALUE });
    expectOperator(watcher, origin, [], routes());
    await ready(page, origin, id);
    let reached = (): void => undefined;
    const arrived = new Promise<void>((resolve) => (reached = resolve));
    let release = (): void => undefined;
    const released = new Promise<void>((resolve) => (release = resolve));
    await page.route(`${origin}${url}`, async (route) => {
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
    await expect(fate(page, kind).getByRole("status")).toContainText("is being sent. Nothing is known of it yet.");
    await button(page, "Forget the token").click();
    await expect(status(page)).toHaveText(SHELL.forgotten);
    const told = write === "open" ? TOLD.openLocked : TOLD.acceptLocked;
    await expect(page.getByText(told)).toBeVisible();
    const left = (await pageTexts(page)).texts.join("\n");
    for (const text of [DATASET, VALUE, NAME, CLI]) {
      expect(left.split(text).length - 1, text).toBe(0);
    }
    release();
    expect(trail(servers().previews[bundle], from).at(-1)).toBe(`operator:${NAME} ${write === "open" ? "open" : "change"}`);
    await page.unroute(`${origin}${url}`);
    await unlock(page, curatorToken(), NAME);
    await unlocked(page);
    await button(page, `Open ${DATASET}`).click();
    await expect(page.getByText(told)).toBeVisible();
    // As the words say: a session under the person's name, which this page does not hold.
    await expect(dataset(page)).toContainText(`operator:${NAME}`);
    await expect(button(page, `Take over the session of the dataset ${DATASET}…`)).toBeVisible();
    expect(await heldBy(request, origin)).toEqual(write === "open" ? { after: [], accepted: [] } : { after: [VALUE], accepted: [id] });
    watcher.clean();
  });

  test(`a server killed under ${what}: nothing is known of it, and nothing is sent again`, async ({ page, context, bundle, watcher, request }) => {
    test.skip(bundle !== "prod", "one server of the production build is there to be killed for each write");
    const fallen = servers().falls[write];
    const id = await propose(request, fallen.origin, { value: VALUE });
    const recorded = record(context);
    watcher.expect(`${fallen.origin}/favicon.ico`, 404);
    watcher.expect(`${fallen.origin}/favicon.ico`, "failed");
    expectOperator(watcher, fallen.origin, [], routes());
    await ready(page, fallen.origin, id);
    const from = trail(fallen).length;
    const at = `${fallen.origin}${url}`;
    await page.route(at, async (route) => {
      process.kill(fallen.pid, "SIGKILL");
      await expect.poll(async () => (await request.fetch(`${fallen.origin}/`, { failOnStatusCode: false }).then(() => "up", () => "down"))).toBe("down");
      await route.continue();
    });
    await send(page).click();
    await expect(fate(page, kind).getByRole("status")).toHaveText(write === "open" ? TOLD.openUnknown : TOLD.acceptUnknown);
    await fate(page, kind).getByRole("button", { name: "Read the dataset again" }).click();
    await expect(page.getByText("Nothing is known of this read: no answer came from the server.").first()).toBeVisible();
    expect((await recorded.all()).filter((found) => found.url === at)).toHaveLength(1);
    expect(trail(fallen, from)).toEqual([]);
    watcher.clean();
  });
}

/** The rows of the items, as a public client without a token is served them: of the draft, or of the latest release. */
async function served(request: APIRequestContext, origin: string, release: "draft" | null): Promise<unknown> {
  const answer = await api(request, "POST", `${origin}/api/tools/describe_dataset`, { data: { dataset: DATASET, ...(release === null ? {} : { release }) } });
  expect(answer.status(), (await answer.text()).slice(0, 500)).toBe(200);
  const { tables } = (await answer.json()) as { tables: { id: string; rows: { count: unknown } }[] };
  return tables.find(({ id }) => id === "items")?.rows.count;
}

test("an accept that ends the withholding of a table says so before its button, and that the accept publishes nothing; what the public tools serve then is what it said", async ({ page, origin, watcher, request }) => {
  const id = await propose(request, origin, { pointer: "/fields/withhold_under_k", value: false, evidence: "The items are public" });
  line.run(["session", "open", DATASET]);
  const edits = [
    { op: "set", descriptor: "dataset", pointer: "/fields/disclosure", value: { min_cell_count: 2 } },
    { op: "set", descriptor: "items", pointer: "/fields/withhold_under_k", value: true },
  ];
  line.run(["session", "change", DATASET, "-"], JSON.stringify({ edits }));
  const before = [await served(request, origin, "draft"), await served(request, origin, null)];
  expect(before).toEqual([null, 3]);
  expectOperator(watcher, origin, [], routes());
  await atDataset(page, origin);
  await button(page, `Take over the session of the dataset ${DATASET}…`).click();
  await button(page, "Take over this session").click();
  await page.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
  await dataset(page).getByRole("button", { name: "Queue", exact: true }).click();
  await askAccept(page, id).click();
  const hidden = confirmation(page).getByRole("region", { name: "What is hidden, before and after" });
  await expect(hidden.locator(".item")).toHaveText([
    /^\s*Before is the draft as it is now, and after is the draft with this accepted\. The accept publishes nothing\.$/u,
    /^\s*These tables are set to be withheld \(withhold_under_k\) before, and not after\. What that hides of them may be shown:$/u,
    "Table: items",
    "min_cell_count before: 2",
    "min_cell_count after: 2",
    "Row ids before: allowed",
    "Row ids after: allowed",
    /^\s*Once this is accepted, whoever asks for the draft is served by what holds after, /u,
  ]);
  const wide = page.viewportSize() ?? { width: 1280, height: 720 };
  for (const width of [wide.width, 320]) {
    await page.setViewportSize({ width, height: wide.height });
    const at = (await sendAccept(page).boundingBox())?.y ?? 0;
    const box = await hidden.boundingBox();
    expect((box?.y ?? Infinity) + (box?.height ?? Infinity)).toBeLessThanOrEqual(at);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await page.setViewportSize(wide);
  await sendAccept(page).click();
  await expect(fate(page, "Accept").getByRole("status")).toHaveText(TOLD.accepted);
  // Of the draft at once, to whoever asks for it; of the release nothing is served otherwise.
  expect([await served(request, origin, "draft"), await served(request, origin, null)]).toEqual([3, 3]);
  watcher.clean();
});

test("an accept of more than one confirmation shows is not offered, and the way to the command line works as its sentence says", async ({ page, origin, watcher, request }) => {
  // The draft holds a list of texts longer together than the confirmation's bound, which the accept would replace.
  const value = Array.from({ length: 9_000 }, (_, index) => `citation ${String(index).padStart(7, "0")}`);
  const id = await propose(request, origin, { descriptor: "dataset", pointer: "/fields/citation", value: ["The one citation"] });
  line.run(["session", "open", DATASET]);
  line.run(["session", "change", DATASET, "-"], JSON.stringify({ edits: [{ op: "set", descriptor: "dataset", pointer: "/fields/citation", value }] }));
  expectOperator(watcher, origin, [], routes());
  await atDataset(page, origin);
  await button(page, `Take over the session of the dataset ${DATASET}…`).click();
  await button(page, "Take over this session").click();
  await page.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
  await dataset(page).getByRole("button", { name: "Queue", exact: true }).click();
  await askAccept(page, id).click();
  await expect(place(page)).toContainText(TOLD.large);
  await expect(sendAccept(page)).toHaveCount(0);
  const commands = await commandsOf(place(page));
  expect(commands).toEqual(["aibi status", "aibi session take-over", "aibi session preview", "aibi session accept"]);
  const [status, take, preview] = commands.map((command) => command.split(" ").slice(1));
  expect(line.run([...(status ?? []), DATASET])).toContain(`  session ${await numberOf(place(page))}, opened by `);
  line.run([...(take ?? []), DATASET]);
  const printed = line.run([...(preview ?? []), DATASET, String(id)]);
  line.run(line.ending(printed, `${commands[3] ?? ""} ${DATASET} ${String(id)} --expected`));
  expect((await heldBy(request, origin)).accepted).toEqual([id]);
  watcher.clean();
});
