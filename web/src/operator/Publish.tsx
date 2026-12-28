/**
 * The publish of an open curation session's draft as its dataset's next release (D479; D427's R102). It is the only
 * module that prepares one (`preparePublish`; a lint row), as its button is pressed, from the listing of all the draft
 * changes that it stands under, and its confirmation opens in place (`Sure.tsx`).
 *
 * **What is offered.** A publish, where this page holds the session at the draft the listing is of, every change of it can
 * be shown in one confirmation, and the server would not refuse it whatever is read again. Where it is not offered the
 * page says why, and where the command line can do it, how (`Ways.tsx`). What became of one is told above the places
 * (`Fate.tsx`), with what the server says it published.
 */
import { type ReactElement, useState } from "react";

import { listsAll } from "../api";
import { changesNothing, type NotOffered, type Prepared, preparePublish } from "../api/writes";
import { useBehind, useHeld } from "./Fate";
import { Ask, Asking } from "./Session";
import { Way } from "./Ways";

type Listing = Parameters<typeof preparePublish>[0];
type Why = NotOffered<"publish">["why"];

/** The fixed words. */
export const WORDS = { publish: "Publish the draft" } as const;

/** Why a publish is not offered: fixed. `more` and `not-whole` are followed by the way at the command line. */
export const NO_PUBLISH = {
  "not-whole":
    "The draft's changes are more than this page shows for one confirmation, or not as many as the server counts, or a part of them cannot be shown whole, so it does not offer to publish them.",
  more: "This page has not read all of the draft's changes, so it does not offer to publish them.",
  "not-held": "This page does not hold this session, so it cannot publish its draft. Open the dataset; if this session is still open, take it over there, and read what the draft changes again.",
  withdrawn: "The draft is the same, byte for byte, as a release that was withdrawn, which is never published again. It has to be changed before it can be published, or discarded.",
  "no-change": "The draft is the same as the release it was opened from, so there is nothing to publish.",
  spent: "The publish is not offered: a publish or a discard was sent from this reading of the changes already. Read the dataset again; if this session is still open, take it over from there.",
  locked: "The publish is not offered: this page is locked.",
  node: "The publish is not offered: these changes are not ones this page can send back. Open the dataset, and read what the draft changes again.",
  behind: "The publish is not offered: these changes were asked for before the last write sent from this page to this dataset ended. Read the dataset again, and what the draft changes from there.",
} as const satisfies Readonly<Record<Why, string>>;

/** What can be known of a listing before its button is pressed: why the draft is not published from it, or `null`. */
function known(listing: Listing): Why | null {
  if (listing.withdrawn) {
    return "withdrawn";
  }
  if (listing.next !== undefined) {
    return "more";
  }
  if (changesNothing(listing)) {
    return "no-change";
  }
  return !listsAll(listing) || listing.changes.some((change) => change.too_large !== undefined) ? "not-whole" : null;
}

/** Where the page cannot offer it whatever is read again, and the command line can: how. */
function Elsewhere({ why, listing }: { readonly why: Why; readonly listing: Listing }): ReactElement | null {
  return why === "more" || why === "not-whole" ? <Way to="publish" dataset={listing.dataset} session={listing.session} /> : null;
}

/** The publish of the draft a listing of its changes is of: its button, its confirmation, or why it is not offered. */
export function Publish({ listing }: { readonly listing: Listing }): ReactElement {
  const behind = useBehind(listing);
  const held = useHeld(listing);
  const [asked, setAsked] = useState<Prepared | NotOffered<"publish"> | null>(null);
  const [cancelled, setCancelled] = useState(false);
  if (asked !== null && "groups" in asked) {
    return (
      <Asking
        title={WORDS.publish}
        prepared={asked}
        onClose={(sent) => {
          setAsked(null);
          setCancelled(!sent);
        }}
      />
    );
  }
  const why = behind ? "behind" : !held ? "not-held" : known(listing);
  if (why !== null) {
    return (
      <>
        <p className="state">{NO_PUBLISH[why]}</p>
        <Elsewhere why={why} listing={listing} />
      </>
    );
  }
  return (
    <Ask
      title={WORDS.publish}
      dataset={listing.dataset}
      taken={cancelled}
      onPress={() => {
        setAsked(preparePublish(listing));
      }}
    >
      {asked === null ? null : (
        <>
          <p role="alert">{NO_PUBLISH[asked.why]}</p>
          <Elsewhere why={asked.why} listing={listing} />
        </>
      )}
    </Ask>
  );
}
