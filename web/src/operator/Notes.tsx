/**
 * A note of the import report, as the operator's curation queue gives it (D462; D427's R84, D231,
 * D277): its kind, its subject, its message whole (the server's words and the data tokens between them
 * told apart) in a block of its own (`Message`), its count and the rows it names. The operator's counts are as they are, with
 * no reference: a note that gives none says so and never reads as 0, and a `null` one says why, through
 * `Figure`. The rows are references the report names, five at most, whatever the count: they are never
 * said to be all of them. And a change that a re-import made (`Changed`, D475), which its answer lists beside the notes: its
 * entry and what happened to it, in fixed words, and no value.
 */
import { Fragment, type ReactElement } from "react";

import { Num, type ServerText } from "../api";
import { type ReadAnswer, wordOf, type WordOf } from "../api/reads";
import { Lined, Message } from "../layout/Block";
import { Figure } from "../layout/Figure";
import { keyOf } from "../layout/key";
import { Place } from "./Proposals";

/** A note, as the queue gives it. */
export type Noted = ReadAnswer<"queue">["notes"][number];

/** The words of a note's kind. */
export const KINDS = {
  skipped_source: "a source skipped",
  renamed: "a name changed",
  not_proposed: "nothing proposed",
  dropped: "a proposal dropped",
  unparsed: "cells not parsed",
  gap: "rows not accounted for",
  reimported: "changed by a re-import",
  reshaped: "cells reshaped away",
  assumed: "cells read by a declared assumption",
} as const;

/** The fixed words of a note. */
export const WORDS = {
  unknownKind: "kind not known to this page:",
  noSubject: "no subject",
  noCount: "no count given",
  rows: "rows the report names (at most five)",
} as const;

/** One note. */
export function Note({ value }: { readonly value: Noted }): ReactElement {
  const kind = wordOf(value.kind, "QueueNote.kind");
  const rows = value.rows ?? [];
  return (
    <div className="entry import-note">
      <p>
        <span className="status">
          {kind === null ? (
            <>
              {WORDS.unknownKind} <Lined value={value.kind} />
            </>
          ) : (
            KINDS[kind]
          )}
        </span>
        : {value.subject === undefined ? WORDS.noSubject : <Lined value={value.subject} />}
      </p>
      <p>
        <Message value={value.message} />
      </p>
      <p className="meta">Count: {value.count === undefined ? WORDS.noCount : <Figure value={value.count} notEstimable={value.not_estimable} at="/count" />}</p>
      {rows.length === 0 ? null : (
        <p className="meta">
          {WORDS.rows}:{" "}
          {rows.map((row, index) => (
            <Fragment key={keyOf(index)}>
              {index === 0 ? null : ", "}
              <Num value={row} />
            </Fragment>
          ))}
        </p>
      )}
    </div>
  );
}

const UNKNOWN_CHANGE = "a change not known to this page:";

/** What a re-import did to an entry of the release, by the server's closed word (D239, D242): fixed. */
export const CHANGED = {
  added: "new in this release",
  gone: "gone, with what the file does not have",
  removed: "taken out: the importer gives nothing for it now",
  proposed: "the importer's new proposal is taken",
  returned: "put back, as the importer gives it now: it had been removed",
  kept: "what was set there, or that it was removed, stays, though the importer now gives something else or nothing",
  dropped: "not taken: what the importer gives fails a check, or names something that was removed",
} as const satisfies Readonly<Record<WordOf<"ChangeNote.happened">, string>>;

/** One change of a re-import, as its answer lists it: what it is of, and what happened. */
export function Changed({ value }: { readonly value: Readonly<Record<"descriptor" | "pointer" | "happened", ServerText>> }): ReactElement {
  const happened = wordOf(value.happened, "ChangeNote.happened");
  return (
    <div className="entry changed">
      <Place descriptor={value.descriptor} pointer={value.pointer} whole="the descriptor itself" />
      <p>
        {happened === null ? (
          <>
            {UNKNOWN_CHANGE} <Lined value={value.happened} />
          </>
        ) : (
          CHANGED[happened]
        )}
      </p>
    </div>
  );
}
