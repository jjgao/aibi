/**
 * What a page shows is what its DOM holds (D435, D462): no stylesheet or attribute of the app's hides a
 * word, shrinks it, moves it away or adds one. `result.spec.ts` holds it for the result screen and
 * `seen.spec.ts` for the operator's, in both builds, with the same check and controls that fail it.
 */
import type { Locator, Page } from "@playwright/test";

type Declared = Readonly<Record<string, string>>;

const SIDES = ["top", "right", "bottom", "left"] as const;

/** A border on all four sides, as the browser expands it: no image. */
const bordered = (width: string, style: string, color: string): Declared => ({
  ...Object.fromEntries(SIDES.flatMap((side) => [[`border-${side}-width`, width], [`border-${side}-style`, style], [`border-${side}-color`, color]])),
  "border-image-source": "none",
  "border-image-slice": "100%",
  "border-image-width": "1",
  "border-image-outset": "0",
  "border-image-repeat": "stretch",
});

/** A margin or a padding: above and below, then at the sides. */
const spaced = (what: "margin" | "padding", ends: string, sides: string): Declared => ({ [`${what}-top`]: ends, [`${what}-right`]: sides, [`${what}-bottom`]: ends, [`${what}-left`]: sides });

/**
 * What a selector that is not one of `SCOPED`'s may declare, each longhand with its exact values, as the browser
 * writes them: only what can neither cover, clip, move out of sight nor hide a text, whatever it is on (the most
 * each can do is said beside it). No property is allowed by a prefix or by its name alone: a border or an
 * outline of 40em covers a page, a filled `border-image` the text of its own box, and an outline takes no room,
 * so that a text under it is still laid out where it was (round 1 of act-b1's code).
 */
const ANYWHERE: Readonly<Record<string, readonly string[]>> = {
  // A line of 1 pixel: over the edge of the line above, on an element within a line.
  "border-top-width": ["1px"],
  "border-top-style": ["solid"],
  "border-top-color": ["rgb(204, 204, 204)", "rgb(221, 221, 221)"],
  "border-left-width": ["1px"],
  "border-left-style": ["solid"],
  "border-left-color": ["rgb(118, 118, 118)"],
  // Room, never less than none: a text 2em further on.
  "margin-top": ["0.25em", "0.5em", "0.75em", "1em", "1.5em", "2em"],
  "margin-bottom": ["0.25em", "0.5em", "1em"],
  "margin-left": ["0px", "0.5em"],
  "margin-right": ["0px"],
  // Room at the side. Above or below, on an element within a line, a padding would lay its background over the
  // lines beside it.
  "padding-left": ["0.75em"],
  // Dark, on each background there is: a contrast of 5.8 at the least.
  color: ["rgb(85, 85, 85)", "rgb(138, 75, 0)", "rgb(89, 89, 89)"],
  // How the letters look (the build writes `bold` as its number).
  "font-style": ["italic"],
  "font-weight": ["bold", "700"],
};

/** The mark of a text from data: its tabs, spaces and line feeds kept, wrapped anywhere, on a background and
 * over a line that every line of it has. */
const MARK: Declared = {
  "white-space-collapse": "break-spaces",
  "text-wrap-mode": "wrap",
  "overflow-wrap": "anywhere",
  "background-color": "rgb(230, 238, 251)",
  "box-decoration-break": "clone",
  "-webkit-box-decoration-break": "clone",
  "border-bottom-width": "1px",
  "border-bottom-style": "solid",
  "border-bottom-color": "rgb(118, 118, 118)",
};

/** The visible form's and a block's (`visible.css`, on every page). */
const LAYOUT: Readonly<Record<string, Declared>> = {
  ".data": MARK,
  // So many lines of a long text, in a block, with the mark on each, which the element around them leaves to
  // them (D464).
  ".lines": { display: "block", "text-align": "left" },
  ".lines > span": MARK,
  ".data:has(> .lines)": Object.fromEntries(SIDES.map((side) => [`border-${side}-style`, "none"])),
  ".token": { "border-bottom-width": "1px", "border-bottom-style": "dashed", "border-bottom-color": "currentcolor" },
  // The escape's isolate, left to right, a little smaller, in its own dotted box.
  ".escape": {
    "unicode-bidi": "isolate",
    direction: "ltr",
    "font-size": "0.85em",
    ...bordered("1px", "dotted", "currentcolor"),
    ...Object.fromEntries(["top-left", "top-right", "bottom-right", "bottom-left"].map((corner) => [`border-${corner}-radius`, "3px"])),
    ...spaced("padding", "0px", "0.15em"),
  },
  // The block of a text that holds line feeds (D462).
  ".block": { display: "block", "background-color": "rgb(246, 246, 246)", "overflow-wrap": "anywhere", ...bordered("1px", "solid", "rgb(118, 118, 118)"), ...spaced("margin", "0.25em", "0px"), ...spaced("padding", "0.25em", "0.5em") },
};

/** The operator's screens' (`operator.css`). */
const OPERATOR: Readonly<Record<string, Declared>> = {
  ".json": { display: "inline" },
  // The box of a long whole value (D464): it scrolls in both directions with no text of it clipped away (`auto`,
  // never `hidden`), and is outlined while it has the keyboard's focus. Its height is safe beside its scrolling
  // alone: without that the value is printed over what follows it (round 2 of act-b1's code). `reject.spec.ts`
  // holds that its end can be brought into sight.
  ".scrolls": { "max-height": "20em", "overflow-x": "auto", "overflow-y": "auto", ...bordered("1px", "solid", "rgb(118, 118, 118)"), ...spaced("padding", "0.5em", "0.5em") },
  ".scrolls:focus-visible": { "outline-color": "rgb(26, 86, 176)", "outline-style": "solid", "outline-width": "3px", "outline-offset": "1px" },
  ".scrolls .json-list": { "min-width": "12em" },
  ".scrolls .json-map": { "min-width": "12em" },
  // A fieldset is as wide as its longest word unless it is told that it need not be.
  ".asking": { "min-width": "0px", ...bordered("2px", "solid", "rgb(26, 86, 176)"), ...spaced("margin", "1em", "0px"), ...spaced("padding", "0px", "1em") },
  // The fields of an import's form (D474) and of a typed text's (D483): no border of their own, each in a line of its own and none past the page.
  ".asking .fields": { "min-width": "0px", ...bordered("0px", "none", "currentcolor"), ...spaced("margin", "0px", "0px"), ...spaced("padding", "0px", "0px") },
  ".asking .fields label": { display: "block", ...spaced("margin", "1em", "0px") },
  ".asking .fields input": { display: "block", "box-sizing": "border-box", "max-width": "100%", width: "30em", "margin-top": "0.25em" },
  // A choice between two names (D475), in the line of its words.
  '.asking .fields input[type="radio"]': { display: "inline", width: "auto", "margin-top": "0px", "margin-right": "0.25em", "margin-bottom": "0px", "margin-left": "0px" },
  ".asking .fields textarea": { "unicode-bidi": "isolate", display: "block", "box-sizing": "border-box", "max-width": "100%", width: "30em", "margin-top": "0.25em" },
  ".fate": { "min-width": "0px", ...bordered("2px", "solid", "rgb(26, 86, 176)"), ...spaced("margin", "1em", "0px"), ...spaced("padding", "0px", "1em") },
  // Their headings, inside the box and as wide as it, with what follows below them (D479): `laid` holds that no text
  // stands outside its block, and `publish.spec.ts` that the heading does not cut the box's upper edge.
  ".asking > legend": { "box-sizing": "border-box", float: "left", width: "100%" },
  ".fate > legend": { "box-sizing": "border-box", float: "left", width: "100%" },
  ".asking > legend + *": { clear: "both" },
  ".fate > legend + *": { clear: "both" },
};

/** The selectors held both ways, by the entry whose stylesheets the page has loaded: each declares all of these,
 * with these values, and nothing else, in whatever rules it stands. A declaration taken away fails `seen` as one
 * added does: some are safe beside each other alone. */
const SCOPED = { catalogue: LAYOUT, operator: { ...LAYOUT, ...OPERATOR } } as const;

export type Entry = keyof typeof SCOPED;

/** The one rule of the sheets that is no style rule: a border on all four sides where the reader's own colours
 * take data's background away; its own selectors and declarations, all of them and nothing else. Any other (a
 * font, a layer, another medium, a rule within a style rule) fails `seen`. */
const MEDIUM = "(forced-colors: active)";
const FORCED: Readonly<Record<string, Declared>> = { ".data": bordered("1px", "solid", "currentcolor"), ".lines > span": bordered("1px", "solid", "currentcolor") };

/** The computed values of what the visible form and a block make, by class, each exact: those that could
 * hide a text or shrink it, or lay it over the page's words. A size and a margin are in the element's own
 * and its parent's font size, and `inherited` is the parent's colour. */
interface Form {
  readonly display: string;
  /** The font's size, of the parent's. */
  readonly size: number;
  readonly color: string;
  /** The margins at the top and the bottom, of the element's font size; those at the sides are none. */
  readonly margin: number;
  readonly under: string;
}
const FORMS: Readonly<Record<string, Form>> = {
  ".data:not(.token, :has(> .lines))": { display: "inline", size: 1, color: "inherited", margin: 0, under: "solid" },
  ".data:has(> .lines)": { display: "inline", size: 1, color: "inherited", margin: 0, under: "none" },
  ".lines": { display: "block", size: 1, color: "inherited", margin: 0, under: "none" },
  ".lines > span": { display: "inline", size: 1, color: "inherited", margin: 0, under: "solid" },
  ".token": { display: "inline", size: 1, color: "inherited", margin: 0, under: "dashed" },
  ".cut": { display: "inline", size: 1, color: "rgb(89, 89, 89)", margin: 0, under: "none" },
  ".escape": { display: "inline", size: 0.85, color: "inherited", margin: 0, under: "dotted" },
  ".block": { display: "block", size: 1, color: "inherited", margin: 0.25, under: "solid" },
};

/** What a stylesheet or an attribute would hide or add, on a view as the browser lays it out:
 * its rendered text (`innerText`) against its DOM's (`textContent`), whitespace aside, but for what a field of several lines
 * holds, which the DOM has as its text and `innerText` leaves out (D483: `typed.spec.ts` holds what such a field shows); every element's
 * `::before` and `::after` content; every text's size and contrast against what is behind it, and every
 * margin, which is never negative; the exact values of the visible form's own elements (`FORMS`); that a
 * box that scrolls does, and that no text stands above or below a block that holds it, unless that one or one
 * within it clips it (a box's height with no scrolling prints its value over what follows): `laid`; and every
 * rule of the stylesheets the page has loaded, each of whose declarations is one the app makes today, by its
 * selector and value (`ANYWHERE`, `SCOPED`, `FORCED`), whether or not this document has an element of the
 * rule's class, every one of `SCOPED` and `FORCED` there, no other kind of rule and no `style` attribute:
 * `declared`. An element the view does not have is
 * held by the rules alone. */
export async function seenLayers(shown: Locator, entry: Entry): Promise<{ readonly laid: readonly string[]; readonly declared: readonly string[] }> {
  return shown.evaluate(
    (root, allowed) => {
      const found: string[] = [];
      const strip = (text: string): string => text.replace(/\s+/gu, "");
      const untyped = (of: HTMLElement): string => {
        const copy = of.cloneNode(true) as HTMLElement;
        copy.querySelectorAll("textarea").forEach((field) => {
          field.textContent = "";
        });
        return copy.textContent;
      };
      if (!(root instanceof HTMLElement) || strip(root.innerText) !== strip(untyped(root))) {
        found.push("the rendered text is not the DOM's text");
      }
      for (const element of [root, ...root.querySelectorAll("*")]) {
        for (const pseudo of ["::before", "::after"]) {
          const content = getComputedStyle(element, pseudo).content;
          if (content !== "none" && content !== "normal") {
            found.push(`${element.tagName}${pseudo}: ${content}`);
          }
        }
      }
      const parsed = (colour: string): readonly number[] => (/^rgba?\(([^)]*)\)$/u.exec(colour)?.[1] ?? "").split(/[\s,/]+/u).map(Number);
      const behind = (element: Element): string => {
        for (let at: Element | null = element; at !== null; at = at.parentElement) {
          const colour = getComputedStyle(at).backgroundColor;
          if (parsed(colour)[3] !== 0) {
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
      const called = (element: Element): string => `${element.tagName}.${element.className}`;
      for (const element of [root, ...root.querySelectorAll("*")]) {
        const style = getComputedStyle(element);
        const text = [...element.childNodes].some((node) => node.nodeType === Node.TEXT_NODE && strip(node.nodeValue ?? "") !== "");
        // A control's colours are the browser's (a disabled button's are pale).
        if (text && element.closest("button, input, select, textarea") === null) {
          if ((parsed(style.color)[3] ?? 1) !== 1 || contrast(style.color, behind(element)) < 4.5) {
            found.push(`${called(element)}: ${style.color} on ${behind(element)}`);
          }
          if (Number.parseFloat(style.fontSize) < 10) {
            found.push(`${called(element)}: a text of ${style.fontSize}`);
          }
        }
        if ([style.marginTop, style.marginRight, style.marginBottom, style.marginLeft].some((margin) => Number.parseFloat(margin) < 0)) {
          found.push(`${called(element)}: a margin of ${style.margin}`);
        }
      }
      for (const box of root.querySelectorAll(".scrolls")) {
        const { overflowX, overflowY } = getComputedStyle(box);
        if (overflowX !== "auto" || overflowY !== "auto") {
          found.push(`${called(box)} does not scroll: ${overflowX} ${overflowY}`);
        }
      }
      const texts = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      const range = document.createRange();
      for (let node = texts.nextNode(); node !== null; node = texts.nextNode()) {
        if (strip(node.nodeValue ?? "") === "") {
          continue;
        }
        range.selectNodeContents(node);
        let { top, bottom } = range.getBoundingClientRect();
        for (let at = node.parentElement; at !== null && root.contains(at) && top < bottom; at = at.parentElement) {
          const style = getComputedStyle(at);
          if (style.display === "inline") {
            continue;
          }
          const block = at.getBoundingClientRect();
          if (style.overflowY !== "visible") {
            top = Math.max(top, block.top);
            bottom = Math.min(bottom, block.bottom);
          } else if (top < block.top - allowed.slack || bottom > block.bottom + allowed.slack) {
            found.push(`${called(at)}: a text stands outside it`);
            break;
          }
        }
      }
      for (const [selector, form] of Object.entries(allowed.forms)) {
        for (const element of root.querySelectorAll(selector)) {
          const style = getComputedStyle(element);
          const parent = getComputedStyle(element.parentElement ?? root);
          const size = Number.parseFloat(style.fontSize);
          const is = {
            display: style.display,
            size: Math.round((size / Number.parseFloat(parent.fontSize)) * 1000) / 1000,
            color: style.color === parent.color && form.color === "inherited" ? "inherited" : style.color,
            margin: [style.marginTop, style.marginRight, style.marginBottom, style.marginLeft].map((margin) => Math.round((Number.parseFloat(margin) / size) * 1000) / 1000).join(" "),
            under: style.borderBottomStyle,
          };
          const must = { ...form, margin: [form.margin, 0, form.margin, 0].join(" ") };
          if (JSON.stringify(is) !== JSON.stringify(must)) {
            found.push(`${selector} is ${JSON.stringify(is)}`);
          }
        }
      }
      const declared: string[] = [];
      const own = <Value,>(table: Readonly<Record<string, Value>>, name: string): Value | undefined => (Object.hasOwn(table, name) ? table[name] : undefined);
      const kept = { scoped: new Set<string>(), forced: new Set<string>() };
      const read = (rules: CSSRuleList, inside: boolean): void => {
        const which = inside ? "forced" : "scoped";
        for (const rule of rules) {
          if (rule instanceof CSSMediaRule && !inside && rule.conditionText === allowed.medium) {
            read(rule.cssRules, true);
            continue;
          }
          if (!(rule instanceof CSSStyleRule) || rule.cssRules.length > 0) {
            declared.push(`a rule that is none of the sheets': ${rule.cssText.slice(0, 80)}`);
          }
          if (!(rule instanceof CSSStyleRule)) {
            continue;
          }
          const selectors = rule.selectorText.split(/,\s*(?![^(]*\))/u);
          for (const name of rule.style) {
            const value = rule.style.getPropertyValue(name).trim();
            const may = (selector: string): boolean => {
              const own_ = own(allowed[which], selector);
              return own_ === undefined ? !inside && own(allowed.anywhere, name)?.includes(value) === true : own(own_, name) === value;
            };
            if (rule.style.getPropertyPriority(name) !== "" || !selectors.every(may)) {
              declared.push(`${rule.selectorText} declares ${name}: ${value}`);
            } else {
              selectors.forEach((selector) => kept[which].add(`${selector} ${name}`));
            }
          }
        }
      };
      for (const sheet of [...document.styleSheets, ...document.adoptedStyleSheets]) {
        read(sheet.cssRules, false);
      }
      for (const which of ["scoped", "forced"] as const) {
        for (const [selector, all] of Object.entries(allowed[which])) {
          for (const name of Object.keys(all)) {
            if (!kept[which].has(`${selector} ${name}`)) {
              declared.push(`${which}: ${selector} does not declare ${name}`);
            }
          }
        }
      }
      for (const element of [root, ...root.querySelectorAll("[style]")]) {
        if (element.hasAttribute("style")) {
          declared.push(`${called(element)} has a style of its own: ${element.getAttribute("style") ?? ""}`);
        }
      }
      return { laid: [...new Set(found)], declared: [...new Set(declared)] };
    },
    { anywhere: ANYWHERE, scoped: SCOPED[entry], forced: FORCED, medium: MEDIUM, forms: FORMS, slack: 4 },
  );
}

/** Both of them: what `seen` finds wrong. */
export async function seenProblems(shown: Locator, entry: Entry): Promise<string[]> {
  const { laid, declared } = await seenLayers(shown, entry);
  return [...laid, ...declared];
}

/** Take a longhand out of every rule for a selector, within the forced colours' rule or outside it, and give what
 * puts it back. */
export async function taken(page: Page, which: "scoped" | "forced", selector: string, name: string): Promise<{ readonly rules: number; readonly back: () => Promise<void> }> {
  const held = await page.evaluateHandle(
    ([where, of, longhand, medium]) =>
      [...document.styleSheets]
        .flatMap((sheet) => [...sheet.cssRules])
        .flatMap((rule) => (where === "scoped" ? [rule] : rule instanceof CSSMediaRule && rule.conditionText === medium ? [...rule.cssRules] : []))
        .flatMap((rule) => {
          if (!(rule instanceof CSSStyleRule) || !rule.selectorText.split(/,\s*(?![^(]*\))/u).includes(of) || rule.style.getPropertyValue(longhand) === "") {
            return [];
          }
          const { style } = rule;
          const before = style.cssText;
          style.removeProperty(longhand);
          return [{ style, before }];
        }),
    [which, selector, name, MEDIUM] as const,
  );
  return {
    rules: await held.evaluate((all) => all.length),
    back: () =>
      held.evaluate((all) => {
        all.forEach(({ style, before }) => {
          style.cssText = before;
        });
      }),
  };
}

/** Every declaration held both ways, taken out alone: how many, and those that nothing said was gone. */
export async function takenAway(page: Page, shown: Locator, entry: Entry): Promise<{ readonly tried: number; readonly missed: readonly string[] }> {
  const all = ([["scoped", SCOPED[entry]], ["forced", FORCED]] as const).flatMap(([which, table]) => Object.entries(table).flatMap(([selector, own]) => Object.keys(own).map((name) => [which, selector, name] as const)));
  const missed: string[] = [];
  for (const [which, selector, name] of all) {
    const { rules, back } = await taken(page, which, selector, name);
    const { declared } = await seenLayers(shown, entry);
    await back();
    const gone = `${which}: ${selector} does not declare ${name}`;
    if (rules === 0 || !declared.includes(gone)) {
      missed.push(gone);
    }
  }
  return { tried: all.length, missed };
}
