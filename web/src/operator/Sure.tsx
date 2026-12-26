/**
 * The one confirmation of every write (D464; D427's R80): all that a prepared write would do, and then its
 * button. It is the only module that can send a write (`sendPrepared`; a lint row), and what it is given to
 * send is what it shows: a `Prepared` holds its request with the parts it must be shown with, and this
 * module renders every item of every group, in the order given, each uncut (`src/layout/Whole.tsx`), before
 * the button. The tables of words are total by type: a group, an item or a fixed word that a later write
 * adds does not compile until it has words here.
 *
 * It is keyed by its write's number, so that another write put in its place starts from nothing: not
 * confirmed, not being sent. While its write is out it says so and offers nothing; it closes at the write's
 * own end, whose outcome is told above the places (`Fate.tsx`), wherever the person has gone. A write that
 * did not leave the page is told here, and the button is there again.
 */
import { type ReactElement, useRef, useState } from "react";

import { Num } from "../api";
import { type Group, type Item, type Prepared, type Sending, sendPrepared, type Word } from "../api/writes";
import { keyOf } from "../layout/key";
import { Whole } from "../layout/Whole";
import { Present, Press } from "./Focus";

/** The title of each part: fixed. */
export const TITLES = {
  where: "Where",
  proposal: "The proposal",
  change: "What it proposes",
  evidence: "Its evidence",
  effect: "What rejecting it does",
} as const satisfies Readonly<Record<Group["role"], string>>;

/** What each item is: fixed. */
export const LABELS = {
  dataset: "Dataset:",
  label: "Release this queue is of:",
  manifest: "That release's manifest:",
  number: "Proposal:",
  proposer: "Proposed by:",
  time: "Proposed at:",
  against: "Made against the release:",
  standing: "Where it stands:",
  descriptor: "Descriptor:",
  pointer: "Field:",
  value: "Value:",
  removes: "Change:",
  contradicts: "Note:",
  evidence: "Evidence:",
  effect: "",
  "recorded-as": "It is recorded as made by:",
} as const satisfies Readonly<Record<Item["role"], string>>;

/** The fixed words an item can be. */
export const SAID = {
  current: "made against the latest published release",
  stale: "not made against the latest published release",
  "whole-descriptor": "the whole descriptor",
  "removes-field": "removes this field",
  "removes-descriptor": "removes the whole descriptor",
  contradicts: "this proposal contradicts itself: it says that it removes, and it carries a value",
  "no-evidence": "none given",
  "rejection-final":
    "This is final: this proposal cannot be opened again. If a pack made it, the same version of the pack will not make it again with the same value and evidence. An agent or a model can propose the same again, and it would be listed as a new proposal.",
  "nothing-changes": "Nothing of the release changes, and nothing of an open draft.",
} as const satisfies Readonly<Record<Word, string>>;

/** The button of each write, and what is said while it is out: fixed. */
export const ACTIONS = {
  reject: { send: "Reject this proposal", out: "The rejection is being sent. What becomes of it is told at the top of these screens." },
} as const satisfies Readonly<Record<Prepared["operation"], { readonly send: string; readonly out: string }>>;

/** Why a write did not leave the page: fixed. */
export const UNSENT = {
  busy: "Not sent: another write is still waiting for its answer. What became of it is told at the top of these screens; this one can be sent once that one has ended.",
  spent: "Not sent: a rejection of this proposal was sent from this reading of the queue already. Read the queue again; if the proposal is still listed, it can be rejected from there.",
  locked: "Not sent: this page is locked.",
  refused: "Not sent: the proposal is not one this page can send back. Read the queue again, and reject it from there.",
} as const satisfies Readonly<Record<Extract<Sending, { readonly kind: "unsent" }>["why"], string>>;

/** The other fixed words. */
export const WORDS = { cancel: "Cancel" } as const;

/** What an item shows. */
function Shown({ item }: { readonly item: Item }): ReactElement {
  switch (item.kind) {
    case "whole":
      return <Whole value={item.shown} box={item.role === "value" || item.role === "evidence" ? item.role : "text"} apart={item.role === "evidence"} />;
    case "number":
      return item.role === "label" ? (
        <>
          @<Num value={item.shown} />
        </>
      ) : (
        <Num value={item.shown} />
      );
    case "word":
      return <>{SAID[item.shown]}</>;
  }
}

/** One part of what a write would do: every item of it. */
function Part({ group }: { readonly group: Group }): ReactElement {
  return (
    <section aria-label={TITLES[group.role]}>
      <p className="title">{TITLES[group.role]}</p>
      {group.items.map((item, index) => (
        <div className="item" key={keyOf(index)}>
          {LABELS[item.role]} <Shown item={item} />
        </div>
      ))}
    </section>
  );
}

/** One write to confirm, from nothing. */
function Asked({ prepared, onClose }: { readonly prepared: Prepared; readonly onClose: (sent: boolean) => void }): ReactElement {
  const [out, setOut] = useState(false);
  const [why, setWhy] = useState<keyof typeof UNSENT | null>(null);
  const [tries, setTries] = useState(0);
  const words = ACTIONS[prepared.operation];
  // Off the page (a lock, a navigation) nothing is set: React keeps a state set after the unmount, and with
  // it the proposal and its queue, until its next render, which no lock has to bring (R97).
  const present = useRef(false);
  const send = (): void => {
    setOut(true);
    setWhy(null);
    void sendPrepared(prepared).then((sending) => {
      if (!present.current) {
        return;
      }
      if (sending.kind === "sent") {
        onClose(true);
        return;
      }
      setOut(false);
      setWhy(sending.why);
      setTries((before) => before + 1);
    });
  };
  return (
    <Present
      onPresent={(now) => {
        present.current = now;
      }}
    >
      {prepared.groups.map((group, index) => (
        <Part key={keyOf(index)} group={group} />
      ))}
      {out ? (
        <p className="state">{words.out}</p>
      ) : (
        <p>
          <Press key={keyOf(tries)} taken={tries > 0} onPress={send}>
            {words.send}
          </Press>{" "}
          <button
            type="button"
            onClick={() => {
              onClose(false);
            }}
          >
            {WORDS.cancel}
          </button>
        </p>
      )}
      {why === null ? null : <p role="alert">{UNSENT[why]}</p>}
    </Present>
  );
}

/** The confirmation of a prepared write; `onClose` with whether it was sent. */
export function Sure({ prepared, onClose }: { readonly prepared: Prepared; readonly onClose: (sent: boolean) => void }): ReactElement {
  return <Asked key={keyOf(prepared.serial)} prepared={prepared} onClose={onClose} />;
}
