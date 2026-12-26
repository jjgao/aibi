/**
 * The curation queue (D462; D427's R85, §5.1, D250): the release it is of, how many items the server
 * left out, and its four sections in the server's order, each entry with its evidence as data: the
 * fields of the release nobody confirmed, what nobody declared, the open proposals (`Proposals.tsx`) and
 * the import report's notes (`Notes.tsx`). Every queue says that its values are the release's; one read
 * as of a chosen release says besides which of its parts are not (`AS_OF`).
 *
 * **What the server left out** (`truncated`) is the tail of the four sections as one list, so an empty
 * section is known to be empty only where nothing was left out or a later section holds an entry
 * (`Empty`), and the list breaks off after the last entry of the last section that holds one: that
 * is said there, once every entry before it is shown.
 *
 * An open proposal can be rejected from here (`Reject.tsx`, D464): this module hands it the queue and the
 * proposal, and imports nothing that writes. Where this page holds the dataset's session one can be accepted too
 * (`Accept.tsx`, D467), at a place of its own (`onAccept`); `beside` is the state the queue was read with. `Behind` says of a queue that it was asked for before a write to
 * its dataset ended.
 */
import type { ReactElement } from "react";

import { isZero, Num } from "../api";
import { type ReadAnswer, wordOf } from "../api/reads";
import { Lined } from "../layout/Block";
import { Json } from "../layout/Json";
import { AcceptButton, type Beside, Offer } from "./Accept";
import { Behind } from "./Fate";
import { Note } from "./Notes";
import { Paged } from "./Paged";
import { Evidence, Place, Proposal } from "./Proposals";
import { Reject } from "./Reject";

/** The queue, as its read gives it. */
export type Queued = ReadAnswer<"queue">;

type Field = Queued["fields"][number];

/** The fixed words of the queue. */
export const WORDS = {
  released: "Its values are this release's, not an open draft's.",
  complete: "The server left nothing out of this answer.",
  none: "None.",
  leftOut: "None in this answer: the server left items out.",
  breaksOff: "The server left items out from here on.",
  fields: "In the release, not confirmed",
  undeclared: "Not declared",
  proposals: "Open proposals",
  notes: "Import report",
  changes: "A proposal changes nothing until it is accepted and published; the release may already hold the same value.",
  nobody: "nobody declared this",
  noCoverage: "the coverage is not declared",
  unknown: "status not known to this page:",
} as const;

/** The words of a queue read as of a chosen release: fixed. */
export const AS_OF =
  "This queue is as of a release you chose. Its proposals are the ones open now: whether one is made against the latest published release is judged against that release, not this one, and whether one is accepted is judged against the draft open now.";

/** What each section's list shows more of, in its button's words: fixed. */
const WHAT = { fields: <>fields not confirmed</>, undeclared: <>items not declared</>, proposals: <>open proposals</>, notes: <>notes</> } as const;

/** The words of an unconfirmed field's status. */
const STATUS = { imported_default: "filled in by convention", proposed: "a proposed value the release already carries" } as const;

/** One field of the release that nobody confirmed. */
function Unconfirmed({ value }: { readonly value: Field }): ReactElement {
  const status = wordOf(value.status, "QueueField.status");
  return (
    <div className="entry field">
      <Place kind={value.kind} descriptor={value.descriptor} pointer={value.pointer} />
      <p>
        <span className="status">
          {status === null ? (
            <>
              {WORDS.unknown} <Lined value={value.status} />
            </>
          ) : (
            STATUS[status]
          )}
        </span>
        , by <Lined value={value.by} /> at <Lined value={value.at} />
      </p>
      <div className="effect">
        Value: <Json value={value.value} />
      </div>
      <Evidence value={value.evidence} />
    </div>
  );
}

/** One field nobody declared. */
function Undeclared({ value }: { readonly value: Queued["undeclared"][number] }): ReactElement {
  return (
    <div className="entry undeclared">
      <Place kind={value.kind} descriptor={value.descriptor} pointer={value.pointer} whole={WORDS.noCoverage} />
      <p>{WORDS.nobody}</p>
    </div>
  );
}

/** One open proposal, its accept and its rejection. */
function Open({ queue, value, beside, onAccept }: { readonly queue: Queued; readonly value: Queued["proposals"][number]; readonly beside: Beside; readonly onAccept: (proposal: Queued["proposals"][number]) => void }): ReactElement {
  return (
    <>
      <Proposal value={value} />
      <AcceptButton queue={queue} beside={beside} proposal={value} onAccept={onAccept} />
      <Reject queue={queue} proposal={value} />
    </>
  );
}

/** Where the server's answer breaks off, after the last entry of the last section that holds one. */
function breaks(sure: boolean): ReactElement | null {
  return sure ? null : <p className="state">{WORDS.breaksOff}</p>;
}

/** A section with no entry: whether that is known (nothing was left out, or a later section holds an
 * entry, so that this one is complete). */
function Empty({ sure }: { readonly sure: boolean }): ReactElement {
  return <p className="state">{sure ? WORDS.none : WORDS.leftOut}</p>;
}

/** The curation queue; `asOf` for one read as of a chosen release. */
export function Queue({ answer, asOf, beside, onAccept }: { readonly answer: Queued; readonly asOf: boolean; readonly beside: Beside; readonly onAccept: (proposal: Queued["proposals"][number]) => void }): ReactElement {
  // Whether each section is complete, from the last one back.
  const whole = isZero(answer.truncated);
  const proposals = whole || answer.notes.length > 0;
  const undeclared = proposals || answer.proposals.length > 0;
  const fields = undeclared || answer.undeclared.length > 0;
  return (
    <>
      <p className="title">
        Dataset <Lined value={answer.dataset} whole />, release @<Num value={answer.label} />
      </p>
      <p className="meta">
        Manifest <Lined value={answer.release} whole />
      </p>
      <Behind answer={answer} what="queue" />
      <p>{WORDS.released}</p>
      {asOf ? <p className="as-of">{AS_OF}</p> : null}
      {whole ? (
        <p>{WORDS.complete}</p>
      ) : (
        <p className="truncated">
          Items the server left out of this answer: <Num value={answer.truncated} />.
        </p>
      )}
      <section aria-label="fields not confirmed">
        <h3>{WORDS.fields}</h3>
        {answer.fields.length === 0 ? (
          <Empty sure={fields} />
        ) : (
          <Paged members={answer.fields} step={20} what={WHAT.fields} each={(value) => <Unconfirmed value={value} />} end={breaks(fields)} />
        )}
      </section>
      <section aria-label="not declared">
        <h3>{WORDS.undeclared}</h3>
        {answer.undeclared.length === 0 ? (
          <Empty sure={undeclared} />
        ) : (
          <Paged members={answer.undeclared} step={20} what={WHAT.undeclared} each={(value) => <Undeclared value={value} />} end={breaks(undeclared)} />
        )}
      </section>
      <section aria-label="open proposals">
        <h3>{WORDS.proposals}</h3>
        <p>{WORDS.changes}</p>
        <Offer queue={answer} beside={beside} />
        {answer.proposals.length === 0 ? (
          <Empty sure={proposals} />
        ) : (
          <Paged members={answer.proposals} step={20} what={WHAT.proposals} each={(value) => <Open queue={answer} value={value} beside={beside} onAccept={onAccept} />} end={breaks(proposals)} />
        )}
      </section>
      <section aria-label="import report">
        <h3>{WORDS.notes}</h3>
        {answer.notes.length === 0 ? (
          <Empty sure={whole} />
        ) : (
          <Paged members={answer.notes} step={20} what={WHAT.notes} each={(value) => <Note value={value} />} end={breaks(whole)} />
        )}
      </section>
    </>
  );
}
