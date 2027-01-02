/**
 * What is said of a re-import once it was sent (D475): every sentence, written here from the plan's table and never from the
 * table held; what stands under it, each text of the server's or the person's as data and never in a command; and what is said
 * once the page has locked. The states are given as the seam would give them (`reimport-writes.test.ts` holds that they come so).
 *
 * Mutants, each killed here: a question told as a withdrawal; that something ends or moved, said where the server may ask for
 * another reason; an unknown one that does not say it may have been refused, or that tells an earlier release as this one's; the
 * release that was to be replaced left out, or shown where nothing is unknown; a name put into the command; the way given where the
 * server asks nothing; the refusals all at once, of any code; a name's escape shown as the name, or a space at its end not told; a
 * long name cut; a part of the confirmation under another's words; a state told after a lock in another's.
 *
 * What the comparison with the latest release says is held in `fate-orders.test.ts`, against the orders of events.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { boxText } from "../../src/api/box";
import { operator } from "../../src/api/operator";
import { readReplaces } from "../../src/api/reads";
import { idOf } from "../../src/api/text";
import { type Fate, type FateState, type PastFate, prepareReimport } from "../../src/api/writes";
import { Fates, UNCHANGED } from "../../src/operator/Fate";
import { ASKS as LOCKED_ASKS, COMPARE, EARLY as LOCKED_EARLY, LockedFates, TOLD as LOCKED, UNCHANGED as LOCKED_UNCHANGED } from "../../src/operator/LockedFate";
import { Sure } from "../../src/operator/Sure";
import { CLI_FILE } from "../../src/operator/Ways";
import { boxed, fixture, press, reply, sentName, server, TOKEN } from "./operator-support";
import { render } from "./render";

const LIVE = vi.hoisted((): { fates: readonly unknown[]; past: readonly unknown[] } => ({ fates: [], past: [] }));
vi.mock("../../src/api/writes", async (original) => {
  const real = await original<typeof import("../../src/api/writes")>();
  return { ...real, fates: { ...real.fates, live: () => LIVE.fates, past: () => LIVE.past } };
});

const MANIFEST = `sha256:${"c".repeat(64)}`;
const ORIGINAL = "the $(trees).csv";
const NAME = "Ada's `orchard`";
const { label } = boxed("replaces", fixture("/operator/datasets/d/replaces"));
const fate = (state: FateState, original = ORIGINAL, name = NAME): Fate => ({ id: 1, operation: "reimport", dataset: boxText("orchard"), state, replaced: { label, release: boxText(MANIFEST) }, sent: { original: sentName(original), name: sentName(name) } });

const refusals = (count: number): Extract<FateState, { kind: "refused" }>["refusals"] =>
  Array.from({ length: count }, (_, at) => ({ code: boxText("CURATION_MOVED"), path: boxText(`/gives_up/settings/t_${String(at)}`), message: [], alternatives: [] }));
const refused = { kind: "refused", status: 409, refusals: refusals(1), retryAfter: null, gone: false } as const;

const SAYS: readonly (readonly [string, FateState, string])[] = [
  ["done", { kind: "done" }, "The file was imported, and its release is published: readers see it now. Read the dataset again to see it."],
  ["asks", { ...refused, asks: true }, "Nothing was published. The server asks about something that an operator set here, and this page cannot answer."],
  ["unchanged", { ...refused, unchanged: true }, "Nothing was published: this file gives the latest release again."],
  ["gone", { ...refused, gone: true }, "The server refused this, so nothing was published: the latest release is no longer the one this page showed, or there is none. Read the dataset again."],
  ["refused", refused, "The server refused this, so nothing was published. A file that reached the server can stay there. To try again, choose it again."],
  ["unknown", { kind: "unknown", phase: "importing" }, `Nothing is known of this re-import. Read the dataset again, and compare its latest release with the one that was to be replaced, named below. ${COMPARE}`],
];

async function shown(state: FateState): Promise<HTMLElement> {
  LIVE.fates = [fate(state)];
  return (await render(<Fates onAgain={() => undefined} />)).container;
}

const PLACES =
  "What stands in each place. A value with a space or another sign that the shell reads is to be quoted there; this page quotes none. Where a line says that characters are shown as escapes, give each character itself and not its escape.";
const ESCAPES = "This text has characters that may not be drawn, or may look like others. They are shown as escapes here.";
/** What stands in a way, line by line. */
const lines = (way: Element | null): readonly string[] => [...(way?.children ?? [])].map((line) => line.textContent);

describe("the notice of a re-import", () => {
  it.each(SAYS)("%s: its words, and under them the release it was to replace where nothing is known, and the way where the server asks", async (word, state, line) => {
    const container = await shown(state);
    expect(container.querySelector('[role="status"]')?.textContent).toBe(line);
    expect(container.querySelector("legend")?.textContent.replaceAll(/\s+/gu, " ").trim()).toBe("Re-import of the dataset orchard");
    expect(container.textContent.includes("The release that was to be replaced:")).toBe(word === "unknown");
    expect(container.textContent.includes("aibi ")).toBe(word === "asks");
    expect([...container.querySelectorAll("button")].map((button) => button.textContent)).toEqual(["Read the dataset again", "Dismiss this notice"]);
  });

  it("one whose file was being sent names no release: nothing was imported", async () => {
    const container = await shown({ kind: "unknown", phase: "uploading" });
    expect(container.textContent).toContain("Nothing was imported");
    expect(container.textContent).not.toContain(MANIFEST);
  });

  it("the way: a command with places, and each value beside it as data, none of them in the command", async () => {
    const container = await shown({ ...refused, asks: true });
    const way = container.querySelector(".way");
    expect(way?.querySelector(".command")?.textContent).toBe("aibi reimport --upload --original-name=<file name> --name=<dataset's name> --expected=<manifest> -- <dataset> <file>");
    expect(lines(way)).toEqual([
      "If the file is right, answer there. If not, correct it and choose it again. The command line does not go on from here. It asks the same again where the file and both names are the same, and it publishes at once if the server has nothing to ask.",
      CLI_FILE.reimport,
      PLACES,
      `<file name>: ${ORIGINAL}`,
      `<dataset's name>: ${NAME}`,
      `<manifest>: ${MANIFEST}`,
      "<dataset>: orchard",
      "<file>: the same file, where it is on this computer. Its name there can be another; its ending cannot.",
    ]);
    const data = [...(way?.querySelectorAll("bdi") ?? [])].map((one) => one.textContent);
    expect(data).toEqual([ORIGINAL, NAME, MANIFEST, "orchard"]);
  });

  it.each([
    ["a character that may not be drawn, as its escape", "a\u202eb\u00a0c.csv", "a\\u202eb\\xa0c.csv", [ESCAPES]],
    ["a space at its end", "the trees ", "the trees ", ["It begins or ends with a space, a tab or a line break, which is part of it."]],
    ["nothing but a space", " ", " ", ["It is nothing but spaces, tabs or line breaks, which are part of it."]],
    ["the characters of an escape", "a\\u202eb.csv", "a\\u202eb.csv", ["It has, as plain characters, what this page writes for a character that may not be drawn (such as \\u200b). These are plain characters, to be given as they are."]],
  ])("a name with %s, in each of the two places: every character of it is told", async (_what, name, drawn, notes) => {
    for (const [given, at] of [[{ original: name, name: NAME }, 0], [{ original: ORIGINAL, name }, 1]] as const) {
      LIVE.fates = [fate({ ...refused, asks: true }, given.original, given.name)];
      const notice = await render(<Fates onAgain={() => undefined} />);
      const way = notice.container.querySelector(".way");
      expect(way?.querySelectorAll("bdi").item(at).textContent).toBe(drawn);
      expect(way?.querySelectorAll("bdi").item(1 - at).textContent).toBe([ORIGINAL, NAME][1 - at]);
      expect([...(way?.querySelectorAll(".note") ?? [])].map((line) => line.textContent)).toEqual(notes);
      expect(lines(way)).toContain(PLACES);
      notice.unmount();
    }
  });

  it("a long name is whole: neither cut nor said to go on", async () => {
    const name = `${"a b".repeat(1_500)}.csv`;
    LIVE.fates = [fate({ ...refused, asks: true }, name)];
    const { container } = await render(<Fates onAgain={() => undefined} />);
    const box = container.querySelector(".way .scrolls");
    expect([box?.textContent, box?.getAttribute("aria-label")]).toEqual([name, "the whole text, in a box that scrolls"]);
  });

  it.each([["asked about", { asks: true }], ["of any other code", {}]] as const)("the refusals %s, twenty at a time", async (_what, over) => {
    const container = await shown({ ...refused, ...over, refusals: refusals(45) });
    const counts = [container.querySelectorAll(".refusal").length];
    for (const more of [1, 2]) {
      await press(container, "Show 20 more refusals");
      counts.push(container.querySelectorAll(".refusal").length);
      expect(container.textContent.includes("More entries follow")).toBe(more === 1);
    }
    expect(counts).toEqual([20, 40, 45]);
  });
});

/** The page's own text of each element, a line for each that stands in one. */
const lineOf = (element: Element): string => element.textContent.replaceAll(/\s+/gu, " ").trim();

describe("the confirmation of a re-import", () => {
  it("writes out each thing that is replaced, held and sent, under what it is", async () => {
    const page = server();
    page.answer = () =>
      reply(
        200,
        JSON.stringify({
          dataset: "orchard",
          label: 2,
          release: MANIFEST,
          label_held: { value: "The label", status: "asserted" },
          name_held: { value: "The name", status: "imported" },
          name: "The sent name",
          min_cell_count: 5,
          allow_row_ids: false,
          importers: ["aibi.files"],
          curated: 1,
          tables: [
            { id: "trees", label: "My trees", kind: "file", original_name: "old.csv", name: "the trees", withheld: true, curated: 2 },
            { id: "visits", label: "My visits", kind: "file", original_name: "visits.csv", name: null, withheld: false, curated: 0 },
          ],
        }),
      );
    await act(async () => {
      await operator.unlock(TOKEN, "Ada");
    });
    const id = idOf(boxText("orchard"));
    const read = id === null ? null : await readReplaces(id);
    const made = read?.kind === "ok" ? prepareReimport(read.value, new File(["a"], "mine (1).csv"), "mine.csv") : null;
    if (made === null || "kind" in made) {
      throw new Error("not offered");
    }
    const sure = await render(<Sure prepared={made} onClose={() => undefined} />);
    const { container } = sure;
    expect([...container.querySelectorAll("section")].map((part) => [part.querySelector(".title")?.textContent, ...[...part.querySelectorAll(".item:not(.one)")].map(lineOf)])).toEqual([
      ["Where", "Dataset: orchard"],
      [
        "The release it replaces",
        "The latest published release: @2",
        `That release's manifest: ${MANIFEST}`,
        "The dataset's label: The label",
        "The dataset's name: The name",
        "min_cell_count, as the dataset sets it: 5",
        "Row ids: not allowed",
      ],
      [
        "The tables of that release",
        ...["Table: trees", "Its label: My trees", "The name it is found again by: the trees", "Its rows: set to be withheld (withhold_under_k)"],
        ...["Table: visits", "Its label: My visits", "The name it is found again by: none", "Its rows: not set to be withheld"],
      ],
      [
        "The file",
        "The file you chose: mine (1).csv",
        "Size: 1 bytes",
        "Read as: csv",
        "Its name, as the server is given it: mine.csv",
        "The dataset gets one table, which takes this name. Readers see it.",
        "Name of the dataset: The sent name",
      ],
      [
        "What this does",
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
        "It is recorded as made by: Ada",
      ],
    ]);
    expect([...container.querySelectorAll("button")].map(lineOf)).toEqual(["Send the file and publish it as the next release", "Cancel"]);
    sure.unmount();
    page.end();
  });
});

describe("once the page has locked", () => {
  it.each([
    ["asks", undefined, LOCKED_ASKS],
    ["unchanged", undefined, LOCKED_UNCHANGED],
    ["gone", undefined, LOCKED.reimport.gone],
    ["refused", undefined, LOCKED.reimport.refused],
    ["done", undefined, LOCKED.reimport.done],
    ["not-made", undefined, LOCKED.reimport["not-made"]],
    ["unsent", undefined, LOCKED.reimport.unsent],
    ["interrupted", "importing", LOCKED.reimport.interrupted],
    ["unknown", "importing", LOCKED.reimport.unknown],
    ["interrupted", "uploading", LOCKED_EARLY.uploading],
    ["unknown", "uploading", LOCKED_EARLY.uploading],
    ["interrupted", "uploaded", LOCKED_EARLY.uploaded],
    ["unknown", "changed", LOCKED_EARLY.changed],
  ] as const satisfies readonly (readonly [PastFate["state"], PastFate["phase"], string])[])("one that ended as %s (%s) is told in the words of that", async (state, phase, line) => {
    LIVE.past = [{ id: 1, operation: "reimport", state, ...(phase === undefined ? {} : { phase }) } satisfies PastFate];
    const notice = await render(<LockedFates />);
    expect([...notice.container.querySelectorAll(".fate > p:first-child")].map((one) => one.textContent)).toEqual([line]);
    notice.unmount();
    LIVE.past = [];
  });

  it("the same in fixed words, without the release", () => {
    const AFTER = `Read the dataset after unlocking, and compare its latest release with the one that was latest when you sent this. ${COMPARE}`;
    expect({ ...LOCKED.reimport, asks: LOCKED_ASKS, unchanged: LOCKED_UNCHANGED }).toEqual({
      interrupted: `A re-import was out when the page locked, and nothing is known of it. ${AFTER}`,
      unknown: `Nothing is known of a re-import sent before this page locked. ${AFTER}`,
      done: "A re-import sent before this page locked was made: its release is published, and readers see it.",
      refused: "The server refused a re-import sent before this page locked, so nothing was published. A file that reached the server can stay there.",
      gone: "The server refused a re-import sent before this page locked, so nothing was published: the latest release was no longer the one this page showed, or there was none.",
      "not-made": "Nothing was published: this page's request was refused before the server did anything. A file that reached the server can stay there.",
      unsent: "A re-import was not sent: this page locked first. Nothing was published.",
      asks: "The server refused a re-import sent before this page locked, so nothing was published: it asks about something that an operator set here, and this page cannot answer. To answer, unlock, read the dataset and send the file from here again: the notice then says how.",
      unchanged: "The server refused a re-import sent before this page locked, so nothing was published: the file gave the latest release again.",
    });
    expect(UNCHANGED).not.toContain("withdrawn");
  });
});
