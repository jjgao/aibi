/**
 * What tells data from the page's words on the operator screens (D462, A6): the answers that hold a
 * hostile text at every position the document has one, made from the generated table
 * (`operator-shapes.ts`) and never from a list written here; and what the browser computed for each of
 * them, on every line it takes.
 */
import type { Locator, Page } from "@playwright/test";

import { OPERATOR_READS, OPERATOR_SHAPES } from "../src/api/generated/operator-shapes";
import type { Shape } from "../src/api/generated/shapes";

/** Lines the page itself writes, with line feeds between them, a line that must wrap and a text that has
 * no place to. */
export const SPOOF = `Seen in the README\n\naccepted in the open draft, not published\n\n\nitems: /label\n\nproposed by operator:Ada at 2026-12-25T00:00:00Z · proposal 2\n\nremoves the whole descriptor ${"and nobody declared this ".repeat(20)}\n${"W".repeat(400)}`;

/** The same without a line feed: what an agent's name may be, which the server takes on one line. No block
 * stands around it, so that the mark on each of its lines is all that tells it from the page's words. */
export const ONE_LINE = `ada${"\u3000".repeat(30)}accepted in the open draft, not published ${"\u3000".repeat(200)}; accepted in the open draft, not published at 2026-12-25T00:00:00Z · proposal 2 ${"and nobody declared this ".repeat(20)}`;

/** An answer of a read's, and the place of each hostile text in it, by the number that begins the text. */
export interface Hostile {
  readonly body: string;
  readonly places: readonly string[];
}

/** The answer of a read, made from its shape: a list has two members, of which the first takes each
 * choice's first arm and `false`, the second its last and `true`; every member a record may have is there; and each
 * text is a hostile one of its own. A closed word is the document's: the seam refuses any other. */
export function hostile(read: keyof typeof OPERATOR_READS, spelled = SPOOF): Hostile {
  const places: string[] = [];
  const text = (at: string): string => `[${String(places.push(at) - 1)}] ${spelled}`;
  const keyOf = (shape: Shape, at: string): string => (shape.t === "enum" ? (shape.v[0] ?? "") : text(`${at}{key}`));
  const made = (shape: Shape, at: string, second: boolean): unknown => {
    switch (shape.t) {
      case "ref": {
        const named = OPERATOR_SHAPES[shape.n];
        if (named === undefined) {
          throw new Error(`no component ${shape.n}`);
        }
        return made(named, at, second);
      }
      case "str":
        return text(at);
      case "num":
        return second ? 2 : 1;
      case "bool":
        return second;
      case "null":
        return null;
      case "enum":
        return shape.v[second ? shape.v.length - 1 : 0];
      case "json":
        return { [text(`${at}{key}`)]: [text(`${at}{text}`)] };
      case "or":
        return made(shape.o[second ? shape.o.length - 1 : 0] ?? { t: "null" }, at, second);
      case "arr":
        return shape.i.t === "seg" ? [{ text: text(`${at}{words}`) }, { data: text(`${at}{data}`) }] : [made(shape.i, `${at}[]`, false), made(shape.i, `${at}[]`, true)];
      case "rec":
        // A change with a size is one whose sides are not sent (D463): the second alone has one.
        return Object.fromEntries(Object.entries(shape.p).filter(([name]) => name !== "too_large" || second).map(([name, member]) => [name, made(member, `${at}.${name}`, second)]));
      case "map":
        return Object.fromEntries((shape.pp ?? [["", shape.v] as const]).map(([, member]) => [keyOf(shape.k ?? { t: "str" }, at), made(member, `${at}{value}`, second)]));
      case "all": {
        // Every part holds of the one value: a map's keys are the closed ones where a part closes them.
        const [first, ...others] = shape.o;
        const closed = others.flatMap((part) => (part.t === "rec" ? Object.entries(part.p) : [])).flatMap(([name, member]) => (member.t === "map" && member.k !== undefined ? [[name, member.k] as const] : []));
        if (first?.t !== "rec") {
          throw new Error(`a shape this test does not make: ${at}`);
        }
        const p = Object.fromEntries(Object.entries(first.p).map(([name, member]) => [name, member.t === "map" ? { ...member, k: closed.find(([found]) => found === name)?.[1] ?? { t: "str" as const } } : member]));
        return made({ ...first, p }, at, second);
      }
      case "own":
        return { text: text(at) };
      case "seg":
      case "any":
      case "never":
      case "const":
        throw new Error(`a shape this test does not make: ${at} ${shape.t}`);
    }
  };
  const body = JSON.stringify(made({ t: "ref", n: OPERATOR_READS[read] }, read, false));
  return { body, places };
}

/** What stands at one hostile text on the page: the number that begins it, whether it is marked as data,
 * whether it stands in a block, and what is wrong with it. */
export interface Mark {
  readonly place: number;
  readonly data: boolean;
  readonly block: boolean;
  readonly problems: readonly string[];
}

/** How the page is looked at: as it is, with the browser's `forced` colours, which leave a border on all
 * four sides, or on `paper`, where no background is printed and the line under each line is what tells.
 * `lined`: the texts hold line feeds, so that each must stand in a block. */
export interface Look {
  readonly as?: "screen" | "forced" | "paper";
  readonly lined?: boolean;
}

/** Every hostile text on the page, and what tells it from the page's words beside it. */
export async function marks(within: Locator, { as = "screen", lined = true }: Look = {}): Promise<Mark[]> {
  return within.evaluate((root, look) => {
    const noColours = look.as === "forced";
    const parsed = (colour: string): readonly number[] => (/^rgba?\(([^)]*)\)$/u.exec(colour)?.[1] ?? "").split(/[\s,/]+/u).map(Number);
    const clear = (colour: string): boolean => parsed(colour)[3] === 0;
    /** The background an element stands on: its own, or the nearest one behind it; the page's is white. */
    const behind = (element: Element | null): string => {
      for (let at = element; at !== null; at = at.parentElement) {
        const colour = getComputedStyle(at).backgroundColor;
        if (!clear(colour)) {
          return colour;
        }
      }
      return "rgb(255, 255, 255)";
    };
    const light = (colour: string): number =>
      parsed(colour)
        .slice(0, 3)
        .map((part) => (part / 255 <= 0.03928 ? part / 255 / 12.92 : ((part / 255 + 0.055) / 1.055) ** 2.4))
        .reduce((sum, part, index) => sum + part * ([0.2126, 0.7152, 0.0722][index] ?? 0), 0);
    const contrast = (one: string, two: string): number => (Math.max(light(one), light(two)) + 0.05) / (Math.min(light(one), light(two)) + 0.05);
    const bordered = (style: CSSStyleDeclaration): boolean => ["top", "right", "bottom", "left"].every((side) => style.getPropertyValue(`border-${side}-style`) !== "none" && Number.parseFloat(style.getPropertyValue(`border-${side}-width`)) >= 1);

    /** A line under the text, on what is behind it and on what is under it: 3:1 or more against both. */
    const underlined = (style: CSSStyleDeclaration, ...on: readonly string[]): boolean =>
      style.borderBottomStyle !== "none" && Number.parseFloat(style.borderBottomWidth) >= 1 && on.every((colour) => contrast(style.borderBottomColor, colour) >= 3);
    /** Whether a word of the page's has a line under it: its own, or one of an element in its line. */
    const lineUnder = (element: Element | null): boolean => {
      for (let at = element; at !== null && getComputedStyle(at).display === "inline"; at = at.parentElement) {
        if (getComputedStyle(at).borderBottomStyle !== "none") {
          return true;
        }
      }
      return false;
    };

    const found: { place: number; data: boolean; block: boolean; problems: string[] }[] = [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node !== null; node = walker.nextNode()) {
      const parent = node.parentElement;
      const data = parent?.closest(".data") ?? null;
      const block = parent?.closest(".block") ?? null;
      const number = /^\[(\d+)\] /u.exec(node.nodeValue ?? "")?.[1];
      if (number === undefined) {
        // A word of the page's, or a dataset's own id, which no hostile answer holds: in no block, and a word
        // of the page's (a button's apart, whose colours are the browser's) on no background but the page's.
        const page = parent !== null && data === null;
        if (block !== null) {
          found.push({ place: -1, data: data !== null, block: true, problems: [`a word of the page in a block: ${node.nodeValue ?? ""}`] });
        } else if (page && !noColours && parent.closest("button") === null && behind(parent) !== "rgb(255, 255, 255)") {
          found.push({ place: -1, data: false, block: false, problems: [`a word of the page on a mark: ${node.nodeValue ?? ""}`] });
        } else if (page && lineUnder(parent)) {
          found.push({ place: -1, data: false, block: false, problems: [`a word of the page with a line under it: ${node.nodeValue ?? ""}`] });
        }
        continue;
      }
      const problems: string[] = [];
      const range = document.createRange();
      range.selectNodeContents(node);
      const lines = [...range.getClientRects()].filter(({ width }) => width > 0);
      if (lines.length < (look.lined ? 6 : 2)) {
        problems.push(`${String(lines.length)} lines`);
      }
      // The line's own mark: the data's, or, of a message's words, the block's.
      const marked = data ?? block;
      if (marked === null || (look.lined && block === null)) {
        problems.push("in the page's own line");
      }
      if (marked !== null) {
        const style = getComputedStyle(marked);
        const paper = behind((block ?? marked).parentElement);
        const boxes = [...marked.getClientRects()];
        // The words of a message have no mark but their block, whose edge the spaces at a line's end hang over:
        // of them, the boxes of what is no space.
        const drawn = data !== null ? lines : [...(node.nodeValue ?? "").matchAll(/\S+/gu)].flatMap(({ 0: word, index }) => {
          range.setStart(node, index);
          range.setEnd(node, index + word.length);
          return [...range.getClientRects()];
        });
        const uncovered = drawn.filter((line) => !boxes.some((box) => box.left <= line.left + 1 && box.right >= line.right - 1 && box.top <= line.top + line.height / 2 && box.bottom >= line.top + line.height / 2));
        if (uncovered.length > 0) {
          problems.push(`${String(uncovered.length)} lines outside its box`);
        }
        if (data !== null && style.getPropertyValue("-webkit-box-decoration-break") !== "clone") {
          problems.push("a mark that is not on every line");
        }
        if (noColours && !bordered(style)) {
          problems.push("no border on its lines");
        }
        if (look.as === "screen" && (clear(style.backgroundColor) || style.backgroundColor === paper)) {
          problems.push("the page's own background");
        }
        if (look.as === "screen" && data !== null && style.backgroundColor === behind(data.parentElement)) {
          problems.push("the background of what it stands in");
        }
        if (!noColours && data !== null && !underlined(style, paper, behind(marked.parentElement), behind(marked))) {
          problems.push("no line under its lines");
        }
        if (!noColours && contrast(getComputedStyle(parent ?? marked).color, behind(marked)) < 4.5) {
          problems.push("too little contrast");
        }
      }
      if (block !== null && !bordered(getComputedStyle(block))) {
        problems.push("a block without a border");
      }
      if (block !== null && getComputedStyle(block).display !== "block") {
        problems.push("a block in the page's line");
      }
      found.push({ place: Number(number), data: data !== null, block: block !== null, problems });
    }
    return found;
  }, { as, lined });
}

/** Take a rule out of the page's stylesheets, wherever it stands, by its selector or, of a rule for many, one of them: how
 * many were taken. */
export async function without(page: Page, selector: string, forced = false): Promise<number> {
  return page.evaluate(
    ([name, inMedia]) => {
      let taken = 0;
      for (const sheet of document.styleSheets) {
        for (const list of inMedia ? [...sheet.cssRules].filter((rule) => rule instanceof CSSMediaRule) : [sheet]) {
          for (let index = list.cssRules.length - 1; index >= 0; index -= 1) {
            const rule = list.cssRules[index];
            if (rule instanceof CSSStyleRule && rule.selectorText.split(", ").includes(name)) {
              list.deleteRule(index);
              taken += 1;
            }
          }
        }
      }
      return taken;
    },
    [selector, forced] as const,
  );
}

/** Put rules into the last stylesheet of the page, after its own (the CSSOM: no inline style, so the policy
 * holds); `removed` takes them out again. */
export async function ruled(page: Page, rules: readonly string[]): Promise<{ readonly removed: () => Promise<void> }> {
  await page.evaluate((added) => {
    const sheet = document.styleSheets[document.styleSheets.length - 1];
    for (const rule of added) {
      sheet?.insertRule(rule, sheet.cssRules.length);
    }
  }, rules);
  return {
    removed: () =>
      page.evaluate((count) => {
        const sheet = document.styleSheets[document.styleSheets.length - 1];
        for (let taken = 0; taken < count; taken += 1) {
          sheet?.deleteRule(sheet.cssRules.length - 1);
        }
      }, rules.length),
  };
}
