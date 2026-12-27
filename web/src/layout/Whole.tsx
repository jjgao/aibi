/**
 * A text or a JSON value shown whole (D464): what a write would assert, replace or remove, before the
 * person confirms it. The one exception to R01's cut, R98's bounds and D312's: nothing of it is cut or
 * dropped (the form `exact`, which escapes what may not be drawn too, D467; a line says so where it has) and nothing is said to be left out,
 * because `wholeText` and `wholeJson` (`src/api/text.tsx`) give no `Whole` of a value over their bounds,
 * and such a write is not offered.
 *
 * It is shown in the same marks as everywhere else (`Lined`, `Passage` and `Json`'s tree: isolated, escaped, marked
 * as data, a text that holds a line feed in a block of its own; `apart`, a text always in one, as a free
 * text stands). A `long` one, which the form beside others would have cut or which has more than 40 line feeds,
 * stands in a box that scrolls
 * within itself, so that the buttons after it can be reached: its size is said before it, and the box has a
 * name and is a stop of the tab key's, so that the keyboard alone scrolls it. It is a reviewed module of
 * the lint's for that one `tabIndex` (`SCROLL_MODULE`, `scripts/lint/display.mjs`).
 */
import type { ReactElement } from "react";

import { shownWhole, type Whole as Held, WholeSize } from "../api";
import { Lined, Passage } from "./Block";
import { Tree } from "./Json";

/** The words around a box that scrolls: fixed. */
export const WORDS = { long: "Long:", all: "All of it is in this box, which scrolls." } as const;

/** The line above a value with a character that is shown as an escape (D467): fixed. */
export const ESCAPED = {
  text: "This text has characters that may not be drawn, or may look like others. They are shown as escapes here.",
  json: "This value has characters that may not be drawn, or may look like others. They are shown as escapes here.",
} as const;

/** The names of a box, by what stands in it: fixed. */
export const BOXES = {
  value: "the whole value, in a box that scrolls",
  evidence: "the whole evidence, in a box that scrolls",
  text: "the whole text, in a box that scrolls",
} as const;

/** A whole value, shown. */
export function Whole({ value, box, apart = false }: { readonly value: Held; readonly box: keyof typeof BOXES; readonly apart?: boolean }): ReactElement {
  const shown = shownWhole(value);
  const all =
    shown.kind === "json" ? (
      <Tree shown={shown.tree} exact />
    ) : apart && !shown.long ? (
      <Passage value={shown.text} exact />
    ) : (
      <Lined value={shown.text} exact />
    );
  const note = shown.escaped ? <p className="note">{ESCAPED[shown.kind]}</p> : null;
  return shown.long ? (
    <div className="whole">
      {note}
      <p className="size">
        {WORDS.long} <WholeSize whole={value} />. {WORDS.all}
      </p>
      <div className="scrolls" role="group" aria-label={BOXES[box]} tabIndex={0}>
        {all}
      </div>
    </div>
  ) : (
    <>
      {note}
      {all}
    </>
  );
}
