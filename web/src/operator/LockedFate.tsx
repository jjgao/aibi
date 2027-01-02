/**
 * What became of the writes sent before a lock (D464; D427's R100): above the shell, so that a lock, a
 * failed unlock or a new one loses none. What the server gave went with the lock (R97): this module is given
 * an operation's word and its state's, and shows fixed words alone, no dataset, no number and no name. It is
 * always on the page, so that its region (`role="status"`) is there before the words are.
 */
import { type ReactElement, useState, useSyncExternalStore } from "react";

import { fates, type PastFate, type Phase } from "../api/writes";
import { keyOf } from "../layout/key";
import { Line } from "./Focus";
import { AFTER_WITHDRAWAL } from "./Ways";

/** The states of an import or a re-import alone, each with words of its own. */
type Apart = "withdrawn" | "asks" | "unchanged";

/** What the latest release tells of a re-import of which nothing is known, before a lock and after one (D475): every order of
 * events is gone through in `fate-orders.test.ts`. Fixed. */
export const COMPARE =
  "If it is the same, this may still be running, or have been refused, or never have arrived; or it was published and has been withdrawn since, which the dataset's list of releases shows. Look there before you send the file again: what was withdrawn would be published again. The server refuses it while one runs, and where nothing would change. If it is a later one, this one may have been published, or another operator's. If it is an earlier one, or there is none, that release was withdrawn since, and this one may have been published before that and withdrawn too.";

/** What the list of datasets tells of an import of which nothing is known, before a lock and after one (D473): over the same
 * orders. Fixed. */
export const SETTLE =
  "It may still be running, and its release can appear later: that none is there yet does not say that it failed. Read the datasets before you import again, and do not import the file under another id until this is settled. A new release there may also be another operator's. If the dataset is there and every release of it was withdrawn, this import may have published one of them: do not import the file again, under any id, before you know why.";

/** What is said where every release of a dataset was withdrawn: one may be of the file at hand (D473). Fixed. */
export const ONE_OF_THEM = "An earlier import of this file may have published one of them: before you import it again, under any id, find out why it was withdrawn.";

/** What is said of a write once the page has locked, by its operation and its state: fixed. */
export const TOLD = {
  import_dataset: {
    interrupted: `An import was out when the page locked. ${SETTLE}`,
    unknown: `Nothing is known of an import sent before this page locked. ${SETTLE}`,
    done: "An import sent before this page locked was made: its release is published, and readers see it.",
    refused: "The server refused an import sent before this page locked, so nothing was imported. A file that reached the server can stay there.",
    gone: "The server refused an import sent before this page locked, so nothing was imported: a release of the dataset was published already.",
    "not-made": "Nothing was imported: this page's request was refused before the server did anything. A file that reached the server can stay there.",
    unsent: "An import was not sent: this page locked first. Nothing was imported.",
  },
  reimport: {
    interrupted: `A re-import was out when the page locked, and nothing is known of it. Read the dataset after unlocking, and compare its latest release with the one that was latest when you sent this. ${COMPARE}`,
    unknown: `Nothing is known of a re-import sent before this page locked. Read the dataset after unlocking, and compare its latest release with the one that was latest when you sent this. ${COMPARE}`,
    done: "A re-import sent before this page locked was made: its release is published, and readers see it.",
    refused: "The server refused a re-import sent before this page locked, so nothing was published. A file that reached the server can stay there.",
    gone: "The server refused a re-import sent before this page locked, so nothing was published: the latest release was no longer the one this page showed, or there was none.",
    "not-made": "Nothing was published: this page's request was refused before the server did anything. A file that reached the server can stay there.",
    unsent: "A re-import was not sent: this page locked first. Nothing was published.",
  },
  open: {
    interrupted:
      "An opening of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again. A session shown there under your name may be the one: take it over to go on. One opened under another name is another operator's: this notice is no reason to take it over. If none is shown under your name, the request may still arrive and open one.",
    unknown:
      "Nothing is known of an opening of a session sent before this page locked: after unlocking, read the dataset again. A session shown there under your name may be the one: take it over to go on. One opened under another name is another operator's: this notice is no reason to take it over. If none is shown under your name, the request may still arrive and open one.",
    done: "An opening sent before this page locked was made: it opened a session. The lock ended this page's hold: to go on with that session, take it over if it is still open.",
    refused: "The server refused an opening of a session sent before this page locked, so none was opened.",
    gone: "The server refused an opening of a session sent before this page locked, so none was opened: the latest release was no longer the one this page showed.",
    "not-made": "No session was opened: the server refused this page's request before it did anything.",
    unsent: "An opening of a session was not sent: this page locked first.",
  },
  accept: {
    interrupted: "An accept of a proposal was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you accepted it in is still open there, take it over: once the server says that it is taken over, this accept can no longer be made. Then read what the draft changes: the proposal is listed there if the draft holds it. If that session is no longer open, it has ended, and nothing more can go into its draft; but this accept may have been made before that. Read the queue then. If it still lists the proposal, this was not made, or the draft was discarded, or it was published without it. If it no longer lists the proposal, that was accepted and published, or rejected, by you or by another operator. If it was accepted, the latest release (aibi show <dataset> <descriptor>, with the id of each) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
    unknown: "Nothing is known of an accept of a proposal sent before this page locked: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you accepted it in is still open there, take it over: once the server says that it is taken over, this accept can no longer be made. Then read what the draft changes: the proposal is listed there if the draft holds it. If that session is no longer open, it has ended, and nothing more can go into its draft; but this accept may have been made before that. Read the queue then. If it still lists the proposal, this was not made, or the draft was discarded, or it was published without it. If it no longer lists the proposal, that was accepted and published, or rejected, by you or by another operator. If it was accepted, the latest release (aibi show <dataset> <descriptor>, with the id of each) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
    done: "An accept of a proposal sent before this page locked was made: the proposal went into the draft. The lock ended this page's hold: to go on with that session, take it over if it is still open.",
    refused: "The server refused an accept of a proposal sent before this page locked, so it was not made and the draft was left as it was.",
    gone: "The server refused an accept of a proposal sent before this page locked, so it was not made: the session, its draft or the proposal was no longer as this page showed it, or no session was open.",
    "not-made": "An accept of a proposal was not made: the server refused this page's request before it did anything.",
    unsent: "An accept of a proposal was not sent: this page locked first.",
  },
  confirm: {
    interrupted: "A confirmation was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you confirmed it in is still open there, take it over: once the server says that it is taken over, this confirmation can no longer be made. Then read what its draft holds: it says there that you stated what this confirms, and when, if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this confirmation may have been made before that. Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each). If it says there that you stated what this confirms, and at the time you sent this, it was made and published. If it does not, this was not made, or the draft was discarded, or what it confirmed was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
    unknown: "Nothing is known of a confirmation sent before this page locked: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you confirmed it in is still open there, take it over: once the server says that it is taken over, this confirmation can no longer be made. Then read what its draft holds: it says there that you stated what this confirms, and when, if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this confirmation may have been made before that. Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each). If it says there that you stated what this confirms, and at the time you sent this, it was made and published. If it does not, this was not made, or the draft was discarded, or what it confirmed was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
    done: "A confirmation sent before this page locked was made: it went into the draft. The lock ended this page's hold: to go on with that session, take it over if it is still open.",
    refused: "The server refused a confirmation sent before this page locked, so it was not made and the draft was left as it was.",
    gone: "The server refused a confirmation sent before this page locked, so it was not made: the session or its draft was no longer the one this page showed, or no session was open.",
    "not-made": "A confirmation was not made: the server refused this page's request before it did anything.",
    unsent: "A confirmation was not sent: this page locked first.",
  },
  set: {
    interrupted: "A change of a label, a definition or a key was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you made it in is still open there, take it over: once the server says that it is taken over, this change can no longer be made. Then read what its draft holds: the field has what you gave it there, stated by you at the time you sent this, if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this change may have been made before that. Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each). If the field has what you gave it there, stated by you at the time you sent this, it was made and published. If it does not, this was not made, or the draft was discarded, or the field was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
    unknown: "Nothing is known of a change of a label, a definition or a key sent before this page locked: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you made it in is still open there, take it over: once the server says that it is taken over, this change can no longer be made. Then read what its draft holds: the field has what you gave it there, stated by you at the time you sent this, if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this change may have been made before that. Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each). If the field has what you gave it there, stated by you at the time you sent this, it was made and published. If it does not, this was not made, or the draft was discarded, or the field was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
    done: "A change of a label, a definition or a key sent before this page locked was made: the draft was given what you gave. The lock ended this page's hold: to go on with that session, take it over if it is still open.",
    refused: "The server refused a change of a label, a definition or a key sent before this page locked, so it was not made and the draft was left as it was.",
    gone: "The server refused a change of a label, a definition or a key sent before this page locked, so it was not made: the session or its draft was no longer the one this page showed, or no session was open.",
    "not-made": "A change of a label, a definition or a key was not made: the server refused this page's request before it did anything.",
    unsent: "A change of a label, a definition or a key was not sent: this page locked first.",
  },
  remove: {
    interrupted: "A removal of a field was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you removed it in is still open there, take it over: once the server says that it is taken over, this removal can no longer be made. Then read what its draft holds: it holds no value for the field if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that. Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each). If it holds no value for the field, that was removed and published, by you or by another operator. If it holds one, this was not made, or the draft was discarded, or the field was given a value after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
    unknown: "Nothing is known of a removal of a field sent before this page locked: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you removed it in is still open there, take it over: once the server says that it is taken over, this removal can no longer be made. Then read what its draft holds: it holds no value for the field if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that. Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each). If it holds no value for the field, that was removed and published, by you or by another operator. If it holds one, this was not made, or the draft was discarded, or the field was given a value after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
    done: "A removal of a field sent before this page locked was made: it went into the draft. The lock ended this page's hold: to go on with that session, take it over if it is still open.",
    refused: "The server refused a removal of a field sent before this page locked, so it was not made and the draft was left as it was.",
    gone: "The server refused a removal of a field sent before this page locked, so it was not made: the session or its draft was no longer the one this page showed, or no session was open.",
    "not-made": "A removal of a field was not made: the server refused this page's request before it did anything.",
    unsent: "A removal of a field was not sent: this page locked first.",
  },
  remove_descriptor: {
    interrupted: "A removal of a whole descriptor was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you removed it in is still open there, take it over: once the server says that it is taken over, this removal can no longer be made. Then read what its draft holds: the descriptor is not among it if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that. Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each). If there is no descriptor with that id there, this was made and published, by you or by another operator, or that release never had it. If there is one, this was not made, or the draft was discarded, or the descriptor was written anew after it, or the release without it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
    unknown: "Nothing is known of a removal of a whole descriptor sent before this page locked: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again. If the session you removed it in is still open there, take it over: once the server says that it is taken over, this removal can no longer be made. Then read what its draft holds: the descriptor is not among it if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that. Look at the latest release then (aibi show <dataset> <descriptor>, with the id of each). If there is no descriptor with that id there, this was made and published, by you or by another operator, or that release never had it. If there is one, this was not made, or the draft was discarded, or the descriptor was written anew after it, or the release without it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
    done: "A removal of a whole descriptor sent before this page locked was made: the draft no longer holds the descriptor. The lock ended this page's hold: to go on with that session, take it over if it is still open.",
    refused: "The server refused a removal of a whole descriptor sent before this page locked, so it was not made and the draft was left as it was.",
    gone: "The server refused a removal of a whole descriptor sent before this page locked, so it was not made: the session or its draft was no longer the one this page showed, or no session was open.",
    "not-made": "A removal of a whole descriptor was not made: the server refused this page's request before it did anything.",
    unsent: "A removal of a whole descriptor was not sent: this page locked first.",
  },
  publish: {
    interrupted:
      "A publish of a draft was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again, and look at its releases first, whether or not a session is open. A new one may be this publish's or another operator's: if it holds your changes, the draft was published. One that was withdrawn since can have been it, and shows nothing of what it held. If there is none, and the session you published from is still open, take that one over: once the server says that it is taken over, this publish can no longer be made. If the server says that the dataset is busy, the publish may be running: read the dataset again. If that session is no longer open, and no new release holds your changes or was withdrawn, the publish was not made, and can no longer be. Another session can be open there: this notice is no reason to take that one over.",
    unknown:
      "Nothing is known of a publish of a draft sent before this page locked: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the dataset again, and look at its releases first, whether or not a session is open. A new one may be this publish's or another operator's: if it holds your changes, the draft was published. One that was withdrawn since can have been it, and shows nothing of what it held. If there is none, and the session you published from is still open, take that one over: once the server says that it is taken over, this publish can no longer be made. If the server says that the dataset is busy, the publish may be running: read the dataset again. If that session is no longer open, and no new release holds your changes or was withdrawn, the publish was not made, and can no longer be. Another session can be open there: this notice is no reason to take that one over.",
    done: "A publish sent before this page locked was made: the draft was published as a release, and the session has ended.",
    refused: "The server refused a publish of a draft sent before this page locked, so nothing was published and the draft was left as it was.",
    gone: "The server refused a publish of a draft sent before this page locked, so nothing was published: the session, what its draft changed or the latest release was no longer what this page showed, or no session was open.",
    "not-made": "Nothing was published: the server refused this page's request before it did anything.",
    unsent: "A publish of a draft was not sent: this page locked first.",
  },
  reject: {
    interrupted:
      "A rejection was being sent when this page locked. Nothing is known of it: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the queue again. If it still lists the proposal, this was not made so far, and can still be. If it no longer lists the proposal, that was rejected, or accepted and published, by you or by another operator. If it was accepted, the latest release (aibi show <dataset> <descriptor>, with the id of each) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn.",
    unknown:
      "Nothing is known of a rejection sent before this page locked: it may have been made, and if not, the request may still arrive and make it. After unlocking, read the queue again. If it still lists the proposal, this was not made so far, and can still be. If it no longer lists the proposal, that was rejected, or accepted and published, by you or by another operator. If it was accepted, the latest release (aibi show <dataset> <descriptor>, with the id of each) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn.",
    done: "A rejection sent before this page locked was made.",
    refused: "The server refused a rejection sent before this page locked, so it was not made.",
    gone: "The server refused a rejection sent before this page locked: the proposal was no longer open. An earlier rejection of yours may be why.",
    "not-made": "A rejection was not made: the server refused this page's request before it did anything.",
    unsent: "A rejection was not sent: this page locked first.",
  },
  take_over: {
    interrupted: "A take-over of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again. If the session you took over is still open there, take it over again before you go on. If it is no longer open, it has ended, and there is nothing to take over. Another session can be open there: this notice is no reason to take that one over.",
    unknown: "Nothing is known of a take-over of a session sent before this page locked: after unlocking, read the dataset again. If the session you took over is still open there, take it over again before you go on. If it is no longer open, it has ended, and there is nothing to take over. Another session can be open there: this notice is no reason to take that one over.",
    done: "A take-over of a session sent before this page locked was made. The lock ended this page's hold: to go on with that session, take it over again if it is still open.",
    refused: "The server refused a take-over of a session sent before this page locked, so it was not made.",
    gone: "The server refused a take-over sent before this page locked: the session or its draft was no longer the one this page showed, or no session was open.",
    "not-made": "A take-over of a session was not made: the server refused this page's request before it did anything.",
    unsent: "A take-over of a session was not sent: this page locked first.",
  },
  discard: {
    interrupted: "A discard of a session was being sent when this page locked. Nothing is known of it: after unlocking, read the dataset again. If the session you discarded is still open there, the request can still arrive and end it; to go on with it, take it over. If it is no longer open, it has ended: by this discard, or by another operator, who may have published its draft. Another session can be open there: this notice is no reason to take that one over.",
    unknown: "Nothing is known of a discard of a session sent before this page locked: after unlocking, read the dataset again. If the session you discarded is still open there, the request can still arrive and end it; to go on with it, take it over. If it is no longer open, it has ended: by this discard, or by another operator, who may have published its draft. Another session can be open there: this notice is no reason to take that one over.",
    done: "A discard sent before this page locked was made: the session was ended and its draft discarded.",
    refused: "The server refused a discard of a session sent before this page locked, so nothing was discarded.",
    gone: "The server refused a discard sent before this page locked, so nothing was discarded: the session or what its draft changed was no longer what this page showed, or no session was open.",
    "not-made": "A discard of a session was not made: the server refused this page's request before it did anything.",
    unsent: "A discard of a session was not sent: this page locked first.",
  },
} as const satisfies Readonly<Record<PastFate["operation"], Readonly<Record<Exclude<PastFate["state"], Apart>, string>>>>;

/** What is said of an import refused since every release of the dataset was withdrawn (D472): fixed. */
export const WITHDRAWN =
  `The server refused an import sent before this page locked, so nothing was imported: there is a dataset with that id, and every release of it was withdrawn. ${ONE_OF_THEM} To import the file, give another id, or import it under that one ${AFTER_WITHDRAWAL}` as const;

/** What is said of a re-import that the server asked about, and of one that would change nothing (D475): fixed. */
export const ASKS =
  "The server refused a re-import sent before this page locked, so nothing was published: it asks about something that an operator set here, and this page cannot answer. To answer, unlock, read the dataset and send the file from here again: the notice then says how.";
export const UNCHANGED = "The server refused a re-import sent before this page locked, so nothing was published: the file gave the latest release again.";

/** What is said of an import whose file was sent before a lock and whose import had not left (D473): fixed. */
export const EARLY = {
  uploading: "The file of an import was being sent before this page locked, and its import was not. Nothing was imported. The file may be on the server. To import it, choose it again after unlocking.",
  uploaded: "The file of an import was sent before this page locked, and its import was not. Nothing was imported. The file reached the server and can still be there. To import it, choose it again after unlocking.",
  changed:
    "The file of an import sent before this page locked changed while it was being sent, or could not be read any more, so its import was not sent. Nothing was imported. What reached the server can stay there. To import the file, choose it again after unlocking.",
} as const satisfies Readonly<Record<Exclude<Phase, "importing">, string>>;

/** The other fixed words. */
export const WORDS = { dismiss: "Dismiss this notice", dismissed: "The notice was dismissed." } as const;

/** What is said of a write sent before a lock. */
function toldOf({ operation, state, phase }: Pick<PastFate, "operation" | "state"> & { readonly phase: Phase | undefined }): (typeof TOLD)[PastFate["operation"]][Exclude<PastFate["state"], Apart>] | (typeof EARLY)[keyof typeof EARLY] | typeof WITHDRAWN | typeof ASKS | typeof UNCHANGED {
  if (phase !== undefined && phase !== "importing") {
    return EARLY[phase];
  }
  switch (state) {
    case "withdrawn":
      return WITHDRAWN;
    case "asks":
      return ASKS;
    case "unchanged":
      return UNCHANGED;
    default:
      return TOLD[operation][state];
  }
}

/** What is said of a text that a person had typed when the page locked, which was not known to be in a draft (D483): fixed. */
export const DROPPED = "A text that you had typed into a form was not known to be in a draft when this page locked, and it is gone: this page keeps no such text over a lock. If a notice here says that a change was sent, go by that one first. Otherwise type the text again.";

/** The writes sent before a lock that a person has not dismissed, and that a typed text was dropped at one. */
export function LockedFates(): ReactElement {
  const past = useSyncExternalStore(fates.subscribe, fates.past);
  const dropped = useSyncExternalStore(fates.subscribe, fates.dropped);
  const [left, setLeft] = useState<readonly PastFate[] | null>(null);
  const [gone, setGone] = useState(false);
  return (
    <>
      <div role="status">
        {dropped ? (
          <div className="fate">
            <p>{DROPPED}</p>
            <p>
              <button
                type="button"
                onClick={() => {
                  fates.dismissDropped();
                  setGone(true);
                }}
              >
                {WORDS.dismiss}
              </button>
            </p>
          </div>
        ) : null}
        {past.map(({ id, operation, state, phase }) => (
          <div className="fate" key={keyOf(id)}>
            <p>{toldOf({ operation, state, phase })}</p>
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
      {gone && !dropped ? <Line>{WORDS.dismissed}</Line> : null}
      {left === past ? <Line key={keyOf(past.length)}>{WORDS.dismissed}</Line> : null}
    </>
  );
}
