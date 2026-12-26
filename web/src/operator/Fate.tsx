/**
 * What became of the writes sent since the unlock (D464; D427's R89): each that a person has not dismissed,
 * above the places, so that no navigation and no new reading loses one. The seam keeps them (`fates`,
 * `src/api/writes.ts`), and this module, with `LockedFate.tsx`, is the only one that reads them (a lint row).
 * It stands inside the shell's unlocked branch: at a lock it is unmounted with the dataset's id and the
 * number it showed (R97), and `LockedFate.tsx` says what is left to say.
 *
 * **What is said** is what is known of the write, never of the page: a rejection of which nothing is known
 * is never said to be made, refused or not sent (R89). A refusal's own words are shown as every refusal's.
 * A fate's heading takes the focus as the write goes out, and its one line (`role="status"`, the same node
 * throughout) says each change after it.
 */
import { type ReactElement, useState, useSyncExternalStore } from "react";

import { type DatasetId, idOf, kindOf, Num, type ServerText } from "../api";
import { type Fate, type FateState, fates } from "../api/writes";
import { Lined } from "../layout/Block";
import { keyOf } from "../layout/key";
import { Refusals } from "../layout/Refusal";
import { Heading, Line } from "./Focus";
import type { Queued } from "./Queue";

/** What is said of a rejection, by what became of it: fixed. */
export const TOLD = {
  out: "The rejection is being sent. Nothing is known of it yet.",
  slow: "No answer has come in 45 seconds, and nothing is known of this rejection yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the rejection then, and the queue has to be read again after unlocking.",
  done: "The proposal was rejected. A queue read before this can still list it.",
  refused: "The server refused this rejection, so it was not made. To try again, read the queue again and reject the proposal from there.",
  gone: "The server refused this rejection: the proposal is not one it holds open. It is no longer open; an earlier rejection of yours may be why.",
  "not-made":
    "The rejection was not made: the server refused the CSRF token this page sent with it, and the page got no other. To try again, read the queue again and reject the proposal from there.",
  unknown: "Nothing is known of this rejection. Read the queue again; if the proposal is still listed, a late answer can still follow.",
} as const satisfies Readonly<Record<FateState["kind"] | "slow" | "gone", string>>;

/** The other fixed words. */
export const WORDS = {
  title: "Rejection of proposal",
  of: "of the dataset",
  again: "Read the queue again",
  dismiss: "Dismiss this notice",
  dismissed: "The notice was dismissed.",
  behind: "This queue was read before the last rejection sent from this page had its answer: it can list a proposal that is no longer open.",
} as const;

/** What is said of a fate. */
function toldOf(state: FateState): (typeof TOLD)[keyof typeof TOLD] {
  if (state.kind === "out") {
    return state.slow ? TOLD.slow : TOLD.out;
  }
  if (state.kind === "refused" && state.refusals.some((refusal) => kindOf(refusal.code, "RefusalCode") === "UNKNOWN_PROPOSAL")) {
    return TOLD.gone;
  }
  return TOLD[state.kind];
}

/** One write, and what became of it. */
function Told({
  fate,
  onQueue,
  onDismiss,
}: {
  readonly fate: Fate;
  readonly onQueue: (dataset: DatasetId, name: ServerText) => void;
  readonly onDismiss: () => void;
}): ReactElement {
  const { state, dataset } = fate;
  const id = idOf(dataset);
  return (
    <div className="fate" role="group" aria-label="a rejection sent from this page">
      <Heading level={2} taken>
        {WORDS.title} <Num value={fate.proposal} /> {WORDS.of} <Lined value={dataset} whole />
      </Heading>
      <p role="status">{toldOf(state)}</p>
      {state.kind === "refused" ? <Refusals refused={state} /> : null}
      {state.kind === "out" ? null : (
        <p>
          {id === null ? null : (
            <>
              <button
                type="button"
                onClick={() => {
                  onQueue(id, dataset);
                }}
              >
                {WORDS.again}
              </button>{" "}
            </>
          )}
          <button type="button" onClick={onDismiss}>
            {WORDS.dismiss}
          </button>
        </p>
      )}
    </div>
  );
}

/** The writes sent since the unlock. `onQueue` goes to a dataset's queue, read anew. */
export function Fates({ onQueue }: { readonly onQueue: (dataset: DatasetId, name: ServerText) => void }): ReactElement {
  const live = useSyncExternalStore(fates.subscribe, fates.live);
  // What stood after a dismissal: while it stands, the line that takes the focus of the button that went.
  const [left, setLeft] = useState<readonly Fate[] | null>(null);
  return (
    <>
      {live.map((fate) => (
        <Told
          key={keyOf(fate.id)}
          fate={fate}
          onQueue={onQueue}
          onDismiss={() => {
            fates.dismiss(fate.id);
            setLeft(fates.live());
          }}
        />
      ))}
      {left === live ? <Line key={keyOf(live.length)}>{WORDS.dismissed}</Line> : null}
    </>
  );
}

/** Says of a queue that it was read before a write to its dataset had its end; nothing where it was not. */
export function Behind({ queue }: { readonly queue: Queued }): ReactElement | null {
  const behind = useSyncExternalStore(fates.subscribe, () => fates.behind(queue));
  return behind ? <p className="behind">{WORDS.behind}</p> : null;
}
