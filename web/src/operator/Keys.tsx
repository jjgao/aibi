/**
 * The choice of a table's key in a session's draft (D489; D427's R87h): of the table's own columns, which the server lists
 * with what the draft holds of it (`columns`), in the order in which they are chosen, or that the table has no key. It
 * asks what the choice would change (`readKey`) and sends nothing: the server's answer is shown, and its button offered, by
 * `Edits.tsx`'s one confirmation, under the choice (`Would`).
 *
 * The choice stays after a refusal, after a cancel and after an outcome that is not known, so that it can be changed
 * and sent again; what was sent is then said beside it, since it can be another. It is nobody's text, and is kept nowhere else. Which keys the server takes is not worked out here.
 */
import { type ReactElement, useState } from "react";

import type { ServerText } from "../api";
import { type ReadAnswer, readKey, type ReadOutcome, type ShownColumn, type ShownDescriptor } from "../api/reads";
import { loader, type Store } from "../catalogue/load";
import { Lined } from "../layout/Block";
import { keyOf } from "../layout/key";
import { WORDS as EDIT } from "./Edits";
import { useHeld } from "./Fate";
import { Press } from "./Focus";
import { Paged } from "./Paged";
import { type Reading, WORDS as TYPED, Would } from "./Typed";
import { Way } from "./Ways";

/** The fixed words. */
export const WORDS = {
  choose: "Choose the key",
  how: "The key names one row of the table. Press the columns that make it, each once, in the order that the key is to have:",
  chosen: "The key, in this order:",
  add: "Add",
  out: "Take out the last one",
  none: "No column is chosen.",
  no: "Show what it would change to say that the table has no key",
  back: "Change what you chose",
  made: "What you chose is in the draft. Go back to the descriptor to go on.",
  unmade: "The notice at the top of these screens says what became of this. What was sent:",
  unmadeNone: "that the table has no key.",
  lost: "This page does not hold the session at this draft any more, so this cannot be sent from here. Read the dataset again.",
} as const;

/** What is chosen, and of what: the place's heading. */
export function KeyOf({ descriptor, dataset }: { readonly descriptor: ServerText; readonly dataset: ServerText }): ReactElement {
  return (
    <>
      {WORDS.choose} {EDIT.of} <Lined value={descriptor} whole /> {EDIT.in} <Lined value={dataset} whole />
    </>
  );
}

/** Columns, in an order. */
function Names({ columns }: { readonly columns: readonly ShownColumn[] }): ReactElement {
  return (
    <div role="list" className="entries">
      {columns.map((column, index) => (
        <div role="listitem" key={keyOf(index)}>
          <Lined value={column.name} whole />
        </div>
      ))}
    </div>
  );
}

/** The choice, and under it what it would change. */
export function KeyForm({ shown, read }: { readonly shown: ShownDescriptor; readonly read: Reading }): ReactElement {
  const [chosen, setChosen] = useState<readonly ShownColumn[]>([]);
  const [asked, setAsked] = useState<{ readonly by: number; readonly of: readonly ShownColumn[] | null; readonly store: Store<ReadOutcome<ReadAnswer<"edits_preview">>> } | null>(null);
  const [ended, setEnded] = useState<"made" | { readonly unmade: readonly ShownColumn[] | null } | null>(null);
  // Which of the two buttons the person comes back to, and how often they did.
  const [back, setBack] = useState<{ readonly to: "key" | "none"; readonly tries: number } | null>(null);
  const held = useHeld(shown);
  const ask = (of: readonly ShownColumn[] | null): void => {
    setEnded(null);
    setAsked((before) => ({ by: (before?.by ?? 0) + 1, of, store: loader(() => readKey(shown, of)) }));
  };
  if (ended === "made") {
    return <p className="state">{WORDS.made}</p>;
  }
  return (
    <>
      <fieldset className="asking" aria-label={WORDS.choose} disabled={asked !== null}>
        <p>{WORDS.how}</p>
        {/* The list holds the elements it has made: what a press does is worked out from the choice as it is then. */}
        <Paged
          members={shown.columns ?? []}
          step={100}
          what={<>columns</>}
          each={(column) => (
            <button
              type="button"
              onClick={() => {
                setChosen((before) => (before.includes(column) ? before : [...before, column]));
              }}
            >
              {WORDS.add} <Lined value={column.name} whole />
            </button>
          )}
        />
        <div role="status">
          <p>{chosen.length === 0 ? WORDS.none : WORDS.chosen}</p>
          <Names columns={chosen} />
        </div>
        <p>
          <button
            type="button"
            onClick={() => {
              setChosen((before) => before.slice(0, -1));
            }}
          >
            {WORDS.out}
          </button>
        </p>
        {ended === null ? null : (
          <div className="state">
            <p>
              {WORDS.unmade} {ended.unmade === null ? WORDS.unmadeNone : null}
            </p>
            {ended.unmade === null ? null : <Names columns={ended.unmade} />}
          </div>
        )}
        {held && asked === null ? (
          <p key={keyOf(back?.tries ?? 0)}>
            {chosen.length === 0 ? null : (
              <Press
                taken={back?.to === "key"}
                onPress={() => {
                  ask(chosen);
                }}
              >
                {TYPED.show}…
              </Press>
            )}{" "}
            <Press
              taken={back?.to === "none"}
              onPress={() => {
                ask(null);
              }}
            >
              {WORDS.no}…
            </Press>
          </p>
        ) : null}
        {held ? null : <p className="state">{WORDS.lost}</p>}
        <Way to="change" session={shown.session} />
      </fieldset>
      {asked === null ? null : (
        <Would
          key={keyOf(asked.by)}
          of={shown.descriptor}
          store={asked.store}
          read={read}
          name="what the key would change"
          onBack={() => {
            setAsked(null);
            setBack((before) => ({ to: asked.of === null ? "none" : "key", tries: (before?.tries ?? 0) + 1 }));
          }}
          onAgain={() => {
            ask(asked.of);
          }}
          onSent={(made) => {
            setEnded(made ? "made" : { unmade: asked.of });
            setAsked(null);
            // Nobody pressed the button that comes back: the focus stays with the notice.
            setBack(null);
          }}
        >
          {WORDS.back}
        </Would>
      )}
    </>
  );
}
