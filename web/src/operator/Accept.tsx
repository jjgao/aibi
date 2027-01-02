/**
 * The accept of an open proposal into the session this page holds (D467; D427's R87b). It is the only module that
 * prepares one (`prepareAccept`; a lint row), and it prepares it from the server's own answer to what the accept
 * would change (`readPreview`, D466), read at a place of its own, which shows that answer whole with its button or
 * offers nothing.
 *
 * - `AcceptButton`, on a proposal of the queue, goes to that place. It stands there only where the queue and the
 *   dataset's state beside it were both read since the last write ended, and the state's session is the one this
 *   page holds, at the draft it shows; and never on a proposal the draft holds already.
 * - `Offer` says once, above the proposals, what is to be done where it does not.
 * - `Accept`, that place's: the confirmation, in one press less than the other writes, since the place was asked
 *   for; or why there is none, and the way at the command line where no reading here would give one.
 * - `Refused`, what is said beside the server's own words where it refuses to work the answer out: nothing was
 *   changed. The hold is kept whatever the refusal says (`curator.ts`), and nothing asks again but the person.
 */
import { createContext, type ReactElement, useContext, useState } from "react";

import { Num } from "../api";
import { type NotOffered, type Prepared, prepareAccept } from "../api/writes";
import { Lined } from "../layout/Block";
import { useBehind, useHeld } from "./Fate";
import { Heading } from "./Focus";
import type { Queued } from "./Queue";
import { Sure } from "./Sure";
import { Way } from "./Ways";

type Preview = Parameters<typeof prepareAccept>[0];
type Proposal = Queued["proposals"][number];
type Answer = Parameters<typeof useBehind>[0];
type Session = Parameters<typeof useHeld>[0];

/** A dataset's state, as the queue's place read it beside the queue; `null` where it was not read, and `pending`
 * until it is. */
export type Beside = (Extract<Answer, { readonly labels: unknown; readonly session: unknown }> & { readonly session: Session | null }) | "pending" | null;

/** The state read beside the queue that the proposals stand in: a context, since a list keeps the entries it has
 * made (`Paged.tsx`) and the state may come after them. */
export const BESIDE = createContext<Beside>(null);

/** The fixed words. */
export const WORDS = { action: "Accept proposal", of: "of the dataset" } as const;

/** Why no proposal of a queue can be accepted from it as it stands, and what to do: fixed. */
export const NO_OFFER = {
  unread: "To accept a proposal, this page has to read the dataset's session first. Read again.",
  behind: "To accept a proposal, read this queue again first: something was sent to this dataset since.",
  "no-session": "To accept a proposal, open a session first, on this dataset's own page.",
  "not-held": "To accept a proposal, this page has to hold the open session, which may be another operator's. This dataset's own page says who opened it.",
} as const;

/** Why the accept is not offered: fixed. */
export const NO_ACCEPT = {
  "not-whole": "What accepting this proposal would change is more than this page shows for one confirmation, or a part of it cannot be shown whole, so this page does not offer to accept it.",
  accepted: "Not offered: the draft accepted this proposal already.",
  spent: "The accept was sent from this reading already. Read the queue again; if the proposal is still listed and not accepted, it can be accepted from there.",
  locked: "Not offered: this page is locked.",
  node: "Not offered: this is not an answer that this page can send back. Read the queue again, and accept the proposal from there.",
  behind: "Not offered: this was asked for before the last write sent from this page to this dataset ended, or one is out, and the draft can have changed since. Read again to see what accepting the proposal would change now.",
  "not-held": "Not offered: this page does not hold the session this was worked out for, at that draft. Open the dataset; if that session is still open, it can be taken over there.",
} as const satisfies Readonly<Record<NotOffered<"accept">["why"], string>>;

/** What is said beside a refusal of the server's to work out what an accept would change: fixed. */
export const REFUSED = {
  busy: "The server works out one such answer at a time, for everyone, and had no place for this one. Nothing was changed. Read again when you want to ask once more: this page does not ask by itself.",
  no: "So this page does not offer to accept the proposal. Nothing was changed. Read the dataset again before you go on.",
} as const;

/** Whether a proposal of a queue can be accepted from it, or why none can; `null` until the state is read. */
function useOffer(queue: Queued, beside: Beside): "offered" | keyof typeof NO_OFFER | null {
  const state = beside === "pending" ? null : beside;
  const session = state?.session ?? null;
  // The queue stands in for what is not there: a hook is called every time.
  const behind = [useBehind(queue), useBehind(state ?? queue)].includes(true);
  const held = useHeld(session);
  if (beside === "pending") {
    return null;
  }
  if (state === null) {
    return "unread";
  }
  if (behind) {
    return "behind";
  }
  return session === null ? "no-session" : held ? "offered" : "not-held";
}

/** What is to be done before a proposal of this queue can be accepted, said once; nothing where one can, where
 * the state is still being read, or where there is no proposal. */
export function Offer({ queue, beside }: { readonly queue: Queued; readonly beside: Beside }): ReactElement | null {
  const offer = useOffer(queue, beside);
  return offer === null || offer === "offered" || queue.proposals.length === 0 ? null : <p className="offer">{NO_OFFER[offer]}</p>;
}

/** A proposal's accept: the button that reads what it would change, where it is offered. */
export function AcceptButton({ queue, proposal, onAccept }: { readonly queue: Queued; readonly proposal: Proposal; readonly onAccept: (proposal: Proposal) => void }): ReactElement | null {
  const offer = useOffer(queue, useContext(BESIDE));
  return offer !== "offered" || proposal.accepted_in_draft ? null : (
    <p>
      <button
        type="button"
        onClick={() => {
          onAccept(proposal);
        }}
      >
        {WORDS.action} <Num value={proposal.id} />…
      </button>
    </p>
  );
}

/** Why the accept is not offered, and the way to it where this page has none. */
function None({ why, preview }: { readonly why: NotOffered<"accept">["why"]; readonly preview: Preview }): ReactElement {
  return (
    <>
      <p className="state">{NO_ACCEPT[why]}</p>
      {why === "not-whole" ? <Way to="accept" session={preview.session} /> : null}
    </>
  );
}

/** What accepting a proposal would change, whole, and its button; or why it is not offered. `onCancel` goes back
 * to the queue. */
export function Accept({ preview, onCancel }: { readonly preview: Preview; readonly onCancel: () => void }): ReactElement {
  const behind = useBehind(preview);
  const [asked] = useState<Prepared | NotOffered<"accept">>(() => prepareAccept(preview));
  const [sent, setSent] = useState(false);
  if (!("groups" in asked)) {
    return <None why={asked.why} preview={preview} />;
  }
  if (sent) {
    return <None why={behind ? "behind" : "spent"} preview={preview} />;
  }
  return (
    <fieldset className="asking">
      <legend>
        <Heading level={3} taken={false}>
          {WORDS.action} {asked.proposal === null ? null : <Num value={asked.proposal} />} {WORDS.of} <Lined value={asked.dataset} whole />?
        </Heading>
      </legend>
      <Sure
        prepared={asked}
        onClose={(gone) => {
          if (gone) {
            setSent(true);
          } else {
            onCancel();
          }
        }}
      />
    </fieldset>
  );
}

/** What is said beside the server's refusal to work out what an accept would change; `busy`, it had no place. */
export function Refused({ busy }: { readonly busy: boolean }): ReactElement {
  return <p className="state">{busy ? REFUSED.busy : REFUSED.no}</p>;
}
