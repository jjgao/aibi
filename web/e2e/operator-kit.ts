/**
 * What the operator matrix's specs share (D423): entering the token as a person would, but by
 * `locator.evaluate` (Playwright 1.63 titles a `fill`, `type` or `insertText` step with the value
 * typed, and CI uploads the report); driving the end-to-end harness; recording what the page sent
 * (`request.postData()` is the oracle for a body); and counting secrets where none may be (a count,
 * never the value, so that a failing assertion prints no secret).
 */
import type { APIRequestContext, APIResponse, BrowserContext, Locator, Page, Request } from "@playwright/test";

import { expect, type Watcher } from "./fixtures";
import type { Hostile } from "./marks";
import { curatorToken, remember } from "./servers";

export const SHELL = {
  start: "Enter your name and the curator token to begin.",
  forgotten: "The token is forgotten. Enter it again to go on.",
  idle: "Locked after ten minutes without input. Enter the token again to go on.",
  token: "The server refused the token. Enter it again to go on.",
  failures: "Too many refused tokens from this address. Wait a minute, then enter the token again.",
  page: "Locked when the page was left. Enter the token again to go on.",
  restored: "Locked: the page was restored from the browser's cache. Enter the token again to go on.",
  unlocked: "Unlocked. The token is held by this page alone, until you forget it, leave the page or stop for ten minutes.",
} as const;

export const IDLE_LIMIT_MS = 10 * 60 * 1000;

/** A token in the curator token's form that is not the configured one. */
export const WRONG_TOKEN = `aibi_${"Wr0ng-".repeat(7)}X`;

export function status(page: Page): Locator {
  return page.locator('section[aria-label="token"] [role="status"]');
}

/** Enter a name and a token and press Unlock: the name by `fill` (no secret), the token by
 * `evaluate`, its argument never rendered in a step's title; the field's `value` attribute is
 * checked while it holds the token. */
export async function unlock(page: Page, token: string, name = "e2e operator"): Promise<void> {
  await page.locator('input[name="operator"]').fill(name);
  const field = page.locator('input[name="token"]');
  await field.evaluate((element, value) => {
    if (element instanceof HTMLInputElement) {
      element.value = value;
    }
  }, token);
  expect(await field.evaluate((element) => element.hasAttribute("value")), "the token field's value attribute while it holds the token").toBe(false);
  await page.getByRole("button", { name: "Unlock" }).click();
}

/** The shell's words of an unlocked page, and the operator screens' first read ended: every unlock mounts
 * them, and they read the datasets once (D462), so a test that counts, holds or aborts a request
 * of `/operator/datasets` waits for that one first. The read must have answered, with what `holds` says
 * the server's list holds: `expectOperator` lets the browser abandon it (a page that closes does), so a
 * failed one would pass unseen otherwise. */
export async function unlocked(page: Page, holds: "datasets" | "no dataset" = "datasets"): Promise<void> {
  await expect(status(page)).toHaveText(SHELL.unlocked);
  await expect(page.locator('section[aria-label="datasets"]')).toHaveCount(1);
  await expect(page.locator('section[aria-label="datasets"]')).not.toContainText("Reading…");
  await expect(page.locator(holds === "datasets" ? 'section[aria-label="datasets"] .dataset' : 'section[aria-label="datasets"] .state:text-is("No dataset.")').first()).toBeVisible();
}

/** The paths of the operator's reads the screens make. */
export const PATHS = { datasets: "/operator/datasets", dataset_state: "/operator/datasets/queued", queue: "/operator/datasets/queued/queue", replaces: "/operator/datasets/queued/replaces" } as const;

/** The reads of an open session's draft, each asked for by its draft: the path of each, and the button that leads to it from
 * the dataset's page (a descriptor's from the list of what the draft holds, D480). */
const OF_A_DRAFT = {
  session_changes: [/\/operator\/datasets\/queued\/session\/changes\?draft=/u, "What the draft changes"],
  session_descriptors: [/\/operator\/datasets\/queued\/session\/descriptors\?draft=/u, "What the draft holds"],
  session_descriptor: [/\/operator\/datasets\/queued\/session\/descriptors\/items\?draft=/u, "Open items"],
} as const;

/** The reads whose screens the tests of marks and of what is seen walk. */
export const SCREENED = ["datasets", "dataset_state", "queue", "session_changes", "session_descriptors", "session_descriptor"] as const;

/** Unlock the page and go to the screen of a read whose answer is `made`'s, of this status. The document, its
 * policy, its styles and the way to the screen are the real server's. What the draft changes and what it holds are shown only where the
 * answer names what was asked for (D480): those members alone are not `made`'s. */
export async function injected(page: Page, origin: string, read: (typeof SCREENED)[number], made: Hostile, status = 200): Promise<Locator> {
  const digest = `sha256:${"0".repeat(64)}`;
  const asked = read === "session_changes" || read === "session_descriptors" ? { dataset: "queued", draft: digest } : read === "session_descriptor" ? { dataset: "queued", draft: digest, descriptor: "items" } : {};
  const headers = { "Content-Type": "application/json", "Cache-Control": "no-store" };
  const answer = async (): Promise<void> => {
    const at = read in OF_A_DRAFT ? OF_A_DRAFT[read as keyof typeof OF_A_DRAFT][0] : `${origin}${PATHS[read as keyof typeof PATHS]}`;
    await page.route(at, (route) => route.fulfill({ status, headers, body: Object.keys(asked).length === 0 ? made.body : JSON.stringify({ ...(JSON.parse(made.body) as object), ...asked }) }));
  };
  if (read === "datasets") {
    await answer();
  }
  await page.goto(`${origin}/curate`);
  await unlock(page, curatorToken());
  await unlocked(page);
  if (read !== "datasets") {
    await page.getByRole("button", { name: "Open queued", exact: true }).click();
    const dataset = page.locator('section[aria-label="dataset"]');
    await expect(dataset.locator(".release")).toHaveCount(1);
    await answer();
    if (read in OF_A_DRAFT) {
      // An open session, whose draft the listing is asked for by: the rest of the state is the server's own.
      await page.route(`${origin}${PATHS.dataset_state}`, async (route) => {
        const answered = await route.fetch();
        await route.fulfill({ response: answered, json: { ...((await answered.json()) as object), session: { session: 1, base: digest, draft: digest, opened_by: "operator:e2e" } } });
      });
      await dataset.getByRole("button", { name: "Read again", exact: true }).click();
    }
    if (read === "session_descriptor") {
      await page.route(OF_A_DRAFT.session_descriptors[0], (route) => route.fulfill({ headers, json: { dataset: "queued", session: 1, draft: digest, total: 1, descriptors: [{ descriptor: "items", kind: "table", label: "Items" }] } }));
      await dataset.getByRole("button", { name: OF_A_DRAFT.session_descriptors[1], exact: true }).click();
    }
    await page.getByRole("button", { name: read === "queue" ? "Queue" : read in OF_A_DRAFT ? OF_A_DRAFT[read as keyof typeof OF_A_DRAFT][1] : "Read again", exact: true }).click();
  }
  await expect(page.locator(".curation").filter({ hasText: /\[\d+\] / })).toHaveCount(1);
  return page.locator(".curation");
}

export interface Shown {
  readonly kind: string;
  readonly status: string;
  readonly codes: string;
  readonly reason: string;
  readonly what: string;
  /** Why a write was not made or not sent. */
  readonly why: string;
  readonly holds: string;
  readonly decoded: string;
}

/** Run one of the harness's operations over its fields, and read the outcome it wrote. `input`
 * says how its button is pressed: `trusted`, a click as a person makes it (a trusted pointer
 * event, which is activity for the idle lock), or `script`, the page's own `click()` (an event
 * that is no activity), for the tests of what is and is not activity. */
export async function run(
  page: Page,
  operation: string,
  fields: { dataset?: string; manifest?: string; descriptor?: string } = {},
  input: "trusted" | "script" = "trusted",
): Promise<Shown> {
  const output = page.locator('output[aria-label="outcome"]');
  const before = Number(await output.getAttribute("data-runs"));
  for (const [name, value] of Object.entries(fields)) {
    await page.locator(`input[aria-label="${name}"]`).fill(value);
  }
  const button = page.getByRole("button", { name: operation, exact: true });
  if (input === "trusted") {
    await button.click();
  } else {
    await button.evaluate((element) => {
      if (element instanceof HTMLElement) {
        element.click();
      }
    });
  }
  await expect(output).toHaveAttribute("data-runs", String(before + 1));
  const read = async (name: string): Promise<string> => (await output.getAttribute(`data-${name}`)) ?? "";
  return {
    kind: await read("kind"),
    status: await read("status"),
    codes: await read("codes"),
    reason: await read("reason"),
    what: await read("what"),
    why: await read("why"),
    holds: await read("holds"),
    decoded: await read("decoded"),
  };
}

/** Whether the page's client holds the open session of the dataset last asked for, read from its state now
 * (D465): `yes` or `no`. */
export async function held(page: Page): Promise<string> {
  const found = await run(page, "held");
  expect(found.kind).toBe("held");
  return found.holds;
}

/** Expect the browser to abandon a read of a draft, or a question what an edit or an accept would change, as it may any
 * operator answer (`expectOperator`): most name the draft they are of, which no test knows before. */
export function listings(watcher: Watcher, context: BrowserContext): void {
  context.on("request", (request) => {
    if (/^\/operator\/datasets\/[a-z0-9_]+\/session\/(?:changes|preview|descriptors(?:\/[^/]+)?|proposals\/[0-9]+)$/u.test(new URL(request.url()).pathname)) {
      watcher.expect(request.url(), "failed");
    }
  });
}

export interface Recorded {
  readonly url: string;
  readonly method: string;
  readonly headers: Readonly<Record<string, string>>;
  readonly body: string | null;
}

/** Record every request the context's pages send, with all its headers and its body. */
export function record(context: BrowserContext): { all: () => Promise<Recorded[]> } {
  const pending: Promise<Recorded>[] = [];
  const take = (request: Request): void => {
    pending.push(request.allHeaders().then((headers) => ({ url: request.url(), method: request.method(), headers, body: request.postData() })));
  };
  context.on("request", take);
  return { all: () => Promise.all(pending) };
}

const CREDENTIALS = ["authorization", "aibi-operator", "aibi-csrf"];

/** Every request that carries a credential goes to this origin's `/operator/`, the token as
 * `Authorization: Bearer` exactly; the CSRF tokens and handles seen are remembered for the
 * report's scan, and each handle stands only in the body of a change, a publish or a discard. Every request to
 * it but a `GET` has an attempt id, and no two the same (D477). The failures are counts. */
export function checkCredentials(records: readonly Recorded[], origin: string, token: string): void {
  let elsewhere = 0;
  let wrongBearer = 0;
  let handlesOutOfPlace = 0;
  const handles = new Set<string>();
  for (const request of records) {
    const url = new URL(request.url);
    const credentialed = CREDENTIALS.some((name) => name in request.headers);
    if (credentialed && (url.origin !== origin || !url.pathname.startsWith("/operator/"))) {
      elsewhere += 1;
    }
    const authorization = request.headers["authorization"];
    if (authorization !== undefined && authorization !== `Bearer ${token}`) {
      wrongBearer += 1;
    }
    const csrf = request.headers["aibi-csrf"];
    if (csrf !== undefined) {
      remember(csrf);
    }
    for (const found of (request.body ?? "").matchAll(/ses_[A-Za-z0-9_-]{43}/gu)) {
      handles.add(found[0]);
    }
  }
  remember(...handles);
  for (const request of records) {
    const pathname = new URL(request.url).pathname;
    const inBody = /\/session\/(?:change|publish|discard)$/u.test(pathname);
    for (const handle of handles) {
      const outside = [request.url, ...Object.values(request.headers)].filter((text) => text.includes(handle)).length;
      const body = (request.body ?? "").includes(handle) ? 1 : 0;
      handlesOutOfPlace += outside + (inBody ? 0 : body);
    }
    if (/ses_[A-Za-z0-9_-]{43}/u.test(request.url)) {
      handlesOutOfPlace += 1;
    }
  }
  // Every write names an attempt of its own, but an upload, whose repeat stores the same bytes under the same name.
  const posts = records.filter(({ url, method }) => method !== "GET" && new URL(url).pathname.startsWith("/operator/"));
  const uploads = posts.filter(({ url }) => new URL(url).pathname.endsWith("/uploads"));
  expect(uploads.filter(({ headers }) => "aibi-attempt" in headers).length, "uploads with an attempt id").toBe(0);
  const writes = posts.filter((one) => !uploads.includes(one));
  const attempts = writes.flatMap(({ headers }) => headers["aibi-attempt"] ?? []).filter((id) => /^[A-Za-z0-9_-]{43}$/u.test(id));
  expect([attempts.length, new Set(attempts).size], "writes with an attempt id, and ids").toEqual([writes.length, writes.length]);
  expect(elsewhere, "requests with a credential sent anywhere but this origin's /operator/").toBe(0);
  expect(wrongBearer, "Authorization headers that are not the token as Bearer").toBe(0);
  expect(handlesOutOfPlace, "handles outside the bodies of change, publish and discard").toBe(0);
}

/** How many times the secrets stand in the texts. */
export function occurrences(texts: readonly string[], secrets: readonly string[]): number {
  return texts.reduce((sum, text) => sum + secrets.reduce((inner, secret) => inner + (secret === "" ? 0 : text.split(secret).length - 1), 0), 0);
}

/** The places a page could keep or show a secret: its markup, every field's value, storage,
 * cookies, the databases, the origin private file system (every file's name and content), the Cache
 * API (every cache's name, request and response), its address, its history and its window's name.
 * `stored` counts what is kept at all. */
export async function pageTexts(page: Page): Promise<{ texts: string[]; stored: number }> {
  const found = await page.evaluate(async () => {
    const texts = [document.documentElement.outerHTML, window.location.href, JSON.stringify(window.history.state), window.name, document.cookie, document.title];
    for (const input of document.querySelectorAll("input")) {
      texts.push(input.value);
    }
    const stores = [window.localStorage, window.sessionStorage];
    for (const store of stores) {
      for (let index = 0; index < store.length; index += 1) {
        const key = store.key(index) ?? "";
        texts.push(key, store.getItem(key) ?? "");
      }
    }
    const databases = await window.indexedDB.databases();
    // The origin private file system: the tree under its root, each name and each file's content.
    let files = 0;
    const walk = async (directory: FileSystemDirectoryHandle, path: string): Promise<void> => {
      // (`entries` is in the DOM's async-iterable typings, which the package's libraries do not name.)
      const listed = (directory as unknown as { entries(): AsyncIterable<[string, FileSystemHandle]> }).entries();
      for await (const [name, handle] of listed) {
        files += 1;
        texts.push(`${path}${name}`);
        if (handle instanceof FileSystemFileHandle) {
          texts.push(await (await handle.getFile()).text());
        } else if (handle instanceof FileSystemDirectoryHandle) {
          await walk(handle, `${path}${name}/`);
        }
      }
    };
    await walk(await navigator.storage.getDirectory(), "/");
    // The Cache API: each cache's name, and each entry's request (URL, headers) and response (headers,
    // body, read through its stream: the client seals the page's `Response.text()`, D419).
    const bodyOf = async (response: Response): Promise<string> => {
      const reader = response.body?.getReader();
      const decoder = new TextDecoder();
      let text = "";
      for (let read = await reader?.read(); read !== undefined && !read.done; read = await reader?.read()) {
        text += decoder.decode(read.value, { stream: true });
      }
      return text + decoder.decode();
    };
    let cached = 0;
    for (const name of await caches.keys()) {
      texts.push(name);
      const cache = await caches.open(name);
      for (const request of await cache.keys()) {
        cached += 1;
        texts.push(request.url, JSON.stringify([...request.headers]));
        const response = await cache.match(request);
        if (response !== undefined) {
          texts.push(JSON.stringify([...response.headers]), await bodyOf(response));
        }
      }
    }
    return { texts, stored: stores.reduce((sum, store) => sum + store.length, 0) + databases.length + files + cached + (document.cookie === "" ? 0 : 1) };
  });
  const cookies = await page.context().cookies();
  return { texts: [...found.texts, JSON.stringify(cookies)], stored: found.stored + cookies.length };
}

/** A text with every credential in it replaced: an `Authorization: Bearer` value, an `Aibi-CSRF`
 * value, any token's or handle's shape, and each of `secrets`. Playwright's `APIRequestContext`
 * errors carry a call log with the request's headers (1.63), `Authorization` among them. */
export function redacted(text: string, secrets: readonly string[] = []): string {
  let found = text
    .replace(/(authorization:\s*bearer\s+)\S+/giu, "$1[redacted]")
    .replace(/(aibi-csrf:\s*)\S+/giu, "$1[redacted]")
    .replace(/(?<![A-Za-z0-9_-])(?:aibi|ses)_[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])/gu, "[redacted]");
  for (const secret of secrets) {
    if (secret !== "") {
      found = found.replaceAll(secret, "[redacted]");
    }
  }
  return found;
}

/** The options of a Playwright API request. */
type ApiOptions = NonNullable<Parameters<APIRequestContext["fetch"]>[1]>;

/** A request of the matrix's own through Playwright's API context (the CLI's stand-in, a client
 * that is no browser): a failure is rethrown with its message and its stack redacted (the call
 * log holds the `Authorization` header). Each has a connection of its own, closed after the answer:
 * the tests' workers share one address and so the server's cap on its idle connections (D254), and
 * a request on a kept one that the server is closing fails with a reset. Every such call goes
 * through here. */
export async function api(request: APIRequestContext, method: "GET" | "POST", url: string, options: ApiOptions = {}): Promise<APIResponse> {
  try {
    return await request.fetch(url, { ...options, method, headers: { ...options.headers, connection: "close" } });
  } catch (error) {
    const failure = new Error(redacted(error instanceof Error ? error.message : "the request failed"));
    failure.name = error instanceof Error ? error.name : "Error";
    failure.stack = redacted(error instanceof Error ? (error.stack ?? "") : "");
    throw failure;
  }
}

/** No secret in the page, its storage, its console, and nothing stored at all; the address is
 * the fixed path and the history holds no state. */
export async function noSecrets(page: Page, consoled: readonly string[], secrets: readonly string[]): Promise<void> {
  const { texts, stored } = await pageTexts(page);
  expect(occurrences(texts, secrets), "secrets in the page").toBe(0);
  expect(occurrences(consoled, secrets), "secrets in the console").toBe(0);
  expect(stored, "things stored by the page").toBe(0);
  expect(new URL(page.url()).pathname, "the address").toBe("/curate");
  expect(new URL(page.url()).search + new URL(page.url()).hash, "the address's query and fragment").toBe("");
  expect(await page.evaluate(() => window.history.state === null), "the history entry's state is null").toBe(true);
}

/** The console's texts of a page, as they come. */
export function consoleOf(page: Page): string[] {
  const texts: string[] = [];
  page.on("console", (message) => texts.push(message.text()));
  return texts;
}

/** Tell the watcher what the operator matrix expects: each refusal by URL and status, and a
 * `requestfailed` for each operator URL (Chromium 141 reports a share of `/operator/` answers it
 * delivered in full, 200s among them, as `net::ERR_ABORTED` to Playwright, D423; the page's
 * `fetch` resolved and read each body, which the outcome shows, but a 401's, which the client gives up
 * unread). The two requests every unlock makes,
 * the CSRF token's and the screens' first read, are among them. */
export function expectOperator(watcher: Watcher, origin: string, refusals: readonly (readonly [string, number])[], paths: readonly string[]): void {
  for (const [route, code] of refusals) {
    watcher.expect(`${origin}${route}`, code);
  }
  for (const route of new Set([...paths, ...refusals.map(([found]) => found), "/operator/csrf", "/operator/datasets"])) {
    watcher.expect(`${origin}${route}`, "failed");
  }
}
