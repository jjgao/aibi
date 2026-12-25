/**
 * The operator's curation queue has a response cap of its own (D462, D419), on both sides of it and
 * on that operation alone. The server fills a queue with 8 MiB of its items' JSON, which its body's
 * separators and envelope stand on top of (`server/tests/core/store/test_queue_envelope.py`); every
 * other answer keeps the client's 8 MiB. Whitespace after a value is JSON, so a body of any length is
 * made of the server's own answer. The numbers are written here, not read from the client.
 *
 * Mutants: the queue's cap at 8 MiB; 9 MiB for every operation; for the queue's own read and not the
 * queue as of a release; one byte more or less; the check of `Content-Length` alone, or the count alone.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { afterEach, describe, expect, it, vi } from "vitest";

import type { Curator, Outcome } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";

const MiB = 1024 * 1024;
const TOKEN = `aibi_${"T0k-_n".repeat(7)}Q`;
const CSRF = `${"CsRf-_".repeat(7)}Z`;

const ANSWERS = (JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/operator-answers.json"), "utf8")) as { answers: { method: string; path: string; body: string }[] }).answers;
const bodyAt = (at: string): string => ANSWERS.find((one) => one.method === "GET" && one.path === at)?.body ?? "";
const STATE = bodyAt("/operator/datasets/d");

afterEach(() => {
  vi.unstubAllGlobals();
});

/** A body of exactly `bytes`: the answer, then spaces, a chunk at a time, with no `Content-Length`. */
function padded(body: string, bytes: number): Response {
  let left = bytes - new TextEncoder().encode(body).length;
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(new TextEncoder().encode(body));
    },
    pull(controller) {
      const size = Math.min(left, 256 * 1024);
      if (size === 0) {
        controller.close();
        return;
      }
      left -= size;
      controller.enqueue(new Uint8Array(size).fill(0x20));
    },
  });
  return new Response(stream, { status: 200, headers: { "Content-Type": "application/json" } });
}

const said = (body: string, bytes: number): Response => new Response(body, { status: 200, headers: { "Content-Type": "application/json", "Content-Length": String(bytes) } });

/** Each read, with the path of its answer; the state is read first for the release's own node. */
const READS: Readonly<Record<string, readonly [string, (operator: Curator) => Promise<Outcome>]>> = {
  datasets: ["/operator/datasets", (operator) => operator.datasets()],
  dataset: ["/operator/datasets/d", (operator) => operator.dataset("d")],
  queue: ["/operator/datasets/d/queue", (operator) => operator.queue("d")],
  queueAt: [
    "/operator/datasets/d/queue",
    async (operator) => {
      const state = await operator.dataset("d");
      const labels = state.kind === "answer" ? (state.body as { readonly labels: readonly JsonOut[] }).labels : [];
      return operator.queueAt(labels[labels.length - 1] ?? null);
    },
  ],
};

async function outcome(name: string, made: (body: string) => Response): Promise<Outcome> {
  vi.resetModules();
  const [at, read] = READS[name] ?? ["", () => Promise.reject(new Error(`no read ${name}`))];
  vi.stubGlobal("fetch", (url: string) =>
    Promise.resolve(
      url === "/operator/csrf" ? said(JSON.stringify({ csrf: CSRF }), 53) : name === "queueAt" && url === "/operator/datasets/d" ? new Response(STATE, { status: 200, headers: { "Content-Type": "application/json" } }) : made(bodyAt(at)),
    ),
  );
  const { operator } = await import("../../src/api/operator");
  await operator.unlock(TOKEN, "Ada");
  return read(operator);
}

describe("the operator queue's cap, against every other read's", () => {
  it.each([
    ["datasets", 8 * MiB],
    ["dataset", 8 * MiB],
    ["queue", 9 * MiB],
    ["queueAt", 9 * MiB],
  ])("%s is read to %i bytes and no further, counted as it arrives and by its Content-Length", async (name, cap) => {
    expect(await outcome(name, (body) => padded(body, cap))).toMatchObject({ kind: "answer", status: 200 });
    expect(await outcome(name, (body) => padded(body, cap + 1))).toEqual({ kind: "unknown", reason: "tooLarge" });
    expect(await outcome(name, (body) => said(body, cap))).toMatchObject({ kind: "answer" });
    expect(await outcome(name, (body) => said(body, cap + 1))).toEqual({ kind: "unknown", reason: "tooLarge" });
  });

  it("a queue of two MiB more than the public cap is not one the server sends, and is refused", async () => {
    expect(await outcome("queue", (body) => padded(body, 10 * MiB))).toEqual({ kind: "unknown", reason: "tooLarge" });
  });
});
