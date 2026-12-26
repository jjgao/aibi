/**
 * A JSON value of an operator's answer (D462, R98). The oracle here knows nothing of the door
 * (`jsonOf`): it writes a value as the flat list of what it holds, in order (each value with its level,
 * each key, and where each list, map and item begins and ends), and reads off, one element at a time, the first that may not begin; what is shown is the
 * elements before it, and `the rest of this value is not shown` once if there is one. The bounds (200
 * values, 8 levels, 2,000 code points) are written here.
 *
 * Mutants: a number, a boolean or `null` in quotes; a string without them; `null` for `false`; a map in
 * the engine's order; sorted after the cut; each bound one more or one less; a budget of its own for each
 * list, for keys, or for texts alone; a text's UTF-16 units spent (all of a long text's
 * spent is the same tree while the visible form's cut is the budget itself, 2,000: no mutant); the walk
 * going on after the rest; the rest said twice, or not said; the words about the order on a value with
 * no map, or missing; an empty list shown as nothing; a list of one shown as its item; every list, or
 * every map, flattened (its container without its role or its class); a map drawn as a list; items
 * without `listitem`; a list or a map without its first words, or without its last ones inside another;
 * an end said after the rest; a key or a string without its mark, or one mark around two of them.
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

/** What a value gives the page, in order: an element (a value, which counts against the values and the
 * levels, or a key, which does not) with its code points (`null` for what is no text) and its words; and
 * the opening and the closing of a list, a map or an item of one, a container's with the words after it. */
type Event =
  | { readonly on: "element"; readonly value: boolean; readonly level: number; readonly text: string | null; readonly words: string }
  | { readonly on: "open"; readonly mark: Mark }
  | { readonly on: "close"; readonly mark: Mark; readonly end: string };

/** The marks of a list, a map and an item in the text the two sides are compared by; and of a text from
 * data (`D`), which on the page is a background and a line under it. */
type Mark = "L" | "M" | "I";
const data = (text: string): string => `⟦D${cut(text)}D⟧`;

/** What a text shows: whole, or its first 2,000 code points and the cut's mark. */
const cut = (text: string): string => (Array.from(text).length > 2000 ? `${Array.from(text).slice(0, 2000).join("")}…` : text);
const quoted = (text: string): string => `"${data(text)}"`;

const item = (...events: readonly Event[]): Event[] => [{ on: "open", mark: "I" }, ...events, { on: "close", mark: "I", end: "" }];

function flat(tree: Tree, level = 1): Event[] {
  const element = (text: string | null, words: string): Event => ({ on: "element", value: true, level, text, words });
  if ("s" in tree) {
    return [element(tree.s, quoted(tree.s))];
  }
  if ("n" in tree || "w" in tree) {
    return [element(null, "n" in tree ? tree.n : tree.w)];
  }
  const members: Event[] =
    "l" in tree
      ? tree.l.flatMap((one) => item(...flat(one, level + 1)))
      : [...tree.m]
          .sort(([one], [two]) => (one < two ? -1 : 1))
          .flatMap(([key, value]) => item({ on: "element", value: false, level, text: key, words: `${data(key)}:` }, ...flat(value, level + 1)));
  const [mark, name] = "l" in tree ? (["L", "list"] as const) : (["M", "map"] as const);
  if (members.length === 0) {
    return [element(null, `an empty ${name}`)];
  }
  // One that stands in another says where it ends.
  return [element(null, `a ${name}:`), { on: "open", mark }, ...members, { on: "close", mark, end: level > 1 ? `end of the ${name}` : "" }];
}

/** Words without their spaces: `Num` isolates a number's sign and point in nodes of their own. */
const bare = (text: string): string => text.replace(/\s+/gu, "");

/** What the page must show for a value: its words, and where each list, map and item begins and ends. */
function expected(tree: Tree): string {
  let values = 0;
  let points = 0;
  let ended = false;
  let keys = false;
  const open: Mark[] = [];
  const out: string[] = [];
  for (const event of flat(tree)) {
    if (event.on === "open") {
      open.push(event.mark);
      out.push(`⟦${event.mark}`);
      continue;
    }
    if (event.on === "close") {
      open.pop();
      out.push(`${event.mark}⟧`, event.end);
      continue;
    }
    if (values >= 200 || (event.value && event.level > 8) || (event.text !== null && points >= 2000)) {
      // Nothing is shown after the rest: what is open closes, and says no end.
      ended = true;
      break;
    }
    values += event.value ? 1 : 0;
    points += Math.min(2000, Array.from(event.text ?? "").length);
    keys ||= !event.value;
    out.push(event.words);
  }
  return bare([...out, ...(ended ? [REST, ...open.reverse().map((mark) => `${mark}⟧`)] : []), ...(keys ? [BY_NAME] : [])].join(""));
}

const MARKS: Readonly<Record<string, Mark>> = { "list json-list": "L", "list json-map": "M", "listitem ": "I" };

/** What a tree shows, as `expected` writes it: the words of its text nodes, a mark at each element with a
 * role, and one at each text from data. A role or a class this test does not know is written as it is. */
function structure(node: Node): string {
  const inside = [...node.childNodes].map(structure).join("");
  if (!(node instanceof HTMLElement)) {
    return node.nodeType === Node.TEXT_NODE ? (node.textContent ?? "") : inside;
  }
  if (node.matches("bdi.data")) {
    return `⟦D${inside}D⟧`;
  }
  const role = node.getAttribute("role");
  if (role === null) {
    return inside;
  }
  const mark = MARKS[`${role} ${node.className}`] ?? `${role} ${node.className}`;
  return `⟦${mark}${inside}${mark}⟧`;
}

async function rendered(tree: Tree): Promise<{ readonly structure: string; readonly words: string }> {
  const page = await render(<Json value={box(tree)} />);
  const found = { structure: bare(structure(page.container)), words: bare(page.container.textContent) };
  page.unmount();
  return found;
}

const shown = async (tree: Tree): Promise<string> => (await rendered(tree)).structure;

/** Every list and map of one or two of these values. */
const over = (pool: readonly Tree[]): Tree[] => pool.flatMap((one) => [l(one), m(["a", one]), ...pool.flatMap((two) => [l(one, two), m(["a", one], ["b", two])])]);

const LEAVES: readonly Tree[] = [s(""), s("NA"), s("true"), s("1"), n("1"), n("-0.50"), n("1e400"), w("true"), w("false"), w("null"), l(), m()];

const deep = (levels: number, inside: Tree, map: boolean): Tree => (levels === 0 ? inside : map ? m(["k", deep(levels - 1, inside, map)]) : l(deep(levels - 1, inside, map)));
const wide = (count: number, item: (index: number) => Tree): Tree => l(...Array.from({ length: count }, (_, index) => item(index)));
const keyed = (count: number, key: (index: number) => string, item: Tree): Tree => m(...Array.from({ length: count }, (_, index) => [key(index), item] as const));

describe("a JSON value", () => {
  it("R98: is shown in its structure and types, its maps sorted by name before anything is left out, and says where its bound ends", async () => {
    expect.hasAssertions();
    // The plan's own map: four texts that the engine keeps in another order than the page shows.
    expect(await shown(m(["NA", w("null")], ["Dead", s("x")], ["99", n("9.0")], ["9", w("true")]))).toBe(bare(`a map: ⟦M ⟦I ⟦D9D⟧: true I⟧ ⟦I ⟦D99D⟧: 9.0 I⟧ ⟦I ⟦DDeadD⟧: "⟦DxD⟧" I⟧ ⟦I ⟦DNAD⟧: null I⟧ M⟧ ${BY_NAME}`));
    expect(await shown(l(l(n("1")), m(["k", l()])))).toBe(bare(`a list: ⟦L ⟦I a list: ⟦L ⟦I 1 I⟧ L⟧ end of the list I⟧ ⟦I a map: ⟦M ⟦I ⟦DkD⟧: an empty list I⟧ M⟧ end of the map I⟧ L⟧ ${BY_NAME}`));
    expect(await shown(s("null"))).toBe('"⟦DnullD⟧"');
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

  it("tells any two values without a text of their own apart by its words alone, however they are nested", async () => {
    // Every list and map of one or two members, of every list and map of one or two members, over three
    // leaves; then lists alone to a third level, where an end left out would first be missed.
    const leaves = [n("1"), w("true"), l()];
    const two = over([...leaves, ...over(leaves)]);
    const lists = (pool: readonly Tree[]): Tree[] => pool.flatMap((one) => [l(one), ...pool.map((other) => l(one, other))]);
    const first = [n("1"), ...lists([n("1")])];
    const second = [n("1"), ...lists(first)];
    const trees = new Map([...leaves, ...over(leaves), ...two, ...lists(second)].map((tree) => [json(tree), tree]));
    expect(trees.size).toBeGreaterThan(1600);
    const said = new Map<string, string>();
    for (const [text, tree] of trees) {
      const { structure: marked, words } = await rendered(tree);
      expect(marked, text).toBe(expected(tree));
      expect(said.get(words) ?? text, `${text} reads as another value does`).toBe(text);
      said.set(words, text);
    }
    expect(said.size).toBe(trees.size);
  }, 60_000);

  it("tells any two values apart by its words and its marks, whatever their texts and keys spell", async () => {
    // Texts and keys that spell what stands around them: quotes, a colon, a word, a list's and a map's own.
    const SPELLED = ["", "1", "true", '"', '1""2', 'x"l: "y', 'k: "x', '": "', "a list:", "an empty list", "end of the list", "k:", REST];
    const texts = SPELLED.map(s);
    const pool = [...texts, n("1"), w("true"), l()];
    const maps = SPELLED.flatMap((key) => [...pool.map((one) => m([key, one])), ...SPELLED.filter((other) => other > key).flatMap((other) => [m([key, s("x")], [other, s("y")]), m([key, l()], [other, n("1")])])]);
    const pairs: readonly (readonly [Tree, Tree])[] = [
      [l(s("1"), s("2")), l(s('1""2'))],
      [m(["k", s("x")], ["l", s("y")]), m(["k", s('x"l: "y')])],
      [m(["k", s("x")]), m(['k: "x', s("")])],
      [l(l(s("a")), s("b")), l(l(s("a"), s("b")))],
    ];
    const trees = new Map([...pool, ...pool.flatMap((one) => [l(one), l(l(one)), ...pool.map((two) => l(one, two))]), ...maps, ...pairs.flat()].map((tree) => [json(tree), tree]));
    expect(trees.size).toBeGreaterThan(600);
    const said = new Map<string, string>();
    const told = new Map<string, string>();
    let alike = 0;
    for (const [text, tree] of trees) {
      const { structure: marked, words } = await rendered(tree);
      expect(marked, text).toBe(expected(tree));
      expect(said.get(marked) ?? text, `${text} reads as another value does`).toBe(text);
      said.set(marked, text);
      alike += told.has(words) ? 1 : 0;
      told.set(words, text);
    }
    expect(said.size).toBe(trees.size);
    // The words alone do not do it: a string may spell what stands between two (the marks are needed).
    const [[one, other]] = pairs as readonly [readonly [Tree, Tree]];
    expect((await rendered(one)).words).toBe((await rendered(other)).words);
    expect(alike).toBeGreaterThan(0);
  }, 60_000);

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
    const swept = await leafSweep({ value }, (props) => <Json {...props} />, ["DIV", "P"], ["string", "word", "key", "number", "rest", "block"], HOSTILE);
    expect(swept.problems).toEqual([]);
    expect(swept.leaves).toBe(6);
  });
});
