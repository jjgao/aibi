/**
 * An import (D473): the upload of a file and the import made of it, by the client's two members and as the write
 * seam's one write. What is sent, byte for byte; what each answer makes of it; how far it had come when it ended.
 *
 * - **Sent.** Every request an import makes, whole: its URL, its headers and its body, over names a person's file can
 *   have, against what this file writes out from the document's routes. The body of an upload is the `File` itself.
 * - **Answers.** Every status 200 to 599 by fourteen kinds of body, at each of the two requests, against a table of this
 *   file (`TABLE`) that reads nothing of `verdict.ts`: what the write is told as, and whether the server's refusals and
 *   its Retry-After are shown with it.
 * - **Orders.** Every order of eight steps, six long after the import was sent, against a small model of this file:
 *   with a server whose request ends at a lock and one that answers late all the same. And a lock at every turn of
 *   the event loop's between the upload's answer and the import's.
 * - **Clocks.** Fake ones: 45 seconds of each phase, a phase that begins within the 45 seconds of the one before, and
 *   ten minutes without activity in each.
 *
 * Mutants, each killed here: an import sent of an upload of an earlier unlock, or twice of one; an upload's name from
 * a copy of its answer; `importing` told before the import left, or after; an import that did not leave told as unknown;
 * one that left told as not imported; the phase dropped at a lock; a file read into a text; a type the browser guessed
 * sent; the file's name in the URL; the file's own name sent for the one that was shown; a file sent again after a
 * lost answer; the names not checked before the file is sent; an answer of another dataset, extension or size read as
 * done; an upload's 5xx with the server's reason told as no answer, or an import's as refused, or either without its
 * reason or its Retry-After; the server's want of a place for an import told as nothing known, or told so of it at another
 * status, under another code or limit, or beside another refusal; a dataset whose releases were withdrawn not told as such; an attempt id with an upload, or an import without one; a phase told again by the timer of
 * the one before it; the format read from the name shown; a file not read again once it arrived, or read before it
 * did, or an import sent of one that changed; an unknown rejection taken for an import; a release kept over a lock; an import that is an activity, or a lock put off while a file is sent; the
 * dataset's busy refusal without the page's own import of which nothing is known.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { boxText, readText, textOf } from "../../src/api/box";
import { createCurator, type Curator, IDLE_LIMIT_MS, type Importing, type ImportOutcome, type UploadOutcome } from "../../src/api/curator";
import { decode } from "../../src/api/decode";
import type { JsonOut } from "../../src/api/json";
import { operator } from "../../src/api/operator";
import { readQueue } from "../../src/api/reads";
import { idOf } from "../../src/api/text";
import { fates, type Prepared, prepareImport, prepareReject, sendPrepared, type Sending, SLOW_MS } from "../../src/api/writes";
import { all } from "./groups-support";
import { CSRF, proposal, queueJson, refusal, REJECTED, reply, TOKEN } from "./operator-support";

const NAME = "Ada Example";
const HEX = "0123456789abcdef".repeat(4);
const UPLOADS = "/operator/datasets/orchard/uploads?extension=";
const IMPORT = "/operator/datasets/orchard/import";
const JSON_TYPE = "application/json";

interface Call {
  readonly url: string;
  readonly method: string;
  readonly headers: Readonly<Record<string, string>>;
  readonly body: unknown;
}

let calls: Call[] = [];
let aborts = true;
let csrf: () => Response | Promise<Response> = () => reply(200, JSON.stringify({ csrf: CSRF }));
let onUpload: (call: Call) => Response | Promise<Response> = (call) => uploaded(call);
let onImport: (call: Call) => Response | Promise<Response> = () => reply(200, published());
let onReject: () => Response | Promise<Response> = () => reply(200, REJECTED);

const isUpload = (call: Call): boolean => call.url.includes("/uploads");
const posts = (): Call[] => calls.filter((call) => call.method === "POST");
/** The names of the writes that left, in order. */
const left = (): string[] => posts().map((call) => (isUpload(call) ? "upload" : call.url.endsWith("/import") ? "import" : "reject"));

/** What the server says of an upload, or of one with these members instead. */
const uploadedJson = (extension: string, bytes: number, over: Readonly<Record<string, unknown>> = {}): string =>
  JSON.stringify({ dataset: "orchard", upload: `${HEX}.${extension}`, bytes, ...over });
const uploaded = (call: Call): Response => reply(200, uploadedJson(call.url.split("=").at(-1) ?? "", (call.body as File).size));
const published = (over: Readonly<Record<string, unknown>> = {}): string =>
  JSON.stringify({ dataset: "orchard", label: 1, manifest: `sha256:${"c".repeat(64)}`, notes: [], notes_truncated: 0, changes: [], changes_truncated: 0, ...over });

beforeEach(() => {
  calls = [];
  aborts = true;
  csrf = () => reply(200, JSON.stringify({ csrf: CSRF }));
  onUpload = uploaded;
  onImport = () => reply(200, published());
  onReject = () => reply(200, REJECTED);
  vi.stubGlobal("fetch", (url: string, init?: RequestInit): Promise<Response> => {
    const headers: Record<string, string> = {};
    new Headers(init?.headers).forEach((value, name) => {
      headers[name] = value;
    });
    const call: Call = { url, method: init?.method ?? "GET", headers, body: init?.body ?? null };
    calls.push(call);
    return new Promise((resolve, reject) => {
      if (aborts) {
        init?.signal?.addEventListener("abort", () => {
          reject(new DOMException("aborted", "AbortError"));
        });
      }
      const answer =
        call.method === "POST"
          ? isUpload(call)
            ? onUpload(call)
            : url.endsWith("/import")
              ? onImport(call)
              : onReject()
          : url === "/operator/csrf"
            ? csrf()
            : url.includes("/queue")
              ? reply(200, queueJson({ proposals: [proposal()] }))
              : reply(200, '{"datasets":[]}');
      Promise.resolve(answer).then(resolve, reject);
    });
  });
});

function empty(): void {
  operator.forget();
  for (const { id } of [...fates.live(), ...fates.past()]) {
    fates.dismiss(id);
  }
}

afterEach(async () => {
  vi.useRealTimers();
  empty();
  await settle();
  empty();
  expect([fates.live(), fates.past()]).toEqual([[], []]);
  vi.unstubAllGlobals();
});

/** Let everything on its way arrive. */
async function settle(): Promise<void> {
  for (let turn = 0; turn < 3; turn += 1) {
    await new Promise((resolve) => {
      setImmediate(resolve);
    });
  }
}

async function unlock(client: Curator = operator): Promise<void> {
  expect((await client.unlock(TOKEN, NAME)).kind).toBe("unlocked");
}

const csv = (name = "trees.csv", text = "tree\n1\n", type = "text/csv"): File => new File([text], name, { type });
const of = (file: File, over: Partial<Importing> = {}): Importing => ({ dataset: "orchard", file, original: named(file), name: null, ...over });
/** The name the form gives the server where the person leaves it: the file's own stem and its ending in lower case. */
const named = (file: File): string => file.name.replace(/\.[^.]*$/u, (ending) => ending.toLowerCase());

function ready(importing: Importing = of(csv())): Prepared {
  const made = prepareImport(importing);
  if ("kind" in made) {
    throw new Error(`not offered: ${made.why}`);
  }
  return made;
}

/** What is told of the imports and the rejections: the state's word, and an import's phase after it. */
const told = (state: { readonly kind: string; readonly phase?: string }): string => `${state.kind}${state.phase === undefined ? "" : ` ${state.phase}`}`;
const live = (): string[] => fates.live().map(({ operation, state }) => `${operation === "reject" ? "reject " : ""}${told(state)}`);
const past = (): string[] => fates.past().map(({ operation, state, phase }) => `${operation === "reject" ? "reject " : ""}${state}${phase === undefined ? "" : ` ${phase}`}`);

/** Whether the names a person's file has stand anywhere in a value the client gives, its error texts included. */
function said(value: unknown): string {
  const seen = new Set<object>();
  const walk = (one: unknown): string => {
    if (one === null || typeof one !== "object") {
      return typeof one === "function" ? "" : String(one);
    }
    if (seen.has(one) || one instanceof File) {
      return "";
    }
    seen.add(one);
    return Reflect.ownKeys(one)
      .map((key) => `${String(key)} ${walk(Reflect.get(one, key))}`)
      .join(" ");
  };
  return walk(value);
}

// ---------------------------------------------------------------------------------------------

describe("what is sent", () => {
  /** The documented headers of a request of an unlocked page, with its body's type. */
  const headersOf = (type: string, attempt?: string): Record<string, string> => ({
    accept: JSON_TYPE,
    ...(attempt === undefined ? {} : { "aibi-attempt": attempt }),
    "aibi-csrf": CSRF,
    "aibi-operator": "Ada%20Example",
    authorization: `Bearer ${TOKEN}`,
    "content-type": type,
  });
  /** An import names its attempt, and an upload does not (D477). */
  const ATTEMPT = /^[A-Za-z0-9_-]{43}$/u;

  // The file's name; its format; what the server is given for it, where that is another name.
  const NAMES: readonly (readonly [string, string, string, string?])[] = [
    ["a plain name", "trees.csv", "csv"],
    ["capitals in the extension", "Trees.XLSX", "xlsx", "Trees.xlsx"],
    ["two extensions", "trees.csv.zip", "zip"],
    ["spaces, quotes and a query's letters", ' my "trees" &extension=zip#?.tsv', "tsv"],
    ["markup", "<img src=x onerror=alert(1)>.csv", "csv"],
    ["a path's start", "..passwd.txt", "txt"],
    ["a bidi override and a line feed", "tr\u202Eees\n.ods", "ods"],
    ["a CSV formula", "=HYPERLINK(\"x\").csv", "csv"],
    ["another script", "木.parquet", "parquet"],
  ];

  it.each(NAMES.map(([what, name, extension, given = name]) => [what, name, extension, given] as const))("%s: the file and then its import, each whole, and nothing else", async (_what, name, extension, given) => {
    await unlock();
    calls = [];
    const file = csv(name, "a\r\nb\u0000", "text/html");
    expect(await sendPrepared(ready(of(file, { name: "Trees of the orchard" })))).toEqual({ kind: "sent", made: true });
    expect(calls.map(({ method, url }) => `${method} ${url}`)).toEqual(["GET /operator/csrf", `POST ${UPLOADS}${extension}`, `POST ${IMPORT}`]);
    const [upload, sent] = posts();
    expect(upload?.headers).toEqual(headersOf("application/octet-stream"));
    // The file itself, not a copy and not its text: the browser reads it, and fails where it has changed.
    expect(upload?.body).toBe(file);
    const attempt = String(sent?.headers["aibi-attempt"]);
    expect(attempt).toMatch(ATTEMPT);
    expect(sent?.headers).toEqual(headersOf(JSON_TYPE, attempt));
    expect(sent?.body).toBe(`{"source":{"upload":"${HEX}.${extension}"},"original_name":${JSON.stringify(given)},"name":"Trees of the orchard"}`);
    expect(live()).toEqual(["done"]);
  });

  it("the body of an import has no member but the three, and no name where none was given: no pack, no path, no withdrawal", async () => {
    await unlock();
    await sendPrepared(ready());
    const sent = JSON.parse(String(posts()[1]?.body)) as Record<string, unknown>;
    expect(sent).toEqual({ source: { upload: `${HEX}.csv` }, original_name: "trees.csv" });
  });

  it("the names sent are the ones shown, not the file's own", async () => {
    await unlock();
    const made = ready(of(csv("secret plans.csv"), { original: "trees.csv", name: "Trees" }));
    expect(all(made.groups)).toEqual([
      ["where", [["dataset", "orchard"]]],
      ["file", [["chosen", "secret plans.csv"], ["size", { size: 7 }], ["format", "csv"], ["file-name", "trees.csv"], ["effect", "<names-table>"], ["release-name", "Trees"]]],
      ["consequence", [["effect", "<imports>"], ["effect", "<readers-see>"], ["effect", "<no-limit>"], ["effect", "<file-stays>"], ["effect", "<locks>"], ["recorded-as", NAME]]],
    ]);
    await sendPrepared(made);
    expect(posts().map((call) => (call.body instanceof File ? call.url : String(call.body))).join(" ")).not.toContain("secret");
    expect(String(posts()[1]?.body)).toBe(`{"source":{"upload":"${HEX}.csv"},"original_name":"trees.csv","name":"Trees"}`);
  });

  it("the format shown is the file's own, which it is sent and read as, and the name given to the server ends with it", async () => {
    await unlock();
    const made = ready(of(csv("a.ZIP"), { original: "b.csv.zip" }));
    expect(all(made.groups)[1]).toEqual(["file", [["chosen", "a.ZIP"], ["size", { size: 7 }], ["format", "zip"], ["file-name", "b.csv.zip"], ["effect", "<names-files>"], ["release-name", "<no-name>"]]]);
    await sendPrepared(made);
    expect([posts()[0]?.url, String(posts()[1]?.body)]).toEqual([`${UPLOADS}zip`, `{"source":{"upload":"${HEX}.zip"},"original_name":"b.csv.zip"}`]);
  });

  /** What the server names a file's one table after: `PurePosixPath(original).stem`, written here from Python's words
   * for it, over every short name of these characters; `test_a_name_with_no_slash_and_the_uploads_ending_is_the_tables_whole_name` holds it to the server's. */
  it("a name is offered exactly where the table the server makes takes it whole: of every short name", async () => {
    await unlock();
    const LETTERS = ["a", "/", ".", " ", "csv"];
    const names = [""];
    for (let at = 0; at < names.length && names.length < 4000; at += 1) {
      names.push(...LETTERS.map((letter) => `${names[at] ?? ""}${letter}`));
    }
    const stem = (given: string): string => {
      const last = given.split("/").filter((part) => part !== "" && part !== ".").at(-1) ?? "";
      const dot = last.lastIndexOf(".");
      return dot <= 0 || dot === last.length - 1 ? last : last.slice(0, dot);
    };
    let taken = 0;
    for (const typed of names) {
      const made = prepareImport(of(csv(), { original: `${typed}.csv` }));
      const whole = typed !== "" && stem(`${typed}.csv`) === typed;
      expect("kind" in made ? made.why : null, JSON.stringify(typed)).toBe(whole ? null : "unlike");
      taken += Number(whole);
    }
    expect([taken > 500, names.length - taken > 500]).toEqual([true, true]);
    // With another ending, or none, it is not the name shown.
    for (const original of ["trees", "trees.zip", "trees.CSV", "treescsv", "trees.csv.", ".csv"]) {
      expect(prepareImport(of(csv(), { original })), original).toEqual({ kind: "not-offered", why: "unlike" });
    }
  }, 60_000);

  it("what was chosen is copied as it is shown: changed afterwards, the import is of what was shown", async () => {
    await unlock();
    const file = csv();
    const chosen = { dataset: "orchard", file, original: "trees.csv", name: null as string | null };
    const made = ready(chosen);
    Object.assign(chosen, { dataset: "other", file: csv("b.zip"), original: "b", name: "b" });
    await sendPrepared(made);
    expect([posts().map(({ url }) => url), posts()[0]?.body === file, String(posts()[1]?.body)]).toEqual([[`${UPLOADS}csv`, IMPORT], true, `{"source":{"upload":"${HEX}.csv"},"original_name":"trees.csv"}`]);
  });

  /** The endings the document takes, read from its form of an upload's name. */
  const EXTENSIONS = ((): string[] => {
    const document = JSON.parse(readFileSync(path.join(import.meta.dirname, "../../../schemas/openapi.json"), "utf8")) as { components: { schemas: { Uploaded: { properties: { upload: { pattern: string } } } } } };
    return /\(\?:([a-z|]+)\)\$$/u.exec(document.components.schemas.Uploaded.properties.upload.pattern)?.[1]?.split("|") ?? [];
  })();

  it("a name is taken where its last extension is one of the document's, in any case, and is sent in lower case; nothing else is", async () => {
    expect(EXTENSIONS).toHaveLength(8);
    await unlock();
    for (const extension of EXTENSIONS) {
      for (const spelled of [extension, extension.toUpperCase()]) {
        expect(operator.refuses(of(csv(`a.${spelled}`))), spelled).toBe(null);
        calls = [];
        await operator.upload(of(csv(`a.${spelled}`)));
        expect(posts().map(({ url }) => url)).toEqual([`${UPLOADS}${extension}`]);
      }
      for (const other of [extension, `a${extension}`, `a.${extension}x`, `a.x${extension}`, `a.${extension}.`, `a.${extension} `, `a.${extension}\n`, `a.${extension}/b`, `a. ${extension}`]) {
        expect(operator.refuses(of(csv(other), { original: "a" })), JSON.stringify(other)).toBe("extension");
      }
    }
    for (const other of ["a.gz", "a.tar.gz", "a.duckdb", "a.", ".", "", "a.csv|tsv", "a.csv&extension=zip"]) {
      expect(operator.refuses(of(csv(other), { original: "a" })), JSON.stringify(other)).toBe("extension");
    }
  });

  const SPOILT: readonly (readonly [string, Partial<Importing>, string])[] = [
    ["an empty file", { file: csv("trees.csv", "") }, "empty"],
    ["a dataset's id in no form", { dataset: "Orchard" }, "dataset"],
    ["a dataset's id with two underscores", { dataset: "a__b" }, "dataset"],
    ["a dataset's id that is a path", { dataset: "../uploads" }, "dataset"],
    ["no dataset", { dataset: "" }, "dataset"],
    ["no name of the file", { original: "" }, "original"],
    ["a name of 4,097 code points", { original: "\u{1F333}".repeat(4097) }, "original"],
    ["a name of 4,093 code points without the ending, which the server adds", { original: "\u{1F333}".repeat(4093) }, "original"],
    ["a name of 4,096 code points with another ending", { original: `${"a".repeat(4092)}.tsv` }, "original"],
    ["a name with half a surrogate pair", { original: "a\uD83C.csv" }, "original"],
    ["a name in a token's shape", { original: `${TOKEN}.csv` }, "original"],
    ["a name with a noncharacter", { original: "a\uFFFFb.csv" }, "original"],
    ["a name that holds the token in a longer word", { original: `x${TOKEN}y.csv` }, "original"],
    ["a release's name that is empty", { name: "" }, "label"],
    ["a release's name of 4,097 code points", { name: "a".repeat(4097) }, "label"],
    ["a release's name in a handle's shape", { name: `ses_${"hAnd-_x".repeat(6)}Y` }, "label"],
  ];

  it.each(SPOILT)("%s is refused before anything is sent, by the seam and by the client", async (_what, over, why) => {
    await unlock();
    calls = [];
    const importing = of(csv(), over);
    expect(prepareImport(importing)).toEqual({ kind: "not-offered", why });
    expect(await operator.upload(importing)).toEqual({ kind: "unsent", why });
    expect(calls).toEqual([]);
  });

  it("a name of up to 4,096 code points, its ending counted, is offered", async () => {
    await unlock();
    for (const original of ["\u{1F333}".repeat(4092), `${"a".repeat(4092)}.csv`, `${"a".repeat(4092)}.CSV`]) {
      expect(operator.refuses(of(csv(), { original })), String(original.length)).toBeNull();
    }
  });

  it("of all code points, a name may hold any but the surrogates and the 66 noncharacters: what the server's `is_text` takes", async () => {
    await unlock();
    const file = csv(); // one for the 1.1 million names: making a file of jsdom's for each took most of the time
    const refused: number[] = [];
    for (let point = 0; point <= 0x10ffff; point += 1) {
      const text = `a${String.fromCodePoint(point)}b`;
      if (operator.refuses(of(file, { original: text })) !== null) {
        refused.push(point);
        expect(operator.refuses(of(file, { name: text })), point.toString(16)).toBe("label");
      }
    }
    const noncharacters = [...Array.from({ length: 32 }, (_, index) => 0xfdd0 + index), ...Array.from({ length: 17 }, (_, plane) => [plane * 0x10000 + 0xfffe, plane * 0x10000 + 0xffff]).flat()];
    expect(noncharacters).toHaveLength(66);
    const surrogates = Array.from({ length: 0x800 }, (_, index) => 0xd800 + index);
    expect(refused).toEqual([...surrogates, ...noncharacters].sort((one, two) => one - two));
  }, 60_000);

  it("the token held is found in a name anywhere, as written or percent-encoded up to three times; another token's shape in a longer word is a name like any other", async () => {
    const encoded = (text: string, times: number): string => (times === 0 ? text : encoded(encodeURIComponent(text).replaceAll("_", "%5F"), times - 1));
    const verdictOf = (text: string): (string | null)[] => [operator.refuses(of(csv(), { original: text })), operator.refuses(of(csv(), { name: text }))];
    await unlock();
    const other = `${TOKEN.slice(0, -1)}${TOKEN.endsWith("A") ? "B" : "A"}`;
    for (const times of [0, 1, 2, 3]) {
      for (const [before, after] of [["x", "y"], ["x_", ""], ["", "-y"], ["a ", " b"]] as const) {
        const what = `${before}*${after} ${String(times)}`;
        expect(verdictOf(encoded(`${before}${TOKEN}${after}`, times)), what).toEqual(["original", "label"]);
        const alone = before === "a ";
        expect(verdictOf(encoded(`${before}${other}${after}`, times)), what).toEqual(alone ? ["original", "label"] : [null, null]);
      }
    }
    expect(verdictOf(encoded(`x${TOKEN}y`, 4))).toEqual([null, null]);
    // A locked page holds none to look for, and offers none.
    operator.forget();
    expect(verdictOf(`x${TOKEN}y`)).toEqual([null, null]);
  });

  it("a name of 4,096 code points, of any sort, is taken, its ending counted where it does not have it", async () => {
    await unlock();
    expect(operator.refuses(of(csv(), { original: `${"\u{1F333}".repeat(4092)}.csv`, name: "a".repeat(4096) }))).toBe(null);
  });

  it("a locked page offers none, and sends none", async () => {
    expect(prepareImport(of(csv()))).toEqual({ kind: "not-offered", why: "locked" });
    expect(await operator.upload(of(csv()))).toEqual({ kind: "unsent", why: "locked" });
    await unlock();
    const made = ready();
    operator.forget();
    calls = [];
    expect((await sendPrepared(made)).kind).toBe("unsent");
    expect([calls, live(), past()]).toEqual([[], [], []]);
  });

  it("each request's credentials are in its headers, and its names in its body alone: no URL holds one, whatever became of it", async () => {
    const name = "private Zebra.csv";
    for (const answer of [uploaded, () => reply(413, refusal("LIMIT_EXCEEDED")), () => reply(500, "{"), () => Promise.reject(new TypeError("Failed to fetch"))]) {
      onUpload = answer;
      await unlock();
      const outcomes: unknown[] = [];
      const first = await operator.upload(of(csv(name), { name: "Zebra release" }));
      outcomes.push(first);
      if (first.kind === "done") {
        outcomes.push(await operator.importUploaded(first.uploaded));
      }
      for (const text of [...calls.map((call) => call.url), said(outcomes), said(operator.view())]) {
        for (const secret of [TOKEN, CSRF, "Zebra", "private"]) {
          expect(text.includes(secret) || decodeURIComponent(text.replaceAll("%", "%25")).includes(secret), text.slice(0, 80)).toBe(false);
        }
      }
    }
    expect(calls.some(isUpload)).toBe(true);
  });
});

// ---------------------------------------------------------------------------------------------

describe("the import is of its upload's own answer and of nothing else", () => {
  async function anUpload(client: Curator = operator): Promise<JsonOut> {
    const outcome = await client.upload(of(csv()));
    if (outcome.kind !== "done") {
      throw new Error(outcome.kind);
    }
    return outcome.uploaded;
  }
  const imports = (): number => left().filter((one) => one === "import").length;

  it("once: a second import of one upload is not sent, whatever became of the first", async () => {
    for (const answer of [() => reply(200, published()), () => reply(409, refusal("DATASET_BUSY")), () => Promise.reject(new TypeError("Failed to fetch"))]) {
      onImport = answer;
      await unlock();
      calls = [];
      const node = await anUpload();
      await operator.importUploaded(node);
      expect(await operator.importUploaded(node)).toEqual({ kind: "unsent", why: "spent" });
      expect(imports()).toBe(1);
    }
  });

  /** Unlock under another name. */
  const unlockAs = async (name: string): Promise<void> => {
    expect((await operator.unlock(TOKEN, name)).kind).toBe("unlocked");
  };

  it.each([["the same name", NAME], ["another name", "Bob Other"]])("an import shown before a lock is not sent after an unlock under %s, and one prepared then is", async (_what, name) => {
    await unlock();
    const file = csv();
    const shown = ready(of(file));
    operator.forget();
    await unlockAs(name);
    calls = [];
    expect(await sendPrepared(shown)).toEqual({ kind: "unsent", why: "refused" });
    expect([calls, fates.live()]).toEqual([[], []]);
    // Its file was not sent, and can be: with who it is recorded as now.
    const again = ready(of(file));
    expect(all(again.groups).at(-1)?.[1]).toContainEqual(["recorded-as", name]);
    expect(await sendPrepared(again)).toEqual({ kind: "sent", made: true });
    expect(left()).toEqual(["upload", "import"]);
  });

  it("one sent before a lock is not sent again after an unlock", async () => {
    await unlock();
    const shown = ready();
    expect(await sendPrepared(shown)).toEqual({ kind: "sent", made: true });
    operator.forget();
    await unlock();
    calls = [];
    expect(await sendPrepared(shown)).toEqual({ kind: "unsent", why: "spent" });
    expect(calls).toEqual([]);
  });

  it.each([
    ["done", () => reply(200, published())],
    ["unknown", () => Promise.reject(new TypeError("Failed to fetch"))],
    ["refused", () => reply(409, refusal("DATASET_BUSY"))],
  ] as const)("a file whose import ended as %s is not offered again, under any id or name, in a new unlock either; the same file chosen again is", async (what, answer) => {
    onImport = answer;
    await unlock();
    const file = csv();
    const twice = ready(of(file));
    await sendPrepared(ready(of(file)));
    calls = [];
    const refusedAll = (): void => {
      for (const over of [{}, { dataset: "grove" }, { original: "other.csv" }, { name: "Another" }]) {
        expect(prepareImport(of(file, over))).toEqual({ kind: "not-offered", why: "spent" });
      }
    };
    refusedAll();
    expect(await sendPrepared(twice)).toEqual({ kind: "unsent", why: "spent" });
    expect(calls).toEqual([]);
    // A choice gives another `File`, of the same bytes and name or not (`import.spec.ts` holds it of the browser).
    expect(await sendPrepared(ready(of(csv())))).toEqual({ kind: "sent", made: what === "done" });
    expect(left()).toEqual(["upload", "import"]);
    operator.forget();
    await unlock();
    refusedAll();
  });

  it("once: one choice is uploaded once in an unlock", async () => {
    await unlock();
    const chosen = of(csv());
    await operator.upload(chosen);
    expect(await operator.upload(chosen)).toEqual({ kind: "unsent", why: "spent" });
    expect(left()).toEqual(["upload"]);
  });

  it("no copy of the answer, no node of another answer and no value a page could write is taken", async () => {
    await unlock();
    const node = await anUpload();
    const answers = (JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/operator-answers.json"), "utf8")) as { answers: { body: string }[] }).answers;
    const list = await operator.datasets();
    const nodes: JsonOut[] = [structuredClone(node), decode(uploadedJson("csv", 7)), { ...(node as Readonly<Record<string, JsonOut>>) }, `${HEX}.csv`, HEX, null, true, [], [node], {}, ...answers.map((answer) => decode(answer.body))];
    if (list.kind === "answer") {
      nodes.push(list.body);
    }
    for (const one of nodes) {
      const outcome = await operator.importUploaded(one);
      expect(outcome.kind).toBe("unsent");
    }
    expect(imports()).toBe(0);
    expect((await operator.importUploaded(node)).kind).toBe("done");
  });

  it("never in another unlock than the upload's, nor by another client", async () => {
    await unlock();
    const node = await anUpload();
    operator.forget();
    expect(await operator.importUploaded(node)).toEqual({ kind: "unsent", why: "stale" });
    await unlock();
    expect(await operator.importUploaded(node)).toEqual({ kind: "unsent", why: "stale" });
    const other = createCurator({ monotonic: () => 0, wall: () => 0 }, { set: () => 0, clear: () => undefined });
    await unlock(other);
    expect((await other.importUploaded(node)).kind).toBe("unsent");
    expect(imports()).toBe(0);
  });

  it("a server that refuses the CSRF token once is sent the same file once more, and the same import; twice, no more", async () => {
    await unlock();
    let refusals = 1;
    const once = (then: (call: Call) => Response) => (call: Call): Response => {
      refusals -= 1;
      return refusals >= 0 ? reply(403, refusal("CSRF_REQUIRED")) : then(call);
    };
    onUpload = once(uploaded);
    const file = csv();
    await sendPrepared(ready(of(file)));
    expect([left(), live()]).toEqual([["upload", "upload", "import"], ["done"]]);
    expect(posts().slice(0, 2).every((call) => call.body === file)).toBe(true);
    onUpload = uploaded;
    refusals = 1;
    onImport = once(() => reply(200, published()));
    calls = [];
    await sendPrepared(ready());
    expect([left(), live()]).toEqual([["upload", "import", "import"], ["done"]]);
    // Refused once more, nothing is known of the import: another process may have had the first (D477).
    refusals = 9;
    calls = [];
    await sendPrepared(ready());
    expect([left(), live()]).toEqual([["upload", "import", "import"], ["done", "unknown importing"]]);
    const ids = posts().map((call) => call.headers["aibi-attempt"] ?? null);
    expect([ids[0], new Set(ids.slice(1)).size]).toEqual([null, 2]);
    // Of an upload it is: it makes nothing.
    onUpload = () => reply(403, refusal("CSRF_REQUIRED"));
    calls = [];
    await sendPrepared(ready());
    expect([left(), live()]).toEqual([["upload", "upload"], ["unknown importing", "refused"]]);
  });

  describe.each([["before the file is sent", false], ["after the server refused the one it was sent with", true]] as const)("no CSRF token, %s", (_when, first) => {
    /** What the token's request ends with; what is told, the refusal's code and its Retry-After. */
    const ENDS: readonly (readonly [string, () => Response | Promise<Response>, string, string | null])[] = [
      ["a rate", () => new Response(refusal("LIMIT_EXCEEDED", { limit: { name: "operator_requests", max: 1 } }), { status: 429, headers: { "Content-Type": JSON_TYPE, "Retry-After": "7" } }), "refused", "LIMIT_EXCEEDED"],
      ["a 500 with its reason", () => reply(500, refusal("INTERNAL_ERROR")), "refused", "INTERNAL_ERROR"],
      ["a 500 without", () => reply(500, "{}"), "unknown uploading", null],
      ["an answer with no token in it", () => reply(200, "{}"), "unknown uploading", null],
      ["no answer", () => Promise.reject(new TypeError("Failed to fetch")), "unknown uploading", null],
      ["a refused token", () => reply(401, refusal("TOKEN_REQUIRED")), first ? "not-made" : "unsent", null],
      ["too many refused tokens", () => reply(429, refusal("LIMIT_EXCEEDED", { limit: { name: "token_failures", max: 1 } })), first ? "not-made" : "unsent", null],
    ];

    it.each(ENDS)("%s: nothing was imported, and what stopped it is told", async (_what, end, word, code) => {
      await unlock();
      let asked = 0;
      csrf = () => {
        asked += 1;
        return first && asked === 1 ? reply(200, JSON.stringify({ csrf: CSRF })) : end();
      };
      onUpload = () => reply(403, refusal("CSRF_REQUIRED"));
      calls = [];
      await sendPrepared(ready());
      expect(left()).toEqual(first ? ["upload"] : []);
      const [fate] = fates.live();
      const state = fate?.state;
      expect([...live(), ...past()]).toEqual([word]);
      expect(state?.kind === "refused" ? state.refusals.map((one) => readText(one.code)) : []).toEqual(code === null ? [] : [code]);
      expect(state?.kind === "refused" ? state.retryAfter : null).toBe(code === "LIMIT_EXCEEDED" ? 7 : null);
    });
  });

  it("a token the server drew anew since the unlock does not cost the file twice: it is fetched first, and goes with both", async () => {
    await unlock();
    const anew = `${CSRF.slice(0, -2)}zz`;
    csrf = () => reply(200, JSON.stringify({ csrf: anew }));
    const strict = (then: (call: Call) => Response) => (call: Call): Response => (call.headers["aibi-csrf"] === anew ? then(call) : reply(403, refusal("CSRF_REQUIRED")));
    onUpload = strict(uploaded);
    onImport = strict(() => reply(200, published()));
    calls = [];
    await sendPrepared(ready());
    expect([calls.map(({ method }) => method), live()]).toEqual([["GET", "POST", "POST"], ["done"]]);
  });

  it("a lock while that token is fetched: nothing left, and it is told as not sent, not as refused", async () => {
    await unlock();
    let release: (response: Response) => void = () => undefined;
    csrf = () => new Promise((resolve) => (release = resolve));
    for (const late of [true, false]) {
      aborts = !late;
      calls = [];
      const running = operator.upload(of(csv()));
      operator.forget();
      release(reply(200, JSON.stringify({ csrf: CSRF })));
      expect([await running, left()]).toEqual([{ kind: "unsent", why: "locked" }, []]);
      csrf = () => reply(200, JSON.stringify({ csrf: CSRF }));
      await unlock();
      csrf = () => new Promise((resolve) => (release = resolve));
    }
  });

  it("an upload changes nothing a read shows, whatever became of it; an import does from its leaving on, and one read after it is not behind", async () => {
    await unlock();
    const read = async (): Promise<Parameters<typeof fates.behind>[0]> => {
      const id = idOf(boxText("orchard"));
      const answer = id === null ? null : await readQueue(id);
      if (answer?.kind !== "ok") {
        throw new Error("no queue");
      }
      return answer.value;
    };
    const before = await read();
    for (const status of [500, 409]) {
      onUpload = () => reply(status, status === 409 ? refusal("DATASET_BUSY") : "{}");
      await sendPrepared(ready());
      expect(fates.behind(before)).toBe(false);
    }
    onUpload = uploaded;
    const node = await anUpload();
    expect(fates.behind(before)).toBe(false);
    let release: (response: Response) => void = () => undefined;
    onImport = () => new Promise((resolve) => (release = resolve));
    const running = operator.importUploaded(node);
    expect(fates.behind(before)).toBe(true);
    release(reply(200, published()));
    expect((await running).kind).toBe("done");
    expect([fates.behind(before), fates.behind(await read())]).toEqual([true, false]);
  });
});

// ---------------------------------------------------------------------------------------------

describe("what an answer makes of each request", () => {
  const BODIES = (request: "upload" | "import"): Readonly<Record<string, string>> => ({
    own: request === "upload" ? uploadedJson("csv", 7) : published(),
    "of another dataset": request === "upload" ? uploadedJson("csv", 7, { dataset: "other" }) : published({ dataset: "other" }),
    "with a member more": request === "upload" ? uploadedJson("csv", 7, { more: 1 }) : published({ more: 1 }),
    refusals: refusal("CONFLICT"),
    "a repeat's": refusal("ALREADY_SENT"),
    "no place": refusal("LIMIT_EXCEEDED", { limit: { name: "concurrent_imports", max: 2 } }),
    "no place, and more": refusal("LIMIT_EXCEEDED", { limit: { name: "concurrent_imports", max: 2 } }).replace("]}", `,${refusal("CONFLICT").slice('{"refusals":['.length)}`),
    "another limit": refusal("LIMIT_EXCEEDED", { limit: { name: "tool_seconds", max: 2 } }),
    "a limit without its name": refusal("LIMIT_EXCEEDED"),
    "another code with that limit": refusal("CONFLICT", { limit: { name: "concurrent_imports", max: 2 } }),
    "no refusal in it": '{"refusals":[]}',
    empty: "",
    "cut off": '{"dataset":"orch',
    null: "null",
  });
  /** What D464, D473 and D477 say of an answer, row by row: of which request, from which status to which, with which
   * bodies; what the import is told as; and whether the server's refusals, with its Retry-After, are shown with it. The
   * first row that fits holds. */
  const CODES: Readonly<Record<string, string>> = {
    refusals: "CONFLICT",
    "a repeat's": "ALREADY_SENT",
    "no place": "LIMIT_EXCEEDED",
    "no place, and more": "LIMIT_EXCEEDED,CONFLICT",
    "another limit": "LIMIT_EXCEEDED",
    "a limit without its name": "LIMIT_EXCEEDED",
    "another code with that limit": "CONFLICT",
  };
  const REASONS = Object.keys(CODES);
  const TABLE: readonly (readonly ["upload" | "import" | "either", number, number, readonly string[] | "any", string, boolean])[] = [
    ["either", 200, 200, ["own"], "done", false],
    // The token was refused: the page is locked, whatever stands in the body.
    ["either", 401, 401, "any", "not-made", false],
    // It came before: what became of the first is not said.
    ["either", 409, 409, ["a repeat's"], "unknown", false],
    ["either", 400, 499, REASONS, "refused", true],
    // Nothing is imported by an upload: the server's reason stands, no place free or a disk that is full.
    ["upload", 500, 599, REASONS, "refused", true],
    // The server had no place for the import, which it says before anything of it begins, and at no other time.
    ["import", 503, 503, ["no place"], "refused", true],
    // An import may have been made all the same, or by now: nothing is known, and the server's reason is shown.
    ["import", 500, 599, REASONS, "unknown", true],
    ["either", 200, 599, "any", "unknown", false],
  ];

  it.each(["upload", "import"] as const)("%s: every status 200 to 599, by fourteen kinds of body, with its Retry-After", async (request) => {
    const wrong: string[] = [];
    const counts: Record<string, number> = {};
    for (let status = 200; status <= 599; status += 1) {
      for (const [kind, body] of Object.entries(BODIES(request))) {
        const bodiless = status === 204 || status === 205 || status === 304;
        if (bodiless && kind !== "empty") {
          continue;
        }
        const answer = (): Response => new Response(bodiless ? null : body, { status, headers: { "Content-Type": JSON_TYPE, "Retry-After": "30" } });
        onUpload = request === "upload" ? answer : uploaded;
        onImport = request === "import" ? answer : () => reply(200, published());
        if (operator.view().locked) {
          await unlock();
        }
        calls = [];
        await sendPrepared(ready());
        const row = TABLE.find(([which, from, to, bodies]) => (which === "either" || which === request) && status >= from && status <= to && (bodies === "any" || bodies.includes(kind)));
        const [, , , , word, shown] = row ?? ["", 0, 0, "any", "no row", false];
        const phase = request === "upload" ? "uploading" : "importing";
        // The upload was read as done: its import went, and was made.
        const want = `${word === "unknown" ? `unknown ${phase}` : word}${shown ? ` ${CODES[kind] ?? "no code"} 30` : ""}`;
        const sent = request === "import" || word === "done" ? ["upload", "import"] : ["upload"];
        const state = fates.live()[0]?.state;
        const said = state?.kind === "refused" ? state : state?.kind === "unknown" ? state.said : undefined;
        const got = [...live(), ...past()].map((one) => (said === undefined ? one : `${one} ${said.refusals.map((refused) => readText(refused.code)).join()} ${String(said.retryAfter)}`));
        counts[`${word}${shown ? ", shown" : ""}`] = (counts[`${word}${shown ? ", shown" : ""}`] ?? 0) + 1;
        if (JSON.stringify([got, left()]) !== JSON.stringify([[want], sent])) {
          wrong.push(`${String(status)} ${kind}: ${got.join()} after ${left().join()} for ${want}`);
        }
        for (const { id } of [...fates.live(), ...fates.past()]) {
          fates.dismiss(id);
        }
      }
    }
    expect(wrong.slice(0, 8)).toEqual([]);
    // 100 statuses by seven bodies, but 401 and the repeat's 409.
    const refused = 99 * 7 - 1;
    const rest = 400 * 14 - 3 * 13 - 1 - 14 - refused - 700;
    expect(counts).toEqual({ done: 1, "not-made": 14, unknown: rest, ...(request === "upload" ? { "refused, shown": refused + 700 } : { "refused, shown": refused + 1, "unknown, shown": 699 }) });
  }, 600_000);

  it.each([
    ["another extension", uploadedJson("tsv", 7)],
    ["fewer bytes than the file has", uploadedJson("csv", 6)],
    ["more", uploadedJson("csv", 70)],
    ["as many, written otherwise", uploadedJson("csv", 7).replace('"bytes":7', '"bytes":7.0')],
    ["as many, as a text", uploadedJson("csv", 7, { bytes: "7" })],
    ["a name with a path", uploadedJson("csv", 7, { upload: `../${HEX}.csv` })],
    ["a name of another form", uploadedJson("csv", 7, { upload: `${HEX.toUpperCase()}.csv` })],
    ["no name", uploadedJson("csv", 7, { upload: undefined })],
  ])("an upload's answer with %s is not of this file: no import of it leaves, and nothing was imported", async (_what, body) => {
    onUpload = () => reply(200, body);
    await unlock();
    await sendPrepared(ready());
    expect([live(), left()]).toEqual([["unknown uploading"], ["upload"]]);
  });

  it("an import's answer is done where it is of the dataset and in its shape, whatever release it names, and unknown otherwise", async () => {
    const own = JSON.parse(published({ proposers: { release: `sha256:${"e".repeat(64)}`, proposals: [4], proposals_truncated: 0, skipped: [], truncated: 0 } })) as Record<string, unknown>;
    // Of its members, those the document lets an answer leave out.
    const optional = ["changes_truncated", "notes_truncated", "proposers"];
    const other: Readonly<Record<string, unknown>> = { label: 7, manifest: `sha256:${"d".repeat(64)}`, notes_truncated: 3, changes_truncated: 3, notes: [], changes: [], proposers: { release: null, proposals: [], skipped: [] } };
    const cases: (readonly [string, unknown, string])[] = [];
    for (const key of Object.keys(own)) {
      cases.push([`without ${key}`, Object.fromEntries(Object.entries(own).filter(([name]) => name !== key)), optional.includes(key) ? "done" : "unknown importing"]);
      for (const wrong of [null, true, [1], "x\u0000", { a: 1 }]) {
        const fits = key === "dataset" || key === "manifest" ? false : Array.isArray(own[key]) && Array.isArray(wrong) && wrong.length === 0;
        cases.push([`${key} ${JSON.stringify(wrong)}`, { ...own, [key]: wrong }, fits ? "done" : "unknown importing"]);
      }
      if (Object.hasOwn(other, key)) {
        cases.push([`another ${key}`, { ...own, [key]: other[key] }, "done"]);
      }
    }
    // What the proposers read is a member of every answer that says what they did (D468).
    cases.push(["proposers without their release", { ...own, proposers: { proposals: [], skipped: [] } }, "unknown importing"]);
    expect(cases).toHaveLength(8 * 6 + 7 + 1);
    await unlock();
    for (const [name, body, want] of cases) {
      onImport = () => reply(200, JSON.stringify(body));
      await sendPrepared(ready());
      expect(live(), name).toEqual([want]);
      for (const { id } of fates.live()) {
        fates.dismiss(id);
      }
    }
  });

  it("a file that changed or went since it was chosen fails the sending: nothing arrives, nothing is sent again, and nothing was imported", async () => {
    onUpload = () => Promise.reject(new TypeError("Failed to fetch"));
    await unlock();
    await sendPrepared(ready());
    await settle();
    expect([live(), left()]).toEqual([["unknown uploading"], ["upload"]]);
  });

  /** A file whose bytes the browser reads as long as `reads` says so; what was asked of it, with what had left then. */
  function spoilt(reads: () => boolean | Promise<boolean>): { readonly file: File; readonly asked: string[] } {
    const file = csv();
    const asked: string[] = [];
    file.slice = (...range) => {
      asked.push(`${range.join()} after ${left().join()}`);
      return Object.assign(new Blob(["t"]), {
        arrayBuffer: async () => {
          if (!(await reads())) {
            throw new DOMException("The requested file could not be read", "NotReadableError");
          }
          return new ArrayBuffer(1);
        },
      });
    };
    return { file, asked };
  }

  it("a file the browser no longer reads once it has arrived may have been read as two versions: no import of it leaves, and it is told as a file that changed", async () => {
    await unlock();
    for (const [reads, words, sent] of [[true, "done", ["upload", "import"]], [false, "unknown changed", ["upload"]]] as const) {
      calls = [];
      const { file, asked } = spoilt(() => reads);
      await sendPrepared(ready(of(file)));
      // One byte, once, after the answer.
      expect([asked, live(), left()]).toEqual([["0,1 after upload"], [words], sent]);
      for (const { id } of fates.live()) {
        fates.dismiss(id);
      }
    }
    // Nothing is in doubt of it: no busy dataset is put down to it, and a lock keeps the phase alone.
    await sendPrepared(ready(of(spoilt(() => false).file)));
    onImport = () => reply(409, refusal("DATASET_BUSY"));
    await sendPrepared(ready());
    expect(fates.live().map(({ state }) => [state.kind, "own" in state])).toEqual([["refused", false]]);
    await sendPrepared(ready(of(spoilt(() => false).file)));
    operator.forget();
    expect(past()).toEqual(["unknown changed"]);
  });

  it("a file is not asked for again where its upload is not done", async () => {
    await unlock();
    for (const answer of [() => reply(413, refusal("LIMIT_EXCEEDED")), () => reply(500, "{}"), () => reply(200, "{}")]) {
      onUpload = answer;
      const { file, asked } = spoilt(() => false);
      await sendPrepared(ready(of(file)));
      expect(asked).toEqual([]);
    }
  });

  it.each([["reads", true], ["does not read", false], ["never says", null]] as const)("a lock while the browser reads it again, which then %s: no import leaves, in a new unlock either, and the write has ended", async (_what, reads) => {
    await unlock();
    let answer: (reads: boolean) => void = () => undefined;
    const { file } = spoilt(() => new Promise((resolve) => (answer = resolve)));
    const running = sendPrepared(ready(of(file)));
    await settle();
    expect([live(), left()]).toEqual([["out uploading"], ["upload"]]);
    operator.forget();
    await unlock();
    if (reads !== null) {
      answer(reads);
    }
    await running;
    expect([left(), live(), past()]).toEqual([["upload"], [], ["interrupted uploading"]]);
    await sendPrepared(ready());
    expect(live()).toEqual(["done"]);
  });

  it("a file over the server's limit is the server's to refuse, and its import does not leave", async () => {
    onUpload = () => reply(413, refusal("LIMIT_EXCEEDED", { limit: { name: "import_bytes", max: 3 } }));
    await unlock();
    await sendPrepared(ready());
    expect([live(), left()]).toEqual([["refused"], ["upload"]]);
  });

  it("a done import holds what its answer said, boxed, and a lock drops it", async () => {
    const skipped = [{ pack: "fruit", codes: ["X"], descriptor: "tab:trees", pointer: { text: "a value too long" } }];
    onImport = () => reply(200, published({ label: 1, proposers: { release: `sha256:${"e".repeat(64)}`, proposals: [4], skipped } }));
    await unlock();
    await sendPrepared(ready());
    const [fate] = fates.live();
    const release = fate?.state.kind === "done" ? fate.state.published : undefined;
    expect(release === undefined ? null : [readText(release.dataset), textOf(release.label), release.proposers?.proposals.map(textOf)]).toEqual(["orchard", "1", ["4"]]);
    // A name that is data and the core's own words where a name would stand are told apart by their kind (D403).
    const [one] = release?.proposers?.skipped ?? [];
    expect([one?.descriptor === undefined || "kind" in one.descriptor ? null : readText(one.descriptor), one?.pointer !== undefined && "kind" in one.pointer ? readText(one.pointer.text) : null]).toEqual(["tab:trees", "a value too long"]);
    operator.forget();
    expect(fates.live()).toEqual([]);
    expect(fates.past().map((one) => Reflect.ownKeys(one).map(String).sort())).toEqual([["id", "operation", "state"]]);
  });

  describe("a refusal for the dataset", () => {
    const BUSY = (): Response => reply(409, refusal("DATASET_BUSY"));
    const state = (): unknown[] => fates.live().map((fate) => (fate.state.kind === "refused" ? [fate.state.gone, fate.state.own ?? false] : fate.state.kind));

    it("a release of it there is `gone`; busy is not", async () => {
      await unlock();
      onImport = () => reply(409, refusal("DATASET_EXISTS"));
      await sendPrepared(ready());
      expect(state()).toEqual([[true, false]]);
      onImport = BUSY;
      await sendPrepared(ready());
      expect(state()).toEqual([[false, false]]);
    });

    it("a dataset whose every release was withdrawn is `gone` and `withdrawn`, before a lock and after one; and of another write that code is neither", async () => {
      await unlock();
      const withdrawn = (): unknown[] => fates.live().map((fate) => (fate.state.kind === "refused" ? [fate.state.gone, fate.state.withdrawn ?? false] : fate.state.kind));
      const LOST = (): Response => reply(409, refusal("PROTECTION_LOST"));
      onImport = LOST;
      await sendPrepared(ready());
      expect(withdrawn()).toEqual([[true, true]]);
      onImport = () => reply(409, refusal("DATASET_EXISTS"));
      await sendPrepared(ready());
      expect(withdrawn()).toEqual([[true, false]]);
      operator.forget();
      expect(past()).toEqual(["gone"]);
      fates.dismiss(fates.past()[0]?.id ?? 0);
      await unlock();
      onImport = LOST;
      await sendPrepared(ready());
      operator.forget();
      expect(past()).toEqual(["withdrawn"]);
      await unlock();
      const D = idOf(boxText("orchard"));
      const queue = D === null ? null : await readQueue(D);
      const [first] = queue?.kind === "ok" ? queue.value.proposals : [];
      const made = queue?.kind === "ok" && first !== undefined ? prepareReject(queue.value, first) : null;
      if (made === null || !("groups" in made)) {
        throw new Error("no rejection");
      }
      onReject = LOST;
      await sendPrepared(made);
      expect(withdrawn().at(-1)).toEqual([false, false]);
    });

    it("a release there is not put down to an import that may still be running", async () => {
      await unlock();
      onImport = () => Promise.reject(new TypeError("Failed to fetch"));
      await sendPrepared(ready());
      onImport = () => reply(409, refusal("DATASET_EXISTS"));
      await sendPrepared(ready());
      expect(state()).toEqual(["unknown", [true, false]]);
    });

    it.each([
      ["the import's answer was lost", "import", "orchard", true],
      ["the upload's was, whose import never left", "upload", "orchard", false],
      ["the import's of another dataset was", "import", "grove", false],
    ] as const)("busy, after %s", async (_what, lost, dataset, own) => {
      await unlock();
      const lose = (): Promise<Response> => Promise.reject(new TypeError("Failed to fetch"));
      onImport = lost === "import" ? lose : onImport;
      onUpload = lost === "upload" ? lose : (call) => reply(200, uploadedJson("csv", (call.body as File).size, { dataset }));
      await sendPrepared(ready(of(csv(), { dataset })));
      onUpload = uploaded;
      onImport = BUSY;
      await sendPrepared(ready());
      expect(state().at(-1)).toEqual([false, own]);
    });

    it("busy, after a rejection of which nothing is known, before a lock and after one: no import of this page's is why", async () => {
      await unlock();
      const D = idOf(boxText("orchard"));
      const queue = D === null ? null : await readQueue(D);
      const [first] = queue?.kind === "ok" ? queue.value.proposals : [];
      const made = queue?.kind === "ok" && first !== undefined ? prepareReject(queue.value, first) : null;
      if (made === null || !("groups" in made)) {
        throw new Error("no rejection");
      }
      onReject = () => Promise.reject(new TypeError("Failed to fetch"));
      await sendPrepared(made);
      onImport = BUSY;
      await sendPrepared(ready());
      expect([live()[0], state().at(-1)]).toEqual(["reject unknown", [false, false]]);
      operator.forget();
      expect(past()[0]).toBe("reject unknown");
      await unlock();
      await sendPrepared(ready());
      expect(state()).toEqual([[false, false]]);
    });

    it("busy, after a lock that passed over an import, of whichever dataset: its fate names none", async () => {
      onImport = () => new Promise<Response>(() => undefined);
      await unlock();
      const running = sendPrepared(ready());
      await settle();
      operator.forget();
      await running;
      await unlock();
      onImport = BUSY;
      await sendPrepared(ready());
      expect([state(), past()]).toEqual([[[false, true]], ["interrupted importing"]]);
      for (const { id } of fates.past()) {
        fates.dismiss(id);
      }
      await sendPrepared(ready());
      expect(state()).toEqual([[false, false]]);
    });
  });
});

// ---------------------------------------------------------------------------------------------

describe("how far it had come", () => {
  it("is told as each step is taken: importing in the step in which the import leaves, never before and never after", async () => {
    const seen: string[] = [];
    const stop = fates.subscribe(() => {
      seen.push(`${live().join()} | ${left().join()}`);
    });
    await unlock();
    calls = [];
    seen.length = 0;
    await sendPrepared(ready());
    stop();
    expect(seen).toEqual(["out uploading | ", "out uploaded | upload", "out importing | upload,import", "done | upload,import"]);
  });

  /** Let `count` microtasks pass. */
  const microtasks = async (count: number): Promise<void> => {
    for (let turn = 0; turn < count; turn += 1) {
      await Promise.resolve();
    }
  };

  it("a lock at every turn after the upload's answer: what is told is what had left", async () => {
    const reached = new Set<string>();
    for (let turns = 0; turns < 400; turns += 1) {
      let answer: (response: Response) => void = () => undefined;
      onUpload = () =>
        new Promise((resolve) => {
          answer = resolve;
        });
      onImport = () => new Promise<Response>(() => undefined);
      await unlock();
      calls = [];
      void sendPrepared(ready());
      await settle();
      answer(reply(200, uploadedJson("csv", 7)));
      if (turns % 2 === 0) {
        await microtasks(turns / 2);
      } else {
        for (let turn = 0; turn < turns / 40; turn += 1) {
          await new Promise((resolve) => {
            setImmediate(resolve);
          });
        }
      }
      const imports = left().includes("import");
      operator.forget();
      await settle();
      // Nothing leaves after the lock, and the words are the import's where it had left and the file's where not.
      expect(left().includes("import"), String(turns)).toBe(imports);
      const [word] = past();
      expect(word, String(turns)).toMatch(imports ? /^interrupted importing$/u : /^interrupted (?:uploading|uploaded)$/u);
      reached.add(String(imports));
      empty();
    }
    expect(reached.size).toBe(2);
  }, 120_000);

  it("a lock between the two, as the upload's answer is told: the import is not sent, and is told as not sent", async () => {
    await unlock();
    const stop = fates.subscribe(() => {
      if (live().includes("out uploaded")) {
        operator.forget();
      }
    });
    await sendPrepared(ready());
    stop();
    expect([left(), past()]).toEqual([["upload"], ["interrupted uploaded"]]);
    // It is in no doubt: no busy dataset is put down to it, and it goes with the next write's end at a lock.
    await unlock();
    onImport = () => reply(409, refusal("DATASET_BUSY"));
    await sendPrepared(ready());
    expect(fates.live().map(({ state }) => [state.kind, "own" in state])).toEqual([["refused", false]]);
    operator.forget();
    expect(past()).toEqual(["refused"]);
  });

  it("a lock and an unlock while a file is sent, with a server that answers all the same: its import never leaves", async () => {
    aborts = false;
    let answer: () => void = () => undefined;
    onUpload = (call) =>
      new Promise((resolve) => {
        answer = () => {
          resolve(uploaded(call));
        };
      });
    await unlock();
    const running = sendPrepared(ready());
    await settle();
    operator.forget();
    await unlock();
    answer();
    await running;
    await settle();
    expect([left(), live(), past()]).toEqual([["upload"], [], ["interrupted uploading"]]);
  });
});

// ---------------------------------------------------------------------------------------------
// Every order.

type Step = "send" | "second" | "answer" | "refuse" | "lose" | "lock" | "unlock" | "dismiss";

/** A write of the model: an import with how far it came, or a rejection. */
interface Told {
  readonly write: "import" | "reject";
  readonly state: string;
  readonly phase: "uploading" | "importing" | null;
}

/** What the model knows: written from D464 and D473 alone. */
interface Model {
  readonly locked: boolean;
  readonly queue: boolean;
  readonly pending: null | { readonly write: "import" | "reject"; readonly phase: "uploading" | "importing" | null; readonly late: boolean };
  readonly live: readonly Told[];
  readonly past: readonly Told[];
  readonly left: readonly string[];
}

const START: Model = { locked: false, queue: true, pending: null, live: [], past: [], left: [] };

/** Nothing is known of a write: it was sent, and nobody heard. A file whose import never left made nothing. */
const inDoubt = ({ state, phase }: Told): boolean => ["out", "unknown", "interrupted"].includes(state) && phase !== "uploading";
const keeps = (every: readonly Told[]): readonly Told[] => every.filter((one, index) => inDoubt(one) || index === every.findLastIndex((other) => !inDoubt(other)));
const worded = ({ write, state, phase }: Told): string => `${write === "reject" ? "reject " : ""}${state}${phase === null ? "" : ` ${phase}`}`;

function steps(model: Model): Step[] {
  const found: Step[] = model.locked ? ["unlock"] : ["send", "lock"];
  if (!model.locked && model.queue) {
    found.push("second");
  }
  if (model.pending !== null) {
    found.push("answer", "refuse", "lose");
  }
  if (model.past.length > 0 || model.live.some((one) => one.state !== "out")) {
    found.push("dismiss");
  }
  return found;
}

function after(model: Model, step: Step, ends: boolean): Model {
  const { pending } = model;
  const end = (state: string, phase: Told["phase"]): Model =>
    pending?.late === true ? { ...model, pending: null } : { ...model, pending: null, live: keeps(model.live.map((one) => (one.state === "out" ? { ...one, state, phase } : one))) };
  const begin = (write: Told["write"], phase: Told["phase"], leaves: string): Model => ({
    ...model,
    pending: { write, phase, late: false },
    live: [...model.live, { write, state: "out", phase }],
    left: [...model.left, leaves],
  });
  switch (step) {
    case "send":
      return pending === null ? begin("import", "uploading", "upload") : model;
    case "second":
      return pending === null ? { ...begin("reject", null, "reject"), queue: false } : model;
    case "answer":
      if (pending?.phase === "uploading" && !pending.late) {
        // The one step in which the import leaves.
        return {
          ...model,
          pending: { ...pending, phase: "importing" },
          live: model.live.map((one) => (one.state === "out" ? { ...one, phase: "importing" } : one)),
          left: [...model.left, "import"],
        };
      }
      return end("done", null);
    case "refuse":
      return end("refused", null);
    case "lose":
      return end("unknown", pending?.phase ?? null);
    case "lock":
      return {
        ...model,
        locked: true,
        queue: false,
        live: [],
        past: keeps([...model.past, ...model.live.map((one) => (one.state === "out" ? { ...one, state: "interrupted" } : one))]),
        pending: pending === null || ends ? null : { ...pending, late: true },
      };
    case "unlock":
      return { ...model, locked: false, queue: true };
    case "dismiss":
      return { ...model, live: model.live.filter((one) => one.state === "out"), past: pending?.late === true ? model.past.filter((_one, index) => index === model.past.findLastIndex((other) => other.state === "interrupted")) : [] };
  }
}

describe("every order of the steps, six long after the import is sent, against a model", () => {
  it.each([
    ["a request ends at a lock, as a browser's does", true],
    ["the server answers after a lock all the same", false],
  ])("%s", async (_what, ends) => {
    aborts = ends;
    const D = idOf(boxText("orchard"));
    if (D === null) {
      throw new Error("no id");
    }
    const wrong: string[] = [];
    const reached = new Set<string>();
    let runs = 0;
    let queue: Extract<Awaited<ReturnType<typeof readQueue>>, { readonly kind: "ok" }>["value"] | null = null;
    const waiting: { readonly call: Call | null; readonly settle: (response: Response | Error) => void }[] = [];
    const running: Promise<Sending>[] = [];
    const held = (call: Call | null): Promise<Response> =>
      new Promise((resolve, reject) => {
        waiting.push({
          call,
          settle: (response) => {
            if (response instanceof Error) {
              reject(response);
            } else {
              resolve(response);
            }
          },
        });
      });
    onUpload = held;
    onImport = held;
    onReject = () => held(null);

    const act = async (step: Step): Promise<void> => {
      switch (step) {
        case "send":
          running.push(sendPrepared(ready()));
          break;
        case "second": {
          const [first] = queue?.proposals ?? [];
          const made = queue === null || first === undefined ? null : prepareReject(queue, first);
          if (made !== null && "groups" in made) {
            running.push(sendPrepared(made));
          }
          break;
        }
        case "answer": {
          const last = waiting.pop();
          last?.settle(last.call === null ? reply(200, REJECTED) : isUpload(last.call) ? uploaded(last.call) : reply(200, published()));
          break;
        }
        case "refuse":
          waiting.pop()?.settle(reply(409, refusal("CONFLICT")));
          break;
        case "lose":
          waiting.pop()?.settle(new TypeError("Failed to fetch"));
          break;
        case "lock":
          operator.forget();
          break;
        case "unlock": {
          await unlock();
          const read = await readQueue(D);
          queue = read.kind === "ok" ? read.value : null;
          break;
        }
        case "dismiss":
          for (const { id } of [...fates.live(), ...fates.past()]) {
            fates.dismiss(id);
          }
          break;
      }
      await settle();
    };

    const run = async (order: readonly Step[]): Promise<void> => {
      waiting.length = 0;
      calls = [];
      await act("unlock");
      let model = START;
      for (const step of order) {
        await act(step);
        model = after(model, step, ends);
        const found = JSON.stringify([live(), past(), left(), operator.view().locked]);
        const want = JSON.stringify([model.live.map(worded), model.past.map(worded), model.left, model.locked]);
        reached.add([...model.live.map(worded), "|", ...model.past.map(worded)].join(" "));
        if (found !== want) {
          wrong.push(`${order.join(", ")} at ${step}: ${found} for ${want}`);
          break;
        }
      }
      operator.forget();
      waiting.pop()?.settle(new TypeError("ended"));
      await Promise.all(running.splice(0));
      empty();
      runs += 1;
    };

    const walk = async (order: readonly Step[], model: Model): Promise<void> => {
      if (order.length === 7) {
        await run(order);
        return;
      }
      for (const step of steps(model)) {
        await walk([...order, step], after(model, step, ends));
      }
    };
    await walk(["send"], after(START, "send", ends));
    expect(wrong.slice(0, 5)).toEqual([]);
    expect(runs).toBeGreaterThan(1000);
    for (const state of ["out uploading |", "out importing |", "done |", "refused |", "unknown uploading |", "unknown importing |", "| interrupted uploading", "| interrupted importing", "unknown importing reject out |", "out uploading | interrupted importing"]) {
      expect([...reached], state).toContain(state);
    }
  }, 600_000);
});

// ---------------------------------------------------------------------------------------------

describe("the clocks", () => {
  it("45 seconds without news are told of each phase from its own start, and the next step ends them", async () => {
    await unlock();
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    let answer: (response: Response) => void = () => undefined;
    const held = (): Promise<Response> =>
      new Promise((resolve) => {
        answer = resolve;
      });
    onUpload = held;
    onImport = held;
    const slow = (): unknown[] => fates.live().map(({ state }) => (state.kind === "out" ? [state.phase, state.slow] : state.kind));
    const running = sendPrepared(ready());
    await settle();
    vi.advanceTimersByTime(SLOW_MS - 1);
    expect(slow()).toEqual([["uploading", false]]);
    vi.advanceTimersByTime(1);
    expect(slow()).toEqual([["uploading", true]]);
    answer(reply(200, uploadedJson("csv", 7)));
    await settle();
    expect(slow()).toEqual([["importing", false]]);
    vi.advanceTimersByTime(SLOW_MS - 1);
    expect(slow()).toEqual([["importing", false]]);
    vi.advanceTimersByTime(1);
    expect(slow()).toEqual([["importing", true]]);
    answer(reply(200, published()));
    await running;
    vi.advanceTimersByTime(SLOW_MS * 4);
    expect(slow()).toEqual(["done"]);
  });

  it("a phase that begins within the 45 seconds of the one before is told as itself when these are over, and at a lock", async () => {
    await unlock();
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    let answer: (response: Response) => void = () => undefined;
    onUpload = () => new Promise((resolve) => (answer = resolve));
    onImport = () => new Promise(() => undefined);
    const running = sendPrepared(ready());
    await settle();
    vi.advanceTimersByTime(10_000);
    answer(reply(200, uploadedJson("csv", 7)));
    await settle();
    // 46 seconds since the file was sent, and 36 since its import left.
    vi.advanceTimersByTime(SLOW_MS - 9000);
    expect(fates.live().map((fate) => fate.state)).toEqual([{ kind: "out", slow: false, phase: "importing" }]);
    vi.advanceTimersByTime(9000);
    expect(fates.live().map((fate) => fate.state)).toEqual([{ kind: "out", slow: true, phase: "importing" }]);
    operator.forget();
    await running;
    expect(past()).toEqual(["interrupted importing"]);
  });

  /** A client on clocks this test moves; `jump`, with no timer run, as over a suspend. */
  function clocked(): { readonly client: Curator; readonly pass: (ms: number) => void; readonly jump: (ms: number) => void } {
    let now = 1_000_000;
    const ticks = new Map<number, () => void>();
    let ids = 0;
    const client = createCurator(
      { monotonic: () => now, wall: () => now },
      {
        set: (tick) => {
          ids += 1;
          ticks.set(ids, tick);
          return ids;
        },
        clear: (id) => {
          ticks.delete(id as number);
        },
      },
    );
    return {
      client,
      jump: (ms) => {
        now += ms;
      },
      pass: (ms) => {
        now += ms;
        for (const tick of [...ticks.values()]) {
          tick();
        }
      },
    };
  }

  it.each(["uploading", "importing"] as const)("ten minutes without activity lock the page %s: an import is no activity and holds no lock off", async (phase) => {
    const { client, pass } = clocked();
    const never = (): Promise<Response> => new Promise(() => undefined);
    onUpload = phase === "uploading" ? never : uploaded;
    onImport = never;
    await unlock(client);
    pass(IDLE_LIMIT_MS / 2);
    let ended: UploadOutcome | ImportOutcome | null = null;
    const running = client.upload(of(csv())).then(async (first) => {
      ended = first.kind === "done" ? await client.importUploaded(first.uploaded) : first;
    });
    await settle();
    expect(left()).toEqual(phase === "uploading" ? ["upload"] : ["upload", "import"]);
    pass(IDLE_LIMIT_MS / 2 - 1);
    expect(client.view().locked).toBe(false);
    pass(2);
    expect(client.view()).toEqual({ locked: true, reason: "idle" });
    await running;
    expect(ended).toEqual({ kind: "unknown" });
    client.forget();
  });

  it("the limit passed over a suspend, before any timer ran: a press sends nothing, the token's own request included", async () => {
    const { client, jump } = clocked();
    await unlock(client);
    jump(IDLE_LIMIT_MS + 1);
    calls = [];
    expect(await client.upload(of(csv()))).toEqual({ kind: "unsent", why: "locked" });
    expect([calls, client.view()]).toEqual([[], { locked: true, reason: "idle" }]);
  });

  it("the limit passed as the import would leave: it does not", async () => {
    const { client, pass } = clocked();
    await unlock(client);
    const first = await client.upload(of(csv()));
    if (first.kind !== "done") {
      throw new Error(first.kind);
    }
    pass(IDLE_LIMIT_MS + 1);
    expect((await client.importUploaded(first.uploaded)).kind).toBe("unsent");
    expect(left()).toEqual(["upload"]);
  });
});
