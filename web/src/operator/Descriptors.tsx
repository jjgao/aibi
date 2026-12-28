/**
 * Which descriptors the draft of an open curation session holds (D480, D471; D427's R103a), a part of the list at a time as the
 * server gives it: the dataset, each table followed by its columns, then the relationships, the coverages and the
 * endpoints, each with its label, and a button that reads it whole (`Descriptor.tsx`). Every text is data.
 *
 * **A table's columns stand behind a button**, since a table can have a thousand of them. Which table they are of is the
 * list's own order (D471) and no reading of an id: a column belongs to the table before it. The first columns of a part
 * that begins inside a table's have none before them, which is said.
 *
 * **What is not here is said**: how many descriptors the draft holds by the server's count, whether more follow this part,
 * and that others stand before it. The next part is another place (`Curation.tsx`), read when it is asked for.
 */
import { type ReactElement, useState } from "react";

import { Num, type ServerText } from "../api";
import { type HeldDescriptor, type HeldList, wordOf } from "../api/reads";
import { Lined } from "../layout/Block";
import { Behind } from "./Fate";
import { Paged } from "./Paged";
import { KINDS, WORDS as SHARED } from "./Proposals";

/** The fixed words. */
export const WORDS = {
  draft: "This is a draft, not a release: a reader reads it only by asking for the draft.",
  all: "This is all of the list.",
  begins: "This is the first part of the list; more follow.",
  middle: "This is a part of the list: others stand before it, and more follow.",
  ends: "This is the last part of the list; others stand before it.",
  next: "Next part of the list",
  none: "None.",
  open: "Read",
  show: "Show the columns of",
  hide: "Hide the columns of",
  carried: "Columns of the last table of the part before this one:",
} as const;

/** A descriptor of the list and, of a table, the columns that follow it; `null`, the table stands in the part before. */
interface Group {
  readonly head: HeldDescriptor | null;
  readonly columns: HeldDescriptor[];
}

/** The list by its own order: each column with the table before it. */
function groupsOf(listed: readonly HeldDescriptor[]): readonly Group[] {
  const groups: Group[] = [];
  let table: Group | null = null;
  for (const one of listed) {
    const kind = wordOf(one.kind, "DraftDescriptor.kind");
    if (kind !== "column") {
      const group: Group = { head: one, columns: [] };
      groups.push(group);
      table = kind === "table" ? group : table;
      continue;
    }
    if (table === null) {
      table = { head: null, columns: [] };
      groups.push(table);
    }
    table.columns.push(one);
  }
  return groups;
}

/** One descriptor: its kind, its id, its label and the button that reads it. */
function One({ value, onOpen }: { readonly value: HeldDescriptor; readonly onOpen: (listed: HeldDescriptor) => void }): ReactElement {
  const kind = wordOf(value.kind, "DraftDescriptor.kind");
  return (
    <p>
      {kind === null ? (
        <>
          {SHARED.unknownKind} <Lined value={value.kind} />
        </>
      ) : (
        KINDS[kind]
      )}{" "}
      <span className="held-id">
        <Lined value={value.descriptor} whole />
      </span>
      : <Lined value={value.label} />{" "}
      <button
        type="button"
        onClick={() => {
          onOpen(value);
        }}
      >
        {WORDS.open} <Lined value={value.descriptor} whole />
      </button>
    </p>
  );
}

/** The columns of a table, which the button for more of them names, where it stands in this part. */
function Columns({ table, columns, onOpen }: { readonly table: ServerText | null; readonly columns: readonly HeldDescriptor[]; readonly onOpen: (listed: HeldDescriptor) => void }): ReactElement {
  return (
    <div className="columns">
      <Paged
        members={columns}
        step={100}
        what={
          table === null ? (
            <>columns</>
          ) : (
            <>
              columns of <Lined value={table} whole />
            </>
          )
        }
        each={(value) => <One value={value} onOpen={onOpen} />}
      />
    </div>
  );
}

/** A descriptor, and a table's columns where they are asked for. */
function Grouped({ group: { head, columns }, onOpen }: { readonly group: Group; readonly onOpen: (listed: HeldDescriptor) => void }): ReactElement {
  const [shown, setShown] = useState(false);
  if (head === null) {
    return (
      <div className="entry held">
        <p>{WORDS.carried}</p>
        <Columns table={null} columns={columns} onOpen={onOpen} />
      </div>
    );
  }
  return (
    <div className="entry held">
      <One value={head} onOpen={onOpen} />
      {columns.length === 0 ? null : (
        <>
          <p>
            <button
              type="button"
              aria-expanded={shown}
              onClick={() => {
                setShown(!shown);
              }}
            >
              {shown ? WORDS.hide : WORDS.show} <Lined value={head.descriptor} whole />
            </button>
          </p>
          {shown ? <Columns table={head.descriptor} columns={columns} onOpen={onOpen} /> : null}
        </>
      )}
    </div>
  );
}

/** A part of the list: the `first`, or one after it. */
export function Descriptors({
  part,
  first,
  onOpen,
  onNext,
}: {
  readonly part: HeldList;
  readonly first: boolean;
  readonly onOpen: (listed: HeldDescriptor) => void;
  readonly onNext: () => void;
}): ReactElement {
  const more = part.next !== undefined;
  return (
    <>
      <p className="title">
        Dataset <Lined value={part.dataset} whole />, session <Num value={part.session} />
      </p>
      <p className="meta">
        Draft <Lined value={part.draft} whole />
      </p>
      <Behind answer={part} what="descriptors" />
      <p>{WORDS.draft}</p>
      <p>
        Descriptors in the draft: <Num value={part.total} />. {more ? (first ? WORDS.begins : WORDS.middle) : first ? WORDS.all : WORDS.ends}
      </p>
      {part.descriptors.length === 0 ? <p className="state">{WORDS.none}</p> : <Paged members={groupsOf(part.descriptors)} step={100} what={<>descriptors</>} each={(group) => <Grouped group={group} onOpen={onOpen} />} />}
      {more ? (
        <p>
          <button type="button" onClick={onNext}>
            {WORDS.next}
          </button>
        </p>
      ) : null}
    </>
  );
}
