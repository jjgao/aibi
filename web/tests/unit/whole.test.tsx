/**
 * A value shown whole (D464): `wholeJson` and `wholeText` measure a value and give `null` over a bound, and
 * `src/layout/Whole.tsx` shows all of one that has none left out. The oracle reads the page back: from the
 * roles, the classes and the words of the DOM alone it writes the value the page says, which must be the
 * value given, its texts in the visible form an own function here escapes. The bounds are written here and
 * held to the server's own limits, read from `limits.py`.
 *
 * Mutants: a text or a key cut at 2,000 code points; a value cut at 200 values or 8 levels; each bound one
 * more or one less, or a smaller one on the tree than on the measure; keys not counted; line feeds not counted, or not those after a carriage return; UTF-16 units counted; a list at the 65th level taken; a value over a
 * bound shown in part; a number or a `null` counted as no value; a long value outside its box, or a box with
 * no name, no size or no stop of the tab key's; the size of another value; the runs of a text ungrouped, or
 * grouped once where two levels are needed; a `Whole` forged.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import type { BoxedJson } from "../../src/api";
import { boxText, readText } from "../../src/api/box";
import { decode } from "../../src/api/decode";
import { FORGED_WHOLE, GROUP, type JsonShown, shownWhole, sizeOf, WHOLE_FEEDS, wholeJson, wholeName, wholeText, WholeValue as Held } from "../../src/api/text";
import { walkWith } from "../../src/api/typed";
import { Json } from "../../src/layout/Json";
import { Ref, Text } from "../../src/layout/Text";
import { ESCAPED, Whole } from "../../src/layout/Whole";
import { CORPUS } from "./injection";
import { render } from "./render";

/** The server's own limits. */
const LIMITS = readFileSync(path.join(import.meta.dirname, "../../../server/src/aibi/core/schema/limits.py"), "utf8");

/** A constant of `limits.py`: a product of whole numbers. */
function limit(name: string): number {
  const written = new RegExp(`^${name} = ([0-9_* ]+)$`, "mu").exec(LIMITS)?.[1];
  if (written === undefined) {
    throw new Error(`no ${name}`);
  }
  return written.split("*").reduce((product, factor) => product * Number(factor.replaceAll("_", "").trim()), 1);
}

/** A JSON text as the walk boxes it. */
function box(json: string): BoxedJson {
  const found = walkWith({ shapes: {} }, { t: "json" }, decode(json));
  if (!found.ok) {
    throw new Error("does not walk");
  }
  return found.value as BoxedJson;
}

const whole = (value: unknown): Held | null => wholeJson(box(JSON.stringify(value)));

function made(value: unknown): Held {
  const found = whole(value);
  if (found === null) {
    throw new Error("over a bound");
  }
  return found;
}

/** Whether the exact form escapes a code point wherever it stands (D467), by Unicode's own properties: neither
 * the lists nor the expressions of `visible.ts`. */
const undrawn = (code: number): boolean => code !== 0x9 && code !== 0xa && code !== 0x20 && /^(?:\p{C}|\p{Z}|\p{Default_Ignorable_Code_Point}|\u2800|\u{1107f}|\u{13441}|\u{13442}|\u{16fe4}|\u{1d159}|\ufffc)$/u.test(String.fromCodePoint(code));

/** The exact form of a text, written again here: each code point that may not be drawn escaped, a line feed
 * where it is the last, nothing cut and nothing dropped. */
function visible(text: string): string {
  return Array.from(text)
    .map((point, index, points) => {
      const code = point.codePointAt(0) ?? 0;
      if (!undrawn(code) && !(point === "\n" && index === points.length - 1)) {
        return point;
      }
      const hex = code.toString(16);
      return code < 0x100 ? `\\x${hex.padStart(2, "0")}` : code < 0x10000 ? `\\u${hex.padStart(4, "0")}` : `\\U${hex.padStart(8, "0")}`;
    })
    .join("");
}

/** A value with its texts and keys in the visible form, a map as its members sorted by key: what the page says. */
type Said = string | { readonly word: string } | { readonly number: string } | { readonly list: readonly Said[] } | { readonly map: readonly (readonly [string, Said])[] };

function saying(value: unknown): Said {
  if (typeof value === "string") {
    return visible(value);
  }
  if (typeof value === "number") {
    return { number: JSON.stringify(value) };
  }
  if (Array.isArray(value)) {
    return { list: value.map(saying) };
  }
  if (typeof value === "object" && value !== null) {
    return {
      map: Object.entries(value)
        .sort(([one], [two]) => (one < two ? -1 : 1))
        .map(([key, member]) => [visible(key), saying(member)] as const),
    };
  }
  return { word: String(value) };
}

/** What the page says at an element that holds one value, read from the DOM alone. */
function read(nodes: readonly Node[]): Said {
  const elements = nodes.filter((node): node is Element => node instanceof Element);
  const [first] = elements;
  if (first === undefined) {
    throw new Error("nothing is said");
  }
  if (first.classList.contains("string")) {
    const texts = first.querySelectorAll("bdi.data");
    expect(texts).toHaveLength(1);
    expect(first.textContent).toBe(`"${texts[0]?.textContent ?? ""}"`);
    return texts[0]?.textContent ?? "";
  }
  if (first.classList.contains("number")) {
    return { number: first.textContent };
  }
  expect(first.className).toBe("word");
  const container = elements[1];
  if (container === undefined) {
    const word = first.textContent;
    return word === "an empty list" ? { list: [] } : word === "an empty map" ? { map: [] } : { word };
  }
  const items = [...container.children];
  expect(items.length).toBeGreaterThan(0);
  expect(items.every((item) => item.getAttribute("role") === "listitem")).toBe(true);
  if (container.classList.contains("json-list")) {
    return { list: items.map((item) => read([...item.childNodes])) };
  }
  expect(container.className).toBe("json-map");
  return {
    map: items.map((item) => {
      const [key, colon, ...value] = [...item.childNodes];
      expect(key instanceof Element ? key.className : "").toBe("key");
      expect(colon?.textContent).toBe(": ");
      return [key?.textContent ?? "", read(value)] as const;
    }),
  };
}

/** What a whole value says on the page. */
async function said(value: unknown): Promise<{ readonly said: Said; readonly container: Element }> {
  const { container } = await render(<Whole value={made(value)} box="value" />);
  const json = container.querySelector(".json");
  if (json === null) {
    throw new Error("no value");
  }
  return { said: read([...json.childNodes].filter((node) => !(node instanceof Element && node.classList.contains("note")))), container };
}

/** Lists one inside another, `depth` of them, `inner` in the innermost. */
const nested = (depth: number, inner: string): string => `${"[".repeat(depth)}${inner}${"]".repeat(depth)}`;

/** A small generator of the test's own (a linear congruence): the same values on every run. */
function random(seed: number): () => number {
  let state = seed;
  return () => {
    state = (state * 48_271) % 2_147_483_647;
    return state / 2_147_483_647;
  };
}

function value(next: () => number, depth: number): unknown {
  const pick = Math.floor(next() * (depth === 0 ? 5 : 8));
  const text = (): string => (next() < 0.2 ? (CORPUS[Math.floor(next() * CORPUS.length)]?.text ?? "") : "abc \n".repeat(Math.floor(next() * 3)) + String(Math.floor(next() * 1000)));
  switch (pick) {
    case 0:
      return null;
    case 1:
      return next() < 0.5;
    case 2:
      return Math.floor(next() * 1e6) / 8;
    case 3:
    case 4:
      return text();
    case 5:
    case 6:
      return Array.from({ length: Math.floor(next() * 6) }, () => value(next, depth - 1));
    default:
      return Object.fromEntries(Array.from({ length: Math.floor(next() * 6) }, () => [text(), value(next, depth - 1)]));
  }
}

describe("all of a value is on the page", () => {
  /** Random values of a seed, each read back from the page; how many values they hold together. */
  async function readBack(seed: number, rounds: number): Promise<number> {
    const next = random(seed);
    let values = 0;
    for (let round = 0; round < rounds; round += 1) {
      const one = value(next, 5);
      const shown = await said(one);
      expect(shown.said).toEqual(saying(one));
      values += sizeOf(made(one)).values ?? 0;
    }
    return values;
  }

  // A row's own test takes no time limit of its own (D427), so it reads back a fifth of them.
  it("R101: random values, hostile texts and keys among them, are read back from the page whole, each long one in its box", async () => {
    expect.hasAssertions();
    expect(await readBack(464, 80)).toBeGreaterThan(200);
  });

  it("more of them", async () => {
    expect(await readBack(467, 320)).toBeGreaterThan(800);
  }, 60_000);

  it("what the form beside others cuts: 1,000 values, 40 levels, a text and a key of 5,000 code points", async () => {
    for (const one of [Array.from({ length: 1000 }, (_, index) => index), JSON.parse(nested(40, '"deep"')) as unknown, { a: "x".repeat(5000), ["k".repeat(5000)]: ["last"] }, Array.from({ length: 300 }, () => "0123456789")]) {
      const shown = await said(one);
      expect(shown.said).toEqual(saying(one));
      expect(shown.container.textContent).not.toContain("not shown");
      expect(shown.container.querySelector(".cut, .rest")).toBe(null);
      // The control: the form beside others leaves some of it out.
      const beside = await render(<Json value={box(JSON.stringify(one))} />);
      expect(beside.container.querySelector(".cut, .rest")).not.toBe(null);
    }
  }, 60_000);

  it("a text: whole, in its line, in a block where it holds a line feed or stands apart, each hostile one escaped, a carriage return before a line feed too", async () => {
    for (const { text } of [...CORPUS, { text: "a\r\nb" }, { text: "a\n" }, { text: "" }, { text: "x".repeat(10_000) }]) {
      const held = wholeText(boxText(text));
      expect(held).not.toBe(null);
      if (held !== null) {
        const { container } = await render(<Whole value={held} box="text" />);
        expect(container.querySelector("bdi.data")?.textContent).toBe(visible(text));
        expect(container.querySelectorAll(".block").length).toBe(text.includes("\n") ? 1 : 0);
        const apart = await render(<Whole value={held} box="evidence" apart />);
        expect(apart.container.querySelectorAll("bdi.data")).toHaveLength(1);
        expect(apart.container.querySelector("bdi.data")?.textContent).toBe(visible(text));
        expect(apart.container.querySelectorAll(".block, .scrolls").length).toBe(1);
      }
    }
  }, 60_000);
});

describe("a line above a value says that some of it is shown as escapes, and only where some is (D467)", () => {
  const said_ = async (value: Held): Promise<string[]> => {
    const shown = await render(<Whole value={value} box="value" />);
    const notes = [...shown.container.querySelectorAll("p.note")].map((note) => note.textContent).filter((text) => text.includes("may not be drawn"));
    shown.unmount();
    return notes;
  };

  it("the words, which say no more than that they may look like others", () => {
    expect(ESCAPED).toEqual({
      text: "This text has characters that may not be drawn, or may look like others. They are shown as escapes here.",
      json: "This value has characters that may not be drawn, or may look like others. They are shown as escapes here.",
    });
  });

  it("a text: every one of the corpus, by what is escaped in it", async () => {
    for (const { text } of [...CORPUS, { text: "" }, { text: "plain, caf\u00e9 e\u0301" }, { text: "a\n" }, { text: "a\nb" }, { text: "a\u00a0b" }]) {
      const held = wholeText(boxText(text)) ?? made(null);
      expect(await said_(held)).toEqual(visible(text) === text ? [] : [ESCAPED.text]);
    }
  }, 60_000);

  it.each([
    ["a text in it", { a: ["x", "a\u00a0b"] }, true],
    ["a key in it", { "a\u200d": 1 }, true],
    ["a text that ends in a line feed", ["a\n"], true],
    ["the first of many texts", ["\u3164", "b", "c"], true],
    ["nothing", { a: ["x", 1, null, true] }, false],
    ["nothing, long", Array.from({ length: 300 }, () => "a b"), false],
    ["one of a long value", [...Array.from({ length: 300 }, () => "a b"), "\ufe0f"], true],
  ])("a value: %s", async (_case, value, some) => {
    expect(await said_(made(value))).toEqual(some ? [ESCAPED.json] : []);
  });
});

describe("the lines of a text stand in blocks of 256 (a browser's time over a block grows with the square of its lines)", () => {
  /** What the page says of a text, its blocks of lines and the most line feeds in one, or in none of them. */
  async function lines(text: string): Promise<{ readonly said: string | undefined; readonly blocks: string[]; readonly most: number }> {
    const held = wholeText(boxText(text));
    if (held === null) {
      throw new Error("over a bound");
    }
    const shown = await render(<Whole value={held} box="text" />);
    const { container } = shown;
    const data = container.querySelector("bdi.data");
    const parts = [...container.querySelectorAll(".lines")];
    // Each stands in the isolate, and holds the one element that has the data's mark.
    expect(parts.every((part) => part.parentElement === data && part.childNodes.length === 1 && part.firstElementChild?.tagName === "SPAN" && part.firstElementChild.className === "")).toBe(true);
    const blocks = parts.map((part) => part.textContent);
    expect(blocks.length === 0 || blocks.join("") === data?.textContent).toBe(true);
    const most = Math.max(...(blocks.length === 0 ? [data?.textContent ?? ""] : blocks).map((block) => block.split("\n").length - 1));
    const found = { said: data?.textContent, blocks, most };
    shown.unmount();
    return found;
  }

  it.each([0, 1, 255, 256, 257, 511, 512, 513, 32_767])("%i line feeds: every one said, no block of more than 256", async (feeds) => {
    for (const text of ["\n".repeat(feeds), "a\n".repeat(feeds), `${"a\n".repeat(feeds)}z`, "\r\n".repeat(feeds)]) {
      const found = await lines(text);
      expect(found.said === visible(text)).toBe(true);
      expect(found.most).toBeLessThanOrEqual(256);
      // Only a text that needs them has them, and each but the last holds as many lines as it may.
      const wanted = text.endsWith("z") ? Math.floor(feeds / 256) + 1 : Math.ceil(feeds / 256);
      expect(found.blocks.length).toBe(wanted <= 1 ? 0 : wanted);
      expect(found.blocks.slice(0, -1).every((block) => block.split("\n").length === 257 && block.endsWith("\n"))).toBe(true);
      // No block is empty: an empty one would be a line that the text does not have.
      expect(found.blocks.every((block) => block !== "")).toBe(true);
    }
  }, 120_000);

  it("an escape in a block of lines keeps its mark, and what is between two its own", async () => {
    const feeds = 600;
    const held = wholeText(boxText("\u007fa\r\n".repeat(feeds)));
    if (held === null) {
      throw new Error("over a bound");
    }
    const { container } = await render(<Whole value={held} box="text" />);
    expect(container.querySelectorAll(".lines")).toHaveLength(3);
    expect([...container.querySelectorAll(".lines .escape")].map((escape) => escape.textContent)).toEqual(Array.from({ length: feeds }, (_, index) => ["\\x7f", index === feeds - 1 ? "\\x0d\\x0a" : "\\x0d"]).flat());
  });

  it("a form beside others has none", async () => {
    const ref = await render(<Ref value={boxText("a\n".repeat(1000))} />);
    expect(ref.container.querySelectorAll(".lines")).toHaveLength(0);
  });
});

describe("the bounds", () => {
  it("are the server's: a value of 64 KiB of JSON, 64 lists and maps one inside another", () => {
    const bytes = limit("MAX_PROPOSAL_BYTES");
    const levels = limit("MAX_DEPTH");
    expect([bytes, levels]).toEqual([65_536, 64]);
    // The most values 64 KiB of JSON can hold: a list of one-digit numbers.
    const most = `[${Array.from({ length: (bytes - 2) / 2 }, () => "0").join(",")}]`;
    expect(Buffer.byteLength(most)).toBeLessThanOrEqual(bytes);
    expect(wholeJson(box(most))).not.toBe(null);
    // The most code points: one text.
    expect(whole("x".repeat(bytes - 2))).not.toBe(null);
    expect(wholeJson(box(nested(levels, "0")))).not.toBe(null);
    expect(wholeJson(box(nested(levels, "")))).not.toBe(null);
  });

  it.each([
    ["values, the list itself among them", (n: number) => `[${Array.from({ length: n - 1 }, () => "null").join(",")}]`, 32_768],
    ["values of maps", (n: number) => `[${Array.from({ length: (n - 2) / 2 }, () => '{"":0}').join(",")},1]`, 32_768],
    ["code points of a text", (n: number) => JSON.stringify("a".repeat(n)), 65_536],
    ["code points outside the BMP, one each", (n: number) => JSON.stringify("\u{1f600}".repeat(n)), 65_536],
    ["code points of keys and of what they name", (n: number) => JSON.stringify({ ["k".repeat(40_000)]: "v".repeat(n - 40_000) }), 65_536],
    ["code points of many texts", (n: number) => JSON.stringify(["a".repeat(30_000), "b".repeat(30_000), "c".repeat(n - 60_000)]), 65_536],
    ["lists one inside another, a number in the innermost", (n: number) => nested(n, "7"), 64],
    ["lists one inside another, the innermost empty", (n: number) => nested(n, ""), 64],
    ["maps one inside another", (n: number) => `${'{"a":'.repeat(n)}1${"}".repeat(n)}`, 64],
  ])("%s: at the bound, whole; one more, not offered", (_what, json, bound) => {
    const step = _what === "values of maps" ? 2 : 1;
    expect(wholeJson(box(json(bound)))).not.toBe(null);
    expect(wholeJson(box(json(bound + step)))).toBe(null);
  });

  it("within them the tree holds every value, level and code point that was measured, with no rest in it", () => {
    /** A tree's values, lists and maps among them, its levels, its code points and whether some of it is left out. */
    const count = (shown: JsonShown | null, level = 1): { readonly values: number; readonly levels: number; readonly points: number; readonly rest: boolean } => {
      if (shown === null) {
        return { values: 0, levels: 0, points: 0, rest: true };
      }
      const texts = shown.kind === "text" ? [shown.text] : shown.kind === "map" ? shown.members.map((member) => member.key) : [];
      const own = { values: 1, levels: level, points: texts.reduce((sum, text) => sum + Array.from(readText(text)).length, 0), rest: (shown.kind === "list" || shown.kind === "map") && shown.rest };
      const inside = shown.kind === "list" ? shown.items : shown.kind === "map" ? shown.members.map((member) => member.value) : [];
      return inside
        .map((item) => count(item, level + 1))
        .reduce((sum, one) => ({ values: sum.values + one.values, levels: Math.max(sum.levels, one.levels), points: sum.points + one.points, rest: sum.rest || one.rest }), own);
    };
    const cases: readonly (readonly [string, number, number, number])[] = [
      [`[${Array.from({ length: 32_767 }, () => "0").join(",")}]`, 32_768, 2, 0],
      [`[${Array.from({ length: 16_383 }, () => '{"":0}').join(",")},1]`, 32_768, 3, 0],
      [nested(64, "7"), 65, 65, 0],
      [nested(64, ""), 64, 64, 0],
      [`${'{"a":'.repeat(64)}1${"}".repeat(64)}`, 65, 65, 64],
      [JSON.stringify("\u{1f600}".repeat(65_536)), 1, 1, 65_536],
      [JSON.stringify(["a".repeat(30_000), { ["k".repeat(30_000)]: "c".repeat(5_536) }]), 4, 3, 65_536],
      [JSON.stringify(Array.from({ length: 13_107 }, () => "abcde")), 13_108, 2, 65_535],
    ];
    for (const [json, values, levels, points] of cases) {
      const held = wholeJson(box(json));
      const shown = held === null ? null : shownWhole(held);
      expect(count(shown?.kind === "json" ? shown.tree : null), json.slice(0, 40)).toEqual({ values, levels, points, rest: false });
      expect(held === null ? null : sizeOf(held)).toEqual({ values, points });
    }
  });

  it("a text's own bound, and a much longer text is refused", () => {
    expect(wholeText(boxText("a".repeat(65_536)))).not.toBe(null);
    expect(wholeText(boxText("a".repeat(65_537)))).toBe(null);
    expect(wholeText(boxText("a".repeat(1_000_000)))).toBe(null);
    expect(wholeText(boxText("\u{1f600}".repeat(65_537)))).toBe(null);
  });

  it("1,000 tabs in a row, wherever they stand, and no more; tabs apart, line feeds and spaces have the text's bound alone (D467)", () => {
    const run = (count: number): string => "\t".repeat(count);
    for (const [at, put] of [
      ["alone", (tabs: string) => tabs],
      ["at the start", (tabs: string) => `${tabs}x`],
      ["at the end", (tabs: string) => `x${tabs}`],
      ["after a shorter run", (tabs: string) => `${run(500)}x${tabs}\n${run(500)}`],
    ] as const) {
      expect([wholeText(boxText(put(run(1000)))) === null, wholeText(boxText(put(run(1001)))) === null], at).toEqual([false, true]);
      for (const [where, json] of [
        ["a value", (text: string) => JSON.stringify([1, { a: text }])],
        ["a key", (text: string) => JSON.stringify([1, { [text]: 1 }])],
      ] as const) {
        expect([wholeJson(box(json(put(run(1000))))) === null, wholeJson(box(json(put(run(1001))))) === null], `${at}, ${where}`).toEqual([false, true]);
      }
    }
    // Two texts side by side are two runs.
    expect(wholeJson(box(JSON.stringify([run(1000), run(1000)])))).not.toBe(null);
    for (const text of [`${run(1000)}x`.repeat(60), "\n".repeat(60_000), " ".repeat(60_000)]) {
      expect(wholeText(boxText(text))).not.toBe(null);
    }
  });
});

describe("a long one stands in a box that scrolls", () => {
  it.each([
    ["200 values", Array.from({ length: 199 }, () => 0), false, "200", "0"],
    ["201 values", Array.from({ length: 200 }, () => 0), true, "201", "0"],
    ["2,000 code points, keys and texts", { ["k".repeat(1000)]: "v".repeat(1000) }, false, "2", "2000"],
    ["2,001 code points", { ["k".repeat(1000)]: "v".repeat(1001) }, true, "2", "2001"],
    ["8 levels", JSON.parse(nested(7, "0")) as unknown, false, "8", "0"],
    ["9 levels", JSON.parse(nested(8, "0")) as unknown, true, "9", "0"],
    ["40 line feeds, of a key and of texts", { ["\n".repeat(10)]: ["\n".repeat(10), "a\nb".repeat(20)] }, false, "3", "80"],
    ["41 line feeds", { ["\n".repeat(10)]: ["\n".repeat(10), "a\nb".repeat(21)] }, true, "4", "83"],
    ["40 line feeds, each after a carriage return", ["\r\n".repeat(20), "\r\n".repeat(20)], false, "3", "80"],
    ["41 line feeds, each after a carriage return", ["\r\n".repeat(20), "\r\n".repeat(21)], true, "3", "82"],
    ["41 carriage returns alone, which end no line", ["\r".repeat(41)], false, "2", "41"],
    ["9 levels, then a shallow one", [JSON.parse(nested(7, "0")), 1] as unknown, true, "10", "0"],
  ])("%s", async (_what, one, long, values, characters) => {
    const { container } = await render(<Whole value={made(one)} box="value" />);
    const scrolls = container.querySelectorAll(".scrolls");
    expect(scrolls).toHaveLength(long ? 1 : 0);
    if (long) {
      const [found] = scrolls;
      expect(found?.getAttribute("tabindex")).toBe("0");
      expect(found?.getAttribute("role")).toBe("group");
      expect(found?.getAttribute("aria-label")).toBe("the whole value, in a box that scrolls");
      expect(found?.querySelector(".json")).not.toBe(null);
      // Its size stands before it.
      expect(found?.previousElementSibling?.textContent).toBe(`Long: values: ${values}, characters: ${characters}. All of it is in this box, which scrolls.`);
    }
  });

  it("a text's of more than 40 line feeds, however few its characters", async () => {
    expect(WHOLE_FEEDS).toBe(40);
    for (const [end, count, long] of [["\n", 40, false], ["\n", 41, true], ["\n", 1999, true], ["\r\n", 40, false], ["\r\n", 41, true], ["\r", 41, false]] as const) {
      const text = end.repeat(count);
      const held = wholeText(boxText(text));
      expect(held).not.toBe(null);
      if (held !== null) {
        const { container } = await render(<Whole value={held} box="evidence" apart />);
        expect(container.querySelectorAll(".scrolls")).toHaveLength(long ? 1 : 0);
        expect(container.querySelector(".size")?.textContent ?? null).toBe(long ? `Long: characters: ${String(text.length)}. All of it is in this box, which scrolls.` : null);
      }
    }
  });

  it("a text's: over 2,000 code points, its size in characters alone, one box and no block around a passage", async () => {
    for (const [length, long] of [[2000, false], [2001, true]] as const) {
      const held = wholeText(boxText("e".repeat(length)));
      expect(held).not.toBe(null);
      if (held !== null) {
        const { container } = await render(<Whole value={held} box="evidence" apart />);
        expect(container.querySelectorAll(".scrolls")).toHaveLength(long ? 1 : 0);
        expect(container.querySelectorAll(".block")).toHaveLength(long ? 0 : 1);
        if (long) {
          expect(container.querySelector(".size")?.textContent).toBe("Long: characters: 2001. All of it is in this box, which scrolls.");
          expect(container.querySelector(".scrolls")?.getAttribute("aria-label")).toBe("the whole evidence, in a box that scrolls");
        }
      }
    }
  });
});

describe("the runs of a text stand in groups (a browser's time over a <bdi> grows with the square of its children)", () => {
  /** The most child nodes of an element of a text's isolate, the isolate among them. */
  const most = (container: Element): number => Math.max(...[...container.querySelectorAll("bdi.data, bdi.data *")].map((element) => element.childNodes.length));

  it("no element of the whole form has more than 256 children, however the text alternates", async () => {
    expect(GROUP).toBe(256);
    for (const [text, runs] of [
      ["a\u007f".repeat(32_768), 65_536],
      ["a\u007f".repeat(128), 256],
      [`${"a\u007f".repeat(128)}a`, 257],
    ] as const) {
      const held = wholeText(boxText(text));
      expect(held).not.toBe(null);
      if (held !== null) {
        const { container } = await render(<Whole value={held} box="text" />);
        expect(container.querySelectorAll(".escape")).toHaveLength(Math.floor(runs / 2));
        expect(container.querySelector("bdi.data")?.textContent).toBe(visible(text));
        expect(most(container)).toBe(runs > 256 ? 256 : runs);
      }
    }
  }, 120_000);

  it("a longer one still, past the whole form's bound (a pointer, a data token): groups of groups; and the cut form's", async () => {
    const pairs = 256 * 256;
    const ref = await render(<Ref value={boxText("a\u007f".repeat(pairs))} />);
    expect(ref.container.querySelectorAll(".escape")).toHaveLength(pairs);
    expect(most(ref.container)).toBe(256);
    const cut = await render(<Text value={boxText("a\u007f".repeat(1500))} />);
    expect(cut.container.querySelector("bdi.data")?.textContent).toBe(`${visible("a\u007f".repeat(1000))}…`);
    expect(most(cut.container)).toBe(256);
  }, 120_000);
});

describe("a whole value is made by its measure alone", () => {
  it("not by hand, by a copy or by a proxy, and it shows nothing of itself", () => {
    const held = made([1, "two"]);
    expect(Held.holds(held)).toBe(true);
    expect(Object.isFrozen(held)).toBe(true);
    expect(Reflect.ownKeys(held)).toEqual([]);
    const Loose = Held as unknown as new (...given: readonly unknown[]) => unknown;
    expect(() => new Loose(Symbol("aibi.whole"), { kind: "text" }, {})).toThrow(FORGED_WHOLE);
    for (const forged of [Object.assign({}, held), Object.create(held) as object, new Proxy(held, {}), {}, null]) {
      expect(Held.holds(forged)).toBe(false);
      expect(() => shownWhole(forged as Held)).toThrow(TypeError);
    }
  });

  it("the operator's own name, whole, as it is recorded: with the spaces around it and its own code points", async () => {
    // A letter and its combining mark, and its spaces, which no-one reads but which are in the record.
    const name = "  Zoe\u0308 \u00a0";
    const own = wholeName(name);
    expect(own).not.toBe(null);
    if (own !== null) {
      const { container } = await render(<Whole value={own} box="text" />);
      expect(container.querySelector("bdi.data")?.textContent).toBe(visible(name));
    }
    const held = wholeName("Ada\u202e \u{1f600}");
    expect(held).not.toBe(null);
    if (held !== null) {
      const { container } = await render(<Whole value={held} box="text" />);
      expect(container.querySelector("bdi.data")?.textContent).toBe("Ada\\u202e \u{1f600}");
    }
  });
});
