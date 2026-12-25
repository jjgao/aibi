/**
 * A JSON value of an operator's answer (D462, R98). The oracle here knows nothing of the door
 * (`jsonOf`): it writes a value as the flat list of what it holds, in order (each value with its level,
 * each key), and reads off, one element at a time, the first that may not begin; what is shown is the
 * elements before it, and `the rest of this value is not shown` once if there is one. The bounds (200
 * values, 8 levels, 2,000 code points) are written here.
 *
 * Mutants: a number, a boolean or `null` in quotes; a string without them; `null` for `false`; a map in
 * the engine's order; sorted after the cut; each bound one more or one less; a budget of its own for each
 * list, for keys, or for texts alone; a text's UTF-16 units spent (all of a long text's
 * spent is the same tree while the visible form's cut is the budget itself, 2,000: no mutant); the walk
 * going on after the rest; the rest said twice, or not said; the words about the order on a value with
 * no map, or missing; an empty list shown as nothing.
 */
import { describe, expect, it } from "vitest";

import type { BoxedJson } from "../../src/api";
import { Json } from "../../src/layout/Json";
import { HOSTILE, leafSweep } from "./injection";
import { boxed, queueJson } from "./operator-support";
import { render } from "./render";

const REST = "the rest of this value is not shown";
const BY_NAME = "members sorted by name";

/** A JSON value of the test's: `[kind, ...]`, a map's members in the order they are written. */
type Tree = { readonly s: string } | { readonly n: string } | { readonly w: "true" | "false" | "null" } | { readonly l: readonly Tree[] } | { readonly m: readonly (readonly [string, Tree])[] };

const s = (text: string): Tree => ({ s: text });
const n = (text: string): Tree => ({ n: text });
const w = (word: "true" | "false" | "null"): Tree => ({ w: word });
const l = (...items: readonly Tree[]): Tree => ({ l: items });
const m = (...members: readonly (readonly [string, Tree])[]): Tree => ({ m: members });

/** The value as JSON text, its members in their order. */
function json(tree: Tree): string {
  if ("s" in tree) {
    return JSON.stringify(tree.s);
  }
  if ("n" in tree) {
    return tree.n;
  }
  if ("w" in tree) {
    return tree.w;
  }
  return "l" in tree ? `[${tree.l.map(json).join(",")}]` : `{${tree.m.map(([key, value]) => `${JSON.stringify(key)}:${json(value)}`).join(",")}}`;
}

/** The value as the walk boxes it: a proposal's, of a queue of one. */
function box(tree: Tree): BoxedJson {
  const [field] = boxed("queue", queueJson({ fields: ["VALUE"] }).replace('"VALUE"', `{"descriptor":"t","kind":"table","pointer":"/x","status":"proposed","by":"b","at":"a","value":${json(tree)}}`)).fields;
  if (field === undefined) {
    throw new Error("no field");
  }
  return field.value;
}

interface Element {
  /** A value counts against the values and the levels; a key does not. */
  readonly value: boolean;
  readonly level: number;
  /** Its code points, or `null` for what is no text. */
  readonly text: string | null;
  readonly words: string;
}

/** What a text shows: whole, or its first 2,000 code points and the cut's mark. */
const cut = (text: string): string => (Array.from(text).length > 2000 ? `${Array.from(text).slice(0, 2000).join("")}…` : text);
const quoted = (text: string): string => `"${cut(text)}"`;

function flat(tree: Tree, level = 1): Element[] {
  if ("s" in tree) {
    return [{ value: true, level, text: tree.s, words: quoted(tree.s) }];
  }
  if ("n" in tree || "w" in tree) {
    return [{ value: true, level, text: null, words: "n" in tree ? tree.n : tree.w }];
  }
  if ("l" in tree) {
    return [{ value: true, level, text: null, words: tree.l.length === 0 ? "an empty list" : "" }, ...tree.l.flatMap((item) => flat(item, level + 1))];
  }
  const sorted = [...tree.m].sort(([a], [b]) => (a < b ? -1 : 1));
  return [
    { value: true, level, text: null, words: tree.m.length === 0 ? "an empty map" : "" },
    ...sorted.flatMap(([key, value]) => [{ value: false, level, text: key, words: `${cut(key)}:` }, ...flat(value, level + 1)]),
  ];
}

/** Words without their spaces: `Num` isolates a number's sign and point in nodes of their own. */
const bare = (text: string): string => text.replace(/\s+/gu, "");

/** The words the page must show for a value. */
function expected(tree: Tree): string {
  const all = flat(tree);
  let values = 0;
  let points = 0;
  let shown = 0;
  for (const element of all) {
    if (values >= 200 || (element.value && element.level > 8) || (element.text !== null && points >= 2000)) {
      break;
    }
    values += element.value ? 1 : 0;
    points += Math.min(2000, Array.from(element.text ?? "").length);
    shown += 1;
  }
  const before = all.slice(0, shown);
  return bare([...before.map(({ words }) => words), ...(shown < all.length ? [REST] : []), ...(before.some(({ value }) => !value) ? [BY_NAME] : [])].join(""));
}

async function shown(tree: Tree): Promise<string> {
  const page = await render(<Json value={box(tree)} />);
  const words = page.container.textContent;
  page.unmount();
  return bare(words);
}

const LEAVES: readonly Tree[] = [s(""), s("NA"), s("true"), s("1"), n("1"), n("-0.50"), n("1e400"), w("true"), w("false"), w("null"), l(), m()];

const deep = (levels: number, inside: Tree, map: boolean): Tree => (levels === 0 ? inside : map ? m(["k", deep(levels - 1, inside, map)]) : l(deep(levels - 1, inside, map)));
const wide = (count: number, item: (index: number) => Tree): Tree => l(...Array.from({ length: count }, (_, index) => item(index)));
const keyed = (count: number, key: (index: number) => string, item: Tree): Tree => m(...Array.from({ length: count }, (_, index) => [key(index), item] as const));

describe("a JSON value", () => {
  it("R98: is shown in its structure and types, its maps sorted by name before anything is left out, and says where its bound ends", async () => {
    expect.hasAssertions();
    // The plan's own map: four texts that the engine keeps in another order than the page shows.
    expect(await shown(m(["NA", w("null")], ["Dead", s("x")], ["99", n("9.0")], ["9", w("true")]))).toBe(bare(`9: true 99: 9.0 Dead: "x" NA: null ${BY_NAME}`));
    expect(await shown(s("null"))).toBe('"null"');
    expect(await shown(w("null"))).toBe("null");
    // Every value of one level, and of two, over the leaves: each kind beside each other, in both orders.
    for (const one of LEAVES) {
      expect(await shown(one), json(one)).toBe(expected(one));
      for (const two of LEAVES) {
        for (const tree of [l(one, two), m(["b", one], ["a", two]), l(l(one), m(["", two])), m(["10", l(two)], ["9", m(["z", one], ["Z", two])])]) {
          expect(await shown(tree), json(tree)).toBe(expected(tree));
        }
      }
    }
  });

  it("ends at each bound alone and at two together, at the element the bound names and at no other", async () => {
    const cases: readonly Tree[] = [
      // Values: 199 items and their list are 200; an item more begins nothing.
      ...[198, 199, 200, 201, 5000].map((count) => wide(count, () => n("1"))),
      ...[99, 100, 101, 199, 200, 201, 300].map((count) => keyed(count, (index) => String(index), w("true"))),
      // Integer-like keys, which the engine sorts as numbers, on both sides of the cut.
      keyed(300, (index) => String(300 - index), n("0")),
      keyed(300, (index) => (index % 2 === 0 ? String(index) : `k${String(index)}`), l()),
      // Levels.
      ...[6, 7, 8, 9, 60].flatMap((levels) => [deep(levels, s("in"), false), deep(levels, s("in"), true), deep(levels, l(), false)]),
      l(deep(8, s("in"), false), s("after")),
      // Code points: a text that ends the budget is whole, the next does not begin; an empty one neither.
      ...[1999, 2000, 2001].flatMap((points) => [l(s("x".repeat(points)), s("after")), l(s("x".repeat(points)), s("")), l(s("x".repeat(points)), n("7"), s("after")), m(["a".repeat(points), s("v")], ["b", n("1")])]),
      l(s("😀".repeat(1999)), s("a"), s("b")),
      l(s("😀".repeat(2500)), s("a")),
      ...[999, 1000, 1001].map((points) => l(s("x".repeat(points)), s("y".repeat(1000)), s("z"))),
      m(["k".repeat(1000), s("v".repeat(999))], ["l", s("w")], ["m", s("w")]),
      // Deep, wide and long at once.
      keyed(40, (index) => `key ${String(index)}`, l(s("a text of some length"), m(["9", n("1")], ["10", deep(7, s("x"), true)]))),
      wide(30, (index) => keyed(30, (key) => String(key * (index + 1)), deep(index % 9, s("e".repeat(index)), index % 2 === 0))),
      wide(250, () => s("t".repeat(9))),
      wide(3, () => keyed(3, (index) => "q".repeat(300 * (index + 1)), s("r".repeat(200)))),
    ];
    for (const tree of cases) {
      const words = await shown(tree);
      expect(words, json(tree).slice(0, 80)).toBe(expected(tree));
      expect(words.split(bare(REST)).length, json(tree).slice(0, 80)).toBeLessThanOrEqual(2);
    }
    // The oracle's own: some of them end and some do not, or it holds nothing.
    const ends = cases.filter((tree) => expected(tree).includes(bare(REST))).length;
    expect([ends > 20, cases.length - ends > 10]).toEqual([true, true]);
  });

  it("shows every text and key as text, and never an element of its own", async () => {
    const value = box(m(["key", s("text")], ["list", l(s("one"), m(["inner", s("two")]))]));
    const swept = await leafSweep({ value }, (props) => <Json {...props} />, ["DIV", "P"], ["string", "word", "key", "number", "rest"], HOSTILE);
    expect(swept.problems).toEqual([]);
    expect(swept.leaves).toBe(6);
  });
});
