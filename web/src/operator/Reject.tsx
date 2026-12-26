/**
 * The rejection of an open proposal (D464; D427's R99): a button on its entry, which opens the confirmation
 * in place (`Sure.tsx`), never a route or an address (D412). It is the only module that prepares one
 * (`prepareReject`; a lint row), and it prepares it as the button is pressed, from the queue on the page and
 * the proposal it stands beside. Where the rejection cannot be offered the page says why: a proposal
 * accepted in the open draft at once, in the button's place, any other when the button is pressed.
 *
 * The confirmation is a group named by its heading, which is its legend and is made, as all under it is, from
 * what was prepared. The focus goes to that heading as it opens and back to the button at Cancel. Once the
 * rejection is sent the focus is where its fate is told (`Fate.tsx`), and this takes nothing back.
 */
import { type ReactElement, useState } from "react";

import { Num } from "../api";
import { type NotOffered, type Prepared, prepareReject } from "../api/writes";
import { Lined } from "../layout/Block";
import { Heading, Press } from "./Focus";
import type { Queued } from "./Queue";
import { Sure } from "./Sure";

/** The fixed words. */
export const WORDS = { action: "Reject proposal", of: "of the dataset" } as const;

/** Why a rejection is not offered: fixed. */
export const NOT_OFFERED = {
  accepted: "Not offered for rejection: it is accepted in the open draft, and the server rejects no proposal a draft holds.",
  "not-whole":
    "This page cannot show all of this proposal, so it does not offer to reject it. The aibi command line can reject it, by the dataset's id and the proposal's number: aibi reject.",
  spent: "A rejection of this proposal was sent from this reading of the queue already. Read the queue again; if the proposal is still listed, it can be rejected from there.",
  locked: "Not offered: this page is locked.",
  node: "Not offered: this proposal is not one of the queue on this page. Read the queue again, and reject it from there.",
} as const satisfies Readonly<Record<NotOffered<"reject">["why"], string>>;

/** A proposal's rejection: its button, or its confirmation. */
export function Reject({ queue, proposal }: { readonly queue: Queued; readonly proposal: Queued["proposals"][number] }): ReactElement {
  const [asked, setAsked] = useState<Prepared | NotOffered<"reject"> | null>(null);
  const [cancelled, setCancelled] = useState(false);
  if (proposal.accepted_in_draft) {
    return <p className="state">{NOT_OFFERED.accepted}</p>;
  }
  if (asked !== null && "groups" in asked) {
    return (
      <fieldset className="asking">
        <legend>
          <Heading level={3} taken>
            {WORDS.action} {asked.proposal === null ? null : <Num value={asked.proposal} />} {WORDS.of} <Lined value={asked.dataset} whole />?
          </Heading>
        </legend>
        <Sure
          prepared={asked}
          onClose={(sent) => {
            setAsked(null);
            setCancelled(!sent);
          }}
        />
      </fieldset>
    );
  }
  return (
    <>
      <p>
        <Press
          taken={cancelled}
          onPress={() => {
            setAsked(prepareReject(queue, proposal));
          }}
        >
          {WORDS.action} <Num value={proposal.id} />…
        </Press>
      </p>
      {asked === null ? null : <p role="alert">{NOT_OFFERED[asked.why]}</p>}
    </>
  );
}
