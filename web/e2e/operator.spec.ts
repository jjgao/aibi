/**
 * The operator matrix (D412, D423): the built bundles served by the real server, Chromium, the
 * operator client and its shell. The token is entered by `locator.evaluate` (never `fill`, whose
 * step title holds the value) and is in no storage, address, history, console or markup; every
 * request with a credential goes to this origin's `/operator/`; a handle stands only in the
 * bodies of change, publish and discard; the CSRF token is fetched again once, on CSRF_REQUIRED
 * alone; a 401 locks; the idle lock holds against Playwright's clock (a jump of the system time
 * with no timer run, a suspend); an unknown outcome (an aborted request, a killed server) is
 * never sent again. The flows that need the end-to-end build's harness skip the production build.
 *
 * Two tabs: a second tab cannot open a session on a dataset another holds (DATASET_BUSY), holds no
 * handle and sends no change, and the first tab goes on; the second tab takes the session over from
 * a fresh dataset state (D425), and the first tab's handle, made stale, is dropped on the CONFLICT
 * it meets. A handle made stale by a take-over elsewhere (the CLI's, here Playwright's request
 * context, a client that is not a browser) is dropped too.
 *
 * The request half (D425): each of the four flows that send an id back is driven through the
 * harness, which reads the node through the client and passes it whole; the run-time oracle is
 * `request.postData()` and the URL of each request, which must name exactly the ids the server's
 * own state shows (read here through the API context).
 */
import net from "node:net";

import type { Request } from "@playwright/test";

import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, held, IDLE_LIMIT_MS, listings, noSecrets, record, run, SHELL, status, unlock, unlocked, WRONG_TOKEN } from "./operator-kit";
import { curatorToken, remember, servers } from "./servers";

const UNLOCKED = SHELL.unlocked;

test.describe("the token's shell", () => {
  test("is locked on load, unlocks with the token, which goes nowhere but /operator/, and forgets it", async ({ page, context, origin, watcher }) => {
    const token = curatorToken();
    const consoled = consoleOf(page);
    const recorded = record(context);
    expectOperator(watcher, origin, [], []);
    await page.goto(`${origin}/curate`);
    await expect(status(page)).toHaveText(SHELL.start);
    const field = page.locator('input[name="token"]');
    expect(await field.evaluate((element) => [element.getAttribute("type"), element.getAttribute("autocomplete"), element.hasAttribute("value")])).toEqual(["password", "off", false]);
    await unlock(page, token);
    await unlocked(page);
    await expect(field).toHaveCount(0);
    await noSecrets(page, consoled, [token]);
    await page.getByRole("button", { name: "Forget the token" }).click();
    await expect(status(page)).toHaveText(SHELL.forgotten);
    expect(await page.locator('input[name="token"]').evaluate((element) => (element instanceof HTMLInputElement ? element.value : "?"))).toBe("");
    const records = await recorded.all();
    checkCredentials(records, origin, token);
    expect(records.filter((request) => request.url.includes("/operator/")).map((request) => `${request.method} ${new URL(request.url).pathname}`)).toEqual(["GET /operator/csrf", "GET /operator/datasets"]);
    await noSecrets(page, consoled, [token]);
    watcher.clean();
  });

  test("control: a first read the browser loses does not pass for an unlocked page", async ({ page, origin, watcher }) => {
    expectOperator(watcher, origin, [], []);
    await page.route(`${origin}/operator/datasets`, (route) => route.abort("connectionreset"));
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await expect(page.locator('section[aria-label="datasets"]')).toContainText("Nothing is known of this read: no answer came from the server.");
    // The watcher lets an operator read be lost: `unlocked` is what says that this one was.
    watcher.clean();
    for (const holds of ["datasets", "no dataset"] as const) {
      const waited = await unlocked(page, holds).then(
        () => "passed",
        (error: unknown) => (error instanceof Error ? error.message : "no error"),
      );
      expect(waited).toContain("toBeVisible");
    }
  });

  test("keeps a refused token nowhere: the 401 leaves it locked, the field emptied", async ({ page, context, origin, watcher }) => {
    const consoled = consoleOf(page);
    const recorded = record(context);
    expectOperator(watcher, origin, [["/operator/csrf", 401]], []);
    await page.goto(`${origin}/curate`);
    await unlock(page, WRONG_TOKEN);
    await expect(status(page)).toHaveText(SHELL.token);
    expect(await page.locator('input[name="token"]').evaluate((element) => (element instanceof HTMLInputElement ? [element.value, element.hasAttribute("value")] : []))).toEqual(["", false]);
    checkCredentials(await recorded.all(), origin, WRONG_TOKEN);
    await noSecrets(page, consoled, [WRONG_TOKEN, curatorToken()]);
    watcher.clean();
  });

  test("locks after ten minutes without input, on the wall clock alone (a suspend), on a trusted input, and by its timer", async ({ page, origin, watcher }) => {
    expectOperator(watcher, origin, [], []);
    await page.clock.install();
    await page.goto(`${origin}/curate`);
    const start = await page.evaluate(() => Date.now());
    await unlock(page, curatorToken());
    await expect(status(page)).toHaveText(UNLOCKED);
    // A suspend: the system time jumps, no timer runs; the next input locks rather than counting.
    await page.clock.setSystemTime(start + IDLE_LIMIT_MS + 1000);
    await page.mouse.click(2, 2);
    await expect(status(page)).toHaveText(SHELL.idle);
    // The wall clock set back locks too.
    await unlock(page, curatorToken());
    await expect(status(page)).toHaveText(UNLOCKED);
    await page.clock.setSystemTime(start);
    await page.mouse.click(2, 2);
    await expect(status(page)).toHaveText(SHELL.idle);
    // The timer: time that runs locks with no input at all.
    await unlock(page, curatorToken());
    await expect(status(page)).toHaveText(UNLOCKED);
    await page.clock.runFor(IDLE_LIMIT_MS + 20_000);
    await expect(status(page)).toHaveText(SHELL.idle);
    watcher.clean();
  });
});

test.describe("the page's own wiring", () => {
  test("locks when the page is left (pagehide) and when it is restored from the cache (pageshow, persisted), and not on a pageshow that is not", async ({ page, origin, watcher }) => {
    expectOperator(watcher, origin, [], []);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await expect(status(page)).toHaveText(UNLOCKED);
    await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: false })));
    await expect(status(page)).toHaveText(UNLOCKED);
    await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent("pagehide")));
    await expect(status(page)).toHaveText(SHELL.page);
    await unlock(page, curatorToken());
    await expect(status(page)).toHaveText(UNLOCKED);
    await page.evaluate(() => window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true })));
    await expect(status(page)).toHaveText(SHELL.restored);
    watcher.clean();
  });
});

/** What was sent that is no read by its method. */
const posts = (records: readonly { readonly method: string; readonly url: string }[]): string[] => records.filter(({ method }) => method !== "GET").map(({ method, url }) => `${method} ${url}`);

test.describe("the operator client, driven by the harness", () => {
  test.beforeEach(({ bundle }) => {
    test.skip(bundle !== "e2e", "the harness is in the end-to-end build alone");
  });

  test("reads, opens and changes a session, publishes its draft, and opens and discards another; the handle only in the bodies; every answer decoded", async ({ page, context, origin, watcher }) => {
    const token = curatorToken();
    const consoled = consoleOf(page);
    const recorded = record(context);
    const received: string[] = [];
    page.on("response", (response) => {
      const url = new URL(response.url());
      if (url.origin === origin && /^\/(?:api|operator)\//u.test(url.pathname)) {
        received.push(url.pathname);
      }
    });
    const base = "/operator/datasets/flow";
    expectOperator(watcher, origin, [], ["/operator/datasets", base, `${base}/queue`, `${base}/session/open`, `${base}/session/change`, `${base}/session/publish`, `${base}/session/discard`]);
    listings(watcher, context);
    await page.goto(`${origin}/curate`);
    await unlock(page, token);
    await unlocked(page);
    expect(await run(page, "datasets")).toMatchObject({ kind: "answer", status: "200" });
    expect(await run(page, "dataset", { dataset: "flow" })).toMatchObject({ kind: "answer", status: "200" });
    expect(await held(page)).toBe("no");
    expect(await run(page, "queue")).toMatchObject({ kind: "answer", status: "200" });
    expect(await run(page, "open")).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("yes");
    expect(await run(page, "confirm", { descriptor: "items" })).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("yes");
    // With the state of the listing it is sent from, which the server wants of a browser (D468).
    expect(await run(page, "publish")).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("no");
    expect(await run(page, "open")).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("yes");
    const ended = await run(page, "discard");
    expect(ended).toMatchObject({ kind: "done" });
    expect(ended.decoded).toBe(String(received.length));
    expect(await held(page)).toBe("no");
    const records = await recorded.all();
    checkCredentials(records, origin, token);
    const operations = records.filter((request) => new URL(request.url).pathname.startsWith("/operator/")).map((request) => `${request.method} ${new URL(request.url).pathname}`);
    // The first read of the datasets is the screens' own, the second the harness's; `held` reads the state, and so
    // does an opening, for the release it names (D467).
    expect(operations).toEqual(["GET /operator/csrf", "GET /operator/datasets", "GET /operator/datasets", `GET ${base}`, `GET ${base}`, `GET ${base}/queue`, `GET ${base}`, `POST ${base}/session/open`, `GET ${base}`, `GET ${base}`, `GET ${base}/session/descriptors`, `GET ${base}/session/descriptors/items`, `POST ${base}/session/preview`, `POST ${base}/session/change`, `GET ${base}`, `GET ${base}`, `GET ${base}/session/changes`, `POST ${base}/session/publish`, `GET ${base}`, `GET ${base}`, `POST ${base}/session/open`, `GET ${base}`, `GET ${base}`, `GET ${base}/session/changes`, `POST ${base}/session/discard`, `GET ${base}`]);
    const handles = new Set(records.flatMap((request) => [...(request.body ?? "").matchAll(/ses_[A-Za-z0-9_-]{43}/gu)].map((found) => found[0])));
    expect(handles.size).toBe(2);
    const change = records.find((request) => request.url.endsWith("/session/change"));
    const parsed = JSON.parse(change?.body ?? "{}") as Record<string, unknown>;
    // The one edit that was asked about, with every guard the server's answer gave (D481).
    const asked = JSON.parse(records.find((request) => request.url.endsWith("/session/preview"))?.body ?? "{}") as Record<string, unknown>;
    expect(asked).toEqual({ draft: parsed["expected"], edits: [{ op: "confirm", descriptor: "items", pointers: ["/label"] }] });
    expect(Object.keys(parsed)).toEqual(["handle", "expected", "state", "edits_content", "edits"]);
    expect(parsed["edits"]).toEqual(asked["edits"]);
    const publish = records.find((request) => request.url.endsWith("/session/publish"));
    expect(Object.keys(JSON.parse(publish?.body ?? "{}") as Record<string, unknown>)).toEqual(["handle", "expected", "state"]);
    await noSecrets(page, consoled, [token, ...handles, ...records.flatMap((request) => request.headers["aibi-csrf"] ?? [])]);
    watcher.clean();
  });

  test("withdraws a release by its manifest, never a label", async ({ page, context, origin, watcher, request }) => {
    const token = curatorToken();
    const headers = { Authorization: `Bearer ${token}`, "Aibi-Operator": "e2e" };
    const state = (await (await api(request, "GET", `${origin}/operator/datasets/withdrawn`, { headers })).json()) as { labels: { manifest: string; status: string }[] };
    const manifest = state.labels[0]?.manifest ?? "";
    const recorded = record(context);
    expectOperator(watcher, origin, [], ["/operator/datasets/withdrawn/withdrawal", "/operator/datasets/withdrawn/withdraw"]);
    await page.goto(`${origin}/curate`);
    await unlock(page, token);
    await expect(status(page)).toHaveText(UNLOCKED);
    expect(await run(page, "withdraw", { dataset: "withdrawn", manifest })).toMatchObject({ kind: "done" });
    const after = (await (await api(request, "GET", `${origin}/operator/datasets/withdrawn`, { headers })).json()) as { labels: { status: string }[] };
    expect(after.labels.map((label) => label.status)).toEqual(["withdrawn"]);
    const records = await recorded.all();
    checkCredentials(records, origin, token);
    // With the state that what it would change was read at (D490).
    const bodies = records.filter((found) => found.url.endsWith("/withdraw")).map((found) => JSON.parse(found.body ?? "{}") as Record<string, unknown>);
    expect(bodies).toEqual([{ release: manifest, state: expect.stringMatching(/^sha256:[0-9a-f]{64}$/u) as unknown }]);
    expect(await run(page, "withdraw", { manifest: "1" })).toMatchObject({ kind: "invalid", what: "node" });
    watcher.clean();
  });

  test("two tabs, without take-over: the second cannot open the session the first holds, and the first goes on", async ({ page, context, origin, watcher, request }) => {
    const token = curatorToken();
    const recorded = record(context);
    const base = "/operator/datasets/tabs";
    expectOperator(watcher, origin, [[`${base}/session/open`, 409]], [base, `${base}/session/change`, `${base}/session/discard`]);
    listings(watcher, context);
    const before = await (await api(request, "GET", `${origin}${base}`, { headers: { Authorization: `Bearer ${token}`, "Aibi-Operator": "e2e" } })).text();
    await page.goto(`${origin}/curate`);
    await unlock(page, token);
    await expect(status(page)).toHaveText(UNLOCKED);
    expect(await run(page, "open", { dataset: "tabs" })).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("yes");
    const second = await context.newPage();
    await second.goto(`${origin}/curate`);
    await unlock(second, token);
    await expect(status(second)).toHaveText(UNLOCKED);
    // From a state that shows the session nothing is sent (D467); from one read before it was opened the server
    // refuses.
    expect(await run(second, "open", { dataset: "tabs" })).toMatchObject({ kind: "unsent", why: "session" });
    await second.route(`${origin}${base}`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: before }));
    expect(await run(second, "open")).toMatchObject({ kind: "refused", status: "409" });
    await second.unroute(`${origin}${base}`);
    expect(await held(second)).toBe("no");
    // It reads the draft, as whoever has unlocked a page may (D480), and asks and sends nothing of an edit.
    const sent = posts(await recorded.all());
    expect(await run(second, "confirm", { descriptor: "items" })).toMatchObject({ kind: "invalid", what: "session" });
    expect(posts(await recorded.all())).toEqual(sent);
    expect(await run(page, "confirm", { descriptor: "items" })).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("yes");
    expect(await run(page, "discard")).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("no");
    checkCredentials(await recorded.all(), origin, token);
    watcher.clean();
  });

  test("two tabs, with take-over: the second takes the session over from a fresh state, and the first's stale handle is dropped on its CONFLICT (D425)", async ({ page, context, origin, watcher, request }) => {
    const token = curatorToken();
    const recorded = record(context);
    const base = "/operator/datasets/takeover";
    expectOperator(watcher, origin, [[`${base}/session/change`, 409]], [base, `${base}/session/open`, `${base}/session/take-over`, `${base}/session/discard`]);
    listings(watcher, context);
    await page.goto(`${origin}/curate`);
    await unlock(page, token);
    await expect(status(page)).toHaveText(UNLOCKED);
    expect(await run(page, "open", { dataset: "takeover" })).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("yes");
    expect(await run(page, "confirm", { descriptor: "items" })).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("yes");
    const headers = { Authorization: `Bearer ${token}`, "Aibi-Operator": "e2e" };
    const shown = ((await (await api(request, "GET", `${origin}${base}`, { headers })).json()) as { session: { session: number; draft: string } }).session;
    const second = await context.newPage();
    await second.goto(`${origin}/curate`);
    await unlock(second, token);
    await expect(status(second)).toHaveText(UNLOCKED);
    // A copy of the session's node is no node the client decoded: refused, nothing sent.
    expect(await run(second, "take_over_copy", { dataset: "takeover" })).toMatchObject({ kind: "unsent", why: "node" });
    expect((await recorded.all()).filter((found) => found.url.endsWith("/session/take-over")).length).toBe(0);
    expect(await run(second, "take_over", { dataset: "takeover" })).toMatchObject({ kind: "done" });
    expect(await held(second)).toBe("yes");
    const takeOvers = (await recorded.all()).filter((found) => found.url === `${origin}${base}/session/take-over`);
    expect(takeOvers.map((found) => [found.method, found.body])).toEqual([["POST", JSON.stringify({ session: shown.session, expected: shown.draft })]]);
    expect(await run(page, "confirm", { descriptor: "items" })).toMatchObject({ kind: "refused", status: "409", codes: "CONFLICT" });
    expect(await held(page)).toBe("no");
    expect(await run(second, "discard", { dataset: "takeover" })).toMatchObject({ kind: "done" });
    expect(await held(second)).toBe("no");
    checkCredentials(await recorded.all(), origin, token);
    watcher.clean();
  });

  test("rejects and accepts the proposals the queue shows, and reads the queue as of a release, by the nodes the client decoded (D425)", async ({ page, context, origin, watcher, request }) => {
    const token = curatorToken();
    const headers = { Authorization: `Bearer ${token}`, "Aibi-Operator": "e2e" };
    for (const value of ["The items", "Things"]) {
      const proposed = await api(request, "POST", `${origin}/api/tools/propose_descriptor`, { data: { dataset: "proposals", descriptor: "items", pointer: "/definition", value, agent: "e2e" } });
      expect(proposed.status()).toBe(200);
    }
    const base = "/operator/datasets/proposals";
    const queue = (await (await api(request, "GET", `${origin}${base}/queue`, { headers })).json()) as { proposals: { id: number; descriptor: string }[] };
    const ids = queue.proposals.filter((found) => found.descriptor === "items").map((found) => found.id);
    expect(ids.length).toBe(2);
    const [rejected, accepted] = ids;
    const state = (await (await api(request, "GET", `${origin}${base}`, { headers })).json()) as { labels: { label: number; manifest: string }[] };
    const [label] = state.labels;
    if (rejected === undefined || accepted === undefined || label === undefined) {
      throw new Error("the fixture holds no proposals or no release");
    }
    const recorded = record(context);
    expectOperator(watcher, origin, [], [base, `${base}/queue`, `${base}/queue?release=${String(label.label)}`, `${base}/proposals/${String(rejected)}/reject`, `${base}/session/open`, `${base}/session/change`, `${base}/session/discard`]);
    listings(watcher, context);
    await page.goto(`${origin}/curate`);
    await unlock(page, token);
    await expect(status(page)).toHaveText(UNLOCKED);
    expect(await run(page, "reject", { dataset: "proposals", descriptor: "items" })).toMatchObject({ kind: "done" });
    expect(await run(page, "open")).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("yes");
    expect(await run(page, "accept")).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("yes");
    expect(await run(page, "queue_at", { manifest: label.manifest })).toMatchObject({ kind: "answer", status: "200" });
    expect(await run(page, "discard")).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("no");
    const records = await recorded.all();
    checkCredentials(records, origin, token);
    const mine = records.filter((found) => new URL(found.url).pathname.startsWith(`${base}/`) || new URL(found.url).pathname === base);
    const rejects = mine.filter((found) => found.url.endsWith("/reject"));
    expect(rejects.map((found) => [found.method, new URL(found.url).pathname, found.body])).toEqual([["POST", `${base}/proposals/${String(rejected)}/reject`, "{}"]]);
    const changes = mine.filter((found) => found.url.endsWith("/session/change")).map((found) => JSON.parse(found.body ?? "null") as { handle: string; expected: string; state: string; edits_content: string; edits: { op: string; proposal: number; content: string }[] });
    // Every guard the server takes, each a digest that the preview gave (D467).
    const [change] = changes;
    expect([changes.length, Object.keys(change ?? {}), change?.edits.map((edit) => [Object.keys(edit), edit.op, edit.proposal])]).toEqual([1, ["handle", "expected", "state", "edits_content", "edits"], [[["op", "proposal", "content"], "accept", accepted]]]);
    expect([change?.expected, change?.state, change?.edits_content, change?.edits[0]?.content].every((digest) => /^sha256:[0-9a-f]{64}$/u.test(digest ?? ""))).toBe(true);
    const queued = mine.filter((found) => found.method === "GET" && new URL(found.url).search !== "" && new URL(found.url).pathname.endsWith("/queue")).map((found) => new URL(found.url).pathname + new URL(found.url).search);
    expect(queued).toEqual([`${base}/queue?release=${String(label.label)}`]);
    const after = (await (await api(request, "GET", `${origin}${base}/queue`, { headers })).json()) as { proposals: { id: number }[] };
    expect(after.proposals.map((found) => found.id)).toEqual([accepted]);
    watcher.clean();
  });

  test("drops a handle that a take-over elsewhere made stale, on the CONFLICT it meets", async ({ page, context, origin, watcher, request }) => {
    const token = curatorToken();
    const recorded = record(context);
    const base = "/operator/datasets/conflict";
    expectOperator(watcher, origin, [[`${base}/session/change`, 409]], [base, `${base}/session/open`]);
    listings(watcher, context);
    await page.goto(`${origin}/curate`);
    await unlock(page, token);
    await expect(status(page)).toHaveText(UNLOCKED);
    expect(await run(page, "open", { dataset: "conflict" })).toMatchObject({ kind: "done" });
    expect(await held(page)).toBe("yes");
    const cli = { Authorization: `Bearer ${token}`, "Aibi-Operator": "cli" };
    const taken = await api(request, "POST", `${origin}${base}/session/take-over`, { headers: cli, data: {} });
    expect(taken.status()).toBe(200);
    const { handle } = (await taken.json()) as { handle: string };
    remember(handle);
    expect(await run(page, "confirm", { descriptor: "items" })).toMatchObject({ kind: "refused", status: "409", codes: "CONFLICT" });
    expect(await held(page)).toBe("no");
    const before = posts(await recorded.all());
    expect(await run(page, "confirm")).toMatchObject({ kind: "invalid", what: "session" });
    expect(posts(await recorded.all())).toEqual(before);
    checkCredentials(await recorded.all(), origin, token);
    const draft = ((await (await api(request, "GET", `${origin}${base}`, { headers: cli })).json()) as { session: { draft: string } }).session.draft;
    const discarded = await api(request, "POST", `${origin}${base}/session/discard`, { headers: cli, data: { handle, expected: draft } });
    expect(discarded.status()).toBe(200);
    watcher.clean();
  });

  test("fetches the CSRF token again and sends once more on CSRF_REQUIRED alone, the same body", async ({ page, context, origin, watcher, request }) => {
    const token = curatorToken();
    const recorded = record(context);
    const withdraw = "/operator/datasets/library/withdraw";
    const state = `sha256:${"0".repeat(64)}`;
    const refusal = (code: string) => ({ status: 403, contentType: "application/json", body: JSON.stringify({ refusals: [{ code, path: null, message: [{ text: "CSRF_REQUIRED" }], alternatives: [] }] }) });
    expectOperator(watcher, origin, [[withdraw, 403], [withdraw, 409]], ["/operator/datasets/library/withdrawal"]);
    await page.goto(`${origin}/curate`);
    await unlock(page, token);
    await expect(status(page)).toHaveText(UNLOCKED);
    // What the withdrawal would change, read at releases that the dataset does not have, so that the server refuses it.
    const cli = { Authorization: `Bearer ${token}`, "Aibi-Operator": "e2e" };
    const manifest = ((await (await api(request, "GET", `${origin}/operator/datasets/library`, { headers: cli })).json()) as { labels: { manifest: string }[] }).labels[0]?.manifest ?? "none";
    await page.route(`${origin}${withdraw}al?*`, async (route) => {
      const answer = await route.fetch();
      await route.fulfill({ response: answer, json: { ...((await answer.json()) as object), state } });
    });
    // After CSRF_REQUIRED another process answers than the one the page unlocked with: a refusal of the second
    // sending says nothing of the first (D477).
    const unknown = { kind: "unknown" };
    const cases: readonly (readonly [string, (call: number) => string | null, number, number, Readonly<Record<string, string>>])[] = [
      ["CSRF_REQUIRED once, then the server, which refuses it", (call) => (call === 1 ? "CSRF_REQUIRED" : null), 2, 1, unknown],
      ["CSRF_REQUIRED every time", () => "CSRF_REQUIRED", 2, 1, unknown],
      ["ORIGIN_NOT_ALLOWED", () => "ORIGIN_NOT_ALLOWED", 1, 0, { kind: "refused", codes: "ORIGIN_NOT_ALLOWED" }],
    ];
    for (const [, answer, posts, refetches, told] of cases) {
      let call = 0;
      await page.route(`${origin}${withdraw}`, async (route) => {
        call += 1;
        const given = answer(call);
        await (given === null ? route.continue() : route.fulfill(refusal(given)));
      });
      const before = (await recorded.all()).length;
      const outcome = await run(page, "withdraw", { dataset: "library", manifest });
      expect(outcome).toMatchObject(told);
      const sent = (await recorded.all()).slice(before);
      const bodies = sent.filter((request) => request.url.endsWith(withdraw)).map((request) => request.body);
      expect(bodies).toEqual(Array.from({ length: posts }, () => JSON.stringify({ release: manifest, state })));
      expect(sent.filter((request) => request.url.endsWith("/operator/csrf")).length).toBe(refetches);
      await page.unroute(`${origin}${withdraw}`);
    }
    checkCredentials(await recorded.all(), origin, token);
    watcher.clean();
  });

  test("a 401 locks an unlocked client: nothing more is sent", async ({ page, context, origin, watcher }) => {
    const recorded = record(context);
    expectOperator(watcher, origin, [["/operator/datasets", 401]], []);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await expect(status(page)).toHaveText(UNLOCKED);
    await page.route(`${origin}/operator/datasets`, (route) =>
      route.fulfill({ status: 401, contentType: "application/json", headers: { "WWW-Authenticate": 'Bearer realm="aibi-operator"' }, body: JSON.stringify({ refusals: [{ code: "TOKEN_REQUIRED", path: null, message: [], alternatives: [] }] }) }),
    );
    expect(await run(page, "datasets")).toMatchObject({ kind: "locked", reason: "token" });
    await expect(status(page)).toHaveText(SHELL.token);
    const before = (await recorded.all()).length;
    expect(await run(page, "dataset", { dataset: "library" })).toMatchObject({ kind: "locked" });
    expect((await recorded.all()).length).toBe(before);
    watcher.clean();
  });

  test("the idle lock before a request: a trusted input is activity; a synthetic input and a request are not", async ({ page, context, origin, watcher }) => {
    const recorded = record(context);
    expectOperator(watcher, origin, [], ["/operator/datasets"]);
    await page.clock.install();
    await page.goto(`${origin}/curate`);
    const start = await page.evaluate(() => Date.now());
    await unlock(page, curatorToken());
    await expect(status(page)).toHaveText(UNLOCKED);
    const minutes = (count: number) => start + count * 60_000;
    // Every request below is pressed by the page's own `click()` (an event that is no activity), so
    // that the only activity is what the test makes. Nine minutes, a trusted click, nine more: the
    // request goes, nine minutes after the input (and eighteen after the unlock).
    await page.clock.setSystemTime(minutes(9));
    await page.mouse.click(2, 2);
    await page.clock.setSystemTime(minutes(18));
    expect(await run(page, "datasets", {}, "script")).toMatchObject({ kind: "answer" });
    // Half a minute on, a synthetic key press (no activity: the client is still inside the limit, so
    // that a synthetic input that counted would extend it), and one minute later a request: 10.5
    // minutes after the trusted input, 1.5 after the earlier request, 1 after the synthetic one. A
    // request that counted as activity, or a synthetic input, would keep the client unlocked; it is
    // locked.
    await page.clock.setSystemTime(minutes(18.5));
    await page.evaluate(() => window.dispatchEvent(new KeyboardEvent("keydown", { key: "a" })));
    await page.clock.setSystemTime(minutes(19.5));
    const before = (await recorded.all()).length;
    expect(await run(page, "datasets", {}, "script")).toMatchObject({ kind: "locked", reason: "idle" });
    expect((await recorded.all()).length).toBe(before);
    await expect(status(page)).toHaveText(SHELL.idle);
    watcher.clean();
  });

  test("an aborted request is an unknown outcome, never sent again", async ({ page, context, origin, watcher }) => {
    const recorded = record(context);
    const open = "/operator/datasets/library/session/open";
    expectOperator(watcher, origin, [], [open, "/operator/datasets", "/operator/datasets/library"]);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await unlocked(page);
    await page.route(`${origin}${open}`, (route) => route.abort());
    await page.route(`${origin}/operator/datasets`, (route) => route.abort("connectionreset"));
    expect(await run(page, "open", { dataset: "library" })).toMatchObject({ kind: "unknown" });
    expect(await run(page, "datasets")).toMatchObject({ kind: "unknown", reason: "network" });
    const sent = await recorded.all();
    expect(sent.filter((request) => request.url.endsWith(open)).length).toBe(1);
    // The screens' own read, before the abort, and the harness's one.
    expect(sent.filter((request) => request.url.endsWith("/operator/datasets")).length).toBe(2);
    await expect(status(page)).toHaveText(UNLOCKED);
    watcher.clean();
  });

  test("a request that reached the server, held, and a lock that follows: the abort is real, the outcome unknown, the request sent once", async ({ page, context, origin, watcher }) => {
    const recorded = record(context);
    const held = "/operator/datasets";
    expectOperator(watcher, origin, [], [held]);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await unlocked(page);
    // The screens' own read has ended: from here each request of the route is the harness's.
    const failures: string[] = [];
    const asked = new Set<Request>();
    page.on("request", (request) => asked.add(request));
    page.on("requestfailed", (request) => {
      if (asked.has(request)) {
        failures.push(`${request.url()} ${request.failure()?.errorText ?? ""}`);
      }
    });
    let reached = (): void => undefined;
    const arrived = new Promise<void>((resolve) => {
      reached = resolve;
    });
    let release = (): void => undefined;
    const released = new Promise<void>((resolve) => {
      release = resolve;
    });
    await page.route(`${origin}${held}`, async (route) => {
      const answer = await route.fetch();
      reached();
      await released;
      try {
        await route.fulfill({ response: answer });
      } catch {
        // the page aborted the request meanwhile: that is the case under test
      }
    });
    const output = page.locator('output[aria-label="outcome"]');
    const runs = Number(await output.getAttribute("data-runs"));
    await page.getByRole("button", { name: "datasets", exact: true }).click();
    // The server has the request and has answered it; the page has not seen the answer.
    await arrived;
    await page.getByRole("button", { name: "Forget the token" }).click();
    await expect(output).toHaveAttribute("data-runs", String(runs + 1));
    expect({ kind: await output.getAttribute("data-kind"), reason: await output.getAttribute("data-reason") }).toEqual({ kind: "unknown", reason: "aborted" });
    await expect(status(page)).toHaveText(SHELL.forgotten);
    release();
    await expect.poll(() => failures.filter((failure) => failure.startsWith(`${origin}${held} `))).toEqual([`${origin}${held} net::ERR_ABORTED`]);
    expect([...asked].filter((request) => request.url() === `${origin}${held}`).length).toBe(1);
    expect((await recorded.all()).filter((request) => request.url.endsWith(held)).length).toBe(2);
    watcher.clean();
  });

  test("a server killed before a request is sent: a refused connection is an unknown outcome (network), the request sent once", async ({ page, context, watcher }) => {
    const { origin, port, pid } = servers().mortal;
    const recorded = record(context);
    watcher.expect(`${origin}/favicon.ico`, 404);
    watcher.expect(`${origin}/favicon.ico`, "failed");
    expectOperator(watcher, origin, [], ["/operator/datasets"]);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await unlocked(page, "no dataset");
    await page.route(`${origin}/operator/datasets`, async (route) => {
      try {
        process.kill(pid, "SIGKILL");
      } catch {
        // already gone
      }
      for (let tries = 0; tries < 200; tries += 1) {
        const open = await new Promise<boolean>((resolve) => {
          const socket = net.connect(port, "127.0.0.1");
          socket.once("connect", () => {
            socket.destroy();
            resolve(true);
          });
          socket.once("error", () => {
            resolve(false);
          });
        });
        if (!open) {
          break;
        }
        await new Promise((resolve) => setTimeout(resolve, 25));
      }
      await route.continue();
    });
    expect(await run(page, "datasets")).toMatchObject({ kind: "unknown", reason: "network" });
    // The screens' own read, while the server lived, and the harness's one.
    expect((await recorded.all()).filter((request) => request.url.endsWith("/operator/datasets")).length).toBe(2);
    watcher.clean();
  });
});
