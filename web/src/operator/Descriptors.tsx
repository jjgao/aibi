/**
 * Which descriptors the draft of an open curation session holds (D480, D471; D427's R103a), a part of the list at a time as the
 * server gives it: the dataset, each table followed by its columns, then the relationships, the coverages and the
 * endpoints, each with its label, and a button that reads it whole (`Descriptor.tsx`). Every text is data.
 *
 * **A table's columns stand behind a button**, since a table can have a thousand of them. Which table they are of is the
 * list's own order (D471) and no reading of an id: a column belongs to the table before it. The first columns of a part
 * that begins inside a table's have none before them, which is said, with the table's id where the parts before this one
 * gave it (`carried`).
 *
 * **What is not here is said**: how many descriptors the draft holds by the server's count, whether more follow this part,
 * and that others stand before it; that it is all of the list only where the server counts as many as it sent (`listsAll`);
 * and of a table that a part ends with, that more of its columns may stand in the next one, whether this part has any of
 * them or none (`openOf`): the server may cut the list anywhere. The next part is another place (`Curation.tsx`), read when
 * it is asked for.
 *
 * **The way back** from a descriptor leads to where it stood: `stood` is its id, the table it is a column of is
 * unfolded, and as many steps are shown as it takes.
 */
import { type ReactElement, useState } from "react";

import { listsAll, Num, sameText, type ServerText } from "../api";
import { type HeldDescriptor, type HeldList, wordOf } from "../api/reads";
import { Lined } from "../layout/Block";
import { Behind } from "./Fate";
import { Paged } from "./Paged";
import { KINDS, WORDS as SHARED } from "./Proposals";

/** The fixed words. */
export const WORDS = {
  draft: "This is a draft, not a release: a reader reads it only by asking for the draft.",
  all: "This is all of the list.",
  differs: "The server gives no more parts, and yet it counts another number of descriptors than it sent: this may not be all of the list.",
  begins: "This is the first part of the list; more follow.",
  middle: "This is a part of the list: others stand before it, and more follow.",
  ends: "This is the last part of the list; others stand before it.",
  next: "Next part of the list",
  onward: "with any more columns of",
  none: "None.",
  open: "Read",
  show: "Show the columns of",
  hide: "Hide the columns of",
  carried: "Columns of a table that was begun in an earlier part of the list:",
  carriedOf: "More columns of the table",
  carriedFrom: "which was begun in an earlier part of the list:",
  goesOn: "More columns of this table may stand in the next part of the list.",
} as const;

/** A descriptor of the list and, of a table, the columns that follow it; `null`, the table stands in an earlier part. */
interface Group {
  readonly head: HeldDescriptor | null;
  readonly columns: HeldDescriptor[];
}

/** The list by its own order, each column with the table before it; and the group whose columns may go on after the
 * part's end: the last table's, unless a descriptor that is known to be of another kind stands after it. */
function groupsOf(listed: readonly HeldDescriptor[]): { readonly groups: readonly Group[]; readonly last: Group | null } {
  const groups: Group[] = [];
  let table: Group | null = null;
  let last: Group | null = null;
  for (const one of listed) {
    const kind = wordOf(one.kind, "DraftDescriptor.kind");
    if (kind !== "column") {
      const group: Group = { head: one, columns: [] };
      groups.push(group);
      table = kind === "table" ? group : table;
      last = kind === "table" ? group : kind === null ? last : null;
      continue;
    }
    if (table === null) {
      table = { head: null, columns: [] };
      groups.push(table);
    }
    table.columns.push(one);
    last = table;
  }
  return { groups, last };
}

/** The table whose columns the part after this one may begin with, by the id it was listed under: `carried`, where this
 * part began inside it and has not left it. `null` where there is none, or it is not known. */
export function openOf(part: HeldList, carried: ServerText | null): ServerText | null {
  const { last } = groupsOf(part.descriptors);
  return part.next === undefined || last === null ? null : last.head === null ? carried : last.head.descriptor;
}

/** Whether a descriptor is the one of an id. */
const isOf = (one: HeldDescriptor | null, id: ServerText | null): boolean => one !== null && id !== null && sameText(one.descriptor, id);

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

/** The columns of a table, which the button for more of them names, where it is known. */
function Columns({ table, columns, stood, onOpen }: { readonly table: ServerText | null; readonly columns: readonly HeldDescriptor[]; readonly stood: ServerText | null; readonly onOpen: (listed: HeldDescriptor) => void }): ReactElement {
  return (
    <div className="columns">
      <Paged
        members={columns}
        step={100}
        through={(one) => isOf(one, stood)}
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

/** A descriptor, and a table's columns where they are asked for, or where the one gone back to is among them; `goesOn`,
 * more of them may stand in the next part. */
function Grouped({
  group: { head, columns },
  carried,
  goesOn,
  stood,
  onOpen,
}: {
  readonly group: Group;
  readonly carried: ServerText | null;
  readonly goesOn: boolean;
  readonly stood: ServerText | null;
  readonly onOpen: (listed: HeldDescriptor) => void;
}): ReactElement {
  const [shown, setShown] = useState(() => columns.some((one) => isOf(one, stood)));
  const end = goesOn ? <p className="goes-on">{WORDS.goesOn}</p> : null;
  if (head === null) {
    return (
      <div className="entry held">
        <p>
          {carried === null ? (
            WORDS.carried
          ) : (
            <>
              {WORDS.carriedOf} <Lined value={carried} whole />, {WORDS.carriedFrom}
            </>
          )}
        </p>
        <Columns table={carried} columns={columns} stood={stood} onOpen={onOpen} />
        {end}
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
          {shown ? <Columns table={head.descriptor} columns={columns} stood={stood} onOpen={onOpen} /> : null}
        </>
      )}
      {end}
    </div>
  );
}

/** A part of the list: the `first`, or one after it; `carried` is the table that the parts before it ended inside, where
 * it is known, and `stood` the id of the descriptor that the person comes back from. */
export function Descriptors({
  part,
  first,
  carried,
  stood,
  onOpen,
  onNext,
}: {
  readonly part: HeldList;
  readonly first: boolean;
  readonly carried: ServerText | null;
  readonly stood: ServerText | null;
  readonly onOpen: (listed: HeldDescriptor) => void;
  readonly onNext: () => void;
}): ReactElement {
  const more = part.next !== undefined;
  const { groups, last } = groupsOf(part.descriptors);
  const onward = openOf(part, carried);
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
        Descriptors in the draft: <Num value={part.total} />. {more ? (first ? WORDS.begins : WORDS.middle) : first ? (listsAll(part) ? WORDS.all : WORDS.differs) : WORDS.ends}
      </p>
      {part.descriptors.length === 0 ? <p className="state">{WORDS.none}</p> : (
        <Paged
          members={groups}
          step={100}
          through={({ head, columns }) => [head, ...columns].some((one) => isOf(one, stood))}
          what={<>descriptors</>}
          each={(group) => <Grouped group={group} carried={carried} goesOn={more && group === last} stood={stood} onOpen={onOpen} />}
        />
      )}
      {more ? (
        <p>
          <button type="button" onClick={onNext}>
            {WORDS.next}
            {onward === null ? null : (
              <>
                , {WORDS.onward} <Lined value={onward} whole />
              </>
            )}
          </button>
        </p>
      ) : null}
    </>
  );
}
