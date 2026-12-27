/**
 * The opening of a curation session on a dataset (D467; D427's R87e): a button on the dataset's place, where no
 * session is open and a release is published, which opens the confirmation in place (`Sure.tsx`), never a route
 * or an address (D412). It is the only module that prepares one (`prepareOpen`; a lint row), and it prepares it as
 * the button is pressed, from the dataset's own state on the page. Beside a state asked for before a write to the
 * dataset ended there is no button: `Session` (`Datasets.tsx`) says of the state what it is.
 */
import { type ReactElement, useState } from "react";

import { type NotOffered, type Prepared, prepareOpen } from "../api/writes";
import { Lined } from "../layout/Block";
import { useBehind } from "./Fate";
import { Heading, Press } from "./Focus";
import { Sure } from "./Sure";

type State = Parameters<typeof prepareOpen>[0];

/** The fixed words. */
export const WORDS = { action: "Open a curation session", on: "on the dataset" } as const;

/** Why an opening is not offered: fixed. */
export const NO_OPEN = {
  "not-whole": "This page cannot show all of what opening a session here asserts, so it does not offer it.",
  spent: "An opening was sent from this reading of the dataset already. Read the dataset again; if no session is open then, one can be opened from there.",
  locked: "Not offered: this page is locked.",
  node: "Not offered: this is not a state of the dataset that this page read. Read the dataset again, and open a session from there.",
  behind: "Not offered: this was asked for before the last write sent from this page to this dataset ended. Read the dataset again, and open a session from there.",
  "no-release": "Not offered: the dataset has no published release to open a session from.",
  "held-by": "Not offered: a session is open on this dataset already. Read the dataset again.",
} as const satisfies Readonly<Record<NotOffered<"open">["why"], string>>;

/** The opening of a session on a dataset: its button, or its confirmation. */
export function Open({ state }: { readonly state: State }): ReactElement | null {
  const behind = useBehind(state);
  const [asked, setAsked] = useState<Prepared | NotOffered<"open"> | null>(null);
  const [cancelled, setCancelled] = useState(false);
  if (asked !== null && "groups" in asked) {
    return (
      <fieldset className="asking">
        <legend>
          <Heading level={3} taken>
            {WORDS.action} {WORDS.on} <Lined value={asked.dataset} whole />?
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
  return behind ? null : (
    <>
      <p>
        <Press
          taken={cancelled}
          onPress={() => {
            setAsked(prepareOpen(state));
          }}
        >
          {WORDS.action} {WORDS.on} <Lined value={state.dataset} whole />…
        </Press>
      </p>
      {asked === null ? null : <p role="alert">{NO_OPEN[asked.why]}</p>}
    </>
  );
}
