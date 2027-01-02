/**
 * What became of the writes sent since the unlock (D464; D427's R89): each that a person has not dismissed,
 * above the places, so that no navigation and no new reading loses one. The seam keeps them (`fates`,
 * `src/api/writes.ts`), and this module, with `LockedFate.tsx`, is the only one that reads them (a lint row).
 * It stands inside the shell's unlocked branch: at a lock it is unmounted with the dataset's id and the
 * number it showed (R97), and `LockedFate.tsx` says what is left to say. The screens ask it, through the same
 * subscription, whether an answer is behind a write (`Behind`, `useBehind`) and whether this page holds the
 * session one shows (`useHeld`, D465), or whether an import has ended that the list of datasets may lack
 * (`useUnlisted`, D474). A `done` import's notice holds what its answer says of the release (`Import.tsx`).
 *
 * **What is said** is what is known of the write, never of the page: a write of which nothing is known
 * is never said to be made, refused or not sent (R89). A refusal's own words are shown as every refusal's.
 * Of a publish the notice names the manifest that its release has if it is made, by which a person can tell from the
 * dataset whether it was, and once it is done what the server says it published (`Released.tsx`, D479). Of a write of a
 * session of which nothing is known it gives the session's number: another can be open by then, and is never to be taken
 * over because of the notice (`tests/unit/fate-orders.test.ts` holds each notice to every order of events). The words of a
 * refusal say whose session is open, and since when, where one is why (`Store.whose`): they too send nobody to it.
 * A fate is a group named by its heading, which is its legend. The heading takes the focus as the write
 * goes out, and its one line (`role="status"`, the same node throughout) says each change after it.
 */
import { type ReactElement, type ReactNode, useState, useSyncExternalStore } from "react";

import { type BoxedRefusals, type DatasetId, idOf, Num, type ServerText } from "../api";
import { type Fate, type FateState, fates, keepsTyped, type Phase } from "../api/writes";
import { Lined } from "../layout/Block";
import { keyOf } from "../layout/key";
import { Refusal, Refusals } from "../layout/Refusal";
import { Heading, Line, Present } from "./Focus";
import { Imported } from "./Import";
import { Paged } from "./Paged";
import { Released } from "./Released";
import { Latest, ToAnswer } from "./Ways";

/** An answer of a read that can be behind a write, and what shows a session: as the seam takes them. */
type Answer = Parameters<typeof fates.behind>[0];
type Showing = Parameters<typeof fates.held>[0];

/** What is said of a write, by what it is and what became of it: fixed. */
export const TOLD = {
  import_dataset: {
    out: "The file is on the server, and its import is being made. Nothing is known of it yet. If this page locks or closes now, the import goes on, and this page cannot say how it ended.",
    slow: "No answer has come in 45 seconds, and nothing is known of this import yet: a large file can take many minutes. This page goes on waiting, and sends no other write until it ends. If this page locks or closes, the import goes on, and this page cannot say how it ended. It locks after ten minutes without a key, a click, the wheel, a touch or a change in a field; moving the mouse does not count.",
    done: "The file was imported, and its release is published: readers see it now. Read the dataset again to see it.",
    refused: "The server refused this import, so nothing was imported. A file that reached the server stays there. To try again, choose the file again.",
    gone: "The server refused this import, so nothing was imported: a release of the dataset is published already, by another operator or by an earlier import of yours. Read the dataset before you go on. This page imports no new release of a dataset; the command line does (aibi reimport).",
    "not-made": "Nothing was imported: the server refused this page's request before it did anything. A file that reached the server stays there. To try again, choose the file again.",
    unknown:
      "Nothing is known of this import. It may still be running, and its release can appear later: that none is there yet does not say that it failed. Read the datasets again, and do not import the file under another id until this is settled. A new release there may also be another operator's.",
  },
  reimport: {
    out: "The file is on the server, and its import is being made. Nothing is known of it yet. If this page locks or closes now, the import goes on, and this page cannot say how it ended.",
    slow: "No answer has come in 45 seconds, and nothing is known of this re-import yet: a large file can take many minutes. This page goes on waiting, and sends no other write until it ends. If this page locks or closes, the import goes on, and this page cannot say how it ended. It locks after ten minutes without a key, a click, the wheel, a touch or a change in a field; moving the mouse does not count.",
    done: "The file was imported, and its release is published: readers see it now. Read the dataset again to see it.",
    refused: "The server refused this, so nothing was published. A file that reached the server stays there. To try again, choose it again.",
    gone: "The server refused this, so nothing was published: the latest release is no longer the one this page showed, or there is none. Read the dataset again.",
    "not-made": "Nothing was published: the server refused this page's request before it did anything. A file that reached the server stays there. To try again, choose the file again.",
    unknown:
      "Nothing is known of this re-import. Read the dataset again, and compare its latest release with the one that was to be replaced, named below. If it is the same, this may still be running, or have been refused, or never have arrived. You can send the file again from there: the server refuses it while one runs, and where nothing would change. If it is a later one, this one may have been published, or another operator's. If it is an earlier one, or there is none, that release was withdrawn since, and this one may have been published before that and withdrawn too.",
  },
  open: {
    out: "The opening is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this opening yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the opening then, and the dataset has to be read again after unlocking.",
    done: "The session is open, and this page holds it. Read the dataset again to go on with it.",
    refused: "The server refused this opening, so no session was opened. To try again, read the dataset again and open a session from there, once none is open.",
    gone: "The server refused this opening, so no session was opened: the latest release is no longer the one this page showed. Read the dataset again.",
    "not-made": "No session was opened: the server refused this page's request before it did anything. To try again, read the dataset again and open a session from there.",
    unknown:
      "Nothing is known of this. Read the dataset again. A session shown there under your name may be the one: take it over to go on. One opened under another name is another operator's: this notice is no reason to take it over. If none is shown under your name, the request may still arrive and open one.",
  },
  accept: {
    out: "The accept is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this accept yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the accept then, and the dataset has to be read again after unlocking.",
    done: "The draft holds the proposal now. It is marked accepted when the session is published. Read the queue again to go on.",
    refused: "The server refused this accept, so it was not made and the draft is as it was. This page still holds the session. To try again, read the queue again and accept the proposal from there.",
    gone: "The server refused this accept, so it was not made. One of these is so: the session or its draft is no longer the one this page showed; no session is open; the proposal proposes something else now; it is not open, or the draft accepted it already. Read the dataset again before you go on.",
    "not-made": "The accept was not made: the server refused this page's request before it did anything. To try again, read the queue again and accept the proposal from there.",
    unknown:
      "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it. Read the dataset again. If the session with the number below is still open there, take it over: once the server says that it is taken over, this accept can no longer be made. Then read what the draft changes: the proposal is listed there if the draft holds it. If that session is no longer open, it has ended, and nothing more can go into its draft; but this accept may have been made before that. Read the queue then. If it still lists the proposal, this was not made, or the draft was discarded, or it was published without it. If it no longer lists the proposal, that was accepted and published, or rejected, by you or by another operator. If it was accepted, the latest release (the command below) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
  },
  confirm: {
    out: "The confirmation is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this confirmation yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the confirmation then, and the dataset has to be read again after unlocking.",
    done: "The draft holds what you confirmed as stated by you now. What is published does not change before the session is published.",
    refused: "The server refused this confirmation, so it was not made and the draft is as it was. This page still holds the session. To try again, read the descriptor again and confirm it from there.",
    gone: "The server refused this confirmation, so it was not made: the session or its draft is no longer the one this page showed, or no session is open. This page no longer holds the session. Read the dataset again.",
    "not-made": "The confirmation was not made: the server refused this page's request before it did anything. To try again, read the descriptor again and confirm it from there.",
    unknown:
      "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it. Read the dataset again. If the session with the number below is still open there, take it over: once the server says that it is taken over, this confirmation can no longer be made. Then read what its draft holds: it says there that you stated what this confirms, and when, if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this confirmation may have been made before that. Look at the latest release then (the command below). If it says there that you stated what this confirms, and at the time you sent this, it was made and published. If it does not, this was not made, or the draft was discarded, or what it confirmed was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
  },
  set: {
    out: "The change is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this change yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the change then, and the dataset has to be read again after unlocking.",
    done: "The draft holds what you gave it, as stated by you. What is published does not change before the session is published.",
    refused: "The server refused this change, so it was not made and the draft is as it was. This page still holds the session. To try again, send it again from the form if it still stands below, or read the descriptor again and give it there.",
    gone: "The server refused this change, so it was not made: the session or its draft is no longer the one this page showed, or no session is open. This page no longer holds the session. Read the dataset again.",
    "not-made": "The change was not made: the server refused this page's request before it did anything. To try again, send it again from the form if it still stands below, or read the descriptor again and give it there.",
    unknown:
      "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it. Read the dataset again. If the session with the number below is still open there, take it over: once the server says that it is taken over, this change can no longer be made. Then read what its draft holds: the field has what you gave it there, stated by you at the time you sent this, if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this change may have been made before that. Look at the latest release then (the command below). If the field has what you gave it there, stated by you at the time you sent this, it was made and published. If it does not, this was not made, or the draft was discarded, or the field was changed after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
  },
  remove: {
    out: "The removal is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this removal yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the removal then, and the dataset has to be read again after unlocking.",
    done: "The draft no longer holds the field. What is published does not change before the session is published.",
    refused: "The server refused this removal, so it was not made and the draft is as it was. This page still holds the session. To try again, read the descriptor again and remove the field from there.",
    gone: "The server refused this removal, so it was not made: the session or its draft is no longer the one this page showed, or no session is open. This page no longer holds the session. Read the dataset again.",
    "not-made": "The removal was not made: the server refused this page's request before it did anything. To try again, read the descriptor again and remove the field from there.",
    unknown:
      "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it. Read the dataset again. If the session with the number below is still open there, take it over: once the server says that it is taken over, this removal can no longer be made. Then read what its draft holds: it holds no value for the field if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that. Look at the latest release then (the command below). If it holds no value for the field, that was removed and published, by you or by another operator. If it holds one, this was not made, or the draft was discarded, or the field was given a value after it, or the release that held it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
  },
  remove_descriptor: {
    out: "The removal is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this removal yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the removal then, and the dataset has to be read again after unlocking.",
    done: "The draft no longer holds the descriptor. What is published does not change before the session is published.",
    refused: "The server refused this removal, so it was not made and the draft is as it was. This page still holds the session. To try again, read what the draft holds again and remove the descriptor from there.",
    gone: "The server refused this removal, so it was not made: the session or its draft is no longer the one this page showed, or no session is open. This page no longer holds the session. Read the dataset again.",
    "not-made": "The removal was not made: the server refused this page's request before it did anything. To try again, read what the draft holds again and remove the descriptor from there.",
    unknown:
      "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it. Read the dataset again. If the session with the number below is still open there, take it over: once the server says that it is taken over, this removal can no longer be made. Then read what its draft holds: the descriptor is not among it if this was made. If that session is no longer open, it has ended, and nothing more can go into its draft; but this removal may have been made before that. Look at the latest release then (the command below). If there is no descriptor with that id there, this was made and published, by you or by another operator, or that release never had it. If there is one, this was not made, or the draft was discarded, or the descriptor was written anew after it, or the release without it was withdrawn. Another session can be open there: this notice is no reason to take that one over.",
  },
  publish: {
    out: "The publish is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this publish yet. The release may be published already: the server answers only once the packs' proposers have run. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the publish then, and the dataset has to be read again after unlocking.",
    done: "The draft was published as a release, and the session has ended. Readers who name no release are served the dataset's latest one.",
    refused: "The server refused this publish, so nothing was published and the draft is as it was. This page still holds the session. To try again, read the dataset again and what the draft changes, and publish it from there.",
    gone: "The server refused this publish, so nothing was published. One of these is so: the session is no longer this page's; what its draft changes is no longer what this page showed; the release it was opened from is no longer the latest; or no session is open. This page no longer holds the session. Read the dataset again.",
    "not-made":
      "Nothing was published: the server refused this page's request before it did anything. To try again, read the dataset again and what the draft changes, and publish it from there.",
    unknown:
      "Nothing is known of this publish: it may have been made, and if not, the request may still arrive and make it. Read the dataset again, and look at its releases first. If a new one with the manifest below is listed there, the draft was published. If there is none, and the session with the number below is still open, take that one over: once the server says that it is taken over, this publish can no longer be made. If the server says that the dataset is busy, the publish may be running: read the dataset again. If there is neither that release nor that session, the publish was not made, and can no longer be. Another session can be open there: this notice is no reason to take that one over.",
  },
  reject: {
    out: "The rejection is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this rejection yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the rejection then, and the queue has to be read again after unlocking.",
    done: "The proposal was rejected. A queue read before this can still list it.",
    refused: "The server refused this rejection, so it was not made. To try again, read the queue again and reject the proposal from there.",
    gone: "The server refused this rejection: the proposal was no longer open. An earlier rejection of yours may be why.",
    "not-made":
      "The rejection was not made: the server refused this page's request before it did anything. To try again, read the queue again and reject the proposal from there.",
    unknown:
      "Nothing is known of this: it may have been made, and if not, the request may still arrive and make it. Read the queue again. If it still lists the proposal, this was not made so far, and can still be. If it no longer lists the proposal, that was rejected, or accepted and published, by you or by another operator. If it was accepted, the latest release (the command below) says who stated what was proposed, and when, unless that was changed after it, or the release that held it was withdrawn.",
  },
  take_over: {
    out: "The take-over is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this take-over yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the take-over then, and the dataset has to be read again after unlocking.",
    done: "This page took over the session. Read the dataset again to go on with it.",
    refused: "The server refused this take-over, so it was not made. To try again, read the dataset again. If the session with the number below is still open there, it can be taken over from there. Another session can be open there: this notice is no reason to take that one over.",
    gone: "The server refused this take-over, so it was not made: the session or its draft is no longer the one this page showed, or no session is open. Read the dataset again.",
    "not-made":
      "The take-over was not made: the server refused this page's request before it did anything. To try again, read the dataset again. If the session with the number below is still open there, it can be taken over from there. Another session can be open there: this notice is no reason to take that one over.",
    unknown:
      "Nothing is known of this. Read the dataset again. If the session with the number below is still open there, take it over again before you go on. If it is no longer open, it has ended, and there is nothing to take over. Another session can be open there: this notice is no reason to take that one over.",
  },
  discard: {
    out: "The discard is being sent. Nothing is known of it yet.",
    slow: "No answer has come in 45 seconds, and nothing is known of this discard yet. This page goes on waiting, and sends no other write until it ends. Forgetting the token ends the wait: nothing is known of the discard then, and the dataset has to be read again after unlocking.",
    done: "The session was ended and its draft discarded. The proposals accepted in it stay open.",
    refused: "The server refused this discard, so nothing was discarded. To try again, read the dataset again and what the draft changes, and discard it from there.",
    gone: "The server refused this discard, so nothing was discarded: the session is no longer this page's, what its draft changes is no longer what this page showed, or no session is open. This page no longer holds the session. Read the dataset again.",
    "not-made":
      "The discard was not made: the server refused this page's request before it did anything. To try again, read the dataset again and what the draft changes, and discard it from there.",
    unknown:
      "Nothing is known of this. Read the dataset again. If the session with the number below is still open there, the request can still arrive and end it; to go on with it, take it over. If it is no longer open, it has ended: by this discard, or by another operator, who may have published its draft. Another session can be open there: this notice is no reason to take that one over.",
  },
} as const satisfies Readonly<Record<Fate["operation"], Readonly<Record<FateState["kind"] | "slow" | "gone", string>>>>;

/** What is said of an import whose file was sent and whose import had not left, which made nothing (D473), and of one
 * whose file changed while it was sent, which is told once it has ended: fixed. */
export const EARLY = {
  uploading: {
    out: "The file is being sent to the server. Nothing is imported until all of it has arrived. If this page locks or closes before that, the sending stops and nothing is imported.",
    slow: "The file is still being sent, or the server has not answered yet: a large file can take many minutes. Nothing is imported until all of it has arrived. If this page locks or closes before that, the sending stops and nothing is imported. It locks after ten minutes without a key, a click, the wheel, a touch or a change in a field; moving the mouse does not count.",
    unknown: "Nothing was imported: no answer that this page can use came, so the import of the file was not sent. The file may be on the server. A file that changed after it was chosen can be why. To try again, choose the file again.",
  },
  uploaded: {
    out: "The file is on the server. Its import has not been sent yet, and nothing is imported.",
    slow: "The file is on the server. Its import has not been sent yet, and nothing is imported.",
    unknown: "Nothing was imported: the file is on the server, and its import was not sent. To try again, choose the file again.",
  },
  changed: {
    unknown:
      "Nothing was imported: the file changed while it was being sent, or cannot be read any more, so its import was not sent. What reached the server stays there, and it can be a mixture of the file before and after the change. To try again, choose the file again.",
  },
} as const satisfies Readonly<Record<Exclude<Phase, "importing" | "changed">, Readonly<Record<"out" | "slow" | "unknown", string>>> & Record<"changed", Readonly<Record<"unknown", string>>>>;

/** What is said of an import refused since every release of the dataset was withdrawn (D472): fixed. */
export const WITHDRAWN =
  "The server refused this import, so nothing was imported: there is a dataset with this id, and every release of it was withdrawn. A file that reached the server stays there. Read the list of datasets again before you go on. To import the file, give another id, or import it under this one from the command line (aibi import --after-withdrawal).";

/** What is said of a re-import that the server asks about, and of one of a file that gives the release that is there
 * (D475): fixed. */
export const ASKS = "Nothing was published. The server asks about something that an operator set here, and this page cannot answer.";
export const UNCHANGED = "Nothing was published: this file gives the latest release again.";

/** What is said besides of an import refused since the dataset was busy, where an import of this page's may be why. */
export const OWN = "If the server names no open session above, what holds the dataset may be an import that this page sent before and of which nothing is known: it may still be running, and may still publish.";

/** The other fixed words. */
export const WORDS = {
  of: "of the dataset",
  field: "of",
  all: "all",
  dismiss: "Dismiss this notice",
  dismissed: "The notice was dismissed.",
  manifest: "The release has this manifest, if it is published:",
  session: "The session has this number:",
  replaced: "The release that was to be replaced:",
  refusals: "refusals",
} as const;

/** What each write is called: fixed. */
export const TITLES = { import_dataset: "Import", reimport: "Re-import", open: "Opening of a session", accept: "Accept of proposal", confirm: "Confirmation of", remove: "Removal of", remove_descriptor: "Removal of", set: "Change of", reject: "Rejection of proposal", take_over: "Take-over of the session", discard: "Discard of the session and its draft", publish: "Publish of the draft" } as const satisfies Readonly<Record<Fate["operation"], string>>;

/** What a fate offers to read again, a queue or a dataset: fixed. */
export const AGAIN = { queue: "Read the queue again", dataset: "Read the dataset again" } as const;

/** Which of the two: the queue a proposal was rejected or accepted from, and the dataset otherwise, as after an
 * accept of which nothing is known or which was refused for what this page showed, since the session may be to
 * be taken over; none after an import that made nothing, whose dataset may not be there. */
function againOf({ operation, state }: Fate): keyof typeof AGAIN | null {
  if (operation === "import_dataset") {
    return state.kind === "done" || (state.kind === "refused" && state.gone) || (state.kind === "unknown" && state.phase === "importing") ? "dataset" : null;
  }
  const lost = state.kind === "unknown" || (state.kind === "refused" && state.gone);
  return operation === "reject" || (operation === "accept" && !lost) ? "queue" : "dataset";
}

/** What is said of an answer asked for before a write to its dataset ended, or while one is out: fixed. */
export const BEHIND = {
  queue: "This queue was asked for before the last write sent from this page to its dataset ended: it can list a proposal that is no longer open, or one as accepted in a draft that is gone.",
  state: "This was asked for before the last write sent from this page to this dataset ended: its session can have changed since. Read the dataset again before you go on with the session.",
  list: "This list was asked for before the last import sent from this page ended, so it may lack that import's dataset. Read the list again to see whether the dataset is there; another file can be imported from there.",
  sending: "An import sent from this page has not ended yet, so this list may lack its dataset. Its notice above says what is known of it. Once it has ended, read the list again; another file can be imported from there.",
  changes: "These changes were asked for before the last write sent from this page to this dataset ended: the draft can have changed since, or have been published or discarded. Read the dataset again before you go on with the session.",
  descriptors: "This was asked for before the last write sent from this page to this dataset ended: the draft can have changed since, or have been published or discarded. Read the dataset again, and what its draft holds from there.",
} as const;

type Early = (typeof EARLY)["uploading" | "uploaded"];

/** What is said of a fate. */
function toldOf({ operation, state }: Fate): (typeof TOLD)[Fate["operation"]][FateState["kind"] | "slow" | "gone"] | Early[keyof Early] | (typeof EARLY)["changed"]["unknown"] | typeof WITHDRAWN | typeof ASKS | typeof UNCHANGED {
  const early = "phase" in state && state.phase !== "importing" ? state.phase : null;
  const told = early === null ? TOLD[operation] : { ...TOLD[operation], ...EARLY[early] };
  if (state.kind === "out") {
    return state.slow ? told.slow : told.out;
  }
  if (state.kind === "refused" && state.withdrawn === true) {
    return WITHDRAWN;
  }
  if (state.kind === "refused" && (state.asks === true || state.unchanged === true)) {
    return state.asks === true ? ASKS : UNCHANGED;
  }
  return state.kind === "refused" && state.gone ? told.gone : told[state.kind];
}

/** Goes to what a write was sent from, read anew: a dataset's queue or its state. */
type Again = (what: "queue" | "dataset", dataset: DatasetId, name: ServerText) => void;

/** The refusals of a re-import, twenty at a time: there is one for each thing that it asks about. */
const paged = (refusals: BoxedRefusals): ReactElement => <Paged members={refusals} step={20} what={<>{WORDS.refusals}</>} each={(refusal) => <Refusal value={refusal} />} />;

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
  const again = againOf(fate);
  return (
    <fieldset className="fate">
      <legend>
        <Heading level={2} taken>
          {TITLES[fate.operation]}{" "}
          {"proposal" in fate ? (
            <>
              <Num value={fate.proposal} />{" "}
            </>
          ) : null}
          {"pointer" in fate ? (
            <>
              {fate.pointer === null ? WORDS.all : <Lined value={fate.pointer} whole />} {WORDS.field} <Lined value={fate.descriptor} whole />{" "}
            </>
          ) : null}
          {WORDS.of} <Lined value={dataset} whole />
        </Heading>
      </legend>
      <p role="status">{toldOf(fate)}</p>
      {"draft" in fate && (state.kind === "out" || state.kind === "unknown") ? (
        <p>
          {WORDS.manifest} <Lined value={fate.draft} whole />
        </p>
      ) : null}
      {"session" in fate && (state.kind === "unknown" || (fate.operation === "take_over" && (state.kind === "refused" || state.kind === "not-made"))) ? (
        <p>
          {WORDS.session} <Num value={fate.session} />
        </p>
      ) : null}
      {"replaced" in fate && state.kind === "unknown" && (state.phase ?? "importing") === "importing" ? (
        <p>
          {WORDS.replaced} @<Num value={fate.replaced.label} /> · manifest <Lined value={fate.replaced.release} whole />
        </p>
      ) : null}
      {"descriptor" in fate && state.kind === "unknown" ? <Latest dataset={dataset} descriptor={fate.descriptor} /> : null}
      {state.kind === "done" && state.released !== undefined ? <Released release={state.released} /> : null}
      {state.kind === "done" && state.published !== undefined ? <Imported published={state.published} /> : null}
      {state.kind === "refused" ? <Refusals refused={state} list={fate.operation === "reimport" ? paged : undefined} /> : null}
      {"sent" in fate && state.kind === "refused" && state.asks === true ? <ToAnswer dataset={dataset} original={fate.sent.original} name={fate.sent.name} manifest={fate.replaced.release} /> : null}
      {state.kind === "unknown" && state.said !== undefined ? <Refusals refused={state.said} unsettled /> : null}
      {state.kind === "refused" && state.own === true ? <p>{OWN}</p> : null}
      {state.kind === "out" ? null : (
        <p>
          {id === null || again === null ? null : (
            <>
              <button
                type="button"
                onClick={() => {
                  onAgain(again, id, dataset);
                }}
              >
                {AGAIN[again]}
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

/** Whether the list of datasets, asked for as the caller was mounted, may lack one that an import sent from this page
 * made or met: one is out (`sending`), or has ended since (`list`); `null` where neither is so. */
export function useUnlisted(): "sending" | "list" | null {
  const ended = useSyncExternalStore(fates.subscribe, fates.imports);
  const out = useSyncExternalStore(fates.subscribe, () => fates.live().some((fate) => fate.operation === "import_dataset" && fate.state.kind === "out"));
  const [asked] = useState(ended);
  return out ? "sending" : ended !== asked ? "list" : null;
}

/** A form for what a person types (D483), which `holds` a text that is not known to be in a draft: the seam is told so while
 * the form is in the page. */
export function Keeps({ holds, children }: { readonly holds: boolean; readonly children: ReactNode }): ReactElement {
  return (
    <Present
      onPresent={(present) => {
        keepsTyped(present && holds);
      }}
    >
      {children}
    </Present>
  );
}

/** Whether a write of a descriptor, as it was read in this one answer, is out: this box is no other answer's, and a form's own. */
export const useSending = (descriptor: ServerText): boolean => useSyncExternalStore(fates.subscribe, () => fates.live().some((fate) => fate.state.kind === "out" && "descriptor" in fate && fate.descriptor === descriptor));

/** Whether this page holds the session an answer shows, at the draft it shows; not where it shows none. */
export function useHeld(shown: Showing | null): boolean {
  return useSyncExternalStore(fates.subscribe, () => shown !== null && fates.held(shown));
}

/** Says of an answer that it was asked for before a write to its dataset ended; nothing where it was not. */
export function Behind({ answer, what }: { readonly answer: Answer; readonly what: keyof typeof BEHIND }): ReactElement | null {
  return useBehind(answer) ? <p className="behind">{BEHIND[what]}</p> : null;
}
