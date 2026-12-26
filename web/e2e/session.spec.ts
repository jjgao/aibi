/**
 * A curation session taken over and discarded in the browser (D465), on the real server, against the real
 * command line. Held here, and nowhere else: that what the page says became of a take-over and of a discard is
 * what the server did, read from its state and its audit trail; that the command line's handle ends with a
 * take-over, and this page's with the command line's; that a discard is refused where what the draft holds is
 * no longer what the page listed; that a killed server and a lock leave neither write told as done, refused or
 * not sent that is not; and that each sentence that sends a person to the command line names commands that
 * work there, in the order it gives them, whoever held the session before.
 */
import { spawnSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, listings, noSecrets, pageTexts, record, SHELL, status, unlock, unlocked } from "./operator-kit";
import { curatorToken, remember, type Served, servers } from "./servers";

const DATASET = "sessions";
const BASE = `/operator/datasets/${DATASET}`;
const TAKE = `${BASE}/session/take-over`;
const DISCARD = `${BASE}/session/discard`;
/** Names that no release and no proposal of the fixture holds. */
const NAME = "e2e session operator";
const CLI = "e2e command line";

const TOLD = {
  taken: "This page took over the session. Read the dataset again to go on with it.",
  takeOut: "The take-over is being sent. Nothing is known of it yet.",
  takeUnknown: "Nothing is known of this. Read the dataset again, and take the session over again before you go on.",
  takeGone: "The server refused this take-over, so it was not made: the session or its draft is no longer the one this page showed, or no session is open. Read the dataset again.",
  takeLocked: "A take-over of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again, and take the session over again before you go on.",
  discarded: "The session was ended and its draft discarded. The proposals accepted in it stay open.",
  discardUnknown: "Nothing is known of this. Read the dataset again. If the session is still open, the request can still arrive and end it; to go on with it, take it over.",
  discardGone: "The server refused this discard, so nothing was discarded: the session is no longer this page's, what its draft changes is no longer what this page showed, or no session is open. This page no longer holds the session. Read the dataset again.",
  discardLocked: "A discard of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again. If the session is still open, the request can still arrive and end it; to go on with it, take it over.",
  notHeld: "This page does not hold this session, so it cannot discard it.",
} as const;

const WEB = path.join(import.meta.dirname, "..");
const AIBI = path.join(WEB, "..", "server", ".venv", "bin", "aibi");

/** The real command line, with a state of its own: what a command printed, once it held no secret. */
class CommandLine {
  private readonly state = mkdtempSync(path.join(os.tmpdir(), "aibi-e2e-cli-"));

  constructor(private readonly origin: string) {}

  /** Run a command, `aibi` left out; `input` is its standard input. */
  tried(args: readonly string[], input = ""): { readonly status: number | null; readonly said: string } {
    const run = spawnSync(AIBI, args, {
      encoding: "utf8",
      input,
      env: { PATH: process.env["PATH"], PYTHONPATH: process.env["PYTHONPATH"], LANG: "C.UTF-8", XDG_STATE_HOME: this.state, AIBI_SERVER: this.origin, AIBI_TOKEN: curatorToken(), AIBI_OPERATOR: CLI },
    });
    const said = `${run.stdout}${run.stderr}`;
    expect(/(?:aibi|ses)_[A-Za-z0-9_-]{43}/u.test(said), "a secret in what the command line prints").toBe(false);
    return { status: run.status, said };
  }

  run(args: readonly string[], input = ""): string {
    const { status, said } = this.tried(args, input);
    expect(status, `aibi ${args.join(" ")}: ${said.slice(0, 500)}`).toBe(0);
    return said;
  }

  end(): void {
    rmSync(this.state, { recursive: true, force: true });
  }
}

const headers = (): Record<string, string> => ({ Authorization: `Bearer ${curatorToken()}`, "Aibi-Operator": "e2e" });

interface State {
  readonly labels: readonly { readonly label: number }[];
  readonly session: { readonly session: number; readonly base: string; readonly draft: string; readonly opened_by: string } | null;
}

async function stateOf(request: APIRequestContext, origin: string): Promise<State> {
  return (await (await api(request, "GET", `${origin}${BASE}`, { headers: headers() })).json()) as State;
}

/** The session's end, whatever a test left. */
async function ended(request: APIRequestContext, origin: string): Promise<void> {
  if ((await stateOf(request, origin)).session !== null) {
    const taken = (await (await api(request, "POST", `${origin}${TAKE}`, { headers: headers(), data: {} })).json()) as { handle: string; draft: string };
    remember(taken.handle);
    expect((await api(request, "POST", `${origin}${DISCARD}`, { headers: headers(), data: { handle: taken.handle, expected: taken.draft } })).status()).toBe(200);
  }
}

/** The entries of the server's audit trail for the dataset's sessions, after the first `from`. */
function trail(served: Pick<Served, "db">, from = 0): string[] {
  const db = new DatabaseSync(served.db, { readOnly: true });
  try {
    return db
      .prepare("SELECT actor, action FROM audit WHERE dataset = ? AND session IS NOT NULL ORDER BY id")
      .all(DATASET)
      .slice(from)
      .map((row) => `${String(row["actor"])} ${String(row["action"])}`);
  } finally {
    db.close();
  }
}

const dataset = (page: Page): Locator => page.locator('section[aria-label="dataset"]');
const changes = (page: Page): Locator => page.locator('section[aria-label="what the draft changes"]');
const button = (page: Page, name: string): Locator => page.getByRole("button", { name, exact: true });
const askTake = (page: Page): Locator => button(page, `Take over the session of the dataset ${DATASET}…`);
const askDiscard = (page: Page): Locator => button(page, `Discard the session and its draft of the dataset ${DATASET}…`);
const confirmation = (page: Page): Locator => page.getByRole("group", { name: /^(?:Take over the session|Discard the session and its draft) of the dataset .*\?$/u });
const sendTake = (page: Page): Locator => button(page, "Take over this session");
const sendDiscard = (page: Page): Locator => button(page, "Discard this session and its draft");
const fate = (page: Page, of: "Take-over" | "Discard"): Locator => page.getByRole("group", { name: new RegExp(`^${of} of the session`, "u") });

/** The page unlocked, at the dataset. */
async function atDataset(page: Page, origin: string, name = NAME): Promise<void> {
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken(), name);
  await unlocked(page);
  await button(page, `Open ${DATASET}`).click();
  await expect(dataset(page).locator(".release").first()).toBeVisible();
}

/** The session taken over in the page, and the dataset read again. */
async function takenOver(page: Page): Promise<void> {
  await askTake(page).click();
  await sendTake(page).click();
  await expect(fate(page, "Take-over").getByRole("status")).toHaveText(TOLD.taken);
  await fate(page, "Take-over").getByRole("button", { name: "Read the dataset again" }).click();
  await expect(page.getByText("This page took over this session.")).toBeVisible();
}

async function listed(page: Page): Promise<void> {
  await button(page, "What the draft changes").click();
  await expect(changes(page).locator(".change").first()).toBeVisible();
}

const routes = (more: readonly string[] = []): string[] => [BASE, `${BASE}/queue`, TAKE, DISCARD, ...more];

let line: CommandLine;

test.beforeEach(async ({ request, origin }) => {
  await ended(request, origin);
  line = new CommandLine(origin);
});

test.afterEach(async ({ request, origin }) => {
  line.end();
  await ended(request, origin);
});

test("the command line opens a session and changes it; the browser reads what it changes, takes it over and discards it, and the trail has each under its operator's name", async ({ page, context, origin, bundle, watcher, request }) => {
  const served = servers().bundles[bundle];
  const from = trail(served).length;
  const releases = (await stateOf(request, origin)).labels.length;
  line.run(["session", "open", DATASET]);
  line.run(["session", "set", DATASET, "items", "/label", "--text", "Things <b>of note</b>\u202e", "--evidence", "Seen in the README"]);
  line.run(["session", "set", DATASET, "items.label", "/definition", "--text", "What it is called"]);
  const { session } = await stateOf(request, origin);
  const consoled = consoleOf(page);
  const recorded = record(context);
  expectOperator(watcher, origin, [], routes());
  listings(watcher, context);
  await atDataset(page, origin);
  await expect(dataset(page)).toContainText(CLI);

  // What the draft changes, read by a page that does not hold the session: whole, and no discard of it.
  await listed(page);
  for (const words of ["Things <b>of note</b>", "Seen in the README", "What it is called", `operator:${CLI}`, "a reader reads it only by asking for the draft", TOLD.notHeld]) {
    await expect(changes(page)).toContainText(words);
  }
  expect(await changes(page).locator("b").count()).toBe(0);
  expect(await changes(page).evaluate((element) => element.textContent)).not.toContain("\u202e");
  await expect(askDiscard(page)).toHaveCount(0);
  await button(page, "This dataset").click();

  // The take-over: by the keyboard alone.
  await askTake(page).press("Enter");
  await expect(confirmation(page).getByRole("heading")).toBeFocused();
  for (const words of [CLI, session?.base ?? "none", session?.draft ?? "none", NAME]) {
    await expect(confirmation(page)).toContainText(words);
  }
  await confirmation(page).getByRole("button", { name: "Cancel" }).press("Enter");
  await expect(askTake(page)).toBeFocused();
  expect(trail(served, from).filter((entry) => entry.includes(NAME))).toEqual([]);
  await page.keyboard.press("Enter");
  await sendTake(page).press("Enter");
  await expect(fate(page, "Take-over").getByRole("status")).toHaveText(TOLD.taken);
  await expect(fate(page, "Take-over").getByRole("heading")).toBeFocused();
  // The command line's handle ended with it.
  const refused = line.tried(["session", "set", DATASET, "items", "/label", "--text", "Too late"]);
  expect([refused.status === 0, refused.said.includes("CONFLICT")]).toEqual([false, true]);
  expect((await stateOf(request, origin)).session).toEqual(session);

  // The discard: every part of it above its button, at 320 pixels too, and nothing past the page's side.
  await fate(page, "Take-over").getByRole("button", { name: "Read the dataset again" }).click();
  await expect(askTake(page)).toHaveCount(0);
  await listed(page);
  await askDiscard(page).click();
  const asked = confirmation(page);
  await expect(asked.getByRole("heading")).toBeFocused();
  for (const words of ["Things <b>of note</b>", "Seen in the README", "What it is called", "This cannot be undone.", NAME]) {
    await expect(asked).toContainText(words);
  }
  const wide = page.viewportSize();
  for (const width of [wide?.width ?? 1280, 320]) {
    await page.setViewportSize({ width, height: wide?.height ?? 720 });
    const at = (await sendDiscard(page).boundingBox())?.y ?? 0;
    const items = await asked.locator(".item").all();
    expect(items.length).toBeGreaterThan(25);
    for (const item of items) {
      const box = await item.boundingBox();
      expect((box?.y ?? Infinity) + (box?.height ?? Infinity)).toBeLessThanOrEqual(at);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await page.setViewportSize(wide ?? { width: 1280, height: 720 });
  await sendDiscard(page).click();
  await expect(fate(page, "Discard").getByRole("status")).toHaveText(TOLD.discarded);
  const after = await stateOf(request, origin);
  expect([after.session, after.labels.length]).toEqual([null, releases]);
  const entries = trail(served, from);
  expect(entries).toEqual([`operator:${CLI} open`, `operator:${CLI} change`, `operator:${CLI} change`, `operator:${NAME} take_over`, `operator:${NAME} discard`]);
  await fate(page, "Discard").getByRole("button", { name: "Read the dataset again" }).click();
  await expect(dataset(page)).toContainText("No open session.");

  const records = await recorded.all();
  checkCredentials(records, origin, curatorToken());
  const writes = records.filter((found) => found.method === "POST").map((found) => [found.url.slice(origin.length), JSON.parse(found.body ?? "null") as Record<string, unknown>] as const);
  expect(writes.map(([url, body]) => [url, Object.keys(body)])).toEqual([
    [TAKE, ["session", "expected"]],
    [DISCARD, ["handle", "expected", "state"]],
  ]);
  expect(writes.map(([, body]) => body["expected"])).toEqual([session?.draft, session?.draft]);
  await noSecrets(page, consoled, [curatorToken(), String(writes[1]?.[1]["handle"])]);
  watcher.clean();
});

test("two tabs: the second takes the session over from the first, whose discard is refused and whose hold ends with that", async ({ page, context, origin, bundle, watcher, request }) => {
  const from = trail(servers().bundles[bundle]).length;
  line.run(["session", "open", DATASET]);
  line.run(["session", "set", DATASET, "items", "/label", "--text", "Of two tabs"]);
  expectOperator(watcher, origin, [[DISCARD, 409]], routes());
  listings(watcher, context);
  await atDataset(page, origin);
  const second = await context.newPage();
  await atDataset(second, origin, "e2e second tab");
  await takenOver(page);
  await listed(page);
  // The second tab's state is of before the first's take-over: the session and the draft are the same, and so
  // the server takes it; the first tab is told so at its next write, and not before.
  await takenOver(second);
  await askDiscard(page).click();
  await sendDiscard(page).click();
  await expect(fate(page, "Discard").getByRole("status")).toHaveText(TOLD.discardGone);
  await fate(page, "Discard").getByRole("button", { name: "Read the dataset again" }).click();
  await expect(askTake(page)).toBeVisible();
  expect((await stateOf(request, origin)).session).not.toBeNull();
  await listed(second);
  await askDiscard(second).click();
  await sendDiscard(second).click();
  await expect(fate(second, "Discard").getByRole("status")).toHaveText(TOLD.discarded);
  expect(trail(servers().bundles[bundle], from).filter((entry) => entry.endsWith(" discard"))).toHaveLength(1);
  watcher.clean();
});

/** A session whose draft no longer holds what a proposal it accepted gave: the proposal is open, and may be
 * rejected, which leaves the draft as it is and changes what a discard of it was listed at. Its id. */
async function acceptedAndSetOver(request: APIRequestContext, origin: string): Promise<number> {
  const proposed = await api(request, "POST", `${origin}/api/tools/propose_descriptor`, { data: { dataset: DATASET, descriptor: "items", pointer: "/label", value: `Proposed ${String(Date.now())}`, agent: "e2e" } });
  expect(proposed.status(), (await proposed.text()).slice(0, 500)).toBe(200);
  const queue = (await (await api(request, "GET", `${origin}${BASE}/queue`, { headers: headers() })).json()) as { proposals: { id: number }[] };
  const id = queue.proposals.at(-1)?.id ?? 0;
  line.run(["session", "open", DATASET]);
  line.run(["session", "accept", DATASET, String(id)]);
  line.run(["session", "set", DATASET, "items", "/label", "--text", "Set over it"]);
  return id;
}

test("a proposal rejected at the command line after the page listed the changes: the discard is refused, nothing ends, and the page takes over again", async ({ page, context, origin, watcher, request }) => {
  const id = await acceptedAndSetOver(request, origin);
  expectOperator(watcher, origin, [[DISCARD, 409]], routes());
  listings(watcher, context);
  await atDataset(page, origin);
  await takenOver(page);
  await listed(page);
  const before = await stateOf(request, origin);
  line.run(["reject", DATASET, String(id)]);
  await askDiscard(page).click();
  await sendDiscard(page).click();
  await expect(fate(page, "Discard").getByRole("status")).toHaveText(TOLD.discardGone);
  expect(await stateOf(request, origin)).toEqual(before);
  await fate(page, "Discard").getByRole("button", { name: "Read the dataset again" }).click();
  await askTake(page).click();
  await sendTake(page).click();
  await expect(fate(page, "Take-over").getByRole("status").last()).toHaveText(TOLD.taken);
  watcher.clean();
});

test("a proposal rejected in the page after it listed the changes: the changes are said to be of before it, and no discard is offered beside them", async ({ page, context, origin, watcher, request }) => {
  const id = await acceptedAndSetOver(request, origin);
  expectOperator(watcher, origin, [], routes([`${BASE}/proposals/${String(id)}/reject`]));
  listings(watcher, context);
  await atDataset(page, origin);
  await takenOver(page);
  let release = (): void => undefined;
  const released = new Promise<void>((resolve) => (release = resolve));
  await page.route(`${origin}${BASE}/proposals/${String(id)}/reject`, async (route) => {
    const answer = await route.fetch();
    await released;
    await route.fulfill({ response: answer });
  });
  // Sent, and still out as the changes are read and shown.
  await dataset(page).getByRole("button", { name: "Queue", exact: true }).click();
  await button(page, `Reject proposal ${String(id)}…`).click();
  await button(page, "Reject this proposal").click();
  await button(page, "This dataset").click();
  await expect(dataset(page).locator(".behind")).toBeVisible();
  release();
  await expect(page.getByText("The proposal was rejected.")).toBeVisible();
  // Asked for before it ended: still of before it, until the dataset is read again.
  await expect(dataset(page).locator(".behind")).toBeVisible();
  await expect(button(page, "What the draft changes")).toHaveCount(0);
  await dataset(page).getByRole("button", { name: "Read again", exact: true }).click();
  await expect(dataset(page).locator(".behind")).toHaveCount(0);
  await listed(page);
  await askDiscard(page).click();
  await sendDiscard(page).click();
  await expect(fate(page, "Discard").getByRole("status")).toHaveText(TOLD.discarded);
  watcher.clean();
});

for (const write of ["take_over", "discard"] as const) {
  const what = { take_over: "a take-over", discard: "a discard" }[write];
  const url = { take_over: TAKE, discard: DISCARD }[write];
  const kind = ({ take_over: "Take-over", discard: "Discard" } as const)[write];
  const ask = { take_over: askTake, discard: askDiscard }[write];
  const send = { take_over: sendTake, discard: sendDiscard }[write];

  test(`a lock while ${what} is out: nothing of it is known, the page holds no session, and the server has made it`, async ({ page, context, origin, bundle, watcher, request }) => {
    const from = trail(servers().bundles[bundle]).length;
    line.run(["session", "open", DATASET]);
    line.run(["session", "set", DATASET, "items", "/label", "--text", "Under a lock"]);
    expectOperator(watcher, origin, [], routes());
    listings(watcher, context);
    await atDataset(page, origin);
    if (write === "discard") {
      await takenOver(page);
      await listed(page);
    }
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
    await ask(page).click();
    await send(page).click();
    await arrived;
    await expect(fate(page, kind).getByRole("status")).toContainText("is being sent. Nothing is known of it yet.");
    await button(page, "Forget the token").click();
    await expect(status(page)).toHaveText(SHELL.forgotten);
    const told = write === "take_over" ? TOLD.takeLocked : TOLD.discardLocked;
    await expect(page.getByText(told)).toBeVisible();
    const left = (await pageTexts(page)).texts.join("\n");
    for (const text of [DATASET, "Under a lock", NAME, CLI]) {
      expect(left.split(text).length - 1, text).toBe(0);
    }
    release();
    expect(trail(servers().bundles[bundle], from).at(-1)).toBe(`operator:${NAME} ${write === "take_over" ? "take_over" : "discard"}`);
    await page.unroute(`${origin}${url}`);
    await unlock(page, curatorToken(), NAME);
    await unlocked(page);
    await button(page, `Open ${DATASET}`).click();
    await expect(page.getByText(told)).toBeVisible();
    if (write === "take_over") {
      // The server gave the session to a page that holds nothing: it is taken over again, as the page says.
      await takenOver(page);
    } else {
      expect((await stateOf(request, origin)).session).toBeNull();
      await expect(dataset(page)).toContainText("No open session.");
    }
    watcher.clean();
  });

  test(`a server killed under ${what}: nothing is known of it, and nothing is sent again`, async ({ page, context, bundle, watcher, request }) => {
    test.skip(bundle !== "prod", "one server of the production build is there to be killed for each write");
    const fallen = servers().falls[write];
    const mine = new CommandLine(fallen.origin);
    try {
      mine.run(["session", "open", DATASET]);
      mine.run(["session", "set", DATASET, "items", "/label", "--text", "Under a falling server"]);
    } finally {
      mine.end();
    }
    const recorded = record(context);
    watcher.expect(`${fallen.origin}/favicon.ico`, 404);
    watcher.expect(`${fallen.origin}/favicon.ico`, "failed");
    expectOperator(watcher, fallen.origin, [], routes());
    listings(watcher, context);
    await atDataset(page, fallen.origin);
    if (write === "discard") {
      await takenOver(page);
      await listed(page);
    }
    const from = trail(fallen).length;
    const at = `${fallen.origin}${url}`;
    await page.route(at, async (route) => {
      process.kill(fallen.pid, "SIGKILL");
      await expect.poll(async () => (await request.fetch(`${fallen.origin}/`, { failOnStatusCode: false }).then(() => "up", () => "down"))).toBe("down");
      await route.continue();
    });
    await ask(page).click();
    await send(page).click();
    await expect(fate(page, kind).getByRole("status")).toHaveText(write === "take_over" ? TOLD.takeUnknown : TOLD.discardUnknown);
    await fate(page, kind).getByRole("button", { name: "Read the dataset again" }).click();
    await expect(page.getByText("Nothing is known of this read: no answer came from the server.").first()).toBeVisible();
    expect((await recorded.all()).filter((found) => found.url === at)).toHaveLength(1);
    expect(trail(fallen, from)).toEqual([]);
    watcher.clean();
  });
}

test("a take-over of a draft that moved on is refused, and says so", async ({ page, context, origin, watcher }) => {
  line.run(["session", "open", DATASET]);
  expectOperator(watcher, origin, [[TAKE, 409]], routes());
  listings(watcher, context);
  await atDataset(page, origin);
  line.run(["session", "set", DATASET, "items", "/label", "--text", "Moved on"]);
  await askTake(page).click();
  await sendTake(page).click();
  await expect(fate(page, "Take-over").getByRole("status")).toHaveText(TOLD.takeGone);
  // The command line holds its session still.
  line.run(["session", "set", DATASET, "items", "/label", "--text", "And on"]);
  watcher.clean();
});

/** The commands of the way to the command line that the page shows here, each as a person gives it: the
 * dataset, and what the command before it printed for it. */
async function commandsOf(place: Locator): Promise<string[]> {
  const words = await place.locator(".way .command").allTextContents();
  expect(words.length).toBeGreaterThan(0);
  return words;
}

/** Run a way's commands, in order, as its sentence tells: each `aibi` command given the dataset, `session
 * change` its edits from standard input, and the discard as the listing before it ends with it. */
function follow(commands: readonly string[]): string {
  let printed = "";
  for (const command of commands) {
    const args = command.split(" ").slice(1);
    if (command === "aibi session discard") {
      const given = printed.trimEnd().split("\n").at(-1)?.trim() ?? "";
      expect(given.startsWith(`${command} ${DATASET} --state sha256:`), given).toBe(true);
      printed = line.run(given.split(" ").slice(1));
    } else if (command === "aibi session change") {
      printed = line.run([...args, DATASET, "-"], JSON.stringify({ edits: [{ op: "set", descriptor: "items", pointer: "/label", value: "By the way it told" }] }));
    } else {
      printed = line.run([...args, DATASET]);
    }
  }
  return printed;
}

for (const start of ["the command line opened it, and the page took it over", "the command line never held it"] as const) {
  const mine = start.startsWith("the command line opened");

  test(`each way to the command line works as its sentence says, where ${start}`, async ({ page, context, origin, watcher, request }) => {
    // Something over what one confirmation shows: a list of texts longer together than its bound.
    const large = JSON.stringify({ edits: [{ op: "set", descriptor: "dataset", pointer: "/fields/citation", value: Array.from({ length: 9_000 }, (_, index) => `citation ${String(index).padStart(7, "0")}`) }] });
    if (mine) {
      line.run(["session", "open", DATASET]);
      line.run(["session", "change", DATASET, "-"], large);
    } else {
      const other = new CommandLine(origin);
      try {
        other.run(["session", "open", DATASET]);
        other.run(["session", "change", DATASET, "-"], large);
      } finally {
        other.end();
      }
    }
    expectOperator(watcher, origin, [], routes());
    listings(watcher, context);
    await atDataset(page, origin);
    await takenOver(page);
    follow(await commandsOf(dataset(page)));
    await dataset(page).getByRole("button", { name: "Read again", exact: true }).click();
    // The page's hold ended, as the sentence says: the session is the command line's, at another draft.
    await expect(askTake(page)).toBeVisible();
    await askTake(page).click();
    await sendTake(page).click();
    await expect(fate(page, "Take-over").getByRole("status").last()).toHaveText(TOLD.taken);
    await dataset(page).getByRole("button", { name: "Read again", exact: true }).click();
    await listed(page);
    await askDiscard(page).click();
    await expect(page.getByText("The draft's changes are more than this page shows for one confirmation")).toBeVisible();
    await expect(sendDiscard(page)).toHaveCount(0);
    const elsewhere = changes(page).locator('section[aria-label="discard"]');
    await expect(elsewhere.getByText("Imports into this dataset and withdrawals of its releases wait until the session ends.")).toBeVisible();
    const commands = await commandsOf(elsewhere);
    expect(commands).toEqual(["aibi session take-over", "aibi changes", "aibi session discard"]);
    follow(commands);
    expect((await stateOf(request, origin)).session).toBeNull();
    watcher.clean();
  });
}
