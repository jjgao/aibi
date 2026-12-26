/**
 * What a page shows is what its DOM holds (D435, D462): no stylesheet or attribute of the app's hides a
 * word, shrinks it, moves it away or adds one. `result.spec.ts` holds it for the result screen and
 * `seen.spec.ts` for the operator's, in both builds, with the same check and controls that fail it.
 */
import type { Locator } from "@playwright/test";

/** The properties the app's stylesheets declare today, as the browser expands them (pinned: a rule
 * that declares another fails `seen`, and a new one is added here with its reason): boxes and
 * spacing (`border-*`, `margin-*`, `padding-*`) and type (`font-*`, `color`). The rest are pinned with their
 * values, since another could hide a text: `white-space: pre-wrap`, by its longhands (a text from data keeps
 * its tabs, spaces and line feeds, and wraps); the escape's isolate, left to right (`unicode-bidi: isolate`,
 * `direction: ltr`); data's mark on every line, its background and its breaking anywhere, and the
 * block of a text that holds line feeds, its own background and `display: block` (D462); and the operator's
 * JSON value, `display: inline`. The box of a long whole value scrolls, in both directions and with no text of
 * it clipped away (`auto`, never `hidden`), is no higher than 20em, and is outlined while it has the keyboard's
 * focus (D464); `reject.spec.ts` holds that its end can be brought into sight. */
const ALLOWED_PREFIXES = ["border-", "margin-", "padding-", "font-", "outline-"];
const ALLOWED = ["color"];
const PINNED: Readonly<Record<string, readonly string[]>> = {
  "white-space-collapse": ["preserve"],
  "text-wrap-mode": ["wrap"],
  "unicode-bidi": ["isolate"],
  direction: ["ltr"],
  "overflow-wrap": ["anywhere"],
  "box-decoration-break": ["clone"],
  "-webkit-box-decoration-break": ["clone"],
  "background-color": ["rgb(230, 238, 251)", "rgb(246, 246, 246)"],
  display: ["block", "inline"],
  "overflow-x": ["auto"],
  "overflow-y": ["auto"],
  "max-height": ["20em"],
  "min-width": ["12em"],
};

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
 * margin, which is never negative; the exact values of the visible form's own elements (`FORMS`); and every rule of the stylesheets the page has loaded, each of
 * whose properties is one the app declares today (`ALLOWED`, `PINNED`), whether or not this document
 * has an element of the rule's class. An element the view does not have is held by the rules alone: a
 * value of an allowed property (a colour, a size) is not seen there. */
export async function seenProblems(shown: Locator): Promise<string[]> {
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
      // Each rule, then the rules nested in it (a style rule is itself a grouping rule in the CSSOM).
      const rulesOf = (rules: CSSRuleList): CSSRule[] => [...rules].flatMap((rule) => [rule, ...(rule instanceof CSSGroupingRule ? rulesOf(rule.cssRules) : [])]);
      for (const sheet of document.styleSheets) {
        for (const rule of rulesOf(sheet.cssRules)) {
          if (!(rule instanceof CSSStyleRule)) {
            continue;
          }
          for (const name of rule.style) {
            const value = rule.style.getPropertyValue(name).trim();
            const pinned = allowed.pinned[name];
            const ok = pinned === undefined ? allowed.exact.includes(name) || allowed.prefixes.some((prefix) => name.startsWith(prefix)) : pinned.includes(value);
            if (!ok) {
              found.push(`${rule.selectorText} declares ${name}: ${value}`);
            }
          }
        }
      }
      return [...new Set(found)];
    },
    { prefixes: ALLOWED_PREFIXES, exact: ALLOWED, pinned: PINNED, forms: FORMS },
  );
}

