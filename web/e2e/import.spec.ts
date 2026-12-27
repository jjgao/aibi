/**
 * An import by the page's client against the real server (D473): the harness's `upload`, `import_uploaded` and
 * `import`, which are the client's two members and the two together, on the end-to-end build. The screen that
 * offers one is `import-new.spec.ts`'s (D474).
 *
 * What the page sends of a file is held by what arrived: an upload's name is the SHA-256 of its bytes, so the name the
 * import's body carries is compared with the digest of the bytes this file made, and the release by what the server's
 * own command line reads of it. A lock and a killed server come while each request is out: the file's under a network
 * so slow that it takes many seconds, so that it is still being sent; the import's while the server reads the file.
 * A file on the disk is changed in every way below, before it is sent, while it is, once it has arrived and as its import
 * leaves: whatever is published holds the bytes that were chosen, read from the server's own store.
 *
 * What the page sends is counted here by the browser's requests, of which the page makes each once; what the browser
 * sends again by itself (D477) no page sees, and it is counted at a proxy that cuts the connection (`cut-proxy.ts`).
 */
import { createHash } from "node:crypto";
import { appendFileSync, closeSync, ftruncateSync, mkdtempSync, openSync, readdirSync, readFileSync, renameSync, rmSync, unlinkSync, utimesSync, writeFileSync, writeSync } from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

import type { APIRequestContext, BrowserContext, Page } from "@playwright/test";

import { CutProxy, type Moment } from "./cut-proxy";
import { expect, test } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, noSecrets, record, run, SHELL, status, unlock, unlocked } from "./operator-kit";
import { curatorToken, IMPORT_BYTES, type Served, servers } from "./servers";
import { headers } from "./session-kit";

const routes = (dataset: string): { readonly upload: string; readonly made: string } => ({ upload: `/operator/datasets/${dataset}/uploads`, made: `/operator/datasets/${dataset}/import` });

/** A file as a person chooses it. */
interface Chosen {
  readonly name: string;
  readonly mimeType: string;
  readonly buffer: Buffer;
}
const csv = (name: string, rows = 3): Chosen => ({ name, mimeType: "text/html", buffer: Buffer.from(`id,label\n${Array.from({ length: rows }, (_, row) => `${String(row)},tree ${String(row)}\n`).join("")}`) });

const choose = (page: Page, file: Chosen | string): Promise<void> => page.locator('input[aria-label="file"]').setInputFiles(file);

/** Choose a file on the disk, and wait until the browser has read it: it takes the file's time a moment after the
 * choice, and a change before that is the choice itself. */
async function chooseKept(page: Page, file: string): Promise<void> {
  await choose(page, file);
  await page.locator('input[aria-label="file"]').evaluate(async (input) => {
    await (input as HTMLInputElement).files?.[0]?.arrayBuffer();
  });
}

/** The labels of a dataset, `null` for one that is not there. */
async function labels(request: APIRequestContext, origin: string, dataset: string): Promise<number | null> {
  const answer = await api(request, "GET", `${origin}/operator/datasets/${dataset}`, { headers: headers() });
  return answer.status() === 200 ? ((await answer.json()) as { labels: unknown[] }).labels.length : null;
}

/** What the server's audit trail says was done to a dataset, in order. */
function trail(served: Pick<Served, "db">, dataset: string): string[] {
  const db = new DatabaseSync(served.db, { readOnly: true });
  try {
    return db
      .prepare("SELECT action FROM audit WHERE dataset = ? ORDER BY id")
      .all(dataset)
      .map((row) => String(row["action"]));
  } finally {
    db.close();
  }
}

/** The bytes each release of a dataset was imported from, read from the server's store. */
async function publishedOf(request: APIRequestContext, served: Served, dataset: string): Promise<Buffer[]> {
  const answer = await api(request, "GET", `${served.origin}/operator/datasets/${dataset}`, { headers: headers() });
  if (answer.status() !== 200) {
    return [];
  }
  const blob = (digest: string): Buffer => readFileSync(path.join(path.dirname(served.db), "blobs", digest.replace("sha256:", "")));
  const { labels: found } = (await answer.json()) as { labels: { manifest: string }[] };
  return found.flatMap(({ manifest }) => (JSON.parse(blob(manifest).toString("utf8")) as { sources: { hash: string }[] }).sources.map(({ hash }) => blob(hash)));
}

/** The bytes the server keeps of a dataset's uploads. */
function uploadsOf(served: Served, dataset: string): Buffer[] {
  const directory = path.join(path.dirname(served.db), "uploads", dataset);
  try {
    return readdirSync(directory).map((name) => readFileSync(path.join(directory, name)));
  } catch {
    return [];
  }
}

/** A table of so many rows of 8 kB, each of whose cells holds a word: two of one count are as long as each other. */
const wide = (word: "chosen" | "change", run: string, rows: number): Buffer => Buffer.from(`id,label\n${Array.from({ length: rows }, (_, row) => `${String(row)},${`${run} ${word} `.repeat(600).slice(0, 8000)}\n`).join("")}`);

/** Overwrite a file in place, without truncating it first; it ends as long as what is written. */
function over(file: string, bytes: Buffer): void {
  const open = openSync(file, "r+");
  writeSync(open, bytes);
  ftruncateSync(open, bytes.length);
  closeSync(open);
}

/** The ways a file is changed; given its path, and bytes other than its own of any number of rows. */
const CHANGES = {
  "nothing": () => undefined,
  "overwritten in place, as long": (file, other) => { over(file, other(0)); },
  "overwritten in place, longer": (file, other) => { over(file, other(2)); },
  "overwritten in place, shorter": (file, other) => { over(file, other(-2)); },
  "truncated and rewritten": (file, other) => { writeFileSync(file, other(0)); },
  "appended to": (file) => { appendFileSync(file, "9999,one row more\n"); },
  "replaced by a rename": (file, other) => { writeFileSync(`${file}.new`, other(0)); renameSync(`${file}.new`, file); },
  "removed": (file) => { unlinkSync(file); },
  "touched": (file) => { utimesSync(file, new Date(), new Date()); },
} as const satisfies Readonly<Record<string, (file: string, other: (rows: number) => Buffer) => void>>;

/** The POSTs a page has sent, by path and query, as they leave; not what the browser sends again by itself. */
function posts(page: Page): string[] {
  const sent: string[] = [];
  page.on("request", (request) => {
    if (request.method() === "POST") {
      sent.push(request.url().replace(/^http:\/\/[^/]+/u, ""));
    }
  });
  return sent;
}

/** Press one of the harness's buttons and wait for the request of a path to leave; its outcome is `ended`'s. */
async function pressed(page: Page, operation: string, dataset: string, leaves: string): Promise<{ readonly ended: () => Promise<string> }> {
  const output = page.locator('output[aria-label="outcome"]');
  const runs = Number(await output.getAttribute("data-runs"));
  await page.locator('input[aria-label="dataset"]').fill(dataset);
  const left = page.waitForRequest((request) => request.method() === "POST" && new URL(request.url()).pathname === leaves);
  await page.getByRole("button", { name: operation, exact: true }).click();
  await left;
  return {
    ended: async () => {
      await expect(output).toHaveAttribute("data-runs", String(runs + 1), { timeout: 20_000 });
      return `${(await output.getAttribute("data-kind")) ?? ""} ${(await output.getAttribute("data-status")) ?? ""}`.trim();
    },
  };
}

/** Let the page send so many bytes a second, and no more. */
async function slowly(context: BrowserContext, page: Page, bytes: number): Promise<void> {
  const session = await context.newCDPSession(page);
  await session.send("Network.enable");
  await session.send("Network.emulateNetworkConditions", { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: bytes });
}

test.describe("an import by the client", () => {
  test.beforeEach(({ bundle }) => {
    test.skip(bundle !== "e2e", "the harness is in the end-to-end build alone");
  });

  test("the file's own bytes arrive, whatever its name and its type, and are imported once; its name stands in no URL", async ({ page, context, origin, watcher, request }) => {
    const token = curatorToken();
    const consoled = consoleOf(page);
    const recorded = record(context);
    const dataset = "sent_file";
    const { upload, made } = routes(dataset);
    const file = csv('木 "private" & <b>zebra</b>?x=1#.CSV');
    expectOperator(watcher, origin, [], [`${upload}?extension=csv`, made]);
    await page.goto(`${origin}/curate`);
    await unlock(page, token);
    await unlocked(page);
    await choose(page, file);
    expect(await run(page, "import", { dataset })).toMatchObject({ kind: "done" });

    const records = await recorded.all();
    const sent = records.filter((one) => one.method === "POST");
    expect(sent.map((one) => one.url)).toEqual([`${origin}${upload}?extension=csv`, `${origin}${made}`]);
    expect(sent.map((one) => one.headers["content-type"])).toEqual(["application/octet-stream", "application/json"]);
    const digest = createHash("sha256").update(file.buffer).digest("hex");
    expect(sent[1]?.body).toBe(JSON.stringify({ source: { upload: `${digest}.csv` }, original_name: file.name }));
    // One CSRF token for the unlock, and one before the file.
    expect(records.filter((one) => one.url.endsWith("/operator/csrf"))).toHaveLength(2);
    checkCredentials(records, origin, token);
    for (const { url } of records) {
      expect(decodeURIComponent(url)).not.toMatch(/private|zebra|木/u);
    }
    expect(await labels(request, origin, dataset)).toBe(1);
    // What readers get of it: one table with the file's three rows.
    const described = await api(request, "POST", `${origin}/api/tools/describe_dataset`, { headers: { "Content-Type": "application/json", "Sec-Fetch-Site": "same-origin" }, data: JSON.stringify({ dataset }) });
    expect(described.status()).toBe(200);
    const { tables } = (await described.json()) as { tables: { id: string; label: unknown; rows: { count: number } }[] };
    // The server names it after what follows the last slash of the name it is given.
    expect(tables.map(({ id, label, rows }) => [id, label, rows.count])).toEqual([["b_x_1", { data: "b>?x=1#" }, 3]]);
    // The same choice again is a second upload, and an import the server refuses: a release is there.
    watcher.expect(`${origin}${made}`, 409);
    expect(await run(page, "import", { dataset })).toMatchObject({ kind: "refused", status: "409" });
    // And what was uploaded is imported once.
    expect(await run(page, "import_uploaded")).toMatchObject({ kind: "unsent", why: "spent" });
    expect(await labels(request, origin, dataset)).toBe(1);
    await noSecrets(page, consoled, [token, ...records.flatMap((one) => one.headers["aibi-csrf"] ?? [])]);
    watcher.clean();
  });

  test("a file with no bytes, or of a format the server does not read, is not sent", async ({ page, origin, watcher }) => {
    expectOperator(watcher, origin, [], []);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await unlocked(page);
    const sent = posts(page);
    await choose(page, { ...csv("empty.csv"), buffer: Buffer.alloc(0) });
    expect(await run(page, "import", { dataset: "not_sent" })).toMatchObject({ kind: "unsent", why: "empty" });
    await choose(page, csv("table.docx"));
    expect(await run(page, "import")).toMatchObject({ kind: "unsent", why: "extension" });
    expect(sent).toEqual([]);
    watcher.clean();
  });

  test("a file changed on the disk, in every way, before it is sent, while it is, once it has arrived and as its import leaves: what is published is what was chosen, or nothing is", async ({ page, context, watcher, request }) => {
    test.setTimeout(180_000);
    /** What is told, by when the file changed and how; the first row that fits. A browser that has the file open reads
     * on in a truncated one, and fails or not by when it is rewritten. */
    const TOLD: readonly (readonly [when: "before" | Moment | "any", how: keyof typeof CHANGES | "any", told: RegExp])[] = [
      ["any", "nothing", /^done$/u],
      // The browser says of a file that is gone that it has no bytes: it is not even sent.
      ["before", "removed", /^unsent empty$/u],
      ["before", "any", /^unknown$/u],
      ["sending", "overwritten in place, shorter", /^(?:unknown|changed)$/u],
      ["sending", "truncated and rewritten", /^(?:unknown|changed)$/u],
      ["sending", "any", /^changed$/u],
      ["answered", "any", /^changed$/u],
      ["arrived", "any", /^done$/u],
    ];
    const served = servers().bundles.e2e;
    const proxy = await CutProxy.to(served.port, headers());
    const scratch = mkdtempSync(path.join(os.tmpdir(), "aibi-e2e-file-"));
    const kept = path.join(scratch, "trees.csv");
    const mixed: string[] = [];
    // Ids of this run's own, so that it can be repeated on one server.
    const stamp = Date.now().toString(36);
    try {
      const { origin } = proxy;
      watcher.expect(`${origin}/favicon.ico`, 404);
      const paths = (["before", "sending", "answered", "arrived"] as const).flatMap((when, first) =>
        Object.entries(CHANGES).map(([how, change], second) => ({ when, how: how as keyof typeof CHANGES, change, dataset: `file_${stamp}_${String(first)}_${String(second)}` })),
      );
      expectOperator(watcher, origin, [], paths.flatMap(({ dataset }) => [`${routes(dataset).upload}?extension=csv`, routes(dataset).made]));
      for (const { when, dataset } of paths) {
        if (when === "before" || when === "sending") {
          watcher.expect(`${origin}${routes(dataset).upload}?extension=csv`, "failed");
        }
      }
      await page.goto(`${origin}/curate`);
      await unlock(page, curatorToken());
      await unlocked(page);
      const sent = posts(page);
      // So slow that the browser has not read all of the file when the first of it passes.
      await slowly(context, page, 8 * 1024 * 1024);
      for (const { when, how, change, dataset } of paths) {
        const what = `${how}, ${when}`;
        const { upload, made } = routes(dataset);
        const rows = when === "sending" ? 2000 : 20;
        const chosen = wide("chosen", dataset, rows);
        const act = (): void => { change(kept, (more: number) => wide("change", dataset, rows + more)); };
        rmSync(kept, { force: true });
        writeFileSync(kept, chosen);
        // Written a minute ago: the browser tells a change by the file's time.
        const before = new Date(Date.now() - 60_000);
        utimesSync(kept, before, before);
        await chooseKept(page, kept);
        if (when === "before") {
          act();
        } else {
          proxy.at(when === "arrived" ? made : `${upload}?extension=csv`, when, act);
        }
        sent.length = 0;
        const outcome = await run(page, "import", { dataset });
        const told = `${outcome.kind} ${outcome.why}`.trim();
        expect(told, what).toMatch(TOLD.find(([at, by]) => (at === "any" || at === when) && (by === "any" || by === how))?.[2] ?? /no row/u);
        const published = await publishedOf(request, served, dataset);
        // Compared as a boolean: a difference is not written out.
        expect(published.map((bytes) => bytes.equals(chosen)), what).toEqual(told === "done" ? [true] : []);
        expect(sent.includes(made), what).toBe(told === "done");
        if (uploadsOf(served, dataset).some((bytes) => bytes.includes("chosen") && bytes.includes("change"))) {
          mixed.push(what);
        }
      }
      // The server did receive mixtures, of the size the file had: the case is met, and only the page can tell it.
      expect(mixed).toEqual(expect.arrayContaining(["overwritten in place, as long, sending", "overwritten in place, longer, sending"]));
      watcher.clean();
    } finally {
      await proxy.end();
      rmSync(scratch, { recursive: true, force: true });
    }
  });

  test("the same file chosen again is another choice: another `File`, of the same bytes and time (the seam sends one once)", async ({ page, origin, watcher }) => {
    const scratch = mkdtempSync(path.join(os.tmpdir(), "aibi-e2e-file-"));
    const kept = path.join(scratch, "trees.csv");
    try {
      expectOperator(watcher, origin, [], []);
      writeFileSync(kept, "id\n1\n");
      await page.goto(`${origin}/curate`);
      await unlock(page, curatorToken());
      await unlocked(page);
      await chooseKept(page, kept);
      const input = page.locator('input[aria-label="file"]');
      const first = await input.evaluateHandle((element) => (element as HTMLInputElement).files?.[0]);
      await chooseKept(page, kept);
      expect(await input.evaluate((element, before) => {
        const now = (element as HTMLInputElement).files?.[0];
        return [now === before, now?.name === before?.name, now?.size === before?.size, now?.lastModified === before?.lastModified];
      }, first)).toEqual([false, true, true, true]);
      watcher.clean();
    } finally {
      rmSync(scratch, { recursive: true, force: true });
    }
  });

  test("what the browser cannot tell (D473's stated limit): a file overwritten while it is sent, whose time is then put back exactly, is published as the server got it; a time off by a hundredth of a millisecond, or an earlier one, is told", async ({ page, context, watcher, request }) => {
    const served = servers().bundles.e2e;
    const proxy = await CutProxy.to(served.port, headers());
    const scratch = mkdtempSync(path.join(os.tmpdir(), "aibi-e2e-file-"));
    const kept = path.join(scratch, "trees.csv");
    const ids = [0, 1, 2].map((index) => `second_${Date.now().toString(36)}_${String(index)}`);
    /** How much later than when it was chosen the changed file's time is, in milliseconds; what is told. */
    const LATER = [[0, "done"], [0.01, "changed"], [-1000, "changed"]] as const;
    try {
      const { origin } = proxy;
      watcher.expect(`${origin}/favicon.ico`, 404);
      expectOperator(watcher, origin, [], ids.flatMap((id) => [`${routes(id).upload}?extension=csv`, routes(id).made]));
      await page.goto(`${origin}/curate`);
      await unlock(page, curatorToken());
      await unlocked(page);
      await slowly(context, page, 8 * 1024 * 1024);
      const second = Math.floor(Date.now() / 1000) - 60;
      for (const [index, [later, told]] of LATER.entries()) {
        const dataset = ids[index] ?? "";
        const chosen = wide("chosen", dataset, 2000);
        writeFileSync(kept, chosen);
        utimesSync(kept, second + 0.1, second + 0.1);
        await chooseKept(page, kept);
        proxy.at(`${routes(dataset).upload}?extension=csv`, "sending", () => {
          over(kept, wide("change", dataset, 2000));
          utimesSync(kept, second + 0.1 + later / 1000, second + 0.1 + later / 1000);
        });
        expect((await run(page, "import", { dataset })).kind, String(later)).toBe(told);
        // Not the bytes that were chosen: this test is of the limit, and fails where a browser no longer has it.
        expect((await publishedOf(request, served, dataset)).map((bytes) => bytes.equals(chosen)), String(later)).toEqual(told === "done" ? [false] : []);
      }
      watcher.clean();
    } finally {
      await proxy.end();
      rmSync(scratch, { recursive: true, force: true });
    }
  });

  test("a lock while the file is being sent: the sending stops, no import follows, in a new unlock either", async ({ page, context, origin, watcher, request }) => {
    const dataset = "locked_upload";
    const { upload, made } = routes(dataset);
    expectOperator(watcher, origin, [], [`${upload}?extension=csv`, made]);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await unlocked(page);
    const sent = posts(page);
    await choose(page, csv("trees.csv", 400_000));
    await slowly(context, page, 512 * 1024);
    const { ended } = await pressed(page, "import", dataset, upload);
    await page.getByRole("button", { name: "Forget the token" }).click();
    expect(await ended()).toBe("unknown");
    await expect(status(page)).toHaveText(SHELL.forgotten);
    await slowly(context, page, -1);
    await unlock(page, curatorToken());
    await unlocked(page);
    expect((await run(page, "import_uploaded")).kind).toBe("unsent");
    expect(sent).toEqual([`${upload}?extension=csv`]);
    expect(await labels(request, origin, dataset)).toBe(null);
    watcher.clean();
  });

  test("a lock between the two: the uploaded file is imported neither before nor after a new unlock", async ({ page, origin, watcher, request }) => {
    const dataset = "locked_between";
    const { upload, made } = routes(dataset);
    expectOperator(watcher, origin, [], [`${upload}?extension=csv`, made]);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await unlocked(page);
    const sent = posts(page);
    await choose(page, csv("trees.csv"));
    expect(await run(page, "upload", { dataset })).toMatchObject({ kind: "done" });
    await page.getByRole("button", { name: "Forget the token" }).click();
    expect(await run(page, "import_uploaded")).toMatchObject({ kind: "unsent", why: "stale" });
    await unlock(page, curatorToken());
    await unlocked(page);
    expect(await run(page, "import_uploaded")).toMatchObject({ kind: "unsent", why: "stale" });
    expect(sent).toEqual([`${upload}?extension=csv`]);
    expect(await labels(request, origin, dataset)).toBe(null);
    watcher.clean();
  });

  test("a lock while the import is made: nothing is known of it here, and the server goes on and publishes it", async ({ page, origin, watcher, request }) => {
    const dataset = "locked_import";
    const { upload, made } = routes(dataset);
    expectOperator(watcher, origin, [], [`${upload}?extension=csv`, made]);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await unlocked(page);
    const sent = posts(page);
    await choose(page, csv("trees.csv", 100_000));
    const { ended } = await pressed(page, "import", dataset, made);
    // The import is the server's by now: nothing of it is there yet.
    expect(trail(servers().bundles.e2e, dataset)).not.toContain("publish");
    await page.getByRole("button", { name: "Forget the token" }).click();
    expect(await ended()).toBe("unknown");
    await expect.poll(() => labels(request, origin, dataset), { timeout: 25_000 }).toBe(1);
    expect(sent).toEqual([`${upload}?extension=csv`, made]);
    watcher.clean();
  });

  test("a server that has no place free for the file: the page is told that it refused, at once, and no import follows", async ({ page, origin, watcher, request }) => {
    const dataset = "no_place";
    const { upload } = routes(dataset);
    const { port } = servers().bundles.e2e;
    // Two uploads of another client's that never end hold both places.
    const holding = [0, 1].map(() => {
      const held = http.request({ host: "127.0.0.1", port, method: "POST", path: "/operator/datasets/holds_places/uploads?extension=csv", headers: { ...headers(), "Content-Type": "application/octet-stream", "Content-Length": 10 } });
      held.on("error", () => undefined);
      held.write("a");
      return held;
    });
    try {
      expectOperator(watcher, origin, [[`${upload}?extension=csv`, 503]], []);
      await page.goto(`${origin}/curate`);
      await unlock(page, curatorToken());
      await unlocked(page);
      const sent = posts(page);
      await choose(page, csv("trees.csv"));
      expect(await run(page, "import", { dataset })).toMatchObject({ kind: "refused", status: "503" });
      expect(sent).toEqual([`${upload}?extension=csv`]);
      expect(await labels(request, origin, dataset)).toBe(null);
      watcher.clean();
    } finally {
      for (const held of holding) {
        held.destroy();
      }
    }
  });

  /** Of one import through the proxy: which request is cut and how, what the server gave to each that arrived, what the page is told, and the rows of the file. */
  const CUTS = [
    ["the import's answer", "made", "answered", [200, 200, 409], "unknown", 3],
    ["the import while the server is at it", "made", "running", [200, 200, 409], "unknown", 100_000],
    ["the import before it arrived", "made", "idle", [200, null, 200], "done", 3],
    ["the file's answer", "upload", "answered", [200, 200, 200], "done", 3],
  ] as const;

  for (const [index, [what, cut, how, answers, told, rows]] of CUTS.entries()) {
    test(`a connection that cuts off ${what}: the browser sends that again by itself, one release is published, and it is told as ${told}`, async ({ page, watcher, request, context }) => {
      test.setTimeout(90_000);
      const served = servers().bundles.e2e;
      const dataset = `cut_${String(index)}`;
      const { upload, made } = routes(dataset);
      const proxy = await CutProxy.to(served.port, headers());
      try {
        const { origin } = proxy;
        watcher.expect(`${origin}/favicon.ico`, 404);
        expectOperator(watcher, origin, told === "unknown" ? [[made, 409]] : [], [`${upload}?extension=csv`, made]);
        const recorded = record(context);
        await page.goto(`${origin}/curate`);
        await unlock(page, curatorToken());
        await unlocked(page);
        const sent = posts(page);
        await choose(page, csv("trees.csv", rows));
        proxy.cut(cut === "made" ? made : `${upload}?extension=csv`, how);
        expect(await run(page, "import", { dataset })).toMatchObject({ kind: told });
        // The first of a cut import can still be the server's: it ends by itself.
        await expect.poll(() => proxy.posts, { timeout: 40_000 }).toEqual(answers);
        expect(sent).toEqual([`${upload}?extension=csv`, made]);
        expect(trail(served, dataset).filter((action) => action === "import" || action === "publish")).toHaveLength(1);
        expect(await labels(request, served.origin, dataset)).toBe(1);
        checkCredentials(await recorded.all(), origin, curatorToken());
        watcher.clean();
      } finally {
        await proxy.end();
      }
    });
  }

  test("a file over the server's limit is not imported, and the page sends nothing again", async ({ page, watcher }) => {
    const { origin } = servers().importing.uploading;
    const dataset = "too_large";
    const { upload } = routes(dataset);
    watcher.expect(`${origin}/favicon.ico`, 404);
    expectOperator(watcher, origin, [[`${upload}?extension=csv`, 413]], []);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await unlocked(page, "no dataset");
    const sent = posts(page);
    await choose(page, { name: "large.csv", mimeType: "text/csv", buffer: Buffer.alloc(IMPORT_BYTES + 1, "a,b\n") });
    const outcome = await run(page, "import", { dataset });
    // The server refuses it by its length, before it reads it: the refusal, or a connection it closed under the rest.
    expect(["refused 413", "unknown "]).toContain(`${outcome.kind} ${outcome.status}`);
    expect(sent).toEqual([`${upload}?extension=csv`]);
    watcher.clean();
  });

  test("a server killed while the file is being sent: nothing is known of the upload, no import is sent, and the page sends nothing again", async ({ page, context, watcher }) => {
    const { origin, pid, db } = servers().importing.uploading;
    const dataset = "killed_upload";
    const { upload } = routes(dataset);
    watcher.expect(`${origin}/favicon.ico`, 404);
    expectOperator(watcher, origin, [], [`${upload}?extension=csv`]);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await unlocked(page, "no dataset");
    const sent = posts(page);
    await choose(page, csv("trees.csv", 400_000));
    await slowly(context, page, 512 * 1024);
    const { ended } = await pressed(page, "import", dataset, upload);
    process.kill(pid, "SIGKILL");
    expect(await ended()).toBe("unknown");
    expect(sent).toEqual([`${upload}?extension=csv`]);
    expect(trail({ db }, dataset)).toEqual([]);
    watcher.clean();
  });

  test("a server killed while the import is made: nothing is known of it, and the page sends nothing again", async ({ page, watcher }) => {
    const { origin, pid, db } = servers().importing.importing;
    const dataset = "killed_import";
    const { upload, made } = routes(dataset);
    watcher.expect(`${origin}/favicon.ico`, 404);
    expectOperator(watcher, origin, [], [`${upload}?extension=csv`, made]);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken());
    await unlocked(page, "no dataset");
    const sent = posts(page);
    await choose(page, csv("trees.csv", 300_000));
    const { ended } = await pressed(page, "import", dataset, made);
    process.kill(pid, "SIGKILL");
    expect(await ended()).toBe("unknown");
    expect(sent).toEqual([`${upload}?extension=csv`, made]);
    expect(trail({ db }, dataset)).not.toContain("publish");
    watcher.clean();
  });
});
