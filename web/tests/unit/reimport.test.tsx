/**
 * The import of a file as the next release of a dataset that is there, on the page (D475; row R88a): its entry on the dataset's
 * place, its form, which of two tables a file is, what is said where it is not offered, the confirmation of everything that is
 * sent, and what the answer says of the release.
 *
 * Every sentence a person must be told is written here by hand, and not read from the tables held; that the server does what each
 * says is `test_reimport_words.py`'s. What is sent is read from the requests that left.
 *
 * Mutants: a name chosen for the person; the choice of one file kept for the next; the kept name sent where the other was chosen;
 * a file of several tables asked about; the choice left out where the file has another name; a file asked for where nothing can be
 * sent; the importers that say so left out; the name given in a command where none keeps both; the way left out; a member that is
 * sent and not shown; a sentence of what a re-import does left out, or said after the button; the button given beside a state that
 * is behind a write; the changes left out of the answer, cut, or given for an import; the focus left behind.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { readReplaces } from "../../src/api/reads";
import { CHANGES_MAX } from "../../src/api/writes";
import { NO_REIMPORT, Reimport } from "../../src/operator/Reimport";
import { bare, buttons, holding, never, opened, press, refusal, reply, said, type Server, server, settle, TOKEN } from "./operator-support";
import { orchard } from "./session-support";
import { render } from "./render";

const ENTRY = "Import a file as the next release of the dataset orchard…";
const NEXT = "Show what will be sent…";
const SEND = "Send the file and publish it as the next release";
const MANIFEST = `sha256:${"c".repeat(64)}`;
const NEWER = `sha256:${"d".repeat(64)}`;
const HEX = "ab".repeat(32);
const KEPT = "A new version of the table";
const OWN = "Another table, named after the file:";

const table = (over: Readonly<Record<string, unknown>> = {}): Record<string, unknown> => ({ id: "trees_2", label: "My trees", kind: "file", original_name: "trees.csv", name: "the trees", withheld: false, curated: 0, ...over });
const replaces = (over: Readonly<Record<string, unknown>> = {}): string =>
  JSON.stringify({
    dataset: "orchard",
    label: 2,
    release: MANIFEST,
    label_held: { value: "The orchard", status: "asserted" },
    name_held: { value: "orchard", status: "imported" },
    name: "orchard 2027",
    min_cell_count: 5,
    allow_row_ids: false,
    importers: ["aibi.files"],
    curated: 1,
    tables: [table()],
    ...over,
  });
const published = (over: Readonly<Record<string, unknown>> = {}): string => JSON.stringify({ dataset: "orchard", label: 3, manifest: NEWER, notes: [], changes: [], ...over });

interface Page {
  readonly server: Server;
  readonly container: HTMLElement;
  /** What was posted: each address, and its body. */
  readonly posts: { readonly url: string; readonly body: unknown }[];
  session: unknown;
  replaces: string;
  upload: () => Response | Promise<Response>;
  made: () => Response | Promise<Response>;
}

/** The operator entry, unlocked, on the dataset's place. */
async function page(over: Readonly<Record<string, unknown>> = {}): Promise<Page> {
  const fake = server();
  const posts: { url: string; body: unknown }[] = [];
  const inner = globalThis.fetch;
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    if (init?.method === "POST") {
      posts.push({ url, body: typeof init.body === "string" ? JSON.parse(init.body) : init.body });
    }
    return inner(url, init);
  });
  const extension = (): string => /extension=(.*)$/u.exec(posts.findLast(({ url }) => url.includes("/uploads"))?.url ?? "")?.[1] ?? "";
  const made: Page = {
    server: fake,
    container: document.body,
    posts,
    session: null,
    replaces: replaces(over),
    upload: () => reply(200, JSON.stringify({ dataset: "orchard", upload: `${HEX}.${extension()}`, bytes: (posts.at(-1)?.body as File).size })),
    made: () => reply(200, published()),
  };
  const state = (): object => ({ dataset: "orchard", latest: 2, labels: [{ label: 2, manifest: MANIFEST, status: "published" }], session: made.session });
  fake.answer = (url) =>
    url === "/operator/datasets"
      ? reply(200, JSON.stringify({ datasets: [state()] }))
      : url === "/operator/datasets/orchard"
        ? reply(200, JSON.stringify(state()))
        : url.endsWith("/replaces")
          ? reply(200, made.replaces)
          : url.includes("/uploads")
            ? made.upload()
            : url.endsWith("/reimport")
              ? made.made()
              : reply(404, refusal("NOT_FOUND"));
  const shown = await opened();
  await press(shown.container, "Open orchard");
  return Object.assign(made, { container: shown.container });
}

const csv = (name = "patients (1).csv", text = "tree\noak\n"): File => new File([text], name);

async function choose(container: Element, file: File): Promise<void> {
  const input = container.querySelector<HTMLInputElement>('input[type="file"]');
  if (input === null) {
    throw new Error("no form");
  }
  Object.defineProperty(input, "files", { configurable: true, value: [file] });
  await act(async () => {
    input.dispatchEvent(new Event("change", { bubbles: true }));
    await Promise.resolve();
  });
}

const radios = (container: Element): HTMLInputElement[] => [...container.querySelectorAll<HTMLInputElement>('input[type="radio"]')];
async function pick(container: Element, at: 0 | 1): Promise<void> {
  await act(async () => {
    radios(container)[at]?.click();
    await Promise.resolve();
  });
}
const text = (container: Element): HTMLInputElement | null => container.querySelector('input[type="text"], .fields input:not([type])');
const alerts = (container: Element): string[] => [...container.querySelectorAll('[role="alert"]')].map((one) => one.textContent);
/** What the confirmation shows under one part, a line for each. */
const part = (container: Element, title: string): string[] =>
  [...([...container.querySelectorAll("section")].find((one) => one.querySelector(".title")?.textContent === title)?.querySelectorAll(".item:not(.one)") ?? [])].map((one) => one.textContent.replaceAll(/\s+/gu, " ").trim());

/** What the confirmation says of every re-import, before its button. */
const DOES = [
  "The file is sent to the server and then imported as a release of this dataset, which is published at once: readers see it.",
  "Readers who name no release are served the new one from then on. The release it replaces can still be read by its number until it is withdrawn.",
  "Take all that the file holds as seen by readers, as far as the dataset's settings do not hide it. They also see the file's SHA-256, by which anyone who has the same file knows it.",
  "The dataset's label and name, its smallest count that may be shown and whether row ids are allowed stay as they are shown here. The server may have a smallest count of its own.",
  "The new release has the tables and columns that the server reads in this file, the columns derived from those, and no others. What is not in the file goes, with the relationships, coverages and endpoints that name it, and with any label or definition set there.",
  "If something that an operator set here, and that can hide something, would end, the server asks first and publishes nothing. Words that hide nothing, such as what one row of a table is, can be replaced without a question.",
  "More can be shown than now, without a question, where a table or column is new, where values come under a name that had others before, and where nobody has confirmed what the server read. Look at what is new in the file first.",
  "Every open proposal stays open. It is then listed as not made against the latest published release, unless its proposer makes it again. One on a table or column that is gone can only be rejected. The packs' proposers run before the server answers, and may add proposals.",
  "The server keeps the file, even where it refuses the re-import.",
  "If this page locks or closes while the file is being sent, the sending stops and nothing is imported. If it locks or closes while the import is being made, the import goes on, and this page cannot say how it ended. The page locks after ten minutes without a key, a click, the wheel, a touch or a change in a field; moving the mouse does not count.",
];

describe("the import of a file as the next release", () => {
  it("R88a: before a re-import is sent, a confirmation shows what it sends, the release it replaces and that release's tables, what stays, that what the file does not have goes, when the server asks and what it does not ask about; its answer shows what an import's does and the changes, as data", async () => {
    expect.hasAssertions();
    const shown = await page();
    const { container, posts } = shown;
    await press(container, ENTRY);
    expect(said(container)).toContain(bare(`It replaces the latest release: @2 · manifest ${MANIFEST}`));
    expect(said(container)).toContain(bare("The file is published as the dataset's next release as soon as it is imported: readers who name no release are served it then. There is no draft to look at first. What stays and what goes is shown before anything is sent."));
    expect(said(container)).toContain(bare("One file is the whole of the next release. For several tables, choose a workbook or a .zip that has all of them."));
    await choose(container, csv());
    await pick(container, 0);
    await press(container, NEXT);
    expect(posts).toEqual([]);
    expect(part(container, "The release it replaces")).toEqual([
      "The latest published release: @2",
      `That release's manifest: ${MANIFEST}`,
      "The dataset's label: The orchard",
      "The dataset's name: orchard",
      "min_cell_count, as the dataset sets it: 5",
      "Row ids: not allowed",
    ]);
    expect(part(container, "The tables of that release")).toEqual(["Table: trees_2", "Its label: My trees", "The name it is found again by: the trees", "Its rows: not set to be withheld"]);
    expect(part(container, "The file")).toEqual([
      "The file you chose: patients (1).csv",
      "Size: 9 bytes",
      "Read as: csv",
      "Its name, as the server is given it: the trees.csv",
      "The dataset gets one table, which takes this name. Readers see it.",
      "Name of the dataset: orchard 2027",
    ]);
    expect(part(container, "What this does")).toEqual([...DOES, "It is recorded as made by: Ada"]);
    const changes = [
      { descriptor: "trees_2.height", pointer: "", happened: "gone" },
      { descriptor: "trees_2.soil", pointer: "", happened: "added" },
      { descriptor: "trees_2", pointer: "/fields/grain", happened: "proposed" },
      { descriptor: "trees_2.age", pointer: "/fields/datatype", happened: "kept" },
      { descriptor: "trees_2.age", pointer: "/fields/unit", happened: "dropped" },
      { descriptor: "trees_2.a", pointer: "", happened: "removed" },
      { descriptor: "trees_2.b", pointer: "", happened: "returned" },
    ];
    shown.made = () => reply(200, published({ changes, changes_truncated: 4 }));
    await press(container, SEND);
    await settle();
    expect(posts.filter(({ url }) => !url.endsWith("/csrf"))).toEqual([
      { url: "/operator/datasets/orchard/uploads?extension=csv", body: expect.any(File) as unknown },
      { url: "/operator/datasets/orchard/reimport", body: { source: { upload: `${HEX}.csv` }, original_name: "the trees.csv", name: "orchard 2027", expected: MANIFEST } },
    ]);
    const told = container.querySelector(".fate");
    expect(told?.textContent).toContain("The file was imported, and its release is published: readers see it now.");
    expect(told === null ? "" : said(told)).toContain(bare("What changed. What went is listed by its id, as far as the server lists it, and not what was set on it. What was added has nothing set on it by an operator."));
    expect([...(told?.querySelectorAll(".changed") ?? [])].map((one) => one.textContent.replaceAll(/\s+/gu, " ").trim())).toEqual([
      "trees_2.height: the descriptor itselfgone, with what the file does not have",
      "trees_2.soil: the descriptor itselfnew in this release",
      "trees_2: /fields/grainthe importer's new proposal is taken",
      "trees_2.age: /fields/datatypewhat was set there, or that it was removed, stays, though the importer now gives something else or nothing",
      "trees_2.age: /fields/unitnot taken: what the importer gives fails a check, or names something that was removed",
      "trees_2.a: the descriptor itselftaken out: the importer gives nothing for it now",
      "trees_2.b: the descriptor itselfput back, as the importer gives it now: it had been removed",
    ]);
    expect(told === null ? "" : said(told)).toContain(bare("More of these, left out of this answer: 4"));
    expect(said(container)).toContain(bare("The file was sent. What becomes of it is told at the top of these screens. To import another file, read the dataset again."));
    expect(holding(container, TOKEN)).toBe(0);
    shown.server.end();
  });

  it("each reason why none is offered is a sentence of its own", () => {
    expect(new Set(Object.values(NO_REIMPORT)).size).toBe(Object.keys(NO_REIMPORT).length);
  });

  it("where the file has another name than the one table, both names are shown, neither is chosen, and nothing goes on before the person has", async () => {
    const shown = await page();
    const { container } = shown;
    await press(container, ENTRY);
    await choose(container, csv());
    expect(said(container)).toContain(bare("The file has another name than the release's one table. Which is it?"));
    expect([...container.querySelectorAll('label:has(input[type="radio"])')].map((one) => one.textContent.replaceAll(/\s+/gu, " ").trim())).toEqual([`${KEPT} the trees`, `${OWN} patients (1)`]);
    expect(radios(container).map((one) => one.checked)).toEqual([false, false]);
    expect(text(container)).toBeNull();
    await press(container, NEXT);
    expect(alerts(container)).toEqual(["Choose first whether the file is a new version of the table or another table."]);
    expect(buttons(container, SEND)).toHaveLength(0);
    // Its own name, which can be changed.
    await pick(container, 1);
    expect(text(container)?.value).toBe("patients (1)");
    await press(container, NEXT);
    expect(part(container, "The file")[3]).toBe("Its name, as the server is given it: patients (1).csv");
    await press(container, "Cancel");
    // The other, after it.
    await pick(container, 0);
    expect(text(container)).toBeNull();
    await press(container, NEXT);
    expect(part(container, "The file")[3]).toBe("Its name, as the server is given it: the trees.csv");
    await press(container, "Cancel");
    // What a file is, is chosen for that file.
    await choose(container, csv("other.csv"));
    expect(radios(container).map((one) => one.checked)).toEqual([false, false]);
    await press(container, NEXT);
    expect(alerts(container)).toEqual(["Choose first whether the file is a new version of the table or another table."]);
    expect(shown.posts).toEqual([]);
    shown.server.end();
  });

  it.each([
    ["of the table's own name", {}, "the trees.CSV", "the trees.csv", false],
    ["over several tables", { tables: [table(), table({ id: "b", name: "b" })] }, "patients (1).csv", "patients (1).csv", true],
    ["over a table whose name is not known", { tables: [table({ name: null })] }, "patients (1).csv", "patients (1).csv", true],
    ["of more tables than one", {}, "all.zip", "all.zip", true],
  ] as const)("a file %s is not asked about", async (_what, over, name, given, typed) => {
    const shown = await page(over);
    const { container } = shown;
    await press(container, ENTRY);
    await choose(container, csv(name));
    expect(radios(container)).toEqual([]);
    expect(text(container) !== null).toBe(typed);
    await press(container, NEXT);
    expect(part(container, "The file")[3]).toBe(`Its name, as the server is given it: ${given}`);
    shown.server.end();
  });

  const FILE_WAY = "aibi reimport --upload --original-name=<file name> --name=<dataset's name> --expected=<manifest> -- <dataset> <file>";
  const NAMELESS = "aibi reimport --upload --original-name=<file name> --expected=<manifest> -- <dataset> <file>";
  const PACK = "aibi reimport --pack=<pack> --expected=<manifest> -- <dataset> <path>";
  const DATABASE = "aibi reimport --connection --expected=<manifest> -- <dataset> <connection>";
  it.each([
    ["another importer's", { importers: ["aibi.files", "onco"] }, "Not offered: a file that is sent from this page is read by the server's own importer of files, aibi.files, and entries of this release name others. These are named:", ["aibi.files", "onco"], [PACK, DATABASE]],
    ["no importer's", { importers: [] }, "Not offered: no entry of this release names its importer any more, so this page cannot say what the dataset came from.", [], [FILE_WAY, PACK, DATABASE]],
    ["with tables left out", { tables_truncated: 1 }, "Not offered: this page cannot show all that would be replaced and sent.", [], [FILE_WAY]],
    ["of more tables than a confirmation shows", { tables: Array.from({ length: CHANGES_MAX + 1 }, (_, at) => table({ id: `t${String(at)}` })) }, "Not offered: this page cannot show all that would be replaced and sent.", [], [FILE_WAY]],
    ["whose label and name no one name keeps", { name: null }, "Not offered: no one name keeps both the dataset's label and its name as they are.", [], [NAMELESS]],
  ] as const)("a release %s takes no file: it says why, before one is asked for, and the way there is", async (_what, over, why, importers, ways) => {
    const shown = await page(over);
    const { container } = shown;
    await press(container, ENTRY);
    expect(container.querySelector('input[type="file"]')).toBeNull();
    expect(said(container)).toContain(bare(why));
    const place = [...container.querySelectorAll("section")].find((one) => one.getAttribute("aria-label") === "what a file would replace");
    expect([...(place?.querySelectorAll(".command") ?? [])].map((one) => one.textContent)).toEqual(ways);
    const data = [...(place?.querySelectorAll("bdi") ?? [])].map((one) => one.textContent);
    expect(data).toEqual(["orchard", ...importers, ...(ways.includes(FILE_WAY as never) ? ["orchard 2027"] : []), MANIFEST, "orchard"]);
    expect(said(container).includes(bare("Without --name, the label and the name that the dataset has can be replaced by the source's."))).toBe(ways.some((way) => way !== FILE_WAY));
    shown.server.end();
  });

  it("it is offered where no session is open, and not from a state that a write left behind, nor is the form that was open then", async () => {
    const shown = await page();
    const { container } = shown;
    expect(buttons(container, ENTRY)).toHaveLength(1);
    await press(container, ENTRY);
    await choose(container, csv("the trees.csv"));
    await press(container, NEXT);
    shown.made = never;
    await press(container, SEND);
    await settle();
    await press(container, "This dataset");
    await settle();
    expect(buttons(container, ENTRY)).toHaveLength(0);
    shown.server.end();
    const held = await page();
    held.session = { session: 1, base: MANIFEST, draft: MANIFEST, operator: "Ada", opened_at: "2027-01-02T00:00:00Z" };
    await press(held.container, "Read again");
    expect(buttons(held.container, ENTRY)).toHaveLength(0);
    held.server.end();
  });

  it("its own write, which leaves what was read behind, is not told as one that was sent before", async () => {
    const shown = await page();
    const { container } = shown;
    await press(container, ENTRY);
    await choose(container, csv("the trees.csv"));
    await press(container, NEXT);
    // While the file goes up, and while the import is made.
    const { upload } = shown;
    const held: (() => void)[] = [];
    shown.upload = () => new Promise((resolve) => held.push(() => { resolve(upload()); }));
    shown.made = () => new Promise((resolve) => held.push(() => { resolve(reply(200, published())); }));
    await press(container, SEND);
    for (const step of [1, 2]) {
      await settle();
      expect(held).toHaveLength(step);
      expect(said(container)).not.toContain("Notoffered");
      held.at(-1)?.();
    }
    await settle();
    expect(said(container)).toContain(bare("The file was sent. What becomes of it is told at the top of these screens."));
    shown.server.end();
  });

  it("no file is asked for over what was read before the last write ended", async () => {
    const shown = await page();
    const read = await readReplaces(orchard());
    if (read.kind !== "ok") {
      throw new Error(`nothing was read: ${read.kind}`);
    }
    const { container } = await render(<Reimport replaces={read.value} onCancel={() => undefined} />);
    expect(container.querySelector('input[type="file"]')).not.toBeNull();
    await press(shown.container, ENTRY);
    await choose(shown.container, csv("the trees.csv"));
    await press(shown.container, NEXT);
    await press(shown.container, SEND);
    await settle();
    // The form that was open then, and one that is opened from it since.
    expect(said(container)).toBe(bare(NO_REIMPORT.behind));
    const later = await render(<Reimport replaces={read.value} onCancel={() => undefined} />);
    expect(said(later.container)).toBe(bare(NO_REIMPORT.behind));
    expect(NO_REIMPORT.behind).toBe("Not offered: this was asked for before the last write sent from this page to this dataset ended, or one is out. Read the dataset again, and import the file from there.");
    shown.server.end();
  });

  it("a name that the server would not take from this page again is in no command", async () => {
    const shown = await page({ name: "x".repeat(4_097) });
    const { container } = shown;
    await press(container, ENTRY);
    await choose(container, csv("the trees.csv"));
    await press(container, NEXT);
    expect(alerts(container).join("")).toContain("Not offered: the dataset's name is one that the server does not take from this page again.");
    expect([...container.querySelectorAll('[role="alert"] .command')].map((one) => one.textContent)).toEqual([NAMELESS]);
    expect(container.querySelector('[role="alert"]')?.textContent).not.toContain("xxx");
    shown.server.end();
  });

  it("what a name's own form does not tell is said beside the choice", async () => {
    const shown = await page({ tables: [table({ name: " the trees" })] });
    await press(shown.container, ENTRY);
    await choose(shown.container, csv());
    expect(said(shown.container)).toContain(bare("It begins or ends with a space, a tab or a line break, which is part of it."));
    shown.server.end();
  });

  it("the focus goes to the confirmation, and back to what asked for it; cancelling sends nothing and goes back to the dataset", async () => {
    const shown = await page();
    const { container } = shown;
    await press(container, ENTRY);
    expect(bare(document.activeElement?.textContent ?? "")).toBe("Nextreleaseoforchard");
    await choose(container, csv("the trees.csv"));
    await press(container, NEXT);
    expect(bare(document.activeElement?.textContent ?? "")).toBe(bare("Import this file as the next release of the dataset orchard?"));
    await press(container, "Cancel");
    expect(document.activeElement?.textContent).toBe(NEXT);
    await press(container, "Cancel");
    expect(bare(document.activeElement?.textContent ?? "")).toBe("Datasetorchard");
    expect(shown.posts).toEqual([]);
    shown.server.end();
  });

  it("a re-import that changed nothing that is listed says so; a question says that nothing was published", async () => {
    for (const [made, line] of [
      [() => reply(200, published()), "The server lists no change to what the release says of its tables and columns. Its rows can be others."],
      [() => reply(409, refusal("PROTECTION_LOST")), "Nothing was published. The server asks about something that an operator set here, and this page cannot answer."],
    ] as const) {
      const shown = await page();
      const { container } = shown;
      await press(container, ENTRY);
      await choose(container, csv("the trees.csv"));
      await press(container, NEXT);
      shown.made = made;
      await press(container, SEND);
      await settle();
      const told = container.querySelector(".fate");
      expect(told === null ? "" : said(told)).toContain(bare(line));
      shown.server.end();
    }
  });
});
