/**
 * What a page shows is what its DOM holds (D435, D462): no stylesheet or attribute of the app's hides a
 * word, shrinks it, moves it away or adds one. `result.spec.ts` holds it for the result screen and
 * `seen.spec.ts` for the operator's, in both builds, with the same check and controls that fail it.
 */
import type { Locator } from "@playwright/test";

/** The sides of a box, for the longhands of a border, a margin or a padding. */
const SIDES = ["top", "right", "bottom", "left"] as const;
const sided = (before: string, after: string, values: readonly string[]): Readonly<Record<string, readonly string[]>> => Object.fromEntries(SIDES.map((side) => [`${before}-${side}${after}`, values]));

/**
 * What the app's stylesheets may declare on any selector, each longhand with its exact values, as the browser
 * writes them: only what can neither cover, clip, move out of sight nor hide a text, whatever it is on (the most
 * each can do is said beside it). Everything else is allowed on the selectors that have it, with the values that
 * they have (`SCOPED`). No property is allowed by a prefix or by its name alone: a border or an outline of
 * 40em covers a page, a filled `border-image` the text of its own box, and an outline takes no room, so that a
 * text under it is still laid out where it was (round 1 of act-b1's code).
 */
const ANYWHERE: Readonly<Record<string, readonly string[]>> = {
  // A line of at most 2 pixels: over the edge of the line above or below, on an element within a line.
  ...sided("border", "-width", ["1px", "2px"]),
  ...sided("border", "-style", ["solid"]),
  ...sided("border", "-color", ["currentcolor", "rgb(118, 118, 118)", "rgb(204, 204, 204)", "rgb(221, 221, 221)", "rgb(26, 86, 176)"]),
  // What the shorthand `border` sets: no image.
  "border-image-source": ["none"],
  "border-image-slice": ["100%"],
  "border-image-width": ["1"],
  "border-image-outset": ["0"],
  "border-image-repeat": ["stretch"],
  // Room, never less than none: a text 2em further on.
  ...sided("margin", "", ["0px", "0.25em", "0.5em", "0.75em", "1em", "1.5em", "2em"]),
  // Room at the sides. Above and below, on an element within a line, a padding would lay its background over
  // the lines beside it: `SCOPED`.
  "padding-top": ["0px"],
  "padding-bottom": ["0px"],
  "padding-left": ["0px", "0.15em", "0.5em", "0.75em", "1em"],
  "padding-right": ["0px", "0.15em", "0.5em", "1em"],
  // Dark, on each background there is: a contrast of 5.8 at the least.
  color: ["rgb(85, 85, 85)", "rgb(138, 75, 0)", "rgb(89, 89, 89)"],
  // How the letters look (the build writes `bold` as its number).
  "font-style": ["italic"],
  "font-weight": ["bold", "700"],
};

/** The mark of a text from data: its tabs, spaces and line feeds kept, wrapped anywhere, on a background and
 * under a line that every line of it has. */
const MARK: Readonly<Record<string, string>> = {
  "white-space-collapse": "preserve",
  "text-wrap-mode": "wrap",
  "overflow-wrap": "anywhere",
  "background-color": "rgb(230, 238, 251)",
  "box-decoration-break": "clone",
  "-webkit-box-decoration-break": "clone",
};

/** What a selector alone may declare besides, each with its exact value; a rule of many selectors is held for
 * each of them. A rule that declares anything else fails `seen`, and a new one is added here with its reason. */
const SCOPED: Readonly<Record<string, Readonly<Record<string, string>>>> = {
  ".data": MARK,
  // So many lines of a long text, in a block, with the mark on each (D464).
  ".lines": { display: "block" },
  ".lines > span": MARK,
  ".token": { "border-bottom-style": "dashed" },
  // The escape's isolate, left to right, a little smaller, in its own dotted box.
  ".escape": {
    "unicode-bidi": "isolate",
    direction: "ltr",
    "font-size": "0.85em",
    ...Object.fromEntries(SIDES.map((side) => [`border-${side}-style`, "dotted"])),
    ...Object.fromEntries(["top-left", "top-right", "bottom-right", "bottom-left"].map((corner) => [`border-${corner}-radius`, "3px"])),
  },
  // The block of a text that holds line feeds (D462), and the operator's JSON value.
  ".block": { display: "block", "background-color": "rgb(246, 246, 246)", "overflow-wrap": "anywhere", "padding-top": "0.25em", "padding-bottom": "0.25em" },
  ".json": { display: "inline" },
  // The box of a long whole value (D464): it scrolls in both directions with no text of it clipped away (`auto`,
  // never `hidden`), and is outlined while it has the keyboard's focus. `reject.spec.ts` holds that its end can
  // be brought into sight.
  ".scrolls": { "max-height": "20em", "overflow-x": "auto", "overflow-y": "auto", "padding-top": "0.5em", "padding-bottom": "0.5em" },
  ".scrolls:focus-visible": { "outline-color": "rgb(26, 86, 176)", "outline-style": "solid", "outline-width": "3px", "outline-offset": "1px" },
  ".scrolls .json-list": { "min-width": "12em" },
  ".scrolls .json-map": { "min-width": "12em" },
  // A fieldset is as wide as its longest word unless it is told that it need not be.
  ".asking": { "min-width": "0px" },
  ".fate": { "min-width": "0px" },
};

/** The one rule of the sheets that is no style rule: a border where the reader's own colours take data's
 * background away. Any other (a font, a layer, another medium, a rule within a style rule) fails `seen`. */
const MEDIUM = "(forced-colors: active)";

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
  ".data:not(.token)": { display: "inline", size: 1, color: "inherited", margin: 0, under: "solid" },
  ".token": { display: "inline", size: 1, color: "inherited", margin: 0, under: "dashed" },
  ".cut": { display: "inline", size: 1, color: "rgb(89, 89, 89)", margin: 0, under: "none" },
  ".escape": { display: "inline", size: 0.85, color: "inherited", margin: 0, under: "dotted" },
  ".block": { display: "block", size: 1, color: "inherited", margin: 0.25, under: "solid" },
};

/** What a stylesheet or an attribute would hide or add, on a view as the browser lays it out:
 * its rendered text (`innerText`) against its DOM's (`textContent`), whitespace aside; every element's
 * `::before` and `::after` content; every text's size and contrast against what is behind it, and every
 * margin, which is never negative; the exact values of the visible form's own elements (`FORMS`): `laid`; and
 * every rule of the stylesheets the page has loaded, each of whose declarations is one the app makes today, by
 * its selector and value (`ANYWHERE`, `SCOPED`), whether or not this document has an element of the rule's
 * class, with no other kind of rule and no `style` attribute: `declared`. An element the view does not have is
 * held by the rules alone. */
export async function seenLayers(shown: Locator): Promise<{ readonly laid: readonly string[]; readonly declared: readonly string[] }> {
  return shown.evaluate(
    (root, allowed) => {
      const found: string[] = [];
      const strip = (text: string): string => text.replace(/\s+/gu, "");
      if (!(root instanceof HTMLElement) || strip(root.innerText) !== strip(root.textContent)) {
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
      const read = (rules: CSSRuleList, inside: boolean): void => {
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
          const selectors = rule.selectorText.split(",").map((selector) => selector.trim());
          for (const name of rule.style) {
            const value = rule.style.getPropertyValue(name).trim();
            const anywhere = own(allowed.anywhere, name)?.includes(value) === true;
            if (rule.style.getPropertyPriority(name) !== "" || !(anywhere || selectors.every((selector) => own(own(allowed.scoped, selector) ?? {}, name) === value))) {
              declared.push(`${rule.selectorText} declares ${name}: ${value}`);
            }
          }
        }
      };
      for (const sheet of [...document.styleSheets, ...document.adoptedStyleSheets]) {
        read(sheet.cssRules, false);
      }
      for (const element of [root, ...root.querySelectorAll("[style]")]) {
        if (element.hasAttribute("style")) {
          declared.push(`${called(element)} has a style of its own: ${element.getAttribute("style") ?? ""}`);
        }
      }
      return { laid: [...new Set(found)], declared: [...new Set(declared)] };
    },
    { anywhere: ANYWHERE, scoped: SCOPED, medium: MEDIUM, forms: FORMS },
  );
}

/** Both of them: what `seen` finds wrong. */
export async function seenProblems(shown: Locator): Promise<string[]> {
  const { laid, declared } = await seenLayers(shown);
  return [...laid, ...declared];
}
