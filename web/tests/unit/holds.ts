/**
 * Whether the operator's client holds a session's handle for a dataset, read from what it does and from no
 * member that would say so (D465: a component is told of a session by its node, `held`): a change is asked for
 * under a server that answers nothing, and the client either sends it, with a handle, or refuses for want of
 * one. The answer (a 500) changes no hold and no draft; it is a write's end, so an answer read before is
 * `behind` after it. A locked client is told apart, since it sends nothing whatever it holds: unlock it again
 * to know (`interleave.test.ts` does, at every timing of a lock).
 */
import { vi } from "vitest";

import type { Curator } from "../../src/api/curator";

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
