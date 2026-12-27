/**
 * What a person does at the command line where this page does not do it (D465): one table of whole sequences
 * of commands, so that no screen names a command that fails without the one before it. The command line
 * holds its own handle, and a session this page took over is not the command line's any more, so a way to
 * change or to discard a draft starts with a take-over, whoever held the session: it ends this page's hold,
 * which is said. Every text of these screens that sends a person to a curation session's commands takes them
 * from here; `e2e/session.spec.ts` and `e2e/accept.spec.ts` run each sentence's commands, in order, against the
 * real server.
 */
import type { ReactElement } from "react";

/** The commands of each way, in order: fixed. Each is given the dataset's id. */
export const CLI_WAYS = {
  change: ["aibi session take-over", "aibi session change"],
  discard: ["aibi session take-over", "aibi changes", "aibi session discard"],
  list: ["aibi changes"],
  accept: ["aibi session take-over", "aibi session preview", "aibi session accept"],
} as const;

/** What waits while a session is open: said beside each open session, and beside the way to end one at the
 * command line (D462). */
export const WAITS = "Imports into this dataset and withdrawals of its releases wait until the session ends.";

/** The words around them: fixed. */
export const WORDS = {
  change: "To change the draft in any other way, take the session over from the command line:",
  discard: "To discard the draft, use the command line:",
  list: "To read all of it, use the command line:",
  accept: "To see it and accept the proposal, use the command line:",
  then: ", then ",
  printed: "The second lists the draft's changes, and ends with the last as it is to be given.",
  shown: "The second lists what the accept would change, and ends with the last as it is to be given; one too large for the server to list is too large for the command line too.",
  ends: "That ends this page's hold.",
} as const;

/** One command. */
function Command({ way, at }: { readonly way: keyof typeof CLI_WAYS; readonly at: 0 | 1 | 2 }): ReactElement | null {
  const commands: readonly (typeof CLI_WAYS)[keyof typeof CLI_WAYS][number][] = CLI_WAYS[way];
  const command = commands[at];
  return command === undefined ? null : (
    <>
      {at === 0 ? " " : WORDS.then}
      <span className="command">{command}</span>
    </>
  );
}

/** What to do at the command line, whole. */
export function Way({ to }: { readonly to: keyof typeof CLI_WAYS }): ReactElement {
  return (
    <p className="way">
      {WORDS[to]}
      <Command way={to} at={0} />
      <Command way={to} at={1} />
      <Command way={to} at={2} />.{to === "discard" ? <> {WORDS.printed}</> : null}
      {to === "accept" ? <> {WORDS.shown}</> : null}
      {to === "list" ? null : <> {WORDS.ends}</>}
    </p>
  );
}
