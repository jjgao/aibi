/**
 * The write seam's take-over and discard (D465): what each shows, held to the answer it was prepared from by
 * oracles that read the answer's JSON and the generated table alone, never the seam; the bounds of one
 * confirmation, each at it and one over; and why each is not offered, every reason reached.
 *
 * - **Every leaf counts.** A listing with every member the generated table gives a `DraftChanges` is changed at
 *   one leaf at a time, and left without one optional member at a time: what the discard shows differs each
 *   time, but for the four leaves the page does not assert (the state's digest, which it sends and which names
 *   nothing a person reads, and what is only there when there are more pages). The total is not among what it
 *   shows: another one than the number of changes listed, and the discard is not offered.
 * - **Nothing cut, nothing added.** Over random listings with hostile text at every string, the texts and the
 *   numbers shown are those of the JSON, each as often as it stands there.
 *
 * Mutants: a side, an entry, a tombstone or a flag left out, or shown as the other side's; a removed optional
 * member read as an empty one; a word of the page's for another; a bound over one group and not over all, one
 * too many or too few, or counted in code units; an accepted proposal not counted; a listing with more pages,
 * or whose total is not the number of its changes, with a change too large to list, or without its flags,
 * offered; a copy, a proxy, another dataset's or an earlier unlock's answer taken; a session not of the state
 * it is given with; a reason told for another.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { boxText, isServerNumber, readText, ServerText, textOf } from "../../src/api/box";
import { OPERATOR_SHAPES } from "../../src/api/generated/operator-shapes";
import type { Shape } from "../../src/api/generated/shapes";
import { operator } from "../../src/api/operator";
import { readChanges, readDataset } from "../../src/api/reads";
import { idOf, shownWhole } from "../../src/api/text";
import { CHANGES_MAX, fates, type Group, type Item, POINTS_MAX, type Prepared, prepareDiscard, prepareTakeOver, sendPrepared, VALUES_MAX } from "../../src/api/writes";
import { CSRF, HANDLE, refusal, reply, type Server, server } from "./operator-support";
import { answers, type Answers, change, curated, digest, ENDED, holding, type Listing, listingOf, offered, openedJson, readListing, readState, SESSION, stateJson, takeOver } from "./session-support";

let page: Server;
let given: Answers;

beforeEach(() => {
  page = server();
  given = answers(page);
});

afterEach(() => {
  page.end();
});

// ---------------------------------------------------------------------------------------------
// What the groups say, in the test's own reading of them.

/** A tree of `shownWhole`'s, its boxes opened, as the JSON it stands for: a map as its pairs. */
function jsonOf(tree: unknown): unknown {
  const node = tree as { kind: string; text?: unknown; number?: unknown; items?: unknown[]; members?: { key: unknown; value: unknown }[]; rest?: boolean };
  const text = (value: unknown): string => {
    if (!ServerText.holds(value)) {
      throw new Error("no text");
    }
    return readText(value);
  };
  switch (node.kind) {
    case "text":
      return text(node.text);
    case "number":
      return isServerNumber(node.number) ? { number: textOf(node.number) } : { broken: true };
    case "list":
      return node.rest === false ? (node.items ?? []).map(jsonOf) : { cut: true };
    case "map":
      return node.rest === false ? { map: (node.members ?? []).map(({ key, value }) => [text(key), jsonOf(value)]) } : { cut: true };
    default:
      return { word: node.kind };
  }
}

type Said = readonly [string, unknown];

/** An item, with its role. */
function said(item: Item): Said {
  switch (item.kind) {
    case "number":
      return [item.role, { number: textOf(item.shown) }];
    case "word":
      return [item.role, `<${item.shown}>`];
    case "items":
      return [item.role, item.shown.map(said)];
    case "whole": {
      const whole = shownWhole(item.shown);
      return [item.role, whole.kind === "text" ? readText(whole.text) : { json: jsonOf(whole.tree) }];
    }
  }
}

const all = (groups: readonly Group[]): Said[] => groups.map(({ role, items }) => [role, items.map(said)] as const);

/** Every text and every number a tree of `said` holds, but the page's own words and the roles. */
function leavesSaid(groups: readonly Group[]): string[] {
  const found: string[] = [];
  const json = (value: unknown): void => {
    if (typeof value === "string") {
      found.push(`text ${value}`);
    } else if (Array.isArray(value)) {
      value.forEach(json);
    } else if (typeof value === "object" && value !== null) {
      if ("number" in value) {
        found.push(`number ${String(value.number)}`);
      } else if ("map" in value) {
        (value.map as [string, unknown][]).forEach(([key, member]) => {
          found.push(`key ${key}`);
          json(member);
        });
      } else {
        found.push(`word ${JSON.stringify(value)}`);
      }
    }
  };
  const walk = (item: Item): void => {
    if (item.kind === "items") {
      item.shown.forEach(walk);
      return;
    }
    const [, value] = said(item);
    if (item.kind === "whole" && typeof value === "object" && value !== null && "json" in value) {
      json(value.json);
    } else if (item.kind !== "word") {
      json(value);
    }
  };
  groups.flatMap(({ items }) => items).forEach(walk);
  return found.sort();
}

// ---------------------------------------------------------------------------------------------
// The answers.

async function discardOf(listing: Readonly<Record<string, unknown>>): Promise<ReturnType<typeof prepareDiscard>> {
  given.listing = () => reply(200, JSON.stringify(listing));
  return prepareDiscard((await holding()).listing);
}

const groupsOf = async (listing: Readonly<Record<string, unknown>>): Promise<readonly Group[]> => offered(await discardOf(listing)).groups;

/** A listing with every member the table gives one, but `next` and `too_large`, which no discard is offered with. */
const FULL = listingOf({
  changes: [
    change({
      before: { value: { a: ["x", 1, true, null] }, entry: curated({ status: "imported", by: "importer:aibi", inferred: { value: "guess" } }) },
      after: { value: "Fruit trees", entry: curated({ inferred: { value: 2 } }) },
      tombstone_before: { version: 4, inferred: { value: "gone" } },
      tombstone_after: { version: 5, inferred: { value: ["kept", "out"] } },
    }),
  ],
  cells: ["tab:trees"],
  statistics: ["tab:plots"],
  report: true,
  accepted: [{ id: 41, descriptor: "col:trees.height", pointer: "/label" }],
});

type At = readonly (string | number)[];

/** Every leaf of a JSON value, by its path. */
function leaves(value: unknown, at: At = []): At[] {
  return typeof value === "object" && value !== null ? Object.entries(value).flatMap(([key, member]) => leaves(member, [...at, Array.isArray(value) ? Number(key) : key])) : [at];
}

const without = (at: At): string => at.map((step) => (typeof step === "number" ? "[]" : step)).join(".");

/** The paths a shape of the generated table has, a JSON value's as one, a list's as its elements'. */
function shaped(shape: Shape, at = "", optional = false): { readonly path: string; readonly optional: boolean; readonly shape: Shape }[] {
  const join = (step: string): string => (at === "" ? step : `${at}.${step}`);
  switch (shape.t) {
    case "ref": {
      const found: Shape | undefined = (OPERATOR_SHAPES as Readonly<Record<string, Shape>>)[shape.n];
      if (found === undefined) {
        throw new Error(shape.n);
      }
      return found.t === "json" ? [{ path: at, optional, shape: found }] : shaped(found, at, optional);
    }
    case "rec":
      return [{ path: at, optional, shape }, ...Object.entries(shape.p).flatMap(([name, member]) => shaped(member, join(name), !shape.r.includes(name)))];
    case "arr":
      return [{ path: at, optional, shape }, ...shaped(shape.i, join("[]"))];
    default:
      return [{ path: at, optional, shape }];
  }
}

/** A copy of a value with the member at a path replaced, or left out. */
function put(value: unknown, path: At, by: { readonly to: unknown } | null): unknown {
  const [step, ...rest] = path;
  if (step === undefined) {
    return by?.to;
  }
  if (Array.isArray(value)) {
    return value.map((item: unknown, index) => (index === step ? put(item, rest, by) : item));
  }
  const entries = Object.entries(value as object).flatMap(([key, member]): [string, unknown][] => (key !== step ? [[key, member]] : rest.length === 0 && by === null ? [] : [[key, put(member, rest, by)]]));
  return Object.fromEntries(entries);
}

/** Another value of a leaf's own kind. */
function another(shape: Shape | null, value: unknown): unknown {
  if (shape?.t === "enum") {
    return shape.v.find((word) => word !== value);
  }
  return typeof value === "string" ? `${value}~` : typeof value === "number" ? value + 1 : typeof value === "boolean" ? !value : "was null";
}

describe("what a discard shows", () => {
  const TABLE = shaped({ t: "ref", n: "DraftChanges" });
  const NOT_SAID = ["state", "total", "next", "next.start", "next.state"];

  it("the listing of this test has every member the table gives one, but those no discard is offered with", () => {
    const own = new Set(leaves(FULL).map(without));
    const missing = TABLE.filter(({ path, shape }) => shape.t !== "rec" && shape.t !== "arr" && ![...own].some((one) => one === path || (shape.t === "json" && one.startsWith(path)))).map(({ path }) => path);
    expect(missing.sort()).toEqual(["changes.[].too_large", "next.start", "next.state"]);
  });

  it("changes with every leaf of the listing, one at a time, and with nothing else", async () => {
    const before = JSON.stringify(all(await groupsOf(FULL)));
    // The same listing again says the same: a difference below is the leaf's.
    expect(JSON.stringify(all(await groupsOf(FULL)))).toBe(before);
    const same: string[] = [];
    for (const path of leaves(FULL)) {
      const name = without(path);
      if (["dataset", "session", "draft"].includes(name)) {
        continue; // The session this page holds: another's is `not-held` (below), and the heading names it.
      }
      const found = TABLE.find((one) => one.path === name) ?? null;
      if (name === "total") {
        expect(why(await discardOf(put(FULL, path, { to: 99 }) as Record<string, unknown>))).toBe("not-whole");
        continue; // Not shown, and no discard is offered beside another.
      }
      const old = path.reduce<unknown>((value, step) => (value as Record<string | number, unknown>)[step], FULL);
      const text = JSON.stringify(all(await groupsOf(put(FULL, path, { to: name === "state" ? digest("d") : another(found?.shape ?? null, old) }) as Record<string, unknown>)));
      if (text === before) {
        same.push(name);
      }
    }
    expect(same.sort()).toEqual(["state"]);
  }, 60_000);

  it("changes, or is not offered, without each optional member of the listing", async () => {
    const before = JSON.stringify(all(await groupsOf(FULL)));
    const optional = TABLE.filter((one) => one.optional && !NOT_SAID.includes(one.path) && one.path !== "changes.[].too_large");
    expect(optional.length).toBe(13);
    for (const { path } of optional) {
      const at = path.split(".").map((step) => (step === "[]" ? 0 : step));
      const made = await discardOf(put(FULL, at, null) as Record<string, unknown>);
      if (path === "cells" || path === "statistics") {
        expect("why" in made ? made.why : "offered", path).toBe("not-whole");
      } else {
        expect(JSON.stringify(all(offered(made).groups)), path).not.toBe(before);
      }
    }
  }, 60_000);

  it("the session, the changes, the flags, the accepted proposals and the effect, in this order and whole", async () => {
    const both = [
      change(),
      change({ descriptor: "tab:gone", pointer: "", kind: undefined, happened: "tombstone", before: undefined, after: undefined, tombstone_after: { version: 2, inferred: { value: "x" } } }),
      change({ pointer: "/definition", happened: "added", before: undefined, after: { value: null } }),
      change({ descriptor: "tab:old", pointer: "", happened: "removed", before: undefined, after: undefined }),
      change({ pointer: "/key", happened: "removed", before: { value: [], entry: { status: "proposed", by: "b", at: "t" } }, after: undefined }),
    ];
    expect(all(await groupsOf(listingOf({ changes: both, accepted: [{ id: 7, descriptor: "tab:x", pointer: "" }] })))).toEqual([
      ["session", [["dataset", "orchard"], ["session", { number: "3" }], ["base", digest("a")], ["draft", digest("b")]]],
      [
        "changes",
        [
          [
            "entry",
            [
              ["descriptor", "tab:trees"],
              ["kind", "table"],
              ["pointer", "/label"],
              ["happened", "<changed>"],
              ["base-value", { json: "Trees" }],
              ["base-status", "imported"],
              ["base-by", "importer:aibi"],
              ["base-time", "2026-12-02T09:00:00Z"],
              ["base-evidence", "The source says so."],
              ["draft-value", { json: "Fruit trees" }],
              ["draft-status", "asserted"],
              ["draft-by", "operator:Ada"],
              ["draft-time", "2026-12-02T09:00:00Z"],
              ["draft-evidence", "The source says so."],
            ],
          ],
          ["entry", [["descriptor", "tab:gone"], ["pointer", "<the-descriptor>"], ["happened", "<tombstone>"], ["draft-tombstone", { json: "x" }], ["draft-tombstone-version", { number: "2" }]]],
          ["entry", [["descriptor", "tab:trees"], ["kind", "table"], ["pointer", "/definition"], ["happened", "<added>"], ["base-value", "<not-there>"], ["draft-value", { json: { word: "null" } }], ["draft-status", "<no-entry>"]]],
          ["entry", [["descriptor", "tab:old"], ["kind", "table"], ["pointer", "<the-descriptor>"], ["happened", "<removed>"]]],
          [
            "entry",
            [["descriptor", "tab:trees"], ["kind", "table"], ["pointer", "/key"], ["happened", "<removed>"], ["base-value", { json: [] }], ["base-status", "proposed"], ["base-by", "b"], ["base-time", "t"], ["base-evidence", "<no-evidence>"], ["draft-value", "<not-there>"]],
          ],
        ],
      ],
      ["flags", [["cells", "<none>"], ["statistics", "<none>"], ["report", "<same>"], ["other", "<same>"]]],
      ["accepted", [["entry", [["number", { number: "7" }], ["descriptor", "tab:x"], ["pointer", "<the-descriptor>"]]]]],
      ["consequence", [["effect", "<ends>"], ["recorded-as", "Ada"]]],
    ]);
  });

  it("a draft that changes nothing says so, at the changes and at the accepted proposals", async () => {
    const groups = all(await groupsOf(listingOf({ changes: [] })));
    expect([groups[1], groups[3]]).toEqual([["changes", [["entry", "<none>"]]], ["accepted", [["entry", "<none>"]]]]);
  });

  it("over random listings with hostile text everywhere, the texts and numbers shown are the JSON's, each as often", async () => {
    let seed = 20_261_226;
    const next = (below: number): number => {
      seed = (seed * 48_271) % 2_147_483_647;
      return seed % below;
    };
    const TEXTS = ["", "plain", "a\nb", "\u202eevil", "<script>alert(1)</script>", "it is published", "<none>", "e\u0301", "\u{1f333}".repeat(3), "[0;31m\u001b", "x".repeat(300), '"quoted"', "__proto__", "\ud83c\udf33 tab\t", "\u200b\u2066"];
    const text = (): string => TEXTS[next(TEXTS.length)] ?? "";
    const json = (depth: number): unknown => {
      const kind = next(depth > 3 ? 4 : 6);
      return kind === 0 ? text() : kind === 1 ? next(1_000) : kind === 2 ? next(2) === 0 : kind === 3 ? null : kind === 4 ? Array.from({ length: next(4) }, () => json(depth + 1)) : Object.fromEntries(Array.from({ length: next(4) }, (_, index) => [`${text()}${String(index)}`, json(depth + 1)]));
    };
    const maybe = <T>(value: () => T): T | undefined => (next(3) === 0 ? undefined : value());
    const entry = (): object => ({ status: "asserted", by: text(), at: text(), evidence: maybe(text), inferred: maybe(() => ({ value: json(1) })) });
    const side = (): object => ({ value: json(0), entry: maybe(entry) });
    const tombstone = (): object => ({ version: 1 + next(9), inferred: { value: json(1) } });
    // The oracle: every string and number of the JSON but those the page says in words of its own.
    const wanted = (listing: Readonly<Record<string, unknown>>): string[] => {
      const found: string[] = [];
      const value = (one: unknown): void => {
        if (typeof one === "string") {
          found.push(`text ${one}`);
        } else if (typeof one === "number") {
          found.push(`number ${String(one)}`);
        } else if (one === null || typeof one === "boolean") {
          found.push(`word ${JSON.stringify({ word: String(one) })}`);
        } else if (Array.isArray(one)) {
          one.forEach(value);
        } else {
          Object.entries(one as object).forEach(([key, member]) => {
            found.push(`key ${key}`);
            value(member);
          });
        }
      };
      const record = (one: unknown, at: string): void => {
        if (Array.isArray(one)) {
          one.forEach((member) => {
            record(member, at);
          });
        } else if (typeof one === "object" && one !== null) {
          Object.entries(one).forEach(([key, member]) => {
            const path = at === "" ? key : `${at}.${key}`;
            if (key === "value") {
              value(member);
            } else if (!["state", "total", "report", "other", "changes.happened"].includes(path)) {
              record(member, path);
            }
          });
        } else if (one !== undefined && !(one === "" && at.endsWith(".pointer"))) {
          value(one);
        }
      };
      record(listing, "");
      return [...found, "text Ada"].sort();
    };
    for (let round = 0; round < 60; round += 1) {
      const listing = listingOf({
        changes: Array.from({ length: next(4) }, () => ({ descriptor: text(), pointer: next(3) === 0 ? "" : `/${text()}`, kind: maybe(() => "table"), happened: ["added", "removed", "changed", "curation", "tombstone"][next(5)], before: side(), after: maybe(side), tombstone_before: maybe(tombstone), tombstone_after: maybe(tombstone) })),
        cells: Array.from({ length: next(3) }, text),
        statistics: Array.from({ length: next(3) }, text),
        accepted: Array.from({ length: next(3) }, () => ({ id: 1 + next(99), descriptor: text(), pointer: `/${text()}` })),
      });
      // As the server's JSON has it: a member that is not there is not there.
      const sent = JSON.parse(JSON.stringify(listing)) as Record<string, unknown>;
      expect(leavesSaid(await groupsOf(sent)), JSON.stringify(sent)).toEqual(wanted(sent));
    }
  }, 60_000);
});

describe("the bounds of one confirmation", () => {
  const points = (text: string): number => Array.from(text).length;

  it("are the ones that were measured (D465)", () => {
    expect([CHANGES_MAX, VALUES_MAX, POINTS_MAX]).toEqual([1_000, 32_768, 65_536]);
  });

  it("changes and accepted proposals together, at the bound and one over, whichever is the last", async () => {
    const small = { descriptor: "t", pointer: "/x", happened: "removed" };
    for (const [changes, accepted] of [
      [CHANGES_MAX, 0],
      [0, CHANGES_MAX],
      [CHANGES_MAX - 1, 1],
    ] as const) {
      const made = (extra: readonly [number, number]): Promise<ReturnType<typeof prepareDiscard>> =>
        discardOf(listingOf({ changes: Array.from({ length: changes + extra[0] }, () => small), accepted: Array.from({ length: accepted + extra[1] }, (_, index) => ({ id: index + 1, descriptor: "t", pointer: "/x" })) }));
      expect("groups" in (await made([0, 0])), `${String(changes)} and ${String(accepted)}`).toBe(true);
      expect([await made([1, 0]), await made([0, 1])].map((one) => ("why" in one ? one.why : "offered"))).toEqual(["not-whole", "not-whole"]);
    }
  }, 60_000);

  it("values over every group together, each list and map counted, at the bound and one over", async () => {
    // Two sides of lists: a list of n is n + 1 values. No value is counted that is not a JSON value.
    const half = VALUES_MAX / 2 - 1;
    const made = (extra: number): Promise<ReturnType<typeof prepareDiscard>> =>
      discardOf(listingOf({ changes: [change({ before: { value: Array.from({ length: half }, () => 0) }, after: { value: Array.from({ length: half + extra }, () => 0) } })] }));
    expect("groups" in (await made(0))).toBe(true);
    expect(await made(1)).toEqual({ kind: "not-offered", why: "not-whole" });
  }, 60_000);

  it("code points over every group together, the fixed texts, the keys and the operator's name counted, at the bound and one over", async () => {
    const own = change({ before: { value: { key: "\u{1f333}".repeat(28_000) } }, after: { value: "\u{1f333}".repeat(28_000) } });
    const shown = [SESSION.base, SESSION.draft, "orchard", "tab:trees", "/label", "table", "key", "tab:y", "/z", "Ada"].reduce((sum, text) => sum + points(text), 56_000);
    const made = (extra: number): Promise<ReturnType<typeof prepareDiscard>> => discardOf(listingOf({ changes: [own], cells: ["c".repeat(POINTS_MAX - shown + extra)], accepted: [{ id: 1, descriptor: "tab:y", pointer: "/z" }] }));
    expect("groups" in (await made(0))).toBe(true);
    expect(await made(1)).toEqual({ kind: "not-offered", why: "not-whole" });
  }, 60_000);

  it("are a discard's alone: a take-over shows the longest text that can be shown whole, and not one a point longer", async () => {
    const made = async (length: number): Promise<ReturnType<typeof prepareTakeOver>> => {
      given.state = () => reply(200, stateJson({ session: { ...SESSION, opened_by: "o".repeat(length) } }));
      return prepareTakeOver(await readState());
    };
    expect("groups" in (await made(65_536))).toBe(true);
    expect(await made(65_537)).toEqual({ kind: "not-offered", why: "not-whole" });
  });
});

describe("a listing the server gives in more than one page", () => {
  /** A constant of the server's `limits.py`: a product of whole numbers and their powers. */
  function limit(name: string): number {
    const text = readFileSync(path.join(import.meta.dirname, "../../../server/src/aibi/core/schema/limits.py"), "utf8");
    const written = new RegExp(`^${name} = ([0-9_* ]+)$`, "mu").exec(text)?.[1] ?? "none";
    const powers = written.replaceAll("_", "").split(" * ").map((factor) => factor.split("**").map(Number));
    return powers.reduce((product, [base = Number.NaN, power = 1]) => product * base ** power, 1);
  }

  it("is over a confirmation's bounds too, so that asking for the next page would offer no discard: the longest listing within them is less than one page", () => {
    const [bytes, items] = [limit("MAX_CHANGES_BYTES"), limit("MAX_CHANGES_ITEMS")];
    expect([bytes, items]).toEqual([6_291_456, 5_000]);
    expect(CHANGES_MAX).toBeLessThan(items);
    // The longest a code point is as JSON, and the longest a number the server gives is; every value one of
    // them, every change with every member, each of the texts within the bound and those of the changes besides.
    const longest = Math.max(...["\u0001", "\u2028", "\u{1f333}", '"', "\\", "\ud800"].map((one) => Buffer.byteLength(JSON.stringify(one)) - 2));
    const number = -1.7976931348623157e308;
    const values = { value: Array.from({ length: VALUES_MAX }, () => number) };
    const full = curated({ inferred: { value: 0 }, evidence: "" });
    const tombstone = { version: Number.MAX_SAFE_INTEGER, inferred: { value: 0 } };
    const one = change({ happened: "tombstone", kind: "relationship", before: { value: 0, entry: full }, after: { value: 0, entry: full }, tombstone_before: tombstone, tombstone_after: tombstone });
    const all = Buffer.byteLength(JSON.stringify([values, ...Array.from({ length: CHANGES_MAX }, () => one)])) + longest * POINTS_MAX;
    expect(longest).toBe(6);
    expect(all).toBeLessThan(bytes);
  });
});

describe("what a take-over shows", () => {
  it("the session as the state shows it, what taking it over does, and whose name is recorded", async () => {
    expect(all(offered(prepareTakeOver(await readState())).groups)).toEqual([
      ["session", [["dataset", "orchard"], ["session", { number: "3" }], ["opened-by", "operator:Ida Berg"], ["base", digest("a")], ["draft", digest("b")]]],
      ["consequence", [["effect", "<takes-over>"], ["recorded-as", "Ada"]]],
    ]);
  });

  it("changes with every member of the session", async () => {
    const before = JSON.stringify(all(offered(prepareTakeOver(await readState())).groups));
    for (const [key, value] of Object.entries({ session: 4, base: digest("e"), draft: digest("e"), opened_by: "operator:Bo" })) {
      given.state = () => reply(200, stateJson({ session: { ...SESSION, [key]: value } }));
      expect(JSON.stringify(all(offered(prepareTakeOver(await readState())).groups)), key).not.toBe(before);
    }
  });
});

const why = (made: object): string => ("why" in made ? String(made.why) : "offered");

describe("why a take-over is not offered", () => {
  it("node: no session, a copy or a proxy of the state or of its session, another state's session, an earlier unlock's", async () => {
    const state = await readState();
    const other = await readState();
    if (state.session === null) {
      throw new Error("no session");
    }
    expect(why(prepareTakeOver(state))).toBe("offered");
    for (const [name, made] of Object.entries({
      copy: { ...state },
      "a copied session": { ...state, session: { ...state.session } },
      "a proxy": new Proxy(state, {}),
      "a proxied session": Object.freeze({ ...state, session: new Proxy(state.session, {}) }),
      "another reading's session": { ...state, session: other.session },
      "no session": { ...state, session: null },
    })) {
      expect(why(prepareTakeOver(made)), name).toBe("node");
    }
    given.state = () => reply(200, stateJson({ session: null }));
    expect(why(prepareTakeOver(await readState()))).toBe("node");
    // An answer of a dataset that is not the one asked for feeds nothing.
    given.state = () => reply(200, stateJson({ dataset: "meadow" }));
    const wrong = prepareTakeOver(await readState());
    await expect(sendPrepared(offered(wrong))).resolves.toEqual({ kind: "unsent", why: "refused" });
    expect(page.sent.filter(({ method }) => method === "POST")).toEqual([]);
  });

  it("spent: one was sent from this reading and did not leave the server's door; behind: one ended, or another write is out", async () => {
    const state = await readState();
    given.takeOver = () => reply(403, refusal("CSRF_REQUIRED"));
    await sendPrepared(offered(prepareTakeOver(state)));
    // Refused for its CSRF token, twice: it was not made, so nothing of the state is behind it.
    expect(why(prepareTakeOver(state))).toBe("spent");
    given.takeOver = () => reply(200, openedJson());
    const later = await readState();
    const beside = await readState();
    await sendPrepared(offered(prepareTakeOver(later)));
    expect([why(prepareTakeOver(later)), why(prepareTakeOver(beside)), why(prepareTakeOver(await readState()))]).toEqual(["spent", "behind", "offered"]);
  });

  it("locked", async () => {
    const state = await readState();
    operator.forget();
    expect(why(prepareTakeOver(state))).toBe("locked");
  });
});

describe("why a discard is not offered", () => {
  it("node, locked and not-held: a copy or a proxy; a session another holds, or at another draft, or that this page took over before a lock", async () => {
    const { listing } = await holding();
    expect(why(prepareDiscard(listing))).toBe("offered");
    expect([why(prepareDiscard({ ...listing })), why(prepareDiscard(new Proxy(listing, {})))]).toEqual(["node", "node"]);
    for (const over of [{ session: 4 }, { draft: digest("e") }]) {
      given.listing = () => reply(200, JSON.stringify(listingOf(over)));
      expect(why(prepareDiscard((await holding()).listing)), JSON.stringify(over)).toBe("not-held");
    }
    given.listing = () => reply(200, JSON.stringify(listingOf()));
    operator.forget();
    expect(why(prepareDiscard(listing))).toBe("locked");
    // Unlocked again the page holds nothing, whoever took the session over.
    expect(why(prepareDiscard(await readListing(await readState())))).toBe("not-held");
  });

  it("more, and not-whole where the server listed a change without its values, whatever stands beside it", async () => {
    expect(why(await discardOf(listingOf({ next: { state: digest("c"), start: 1 } })))).toBe("more");
    expect(why(await discardOf(listingOf({ changes: [change(), { descriptor: "t", pointer: "/x", kind: "table", happened: "changed", too_large: 7_000_000 }] })))).toBe("not-whole");
    expect(why(await discardOf(listingOf({ cells: undefined })))).toBe("not-whole");
  });

  it("not-whole where the server counts another number of changes than it listed, and has no more pages", async () => {
    for (const listed of [0, 1, 2, 11]) {
      const changes = Array.from({ length: listed }, (_, index) => change({ pointer: `/fields/f${String(index)}` }));
      for (const total of [0, 1, 2, 10, 11, 12, 110]) {
        // The accepted proposals are no changes: they are not in the count.
        const made = await discardOf(listingOf({ changes, total, accepted: [{ id: 7, descriptor: "t", pointer: "" }] }));
        expect(why(made), `${String(listed)} of ${String(total)}`).toBe(listed === total ? "offered" : "not-whole");
      }
    }
  });

  it("spent, and behind", async () => {
    const first = await holding();
    given.discard = () => reply(403, refusal("CSRF_REQUIRED"));
    await sendPrepared(offered(prepareDiscard(first.listing)));
    expect(why(prepareDiscard(first.listing))).toBe("spent");
    const { state, listing } = await holding();
    const beside = await readListing(state);
    // A take-over of the same session ends: the page still holds it, and both listings are of before it.
    await takeOver();
    expect([why(prepareDiscard(listing)), why(prepareDiscard(beside))]).toEqual(["behind", "behind"]);
    expect(why(prepareDiscard(await readListing(await readState())))).toBe("offered");
  });
});

describe("what is sent", () => {
  it("the take-over names what was shown, the discard the handle, the draft and the state of the listing: nothing else, and the handle nowhere else", async () => {
    const calls: { url: string; body: string | null; headers: string }[] = [];
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
      calls.push({ url, body: typeof init?.body === "string" ? init.body : null, headers: JSON.stringify([...new Headers(init?.headers)]) });
      return real(url, init);
    });
    const { listing } = await holding();
    const made = offered(prepareDiscard(listing));
    given.discard = () => reply(200, ENDED);
    await expect(sendPrepared(made)).resolves.toEqual({ kind: "sent" });
    const sent = calls.filter(({ body }) => body !== null);
    expect(sent.map(({ url, body }) => [url, JSON.parse(body ?? "")] as const)).toEqual([
      ["/operator/datasets/orchard/session/take-over", { session: 3, expected: SESSION.draft }],
      ["/operator/datasets/orchard/session/discard", { handle: HANDLE, expected: SESSION.draft, state: digest("c") }],
    ]);
    expect(calls.filter(({ url, headers }) => url.includes(HANDLE) || headers.includes(HANDLE))).toEqual([]);
    expect(calls.filter(({ url }) => url === "/operator/csrf").length).toBeGreaterThan(0);
    expect(calls.some(({ body }) => body?.includes(CSRF) === true)).toBe(false);
    // Ended: the page holds nothing, and a later reading of the same session is not one it can discard.
    expect(why(prepareDiscard(await readListing(await readState())))).toBe("not-held");
    vi.stubGlobal("fetch", real);
  });

  it("a refusal says that what was shown is not so any more by its code alone, wherever that one stands", async () => {
    const told = async (made: Prepared): Promise<unknown> => {
      await sendPrepared(made);
      const state = fates.live().at(-1)?.state;
      return state?.kind === "refused" ? state.gone : state?.kind;
    };
    const all = (codes: readonly string[]): string => JSON.stringify({ refusals: codes.flatMap((code) => (JSON.parse(refusal(code)) as { refusals: unknown[] }).refusals) });
    for (const [codes, gone] of [[["CONFLICT"], true], [["NO_SESSION"], true], [["DATASET_BUSY", "NO_SESSION"], true], [["DATASET_BUSY"], false], [["UNKNOWN_PROPOSAL"], false], [["pack.CONFLICT"], false]] as const) {
      given.takeOver = () => reply(200, openedJson());
      const { listing } = await holding();
      given.discard = () => reply(409, all(codes));
      given.takeOver = () => reply(409, all(codes));
      const taking = offered(prepareTakeOver(await readState()));
      expect([await told(offered(prepareDiscard(listing))), await told(taking)], codes.join(" and ")).toEqual([gone, gone]);
      operator.forget();
    }
  });

  it("the seam reads what a draft changes at the draft of the state's own session", async () => {
    const dataset = idOf(boxText("orchard"));
    const state = await readState();
    if (dataset === null || state.session === null) {
      throw new Error("no session");
    }
    page.sent.splice(0);
    const listing: Listing = await readListing(state);
    expect(page.sent.map(({ url }) => decodeURIComponent(url))).toEqual([`/operator/datasets/orchard/session/changes?draft=${SESSION.draft}`]);
    expect(readText(listing.draft)).toBe(SESSION.draft);
    expect(await readChanges({ ...state.session })).toEqual({ kind: "unsent", what: "node" });
    expect((await readDataset(dataset)).kind).toBe("ok");
  });
});
