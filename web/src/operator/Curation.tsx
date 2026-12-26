/**
 * The operator screens (D462; D427's R81, R82, R86, R97): where the person is, the one read or
 * two of each place, and what a read's outcome shows. The shell mounts it while the operator's client is
 * unlocked and unmounts it on a lock, with everything it read.
 *
 * **What it may do.** It reads through the operator's seam (`src/api/reads.ts`), which gives reads alone
 * and gives them boxed: this module is handed nothing that writes and no raw part of an answer. It holds no
 * token and no handle. What a write shows, sends and comes to stands in modules of its own
 * (`Reject.tsx`, `Session.tsx`, `Sure.tsx`, `Fate.tsx`; D464, D465); `Fates` stands above the places, so that
 * what became of a write is told wherever the person has gone since.
 *
 * **Where the person is** is this component's state, never an address (D412): the list, a dataset, its
 * queue, its queue as of a release, or what its open session's draft changes (the release's or the session's
 * own node, which the seam takes and nothing else).
 * Its heading names it before any answer comes, by the nodes the place was opened with: the dataset's id
 * and the release's or the session's number, as the server gave them. One counter keys every read, so that each open,
 * switch and re-read is a mount of its own that starts from nothing: an earlier answer never stands in
 * for one that has not come (React may keep the read before it until the next press; a lock drops all of
 * them, `operator-gc.test.ts`). Nothing reads again by itself. A queue's place reads the dataset's state as
 * well, for its open session; each of the two shows its own outcome where it stands, and is asked again
 * alone.
 *
 * **What a person who does not see the page is told.** One line stands at every place (`role="status"`,
 * the same node throughout) and says in fixed words what has become of the place's reads. The focus goes
 * to the new place's heading after a move, and to the heading of what is read again after "Read again",
 * whose button goes away (`Focus.tsx`).
 *
 * **What a read shows** (`Result`) is one `switch` over the seam's outcomes and the queue of calls' own
 * (`../catalogue/load.ts`), so that a new kind, reason or cause does not compile until it has words.
 */
import "./operator.css";

import { type ReactElement, useState, useSyncExternalStore } from "react";

import { type DatasetId, Num, type ServerText } from "../api";
import { type OpenSession, type ReadAnswer, readChanges, readDataset, readDatasets, type ReadOutcome, readQueue, readQueueAt, type ReleaseLabel } from "../api/reads";
import { type Loaded, loader, type Store } from "../catalogue/load";
import { Lined } from "../layout/Block";
import { keyOf } from "../layout/key";
import { Refusals } from "../layout/Refusal";
import { Changes, type Listing } from "./Changes";
import { Dataset, Datasets, Session, type State } from "./Datasets";
import { Fates } from "./Fate";
import { Heading } from "./Focus";
import { Queue, type Queued } from "./Queue";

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
} as const satisfies Readonly<Record<Unknown, string>>;

/** The words of each thing the client refuses before sending: fixed. */
export const UNSENT_WORDS = {
  token: "Not sent: the curator token is not in its form.",
  name: "Not sent: the operator's name is not one the server accepts.",
  dataset: "Not sent: the dataset's id is not in its form.",
  manifest: "Not sent: the release's manifest is not in its form.",
  edits: "Not sent: the edits are not ones this page sends.",
  session: "Not sent: this page holds no curation session on the dataset.",
  node: "Not sent: the release or the session was not taken from the dataset's own state. Open the dataset again and choose it there.",
  origin: "Not sent: the release or the session was taken from another answer than the dataset's state. Open the dataset again and choose it there.",
  stale: "Not sent: the release or the session was read before the last lock. Open the dataset again and choose it there.",
  member: "Not sent: the release has no number, or the session no draft, to ask for.",
  id: "Not sent: the release's number is not one the page can ask for.",
} as const satisfies Readonly<Record<Unsent, string>>;

/** The other fixed words of a read, and of the places. */
export const WORDS = {
  pending: "Reading…",
  deadline:
    "No answer came within 45 seconds. Nothing is known of this read. Reading again asks again once an earlier read ends; if no answer comes, forgetting the token and unlocking again ends the waiting reads.",
  failed: "This page failed to make the read. Nothing is known of it.",
  unreadable: "The server answered, but this page cannot read the answer, so nothing of it is shown.",
  again: "Read again",
  sessionAgain: "Read the session again",
  datasets: "Datasets",
  dataset: "Dataset",
  queue: "Curation queue of",
  asOf: ", as of release @",
  session: "The dataset's session",
  changes: "What the draft changes in session",
  changesOf: "of",
  back: "All datasets",
  toDataset: "This dataset",
  beside: "Read separately from this queue; it may have changed in between:",
} as const;

/** What the standing line calls each place's own read: fixed. */
const TITLES = { list: WORDS.datasets, dataset: WORDS.dataset, queue: "Curation queue", draft: "What the draft changes" } as const;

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

/** What one read shows, whatever became of it. */
export function Result<T>({
  held,
  show,
  onAgain,
  words,
}: {
  readonly held: Held<T>;
  readonly show: (value: T) => ReactElement;
  readonly onAgain: () => void;
  readonly words: typeof WORDS.again | typeof WORDS.sessionAgain;
}): ReactElement | null {
  const again = (
    <p>
      <button type="button" onClick={onAgain}>
        {words}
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
    case "refused":
      return (
        <>
          <Refusals refused={held} />
          {again}
        </>
      );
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
          {held.reason === "tooLarge" ? null : again}
        </>
      );
    case "unsent":
      return (
        <>
          <p className="state">{UNSENT_WORDS[held.what]}</p>
          {again}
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
  words = WORDS.again,
}: {
  readonly store: Store<ReadOutcome<T>>;
  readonly show: (value: T) => ReactElement;
  readonly onAgain: () => void;
  readonly words?: typeof WORDS.again | typeof WORDS.sessionAgain;
}): ReactElement {
  return <Result held={useHeld(store)} show={show} onAgain={onAgain} words={words} />;
}

/** What the standing line says of one read (keyed as the read is, so that no earlier answer is held here). */
function Told({ store }: { readonly store: Store<ReadOutcome<unknown>> }): ReactElement {
  return <>{TOLD[useHeld(store).kind]}</>;
}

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
  | { readonly at: "draft"; readonly dataset: DatasetId; readonly name: ServerText; readonly session: OpenSession; readonly main: Store<ReadOutcome<Listing>> };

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

/** The place, its read made anew. */
function mainAnew(place: Place): Place {
  switch (place.at) {
    case "list":
      return toList();
    case "dataset":
      return toDataset(place.dataset, place.name);
    case "queue":
      return { ...toQueue(place.dataset, place.name, place.release), beside: place.beside };
    case "draft":
      return toDraft(place.dataset, place.name, place.session);
  }
}

/** The place, its session's read made anew. */
function besideAnew(place: Place): Place {
  return place.at === "queue" ? { ...place, beside: loader(() => readDataset(place.dataset)) } : place;
}

/** The place, the keys of its reads (`main`'s, `beside`'s and the last one given out), and whose heading
 * takes the focus as it is mounted: none at first, since nobody pressed anything here. */
interface Reading {
  readonly place: Place;
  readonly main: number;
  readonly beside: number;
  readonly last: number;
  readonly taken: "main" | "beside" | null;
}

/** The screens. */
export function Curation(): ReactElement {
  const [{ place, main, beside, taken }, setReading] = useState((): Reading => ({ place: toList(), main: 0, beside: 1, last: 1, taken: null }));
  const go = (to: Place): void => {
    setReading(({ last }) => ({ place: to, main: last + 1, beside: last + 2, last: last + 2, taken: "main" }));
  };
  const mainAgain = (): void => {
    setReading((before) => ({ ...before, place: mainAnew(before.place), main: before.last + 1, last: before.last + 1, taken: "main" }));
  };
  const besideAgain = (): void => {
    setReading((before) => ({ ...before, place: besideAnew(before.place), beside: before.last + 1, last: before.last + 1, taken: "beside" }));
  };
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
      <p className="told" role="status">
        {TITLES[place.at]}: <Told key={keyOf(main)} store={place.main} />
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
            <Heading key={keyOf(main)} level={2} taken={taken === "main"}>
              {WORDS.datasets}
            </Heading>
          </div>
          <Read
            key={keyOf(main)}
            store={place.main}
            show={(answer) => (
              <Datasets
                answer={answer}
                onOpen={(dataset, name) => {
                  go(toDataset(dataset, name));
                }}
              />
            )}
            onAgain={mainAgain}
          />
        </section>
      ) : place.at === "dataset" ? (
        <section className="curation" aria-label="dataset">
          <div className="head">
            <p>{all}</p>
            <Heading key={keyOf(main)} level={2} taken={taken === "main"}>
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
                onChanges={(session) => {
                  go(toDraft(place.dataset, place.name, session));
                }}
              />
            )}
            onAgain={mainAgain}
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
            <Heading key={keyOf(main)} level={2} taken={taken === "main"}>
              {WORDS.changes} <Num value={place.session.session} /> {WORDS.changesOf} <Lined value={place.name} whole />
            </Heading>
          </div>
          <Read key={keyOf(main)} store={place.main} show={(listing) => <Changes listing={listing} />} onAgain={mainAgain} />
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
            <Heading key={keyOf(main)} level={2} taken={taken === "main"}>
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
              <Heading key={keyOf(beside)} level={3} taken={taken === "beside"}>
                {WORDS.session}
              </Heading>
            </div>
            <p>{WORDS.beside}</p>
            <Read key={keyOf(beside)} store={place.beside} show={(state) => <Session state={state} />} onAgain={besideAgain} words={WORDS.sessionAgain} />
          </div>
          <Read key={keyOf(main)} store={place.main} show={(answer) => <Queue answer={answer} asOf={place.release !== null} />} onAgain={mainAgain} />
        </section>
      )}
    </>
  );
}
