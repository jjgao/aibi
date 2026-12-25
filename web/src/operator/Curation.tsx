/**
 * The read-only operator screens (D462; D427's R81, R82, R86, R97): where the person is, the one read or
 * two of each place, and what a read's outcome shows. The shell mounts it while the operator's client is
 * unlocked and unmounts it on a lock, with everything it read.
 *
 * **What it may do.** It reads through the operator's seam (`src/api/reads.ts`), which gives reads alone
 * and gives them boxed: this module and what it shows are handed nothing that writes and no raw part of
 * an answer. It holds no token, no handle and no session.
 *
 * **Where the person is** is this component's state, never an address (D412): the list, a dataset, its
 * queue, or its queue as of a release (the release's own node, which the seam takes and nothing else).
 * One counter keys every read, so that each open, switch and re-read is a mount of its own that starts
 * from nothing: an earlier answer never stands in for one that has not come. Nothing reads again by
 * itself. A queue's place reads the dataset's state as well, for its open session; each of the two shows
 * its own outcome where it stands, and is asked again alone.
 *
 * **What a read shows** (`Result`) is one `switch` over the seam's outcomes and the queue of calls' own
 * (`../catalogue/load.ts`), so that a new kind, reason or cause does not compile until it has words.
 */
import "./operator.css";

import { type ReactElement, useState, useSyncExternalStore } from "react";

import type { DatasetId } from "../api";
import { readDataset, readDatasets, type ReadOutcome, readQueue, readQueueAt, type ReleaseLabel } from "../api/reads";
import { type Loaded, loader } from "../catalogue/load";
import { keyOf } from "../layout/key";
import { Refusals } from "../layout/Refusal";
import { Dataset, Datasets, Session } from "./Datasets";
import { Queue } from "./Queue";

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
  node: "Not sent: the release was not taken from the dataset's own state. Open the dataset again and choose the release there.",
  origin: "Not sent: the release was taken from another answer than the dataset's state. Open the dataset again and choose the release there.",
  stale: "Not sent: the release was read before the last lock. Open the dataset again and choose the release there.",
  member: "Not sent: the release has no number to ask for.",
  id: "Not sent: the release's number is not one the page can ask for.",
} as const satisfies Readonly<Record<Unsent, string>>;

/** The other fixed words of a read, and of the places. */
export const WORDS = {
  pending: "Reading…",
  deadline:
    "No answer came within 45 seconds. Nothing is known of this read. “Read again” asks again once an earlier read ends; if no answer comes, forgetting the token and unlocking again ends the waiting reads.",
  failed: "This page failed to make the read. Nothing is known of it.",
  unreadable: "The server answered, but this page cannot read the answer, so nothing of it is shown.",
  again: "Read again",
  datasets: "Datasets",
  dataset: "Dataset",
  queue: "Curation queue",
  back: "All datasets",
  toDataset: "This dataset",
  beside: "The dataset's session, read separately from this queue; it may have changed in between:",
} as const;

/** What a place's read holds: the queue of calls' own states, and the seam's outcomes. */
export type Held<T> = Exclude<Loaded<never>, { readonly kind: "done" }> | ReadOutcome<T>;

/** What one read shows, whatever became of it. */
export function Result<T>({ held, show, onAgain }: { readonly held: Held<T>; readonly show: (value: T) => ReactElement; readonly onAgain: () => void }): ReactElement | null {
  const again = (
    <p>
      <button type="button" onClick={onAgain}>
        {WORDS.again}
      </button>
    </p>
  );
  switch (held.kind) {
    case "pending":
      return (
        <p className="state" role="status">
          {WORDS.pending}
        </p>
      );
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

/** One read of a mount, through the tab's one queue of calls, and what became of it. */
function Read<T>({ ask, show, onAgain }: { readonly ask: () => Promise<ReadOutcome<T>>; readonly show: (value: T) => ReactElement; readonly onAgain: () => void }): ReactElement {
  const [store] = useState(() => loader(ask));
  const loaded = useSyncExternalStore(store.subscribe, store.snapshot);
  return <Result held={loaded.kind === "done" ? loaded.value : loaded} show={show} onAgain={onAgain} />;
}

/** Where the person is. */
type Place =
  | { readonly at: "list" }
  | { readonly at: "dataset"; readonly dataset: DatasetId }
  | { readonly at: "queue"; readonly dataset: DatasetId; readonly release: ReleaseLabel | null };

/** The place, and the keys of its reads: `main`'s, `beside`'s and the last one given out. */
interface Reading {
  readonly place: Place;
  readonly main: number;
  readonly beside: number;
  readonly last: number;
}

const START: Reading = Object.freeze({ place: Object.freeze({ at: "list" }), main: 0, beside: 1, last: 1 });

/** The screens. */
export function Curation(): ReactElement {
  const [{ place, main, beside }, setReading] = useState(START);
  const go = (to: Place): void => {
    setReading(({ last }) => ({ place: to, main: last + 1, beside: last + 2, last: last + 2 }));
  };
  const mainAgain = (): void => {
    setReading((before) => ({ ...before, main: before.last + 1, last: before.last + 1 }));
  };
  const besideAgain = (): void => {
    setReading((before) => ({ ...before, beside: before.last + 1, last: before.last + 1 }));
  };
  const all = (
    <button
      type="button"
      onClick={() => {
        go({ at: "list" });
      }}
    >
      {WORDS.back}
    </button>
  );
  if (place.at === "list") {
    return (
      <section className="curation" aria-label="datasets">
        <h2>{WORDS.datasets}</h2>
        <Read
          key={keyOf(main)}
          ask={readDatasets}
          show={(answer) => (
            <Datasets
              answer={answer}
              onOpen={(dataset) => {
                go({ at: "dataset", dataset });
              }}
            />
          )}
          onAgain={mainAgain}
        />
      </section>
    );
  }
  const { dataset } = place;
  if (place.at === "dataset") {
    return (
      <section className="curation" aria-label="dataset">
        <p>{all}</p>
        <h2>{WORDS.dataset}</h2>
        <Read
          key={keyOf(main)}
          ask={() => readDataset(dataset)}
          show={(state) => (
            <Dataset
              state={state}
              onQueue={() => {
                go({ at: "queue", dataset, release: null });
              }}
              onQueueAt={(release) => {
                go({ at: "queue", dataset, release });
              }}
            />
          )}
          onAgain={mainAgain}
        />
      </section>
    );
  }
  const { release } = place;
  return (
    <section className="curation" aria-label="curation queue">
      <p>
        {all}{" "}
        <button
          type="button"
          onClick={() => {
            go({ at: "dataset", dataset });
          }}
        >
          {WORDS.toDataset}
        </button>
      </p>
      <h2>{WORDS.queue}</h2>
      <div className="beside">
        <p>{WORDS.beside}</p>
        <Read key={keyOf(beside)} ask={() => readDataset(dataset)} show={(state) => <Session state={state} />} onAgain={besideAgain} />
      </div>
      <Read
        key={keyOf(main)}
        ask={() => (release === null ? readQueue(dataset) : readQueueAt(release))}
        show={(answer) => <Queue answer={answer} asOf={release !== null} />}
        onAgain={mainAgain}
      />
    </section>
  );
}
