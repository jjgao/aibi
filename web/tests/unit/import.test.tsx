/**
 * The import of a file as a new dataset, on the page (D474; row R88): the entry above the list of datasets, its form,
 * the confirmation of everything that is sent and made public, and what the answer says of the release.
 *
 * Every sentence a person must be told is written here by hand, from D474, and not read from the tables held. What is
 * sent is read from the requests that left.
 *
 * Mutants: a member that is sent and not shown; the ending left out of the name, or taken from the name typed; a
 * slash or an empty name let through; the words of one format for another's; a sentence of what readers see left out; the file taken
 * from the event and not from the field; an id of the list offered, or the wrong one compared; an import offered from
 * a list asked for before another ended, for each way one ends; the fields left open under the confirmation; the focus
 * left behind; a note, a skipped proposal or a count left out of the answer; the answer kept over a lock; a name that was typed
 * replaced by a file's, or one filled in kept for another file; a dataset whose releases were withdrawn told as one that is
 * published, or its list as whole; an import that is out told as one that has ended; a skipped proposal's long text cut.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import type { components } from "../../src/api/generated/openapi";
import { operator } from "../../src/api/operator";
import { NO_IMPORT, WORDS } from "../../src/operator/Import";
import { AGAIN, BEHIND, TOLD, WITHDRAWN } from "../../src/operator/Fate";
import { WITHDRAWN as LOCKED_WITHDRAWN } from "../../src/operator/LockedFate";
import { ACTIONS } from "../../src/operator/Sure";
import { bare, buttons, holding, never, opened, press, refusal, rereads, reply, said, type Server, server, settle, TOKEN } from "./operator-support";

const ENTRY = "Import a file as a new dataset…";
const NEXT = "Show what will be sent…";
const MANIFEST = `sha256:${"c".repeat(64)}`;
const HEX = "ab".repeat(32);

/** What the server lists: one dataset with a release, one whose releases are all withdrawn, one with none. */
const LISTED = [
  { dataset: "orchard", latest: 1, labels: [{ label: 1, manifest: MANIFEST, status: "published" }], session: null },
  { dataset: "felled", latest: null, labels: [{ label: 1, manifest: MANIFEST, status: "withdrawn" }], session: null },
  { dataset: "bare_field", latest: null, labels: [], session: null },
];

interface Sent {
  readonly url: string;
  readonly body: unknown;
}

interface Page {
  readonly server: Server;
  readonly container: HTMLElement;
  readonly posts: Sent[];
  list: readonly unknown[];
  upload: () => Response | Promise<Response>;
  made: () => Response | Promise<Response>;
}

const publishedJson = (dataset: string, over: Readonly<Record<string, unknown>> = {}): string => JSON.stringify({ dataset, label: 1, manifest: MANIFEST, notes: [], changes: [], ...over });

/** The operator entry, unlocked, on its list of datasets. */
async function page(list: readonly unknown[] = LISTED): Promise<Page> {
  const fake = server();
  const posts: Sent[] = [];
  const inner = globalThis.fetch;
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    if (init?.method === "POST") {
      posts.push({ url, body: typeof init.body === "string" ? JSON.parse(init.body) : init.body });
    }
    return inner(url, init);
  });
  const last = (): { dataset: string; extension: string } => {
    const [, dataset = "", extension = ""] = /^\/operator\/datasets\/([^/]+)\/uploads\?extension=(.*)$/u.exec(posts.findLast(({ url }) => url.includes("/uploads"))?.url ?? "") ?? [];
    return { dataset, extension };
  };
  const made: Page = {
    server: fake,
    container: document.body,
    posts,
    list,
    upload: () => reply(200, JSON.stringify({ dataset: last().dataset, upload: `${HEX}.${last().extension}`, bytes: (posts.at(-1)?.body as File).size })),
    made: () => reply(200, publishedJson(last().dataset)),
  };
  const read = fake.answer;
  fake.answer = (url) => (url === "/operator/datasets" ? reply(200, JSON.stringify({ datasets: made.list })) : url.includes("/uploads") ? made.upload() : url.endsWith("/import") ? made.made() : read(url));
  const shown = await opened();
  return Object.assign(made, { container: shown.container });
}

const csv = (name = "trees.csv", text = "tree,height\noak,3\n"): File => new File([text], name);

const fields = (container: Element): HTMLInputElement[] => [...container.querySelectorAll<HTMLInputElement>(".fields input")];
const field = (container: Element, at: 0 | 1 | 2 | 3): HTMLInputElement => {
  const found = fields(container)[at];
  if (found === undefined) {
    throw new Error("no form");
  }
  return found;
};

/** What the field holds, as the browser gives it: with an event or, chosen again at the same path, without one. */
async function choose(container: Element, file: File | null, tells = true): Promise<void> {
  const input = field(container, 0);
  Object.defineProperty(input, "files", { configurable: true, value: file === null ? [] : [file] });
  await act(async () => {
    if (tells) {
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }
    await Promise.resolve();
  });
}

async function type(container: Element, at: 1 | 2 | 3, text: string): Promise<void> {
  const input = field(container, at);
  await act(async () => {
    Reflect.set(HTMLInputElement.prototype, "value", text, input);
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await Promise.resolve();
  });
}

/** The form, filled in; and, `asked`, the confirmation. */
async function filled(container: Element, given: { file?: File; dataset?: string; original?: string; name?: string } = {}, asked = true): Promise<void> {
  await press(container, ENTRY);
  await choose(container, given.file ?? csv());
  await type(container, 1, given.dataset ?? "grove");
  if (given.original !== undefined) {
    await type(container, 2, given.original);
  }
  if (given.name !== undefined) {
    await type(container, 3, given.name);
  }
  if (asked) {
    await press(container, NEXT);
  }
}

const alerts = (container: Element): string[] => [...container.querySelectorAll('[role="alert"]')].map((one) => one.textContent);
const behind = (container: Element): string[] => [...container.querySelectorAll(".behind")].map((one) => one.textContent);
/** The form's text, and the confirmation's under it. */
const confirmation = (container: Element): string => [...container.querySelectorAll(".asking")].map(said).join(" ");

/** Each part stands in the text, in this order. */
function inOrder(text: string, parts: readonly string[]): void {
  let from = 0;
  for (const part of parts) {
    const at = text.indexOf(bare(part), from);
    expect(at, `${part} after ${String(from)}`).toBeGreaterThanOrEqual(0);
    from = at + bare(part).length;
  }
}

const NAMES = {
  table: "The dataset gets one table, which takes this name. Readers see it.",
  sheets: "Each sheet that is not empty becomes a table named after the sheet, hidden sheets, rows and columns included. Readers see the names of all its sheets. This page has not read the file and cannot list them.",
  files:
    "Each file in it that the server reads becomes a table named after that file, or one for each sheet of a workbook, hidden sheets, rows and columns included. Readers see the names of all of these files and sheets. They also see the name of each file that is left out, a hidden one too, with the folders it is in. This page has not read the file and cannot list them.",
} as const;

const PUBLIC = [
  "The file is sent to the server and then imported as a release of this dataset, which is published at once: readers see it.",
  "Take all of it as seen by readers from then on: the dataset's id and its name, the names of its tables and columns, its values and counts, and the ids of its rows.",
  "They also see the file's SHA-256, by which anyone who has the same file knows it.",
  "The import sets no limit on what readers see. One can be set only afterwards, by publishing another release from a curation session; this one can still be read until it is withdrawn.",
  "The server keeps the file, even where the import is refused. No command deletes the file of a dataset that has no release.",
  "If this page locks or closes while the file is being sent, the sending stops and nothing is imported.",
];

describe("the import of a file as a new dataset", () => {
  it("R88: the confirmation shows every member of what is sent, the file's size and format, what its name names, that it is published at once and what readers then see, before the one button that sends it; the answer shows the label, the notes and the skipped proposals", async () => {
    expect.hasAssertions();
    const shown = await page();
    const { container, posts } = shown;
    await press(container, ENTRY);
    // Said before a file is chosen.
    expect(confirmation(container)).toContain(bare("An import is published as soon as it is done: readers can see the dataset then. There is no draft to look at first, and no limit can be set before that."));
    await choose(container, csv("José Smith 1970.CSV"));
    expect(field(container, 2).value).toBe("José Smith 1970");
    await type(container, 1, "grove");
    await type(container, 2, "trees.2026");
    await type(container, 3, "The grove");
    await press(container, NEXT);
    expect(posts).toEqual([]);
    inOrder(confirmation(container), [
      "Import this file as the new dataset grove?",
      "Dataset: grove",
      "The file you chose: José Smith 1970.CSV",
      "Size: 18 bytes",
      "Read as: csv",
      "Its name, as the server is given it: trees.2026.csv",
      NAMES.table,
      "Name of the dataset: The grove",
      ...PUBLIC,
      "It is recorded as made by: Ada",
      "Send the file, import it and publish it",
      "Cancel",
    ]);
    const before = confirmation(container);
    shown.made = () =>
      reply(200, publishedJson("grove", { label: 4, notes: [{ kind: "renamed", subject: "col:trees.height", message: [{ text: "The original name was " }, { data: "Height (m)" }] }], proposers: { release: MANIFEST, proposals: [7], skipped: [{ pack: "fruit", descriptor: "tab:trees", pointer: "/label", codes: ["STALE_THING"] }] } }));
    await press(container, ACTIONS.import_dataset.send);
    expect(posts.map(({ url }) => url)).toEqual(["/operator/datasets/grove/uploads?extension=csv", "/operator/datasets/grove/import"]);
    // Every member the document gives an import is sent and was shown, but the pack and what an import after a withdrawal gives up, which the browser never sends.
    const body = posts[1]?.body as Record<string, unknown>;
    const members: Record<keyof components["schemas"]["ImportRequest"], string | null> = { source: null, original_name: "trees.2026.csv", name: "The grove", pack: null, after_withdrawal: null };
    expect(body).toEqual({ source: { upload: `${HEX}.csv` }, original_name: members.original_name, name: members.name });
    for (const value of ["grove", members.original_name, members.name]) {
      expect(before).toContain(bare(value ?? ""));
    }
    const fate = said(container.querySelector(".fate") ?? document.body);
    inOrder(fate, [TOLD.import_dataset.done, `Published as release @4 · manifest ${MANIFEST}`, "The import report:", "a name changed: col:trees.height", "The original name was Height (m)", "The packs made proposals. They wait in the dataset's curation queue.", "Proposals of the packs that were not recorded:", "fruit: tab:trees /label; why: STALE_THING", AGAIN.dataset]);
    shown.server.end();
  });

  it("the words of a file's name are its format's, for each the server reads; and with no name for the dataset, it is said after what it is named", async () => {
    const shown = await page();
    const { container } = shown;
    const WANTED = { csv: "table", tsv: "table", txt: "table", parquet: "table", xlsx: "sheets", xlsm: "sheets", ods: "sheets", zip: "files" } as const;
    // The formats of the document, not of this table (`UPLOAD_FORM` is held to it by `request-half.test.ts`).
    for (const [extension, names] of Object.entries(WANTED)) {
      await filled(container, { file: csv(`a.${extension.toUpperCase()}`) });
      const text = confirmation(container);
      for (const [kind, words] of Object.entries(NAMES)) {
        expect(text.includes(bare(words)), `${extension}: ${kind}`).toBe(kind === names);
      }
      expect(text).toContain(bare(`Its name, as the server is given it: a.${extension}`));
      expect(text).toContain(bare("Name of the dataset: none given: it is named after the file's name as the server is given it, without the ending"));
      await press(container, "Cancel");
      await press(container, "Cancel");
    }
    shown.server.end();
  });

  it("the name the server is given is the one typed with the file's own ending, whatever is typed, and a name that its table would not take is not offered", async () => {
    const shown = await page();
    const { container, posts } = shown;
    await filled(container, { file: csv("a.b.csv") }, false);
    expect(field(container, 2).value).toBe("a.b");
    for (const typed of ["trees", "trees.xlsx", "trees.csv", ".", "..", " ", "a\\b", "‮sv"]) {
      await type(container, 2, typed);
      await press(container, NEXT);
      const [, whole = ""] = /as\s*the\s*server\s*is\s*given\s*it:(.*?)The\s*dataset\s*gets/u.exec(confirmation(container)) ?? [];
      expect(whole.endsWith(".csv"), typed).toBe(true);
      expect(alerts(container)).toEqual([]);
      await press(container, "Cancel");
    }
    for (const typed of ["", "a/b", "/", "a/", "/a"]) {
      await type(container, 2, typed);
      await press(container, NEXT);
      expect(alerts(container), typed).toEqual(["Not offered: the file's name for the server cannot be empty or have a / in it."]);
    }
    await type(container, 2, "trees.xlsx");
    await press(container, NEXT);
    await press(container, ACTIONS.import_dataset.send);
    expect((posts[1]?.body as { original_name: string }).original_name).toBe("trees.xlsx.csv");
    shown.server.end();
  });

  it("says why it offers none, each reason a person can meet, sends nothing then, and gives the focus back to the button", async () => {
    const shown = await page();
    const { container, posts } = shown;
    await press(container, ENTRY);
    expect(document.activeElement?.textContent).toBe("Import a file as a new dataset");
    const says = async (words: string): Promise<void> => {
      await press(container, NEXT);
      expect(alerts(container)).toEqual([words]);
      expect(document.activeElement?.textContent).toBe(NEXT);
    };
    await says(NO_IMPORT["no-file"]);
    await choose(container, csv());
    await says(NO_IMPORT.dataset);
    for (const [id, why] of [["orchard", "published"], ["felled", "withdrawn"], ["bare_field", "withdrawn"], ["Grove", "dataset"], ["a__b", "dataset"], [" grove", "dataset"]] as const) {
      await type(container, 1, id);
      await says(NO_IMPORT[why]);
    }
    await type(container, 1, "grove");
    for (const [file, why] of [[csv("a.doc"), "extension"], [csv("README"), "extension"], [csv("a.csv", ""), "empty"]] as const) {
      await choose(container, file);
      await says(NO_IMPORT[why]);
    }
    await choose(container, csv());
    await type(container, 2, TOKEN);
    await says(NO_IMPORT.original);
    await type(container, 2, "trees");
    await type(container, 3, TOKEN);
    await says(NO_IMPORT.label);
    await choose(container, null);
    await says(NO_IMPORT["no-file"]);
    expect(posts).toEqual([]);
    expect(new Set(Object.values(NO_IMPORT)).size).toBe(Object.keys(NO_IMPORT).length);
    shown.server.end();
  });

  it("an id that the list has: what it says is the way there is, a new release or one after a withdrawal from the command line, and another id", () => {
    expect([NO_IMPORT.published, NO_IMPORT.withdrawn]).toEqual([
      "Not offered: the list has a dataset with this id already. For a new dataset, give another id. A new release of this one is imported from the command line. There, aibi replaces <dataset> shows its latest release: the manifest, the dataset's name and its tables' names. To send a file over that release and no other: aibi reimport --upload --original-name=<file name> --name=<dataset's name> --expected=<manifest> -- <dataset> <file>. The file name is its table's name with the ending of the file.",
      "Not offered: the list has a dataset with this id already, and every release of it was withdrawn. An earlier import of this file may have published one of them: before you import it again, under any id, find out why it was withdrawn. Give another id, or import it under this one from the command line, with the names it was to have here: aibi import --after-withdrawal --upload --original-name=<file name> --name=<dataset's name> -- <dataset> <file>.",
    ]);
  });

  it("the file's name is filled in from the file, goes with it, and stays where the person typed it", async () => {
    const shown = await page();
    const { container } = shown;
    await press(container, ENTRY);
    const own = (): string => field(container, 2).value;
    const steps: readonly (readonly [string, () => Promise<void>, string])[] = [
      ["a file", () => choose(container, csv("A.csv")), "A"],
      ["another", () => choose(container, csv("B.csv")), "B"],
      ["none", () => choose(container, null), ""],
      ["a third", () => choose(container, csv("C.csv")), "C"],
      ["typed", () => type(container, 2, "trees"), "trees"],
      ["a file after it", () => choose(container, csv("D.csv")), "trees"],
      ["none after it", () => choose(container, null), "trees"],
      ["a file after none", () => choose(container, csv("E.csv")), "trees"],
      ["emptied", () => type(container, 2, ""), ""],
      ["a file for the emptied field", () => choose(container, csv("F.csv")), "F"],
      ["and another", () => choose(container, csv("G.csv")), "G"],
    ];
    for (const [what, step, want] of steps) {
      await step();
      expect(own(), what).toBe(want);
    }
    shown.server.end();
  });

  it("a reason goes with the press that gave it", async () => {
    const shown = await page();
    await filled(shown.container, { dataset: "orchard" });
    expect(alerts(shown.container)).toEqual([NO_IMPORT.published]);
    await type(shown.container, 1, "grove");
    await press(shown.container, NEXT);
    await press(shown.container, "Cancel");
    expect(alerts(shown.container)).toEqual([]);
    shown.server.end();
  });

  it("a file that was sent is not offered again, under another id either, and the same one chosen again is", async () => {
    const shown = await page();
    const { container, posts } = shown;
    shown.made = () => reply(422, refusal("UNPARSEABLE_SOURCE"));
    const file = csv();
    await filled(container, { file });
    await press(container, ACTIONS.import_dataset.send);
    expect(posts).toHaveLength(2);
    await filled(container, { file, dataset: "another" });
    expect(alerts(container)).toEqual([NO_IMPORT.spent]);
    await choose(container, csv());
    await press(container, NEXT);
    await press(container, ACTIONS.import_dataset.send);
    expect(posts).toHaveLength(4);
    shown.server.end();
  });

  it("the file is the one its field holds at the press, chosen again without an event or not", async () => {
    const shown = await page();
    const { container, posts } = shown;
    await filled(container, {}, false);
    const again = csv("trees.csv", "tree\nelm\nash\nyew\n");
    await choose(container, again, false);
    await press(container, NEXT);
    expect(confirmation(container)).toContain(bare(`Size: ${String(again.size)} bytes`));
    await press(container, ACTIONS.import_dataset.send);
    expect(posts[0]?.body).toBe(again);
    shown.server.end();
  });

  it("while it is asked the fields stand still, with what was given; Cancel gives them back, and the next the entry", async () => {
    const shown = await page();
    const { container } = shown;
    await filled(container, { name: "The grove" });
    expect(document.activeElement?.textContent).toContain("Import this file as the new dataset");
    expect(container.querySelector<HTMLFieldSetElement>(".fields")?.disabled).toBe(true);
    expect(buttons(container, NEXT)).toHaveLength(0);
    await press(container, "Cancel");
    expect(container.querySelector<HTMLFieldSetElement>(".fields")?.disabled).toBe(false);
    expect(document.activeElement?.textContent).toBe(NEXT);
    expect(fields(container).slice(1).map((one) => one.value)).toEqual(["grove", "trees", "The grove"]);
    await press(container, "Cancel");
    expect(document.activeElement?.textContent).toBe(ENTRY);
    expect(fields(container)).toEqual([]);
    shown.server.end();
  });

  it("is offered where there is no dataset yet", async () => {
    const shown = await page([]);
    expect(said(shown.container)).toContain(bare("No dataset."));
    expect(buttons(shown.container, ENTRY)).toHaveLength(1);
    await filled(shown.container);
    expect(buttons(shown.container, ACTIONS.import_dataset.send)).toHaveLength(1);
    shown.server.end();
  });

  // What ended it, whether a dataset may be there that the list lacks, and what is told of it.
  const ENDS: readonly (readonly [string, (page: Page) => void, boolean, string])[] = [
    ["made", () => undefined, true, TOLD.import_dataset.done],
    ["one was there", (one) => (one.made = () => reply(409, refusal("DATASET_EXISTS"))), true, TOLD.import_dataset.gone],
    ["its releases withdrawn", (one) => (one.made = () => reply(409, refusal("PROTECTION_LOST"))), true, WITHDRAWN],
    ["no place for it", (one) => (one.made = () => reply(503, refusal("LIMIT_EXCEEDED", { limit: { name: "concurrent_imports", max: 2 } }))), false, TOLD.import_dataset.refused],
    ["lost", (one) => (one.made = () => Promise.reject(new TypeError("Failed to fetch"))), true, TOLD.import_dataset.unknown],
    ["failed", (one) => (one.made = () => reply(500, refusal("INTERNAL_ERROR"))), true, TOLD.import_dataset.unknown],
    ["refused", (one) => (one.made = () => reply(422, refusal("UNPARSEABLE_SOURCE"))), false, TOLD.import_dataset.refused],
    ["its file refused", (one) => (one.upload = () => reply(413, refusal("LIMIT_EXCEEDED"))), false, TOLD.import_dataset.refused],
    ["its file lost", (one) => (one.upload = () => Promise.reject(new TypeError("Failed to fetch"))), false, "Nothing was imported"],
  ];

  it.each(ENDS)("%s: the list says whether it may lack a dataset, and offers another import only from one read since or one that is whole", async (_what, ends, lacks, told) => {
    const shown = await page();
    const { container } = shown;
    ends(shown);
    await filled(container);
    expect(behind(container)).toEqual([]);
    await press(container, ACTIONS.import_dataset.send);
    expect(said(container.querySelector(".fate") ?? document.body)).toContain(bare(told));
    expect(fields(container)).toEqual([]);
    expect(behind(container)).toEqual(lacks ? [BEHIND.list] : []);
    expect(buttons(container, ENTRY)).toHaveLength(lacks ? 0 : 1);
    // The person is at the notice, and is not taken back to the entry.
    expect(container.querySelector(".fate")?.contains(document.activeElement)).toBe(true);
    // Dismissed, it is no less behind.
    await press(container, "Dismiss this notice");
    expect(behind(container)).toEqual(lacks ? [BEHIND.list] : []);
    expect(rereads(container)).toHaveLength(1);
    await press(container, "Read again");
    expect(behind(container)).toEqual([]);
    expect(buttons(container, ENTRY)).toHaveLength(1);
    shown.server.end();
  });

  it("a list asked for while an import is out is behind it too, and once it has ended", async () => {
    const shown = await page();
    const { container } = shown;
    let answer: (response: Response) => void = () => undefined;
    shown.made = () =>
      new Promise((resolve) => {
        answer = resolve;
      });
    await filled(container);
    await press(container, ACTIONS.import_dataset.send);
    await press(container, "Read again");
    // Its end is what to wait for, and no reading of the list before that offers another.
    expect(BEHIND.sending).toBe("An import sent from this page has not ended yet, so this list may lack its dataset. Its notice above says what is known of it. Once it has ended, read the list again; another file can be imported from there.");
    expect([behind(container), buttons(container, ENTRY).length]).toEqual([[BEHIND.sending], 0]);
    await act(async () => {
      answer(reply(200, publishedJson("grove")));
      await Promise.resolve();
    });
    await settle();
    expect(said(container.querySelector(".fate") ?? document.body)).toContain(bare(TOLD.import_dataset.done));
    expect([behind(container), buttons(container, ENTRY).length]).toEqual([[BEHIND.list], 0]);
    await press(container, "Read again");
    expect([behind(container), buttons(container, ENTRY).length]).toEqual([[], 1]);
    shown.server.end();
  });

  it("an id that got a dataset after the list was read is the server's to refuse, and the page says so with the server's words", async () => {
    // Both are held against the real server too (`e2e/import-new.spec.ts`, D472).
    for (const [status, body, told, words, later] of [
      [409, refusal("DATASET_EXISTS"), TOLD.import_dataset.gone, "The server's words.", "a release of the dataset was published already"],
      [409, refusal("PROTECTION_LOST"), WITHDRAWN, "The server's words.", LOCKED_WITHDRAWN],
    ] as const) {
      const shown = await page([]);
      shown.made = () => reply(status, body);
      await filled(shown.container, { dataset: "orchard" });
      await press(shown.container, ACTIONS.import_dataset.send);
      expect(shown.posts).toHaveLength(2);
      const fate = said(shown.container.querySelector(".fate") ?? document.body);
      inOrder(fate, [told, words, AGAIN.dataset]);
      await act(async () => {
        operator.forget();
        await Promise.resolve();
      });
      await settle();
      expect(said(shown.container)).toContain(bare(later));
      shown.server.end();
    }
  });

  it("a lock takes the form, what was typed in it and the answer from the page", async () => {
    const shown = await page();
    const { container } = shown;
    shown.made = () => reply(200, publishedJson("zebra_crossing", { notes: [{ kind: "renamed", message: [{ data: "QUAGGA" }] }] }));
    await filled(container, { dataset: "zebra_crossing" });
    await press(container, ACTIONS.import_dataset.send);
    expect(container.textContent).toContain("QUAGGA");
    await act(async () => {
      operator.forget();
      await Promise.resolve();
    });
    await settle();
    expect(["QUAGGA", MANIFEST].map((text) => holding(container, text))).toEqual([0, 0]);
    expect(container.textContent).not.toContain("zebra");
    shown.server.end();
  });

  it("while an import is out nothing offers another", async () => {
    const shown = await page();
    shown.upload = never;
    await filled(shown.container);
    await press(shown.container, ACTIONS.import_dataset.send);
    expect(buttons(shown.container, ENTRY)).toHaveLength(0);
    expect(buttons(shown.container, ACTIONS.import_dataset.send)).toHaveLength(0);
    shown.server.end();
  });
});

describe("what the answer of an import says", () => {
  /** What the notice of an import says of its answer. */
  const answered = async (over: Readonly<Record<string, unknown>>): Promise<string> => {
    const shown = await page();
    shown.made = () => reply(200, publishedJson("grove", over));
    await filled(shown.container);
    await press(shown.container, ACTIONS.import_dataset.send);
    const text = said(shown.container.querySelector(".imported") ?? document.createElement("p"));
    shown.server.end();
    return text;
  };

  it("with nothing to tell, the release alone", async () => {
    expect(await answered({ notes_truncated: 0, proposers: { release: null, proposals: [], proposals_truncated: 0, skipped: [], truncated: 0 } })).toBe(bare(`Published as release @1 · manifest ${MANIFEST} The import report has no note.`));
  });

  it("what it leaves out is told, of the notes and of the skipped, each with the server's number; a proposer that failed, a name the core does not show and no reason, as such", async () => {
    const text = await answered({
      notes: [{ kind: "gap", message: [{ text: "Rows." }], count: 3 }],
      notes_truncated: 1200,
      proposers: { release: MANIFEST, proposals: [], skipped: [{ pack: "fruit", codes: [] }, { pack: "nuts", descriptor: "tab:a", pointer: { text: "a value too long" }, codes: ["ONE", "TWO"] }], truncated: 31 },
    });
    inOrder(text, ["The import report:", "Rows.", "Count: 3", "More of these, left out of this answer: 1200", "Proposals of the packs that were not recorded:", "fruit: the pack's proposer failed; why: no reason given", "nuts: tab:a a value too long; why: ONE, TWO", "More of these, left out of this answer: 31"]);
    expect(text).not.toContain(bare("The packs made proposals."));
  });

  it("the release the packs read is told where it is another than the one published, and no other time", async () => {
    const OTHER = "c".repeat(64);
    const ran = (release: string | null): Promise<string> => answered({ proposers: { release, proposals: [7], skipped: [] } });
    inOrder(await ran(OTHER), [`Published as release @1 · manifest ${MANIFEST}`, `The packs read another release than this one for their proposals: manifest ${OTHER}`, "The packs made proposals."]);
    for (const release of [MANIFEST, null]) {
      expect(await ran(release)).not.toContain(bare("another release"));
    }
  });

  it("many notes are shown a step at a time", async () => {
    const shown = await page();
    shown.made = () => reply(200, publishedJson("grove", { notes: Array.from({ length: 45 }, (_, index) => ({ kind: "renamed", message: [{ data: `note-${String(index)}.` }] })) }));
    await filled(shown.container);
    await press(shown.container, ACTIONS.import_dataset.send);
    const notes = (): number => shown.container.querySelectorAll(".imported .import-note").length;
    expect(notes()).toBe(20);
    await press(shown.container, "Show 20 more notes of the import report");
    await press(shown.container, "Show 20 more notes of the import report");
    expect(notes()).toBe(45);
    shown.server.end();
  });

  it("a long text of a proposal that was not recorded is whole in the page, whichever of its members it is", async () => {
    // Longer than a text is shown at first, by a mark at its end.
    const long = (what: string): string => `${"m".repeat(3000)}.${what}-end`;
    const shown = await page();
    shown.made = () => reply(200, publishedJson("grove", { proposers: { release: MANIFEST, proposals: [], skipped: [{ pack: long("pack"), descriptor: long("descriptor"), pointer: long("pointer"), codes: [long("code")] }] } }));
    await filled(shown.container);
    await press(shown.container, ACTIONS.import_dataset.send);
    const text = shown.container.querySelector(".imported")?.textContent ?? "";
    expect(["pack", "descriptor", "pointer", "code"].filter((what) => !text.includes(long(what)))).toEqual([]);
    shown.server.end();
  });

  it("a text of the answer that holds a line feed stands in a block of its own", async () => {
    const shown = await page();
    shown.made = () => reply(200, publishedJson("grove", { proposers: { release: MANIFEST, proposals: [], skipped: [{ pack: "fruit", descriptor: "tab:a\nPublished as release @9", codes: ["X"] }] } }));
    await filled(shown.container);
    await press(shown.container, ACTIONS.import_dataset.send);
    expect([...shown.container.querySelectorAll(".imported .block")].map((one) => one.textContent)).toEqual(["tab:a\nPublished as release @9"]);
    shown.server.end();
  });
});

describe("the words of the form", () => {
  it("each field says what it is for, in its own label", async () => {
    const one = await page();
    await press(one.container, ENTRY);
    expect([...one.container.querySelectorAll(".fields label")].map((label) => label.textContent)).toEqual([WORDS.file, WORDS.dataset, WORDS.original, WORDS.name]);
    expect(WORDS.original).toContain("Readers can see it");
    // The formats it names are the document's, in both places.
    const { components } = JSON.parse(readFileSync(path.join(import.meta.dirname, "../../../schemas/openapi.json"), "utf8")) as { components: { schemas: { Uploaded: { properties: { upload: { pattern: string } } } } } };
    const formats = /\(\?:([a-z|]+)\)\$$/u.exec(components.schemas.Uploaded.properties.upload.pattern)?.[1]?.split("|");
    expect(formats).toHaveLength(8);
    for (const words of [WORDS.file, NO_IMPORT.extension]) {
      expect([...words.matchAll(/\.([a-z]+)/gu)].map(([, extension]) => extension)).toEqual(formats);
    }
    one.server.end();
  });
});
