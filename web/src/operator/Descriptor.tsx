/**
 * One descriptor as the draft of an open curation session holds it (D480, D471; D427's R103b): every member that the server
 * gives of it, by pointer, each with its value and its curation entry, or that it has none, and with the tombstone that
 * keeps an importer's value out, where the draft has one. Every text is data, in the cut form of the other operator
 * screens: no member is left out, a long value is cut and marked, and the page says so and which command prints it whole.
 * It is shown to be read: nothing of it is changed here.
 *
 * **What is not declared is not listed**, and silence about a setting that hides something could be read either way: so
 * each kind that can declare one (`UNDECLARED`) says what holds without it, whatever is listed.
 */
import type { ReactElement } from "react";

import { isWhole, Num } from "../api";
import { type ReadAnswer, wordOf } from "../api/reads";
import { Lined } from "../layout/Block";
import { Side, TombstoneOf, WORDS as CHANGES } from "./Changes";
import { WORDS as LIST } from "./Descriptors";
import { Behind } from "./Fate";
import { Paged } from "./Paged";
import { KINDS, WORDS as SHARED } from "./Proposals";
import { Whole } from "./Ways";

/** The descriptor, as its read gives it. */
export type Shown = ReadAnswer<"session_descriptor">;

/** The fixed words. */
export const WORDS = {
  fields: "What the draft holds of it",
  every: "Every field that the draft holds of it is listed, each with who gave it and when, where the draft has that.",
  gone: "The draft holds no value here.",
  none: "None.",
} as const;

/** What holds of what is hidden where a descriptor of a kind does not declare it, and what a declared one needs to hide
 * anything: fixed. This page reads one descriptor and cannot say what others make of it, so each sentence is true of every
 * descriptor of its kind. `server/tests/core/catalog/test_undeclared_words.py` holds each to what the server serves. */
export const UNDECLARED = {
  dataset:
    "A setting that is not listed is not declared. Without a min_cell_count, a published release hides nothing for a small count, unless the server has a floor of its own. Without an allow_row_ids, row ids are allowed: units' keys and the values of identifier columns may be shown, and used to pick units.",
  table:
    "A setting that is not listed is not declared. A withhold_under_k hides nothing of the table unless it is true and a smallest count applies: the dataset's min_cell_count, a floor of the server's or, for a draft, the min_cell_count of the latest published release.",
  column:
    "A setting that is not listed is not declared. Unless its identifier is true, the column counts as an identifier only where it is in the key of its table, in a relationship, on either side, or in a coverage, as a column that names the parent rows. Where it is in none of these, its values may be shown, as far as the settings of its table and of the dataset let them.",
  relationship: null,
  coverage: null,
  endpoint: null,
} as const satisfies Readonly<Record<keyof typeof KINDS, string | null>>;

/** One member. */
function Member({ value }: { readonly value: Shown["fields"][number] }): ReactElement {
  return (
    <div className="entry member">
      <p className="place">
        {isWhole(value.pointer) ? CHANGES.descriptor : <Lined value={value.pointer} whole />}
      </p>
      {value.held === undefined ? <p>{WORDS.gone}</p> : <Side title="Value:" side={value.held} />}
      <TombstoneOf title="A tombstone:" tombstone={value.tombstone} />
    </div>
  );
}

/** The descriptor. */
export function Descriptor({ shown }: { readonly shown: Shown }): ReactElement {
  const kind = wordOf(shown.kind, "DraftDescriptorShown.kind");
  const undeclared = kind === null ? null : UNDECLARED[kind];
  return (
    <>
      <p className="title">
        Dataset <Lined value={shown.dataset} whole />, session <Num value={shown.session} />,{" "}
        {kind === null ? (
          <>
            {SHARED.unknownKind} <Lined value={shown.kind} />
          </>
        ) : (
          KINDS[kind]
        )}{" "}
        <Lined value={shown.descriptor} whole />
      </p>
      <p className="meta">
        Draft <Lined value={shown.draft} whole />
      </p>
      <Behind answer={shown} what="descriptors" />
      <p>{LIST.draft}</p>
      <section aria-label="what the draft holds of it">
        <h3>{WORDS.fields}</h3>
        <p>{WORDS.every}</p>
        <Whole dataset={shown.dataset} descriptor={shown.descriptor} />
        {undeclared === null ? null : <p>{undeclared}</p>}
        {shown.fields.length === 0 ? <p className="state">{WORDS.none}</p> : <Paged members={shown.fields} step={100} what={<>fields</>} each={(value) => <Member value={value} />} />}
      </section>
    </>
  );
}
