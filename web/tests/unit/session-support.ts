/**
 * What the tests of a session's writes share (D465): the JSON of a dataset's state, of its open session and of
 * a listing of what its draft changes, as the server writes them (synthetic, of a dataset `orchard`), a fake
 * server's answers by route, and the page's own client brought to hold a session through the write seam alone.
 */
import { act } from "react";

import { boxText } from "../../src/api/box";
import { operator } from "../../src/api/operator";
import { type ReadAnswer, readChanges, readDataset } from "../../src/api/reads";
import { type DatasetId, idOf } from "../../src/api/text";
import { type Prepared, prepareTakeOver, sendPrepared } from "../../src/api/writes";
import { HANDLE, reply, type Server, TOKEN } from "./operator-support";

export type State = ReadAnswer<"dataset_state">;
export type Listing = ReadAnswer<"session_changes">;
type Over = Readonly<Record<string, unknown>>;

export const digest = (letter: string): string => `sha256:${letter.repeat(64)}`;

/** The open session, as a dataset's state names it. */
export const SESSION = { session: 3, base: digest("a"), draft: digest("b"), opened_by: "operator:Ida Berg" };

export const stateJson = (over: Over = {}): string =>
  JSON.stringify({ dataset: "orchard", latest: 2, labels: [{ label: 2, manifest: digest("a"), status: "published" }], session: SESSION, ...over });

/** A curation entry, as a side of a change carries one. */
export const curated = (over: Over = {}): Over => ({ status: "asserted", by: "operator:Ada", at: "2026-12-02T09:00:00Z", evidence: "The source says so.", ...over });

/** A change of the draft. */
export const change = (over: Over = {}): Over => ({
  descriptor: "tab:trees",
  pointer: "/label",
  kind: "table",
  happened: "changed",
  before: { value: "Trees", entry: curated({ status: "imported", by: "importer:aibi" }) },
  after: { value: "Fruit trees", entry: curated() },
  ...over,
});

/** A listing of the draft's changes, all of it on one page. */
export const listingOf = (over: Over = {}): Over => ({
  dataset: "orchard",
  session: SESSION.session,
  base: SESSION.base,
  draft: SESSION.draft,
  state: digest("c"),
  total: Array.isArray(over["changes"]) ? over["changes"].length : 1,
  changes: [change()],
  cells: [],
  statistics: [],
  report: false,
  other: false,
  accepted: [],
  ...over,
});

/** What the server answers a take-over, handle and all. */
export const openedJson = (over: Over = {}): string => JSON.stringify({ dataset: "orchard", session: SESSION.session, base: SESSION.base, draft: SESSION.draft, handle: HANDLE, ...over });
export const ENDED = '{"dataset":"orchard","outcome":"discarded"}';

type Given = Response | Promise<Response>;

/** What a fake server says at each route of the dataset `orchard`: changed as a test goes. */
export interface Answers {
  state: () => Given;
  listing: () => Given;
  takeOver: () => Given;
  discard: () => Given;
}

/** Give a fake server these answers. */
export function answers(page: Server, over: Partial<Answers> = {}): Answers {
  const made: Answers = {
    state: () => reply(200, stateJson()),
    listing: () => reply(200, JSON.stringify(listingOf())),
    takeOver: () => reply(200, openedJson()),
    discard: () => reply(200, ENDED),
    ...over,
  };
  page.answer = (url) => {
    const at = decodeURIComponent(url);
    if (at === "/operator/datasets") {
      return reply(200, `{"datasets":[${stateJson()}]}`);
    }
    if (at === "/operator/datasets/orchard") {
      return made.state();
    }
    if (at.startsWith("/operator/datasets/orchard/session/changes?draft=")) {
      return made.listing();
    }
    if (at === "/operator/datasets/orchard/session/take-over") {
      return made.takeOver();
    }
    if (at === "/operator/datasets/orchard/session/discard") {
      return made.discard();
    }
    throw new Error(`no answer for ${at}`);
  };
  return made;
}

function orchard(): DatasetId {
  const dataset = idOf(boxText("orchard"));
  if (dataset === null) {
    throw new Error("no id");
  }
  return dataset;
}

/** The dataset's state, read through the seam by the page's own client, unlocked where it is not. */
export async function readState(): Promise<State> {
  if (operator.view().locked) {
    await act(async () => {
      await operator.unlock(TOKEN, "Ada");
    });
  }
  const outcome = await readDataset(orchard());
  if (outcome.kind !== "ok") {
    throw new Error(`no state: ${outcome.kind}`);
  }
  return outcome.value;
}

/** What the draft of a state's session changes. */
export async function readListing(state: State): Promise<Listing> {
  const outcome = state.session === null ? null : await readChanges(state.session);
  if (outcome?.kind !== "ok") {
    throw new Error(`no listing: ${outcome?.kind ?? "no session"}`);
  }
  return outcome.value;
}

/** A prepared write, or the failure that it was not offered. */
export function offered(made: Prepared | { readonly why: string }): Prepared {
  if ("why" in made) {
    throw new Error(`not offered: ${made.why}`);
  }
  return made;
}

/** The session of a state read anew taken over, whatever comes of it. */
export async function takeOver(): Promise<void> {
  const prepared = offered(prepareTakeOver(await readState()));
  await act(async () => {
    await sendPrepared(prepared);
  });
}

/** The page holding the session, with its dataset's state and what its draft changes read after that. */
export async function holding(): Promise<{ readonly state: State; readonly listing: Listing }> {
  await takeOver();
  const state = await readState();
  return { state, listing: await readListing(state) };
}
