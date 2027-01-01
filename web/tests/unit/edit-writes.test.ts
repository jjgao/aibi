/**
 * The write seam's confirmation and removal of a field (D481): what each shows, held to the answer it was prepared from by
 * oracles that read the answer's JSON and the generated table alone; what it says besides, by the field and its entry, held
 * to a table written from SPEC; which fields are offered, held to the file the server's own test holds; why it is not
 * offered, every reason reached; and what is sent.
 *
 * - **Every leaf counts.** A preview with every member the generated table gives an `EditsPreview` is changed at one leaf
 *   at a time, and left without one optional member at a time: what the edit shows differs each time, or the answer is not
 *   of the edit that was asked for and is no answer at all.
 *
 * Mutants: a side, an entry, a tombstone, a flag, a list or a member of `disclosure` left out, or shown as another's; what is
 * hidden told after the rest; a removal called a confirmation; the name replaced, the evidence dropped, the descriptor
 * settled or a mapping put to use not said, or said where it is not so; an edit offered of a field that has no curation entry,
 * or a removal of one that something reads; a preview of another session, another draft, a copy, one of before a write or
 * one sent already offered; a guard of the server's left out of what is sent; one of two presses too many.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { readText } from "../../src/api/box";
import { operator } from "../../src/api/operator";
import { editsOf, readEdit, REMOVABLE } from "../../src/api/reads";
import { CHANGES_MAX, fates, type Group, prepareEdit, sendPrepared } from "../../src/api/writes";
import { all, another, leaves, leavesSaid, put, shaped, why, without } from "./groups-support";
import { HANDLE, refusal, reply, type Server, server } from "./operator-support";
import { answers, type Answers, change, curated, descriptorOf, digest, disclosureOf, editedJson, editJson, type EditPreview, editPreviewOf, held, offered, readPart, readShown, readState, readTheEdit, SESSION, type Shown, stateJson, takeOver } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

type Json = Readonly<Record<string, unknown>>;
type Op = "confirm" | "remove";
type Kind = "dataset" | "table" | "column" | "relationship" | "coverage" | "endpoint";

let page: Server;
let given: Answers;

beforeEach(async () => {
  page = server();
  given = answers(page);
  await takeOver();
});

afterEach(() => {
  page.end();
});

/** A descriptor of a kind with these fields, read in the session the page holds. */
async function shownWith(fields: readonly Json[], kind: Kind = "table"): Promise<Shown> {
  given.descriptors = () => reply(200, JSON.stringify({ dataset: "orchard", session: SESSION.session, draft: SESSION.draft, total: 1, descriptors: [held("trees", kind)] }));
  given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, kind, fields })));
  const state = await readState();
  const [listed] = (await readPart(state)).descriptors;
  if (listed === undefined) {
    throw new Error("no descriptor");
  }
  return readShown(state, listed);
}

const FIELD = { pointer: "/label", held: { value: "Trees", entry: curated() } };

/** What an edit of a descriptor's one field would change, from this answer. */
async function preview(body: Json = {}, op: Op = "confirm", field: Json = FIELD, kind: Kind = "table"): Promise<EditPreview> {
  const shown = await shownWith([field], kind);
  given.edits = () => reply(200, JSON.stringify(editPreviewOf({ edits: [editJson(op, "trees", String(field["pointer"]))], ...body })));
  return readTheEdit(op, shown);
}

const groupsOf = async (...of: Parameters<typeof preview>): Promise<readonly Group[]> => offered(prepareEdit(await preview(...of))).groups;

const FULL: Json = {
  changes: [
    change({
      before: { value: { a: ["x", 1, true, null] }, entry: curated({ status: "imported", by: "importer:aibi", inferred: { value: "guess" } }) },
      after: { value: "Fruit trees", entry: curated({ inferred: { value: 2 } }) },
      tombstone_before: { version: 4, inferred: { value: "gone" } },
      tombstone_after: { version: 5, inferred: { value: ["kept", "out"] } },
    }),
  ],
  rebuilds: ["tab:trees"],
  statistics: ["tab:plots"],
  report_may_change: true,
  other_may_change: true,
  disclosure: { min_cell_count: { before: 5, after: 2 }, allow_row_ids: { before: false, after: true }, withheld: { on: ["trees"], off: ["plots"] }, identifiers: { on: ["trees.a"], off: ["trees.b"] }, memberships: { on: ["rel:trees.a"], off: ["rel:trees.b"] }, read_out: { on: ["trees.c"], off: ["trees.d"] }, counting: ["plots.c"] },
  no_longer_accepted: [7],
  accepted_again: [8],
};

describe("what an edit shows", () => {
  const TABLE = shaped({ t: "ref", n: "EditsPreview" });

  it("the preview of this test has every member the table gives one, but a change too large to list and the edits that a person does not make here", () => {
    const own = new Set(leaves(editPreviewOf(FULL)).map(without));
    const missing = TABLE.filter(({ path: at, shape }) => shape.t !== "rec" && shape.t !== "arr" && ![...own].some((one) => one === at || (shape.t === "json" && one.startsWith(at)))).map(({ path: at }) => at);
    expect(missing.filter((at) => !at.startsWith("edits."))).toEqual(["changes.[].too_large"]);
  });

  it("changes with every leaf of the preview, one at a time; or what comes is no answer to what was asked", async () => {
    const full = editPreviewOf(FULL);
    const before = JSON.stringify(all(await groupsOf(FULL)));
    const shown = await shownWith([FIELD]);
    const [field] = shown.fields;
    if (field === undefined) {
      throw new Error("no field");
    }
    const same: string[] = [];
    const others: Record<string, string> = {};
    for (const at of leaves(full)) {
      const name = without(at);
      const old = at.reduce<unknown>((value, step) => (value as Record<string | number, unknown>)[step], full);
      const found = TABLE.find((one) => one.path === name) ?? null;
      given.edits = () => reply(200, JSON.stringify(put(full, at, { to: another(found?.shape ?? null, old) })));
      const outcome = await readEdit("confirm", shown, field, null);
      if (outcome.kind !== "ok") {
        others[name] = outcome.kind;
        continue;
      }
      const made = prepareEdit(outcome.value);
      if ("why" in made) {
        others[name] = made.why;
      } else if (JSON.stringify(all(made.groups)) === before) {
        same.push(name);
      }
    }
    expect(same).toEqual([]);
    expect(others).toEqual({ dataset: "unknown", session: "unknown", draft: "unknown", "edits.[].op": "unknown", "edits.[].descriptor": "unknown", "edits.[].pointers.[]": "unknown" });
  });

  it("changes without each optional member of the preview", async () => {
    const full = editPreviewOf(FULL);
    const before = JSON.stringify(all(await groupsOf(FULL)));
    const optional = TABLE.filter((one) => one.optional && one.path !== "changes.[].too_large" && !one.path.startsWith("edits."));
    expect(optional.length).toBeGreaterThan(10);
    for (const { path: name } of optional) {
      const at = name.split(".").map((step) => (step === "[]" ? 0 : step));
      expect(JSON.stringify(all(await groupsOf(put(full, at, null) as Json))), name).not.toBe(before);
    }
  });

  it("the session, what is hidden, the field, what the draft becomes, the tables, the proposals, what names it, and the effect, in this order and whole", async () => {
    const body = { ...FULL, changes: [change({ descriptor: "trees", pointer: "/definition", happened: "removed", before: { value: "Old", entry: curated({ status: "proposed" }) }, after: undefined })], statistics: [], other_may_change: false, accepted_again: [8, 9] };
    expect(all(await groupsOf(body, "remove", { pointer: "/definition", held: { value: "Old", entry: curated({ status: "proposed" }) } }))).toEqual([
      ["session", [["dataset", "orchard"], ["session", { number: "3" }], ["draft", digest("b")]]],
      [
        "disclosure",
        [
          ["effect", "<edit-sides>"],
          ["effect", "<count-moves>"], ["count-before", { number: "5" }], ["count-after", { number: "2" }],
          ["effect", "<row-ids-on>"], ["row-ids-before", "<not-allowed>"], ["row-ids-after", "<allowed>"],
          ["effect", "<withheld-off>"], ["table", "plots"],
          ["effect", "<identifiers-off>"], ["column", "trees.b"],
          ["effect", "<memberships-off>"], ["relationship", "rel:trees.b"],
          ["effect", "<read-out-on>"], ["column", "trees.c"],
          ["effect", "<counted-otherwise>"], ["descriptor", "plots.c"],
          ["effect", "<withheld-on>"], ["table", "trees"],
          ["effect", "<identifiers-on>"], ["column", "trees.a"],
          ["effect", "<memberships-on>"], ["relationship", "rel:trees.a"],
          ["effect", "<read-out-off>"], ["column", "trees.d"],
          ["effect", "<edit-serves>"],
        ],
      ],
      ["edit", [["descriptor", "trees"], ["kind", "table"], ["pointer", "/definition"], ["removes", "<removes-field>"]]],
      [
        "editing",
        [
          ["effect", "<removes-some>"],
          [
            "entry",
            [
              ["descriptor", "trees"], ["kind", "table"], ["pointer", "/definition"], ["happened", "<removed>"],
              ["now-value", { json: "Old" }], ["now-status", "proposed"], ["now-by", "operator:Ada"], ["now-time", "2026-12-02T09:00:00Z"], ["now-evidence", "The source says so."],
              ["after-value", "<not-there>"],
            ],
          ],
        ],
      ],
      ["tables", [["effect", "<rebuilds>"], ["table", "tab:trees"], ["effect", "<no-counts>"], ["effect", "<report-may>"], ["effect", "<other-same>"]]],
      ["accepted", [["effect", "<others-change>"], ["reopened", { number: "7" }], ["held-again", { number: "8" }], ["held-again", { number: "9" }]]],
      ["names", [["state", digest("c")], ["edits-content", digest("e")]]],
      ["consequence", [["effect", "<edits>"], ["effect", "<settles>"], ["effect", "<import-gives>"], ["effect", "<search-loses>"], ["effect", "<readers>"], ["effect", "<may-refuse>"], ["recorded-as", "Ada"]]],
    ]);
  });

  it("what it says of the field besides: a name replaced, evidence dropped, a descriptor settled, a mapping used and the search, each where it is so and nowhere else", async () => {
    const { searched } = JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/removable-fields.json"), "utf8")) as { readonly searched: Readonly<Record<Kind, readonly string[]>> };
    const own = ["name-replaced", "evidence-dropped", "settles", "maps", "search-loses"];
    // The entries: what an analysis asks somebody to have stated is an entry the importer filled in, or a proposal it holds
    // (`imported_default`, `proposed`); a value the source declares, or that somebody stated, is settled already.
    const entries: readonly (readonly [Json | undefined, readonly string[]])[] = [
      [curated({ evidence: undefined }), ["name-replaced"]],
      [curated(), ["name-replaced", "evidence-dropped"]],
      [curated({ status: "imported", evidence: undefined }), []],
      [curated({ status: "imported" }), ["evidence-dropped"]],
      [curated({ status: "imported_default", evidence: undefined }), ["settles"]],
      [curated({ status: "proposed" }), ["evidence-dropped", "settles"]],
      [undefined, []],
    ];
    const fields: readonly (readonly [Kind, string])[] = [
      ...(["dataset", "table", "column", "relationship", "coverage", "endpoint"] as const).flatMap((kind) => REMOVABLE[kind].map((pointer) => [kind, pointer] as const)),
      ["column", "/fields/maps_to"],
      ["column", "/fields/maps_to/0"],
      ["table", "/label"],
      ["table", "/fields/primary_key"],
    ];
    for (const [kind, pointer] of fields) {
      for (const [entry, said] of entries) {
        for (const op of ["confirm", "remove"] as const) {
          const groups = all(await groupsOf({ changes: [] }, op, { pointer, held: { value: "x", ...(entry === undefined ? {} : { entry }) } }, kind));
          const words = groups.find(([role]) => role === "consequence")?.[1] as readonly (readonly [string, string])[];
          const found = words.map(([, word]) => word.replace(/^<|>$/gu, "")).filter((word) => own.includes(word));
          const wanted =
            op === "confirm"
              ? [...said, ...(pointer === "/fields/maps_to" ? ["maps"] : [])]
              : [...said.filter((word) => word === "settles"), ...(searched[kind].includes(pointer) ? ["search-loses"] : [])];
          expect(found, `${op} ${kind} ${pointer} ${JSON.stringify(entry)}`).toEqual(wanted);
        }
      }
    }
  });

  it("what a re-import does to it, by its field, by whether an import gave it a value, and by what is done to it, as the server's test meets each (D481)", async () => {
    type Had = Readonly<Record<"imported" | "own", readonly string[]>>;
    const said = JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/import-words.json"), "utf8")) as Readonly<Record<"dataset" | "table" | "column", Readonly<Record<string, Readonly<{ confirm: Had; remove?: Had }>>>>>;
    let met = 0;
    for (const kind of ["dataset", "table", "column"] as const) {
      // A part of a value, and a field of one name on another kind, are the general rule's.
      const general = said[kind][{ dataset: "/fields/source", table: "/fields/role", column: "/fields/datatype" }[kind]];
      const besides = { "/fields/packs/0": general, "/fields/withhold_under_k/0": general };
      for (const [pointer, ops] of Object.entries({ ...said[kind], ...besides })) {
        for (const op of ["confirm", "remove"] as const) {
          for (const had of ["imported", "own"] as const) {
            const wanted = ops?.[op]?.[had];
            if (wanted === undefined) {
              continue;
            }
            for (const status of ["asserted", "proposed"]) {
              const entry = curated({ status, ...(had === "imported" ? { inferred: { value: null } } : { inferred: undefined }) });
              const groups = all(await groupsOf({ changes: [] }, op, { pointer, held: { value: "x", entry } }, kind));
              const words = groups.find(([role]) => role === "consequence")?.[1] as readonly (readonly [string, string])[];
              expect(words.map(([, word]) => word.replace(/^<|>$/gu, "")).filter((word) => word.startsWith("import-")), `${op} ${kind} ${pointer} ${had} ${status}`).toEqual(wanted);
              met += 1;
            }
          }
        }
      }
    }
    expect(met).toBeGreaterThan(150);
  });

  it("whose name is recorded as stating a value, where an entry is written alone, and what is written over", async () => {
    const effects = async (body: Json): Promise<string> => JSON.stringify(all(await groupsOf(body)).find(([role]) => role === "consequence"));
    expect(await effects({})).toContain("<asserts>");
    expect(await effects({ changes: [] })).not.toContain("<asserts>");
    expect(await effects({ changes: [change({ after: { value: 1 } })] })).not.toContain("<asserts>");
  });
});

describe("the fields an edit is offered of", () => {
  const FIXTURE = JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/removable-fields.json"), "utf8")) as Readonly<Record<Kind, readonly string[]>>;

  it("a removal of those that the server's test finds nothing to read, and of no other; a confirmation of every field with a value and a place for a curation entry, but of a relationship, a coverage and an endpoint its words alone", async () => {
    const KINDS = ["dataset", "table", "column", "relationship", "coverage", "endpoint"] as const;
    const every = [...new Set(KINDS.flatMap((kind) => FIXTURE[kind]))];
    const others = ["/label", "/fields/primary_key", "/fields/maps_to", "/fields/unit", "/fields/definition", "/fields/names", "/extensions/onco/study", "/fields/withhold_under_k"];
    // What has no entry of its own (§5.1): the descriptor itself, its provenance, a part of a value, and a pack's
    // whole extension.
    const bare = ["", "/provenance", "/fields/name/0", "/extensions/onco"];
    for (const kind of KINDS) {
      const mine = FIXTURE[kind];
      const apart = !["relationship", "coverage", "endpoint"].includes(kind);
      const shown = await shownWith([...every, ...others, ...bare].flatMap((pointer) => [{ pointer, held: { value: 1 } }, { pointer }]), kind);
      const found = shown.fields.map((field) => [readText(field.pointer), field.held !== undefined, editsOf(shown, field)] as const);
      for (const [pointer, value, offers] of found) {
        const confirm = value && !bare.includes(pointer) && (apart || ["/label", "/definition"].includes(pointer));
        expect(offers, `${kind} ${pointer} ${String(value)}`).toEqual({ confirm, remove: confirm && mine.includes(pointer) });
      }
      expect(found.length).toBe(2 * (every.length + others.length + bare.length));
    }
  });
});

describe("why an edit is not offered, and what is sent", () => {
  /** The bodies of the POSTs of a run, by the last step of their route. */
  async function bodies(run: () => Promise<void>): Promise<readonly (readonly [string, unknown])[]> {
    const calls: (readonly [string, unknown])[] = [];
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
      if (typeof init?.body === "string") {
        calls.push([url.replace("/operator/datasets/orchard/session/", ""), JSON.parse(init.body)]);
      }
      return real(url, init);
    });
    await run();
    vi.stubGlobal("fetch", real);
    return calls;
  }

  it("node: a copy, a proxy; not-whole: a change that the server gives without its values, or too many", async () => {
    const one = await preview();
    expect([why(prepareEdit(one)), why(prepareEdit({ ...one })), why(prepareEdit(new Proxy(one, {})))]).toEqual(["offered", "node", "node"]);
    expect(why(prepareEdit(await preview({ changes: [change(), { descriptor: "t", pointer: "/x", kind: "table", happened: "changed", too_large: 7_000_000 }] })))).toBe("not-whole");
    expect(why(prepareEdit(await preview({ rebuilds: Array.from({ length: 100_000 }, () => "t") })))).toBe("not-whole");
  });

  it("the bound of one confirmation: the changes, the tables, the proposals and what is named of what is hidden together, at it and one over, whichever is the last", async () => {
    const hides = ["withheld.on", "withheld.off", "identifiers.on", "identifiers.off", "memberships.on", "memberships.off", "read_out.on", "read_out.off", "counting"];
    const lists: Readonly<Record<string, () => unknown>> = {
      changes: () => ({ descriptor: "t", pointer: "/x", happened: "removed" }),
      rebuilds: () => "t",
      statistics: () => "t",
      no_longer_accepted: () => 1,
      accepted_again: () => 1,
      ...Object.fromEntries(hides.map((name) => [name, () => "t"])),
    };
    const names = Object.keys(lists);
    expect(names).toHaveLength(14);
    const each = Math.floor(CHANGES_MAX / names.length);
    const body = (extra: string | null): Json => {
      const made = (name: string): readonly unknown[] => Array.from({ length: each + (name === names[0] ? CHANGES_MAX - each * names.length : 0) + (name === extra ? 1 : 0) }, () => lists[name]?.());
      return { ...Object.fromEntries(names.filter((name) => !hides.includes(name)).map((name) => [name, made(name)])), disclosure: hides.reduce<unknown>((sides, name) => put(sides, name.split("."), { to: made(name) }), disclosureOf()) };
    };
    expect(why(prepareEdit(await preview(body(null))))).toBe("offered");
    for (const name of names) {
      expect(why(prepareEdit(await preview(body(name)))), name).toBe("not-whole");
    }
  }, 60_000);

  it("spent, not-held, behind and locked", async () => {
    given.change = () => reply(422, refusal("INVALID_VALUE"));
    const [one, beside] = [await preview(), await preview()];
    await sendPrepared(offered(prepareEdit(one)));
    // Refused, and the hold is kept: what was read before it is read again, and the one sent is not sent twice.
    expect([why(prepareEdit(one)), why(prepareEdit(beside)), why(prepareEdit(await preview()))]).toEqual(["spent", "behind", "offered"]);
    given.change = () => reply(200, editedJson());
    const [next, late] = [await preview(), await preview()];
    await sendPrepared(offered(prepareEdit(next)));
    expect(fates.live().at(-1)?.state).toEqual({ kind: "done" });
    expect(why(prepareEdit(late))).toBe("not-held");
    operator.forget();
    expect(why(prepareEdit(late))).toBe("locked");
  });

  it("each names the state and the content shown, the draft it is made in, and the one edit that was asked for; pressed twice, it is sent once", async () => {
    given.change = () => reply(200, editedJson());
    for (const [op, field, kind] of [
      ["confirm", "/label", "table"],
      ["remove", "/definition", "dataset"],
    ] as const) {
      given.state = () => reply(200, stateJson());
      await takeOver();
      const calls = await bodies(async () => {
        const made = offered(prepareEdit(await preview({}, op, { pointer: field, held: { value: 1, entry: curated() } }, kind)));
        const texts = leavesSaid(made.groups);
        for (const text of [SESSION.draft, digest("c"), digest("e"), "trees", field]) {
          expect(texts).toContain(`text ${text}`);
        }
        const [first, second] = await Promise.all([sendPrepared(made), sendPrepared(made)]);
        expect([first.kind, second.kind]).toEqual(["sent", "unsent"]);
      });
      const edit = editJson(op, "trees", field);
      expect(calls).toEqual([
        ["preview", { draft: SESSION.draft, edits: [edit] }],
        ["change", { handle: HANDLE, expected: SESSION.draft, state: digest("c"), edits_content: digest("e"), edits: [edit] }],
      ]);
      expect(fates.live().map(({ operation, state }) => [operation, state.kind])).toEqual([[op, "done"]]);
    }
  });
});
