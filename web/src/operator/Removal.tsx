/**
 * The removal of a whole relationship, coverage, endpoint or derived column from a session's draft (D487; D427's R87g).
 *
 * - `Removable`, on the descriptor: the button, at the place that shows all that goes (`Edits.tsx`, which has the one
 *   confirmation); or, where the server says that others name it (`named_by`), which those are, each with the way to it, and
 *   no button. Nothing falls with it: each of them is changed or removed first, by itself. Where the server says nothing of
 *   what names it, no edit removes it, and nothing is offered.
 * - `Removed`, at that place once a removal was sent from it: the descriptor may be gone, so the way goes on to what the
 *   draft changes, and not back.
 *
 * It asks for nothing and sends nothing.
 */
import type { ReactElement } from "react";

import type { ServerNumber } from "../api";
import { type NamedDescriptor, type ShownDescriptor, wordOf } from "../api/reads";
import { Lined } from "../layout/Block";
import { keyOf } from "../layout/key";
import { KINDS } from "./Proposals";
import { Way } from "./Ways";

/** The fixed words. */
export const WORDS = {
  remove: "Remove this",
  derived: "derived column",
  named: "It cannot be removed yet. These name it, and have to change first:",
  more: "There are more than these.",
  key: "A table named here has the column in its key. Another key is given to it at the command line.",
  sent: "A removal was sent from this reading, or something else was sent to this dataset since. The notice at the top of these screens says what became of it. Once a removal is made, the draft does not hold the descriptor any more.",
  changes: "Read what the draft changes",
} as const;

/** The button, or what names the descriptor. */
export function Removable({ shown, onRemove, onOpen }: { readonly shown: ShownDescriptor; readonly onRemove: () => void; readonly onOpen: (named: NamedDescriptor) => void }): ReactElement | null {
  const { named_by: named } = shown;
  const kind = wordOf(shown.kind, "DraftDescriptorShown.kind");
  if (named === undefined || kind === null) {
    return null;
  }
  const { descriptors, more } = named;
  if (descriptors.length === 0) {
    return (
      <p>
        <button type="button" onClick={onRemove}>
          {WORDS.remove} {kind === "column" ? WORDS.derived : KINDS[kind]}…
        </button>
      </p>
    );
  }
  return (
    <section aria-label="what names it">
      <p>{WORDS.named}</p>
      {descriptors.map((one, index) => (
        <p key={keyOf(index)}>
          <button
            type="button"
            onClick={() => {
              onOpen(one);
            }}
          >
            <Lined value={one.descriptor} whole />
          </button>{" "}
          <Lined value={one.label} />
        </p>
      ))}
      {more ? <p>{WORDS.more}</p> : null}
      {descriptors.some((one) => wordOf(one.kind, "DraftDescriptor.kind") === "table") ? <p>{WORDS.key}</p> : null}
    </section>
  );
}

/** What to do once a removal was sent. */
export function Removed({ session, onChanges }: { readonly session: ServerNumber; readonly onChanges: () => void }): ReactElement {
  return (
    <>
      <p className="state">{WORDS.sent}</p>
      <p>
        <button type="button" onClick={onChanges}>
          {WORDS.changes}
        </button>
      </p>
      <Way to="put" session={session} />
    </>
  );
}
