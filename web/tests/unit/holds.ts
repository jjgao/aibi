/**
 * Whether the operator's client holds a session of a dataset, read from what it does and from no
 * member that would say so (D465: a component is told of a session by its node, `held`): what an accept would change is
 * asked for, of a queue of its own that names one proposal, and the client either sends the question, at the draft of the
 * session it holds, or refuses for want of one. It is no write, so it changes no hold and puts nothing behind one. A locked
 * client is told apart, since it sends nothing whatever it holds: unlock it again
 * to know (`interleave.test.ts` does, at every timing of a lock).
 *
 * And how a test brings a client to hold one, of any numbers and digests, without a word to the server of the
 * test itself: a take-over of the session a state shows (an opening's draft is always its release, D466); and how it
 * comes by what an edit would change, the one thing a change is sent from (D481), and by what the withdrawal of a release
 * would, the one thing a withdrawal is sent from (D490).
 */
import { vi } from "vitest";

import type { Curator } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";

export async function holds(client: Curator, dataset: string): Promise<boolean> {
  if (client.view().locked) {
    return false;
  }
  const page = globalThis.fetch;
  let asked = false;
  vi.stubGlobal("fetch", (url: string): Promise<Response> => {
    asked ||= /\/session\/proposals\/1\?draft=sha256%3A[0-9a-f]{64}$/u.test(url);
    const [status, body] = url.endsWith("/queue") ? [200, { dataset, proposals: [{ id: 1 }] }] : [500, {}];
    return Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));
  });
  try {
    const queue = await client.queue(dataset);
    await client.preview(queue.kind === "answer" ? ((queue.body as { readonly proposals: readonly JsonOut[] }).proposals[0] ?? null) : null);
  } finally {
    vi.stubGlobal("fetch", page);
  }
  return asked;
}

/** Run under a server that gives each request, in turn, one of these bodies as a 200. */
async function under<T>(bodies: readonly unknown[], run: () => Promise<T>): Promise<T> {
  const page = globalThis.fetch;
  const left = [...bodies];
  vi.stubGlobal("fetch", (): Promise<Response> => Promise.resolve(new Response(JSON.stringify(left.shift() ?? null), { status: 200, headers: { "Content-Type": "application/json" } })));
  try {
    return await run();
  } finally {
    vi.stubGlobal("fetch", page);
  }
}

/** A session, as a state shows one. */
export interface Shown {
  readonly session: number;
  readonly base: string;
  readonly draft: string;
}

/** The node of a dataset's state as this client reads it, with the release its latest label names, and its open
 * session or none. */
export async function stateOf(client: Curator, dataset: string, release: string, session: Shown | null = null): Promise<JsonOut> {
  const state = { dataset, latest: 1, labels: [{ label: 1, manifest: release, status: "published" }], session: session === null ? null : { ...session, opened_by: "operator:Ada" } };
  const outcome = await under([state], () => client.dataset(dataset));
  if (outcome.kind !== "answer") {
    throw new Error(`no state: ${outcome.kind}`);
  }
  return outcome.body;
}

/** Bring a client to hold a session, by taking it over. */
export async function hold(client: Curator, dataset: string, session: Shown, handle: string): Promise<void> {
  const state = (await stateOf(client, dataset, session.base, session)) as { readonly session: JsonOut };
  const outcome = await under([{ dataset, ...session, handle }], () => client.takeOver(state.session));
  if (outcome.kind !== "done") {
    throw new Error(`not taken over: ${outcome.kind}`);
  }
}

/** The digest of the edits that an edit's preview names, in every answer here. */
export const EDITS = `sha256:${"9".repeat(64)}`;

/** What an edit is of, where a test does not say: the label of a descriptor `t`, confirmed. */
export const CONFIRM = { op: "confirm", descriptor: "t", pointers: ["/label"] } as const;
type Asked = typeof CONFIRM | { readonly op: "remove"; readonly descriptor: string; readonly pointer: string };

/** The node of what an edit would change of the draft of a session, as this client reads it: the state, a part of the
 * list, the descriptor, and the answer. `null` where the client asks nothing, for want of that session. */
export async function editOf(client: Curator, dataset: string, { session, base, draft }: Shown, edit: Asked = CONFIRM, over: Readonly<Record<string, unknown>> = {}): Promise<JsonOut> {
  const { descriptor } = edit;
  const pointer = edit.op === "confirm" ? edit.pointers[0] : edit.pointer;
  const of = { dataset, session, draft };
  const read = async (body: unknown, run: () => ReturnType<Curator["dataset"]>): Promise<JsonOut> => {
    const outcome = await under([body], run);
    return outcome.kind === "answer" ? outcome.body : null;
  };
  const state = (await stateOf(client, dataset, base, { session, base, draft })) as { readonly session: JsonOut };
  const part = (await read({ ...of, total: 1, descriptors: [{ descriptor, kind: "table", label: "T" }] }, () => client.descriptors(state.session, null))) as { readonly descriptors: readonly JsonOut[] };
  const shown = (await read({ ...of, descriptor, kind: "table", fields: [{ pointer, held: { value: "T" } }] }, () => client.descriptor(state.session, part.descriptors[0] ?? null))) as { readonly fields: readonly JsonOut[] };
  return read({ ...of, state: EDITS, edits: [edit], edits_content: EDITS, changes: [], ...over }, () => client.previewEdit(edit.op, shown, shown.fields[0] ?? null, null));
}

/** What the server answers a change by that edit alone. */
export const editedJson = (dataset: string, draft: string): Readonly<Record<string, unknown>> => ({ dataset, draft, accepted: [], edits_content: EDITS });

/** The digest that names a dataset's releases, in every answer here to what a withdrawal would change. */
export const RELEASES = `sha256:${"8".repeat(64)}`;

/** The node of what the withdrawal of a dataset's one release would change, as this client reads it: the state, and the
 * answer. */
export async function withdrawalOf(client: Curator, dataset: string, manifest: string, over: Readonly<Record<string, unknown>> = {}): Promise<JsonOut> {
  const state = (await stateOf(client, dataset, manifest)) as { readonly labels: readonly JsonOut[] };
  const served = { dataset, manifest, labels: [1], latest: { label: 1, manifest }, next: null, disclosure: null, tables: null, described: null, notes: null, state: RELEASES, ...over };
  const outcome = await under([served], () => client.withdrawal(state.labels[0] ?? null));
  if (outcome.kind !== "answer") {
    throw new Error(`no withdrawal: ${outcome.kind}`);
  }
  return outcome.body;
}

/** What the server answers that withdrawal. */
export const withdrawnJson = (dataset: string, manifest: string): Readonly<Record<string, unknown>> => ({ dataset, manifest, labels: [1] });
