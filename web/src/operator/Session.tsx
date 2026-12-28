/**
 * A curation session taken over and discarded (D465; D427's R87a). It is the only module that prepares
 * either (`prepareTakeOver`, `prepareDiscard`; a lint row), and it prepares each as its button is pressed,
 * from the answer it stands beside: a take-over from the dataset's own state, a discard from the listing of
 * all the draft changes. Each opens its confirmation in place (`Sure.tsx`), never a route or an address
 * (D412).
 *
 * **What is offered.** A take-over, unless this page holds the session at the draft the state shows, which is
 * then said, with what is not known of it: whether another has taken it over since. A discard, where this page
 * holds the session at the draft the listing is of, and all of it can be shown. Neither, beside an answer
 * asked for before a write to the dataset ended. Where one is not offered the page says why and what to do,
 * and takes every command it names from one table (`Ways.tsx`); where the page will not offer a discard at all,
 * it says beside that way what waits until the session ends.
 *
 * **What is never said** here is that a draft is published (`Publish.tsx` offers that), or that it is hidden: a reader who asks for it
 * (`@draft`, §12.3) reads it.
 */
import { type ReactElement, type ReactNode, useState } from "react";

import { listsAll, type ServerText } from "../api";
import { type NotOffered, type Prepared, prepareDiscard, prepareTakeOver } from "../api/writes";
import { Lined } from "../layout/Block";
import { useBehind, useHeld } from "./Fate";
import { Heading, Press } from "./Focus";
import { Sure } from "./Sure";
import { WAITS, Way } from "./Ways";

type State = Parameters<typeof prepareTakeOver>[0];
type Listing = Parameters<typeof prepareDiscard>[0];

/** The fixed words. */
export const WORDS = {
  takeOver: "Take over the session",
  discard: "Discard the session and its draft",
  of: "of the dataset",
  changes: "What the draft changes",
  holds: "What the draft holds",
  held: "This page holds this session. Another may have taken it over since.",
  queue: "To accept a proposal into its draft, go to the queue of the latest release.",
} as const;

/** Why a take-over is not offered: fixed. */
export const NO_TAKE_OVER = {
  "not-whole": "This page cannot show all of what taking this session over asserts, so it does not offer it.",
  spent: "A take-over was sent from this reading of the dataset already. Read the dataset again; if this session is still open and this page does not hold it, it can be taken over from there.",
  locked: "Not offered: this page is locked.",
  node: "Not offered: this session is not one of the dataset's state on this page. Read the dataset again; if this session is still open, it can be taken over from there.",
  behind: "Not offered: this was asked for before the last write sent from this page to this dataset ended. Read the dataset again; if this session is still open, it can be taken over from there.",
} as const satisfies Readonly<Record<NotOffered<"take_over">["why"], string>>;

/** Why a discard is not offered: fixed. `more` and `not-whole` are followed by what waits until the session
 * ends and the way at the command line. */
export const NO_DISCARD = {
  "not-whole": "The draft's changes are more than this page shows for one confirmation, or not as many as the server counts, or a part of them cannot be shown whole, so it does not offer to discard them.",
  more: "This page has not read all of the draft's changes, so it does not offer to discard them.",
  "not-held": "This page does not hold this session, so it cannot discard it. Open the dataset; if this session is still open, take it over there, and read what the draft changes again.",
  spent: "The discard is not offered: a discard or a publish was sent from this reading of the changes already. Read the dataset again; if this session is still open, take it over from there.",
  locked: "The discard is not offered: this page is locked.",
  node: "The discard is not offered: these changes are not ones this page can send back. Open the dataset, and read what the draft changes again.",
  behind: "The discard is not offered: these changes were asked for before the last write sent from this page to this dataset ended. Read the dataset again, and what the draft changes from there.",
} as const satisfies Readonly<Record<NotOffered<"discard">["why"], string>>;

/** What a write of a session is called: fixed; a publish is `Publish.tsx`'s. */
type Title = typeof WORDS.takeOver | typeof WORDS.discard | "Publish the draft";

/** The confirmation of a prepared write, under its heading. */
export function Asking({ title, prepared, onClose }: { readonly title: Title; readonly prepared: Prepared; readonly onClose: (sent: boolean) => void }): ReactElement {
  return (
    <fieldset className="asking">
      <legend>
        <Heading level={3} taken>
          {title} {WORDS.of} <Lined value={prepared.dataset} whole />?
        </Heading>
      </legend>
      <Sure prepared={prepared} onClose={onClose} />
    </fieldset>
  );
}

/** The button of a write; it takes the focus where its confirmation was cancelled. */
export function Ask({ title, dataset, taken, onPress, children }: { readonly title: Title; readonly dataset: ServerText; readonly taken: boolean; readonly onPress: () => void; readonly children: ReactNode }): ReactElement {
  return (
    <>
      <p>
        <Press taken={taken} onPress={onPress}>
          {title} {WORDS.of} <Lined value={dataset} whole />…
        </Press>
      </p>
      {children}
    </>
  );
}

/** The take-over of a dataset's open session: its button, or its confirmation. */
function TakeOver({ state }: { readonly state: State }): ReactElement | null {
  const behind = useBehind(state);
  const [asked, setAsked] = useState<Prepared | NotOffered<"take_over"> | null>(null);
  const [cancelled, setCancelled] = useState(false);
  if (asked !== null && "groups" in asked) {
    return (
      <Asking
        title={WORDS.takeOver}
        prepared={asked}
        onClose={(sent) => {
          setAsked(null);
          setCancelled(!sent);
        }}
      />
    );
  }
  return behind ? null : (
    <Ask
      title={WORDS.takeOver}
      dataset={state.dataset}
      taken={cancelled}
      onPress={() => {
        setAsked(prepareTakeOver(state));
      }}
    >
      {asked === null ? null : <p role="alert">{NO_TAKE_OVER[asked.why]}</p>}
    </Ask>
  );
}

/** What may be done with the open session of a dataset, beside the dataset's own state: nothing beside one
 * asked for before a write ended, which `Session` (`Datasets.tsx`) says of it, and nothing where no session is
 * open. `onChanges` reads what the draft changes, and `onHolds` which descriptors it holds (D480). */
export function SessionActs({
  state,
  session,
  onChanges,
  onHolds,
}: {
  readonly state: State;
  readonly session: NonNullable<State["session"]>;
  readonly onChanges: () => void;
  readonly onHolds: () => void;
}): ReactElement {
  const behind = useBehind(state);
  const held = useHeld(session);
  return (
    <>
      {behind ? null : (
        <p>
          <button type="button" onClick={onChanges}>
            {WORDS.changes}
          </button>{" "}
          <button type="button" onClick={onHolds}>
            {WORDS.holds}
          </button>
        </p>
      )}
      {held ? (
        <>
          <p className="held">{WORDS.held}</p>
          <p>{WORDS.queue}</p>
          <Way to="change" session={session.session} />
        </>
      ) : (
        <TakeOver state={state} />
      )}
    </>
  );
}

/** Where the page cannot offer a discard whatever is read again: what waits for the session, and the way to end
 * it at the command line. */
function Elsewhere({ listing }: { readonly listing: Listing }): ReactElement {
  return (
    <>
      <p>{WAITS}</p>
      <Way to="discard" dataset={listing.dataset} session={listing.session} />
    </>
  );
}

/** Why a discard is not offered, and what to do. */
function NoDiscard({ why, listing }: { readonly why: NotOffered<"discard">["why"]; readonly listing: Listing }): ReactElement {
  return (
    <>
      <p role="alert">{NO_DISCARD[why]}</p>
      {why === "more" || why === "not-whole" ? <Elsewhere listing={listing} /> : null}
    </>
  );
}

/** The discard of the session a listing of its draft's changes is of: its button, its confirmation, or why it
 * is not offered. */
export function Discard({ listing }: { readonly listing: Listing }): ReactElement {
  const behind = useBehind(listing);
  const held = useHeld(listing);
  const [asked, setAsked] = useState<Prepared | NotOffered<"discard"> | null>(null);
  const [cancelled, setCancelled] = useState(false);
  if (asked !== null && "groups" in asked) {
    return (
      <Asking
        title={WORDS.discard}
        prepared={asked}
        onClose={(sent) => {
          setAsked(null);
          setCancelled(!sent);
        }}
      />
    );
  }
  if (behind) {
    return <p className="state">{NO_DISCARD.behind}</p>;
  }
  if (!held) {
    return <p className="state">{NO_DISCARD["not-held"]}</p>;
  }
  const known = listing.next !== undefined ? "more" : !listsAll(listing) || listing.changes.some((change) => change.too_large !== undefined) ? "not-whole" : null;
  return (
    <>
      <p className="held">{WORDS.held}</p>
      {known !== null ? (
        <>
          <p className="state">{NO_DISCARD[known]}</p>
          <Elsewhere listing={listing} />
        </>
      ) : (
        <Ask
          title={WORDS.discard}
          dataset={listing.dataset}
          taken={cancelled}
          onPress={() => {
            setAsked(prepareDiscard(listing));
          }}
        >
          {asked === null ? null : <NoDiscard why={asked.why} listing={listing} />}
        </Ask>
      )}
    </>
  );
}
