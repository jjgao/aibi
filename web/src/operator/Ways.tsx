/**
 * What a person does at the command line where this page does not do it (D465): one table of whole sequences
 * of commands, so that no screen names a command that fails without the one before it. The command line
 * holds its own handle, and a session this page took over is not the command line's any more, so a way to
 * change, to publish or to discard a draft, or to accept a proposal into it, has a take-over before the rest, whoever held
 * the session: it ends this page's hold, which is said. The take-over names no session and takes over whichever is open, so
 * `aibi status` stands before it, and the way says to go on only while the session it is of, by its number, is still the one
 * open (D479). Every text of these screens that sends a person to a curation session's commands takes them
 * from here; `e2e/session.spec.ts` and `e2e/accept.spec.ts` run each sentence's commands, in order, against the
 * real server. `Whole` is the one that takes no session: how a descriptor of the draft is read whole.
 */
import type { ReactElement } from "react";

import { Num, type ServerNumber, type ServerText, type Whole as Held } from "../api";
import { Lined } from "../layout/Block";
import { Whole as WholeValue } from "../layout/Whole";

/** The commands of each way, in order: fixed. Each is given the dataset's id, which stands in it where the command
 * takes nothing else that this page cannot say (`Way`). */
export const CLI_WAYS = {
  change: ["aibi status", "aibi session take-over", "aibi session change"],
  put: ["aibi status", "aibi session take-over", "aibi session put"],
  discard: ["aibi status", "aibi session take-over", "aibi changes", "aibi session discard"],
  publish: ["aibi status", "aibi session take-over", "aibi changes", "aibi session publish"],
  list: ["aibi changes"],
  accept: ["aibi status", "aibi session take-over", "aibi session preview", "aibi session accept"],
} as const;

/** What waits while a session is open: said beside each open session, and beside the way to end one at the
 * command line (D462). */
export const WAITS = "Imports into this dataset and withdrawals of its releases wait until the session ends.";

/** The words around them: fixed. */
export const WORDS = {
  change: "To change the draft in any other way, use the command line:",
  put: "To write a descriptor anew from a file, use the command line:",
  discard: "To discard the draft, use the command line:",
  publish: "To publish the draft, use the command line:",
  list: "To read all of it, use the command line:",
  accept: "To see it and accept the proposal, use the command line:",
  then: ", then ",
  first: "The first shows which session is open. Go on only if it is still the one with the number",
  whichever: ": the second takes over whichever is open.",
  printed: "The third lists the draft's changes, and ends with the last as it is to be given.",
  printedHidden: "The third lists the draft's changes and what they change of what is hidden, and ends with the last as it is to be given.",
  shown: "The third lists what the accept would change, and ends with the last as it is to be given; one too large for the server to list is too large for the command line too.",
  ends: "The take-over ends this page's hold.",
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

/** The command that prints a descriptor of the latest release, before the two ids, and what it is for: fixed. */
export const CLI_LATEST = "aibi show";
export const LATEST = "To read the descriptor in the latest release, use the command line:";

/** Where what a write may have done to a descriptor can be read, once it is published. */
export function Latest({ dataset, descriptor }: { readonly dataset: ServerText; readonly descriptor: ServerText }): ReactElement {
  return (
    <p className="way">
      {LATEST}{" "}
      <span className="command">
        {CLI_LATEST} <Lined value={dataset} whole /> <Lined value={descriptor} whole />
      </span>
      .
    </p>
  );
}

/** The commands that send a file, each whole, with places (D475, D491): a file is often called otherwise on a disk, and its name
 * names its table. Every sentence that names one draws it from here, and `test_import_names.py` runs each as it stands. Fixed. */
export const CLI_FILE = {
  import: "aibi import --after-withdrawal --upload --original-name=<file name> --name=<dataset's name> -- <dataset> <file>",
  reimport: "aibi reimport --upload --original-name=<file name> --name=<dataset's name> --expected=<manifest> -- <dataset> <file>",
  nameless: "aibi reimport --upload --original-name=<file name> --expected=<manifest> -- <dataset> <file>",
  pack: "aibi reimport --pack=<pack> --expected=<manifest> -- <dataset> <path>",
  database: "aibi reimport --connection --expected=<manifest> -- <dataset> <connection>",
} as const;

/** How a dataset whose every release was withdrawn is imported again there. Fixed. */
export const AFTER_WITHDRAWAL = `from the command line, with the names it was to have here: ${CLI_FILE.import}.` as const;

/** How a re-import that asks is answered (D475): the command with places for what this page sent, and the values of these
 * beside it, as data. The page makes no command line of them: a name can hold what a shell reads. Fixed. */
export const REIMPORT = {
  right: "If the file is right, answer there. If not, correct it and choose it again.",
  again: "The command line does not go on from here. It asks the same again where the file and both names are the same, and it publishes at once if the server has nothing to ask.",
  values: "What stands in each place. A value with a space or another sign that the shell reads is to be quoted there; this page quotes none. Where a line says that characters are shown as escapes, give each character itself and not its escape.",
  original: "<file name>:",
  name: "<dataset's name>:",
  manifest: "<manifest>:",
  dataset: "<dataset>:",
  file: "<file>: the same file, where it is on this computer. Its name there can be another; its ending cannot.",
} as const;

/** How a dataset that this page does not re-import is re-imported there (R88a): each command after the case it is for, with the
 * values this page has beside them, as `REIMPORT` has them. Fixed. */
export const OVER = {
  reimport: "From a file here, at the command line, over this release and no other:",
  nameless: "From a file here, at the command line, over this release and no other:",
  file: "If it came from a file, and no pack read that, at the command line:",
  pack: "If a pack read it, from where its files are on the server, at the command line:",
  database: "If it came from a database, at the command line:",
  original: "<file name>: where the file has one table, the name by which that is found again, with the ending of the file; of a workbook or a .zip, the file's own name. The command aibi replaces <dataset> lists the names.",
  here: "<file>: the file, where it is on this computer.",
  packs: "<pack>: the pack's id.",
  path: "<path>: the whole path on the server.",
  connection: "<connection>: the connection's name in the server's configuration.",
  label: "Without --name, the label and the name that the dataset has can be replaced by the source's.",
} as const;

/** What of a value its line does not tell (D483): fixed. */
export const UNTOLD = {
  edges: "It begins or ends with a space, a tab or a line break, which is part of it.",
  blank: "It is nothing but spaces, tabs or line breaks, which are part of it.",
  spelled: "It has, as plain characters, what this page writes for a character that may not be drawn (such as \\u200b). These are plain characters, to be given as they are.",
} as const;

/** A name as `writes.ts` keeps it: shown whole, and what that form does not tell of it. */
interface Sent {
  readonly shown: Held;
  readonly untold: readonly (keyof typeof UNTOLD)[];
}

/** What stands in one place of the command, whole and with every character of it told. */
function Given({ place, sent: { shown, untold } }: { readonly place: "original" | "name"; readonly sent: Sent }): ReactElement {
  return (
    <div>
      {REIMPORT[place]} <WholeValue value={shown} box="text" />
      {untold.map((word) => (
        <p key={word} className="note">
          {UNTOLD[word]}
        </p>
      ))}
    </div>
  );
}

/** What to do at the command line where a re-import asks. */
export function ToAnswer({ dataset, original, name, manifest }: Readonly<Record<"dataset" | "manifest", ServerText> & Record<"original" | "name", Sent>>): ReactElement {
  return (
    <div className="way">
      <p>
        {REIMPORT.right} {REIMPORT.again}
      </p>
      <p className="command">{CLI_FILE.reimport}</p>
      <p>{REIMPORT.values}</p>
      <Given place="original" sent={original} />
      <Given place="name" sent={name} />
      <p>
        {REIMPORT.manifest} <Lined value={manifest} whole />
      </p>
      <p>
        {REIMPORT.dataset} <Lined value={dataset} whole />
      </p>
      <p>{REIMPORT.file}</p>
    </div>
  );
}

/** What to do at the command line where this page does not re-import the dataset: of `file`, a file sent from here; of `source`, from
 * where it came from, which its release does not say (`unsaid`) or says was no file of the core's own importer. */
export function ToReplace({ dataset, manifest, name, from }: Readonly<Record<"dataset" | "manifest", ServerText>> & { readonly name: Sent | null; readonly from: "file" | "source" | "unsaid" }): ReactElement {
  const file = name === null ? "nameless" : "reimport";
  return (
    <div className="way">
      {from === "source" ? null : (
        <>
          <p>{from === "file" ? OVER[file] : OVER.file}</p>
          <p className="command">{CLI_FILE[file]}</p>
        </>
      )}
      {from === "file" ? null : (
        <>
          <p>{OVER.pack}</p>
          <p className="command">{CLI_FILE.pack}</p>
          <p>{OVER.database}</p>
          <p className="command">{CLI_FILE.database}</p>
        </>
      )}
      <p>{REIMPORT.values}</p>
      {from === "source" ? null : <p>{OVER.original}</p>}
      {from === "source" || name === null ? null : <Given place="name" sent={name} />}
      <p>
        {REIMPORT.manifest} <Lined value={manifest} whole />
      </p>
      <p>
        {REIMPORT.dataset} <Lined value={dataset} whole />
      </p>
      {from === "source" ? null : <p>{OVER.here}</p>}
      {from === "file" ? null : (
        <>
          <p>{OVER.packs}</p>
          <p>{OVER.path}</p>
          <p>{OVER.connection}</p>
        </>
      )}
      {from === "file" && name !== null ? null : <p>{OVER.label}</p>}
    </div>
  );
}

/** One command. */
function Command({ way, at, dataset }: { readonly way: keyof typeof CLI_WAYS; readonly at: 0 | 1 | 2 | 3; readonly dataset: ServerText | null }): ReactElement | null {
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
 * else; and of the `session` with this number, where the way takes one over. */
export function Way({
  to,
  dataset = null,
  session,
}: { readonly dataset?: ServerText | null } & ({ readonly to: "list"; readonly session?: never } | { readonly to: Exclude<keyof typeof CLI_WAYS, "list">; readonly session: ServerNumber })): ReactElement {
  return (
    <p className="way">
      {WORDS[to]}
      <Command way={to} at={0} dataset={dataset} />
      <Command way={to} at={1} dataset={dataset} />
      <Command way={to} at={2} dataset={dataset} />
      <Command way={to} at={3} dataset={dataset} />.
      {session === undefined ? null : (
        <>
          {" "}
          {WORDS.first} <Num value={session} />
          {WORDS.whichever}
        </>
      )}
      {to === "discard" ? <> {WORDS.printed}</> : to === "publish" ? <> {WORDS.printedHidden}</> : null}
      {to === "accept" ? <> {WORDS.shown}</> : null}
      {to === "list" ? null : <> {WORDS.ends}</>}
    </p>
  );
}
