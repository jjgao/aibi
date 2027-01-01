/**
 * One descriptor as the draft of an open curation session holds it (D480, D471; D427's R103b): every member that the server
 * gives of it, by pointer, each with its value and its curation entry, or that it has none, and with the tombstone that
 * keeps an importer's value out, where the draft has one. Every text is data, in the cut form of the other operator
 * screens: no member is left out, a long value is cut and marked, and the page says so and which command prints it whole.
 *
 * **What is not declared is not listed**, and silence about a setting that hides something could be read either way: so
 * each kind that can declare one (`UNDECLARED`) says what holds without it, whatever is listed.
 *
 * A field can be confirmed or removed from here (`Edits.tsx`, D481), at a place of its own (`onEdit`), and a label or a
 * definition written, or a confirmation given evidence, in a form at another (`Typed.tsx`, D483, `onType`): this module hands
 * each the descriptor and the field, and imports nothing that writes. The buttons (`EditButtons`) stand on a field only
 * where the descriptor was read since the last write ended, of the session and the draft that this page holds; the removal's
 * only on one that no count, result or build reads (`editsOf`). A relationship, a coverage and an endpoint are confirmed as one,
 * by one button above the fields (D486), and those and a derived column are removed as one (D487, `Removal.tsx`). Where they do not, `EditOffer` says once, above the fields,
 * what is to be done first.
 */
import { Fragment, type ReactElement } from "react";

import { isWhole, Num } from "../api";
import { editsOf, isStatement, type NamedDescriptor, type ShownDescriptor, type ShownField, wordOf } from "../api/reads";
import { Lined } from "../layout/Block";
import { Side, TombstoneOf, WORDS as CHANGES } from "./Changes";
import { WORDS as LIST } from "./Descriptors";
import { type Op, WORDS as EDIT } from "./Edits";
import type { Typing } from "./Typed";
import { Behind, useBehind, useHeld } from "./Fate";
import { Paged } from "./Paged";
import { KINDS, WORDS as SHARED } from "./Proposals";
import { Removable } from "./Removal";
import { Way, Whole } from "./Ways";

/** What is said beside the server's refusal of a descriptor that the draft does not hold: fixed. */
export const GONE = "The draft holds no such descriptor. It may have been removed in this session, be only in the release, or be in neither: a proposal of a new descriptor adds it only once it is accepted.";

/** The fixed words. */
export const WORDS = {
  fields: "What the draft holds of it",
  every: "Every field that the draft holds of it is listed, each with who gave it and when, where the draft has that.",
  gone: "The draft holds no value here.",
  none: "None.",
} as const;

/** What is said above a descriptor's fields of what this page can do to them: fixed. */
export const OFFERS = {
  offered: "A field can be confirmed as it stands, or removed, by the button beside it. A removal of a field is offered only where no count, no result and no build reads the field.",
  statement: "All of it is confirmed at once, as it stands, by the button below, since its fields say one thing together. Its label and its definition can be confirmed by themselves too, or the definition removed, by the button beside each. A removal of a field is offered only where no count, no result and no build reads the field.",
  behind: "To write, confirm or remove a field, read this again first: something was sent to this dataset since.",
  "not-held": "To write, confirm or remove a field, this page has to hold the open session, at this draft. It may be another operator's: this dataset's own page says who opened it.",
} as const;

/** What is said beside the ways to write a text anew, and to confirm with evidence (D483): fixed. */
export const TYPES = {
  typed: "Its label and its definition can be written here:",
  "/label": "Change the label",
  "/definition": "Change the definition",
  evidence: "with evidence",
  key: "Choose its key",
} as const;

/** What this page can do to the fields of a descriptor. */
function useOffer(shown: ShownDescriptor): keyof typeof OFFERS {
  const behind = useBehind(shown);
  const held = useHeld(shown);
  return behind ? "behind" : !held ? "not-held" : isStatement(shown) ? "statement" : "offered";
}

/** What can be done to the fields of a descriptor, or what is to be done first; and the way for any other edit. */
function EditOffer({ shown, onEdit, onType, onKey, onOpen }: { readonly shown: ShownDescriptor } & Ways & Opens): ReactElement {
  const offer = useOffer(shown);
  const offered = offer === "offered" || offer === "statement";
  return (
    <>
      <p className="offer">{OFFERS[offer]}</p>
      {offer === "statement" ? (
        <p>
          <button
            type="button"
            onClick={() => {
              onEdit("confirm", null);
            }}
          >
            {EDIT.confirm} {EDIT.all}…
          </button>
        </p>
      ) : null}
      {offered ? (
        <p>
          {TYPES.typed}
          {(["/label", "/definition"] as const).map((pointer) => (
            <Fragment key={pointer}>
              {" "}
              <button
                type="button"
                onClick={() => {
                  onType({ op: "set", pointer });
                }}
              >
                {TYPES[pointer]}…
              </button>
            </Fragment>
          ))}
        </p>
      ) : null}
      {offered && shown.columns !== undefined ? (
        <p>
          <button type="button" onClick={onKey}>
            {TYPES.key}…
          </button>
        </p>
      ) : null}
      {offered ? (
        <Removable
          shown={shown}
          onRemove={() => {
            onEdit("remove_descriptor", null);
          }}
          onOpen={onOpen}
        />
      ) : null}
      {offered ? <Way to="change" session={shown.session} /> : null}
    </>
  );
}

/** What is done to which field; of all of a descriptor where there is none (D486, D487). */
export type Editing = readonly [op: Op, field: ShownField] | readonly [op: "confirm" | "remove_descriptor", field: null];

/** Where the buttons lead: to an edit of a field, or to a form for what a person types (D483). */
interface Ways {
  readonly onEdit: (...editing: Editing) => void;
  readonly onType: (typing: Typing) => void;
}

/** Where the descriptors that name this one lead (D487), and where the key of a table is chosen (D489). */
interface Opens {
  readonly onKey: () => void;
  readonly onOpen: (named: NamedDescriptor) => void;
}

/** A field's own buttons, those of them that are offered. */
function EditButtons({ shown, field, onEdit, onType }: { readonly shown: ShownDescriptor; readonly field: ShownField } & Ways): ReactElement | null {
  const offer = useOffer(shown);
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
  return (offer === "offered" || offer === "statement") && edits.confirm ? (
    <p>
      {button("confirm")}{" "}
      <button
        type="button"
        onClick={() => {
          onType({ op: "confirm", field });
        }}
      >
        {EDIT.confirm} <Lined value={field.pointer} whole /> {TYPES.evidence}…
      </button>{" "}
      {button("remove")}
    </p>
  ) : null;
}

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
function Member({ shown, value, onEdit, onType }: { readonly shown: ShownDescriptor; readonly value: ShownField } & Ways): ReactElement {
  return (
    <div className="entry member">
      <p className="place">
        {isWhole(value.pointer) ? CHANGES.descriptor : <Lined value={value.pointer} whole />}
      </p>
      {value.held === undefined ? <p>{WORDS.gone}</p> : <Side title="Value:" side={value.held} />}
      <TombstoneOf title="A tombstone:" tombstone={value.tombstone} />
      <EditButtons shown={shown} field={value} onEdit={onEdit} onType={onType} />
    </div>
  );
}

/** The descriptor. */
export function Descriptor({ shown, onEdit, onType, onKey, onOpen }: { readonly shown: ShownDescriptor } & Ways & Opens): ReactElement {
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
        <EditOffer shown={shown} onEdit={onEdit} onType={onType} onKey={onKey} onOpen={onOpen} />
        {shown.fields.length === 0 ? <p className="state">{WORDS.none}</p> : <Paged members={shown.fields} step={100} what={<>fields</>} each={(value) => <Member shown={shown} value={value} onEdit={onEdit} onType={onType} />} />}
      </section>
    </>
  );
}
