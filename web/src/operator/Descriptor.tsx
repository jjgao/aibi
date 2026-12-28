/**
 * One descriptor as the draft of an open curation session holds it (D480, D471; D427's R103b): every member that the server
 * gives of it, by pointer, each with its value and its curation entry, or that it has none, and with the tombstone that
 * keeps an importer's value out, where the draft has one. Every text is data, in the cut form of the other operator
 * screens. It is shown to be read: nothing of it is changed here.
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

/** The descriptor, as its read gives it. */
export type Shown = ReadAnswer<"session_descriptor">;

/** The fixed words. */
export const WORDS = {
  fields: "What the draft holds of it",
  whole: "Each value stands with who gave it and when, where the draft has that. The server gives a descriptor whole or not at all.",
  gone: "The draft holds no value here.",
  none: "None.",
} as const;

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
        <p>{WORDS.whole}</p>
        {shown.fields.length === 0 ? <p className="state">{WORDS.none}</p> : <Paged members={shown.fields} step={100} what={<>fields</>} each={(value) => <Member value={value} />} />}
      </section>
    </>
  );
}
