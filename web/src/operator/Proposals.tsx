/**
 * An open proposal of the curation queue (D462; D427's R83, §5.1, A5): the word `proposed` and who
 * proposed it, what it is of, what it would do, its evidence, the release it was made against and
 * whether it still stands on the latest one or is already accepted in the open draft. Every text is
 * data, and the evidence, which anyone may send, stands in a block of its own (`Passage`). `Place` and
 * `Evidence`, which the queue's other entries share, stand here too, and so does `InDraft`, the way from an entry of a queue
 * or of a draft's changes to its descriptor as the draft holds it (D481).
 *
 * **What it would do** reads `remove` first: a removal's value is `null` in the answer, as is the value
 * of a proposal that sets a field to JSON `null`, and the two are not the same. A removal that carries
 * a value contradicts itself, and neither reading is shown (`CONTRADICTS`).
 */
import type { ReactElement } from "react";

import { isWhole, Num, type ServerText } from "../api";
import { type NamedDescriptor, type ReadAnswer, wordOf } from "../api/reads";
import { Lined, Passage } from "../layout/Block";
import { Json } from "../layout/Json";

/** A proposal, as the queue gives it. */
export type Proposed = ReadAnswer<"queue">["proposals"][number];

/** The fixed words of a proposal, and of what every entry of the queue shares. */
export const WORDS = {
  noEvidence: "no evidence given",
  whole: "the whole descriptor",
  unknownKind: "kind not known to this page:",
  removesField: "removes this field",
  removesWhole: "removes the whole descriptor",
  contradicts: "not shown: this proposal contradicts itself",
  stale: "not made against the latest published release",
  accepted: "accepted in the open draft, not published",
  read: "Read",
  inDraft: "in the draft",
} as const;

/** The words of a descriptor's kind. */
export const KINDS = { dataset: "dataset", table: "table", column: "column", relationship: "relationship", coverage: "coverage", endpoint: "endpoint" } as const;

/** What an entry is of: its descriptor, with its kind where the entry says it, and the field its
 * pointer names. A pointer that names none is `whole`'s words: shown as a text it would be nothing. */
export function Place({
  kind = null,
  descriptor,
  pointer,
  whole = WORDS.whole,
}: {
  readonly kind?: ServerText | null;
  readonly descriptor: ServerText;
  readonly pointer: ServerText;
  readonly whole?: typeof WORDS.whole | "the coverage is not declared" | "the descriptor itself";
}): ReactElement {
  const word = kind === null ? null : wordOf(kind, "QueueField.kind");
  return (
    <p className="place">
      {kind === null ? null : word === null ? (
        <>
          {WORDS.unknownKind} <Lined value={kind} />{" "}
        </>
      ) : (
        <>{KINDS[word]} </>
      )}
      <Lined value={descriptor} whole />: {isWhole(pointer) ? whole : <Lined value={pointer} whole />}
    </p>
  );
}

/** The button that reads an entry's descriptor as the draft holds it. */
export function InDraft<Named extends NamedDescriptor>({ named, onDescriptor }: { readonly named: Named; readonly onDescriptor: (named: Named) => void }): ReactElement {
  return (
    <p>
      <button
        type="button"
        onClick={() => {
          onDescriptor(named);
        }}
      >
        {WORDS.read} <Lined value={named.descriptor} whole /> {WORDS.inDraft}
      </button>
    </p>
  );
}

/** An entry's evidence, or that none was given. */
export function Evidence({ value }: { readonly value: ServerText | undefined }): ReactElement {
  return <p className="evidence">Evidence: {value === undefined ? WORDS.noEvidence : <Passage value={value} />}</p>;
}

/** What a proposal would do to the release's descriptor. */
function Effect({ value }: { readonly value: Proposed }): ReactElement {
  if (value.remove) {
    return <p className="effect">{value.value !== null ? WORDS.contradicts : isWhole(value.pointer) ? WORDS.removesWhole : WORDS.removesField}</p>;
  }
  return (
    <div className="effect">
      Value: <Json value={value.value} />
    </div>
  );
}

/** One open proposal. */
export function Proposal({ value }: { readonly value: Proposed }): ReactElement {
  return (
    <div className="entry proposal">
      <Place descriptor={value.descriptor} pointer={value.pointer} />
      <p>
        <span className="status">proposed</span> by <Lined value={value.proposer} /> at <Lined value={value.at} /> · proposal <Num value={value.id} />
      </p>
      <Effect value={value} />
      <Evidence value={value.evidence} />
      <p className="meta">
        Made against the release <Lined value={value.release} whole />
        {value.stale ? <span className="stale">; {WORDS.stale}</span> : null}
      </p>
      {value.accepted_in_draft ? <p className="accepted">{WORDS.accepted}</p> : null}
    </div>
  );
}
