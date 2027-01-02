/**
 * A re-import (D475): the import of a file over the release that `readReplaces` gave, by the client and as the write seam's
 * one write. What it shares with an import (its upload, its phases, its clocks, its orders over a lock) is
 * `import-writes.test.ts`'s; here is what is its own.
 *
 * - **Sent.** Its two requests whole: the body has the upload, the two names and the release, and no member more.
 * - **Shown.** Every part of what it replaces and every member of what it sends.
 * - **Offered.** Each reason why not, from the reading and from the file; and the client's own hold of both.
 * - **Answers.** Every status 200 to 599 by twenty-two kinds of body, against a table of this file that reads nothing of
 *   `verdict.ts` or `writes.ts`: what it is told as, and with what of the server's.
 *
 * Mutants, each killed here: `expected` left out, or of another reading; a reading from before a write ended, or from before a
 * lock; a dataset's or a table's label sent for its name; the name of a second table; the dataset's name left out, or another
 * one sent than was shown; the file's name shown unlike the one sent; the re-import sent as an import, or its fate told as
 * one's; a release with no importer, with a pack's, with tables left out or without one name offered; a table that is withheld,
 * or a setting, left out of what is shown; a loss told as a withdrawal, before a lock or after one; a question told of where the
 * server refuses for something else too; "nothing changes" told as any refusal; a 5xx or a repeat told as refused; a busy
 * dataset without this page's own import or re-import of which nothing is known.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { boxText, readText } from "../../src/api/box";
import type { Importing } from "../../src/api/curator";
import type { JsonOut } from "../../src/api/json";
import { operator } from "../../src/api/operator";
import { type ReadAnswer, readDataset, readReplaces } from "../../src/api/reads";
import { idOf, shownWhole, type Whole } from "../../src/api/text";
import { fates, type Prepared, prepareImport, prepareOpen, prepareReimport, sendPrepared } from "../../src/api/writes";
import { all } from "./groups-support";
import { CSRF, refusal, reply, settle, STATE, TOKEN } from "./operator-support";

const NAME = "Ada Example";
const HEX = "0123456789abcdef".repeat(4);
const RELEASE = `sha256:${"b".repeat(64)}`;
type Json = Readonly<Record<string, unknown>>;

/** A table whose label, file and id are each another text than the name it is found again by. */
const table = (over: Json = {}): Json => ({ id: "trees_2", label: "My trees", kind: "file", original_name: "old.csv", name: "the trees", withheld: true, curated: 2, ...over });
const replacesJson = (over: Json = {}): string =>
  JSON.stringify({
    dataset: "orchard",
    label: 2,
    release: RELEASE,
    label_held: { value: "The orchard", status: "asserted" },
    name_held: { value: "orchard", status: "imported" },
    name: "orchard 2027",
    min_cell_count: 5,
    allow_row_ids: false,
    importers: ["aibi.files"],
    curated: 1,
    tables: [table()],
    ...over,
  });
const published = (over: Json = {}): string => JSON.stringify({ dataset: "orchard", label: 3, manifest: `sha256:${"c".repeat(64)}`, notes: [], changes: [{ descriptor: "trees_2.age", pointer: "", happened: "gone" }], ...over });

interface Call {
  readonly url: string;
  readonly method: string;
  readonly body: unknown;
}
let calls: Call[] = [];
let read: () => string = () => replacesJson();
let onUpload: (call: Call) => Response | Promise<Response>;
let onImport: () => Response | Promise<Response>;
const posts = (): string[] => calls.filter(({ method }) => method === "POST").map(({ url }) => url);
const uploaded = (call: Call): Response => reply(200, JSON.stringify({ dataset: "orchard", upload: `${HEX}.${call.url.split("=").at(-1) ?? ""}`, bytes: (call.body as File).size }));
const lose = (): Promise<Response> => Promise.reject(new TypeError("Failed to fetch"));

beforeEach(() => {
  calls = [];
  read = () => replacesJson();
  onUpload = uploaded;
  onImport = () => reply(200, published());
  vi.stubGlobal("fetch", (url: string, init?: RequestInit): Promise<Response> => {
    const call: Call = { url, method: init?.method ?? "GET", body: init?.body ?? null };
    calls.push(call);
    return new Promise((resolve, reject) => {
      init?.signal?.addEventListener("abort", () => {
        reject(new DOMException("aborted", "AbortError"));
      });
      const answer = url === "/operator/csrf" ? reply(200, JSON.stringify({ csrf: CSRF })) : call.method === "GET" ? reply(200, read()) : url.includes("/uploads") ? onUpload(call) : onImport();
      Promise.resolve(answer).then(resolve, reject);
    });
  });
});

const dismiss = (): void => {
  for (const { id } of [...fates.live(), ...fates.past()]) {
    fates.dismiss(id);
  }
};

afterEach(async () => {
  operator.forget();
  await settle();
  dismiss();
  vi.unstubAllGlobals();
});

const unlock = async (): Promise<void> => {
  expect((await operator.unlock(TOKEN, NAME)).kind).toBe("unlocked");
};

async function replaced(dataset = "orchard"): Promise<ReadAnswer<"replaces">> {
  const id = idOf(boxText(dataset));
  const outcome = id === null ? null : await readReplaces(id);
  if (outcome?.kind !== "ok") {
    throw new Error(outcome?.kind ?? "no id");
  }
  return outcome.value;
}

/** The text of a name that is shown whole. */
function exact(whole: Whole): string | null {
  const shown = shownWhole(whole);
  return shown.kind === "text" ? readText(shown.text) : null;
}

const csv = (name = "patients (1).csv", text = "tree\n1\n"): File => new File([text], name);

function ready(made: ReturnType<typeof prepareReimport | typeof prepareImport>): Prepared {
  if ("kind" in made) {
    throw new Error(`not offered: ${made.why}`);
  }
  return made;
}
const again = async (file = csv(), original: string | null = null): Promise<Prepared> => ready(prepareReimport(await replaced(), file, original));
const why = (made: ReturnType<typeof prepareReimport>): string => ("kind" in made ? made.why : "offered");

describe("what is sent, and shown before it", () => {
  it.each([
    ["under the name of the one table that is there, with the file's own ending", "patients (1).CSV", null, "the trees.csv", "csv"],
    ["under the name that is given", "patients (1).csv", "patients (1).csv", "patients (1).csv", "csv"],
    ["a workbook, whose name names no table", "trees.xlsx", "trees.xlsx", "trees.xlsx", "xlsx"],
  ])("%s", async (_what, name, original, given, extension) => {
    await unlock();
    const made = await again(csv(name), original);
    calls = [];
    expect(await sendPrepared(made)).toEqual({ kind: "sent", made: true });
    expect(calls.map(({ url }) => url)).toEqual(["/operator/csrf", `/operator/datasets/orchard/uploads?extension=${extension}`, "/operator/datasets/orchard/reimport"]);
    expect(calls.at(-1)?.body).toBe(JSON.stringify({ source: { upload: `${HEX}.${extension}` }, original_name: given, name: "orchard 2027", expected: RELEASE }));
    expect(all(made.groups).find(([role]) => role === "file")?.[1]).toEqual([
      ["chosen", name],
      ["size", { size: 7 }],
      ["format", extension],
      ["file-name", given],
      ["effect", extension === "csv" ? "<names-table>" : "<names-sheets>"],
      ["release-name", "orchard 2027"],
    ]);
    const [fate] = fates.live();
    expect(fate?.operation === "reimport" && [readText(fate.replaced.release), exact(fate.sent.original.shown), exact(fate.sent.name.shown), fate.state.kind, "published" in fate.state]).toEqual([RELEASE, given, "orchard 2027", "done", true]);
    expect(fates.imports()).toBe(0);
  });

  it("its fate keeps what the form of each name does not tell", async () => {
    await unlock();
    read = () => replacesJson({ name: "the orchard " });
    await sendPrepared(ready(prepareReimport(await replaced(), csv(), "a\\u200b.csv")));
    const [fate] = fates.live();
    expect(fate?.operation === "reimport" && [fate.sent.original.untold, fate.sent.name.untold]).toEqual([["spelled"], ["edges"]]);
  });

  it("all of the release that is replaced is shown: its settings, and of each table whether it is withheld", async () => {
    await unlock();
    read = () => replacesJson({ tables: [table(), table({ id: "visits", label: "Visits", name: null, withheld: false })] });
    const shown = all((await again(csv(), "a.csv")).groups);
    expect(shown.map(([role]) => role)).toEqual(["where", "replaced", "replaced-tables", "file", "consequence"]);
    expect(shown.slice(0, 3)).toEqual([
      ["where", [["dataset", "orchard"]]],
      [
        "replaced",
        [["latest", { number: "2" }], ["manifest", RELEASE], ["held-label", "The orchard"], ["held-name", "orchard"], ["held-count", { number: "5" }], ["held-row-ids", "<not-allowed>"]],
      ],
      [
        "replaced-tables",
        [
          ["entry", [["table", "trees_2"], ["table-label", "My trees"], ["table-name", "the trees"], ["table-withheld", "<withheld>"]]],
          ["entry", [["table", "visits"], ["table-label", "Visits"], ["table-name", "<none>"], ["table-withheld", "<not-withheld>"]]],
        ],
      ],
    ]);
    const over = ["imports", "serves-new", "file-seen", "settings-stay", "rest-goes", "asks-first", "shows-unasked", "proposals-wait", "file-kept", "locks"];
    expect(shown.at(-1)).toEqual(["consequence", [...over.map((word) => ["effect", `<${word}>`]), ["recorded-as", NAME]]]);
    read = () => replacesJson({ label_held: { value: null, status: null }, name_held: { value: null, status: null }, min_cell_count: null, allow_row_ids: true });
    expect(all((await again()).groups)[1]?.[1]).toEqual([["latest", { number: "2" }], ["manifest", RELEASE], ["held-label", "<none>"], ["held-name", "<none>"], ["held-count", "<none>"], ["held-row-ids", "<allowed>"]]);
  });
});

describe("where it is not offered", () => {
  it.each([
    ["an importer more", { importers: ["aibi.files", "onco"] }, "importers"],
    ["a database's", { importers: ["aibi.databases"] }, "importers"],
    ["none that names one", { importers: [] }, "no-importer"],
    ["tables left out", { tables_truncated: 1 }, "not-whole"],
    ["more tables than one confirmation shows", { tables: Array.from({ length: 1_001 }, () => table()) }, "not-whole"],
    ["eight tables, whose labels together are more than one confirmation shows", { tables: Array.from({ length: 8 }, () => table({ label: "x".repeat(9_000) })) }, "not-whole"],
    ["a name of more tabs than are shown", { name: `a${"\t".repeat(1_001)}b` }, "not-whole"],
    ["no one name that keeps both", { name: null }, "no-name"],
  ])("of a release with %s, whatever name the file is given", async (_what, over, reason) => {
    await unlock();
    read = () => replacesJson(over);
    expect(why(prepareReimport(await replaced(), csv(), "a.csv"))).toBe(reason);
  });

  it("of a release with seven such tables it is", async () => {
    await unlock();
    read = () => replacesJson({ tables: Array.from({ length: 7 }, () => table({ label: "x".repeat(9_000) })) });
    expect(why(prepareReimport(await replaced(), csv(), "a.csv"))).toBe("offered");
  });

  it.each([
    ["two tables", { tables: [table(), table({ id: "b" })] }, "a.csv"],
    ["no table", { tables: [] }, "a.csv"],
    ["a table whose name is not known", { tables: [table({ name: null })] }, "a.csv"],
    ["a file that names no table itself", {}, "a.zip"],
  ])("under the one table's name, with %s; under a name of its own it is", async (_what, over, name) => {
    await unlock();
    read = () => replacesJson(over);
    const shown = await replaced();
    expect([why(prepareReimport(shown, csv(name), null)), why(prepareReimport(shown, csv(name), name))]).toEqual(["table", "offered"]);
  });

  it.each([
    ["a file of no format that is read", "a.pdf", "x", null, "extension"],
    ["an empty file", "a.csv", "", null, "empty"],
    ["a name that holds the token", "a.csv", "x", `${TOKEN}.csv`, "original"],
    ["a name with a slash", "a.csv", "x", "b/a.csv", "unlike"],
  ])("of %s", async (_what, name, text, original, reason) => {
    await unlock();
    expect(why(prepareReimport(await replaced(), csv(name, text), original))).toBe(reason);
  });

  it("from a reading of an earlier unlock, a copy of one, one asked for before a write ended, or while the page is locked; nor of a file twice", async () => {
    await unlock();
    const first = await replaced();
    expect(why(prepareReimport({ ...first }, csv(), null))).toBe("node");
    const file = csv();
    await sendPrepared(ready(prepareReimport(first, file, null)));
    expect(why(prepareReimport(first, csv(), null))).toBe("behind");
    expect([fates.behind(first), why(prepareReimport(await replaced(), file, null))]).toEqual([true, "spent"]);
    const second = await replaced();
    operator.forget();
    expect(why(prepareReimport(second, csv(), null))).toBe("node");
    await unlock();
    expect(why(prepareReimport(second, csv(), null))).toBe("node");
  });

  it("one shown before a write ended, or before a lock, does not leave", async () => {
    await unlock();
    const shown = await again();
    await sendPrepared(await again(csv("b.csv")));
    calls = [];
    expect(await sendPrepared(shown)).toEqual({ kind: "unsent", why: "refused" });
    const other = await again(csv("c.csv"));
    operator.forget();
    await unlock();
    calls = [];
    expect([await sendPrepared(other), calls]).toEqual([{ kind: "unsent", why: "refused" }, []]);
  });
});

describe("the client's own hold of it", () => {
  const node = async (): Promise<JsonOut> => {
    const outcome = await operator.replaces("orchard");
    return outcome.kind === "answer" ? outcome.body : null;
  };

  it("sends nothing of another dataset or under another name than its reading's, nor of a reading it did not make, of an earlier unlock, or of before a write", async () => {
    await unlock();
    const replaces = await node();
    const made = operator.reimporting(replaces, csv(), null);
    if (typeof made === "string") {
      throw new Error(made);
    }
    const send = async (over: Partial<Importing & { replaces: JsonOut }>): Promise<unknown> => {
      calls = [];
      const outcome = await operator.upload({ ...made, ...over });
      return [outcome.kind === "unsent" ? outcome.why : outcome.kind, posts()];
    };
    expect(await send({ dataset: "grove" })).toEqual(["origin", []]);
    expect(await send({ name: "another" })).toEqual(["origin", []]);
    expect(await send({ name: null })).toEqual(["origin", []]);
    expect(await send({ replaces: null })).toEqual(["node", []]);
    expect(await send({ replaces: structuredClone(replaces) })).toEqual(["node", []]);
    // The member is there, with nothing in it: a re-import that has lost its node, and no import.
    expect(await send(Object.fromEntries([["replaces", undefined]]))).toEqual(["node", []]);
    expect((await send({})) as unknown[]).toEqual(["done", ["/operator/datasets/orchard/uploads?extension=csv"]]);
    const sent = operator.reimporting(await node(), csv(), null);
    const outcome = typeof sent === "string" ? null : await operator.upload(sent);
    await operator.importUploaded(outcome?.kind === "done" ? outcome.uploaded : null);
    expect(await send({})).toEqual(["behind", []]);
    operator.forget();
    await unlock();
    expect(await send({})).toEqual(["stale", []]);
  });
});

describe("what an answer makes of it", () => {
  const codes = (...given: readonly string[]): string => JSON.stringify({ refusals: given.map((code) => ({ code, path: null, message: [{ text: "The server's words." }], alternatives: [] })) });
  /** What each list of refusals is told as where the server's status says that it refused: §6 of D475's plan. */
  const REFUSED: readonly (readonly [readonly string[], string])[] = [
    [["CURATION_MOVED"], "asks"],
    [["PROTECTION_LOST"], "asks"],
    [["CURATION_MOVED", "PROTECTION_LOST", "CURATION_MOVED"], "asks"],
    [["CURATION_MOVED", "INVALID_VALUE"], "refused"],
    [["INVALID_VALUE", "PROTECTION_LOST"], "refused"],
    [["NO_CHANGE"], "unchanged"],
    [["NO_CHANGE", "INVALID_VALUE"], "unchanged"],
    [["CONFLICT"], "gone"],
    [["UNKNOWN_RELEASE"], "gone"],
    [["UNKNOWN_DATASET"], "gone"],
    [["RELEASE_WITHDRAWN"], "refused"],
    [["DATASET_BUSY"], "refused"],
    [["DATASET_EXISTS"], "refused"],
    [["PATH_NOT_CONFINED"], "refused"],
    [["A_CODE_TO_COME"], "refused"],
  ];
  const PLACE = refusal("LIMIT_EXCEEDED", { limit: { name: "concurrent_imports", max: 2 } });
  const BODIES: readonly (readonly [string, string, string | null])[] = [
    ["own", published(), null],
    ["of another dataset", published({ dataset: "other" }), null],
    ["of an import that names no release", published({ manifest: null }), null],
    ...REFUSED.map(([given, word]) => [given.join(), codes(...given), word] as const),
    ["ALREADY_SENT", codes("ALREADY_SENT"), "refused"],
    ["LIMIT_EXCEEDED", PLACE, "refused"],
    ["no refusal in it", '{"refusals":[]}', null],
    ["empty", "", null],
  ];
  /** The one word of a fate, as it is told before a lock. */
  const word = (): string => {
    const state = fates.live()[0]?.state;
    return state?.kind === "refused" ? (state.asks === true ? "asks" : state.unchanged === true ? "unchanged" : state.gone ? "gone" : state.withdrawn === true ? "withdrawn" : "refused") : `${state?.kind ?? "none"}${state?.kind === "unknown" && state.said !== undefined ? " said" : ""}`;
  };

  it("every status 200 to 599 by twenty-two kinds of body", async () => {
    expect(BODIES).toHaveLength(22);
    const wrong: string[] = [];
    const counts: Record<string, number> = {};
    for (let status = 200; status <= 599; status += 1) {
      for (const [kind, body, refused] of BODIES) {
        const bodiless = status === 204 || status === 205 || status === 304;
        if (bodiless && body !== "") {
          continue;
        }
        if (operator.view().locked) {
          await unlock();
        }
        const made = await again();
        onImport = () => new Response(bodiless ? null : body, { status, headers: { "Content-Type": "application/json" } });
        await sendPrepared(made);
        const want =
          status === 401
            ? "none"
            : status === 200 && kind === "own"
              ? "done"
              : refused === null || status < 400 || (status === 409 && kind === "ALREADY_SENT")
                ? "unknown"
                : status < 500 || (status === 503 && body === PLACE)
                  ? refused
                  : "unknown said";
        const got = word();
        counts[want] = (counts[want] ?? 0) + 1;
        if (got !== want || (status === 401 && fates.past()[0]?.state !== "not-made")) {
          wrong.push(`${String(status)} ${kind}: ${got} for ${want}`);
        }
        dismiss();
      }
    }
    expect(wrong.slice(0, 8)).toEqual([]);
    // 99 statuses by the lists of each word; the two that are refusals of any write, but the repeat's 409, and no place's 503.
    expect(counts).toEqual({ done: 1, none: 22, asks: 99 * 3, unchanged: 99 * 2, gone: 99 * 3, refused: 99 * 9 - 1 + 1, "unknown said": 100 * 17 - 1, unknown: 400 * 22 - 3 * 21 - 1 - 22 - 99 * 17 + 1 - (100 * 17 - 1) - 1 });
  }, 600_000);

  it.each(REFUSED)("%s, told after a lock as %s: one that came while it was out, and one that the lock came after", async (given, want) => {
    for (const late of [false, true]) {
      await unlock();
      onImport = () => reply(409, codes(...given));
      await sendPrepared(await again());
      if (!late) {
        operator.forget();
        expect(fates.past()).toEqual([{ id: expect.any(Number) as number, operation: "reimport", state: want }]);
      }
      operator.forget();
      dismiss();
    }
  });

  it("the codes are its own: an import refused so asks nothing, and a loss is a withdrawal's there", async () => {
    await unlock();
    const first = (): Prepared => ready(prepareImport({ dataset: "orchard", file: csv(), original: "a.csv", name: null }));
    onImport = () => reply(409, codes("PROTECTION_LOST"));
    await sendPrepared(first());
    expect(fates.live().map(({ operation, state }) => [operation, state.kind === "refused" && [state.withdrawn ?? false, state.asks ?? false]])).toEqual([["import_dataset", [true, false]]]);
    onImport = () => reply(409, codes("NO_CHANGE"));
    await sendPrepared(first());
    expect(word()).toBe("refused");
  });

  it("a lock while it is made, or while its file is sent: nothing is known of the one, and the other made nothing", async () => {
    for (const [held, phase] of [["reimport", "importing"], ["uploads", "uploading"]] as const) {
      await unlock();
      const made = await again();
      const never = new Promise<Response>(() => undefined);
      onImport = () => never;
      onUpload = held === "uploads" ? () => never : uploaded;
      const sending = sendPrepared(made);
      await settle();
      expect(posts().at(-1)).toContain(held);
      operator.forget();
      await sending;
      expect(fates.past()).toEqual([{ id: expect.any(Number) as number, operation: "reimport", state: "interrupted", phase }]);
      dismiss();
      onUpload = uploaded;
    }
  });

  it("busy: an import or a re-import of this page's of which nothing is known may be why, before a lock and after one", async () => {
    const first = (): Prepared => ready(prepareImport({ dataset: "orchard", file: csv(), original: "a.csv", name: null }));
    for (const lost of [first, again]) {
      for (const then of [first, again]) {
        for (const locked of [false, true]) {
          await unlock();
          onImport = lose;
          await sendPrepared(await lost());
          if (locked) {
            operator.forget();
            await unlock();
          }
          onImport = () => reply(409, codes("DATASET_BUSY"));
          await sendPrepared(await then());
          const state = fates.live().at(-1)?.state;
          expect(state?.kind === "refused" && state.own).toBe(true);
          dismiss();
          await sendPrepared(await then());
          const alone = fates.live().at(-1)?.state;
          expect(alone?.kind === "refused" && alone.own).toBe(undefined);
          operator.forget();
          dismiss();
        }
      }
    }
  });

  it("busy: of another write it is not said, whatever became of a re-import", async () => {
    await unlock();
    onImport = lose;
    await sendPrepared(await again());
    read = () => JSON.stringify({ ...(JSON.parse(STATE) as Json), dataset: "orchard", session: null });
    const id = idOf(boxText("orchard"));
    const state = id === null ? null : await readDataset(id);
    const open = state?.kind === "ok" ? prepareOpen(state.value) : null;
    if (open === null || "kind" in open) {
      throw new Error("not offered");
    }
    onImport = () => reply(409, codes("DATASET_BUSY"));
    await sendPrepared(open);
    expect(fates.live().map((fate) => [fate.operation, fate.state.kind, fate.state.kind === "refused" && fate.state.own])).toEqual([["reimport", "unknown", false], ["open", "refused", undefined]]);
  });
});
