/**
 * What a person does at the command line where this page does not do it (D465): one table of whole sequences
 * of commands, so that no screen names a command that fails without the one before it. The command line
 * holds its own handle, and a session this page took over is not the command line's any more, so a way to
 * change, to publish or to discard a draft starts with a take-over, whoever held the session: it ends this page's hold,
 * which is said. Every text of these screens that sends a person to a curation session's commands takes them
 * from here; `e2e/session.spec.ts` and `e2e/accept.spec.ts` run each sentence's commands, in order, against the
 * real server. `Whole` is the one that takes no session: how a descriptor of the draft is read whole.
 */
import type { ReactElement } from "react";

import type { ServerText } from "../api";
import { Lined } from "../layout/Block";

/** The commands of each way, in order: fixed. Each is given the dataset's id, which stands in it where the command
 * takes nothing else that this page cannot say (`Way`). */
export const CLI_WAYS = {
  change: ["aibi session take-over", "aibi session change"],
  discard: ["aibi session take-over", "aibi changes", "aibi session discard"],
  publish: ["aibi session take-over", "aibi changes", "aibi session publish"],
  list: ["aibi changes"],
  accept: ["aibi session take-over", "aibi session preview", "aibi session accept"],
} as const;

/** What waits while a session is open: said beside each open session, and beside the way to end one at the
 * command line (D462). */
export const WAITS = "Imports into this dataset and withdrawals of its releases wait until the session ends.";

/** The words around them: fixed. */
export const WORDS = {
  change: "To change the draft in any other way, use the command line:",
  discard: "To discard the draft, use the command line:",
  publish: "To publish the draft, use the command line:",
  list: "To read all of it, use the command line:",
  accept: "To see it and accept the proposal, use the command line:",
  then: ", then ",
  printed: "The second lists the draft's changes, and ends with the last as it is to be given.",
  printedHidden: "The second lists the draft's changes and what they change of what is hidden, and ends with the last as it is to be given.",
  shown: "The second lists what the accept would change, and ends with the last as it is to be given; one too large for the server to list is too large for the command line too.",
  ends: "That ends this page's hold.",
} as const;

/** The command that prints a descriptor of a dataset's draft whole, before and after the two ids: fixed. */
export const CLI_SHOW = ["aibi show", "--release draft"] as const;

/** Its words: fixed. */
export const WHOLE = {
  before: "A long value is cut here, and marked where it is. To read each value whole, use the command line:",
  after: "It leaves out the tombstones.",
} as const;

/** Where the whole of a descriptor's values can be read. */
export function Whole({ dataset, descriptor }: { readonly dataset: ServerText; readonly descriptor: ServerText }): ReactElement {
  return (
    <p className="way">
      {WHOLE.before}{" "}
      <span className="command">
        {CLI_SHOW[0]} <Lined value={dataset} whole /> <Lined value={descriptor} whole /> {CLI_SHOW[1]}
      </span>
      . {WHOLE.after}
    </p>
  );
}

/** One command. */
function Command({ way, at, dataset }: { readonly way: keyof typeof CLI_WAYS; readonly at: 0 | 1 | 2; readonly dataset: ServerText | null }): ReactElement | null {
  const commands: readonly (typeof CLI_WAYS)[keyof typeof CLI_WAYS][number][] = CLI_WAYS[way];
  const command = commands[at];
  return command === undefined ? null : (
    <>
      {at === 0 ? " " : WORDS.then}
      <span className="command">
        {command}
        {dataset === null ? null : (
          <>
            {" "}
            <Lined value={dataset} whole />
          </>
        )}
      </span>
    </>
  );
}

/** What to do at the command line, whole; of `dataset`, whose id each command is given, where a way needs nothing
 * else. */
export function Way({ to, dataset = null }: { readonly to: keyof typeof CLI_WAYS; readonly dataset?: ServerText | null }): ReactElement {
  return (
    <p className="way">
      {WORDS[to]}
      <Command way={to} at={0} dataset={dataset} />
      <Command way={to} at={1} dataset={dataset} />
      <Command way={to} at={2} dataset={dataset} />.{to === "discard" ? <> {WORDS.printed}</> : to === "publish" ? <> {WORDS.printedHidden}</> : null}
      {to === "accept" ? <> {WORDS.shown}</> : null}
      {to === "list" ? null : <> {WORDS.ends}</>}
    </p>
  );
}
