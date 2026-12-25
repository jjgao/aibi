/**
 * The operator screens' injection sweep (D462, D428, A6): every string of each of the three answers, one
 * at a time, replaced by every hostile text, on every screen that shows the answer. The answers are of the
 * test's own, with one entry of each kind and every optional member present, so that each position the
 * server can put a text at is there; the count of positions is written here.
 *
 * Mutants: a position shown raw through a title or an attribute; a kind, status or evidence shown by the
 * page's own opening of a box; a proposal's or a note's member missed by the sweep (the counts).
 */
import { describe, expect, it } from "vitest";

import type { ReadAnswer } from "../../src/api/reads";
import { Dataset, Datasets, Session } from "../../src/operator/Datasets";
import { Queue } from "../../src/operator/Queue";
import { HOSTILE, leafSweep, leavesOf, type Row } from "./injection";
import { boxed, queueJson } from "./operator-support";

const OWN = ["P", "DIV", "H3", "SECTION", "BUTTON"];
const CLASSES = ["latest", "status", "string", "word", "key", "number", "stale", "rest", "suppressed", "not-shown", "not-estimable"];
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
    const swept = await leafSweep(answer, (value) => <Datasets answer={value} onOpen={() => undefined} />, OWN, CLASSES, HOSTILE);
    expect(swept.problems).toEqual([]);
    expect(swept.leaves).toBe(8);
    // The session's base and draft are the only texts the list does not show.
    expect((await shownAt(answer, (value) => <Datasets answer={value} onOpen={() => undefined} />)).sort()).toEqual(
      ["dataset", "labels/0/manifest", "labels/0/status", "labels/1/manifest", "labels/1/status", "session/opened_by"].map((at) => `datasets/0/${at}`),
    );
  });

  it("a dataset's state, and its session beside a queue", async () => {
    const state = boxed("dataset_state", JSON.stringify(STATE));
    for (const make of [(value: typeof state) => <Dataset state={value} onQueue={() => undefined} onQueueAt={() => undefined} />, (value: typeof state) => <Session state={value} />]) {
      const swept = await leafSweep(state, make, OWN, CLASSES, HOSTILE);
      expect(swept.problems).toEqual([]);
      expect(swept.leaves).toBe(8);
    }
  });

  it("the curation queue, its four sections", async () => {
    const answer = boxed("queue", QUEUE);
    const make = (value: typeof answer) => <Queue answer={value} asOf />;
    const swept = await leafSweep(answer, make, OWN, CLASSES, HOSTILE);
    expect(swept.problems).toEqual([]);
    // 2 of the queue's; a field's 7 and its value's 7; 3 undeclared; a proposal's 6 and its value's 7; a note's 7.
    expect(swept.leaves).toBe(2 + 14 + 3 + 13 + 7);
    const shown = new Set(await shownAt(answer, make));
    const every = leavesOf(answer).map((at) => at.join("/"));
    // Every text is shown but a note's statistic reference (R84) and the pointer its reason is under.
    expect(every.filter((at) => !shown.has(at))).toEqual(["notes/0/not_estimable/#key0", "notes/0/reference"]);
  }, 60_000);
});
