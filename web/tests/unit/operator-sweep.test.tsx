/**
 * The operator screens' injection sweep (D462, D428, A6): every string of each of the three answers, one
 * at a time, replaced by every hostile text, on every screen that shows the answer. The answers are of the
 * test's own, with one entry of each kind and every optional member present, so that each position the
 * server can put a text at is there; the count of positions is written here.
 *
 * Mutants: a position shown raw through a title or an attribute; a kind, status or evidence shown by the
 * page's own opening of a box; a proposal's or a note's member missed by the sweep (the counts); a text
 * with a line feed shown in the page's own line at any one position, or a word of the page in its block;
 * evidence or a message in a block only where it holds a line feed; a block with no name for a screen
 * reader; an id, a pointer or a manifest cut, or any other text of the answers' shown whole.
 */
import { describe, expect, it } from "vitest";

import type { ReadAnswer } from "../../src/api/reads";
import { Dataset, Datasets, Session } from "../../src/operator/Datasets";
import { Queue } from "../../src/operator/Queue";
import { HOSTILE, leafSweep, leavesOf, type Row } from "./injection";
import { boxed, queueJson } from "./operator-support";
import { render } from "./render";
import { walksEveryPlace } from "./time";

walksEveryPlace();

const OWN = ["P", "DIV", "H3", "SECTION", "BUTTON"];
const CLASSES = ["latest", "status", "string", "word", "key", "number", "stale", "rest", "block", "suppressed", "not-shown", "not-estimable"];
const SHA = `sha256:${"a".repeat(64)}`;

const STATE = { dataset: "d", latest: 2, labels: [{ label: 1, manifest: SHA, status: "withdrawn" }, { label: 2, manifest: SHA, status: "published" }], session: { session: 3, base: SHA, draft: SHA, opened_by: "operator:Ada" } };
const VALUE = { list: ["one", 2, null, true], map: { inner: "two" }, text: "three" };
const QUEUE = queueJson({
  fields: [{ descriptor: "t", kind: "table", pointer: "/fields/role", status: "proposed", by: "importer:x@1", at: "T0", evidence: "seen", value: VALUE }],
  undeclared: [{ descriptor: "c", kind: "coverage", pointer: "" }],
  proposals: [{ id: 1, descriptor: "t", pointer: "/fields/role", value: VALUE, remove: false, proposer: "agent:x", evidence: "read", at: "T1", release: SHA, stale: true, accepted_in_draft: true }],
  notes: [{ kind: "gap", subject: "t", message: [{ text: "Rows of " }, { data: "visits" }], count: null, not_estimable: { "/count": "suppressed" }, reference: "stat:x", rows: [1, 2] }],
  truncated: 1,
});

/** A sentinel shown at the position or not: which strings of an answer a screen shows. */
async function shownAt<T>(value: T, make: (value: T) => React.ReactElement): Promise<string[]> {
  const SENTINEL: Row = { name: "a sentinel", text: "SENTINEL-7", raw: false };
  const shown: string[] = [];
  await leafSweep(value, make, OWN, CLASSES, [SENTINEL], (at, row, container) => {
    if (container.textContent.includes(row.text)) {
      shown.push(at.join("/"));
    }
    return [];
  });
  return shown;
}

describe("no text of an operator's answer is ever more than text", () => {
  it("the list of datasets", async () => {
    const answer: ReadAnswer<"datasets"> = boxed("datasets", JSON.stringify({ datasets: [STATE] }));
    const swept = await leafSweep(answer, (value) => <Datasets answer={value} unlisted={null} onOpen={() => undefined} />, OWN, CLASSES, HOSTILE);
    expect(swept.problems).toEqual([]);
    expect(swept.leaves).toBe(8);
    // The session's base and draft are the only texts the list does not show.
    expect((await shownAt(answer, (value) => <Datasets answer={value} unlisted={null} onOpen={() => undefined} />)).sort()).toEqual(
      ["dataset", "labels/0/manifest", "labels/0/status", "labels/1/manifest", "labels/1/status", "session/opened_by"].map((at) => `datasets/0/${at}`),
    );
  });

  it("a dataset's state, and its session beside a queue", async () => {
    const state = boxed("dataset_state", JSON.stringify(STATE));
    for (const make of [(value: typeof state) => <Dataset state={value} onQueue={() => undefined} onQueueAt={() => undefined} onChanges={() => undefined} onHolds={() => undefined} onReimport={() => undefined} />, (value: typeof state) => <Session state={value} />]) {
      const swept = await leafSweep(state, make, OWN, CLASSES, HOSTILE);
      expect(swept.problems).toEqual([]);
      expect(swept.leaves).toBe(8);
    }
  });

  it("the curation queue, its four sections", { timeout: 120_000 }, async () => {
    const answer = boxed("queue", QUEUE);
    const make = (value: typeof answer) => <Queue onDescriptor={() => undefined} answer={value} asOf beside={null} onAccept={() => undefined} />;
    const swept = await leafSweep(answer, make, OWN, CLASSES, HOSTILE);
    expect(swept.problems).toEqual([]);
    // 2 of the queue's; a field's 7 and its value's 7; 3 undeclared; a proposal's 6 and its value's 7; a note's 7.
    expect(swept.leaves).toBe(2 + 14 + 3 + 13 + 7);
    const shown = new Set(await shownAt(answer, make));
    const every = leavesOf(answer).map((at) => at.join("/"));
    // Every text is shown but a note's statistic reference (R84) and the pointer its reason is under.
    expect(every.filter((at) => !shown.has(at))).toEqual(["notes/0/not_estimable/#key0", "notes/0/reference"]);
  });
});

/** A text that spells the page's own lines, with line feeds between them. */
const SPOOF: Row = { name: "a spoof", text: "Seen\n\naccepted in the open draft, not published\n\nproposed by operator:Ada at T9 · proposal 2\n\nremoves the whole descriptor", raw: false };

/** Where each string that holds line feeds stands: `block`, alone in one; `message`, in a message's, with
 * the message's other segments; `line`, among the page's words; and whether each is marked as data. */
async function placesOf<T>(value: T, make: (value: T) => React.ReactElement): Promise<Map<string, string>> {
  const places = new Map<string, string>();
  await leafSweep(value, make, OWN, CLASSES, [SPOOF], (at, row, container) => {
    const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT);
    const found = new Set<string>();
    for (let node = walker.nextNode(); node !== null; node = walker.nextNode()) {
      if (node.nodeValue?.includes(row.text) === true) {
        const block = node.parentElement?.closest(".block") ?? null;
        const data = node.parentElement?.closest("bdi.data") === null ? "" : " data";
        found.add(`${block === null ? "line" : block.textContent === row.text ? "block" : block.textContent === `Rows of ${row.text}` || block.textContent === `${row.text}visits` ? "message" : `a block with other words: ${block.textContent}`}${data}`);
      }
    }
    places.set(at.join("/"), [...found].join(", "));
    return [];
  });
  return places;
}

describe("a text with line feeds never stands in a line of the page's", () => {
  it("each string of the three answers that is shown stands in a block of its own, with no word of the page in it", async () => {
    const list = boxed("datasets", JSON.stringify({ datasets: [STATE] }));
    const state = boxed("dataset_state", JSON.stringify(STATE));
    const queue = boxed("queue", QUEUE);
    const places = [
      ...(await placesOf(list, (value) => <Datasets answer={value} unlisted={null} onOpen={() => undefined} />)),
      ...(await placesOf(state, (value) => <Dataset state={value} onQueue={() => undefined} onQueueAt={() => undefined} onChanges={() => undefined} onHolds={() => undefined} onReimport={() => undefined} />)),
      ...(await placesOf(state, (value) => <Session state={value} />)),
      ...(await placesOf(queue, (value) => <Queue onDescriptor={() => undefined} answer={value} asOf beside={null} onAccept={() => undefined} />)),
    ];
    const shown = places.filter(([, where]) => where !== "");
    expect(shown.length).toBe(6 + 6 + 1 + 37);
    // A note's message is one text of the server's: its words in the message's block, unmarked, its data marked.
    // The reason a count is not given is the document's own closed list, shown by the shared layout.
    const others = new Map([
      ["notes/0/message/0/text", "message"],
      ["notes/0/message/1/data", "message data"],
      ["notes/0/not_estimable/#val0", "line data"],
    ]);
    expect(shown.filter(([at, where]) => where !== (others.get(at) ?? "block data"))).toEqual([]);
  });

  it("evidence and a note's message stand in a block of their own whatever they hold", async () => {
    // The answers' own texts here have no line feed; what else has none stands in the page's lines.
    const page = await render(<Queue onDescriptor={() => undefined} answer={boxed("queue", QUEUE)} asOf beside={null} onAccept={() => undefined} />);
    const blocks = [...page.container.querySelectorAll(".block")];
    expect(blocks.map((block) => block.textContent)).toEqual(["seen", "read", "Rows of visits"]);
    // A screen reader speaks no border: each is a group, named by whose words are in it.
    expect(blocks.map((block) => `${block.getAttribute("role") ?? ""}: ${block.getAttribute("aria-label") ?? ""}`)).toEqual(["group: text from the data", "group: text from the data", "group: message with text from the data"]);
    page.unmount();
  });
});

describe("what is shown whole and what is cut", () => {
  it("cuts every text of the three answers at 2,000 code points but ids, pointers, manifests and a message's segments", async () => {
    const LONG: Row = { name: "2,001 characters", text: `${"L".repeat(2000)}~`, raw: false };
    /** Each position that shows the text, and whether all of it, or its first 2,000 characters and the cut's mark. */
    const lengthsOf = async <T,>(value: T, make: (value: T) => React.ReactElement): Promise<string[]> => {
      const lengths: string[] = [];
      await leafSweep(value, make, OWN, CLASSES, [LONG], (at, row, container) => {
        const texts = [...container.querySelectorAll("bdi.data")].map(({ textContent }) => textContent).filter((text) => text.includes("LL"));
        const words = texts.length === 0 && container.textContent.includes("LL") ? [container.textContent.includes(row.text) ? "words whole" : "words cut"] : [];
        const found = new Set([...words, ...texts.map((text) => (text === row.text ? "whole" : text === `${row.text.slice(0, -1)}…` ? "cut" : `another length: ${String(text.length)}`))]);
        if (found.size > 0) {
          lengths.push(`${at.join("/")}: ${[...found].join(", ")}`);
        }
        return [];
      });
      return lengths;
    };
    const list = boxed("datasets", JSON.stringify({ datasets: [STATE] }));
    const state = boxed("dataset_state", JSON.stringify(STATE));
    const queue = boxed("queue", QUEUE);
    const STATE_SHOWN = ["dataset: whole", "labels/0/manifest: whole", "labels/0/status: cut", "labels/1/manifest: whole", "labels/1/status: cut", "session/opened_by: cut"];
    expect(await lengthsOf(list, (value) => <Datasets answer={value} unlisted={null} onOpen={() => undefined} />)).toEqual(STATE_SHOWN.map((at) => `datasets/0/${at}`));
    expect(await lengthsOf(state, (value) => <Dataset state={value} onQueue={() => undefined} onQueueAt={() => undefined} onChanges={() => undefined} onHolds={() => undefined} onReimport={() => undefined} />)).toEqual(STATE_SHOWN);
    expect(await lengthsOf(state, (value) => <Session state={value} />)).toEqual(["session/opened_by: cut"]);
    const shown = await lengthsOf(queue, (value) => <Queue onDescriptor={() => undefined} answer={value} asOf beside={null} onAccept={() => undefined} />);
    // Every position the queue shows (the same as the spoof's above), and those of them that are whole.
    expect(shown).toHaveLength(37);
    expect(shown.filter((one) => !one.endsWith(": cut")).sort()).toEqual(
      [
        ...["dataset", "release", "fields/0/descriptor", "fields/0/pointer", "undeclared/0/descriptor", "undeclared/0/pointer", "proposals/0/descriptor", "proposals/0/pointer", "proposals/0/release", "notes/0/message/1/data"].map((at) => `${at}: whole`),
        "notes/0/message/0/text: words whole",
      ].sort(),
    );
  });
});
