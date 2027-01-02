/**
 * What the tests of a session's writes share (D465, D467): the JSON of a dataset's state, of its open session, of
 * a listing of what its draft changes, of its queue and of what an accept would change, as the server writes them (synthetic, of a dataset `orchard`), a fake
 * server's answers by route, and the page's own client brought to hold a session through the write seam alone.
 */
import { act } from "react";

import { boxText } from "../../src/api/box";
import { operator } from "../../src/api/operator";
import { type NamedDescriptor, type ReadAnswer, readChanges, readDataset, readDescriptor, readDescriptors, readEdit, readPreview, readQueue, readWhole, readWithdrawal, type ShownField } from "../../src/api/reads";
import { type DatasetId, idOf } from "../../src/api/text";
import { type Prepared, prepareTakeOver, sendPrepared } from "../../src/api/writes";
import { HANDLE, reply, type Server, TOKEN } from "./operator-support";

export type State = ReadAnswer<"dataset_state">;
export type Listing = ReadAnswer<"session_changes">;
export type Queue = ReadAnswer<"queue">;
export type Part = ReadAnswer<"session_descriptors">;
export type Shown = ReadAnswer<"session_descriptor">;
export type Preview = ReadAnswer<"accept_preview">;
export type EditPreview = ReadAnswer<"edits_preview">;
export type Withdrawal = ReadAnswer<"withdraw_preview">;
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

/** What changes of disclosure, a part of a preview and of every first page (D468): nothing, but for what is given. */
export const disclosureOf = (over: Over = {}): Over => ({ min_cell_count: { before: null, after: null }, allow_row_ids: { before: true, after: true }, withheld: { on: [], off: [] }, identifiers: { on: [], off: [] }, memberships: { on: [], off: [] }, read_out: { on: [], off: [] }, counting: [], ...over });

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
  disclosure: disclosureOf(),
  other: false,
  withdrawn: false,
  accepted: [],
  ...over,
});

/** A listing with every member the table gives one, but `next` and `too_large`, which no write is offered with. */
export const FULL_LISTING = listingOf({
  changes: [
    change({
      before: { value: { a: ["x", 1, true, null] }, entry: curated({ status: "imported", by: "importer:aibi", inferred: { value: "guess" } }) },
      after: { value: "Fruit trees", entry: curated({ inferred: { value: 2 } }) },
      tombstone_before: { version: 4, inferred: { value: "gone" } },
      tombstone_after: { version: 5, inferred: { value: ["kept", "out"] } },
    }),
  ],
  cells: ["tab:trees"],
  statistics: ["tab:plots"],
  disclosure: { min_cell_count: { before: 5, after: 2 }, allow_row_ids: { before: false, after: true }, withheld: { on: ["tab:trees"], off: ["tab:plots"] }, identifiers: { on: ["tab:trees.a"], off: ["tab:trees.b"] }, memberships: { on: ["rel:trees.a"], off: ["rel:trees.b"] }, read_out: { on: ["tab:trees.c"], off: ["tab:trees.d"] }, counting: ["tab:plots.c"] },
  report: true,
  accepted: [{ id: 41, descriptor: "col:trees.height", pointer: "/label" }],
});

/** A release of the dataset, as a withdrawal's preview names it: each label of a manifest of its own. */
export const released = (label: number): { readonly label: number; readonly manifest: string } => ({ label, manifest: digest(String(label % 10)) });
/** What withdrawing `@3`, the latest release of three, would change, with something in every list: `@2` is served next (D490). */
export const withdrawalOf = (over: Over = {}): Over => ({
  dataset: "orchard",
  manifest: released(3).manifest,
  labels: [3],
  latest: released(3),
  next: released(2),
  disclosure: { min_cell_count: { before: 5, after: null }, allow_row_ids: { before: false, after: true }, withheld: { on: ["tab:trees"], off: ["tab:plots"] }, identifiers: { on: ["tab:trees.a"], off: ["tab:trees.b"] }, memberships: { on: ["rel:trees.a"], off: ["rel:trees.b"] }, read_out: { on: ["tab:trees.c"], off: ["tab:trees.d"] }, counting: ["tab:roots"] },
  tables: { on: ["tab:sites"], off: ["tab:soils"], otherwise: ["tab:visits"] },
  described: ["col:trees.height"],
  notes: true,
  state: digest("c"),
  ...over,
});
/** The same of `@1`, which is not served to who names no release; and of `@3` with no other one left. */
export const OLDER: Over = { manifest: released(1).manifest, labels: [1], next: released(3), disclosure: null, tables: null, described: null, notes: null };
export const LAST: Over = { next: null, disclosure: null, tables: null, described: null, notes: null };
/** What the server answers a withdrawal of `@3`. */
export const withdrawnJson = (over: Over = {}): string => JSON.stringify({ dataset: "orchard", manifest: released(3).manifest, labels: [3], ...over });
/** A dataset of three published releases, with no session open. */
export const threeJson = (over: Over = {}): string => stateJson({ latest: 3, labels: [1, 2, 3].map((label) => ({ ...released(label), status: "published" })), session: null, ...over });

/** An open proposal, as the queue lists it. */
export const proposalOf = (over: Over = {}): Over => ({
  id: 41,
  descriptor: "tab:trees",
  pointer: "/label",
  value: "Fruit trees",
  remove: false,
  proposer: "agent:helper",
  at: "2026-12-01T08:00:00Z",
  release: SESSION.base,
  stale: false,
  accepted_in_draft: false,
  evidence: "The source says so.",
  ...over,
});

export const queueOf = (...proposals: readonly Over[]): Over => ({ dataset: "orchard", release: SESSION.base, label: 2, fields: [], undeclared: [], proposals: proposals.length === 0 ? [proposalOf()] : proposals, notes: [], truncated: 0 });

/** What accepting a proposal would change. */
export const previewOf = (over: Over = {}): Over => ({
  dataset: "orchard",
  session: SESSION.session,
  draft: SESSION.draft,
  state: digest("c"),
  proposal: proposalOf(),
  content: digest("d"),
  edits_content: digest("e"),
  changes: [change()],
  rebuilds: [],
  statistics: [],
  report_may_change: false,
  other_may_change: false,
  disclosure: disclosureOf(),
  no_longer_accepted: [],
  accepted_again: [],
  ...over,
});

/** The edit of a field, as the request names it. */
export const editJson = (op: "confirm" | "remove", descriptor: string, pointer: string): Over => (op === "confirm" ? { op, descriptor, pointers: [pointer] } : { op, descriptor, pointer });

/** What an edit of one field would change: the label of `trees`, confirmed, but for what is given. */
export const editPreviewOf = (over: Over = {}): Over => ({
  dataset: "orchard",
  session: SESSION.session,
  draft: SESSION.draft,
  state: digest("c"),
  edits: [editJson("confirm", "trees", "/label")],
  edits_content: digest("e"),
  changes: [change({ descriptor: "trees", after: { value: "Trees", entry: curated({ evidence: undefined }) } })],
  rebuilds: [],
  statistics: [],
  report_may_change: false,
  other_may_change: false,
  disclosure: disclosureOf(),
  no_longer_accepted: [],
  accepted_again: [],
  ...over,
});

/** What the server answers that edit. */
export const editedJson = (over: Over = {}): string => JSON.stringify({ dataset: "orchard", draft: digest("f"), accepted: [], edits_content: digest("e"), ...over });

/** What the server answers an accept, and an opening, handle and all. */
export const acceptedJson = (over: Over = {}): string => JSON.stringify({ dataset: "orchard", draft: digest("f"), accepted: [41], edits_content: digest("e"), ...over });
export const newJson = (over: Over = {}): string => JSON.stringify({ dataset: "orchard", session: 4, base: SESSION.base, draft: SESSION.base, handle: HANDLE, ...over });

/** What the server answers a take-over, handle and all. */
export const openedJson = (over: Over = {}): string => JSON.stringify({ dataset: "orchard", session: SESSION.session, base: SESSION.base, draft: SESSION.draft, handle: HANDLE, ...over });
/** What the server answers a publish of the listing's draft, the packs' proposers run (D468). */
export const publishedJson = (over: Over = {}): string =>
  JSON.stringify({ dataset: "orchard", session: SESSION.session, label: 3, manifest: SESSION.draft, proposers: { release: SESSION.draft, proposals: [], skipped: [] }, ...over });
/** A descriptor as the list of what the draft holds names it, and a part of that list (D471). */
export const held = (descriptor: string, kind: string, label = `The ${descriptor}`): Over => ({ descriptor, kind, label });
export const partOf = (over: Over = {}): Over => ({ dataset: "orchard", session: SESSION.session, draft: SESSION.draft, total: 4, descriptors: [held("dataset", "dataset"), held("trees", "table"), held("trees.height", "column"), held("trees.id", "column")], ...over });
/** One descriptor of the draft, whole (D471). */
export const descriptorOf = (over: Over = {}): Over => ({
  dataset: "orchard",
  session: SESSION.session,
  draft: SESSION.draft,
  descriptor: "trees",
  kind: "table",
  fields: [{ pointer: "/label", held: { value: "Trees", entry: curated() } }],
  ...over,
});

export const ENDED = '{"dataset":"orchard","outcome":"discarded"}';

type Given = Response | Promise<Response>;

/** What a fake server says at each route of the dataset `orchard`: changed as a test goes. */
export interface Answers {
  state: () => Given;
  listing: () => Given;
  takeOver: () => Given;
  discard: () => Given;
  publish: () => Given;
  open: () => Given;
  queue: () => Given;
  preview: () => Given;
  edits: () => Given;
  change: () => Given;
  withdrawal: (manifest: string) => Given;
  withdraw: () => Given;
  descriptors: (after: string | null) => Given;
  descriptor: (id: string) => Given;
}

/** Give a fake server these answers. */
export function answers(page: Server, over: Partial<Answers> = {}): Answers {
  const made: Answers = {
    state: () => reply(200, stateJson()),
    listing: () => reply(200, JSON.stringify(listingOf())),
    takeOver: () => reply(200, openedJson()),
    discard: () => reply(200, ENDED),
    publish: () => reply(200, publishedJson()),
    open: () => reply(200, newJson()),
    queue: () => reply(200, JSON.stringify(queueOf())),
    preview: () => reply(200, JSON.stringify(previewOf())),
    edits: () => reply(200, JSON.stringify(editPreviewOf())),
    change: () => reply(200, acceptedJson()),
    withdrawal: () => reply(200, JSON.stringify(withdrawalOf())),
    withdraw: () => reply(200, withdrawnJson()),
    descriptors: () => reply(200, JSON.stringify(partOf())),
    descriptor: (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id }))),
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
    if (at === "/operator/datasets/orchard/session/publish") {
      return made.publish();
    }
    if (at === "/operator/datasets/orchard/session/open") {
      return made.open();
    }
    if (at === "/operator/datasets/orchard/session/change") {
      return made.change();
    }
    if (/^\/operator\/datasets\/orchard\/queue(\?release=2)?$/u.test(at)) {
      return made.queue();
    }
    if (/^\/operator\/datasets\/orchard\/session\/proposals\/[0-9]+\?draft=/u.test(at)) {
      return made.preview();
    }
    if (at === "/operator/datasets/orchard/session/preview") {
      return made.edits();
    }
    if (at.startsWith("/operator/datasets/orchard/withdrawal?release=")) {
      return made.withdrawal(at.slice(at.indexOf("=") + 1));
    }
    if (at === "/operator/datasets/orchard/withdraw") {
      return made.withdraw();
    }
    const holds = /^\/operator\/datasets\/orchard\/session\/descriptors(?:\/([^?]+))?\?draft=[^&]+(?:&after=(.+))?$/u.exec(at);
    if (holds !== null) {
      return holds[1] === undefined ? made.descriptors(holds[2] ?? null) : made.descriptor(holds[1]);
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

/** A part of the list of what the draft of a state's session holds: the first, or the one after `before`. */
export async function readPart(state: State, before: Part | null = null): Promise<Part> {
  const outcome = state.session === null ? null : await readDescriptors(state.session, before);
  if (outcome?.kind !== "ok") {
    throw new Error(`no part: ${outcome?.kind ?? "no session"}`);
  }
  return outcome.value;
}

/** One descriptor of it. */
export async function readShown(state: State, listed: NamedDescriptor): Promise<Shown> {
  const outcome = state.session === null ? null : await readDescriptor(state.session, listed);
  if (outcome?.kind !== "ok") {
    throw new Error(`no descriptor: ${outcome?.kind ?? "no session"}`);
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

/** What withdrawing a release of a state would change: that of the preview's manifest, which the state has as its one. */
export async function readTheWithdrawal(given: Answers, preview: Over = withdrawalOf()): Promise<Withdrawal> {
  given.withdrawal = () => reply(200, JSON.stringify(preview));
  given.state = () => reply(200, threeJson({ labels: [{ label: 3, manifest: preview["manifest"], status: "published" }] }));
  const [label] = (await readState()).labels;
  const outcome = label === undefined ? null : await readWithdrawal(label);
  if (outcome?.kind !== "ok") {
    throw new Error(`no withdrawal: ${outcome?.kind ?? "no release"}`);
  }
  return outcome.value;
}

/** The queue of the latest release. */
export async function readTheQueue(): Promise<Queue> {
  const outcome = await readQueue(orchard());
  if (outcome.kind !== "ok") {
    throw new Error(`no queue: ${outcome.kind}`);
  }
  return outcome.value;
}

/** What accepting a queue's first proposal would change, in the session the page holds. */
export async function readThePreview(queue?: Queue): Promise<Preview> {
  const [proposal] = (queue ?? (await readTheQueue())).proposals;
  const outcome = proposal === undefined ? null : await readPreview(proposal);
  if (outcome?.kind !== "ok") {
    throw new Error(`no preview: ${JSON.stringify(outcome)}`);
  }
  return outcome.value;
}

/** What confirming or removing a field of a descriptor would change, in the session the page holds: the descriptor's
 * first field, where none is given. */
export async function readTheEdit(op: "confirm" | "remove", shown: Shown, field: ShownField | undefined = shown.fields[0]): Promise<EditPreview> {
  const outcome = field === undefined ? null : await readEdit(op, shown, field, null);
  if (outcome?.kind !== "ok") {
    throw new Error(`no preview: ${JSON.stringify(outcome)}`);
  }
  return outcome.value;
}

/** What the removal of all of a descriptor would change (D487). */
export async function readTheRemoval(shown: Shown): Promise<EditPreview> {
  const outcome = await readWhole("remove_descriptor", shown);
  if (outcome.kind !== "ok") {
    throw new Error(`no preview: ${JSON.stringify(outcome)}`);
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

/** The page holding the session, and a listing read of the one that is open by then: the listing's own session and draft,
 * whichever they are, since no other's is given (D480). */
export async function listingAfter(given: Answers, listing: Over): Promise<Listing> {
  given.listing = () => reply(200, JSON.stringify(listing));
  given.state = () => reply(200, stateJson());
  await takeOver();
  given.state = () => reply(200, stateJson({ session: { ...SESSION, session: listing["session"], draft: listing["draft"] } }));
  try {
    return await readListing(await readState());
  } finally {
    given.state = () => reply(200, stateJson());
  }
}

/** The page holding the session, with its dataset's state and what its draft changes read after that. */
export async function holding(): Promise<{ readonly state: State; readonly listing: Listing }> {
  await takeOver();
  const state = await readState();
  return { state, listing: await readListing(state) };
}
