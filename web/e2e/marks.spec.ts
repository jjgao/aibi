/**
 * Data never passes for the page's words on the operator screens (D462, A6), in the built bundles: a text
 * that spells the page's own lines, line feeds and all, at every position the operator's answers have a
 * text, is told from the words beside it by a mark on every line it takes and by a block of its own; with
 * the browser's colours forced too. The document, its policy, its styles and the way to each screen are the
 * real server's; the one answer a screen is about is made here, from the table, since the server would
 * refuse most of these texts. `screens.spec.ts` sends one such text through the server itself.
 *
 * A text with no line feed stands in the page's own line, where its mark is all there is: the same is held
 * for one, at every position, and on paper, where a browser prints no background.
 *
 * The control is the same check with the rule taken out of the page's stylesheet, at each position; or
 * taken from the texts of one kind of place alone.
 */
import { expect, test } from "./fixtures";
import { hostile, marks, ONE_LINE, ruled, SPOOF, without } from "./marks";
import { expectOperator, injected, listings, PATHS, SCREENED, unlock, unlocked } from "./operator-kit";
import { curatorToken } from "./servers";

/** The positions of each answer that its screen does not show: a session's two manifests, and a note's
 * statistic reference (R84); the state a listing of a draft's changes was made at, which a discard names (D465). */
const HIDDEN: Readonly<Record<string, readonly string[]>> = {
  datasets: ["datasets.datasets[].session.base", "datasets.datasets[].session.draft"],
  dataset_state: ["dataset_state.session.base", "dataset_state.session.draft"],
  queue: ["queue.notes[].reference"],
  // What a draft changes of disclosure is shown by a publish's confirmation (D479), which this page, that holds no
  // session, does not open; a discard's says none of it (D465, D468).
  // The dataset and the draft: as below (D480).
  session_changes: [
    "session_changes.dataset",
    "session_changes.disclosure.counting[]",
    "session_changes.disclosure.identifiers.off[]",
    "session_changes.disclosure.identifiers.on[]",
    "session_changes.disclosure.memberships.off[]",
    "session_changes.disclosure.memberships.on[]",
    "session_changes.disclosure.read_out.off[]",
    "session_changes.disclosure.read_out.on[]",
    "session_changes.disclosure.withheld.off[]",
    "session_changes.disclosure.withheld.on[]",
    "session_changes.draft",
    "session_changes.next.state",
    "session_changes.state",
  ],
  // What was asked for, which the answer must name to be shown at all; and where the next part starts, which the button of
  // it sends (D480).
  session_descriptors: ["session_descriptors.dataset", "session_descriptors.draft", "session_descriptors.next"],
  // What names a descriptor is listed where a removal would be offered, to a page that holds the session (D487): this one
  // holds none, and `seen.spec.ts` holds the marks of that list. So are the columns of a table, which its key is chosen from (D489).
  session_descriptor: [
    "session_descriptor.columns[].name",
    "session_descriptor.dataset",
    "session_descriptor.descriptor",
    "session_descriptor.draft",
    "session_descriptor.named_by.descriptors[].descriptor",
    "session_descriptor.named_by.descriptors[].label",
  ],
};

for (const read of SCREENED) {
  test(`a text that spells the page's lines is told from them at every position of ${read}, on every line`, async ({ page, context, origin, watcher }) => {
    expectOperator(watcher, origin, [], Object.values(PATHS));
    listings(watcher, context);
    const made = hostile(read);
    const screen = await injected(page, origin, read, made);

    const coloured = await marks(screen);
    expect(coloured.filter(({ problems }) => problems.length > 0)).toEqual([]);
    const at = (place: number): string => made.places[place] ?? "";
    const positions = new Set(coloured.map(({ place }) => at(place)));
    expect([...new Set(made.places)].filter((place) => !positions.has(place)).sort()).toEqual(HIDDEN[read]);
    // The words of a note's message are the server's, not data: its block tells them from the page's.
    expect(new Set(coloured.filter(({ data }) => !data).map(({ place }) => at(place)))).toEqual(new Set(read === "queue" ? ["queue.notes[].message{words}"] : []));
    // A text with no place to break breaks anywhere: the page is no wider for it.
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);

    await page.emulateMedia({ forcedColors: "active" });
    const forced = await marks(screen, { as: "forced" });
    expect(forced.filter(({ problems }) => problems.length > 0)).toEqual([]);
    expect(forced).toHaveLength(coloured.length);

    // The controls: without the rule, the same check fails at every position the rule is for.
    const failing = async (problem: string, inForced = false): Promise<number> => (await marks(screen, { as: inForced ? "forced" : "screen" })).filter(({ problems }) => problems.some((one) => one.includes(problem))).length;
    const data = coloured.filter((mark) => mark.data).length;
    expect(await without(page, ".data", true)).toBe(1);
    expect(await failing("no border on its lines", true)).toBe(data);
    await page.emulateMedia({ forcedColors: null });
    expect(await failing("")).toBe(0);
    expect(await without(page, ".block")).toBe(1);
    expect(await failing("a block without a border")).toBe(coloured.length);
    expect(await without(page, ".data")).toBe(1);
    expect(await failing("the page's own background")).toBe(coloured.length);
    expect(await failing("a mark that is not on every line")).toBe(data);
    // A token of a message keeps a line of its own.
    expect(await failing("no line under its lines")).toBe(data - coloured.filter((mark) => mark.data && at(mark.place) === "queue.notes[].message{data}").length);
    watcher.clean();
  });
}

/** The positions whose text stands in a block whatever it holds. */
const ALWAYS = ["session_changes.changes[].after.entry.evidence", "session_changes.changes[].before.entry.evidence", "queue.fields[].evidence", "queue.notes[].message{data}", "queue.notes[].message{words}", "queue.proposals[].evidence", "session_descriptor.fields[].held.entry.evidence"];

for (const read of SCREENED) {
  test(`a text with no line feed is told from the page's words by its mark alone at every position of ${read}, on screen and on paper`, async ({ page, context, origin, watcher }) => {
    expectOperator(watcher, origin, [], Object.values(PATHS));
    listings(watcher, context);
    const made = hostile(read, ONE_LINE);
    const screen = await injected(page, origin, read, made);
    const at = (place: number): string => made.places[place] ?? "";
    const wrong = async (as: "screen" | "forced" | "paper"): Promise<{ at: string; problems: readonly string[] }[]> =>
      (await marks(screen, { as, lined: false })).filter(({ problems }) => problems.length > 0).map(({ place, problems }) => ({ at: at(place), problems }));

    const found = await marks(screen, { lined: false });
    expect(await wrong("screen")).toEqual([]);
    const positions = new Set(found.map(({ place }) => at(place)));
    expect([...new Set(made.places)].filter((place) => !positions.has(place)).sort()).toEqual(HIDDEN[read]);
    expect([...new Set(found.filter(({ block }) => block).map(({ place }) => at(place)))].sort()).toEqual(ALWAYS.filter((place) => place.startsWith(`${read}.`)));

    // The line under each line takes no room of its own, and widens no page.
    const height = async (): Promise<number> => (await screen.boundingBox())?.height ?? 0;
    const tall = await height();
    const bare = await ruled(page, [".data, .token { border-bottom: none; }"]);
    expect(await height()).toBe(tall);
    await bare.removed();
    const wide = page.viewportSize();
    await page.setViewportSize({ width: 320, height: 800 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
    expect(await wrong("screen")).toEqual([]);
    await page.setViewportSize(wide ?? { width: 1280, height: 720 });

    await page.emulateMedia({ forcedColors: "active" });
    expect(await wrong("forced")).toEqual([]);
    await page.emulateMedia({ forcedColors: null });

    // On paper no background is printed: each line of the text has a line under it, and no word of the page's.
    await page.emulateMedia({ media: "print" });
    const paper = await ruled(page, ["* { background-color: transparent !important; background-image: none !important; }"]);
    expect(await wrong("paper")).toEqual([]);
    expect((await marks(screen, { as: "paper", lined: false })).length).toBe(found.length);
    // The controls there: without the line nothing tells the text; a line under the page's words is found.
    const plain = await ruled(page, [".data { border-bottom: none; }"]);
    expect((await wrong("paper")).filter(({ problems }) => problems.includes("no line under its lines"))).toHaveLength(found.filter(({ data }) => data).length);
    await plain.removed();
    // (The list of what a draft holds has no word of the page's in a span: there, and there alone, a paragraph is set in the
    // line too.)
    const inLine = read === "session_descriptors" ? [".curation p { display: inline; }"] : [];
    const ruling = await ruled(page, [".curation span, .curation p { border-bottom: 1px solid black; }", ...inLine]);
    expect((await wrong("paper")).filter(({ problems }) => problems.some((one) => one.startsWith("a word of the page with a line under it"))).length).toBeGreaterThan(0);
    await ruling.removed();
    await paper.removed();
    await page.emulateMedia({ media: null });
    expect(await wrong("screen")).toEqual([]);

    // The control on screen: the mark taken from the texts in a paragraph's own line alone, where no block stands.
    const line = await ruled(page, [".curation p > .data { background-color: transparent; }"]);
    const unmarked = await wrong("screen");
    expect(unmarked.length).toBeGreaterThan(0);
    expect(unmarked.filter(({ problems }) => !problems.includes("the page's own background"))).toEqual([]);
    await line.removed();
    expect(await wrong("screen")).toEqual([]);
    watcher.clean();
  });
}

test("every text of what a re-import would replace, of its confirmation and of the changes that its answer lists is told from the page's words (D475)", async ({ page, origin, watcher }) => {
  const at = PATHS.dataset_state;
  expectOperator(watcher, origin, [], [...Object.values(PATHS), `${at}/uploads?extension=zip`, `${at}/reimport`]);
  const made = hostile("replaces");
  const digest = `sha256:${"0".repeat(64)}`;
  // What the page asks for, what it compares or sends, and what would have it offer nothing, are not `made`'s.
  const held = { ...(JSON.parse(made.body) as { importers: string[]; tables_truncated?: number }), dataset: "queued", release: digest, name: "a name" };
  delete held.tables_truncated;
  const answers: Record<string, object> = {
    replaces: held,
    uploads: { dataset: "queued", upload: `${"0".repeat(64)}.zip`, bytes: 4 },
    reimport: { dataset: "queued", label: 2, manifest: `sha256:${"1".repeat(64)}`, notes: [], changes: [0, 1].map((one) => ({ descriptor: `[${String(1_000 + one)}] ${SPOOF}`, pointer: `[${String(1_010 + one)}] ${SPOOF}`, happened: "gone" })) },
  };
  for (const name of Object.keys(answers)) {
    await page.route(new RegExp(`^${origin}${at}/${name}(?:\\?|$)`, "u"), (route) => route.fulfill({ headers: { "Content-Type": "application/json", "Cache-Control": "no-store" }, body: JSON.stringify(answers[name]) }));
  }
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken());
  await unlocked(page);
  await page.getByRole("button", { name: "Open queued", exact: true }).click();
  await page.getByRole("button", { name: "Import a file as the next release of the dataset queued…", exact: true }).click();
  const main = page.locator("main");
  const told = async (): Promise<number[]> => {
    const found = await marks(main);
    expect(found.filter(({ problems }) => problems.length > 0)).toEqual([]);
    return [...new Set(found.map(({ place }) => place))].sort((one, other) => one - other);
  };
  const placed = (found: readonly number[]): string[] => [...new Set(found.map((place) => made.places[place] ?? ""))].sort();
  // Of another importer: the importers, and nothing else of the answer but what is known. The place stands before its
  // answer does, and nothing of the answer is marked until then.
  await expect(main.getByText(/^Not offered: /u)).toBeVisible();
  expect(placed(await told())).toEqual(["replaces.importers[]"]);
  held.importers = ["aibi.files"];
  await page.getByRole("button", { name: "Read again", exact: true }).last().click();
  await page.getByLabel(/^The file: one/u).setInputFiles({ name: "all.zip", mimeType: "application/zip", buffer: Buffer.from("none") });
  await page.getByRole("button", { name: "Show what will be sent…", exact: true }).click();
  expect(placed(await told())).toEqual(["replaces.label_held.value", "replaces.name_held.value", "replaces.tables[].id", "replaces.tables[].label", "replaces.tables[].name"]);
  await page.getByRole("button", { name: "Send the file and publish it as the next release", exact: true }).click();
  await expect(page.locator(".fate .changed")).toHaveCount(2);
  expect(await told()).toEqual([1_000, 1_001, 1_010, 1_011]);
  watcher.clean();
});

test("a refusal's texts are told from the page's words too: each in a block where it holds a line feed", async ({ page, origin, watcher }) => {
  expectOperator(watcher, origin, [[PATHS.queue, 409]], Object.values(PATHS));
  // A refusal as the server writes one, with every text it may have a text in: its code, its path, a
  // message's words and data, its alternatives and its limit's name.
  const spelled = hostile("queue");
  const text = (place: number): string => (/"evidence":("(?:[^"\\]|\\.)*")/u.exec(spelled.body)?.[1] ?? "").replace(/^"\[\d+\]/u, `"[${String(place)}]`);
  const body = `{"refusals":[{"code":${text(0)},"path":${text(1)},"message":[{"text":${text(2)}},{"data":${text(3)}}],"alternatives":[{"data":${text(4)}},{"text":${text(5)}}],"limit":{"name":${text(6)},"max":3}}]}`;
  const screen = await injected(page, origin, "queue", { body, places: [] }, 409);
  const found = await marks(screen);
  expect(found.filter(({ problems }) => problems.length > 0)).toEqual([]);
  expect(found.map(({ place, data, block }) => [place, data, block])).toEqual([0, 1, 2, 3, 4, 5, 6].map((place) => [place, place !== 2 && place !== 5, true]));
  watcher.clean();
});

test("a block is a group with a name in the browser's accessibility tree, and the page's words stand in none", async ({ page, origin, watcher }) => {
  expectOperator(watcher, origin, [], Object.values(PATHS));
  const made = hostile("queue");
  const screen = await injected(page, origin, "queue", made);
  const blocks = await screen.locator(".block").count();
  const session = await page.context().newCDPSession(page);
  const { nodes } = await session.send("Accessibility.getFullAXTree");
  const said = (value: { readonly value?: unknown } | undefined): string => (typeof value?.value === "string" ? value.value : "");
  const byId = new Map(nodes.map((node) => [node.nodeId, node]));
  const groups = nodes.filter((node) => !node.ignored && said(node.role) === "group");
  const names = groups.map((node) => said(node.name));
  expect(blocks).toBeGreaterThan(30);
  expect(names).toHaveLength(blocks);
  // Each note's message holds the server's words beside the data; every other block a text from the data.
  const messages = made.places.filter((place) => place === "queue.notes[].message{words}").length;
  expect(names.filter((name) => name === "message with text from the data")).toHaveLength(messages);
  expect(names.filter((name) => name === "text from the data")).toHaveLength(blocks - messages);
  // Every hostile text the tree speaks is under one, and nothing but them is.
  const inGroup = (node: (typeof nodes)[number]): boolean => {
    for (let at = node.parentId; at !== undefined; at = byId.get(at)?.parentId) {
      if (said(byId.get(at)?.role) === "group") {
        return true;
      }
    }
    return false;
  };
  const texts = nodes.filter((node) => said(node.role) === "StaticText");
  expect(texts.filter((node) => /^\[\d+\] /u.test(said(node.name)) && !inGroup(node))).toEqual([]);
  expect(texts.filter((node) => !/^\[\d+\] /u.test(said(node.name)) && inGroup(node)).map((node) => said(node.name))).toEqual([]);
  watcher.clean();
});

test("a text with no place to break and no line feed breaks anywhere, in the page's own lines too", async ({ page, origin, watcher }) => {
  expectOperator(watcher, origin, [], Object.values(PATHS));
  const screen = await injected(page, origin, "queue", hostile("queue", "W".repeat(1500)));
  await expect(screen.locator(".place .data").first()).toBeVisible();
  expect(await screen.locator(".place .block").count()).toBe(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  watcher.clean();
});
