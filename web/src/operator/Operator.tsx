/** The operator entry's screen (D412, D423, D462, D464): what became of the writes sent before a lock, the
 * token's shell and, while it is unlocked, the screens it mounts; the client the shell drives is
 * `src/api/operator.ts`'s, which no screen is given.
 *
 * A press that sends a write moves the page under the pointer, and the second click of a double would press whatever is
 * there then: it reaches no element of this page (D479), and it moves the focus to no button and no link, or the next key would
 * press that one. In a field and in a text a double click selects, as ever. The browser counts the clicks (`detail`); a press
 * of the keyboard and one of an assistive tool's count none, or one. */
import type { MouseEvent } from "react";

import { Curation } from "./Curation";
import { LockedFates } from "./LockedFate";
import { Shell } from "./Shell";

/** Drops a click that the browser counts as the second of a double, or a later one. */
function once(event: MouseEvent): void {
  if (event.detail > 1) {
    event.preventDefault();
    event.stopPropagation();
  }
}

/** Keeps the second press of a double, or a later one, from giving a button or a link the focus. */
function still(event: MouseEvent): void {
  if (event.detail > 1 && event.target instanceof Element && event.target.closest("button, a") !== null) {
    event.preventDefault();
  }
}

export function Operator() {
  return (
    <main onClickCapture={once} onMouseDownCapture={still}>
      <h1>aibi operator</h1>
      <LockedFates />
      <Shell>
        <Curation />
      </Shell>
      <p>
        <a href="/" rel="noopener noreferrer">
          The catalogue
        </a>
      </p>
    </main>
  );
}
