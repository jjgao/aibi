/**
 * Whether the operator's client holds a session's handle for a dataset, read from what it does and from no
 * member that would say so (D465: a component is told of a session by its node, `held`): a change is asked for
 * under a server that answers nothing, and the client either sends it, with a handle, or refuses for want of
 * one. The answer (a 500) changes no hold and no draft; it is a write's end, so an answer read before is
 * `behind` after it. A locked client is told apart, since it sends nothing whatever it holds: unlock it again
 * to know (`interleave.test.ts` does, at every timing of a lock).
 *
 * And how a test brings a client to hold one, of any numbers and digests, without a word to the server of the
 * test itself: a take-over of the session a state shows (an opening's draft is always its release, D466).
 */
import { vi } from "vitest";

import type { Curator } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";

export async function holds(client: Curator, dataset: string): Promise<boolean> {
  if (client.view().locked) {
    return false;
  }
  const page = globalThis.fetch;
  let handle = false;
  vi.stubGlobal("fetch", (_url: string, init?: RequestInit): Promise<Response> => {
    handle = typeof init?.body === "string" && init.body.includes('"handle":"ses_');
    return Promise.resolve(new Response("{}", { status: 500, headers: { "Content-Type": "application/json" } }));
  });
  try {
    await client.change(dataset, [{ op: "confirm", descriptor: "t" }]);
  } finally {
    vi.stubGlobal("fetch", page);
  }
  return handle;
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
