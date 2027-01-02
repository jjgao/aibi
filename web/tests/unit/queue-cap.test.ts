/**
 * The operator's curation queue has a response cap of its own (D462, D419), on both sides of it and
 * on that operation alone. The server fills a queue with 8 MiB of its items' JSON, which its body's
 * separators and envelope stand on top of (`server/tests/core/store/test_queue_envelope.py`); every
 * other answer keeps the client's 8 MiB. Whitespace after a value is JSON, so a body of any length is
 * made of the server's own answer. The numbers are written here, not read from the client.
 *
 * Mutants: the queue's cap at 8 MiB; 9 MiB for every operation; for the queue's own read and not the
 * queue as of a release; for every operation whose name says `queue` (the public tool's too); one byte more
 * or less; the check of `Content-Length` alone, or the count alone.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { afterEach, describe, expect, it, vi } from "vitest";

import { exchange } from "../../src/api/client";
import type { Curator, Outcome } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";
import { type OperationId, type Route, route } from "../../src/api/route";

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

  it("is that operation's alone, of every one the document has, public and operator", async () => {
    // The document's operations, by the client's own type of them: one left out does not compile.
    const operations = Object.keys({
      health: true, count_cohort: true, curation_queue: true, describe_column: true, describe_dataset: true, explain: true, list_analyses: true,
      list_leaf_kinds: true, propose_descriptor: true, run_analysis: true, search_catalog: true, validate_document: true, csrf: true, datasets: true,
      dataset_state: true, descriptor: true, erase_dataset: true, import_dataset: true, reject_all: true, reject: true, proposers: true, queue: true,
      reimport: true, replaces: true, change: true, discard: true, open_session: true, session_changes: true, session_descriptors: true, session_descriptor: true, accept_preview: true, edits_preview: true, publish: true, take_over: true, upload: true, withdraw: true, withdraw_preview: true, issuance: true, prune: true,
    } satisfies Record<OperationId, true>) as OperationId[];
    const document = JSON.parse(readFileSync(path.join(import.meta.dirname, "../../../schemas/openapi.json"), "utf8")) as { paths: Record<string, Record<string, { operationId?: string }>> };
    expect([...operations].sort()).toEqual(Object.values(document.paths).flatMap((methods) => Object.values(methods).flatMap(({ operationId }) => operationId ?? [])).sort());
    const read = async (operation: OperationId, bytes: number): Promise<string> => {
      vi.stubGlobal("fetch", () => Promise.resolve(said("{}", bytes)));
      // Typed as an operation without a body: what is read of the answer is asked alone.
      return exchange(route(operation, "GET", "/api/x") as Route<"health">).then(
        () => "read",
        (error: unknown) => (error instanceof Error ? error.message : "no error"),
      );
    };
    for (const operation of operations) {
      const caps = operation === "queue" ? [9 * MiB, 9 * MiB + 1] : [8 * MiB, 8 * MiB + 1];
      expect([await read(operation, caps[0] ?? 0), await read(operation, caps[1] ?? 0)], operation).toEqual(["read", expect.stringContaining("larger than this client reads")]);
    }
  });
});
