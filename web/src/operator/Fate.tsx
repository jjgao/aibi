/**
 * What became of the writes sent since the unlock (D464; D427's R89): each that a person has not dismissed,
 * above the places, so that no navigation and no new reading loses one. The seam keeps them (`fates`,
 * `src/api/writes.ts`), and this module, with `LockedFate.tsx`, is the only one that reads them (a lint row).
 * It stands inside the shell's unlocked branch: at a lock it is unmounted with the dataset's id and the
 * number it showed (R97), and `LockedFate.tsx` says what is left to say. The screens ask it, through the same
 * subscription, whether an answer is behind a write (`Behind`, `useBehind`) and whether this page holds the
 * session one shows (`useHeld`, D465).
 *
 * **What is said** is what is known of the write, never of the page: a write of which nothing is known
 * is never said to be made, refused or not sent (R89). A refusal's own words are shown as every refusal's.
 * A fate is a group named by its heading, which is its legend. The heading takes the focus as the write
 * goes out, and its one line (`role="status"`, the same node throughout) says each change after it.
 */
import { type ReactElement, useState, useSyncExternalStore } from "react";

import { type DatasetId, idOf, Num, type ServerText } from "../api";
import { type Fate, type FateState, fates } from "../api/writes";
import { Lined } from "../layout/Block";
import { keyOf } from "../layout/key";
import { Refusals } from "../layout/Refusal";
import { Heading, Line } from "./Focus";

/** An answer of a read that can be behind a write, and what shows a session: as the seam takes them. */
type Answer = Parameters<typeof fates.behind>[0];
type Showing = Parameters<typeof fates.held>[0];

/** What is said of a write, by what it is and what became of it: fixed. */
export const TOLD = {
  reject: {
    out: "The rejection is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this rejection yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the rejection then, and the queue has to be read again after unlocking.",
    done: "The proposal was rejected. A queue read before this can still list it.",
    refused: "The server refused this rejection, so it was not made. To try again, read the queue again and reject the proposal from there.",
    gone: "The server refused this rejection: the proposal was no longer open. An earlier rejection of yours may be why.",
    "not-made":
      "The rejection was not made: the server refused the CSRF token this page sent with it, and the page got no other. To try again, read the queue again and reject the proposal from there.",
    unknown: "Nothing is known of this rejection. Read the queue again; if the proposal is still listed, a late answer can still follow.",
  },
  take_over: {
    out: "The take-over is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this take-over yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the take-over then, and the session has to be taken over again after unlocking.",
    done: "This page took over the session. Read the dataset again to go on with it.",
    refused: "The server refused this take-over, so it was not made. To try again, read the dataset again and take the session over from there.",
    gone: "The server refused this take-over, so it was not made: the session or its draft is no longer the one this page showed, or no session is open. Read the dataset again.",
    "not-made":
      "The take-over was not made: the server refused the CSRF token this page sent with it, and the page got no other. To try again, read the dataset again and take the session over from there.",
    unknown: "Nothing is known of this. Read the dataset again, and take the session over again before you go on.",
  },
  discard: {
    out: "The discard is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this discard yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the discard then, and the dataset has to be read again after unlocking.",
    done: "The session was ended and its draft discarded. The proposals accepted in it stay open.",
    refused: "The server refused this discard, so nothing was discarded. To try again, read the dataset again and what the draft changes, and discard it from there.",
    gone: "The server refused this discard, so nothing was discarded: the session is no longer this page's, what its draft changes is no longer what this page showed, or no session is open. This page no longer holds the session. Read the dataset again.",
    "not-made":
      "The discard was not made: the server refused the CSRF token this page sent with it, and the page got no other. To try again, read the dataset again and what the draft changes, and discard it from there.",
    unknown: "Nothing is known of this. Read the dataset again. If the session is still open, the request can still arrive and end it; to go on with it, take it over.",
  },
} as const satisfies Readonly<Record<Fate["operation"], Readonly<Record<FateState["kind"] | "slow" | "gone", string>>>>;

/** The other fixed words. */
export const WORDS = {
  of: "of the dataset",
  dismiss: "Dismiss this notice",
  dismissed: "The notice was dismissed.",
} as const;

/** What each write is called: fixed. */
export const TITLES = { reject: "Rejection of proposal", take_over: "Take-over of the session", discard: "Discard of the session and its draft" } as const satisfies Readonly<Record<Fate["operation"], string>>;

/** What each write's fate offers to read again: the queue a rejection was sent from, the dataset otherwise. */
export const AGAIN = { reject: "Read the queue again", take_over: "Read the dataset again", discard: "Read the dataset again" } as const satisfies Readonly<Record<Fate["operation"], string>>;

/** What is said of an answer asked for before a write to its dataset ended, or while one is out: fixed. */
export const BEHIND = {
  queue: "This queue was asked for before the last write sent from this page to its dataset ended: it can list a proposal that is no longer open, or one as accepted in a draft that is gone.",
  state: "This was asked for before the last write sent from this page to this dataset ended: its session can have changed since. Read the dataset again before you go on with the session.",
  changes: "These changes were asked for before the last write sent from this page to this dataset ended: the draft can have changed since, or have been discarded. Read the dataset again before you go on with the session.",
} as const;

/** What is said of a fate. */
function toldOf({ operation, state }: Fate): (typeof TOLD)[Fate["operation"]][FateState["kind"] | "slow" | "gone"] {
  const told = TOLD[operation];
  if (state.kind === "out") {
    return state.slow ? told.slow : told.out;
  }
  return state.kind === "refused" && state.gone ? told.gone : told[state.kind];
}

/** Goes to what a write was sent from, read anew: a dataset's queue or its state. */
type Again = (what: "queue" | "dataset", dataset: DatasetId, name: ServerText) => void;

/** One write, and what became of it. */
function Told({
  fate,
  onAgain,
  onDismiss,
}: {
  readonly fate: Fate;
  readonly onAgain: Again;
  readonly onDismiss: () => void;
}): ReactElement {
  const { state, dataset } = fate;
  const id = idOf(dataset);
  return (
    <fieldset className="fate">
      <legend>
        <Heading level={2} taken>
          {TITLES[fate.operation]} {fate.operation === "reject" ? <Num value={fate.proposal} /> : null} {WORDS.of} <Lined value={dataset} whole />
        </Heading>
      </legend>
      <p role="status">{toldOf(fate)}</p>
      {state.kind === "refused" ? <Refusals refused={state} /> : null}
      {state.kind === "out" ? null : (
        <p>
          {id === null ? null : (
            <>
              <button
                type="button"
                onClick={() => {
                  onAgain(fate.operation === "reject" ? "queue" : "dataset", id, dataset);
                }}
              >
                {AGAIN[fate.operation]}
              </button>{" "}
            </>
          )}
          <button type="button" onClick={onDismiss}>
            {WORDS.dismiss}
          </button>
        </p>
      )}
    </fieldset>
  );
}

/** The writes sent since the unlock. `onAgain` goes to what a write was sent from, read anew. */
export function Fates({ onAgain }: { readonly onAgain: Again }): ReactElement {
  const live = useSyncExternalStore(fates.subscribe, fates.live);
  // What stood after a dismissal: while it stands, the line that takes the focus of the button that went.
  const [left, setLeft] = useState<readonly Fate[] | null>(null);
  return (
    <>
      {live.map((fate) => (
        <Told
          key={keyOf(fate.id)}
          fate={fate}
          onAgain={onAgain}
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

/** Whether an answer was asked for before a write to its dataset ended, or one is out. */
export function useBehind(answer: Answer): boolean {
  return useSyncExternalStore(fates.subscribe, () => fates.behind(answer));
}

/** Whether this page holds the session an answer shows, at the draft it shows. */
export function useHeld(shown: Showing): boolean {
  return useSyncExternalStore(fates.subscribe, () => fates.held(shown));
}

/** Says of an answer that it was asked for before a write to its dataset ended; nothing where it was not. */
export function Behind({ answer, what }: { readonly answer: Answer; readonly what: keyof typeof BEHIND }): ReactElement | null {
  return useBehind(answer) ? <p className="behind">{BEHIND[what]}</p> : null;
}
