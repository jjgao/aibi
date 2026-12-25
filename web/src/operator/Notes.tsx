/**
 * A note of the import report, as the operator's curation queue gives it (D462; D427's R84, D231,
 * D277): its kind, its subject, its message whole (the server's words and the data tokens between them
 * told apart, `Segments`), its count and the rows it names. The operator's counts are as they are, with
 * no reference: a note that gives none says so and never reads as 0, and a `null` one says why, through
 * `Figure`. The rows are references the report names, five at most, whatever the count: they are never
 * said to be all of them.
 */
import { Fragment, type ReactElement } from "react";

import { Num } from "../api";
import { type ReadAnswer, wordOf } from "../api/reads";
import { Figure } from "../layout/Figure";
import { keyOf } from "../layout/key";
import { Segments } from "../layout/Segments";
import { Text } from "../layout/Text";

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
    <div role="listitem" className="entry import-note">
      <p>
        <span className="status">
          {kind === null ? (
            <>
              {WORDS.unknownKind} <Text value={value.kind} />
            </>
          ) : (
            KINDS[kind]
          )}
        </span>
        : {value.subject === undefined ? WORDS.noSubject : <Text value={value.subject} />}
      </p>
      <p>
        <Segments value={value.message} />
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
