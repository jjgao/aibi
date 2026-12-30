/**
 * The visible form of a text (D312, D428): the server's page's (`aibi.core.api.markup`,
 * `aibi.core.schema.visible`), computed here over the same classes, which the server exports
 * (`schemas/visible-form.json`, generated into `visible-ranges.ts`). `text.tsx`'s `showText`, the one
 * door from a server text to the DOM, renders what `visibleForm` gives; nothing else of the app
 * calls it (an internal of `src/api/`, `text.tsx`'s alone).
 *
 * **The rule.** A text is cut at `CUT` code points first (by code point, as `Array.from` counts
 * them: a surrogate pair is never split, a lone surrogate is one), unless the position is not cut
 * (`cut` is `null`: pointers, statistic references, data tokens and the server's own words, as the
 * server's page); then a carriage return immediately before a line feed is dropped, unless `exact` (what a
 * write's confirmation shows, D464 and below); then each code
 * point is *unsafe* when it is not one of `KEPT` (tab, line feed, ZWNJ, ZWJ) and either the
 * server's list holds it (`ranges`) or the running engine's `\p{Cc}\p{Cf}\p{Cs}` does (`engine`), a
 * second arm so that a browser whose Unicode is newer than the server's escapes more, never less;
 * each unsafe code point is written `\xNN`, `\uNNNN` or `\UNNNNNNNN` (lower-case hex), and each
 * maximal run of them is one escaped run (one span when rendered), so that an escape is told from
 * the same characters written in the data and a text of invisible characters grows the page a few
 * times at most.
 *
 * **The exact form** (D464, D467) is what the confirmation of a write shows. D312 leaves raw what a page may
 * draw as nothing, or as another character; a person who confirms is told of those too. So every code point is
 * escaped there but U+0020, a tab and a line feed that is not the text's last when it is of D312's classes, a
 * joiner, a separator of any kind, one that Unicode calls ignorable by default (`RAW_BY_D312`), unassigned or
 * private (the engine's `\p{Cn}\p{Co}`), or one of `BLANKS`; a carriage return is dropped nowhere. A line feed
 * that ends the text is escaped because it ends no line that is seen. What this cannot tell apart, D467 lists.
 *
 * `ranges` and `engine` are parameters so that a test tells the two arms apart (a reduced list
 * proves the engine arm; a stub expression the list's).
 */
import { CUT, KEPT, RAW_BY_D312, UNSAFE } from "./visible-ranges";

/** A run of the visible form: shown as it is, or an escaped run (its escapes' text). */
export interface Run {
  readonly escaped: boolean;
  readonly text: string;
}

/** The visible form of a text: its runs, and whether it was cut. */
export interface Visible {
  readonly runs: readonly Run[];
  readonly truncated: boolean;
}

/** The engine's arm: one code point of the control, format or surrogate category (frozen: a
 * non-global expression's `test` writes no `lastIndex`). */
export const ENGINE: RegExp = Object.freeze(/^[\p{Cc}\p{Cf}\p{Cs}]$/u);

const KEPT_POINTS: ReadonlySet<number> = new Set(KEPT);

/** Whether the inclusive, ascending ranges hold a code point (a binary search). */
function listed(point: number, ranges: readonly (readonly [number, number])[]): boolean {
  let low = 0;
  let high = ranges.length - 1;
  while (low <= high) {
    const middle = (low + high) >>> 1;
    const range = ranges[middle];
    if (range === undefined) {
      return false;
    }
    if (point < range[0]) {
      high = middle - 1;
    } else if (point > range[1]) {
      low = middle + 1;
    } else {
      return true;
    }
  }
  return false;
}

/** The engine's arm of the exact form alone: a code point that is not assigned, or is of private use. */
const EXACT_ENGINE: RegExp = Object.freeze(/^[\p{Cn}\p{Co}]$/u);

/** What Unicode assigns, does not call ignorable, and a font draws as a blank or as nothing: the Brahmi number
 * joiner, the two Egyptian blanks, the Khitan filler, the null notehead; and the object replacement character,
 * which stands for something that is not there. */
const BLANKS: readonly number[] = Object.freeze([0x1107f, 0x13441, 0x13442, 0x16fe4, 0x1d159, 0xfffc]);

/** Whether D312's form escapes a code point. */
function unsafe(point: string, code: number, ranges: readonly (readonly [number, number])[], engine: RegExp): boolean {
  return !KEPT_POINTS.has(code) && (listed(code, ranges) || engine.test(point));
}

/** Whether the exact form escapes a code point that D312's leaves raw; `last`, the text's last one. */
function alsoExactly(point: string, code: number, last: boolean): boolean {
  if (code === 0xa) {
    return last;
  }
  if (code === 0x9 || (code >= 0x20 && code < 0x7f)) {
    return false;
  }
  return (
    KEPT_POINTS.has(code) ||
    code === RAW_BY_D312.braille_blank ||
    BLANKS.includes(code) ||
    listed(code, RAW_BY_D312.default_ignorable_assigned) ||
    listed(code, RAW_BY_D312.default_ignorable_unassigned) ||
    listed(code, RAW_BY_D312.space_separators) ||
    EXACT_ENGINE.test(point)
  );
}

/** Whether the exact form of a text escapes any of it. */
export function escapesExactly(text: string): boolean {
  let at = 0;
  for (const point of text) {
    at += point.length;
    const code = point.codePointAt(0) ?? 0;
    if (unsafe(point, code, UNSAFE, ENGINE) || alsoExactly(point, code, at === text.length)) {
      return true;
    }
  }
  return false;
}

/** A code point's escape: `\xNN` below U+0100, `\uNNNN` below U+10000, `\UNNNNNNNN` above. */
function escapeOf(point: number): string {
  const hex = point.toString(16);
  if (point < 0x100) {
    return `\\x${hex.padStart(2, "0")}`;
  }
  return point < 0x10000 ? `\\u${hex.padStart(4, "0")}` : `\\U${hex.padStart(8, "0")}`;
}

/** Whether a text holds, as plain characters, what the exact form writes for a code point that it escapes (D483). */
export function spellsEscape(text: string): boolean {
  return (text.match(/\\(?:x[0-9a-f]{2}|u[0-9a-f]{4}|U[0-9a-f]{8})/gu) ?? []).some((spelled) => {
    const code = Number.parseInt(spelled.slice(2), 16);
    return code <= 0x10ffff && escapeOf(code) === spelled && escapesExactly(String.fromCodePoint(code));
  });
}

/** The visible form of `text` (the module's rule), cut at `cut` code points unless it is `null`; `exact`, its
 * exact form. */
export function visibleForm(text: string, ranges: readonly (readonly [number, number])[] = UNSAFE, engine: RegExp = ENGINE, cut: number | null = CUT, exact = false): Visible {
  const points: string[] = [];
  let truncated = false;
  for (const point of text) {
    if (cut !== null && points.length === cut) {
      truncated = true;
      break;
    }
    points.push(point);
  }
  const runs: Run[] = [];
  let parts: string[] = [];
  let escaped = false;
  const close = (): void => {
    if (parts.length > 0) {
      runs.push(Object.freeze({ escaped, text: parts.join("") }));
    }
    parts = [];
  };
  points.forEach((point, index) => {
    if (!exact && point === "\r" && points[index + 1] === "\n") {
      return;
    }
    const code = point.codePointAt(0) ?? 0;
    const found = unsafe(point, code, ranges, engine) || (exact && alsoExactly(point, code, index === points.length - 1));
    if (found !== escaped) {
      close();
      escaped = found;
    }
    parts.push(found ? escapeOf(code) : point);
  });
  close();
  return Object.freeze({ runs: Object.freeze(runs), truncated });
}
