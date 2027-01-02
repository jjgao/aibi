/**
 * The confirmation of a write (D464; row R80): all of what a prepared write would do, in the order it gives
 * it, and only then the button that sends it; sent once, by a press; said to be out while it is, closed at
 * its end; and not confirmed by what was pressed for another write.
 *
 * Mutants: an item or a group left out, or shown after the button; the button given again while the write is
 * out; `onClose` told that a cancelled write was sent, or called for one that was not; a write put in the
 * place of another that keeps its state; a reason not said, or left from the press before; the button's focus
 * lost after one; a part with no name, or another's; a box that names another item than it holds; the evidence
 * in its line; a word of what happened given to another change; a sentence left out of what a take-over or a
 * discard does, or of what is told of either, before a lock or once the page has locked.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import type { Group, Item, Prepared } from "../../src/api/writes";
import { boxText } from "../../src/api/box";
import { OPERATOR_VOCABULARIES } from "../../src/api/generated/operator-shapes";
import { fates } from "../../src/api/writes";
import { wholeJson, wholeText } from "../../src/api/text";
import { NO_ACCEPT } from "../../src/operator/Accept";
import { BEHIND, TOLD } from "../../src/operator/Fate";
import { TOLD as LOCKED } from "../../src/operator/LockedFate";
import { NO_OPEN } from "../../src/operator/Open";
import { NO_DISCARD, NO_TAKE_OVER } from "../../src/operator/Session";
import { ACTIONS, LABELS, SAID, Sure, TITLES, UNSENT, WORDS } from "../../src/operator/Sure";
import { bare, boxed, buttons, press, proposal, queueJson, queueOf, ready, REJECTED, reply, said, server, settle } from "./operator-support";
import { render } from "./render";

const SEND = ACTIONS.reject.send;

/** A whole value, which the test requires there to be. */
function held<T>(whole: T | null): T {
  if (whole === null) {
    throw new Error("not whole");
  }
  return whole;
}

/** Where, in the words of a tree, each of these stands, in order: each after the one before it. */
function inOrder(text: string, parts: readonly string[]): void {
  let from = 0;
  for (const part of parts) {
    const at = text.indexOf(bare(part), from);
    expect(at, `${part.slice(0, 60)} after ${String(from)}`).toBeGreaterThanOrEqual(0);
    from = at + bare(part).length;
  }
}

/**
 * What a person must be told of a take-over, a discard, an opening, an accept, a publish and a withdrawal, as D463, D465 to D468, D479 and D490 have it,
 * each sentence with what it is for: written from the rows, and never from the tables it holds. A word or a sentence changed there is
 * changed here by hand, with the row.
 */
const MUST = {
  /** What happened to a member, of the draft against the release (D463's five, each its own). */
  happened: {
    added: "added", // The draft has it, and the release has not.
    removed: "removed", // The release has it, and the draft has not.
    changed: "its value is changed",
    curation: "its value is the same, and its curation entry is not",
    tombstone: "nothing but its tombstone differs",
  },
  effects: {
    "takes-over": [
      "Whoever holds the session now can no longer change, publish or discard it.",
      "The draft stays as it is.",
      "If this page locks, is closed or is reloaded, it loses its hold and the session stays open.",
    ],
    ends: [
      "The session ends.",
      "The draft is never published, and its contents are deleted.",
      "The audit trail keeps that it was changed, and where.",
      "This cannot be undone.",
      // After a discard the accepted proposals are open again, and nothing else that is not listed is lost (D463).
      "The proposals accepted in it stay open, and nothing else that is not listed here is lost.",
    ],
    opens: [
      "A curation session is opened, and this page holds it.",
      "Its draft starts as a copy of this release, which does not change.",
      // D462: what every operator of the dataset waits for.
      "Until the session ends, imports, re-imports, withdrawals and erasures of this dataset are refused.",
      "If this page locks, is closed or is reloaded, it loses its hold and the session stays open: it has to be taken over to go on.",
    ],
    // §12.3: a draft is read by who asks for it, and by no one else.
    readers: ["Readers see the draft only if they ask for it (as @draft, or by its hash), from now until the session ends."],
    accepts: [
      "This is written into the session's draft, and nowhere else: the published release does not change.",
      "The proposal is marked accepted when the session is published, if the draft still holds it; if the session is discarded, the proposal stays open.",
    ],
    "accepts-nothing": ["The proposal is marked accepted only if the session is published, which needs a draft that differs from its release."],
    asserts: ["Each value written is recorded as asserted, under the name below, at the time the server writes it: the time shown for it above is that of this reading."],
    // A preview runs neither the build nor the packs' validators (D466).
    "may-refuse": ["The server checks the data, and runs the packs' checks, when this is sent, and may still refuse it.", "If it refuses, the draft stays as it is."],
    "evidence-not-written": ["The accept writes neither the proposal's evidence nor its proposer into the draft."],
    // The next four are D466's lists and flags: each pair, where it names something and where it does not.
    "removes-some": ["This takes something out of the draft.", "What it takes out is listed first."],
    "holds-it": ["The draft holds this already: no descriptor of it changes."],
    rebuilds: ["The cells of these tables are read again from their source.", "Their values, missing cells and statistics may change:"],
    "no-rebuilds": ["The cells of no table are read again."],
    "counts-again": ["The statistics of these tables are counted again, and which columns show their values may change:"],
    "no-counts": ["The statistics of no other table are counted again."],
    "report-may": ["The import report may change: a note on a column's declared assumption is written, dropped or counted again."],
    "report-same": ["The import report does not change."],
    "other-may": ["The coverage of a table that an importer reshaped may be checked again, and a digest of what that check reads, which the draft keeps, may change."],
    "other-same": ["Nothing else of the draft changes."],
    "others-stay": ["The draft holds the ones it holds now, and no other."],
    "others-change": ["Which of them the draft holds changes.", "A publish marks accepted the ones the draft holds then; one that it does not hold is open again."],
    // What a publish does (D463, D468, D479).
    publishes: [
      "The draft becomes the dataset's next release at once, under the next label, which the server gives.",
      "Readers who name no release are served it from then on.",
      "The release the session was opened from stays published for whoever names it.",
      "The session ends.",
    ],
    "marks-accepted": [
      "The proposals accepted in it, all of them listed above, are marked accepted.",
      "None of them can be opened again.",
    ],
    "marks-none": ["No proposal is marked accepted."],
    "others-stale": [
      "Every other open proposal stays open.",
      "It is then listed as not made against the latest published release, unless it was made against the same contents or its proposer makes it again.",
      "One that changes a field of a descriptor which this draft removes, or removes that descriptor, can then only be rejected, unless the descriptor is put back first; one that proposes the whole descriptor can still be accepted, and would put it back.",
    ],
    "proposers-run": ["The packs' proposers run once it is published, before the server answers, and may add proposals to the queue."],
    "not-undone": [
      "This cannot be undone.",
      "The release can be withdrawn afterwards, from the dataset's own page here or from the command line (aibi withdraw): readers who name no release are then served the latest one that is still published.",
      "What was read before a withdrawal stays read.",
    ],
    "publish-may-refuse": [
      "The server may still refuse this when it is sent.",
      "If it refuses, nothing is published and the draft stays as it is.",
    ],
    // What a withdrawal does, and what readers are served after it (D490).
    "withdraw-sides": [
      "Before is this release, the latest published one.",
      "After is the one served next, which readers who name no release are then served.",
    ],
    "withdraw-tables-on": [
      "These tables are served again:",
    ],
    "withdraw-tables-off": [
      "These tables are served no longer:",
    ],
    "withdraw-tables-otherwise": [
      "The rows of these tables are stored otherwise; the release served next may have rows, columns or values that this one has not:",
    ],
    "withdraw-words": [
      "What is said of these differs, or one of the two releases alone has them: a label, a definition, a description, terms of use, a type or another field, a setting named above, or who stated a thing and whether it is confirmed.",
      "Readers are then served what the release served next says, also where that was corrected or taken out since:",
    ],
    "withdraw-notes": [
      "The curation queue then takes its notes of the import from the release served next, and may list some that it does not list for this one.",
      "A note may give the name of a source that was skipped, or a name that a table or a column had in it.",
    ],
    withdraws: [
      "Every label of this release is withdrawn.",
      "Whoever names it then is refused, and its data is deleted, but for what another published release has too.",
    ],
    "withdraw-final": [
      "This cannot be undone, and this release is never published again: a re-import that would give the same one is refused.",
      "What was read before stays read.",
    ],
    "withdraw-next": [
      "The next session starts from the release served next, and a re-import carries over what that one says.",
    ],
    "withdraw-none": [
      "No release is left.",
      "An import under this id starts anew, without the curation and the settings of the releases before, from the command line alone (aibi import --after-withdrawal).",
    ],
    "withdraw-others": [
      "The other published releases keep their data and their settings.",
      "Where a table is withheld, a later one may list fewer notes of its import.",
    ],
    "withdraw-erases-none": [
      "This erases nobody: uploads, proposals and the log stay.",
      "If somebody is to be erased, do not withdraw first: an erasure (aibi erase) finds their rows, and what else names them, in the releases that are published, and withdraws those that hold them.",
      "It is refused while the latest one holds them: re-import from a source without them before it.",
      "Of a release withdrawn before, only the key that is given can be looked for (aibi erase --redact-only).",
    ],
    "curation-replaced": ["its value stays; who stated it, when and on what evidence is replaced"],
    "curation-given": ["its value stays; it has no curation entry now, and is given one"],
  },
  /** After a lock: the operation and its state in fixed words, with what to do where nothing is known. */
  locked: {
    withdraw: {
      interrupted: [
        "A withdrawal of a release was being sent when this page locked.",
        "Nothing is known of it: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the release is withdrawn there, nothing is left to do: this request did it, or another.",
        "If it is published there, it can be withdrawn again from there, which is safe: once a release of the dataset was published or withdrawn, this request withdraws nothing more.",
      ],
      unknown: [
        "Nothing is known of a withdrawal of a release sent before this page locked: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the release is withdrawn there, nothing is left to do: this request did it, or another.",
        "If it is published there, it can be withdrawn again from there, which is safe: once a release of the dataset was published or withdrawn, this request withdraws nothing more.",
      ],
      done: [
        "A withdrawal of a release sent before this page locked was made: the release is withdrawn, with every label it had.",
      ],
      refused: [
        "The server refused a withdrawal of a release sent before this page locked, so that request withdrew nothing.",
      ],
      gone: [
        "The server refused a withdrawal of a release sent before this page locked, so that request withdrew nothing: a release of the dataset was published or withdrawn since this page had asked what the withdrawal would change.",
        "The release may be withdrawn already, by an earlier request of yours or by another operator.",
      ],
      "not-made": [
        "A withdrawal of a release was not made: the server refused this page's request before it did anything.",
      ],
      unsent: [
        "A withdrawal of a release was not sent: this page locked first.",
      ],
    },
    publish: {
      interrupted: [
        "A publish of a draft was being sent when this page locked.",
        "Nothing is known of it: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again, and look at its releases first, whether or not a session is open.",
        "A new one may be this publish's or another operator's: if it holds your changes, the draft was published.",
        "One that was withdrawn since can have been it, and shows nothing of what it held.",
        "If there is none, and the session you published from is still open, take that one over: once the server says that it is taken over, this publish can no longer be made.",
        "If the server says that the dataset is busy, the publish may be running: read the dataset again.",
        "If that session is no longer open, and no new release holds your changes or was withdrawn, the publish was not made, and can no longer be.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      unknown: [
        "Nothing is known of a publish of a draft sent before this page locked: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again, and look at its releases first, whether or not a session is open.",
        "A new one may be this publish's or another operator's: if it holds your changes, the draft was published.",
        "One that was withdrawn since can have been it, and shows nothing of what it held.",
        "If there is none, and the session you published from is still open, take that one over: once the server says that it is taken over, this publish can no longer be made.",
        "If the server says that the dataset is busy, the publish may be running: read the dataset again.",
        "If that session is no longer open, and no new release holds your changes or was withdrawn, the publish was not made, and can no longer be.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      done: ["A publish sent before this page locked was made: the draft was published as a release, and the session has ended."],
      refused: ["The server refused a publish of a draft sent before this page locked, so nothing was published and the draft was left as it was."],
      gone: ["The server refused a publish of a draft sent before this page locked, so nothing was published: the session, what its draft changed or the latest release was no longer what this page showed, or no session was open."],
      "not-made": ["Nothing was published: the server refused this page's request before it did anything."],
      unsent: ["A publish of a draft was not sent: this page locked first."],
    },
    take_over: {
      interrupted: [
        "A take-over of a session was being sent when this page locked.",
        "Nothing is known of it: after unlocking, read the dataset again.",
        "If the session you took over is still open there, take it over again before you go on.",
        "If it is no longer open, it has ended, and there is nothing to take over.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      unknown: [
        "Nothing is known of a take-over of a session sent before this page locked: after unlocking, read the dataset again.",
        "If the session you took over is still open there, take it over again before you go on.",
        "If it is no longer open, it has ended, and there is nothing to take over.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      // The lock dropped the hold the write had made.
      done: [
        "A take-over of a session sent before this page locked was made.",
        "The lock ended this page's hold: to go on with that session, take it over again if it is still open.",
      ],
      refused: ["The server refused a take-over of a session sent before this page locked, so it was not made."],
      gone: ["The server refused a take-over sent before this page locked: the session or its draft was no longer the one this page showed, or no session was open."],
      "not-made": ["A take-over of a session was not made: the server refused this page's request before it did anything."],
      unsent: ["A take-over of a session was not sent: this page locked first."],
    },
    discard: {
      // The request can still arrive and end the session, and taking it over is how to go on with it.
      interrupted: [
        "A discard of a session was being sent when this page locked.",
        "Nothing is known of it: after unlocking, read the dataset again.",
        "If the session you discarded is still open there, the request can still arrive and end it; to go on with it, take it over.",
        "If it is no longer open, it has ended: by this discard, or by another operator, who may have published its draft.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      unknown: [
        "Nothing is known of a discard of a session sent before this page locked: after unlocking, read the dataset again.",
        "If the session you discarded is still open there, the request can still arrive and end it; to go on with it, take it over.",
        "If it is no longer open, it has ended: by this discard, or by another operator, who may have published its draft.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      done: ["A discard sent before this page locked was made: the session was ended and its draft discarded."],
      refused: ["The server refused a discard of a session sent before this page locked, so nothing was discarded."],
      gone: ["The server refused a discard sent before this page locked, so nothing was discarded: the session or what its draft changed was no longer what this page showed, or no session was open."],
      "not-made": ["A discard of a session was not made: the server refused this page's request before it did anything."],
      unsent: ["A discard of a session was not sent: this page locked first."],
    },
    open: {
      // A session of the person's own name may be the one; if none is there, it can still come.
      interrupted: [
        "An opening of a session was being sent when this page locked.",
        "Nothing is known of it: after unlocking, read the dataset again.",
        "A session shown there under your name may be the one: take it over to go on.",
        "One opened under another name is another operator's: this notice is no reason to take it over.",
        "If none is shown under your name, the request may still arrive and open one.",
      ],
      unknown: [
        "Nothing is known of an opening of a session sent before this page locked: after unlocking, read the dataset again.",
        "A session shown there under your name may be the one: take it over to go on.",
        "One opened under another name is another operator's: this notice is no reason to take it over.",
        "If none is shown under your name, the request may still arrive and open one.",
      ],
      done: [
        "An opening sent before this page locked was made: it opened a session.",
        "The lock ended this page's hold: to go on with that session, take it over if it is still open.",
      ],
      refused: ["The server refused an opening of a session sent before this page locked, so none was opened."],
      gone: ["The server refused an opening of a session sent before this page locked, so none was opened: the latest release was no longer the one this page showed."],
      "not-made": ["No session was opened: the server refused this page's request before it did anything."],
      unsent: ["An opening of a session was not sent: this page locked first."],
    },
    accept: {
      interrupted: [
        "An accept of a proposal was being sent when this page locked.",
        "Nothing is known of it: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the session you accepted it in is still open there, take it over: once the server says that it is taken over, this accept can no longer be made.",
        "Then read what the draft changes: the proposal is listed there if the draft holds it.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this accept may have been made before that.",
        "Read the queue then.",
        "If it still lists the proposal, this was not made, or the draft was discarded, or it was published without it.",
        "If it no longer lists the proposal, that was accepted and published, or rejected, by you or by another operator.",
        "If it was accepted, the latest release (aibi show <dataset> <descriptor>, with the id of each) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      unknown: [
        "Nothing is known of an accept of a proposal sent before this page locked: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the session you accepted it in is still open there, take it over: once the server says that it is taken over, this accept can no longer be made.",
        "Then read what the draft changes: the proposal is listed there if the draft holds it.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this accept may have been made before that.",
        "Read the queue then.",
        "If it still lists the proposal, this was not made, or the draft was discarded, or it was published without it.",
        "If it no longer lists the proposal, that was accepted and published, or rejected, by you or by another operator.",
        "If it was accepted, the latest release (aibi show <dataset> <descriptor>, with the id of each) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      done: [
        "An accept of a proposal sent before this page locked was made: the proposal went into the draft.",
        "The lock ended this page's hold: to go on with that session, take it over if it is still open.",
      ],
      refused: ["The server refused an accept of a proposal sent before this page locked, so it was not made and the draft was left as it was."],
      gone: ["The server refused an accept of a proposal sent before this page locked, so it was not made: the session, its draft or the proposal was no longer as this page showed it, or no session was open."],
      "not-made": ["An accept of a proposal was not made: the server refused this page's request before it did anything."],
      unsent: ["An accept of a proposal was not sent: this page locked first."],
    },
    confirm: {
      interrupted: [
        "A confirmation was being sent when this page locked.",
        "Nothing is known of it: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the session you confirmed it in is still open there, take it over: once the server says that it is taken over, this confirmation can no longer be made.",
        "Then read what its draft holds: it says there that you stated what this confirms, and when, if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this confirmation may have been made before that.",
        "Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each).",
        "If it says there that you stated what this confirms, and at the time you sent this, it was made and published.",
        "If it does not, this was not made, or the draft was discarded, or what it confirmed was changed after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      unknown: [
        "Nothing is known of a confirmation sent before this page locked: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the session you confirmed it in is still open there, take it over: once the server says that it is taken over, this confirmation can no longer be made.",
        "Then read what its draft holds: it says there that you stated what this confirms, and when, if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this confirmation may have been made before that.",
        "Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each).",
        "If it says there that you stated what this confirms, and at the time you sent this, it was made and published.",
        "If it does not, this was not made, or the draft was discarded, or what it confirmed was changed after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      done: [
        "A confirmation sent before this page locked was made: it went into the draft.",
        "The lock ended this page's hold: to go on with that session, take it over if it is still open.",
      ],
      refused: ["The server refused a confirmation sent before this page locked, so it was not made and the draft was left as it was."],
      gone: ["The server refused a confirmation sent before this page locked, so it was not made: the session or its draft was no longer the one this page showed, or no session was open."],
      "not-made": ["A confirmation was not made: the server refused this page's request before it did anything."],
      unsent: ["A confirmation was not sent: this page locked first."],
    },
    remove: {
      interrupted: [
        "A removal of a field was being sent when this page locked.",
        "Nothing is known of it: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the session you removed it in is still open there, take it over: once the server says that it is taken over, this removal can no longer be made.",
        "Then read what its draft holds: it holds no value for the field if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that.",
        "Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each).",
        "If it holds no value for the field, that was removed and published, by you or by another operator.",
        "If it holds one, this was not made, or the draft was discarded, or the field was given a value after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      unknown: [
        "Nothing is known of a removal of a field sent before this page locked: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the session you removed it in is still open there, take it over: once the server says that it is taken over, this removal can no longer be made.",
        "Then read what its draft holds: it holds no value for the field if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that.",
        "Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each).",
        "If it holds no value for the field, that was removed and published, by you or by another operator.",
        "If it holds one, this was not made, or the draft was discarded, or the field was given a value after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      done: [
        "A removal of a field sent before this page locked was made: it went into the draft.",
        "The lock ended this page's hold: to go on with that session, take it over if it is still open.",
      ],
      refused: ["The server refused a removal of a field sent before this page locked, so it was not made and the draft was left as it was."],
      gone: ["The server refused a removal of a field sent before this page locked, so it was not made: the session or its draft was no longer the one this page showed, or no session was open."],
      "not-made": ["A removal of a field was not made: the server refused this page's request before it did anything."],
      unsent: ["A removal of a field was not sent: this page locked first."],
    },
    remove_descriptor: {
      interrupted: [
        "A removal of a whole descriptor was being sent when this page locked.",
        "Nothing is known of it: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the session you removed it in is still open there, take it over: once the server says that it is taken over, this removal can no longer be made.",
        "Then read what its draft holds: the descriptor is not among it if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that.",
        "Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each).",
        "If there is no descriptor with that id there, this was made and published, by you or by another operator, or that release never had it.",
        "If there is one, this was not made, or the draft was discarded, or the descriptor was written anew after it, or the release without it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      unknown: [
        "Nothing is known of a removal of a whole descriptor sent before this page locked: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the session you removed it in is still open there, take it over: once the server says that it is taken over, this removal can no longer be made.",
        "Then read what its draft holds: the descriptor is not among it if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that.",
        "Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each).",
        "If there is no descriptor with that id there, this was made and published, by you or by another operator, or that release never had it.",
        "If there is one, this was not made, or the draft was discarded, or the descriptor was written anew after it, or the release without it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      done: [
        "A removal of a whole descriptor sent before this page locked was made: the draft no longer holds the descriptor.",
        "The lock ended this page's hold: to go on with that session, take it over if it is still open.",
      ],
      refused: ["The server refused a removal of a whole descriptor sent before this page locked, so it was not made and the draft was left as it was."],
      gone: ["The server refused a removal of a whole descriptor sent before this page locked, so it was not made: the session or its draft was no longer the one this page showed, or no session was open."],
      "not-made": ["A removal of a whole descriptor was not made: the server refused this page's request before it did anything."],
      unsent: ["A removal of a whole descriptor was not sent: this page locked first."],
    },
    // A text that a person typed (D483).
    set: {
      interrupted: [
        "A change of a label, a definition or a key was being sent when this page locked.",
        "Nothing is known of it: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the session you made it in is still open there, take it over: once the server says that it is taken over, this change can no longer be made.",
        "Then read what its draft holds: the field has what you gave it there, stated by you at the time you sent this, if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this change may have been made before that.",
        "Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each).",
        "If the field has what you gave it there, stated by you at the time you sent this, it was made and published.",
        "If it does not, this was not made, or the draft was discarded, or the field was changed after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      unknown: [
        "Nothing is known of a change of a label, a definition or a key sent before this page locked: it may have been made, and if not, the request may still arrive and make it.",
        "After unlocking, read the dataset again.",
        "If the session you made it in is still open there, take it over: once the server says that it is taken over, this change can no longer be made.",
        "Then read what its draft holds: the field has what you gave it there, stated by you at the time you sent this, if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this change may have been made before that.",
        "Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each).",
        "If the field has what you gave it there, stated by you at the time you sent this, it was made and published.",
        "If it does not, this was not made, or the draft was discarded, or the field was changed after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
      done: [
        "A change of a label, a definition or a key sent before this page locked was made: the draft was given what you gave.",
        "The lock ended this page's hold: to go on with that session, take it over if it is still open.",
      ],
      refused: [
        "The server refused a change of a label, a definition or a key sent before this page locked, so it was not made and the draft was left as it was.",
      ],
      gone: [
        "The server refused a change of a label, a definition or a key sent before this page locked, so it was not made: the session or its draft was no longer the one this page showed, or no session was open.",
      ],
      "not-made": [
        "A change of a label, a definition or a key was not made: the server refused this page's request before it did anything.",
      ],
      unsent: [
        "A change of a label, a definition or a key was not sent: this page locked first.",
      ],
    },
  },
  /**
   * Before a lock, the three states that say what a person does next. `slow`: 45 seconds have passed (D464), the
   * one write out stays the only one, and forgetting the token leaves nothing known. `refused` and `not-made`:
   * nothing was done, and how to try again from a new reading, for a discard of the changes too (D465).
   */
  told: {
    // A write that cannot be taken back: each of its words (D479).
    publish: {
      out: [
        "The publish is being sent.",
        "Nothing is known of it yet.",
      ],
      slow: [
        "No answer has come in 45 seconds, and nothing is known of this publish yet.",
        "The release may be published already: the server answers only once the packs' proposers have run.",
        "This page goes on waiting, and sends no other write until it ends.",
        "Forgetting the token ends the wait: nothing is known of the publish then, and the dataset has to be read again after unlocking.",
      ],
      done: [
        "The draft was published as a release, and the session has ended.",
        "Readers who name no release are served the dataset's latest one.",
      ],
      refused: [
        "The server refused this publish, so nothing was published and the draft is as it was.",
        "This page still holds the session.",
        "To try again, read the dataset again and what the draft changes, and publish it from there.",
      ],
      gone: [
        "The server refused this publish, so nothing was published.",
        "One of these is so: the session is no longer this page's; what its draft changes is no longer what this page showed; the release it was opened from is no longer the latest; or no session is open.",
        "This page no longer holds the session.",
        "Read the dataset again.",
      ],
      "not-made": [
        "Nothing was published: the server refused this page's request before it did anything.",
        "To try again, read the dataset again and what the draft changes, and publish it from there.",
      ],
      unknown: [
        "Nothing is known of this publish: it may have been made, and if not, the request may still arrive and make it.",
        "Read the dataset again, and look at its releases first.",
        "If a new one with the manifest below is listed there, the draft was published.",
        "If there is none, and the session with the number below is still open, take that one over: once the server says that it is taken over, this publish can no longer be made.",
        "If the server says that the dataset is busy, the publish may be running: read the dataset again.",
        "If there is neither that release nor that session, the publish was not made, and can no longer be.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
    },
    // And the other one (D490).
    withdraw: {
      out: [
        "The withdrawal is being sent.",
        "Nothing is known of it yet.",
      ],
      slow: [
        "No answer has come in 45 seconds, and nothing is known of this withdrawal yet.",
        "The release may be withdrawn already.",
        "This page goes on waiting, and sends no other write until it ends.",
        "Forgetting the token ends the wait: nothing is known of the withdrawal then, and the dataset has to be read again after unlocking.",
      ],
      done: [
        "The release was withdrawn, with every label it had.",
      ],
      refused: [
        "The server refused this withdrawal, so this request withdrew nothing.",
        "To try again, read the dataset again, and withdraw the release from there once no session is open.",
      ],
      gone: [
        "The server refused this withdrawal, so this request withdrew nothing: a release of the dataset was published or withdrawn since this page asked what the withdrawal would change.",
        "The release may be withdrawn already, by an earlier request of yours or by another operator.",
        "Read the dataset again.",
      ],
      "not-made": [
        "This request withdrew nothing: the server refused it before it did anything.",
        "To try again, read the dataset again, and withdraw the release from there.",
      ],
      unknown: [
        "Nothing is known of this withdrawal: it may have been made, and if not, the request may still arrive and make it.",
        "Read the dataset again.",
        "If the release with the manifest below is withdrawn there, nothing is left to do: this request did it, or another.",
        "If it is published there, it can be withdrawn again from there, which is safe: once a release of the dataset was published or withdrawn, this request withdraws nothing more.",
      ],
    },
    // And those of an edit of a field (D481).
    confirm: {
      out: [
        "The confirmation is being sent.",
        "Nothing is known of it yet.",
      ],
      slow: [
        "No answer has come in 45 seconds, and nothing is known of this confirmation yet.",
        "This page goes on waiting, and sends no other write until it ends.",
        "Forgetting the token ends the wait: nothing is known of the confirmation then, and the dataset has to be read again after unlocking.",
      ],
      done: [
        "The draft holds what you confirmed as stated by you now.",
        "What is published does not change before the session is published.",
      ],
      refused: [
        "The server refused this confirmation, so it was not made and the draft is as it was.",
        "This page still holds the session.",
        "To try again, read the descriptor again and confirm it from there.",
      ],
      gone: [
        "The server refused this confirmation, so it was not made: the session or its draft is no longer the one this page showed, or no session is open.",
        "This page no longer holds the session.",
        "Read the dataset again.",
      ],
      "not-made": [
        "The confirmation was not made: the server refused this page's request before it did anything.",
        "To try again, read the descriptor again and confirm it from there.",
      ],
      unknown: [
        "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it.",
        "Read the dataset again.",
        "If the session with the number below is still open there, take it over: once the server says that it is taken over, this confirmation can no longer be made.",
        "Then read what its draft holds: it says there that you stated what this confirms, and when, if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this confirmation may have been made before that.",
        "Look at the latest release then (the command below).",
        "If it says there that you stated what this confirms, and at the time you sent this, it was made and published.",
        "If it does not, this was not made, or the draft was discarded, or what it confirmed was changed after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
    },
    remove: {
      out: [
        "The removal is being sent.",
        "Nothing is known of it yet.",
      ],
      slow: [
        "No answer has come in 45 seconds, and nothing is known of this removal yet.",
        "This page goes on waiting, and sends no other write until it ends.",
        "Forgetting the token ends the wait: nothing is known of the removal then, and the dataset has to be read again after unlocking.",
      ],
      done: [
        "The draft no longer holds the field.",
        "What is published does not change before the session is published.",
      ],
      refused: [
        "The server refused this removal, so it was not made and the draft is as it was.",
        "This page still holds the session.",
        "To try again, read the descriptor again and remove the field from there.",
      ],
      gone: [
        "The server refused this removal, so it was not made: the session or its draft is no longer the one this page showed, or no session is open.",
        "This page no longer holds the session.",
        "Read the dataset again.",
      ],
      "not-made": [
        "The removal was not made: the server refused this page's request before it did anything.",
        "To try again, read the descriptor again and remove the field from there.",
      ],
      unknown: [
        "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it.",
        "Read the dataset again.",
        "If the session with the number below is still open there, take it over: once the server says that it is taken over, this removal can no longer be made.",
        "Then read what its draft holds: it holds no value for the field if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that.",
        "Look at the latest release then (the command below).",
        "If it holds no value for the field, that was removed and published, by you or by another operator.",
        "If it holds one, this was not made, or the draft was discarded, or the field was given a value after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
    },
    remove_descriptor: {
      out: [
        "The removal is being sent.",
        "Nothing is known of it yet.",
      ],
      slow: [
        "No answer has come in 45 seconds, and nothing is known of this removal yet.",
        "This page goes on waiting, and sends no other write until it ends.",
        "Forgetting the token ends the wait: nothing is known of the removal then, and the dataset has to be read again after unlocking.",
      ],
      done: [
        "The draft no longer holds the descriptor.",
        "What is published does not change before the session is published.",
      ],
      refused: [
        "The server refused this removal, so it was not made and the draft is as it was.",
        "This page still holds the session.",
        "To try again, read what the draft holds again and remove the descriptor from there.",
      ],
      gone: [
        "The server refused this removal, so it was not made: the session or its draft is no longer the one this page showed, or no session is open.",
        "This page no longer holds the session.",
        "Read the dataset again.",
      ],
      "not-made": [
        "The removal was not made: the server refused this page's request before it did anything.",
        "To try again, read what the draft holds again and remove the descriptor from there.",
      ],
      unknown: [
        "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it.",
        "Read the dataset again.",
        "If the session with the number below is still open there, take it over: once the server says that it is taken over, this removal can no longer be made.",
        "Then read what its draft holds: the descriptor is not among it if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that.",
        "Look at the latest release then (the command below).",
        "If there is no descriptor with that id there, this was made and published, by you or by another operator, or that release never had it.",
        "If there is one, this was not made, or the draft was discarded, or the descriptor was written anew after it, or the release without it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
    },
    // A text that a person typed (D483).
    set: {
      out: [
        "The change is being sent.",
        "Nothing is known of it yet.",
      ],
      slow: [
        "No answer has come in 45 seconds, and nothing is known of this change yet.",
        "This page goes on waiting, and sends no other write until it ends.",
        "Forgetting the token ends the wait: nothing is known of the change then, and the dataset has to be read again after unlocking.",
      ],
      done: [
        "The draft holds what you gave it, as stated by you.",
        "What is published does not change before the session is published.",
      ],
      refused: [
        "The server refused this change, so it was not made and the draft is as it was.",
        "This page still holds the session.",
        "To try again, send it again from the form if it still stands below, or read the descriptor again and give it there.",
      ],
      gone: [
        "The server refused this change, so it was not made: the session or its draft is no longer the one this page showed, or no session is open.",
        "This page no longer holds the session.",
        "Read the dataset again.",
      ],
      "not-made": [
        "The change was not made: the server refused this page's request before it did anything.",
        "To try again, send it again from the form if it still stands below, or read the descriptor again and give it there.",
      ],
      unknown: [
        "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it.",
        "Read the dataset again.",
        "If the session with the number below is still open there, take it over: once the server says that it is taken over, this change can no longer be made.",
        "Then read what its draft holds: the field has what you gave it there, stated by you at the time you sent this, if this was made.",
        "If that session is no longer open, it has ended, and nothing more can go into its draft; but this change may have been made before that.",
        "Look at the latest release then (the command below).",
        "If the field has what you gave it there, stated by you at the time you sent this, it was made and published.",
        "If it does not, this was not made, or the draft was discarded, or the field was changed after it, or the release that held it was withdrawn.",
        "Another session can be open there: this notice is no reason to take that one over.",
      ],
    },
    open: {
      slow: [
        "No answer has come in 45 seconds, and nothing is known of this opening yet.",
        "This page goes on waiting, and sends no other write until it ends.",
        "Forgetting the token ends the wait: nothing is known of the opening then, and the dataset has to be read again after unlocking.",
      ],
      refused: [
        "The server refused this opening, so no session was opened.",
        "To try again, read the dataset again and open a session from there, once none is open.",
      ],
      "not-made": [
        "No session was opened: the server refused this page's request before it did anything.",
        "To try again, read the dataset again and open a session from there.",
      ],
    },
    accept: {
      slow: [
        "No answer has come in 45 seconds, and nothing is known of this accept yet.",
        "This page goes on waiting, and sends no other write until it ends.",
        "Forgetting the token ends the wait: nothing is known of the accept then, and the dataset has to be read again after unlocking.",
      ],
      refused: [
        "The server refused this accept, so it was not made and the draft is as it was.",
        "This page still holds the session.",
        "To try again, read the queue again and accept the proposal from there.",
      ],
      "not-made": [
        "The accept was not made: the server refused this page's request before it did anything.",
        "To try again, read the queue again and accept the proposal from there.",
      ],
    },
    take_over: {
      slow: [
        "No answer has come in 45 seconds, and nothing is known of this take-over yet.",
        "This page goes on waiting, and sends no other write until it ends.",
        "Forgetting the token ends the wait: nothing is known of the take-over then, and the dataset has to be read again after unlocking.",
      ],
      refused: ["The server refused this take-over, so it was not made.", "To try again, read the dataset again.", "If the session with the number below is still open there, it can be taken over from there.", "Another session can be open there: this notice is no reason to take that one over."],
      "not-made": [
        "The take-over was not made: the server refused this page's request before it did anything.",
        "To try again, read the dataset again.", "If the session with the number below is still open there, it can be taken over from there.", "Another session can be open there: this notice is no reason to take that one over.",
      ],
    },
    discard: {
      slow: [
        "No answer has come in 45 seconds, and nothing is known of this discard yet.",
        "This page goes on waiting, and sends no other write until it ends.",
        "Forgetting the token ends the wait: nothing is known of the discard then, and the dataset has to be read again after unlocking.",
      ],
      refused: ["The server refused this discard, so nothing was discarded.", "To try again, read the dataset again and what the draft changes, and discard it from there."],
      "not-made": [
        "The discard was not made: the server refused this page's request before it did anything.",
        "To try again, read the dataset again and what the draft changes, and discard it from there.",
      ],
    },
  },
  /** Of D465's reasons for `not-whole`, the one that is not about a part's size: fewer or more than the `total`. */
  notAllCounted: "or not as many as the server counts",
} as const;

describe("what is said of each write of a session", () => {
  it("each of the five words of a change is its own, and the listing's vocabulary has no other", () => {
    expect([...OPERATOR_VOCABULARIES["DraftChange.happened"]].sort()).toEqual(Object.keys(MUST.happened).sort());
    for (const [word, text] of Object.entries(MUST.happened)) {
      expect(SAID[word as keyof typeof MUST.happened], word).toBe(text);
    }
  });

  it("each says all of what it does, and once the page has locked all of what became of it", () => {
    for (const [effect, sentences] of Object.entries(MUST.effects)) {
      expect(SAID[effect as keyof typeof MUST.effects], effect).toBe(sentences.join(" "));
    }
    for (const operation of ["take_over", "discard", "open", "accept", "confirm", "remove", "remove_descriptor", "set", "publish", "withdraw"] as const) {
      expect(Object.keys(LOCKED[operation]).sort()).toEqual(Object.keys(MUST.locked[operation]).sort());
      for (const [state, sentences] of Object.entries<readonly string[]>(MUST.locked[operation])) {
        expect(LOCKED[operation][state as keyof (typeof LOCKED)[typeof operation]], `${operation} ${state}`).toBe(sentences.join(" "));
      }
    }
  });

  it("before a lock, each says what a person does after a wait, a refusal and a write that was not made", () => {
    for (const operation of ["take_over", "discard", "open", "accept", "confirm", "remove", "remove_descriptor", "set", "publish", "withdraw"] as const) {
      for (const [state, sentences] of Object.entries<readonly string[]>(MUST.told[operation])) {
        expect(TOLD[operation][state as keyof (typeof MUST.told)[typeof operation]], `${operation} ${state}`).toBe(sentences.join(" "));
      }
    }
    expect(NO_DISCARD["not-whole"]).toContain(MUST.notAllCounted);
  });

  it("an answer behind a write is said to be by the write's end, never by its being sent, and what to read again with it", () => {
    // D465: behind is what was asked for before a write ended, though the write was out by then already.
    const shown = [BEHIND.queue, BEHIND.state, BEHIND.changes, NO_TAKE_OVER.behind, NO_DISCARD.behind, NO_OPEN.behind];
    expect(NO_ACCEPT.behind).toMatch(/\basked for before the last write sent from this page to this dataset ended, or one is out\b/u);
    for (const text of shown) {
      expect(text).toMatch(/\basked for before the last write sent from this page to (?:this|its) dataset ended\b/u);
    }
    const unsent = [UNSENT.take_over.refused, UNSENT.discard.refused, UNSENT.open.refused];
    for (const text of unsent) {
      expect(text).toMatch(/, or a write to the dataset has ended since (?:it was|its changes were) asked for\./u);
    }
    for (const text of [...shown.slice(1), ...unsent]) {
      expect(text).toContain("Read the dataset again");
      expect(text).not.toContain("sent since");
    }
  });
});

describe("the confirmation of a write", () => {
  it("R80: a write shows every part of what it would do, uncut, before the one button that sends it, and is sent by that press alone, once", async () => {
    expect.hasAssertions();
    const page = server();
    const long = `${"a long reason ".repeat(700)}and its last words`;
    page.answer = (url) => (url.endsWith("/reject") ? reply(200, REJECTED) : reply(200, queueJson({ proposals: [proposal({ evidence: long, value: Array.from({ length: 900 }, (_, index) => `value ${String(index)}`) }), proposal({ id: 42 })] })));
    const queue = await queueOf();
    const closed = vi.fn();
    const shown = await render(<Sure prepared={ready(queue)} onClose={closed} />);
    inOrder(said(shown.container), [
      TITLES.where, LABELS.dataset, "orchard", LABELS.label, "7", LABELS.manifest, `sha256:${"a".repeat(64)}`,
      TITLES.proposal, LABELS.number, "41", LABELS.proposer, "assistant:proposer", LABELS.time, "2026-12-01T10:00:00Z", LABELS.against, `sha256:${"b".repeat(64)}`, LABELS.standing, SAID.current,
      TITLES.change, LABELS.descriptor, "tab:trees", LABELS.pointer, "/label", LABELS.value, ...Array.from({ length: 900 }, (_, index) => `value ${String(index)}`),
      TITLES.evidence, LABELS.evidence, long,
      TITLES.effect, SAID["rejection-final"], SAID["nothing-changes"], LABELS["recorded-as"], "Ada",
      SEND, WORDS.cancel,
    ]);
    // Nothing was sent by showing it.
    const sends = (): number => page.sent.filter((request) => request.method === "POST").length;
    expect([sends(), fates.live().length]).toEqual([0, 0]);

    let release: (response: Response) => void = () => undefined;
    page.answer = () => new Promise((resolve) => (release = resolve));
    await press(shown.container, SEND);
    expect(sends()).toBe(1);
    // Out: no button at all, and it says so.
    expect([...shown.container.querySelectorAll("button")]).toEqual([]);
    expect(said(shown.container)).toContain(bare(ACTIONS.reject.out));
    expect(closed).not.toHaveBeenCalled();
    release(reply(200, REJECTED));
    await settle();
    expect(closed.mock.calls).toEqual([[true, true]]);
    expect(sends()).toBe(1);
    shown.unmount();
    page.end();
  });

  it("shows every item of any groups, whatever they are, each once and in order, before the button", async () => {
    const queue = boxed("queue", queueJson({ proposals: [proposal({ id: 97531 })], label: 86420 }));
    const number = queue.proposals[0]?.id;
    if (number === undefined) {
      throw new Error("no proposal");
    }
    let made = 0;
    let seed = 7;
    const next = (below: number): number => {
      seed = (seed * 48271) % 2147483647;
      return seed % below;
    };
    const roles = Object.keys(LABELS) as Item["role"][];
    const words = Object.keys(SAID) as (keyof typeof SAID)[];
    const titles = Object.keys(TITLES) as Group["role"][];
    for (let round = 0; round < 60; round += 1) {
      const expected: string[] = [];
      const groups = Array.from({ length: 1 + next(6) }, (): Group => {
        const role = titles[next(titles.length)] ?? "where";
        expected.push(TITLES[role]);
        const itemOf = (depth: number): Item => {
          made += 1;
          const of = roles[next(roles.length)] ?? "value";
          expected.push(LABELS[of]);
          const kind = next(depth === 0 ? 5 : 4);
          if (kind === 4) {
            // One of a list, with items of its own (D465).
            return { role: of, kind: "items", shown: Array.from({ length: next(5) }, () => itemOf(1)) } as Item;
          }
          if (kind === 0) {
            expected.push("97531");
            return { role: of, kind: "number", shown: number } as Item;
          }
          if (kind === 1) {
            const word = words[next(words.length)] ?? "stale";
            expected.push(SAID[word]);
            return { role: of, kind: "word", shown: word } as Item;
          }
          const text = `text ${String(made)} ${"x".repeat(next(3000))} end ${String(made)}`;
          expected.push(text);
          return { role: of, kind: "whole", shown: held(kind === 2 ? wholeText(boxText(text)) : wholeJson(boxText(text))) } as Item;
        };
        return { role, items: Array.from({ length: next(6) }, () => itemOf(0)) };
      });
      const shown = await render(<Sure prepared={{ operation: "reject", groups, serial: round } as unknown as Prepared} onClose={vi.fn()} />);
      inOrder(said(shown.container), [...expected, SEND]);
      expect(shown.container.querySelectorAll(".item")).toHaveLength(groups.flatMap((group) => group.items.flatMap((item) => (item.kind === "items" ? [item, ...item.shown] : [item]))).length);
      expect(shown.container.querySelectorAll("section")).toHaveLength(groups.length);
      shown.unmount();
    }
    expect(made).toBeGreaterThan(300);
  });

  it("each part is named by its title, each box by what it holds, and the evidence alone stands apart from its line", async () => {
    const page = server();
    const texts = { value: "a value", evidence: "a reason", pointer: "/label" };
    page.answer = () => reply(200, queueJson({ proposals: [proposal(texts), proposal({ id: 42, value: "v".repeat(2001), evidence: "e".repeat(2001), pointer: `/${"p".repeat(2001)}` })] }));
    const queue = await queueOf();
    const short = await render(<Sure prepared={ready(queue)} onClose={vi.fn()} />);
    const sections = [...short.container.querySelectorAll("section")];
    expect(sections.map((section) => section.getAttribute("aria-label"))).toEqual(ready(queue).groups.map((group) => TITLES[group.role]));
    expect(sections.map((section) => section.getAttribute("aria-label"))).toEqual(sections.map((section) => section.querySelector(".title")?.textContent));
    expect([...short.container.querySelectorAll(".block")].map((block) => block.textContent)).toEqual([texts.evidence]);
    const long = await render(<Sure prepared={ready(queue, 1)} onClose={vi.fn()} />);
    const boxes = [...long.container.querySelectorAll(".scrolls")];
    expect(boxes.map((box) => [box.getAttribute("aria-label"), box.textContent.replaceAll('"', "").slice(0, 2)])).toEqual([
      ["the whole text, in a box that scrolls", "/p"],
      ["the whole value, in a box that scrolls", "vv"],
      ["the whole evidence, in a box that scrolls", "ee"],
    ]);
    for (const one of [short, long]) {
      one.unmount();
    }
    page.end();
  });

  it("a reason stands until the next press, and not while that one is out", async () => {
    const page = server();
    page.answer = () => reply(200, queueJson({ proposals: [proposal(), proposal({ id: 42 })] }));
    const queue = await queueOf();
    const releases: ((response: Response) => void)[] = [];
    page.answer = () => new Promise((resolve) => releases.push(resolve));
    const first = await render(<Sure prepared={ready(queue, 0)} onClose={vi.fn()} />);
    const second = await render(<Sure prepared={ready(queue, 1)} onClose={vi.fn()} />);
    await press(first.container, SEND);
    await press(second.container, SEND);
    expect(second.container.querySelector('[role="alert"]')?.textContent).toBe(UNSENT.reject.busy);
    releases[0]?.(reply(200, REJECTED));
    await settle();
    await press(second.container, SEND);
    expect([releases.length, second.container.querySelectorAll('[role="alert"]').length]).toEqual([2, 0]);
    expect(said(second.container)).toContain(bare(ACTIONS.reject.out));
    for (const one of [first, second]) {
      one.unmount();
    }
    page.end();
  });

  it("Cancel sends nothing and says so to its caller", async () => {
    const page = server();
    page.answer = () => reply(200, queueJson({ proposals: [proposal()] }));
    const closed = vi.fn();
    const shown = await render(<Sure prepared={ready(await queueOf())} onClose={closed} />);
    await press(shown.container, WORDS.cancel);
    expect(closed.mock.calls).toEqual([[false, false]]);
    expect([page.sent.filter((request) => request.method === "POST"), fates.live()]).toEqual([[], []]);
    shown.unmount();
    page.end();
  });

  it("another write put in its place starts from nothing: not being sent, with no word of the first", async () => {
    const page = server();
    page.answer = () => reply(200, queueJson({ proposals: [proposal(), proposal({ id: 42 }), proposal({ id: 43 })] }));
    const queue = await queueOf();
    const [first, second, third] = [ready(queue, 0), ready(queue, 1), ready(queue, 2)];
    page.answer = () => new Promise(() => undefined);
    const shown = await render(<Sure prepared={first} onClose={vi.fn()} />);
    await press(shown.container, SEND);
    expect(buttons(shown.container, SEND)).toHaveLength(0);
    await act(async () => {
      shown.root.render(<Sure prepared={second} onClose={vi.fn()} />);
      await Promise.resolve();
    });
    expect(buttons(shown.container, SEND)).toHaveLength(1);
    // The first is still out: this one is not sent, says why, and its button is there, with the focus.
    await press(shown.container, SEND);
    expect(shown.container.querySelector('[role="alert"]')?.textContent).toBe(UNSENT.reject.busy);
    expect(document.activeElement).toBe(buttons(shown.container, SEND)[0]);
    await act(async () => {
      shown.root.render(<Sure prepared={third} onClose={vi.fn()} />);
      await Promise.resolve();
    });
    expect(shown.container.querySelector('[role="alert"]')).toBeNull();
    expect(page.sent.filter((request) => request.method === "POST")).toHaveLength(1);
    shown.unmount();
    page.end();
  });

  it("each write that did not leave the page says why, and what to do", () => {
    const busy = "Not sent: another write is still waiting for its answer. What became of it is told at the top of these screens; this one can be sent once that one has ended.";
    const locked = "Not sent: this page is locked.";
    // `import-words.test.tsx` has the import's, sentence by sentence.
    expect(UNSENT).toEqual({
      import_dataset: UNSENT.import_dataset,
      open: {
        busy,
        spent: "Not sent: an opening was sent from this reading of the dataset already. Read the dataset again; if no session is open then, one can be opened from there.",
        locked,
        refused: "Not sent: the release is not one this page can send back, or a write to the dataset has ended since it was asked for. Read the dataset again, and open a session from there.",
      },
      accept: {
        busy,
        spent: "Not sent: the accept was sent from this reading already. Read the queue again; if the proposal is still listed and not accepted, it can be accepted from there.",
        locked,
        refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since this was asked for. Read the queue again, and accept the proposal from there.",
      },
      reject: {
        busy,
        spent: "Not sent: a rejection of this proposal was sent from this reading of the queue already. Read the queue again; if the proposal is still listed, it can be rejected from there.",
        locked,
        refused: "Not sent: the proposal is not one this page can send back. Read the queue again, and reject it from there.",
      },
      confirm: {
        busy,
        spent: "Not sent: this was sent from this reading already. To go on, go back to the descriptor.",
        locked,
        refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since this was asked for. Go back to the descriptor.",
      },
      set: {
        busy,
        spent: "Not sent: this was sent from this reading already. To go on, go back to the descriptor.",
        locked,
        refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since this was asked for. Go back to the descriptor.",
      },
      remove: {
        busy,
        spent: "Not sent: this was sent from this reading already. To go on, go back to the descriptor.",
        locked,
        refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since this was asked for. Go back to the descriptor.",
      },
      remove_descriptor: {
        busy,
        spent: "Not sent: a removal was sent from this reading already. To go on, read the dataset again.",
        locked,
        refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since this was asked for. Go back to the descriptor.",
      },
      publish: {
        busy,
        spent: "Not sent: a publish or a discard was sent from this reading of the changes already. Read the dataset again; if this session is still open, take it over from there.",
        locked,
        refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since its changes were asked for. Read the dataset again, and what the draft changes from there.",
      },
      withdraw: {
        busy,
        spent: "Not sent: the withdrawal was sent from this reading already. Read the dataset again; if the release is still published, it can be withdrawn from there.",
        locked,
        refused: "Not sent: the release is not one this page can send back, or a write to the dataset has ended since this was asked for. Read the dataset again, and withdraw the release from there.",
      },
      take_over: {
        busy,
        spent: "Not sent: a take-over was sent from this reading of the dataset already. Read the dataset again; if this session is still open and this page does not hold it, it can be taken over from there.",
        locked,
        refused: "Not sent: the session is not one this page can send back, or a write to the dataset has ended since it was asked for. Read the dataset again; if this session is still open, it can be taken over from there.",
      },
      discard: {
        busy,
        spent: "Not sent: a discard or a publish was sent from this reading of the changes already. Read the dataset again; if this session is still open, take it over from there.",
        locked,
        refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since its changes were asked for. Read the dataset again, and what the draft changes from there.",
      },
    });
  });

  it("a write that did not leave the page says why, and closes nothing", async () => {
    const page = server();
    page.answer = (url) => (url.endsWith("/reject") ? reply(200, REJECTED) : reply(200, queueJson({ proposals: [proposal()] })));
    const queue = await queueOf();
    const [one, two] = [ready(queue), ready(queue)];
    const closed = vi.fn();
    const shown = await render(<Sure prepared={one} onClose={closed} />);
    await press(shown.container, SEND);
    expect(closed).toHaveBeenCalledTimes(1);
    const other = await render(<Sure prepared={two} onClose={closed} />);
    await press(other.container, SEND);
    expect(other.container.querySelector('[role="alert"]')?.textContent).toBe(UNSENT.reject.spent);
    page.end();
    await press(other.container, SEND);
    expect(other.container.querySelector('[role="alert"]')?.textContent).toBe(UNSENT.reject.locked);
    expect(closed).toHaveBeenCalledTimes(1);
    const again = server();
    again.answer = () => reply(200, queueJson({ proposals: [proposal()] }));
    const before = ready(await queueOf());
    again.end();
    const last = server();
    last.answer = () => reply(200, queueJson({ proposals: [proposal()] }));
    await queueOf();
    const old = await render(<Sure prepared={before} onClose={closed} />);
    await press(old.container, SEND);
    expect(old.container.querySelector('[role="alert"]')?.textContent).toBe(UNSENT.reject.refused);
    expect(closed).toHaveBeenCalledTimes(1);
    for (const one_ of [shown, other, old]) {
      one_.unmount();
    }
    last.end();
  });
});
