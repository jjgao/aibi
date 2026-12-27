/**
 * The import of a file as a new dataset (D474; D427's R88): its entry and its form, above the list of datasets
 * (`Datasets.tsx`), opened in place and never at an address (D412); and what the answer of one that was made says of
 * its release (`Imported`), which stands in the import's notice (`Fate.tsx`) and goes at a lock with every other box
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

import { isPositive, Num, sameText, type ServerNumber } from "../api";
import { type NotOffered, type Prepared, prepareImport, type Published } from "../api/writes";
import { Lined } from "../layout/Block";
import { endingOf, Field, nameOf, type Typed, UNTYPED } from "../layout/Field";
import { keyOf } from "../layout/key";
import { Segments } from "../layout/Segments";
import { Heading, Press } from "./Focus";
import { Note } from "./Notes";
import { Paged } from "./Paged";
import { Sure } from "./Sure";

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
  published: "Not offered: the list has a dataset with this id already. A new release of it is imported from the command line (aibi reimport). For a new dataset, give another id.",
  withdrawn: "Not offered: the list has a dataset with this id already, and every release of it was withdrawn. Give another id, or import it again from the command line (aibi import --after-withdrawal).",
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
  proposals: "The packs made proposals. They wait in the dataset's curation queue.",
  skipped: "Proposals of the packs that were not recorded:",
  why: "why:",
  noCodes: "no reason given",
  failed: "the pack's proposer failed",
  whole: "a whole descriptor",
  left: "More of these, left out of this answer:",
} as const;

type Skipped = NonNullable<Published["proposers"]>["skipped"][number];
type Name = NonNullable<Skipped["descriptor"]>;

/** How many the answer leaves out of a list, where it leaves any out. */
function Left({ count }: { readonly count: ServerNumber | undefined }): ReactElement | null {
  return count === undefined || !isPositive(count) ? null : (
    <p className="rest">
      {MADE.left} <Num value={count} />
    </p>
  );
}

/** A name that a pack gave, or the server's own words where it does not show it (D403). */
function Named({ value }: { readonly value: Name }): ReactElement {
  return "kind" in value ? <Segments value={[value]} /> : <Lined value={value} whole />;
}

/** A pack's proposal that was not recorded, or a proposer that failed. */
function Skip({ value }: { readonly value: Skipped }): ReactElement {
  const reasons = value.codes;
  return (
    <div className="entry">
      <p>
        <Lined value={value.pack} whole />: {value.descriptor === undefined ? MADE.failed : <Named value={value.descriptor} />}
        {value.pointer === undefined ? null : (
          <>
            {" "}
            <Named value={value.pointer} />
          </>
        )}
        ; {MADE.why}{" "}
        {reasons.length === 0
          ? MADE.noCodes
          : reasons.map((code, index) => (
              <span key={keyOf(index)}>
                {index === 0 ? null : ", "}
                <Lined value={code} whole />
              </span>
            ))}
      </p>
    </div>
  );
}

/** What the answer of an import says of the release it published: its label and manifest, the import report's notes and
 * the proposals that were skipped, and what is left out of each. Of an import it has no change (D470). */
export function Imported({ published }: { readonly published: Published }): ReactElement {
  const { notes, proposers } = published;
  return (
    <div className="imported">
      <p>
        {MADE.release} @<Num value={published.label} /> · manifest <Lined value={published.manifest} whole />
      </p>
      <p>{notes.length === 0 ? MADE.noNotes : MADE.notes}</p>
      {notes.length === 0 ? null : <Paged members={notes} step={20} what={<>notes of the import report</>} each={(note) => <Note value={note} />} />}
      <Left count={published.notes_truncated} />
      {proposers === undefined ? null : (
        <>
          {proposers.release === null || sameText(proposers.release, published.manifest) ? null : (
            <p>
              {MADE.another} <Lined value={proposers.release} whole />
            </p>
          )}
          {proposers.proposals.length === 0 ? null : <p>{MADE.proposals}</p>}
          {proposers.skipped.length === 0 ? null : (
            <>
              <p>{MADE.skipped}</p>
              <Paged members={proposers.skipped} step={20} what={<>skipped proposals</>} each={(one) => <Skip value={one} />} />
            </>
          )}
          <Left count={proposers.truncated} />
        </>
      )}
    </div>
  );
}
