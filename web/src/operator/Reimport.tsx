/**
 * The import of a file as the next release of a dataset that is there (D475; D427's R88a): its entry on the dataset's place
 * (`ReimportButton`), where a release is published, no session is open and the state is behind no write; and its form at a place of
 * its own, never an address (D412), from the server's own answer to what a re-import would replace (`readReplaces`). It is the
 * only module that prepares one (`prepareReimport`; a lint row).
 *
 * **What a person gives:** one file of this device, and where its table can get either of two names, which of them. The dataset's
 * name is not asked for: the one that the server gave is sent, which keeps the label and the name. Where the release has one table
 * and the file is one that names its table, a file of that table's own name is its next version, and nothing is asked. A file of
 * another name (`patients (1).csv`, of a second download) is either that table again or another one. The page cannot tell, and the
 * name is the one sign of a wrong file: it shows both, chooses neither, and goes on once the person has. In every other case the file
 * is named as for a new dataset (`Import.tsx`).
 *
 * **What it does not offer**, before any file is asked for: a release that names another importer than the core's own for files, or
 * none any more; one that is more than a confirmation shows; and one whose label and name no one name keeps. Each says so, and
 * how it is done at the command line (`ToReplace`).
 *
 * **Before anything is sent** the confirmation (`Sure.tsx`) shows the release that is replaced, its tables, all that is sent, and in
 * fixed words what stays, what goes, when the server asks and what it does not ask about. What a file holds is not read here, and no
 * more is said of it. Which questions the server asks, and the ids of the tables, are not worked out (D238, D482).
 */
import { type ReactElement, useRef, useState } from "react";

import { Num, type ServerText } from "../api";
import { type FileNames, nameOver, namesFor, type NotOffered, type Prepared, prepareReimport, refusesReimport } from "../api/writes";
import { Lined } from "../layout/Block";
import { endingOf, Field, nameOf, type Typed, UNTYPED } from "../layout/Field";
import { keyOf } from "../layout/key";
import { Whole } from "../layout/Whole";
import { useBehind } from "./Fate";
import { Heading, Press } from "./Focus";
import { WORDS as IMPORT } from "./Import";
import { Paged } from "./Paged";
import { Sure } from "./Sure";
import { ToReplace, UNTOLD } from "./Ways";

type Replaces = Parameters<typeof prepareReimport>[0];
type State = Parameters<typeof useBehind>[0];

/** The fixed words of the entry and the form. */
export const WORDS = {
  action: "Import a file as the next release of the dataset",
  publishes: "The file is published as the dataset's next release as soon as it is imported: readers who name no release are served it then. There is no draft to look at first. What stays and what goes is shown before anything is sent.",
  replaces: "It replaces the latest release:",
  file: IMPORT.file,
  several: "One file is the whole of the next release. For several tables, choose a workbook or a .zip that has all of them.",
  which: "The file has another name than the release's one table. Which is it?",
  kept: "A new version of the table",
  own: "Another table, named after the file:",
  original: IMPORT.original,
  confirm: IMPORT.confirm,
  asked: "Import this file as the next release of the dataset",
  cancel: IMPORT.cancel,
  sent: "The file was sent. What becomes of it is told at the top of these screens. To import another file, read the dataset again.",
} as const;

/** Why a re-import is not offered: fixed. */
export const NO_REIMPORT = {
  "no-file": "Choose a file first.",
  "no-choice": "Choose first whether the file is a new version of the table or another table.",
  importers: "Not offered: a file that is sent from this page is read by the server's own importer of files, aibi.files, and entries of this release name others. These are named:",
  "no-importer": "Not offered: no entry of this release names its importer any more, so this page cannot say what the dataset came from.",
  "not-whole": "Not offered: this page cannot show all that would be replaced and sent.",
  "no-name": "Not offered: no one name keeps both the dataset's label and its name as they are.",
  label: "Not offered: the dataset's name is one that the server does not take from this page again.",
  behind: "Not offered: this was asked for before the last write sent from this page to this dataset ended, or one is out. Read the dataset again, and import the file from there.",
  node: "Not offered: this is not an answer that this page can go on from. Read the dataset again, and import the file from there.",
  dataset: "Not offered: this is not the form of a dataset's id.",
  extension: "Not offered: the server reads no file whose name ends so. It reads .csv, .tsv, .txt, .xlsx, .xlsm, .ods, .parquet and .zip.",
  empty: "Not offered: the file is empty.",
  spent: "Not offered: this file was sent already. What became of it is told at the top of these screens. To send it again, choose it again.",
  original: "Not offered: the server does not take this name of the file. It is 1 to 4,096 characters, and holds no secret.",
  unlike: "Not offered: the file's name for the server cannot be empty or have a / in it.",
  table: "Not offered: the release has no one table whose name this file could keep. Choose the file again.",
  locked: "Not offered: this page is locked.",
} as const satisfies Readonly<Record<NotOffered<"reimport">["why"] | "no-file" | "no-choice", string>>;

type Why = keyof typeof NO_REIMPORT;

/** The way to the form from a dataset's state: none beside a state that is behind a write (D465). */
export function ReimportButton({ state, dataset, onReimport }: { readonly state: State; readonly dataset: ServerText; readonly onReimport: () => void }): ReactElement | null {
  return useBehind(state) ? null : (
    <p>
      <button type="button" onClick={onReimport}>
        {WORDS.action} <Lined value={dataset} whole />…
      </button>
    </p>
  );
}

/** Why no file is offered over the release, or not this one, with the importers that say so and the way where there is one. */
function None({ why, replaces }: { readonly why: Why; readonly replaces: Replaces }): ReactElement {
  const from = why === "importers" ? "source" : why === "no-importer" ? "unsaid" : why === "not-whole" || why === "no-name" || why === "label" ? "file" : null;
  return (
    <>
      <p>{NO_REIMPORT[why]}</p>
      {why === "importers" ? (
        <Paged members={replaces.importers} step={20} what={<>importers</>} each={(importer) => <Lined value={importer} whole />} />
      ) : null}
      {from === null ? null : <ToReplace dataset={replaces.dataset} manifest={replaces.release} name={why === "label" ? null : nameOver(replaces)} from={from} />}
    </>
  );
}

/** One of the two names, in the words of its choice. */
function Name({ name: { shown, untold } }: { readonly name: FileNames["kept"] }): ReactElement {
  return (
    <>
      <Whole value={shown} box="text" />
      {untold.map((word) => (
        <span key={word} className="note">
          {" "}
          {UNTOLD[word]}
        </span>
      ))}
    </>
  );
}

/** The form of a re-import, its confirmation, or why there is none. `onCancel` goes back to the dataset. */
export function Reimport({ replaces, onCancel }: { readonly replaces: Replaces; readonly onCancel: () => void }): ReactElement {
  const behind = useBehind(replaces);
  const [asked, setAsked] = useState<Prepared | null>(null);
  const [sent, setSent] = useState(false);
  const [refused] = useState(() => refusesReimport(replaces));
  if (sent) {
    return <p className="state">{WORDS.sent}</p>;
  }
  // A confirmation that is open stays: its own write leaves the reading behind, and it says itself what was not sent.
  const why = behind && asked === null ? "behind" : refused?.why;
  return why === undefined ? (
    <Form
      replaces={replaces}
      asked={asked}
      onAsked={setAsked}
      onCancel={onCancel}
      onSent={() => {
        setSent(true);
      }}
    />
  ) : (
    <None why={why} replaces={replaces} />
  );
}

/** The form, and under it the confirmation of what it gives. */
function Form({ replaces, asked, onAsked, onCancel, onSent }: {
  readonly replaces: Replaces;
  readonly asked: Prepared | null;
  readonly onAsked: (asked: Prepared | null) => void;
  readonly onCancel: () => void;
  readonly onSent: () => void;
}): ReactElement {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [chosen, setChosen] = useState(0);
  const [original, setOriginal] = useState<Typed>(UNTYPED);
  const [filled, setFilled] = useState<Typed>(UNTYPED);
  const [table, setTable] = useState<"kept" | "own" | null>(null);
  const [why, setWhy] = useState<Why | null>(null);
  const [tries, setTries] = useState(0);
  const names = file === null ? null : namesFor(replaces, file, original);
  const prepare = (): Prepared | Why => {
    const [now] = input.current?.files ?? [];
    if (now === undefined) {
      return "no-file";
    }
    const two = namesFor(replaces, now, original);
    if (two !== null && !two.same && table === null) {
      return "no-choice";
    }
    const made = prepareReimport(replaces, now, two !== null && (two.same || table === "kept") ? null : `${original}${endingOf(now)}`);
    return "groups" in made ? made : made.why;
  };
  return (
    <>
      <fieldset className="asking">
        <legend>
          <Heading level={3} taken={false}>
            {WORDS.action} <Lined value={replaces.dataset} whole />
          </Heading>
        </legend>
        <p>{WORDS.publishes}</p>
        <p>
          {WORDS.replaces} @<Num value={replaces.label} /> · manifest <Lined value={replaces.release} whole />
        </p>
        <fieldset className="fields" disabled={asked !== null} aria-label="what to import">
          <label>
            {WORDS.file}
            <input
              ref={input}
              type="file"
              onChange={(event) => {
                const [now] = event.currentTarget.files ?? [];
                const own = now === undefined ? UNTYPED : nameOf(now);
                // As in `Import.tsx`; and which table a file is, is chosen for that file.
                if (original === filled || original === UNTYPED) {
                  setOriginal(own);
                }
                setFilled(own);
                setFile(now ?? null);
                setTable(null);
                setChosen((before) => before + 1);
              }}
            />
          </label>
          <p>{WORDS.several}</p>
          {names === null || names.same ? null : (
            <fieldset key={keyOf(chosen)} className="fields">
              <legend>{WORDS.which}</legend>
              <label>
                <input
                  type="radio"
                  name="table"
                  onChange={() => {
                    setTable("kept");
                  }}
                />{" "}
                {WORDS.kept} <Name name={names.kept} />
              </label>
              <label>
                <input
                  type="radio"
                  name="table"
                  onChange={() => {
                    setTable("own");
                  }}
                />{" "}
                {WORDS.own} {names.own === null ? null : <Name name={names.own} />}
              </label>
            </fieldset>
          )}
          {file === null || (names !== null && (names.same || table !== "own")) ? null : (
            <Field value={original} onChange={setOriginal}>
              {WORDS.original}
            </Field>
          )}
        </fieldset>
        {asked === null ? (
          <>
            <p>
              <Press
                key={keyOf(tries)}
                taken={tries > 0}
                onPress={() => {
                  const made = prepare();
                  if (typeof made === "string") {
                    setWhy(made);
                    setTries((before) => before + 1);
                  } else {
                    setWhy(null);
                    onAsked(made);
                  }
                }}
              >
                {WORDS.confirm}…
              </Press>{" "}
              <button type="button" onClick={onCancel}>
                {WORDS.cancel}
              </button>
            </p>
            {why === null ? null : (
              <div role="alert" key={keyOf(tries)}>
                <None why={why} replaces={replaces} />
              </div>
            )}
          </>
        ) : null}
      </fieldset>
      {asked === null ? null : (
        <fieldset className="asking">
          <legend>
            <Heading level={3} taken>
              {WORDS.asked} <Lined value={asked.dataset} whole />?
            </Heading>
          </legend>
          <Sure
            prepared={asked}
            onClose={(gone) => {
              if (gone) {
                onSent();
                return;
              }
              onAsked(null);
              setTries((before) => before + 1);
            }}
          />
        </fieldset>
      )}
    </>
  );
}
