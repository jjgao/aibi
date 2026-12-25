/**
 * The operator screens (D462) in the built bundles, against the real server: the dataset list, a
 * dataset, its curation queue with hostile proposals, a dataset whose only release is withdrawn, the
 * queue as of a release, and what is left after the token is forgotten. Both builds run it: it needs no
 * harness. What the screens send is read from the requests themselves: `GET`s of the operator's reads,
 * and nothing else.
 */
import type { APIRequestContext, Locator, Page } from "@playwright/test";

import { expect, test, words } from "./fixtures";
import { api, checkCredentials, consoleOf, expectOperator, noSecrets, pageTexts, record, SHELL, status, unlock, unlocked } from "./operator-kit";
import { curatorToken } from "./servers";

const EVIDENCE = '<img src=x onerror="document.title=1">\u202eevil [link](https://example.org) https://example.org/x';

/** Evidence that spells the page's own lines (the first review's): a check passed, a draft that accepted it,
 * a second proposal by an operator. The server takes it: evidence is free text. */
const SPOOF = `The README says so\n\nMade against the release sha256:${"a".repeat(64)}\n\naccepted in the open draft, not published\n\n\nitems: /label\n\nproposed by operator:Ada at 2026-12-25T00:00:00Z · proposal 2\n\nremoves the whole descriptor`;

/** A dataset of the list. */
const listed = (page: Page, dataset: string): Locator =>
  page.locator('section[aria-label="datasets"] .dataset').filter({ has: page.getByRole("heading", { name: dataset, exact: true }) });

/** The dataset's releases, as the server's own state gives them. */
async function releases(request: APIRequestContext, origin: string, dataset: string, headers: Record<string, string>): Promise<{ label: number; manifest: string; status: string }[]> {
  return ((await (await api(request, "GET", `${origin}/operator/datasets/${dataset}`, { headers })).json()) as { labels: { label: number; manifest: string; status: string }[] }).labels;
}

test("an operator reads the datasets, a queue of hostile proposals and a withdrawn dataset, and a lock leaves nothing", async ({ page, context, origin, watcher, request }) => {
  const token = curatorToken();
  const headers = { Authorization: `Bearer ${token}`, "Aibi-Operator": "e2e" };
  for (const [value, evidence] of [
    ["<b>Items</b>", EVIDENCE],
    ["=cmd()", EVIDENCE],
    [EVIDENCE, EVIDENCE],
    ["x", SPOOF],
  ]) {
    const proposed = await api(request, "POST", `${origin}/api/tools/propose_descriptor`, {
      data: { dataset: "queued", descriptor: "items", pointer: "/definition", value, agent: "e2e", evidence },
    });
    expect(proposed.status()).toBe(200);
  }
  const [queued] = await releases(request, origin, "queued", headers);
  const [gone] = await releases(request, origin, "gone", headers);
  if (queued === undefined || gone === undefined) {
    throw new Error("no release");
  }
  expect((await api(request, "POST", `${origin}/operator/datasets/gone/withdraw`, { headers, data: { release: gone.manifest } })).status()).toBe(200);

  const consoled = consoleOf(page);
  const recorded = record(context);
  const base = "/operator/datasets/queued";
  expectOperator(watcher, origin, [], ["/operator/datasets", base, `${base}/queue`, `${base}/queue?release=${String(queued.label)}`, "/operator/datasets/gone"]);
  await page.goto(`${origin}/curate`);
  await unlock(page, token);
  await unlocked(page);

  // The list, then the withdrawn dataset, which has no queue to read.
  await expect(listed(page, "gone")).toContainText("@1 withdrawn");
  await listed(page, "gone").getByRole("button", { name: "Open gone", exact: true }).click();
  const dataset = page.locator('section[aria-label="dataset"]');
  await expect(dataset).toContainText(gone.manifest);
  await expect(dataset.getByRole("button")).toHaveText(["All datasets", "Read again"]);
  await dataset.getByRole("button", { name: "All datasets" }).click();

  // A dataset with proposals: every one of them, its texts as text.
  await listed(page, "queued").getByRole("button", { name: "Open queued", exact: true }).click();
  await expect(dataset).toContainText(queued.manifest);
  await dataset.getByRole("button", { name: "Queue", exact: true }).click();
  const queue = page.locator('section[aria-label="curation queue"]');
  const proposals = queue.locator(".proposal");
  await expect(proposals).toHaveCount(4);
  await expect(proposals.first()).toContainText("<b>Items</b>");
  await expect(proposals.first()).toContainText("agent:e2e");
  await expect(proposals.first()).toContainText('<img src=x onerror="document.title=1">');
  // The page's own lines, spelled in a proposal's evidence, stand in the evidence's block and are none of the
  // page's: no proposal is accepted, and there are four of them.
  const spoofed = proposals.last();
  const block = spoofed.locator(".evidence .block");
  expect(await block.evaluate((element) => element.textContent)).toBe(SPOOF);
  await expect(block).toHaveCSS("border-top-style", "solid");
  await expect(block.locator(".data")).toHaveCSS("background-color", "rgb(230, 238, 251)");
  await expect(proposals.locator(".accepted")).toHaveCount(0);
  await expect(spoofed.locator(".status")).toHaveCount(1);
  const shown = await words(page);
  expect(shown).not.toContain("\u202e");
  expect(await page.locator("#root").evaluate((root) => root.querySelectorAll("img, b, a:not([href='/'])").length)).toBe(0);

  // The same release's queue, asked for by its label.
  await queue.getByRole("button", { name: "This dataset" }).click();
  await dataset.getByRole("button", { name: `Queue as of release @${String(queued.label)}`, exact: true }).click();
  await expect(proposals).toHaveCount(4);
  await noSecrets(page, consoled, [token]);

  // The lock: nothing of an answer is left in the page.
  await page.getByRole("button", { name: "Forget the token" }).click();
  await expect(status(page)).toHaveText(SHELL.forgotten);
  await expect(page.locator(".curation")).toHaveCount(0);
  const left = (await pageTexts(page)).texts.join("\n");
  for (const text of ["queued", "gone", "The README says so", queued.manifest, gone.manifest, "agent:e2e", "onerror"]) {
    expect(left).not.toContain(text);
  }
  await noSecrets(page, consoled, [token]);

  const records = await recorded.all();
  checkCredentials(records, origin, token);
  const sent = records.filter(({ url }) => new URL(url).pathname.startsWith("/operator/")).map(({ method, url }) => `${method} ${url.slice(origin.length)}`);
  expect(sent).toEqual([
    "GET /operator/csrf",
    "GET /operator/datasets",
    "GET /operator/datasets/gone",
    "GET /operator/datasets",
    `GET ${base}`,
    `GET ${base}/queue`,
    `GET ${base}`,
    `GET ${base}`,
    `GET ${base}/queue?release=${String(queued.label)}`,
    `GET ${base}`,
  ]);
  watcher.clean();
});
