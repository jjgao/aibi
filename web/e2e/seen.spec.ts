/**
 * What the operator's screens show is what their DOM holds (D462, D435's `seen`): the list, an open dataset
 * and a full queue, each with every optional part an answer may have, texts with escapes and texts that are
 * cut, in both builds. The answers are made from the generated table (`marks.ts`); the documents, their
 * policy and their styles are the real server's.
 *
 * The controls are rules put into the page's stylesheets, each of which hides, covers, clips, shrinks or moves
 * away a word of the page's or of the data's, or takes a mark of the visible form away: the check fails on each
 * alone, by the layer it is said to (the rule as it is declared, the page as it is laid out) or by both.
 */
import type { Locator, Page } from "@playwright/test";

import { expect, test } from "./fixtures";
import { type Hostile, hostile, marks, ruled } from "./marks";
import { expectOperator, injected, listings, PATHS, SCREENED } from "./operator-kit";
import { type Entry, seenLayers, seenProblems, taken, takenAway } from "./seen";

/** Rules whose every declaration is one that any selector may have, and which change the visible form's own
 * marks: held by the page as it is laid out alone (`FORMS`). */
const MARKING: readonly string[] = [".cut { color: #555; }", ".cut { margin-left: 0.5em; }"];

/** Rules that leave every size, colour and place that the check measures as it was, and cover, clip or shrink a
 * text all the same: held by the declaration alone (`SCOPED`). The first five and the filled image passed before
 * act-b1's code round 1. */
const COVERING: readonly string[] = [
  ".data { outline: 3em solid black; outline-offset: -3em; }",
  ".data { border-image: linear-gradient(black, black) 1 fill; border-image-outset: 2em; }",
  ".data { border-top: 3em solid #ccc; }",
  ".data { padding: 1em 0; }",
  ".data { border-radius: 3em; }",
  ".data { font-size-adjust: 0.01; }",
  ".meta { font-weight: bold !important; }",
  ".meta { --x: 40em; border-top: var(--x) solid; }",
  ".data { font-weight: bold; }",
  ".data, .curation p { border-bottom: 1px solid #767676; }",
  ".block { max-height: 20em; overflow: auto; }",
  ".curation p, .scrolls .json-list { min-width: 12em; }",
  ".scrolls .json-list, .curation p { min-width: 12em; }",
  "@media all { .meta { color: #555; } }",
  "@media all { .data, .lines > span { border: 1px solid currentColor; } }",
  "@media (forced-colors: active) { .meta { color: #555; } }",
  "@media (forced-colors: active) { .data { color: #555; } }",
  "@font-face { font-family: serif; src: local('x'); }",
  "@layer x { .meta { color: #555; } }",
  ".curation { .meta { color: #555; } }",
];

const ENTRY: Entry = "operator";

/** A text with escapes in it, past the cut, which wraps and holds a line feed. */
const LONG = `a\u202eb \u200b\n${"and nobody declared this ".repeat(100)}`;

/** Rules that hide, shrink, lay over or move away what the page or the data says. */
const HIDING: readonly string[] = [
  ".as-of, .truncated, .accepted, .told, .rest { display: none; }",
  ".escape { color: #e6eefb; }",
  ".cut { color: #e6eefb; }",
  ".cut { font-size: 0; }",
  ".token { border-bottom: none; }",
  ".block { margin: -1.5em 0; }",
  ".block { display: inline; }",
  ".block { margin: 0; }",
  ".block { margin: 2em; }",
  ".data { margin: 0 1em; }",
  ".escape { border-style: solid; }",
  ".data { font-size: 1px; }",
  ".data { font-size: 0.9em; }",
  ".data { margin-left: -100em; }",
  ".data { color: transparent; }",
  ".data { color: #ddd; }",
  ".data { display: block; }",
  ".escape { font-size: 0.1em; }",
  ".curation p { margin-top: -2em; }",
  ".curation .status { color: white; }",
  ".curation .status, .curation .title { font-size: 1px; }",
];

type Layer = "declared" | "laid";

/** The layers, of those said to fail on a rule, that it gets past. */
async function missedBy(page: Page, screen: Locator, rule: string, layers: readonly Layer[]): Promise<string[]> {
  const added = await ruled(page, [rule]);
  const found = await seenLayers(screen, ENTRY);
  await added.removed();
  return layers.filter((layer) => found[layer].length === 0).map((layer) => `${layer}: ${rule}`);
}

for (const read of SCREENED) {
  test(`the screen of ${read} shows every word its DOM holds, at its size, in its colour and in its place`, async ({ page, context, origin, watcher }) => {
    expectOperator(watcher, origin, [], Object.values(PATHS));
    listings(watcher, context);
    await injected(page, origin, read, hostile(read, LONG));
    // The whole page, with the line that says what became of the reads.
    const screen = page.locator("main");
    for (const part of [".data", ".cut", ".escape", ".block", ".told", ...(read === "queue" ? [".truncated", ".accepted", ".rest", ".stale", ".token"] : [])]) {
      expect(await screen.locator(part).count(), part).toBeGreaterThan(0);
    }
    expect(await seenProblems(screen, ENTRY)).toEqual([]);
    const missed: string[] = [];
    for (const rule of HIDING) {
      // A rule of the queue's parts alone hides nothing of the other screens; a list of descriptors holds no status.
      if ((read !== "queue" && rule.startsWith(".token")) || (read === "session_descriptors" && rule.startsWith(".curation .status"))) {
        continue;
      }
      missed.push(...(await missedBy(page, screen, rule, ["declared", "laid"])));
    }
    for (const rule of MARKING) {
      missed.push(...(await missedBy(page, screen, rule, ["laid"])));
    }
    for (const rule of COVERING) {
      missed.push(...(await missedBy(page, screen, rule, ["declared"])));
    }
    expect(missed).toEqual([]);
    expect(await seenProblems(screen, ENTRY)).toEqual([]);
    // What stands in no stylesheet of the document's: an element's own style, and a sheet that a script adopts.
    await screen.evaluate((root) => {
      root.querySelector("p")?.style.setProperty("min-width", "12em");
    });
    expect((await seenLayers(screen, ENTRY)).declared).toEqual([expect.stringMatching(/^P\..* has a style of its own: min-width: 12em;$/u)]);
    await screen.evaluate((root) => {
      root.querySelector("[style]")?.removeAttribute("style");
      const sheet = new CSSStyleSheet();
      sheet.insertRule(".data { min-width: 12em; }");
      document.adoptedStyleSheets = [sheet];
    });
    expect((await seenLayers(screen, ENTRY)).declared).toEqual([".data declares min-width: 12em"]);
    watcher.clean();
  });
}

/** Rules that hide what a rejection would do, or what became of it. */
const HIDING_WRITES: Readonly<Record<"asking" | "fate", readonly string[]>> = {
  asking: [
    ".asking .item { display: none; }",
    ".asking .title { font-size: 1px; }",
    ".asking h3 { color: white; }",
    ".size { display: none; }",
    ".scrolls { display: none; }",
    ".scrolls .escape { color: #e6eefb; }",
  ],
  fate: [".fate { display: none; }", ".fate p { margin-top: -2em; }", ".fate h2 { color: white; }", ".behind { font-size: 1px; }"],
};

/** Those that cover, clip or move what is not measured (`COVERING`). */
const COVERING_WRITES: Readonly<Record<"asking" | "fate", readonly string[]>> = {
  asking: [
    ".asking .item { outline: 40em solid black; outline-offset: -40em; }",
    ".asking section { max-height: 20em; }",
    ".asking .item { max-height: 20em; }",
    ".asking { max-height: 20em; overflow: auto; }",
    ".asking .item { border-top: 40em solid #ccc; }",
    ".asking .item { margin-top: 400em; }",
    ".scrolls { overflow: hidden; }",
    ".scrolls { max-height: 1em; }",
    ".scrolls { border-radius: 20em; }",
    ".scrolls:focus-visible { outline-offset: -20em; }",
    ".scrolls .json-list { min-width: 400em; }",
    ".lines { display: inline; }",
    ".lines > span { background-color: black; }",
  ],
  fate: [".fate { outline: 40em solid black; }", ".fate { max-height: 20em; overflow: auto; }"],
};

/** Hold a confirmation, or what became of a write, to what its DOM holds, by every rule that would hide a part. */
async function held(page: Page, which: keyof typeof HIDING_WRITES, parts: readonly string[]): Promise<void> {
  const screen = page.locator("main");
  for (const part of parts) {
    // Waits: an accept's confirmation stands only once the server has answered what it would change.
    await expect(screen.locator(part), part).not.toHaveCount(0);
  }
  expect(await seenProblems(screen, ENTRY)).toEqual([]);
  const missed: string[] = [];
  for (const rule of HIDING_WRITES[which]) {
    missed.push(...(await missedBy(page, screen, rule, ["declared", "laid"])));
  }
  for (const rule of COVERING_WRITES[which]) {
    missed.push(...(await missedBy(page, screen, rule, ["declared"])));
  }
  expect(missed).toEqual([]);
}

/** A refusal with a hostile text in it. */
const REFUSED = { status: 409, contentType: "application/json", body: JSON.stringify({ refusals: [{ code: "CONFLICT", path: null, message: [{ text: "Not this one: " }, { data: LONG }], alternatives: [] }] }) };

test("the confirmation of a rejection, and what became of it, show every word their DOM holds (D464)", async ({ page, origin, watcher }) => {
  const reject = `${PATHS.queue.replace(/queue$/u, "proposals")}/1/reject`;
  expectOperator(watcher, origin, [[reject, 409]], [...Object.values(PATHS), reject]);
  const made = hostile("queue", LONG);
  // Of the dataset it was asked of, or nothing of it is sent back; every other text is hostile.
  const body = JSON.stringify({ ...(JSON.parse(made.body) as Readonly<Record<string, unknown>>), dataset: "queued", release: `[0] ${LONG}` });
  await injected(page, origin, "queue", { ...made, body });
  await page.route(`${origin}${reject}`, (route) => route.fulfill(REFUSED));
  await page.getByRole("button", { name: "Reject proposal 1…", exact: true }).click();
  await held(page, "asking", [".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
  await page.getByRole("button", { name: "Reject this proposal", exact: true }).click();
  await expect(page.locator(".fate").getByRole("button")).toHaveCount(2);
  await held(page, "fate", [".fate .data", ".behind"]);
  watcher.clean();
});

test("the confirmations of a take-over and of a discard, and what became of them, show every word their DOM holds (D465)", async ({ page, context, origin, watcher }) => {
  const session = `${PATHS.dataset_state}/session`;
  expectOperator(watcher, origin, [[`${session}/discard`, 409]], [...Object.values(PATHS), `${session}/take-over`]);
  listings(watcher, context);
  const digest = `sha256:${"0".repeat(64)}`;
  const shown = { session: 1, base: digest, draft: digest };
  const parsed = (made: Hostile): Readonly<Record<string, unknown>> => JSON.parse(made.body) as Readonly<Record<string, unknown>>;
  // What a write sends back, and the word a change is offered for, are in their forms; every other text is hostile.
  const state = JSON.stringify({ ...parsed(hostile("dataset_state", LONG)), dataset: "queued", session: { ...shown, opened_by: `[0] ${LONG}` } });
  await injected(page, origin, "dataset_state", { body: state, places: [] });
  await page.route(`${origin}${session}/take-over`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ dataset: "queued", ...shown, handle: `ses_${"A".repeat(43)}` }) }));
  await page.route(`${origin}${session}/discard`, (route) => route.fulfill(REFUSED));
  // One long text among short ones: all of them long would be more than one confirmation shows.
  const listing = parsed(hostile("session_changes", LONG.slice(0, 40))) as { readonly changes: readonly Readonly<Record<string, unknown>>[] };
  await page.route(/\/session\/changes\?draft=/u, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...listing, ...shown, dataset: "queued", state: digest, next: undefined, total: listing.changes.length, changes: listing.changes.map((change) => ({ ...change, happened: "changed", too_large: undefined, after: { value: LONG } })) }) }),
  );
  await page.getByRole("button", { name: "Take over the session of the dataset queued…", exact: true }).click();
  await held(page, "asking", [".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
  await page.getByRole("button", { name: "Take over this session", exact: true }).click();
  await expect(page.locator(".fate").getByRole("button")).toHaveCount(2);
  expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
  await page.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
  await expect(page.locator(".held")).toBeVisible();
  // The way to the command line is among what is shown: which session is open, the take-over, the change.
  expect(await page.locator(".command").count()).toBe(3);
  expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
  await page.getByRole("button", { name: "What the draft changes", exact: true }).click();
  await page.getByRole("button", { name: "Discard the session and its draft of the dataset queued…", exact: true }).click();
  await held(page, "asking", [".asking .one", ".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
  await page.getByRole("button", { name: "Discard this session and its draft", exact: true }).click();
  await expect(page.locator(".fate", { hasText: "refused this discard" }).getByRole("button")).toHaveCount(2);
  await held(page, "fate", [".fate .data", ".behind"]);
  watcher.clean();
});

test("the confirmation of a publish, and what it made, show every word their DOM holds (D479)", async ({ page, context, origin, watcher }) => {
  const session = `${PATHS.dataset_state}/session`;
  expectOperator(watcher, origin, [], [...Object.values(PATHS), `${session}/take-over`, `${session}/publish`]);
  listings(watcher, context);
  const [base, draft] = ["0", "1"].map((digit) => `sha256:${digit.repeat(64)}`);
  const shown = { session: 1, base, draft };
  const parsed = (made: Hostile): Readonly<Record<string, unknown>> => JSON.parse(made.body) as Readonly<Record<string, unknown>>;
  const state = JSON.stringify({ ...parsed(hostile("dataset_state", LONG)), dataset: "queued", session: { ...shown, opened_by: `[0] ${LONG}` } });
  await injected(page, origin, "dataset_state", { body: state, places: [] });
  await page.route(`${origin}${session}/take-over`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ dataset: "queued", ...shown, handle: `ses_${"A".repeat(43)}` }) }));
  // Each of the release and of the packs, as long as it comes: a proposal left out with a name, a pointer and codes, and a proposer that failed.
  const skipped = [{ pack: LONG, descriptor: LONG, pointer: LONG, codes: [LONG, "LIMIT_EXCEEDED"] }, { pack: LONG, codes: [] }];
  const proposers = { release: base, proposals: Array.from({ length: 30 }, (_, index) => 1_000_000 + index), proposals_truncated: 4, skipped, truncated: 5 };
  await page.route(`${origin}${session}/publish`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ dataset: "queued", session: 1, label: 1_000_000, manifest: draft, proposers }) }));
  const listing = parsed(hostile("session_changes", LONG.slice(0, 40))) as { readonly changes: readonly Readonly<Record<string, unknown>>[] };
  await page.route(/\/session\/changes\?draft=/u, (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...listing, ...shown, dataset: "queued", state: base, withdrawn: false, next: undefined, total: listing.changes.length, changes: listing.changes.map((change) => ({ ...change, happened: "changed", too_large: undefined, after: { value: LONG } })) }) }),
  );
  await page.getByRole("button", { name: "Take over the session of the dataset queued…", exact: true }).click();
  await page.getByRole("button", { name: "Take over this session", exact: true }).click();
  await page.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
  await page.getByRole("button", { name: "What the draft changes", exact: true }).click();
  await page.getByRole("button", { name: "Publish the draft of the dataset queued…", exact: true }).click();
  await expect(page.getByRole("region", { name: "What is hidden, before and after" }).locator(".item").first()).toBeVisible();
  await held(page, "asking", [".asking .one", ".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
  await page.getByRole("button", { name: "Publish this draft as a release", exact: true }).click();
  const made = page.locator(".fate", { hasText: "was published as a release" });
  await expect(made.locator(".entry")).toHaveCount(2);
  await expect(made.locator(".rest")).toHaveCount(2);
  for (const width of [1280, 320]) {
    await page.setViewportSize({ width, height: 800 });
    await held(page, "fate", [".fate .data", ".fate .entry", ".fate .rest", ".behind"]);
  }
  watcher.clean();
});

test("the confirmations of an opening and of an accept, and what became of them, show every word their DOM holds (D467)", async ({ page, context, origin, watcher }) => {
  const session = `${PATHS.dataset_state}/session`;
  expectOperator(watcher, origin, [[`${session}/change`, 409]], [...Object.values(PATHS), `${session}/open`]);
  context.on("request", (sent) => {
    if (sent.url().includes("/session/proposals/")) {
      watcher.expect(sent.url(), "failed");
    }
  });
  const digest = `sha256:${"0".repeat(64)}`;
  const shown = { session: 1, base: digest, draft: digest };
  const parsed = (made: Hostile): Readonly<Record<string, unknown>> => JSON.parse(made.body) as Readonly<Record<string, unknown>>;
  const state = parsed(hostile("dataset_state", LONG));
  const labels = [{ label: 1, manifest: digest, status: "published" }];
  await injected(page, origin, "dataset_state", { body: JSON.stringify({ ...state, dataset: "queued", labels: [{ label: 2, manifest: `[0] ${LONG}`, status: "withdrawn" }, ...labels], latest: 1, session: null }), places: [] });
  await page.route(`${origin}${session}/open`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ dataset: "queued", ...shown, handle: `ses_${"A".repeat(43)}` }) }));
  await page.route(`${origin}${session}/change`, (route) => route.fulfill(REFUSED));
  const queued = parsed(hostile("queue", LONG.slice(0, 40))) as { readonly proposals: readonly Readonly<Record<string, unknown>>[] };
  const proposals = queued.proposals.map((proposal) => ({ ...proposal, accepted_in_draft: false }));
  await page.route(`${origin}${PATHS.queue}`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...queued, dataset: "queued", proposals }) }));
  // Every member that an answer can have, each text hostile but for what the accept sends back and the closed words.
  const preview = parsed(hostile("accept_preview", LONG.slice(0, 40))) as { readonly changes: readonly Readonly<Record<string, unknown>>[]; readonly proposal: object };
  await page.route(/\/session\/proposals\/1\?draft=/u, (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        ...preview,
        dataset: "queued",
        session: 1,
        draft: digest,
        state: digest,
        content: digest,
        edits_content: digest,
        // One text long enough for a box that scrolls.
        proposal: { ...preview.proposal, id: 1, accepted_in_draft: false, evidence: LONG },
        changes: preview.changes.map((change) => ({ ...change, too_large: undefined })),
        report_may_change: true,
        other_may_change: true,
        no_longer_accepted: [2],
        accepted_again: [3],
      }),
    }),
  );
  await page.getByRole("button", { name: "Open a curation session on the dataset queued…", exact: true }).click();
  await expect(page.locator(".asking .item").first()).toBeVisible();
  expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
  await page.route(`${origin}${PATHS.dataset_state}`, (route) => route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...state, dataset: "queued", labels, latest: 1, session: { ...shown, opened_by: LONG } }) }));
  await page.getByRole("button", { name: "Open the session", exact: true }).click();
  await expect(page.locator(".fate").getByRole("button")).toHaveCount(2);
  expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
  await page.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
  await expect(page.locator(".held")).toBeVisible();
  await page.getByRole("button", { name: "Queue", exact: true }).click();
  await page.getByRole("button", { name: "Accept proposal 1…", exact: true }).click();
  await held(page, "asking", [".asking .one", ".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
  await page.getByRole("button", { name: "Accept this proposal into the draft", exact: true }).click();
  await expect(page.locator(".fate", { hasText: "refused this accept" }).getByRole("button")).toHaveCount(2);
  expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
  watcher.clean();
});

test("the confirmations of a field, of its removal and of a text that is typed and of a key, the form of each, and what became of one, show every word their DOM holds (D481, D483, D489)", async ({ page, context, origin, watcher }) => {
  const session = `${PATHS.dataset_state}/session`;
  expectOperator(watcher, origin, [[`${session}/change`, 409]], [...Object.values(PATHS), `${session}/take-over`, `${session}/preview`]);
  listings(watcher, context);
  const digest = `sha256:${"0".repeat(64)}`;
  const shown = { session: 1, base: digest, draft: digest };
  const parsed = (made: Hostile): Readonly<Record<string, unknown>> => JSON.parse(made.body) as Readonly<Record<string, unknown>>;
  const answers = (body: unknown) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  const state = JSON.stringify({ ...parsed(hostile("dataset_state", LONG)), dataset: "queued", session: { ...shown, opened_by: LONG } });
  await injected(page, origin, "dataset_state", { body: state, places: [] });
  await page.route(`${origin}${session}/take-over`, (route) => route.fulfill(answers({ dataset: "queued", ...shown, handle: `ses_${"A".repeat(43)}` })));
  await page.route(`${origin}${session}/change`, (route) => route.fulfill(REFUSED));
  await page.route(/\/session\/descriptors\?draft=/u, (route) => route.fulfill(answers({ dataset: "queued", session: 1, draft: digest, total: 1, descriptors: [{ descriptor: "queued", kind: "dataset", label: LONG }] })));
  // Columns that a key is chosen from, as long as the server lets a name be (D489).
  const KEYED = ["k".repeat(64), "m".repeat(64)];
  // A field that the page offers to confirm and to remove, stated by somebody, with evidence and long texts.
  const entry = { status: "asserted", by: LONG, at: "2026-12-28T00:00:00Z", evidence: LONG };
  const stated = { value: LONG, entry };
  await page.route(/\/session\/descriptors\/queued\?draft=/u, (route) => route.fulfill(answers({ dataset: "queued", session: 1, draft: digest, descriptor: "queued", kind: "dataset", fields: [{ pointer: "/definition", held: stated }], columns: KEYED.map((name) => ({ name })) })));
  // Every member that an answer can have, each text hostile but for what the change sends back and the closed words.
  const preview = parsed(hostile("edits_preview", LONG.slice(0, 40))) as { readonly changes: readonly Readonly<Record<string, unknown>>[] };
  await page.route(`${origin}${session}/preview`, (route) => {
    const { edits } = route.request().postDataJSON() as { readonly edits: readonly unknown[] };
    // One text long enough for a box that scrolls.
    const changes = [...preview.changes, { ...preview.changes[0], before: stated }].map((change) => ({ ...change, too_large: undefined }));
    return route.fulfill(
      answers({ ...preview, dataset: "queued", session: 1, draft: digest, state: digest, edits_content: digest, edits, changes, report_may_change: true, other_may_change: true, no_longer_accepted: [2], accepted_again: [3] }),
    );
  });
  await page.getByRole("button", { name: "Take over the session of the dataset queued…", exact: true }).click();
  await page.getByRole("button", { name: "Take over this session", exact: true }).click();
  await page.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
  await page.getByRole("button", { name: "What the draft holds", exact: true }).click();
  await page.getByRole("button", { name: "Open queued", exact: true }).click();
  for (const [name, send] of [["Remove /definition…", "Remove this field from the draft"], ["Confirm /definition…", "Confirm this field in the draft"]] as const) {
    await page.getByRole("button", { name, exact: true }).click();
    await expect(page.getByRole("button", { name: send, exact: true })).toBeVisible();
    await held(page, "asking", [".asking .one", ".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
    if (name.startsWith("Remove")) {
      await page.getByRole("button", { name: "Cancel", exact: true }).click();
      await page.getByRole("button", { name: "Change the definition…", exact: true }).click();
      await page.getByRole("textbox", { name: /^The new text/u }).fill(` ${LONG}\\u200b`);
      await page.getByRole("textbox", { name: /^Your evidence for it/u }).fill(LONG);
      expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
      await page.getByRole("button", { name: "Show what this would change…", exact: true }).click();
      await expect(page.getByRole("button", { name: "Write this into the draft", exact: true })).toBeVisible();
      await held(page, "asking", [".asking .one", ".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
      await page.getByRole("button", { name: "Back to the descriptor", exact: true }).click();
      await expect(page.getByRole("button", { name: "Stay here", exact: true })).toBeVisible();
      expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
      await page.getByRole("button", { name: "Leave, and drop what I typed", exact: true }).click();
      await page.getByRole("button", { name: "Choose its key…", exact: true }).click();
      for (const name of KEYED) {
        await page.getByRole("button", { name: `Add ${name}`, exact: true }).click();
      }
      expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
      await page.getByRole("button", { name: "Show what this would change…", exact: true }).click();
      await expect(page.getByRole("button", { name: "Write this into the draft", exact: true })).toBeVisible();
      await held(page, "asking", [".asking .one", ".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
      await page.getByRole("button", { name: "Back to the descriptor", exact: true }).click();
    } else {
      await page.getByRole("button", { name: send, exact: true }).click();
    }
  }
  await expect(page.locator(".fate", { hasText: "refused this confirmation" }).getByRole("button")).toHaveCount(2);
  expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
  watcher.clean();
});

test("the confirmation of a whole coverage shows every word its DOM holds, whatever its label, its definition, its filter and its evidence are (D486)", async ({ page, context, origin, watcher }) => {
  const session = `${PATHS.dataset_state}/session`;
  expectOperator(watcher, origin, [[`${session}/change`, 409]], [...Object.values(PATHS), `${session}/take-over`, `${session}/preview`]);
  listings(watcher, context);
  const digest = `sha256:${"0".repeat(64)}`;
  const shown = { session: 1, base: digest, draft: digest };
  const answers = (body: unknown) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  const ID = "cov:queued.a";
  await injected(page, origin, "dataset_state", { body: JSON.stringify({ ...(JSON.parse(hostile("dataset_state", LONG).body) as object), dataset: "queued", session: { ...shown, opened_by: LONG } }), places: [] });
  await page.route(`${origin}${session}/take-over`, (route) => route.fulfill(answers({ dataset: "queued", ...shown, handle: `ses_${"A".repeat(43)}` })));
  await page.route(`${origin}${session}/change`, (route) => route.fulfill(REFUSED));
  await page.route(/\/session\/descriptors\?draft=/u, (route) => route.fulfill(answers({ dataset: "queued", session: 1, draft: digest, total: 1, descriptors: [{ descriptor: ID, kind: "coverage", label: LONG }] })));
  // One text long enough for a box that scrolls; all of them so are more than one confirmation shows.
  const SOME = LONG.slice(0, 60);
  const entry = { status: "asserted", by: SOME, at: "2026-12-28T00:00:00Z", evidence: SOME };
  const fields = [
    { pointer: "/label", held: { value: LONG, entry } },
    { pointer: "/definition", held: { value: SOME, entry: { ...entry, status: "proposed", inferred: { value: SOME } } } },
    { pointer: "/fields/relationship", held: { value: "rel:queued.a", entry } },
    { pointer: "/fields/record_filter", held: { value: { [SOME]: [SOME, 1, null], map: { [SOME]: SOME } }, entry } },
    { pointer: `/extensions/onco/${SOME.slice(0, 40)}`, held: { value: SOME, entry } },
  ];
  await page.route(/\/session\/descriptors\/cov/u, (route) => route.fulfill(answers({ dataset: "queued", session: 1, draft: digest, descriptor: ID, kind: "coverage", fields })));
  const preview = JSON.parse(hostile("edits_preview", LONG.slice(0, 40)).body) as object;
  await page.route(`${origin}${session}/preview`, (route) => {
    const { edits } = route.request().postDataJSON() as { readonly edits: readonly unknown[] };
    expect(edits).toEqual([{ op: "confirm", descriptor: ID }]);
    const changes = fields.map(({ pointer, held: before }) => ({ descriptor: ID, kind: "coverage", pointer, happened: "curation", before, after: { value: before.value, entry: { status: "asserted", by: SOME, at: entry.at } } }));
    return route.fulfill(answers({ ...preview, dataset: "queued", session: 1, draft: digest, state: digest, edits_content: digest, edits, changes, no_longer_accepted: [2], accepted_again: [3] }));
  });
  await page.getByRole("button", { name: "Take over the session of the dataset queued…", exact: true }).click();
  await page.getByRole("button", { name: "Take over this session", exact: true }).click();
  await page.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
  await page.getByRole("button", { name: "What the draft holds", exact: true }).click();
  await page.getByRole("button", { name: `Open ${ID}`, exact: true }).click();
  await expect(page.getByRole("button", { name: "Confirm all…", exact: true })).toBeVisible();
  expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
  await page.getByRole("button", { name: "Confirm all…", exact: true }).click();
  const send = page.getByRole("button", { name: "Confirm the whole descriptor in the draft", exact: true });
  await expect(send).toBeVisible();
  await held(page, "asking", [".asking .one", ".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
  await send.click();
  await expect(page.locator(".fate", { hasText: "refused this confirmation" }).getByRole("button")).toHaveCount(2);
  expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
  watcher.clean();
});

test("what names a relationship, and the confirmation of its removal and what became of it, show every word their DOM holds, whatever the labels, the definition, the evidence and the values are (D487)", async ({ page, context, origin, watcher }) => {
  const session = `${PATHS.dataset_state}/session`;
  expectOperator(watcher, origin, [[`${session}/change`, 409]], [...Object.values(PATHS), `${session}/take-over`, `${session}/preview`]);
  listings(watcher, context);
  const digest = `sha256:${"0".repeat(64)}`;
  const shown = { session: 1, base: digest, draft: digest };
  const answers = (body: unknown) => ({ status: 200, contentType: "application/json", body: JSON.stringify(body) });
  const [ID, FREE] = ["rel:queued.a", "rel:queued.b"];
  await injected(page, origin, "dataset_state", { body: JSON.stringify({ ...(JSON.parse(hostile("dataset_state", LONG).body) as object), dataset: "queued", session: { ...shown, opened_by: LONG } }), places: [] });
  await page.route(`${origin}${session}/take-over`, (route) => route.fulfill(answers({ dataset: "queued", ...shown, handle: `ses_${"A".repeat(43)}` })));
  await page.route(`${origin}${session}/change`, (route) => route.fulfill(REFUSED));
  await page.route(/\/session\/descriptors\?draft=/u, (route) => route.fulfill(answers({ dataset: "queued", session: 1, draft: digest, total: 2, descriptors: [ID, FREE].map((descriptor) => ({ descriptor, kind: "relationship", label: LONG })) })));
  const SOME = LONG.slice(0, 60);
  const entry = { status: "asserted", by: SOME, at: "2026-12-28T00:00:00Z", evidence: SOME };
  const fields = [
    { pointer: "/label", held: { value: LONG, entry } },
    { pointer: "/definition", held: { value: SOME, entry: { ...entry, status: "proposed", inferred: { value: SOME } } } },
    { pointer: "/fields/child_columns", held: { value: [SOME, SOME], entry } },
  ];
  // The one that others name: a table among them, and more than are listed.
  const names = { descriptors: ["coverage", "table", "endpoint"].map((kind, at) => ({ descriptor: `cov:queued.n${String(at)}`, kind, label: at === 2 ? LONG : `[${String(at)}] a${"\nand nobody declared this".repeat(7)}` })), more: true };
  await page.route(/\/session\/descriptors\/rel/u, (route) => {
    const free = decodeURIComponent(route.request().url()).includes(FREE);
    return route.fulfill(answers({ dataset: "queued", session: 1, draft: digest, descriptor: free ? FREE : ID, kind: "relationship", fields, named_by: free ? { descriptors: [], more: false } : names }));
  });
  const preview = JSON.parse(hostile("edits_preview", LONG.slice(0, 40)).body) as object;
  await page.route(`${origin}${session}/preview`, (route) => {
    const { edits } = route.request().postDataJSON() as { readonly edits: readonly unknown[] };
    expect(edits).toEqual([{ op: "remove_descriptor", descriptor: FREE }]);
    const changes = fields.map(({ pointer, held: before }) => ({ descriptor: FREE, kind: "relationship", pointer, happened: "curation", before }));
    return route.fulfill(answers({ ...preview, dataset: "queued", session: 1, draft: digest, state: digest, edits_content: digest, edits, changes, no_longer_accepted: [2], accepted_again: [3] }));
  });
  await page.getByRole("button", { name: "Take over the session of the dataset queued…", exact: true }).click();
  await page.getByRole("button", { name: "Take over this session", exact: true }).click();
  await page.locator(".fate").getByRole("button", { name: "Read the dataset again" }).click();
  await page.getByRole("button", { name: "What the draft holds", exact: true }).click();
  await page.getByRole("button", { name: `Open ${ID}`, exact: true }).click();
  const naming = page.getByRole("region", { name: "what names it" });
  await expect(naming.getByRole("button")).toHaveCount(3);
  // A label is told from the page's words on every line, as `marks.spec.ts` holds of what a page with no session shows. (The
  // third label has characters that are shown by name, which `marks` does not read.)
  for (const at of [0, 1]) {
    expect(await marks(naming.locator("p").nth(at + 1))).toEqual([{ place: at, data: true, block: true, problems: [] }]);
  }
  await expect(page.getByRole("button", { name: /^Remove this/u })).toHaveCount(0);
  expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
  await page.getByRole("button", { name: "Back to what the draft holds", exact: true }).click();
  await page.getByRole("button", { name: `Open ${FREE}`, exact: true }).click();
  await page.getByRole("button", { name: "Remove this relationship…", exact: true }).click();
  const send = page.getByRole("button", { name: "Remove the whole descriptor from the draft", exact: true });
  await expect(send).toBeVisible();
  await held(page, "asking", [".asking .one", ".asking .item", ".asking .title", ".scrolls .escape", ".size"]);
  await send.click();
  await expect(page.locator(".fate", { hasText: "refused this removal" }).getByRole("button")).toHaveCount(2);
  expect(await seenProblems(page.locator("main"), ENTRY)).toEqual([]);
  watcher.clean();
});

/** The page asked to reject the first proposal of a queue of texts that are not hostile, but for what is given. */
async function asked(page: Page, origin: string, over: Readonly<Record<string, unknown>>): Promise<Locator> {
  const made = hostile("queue", "x");
  const answer = JSON.parse(made.body) as { proposals: Record<string, unknown>[] };
  const body = JSON.stringify({ ...answer, dataset: "queued", release: "[0] ", proposals: answer.proposals.map((proposal) => ({ ...proposal, remove: false, value: "v", ...over })) });
  await injected(page, origin, "queue", { ...made, body });
  await page.getByRole("button", { name: "Reject proposal 1…", exact: true }).click();
  return page.locator("main");
}

test("two runs of blanks of other lengths never look alike, past the edge of the page too (D467)", async ({ page, origin, watcher }) => {
  // Thirty-two readings of a queue, each of which unlocks the page.
  test.setTimeout(120_000);
  expectOperator(watcher, origin, [], Object.values(PATHS));
  const runs = [" ".repeat(2), " ".repeat(3), " ".repeat(80), " ".repeat(120), " ".repeat(300), " ".repeat(600), "\t".repeat(200), "\t".repeat(300)];
  const alike = async (put: (run: string) => string): Promise<string[]> => {
    const found: string[] = [];
    for (const width of [1280, 320]) {
      await page.setViewportSize({ width, height: 800 });
      const seen = new Map<string, number>();
      for (const [at, run] of runs.entries()) {
        const screen = await asked(page, origin, { value: put(run), evidence: "short" });
        // The confirmation, not the text's own box, which goes on past the edge where nothing is seen.
        const picture = (await screen.locator(".asking").screenshot()).toString("base64");
        const other = seen.get(picture);
        if (other !== undefined) {
          found.push(`${String(width)}: ${String(other)} and ${String(at)}`);
        }
        seen.set(picture, at);
        await page.unrouteAll();
      }
    }
    return found;
  };
  // Inside a text, and at its end, where nothing drawn stands after the run.
  expect(await alike((run) => `NA${run}x`)).toEqual([]);
  expect(await alike((run) => `NA${run}`)).toEqual([]);
  watcher.clean();
});

test("a declaration that is held both ways and is taken out fails, each alone: the operator's sheets (D464)", async ({ page, origin, watcher }) => {
  expectOperator(watcher, origin, [], Object.values(PATHS));
  await injected(page, origin, "datasets", hostile("datasets", "x"));
  const screen = page.locator("main");
  const { tried, missed } = await takenAway(page, screen, ENTRY);
  expect([missed, tried > 150]).toEqual([[], true]);
  expect(await seenProblems(screen, ENTRY)).toEqual([]);
  watcher.clean();
});

test("a long value whose box does not scroll is printed over what follows it, and the page as it is laid out says so by itself (D464)", async ({ page, origin, watcher }) => {
  expectOperator(watcher, origin, [], Object.values(PATHS));
  const screen = await asked(page, origin, { value: "word ".repeat(3000), evidence: "short" });
  expect(await seenProblems(screen, ENTRY)).toEqual([]);
  for (const names of [["overflow-x", "overflow-y"], ["overflow-y"], ["overflow-x"]]) {
    const out = [];
    for (const name of names) {
      out.push(await taken(page, "scoped", ".scrolls", name));
    }
    const { laid } = await seenLayers(screen, ENTRY);
    for (const { back } of out.reverse()) {
      await back();
    }
    expect(laid.some((problem) => problem.startsWith("DIV.scrolls does not scroll: ")), names.join()).toBe(names.length === 2);
    // By the places of the texts alone.
    expect(laid.includes("DIV.scrolls: a text stands outside it"), names.join()).toBe(names.length === 2);
  }
  expect(await seenProblems(screen, ENTRY)).toEqual([]);
  // The same of any block that holds a text and is made lower than it.
  const lower = await ruled(page, [".asking section { max-height: 3em; }"]);
  expect((await seenLayers(screen, ENTRY)).laid).toContainEqual(expect.stringMatching(/^SECTION\.: a text stands outside it$/u));
  await lower.removed();
  watcher.clean();
});

/** Texts of more lines than a block of them holds. */
const LINES: Readonly<Record<string, string>> = {
  "with empty lines": Array.from({ length: 1001 }, (_, index) => (index % 3 === 0 ? "" : `line ${String(index)}`)).join("\n"),
  "that ends with a line feed": "line\n".repeat(600),
  "right to left": "\u05d0\u05d1 abc!\n".repeat(600),
  "right to left, then left to right, with spaces and escapes": `\u05d0 \u202e\n${"abc!   \r\n".repeat(600)}`,
};

/** Rules that part the blocks of a text's lines, or move it, by a declaration that any other element may have:
 * held by the forms alone (`FORMS` in `seen.ts`). A gap between two blocks would read as an empty line. */
const PARTING: readonly string[] = [".curation .lines { margin-top: 1em; }", ".curation .data:has(> .lines) { margin-left: 0.5em; }", ".curation .lines > span { margin-left: 0.5em; }"];

test("blocks of lines that are parted, or moved, fail by the form each part has (D464)", async ({ page, origin, watcher }) => {
  expectOperator(watcher, origin, [], Object.values(PATHS));
  const screen = await asked(page, origin, { value: "line\n".repeat(600) });
  expect(await seenProblems(screen, ENTRY)).toEqual([]);
  for (const rule of PARTING) {
    const added = await ruled(page, [rule]);
    const { laid, declared } = await seenLayers(screen, ENTRY);
    await added.removed();
    expect([laid.length > 0, declared], rule).toEqual([true, []]);
  }
  expect(await seenProblems(screen, ENTRY)).toEqual([]);
  watcher.clean();
});

for (const [name, value] of Object.entries(LINES)) {
  test(`a text of many lines, in blocks of them, is laid out and marked as in one, in forced colours too: ${name} (D464)`, async ({ page, origin, watcher }) => {
    expectOperator(watcher, origin, [], Object.values(PATHS));
    const screen = await asked(page, origin, { value });
    expect(await seenProblems(screen, ENTRY)).toEqual([]);
    const text = page.locator(".asking bdi.data").filter({ has: page.locator(".lines") });
    await expect(text).toHaveCount(1);
    for (const forcedColors of ["none", "active"] as const) {
      await page.emulateMedia({ forcedColors });
      const found = await text.evaluate((data) => {
        const block = data.parentElement;
        if (block === null) {
          throw new Error("no block");
        }
        const marked = (element: Element): string => {
          const style = getComputedStyle(element);
          const sides = ["top", "right", "bottom", "left"].map((side) => ["width", "style", "color"].map((what) => style.getPropertyValue(`border-${side}-${what}`)).join(" "));
          return [...sides, style.backgroundColor, style.whiteSpace, style.overflowWrap, style.getPropertyValue("box-decoration-break")].join("; ");
        };
        /** The block's height, and where each line of the text in it stands. */
        const laid = (): { readonly height: number; readonly lines: readonly string[] } => {
          const from = block.getBoundingClientRect();
          const walker = document.createTreeWalker(block, NodeFilter.SHOW_TEXT);
          const range = document.createRange();
          const lines: string[] = [];
          for (let node = walker.nextNode(); node !== null; node = walker.nextNode()) {
            range.selectNodeContents(node);
            lines.push(...[...range.getClientRects()].filter((one) => one.width > 0).map((one) => [one.left - from.left, one.top - from.top, one.width].map((part) => part.toFixed(1)).join(" ")));
          }
          return { height: from.height, lines };
        };
        const blocks = [...data.querySelectorAll(".lines")];
        const marks = blocks.map((one) => (getComputedStyle(one).display === "block" && one.firstElementChild !== null ? marked(one.firstElementChild) : "none"));
        const grouped = laid();
        // The same text in one block: its runs as they are, with nothing around so many lines of them.
        const one = document.createElement("bdi");
        one.className = "data";
        for (const { firstElementChild } of blocks) {
          one.append(...[...(firstElementChild?.childNodes ?? [])].map((node) => node.cloneNode(true)));
        }
        one.normalize();
        data.replaceWith(one);
        const whole = laid();
        const mark = marked(one);
        one.replaceWith(data);
        return { blocks: blocks.length, marks: [...new Set(marks)], mark, grouped, whole };
      });
      expect(found.blocks).toBeGreaterThan(1);
      expect(found.marks).toEqual([found.mark]);
      expect(found.mark.split("; ").slice(0, 4).filter((side) => side.includes("solid"))).toHaveLength(forcedColors === "active" ? 4 : 1);
      expect(found.grouped.lines).toEqual(found.whole.lines);
      // Of a text that ends with a line feed too, which is escaped here (D467), so that no line follows it.
      expect(found.whole.height - found.grouped.height).toBeCloseTo(0, 1);
      expect(found.whole.height).toBeGreaterThan(5000);
    }
    watcher.clean();
  });
}
