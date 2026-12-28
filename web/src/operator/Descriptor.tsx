/**
 * One descriptor as the draft of an open curation session holds it (D480, D471; D427's R103b): every member that the server
 * gives of it, by pointer, each with its value and its curation entry, or that it has none, and with the tombstone that
 * keeps an importer's value out, where the draft has one. Every text is data, in the cut form of the other operator
 * screens.
 *
 * A field can be confirmed or removed from here (`Edits.tsx`, D481), at a place of its own (`onEdit`): this module hands
 * that one the descriptor and the field, and imports nothing that writes. The buttons (`EditButtons`) stand on a field only
 * where the descriptor was read since the last write ended, of the session and the draft that this page holds; the removal's
 * only on one that no count, result or build reads (`editsOf`). Where they do not, `EditOffer` says once, above the fields,
 * what is to be done first.
 */
import type { ReactElement } from "react";

import { isWhole, Num } from "../api";
import { editsOf, type ShownDescriptor, type ShownField, wordOf } from "../api/reads";
import { Lined } from "../layout/Block";
import { Side, TombstoneOf, WORDS as CHANGES } from "./Changes";
import { WORDS as LIST } from "./Descriptors";
import { type Op, WORDS as EDIT } from "./Edits";
import { Behind, useBehind, useHeld } from "./Fate";
import { Paged } from "./Paged";
import { KINDS, WORDS as SHARED } from "./Proposals";
import { Way } from "./Ways";

/** What is said beside the server's refusal of a descriptor that the draft does not hold: fixed. */
export const GONE = "The draft holds no such descriptor: it was removed in this session, or it is only in the release.";

/** The fixed words. */
export const WORDS = {
  fields: "What the draft holds of it",
  whole: "Each value stands with who gave it and when, where the draft has that. The server gives a descriptor whole or not at all.",
  gone: "The draft holds no value here.",
  none: "None.",
} as const;

/** What is said above a descriptor's fields of what this page can do to them: fixed. */
export const OFFERS = {
  offered: "A field can be confirmed as it stands, or removed, by the button beside it. A removal is offered only where no count, no result and no build reads the field.",
  behind: "To confirm or remove a field, read this again first: something was sent to this dataset since.",
  "not-held": "To confirm or remove a field, this page has to hold the open session, at this draft. It may be another operator's: this dataset's own page says who opened it.",
  other: "This page confirms and removes nothing of a relationship, a coverage or an endpoint.",
} as const;

/** What this page can do to the fields of a descriptor. */
function useOffer(shown: ShownDescriptor): keyof typeof OFFERS {
  const behind = useBehind(shown);
  const held = useHeld(shown);
  const kind = wordOf(shown.kind, "DraftDescriptorShown.kind");
  return kind !== "dataset" && kind !== "table" && kind !== "column" ? "other" : behind ? "behind" : held ? "offered" : "not-held";
}

/** What can be done to the fields of a descriptor, or what is to be done first; and the way for any other edit. */
function EditOffer({ shown }: { readonly shown: ShownDescriptor }): ReactElement {
  const offer = useOffer(shown);
  return (
    <>
      <p className="offer">{OFFERS[offer]}</p>
      {offer === "offered" || offer === "other" ? <Way to="change" /> : null}
    </>
  );
}

/** A field's own buttons, those of them that are offered. */
function EditButtons({ shown, field, onEdit }: { readonly shown: ShownDescriptor; readonly field: ShownField; readonly onEdit: (op: Op, field: ShownField) => void }): ReactElement | null {
  const offered = useOffer(shown) === "offered";
  const edits = editsOf(shown, field);
  const button = (op: Op): ReactElement | null =>
    edits[op] ? (
      <button
        type="button"
        onClick={() => {
          onEdit(op, field);
        }}
      >
        {EDIT[op]} <Lined value={field.pointer} whole />…
      </button>
    ) : null;
  return offered && edits.confirm ? (
    <p>
      {button("confirm")} {button("remove")}
    </p>
  ) : null;
}

/** One member. */
function Member({ shown, value, onEdit }: { readonly shown: ShownDescriptor; readonly value: ShownField; readonly onEdit: (op: Op, field: ShownField) => void }): ReactElement {
  return (
    <div className="entry member">
      <p className="place">
        {isWhole(value.pointer) ? CHANGES.descriptor : <Lined value={value.pointer} whole />}
      </p>
      {value.held === undefined ? <p>{WORDS.gone}</p> : <Side title="Value:" side={value.held} />}
      <TombstoneOf title="A tombstone:" tombstone={value.tombstone} />
      <EditButtons shown={shown} field={value} onEdit={onEdit} />
    </div>
  );
}

/** The descriptor. */
export function Descriptor({ shown, onEdit }: { readonly shown: ShownDescriptor; readonly onEdit: (op: Op, field: ShownField) => void }): ReactElement {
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
        <EditOffer shown={shown} />
        {shown.fields.length === 0 ? <p className="state">{WORDS.none}</p> : <Paged members={shown.fields} step={100} what={<>fields</>} each={(value) => <Member shown={shown} value={value} onEdit={onEdit} />} />}
      </section>
    </>
  );
}
