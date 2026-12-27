/**
 * An import by the page's client against the real server (D473): the harness's `upload`, `import_uploaded` and
 * `import`, which are the client's two members and the two together, on the end-to-end build. No screen offers an
 * import yet.
 *
 * What the page sends of a file is held by what arrived: an upload's name is the SHA-256 of its bytes, so the name the
 * import's body carries is compared with the digest of the bytes this file made, and the release by what the server's
 * own command line reads of it. A lock and a killed server come while each request is out: the file's under a network
 * so slow that it takes many seconds, so that it is still being sent; the import's while the server reads the file.
 * A file on the disk is changed, and removed, between choosing and sending it: the browser fails the request.
 *
 * What the page sends is counted here by the browser's requests, of which the page makes each once; what the browser
 * sends again by itself (D477) no page sees, and it is counted at a proxy that cuts the connection (`cut-proxy.ts`).
 */
import { createHash } from "node:crypto";
import { mkdtempSync, rmSync, unlinkSync, utimesSync, writeFileSync } from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";

import type { APIRequestContext, BrowserContext, Page } from "@playwright/test";

import { CutProxy } from "./cut-proxy";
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

  test("a file changed, or removed, after it was chosen: the browser fails the request, nothing of it is imported and the page sends nothing again", async ({ page, origin, watcher, request }) => {
    const dataset = "changed_file";
    const { upload, made } = routes(dataset);
    const scratch = mkdtempSync(path.join(os.tmpdir(), "aibi-e2e-file-"));
    const kept = path.join(scratch, "trees.csv");
    try {
      watcher.expect(`${origin}${upload}?extension=csv`, "failed");
      expectOperator(watcher, origin, [], [`${upload}?extension=csv`, made]);
      await page.goto(`${origin}/curate`);
      await unlock(page, curatorToken());
      await unlocked(page);
      const sent = posts(page);
      const spoils: readonly (readonly [() => void, string])[] = [
        [
          () => {
            writeFileSync(kept, "id,label\n1,the file that was SHOWN\n");
          },
          "unknown ",
        ],
        [
          () => {
            writeFileSync(kept, "id,label\n1,another file under the same name\n");
          },
          "unknown ",
        ],
        // The browser says of a file that is gone that it has no bytes: it is not even sent.
        [
          () => {
            unlinkSync(kept);
          },
          "unsent empty",
        ],
      ];
      for (const [spoil, told] of spoils) {
        writeFileSync(kept, "id,label\n1,the file that was shown\n");
        // Written a minute ago: a change is told by the time of the last one.
        const before = new Date(Date.now() - 60_000);
        utimesSync(kept, before, before);
        await choose(page, kept);
        spoil();
        const outcome = await run(page, "import", { dataset });
        expect(`${outcome.kind} ${outcome.why}`).toBe(told);
      }
      expect(sent.filter((url) => url.endsWith("/import"))).toEqual([]);
      expect(sent.length).toBeLessThanOrEqual(2);
      expect(await labels(request, origin, dataset)).toBe(null);
      // Unspoilt, the same choice is imported.
      writeFileSync(kept, "id,label\n1,the file that was shown\n");
      await choose(page, kept);
      expect(await run(page, "import", { dataset })).toMatchObject({ kind: "done" });
    } finally {
      rmSync(scratch, { recursive: true, force: true });
    }
    watcher.clean();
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
