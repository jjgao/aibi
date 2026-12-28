/**
 * A write the browser sends more than once (D477), on the real server, through a proxy that cuts a connection
 * and counts (`cut-proxy.ts`). Held here, and nowhere else: that Chromium does send a write again by itself, so
 * that what is told is told of the last of them; that an opening which was made is then never told as refused,
 * with the operator's rate used up either; and that one whose first sending never arrived is told as made. What
 * was made is read from the server's audit trail.
 */
import type { Locator, Page } from "@playwright/test";

import { CutProxy } from "./cut-proxy";
import { expect, test } from "./fixtures";
import { checkCredentials, expectOperator, record, unlock, unlocked } from "./operator-kit";
import { curatorToken, servers } from "./servers";
import { headers, sessionsOf } from "./session-kit";

const DATASET = "accepts";
const BASE = `/operator/datasets/${DATASET}`;
const OPEN = `${BASE}/session/open`;
const NAME = "e2e attempt operator";
const MADE = `operator:${NAME} open`;

const TOLD = {
  opened: "The session is open, and this page holds it. Read the dataset again to go on with it.",
  unknown: "Nothing is known of this. Read the dataset again. A session shown there under your name may be the one: take it over to go on. One opened under another name is another operator's: this notice is no reason to take it over. If none is shown under your name, the request may still arrive and open one.",
} as const;

const { ended, trail } = sessionsOf(DATASET);
const button = (page: Page, name: string): Locator => page.getByRole("button", { name, exact: true });
const fate = (page: Page): Locator => page.getByRole("group", { name: /^Opening of a session/u });

test("an opening the browser sends twice by itself is told as unknown where the first was made, and as done where it never arrived", async ({ page, context, bundle, watcher, request }) => {
  test.setTimeout(90_000);
  const served = servers().cuts[bundle].accepts;
  const proxy = await CutProxy.to(served.port, headers());
  try {
    const { origin } = proxy;
    watcher.expect(`${origin}/favicon.ico`, 404);
    expectOperator(watcher, origin, [[OPEN, 409]], [BASE, OPEN]);
    const recorded = record(context);
    await ended(request, served.origin);
    await page.goto(`${origin}/curate`);
    await unlock(page, curatorToken(), NAME);
    await unlocked(page);
    const cases = [
      ["idle", TOLD.opened, [null, 200]],
      ["answered", TOLD.unknown, [200, 409]],
      ["drained", TOLD.unknown, [200, 409]],
    ] as const;
    let sent = 0;
    for (const [how, told, answers] of cases) {
      await ended(request, served.origin);
      const from = trail(served).length;
      if (sent === 0) {
        await button(page, `Open ${DATASET}`).click();
      } else {
        await fate(page).getByRole("button", { name: "Read the dataset again" }).click();
        await fate(page).getByRole("button", { name: "Dismiss this notice" }).click();
      }
      await button(page, `Open a curation session on the dataset ${DATASET}…`).click();
      proxy.cut(OPEN, how);
      await button(page, "Open the session").click();
      await expect(fate(page).getByRole("status"), how).toHaveText(told);
      // One request of the page's, and two of the browser's.
      const posts = (await recorded.all()).filter(({ method }) => method === "POST");
      sent += 1;
      expect([posts.length, proxy.posts], how).toEqual([sent, answers]);
      expect(trail(served, from), how).toEqual([MADE]);
    }
    checkCredentials(await recorded.all(), origin, curatorToken());
    watcher.clean();
  } finally {
    await proxy.end();
  }
});
