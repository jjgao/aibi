/**
 * The datasets and their releases (D462; D427's R96, §11.2, §12.3): `Datasets`, every dataset with its
 * releases, the latest published one or that there is none, and its open session; `Dataset`, one
 * dataset's state, with what may be read of it; `Session`, the open session alone, which stands beside a
 * queue. Every text is data, through `Lined`; a number is the server's.
 *
 * **What is offered.** The list offers "Open" alone, for an id the page may ask for (`idOf`): a
 * release's node of the list feeds no request (D425 records no origin there), so a queue is offered from
 * a dataset's own state only. There, "Queue" reads the latest release's queue, where there is one, and
 * "Queue as of release @N" hands the release's own node back, for a release whose status the page
 * reads as published; a status it does not know is shown as data, and nothing is offered. Such a release can be withdrawn
 * from there too (`Withdraw.tsx`, D490), but not while a session is open, which withdrawals wait for and its own line says,
 * nor from a state that is behind a write. There too, what
 * may be done with the open session is offered beside it (`Session.tsx`, D465): what its draft changes, what
 * it holds (D480), and its take-over; and where none is open, the opening of one from the latest release (`Open.tsx`, D467). The
 * queue's place shows the session alone, which its state was read beside. Above the list a file is imported as a
 * new dataset (`Import.tsx`, D474), under an id that the list does not have; where an import has ended since the list
 * was asked for, or is out (`unlisted`), the list says which and offers none. A button that
 * stands once for each dataset or release says which one, so that no two on a screen have one name.
 */
import type { ReactElement } from "react";

import { type DatasetId, idOf, Num, type ServerText } from "../api";
import { type OpenSession, type ReadAnswer, type ReleaseLabel, wordOf } from "../api/reads";
import { Lined } from "../layout/Block";
import { Behind, BEHIND, useBehind, type useUnlisted } from "./Fate";
import { Import } from "./Import";
import { Open } from "./Open";
import { Paged } from "./Paged";
import { SessionActs } from "./Session";
import { WAITS } from "./Ways";

/** A dataset's state, as its own read and the list's give it. */
export type State = ReadAnswer<"dataset_state">;

/** The fixed words of these screens. */
export const WORDS = {
  none: "No dataset.",
  unopened: "This dataset's id is not one this page can ask for, so it cannot be opened here.",
  open: "Open",
  noRelease: "No published release.",
  noQueue: "Without one there is no curation queue.",
  noReleases: "No release.",
  noSession: "No open session.",
  waits: WAITS,
  queue: "Queue",
  queueAt: "Queue as of release @",
  withdraw: "Withdraw release @",
  unknown: "status not known to this page:",
} as const;

/** The words of a release's status. */
const STATUS = { published: "published", withdrawn: "withdrawn" } as const;

/** The latest published release, or that there is none. */
function Latest({ state }: { readonly state: State }): ReactElement {
  return state.latest === null ? (
    <span className="latest">{WORDS.noRelease}</span>
  ) : (
    <span className="latest">
      Latest published release: @<Num value={state.latest} />
    </span>
  );
}

/** The open session and who opened it, or that there is none; and, of a state asked for before a write to its
 * dataset ended, that it was: every place that shows a session shows it by this (D465). */
export function Session({ state }: { readonly state: State }): ReactElement {
  const session = state.session;
  return (
    <>
      {session === null ? (
        <p className="session">{WORDS.noSession}</p>
      ) : (
        <p className="session open">
          Open session <Num value={session.session} />, opened by <Lined value={session.opened_by} />. {WORDS.waits}
        </p>
      )}
      <Behind answer={state} what="state" />
    </>
  );
}

/** What a release of a dataset's own state leads to, each `null` where that is not offered. */
interface Acts {
  readonly onQueueAt: ((label: ReleaseLabel) => void) | null;
  readonly onWithdraw: ((label: ReleaseLabel) => void) | null;
}

/** The way to what the withdrawal of a release would change. It asks by itself whether the state is behind, since a list keeps the
 * entries it has made (`Paged.tsx`). */
function ToWithdrawal({ state, label, onWithdraw }: { readonly state: State; readonly label: ReleaseLabel; readonly onWithdraw: (label: ReleaseLabel) => void }): ReactElement | null {
  return useBehind(state) ? null : (
    <>
      {" "}
      <button
        type="button"
        onClick={() => {
          onWithdraw(label);
        }}
      >
        {WORDS.withdraw}
        <Num value={label.label} />…
      </button>
    </>
  );
}

/** One release: its label, its status, its manifest and, where it is published, what it leads to. */
function Release({ state, label, acts: { onQueueAt, onWithdraw } }: { readonly state: State; readonly label: ReleaseLabel; readonly acts: Acts }): ReactElement {
  const status = wordOf(label.status, "LabelState.status");
  return (
    <div className="release">
      @<Num value={label.label} />{" "}
      {status === null ? (
        <span className="status">
          {WORDS.unknown} <Lined value={label.status} />
        </span>
      ) : (
        <span className="status">{STATUS[status]}</span>
      )}{" "}
      · manifest <Lined value={label.manifest} whole />
      {onQueueAt !== null && status === "published" ? (
        <>
          {" "}
          <button
            type="button"
            onClick={() => {
              onQueueAt(label);
            }}
          >
            {WORDS.queueAt}
            <Num value={label.label} />
          </button>
        </>
      ) : null}
      {onWithdraw !== null && status === "published" && state.session === null ? <ToWithdrawal state={state} label={label} onWithdraw={onWithdraw} /> : null}
    </div>
  );
}

/** A dataset's releases, the newest first (D479: whoever is told to look for a new one finds it on the first step,
 * however many there are), a step at a time. */
function Releases({ state, acts }: { readonly state: State; readonly acts: Acts }): ReactElement {
  return state.labels.length === 0 ? (
    <p className="state">{WORDS.noReleases}</p>
  ) : (
    <Paged
      members={state.labels.toReversed()}
      step={100}
      what={
        <>
          releases of <Lined value={state.dataset} whole />
        </>
      }
      each={(label) => <Release state={state} label={label} acts={acts} />}
    />
  );
}

/** One dataset of the list. */
function Listed({ state, onOpen }: { readonly state: State; readonly onOpen: (dataset: DatasetId, name: ServerText) => void }): ReactElement {
  const id = idOf(state.dataset);
  return (
    <div className="dataset">
      <h3>
        <Lined value={state.dataset} whole />
      </h3>
      <p>
        <Latest state={state} />{" "}
        {id === null ? (
          WORDS.unopened
        ) : (
          <button
            type="button"
            onClick={() => {
              onOpen(id, state.dataset);
            }}
          >
            {WORDS.open} <Lined value={state.dataset} whole />
          </button>
        )}
      </p>
      <Session state={state} />
      <Releases state={state} acts={{ onQueueAt: null, onWithdraw: null }} />
    </div>
  );
}

/** Every dataset; `unlisted`: an import is out, or has ended since they were asked for. */
export function Datasets({
  answer,
  unlisted,
  onOpen,
}: {
  readonly answer: ReadAnswer<"datasets">;
  readonly unlisted: ReturnType<typeof useUnlisted>;
  readonly onOpen: (dataset: DatasetId, name: ServerText) => void;
}): ReactElement {
  return (
    <>
      {unlisted === null ? null : <p className="behind">{BEHIND[unlisted]}</p>}
      <Import
        offered={unlisted === null}
        listed={(id) => {
          const found = answer.datasets.find((state) => idOf(state.dataset) === id);
          return found === undefined ? null : found.latest === null ? "withdrawn" : "published";
        }}
      />
      {answer.datasets.length === 0 ? (
        <p className="state">{WORDS.none}</p>
      ) : (
        <Paged members={answer.datasets} step={100} what={<>datasets</>} each={(state) => <Listed state={state} onOpen={onOpen} />} />
      )}
    </>
  );
}

/** One dataset's state: what it is, the queues that may be read, and what may be done with its open session. */
export function Dataset({
  state,
  onQueue,
  onQueueAt,
  onWithdraw,
  onChanges,
  onHolds,
}: {
  readonly state: State;
  readonly onQueue: () => void;
  readonly onQueueAt: (label: ReleaseLabel) => void;
  readonly onWithdraw: (label: ReleaseLabel) => void;
  readonly onChanges: (session: OpenSession) => void;
  readonly onHolds: (session: OpenSession) => void;
}): ReactElement {
  const { session } = state;
  return (
    <>
      <h3>
        <Lined value={state.dataset} whole />
      </h3>
      <p>
        <Latest state={state} />{" "}
        {state.latest === null ? (
          WORDS.noQueue
        ) : (
          <button type="button" onClick={onQueue}>
            {WORDS.queue}
          </button>
        )}
      </p>
      <Session state={state} />
      {session === null ? (
        state.latest === null ? null : (
          <Open state={state} />
        )
      ) : (
        <SessionActs
          state={state}
          session={session}
          onChanges={() => {
            onChanges(session);
          }}
          onHolds={() => {
            onHolds(session);
          }}
        />
      )}
      <Releases state={state} acts={{ onQueueAt, onWithdraw }} />
    </>
  );
}
