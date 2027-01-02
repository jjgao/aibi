/**
 * After a lock nothing holds an operator's answer (D462, R97): `operator-gc.cases.tsx`, run by a Vitest of
 * its own (`operator-gc.config.ts`) in a process started with `--expose-gc`, which no process can be given
 * later; this test reads its report, each case by its name.
 *
 * Mutants: a module variable of the screens that keeps the last answer, or the last release, or the last
 * node that was focused; the shell
 * keeping its children on a lock; the store of fates keeping a live one, its readings or its ends past the
 * lock, the ends alone where the fate was dismissed before it (D464); the client keeping a session, a
 * node of one or its clock's marks past the lock (D465); the queue of calls keeping its settled stores, or a dropped one;
 * the read seam, the client or the form keeping a typed text or its evidence (D483).
 */
import { execFile } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import os from "node:os";
import path from "node:path";

import { expect, it } from "vitest";

const WEB = path.join(import.meta.dirname, "../..");

const CASES = [
  ...["list", "dataset", "queue", "queue as of a release", "a queue's later entries", "what the draft changes", "what the draft holds", "a descriptor of the draft"].flatMap((place) => [`${place}, read: nothing of an answer is held`, `${place}, with a read pending: nothing of an answer is held`]),
  ...["that is asked for", "being sent", "done", "refused", "of one no longer open", "refused for its CSRF token", "of which nothing is known"].map((state) => `a rejection ${state}: nothing of it is held`),
  ...["done", "refused", "of one no longer open", "refused for its CSRF token", "of which nothing is known"].map((state) => `a rejection ${state}, dismissed: nothing of it is held`),
  ...["a take-over", "a discard", "an opening", "a withdrawal", "an accept", "an edit"].flatMap((write) => ["that is asked for", "being sent", "done", "refused", "of one no longer open", "refused for its CSRF token", "of which nothing is known"].map((state) => `${write} ${state}: nothing of it is held`)),
  ...["left", "left, with what it would change", "locked", "locked, with what it would change", "made, and its form left"].map((name) => `a typed text and its evidence, ${name}: neither is anywhere in the heap`),
  "control: an answer kept in a module's variable is held, all of it",
  "control: a heading that took the focus, kept, is held, and let go is gone",
  "control: one release kept is held with its decoded node, and nothing else",
];

interface Report {
  readonly testResults: readonly { readonly assertionResults: readonly { readonly title: string; readonly status: string; readonly failureMessages: readonly string[] }[] }[];
}

/** The run's report, written to a directory of its own; with no report, its last output. */
async function run(): Promise<Report & { readonly said: string }> {
  const scratch = mkdtempSync(path.join(os.tmpdir(), "aibi-operator-gc-"));
  const output = path.join(scratch, "report.json");
  const argv = [path.join(WEB, "node_modules/vitest/vitest.mjs"), "run", "--config", "tests/unit/operator-gc.config.ts", "--reporter=json", `--outputFile=${output}`];
  // Another Vitest's variables and options are not the child's.
  const env = Object.fromEntries(Object.entries(process.env).filter(([name]) => name !== "NODE_OPTIONS" && !name.startsWith("VITEST")));
  try {
    const said = await new Promise<string>((resolve) => {
      execFile(process.execPath, argv, { cwd: WEB, env, timeout: 240_000 }, (_error, stdout, stderr) => {
        resolve(`${stdout}${stderr}`.slice(-2000));
      });
    });
    return { ...(existsSync(output) ? (JSON.parse(readFileSync(output, "utf8")) as Report) : { testResults: [] }), said };
  } finally {
    rmSync(scratch, { recursive: true, force: true });
  }
}

it("after a lock nothing holds an operator's answer: every case, in a process that can force a collection", async () => {
  const report = await run();
  const ran = report.testResults.flatMap(({ assertionResults }) => assertionResults);
  expect(ran.filter(({ status }) => status !== "passed").map(({ title, failureMessages }) => `${title}: ${failureMessages.join(" ").slice(0, 300)}`)).toEqual([]);
  expect(ran.map(({ title }) => title), report.said).toEqual(CASES);
}, 260_000); // 71 cases, a collection or more in each: over a minute alone, more on a loaded machine
