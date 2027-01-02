/**
 * The operator screens (D462; D427's R81, R82, R86, R97): where the person is, the one read or
 * two of each place, and what a read's outcome shows. The shell mounts it while the operator's client is
 * unlocked and unmounts it on a lock, with everything it read.
 *
 * **What it may do.** It reads through the operator's seam (`src/api/reads.ts`), which gives reads alone and
 * gives them boxed: this module is handed nothing that writes and no raw part of an answer. It holds no token
 * and no handle. What a write shows, sends and comes to stands in modules of its own (`Reject.tsx`, `Open.tsx`,
 * `Session.tsx`, `Accept.tsx`, `Edits.tsx`, `Typed.tsx`, `Import.tsx`, `Sure.tsx`, `Fate.tsx`; D464, D465, D467, D474); `Fates` stands above the places, so
 * that what became of a write is told wherever the person has gone since.
 *
 * **Where the person is** is this component's state, never an address (D412): the list, a dataset, its queue,
 * its queue as of a release, what its open session's draft changes, a part of the list of what that draft holds,
 * one descriptor of it (D480), a form for a text that is typed for it (D483), or what accepting a proposal into it, an edit of one field, or the withdrawal of a release would change (D467, D481, D490; the release's, the session's, the
 * proposal's, the descriptor's or the field's own node, which the seam takes and nothing else). A descriptor's place is come to
 * from the list, a queue or the draft's changes, and leads back there, read anew. Its
 * heading names it before any answer comes, by the nodes the place was opened with: the dataset's id and the
 * release's, the session's or the proposal's number or the descriptor's id, as the server gave them. One counter keys every read, so
 * that each open, switch and re-read is a mount of its own that starts from nothing: an earlier answer never
 * stands in for one that has not come (React may keep the read before it until the next press; a lock drops all
 * of them, `operator-gc.test.ts`). Nothing reads again by itself. A queue's place reads the dataset's state as
 * well, for its open session, which says whether a proposal can be accepted from it (D467); each of the two
 * shows its own outcome where it stands, and one press asks for both again, so that neither is older than the
 * last write while the other is not. The form of a typed text asks for its own read, and holds the text: every way from it, a
 * notice's too, first asks whether to drop one that is not known to be in the draft (`Leave`).
 *
 * **What a person who does not see the page is told.** One line stands at every place (`role="status"`,
 * the same node throughout) and says in fixed words what has become of the place's reads. The focus goes
 * to the new place's heading after a move, and to the heading of what is read again after "Read again",
 * whose button goes away (`Focus.tsx`).
 *
 * **A read that can only fail again is not offered again** (D480): one table (`FINAL`) says of each place's read which
 * refusals the same request gets for good, since what it was asked of is gone (a draft that moved on, a session that ended,
 * a release that was withdrawn, a proposal that was decided, a descriptor that the draft has no more), or since a draft does
 * not change and the server cannot answer this of it (a 422). Beside one of them, beside an answer of another session than
 * the one asked for, and where the client refuses the node or the session a place was opened with, the page offers to read
 * the dataset again in place of "Read again"; but under a form, whose draft is still there, neither, since what was given is
 * to be changed. A refusal that can pass keeps "Read again".
 *
 * **What a read shows** (`Result`) is one `switch` over the seam's outcomes and the queue of calls' own
 * (`../catalogue/load.ts`), so that a new kind, reason or cause does not compile until it has words.
 */
import "./operator.css";

import { Fragment, type ReactElement, useState, useSyncExternalStore } from "react";

import { type DatasetId, type Kind, kindOf, Num, type ServerText } from "../api";
import { type HeldList, type NamedDescriptor, type OpenProposal, type OpenSession, type ReadAnswer, readChanges, readDataset, readDatasets, readDescriptor, readDescriptors, readEdit, type ReadOutcome, readPreview, readQueue, readQueueAt, readWhole, readWithdrawal, type ReleaseLabel, type ShownDescriptor } from "../api/reads";
import { type Loaded, loader, type Store } from "../catalogue/load";
import { Lined } from "../layout/Block";
import { keyOf } from "../layout/key";
import { Refusals } from "../layout/Refusal";
import { Accept, Refused } from "./Accept";
import { Changes, type Listing } from "./Changes";
import { Dataset, Datasets, Session, type State } from "./Datasets";
import { Descriptor, type Editing, GONE } from "./Descriptor";
import { Descriptors, openOf } from "./Descriptors";
import { Edit, Edited, EditRefused } from "./Edits";
import { Fates, useBehind, useUnlisted } from "./Fate";
import { Heading } from "./Focus";
import { KeyForm, KeyOf } from "./Keys";
import { Queue, type Queued } from "./Queue";
import { Leave, type Reading, TypedForm, TypedOf, type Typing } from "./Typed";
import { Refused as NotWithdrawn, Withdraw } from "./Withdraw";

/** The client's reasons for a read whose fate is unknown. */
type Unknown = Extract<ReadOutcome<unknown>, { readonly kind: "unknown" }>["reason"];

/** What the client refuses before sending. */
type Unsent = Extract<ReadOutcome<unknown>, { readonly kind: "unsent" }>["what"];

/** The words of each reason a read's fate is unknown: fixed. */
export const UNKNOWN_WORDS = {
  network: "Nothing is known of this read: no answer came from the server.",
  aborted: "Nothing is known of this read: it was ended before its answer came.",
  interrupted: "Nothing is known of this read: its answer was cut off.",
  tooLarge: "The answer is larger than this page reads, and reading again will not help. Use the aibi command line, which reads it whole.",
  notJson: "Nothing is known of this read: what came back is not JSON.",
  notUtf8: "Nothing is known of this read: what came back is not UTF-8 text.",
  undecodable: "Nothing is known of this read: what came back is JSON this page cannot decode.",
  failed: "Nothing is known of this read: this page failed at reading what came back.",
  stale: "Nothing is known of this read: its answer came after the token was forgotten or locked.",
  repeated: "Nothing is known of this read: the server says that it was sent before, and does not answer it again.",
  session: "The session has changed: the server answered of another curation session on the dataset than the one this was asked of. Nothing of the answer is shown.",
} as const satisfies Readonly<Record<Unknown, string>>;

/** The words of each thing the client refuses before sending: fixed. */
export const UNSENT_WORDS = {
  token: "Not sent: the curator token is not in its form.",
  name: "Not sent: the operator's name is not one the server accepts.",
  dataset: "Not sent: the dataset's id is not in its form.",
  edits: "Not sent: the edits are not ones this page sends.",
  session: "Not sent: this page holds no curation session on the dataset, or holds it at another draft than the one shown. Open the dataset again.",
  busy: "Not sent: this page waits for its answer to another such question, and asks one at a time. Read again once that one has ended.",
  node: "Not sent: the release, the session, the proposal, the descriptor or its field was not taken from an answer that this page read. Open the dataset again and choose it there.",
  origin: "Not sent: the release, the session, the proposal, the descriptor or its field was taken from another answer than the one it is chosen in. Open the dataset again and choose it there.",
  stale: "Not sent: the release, the session, the proposal, the descriptor or its field was read before the last lock. Open the dataset again and choose it there.",
  member: "Not sent: the release or the proposal has no number, the session no draft, the descriptor no id, or its field no pointer that the page can ask for.",
  id: "Not sent: the release's or the proposal's number is not one the page can ask for.",
} as const satisfies Readonly<Record<Unsent, string>>;

/** What the client refuses for the node that a place was opened with, or for the session that it was opened in and no longer
 * holds, which no second press mends. */
const NODES: readonly Unsent[] = ["node", "origin", "stale", "member", "id", "session"];

/** The other fixed words of a read, and of the places. */
export const WORDS = {
  pending: "Reading…",
  deadline:
    "No answer came within 45 seconds. Nothing is known of this read. Reading again asks again once an earlier read ends; if no answer comes, forgetting the token and unlocking again ends the waiting reads.",
  failed: "This page failed to make the read. Nothing is known of it.",
  unreadable: "The server answered, but this page cannot read the answer, so nothing of it is shown.",
  again: "Read again",
  final: "The same read would only be refused again. Read the dataset again, and go on from there.",
  same: "The same read would only be refused again, as long as the draft is as it is: the refusal says why.",
  toState: "Read the dataset again",
  datasets: "Datasets",
  dataset: "Dataset",
  queue: "Curation queue of",
  asOf: ", as of release @",
  session: "The dataset's session",
  changes: "What the draft changes in session",
  changesOf: "of",
  holds: "What the draft holds in session",
  descriptor: "Descriptor",
  inDraft: "in the draft of",
  toHolds: "Back to what the draft holds",
  toChanges: "Back to what the draft changes",
  toDescriptor: "Back to the descriptor",
  toNamed: "Back to the descriptor that it names",
  first: "First part of the list",
  back: "All datasets",
  accept: "Accept proposal",
  acceptOf: "of",
  toQueue: "Back to the queue",
  withdraw: "Withdraw release @",
  withdrawOf: "of",
  toDataset: "This dataset",
  nothing: "nothing is read before you ask for it.",
  beside: "Read separately from this queue; it may have changed in between:",
} as const;

/** What the standing line calls each place's own read: fixed. */
const TITLES = { list: WORDS.datasets, dataset: WORDS.dataset, queue: "Curation queue", draft: "What the draft changes", holds: "What the draft holds", descriptor: "The descriptor", accept: "What accepting the proposal would change", edit: "What the edit would change", withdraw: "What the withdrawal would change", typed: "The form" } as const;

/** What the standing line says of a read, by what the read holds: fixed. */
export const TOLD = {
  pending: "being read.",
  ok: "read, and shown below.",
  refused: "the server refused the read.",
  unreadable: "the answer cannot be read.",
  unknown: "no answer to show.",
  unsent: "the read was not sent.",
  deadline: "no answer came in time.",
  failed: "the read could not be made.",
  locked: "the token is no longer held.",
} as const satisfies Readonly<Record<Held<unknown>["kind"], string>>;

/** What a place's read holds: the queue of calls' own states, and the seam's outcomes. */
export type Held<T> = Exclude<Loaded<never>, { readonly kind: "done" }> | ReadOutcome<T>;

/** What a read was asked of, where that can be gone: the refusals that say so, whether a 422 is for good too, and the way to
 * the dataset's state. */
interface Of extends Final {
  readonly onDataset: () => void;
  /** Whether it was asked from a form, which still has what was given. */
  readonly form: boolean;
}

/** What one read shows, whatever became of it; `onAgain` asks for it again, `null` where the read beside it does,
 * `beside` is what the page says beside a refusal's own words, and `of` what the read was asked of, `null` for a dataset
 * or the list of them. */
export function Result<T>({
  held,
  show,
  onAgain,
  beside = null,
  of = null,
}: {
  readonly held: Held<T>;
  readonly show: (value: T) => ReactElement;
  readonly onAgain: (() => void) | null;
  readonly beside?: ((status: number, mends: boolean) => ReactElement | null) | null;
  readonly of?: Of | null;
}): ReactElement | null {
  const again =
    onAgain === null ? null : (
      <p>
        <button type="button" onClick={onAgain}>
          {WORDS.again}
        </button>
      </p>
    );
  const toState =
    of === null ? null : (
      <p>
        <button type="button" onClick={of.onDataset}>
          {WORDS.toState}
        </button>
      </p>
    );
  switch (held.kind) {
    case "pending":
      return <p className="state">{WORDS.pending}</p>;
    case "ok":
      return (
        <>
          {show(held.value)}
          {again}
        </>
      );
    case "refused": {
      const gone = of !== null && held.refusals.some(({ code }) => of.gone.includes(kindOf(code, "RefusalCode")));
      const passing = held.refusals.some(({ code }) => PASSING.includes(kindOf(code, "RefusalCode")));
      const final = gone || (of !== null && of.fixed && held.status === 422 && !passing);
      return (
        <>
          <Refusals refused={held} />
          {beside?.(held.status, final && !gone)}
          {final ? <p className="state">{gone ? WORDS.final : WORDS.same}</p> : null}
          {!final ? again : of.form && !gone ? null : toState}
        </>
      );
    }
    case "unreadable":
      return (
        <>
          <p className="state">{WORDS.unreadable}</p>
          {again}
        </>
      );
    case "unknown":
      return (
        <>
          <p className="state">{UNKNOWN_WORDS[held.reason]}</p>
          {held.reason === "tooLarge" ? null : held.reason === "session" ? (toState ?? again) : again}
        </>
      );
    case "unsent":
      return (
        <>
          <p className="state">{UNSENT_WORDS[held.what]}</p>
          {NODES.includes(held.what) ? (toState ?? again) : again}
        </>
      );
    case "deadline":
      return (
        <>
          <p className="state">{WORDS.deadline}</p>
          {again}
        </>
      );
    case "failed":
      return (
        <>
          <p className="state">{WORDS.failed}</p>
          {again}
        </>
      );
    case "locked":
      return null;
  }
}

/** What a read's store holds, as `Result` reads it. */
function useHeld<T>(store: Store<ReadOutcome<T>>): Held<T> {
  const loaded = useSyncExternalStore(store.subscribe, store.snapshot);
  return loaded.kind === "done" ? loaded.value : loaded;
}

/** One read, and what became of it. */
function Read<T>({
  store,
  show,
  onAgain,
  beside = null,
  of = null,
}: {
  readonly store: Store<ReadOutcome<T>>;
  readonly show: (value: T) => ReactElement;
  readonly onAgain: (() => void) | null;
  readonly beside?: ((status: number, mends: boolean) => ReactElement | null) | null;
  readonly of?: Of | null;
}): ReactElement {
  return <Result held={useHeld(store)} show={show} onAgain={onAgain} beside={beside} of={of} />;
}

/** A queue, with the dataset's state read beside it: what is known of it decides whether a proposal can be
 * accepted. */
function QueueOf({ answer, asOf, store, onAccept, onDescriptor }: { readonly answer: Queued; readonly asOf: boolean; readonly store: Store<ReadOutcome<State>>; readonly onAccept: (proposal: OpenProposal) => void; readonly onDescriptor: (session: OpenSession, named: NamedDescriptor) => void }): ReactElement {
  const held = useHeld(store);
  return <Queue answer={answer} asOf={asOf} beside={held.kind === "ok" ? held.value : held.kind === "pending" ? "pending" : null} onAccept={onAccept} onDescriptor={onDescriptor} />;
}

/** The list of datasets, which says whether an import has ended since it was asked for: so it is mounted as it is. */
function List({ store, onOpen, onAgain }: { readonly store: Store<ReadOutcome<ReadAnswer<"datasets">>>; readonly onOpen: (dataset: DatasetId, name: ServerText) => void; readonly onAgain: () => void }): ReactElement {
  const unlisted = useUnlisted();
  return <Read store={store} show={(answer) => <Datasets answer={answer} unlisted={unlisted} onOpen={onOpen} />} onAgain={onAgain} />;
}

/** The way back from an edit to its descriptor; not from a removal that was sent, after which it may be gone (D487). */
function ToDescriptor({ removing, shown, onBack }: { readonly removing: boolean; readonly shown: ShownDescriptor; readonly onBack: () => void }): ReactElement | null {
  const behind = useBehind(shown);
  return removing && behind ? null : (
    <button type="button" onClick={onBack}>
      {WORDS.toDescriptor}
    </button>
  );
}

/** What the standing line says of one read (keyed as the read is, so that no earlier answer is held here). */
function Told({ store }: { readonly store: Store<ReadOutcome<unknown>> }): ReactElement {
  return <>{TOLD[useHeld(store).kind]}</>;
}

/** The way back from a descriptor: to the place it was come to from, with its reads made anew. */
interface Back {
  readonly words: typeof WORDS.toHolds | typeof WORDS.toChanges | typeof WORDS.toQueue | typeof WORDS.toNamed;
  readonly place: () => Place;
}

/** A part of the list of what a draft holds: the one `before` it, `null` for the first; the table that one ended inside,
 * where it is known; and the id of the descriptor of it that the person went on to, `null` for none. */
interface Part {
  readonly before: HeldList | null;
  readonly carried: ServerText | null;
  readonly stood: ServerText | null;
}

const FIRST: Part = { before: null, carried: null, stood: null };

/** Where the person is, with its reads, each through the tab's one queue of calls: a read is sent as it is
 * first shown. `name` is the node the dataset's id was read in. */
type Place =
  | { readonly at: "list"; readonly main: Store<ReadOutcome<ReadAnswer<"datasets">>> }
  | { readonly at: "dataset"; readonly dataset: DatasetId; readonly name: ServerText; readonly main: Store<ReadOutcome<State>> }
  | {
      readonly at: "queue";
      readonly dataset: DatasetId;
      readonly name: ServerText;
      readonly release: ReleaseLabel | null;
      readonly main: Store<ReadOutcome<Queued>>;
      readonly beside: Store<ReadOutcome<State>>;
    }
  | { readonly at: "draft"; readonly dataset: DatasetId; readonly name: ServerText; readonly session: OpenSession; readonly main: Store<ReadOutcome<Listing>> }
  | { readonly at: "holds"; readonly dataset: DatasetId; readonly name: ServerText; readonly session: OpenSession; readonly part: Part; readonly main: Store<ReadOutcome<HeldList>> }
  | {
      readonly at: "descriptor";
      readonly dataset: DatasetId;
      readonly name: ServerText;
      readonly session: OpenSession;
      readonly listed: NamedDescriptor;
      readonly back: Back;
      readonly main: Store<ReadOutcome<ShownDescriptor>>;
    }
  | {
      readonly at: "edit";
      readonly dataset: DatasetId;
      readonly name: ServerText;
      readonly session: OpenSession;
      readonly editing: Editing;
      readonly shown: ShownDescriptor;
      /** The descriptor's place. */
      readonly back: () => Place;
      readonly main: Store<ReadOutcome<ReadAnswer<"edits_preview">>>;
    }
  | { readonly at: "typed"; readonly dataset: DatasetId; readonly name: ServerText; readonly typing: Typing | "key"; readonly shown: ShownDescriptor; readonly back: () => Place }
  | { readonly at: "accept"; readonly dataset: DatasetId; readonly name: ServerText; readonly proposal: OpenProposal; readonly main: Store<ReadOutcome<ReadAnswer<"accept_preview">>> }
  | { readonly at: "withdraw"; readonly dataset: DatasetId; readonly name: ServerText; readonly release: ReleaseLabel; readonly main: Store<ReadOutcome<ReadAnswer<"withdraw_preview">>> };

const toList = (): Place => ({ at: "list", main: loader(readDatasets) });
const toDataset = (dataset: DatasetId, name: ServerText): Place => ({ at: "dataset", dataset, name, main: loader(() => readDataset(dataset)) });
const toQueue = (dataset: DatasetId, name: ServerText, release: ReleaseLabel | null): Extract<Place, { readonly at: "queue" }> => ({
  at: "queue",
  dataset,
  name,
  release,
  main: loader(() => (release === null ? readQueue(dataset) : readQueueAt(release))),
  beside: loader(() => readDataset(dataset)),
});

const toDraft = (dataset: DatasetId, name: ServerText, session: OpenSession): Place => ({ at: "draft", dataset, name, session, main: loader(() => readChanges(session)) });
const toHolds = (dataset: DatasetId, name: ServerText, session: OpenSession, part: Part): Place => ({ at: "holds", dataset, name, session, part, main: loader(() => readDescriptors(session, part.before)) });
const toDescriptor = (dataset: DatasetId, name: ServerText, session: OpenSession, listed: NamedDescriptor, back: Back): Place => ({
  at: "descriptor",
  dataset,
  name,
  session,
  listed,
  back,
  main: loader(() => readDescriptor(session, listed)),
});
const toEdit = (dataset: DatasetId, name: ServerText, session: OpenSession, editing: Editing, shown: ShownDescriptor, back: () => Place): Place => ({
  at: "edit",
  dataset,
  name,
  session,
  editing,
  shown,
  back,
  main: loader(() => (editing[1] === null ? readWhole(editing[0], shown) : readEdit(editing[0], shown, editing[1], null))),
});
const toTyped = (dataset: DatasetId, name: ServerText, typing: Typing | "key", shown: ShownDescriptor, back: () => Place): Place => ({ at: "typed", dataset, name, typing, shown, back });
const toAccept = (dataset: DatasetId, name: ServerText, proposal: OpenProposal): Place => ({ at: "accept", dataset, name, proposal, main: loader(() => readPreview(proposal)) });
const toWithdraw = (dataset: DatasetId, name: ServerText, release: ReleaseLabel): Place => ({ at: "withdraw", dataset, name, release, main: loader(() => readWithdrawal(release)) });

/** The refusals that the same request gets for good: those that say that what it was asked of is gone, and whether it was asked
 * of a thing that does not change (`fixed`: a draft, by its digest), so that what the server cannot answer of it once
 * (422: an answer over the bound, a change that the draft does not admit) it never can. But for a pack that failed
 * (`PACK_FAILED`, a 422 too): what a pack's validator raised over can be there the next time. No other refusal is for
 * good: a place that was taken (503), a limit on requests (429) or a redaction under way (`DATASET_BUSY`) passes. */
interface Final {
  readonly gone: readonly Kind<"RefusalCode">[];
  readonly fixed: boolean;
}

/** The 422s that can pass by themselves, by code. */
const PASSING: readonly Kind<"RefusalCode">[] = ["PACK_FAILED"];

/** Those of each place's read. */
export const FINAL = {
  list: { gone: [], fixed: false },
  dataset: { gone: [], fixed: false },
  queue: { gone: ["RELEASE_WITHDRAWN"], fixed: false },
  draft: { gone: ["CONFLICT", "NO_SESSION"], fixed: true },
  holds: { gone: ["CONFLICT", "NO_SESSION"], fixed: true },
  descriptor: { gone: ["CONFLICT", "NO_SESSION", "NOT_FOUND"], fixed: true },
  edit: { gone: ["CONFLICT", "NO_SESSION"], fixed: true },
  typed: { gone: ["CONFLICT", "NO_SESSION"], fixed: true },
  accept: { gone: ["CONFLICT", "NO_SESSION", "UNKNOWN_PROPOSAL"], fixed: true },
  withdraw: { gone: ["UNKNOWN_RELEASE", "RELEASE_WITHDRAWN"], fixed: false },
} as const satisfies Readonly<Record<Place["at"], Final>>;

/** The place, its reads made anew. */
function anew(place: Place): Place {
  switch (place.at) {
    case "list":
      return toList();
    case "dataset":
      return toDataset(place.dataset, place.name);
    case "queue":
      return toQueue(place.dataset, place.name, place.release);
    case "draft":
      return toDraft(place.dataset, place.name, place.session);
    case "holds":
      return toHolds(place.dataset, place.name, place.session, place.part);
    case "descriptor":
      return toDescriptor(place.dataset, place.name, place.session, place.listed, place.back);
    case "edit":
      return toEdit(place.dataset, place.name, place.session, place.editing, place.shown, place.back);
    case "typed":
      return place;
    case "accept":
      return toAccept(place.dataset, place.name, place.proposal);
    case "withdraw":
      return toWithdraw(place.dataset, place.name, place.release);
  }
}

/** The place, the keys of its reads (`main`'s and `beside`'s, the last one given out), and whether its heading
 * takes the focus as it is mounted: not at first, since nobody pressed anything here. */
interface Standing {
  readonly place: Place;
  readonly main: number;
  readonly beside: number;
  readonly taken: boolean;
}

/** The screens. */
export function Curation(): ReactElement {
  const [{ place, main, beside, taken }, setReading] = useState((): Standing => ({ place: toList(), main: 0, beside: 1, taken: false }));
  // Whether the form of the place holds a typed text that is not known to be in a draft, and where the person was going when
  // they were asked about it (D483), and by which press, so that each press puts the question anew; how often they stayed,
  // by which the heading takes the focus again.
  const [unsent, setUnsent] = useState(false);
  const [leaving, setLeaving] = useState<{ readonly to: Place; readonly by: number } | null>(null);
  const [stays, setStays] = useState(0);
  const move = (to: Place): void => {
    setUnsent(false);
    setLeaving(null);
    setReading(({ beside: last }) => ({ place: to, main: last + 1, beside: last + 2, taken: true }));
  };
  // Once there is nothing to lose nobody is asked, and the question does not come back with the next text.
  const typed = (now: boolean): void => {
    setUnsent(now);
    if (!now) {
      setLeaving(null);
    }
  };
  // The form's own write was made while the question stood: nothing is left to lose, so the person goes where they were going.
  if (leaving !== null && !unsent) {
    move(leaving.to);
  }
  const go = (to: Place): void => {
    if (unsent) {
      setLeaving((before) => ({ to, by: (before?.by ?? 0) + 1 }));
    } else {
      move(to);
    }
  };
  const again = (): void => {
    go(anew(place));
  };
  const of: Of | null =
    place.at === "list" || place.at === "dataset"
      ? null
      : {
          // A queue that names no release is of the latest one there is then.
          ...(place.at === "queue" && place.release === null ? FINAL.dataset : FINAL[place.at]),
          onDataset: () => {
            go(toDataset(place.dataset, place.name));
          },
          form: place.at === "typed",
        };
  // What a form's edit would change, under the form that asked (`Would`).
  const reading: Reading = (store, show, onAgain) => (
    <>
      <p className="told" role="status">
        {TITLES.edit}: <Told store={store} />
      </p>
      <Read store={store} show={show} onAgain={onAgain} beside={(status, mends) => <EditRefused busy={status === 503} form={mends} />} of={of} />
    </>
  );
  const all = (
    <button
      type="button"
      onClick={() => {
        go(toList());
      }}
    >
      {WORDS.back}
    </button>
  );
  return (
    <>
      <Fates
        onAgain={(what, dataset, name) => {
          go(what === "queue" ? toQueue(dataset, name, null) : toDataset(dataset, name));
        }}
      />
      {leaving === null ? null : (
        <Leave
          key={keyOf(leaving.by)}
          onLeave={() => {
            move(leaving.to);
          }}
          onStay={() => {
            setLeaving(null);
            setStays((before) => before + 1);
          }}
        />
      )}
      <p className="told" role="status">
        {TITLES[place.at]}: {place.at === "typed" ? WORDS.nothing : <Told key={keyOf(main)} store={place.main} />}
        {place.at === "queue" ? (
          <>
            {" "}
            {WORDS.session}: <Told key={keyOf(beside)} store={place.beside} />
          </>
        ) : null}
      </p>
      {place.at === "list" ? (
        <section className="curation" aria-label="datasets">
          <div className="head">
            <Heading key={keyOf(main)} level={2} taken={taken}>
              {WORDS.datasets}
            </Heading>
          </div>
          <List
            key={keyOf(main)}
            store={place.main}
            onOpen={(dataset, name) => {
              go(toDataset(dataset, name));
            }}
            onAgain={again}
          />
        </section>
      ) : place.at === "dataset" ? (
        <section className="curation" aria-label="dataset">
          <div className="head">
            <p>{all}</p>
            <Heading key={keyOf(main)} level={2} taken={taken}>
              {WORDS.dataset} <Lined value={place.name} whole />
            </Heading>
          </div>
          <Read
            key={keyOf(main)}
            store={place.main}
            show={(state) => (
              <Dataset
                state={state}
                onQueue={() => {
                  go(toQueue(place.dataset, place.name, null));
                }}
                onQueueAt={(release) => {
                  go(toQueue(place.dataset, place.name, release));
                }}
                onWithdraw={(release) => {
                  go(toWithdraw(place.dataset, place.name, release));
                }}
                onChanges={(session) => {
                  go(toDraft(place.dataset, place.name, session));
                }}
                onHolds={(session) => {
                  go(toHolds(place.dataset, place.name, session, FIRST));
                }}
              />
            )}
            onAgain={again}
          />
        </section>
      ) : place.at === "withdraw" ? (
        <section className="curation" aria-label="what a withdrawal would change">
          <div className="head">
            <p>
              {all}{" "}
              <button
                type="button"
                onClick={() => {
                  go(toDataset(place.dataset, place.name));
                }}
              >
                {WORDS.toDataset}
              </button>
            </p>
            <Heading key={keyOf(main)} level={2} taken={taken}>
              {WORDS.withdraw}
              <Num value={place.release.label} /> {WORDS.withdrawOf} <Lined value={place.name} whole />
            </Heading>
          </div>
          <Read
            key={keyOf(main)}
            store={place.main}
            show={(preview) => (
              <Withdraw
                preview={preview}
                onCancel={() => {
                  go(toDataset(place.dataset, place.name));
                }}
              />
            )}
            onAgain={again}
            beside={(status) => <NotWithdrawn why={status === 503 ? "busy" : status === 422 ? "too-large" : status === 500 ? "failed" : "refused"} dataset={place.name} manifest={place.release.manifest} />}
            of={of}
          />
        </section>
      ) : place.at === "draft" ? (
        <section className="curation" aria-label="what the draft changes">
          <div className="head">
            <p>
              {all}{" "}
              <button
                type="button"
                onClick={() => {
                  go(toDataset(place.dataset, place.name));
                }}
              >
                {WORDS.toDataset}
              </button>
            </p>
            <Heading key={keyOf(main)} level={2} taken={taken}>
              {WORDS.changes} <Num value={place.session.session} /> {WORDS.changesOf} <Lined value={place.name} whole />
            </Heading>
          </div>
          <Read
            key={keyOf(main)}
            store={place.main}
            show={(listing) => (
              <Changes
                listing={listing}
                onDescriptor={(named) => {
                  go(toDescriptor(place.dataset, place.name, place.session, named, { words: WORDS.toChanges, place: () => toDraft(place.dataset, place.name, place.session) }));
                }}
              />
            )}
            onAgain={again}
            of={of}
          />
        </section>
      ) : place.at === "holds" ? (
        <section className="curation" aria-label="what the draft holds">
          <div className="head">
            <p>
              {all}{" "}
              <button
                type="button"
                onClick={() => {
                  go(toDataset(place.dataset, place.name));
                }}
              >
                {WORDS.toDataset}
              </button>
              {place.part.before === null ? null : (
                <>
                  {" "}
                  <button
                    type="button"
                    onClick={() => {
                      go(toHolds(place.dataset, place.name, place.session, FIRST));
                    }}
                  >
                    {WORDS.first}
                  </button>
                </>
              )}
            </p>
            <Heading key={keyOf(main)} level={2} taken={taken}>
              {WORDS.holds} <Num value={place.session.session} /> {WORDS.changesOf} <Lined value={place.name} whole />
            </Heading>
          </div>
          <Read
            key={keyOf(main)}
            store={place.main}
            show={(part) => (
              <Descriptors
                part={part}
                first={place.part.before === null}
                carried={place.part.carried}
                stood={place.part.stood}
                onOpen={(listed) => {
                  go(toDescriptor(place.dataset, place.name, place.session, listed, { words: WORDS.toHolds, place: () => toHolds(place.dataset, place.name, place.session, { ...place.part, stood: listed.descriptor }) }));
                }}
                onNext={() => {
                  go(toHolds(place.dataset, place.name, place.session, { before: part, carried: openOf(part, place.part.carried), stood: null }));
                }}
              />
            )}
            onAgain={again}
            of={of}
          />
        </section>
      ) : place.at === "descriptor" ? (
        <section className="curation" aria-label="a descriptor of the draft">
          <div className="head">
            <p>
              {all}{" "}
              <button
                type="button"
                onClick={() => {
                  go(toDataset(place.dataset, place.name));
                }}
              >
                {WORDS.toDataset}
              </button>{" "}
              <button
                type="button"
                onClick={() => {
                  go(place.back.place());
                }}
              >
                {place.back.words}
              </button>
            </p>
            <Heading key={keyOf(main)} level={2} taken={taken}>
              {WORDS.descriptor} <Lined value={place.listed.descriptor} whole /> {WORDS.inDraft} <Lined value={place.name} whole />
            </Heading>
          </div>
          <Read
            key={keyOf(main)}
            store={place.main}
            show={(shown) => (
              <Descriptor
                shown={shown}
                onEdit={(...editing) => {
                  go(toEdit(place.dataset, place.name, place.session, editing, shown, () => anew(place)));
                }}
                onType={(typing) => {
                  go(toTyped(place.dataset, place.name, typing, shown, () => anew(place)));
                }}
                onKey={() => {
                  go(toTyped(place.dataset, place.name, "key", shown, () => anew(place)));
                }}
                onOpen={(named) => {
                  go(toDescriptor(place.dataset, place.name, place.session, named, { words: WORDS.toNamed, place: () => anew(place) }));
                }}
              />
            )}
            onAgain={again}
            beside={(status) => (status === 404 ? <p className="state">{GONE}</p> : null)}
            of={of}
          />
        </section>
      ) : place.at === "edit" ? (
        <section className="curation" aria-label="what an edit of the draft would change">
          <div className="head">
            <p>
              {all}{" "}
              <button
                type="button"
                onClick={() => {
                  go(toDataset(place.dataset, place.name));
                }}
              >
                {WORDS.toDataset}
              </button>{" "}
              <ToDescriptor
                removing={place.editing[0] === "remove_descriptor"}
                shown={place.shown}
                onBack={() => {
                  go(place.back());
                }}
              />
            </p>
            <Heading key={keyOf(main)} level={2} taken={taken}>
              <Edited op={place.editing[0]} pointer={place.editing[1]?.pointer ?? null} descriptor={place.shown.descriptor} dataset={place.name} />
            </Heading>
          </div>
          <Read
            key={keyOf(main)}
            store={place.main}
            show={(preview) => (
              <Edit
                preview={preview}
                onCancel={() => {
                  go(place.back());
                }}
                onChanges={
                  place.editing[0] === "remove_descriptor"
                    ? () => {
                        go(toDraft(place.dataset, place.name, place.session));
                      }
                    : undefined
                }
              />
            )}
            onAgain={again}
            beside={(status) => <EditRefused busy={status === 503} />}
            of={of}
          />
        </section>
      ) : place.at === "typed" ? (
        <section className="curation" aria-label={place.typing === "key" ? "a key that you choose for the draft" : "a text that you type for the draft"}>
          <div className="head">
            <p>
              {all}{" "}
              <button
                type="button"
                onClick={() => {
                  go(toDataset(place.dataset, place.name));
                }}
              >
                {WORDS.toDataset}
              </button>{" "}
              <button
                type="button"
                onClick={() => {
                  go(place.back());
                }}
              >
                {WORDS.toDescriptor}
              </button>
            </p>
            <Fragment key={keyOf(stays)}>
              <Heading key={keyOf(main)} level={2} taken={taken}>
                {place.typing === "key" ? <KeyOf descriptor={place.shown.descriptor} dataset={place.name} /> : <TypedOf typing={place.typing} descriptor={place.shown.descriptor} dataset={place.name} />}
              </Heading>
            </Fragment>
          </div>
          {place.typing === "key" ? (
            <KeyForm key={keyOf(main)} shown={place.shown} read={reading} />
          ) : (
            <TypedForm
              key={keyOf(main)}
              shown={place.shown}
              typing={place.typing}
              read={reading}
              onUnsent={typed}
              onMade={() => {
                setUnsent(false);
              }}
            />
          )}
        </section>
      ) : place.at === "accept" ? (
        <section className="curation" aria-label="what accepting a proposal would change">
          <div className="head">
            <p>
              {all}{" "}
              <button
                type="button"
                onClick={() => {
                  go(toDataset(place.dataset, place.name));
                }}
              >
                {WORDS.toDataset}
              </button>{" "}
              <button
                type="button"
                onClick={() => {
                  go(toQueue(place.dataset, place.name, null));
                }}
              >
                {WORDS.toQueue}
              </button>
            </p>
            <Heading key={keyOf(main)} level={2} taken={taken}>
              {WORDS.accept} <Num value={place.proposal.id} /> {WORDS.acceptOf} <Lined value={place.name} whole />
            </Heading>
          </div>
          <Read
            key={keyOf(main)}
            store={place.main}
            show={(preview) => (
              <Accept
                preview={preview}
                onCancel={() => {
                  go(toQueue(place.dataset, place.name, null));
                }}
              />
            )}
            onAgain={again}
            beside={(status) => <Refused busy={status === 503} />}
            of={of}
          />
        </section>
      ) : (
        <section className="curation" aria-label="curation queue">
          <div className="head">
            <p>
              {all}{" "}
              <button
                type="button"
                onClick={() => {
                  go(toDataset(place.dataset, place.name));
                }}
              >
                {WORDS.toDataset}
              </button>
            </p>
            <Heading key={keyOf(main)} level={2} taken={taken}>
              {WORDS.queue} <Lined value={place.name} whole />
              {place.release === null ? null : (
                <>
                  {WORDS.asOf}
                  <Num value={place.release.label} />
                </>
              )}
            </Heading>
          </div>
          <div className="beside">
            <div className="head">
              <h3>{WORDS.session}</h3>
            </div>
            <p>{WORDS.beside}</p>
            <Read key={keyOf(beside)} store={place.beside} show={(state) => <Session state={state} />} onAgain={null} />
          </div>
          <Read
            key={keyOf(main)}
            store={place.main}
            show={(answer) => (
              <QueueOf
                answer={answer}
                asOf={place.release !== null}
                store={place.beside}
                onAccept={(proposal) => {
                  go(toAccept(place.dataset, place.name, proposal));
                }}
                onDescriptor={(session, named) => {
                  go(toDescriptor(place.dataset, place.name, session, named, { words: WORDS.toQueue, place: () => toQueue(place.dataset, place.name, place.release) }));
                }}
              />
            )}
            onAgain={again}
            of={of}
          />
        </section>
      )}
    </>
  );
}
