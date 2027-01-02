/**
 * The operator's table held to an independent validator (D462, as `typed-oracle.test.ts` holds the
 * public one, D426): the walk of `generated/operator-shapes.ts` and `@redocly/ajv` over the document's
 * own components (`oracle-support.ts`, which reads no table) must give one verdict on every input.
 *
 * **The inputs**, each once a place (a list's index read as one): the server's own answers, and
 * some written here that hold every optional member and every arm those do not (`FULL`: a test holds
 * them all to every member of the table); then, at every object, each key dropped, each renamed and two
 * added (a plain one and a pointer); and at every leaf and every node, a value of each JSON type, and at
 * each string that is a word of the document, every word that stands with it in an `enum` of the document and
 * every word the table takes anywhere. A constraint the generator drops makes the walk take what the
 * oracle refuses; a word it adds, the same.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { decode } from "../../src/api/decode";
import { OPERATOR_READS, OPERATOR_SHAPES, OPERATOR_VOCABULARIES } from "../../src/api/generated/operator-shapes";
import type { Shape } from "../../src/api/generated/shapes";
import { walkComponent, walkWith } from "../../src/api/typed";
import { type Json, oracleOf } from "./oracle-support";

const DOCUMENT = JSON.parse(readFileSync(path.join(import.meta.dirname, "../../../schemas/openapi.json"), "utf8")) as { components: { schemas: Json } };
const ANSWERS = (JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/operator-answers.json"), "utf8")) as { answers: { operation: string; status: number; body: string }[] }).answers;

const DIGEST = `sha256:${"a".repeat(64)}`;
/** Bodies that hold what the server's own do not: every optional member, the other arm of each `or`, and
 * what the writes a screen sends answer (D464, D465, D467, D473, D479; the answers of a take-over and of an opening are walked by no table). */
const FULL: readonly (readonly [string, unknown])[] = [
  ["Datasets", { datasets: [{ dataset: "d", latest: null, labels: [], session: null }] }],
  ["DatasetState", { dataset: "d", latest: null, labels: [{ label: 1, manifest: DIGEST, status: "withdrawn" }], session: null }],
  ["DatasetState", { dataset: "d", latest: 1, labels: [], session: { session: 1, base: DIGEST, draft: DIGEST, opened_by: "o" } }],
  [
    "CurationQueue",
    {
      dataset: "d",
      release: DIGEST,
      label: 1,
      fields: [{ descriptor: "t", kind: "table", pointer: "/a", status: "imported_default", by: "b", at: "2026-01-01T00:00:00Z", evidence: "e", value: { a: [1, null, true, { b: "c" }] } }],
      undeclared: [{ descriptor: "t", kind: "column", pointer: "/a" }],
      proposals: [{ id: 1, descriptor: "t", pointer: "/a", value: "v", remove: true, proposer: "p", at: "2026-01-01T00:00:00Z", release: DIGEST, stale: true, accepted_in_draft: false, evidence: "e" }],
      notes: [
        { kind: "gap", message: [{ text: "t" }, { data: "d" }, { data: "d", truncated: true }], count: null, not_estimable: { "/count": "suppressed" }, subject: "s", reference: `stat:${DIGEST}/t`, rows: [1, 2] },
        { kind: "renamed", message: [], count: 3 },
      ],
      truncated: 0,
    },
  ],
  [
    "DraftChanges",
    {
      dataset: "d",
      session: 1,
      base: DIGEST,
      draft: DIGEST,
      state: DIGEST,
      total: 2,
      changes: [
        {
          descriptor: "t",
          pointer: "/a",
          kind: "table",
          happened: "changed",
          before: { value: { a: [1] } },
          after: { value: { a: [2] }, entry: { status: "asserted", by: "b", at: "2026-01-01T00:00:00Z", evidence: "e", inferred: { value: { a: 1 } } } },
          tombstone_before: { inferred: { value: { a: 1 } }, version: 1 },
          tombstone_after: { inferred: { value: { a: 1 } }, version: 1 },
        },
        { descriptor: "t", pointer: "", happened: "tombstone", too_large: 1 },
      ],
      cells: ["t"],
      statistics: ["t"],
      report: false,
      other: true,
      disclosure: { min_cell_count: { before: 5, after: null }, allow_row_ids: { before: false, after: true }, withheld: { on: ["t"], off: ["u"] }, identifiers: { on: ["t.a"], off: ["t.b"] }, memberships: { on: ["rel:t.a"], off: ["rel:t.b"] }, read_out: { on: ["t.d"], off: ["t.e"] }, counting: ["t.c"] },
      withdrawn: true,
      accepted: [{ id: 1, descriptor: "t", pointer: "/a" }],
      next: { state: DIGEST, start: 1 },
    },
  ],
  [
    "AcceptPreview",
    {
      dataset: "d",
      session: 1,
      draft: DIGEST,
      proposal: { id: 1, descriptor: "t", pointer: "/a", value: "v", remove: true, proposer: "p", at: "2026-01-01T00:00:00Z", release: DIGEST, stale: true, accepted_in_draft: false, evidence: "e" },
      state: DIGEST,
      content: DIGEST,
      edits_content: DIGEST,
      changes: [{ descriptor: "t", pointer: "/a", kind: "table", happened: "added", after: { value: { a: [2] } } }],
      rebuilds: ["t"],
      statistics: ["t"],
      report_may_change: true,
      other_may_change: false,
      disclosure: { min_cell_count: { before: null, after: 5 }, allow_row_ids: { before: true, after: false }, withheld: { on: ["t"], off: ["u"] }, identifiers: { on: ["t.a"], off: ["t.b"] }, memberships: { on: ["rel:t.a"], off: ["rel:t.b"] }, read_out: { on: ["t.d"], off: ["t.e"] }, counting: ["t.c"] },
      no_longer_accepted: [2],
      accepted_again: [3],
    },
  ],
  // An edit's (D471): one body holds every form of an edit, though this page sends two of them (D481).
  [
    "EditsPreview",
    {
      dataset: "d",
      session: 1,
      draft: DIGEST,
      state: DIGEST,
      edits: [{ op: "confirm", descriptor: "t", pointers: ["/a"] }, { op: "remove", descriptor: "t", pointer: "/a" }],
      edits_content: DIGEST,
      changes: [{ descriptor: "t", pointer: "/a", kind: "table", happened: "curation", before: { value: 1 }, after: { value: 1 } }],
      rebuilds: ["t"],
      statistics: ["t"],
      report_may_change: true,
      other_may_change: false,
      disclosure: { min_cell_count: { before: null, after: 5 }, allow_row_ids: { before: true, after: false }, withheld: { on: ["t"], off: ["u"] }, identifiers: { on: ["t.a"], off: ["t.b"] }, memberships: { on: ["rel:t.a"], off: ["rel:t.b"] }, read_out: { on: ["t.d"], off: ["t.e"] }, counting: [] },
      no_longer_accepted: [2],
      accepted_again: [3],
    },
  ],
  // What a draft holds (D480), and one descriptor of it.
  ["DraftDescriptors", { dataset: "d", session: 1, draft: DIGEST, total: 2, descriptors: [{ descriptor: "dataset", kind: "dataset", label: "D" }], next: "dataset" }],
  [
    "DraftDescriptorShown",
    {
      dataset: "d",
      session: 1,
      draft: DIGEST,
      descriptor: "t",
      kind: "table",
      fields: [
        { pointer: "/label", held: { value: "T", entry: { status: "asserted", by: "b", at: "2026-01-01T00:00:00Z", evidence: "e", inferred: { value: "t" } } } },
        { pointer: "/definition", tombstone: { version: 1, inferred: { value: null } } },
      ],
    },
  ],
  ["DraftDescriptorShown", { dataset: "d", session: 1, draft: DIGEST, descriptor: "t", kind: "table", fields: [{ pointer: "", held: { value: null } }], named_by: { descriptors: [{ descriptor: "u", kind: "relationship", label: "U" }], more: false }, columns: [{ name: "c" }] }],
  // What a withdrawal would change (D490): of the latest release, and of the last one.
  [
    "WithdrawPreview",
    {
      dataset: "d",
      manifest: DIGEST,
      labels: [3],
      latest: { label: 3, manifest: DIGEST },
      next: { label: 2, manifest: DIGEST },
      disclosure: { min_cell_count: { before: 5, after: null }, allow_row_ids: { before: false, after: true }, withheld: { on: ["t"], off: ["u"] }, identifiers: { on: ["t.a"], off: ["t.b"] }, memberships: { on: ["rel:t.a"], off: ["rel:t.b"] }, read_out: { on: ["t.c"], off: ["t.d"] }, counting: ["v"] },
      tables: { on: ["t"], off: ["u"], otherwise: ["v"] },
      described: ["t.a"],
      notes: true,
      state: DIGEST,
    },
  ],
  ["WithdrawPreview", { dataset: "d", manifest: DIGEST, labels: [3], latest: { label: 3, manifest: DIGEST }, next: null, disclosure: null, tables: null, described: null, notes: null, state: DIGEST }],
  ["Withdrawn", { dataset: "d", manifest: DIGEST, labels: [3] }],
  ["DraftChanged", { dataset: "d", draft: DIGEST, accepted: [1], edits_content: DIGEST }],
  ["Rejected", { dataset: "d", proposal: 1 }],
  ["SessionEnded", { dataset: "d", outcome: "discarded" }],
  ["SessionPublishedOut", { dataset: "d", session: 1, label: 2, manifest: DIGEST, proposers: { release: null, proposals: [], skipped: [] } }],
  ["Uploaded", { dataset: "d", upload: `${"0a".repeat(32)}.csv`, bytes: 1 }],
  [
    "ImportPublished",
    {
      dataset: "d",
      label: 1,
      manifest: DIGEST,
      notes: [{ kind: "renamed", message: [{ text: "t" }, { data: "d" }], count: 3 }],
      notes_truncated: 1,
      changes: [{ descriptor: "t", pointer: "/a", happened: "proposed" }],
      changes_truncated: 1,
      proposers: { release: DIGEST, proposals: [1], proposals_truncated: 1, skipped: [{ pack: "p", descriptor: "t", pointer: "/a", codes: ["C"] }, { pack: "p", descriptor: { text: "own" }, pointer: { text: "own" }, codes: [] }], truncated: 1 },
    },
  ],
];

const BODIES: readonly (readonly [component: string, body: unknown])[] = [
  ...ANSWERS.flatMap(({ operation, status, body }) => {
    const component = (OPERATOR_READS as Readonly<Record<string, string>>)[operation];
    return component === undefined || status !== 200 ? [] : [[component, JSON.parse(body) as unknown] as const];
  }),
  ...FULL,
];

const validator = oracleOf(DOCUMENT.components.schemas);
/** The oracle's verdict on a copy of its own: this Ajv takes an object it has already judged as valid
 * (it stops at an object it has visited), so no two inputs may share one. */
const oracle = (component: string, value: unknown): boolean => validator(component, JSON.parse(JSON.stringify(value)));
type Table = Readonly<Record<string, Shape>>;
const walks = (component: string, value: unknown, shapes: Table = OPERATOR_SHAPES): boolean => walkWith({ shapes }, component, decode(JSON.stringify(value))).ok;

/** Every list of words an `enum` of the document gives. */
const LISTS: string[][] = [];
JSON.stringify(DOCUMENT.components.schemas, (key, value: unknown) => {
  if (key === "enum" && Array.isArray(value)) {
    LISTS.push(value.filter((word): word is string => typeof word === "string"));
  }
  return value;
});
const TABLE_WORDS = Object.values(OPERATOR_VOCABULARIES).flat();
const SAMPLES: readonly unknown[] = ["x", "", 1, true, false, null, [], {}, ["x"], { x: 1 }];

type Step = string | number;

/** Every input made from a body: where, what, and the changed body. */
function* changes(body: unknown): Generator<readonly [place: string, value: unknown]> {
  const put = (at: readonly Step[], make: (found: unknown) => unknown): unknown => {
    const [step, ...rest] = at;
    if (step === undefined) {
      return make(body);
    }
    const within = (value: unknown, steps: readonly Step[]): unknown => {
      const [first, ...more] = steps;
      if (first === undefined) {
        return make(value);
      }
      return Array.isArray(value) ? value.map((item: unknown, index) => (index === first ? within(item, more) : item)) : Object.fromEntries(Object.entries(value as Json).map(([key, item]) => [key, key === first ? within(item, more) : item]));
    };
    return within(body, [step, ...rest]);
  };
  const visit = function* (value: unknown, at: readonly Step[]): Generator<readonly [string, unknown]> {
    const place = at.map((step) => (typeof step === "number" ? "[]" : step)).join("/");
    yield* SAMPLES.map((sample) => [`${place} = ${JSON.stringify(sample)}`, put(at, () => sample)] as const);
    if (typeof value === "string") {
      const words = new Set([...LISTS.filter((list) => list.includes(value)).flat(), ...TABLE_WORDS]);
      yield* [...words].map((word) => [`${place} = the word ${word}`, put(at, () => word)] as const);
    } else if (Array.isArray(value)) {
      yield [`${place} + an item`, put(at, () => [...(value as unknown[]), "x"])];
      for (const [index, item] of value.entries()) {
        yield* visit(item, [...at, index]);
      }
    } else if (typeof value === "object" && value !== null) {
      const entries = Object.entries(value);
      for (const added of ["added", "/added", "/count"]) {
        yield* ["x", "suppressed"].map((word) => [`${place} + ${added} ${word}`, put(at, () => Object.fromEntries([...entries.filter(([key]) => key !== added), [added, word]]))] as const);
      }
      for (const [name, member] of entries) {
        yield [`${place} - ${name}`, put(at, () => Object.fromEntries(entries.filter(([key]) => key !== name)))];
        yield [`${place} ~ ${name}`, put(at, () => Object.fromEntries(entries.map(([key, one]) => [key === name ? `${key}~` : key, one])))];
        yield* visit(member, [...at, name]);
      }
    }
  };
  yield* visit(body, []);
}

/** Every input, once a place of a component, with the oracle's verdict. */
const INPUTS = new Map<string, readonly [component: string, value: unknown, valid: boolean]>();
for (const [index, [component, body]] of BODIES.entries()) {
  // The place says which body: an arm only one body takes (`null` for a session) has its own places.
  const kind = index < BODIES.length - FULL.length ? "served" : "full";
  INPUTS.set(`${kind} ${component} whole ${String(index)}`, [component, body, oracle(component, body)]);
  for (const [place, value] of changes(body)) {
    const key = `${kind} ${component} ${place}`;
    if (!INPUTS.has(key)) {
      INPUTS.set(key, [component, value, oracle(component, value)]);
    }
  }
}

/** The inputs a table's walk and the oracle disagree on. */
const disagreements = (shapes: Table): string[] => [...INPUTS].flatMap(([key, [component, value, valid]]) => (walks(component, value, shapes) === valid ? [] : [key]));
/** Whether they disagree on any input made from the bodies written here (small, and holding every member). */
const FROM_FULL = [...INPUTS].filter(([key]) => key.startsWith("full "));
const BY_COMPONENT = [...new Set(FROM_FULL.map(([, [component]]) => component))].map((name) => FROM_FULL.filter(([, [component]]) => component === name));
const disagree = (shapes: Table): boolean => {
  const found = BY_COMPONENT.findIndex((inputs) => inputs.some(([, [component, value, valid]]) => walks(component, value, shapes) !== valid));
  if (found >= 0) {
    // The next table is changed near this one: its inputs come first (an order, which is no part of the verdict).
    BY_COMPONENT.unshift(...BY_COMPONENT.splice(found, 1));
  }
  return found >= 0;
};

describe("the operator's table and an independent validator agree (D462)", () => {
  it("on every body as it is: all valid, and among them every member the table names", () => {
    expect(BODIES).toHaveLength(31);
    for (const [component, body] of BODIES) {
      expect([walks(component, body), oracle(component, body)], component).toEqual([true, true]);
    }
    const keys = new Set<string>();
    JSON.stringify(BODIES, (key, value: unknown) => {
      keys.add(key);
      return value;
    });
    const named = Object.values(OPERATOR_SHAPES).flatMap((shape) => (shape.t === "all" ? shape.o : [shape])).flatMap((shape) => (shape.t === "rec" ? Object.keys(shape.p) : []));
    expect(named.length).toBeGreaterThan(40);
    expect(named.filter((name) => !keys.has(name))).toEqual([]);
  });

  it("on every change of them", () => {
    expect(disagreements(OPERATOR_SHAPES)).toEqual([]);
    const valid = [...INPUTS.values()].filter(([, , one]) => one).length;
    // Both verdicts are met many times (neither judge is a constant).
    expect(INPUTS.size).toBeGreaterThan(3000);
    expect(valid).toBeGreaterThan(300);
    expect(INPUTS.size - valid).toBeGreaterThan(1500);
    // The control of `oracle`'s copy: one input judged twice has one verdict.
    const once = [{ datasets: 1 }, []].map((value) => [oracle("Datasets", value), oracle("Datasets", value)]);
    expect(once).toEqual([[false, false], [false, false]]);
  });

  /** The table with one of its parts changed: `change` is given every node, and answers another or nothing. */
  const mutated = (change: (node: Json) => Json | undefined): Table =>
    JSON.parse(JSON.stringify(OPERATOR_SHAPES), (_key, value: unknown) => (typeof value === "object" && value !== null && !Array.isArray(value) ? (change(value as Json) ?? value) : value)) as Table;

  it("a constraint dropped from the table, anywhere, or a word added, is seen: every required member, every word, every closed vocabulary, every check", () => {
    const survivors: string[] = [];
    let mutants = 0;
    const judge = (name: string, shapes: Table): void => {
      mutants += 1;
      expect(JSON.stringify(shapes), name).not.toBe(JSON.stringify(OPERATOR_SHAPES));
      if (!disagree(shapes)) {
        survivors.push(name);
      }
    };
    for (const [component, shape] of Object.entries(OPERATOR_SHAPES)) {
      const record = shape.t === "all" ? shape.o[0] : shape;
      const put = (made: Shape): Table => ({ ...OPERATOR_SHAPES, [component]: shape.t === "all" ? { ...shape, o: [made, ...shape.o.slice(1)] } : made });
      if (record?.t === "rec") {
        for (const name of record.r) {
          judge(`${component}: ${name} no longer required`, put({ ...record, r: record.r.filter((one) => one !== name) }));
        }
        for (const [name, member] of Object.entries(record.p)) {
          judge(`${component}: ${name} dropped`, put({ ...record, p: Object.fromEntries(Object.entries(record.p).filter(([one]) => one !== name)), r: record.r.filter((one) => one !== name) }));
          judge(`${component}: ${name} anything`, member.t === "json" || (member.t === "ref" && member.n === "OutputJson") ? put({ ...record, p: { ...record.p, [name]: { t: "str" } } }) : put({ ...record, p: { ...record.p, [name]: { t: "any" } } }));
        }
        judge(`${component}: open`, put({ ...record, open: true }));
      }
      if (shape.t === "all") {
        judge(`${component}: its check dropped`, { ...OPERATOR_SHAPES, [component]: { ...shape, o: shape.o.slice(0, 1) } });
      }
    }
    for (const words of new Set(Object.values(OPERATOR_VOCABULARIES).map((list) => JSON.stringify(list)))) {
      const list = JSON.parse(words) as string[];
      // A list of one word is a `const` of the table, whose `v` is the word itself.
      const takes = (node: Json): boolean => JSON.stringify(node["t"] === "const" ? [node["v"]] : node["v"]) === words;
      for (const word of list) {
        judge(`without the word ${word}`, mutated((node) => (takes(node) ? { t: "enum", v: list.filter((one) => one !== word) } : undefined)));
      }
      judge(`the words ${words} and any other`, mutated((node) => (takes(node) ? { t: "str" } : undefined)));
    }
    expect(survivors).toEqual([]);
    expect(mutants).toBeGreaterThan(130);
  }, 120_000);

  it("walkComponent reads the public table alone, and walkWith the one it is given (the walk takes its table)", () => {
    const [state] = BODIES.filter(([component]) => component === "DatasetState");
    const body = decode(JSON.stringify(state?.[1]));
    expect(walkComponent("DatasetState", body)).toEqual({ ok: false });
    expect(walkWith({ shapes: OPERATOR_SHAPES }, "DatasetState", body).ok).toBe(true);
    expect(walkWith({ shapes: {} }, "DatasetState", body)).toEqual({ ok: false });
    // A name every object has by its prototype is no component of any table.
    for (const name of ["constructor", "toString", "__proto__", "hasOwnProperty"]) {
      expect(walkWith({ shapes: OPERATOR_SHAPES }, name, body), name).toEqual({ ok: false });
      expect(walkComponent(name, body), name).toEqual({ ok: false });
    }
    // A reference within the component is read in the same table.
    const { LabelState, ...without } = OPERATOR_SHAPES;
    expect(LabelState).toBeDefined();
    expect(walkWith({ shapes: without }, "DatasetState", body)).toEqual({ ok: false });
  });
});
