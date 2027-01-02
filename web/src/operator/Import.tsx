/**
 * The import of a file as a new dataset (D474; D427's R88): its entry and its form, above the list of datasets
 * (`Datasets.tsx`), opened in place and never at an address (D412); and what the answer of one that was made says of
 * its release, and of a re-import's the changes too (`Imported`; R88a), which stands in the import's notice (`Fate.tsx`) and goes at a lock with every other box
 * (R97). It is the only module that prepares an import (`prepareImport`; a lint row).
 *
 * **What a person gives:** one file of this device, the new dataset's id, the file's name for the server, and the
 * dataset's name or none. No path of the server's, no pack and no choice of sheets. The file's name is public, so the
 * form fills it in from the file and lets it be changed; its ending is the file's own and is not asked for, and the
 * confirmation shows the whole of it as it is sent. **The file is read from its field at the press**, never kept from
 * an event: a file that was changed and chosen again at the same path gives no event.
 *
 * **Before anything is sent** the confirmation (`Sure.tsx`) shows all that is sent and what becomes public, in a
 * group of its own under the form, whose fields stand still meanwhile. An id that the list has is not offered, whatever became of its releases:
 * the list can be behind, and the server decides (`DATASET_EXISTS`, or its own rule after a withdrawal, D472), as its
 * refusal then says. Nothing here says that anything is hidden: it says what readers see.
 */
import { type ReactElement, useRef, useState } from "react";

import { Num, sameText } from "../api";
import { type NotOffered, type Prepared, prepareImport, type Published } from "../api/writes";
import { Lined } from "../layout/Block";
import { endingOf, Field, nameOf, type Typed, UNTYPED } from "../layout/Field";
import { keyOf } from "../layout/key";
import { Heading, Press } from "./Focus";
import { Changed, Note } from "./Notes";
import { ONE_OF_THEM } from "./LockedFate";
import { Paged } from "./Paged";
import { LeftOut, Skipped } from "./Released";
import { Sure } from "./Sure";
import { AFTER_WITHDRAWAL } from "./Ways";

/** The fixed words of the entry and the form. */
export const WORDS = {
  action: "Import a file as a new dataset",
  publishes: "An import is published as soon as it is done: readers can see the dataset then. There is no draft to look at first, and no limit can be set before that.",
  file: "The file: one .csv, .tsv, .txt, .xlsx, .xlsm, .ods, .parquet or .zip",
  several: "For several tables, choose a workbook or a .zip.",
  dataset: "Id of the new dataset: small letters, digits and _, a letter first",
  original: "The file's name for the server, without its ending. Readers can see it: change it if it says more than it should",
  name: "Name of the dataset; if you give none, it is named after the file",
  confirm: "Show what will be sent",
  asked: "Import this file as the new dataset",
  cancel: "Cancel",
} as const;

/** Why an import is not offered: fixed. */
export const NO_IMPORT = {
  "no-file": "Choose a file first.",
  published: "Not offered: the list has a dataset with this id already. For a new dataset, give another id. To send a file as the next release of this one, open the dataset in the list below, and go on from there.",
  withdrawn: `Not offered: the list has a dataset with this id already, and every release of it was withdrawn. ${ONE_OF_THEM} Give another id, or import it under this one ${AFTER_WITHDRAWAL}`,
  dataset: "Not offered: this is not the form of a dataset's id. It is 1 to 64 small letters, digits and _, a letter first, with no two _ together.",
  extension: "Not offered: the server reads no file whose name ends so. It reads .csv, .tsv, .txt, .xlsx, .xlsm, .ods, .parquet and .zip.",
  empty: "Not offered: the file is empty.",
  spent: "Not offered: this file was sent already. What became of it is told at the top of these screens. To send it again, choose it again.",
  original: "Not offered: the server does not take this name of the file. It is 1 to 4,096 characters, and holds no secret.",
  unlike: "Not offered: the file's name for the server cannot be empty or have a / in it.",
  label: "Not offered: the server does not take this name of the dataset. It is up to 4,096 characters, and holds no secret.",
  "not-whole": "This page cannot show all of what this import sends, so it does not offer it.",
  locked: "Not offered: this page is locked.",
} as const satisfies Readonly<Record<NotOffered<"import_dataset">["why"] | "no-file" | "published" | "withdrawn", string>>;

type Why = keyof typeof NO_IMPORT;

/** The import of a file: its entry where it is `offered`, or its form. `listed` says what the list has under an id. */
export function Import({ offered, listed }: { readonly offered: boolean; readonly listed: (id: string) => "published" | "withdrawn" | null }): ReactElement | null {
  const [open, setOpen] = useState(false);
  const [closed, setClosed] = useState(false);
  if (open) {
    return (
      <Form
        listed={listed}
        onClose={(sent) => {
          setOpen(false);
          setClosed(!sent);
        }}
      />
    );
  }
  return offered ? (
    <p>
      <Press
        taken={closed}
        onPress={() => {
          setOpen(true);
        }}
      >
        {WORDS.action}…
      </Press>
    </p>
  ) : null;
}

/** The form, and under it the confirmation of what it gives. `onClose` with whether an import was sent. */
function Form({ listed, onClose }: { readonly listed: (id: string) => "published" | "withdrawn" | null; readonly onClose: (sent: boolean) => void }): ReactElement {
  const chosen = useRef<HTMLInputElement>(null);
  const [dataset, setDataset] = useState<Typed>(UNTYPED);
  const [original, setOriginal] = useState<Typed>(UNTYPED);
  const [filled, setFilled] = useState<Typed>(UNTYPED);
  const [name, setName] = useState<Typed>(UNTYPED);
  const [asked, setAsked] = useState<Prepared | null>(null);
  const [why, setWhy] = useState<Why | null>(null);
  const [tries, setTries] = useState(0);
  const prepare = (): Prepared | Why => {
    const [file] = chosen.current?.files ?? [];
    if (file === undefined) {
      return "no-file";
    }
    const made = prepareImport({ dataset, file, original: `${original}${endingOf(file)}`, name: name === UNTYPED ? null : name });
    return "groups" in made ? (listed(dataset) ?? made) : made.why;
  };
  return (
    <>
      <fieldset className="asking">
        <legend>
          <Heading level={3} taken>
            {WORDS.action}
          </Heading>
        </legend>
        <p>{WORDS.publishes}</p>
        <fieldset className="fields" disabled={asked !== null} aria-label="what to import">
          <label>
            {WORDS.file}
            <input
              ref={chosen}
              type="file"
              onChange={(event) => {
                const [file] = event.currentTarget.files ?? [];
                const own = file === undefined ? UNTYPED : nameOf(file);
                // A name the person typed stays, whatever file is chosen after it; the one filled in goes with its file.
                if (original === filled || original === UNTYPED) {
                  setOriginal(own);
                }
                setFilled(own);
              }}
            />
          </label>
          <p>{WORDS.several}</p>
          <Field value={dataset} onChange={setDataset}>
            {WORDS.dataset}
          </Field>
          <Field value={original} onChange={setOriginal}>
            {WORDS.original}
          </Field>
          <Field value={name} onChange={setName}>
            {WORDS.name}
          </Field>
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
                    setAsked(made);
                  }
                }}
              >
                {WORDS.confirm}…
              </Press>{" "}
              <button
                type="button"
                onClick={() => {
                  onClose(false);
                }}
              >
                {WORDS.cancel}
              </button>
            </p>
            {why === null ? null : (
              <p role="alert" key={keyOf(tries)}>
                {NO_IMPORT[why]}
              </p>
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
            onClose={(sent) => {
              if (sent) {
                onClose(true);
                return;
              }
              setAsked(null);
              setTries((before) => before + 1);
            }}
          />
        </fieldset>
      )}
    </>
  );
}

/** The fixed words of what an answer says of the release. */
export const MADE = {
  release: "Published as release",
  noNotes: "The import report has no note.",
  notes: "The import report:",
  another: "The packs read another release than this one for their proposals: manifest",
  changes: "What changed. What went is listed by its id, as far as the server lists it, and not what was set on it. What was added has nothing set on it by an operator.",
  noChanges: "The server lists no change to what the release says of its tables and columns. Its rows can be others.",
  proposals: "The packs made proposals. They wait in the dataset's curation queue.",
} as const;

/** What the answer of an import says of the release it published: its label and manifest, the import report's notes and
 * the proposals that were skipped, and what is left out of each; and of a re-import (`again`) the changes, of which an import has none (D470). */
export function Imported({ published, again }: { readonly published: Published; readonly again: boolean }): ReactElement {
  const { notes, proposers, changes } = published;
  return (
    <div className="imported">
      <p>
        {MADE.release} @<Num value={published.label} /> · manifest <Lined value={published.manifest} whole />
      </p>
      {again ? (
        <>
          <p>{changes.length === 0 ? MADE.noChanges : MADE.changes}</p>
          {changes.length === 0 ? null : <Paged members={changes} step={20} what={<>changes</>} each={(change) => <Changed value={change} />} />}
          <LeftOut count={published.changes_truncated} />
        </>
      ) : null}
      <p>{notes.length === 0 ? MADE.noNotes : MADE.notes}</p>
      {notes.length === 0 ? null : <Paged members={notes} step={20} what={<>notes of the import report</>} each={(note) => <Note value={note} />} />}
      <LeftOut count={published.notes_truncated} />
      {proposers === undefined ? null : (
        <>
          {proposers.release === null || sameText(proposers.release, published.manifest) ? null : (
            <p>
              {MADE.another} <Lined value={proposers.release} whole />
            </p>
          )}
          {proposers.proposals.length === 0 ? null : <p>{MADE.proposals}</p>}
          <Skipped members={proposers.skipped} leftOut={proposers.truncated} />
        </>
      )}
    </div>
  );
}
