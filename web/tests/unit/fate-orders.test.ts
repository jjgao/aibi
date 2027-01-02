/**
 * What a notice of a write of which nothing is known tells a person to do, over every order of events (D479): the write
 * was made, has not arrived or is running, and where the person looks, no session is open, or the one the write was sent
 * for, or another operator's; and the release that held it stands, or was withdrawn since. The same for a write that was
 * made before the page locked, whose hold went with the lock. A rejection is of no session: its orders are of what became
 * of the proposal. A re-import's are its own (D475): of what became of it, of the releases that came after the one it was to
 * replace, and of those withdrawn since; and an import's are the same from a dataset that is not there yet (D473).
 *
 * Each notice is written out here as its sentences, each with when a person takes it to speak of what they see (`when`) and
 * what it has them believe or do; the sentences are the notice, word for word and in its order. What is true comes from the
 * order of events alone: whether the write was made, whether it can still be, and whose session is open. A sentence that
 * says only that something may be so is right where it is so in some order that the person cannot tell from this one; and
 * every order ends in more than "nothing is known": the write was made, can still be, or can no longer be.
 *
 * The notice of a write that was refused holds the server's own words too, which are its own (`session-refusals.json`, written
 * by `server/tests/core/operator/test_session_refusals.py` from each write sent while another operator's session is open), and
 * every other sentence of the operator's screens is read from their source: none sends a person to a session but the one that
 * the write, the reading or the notice is of.
 *
 * Mutants: the open session asked for before the releases; "the session" for the one the write was sent for; a sentence
 * left out, so that an order has no answer; a write that can still arrive said to be over, or one that was made; a write into a
 * draft told as one that "can no longer be made" where it was made before its session ended; a reason left out why what was
 * sent is not in the latest release, the withdrawal of the one that held it among them; a proposal that is gone from the
 * queue told as rejected alone; the server's
 * old words of a refused opening; a take-over told of without its condition; a command that takes a session over or ends one
 * named outside the ways, or a way that does so without `aibi status` before it; a re-import that was published and withdrawn
 * since left out where the latest release is the one it was to replace, or the file sent again with no word of that; the same of
 * an import; a clause of either of which nothing here says when it is so.
 */
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

import ts from "typescript";
import { describe, expect, it } from "vitest";

import { OWN, TOLD } from "../../src/operator/Fate";
import { TOLD as LOCKED } from "../../src/operator/LockedFate";
import { CLI_WAYS, WORDS as WAYS } from "../../src/operator/Ways";

const EVENTS = ["made", "not arrived", "running"] as const;
const SESSIONS = ["none", "the same", "another's"] as const;
const RELEASES = ["none", "its own", "its own, withdrawn", "another's"] as const;

/** One order of events, as it ends when the person reads the dataset again. */
interface World {
  readonly event: (typeof EVENTS)[number];
  readonly session: (typeof SESSIONS)[number];
  /** The new release that is listed: the write's own, or, of a write into a draft, one that holds it, published still or withdrawn since; or another, or none. */
  readonly release: (typeof RELEASES)[number];
}

type Operation = "open" | "accept" | "confirm" | "remove" | "remove_descriptor" | "set" | "publish" | "take_over" | "discard";

/** What a sentence has a person believe or do, where it speaks of what they see. */
type Says =
  /** What it was before anything is read: nothing is known. */
  | "nothing is known"
  | "read the dataset"
  | "take the session over"
  | "leave the other session"
  | "it was made"
  | "the draft shows whether it was made"
  | "it may have been made before its session ended"
  | "look at what was published"
  | "it was made and published, if nobody else's was"
  | "it was accepted and published, or rejected"
  | "it was not made, or is not in what was published"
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

const known = (...texts: readonly string[]): readonly Sentence[] => texts.map((text) => ({ text, says: "nothing is known" }));
const LEAVE: Sentence = { text: "Another session can be open there: this notice is no reason to take that one over.", says: "leave the other session", when: other };

/** Whether a release held what was sent, whatever became of that release. */
const heldBy = ({ release }: World): boolean => release === "its own" || release === "its own, withdrawn";

/** What a notice calls each thing that can be why the latest release has nothing of what was sent, by hand (`whys`). */
type Why = "not made" | "the draft discarded" | "published without it or changed since" | "withdrawn";
const REASONS: Readonly<Record<Why, readonly string[]>> = {
  "not made": ["this was not made", "the publish was not made"],
  "the draft discarded": ["the draft was discarded"],
  "published without it or changed since": ["it was published without it", "the field was changed after it", "what it confirmed was changed after it", "the field was given a value after it", "the descriptor was written anew after it"],
  withdrawn: ["the release that held it was withdrawn", "the release without it was withdrawn"],
};

/** Each thing that can be why, in the orders that a person cannot tell from this one: by hand, from what happened. */
function whys({ event, release }: World): readonly Why[] {
  if (event !== "made") {
    return ["not made"];
  }
  return release === "its own, withdrawn" ? ["withdrawn"] : release === "another's" ? ["the draft discarded", "published without it or changed since"] : ["the draft discarded"];
}

/** What is said of a write into a draft whose session has ended (D466, D481): that it may have been made before, and where that
 * is seen. A release that holds what was sent is one that holds the write; one that does not tells three things alike. */
const madeIn = (text: string): Sentence => ({ text, says: "it was made and published, if nobody else's was", when: (world) => over(world) && world.release === "its own" });
const notIn = (text: string): Sentence => ({ text, says: "it was not made, or is not in what was published", when: (world) => over(world) && world.release !== "its own" });
/** An accept is told by the queue, which has the proposal no more once a release held it, withdrawn since or not; and what
 * is then said of the latest release leaves out neither thing that can be why it has nothing of the accept. */
const gone = (text: string): Sentence => ({ text, says: "it was accepted and published, or rejected", when: (world) => over(world) && heldBy(world) });
const listed = (text: string): Sentence => ({ text, says: "it was not made, or is not in what was published", when: (world) => over(world) && !heldBy(world) });
const ended = (what: string, look: string, made: string, not: string): readonly Sentence[] => [
  { text: `If that session is no longer open, it has ended, and nothing more can go into its draft; but this ${what} may have been made before that.`, says: "it may have been made before its session ended", when: over },
  { text: look, says: "look at what was published", when: over },
  ...(what === "accept" ? [listed(not), gone(made)] : [madeIn(made), notIn(not)]),
  LEAVE,
];
/** Where the latest release is read: by the command that the page shows below the notice, and after a lock, which leaves
 * no id, by the same one in fixed words. */
const BELOW = "the command below";
const FIXED = "aibi show <dataset> <descriptor>, with the id of each";
const GONE = "was accepted and published, or rejected, by you or by another operator.";
const says = (at: string): string => `If it was accepted, the latest release (${at}) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn.`;
const accepted = (at: string): readonly Sentence[] => [
  { text: "Then read what the draft changes: the proposal is listed there if the draft holds it.", says: "the draft shows whether it was made", when: same },
  ...ended(
    "accept",
    "Read the queue then.",
    `If it no longer lists the proposal, that ${GONE} ${says(at)}`,
    "If it still lists the proposal, this was not made, or the draft was discarded, or it was published without it.",
  ),
];
const confirmed = (at: string): readonly Sentence[] => [
  { text: "Then read what its draft holds: it says there that you stated what this confirms, and when, if this was made.", says: "the draft shows whether it was made", when: same },
  ...ended(
    "confirmation",
    `Look at the latest release then (${at}).`,
    "If it says there that you stated what this confirms, and at the time you sent this, it was made and published.",
    "If it does not, this was not made, or the draft was discarded, or what it confirmed was changed after it, or the release that held it was withdrawn.",
  ),
];
const removed = (at: string): readonly Sentence[] => [
  { text: "Then read what its draft holds: it holds no value for the field if this was made.", says: "the draft shows whether it was made", when: same },
  ...ended(
    "removal",
    `Look at the latest release then (${at}).`,
    "If it holds no value for the field, that was removed and published, by you or by another operator.",
    "If it holds one, this was not made, or the draft was discarded, or the field was given a value after it, or the release that held it was withdrawn.",
  ),
];
const removedWhole = (at: string): readonly Sentence[] => [
  { text: "Then read what its draft holds: the descriptor is not among it if this was made.", says: "the draft shows whether it was made", when: same },
  ...ended(
    "removal",
    `Look at the latest release then (${at}).`,
    "If there is no descriptor with that id there, this was made and published, by you or by another operator, or that release never had it.",
    "If there is one, this was not made, or the draft was discarded, or the descriptor was written anew after it, or the release without it was withdrawn.",
  ),
];
const typedIn = (at: string): readonly Sentence[] => [
  { text: "Then read what its draft holds: the field has what you gave it there, stated by you at the time you sent this, if this was made.", says: "the draft shows whether it was made", when: same },
  ...ended(
    "change",
    `Look at the latest release then (${at}).`,
    "If the field has what you gave it there, stated by you at the time you sent this, it was made and published.",
    "If it does not, this was not made, or the draft was discarded, or the field was changed after it, or the release that held it was withdrawn.",
  ),
];
const taken = (session: string, what: string): Sentence => ({ text: `If the session ${session} is still open there, take it over: once the server says that it is taken over, this ${what} can no longer be made.`, says: "take the session over", when: same });
const STILL = [...known("Nothing is known of this: it may have been made, and if not, the request may still arrive and make it."), { text: "Read the dataset again.", says: "read the dataset" }] as const;

/** What a page still unlocked says, which names the session by its number and a publish's release by its manifest. */
const unlocked: Readonly<Record<Operation, readonly Sentence[]>> = {
  open: [
    ...known("Nothing is known of this."),
    { text: "Read the dataset again.", says: "read the dataset" },
    { text: "A session shown there under your name may be the one: take it over to go on.", says: "take the session over", when: same },
    { text: "One opened under another name is another operator's: this notice is no reason to take it over.", says: "leave the other session", when: other },
    { text: "If none is shown under your name, the request may still arrive and open one.", says: "it may still be made", when: over },
  ],
  accept: [...STILL, taken("with the number below", "accept"), ...accepted(BELOW)],
  confirm: [...STILL, taken("with the number below", "confirmation"), ...confirmed(BELOW)],
  remove: [...STILL, taken("with the number below", "removal"), ...removed(BELOW)],
  remove_descriptor: [...STILL, taken("with the number below", "removal"), ...removedWhole(BELOW)],
  set: [...STILL, taken("with the number below", "change"), ...typedIn(BELOW)],
  publish: [
    ...known("Nothing is known of this publish: it may have been made, and if not, the request may still arrive and make it."),
    { text: "Read the dataset again, and look at its releases first.", says: "read the dataset" },
    { text: "If a new one with the manifest below is listed there, the draft was published.", says: "it was made", when: heldBy },
    { text: "If there is none, and the session with the number below is still open, take that one over: once the server says that it is taken over, this publish can no longer be made.", says: "take the session over", when: (world) => !heldBy(world) && same(world) },
    { text: "If the server says that the dataset is busy, the publish may be running: read the dataset again.", says: "read the dataset" },
    { text: "If there is neither that release nor that session, the publish was not made, and can no longer be.", says: "it can no longer be made", when: (world) => !heldBy(world) && over(world) },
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
  accept: [taken("you accepted it in", "accept"), ...accepted(FIXED)],
  confirm: [taken("you confirmed it in", "confirmation"), ...confirmed(FIXED)],
  remove: [taken("you removed it in", "removal"), ...removed(FIXED)],
  remove_descriptor: [taken("you removed it in", "removal"), ...removedWhole(FIXED)],
  set: [taken("you made it in", "change"), ...typedIn(FIXED)],
  publish: [
    { text: "A new one may be this publish's or another operator's: if it holds your changes, the draft was published.", says: "it was made", when: ({ release }) => release === "its own" },
    { text: "One that was withdrawn since can have been it, and shows nothing of what it held.", says: "it was made", when: ({ release }) => release === "its own, withdrawn" },
    { text: "If there is none, and the session you published from is still open, take that one over: once the server says that it is taken over, this publish can no longer be made.", says: "take the session over", when: (world) => world.release === "none" && same(world) },
    { text: "If the server says that the dataset is busy, the publish may be running: read the dataset again.", says: "read the dataset" },
    { text: "If that session is no longer open, and no new release holds your changes or was withdrawn, the publish was not made, and can no longer be.", says: "it can no longer be made", when: (world) => !heldBy(world) && over(world) },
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
  accept: { interrupted: `An accept of a proposal was being sent when this page locked. Nothing is known of it: ${MADE_LATE} After unlocking, read the dataset again.`, unknown: `Nothing is known of an accept of a proposal sent before this page locked: ${MADE_LATE} After unlocking, read the dataset again.` },
  confirm: { interrupted: `A confirmation was being sent when this page locked. Nothing is known of it: ${MADE_LATE} After unlocking, read the dataset again.`, unknown: `Nothing is known of a confirmation sent before this page locked: ${MADE_LATE} After unlocking, read the dataset again.` },
  remove: { interrupted: `A removal of a field was being sent when this page locked. Nothing is known of it: ${MADE_LATE} After unlocking, read the dataset again.`, unknown: `Nothing is known of a removal of a field sent before this page locked: ${MADE_LATE} After unlocking, read the dataset again.` },
  remove_descriptor: { interrupted: `A removal of a whole descriptor was being sent when this page locked. Nothing is known of it: ${MADE_LATE} After unlocking, read the dataset again.`, unknown: `Nothing is known of a removal of a whole descriptor sent before this page locked: ${MADE_LATE} After unlocking, read the dataset again.` },
  set: { interrupted: `A change of a label, a definition or a key was being sent when this page locked. Nothing is known of it: ${MADE_LATE} After unlocking, read the dataset again.`, unknown: `Nothing is known of a change of a label, a definition or a key sent before this page locked: ${MADE_LATE} After unlocking, read the dataset again.` },
  publish: { interrupted: `A publish of a draft was being sent when this page locked. Nothing is known of it: ${MADE_LATE} ${READ}`, unknown: `Nothing is known of a publish of a draft sent before this page locked: ${MADE_LATE} ${READ}` },
  take_over: { interrupted: "A take-over of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again.", unknown: "Nothing is known of a take-over of a session sent before this page locked: after unlocking, read the dataset again." },
  discard: { interrupted: "A discard of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again.", unknown: "Nothing is known of a discard of a session sent before this page locked: after unlocking, read the dataset again." },
};

/** What is said after a lock of a write that was made: the hold it gave, or that it was made under, is gone. */
const done: Readonly<Record<"open" | "accept" | "confirm" | "remove" | "remove_descriptor" | "set" | "take_over", readonly Sentence[]>> = {
  open: [
    { text: "An opening sent before this page locked was made: it opened a session.", says: "it was made before the lock" },
    { text: "The lock ended this page's hold: to go on with that session, take it over if it is still open.", says: "take the session over", when: same },
  ],
  accept: [
    { text: "An accept of a proposal sent before this page locked was made: the proposal went into the draft.", says: "it was made before the lock" },
    { text: "The lock ended this page's hold: to go on with that session, take it over if it is still open.", says: "take the session over", when: same },
  ],
  confirm: [
    { text: "A confirmation sent before this page locked was made: it went into the draft.", says: "it was made before the lock" },
    { text: "The lock ended this page's hold: to go on with that session, take it over if it is still open.", says: "take the session over", when: same },
  ],
  remove: [
    { text: "A removal of a field sent before this page locked was made: it went into the draft.", says: "it was made before the lock" },
    { text: "The lock ended this page's hold: to go on with that session, take it over if it is still open.", says: "take the session over", when: same },
  ],
  remove_descriptor: [
    { text: "A removal of a whole descriptor sent before this page locked was made: the draft no longer holds the descriptor.", says: "it was made before the lock" },
    { text: "The lock ended this page's hold: to go on with that session, take it over if it is still open.", says: "take the session over", when: same },
  ],
  set: [
    { text: "A change of a label, a definition or a key sent before this page locked was made: the draft was given what you gave.", says: "it was made before the lock" },
    { text: "The lock ended this page's hold: to go on with that session, take it over if it is still open.", says: "take the session over", when: same },
  ],
  take_over: [
    { text: "A take-over of a session sent before this page locked was made.", says: "it was made before the lock" },
    { text: "The lock ended this page's hold: to go on with that session, take it over again if it is still open.", says: "take the session over", when: same },
  ],
};

const ENDS: readonly Operation[] = ["publish", "discard"];
const CHANGES = ["accept", "confirm", "remove", "remove_descriptor", "set"] as const satisfies readonly Operation[];
/** Those that a release can hold: a publish is one, and what went into a draft is in the one that another publishes of it. */
const PUBLISHES: readonly Operation[] = ["publish", ...CHANGES];

/** Whether the server lets this order be: a publish and a discard end their session, an operation holds the dataset while it
 * runs, one opening goes before the session it opens, and a release of the session's own needs the publish. */
function possible(operation: Operation, { event, session, release }: World): boolean {
  if (event === "running" && (release !== "none" || session !== (operation === "open" ? "none" : "the same"))) {
    return false;
  }
  if (heldBy({ event, session, release }) && (event !== "made" || !PUBLISHES.includes(operation))) {
    return false;
  }
  if (operation === "publish" && event === "made" && !heldBy({ event, session, release })) {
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

/** Whether the write can still be made: an opening whenever no session is open, as it is again once another's has ended, and
 * any other while its own session is open. */
const arrives = (operation: Operation, { event, session }: World): boolean => event !== "made" && (operation === "open" || session === "the same");

/** Whether something is so in some order that looks to the person as this one does. */
const mayBe = (operation: Operation, world: World, so: (other: World) => boolean): boolean =>
  worlds(operation).some((one) => one.session === world.session && one.release === world.release && so(one));

/** Whether what a sentence has a person believe or do is right in a world. */
function right({ says, text }: Sentence, operation: Operation, world: World): boolean {
  switch (says) {
    case "take the session over":
      return world.session === "the same";
    case "leave the other session":
      return world.session === "another's";
    case "it was made":
      return world.event === "made";
    case "it can no longer be made":
      return !arrives(operation, world) && world.event !== "made";
    case "its session has ended":
      return world.session !== "the same";
    case "the draft shows whether it was made":
      return world.session === "the same" && mayBe(operation, world, ({ event }) => event === "made");
    case "it may have been made before its session ended":
      return world.session !== "the same" && mayBe(operation, world, ({ event }) => event === "made");
    case "it was made and published, if nobody else's was":
      return world.event === "made" && world.release === "its own";
    case "it was accepted and published, or rejected":
      return heldBy(world) && (world.release === "its own" || REASONS.withdrawn.some((reason) => text.includes(reason)));
    case "it was not made, or is not in what was published":
      return world.release !== "its own" && whys(world).every((why) => REASONS[why].some((reason) => text.includes(reason)));
    case "look at what was published":
      return world.session !== "the same";
    case "it may still be made":
      return mayBe(operation, world, (one) => arrives(operation, one));
    // What is said of every order, before the person has looked.
    case "nothing is known":
    case "read the dataset":
    case "it was made before the lock":
      return true;
  }
}

/** What an order can end in: the write was made, can still be made, or can no longer be, as it can't once its session has ended
 * or, as the notice says with it, once that is taken over. */
const ENDINGS: readonly Says[] = ["it was made", "it may still be made", "it can no longer be made", "its session has ended", "take the session over", "it was made and published, if nobody else's was", "it was accepted and published, or rejected", "it was not made, or is not in what was published"];

const OPERATIONS = Object.keys(unlocked) as Operation[];
const joined = (sentences: readonly Sentence[]): string => sentences.map(({ text }) => text).join(" ");

/** What is wrong with a notice over every order of events: what it says that is not so, and the orders it has no answer for. */
function wrong(operation: Operation, notice: readonly Sentence[]): string[] {
  return worlds(operation).flatMap((world) => {
    const at = `${operation}: ${world.event}, session ${world.session}, release ${world.release}`;
    const spoken = notice.filter(({ when }) => when?.(world) === true);
    return [...spoken.filter((sentence) => !right(sentence, operation, world)).map(({ says }) => `${at}: ${says}`), ...(spoken.some(({ says }) => ENDINGS.includes(says)) ? [] : [`${at}: no answer`])];
  });
}

describe("what to do about a write of which nothing is known", () => {
  it("the orders are all there, but for those the server never gives", () => {
    const met = (operation: Operation): string[] => [...new Set(worlds(operation).map(({ event, session }) => `${event}, ${session}`))].sort();
    const ending = ["made, another's", "made, none", "not arrived, another's", "not arrived, none", "not arrived, the same", "running, the same"];
    expect(met("publish")).toEqual(ending);
    expect(met("discard")).toEqual(ending);
    for (const operation of CHANGES) {
      expect(met(operation)).toEqual([...ending, "made, the same"].sort());
    }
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
    for (const operation of ["open", "accept", "confirm", "remove", "remove_descriptor", "set", "take_over"] as const) {
      expect(LOCKED[operation].done, operation).toBe(joined(done[operation]));
      const said = worlds(operation).filter(({ event }) => event === "made").flatMap((world) => done[operation].filter((sentence) => sentence.when?.(world) === true && !right(sentence, operation, world)));
      expect(said, operation).toEqual([]);
    }
  });

  it("a rejection: over what became of the proposal, what the queue shows is told as it is, before a lock and after one", () => {
    const PROPOSALS = ["listed", "rejected", "accepted and published", "accepted, published and changed since", "accepted, published and withdrawn"] as const;
    const orders = EVENTS.flatMap((event) => PROPOSALS.map((proposal) => ({ event, proposal }))).filter(
      // A rejection that was made is why the proposal is gone; one that runs has not ended yet.
      ({ event, proposal }) => (event === "made" ? proposal === "rejected" : event === "not arrived" || proposal === "listed"),
    );
    expect(orders).toHaveLength(1 + 5 + 1);
    const notice = (at: string): readonly string[] => ["If it still lists the proposal, this was not made so far, and can still be.", "If it no longer lists the proposal, that was rejected, or accepted and published, by you or by another operator.", says(at)];
    const NEEDS = {
      listed: ["not made so far", "can still be"],
      rejected: ["was rejected"],
      "accepted and published": ["accepted and published", "says who stated"],
      "accepted, published and changed since": ["accepted and published", "unless that was changed after it"],
      "accepted, published and withdrawn": ["accepted and published", "the release that held it was withdrawn"],
    } as const satisfies Readonly<Record<(typeof PROPOSALS)[number], readonly string[]>>;
    for (const at of [BELOW, FIXED]) {
      for (const { event, proposal } of orders) {
        const spoken = proposal === "listed" ? notice(at).slice(0, 1) : notice(at).slice(1);
        for (const need of NEEDS[proposal]) {
          expect(spoken.join(" "), `${event}, ${proposal}`).toContain(need);
        }
        // Made is said of no proposal that is listed, and "can still be" of none that is gone.
        expect(spoken.join(" ").includes("can still be"), `${event}, ${proposal}`).toBe(proposal === "listed");
      }
    }
    const then = (at: string): string => notice(at).join(" ");
    expect(TOLD.reject.unknown).toBe(`Nothing is known of this: ${MADE_LATE} Read the queue again. ${then(BELOW)}`);
    expect(LOCKED.reject.interrupted).toBe(`A rejection was being sent when this page locked. Nothing is known of it: ${MADE_LATE} After unlocking, read the queue again. ${then(FIXED)}`);
    expect(LOCKED.reject.unknown).toBe(`Nothing is known of a rejection sent before this page locked: ${MADE_LATE} After unlocking, read the queue again. ${then(FIXED)}`);
  });

  it("every write is here; the orders of an import and of a re-import are their own, below", () => {
    expect(Object.keys(TOLD).sort()).toEqual([...OPERATIONS, "reject", "import_dataset", "reimport"].sort());
    expect(Object.keys(LOCKED).sort()).toEqual(Object.keys(TOLD).sort());
  });

  it("a publish's releases come before its session, before a lock and after one", () => {
    for (const text of [TOLD.publish.unknown, LOCKED.publish.interrupted, LOCKED.publish.unknown]) {
      expect(text.indexOf("look at its releases first")).toBeGreaterThan(0);
      expect(text.indexOf("look at its releases first")).toBeLessThan(text.indexOf("take that one over"));
    }
  });
});

/** A release that was there, with those after it: who made it, and whether it was withdrawn. */
interface Listed {
  readonly by: "an earlier one" | "the one to be replaced" | "this one" | "another's";
  readonly withdrawn: boolean;
}

/** An order of events of an import or a re-import: what became of it, and the releases that the dataset's list then shows. */
interface Order {
  readonly event: "not arrived" | "running" | "refused" | "published";
  readonly list: readonly Listed[];
}

const latestOf = ({ list }: Order): Listed | undefined => list.findLast(({ withdrawn }) => !withdrawn);

const LATEST = ["no dataset", "the same", "later", "earlier", "none"] as const;

/** What the latest release is to the one that was to be replaced: all that the notice has a person compare. Of an import, whether
 * the dataset is there, and has a release that stands. */
function latestIs(order: Order): (typeof LATEST)[number] {
  if (order.list.length === 0) {
    return "no dataset";
  }
  const by = latestOf(order)?.by;
  return by === undefined ? "none" : by === "an earlier one" ? "earlier" : by === "the one to be replaced" ? "the same" : "later";
}

/** What can come next: the server makes a release over the latest one alone, or of a dataset that is not there, one thing at a
 * time. */
function next(order: Order): readonly Order[] {
  const { event, list } = order;
  if (event === "running") {
    return [{ event: "refused", list }, { event: "published", list: [...list, { by: "this one", withdrawn: false }] }];
  }
  return [
    ...(event === "not arrived" ? [{ event: ["the same", "no dataset"].includes(latestIs(order)) ? "running" : "refused", list } as const] : []),
    { event, list: [...list, { by: "another's", withdrawn: false }] },
    ...list.flatMap((one, at) => (one.withdrawn ? [] : [{ event, list: list.with(at, { ...one, withdrawn: true }) }])),
  ];
}

/** Every order of up to five events that begins with one of these lists of releases. */
function orders(...lists: readonly (readonly Listed[])[]): readonly Order[] {
  let last: readonly Order[] = lists.map((list) => ({ event: "not arrived", list }));
  const found = [...last];
  for (let events = 0; events < 5; events += 1) {
    last = last.flatMap(next);
    found.push(...last);
  }
  return found;
}

/** What a clause says: the orders in which it is so, and of which events it then tells what became of the write. */
interface Clause {
  readonly so: (order: Order) => boolean;
  readonly tells: readonly Order["event"][];
}

/** A text on what may have become of a write, sentence by sentence, with the latest releases that each speaks of; its clauses; the
 * words that join them; the events that it has to tell; and its word before the file is sent again. */
interface Account {
  readonly orders: readonly Order[];
  readonly sentences: readonly (readonly [text: string, when: readonly (typeof LATEST)[number][]])[];
  readonly clauses: Readonly<Record<string, Clause>>;
  readonly joins: RegExp;
  readonly told: readonly Order["event"][];
  readonly before: string;
  /** Where it can be sent again once a release of it was withdrawn. */
  readonly resent: (typeof LATEST)[number];
}

const EVERY = ["not arrived", "running", "refused", "published"] as const satisfies readonly Order["event"][];
const event = (...events: readonly Order["event"][]): Clause => ({ so: (order) => events.includes(order.event), tells: events });
const own = ({ list }: Order): boolean => list.some(({ by, withdrawn }) => by === "this one" && withdrawn);
const withdrawnSince: Clause = { so: own, tells: ["published"] };
/** What is so besides, and tells nothing of what became of the write. */
const besides = (so: Clause["so"]): Clause => ({ so, tells: [] });
const byAnother: Clause = { so: (order) => latestOf(order)?.by === "another's", tells: ["not arrived", "refused"] };

const FIRST: Listed = { by: "the one to be replaced", withdrawn: false };
const AGAIN: Account = {
  // Of a dataset with one release, and of one with two.
  orders: orders([FIRST], [{ by: "an earlier one", withdrawn: false }, FIRST]),
  sentences: [
    ["If it is the same, this may still be running, or have been refused, or never have arrived; or it was published and has been withdrawn since, which the dataset's list of releases shows.", ["the same"]],
    ["Look there before you send the file again: what was withdrawn would be published again.", ["the same"]],
    ["The server refuses it while one runs, and where nothing would change.", ["the same"]],
    ["If it is a later one, this one may have been published, or another operator's.", ["later"]],
    ["If it is an earlier one, or there is none, that release was withdrawn since, and this one may have been published before that and withdrawn too.", ["earlier", "none"]],
  ],
  clauses: {
    "may still be running": event("running"),
    "have been refused": event("refused"),
    "never have arrived": event("not arrived"),
    "it was published and has been withdrawn since": withdrawnSince,
    "which the dataset's list of releases shows": besides(own),
    "Look there before you send the file again": besides(own),
    "what was withdrawn would be published again": besides(own),
    "The server refuses it while one runs": besides(({ event: now }) => now === "running"),
    "where nothing would change": besides(({ event: now }) => now === "refused"),
    "this one may have been published before that and withdrawn too": withdrawnSince,
    "this one may have been published, ": event("published"),
    "another operator's": byAnother,
    "that release was withdrawn since": { so: ({ list }) => list.some(({ by, withdrawn }) => by === FIRST.by && withdrawn), tells: ["not arrived", "refused"] },
  },
  joins: /^(?:if|it|is|the|same|this|or|a|later|one|an|earlier|there|none|and)$/iu,
  told: EVERY,
  before: "before you send the file again: what was withdrawn would be published again",
  resent: "the same",
};
const IMPORTS: Account = {
  orders: orders([]),
  sentences: [
    ["It may still be running, and its release can appear later: that none is there yet does not say that it failed.", ["no dataset"]],
    ["Read the datasets before you import again, and do not import the file under another id until this is settled.", ["no dataset"]],
    ["A new release there may also be another operator's.", ["later"]],
    ["If the dataset is there and every release of it was withdrawn, this import may have published one of them: do not import the file again, under any id, before you know why.", ["none"]],
  ],
  clauses: {
    "It may still be running": event("running"),
    "its release can appear later": event("not arrived", "running"),
    "that none is there yet does not say that it failed": besides(({ event: now }) => now === "running"),
    "Read the datasets before you import again": besides(() => true),
    "do not import the file under another id until this is settled": besides(({ event: now }) => now === "running" || now === "not arrived"),
    "A new release there": event("published"),
    "another operator's": byAnother,
    "If the dataset is there and every release of it was withdrawn": besides(({ list }) => list.length > 0 && list.every(({ withdrawn }) => withdrawn)),
    "this import may have published one of them": withdrawnSince,
    "do not import the file again, under any id, before you know why": besides(own),
  },
  joins: /^(?:and|may|also|be)$/iu,
  // That it may have been refused, or not have arrived, is what "nothing is known" says before it.
  told: ["running", "published"],
  before: "do not import the file again, under any id, before you know why",
  resent: "none",
};

/** What is wrong with an account: a clause of which nothing here says when it is so, an order of which it does not tell what became
 * of the write, something it says that is so in none of the orders it speaks of, and a file that it lets be sent again, where a
 * release of it was withdrawn, with no word of that. */
function wrongly({ orders: all, sentences: texts, clauses, joins, told, before, resent }: Account): readonly string[] {
  const strange = texts.flatMap(([text]) => {
    const left = Object.keys(clauses).reduce((rest, words) => rest.replace(words, " "), text);
    return left.split(/[\s,;:.]+/u).some((word) => word !== "" && !joins.test(word)) ? [`not known when it is so: ${text}`] : [];
  });
  return [
    ...strange,
    ...LATEST.flatMap((latest) => {
      const text = texts.filter(([, when]) => when.includes(latest)).map(([one]) => one).join(" ");
      const said = Object.entries(clauses).filter(([words]) => text.includes(words));
      const here = all.filter((order) => latestIs(order) === latest);
      const unsaid = here.filter((order) => told.includes(order.event) && !said.some(([, { so, tells }]) => so(order) && tells.includes(order.event)));
      // Of an import, under another id; of a re-import, over the release that is the latest once more.
      const again = here.some(own) && latest === resent;
      return [
        ...new Set(unsaid.map((order) => `${latest}: ${order.event}, and not told`)),
        ...said.filter(([, { so }]) => !here.some(so)).map(([words]) => `${latest}: "${words}" is never so`),
        ...(again && !text.includes(before) ? [`${latest}: sent again with no word of the withdrawal`] : []),
      ];
    }),
  ];
}

describe("what may have become of an import or a re-import of which nothing is known (D473, D475)", () => {
  it("the orders: each event with each latest release, but for those the server never gives", () => {
    const found = (all: readonly Order[]): readonly string[] => [...new Set(all.map((order) => `${order.event}, ${latestIs(order)}`))].sort();
    const but = (latest: readonly string[], ...never: readonly string[]): readonly string[] =>
      EVERY.flatMap((one) => latest.map((is) => `${one}, ${is}`)).filter((one) => !never.includes(one)).sort();
    expect(found(AGAIN.orders)).toEqual(but(["the same", "later", "earlier", "none"], "running, earlier", "running, later", "running, none"));
    expect(found(IMPORTS.orders)).toEqual(but(["no dataset", "later", "none"], "published, no dataset", "running, later", "running, none"));
  });

  it("in every order a person is told what it may have come to, and nothing that it cannot have, before a lock and after one", () => {
    expect([wrongly(AGAIN), wrongly(IMPORTS)]).toEqual([[], []]);
    const whole = ({ sentences: texts }: Account): string => texts.map(([text]) => text).join(" ");
    const [comparison, settle] = [whole(AGAIN), whole(IMPORTS)];
    const AFTER = "Read the dataset after unlocking, and compare its latest release with the one that was latest when you sent this.";
    expect([TOLD.reimport.unknown, LOCKED.reimport.interrupted, LOCKED.reimport.unknown]).toEqual([
      `Nothing is known of this re-import. Read the dataset again, and compare its latest release with the one that was to be replaced, named below. ${comparison}`,
      `A re-import was out when the page locked, and nothing is known of it. ${AFTER} ${comparison}`,
      `Nothing is known of a re-import sent before this page locked. ${AFTER} ${comparison}`,
    ]);
    expect([TOLD.import_dataset.unknown, LOCKED.import_dataset.interrupted, LOCKED.import_dataset.unknown]).toEqual([
      `Nothing is known of this import. ${settle}`,
      `An import was out when the page locked. ${settle}`,
      `Nothing is known of an import sent before this page locked. ${settle}`,
    ]);
  });

  it("a clause of which nothing says when it is so is found, whatever it says", () => {
    const by = (from: string, to: string): readonly string[] => wrongly({ ...AGAIN, sentences: AGAIN.sentences.map(([text, when]) => [text.replace(from, to), when]) });
    const refuses = "The server refuses it then, and publishes nothing.";
    expect(by("The server refuses it while one runs, and where nothing would change.", refuses)).toEqual([`not known when it is so: ${refuses}`]);
    expect(by("published again.", "published again. It can be sent.")).toHaveLength(1);
    expect(by("or another operator's.", "or another operator's. This one was not refused.")).toHaveLength(1);
  });

  it("each thing that it may have come to is found missing, if it is left out, and so is the word before it is sent again", () => {
    const put = (account: Account, words: string, by = ""): Account => ({ ...account, sentences: account.sentences.map(([text, when]) => [text.replace(words, by), when]) });
    const without = (words: string): Account => put(AGAIN, words);
    expect(wrongly(without("; or it was published and has been withdrawn since"))).toEqual(["the same: published, and not told"]);
    expect(wrongly(without("or never have arrived"))).toEqual(["the same: not arrived, and not told"]);
    expect(wrongly(without(", or have been refused"))).toEqual(["the same: refused, and not told"]);
    expect(wrongly(without("this may still be running"))).toEqual(["the same: running, and not told"]);
    expect(wrongly(without("this one may have been published, "))).toEqual(["later: published, and not told"]);
    expect(wrongly(without("or another operator's"))).toEqual(["later: not arrived, and not told", "later: refused, and not told"]);
    expect(wrongly(without("and this one may have been published before that and withdrawn too"))).toEqual(["earlier: published, and not told", "none: published, and not told"]);
    expect(wrongly({ ...AGAIN, sentences: AGAIN.sentences.filter((_one, at) => at !== 1) })).toEqual(["the same: sent again with no word of the withdrawal"]);
    expect(wrongly(put(IMPORTS, "It may still be running, and its release can appear later: "))).toEqual(["no dataset: running, and not told"]);
    expect(wrongly(put(IMPORTS, "this import may have published one of them: "))).toEqual(["none: published, and not told"]);
    expect(wrongly(put(IMPORTS, "do not import the file again, under any id, before you know why"))).toEqual(["none: sent again with no word of the withdrawal"]);
    expect(wrongly(put(IMPORTS, "A new release there may also be", "A release there is"))).not.toEqual([]);
  });
});

/** What a write into a draft came to, and its session with it: every order, by name, that the server lets be. While it runs it
 * holds the dataset, so its session is open. */
const FATES = {
  "made; its session is open": { event: "made", session: "the same", release: "none" },
  "made; ended by a publish": { event: "made", session: "none", release: "its own" },
  "made; ended by a discard": { event: "made", session: "none", release: "none" },
  "made; published, and another's session is open": { event: "made", session: "another's", release: "its own" },
  "made; discarded, and another's session is open": { event: "made", session: "another's", release: "none" },
  "made; published, then withdrawn": { event: "made", session: "none", release: "its own, withdrawn" },
  "made; published, then withdrawn, and another's session is open": { event: "made", session: "another's", release: "its own, withdrawn" },
  "not made; its session is open": { event: "not arrived", session: "the same", release: "none" },
  "not made; ended by a publish": { event: "not arrived", session: "none", release: "another's" },
  "not made; ended by a discard": { event: "not arrived", session: "none", release: "none" },
  "not made; published, and another's session is open": { event: "not arrived", session: "another's", release: "another's" },
  "not made; discarded, and another's session is open": { event: "not arrived", session: "another's", release: "none" },
  "still running; its session is open": { event: "running", session: "the same", release: "none" },
} as const satisfies Readonly<Record<string, World>>;

/** What a person has to be told in each, in this order, once they looked: written by hand, one by one, and never taken from the
 * sentences. In the first seven it was made, and nothing there may let them believe that it was not; where the draft was
 * published they are to find it in the release, and where it was discarded nothing of it is left to find, so that they cannot
 * tell it from one that was not made, and are told both. Where that release was withdrawn since, the latest one has nothing of it
 * either, and that too is said. */
const TOLD_OF: Readonly<Record<keyof typeof FATES, readonly Says[]>> = {
  "made; its session is open": ["take the session over", "the draft shows whether it was made"],
  "made; ended by a publish": ["it may have been made before its session ended", "look at what was published", "it was made and published, if nobody else's was"],
  "made; ended by a discard": ["it may have been made before its session ended", "look at what was published", "it was not made, or is not in what was published"],
  "made; published, and another's session is open": ["it may have been made before its session ended", "look at what was published", "it was made and published, if nobody else's was", "leave the other session"],
  "made; discarded, and another's session is open": ["it may have been made before its session ended", "look at what was published", "it was not made, or is not in what was published", "leave the other session"],
  "made; published, then withdrawn": ["it may have been made before its session ended", "look at what was published", "it was not made, or is not in what was published"],
  "made; published, then withdrawn, and another's session is open": ["it may have been made before its session ended", "look at what was published", "it was not made, or is not in what was published", "leave the other session"],
  "not made; its session is open": ["take the session over", "the draft shows whether it was made"],
  "not made; ended by a publish": ["it may have been made before its session ended", "look at what was published", "it was not made, or is not in what was published"],
  "not made; ended by a discard": ["it may have been made before its session ended", "look at what was published", "it was not made, or is not in what was published"],
  "not made; published, and another's session is open": ["it may have been made before its session ended", "look at what was published", "it was not made, or is not in what was published", "leave the other session"],
  "not made; discarded, and another's session is open": ["it may have been made before its session ended", "look at what was published", "it was not made, or is not in what was published", "leave the other session"],
  "still running; its session is open": ["take the session over", "the draft shows whether it was made"],
};

/** An accept is looked for in the queue, which has the proposal no more once a release held it, whatever became of that
 * release: so a person is told otherwise in these, by hand too. */
const TOLD_OF_AN_ACCEPT: Readonly<Partial<Record<keyof typeof FATES, readonly Says[]>>> = {
  "made; ended by a publish": ["it may have been made before its session ended", "look at what was published", "it was accepted and published, or rejected"],
  "made; published, and another's session is open": ["it may have been made before its session ended", "look at what was published", "it was accepted and published, or rejected", "leave the other session"],
  "made; published, then withdrawn": ["it may have been made before its session ended", "look at what was published", "it was accepted and published, or rejected"],
  "made; published, then withdrawn, and another's session is open": ["it may have been made before its session ended", "look at what was published", "it was accepted and published, or rejected", "leave the other session"],
};

/** The orders in which a notice tells a person anything else than what is written by hand for it. */
const misleads = (operation: (typeof CHANGES)[number], notice: readonly Sentence[]): readonly string[] =>
  Object.entries(FATES).flatMap(([name, world]) => {
    const spoken = notice.filter(({ when }) => when?.(world) === true).map(({ says }) => says);
    return JSON.stringify(spoken) === JSON.stringify((operation === "accept" ? TOLD_OF_AN_ACCEPT[name as keyof typeof FATES] : undefined) ?? TOLD_OF[name as keyof typeof FATES]) ? [] : [name];
  });

/** What the notices of the first three ended in before, and what one of a change (D483) would: of a write that was made and published too. */
const BEFORE: Readonly<Record<(typeof CHANGES)[number], string>> = {
  accept: "If that session is no longer open, it has ended, and this accept can no longer be made: the queue says whether the proposal is still open.",
  confirm: "If that session is no longer open, it has ended, and this confirmation can no longer be made.",
  remove: "If that session is no longer open, it has ended, and this removal can no longer be made.",
  remove_descriptor: "If that session is no longer open, it has ended, and this removal can no longer be made.",
  set: "If that session is no longer open, it has ended, and this change can no longer be made.",
};

describe("a write into a draft of which nothing is known, and what became of its session (D466, D481, D483)", () => {
  it("every order is among those that are gone through above, and none is left out but by what another's release is", () => {
    const seen = ({ event, session, release }: World): string => `${event}, ${session}, ${release === "another's" ? "none" : release}`;
    for (const operation of CHANGES) {
      expect([...new Set(worlds(operation).map(seen))].sort()).toEqual([...new Set(Object.values(FATES).map(seen))].sort());
    }
  });

  it("in each, a person is told what is written by hand for it, before a lock and after one", () => {
    for (const operation of CHANGES) {
      for (const notice of [unlocked[operation], locked[operation]]) {
        expect(misleads(operation, notice), operation).toEqual([]);
      }
    }
  });

  it("the words that let a person believe that one that was made was not are found wrong, in both ways", () => {
    for (const operation of CHANGES) {
      for (const notice of [unlocked[operation], locked[operation]]) {
        const old = [...notice.filter(({ when }) => when !== over && when?.(FATES["made; ended by a publish"]) !== true && when?.(FATES["made; ended by a discard"]) !== true), { text: BEFORE[operation], says: "it can no longer be made", when: over } as const];
        expect(misleads(operation, old)).toEqual(Object.keys(FATES).filter((name) => !name.endsWith("its session is open")));
        expect(wrong(operation, old).filter((at) => at.includes(": made"))).toEqual(expect.arrayContaining([`${operation}: made, session none, release its own: it can no longer be made`]));
        expect([TOLD[operation].unknown, LOCKED[operation].interrupted, LOCKED[operation].unknown].filter((text) => text.includes(BEFORE[operation]))).toEqual([]);
      }
    }
  });

  it("each thing that can be why the latest release has nothing of it is found missing, if it is left out", () => {
    for (const operation of CHANGES) {
      for (const notice of [unlocked[operation], locked[operation]]) {
        for (const reason of Object.values(REASONS).flat().filter((one) => joined(notice).includes(one))) {
          const without = notice.map((sentence) => ({ ...sentence, text: sentence.text.replace(reason, "") }));
          expect(wrong(operation, without), `${operation}: ${reason}`).not.toEqual([]);
        }
      }
    }
  });
});

/** The refusals that the server gives each write of a page while another operator's session is open. */
type Refused = Readonly<Record<string, Readonly<Record<string, { readonly refusals: readonly { readonly message: readonly { readonly text?: string; readonly data?: string }[] }[] }>>>>;
const REFUSED = JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/session-refusals.json"), "utf8")) as Refused;

/** Words that have a person take a session over or end one, the commands that do among them. */
const TAKES = /\btak(?:e|es|ing) (?:(?:it|that|this|one|the|a|an|open|curation|session) )*over\b|\bcan be taken over\b|\b(?:publish|discard|end) (?:it|that one|the (?:open )?session)\b|\btake-over\b|\bsession (?:publish|discard)\b/i;
/** What ties such a sentence to a session: the one the write, the reading or the notice is of, and that it is still open. */
const TIED = /^If (?:this|that) session is still open|[;,] if (?:this|that) session is still open|[;:] if this session is still open|^If the session (?:with the number below|you \w+(?: \w+)*) is still open|^If there is none, and the session (?:with the number below|you published from) is still open|^A session shown there under your name|: to go on with that session, take it over (?:again )?if it is still open/;
const AGAINST = /this notice is no reason to take/;

/** The others that have such words: each module that holds one, once for each time, and why it sends nobody anywhere. The
 * same words in another module, or a second time in one, are not among them. */
const STATES = "says what became of a take-over, or why there was none, and not to make one";
const OF_A_WAY = "a command of a way, which begins with `aibi status` and says to go on only while its session is the one open";
const KNOWN: Readonly<Record<string, readonly [where: string, why: string]>> = {
  "To try again, read the dataset again and what the draft changes, and discard it from there.": ["Fate.tsx, Fate.tsx", "offered there only while this page holds the session"],
  "To try again, read the dataset again and what the draft changes, and publish it from there.": ["Fate.tsx, Fate.tsx", "offered there only while this page holds the session"],
  "If it is no longer open, it has ended, and there is nothing to take over.": ["Fate.tsx, LockedFate.tsx, LockedFate.tsx", "says that nothing is"],
  "Take over the session": ["Session.tsx", "a button beside who opened it, before its confirmation"],
  "Take over this session": ["Sure.tsx", "the confirmation's button, below who opened it"],
  "Discard the session and its draft": ["Session.tsx", "a button of the page that holds it"],
  "This page cannot show all of what taking this session over asserts, so it does not offer it.": ["Session.tsx", "says why it is not offered"],
  "This page does not hold this session, so it cannot discard it.": ["Session.tsx", "says why it is not offered"],
  "Whoever holds the session now can no longer change, publish or discard it.": ["Sure.tsx", "what a take-over does to them, before its button"],
  "Send the file, import it and publish it": ["Sure.tsx", "the button of an import"],
  "Send the file and publish it as the next release": ["Sure.tsx", "the button of a re-import"],
  "The take-over is being sent.": ["Fate.tsx, Sure.tsx", STATES],
  "No answer has come in 45 seconds, and nothing is known of this take-over yet.": ["Fate.tsx", STATES],
  "Forgetting the token ends the wait: nothing is known of the take-over then, and the dataset has to be read again after unlocking.": ["Fate.tsx", STATES],
  "The server refused this take-over, so it was not made.": ["Fate.tsx", STATES],
  "The server refused this take-over, so it was not made: the session or its draft is no longer the one this page showed, or no session is open.": ["Fate.tsx", STATES],
  "The take-over was not made: the server refused this page's request before it did anything.": ["Fate.tsx", STATES],
  "Take-over of the session": ["Fate.tsx", "the title of its notice"],
  "A take-over of a session was being sent when this page locked.": ["LockedFate.tsx", STATES],
  "Nothing is known of a take-over of a session sent before this page locked: after unlocking, read the dataset again.": ["LockedFate.tsx", STATES],
  "A take-over of a session sent before this page locked was made.": ["LockedFate.tsx", STATES],
  "The server refused a take-over of a session sent before this page locked, so it was not made.": ["LockedFate.tsx", STATES],
  "The server refused a take-over sent before this page locked: the session or its draft was no longer the one this page showed, or no session was open.": ["LockedFate.tsx", STATES],
  "A take-over of a session was not made: the server refused this page's request before it did anything.": ["LockedFate.tsx", STATES],
  "A take-over of a session was not sent: this page locked first.": ["LockedFate.tsx", STATES],
  "A take-over was sent from this reading of the dataset already.": ["Session.tsx", STATES],
  "Not sent: a take-over was sent from this reading of the dataset already.": ["Sure.tsx", STATES],
  "aibi session take-over": ["Ways.tsx, Ways.tsx, Ways.tsx, Ways.tsx, Ways.tsx", OF_A_WAY],
  "aibi session discard": ["Ways.tsx", OF_A_WAY],
  "aibi session publish": ["Ways.tsx", OF_A_WAY],
  ": the second takes over whichever is open.": ["Ways.tsx", "why the way says to go on only while the session with the number is the one open"],
  "The take-over ends this page's hold.": ["Ways.tsx", "what the way's take-over does to this page"],
};

const sentences = (text: string): readonly string[] => text.split(/(?<=\.) (?=[A-Z])/);
/** The sentences of a text that send a person to a session without saying that it is the one this is about. */
const loose = (text: string): readonly string[] => sentences(text).filter((one) => TAKES.test(one) && !TIED.test(one) && !AGAINST.test(one) && !Object.hasOwn(KNOWN, one));

/** Every string of a module, but its comments. */
function strings(file: string): readonly string[] {
  const found: string[] = [];
  const walk = (node: ts.Node): void => {
    if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node) || ts.isJsxText(node) || ts.isTemplateHead(node) || ts.isTemplateMiddle(node) || ts.isTemplateTail(node)) {
      found.push(node.text);
    }
    node.forEachChild(walk);
  };
  walk(ts.createSourceFile(file, readFileSync(file, "utf8"), ts.ScriptTarget.ESNext, true, ts.ScriptKind.TSX));
  return found;
}

describe("whose session a person is sent to", () => {
  it("the notice of a write that was refused while another's session is open says whose it is and since when, and sends nobody to it", () => {
    const { import_dataset, reject } = TOLD;
    const told: Readonly<Record<string, Readonly<Record<"refused" | "gone", string>>>> = { ...TOLD, import_dataset, reject };
    expect(Object.keys(REFUSED).sort()).toEqual(Object.keys(TOLD).sort());
    for (const [operation, worlds] of Object.entries(REFUSED)) {
      expect(Object.keys(worlds).sort(), operation).toEqual(["ended", "none", "taken over"]);
      for (const [world, { refusals }] of Object.entries(worlds)) {
        const server = refusals.flatMap(({ message }) => message.map((part) => part.text ?? part.data ?? "")).join("");
        expect(server, `${operation}, ${world}`).toMatch(/^Curation session \d+ is open on the dataset, opened by operator:(?:Ada Lovelace|Bea Example) at 2026-/);
        expect(server, `${operation}, ${world}`).toContain("It may be a colleague's, with work in it that is not published.");
        for (const said of [told[operation]?.refused ?? "none", told[operation]?.gone ?? "none", server, OWN]) {
          expect(loose(said), `${operation}, ${world}`).toEqual([]);
        }
      }
    }
  });

  it("no sentence of the operator's screens has a person take a session over, or end one, but the one it is about, while it is open", () => {
    const root = path.join(import.meta.dirname, "../../src/operator");
    const files = readdirSync(root).filter((name) => /\.tsx?$/.test(name));
    expect(files.length).toBeGreaterThan(15);
    const all = files.flatMap((name) => strings(path.join(root, name)).flatMap((text) => sentences(text)).map((said) => ({ name, said })));
    expect(all.flatMap(({ said }) => loose(said))).toEqual([]);
    const where = (known: string): string => all.filter(({ said }) => said === known).map(({ name }) => name).sort().join(", ");
    expect(Object.fromEntries(Object.keys(KNOWN).map((known) => [known, where(known)]))).toEqual(Object.fromEntries(Object.entries(KNOWN).map(([known, [at]]) => [known, at])));
  });

  it("a way to the command line takes over whichever session is open, so it begins by showing which is, and goes on only for the one it is of", () => {
    const taking = Object.entries(CLI_WAYS).filter(([, commands]) => commands.some((command) => TAKES.test(command)));
    expect(taking.map(([to]) => to).sort()).toEqual(["accept", "change", "discard", "publish", "put"]);
    for (const [to, commands] of taking) {
      expect(commands.slice(0, 2), to).toEqual(["aibi status", "aibi session take-over"]);
    }
    expect(`${WAYS.first} 3${WAYS.whichever} ${WAYS.ends}`).toBe("The first shows which session is open. Go on only if it is still the one with the number 3: the second takes over whichever is open. The take-over ends this page's hold.");
    expect([WAYS.printed, WAYS.printedHidden, WAYS.shown].map((text) => text.slice(0, 15))).toEqual(["The third lists", "The third lists", "The third lists"]);
  });

  it("the words that did are met", () => {
    for (const old of [
      "A curation session is open on the dataset: take it over, publish or discard it",
      "Curation session 3 is open on the dataset; publish or discard it first",
      "To accept a proposal, take the open session over first, on this dataset's own page.",
      "Read the dataset again, and take the session over from there.",
      "Read the dataset again; if this page does not hold the session then, it can be taken over from there.",
      "`aibi session take-over d` continues from it",
      "Run aibi session take-over, then aibi session discard.",
      "session take-over",
      "Give session publish.",
    ]) {
      expect(loose(old), old).toHaveLength(1);
    }
  });
});
