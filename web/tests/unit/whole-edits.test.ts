/**
 * The confirmation of all of a relationship, a coverage or an endpoint (D486; row R87d): what it shows, held to the
 * descriptor by oracles that read its JSON alone; what it says that a re-import does, and what a single text of one says,
 * held to the file that the server's own test holds to real re-imports (`test_statement_imports.py`); and what is asked and sent.
 * Its place on the page is `edits.test.tsx`'s, and that such a field is not confirmed by itself `edit-writes.test.ts`'s.
 *
 * Mutants: one stated field among proposed ones not told, or told at another field; the evidence, or what is settled, of one
 * field alone; a mapping, or where a coverage's tables are said, left out or said of another kind; that it can go without a
 * question not said, or said where it is asked for; pointers sent, or an answer with pointers, or of another descriptor, taken;
 * a second press sent; the change offered where it is not whole.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { readText, readWhole } from "../../src/api/reads";
import { CHANGES_MAX, fates, type Group, prepareEdit, sendPrepared } from "../../src/api/writes";
import { all, why } from "./groups-support";
import { HANDLE, refusal, reply, type Server, server } from "./operator-support";
import { answers, type Answers, curated, descriptorOf, digest, editedJson, editPreviewOf, held, offered, readPart, readShown, readState, readTheEdit, SESSION, type Shown, takeOver } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

type Json = Readonly<Record<string, unknown>>;
type Kind = "relationship" | "coverage" | "endpoint";

const KINDS: readonly Kind[] = ["relationship", "coverage", "endpoint"];
const ID = "rel:harvests.tree_id";
const WHOLE = { op: "confirm", descriptor: ID };

let page: Server;
let given: Answers;

beforeEach(() => {
  page = server();
  given = answers(page);
});

afterEach(() => {
  page.end();
});

function holding(fields: readonly Json[], kind: Kind): void {
  given.descriptors = () => reply(200, JSON.stringify({ dataset: "orchard", session: SESSION.session, draft: SESSION.draft, total: 1, descriptors: [held(ID, kind)] }));
  given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, kind, fields })));
}

/** A descriptor of a kind with these fields, read in the session the page holds. */
async function shownWith(fields: readonly Json[], kind: Kind): Promise<Shown> {
  holding(fields, kind);
  const state = await readState();
  const [listed] = (await readPart(state)).descriptors;
  if (listed === undefined) {
    throw new Error("no descriptor");
  }
  return readShown(state, listed);
}

/** What is prepared of the confirmation of all of it. */
async function whole(fields: readonly Json[], kind: Kind, body: Json = {}): Promise<ReturnType<typeof prepareEdit>> {
  const shown = await shownWith(fields, kind);
  given.edits = () => reply(200, JSON.stringify(editPreviewOf({ edits: [WHOLE], ...body })));
  const outcome = await readWhole("confirm", shown);
  if (outcome.kind !== "ok") {
    throw new Error(outcome.kind);
  }
  return prepareEdit(outcome.value);
}

/** What the confirmation says it does, in order: its words, and the fields that it names after one. */
function effects(groups: readonly Group[]): readonly string[] {
  const found = all(groups).find(([role]) => role === "consequence")?.[1] as readonly (readonly [string, string])[];
  return found.map(([, shown]) => shown.replace(/^<|>$/gu, ""));
}

const proposed = (more: Json = {}): Json => curated({ status: "proposed", by: "importer:aibi", evidence: undefined, inferred: { value: 1 }, ...more });
const at = (pointer: string, entry?: Json): Json => ({ pointer, held: { value: "x", ...(entry === undefined ? {} : { entry }) } });

describe("what the confirmation of all of a descriptor says", () => {
  it("whose names it replaces, what evidence it drops and what it settles, each with the fields of which it is so and no other", async () => {
    await takeOver();
    const mine = ["names-replaced", "evidence-all-dropped", "settles-all", "maps", "joins-elsewhere", "import-asks", "import-fills"];
    const entries: Readonly<Record<string, readonly (readonly [Json | undefined, readonly string[]])[]>> = {
      // One that somebody stated, alone among what an import gave; one the source declares; one with no entry.
      one: [[proposed(), ["settles-all"]], [curated({ inferred: { value: 1 } }), ["names-replaced", "evidence-all-dropped"]], [proposed({ status: "imported_default" }), ["settles-all"]], [proposed({ status: "imported" }), []], [undefined, []]],
      none: [[proposed({ status: "imported" }), []], [proposed({ status: "imported", evidence: "Read." }), ["evidence-all-dropped"]]],
      every: [[curated({ evidence: undefined, inferred: { value: 1 } }), ["names-replaced"]], [curated({ evidence: undefined }), ["names-replaced"]]],
    };
    const pointers = ["/label", "/definition", "/fields/role", "/fields/other", "/extensions/onco/study"];
    for (const kind of KINDS) {
      for (const [name, rows] of Object.entries(entries)) {
        for (const mapped of [false, true]) {
          const fields = [...rows.map(([entry], n) => at(pointers[n] ?? "", entry)), at("/fields/hides", proposed({ status: "imported" })), ...(mapped ? [at("/fields/maps_to", proposed({ status: "imported" }))] : [])];
          const found = effects(offered(await whole(fields, kind)).groups);
          const from = found.findIndex((word) => mine.includes(word));
          const wanted = [
            ...["names-replaced", "evidence-all-dropped", "settles-all"].flatMap((word) => {
              const of = rows.flatMap(([, words], n) => (words.includes(word) ? [pointers[n] ?? ""] : []));
              return of.length === 0 ? [] : [word, ...of];
            }),
            ...(mapped ? ["maps"] : []),
            ...(kind === "coverage" ? ["joins-elsewhere"] : []),
            "import-asks",
            "import-fills",
          ];
          expect(found.slice(from, from + wanted.length), `${kind} ${name} ${String(mapped)}`).toEqual(wanted);
          expect([found[0], found.slice(from + wanted.length)]).toEqual(["edits", ["readers", "asserts", "may-refuse", "Ada"]]);
        }
      }
    }
  });

  it("a removed field and a field with no value are none of these", async () => {
    await takeOver();
    const fields = [at("/label", proposed()), at("/fields/hides", proposed()), { pointer: "/fields/maps_to", tombstone: { version: 4, inferred: { value: "gone" } } }];
    expect(effects(offered(await whole(fields, "endpoint")).groups).slice(1, 6)).toEqual(["settles-all", "/label", "/fields/hides", "import-asks", "import-fills"]);
  });

  it("what a re-import does to it, and to a text of it that is confirmed, typed or removed, as the server's test meets each", async () => {
    interface Row {
      readonly does: "confirm" | "set" | "remove";
      readonly to: "a text" | "all of it";
      readonly descriptor: "imported" | "own";
      readonly text: "imported" | "own" | "removed" | "absent";
      readonly beside: "nothing" | "a statement" | "a removal" | "words alone";
      readonly says: readonly string[];
    }
    const rows = JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/statement-words.json"), "utf8")) as readonly Row[];
    expect(rows.length).toBe(22);
    await takeOver();
    const inferred = { value: 1 };
    for (const kind of KINDS) {
      for (const row of rows) {
        const own = row.descriptor === "own";
        // What an import gave is proposed still, or stated over it; what it did not give has no inference.
        const text = row.text === "removed" ? { pointer: "/definition", tombstone: { version: 4, inferred } } : at("/definition", row.text === "own" ? curated() : proposed());
        const besides = row.beside === "a removal" ? { pointer: "/fields/role", tombstone: { version: 4, inferred } } : null;
        const hiding = at("/fields/hides", own ? curated() : row.beside === "a statement" ? curated({ inferred }) : proposed());
        const fields = [at("/label", own ? curated() : proposed()), ...(row.text === "absent" ? [] : [text]), ...(row.beside === "words alone" ? [] : [hiding]), ...(besides === null ? [] : [besides])];
        const words = async (): Promise<readonly string[]> => {
          if (row.to === "all of it") {
            return effects(offered(await whole(fields, kind)).groups);
          }
          const shown = await shownWith(fields, kind);
          const edit = row.does === "set" ? { op: "set", descriptor: ID, pointer: "/definition", value: "Pear" } : row.does === "remove" ? { op: "remove", descriptor: ID, pointer: "/definition" } : { ...WHOLE, pointers: ["/definition"] };
          given.edits = () => reply(200, JSON.stringify(editPreviewOf({ edits: [edit] })));
          if (row.does !== "set") {
            return effects(offered(prepareEdit(await readTheEdit(row.does, shown, shown.fields[1]))).groups);
          }
          const outcome = await readText("/definition", shown, "Pear", null);
          if (outcome.kind !== "ok") {
            throw new Error(outcome.kind);
          }
          return effects(offered(prepareEdit(outcome.value)).groups);
        };
        expect((await words()).filter((word) => word.startsWith("import-")), `${kind} ${JSON.stringify(row)}`).toEqual(row.says);
      }
    }
  });

  it("an extension's member is one that can hide, and an endpoint's time_origin is not, which another kind's would be", async () => {
    await takeOver();
    const stated = curated({ inferred: { value: 1 } });
    for (const [kind, pointer, goes] of [
      ["endpoint", "/fields/time_origin", true],
      ["relationship", "/fields/time_origin", false],
      ["coverage", "/extensions/onco/study", false],
      ["endpoint", "/extensions/onco/study", false],
    ] as const) {
      const shown = await shownWith([at("/label", proposed()), at(pointer, stated)], kind);
      given.edits = () => reply(200, JSON.stringify(editPreviewOf({ edits: [{ ...WHOLE, pointers: ["/label"] }] })));
      expect(effects(offered(prepareEdit(await readTheEdit("confirm", shown))).groups).includes("import-goes"), `${kind} ${pointer}`).toBe(goes);
    }
  });
});

const FIELDS: readonly Json[] = [at("/label", proposed()), at("/definition", proposed()), at("/fields/cardinality", curated({ by: "operator:Bo", inferred: { value: 1 } }))];

describe("what is asked and sent", () => {
  it("the edit names the descriptor and no field, in the preview and in the change; pressed twice, it is sent once", async () => {
    await takeOver();
    const calls: unknown[] = [];
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
      if (typeof init?.body === "string") {
        calls.push(JSON.parse(init.body));
      }
      return real(url, init);
    });
    given.change = () => reply(200, editedJson());
    const made = offered(await whole(FIELDS, "relationship"));
    const [first, second] = await Promise.all([sendPrepared(made), sendPrepared(made)]);
    vi.stubGlobal("fetch", real);
    expect([first.kind, second.kind]).toEqual(["sent", "unsent"]);
    expect(calls).toEqual([
      { draft: SESSION.draft, edits: [WHOLE] },
      { handle: HANDLE, expected: SESSION.draft, state: digest("c"), edits_content: digest("e"), edits: [WHOLE] },
    ]);
    expect(fates.live().map(({ operation, state }) => [operation, state.kind])).toEqual([["confirm", "done"]]);
  });

  it("an answer of another edit is no answer: of one field, of every field by name, of another descriptor, of a removal", async () => {
    await takeOver();
    const shown = await shownWith(FIELDS, "relationship");
    for (const edit of [{ ...WHOLE, pointers: [] }, { ...WHOLE, pointers: ["/label"] }, { ...WHOLE, pointers: FIELDS.map(({ pointer }) => pointer) }, { ...WHOLE, descriptor: "rel:trees.site_id" }, { ...WHOLE, evidence: "Seen" }, { op: "remove", descriptor: ID, pointer: "" }, { op: "remove_descriptor", descriptor: ID }]) {
      given.edits = () => reply(200, JSON.stringify(editPreviewOf({ edits: [edit] })));
      expect((await readWhole("confirm", shown)).kind, JSON.stringify(edit)).toBe("unknown");
    }
    given.edits = () => reply(200, JSON.stringify(editPreviewOf({ edits: [WHOLE] })));
    expect((await readWhole("confirm", shown)).kind).toBe("ok");
  });

  it("is offered with as many changes as one confirmation shows, and not with one more, or with one the server gives without its value", async () => {
    await takeOver();
    const changes = (count: number): Json => ({ changes: Array.from({ length: count }, () => ({ descriptor: ID, pointer: "/label", happened: "curation" })) });
    expect(why(await whole(FIELDS, "relationship", changes(CHANGES_MAX)))).toBe("offered");
    expect(why(await whole(FIELDS, "relationship", changes(CHANGES_MAX + 1)))).toBe("not-whole");
    expect(why(await whole(FIELDS, "relationship", { changes: [{ descriptor: ID, pointer: "/fields/record_filter", kind: "coverage", happened: "changed", too_large: 7_000_000 }] }))).toBe("not-whole");
  });
});

describe("what becomes of it", () => {
  it("a refusal of it is told as a confirmation's, with the page's hold kept", async () => {
    await takeOver();
    given.change = () => reply(422, refusal("INVALID_VALUE"));
    await sendPrepared(offered(await whole(FIELDS, "endpoint")));
    expect(fates.live().at(-1)?.state.kind).toBe("refused");
    const { session } = await readState();
    expect(session !== null && fates.held(session)).toBe(true);
  });
});
