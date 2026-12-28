/**
 * What a step of the operator screens costs the page (D462): the DOM nodes of the worst entry of each kind
 * the server can send, a step of them, and a queue's first screen, all four sections, against the plan's
 * bounds (400,000 and 1,100,000 nodes). The worst texts alternate a code point the visible form escapes
 * with one it does not, so that every one of them is a node of its own; their lengths are the server's
 * limits, written here (`core/schema/limits.py`): a note's message 10,000 code points in at most 64
 * segments, a pointer 4,096, an operator's name 200; an evidence and a subject have none that the page may
 * rely on, and are cut at 2,000. What nobody declared is of a fixed list of the server's (D250), so its
 * pointer is no text from data. The worst JSON value is looked for over a family of shapes at and around
 * its three bounds.
 *
 * Mutants: 40 entries a step; a message shown a node a character; a JSON value's text budget of its own for
 * each text, or none; its values unbounded; the evidence whole.
 */
import type { ReactElement } from "react";
import { describe, expect, it } from "vitest";

import { Queue } from "../../src/operator/Queue";
import { boxed, queueJson } from "./operator-support";
import { render } from "./render";

/** `points` code points, every other one escaped: the most nodes a text of its length makes. */
const hostile = (points: number): string => "\u202ea".repeat(Math.ceil(points / 2)).slice(0, points);

const SHA = `sha256:${"a".repeat(64)}`;
const POINTER = `/${hostile(4095)}`;
const BY = `operator:${"\u00ad\u00e9".repeat(100)}`;
const LONG = hostile(20_000);

/** Values at and around the bounds: many small texts or members, then a text that begins at the last
 * code point it may; and each bound alone. */
const VALUES: readonly unknown[] = [
  LONG,
  [hostile(1999), LONG, LONG],
  ...[1, 2, 9, 18, 19, 20].flatMap((each): unknown[] => [
    [...Array.from({ length: 197 }, () => hostile(each)), LONG, LONG],
    [...Array.from({ length: Math.floor(1999 / each) }, () => hostile(each)), LONG, LONG],
    Object.fromEntries([...Array.from({ length: 99 }, (_, index) => [`${String(index).padStart(3, "0")}${hostile(each)}`, hostile(each)]), [`~${LONG}`, LONG]]),
    Object.fromEntries([...Array.from({ length: 198 }, (_, index) => [`${hostile(Math.max(1, each - 3))}${String(index).padStart(3, "0")}`, true]), [`~${LONG}`, LONG]]),
  ]),
  Array.from({ length: 300 }, (): unknown => []),
  Array.from({ length: 300 }, () => 12_345_678.9),
  Array.from({ length: 40 }, () => [[[[[[["x"]]]]]]]),
];

const FIELD = { descriptor: "t", kind: "table", pointer: POINTER, status: "imported_default", by: BY, at: "T0", evidence: LONG };
const PROPOSAL = { id: 9_007_199_254_740_991, descriptor: "t", pointer: POINTER, remove: false, proposer: BY, evidence: LONG, at: "T1", release: SHA, stale: true, accepted_in_draft: true };
const NOTE = { kind: "assumed", subject: LONG, count: 9_007_199_254_740_991, rows: Array.from({ length: 5 }, () => 9_007_199_254_740_991) };
/** The message whole, and as many segments of it as a note may have, each a node or more of its own. */
const MESSAGES = [[{ data: hostile(10_000) }], [{ text: hostile(10_000) }], Array.from({ length: 64 }, (_, index) => (index % 2 === 0 ? { data: hostile(156) } : { text: hostile(156) }))];

function nodesOf(container: Element): number {
  const walker = document.createTreeWalker(container);
  let found = 0;
  while (walker.nextNode() !== null) {
    found += 1;
  }
  return found;
}

/** The nodes a tree makes. */
async function nodes(element: ReactElement): Promise<number> {
  const page = await render(element);
  const found = nodesOf(page.container);
  page.unmount();
  return found;
}

type Name = "fields" | "undeclared" | "proposals" | "notes";
const queue = (parts: { readonly [K in Name]?: readonly unknown[] }) => <Queue onDescriptor={() => undefined} answer={boxed("queue", queueJson({ ...parts, truncated: 9 }))} asOf beside={null} onAccept={() => undefined} />;

/** The nodes one more entry adds to a section: the page's nodes with two of them less those with one,
 * held to be the same for a third. */
async function cost(name: Name, entry: unknown): Promise<number> {
  const one = await nodes(queue({ [name]: [entry] }));
  const two = await nodes(queue({ [name]: [entry, entry] }));
  expect(await nodes(queue({ [name]: [entry, entry, entry] })) - two).toBe(two - one);
  return two - one;
}

/** The candidate that makes the most nodes in a section of its own. */
async function worst<T>(candidates: readonly T[], shown: (candidate: T) => ReactElement): Promise<T> {
  const counted: (readonly [T, number])[] = [];
  for (const candidate of candidates) {
    counted.push([candidate, await nodes(shown(candidate))]);
  }
  const [first] = counted.sort(([, a], [, b]) => b - a);
  if (first === undefined) {
    throw new Error("no candidate");
  }
  return first[0];
}

describe("the nodes a step of the queue makes", () => {
  it("a step of the worst entries of any one section is under 400,000, and a queue's first screen of all four under 1,100,000", async () => {
    const value = await worst(VALUES, (one) => queue({ fields: [{ ...FIELD, pointer: "", evidence: "e", value: one }] }));
    const message = await worst(MESSAGES, (one) => queue({ notes: [{ ...NOTE, message: one }] }));
    const each = {
      fields: await cost("fields", { ...FIELD, value }),
      undeclared: await cost("undeclared", { descriptor: `rel:${"d".repeat(64)}.${"c".repeat(64)}`, kind: "relationship", pointer: "/fields/primary_key" }),
      proposals: await cost("proposals", { ...PROPOSAL, value }),
      notes: await cost("notes", { ...NOTE, message }),
    };
    const frame = await nodes(queue({}));
    for (const [name, entry] of Object.entries(each)) {
      // The controls: a hostile text is a node or more for each of its code points.
      expect(entry, name).toBeGreaterThan(name === "undeclared" ? 5 : name === "notes" ? 15_000 : 14_000);
      expect(20 * entry, name).toBeLessThanOrEqual(400_000);
    }
    expect(frame + 20 * (each.fields + each.undeclared + each.proposals + each.notes)).toBeLessThanOrEqual(1_100_000);
  }, 120_000);

  it("a section's first screen holds 20 of 10,000 entries, whatever their texts", async () => {
    const entry = { ...NOTE, message: [{ data: "x" }], subject: "s" };
    const few = await nodes(queue({ notes: Array.from({ length: 21 }, () => entry) }));
    const many = await nodes(queue({ notes: Array.from({ length: 10_000 }, () => entry) }));
    expect(many).toBe(few);
    const one = await cost("notes", entry);
    const twenty = await nodes(queue({ notes: Array.from({ length: 20 }, () => entry) }));
    expect(twenty - (await nodes(queue({ notes: [entry] })))).toBe(19 * one);
  }, 60_000);
});
