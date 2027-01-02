/**
 * What is said of a re-import once it was sent (D475): every sentence, written here from the plan's table and never from the
 * table held; what stands under it, each text of the server's or the person's as data and never in a command; and what is said
 * once the page has locked. The states are given as the seam would give them (`reimport-writes.test.ts` holds that they come so).
 *
 * Mutants, each killed here: a question told as a withdrawal; that something ends or moved, said where the server may ask for
 * another reason; an unknown one that does not say it may have been refused, or that tells an earlier release as this one's; the
 * release that was to be replaced left out, or shown where nothing is unknown; a name put into the command; the way given where the
 * server asks nothing; the refusals all at once.
 */
import { describe, expect, it, vi } from "vitest";

import { boxText } from "../../src/api/box";
import type { Fate, FateState } from "../../src/api/writes";
import { Fates, UNCHANGED } from "../../src/operator/Fate";
import { ASKS as LOCKED_ASKS, TOLD as LOCKED, UNCHANGED as LOCKED_UNCHANGED } from "../../src/operator/LockedFate";
import { REIMPORT } from "../../src/operator/Ways";
import { boxed, fixture, press } from "./operator-support";
import { render } from "./render";

const LIVE = vi.hoisted((): { fates: readonly unknown[] } => ({ fates: [] }));
vi.mock("../../src/api/writes", async (original) => {
  const real = await original<typeof import("../../src/api/writes")>();
  return { ...real, fates: { ...real.fates, live: () => LIVE.fates } };
});

const MANIFEST = `sha256:${"c".repeat(64)}`;
const ORIGINAL = "the $(trees).csv";
const NAME = "Ada's `orchard`";
const { label } = boxed("replaces", fixture("/operator/datasets/d/replaces"));
const fate = (state: FateState): Fate => ({ id: 1, operation: "reimport", dataset: boxText("orchard"), state, replaced: { label, release: boxText(MANIFEST) }, sent: { original: boxText(ORIGINAL), name: boxText(NAME) } });

const refusals = (count: number): Extract<FateState, { kind: "refused" }>["refusals"] =>
  Array.from({ length: count }, (_, at) => ({ code: boxText("CURATION_MOVED"), path: boxText(`/gives_up/settings/t_${String(at)}`), message: [], alternatives: [] }));
const refused = { kind: "refused", status: 409, refusals: refusals(1), retryAfter: null, gone: false } as const;

const COMPARE =
  "If it is the same, this may still be running, or have been refused, or never have arrived. You can send the file again from there: the server refuses it while one runs, and where nothing would change. If it is a later one, this one may have been published, or another operator's. If it is an earlier one, or there is none, that release was withdrawn since, and this one may have been published before that and withdrawn too.";
const SAYS: readonly (readonly [string, FateState, string])[] = [
  ["done", { kind: "done" }, "The file was imported, and its release is published: readers see it now. Read the dataset again to see it."],
  ["asks", { ...refused, asks: true }, "Nothing was published. The server asks about something that an operator set here, and this page cannot answer."],
  ["unchanged", { ...refused, unchanged: true }, "Nothing was published: this file gives the latest release again."],
  ["gone", { ...refused, gone: true }, "The server refused this, so nothing was published: the latest release is no longer the one this page showed, or there is none. Read the dataset again."],
  ["refused", refused, "The server refused this, so nothing was published. A file that reached the server stays there. To try again, choose it again."],
  ["unknown", { kind: "unknown", phase: "importing" }, `Nothing is known of this re-import. Read the dataset again, and compare its latest release with the one that was to be replaced, named below. ${COMPARE}`],
];

async function shown(state: FateState): Promise<HTMLElement> {
  LIVE.fates = [fate(state)];
  return (await render(<Fates onAgain={() => undefined} />)).container;
}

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
    expect([...(way?.querySelectorAll("p") ?? [])].map((line) => line.textContent)).toEqual([
      "If the file is right, answer there. If not, correct it and choose it again. The command line does not go on from here. It asks the same again where the file and both names are the same, and it publishes at once if the server has nothing to ask.",
      REIMPORT.command,
      "What stands in each place. A value with a space or another sign that the shell reads is to be quoted there; this page quotes none.",
      `<file name>: ${ORIGINAL}`,
      `<dataset's name>: ${NAME}`,
      `<manifest>: ${MANIFEST}`,
      "<dataset>: orchard",
    ]);
    const data = [...(way?.querySelectorAll("bdi") ?? [])].map((one) => one.textContent);
    expect(data).toEqual([ORIGINAL, NAME, MANIFEST, "orchard"]);
  });

  it("the refusals, twenty at a time", async () => {
    const container = await shown({ ...refused, asks: true, refusals: refusals(45) });
    const counts = [container.querySelectorAll(".refusal").length];
    for (const more of [1, 2]) {
      await press(container, "Show 20 more refusals");
      counts.push(container.querySelectorAll(".refusal").length);
      expect(container.textContent.includes("More entries follow")).toBe(more === 1);
    }
    expect(counts).toEqual([20, 40, 45]);
  });
});

describe("once the page has locked", () => {
  it("the same in fixed words, without the release", () => {
    const AFTER = `Read the dataset after unlocking, and compare its latest release with the one that was latest when you sent this. ${COMPARE}`;
    expect({ ...LOCKED.reimport, asks: LOCKED_ASKS, unchanged: LOCKED_UNCHANGED }).toEqual({
      interrupted: `A re-import was out when the page locked, and nothing is known of it. ${AFTER}`,
      unknown: `Nothing is known of a re-import sent before this page locked. ${AFTER}`,
      done: "A re-import sent before this page locked was made: its release is published, and readers see it.",
      refused: "The server refused a re-import sent before this page locked, so nothing was published. A file that reached the server stays there.",
      gone: "The server refused a re-import sent before this page locked, so nothing was published: the latest release was no longer the one this page showed, or there was none.",
      "not-made": "Nothing was published: this page's request was refused before the server did anything. A file that reached the server stays there.",
      unsent: "A re-import was not sent: this page locked first. Nothing was published.",
      asks: "The server refused a re-import sent before this page locked, so nothing was published: it asks about something that an operator set here, and this page cannot answer. To answer, send the file from the command line (aibi reimport).",
      unchanged: "The server refused a re-import sent before this page locked, so nothing was published: the file gave the latest release again.",
    });
    expect(UNCHANGED).not.toContain("withdrawn");
  });
});
