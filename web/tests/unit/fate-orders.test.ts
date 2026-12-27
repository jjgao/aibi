/**
 * What a notice of a write of which nothing is known tells a person to do, over every order of events (D479): the write
 * was made, has not arrived or is running, and where the person looks, no session is open, or the one the write was sent
 * for, or another operator's. The same for a write that was made before the page locked, whose hold went with the lock.
 *
 * Each notice is written out here as its sentences, each with when a person takes it to speak of what they see (`when`) and
 * what it has them believe or do; the sentences are the notice, word for word and in its order. What is true comes from the
 * order of events alone: whether the write was made, whether it can still be, and whose session is open.
 *
 * Mutants: the open session asked for before the releases; "the session" for the one the write was sent for; a sentence
 * left out, so that an order has no answer; a write that can still arrive said to be over, or one that was made.
 */
import { describe, expect, it } from "vitest";

import { TOLD } from "../../src/operator/Fate";
import { TOLD as LOCKED } from "../../src/operator/LockedFate";

const EVENTS = ["made", "not arrived", "running"] as const;
const SESSIONS = ["none", "the same", "another's"] as const;
const RELEASES = ["none", "its own", "another's"] as const;

/** One order of events, as it ends when the person reads the dataset again. */
interface World {
  readonly event: (typeof EVENTS)[number];
  readonly session: (typeof SESSIONS)[number];
  /** The new release that is listed: the write's own, or one that another operator published since. */
  readonly release: (typeof RELEASES)[number];
}

type Operation = "open" | "accept" | "publish" | "take_over" | "discard";

/** What a sentence has a person believe or do, where it speaks of what they see. */
type Says =
  /** What it was before anything is read: nothing is known. */
  | "nothing is known"
  | "read the dataset"
  | "take the session over"
  | "leave the other session"
  | "it was made"
  | "it may have been made"
  | "it may still be made"
  | "it can no longer be made"
  | "its session has ended"
  | "it was made before the lock";

interface Sentence {
  readonly text: string;
  readonly says: Says;
  readonly when?: (world: World) => boolean;
}

const same = ({ session }: World): boolean => session === "the same";
const other = ({ session }: World): boolean => session === "another's";
const over = ({ session }: World): boolean => session !== "the same";
const none = ({ session }: World): boolean => session === "none";

const known = (...texts: readonly string[]): readonly Sentence[] => texts.map((text) => ({ text, says: "nothing is known" }));
const LEAVE: Sentence = { text: "Another session can be open there: this notice is no reason to take that one over.", says: "leave the other session", when: other };

/** What a page still unlocked says, which names the session by its number and a publish's release by its manifest. */
const unlocked: Readonly<Record<Operation, readonly Sentence[]>> = {
  open: [
    ...known("Nothing is known of this."),
    { text: "Read the dataset again.", says: "read the dataset" },
    { text: "A session shown there under your name may be the one: take it over to go on.", says: "take the session over", when: same },
    { text: "One opened under another name is another operator's: this notice is no reason to take it over.", says: "leave the other session", when: other },
    { text: "If none is shown, the request may still arrive and open one.", says: "it may still be made", when: none },
  ],
  accept: [
    ...known("Nothing is known of this."),
    { text: "Read the dataset again.", says: "read the dataset" },
    { text: "If the session with the number below is still open there, take it over: once the server says that it is taken over, this accept can no longer be made.", says: "take the session over", when: same },
    { text: "Then read what the draft changes: the proposal is listed there if the draft holds it.", says: "it may have been made", when: same },
    { text: "If that session is no longer open, it has ended, and this accept can no longer be made: the queue says whether the proposal is still open.", says: "it can no longer be made", when: over },
    LEAVE,
  ],
  publish: [
    ...known("Nothing is known of this publish: it may have been made, and if not, the request may still arrive and make it."),
    { text: "Read the dataset again, and look at its releases first.", says: "read the dataset" },
    { text: "If a new one with the manifest below is listed there, the draft was published.", says: "it was made", when: ({ release }) => release === "its own" },
    { text: "If there is none, and the session with the number below is still open, take that one over: once the server says that it is taken over, this publish can no longer be made.", says: "take the session over", when: (world) => world.release !== "its own" && same(world) },
    { text: "If the server says that the dataset is busy, the publish may be running: read the dataset again.", says: "read the dataset" },
    { text: "If there is neither that release nor that session, the publish was not made, and can no longer be.", says: "it can no longer be made", when: (world) => world.release !== "its own" && over(world) },
    LEAVE,
  ],
  take_over: [
    ...known("Nothing is known of this."),
    { text: "Read the dataset again.", says: "read the dataset" },
    { text: "If the session with the number below is still open there, take it over again before you go on.", says: "take the session over", when: same },
    { text: "If it is no longer open, it has ended, and there is nothing to take over.", says: "its session has ended", when: over },
    LEAVE,
  ],
  discard: [
    ...known("Nothing is known of this."),
    { text: "Read the dataset again.", says: "read the dataset" },
    { text: "If the session with the number below is still open there, the request can still arrive and end it; to go on with it, take it over.", says: "take the session over", when: same },
    { text: "If it is no longer open, it has ended: by this discard, or by another operator, who may have published its draft.", says: "its session has ended", when: over },
    LEAVE,
  ],
};

/** What is left after a lock, in fixed words: no number and no manifest, so that a new release cannot be told apart. */
const locked: Readonly<Record<Operation, readonly Sentence[]>> = {
  open: unlocked.open.slice(2),
  accept: [{ text: "If the session you accepted it in is still open there, take it over: once the server says that it is taken over, this accept can no longer be made.", says: "take the session over", when: same }, ...unlocked.accept.slice(3)],
  publish: [
    { text: "A new one may be this publish's or another operator's: see whether it holds your changes.", says: "it may have been made", when: ({ release }) => release !== "none" },
    { text: "If there is none, and the session you published from is still open, take that one over: once the server says that it is taken over, this publish can no longer be made.", says: "take the session over", when: (world) => world.release === "none" && same(world) },
    { text: "If the server says that the dataset is busy, the publish may be running: read the dataset again.", says: "read the dataset" },
    { text: "If there is neither a new release nor that session, the publish was not made, and can no longer be.", says: "it can no longer be made", when: (world) => world.release === "none" && over(world) },
    LEAVE,
  ],
  take_over: [{ text: "If the session you took over is still open there, take it over again before you go on.", says: "take the session over", when: same }, ...unlocked.take_over.slice(3)],
  discard: [{ text: "If the session you discarded is still open there, the request can still arrive and end it; to go on with it, take it over.", says: "take the session over", when: same }, ...unlocked.discard.slice(3)],
};

const READ = "After unlocking, read the dataset again, and look at its releases first, whether or not a session is open.";
const MADE_LATE = "it may have been made, and if not, the request may still arrive and make it.";
/** What the two states of nothing known begin with after a lock. */
const BEGINS: Readonly<Record<Operation, Readonly<Record<"interrupted" | "unknown", string>>>> = {
  open: { interrupted: "An opening of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again.", unknown: "Nothing is known of an opening of a session sent before this page locked: after unlocking, read the dataset again." },
  accept: { interrupted: "An accept of a proposal was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again.", unknown: "Nothing is known of an accept of a proposal sent before this page locked: after unlocking, read the dataset again." },
  publish: { interrupted: `A publish of a draft was being sent when this page locked. Nothing is known of it: ${MADE_LATE} ${READ}`, unknown: `Nothing is known of a publish of a draft sent before this page locked: ${MADE_LATE} ${READ}` },
  take_over: { interrupted: "A take-over of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again.", unknown: "Nothing is known of a take-over of a session sent before this page locked: after unlocking, read the dataset again." },
  discard: { interrupted: "A discard of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again.", unknown: "Nothing is known of a discard of a session sent before this page locked: after unlocking, read the dataset again." },
};

/** What is said after a lock of a write that was made: the hold it gave, or that it was made under, is gone. */
const done: Readonly<Record<"open" | "accept" | "take_over", readonly Sentence[]>> = {
  open: [
    { text: "An opening sent before this page locked was made: it opened a session.", says: "it was made before the lock" },
    { text: "The lock ended this page's hold: to go on with that session, take it over if it is still open.", says: "take the session over", when: same },
  ],
  accept: [
    { text: "An accept of a proposal sent before this page locked was made: the proposal went into the draft.", says: "it was made before the lock" },
    { text: "The lock ended this page's hold: to go on with that session, take it over if it is still open.", says: "take the session over", when: same },
  ],
  take_over: [
    { text: "A take-over of a session sent before this page locked was made.", says: "it was made before the lock" },
    { text: "The lock ended this page's hold: to go on with that session, take it over again if it is still open.", says: "take the session over", when: same },
  ],
};

const ENDS: readonly Operation[] = ["publish", "discard"];

/** Whether the server lets this order be: a publish and a discard end their session, an operation holds the dataset while it
 * runs, one opening goes before the session it opens, and a release of the session's own needs the publish. */
function possible(operation: Operation, { event, session, release }: World): boolean {
  if (event === "running" && (release !== "none" || session !== (operation === "open" ? "none" : "the same"))) {
    return false;
  }
  if ((release === "its own") !== (operation === "publish" && event === "made")) {
    // Another operator can have published besides; then its own is still listed, and is what is looked for.
    return false;
  }
  if (session === "the same" && (release !== "none" || (ENDS.includes(operation) && event === "made") || (operation === "open" && event !== "made"))) {
    return false;
  }
  return true;
}

const worlds = (operation: Operation): readonly World[] =>
  EVENTS.flatMap((event) => SESSIONS.flatMap((session) => RELEASES.map((release) => ({ event, session, release })))).filter((world) => possible(operation, world));

/** Whether what a sentence has a person believe or do is right in a world. */
function right(says: Says, operation: Operation, world: World): boolean {
  const arrives = world.event !== "made" && (operation === "open" ? world.session === "none" : world.session === "the same");
  switch (says) {
    case "take the session over":
      return world.session === "the same";
    case "leave the other session":
      return world.session === "another's";
    case "it was made":
      return world.event === "made";
    case "it can no longer be made":
      // Of an accept, whether it was made is another question, which the queue answers.
      return !arrives && (operation === "accept" || world.event !== "made");
    case "its session has ended":
      return world.session !== "the same";
    // None of these says more than that it may be: right of orders that the person cannot tell apart.
    case "nothing is known":
    case "read the dataset":
    case "it may have been made":
    case "it may still be made":
    case "it was made before the lock":
      return true;
  }
}

const OPERATIONS = Object.keys(unlocked) as Operation[];
const joined = (sentences: readonly Sentence[]): string => sentences.map(({ text }) => text).join(" ");

/** What is wrong with a notice over every order of events: what it says that is not so, and the orders it has no answer for. */
function wrong(operation: Operation, notice: readonly Sentence[]): string[] {
  return worlds(operation).flatMap((world) => {
    const at = `${operation}: ${world.event}, session ${world.session}, release ${world.release}`;
    const spoken = notice.filter(({ when }) => when?.(world) === true);
    return [...spoken.filter(({ says }) => !right(says, operation, world)).map(({ says }) => `${at}: ${says}`), ...(spoken.length === 0 ? [`${at}: no answer`] : [])];
  });
}

describe("what to do about a write of which nothing is known", () => {
  it("the orders are all there, but for those the server never gives", () => {
    const met = (operation: Operation): string[] => [...new Set(worlds(operation).map(({ event, session }) => `${event}, ${session}`))].sort();
    const ending = ["made, another's", "made, none", "not arrived, another's", "not arrived, none", "not arrived, the same", "running, the same"];
    expect(met("publish")).toEqual(ending);
    expect(met("discard")).toEqual(ending);
    expect(met("accept")).toEqual([...ending, "made, the same"].sort());
    expect(met("take_over")).toEqual([...ending, "made, the same"].sort());
    expect(met("open")).toEqual(["made, another's", "made, none", "made, the same", "not arrived, another's", "not arrived, none", "running, none"]);
  });

  it("R89: before a lock, no order has a person take over another's session, or believe of the write what is not so, and each has an answer", () => {
    for (const operation of OPERATIONS) {
      expect(TOLD[operation].unknown, operation).toBe(joined(unlocked[operation]));
      expect(wrong(operation, unlocked[operation])).toEqual([]);
    }
  });

  it("R100: after one, the same, of one that was out at the lock and of one that ended before it", () => {
    for (const operation of OPERATIONS) {
      for (const state of ["interrupted", "unknown"] as const) {
        expect(LOCKED[operation][state], `${operation} ${state}`).toBe(`${BEGINS[operation][state]} ${joined(locked[operation])}`);
      }
      expect(wrong(operation, locked[operation])).toEqual([]);
    }
  });

  it("R100: one that was made before a lock has its own session taken over again, and no other", () => {
    for (const operation of ["open", "accept", "take_over"] as const) {
      expect(LOCKED[operation].done, operation).toBe(joined(done[operation]));
      const said = worlds(operation).filter(({ event }) => event === "made").flatMap((world) => done[operation].filter(({ says, when }) => when?.(world) === true && !right(says, operation, world)));
      expect(said, operation).toEqual([]);
    }
  });

  it("a publish's releases come before its session, before a lock and after one", () => {
    for (const text of [TOLD.publish.unknown, LOCKED.publish.interrupted, LOCKED.publish.unknown]) {
      expect(text.indexOf("look at its releases first")).toBeGreaterThan(0);
      expect(text.indexOf("look at its releases first")).toBeLessThan(text.indexOf("take that one over"));
    }
  });
});
