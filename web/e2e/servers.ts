/**
 * What `global-setup.ts` started, as the tests read it: the real `aibi-server` serving each
 * built bundle on a loopback port, and a second origin, another site's pages, on another port;
 * for the operator matrix (D423), a server of each bundle with the default `token_failures`
 * limit (`limits`), those reached through a proxy (`cuts`) and one with a single place for imports (`full`), the servers the matrix kills (`mortal`, `falls`, `importing`), and where the curator token is kept (a
 * 0600 file, never in this JSON, never printed).
 */
import { appendFileSync, readFileSync } from "node:fs";

export type Bundle = "prod" | "e2e";

export interface Served {
  readonly origin: string;
  readonly dir: string;
  readonly port: number;
  /** The server's app DB, for a test that reads its audit trail (never written here). */
  readonly db: string;
}

/** The datasets of the servers that tests reach through a proxy: `attempt.spec.ts`, `publish.spec.ts` and `withdraw.spec.ts`. */
export type Cuts = "accepts" | "publishes" | "withdraws";

/** How far an import has come when a test kills its server (D473). */
export type FallsImporting = "uploading" | "importing";

/** The most bytes the servers of `importing` take of a file: a file over it is a small one. */
export const IMPORT_BYTES = 32 * 1024 * 1024;

/** How many uploads and imports each server takes at once, the most the server lets one be configured with (its
 * default is two): a test that gets no place where another test's took them would fail by chance (D474). */
export const PLACES = 20;

/** The most places one worker's test has taken at one time: an import the page gave up, one it sends, one that the browser
 * sends again and one that the test makes itself. */
export const PLACES_OF_ONE = 4;

/** A write whose server a test kills under it. */
export type Falls = "reject" | "take_over" | "discard" | "open" | "accept" | "publish";

export interface Servers {
  /** Each build's server: its origin (`http://127.0.0.1:<port>`) and its bundle directory. */
  readonly bundles: Record<Bundle, Served>;
  /** Each build's server with the default `token_failures` limit (10 a minute, a burst of 10),
   * which one serial test spends: the bucket is per address, and loopback is shared. */
  readonly limits: Record<Bundle, Served>;
  /** The end-to-end build's server that the matrix kills (its process id). */
  readonly mortal: Served & { readonly pid: number };
  /** The production build's servers that the tests of the writes kill (D464, D465, D467, D479), one for each write,
   * each with one dataset: `rejects` for the first, `sessions` for a take-over and a discard, `accepts` for an
   * opening and an accept, `publishes` for a publish. */
  readonly falls: Readonly<Record<Falls, Served & { readonly pid: number }>>;
  /** Each build's servers that tests reach through a proxy (D477), one for each spec file that uses up the operator's
   * rate, which comes back at one request a second: a file that shared its server with another would find it spent. Each
   * holds the one dataset it is named after. */
  readonly cuts: Record<Bundle, Readonly<Record<Cuts, Served>>>;
  /** Each build's server of `accept.spec.ts` alone, with its one dataset: a server works out one preview of an accept at a
   * time (D466), and `operator.spec.ts` asks for them at the same time. */
  readonly previews: Record<Bundle, Served>;
  /** Each build's server of `edit.spec.ts` alone, with its two datasets: what an edit would change is worked out in the same
   * one place (D471, D481). */
  readonly edits: Record<Bundle, Served>;
  /** Each build's server of `typed.spec.ts` alone, for the same reason (D483). */
  readonly typed: Record<Bundle, Served>;
  /** Each build's server of `withdraw.spec.ts` alone, for the same reason (D490): it holds what each test imports. */
  readonly withdrawals: Record<Bundle, Served>;
  /** Each build's server with one place for uploads and imports, which one test takes (D473); it holds no dataset. */
  readonly full: Record<Bundle, Served>;
  /** The end-to-end build's servers that the tests of an import kill, one for each of its two requests (D473): they
   * hold no dataset, and take no file over `IMPORT_BYTES`. */
  readonly importing: Readonly<Record<FallsImporting, Served & { readonly pid: number }>>;
  /** The other site's port; its pages are at `http://localhost:<port>` (another site than
   * `127.0.0.1`) and at `http://127.0.0.1:<port>` (the same site, another origin). */
  readonly otherPort: number;
  /** The file that holds the curator token (mode 0600, in a directory of its own). */
  readonly tokenFile: string;
  /** The file the tests add every secret they saw to (handles, CSRF tokens), one a line, so that
   * the report's scan (`scan-reporter.ts`) looks for each. */
  readonly secretsFile: string;
}

export const SERVERS_VARIABLE = "AIBI_E2E_SERVERS";

/** The scanning reporter's mark: set, the report's scan removes the token's directory after the
 * run, and the teardown leaves it. */
export const SCANNING_VARIABLE = "AIBI_E2E_SCANNING";

export function servers(): Servers {
  const found = process.env[SERVERS_VARIABLE];
  if (found === undefined) {
    throw new Error("The end-to-end servers are not running: run the tests with Playwright's global setup");
  }
  return JSON.parse(found) as Servers;
}

/** The curator token the servers were configured with (never printed). */
export function curatorToken(): string {
  return readFileSync(servers().tokenFile, "utf8");
}

/** Add secrets the test saw to the report scan's list. */
export function remember(...secrets: readonly string[]): void {
  const given = secrets.filter((secret) => secret !== "");
  if (given.length > 0) {
    appendFileSync(servers().secretsFile, given.map((secret) => `${secret}\n`).join(""), { mode: 0o600 });
  }
}
