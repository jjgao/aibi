/**
 * The withdrawal of a published release, every label of it (D490; D427's R102a). It is the only module that prepares one
 * (`prepareWithdraw`; a lint row), and it prepares it from the server's own answer to what the withdrawal would change
 * (`readWithdrawal`), read at a place of its own, which shows that answer whole with its button or offers nothing.
 *
 * A release of a dataset's own state leads to that place (`Datasets.tsx`).
 *
 * - `Withdraw`, that place's: the confirmation; or why there is none, and the way at the command line where no reading
 *   here would give one.
 * - `Refused`, what is said beside the server's own words where it refuses to work the answer out: nothing was withdrawn.
 */
import { type ReactElement, useState } from "react";

import type { ServerText } from "../api";
import { type NotOffered, type Prepared, prepareWithdraw } from "../api/writes";
import { Lined } from "../layout/Block";
import { useBehind } from "./Fate";
import { Heading } from "./Focus";
import { Sure } from "./Sure";
import { ToWithdraw } from "./Ways";

type Preview = Parameters<typeof prepareWithdraw>[0];

/** The fixed words. */
export const WORDS = { asking: "Withdraw this release of the dataset" } as const;

/** Why the withdrawal is not offered: fixed. */
export const NO_WITHDRAW = {
  "not-whole": "What withdrawing this release would change is more than this page shows for one confirmation, or a part of it cannot be shown whole, so this page does not offer to withdraw it.",
  spent: "The withdrawal was sent from this reading already. Read the dataset again; if the release is still published, it can be withdrawn from there.",
  locked: "Not offered: this page is locked.",
  node: "Not offered: this is not an answer that this page can send back. Read the dataset again, and withdraw the release from there.",
  behind: "Not offered: this was asked for before the last write sent from this page to this dataset ended, or one is out, and the dataset's releases can have changed since. Read the dataset again.",
} as const satisfies Readonly<Record<NotOffered<"withdraw">["why"], string>>;

/** What is said beside a refusal of the server's to work out what a withdrawal would change: fixed. */
export const REFUSED = {
  busy: "The server works out one such answer at a time, for everyone, and had no place for this one. Nothing was withdrawn. Read again when you want to ask once more: this page does not ask by itself.",
  no: "So this page does not offer to withdraw the release. Nothing was withdrawn.",
} as const;

/** Why the withdrawal is not offered, and the way to it where this page has none. */
function None({ why, preview }: { readonly why: NotOffered<"withdraw">["why"]; readonly preview: Preview }): ReactElement {
  return (
    <>
      <p className="state">{NO_WITHDRAW[why]}</p>
      {why === "not-whole" ? <ToWithdraw dataset={preview.dataset} manifest={preview.manifest} listed /> : null}
    </>
  );
}

/** What withdrawing a release would change, whole, and its button; or why it is not offered. `onCancel` goes back to the
 * dataset. */
export function Withdraw({ preview, onCancel }: { readonly preview: Preview; readonly onCancel: () => void }): ReactElement {
  const behind = useBehind(preview);
  const [asked] = useState<Prepared | NotOffered<"withdraw">>(() => prepareWithdraw(preview));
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
          {WORDS.asking} <Lined value={asked.dataset} whole />?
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

/** What is said beside the server's refusal to work out what a withdrawal would change: with no place for it (`busy`), or with
 * more of it than the server lists (`large`), which the command line does not need. */
export function Refused({ busy, large, dataset, manifest }: { readonly busy: boolean; readonly large: boolean; readonly dataset: ServerText; readonly manifest: ServerText }): ReactElement {
  return (
    <>
      <p className="state">{busy ? REFUSED.busy : REFUSED.no}</p>
      {large ? <ToWithdraw dataset={dataset} manifest={manifest} listed={false} /> : null}
    </>
  );
}
