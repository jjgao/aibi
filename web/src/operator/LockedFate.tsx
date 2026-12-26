/**
 * What became of the writes sent before a lock (D464; D427's R100): above the shell, so that a lock, a
 * failed unlock or a new one loses none. What the server gave went with the lock (R97): this module is given
 * an operation's word and its state's, and shows fixed words alone, no dataset, no number and no name. It is
 * always on the page, so that its region (`role="status"`) is there before the words are.
 */
import { type ReactElement, useState, useSyncExternalStore } from "react";

import { fates, type PastFate } from "../api/writes";
import { keyOf } from "../layout/key";
import { Line } from "./Focus";

/** What is said of a write once the page has locked, by its operation and its state: fixed. */
export const TOLD = {
  reject: {
    interrupted: "A rejection was being sent when this page locked. Nothing is known of it: after unlocking, read the queue again.",
    unknown: "Nothing is known of a rejection sent before this page locked: after unlocking, read the queue again.",
    done: "A rejection sent before this page locked was made.",
    refused: "The server refused a rejection sent before this page locked, so it was not made.",
    gone: "The server refused a rejection sent before this page locked: the proposal was no longer open. An earlier rejection of yours may be why.",
    "not-made": "A rejection was not made: the server refused this page's request before it did anything.",
    unsent: "A rejection was not sent: this page locked first.",
  },
  take_over: {
    interrupted: "A take-over of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again, and take the session over again before you go on.",
    unknown: "Nothing is known of a take-over of a session sent before this page locked: after unlocking, read the dataset again, and take the session over again before you go on.",
    done: "A take-over of a session sent before this page locked was made. The lock ended this page's hold: to go on with the session, take it over again.",
    refused: "The server refused a take-over of a session sent before this page locked, so it was not made.",
    gone: "The server refused a take-over sent before this page locked: the session or its draft was no longer the one this page showed, or no session was open.",
    "not-made": "A take-over of a session was not made: the server refused this page's request before it did anything.",
    unsent: "A take-over of a session was not sent: this page locked first.",
  },
  discard: {
    interrupted: "A discard of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again. If the session is still open, the request can still arrive and end it; to go on with it, take it over.",
    unknown: "Nothing is known of a discard of a session sent before this page locked: after unlocking, read the dataset again. If the session is still open, the request can still arrive and end it; to go on with it, take it over.",
    done: "A discard sent before this page locked was made: the session was ended and its draft discarded.",
    refused: "The server refused a discard of a session sent before this page locked, so nothing was discarded.",
    gone: "The server refused a discard sent before this page locked, so nothing was discarded: the session or what its draft changed was no longer what this page showed, or no session was open.",
    "not-made": "A discard of a session was not made: the server refused this page's request before it did anything.",
    unsent: "A discard of a session was not sent: this page locked first.",
  },
} as const satisfies Readonly<Record<PastFate["operation"], Readonly<Record<PastFate["state"], string>>>>;

/** The other fixed words. */
export const WORDS = { dismiss: "Dismiss this notice", dismissed: "The notice was dismissed." } as const;

/** The writes sent before a lock that a person has not dismissed. */
export function LockedFates(): ReactElement {
  const past = useSyncExternalStore(fates.subscribe, fates.past);
  const [left, setLeft] = useState<readonly PastFate[] | null>(null);
  return (
    <>
      <div role="status">
        {past.map(({ id, operation, state }) => (
          <div className="fate" key={keyOf(id)}>
            <p>{TOLD[operation][state]}</p>
            <p>
              <button
                type="button"
                onClick={() => {
                  fates.dismiss(id);
                  setLeft(fates.past());
                }}
              >
                {WORDS.dismiss}
              </button>
            </p>
          </div>
        ))}
      </div>
      {left === past ? <Line key={keyOf(past.length)}>{WORDS.dismissed}</Line> : null}
    </>
  );
}
