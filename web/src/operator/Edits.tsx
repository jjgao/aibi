/**
 * The confirmation of a field of a session's draft as it stands, and the removal of one (D481; D427's R87c), and the
 * confirmation of a whole relationship, coverage or endpoint (D486; R87d), and a removal of one or of a derived column (D487; R87g). It is the only module that prepares one (`prepareEdit`; a lint row), and it prepares it from the server's own answer to what the edit
 * would change (`readEdit`, D471), read at a place of its own, which shows that answer whole with its button or offers
 * nothing.
 *
 * The buttons that go there stand on the fields of a descriptor (`Descriptor.tsx`).
 *
 * - `Edit`, that place's: the confirmation, or why there is none.
 * - `Edited`, what an edit is of, for the place's heading and the confirmation's.
 * - `EditRefused`, what is said beside the server's own words where it refuses to work the answer out.
 */
import { type ReactElement, useState } from "react";

import type { ServerNumber, ServerText } from "../api";
import { type NotOffered, type Prepared, prepareEdit } from "../api/writes";
import { Lined } from "../layout/Block";
import { REFUSED as ACCEPT } from "./Accept";
import { useBehind } from "./Fate";
import { Heading } from "./Focus";
import { Removed } from "./Removal";
import { Sure } from "./Sure";
import { Way } from "./Ways";

/** What is done to a field. */
export type Op = "confirm" | "remove";

/** What an edit that is asked about does, a text that was typed too (`Typed.tsx`, D483), and a removal of all of a descriptor. */
type Any = Op | "set" | "remove_descriptor";

/** The fixed words. */
export const WORDS = { confirm: "Confirm", remove: "Remove", remove_descriptor: "Remove", set: "Change", all: "all", of: "of", in: "in the draft of the dataset" } as const;

/** Why the edit is not offered: fixed. */
export const NO_EDIT = {
  "not-whole": "What this would change is more than this page shows for one confirmation, or a part of it cannot be shown whole, so this page does not offer it.",
  spent: "This was sent from this reading already. To go on, go back to the descriptor.",
  locked: "Not offered: this page is locked.",
  node: "Not offered: this is not an answer that this page can send back. Go back to the descriptor, and ask for it again there.",
  behind: "Not offered: this was asked for before the last write sent from this page to this dataset ended, or one is out, and the draft can have changed since. Go back to the descriptor.",
  "not-held": "Not offered: this page does not hold the session this was worked out for, at that draft. Read the dataset again.",
} as const satisfies Readonly<Record<NotOffered<Any>["why"], string>>;

/** What is said beside a refusal of the server's to work out what an edit would change: fixed. */
export const REFUSED = { busy: ACCEPT.busy, no: "So this page does not offer the change. Nothing was changed. Read the dataset again before you go on.", form: "So this page does not offer the change. Nothing was changed. What you gave still stands: go back to it above, change it, and ask again." } as const;

/** What an edit is of: the field (`null` for all of them), the descriptor and the dataset. */
export function Edited({ op, pointer, descriptor, dataset }: { readonly op: Any; readonly pointer: ServerText | null; readonly descriptor: ServerText; readonly dataset: ServerText }): ReactElement {
  return (
    <>
      {WORDS[op]} {pointer === null ? WORDS.all : <Lined value={pointer} whole />} {WORDS.of} <Lined value={descriptor} whole /> {WORDS.in} <Lined value={dataset} whole />
    </>
  );
}

/** Why the edit is not offered, and the way to it where this page has none; or, of a removal that may have been made, where it
 * goes on (`onChanges`). */
function None({ why, session, onChanges }: { readonly why: NotOffered<Any>["why"]; readonly session: ServerNumber; readonly onChanges: (() => void) | undefined }): ReactElement {
  return onChanges !== undefined && (why === "spent" || why === "behind") ? (
    <Removed session={session} onChanges={onChanges} />
  ) : (
    <>
      <p className="state">{NO_EDIT[why]}</p>
      {why === "not-whole" ? <Way to="change" session={session} /> : null}
    </>
  );
}

/** What an edit would change, whole, and its button; or why it is not offered. `onCancel` goes back to the descriptor, or to
 * the form of what was typed, which is told once the write has ended whether it was made (`onSent`, D483); `onChanges`, of the
 * removal of a whole descriptor alone, goes to what the draft changes (D487). */
export function Edit({ preview, onCancel, onSent, onChanges }: { readonly preview: Parameters<typeof prepareEdit>[0]; readonly onCancel: () => void; readonly onSent?: (made: boolean) => void; readonly onChanges?: (() => void) | undefined }): ReactElement {
  const behind = useBehind(preview);
  const [asked] = useState<Prepared | NotOffered<Any>>(() => prepareEdit(preview));
  const [sent, setSent] = useState(false);
  if (!("groups" in asked)) {
    return <None why={asked.why} session={preview.session} onChanges={onChanges} />;
  }
  if (sent) {
    return <None why={behind ? "behind" : "spent"} session={preview.session} onChanges={onChanges} />;
  }
  const { operation, field, dataset } = asked;
  return (
    <fieldset className="asking">
      <legend>
        <Heading level={3} taken={false}>
          {field === null || (operation !== "confirm" && operation !== "remove" && operation !== "remove_descriptor" && operation !== "set") ? null : <Edited op={operation} pointer={field.pointer} descriptor={field.descriptor} dataset={dataset} />}?
        </Heading>
      </legend>
      <Sure
        prepared={asked}
        onClose={(gone, made) => {
          if (gone) {
            setSent(true);
            onSent?.(made);
          } else {
            onCancel();
          }
        }}
      />
      {onChanges === undefined ? null : <Way to="put" session={preview.session} />}
    </fieldset>
  );
}

/** What is said beside the server's refusal to work out what an edit would change; `busy`, it had no place; `form`, it was asked from a form, and
 * what was given there can be changed to mend it (D489). */
export function EditRefused({ busy, form = false }: { readonly busy: boolean; readonly form?: boolean }): ReactElement {
  return <p className="state">{busy ? REFUSED.busy : form ? REFUSED.form : REFUSED.no}</p>;
}
