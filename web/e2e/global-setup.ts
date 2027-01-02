/**
 * Start what the matrix needs, and give back how to stop it: the real `aibi-server` (the
 * server's own virtual environment, `server/.venv`, which `uv sync` makes) serving each built
 * bundle (`dist/` and `dist-e2e/`, built before) on a free loopback port, with a temporary
 * configuration whose rates are raised so that reloads meet no limit (`token_failures` and `proposals` too: the
 * matrix spends it, D423); and another site's pages on another port. For the operator matrix
 * (D423): each main server holds the datasets `DATASETS` (the lending library and small CSV
 * datasets, one for each test that opens a session, since tests run in parallel; the orchard and
 * the hostile headers and a hostile file name for the catalogue and dataset screens, D431 and
 * D440), imported
 * through the operator router; a server of each bundle keeps the default `token_failures` limit
 * (`limits`), two of each have an operator's rate that a test uses up (`cuts`, D477), one has a single place for uploads and
 * imports, which a test takes (`full`, D473; every other has more than all the workers can take, `PLACES`), one is `accept.spec.ts`'s own (`previews`)
 * and one each `edit.spec.ts`'s (`edits`) and `typed.spec.ts`'s (`typed`), since a server works out one preview at a time (D466, D471), and one more end-to-end server is
 * there to be killed (`mortal`), as is one of the production build under each write (`falls`, D464, D465,
 * D467), and of the end-to-end one under each request of an
 * import (`importing`, D473). Each server is
 * started, and stopped, by its own PID.
 *
 * **The curator token** `aibi-server new-token` makes is never printed: its hash goes into each
 * configuration, and the token into a file of mode 0600 in a directory of its own (mode 0700),
 * which the tests read (`servers.ts`'s `curatorToken`) and the report's scan
 * (`scan-reporter.ts`) reads after the run, then removes; without that reporter, the teardown
 * removes it.
 */
import { spawn, spawnSync, type ChildProcess } from "node:child_process";
import { randomBytes } from "node:crypto";
import { closeSync, cpSync, mkdirSync, mkdtempSync, openSync, rmSync, writeFileSync } from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";

import type { FullConfig } from "@playwright/test";

import { otherOrigin } from "./other-origin";
import { guardRun } from "./run-guard.mjs";
import { type Bundle, type Cuts, type Falls, type FallsImporting, IMPORT_BYTES, PLACES, PLACES_OF_ONE, SCANNING_VARIABLE, type Served, SERVERS_VARIABLE, type Servers } from "./servers";

const WEB = path.join(import.meta.dirname, "..");
const SERVER = path.join(WEB, "..", "server");
const EXECUTABLE = path.join(SERVER, ".venv", "bin", "aibi-server");
const BUNDLES: Record<Bundle, string> = { prod: path.join(WEB, "dist"), e2e: path.join(WEB, "dist-e2e") };
const RATE = "{ per_minute = 60000, burst = 10000 }";
const FIXTURES = path.join(WEB, "..", "fixtures");

/** The datasets each main server holds: the lending library (`fixtures/library`, without its
 * formats and README), a small CSV dataset for each test that opens a session, and, for the
 * catalogue and dataset screens (D431), the orchard (`fixtures/orchard`) and the hostile headers
 * (`fixtures/hostile`, with a second file made here: a hostile file name, a table's label, D440),
 * and, for the result screen (D435), the hostile values (`fixtures/hostile_values`), each without
 * its README; for the operator screens (D462), a dataset that is given proposals one whose only
 * release is withdrawn, one whose proposals are rejected (D464), one whose sessions are taken over and
 * discarded (D465), one whose sessions are opened and given proposals (D467), and one whose drafts are published (D479). */
export const DATASETS = ["library", "flow", "tabs", "conflict", "withdrawn", "takeover", "proposals", "orchard", "hostile", "hostile_values", "queued", "gone", "rejects", "sessions", "accepts", "publishes"] as const;

/** The dataset that each server a test kills holds. */
const FALLS: Readonly<Record<Falls, string>> = { reject: "rejects", take_over: "sessions", discard: "sessions", open: "accepts", accept: "accepts", publish: "publishes" };

/** The datasets copied from a directory of `fixtures/` of the same name. */
const COPIED: ReadonlySet<string> = new Set(["library", "orchard", "hostile", "hostile_values"]);

/** What was picked of which bed, and each bed's plan (D487): a file each, whose rows bear the keys that `edit.spec.ts` gives
 * them. */
const numbered = (row: (n: number) => string): string => Array.from({ length: 6 }, (_, n) => row(n + 1)).join("");
const BEDS: Readonly<Record<string, string>> = {
  "plans.csv": `plan_id,drawn\n${numbered((n) => `b${String(n)},${String(2000 + n)}\n`)}`,
  "beds.csv": `bed_id,soil\n${numbered((n) => `b${String(n)},${n % 2 === 0 ? "clay" : "sand"}\n`)}`,
  "picks.csv": `bed_id,kind,weight\n${["pear", "plum", "fig"].map((kind) => numbered((n) => `b${String(n)},${kind},${String(n)}\n`)).join("")}`,
};

/** The second file of the hostile dataset, written into its copy and not tracked (`<` and `>` are
 * reserved on Windows, where git cannot check such a path out, and the override makes a file list
 * show another name): its name without the suffix, markup and a right-to-left override, is its
 * table's label (D440); its bytes are `test_web_fixtures.py`'s `HOSTILE_FILE_BYTES`. */
const HOSTILE_FILE = { name: "<b>\u202egpj.csv", content: "id\n1\n" };

async function freePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const probe = net.createServer();
    probe.once("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const address = probe.address();
      probe.close(() => {
        if (address === null || typeof address === "string") {
          reject(new Error("no port"));
        } else {
          resolve(address.port);
        }
      });
    });
  });
}

/** A fresh curator token and its hash, read from `aibi-server new-token`'s output, which is
 * never shown. */
function newToken(): { token: string; hash: string } {
  const run = spawnSync(EXECUTABLE, ["new-token"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] });
  const hash = /^token_hash = "(sha256:[0-9a-f]{64})"$/mu.exec(run.stdout)?.[1];
  const token = /(?<![A-Za-z0-9_-])(aibi_[A-Za-z0-9_-]{43})(?![A-Za-z0-9_-])/u.exec(run.stdout)?.[1];
  if (run.status !== 0 || hash === undefined || token === undefined) {
    throw new Error(`aibi-server new-token failed (exit ${String(run.status)}); its output is not shown`);
  }
  return { token, hash };
}

/** The rates a server raises: every class; every class but the operator's and the token
 * failures' (a `limits` server); or every class, with an operator's rate of one a second after the first 100
 * (a `cuts` server). */
type Rates = "raised" | "limits" | "slow";

/** What a server takes of files: the most bytes of one, where it is not the server's own default, and how many at once. */
interface Imports {
  readonly importBytes?: number;
  readonly places: number;
}

function configuration(scratch: string, name: string, bundle: Bundle, port: number, hash: string, rates: Rates, { importBytes, places }: Imports): string {
  const data = path.join(scratch, name, "data");
  const imports = path.join(scratch, name, "imports");
  mkdirSync(data, { recursive: true });
  mkdirSync(imports, { recursive: true });
  const file = path.join(scratch, name, "aibi.toml");
  writeFileSync(
    file,
    [
      "[server]",
      'bind = "127.0.0.1"',
      `port = ${String(port)}`,
      `web_bundle = ${JSON.stringify(BUNDLES[bundle])}`,
      "[server.rates]",
      `api = ${RATE}`,
      `page = ${RATE}`,
      `assets = ${RATE}`,
      ...(rates !== "limits" ? [`operator = ${rates === "slow" ? "{ per_minute = 60, burst = 100 }" : RATE}`, `token_failures = ${RATE}`, `proposals = ${RATE}`] : []),
      "[curator]",
      `token_hash = "${hash}"`,
      "[storage]",
      `data = ${JSON.stringify(data)}`,
      `imports = [${JSON.stringify(imports)}]`,
      "[imports]",
      `concurrent = ${String(places)}`,
      ...(importBytes === undefined ? [] : [`import_bytes = ${String(importBytes)}`]),
      "",
    ].join("\n"),
    { mode: 0o600 },
  );
  return file;
}

async function stop(child: ChildProcess): Promise<void> {
  if (child.exitCode !== null || child.signalCode !== null || child.pid === undefined) {
    return;
  }
  const exited = new Promise<void>((resolve) => child.once("exit", () => { resolve(); }));
  process.kill(child.pid, "SIGTERM");
  const late = setTimeout(() => {
    if (child.pid !== undefined && child.exitCode === null) {
      process.kill(child.pid, "SIGKILL");
    }
  }, 15_000);
  await exited;
  clearTimeout(late);
}

async function ready(origin: string, child: ChildProcess, log: string): Promise<void> {
  const deadline = Date.now() + 90_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) {
      throw new Error(`aibi-server exited with ${String(child.exitCode)} before serving; see ${log}`);
    }
    try {
      const answer = await fetch(`${origin}/`);
      if (answer.status === 200) {
        return;
      }
    } catch {
      // not listening yet
    }
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error(`aibi-server did not serve ${origin} in time; see ${log}`);
}

/** The datasets of `DATASETS`, imported into a server through the operator router with the
 * token (Node's `fetch` sends fetch metadata, so it is a browser's request: it fetches the CSRF
 * token first, and names each import's attempt, D477). */
async function importDatasets(origin: string, imports: string, token: string, datasets: readonly string[] = DATASETS): Promise<void> {
  const credentials = { Authorization: `Bearer ${token}`, "Aibi-Operator": "e2e-setup" };
  const csrf = await fetch(`${origin}/operator/csrf`, { headers: credentials });
  const { csrf: key } = (await csrf.json()) as { csrf: string };
  for (const dataset of datasets) {
    const source = path.join(imports, dataset);
    if (COPIED.has(dataset)) {
      cpSync(path.join(FIXTURES, dataset), source, { recursive: true, filter: (from) => !from.endsWith(".md") && path.basename(from) !== "formats" });
      if (dataset === "hostile") {
        writeFileSync(path.join(source, HOSTILE_FILE.name), HOSTILE_FILE.content);
      }
    } else {
      mkdirSync(source);
      for (const [name, text] of Object.entries(dataset === "beds" ? BEDS : { "items.csv": "id,label\n1,a\n2,b\n3,c\n" })) {
        writeFileSync(path.join(source, name), text);
      }
    }
    const answer = await fetch(`${origin}/operator/datasets/${dataset}/import`, {
      method: "POST",
      headers: { ...credentials, "Aibi-CSRF": key, "Aibi-Attempt": randomBytes(32).toString("base64url"), "Content-Type": "application/json" },
      body: JSON.stringify({ source: { path: source } }),
    });
    await answer.body?.cancel();
    if (answer.status !== 200) {
      throw new Error(`importing ${dataset} gave ${String(answer.status)}`);
    }
  }
}

export default async function globalSetup({ workers }: Pick<FullConfig, "workers">): Promise<() => Promise<void>> {
  if (workers * PLACES_OF_ONE > PLACES) {
    throw new Error(`${String(workers)} workers can take more places for imports than a server has, and refuse one another by chance: run ${String(Math.floor(PLACES / PLACES_OF_ONE))} at most`);
  }
  const scratch = mkdtempSync(path.join(os.tmpdir(), "aibi-e2e-"));
  const secrets = mkdtempSync(path.join(os.tmpdir(), "aibi-e2e-secrets-"));
  const children: ChildProcess[] = [];
  const other = otherOrigin();
  const teardown = async (keep = false): Promise<void> => {
    await Promise.all(children.map(stop));
    await new Promise<void>((resolve) => other.close(() => { resolve(); }));
    if (!keep && process.env["AIBI_E2E_KEEP"] === undefined) {
      rmSync(scratch, { recursive: true, force: true });
    }
    if (process.env[SCANNING_VARIABLE] !== "1") {
      rmSync(secrets, { recursive: true, force: true });
    }
  };
  // The secrets directory holds the curator token (mode 0600): `interrupt.mjs` says what an
  // interrupted run leaves behind, which is nothing, and `run-guard.mjs` how a run holds it.
  const run = guardRun({
    scratch,
    secrets,
    children,
    teardown,
    scanning: () => process.env[SCANNING_VARIABLE] === "1",
    keepAsked: () => process.env["AIBI_E2E_KEEP"] !== undefined,
  });
  try {
    const { token, hash } = newToken();
    const tokenFile = path.join(secrets, "token");
    const secretsFile = path.join(secrets, "seen");
    writeFileSync(tokenFile, token, { mode: 0o600 });
    writeFileSync(secretsFile, "", { mode: 0o600 });
    const start = async (name: string, bundle: Bundle, rates: Rates, given: Partial<Imports> = {}): Promise<{ served: { origin: string; dir: string; port: number; db: string }; pid: number }> => {
      const port = await freePort();
      if (run.closing()) {
        throw new Error("The end-to-end setup was interrupted");
      }
      const config = configuration(scratch, name, bundle, port, hash, rates, { places: PLACES, ...given });
      const log = path.join(scratch, name, "serve.log");
      const out = openSync(log, "w");
      const child = spawn(EXECUTABLE, ["serve", "--config", config], { cwd: SERVER, stdio: ["ignore", out, out] });
      closeSync(out);
      children.push(child);
      const origin = `http://127.0.0.1:${String(port)}`;
      await ready(origin, child, log);
      return { served: { origin, dir: BUNDLES[bundle], port, db: path.join(scratch, name, "data", "app.db") }, pid: child.pid ?? 0 };
    };
    const bundles = {} as Record<Bundle, { origin: string; dir: string; port: number; db: string }>;
    const limits = {} as Record<Bundle, { origin: string; dir: string; port: number; db: string }>;
    const cuts = {} as Record<Bundle, Record<Cuts, Served>>;
    const full = {} as Record<Bundle, Served>;
    const previews = {} as Record<Bundle, Served>;
    const edits = {} as Record<Bundle, Served>;
    const typed = {} as Record<Bundle, Served>;
    const withdrawals = {} as Record<Bundle, Served>;
    for (const bundle of ["prod", "e2e"] as const) {
      bundles[bundle] = (await start(bundle, bundle, "raised")).served;
      await importDatasets(bundles[bundle].origin, path.join(scratch, bundle, "imports"), token);
      limits[bundle] = (await start(`${bundle}-limits`, bundle, "limits")).served;
      full[bundle] = (await start(`${bundle}-full`, bundle, "raised", { places: 1 })).served;
      previews[bundle] = (await start(`${bundle}-previews`, bundle, "raised")).served;
      await importDatasets(previews[bundle].origin, path.join(scratch, `${bundle}-previews`, "imports"), token, ["accepts"]);
      edits[bundle] = (await start(`${bundle}-edits`, bundle, "raised")).served;
      await importDatasets(edits[bundle].origin, path.join(scratch, `${bundle}-edits`, "imports"), token, ["amends", "orchard", "beds"]);
      typed[bundle] = (await start(`${bundle}-typed`, bundle, "raised")).served;
      await importDatasets(typed[bundle].origin, path.join(scratch, `${bundle}-typed`, "imports"), token, ["amends"]);
      withdrawals[bundle] = (await start(`${bundle}-withdrawals`, bundle, "raised")).served;
      const through = {} as Record<Cuts, Served>;
      for (const dataset of ["accepts", "publishes", "withdraws"] as const) {
        const name = `${bundle}-cuts-${dataset}`;
        through[dataset] = (await start(name, bundle, "slow")).served;
        await importDatasets(through[dataset].origin, path.join(scratch, name, "imports"), token, [dataset]);
      }
      cuts[bundle] = through;
    }
    const mortal = await start("mortal", "e2e", "raised");
    const falls = {} as Record<Falls, Served & { readonly pid: number }>;
    for (const write of ["reject", "take_over", "discard", "open", "accept", "publish"] as const) {
      const name = `falls-${write}`;
      const fallen = await start(name, "prod", "raised");
      await importDatasets(fallen.served.origin, path.join(scratch, name, "imports"), token, [FALLS[write]]);
      falls[write] = { ...fallen.served, pid: fallen.pid };
    }
    const importing = {} as Record<FallsImporting, Served & { readonly pid: number }>;
    for (const phase of ["uploading", "importing"] as const) {
      const fallen = await start(`importing-${phase}`, "e2e", "raised", { importBytes: IMPORT_BYTES });
      importing[phase] = { ...fallen.served, pid: fallen.pid };
    }
    const otherPort = await freePort();
    await new Promise<void>((resolve) => other.listen(otherPort, "127.0.0.1", () => { resolve(); }));
    const found: Servers = { bundles, limits, mortal: { ...mortal.served, pid: mortal.pid }, falls, importing, cuts, full, previews, edits, typed, withdrawals, otherPort, tokenFile, secretsFile };
    process.env[SERVERS_VARIABLE] = JSON.stringify(found);
  } catch (error) {
    // The error names a serve.log under the scratch directory (the log holds the token's hash,
    // never the token): a failed start keeps it.
    await run.failed();
    throw error;
  }
  return () => run.finish();
}
