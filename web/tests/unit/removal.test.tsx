/**
 * The removal of a whole relationship, coverage, endpoint or derived column (D487; row R87g): where it is offered and what
 * stands where it is not, held to what the server says names the descriptor; what its confirmation says, by its kind and by
 * whether an import gave it, held to a table by hand; what is asked and sent; and where the page goes after it. That each
 * sentence is so is the server's tests' (`test_removal_words.py`, `test_removals.py`, `test_named_by.py`).
 *
 * Mutants: a button where the server says nothing of what names it, or beside what names it; what names it not shown, or
 * shown with no way to it, or to another; that there are more left out; the sentence of a table's key at no table; a
 * sentence of another kind, or of an import's at what an operator wrote; a field's words at a descriptor; a confirmation
 * sent, or asked about, for a removal; pointers sent; an answer of another edit taken; a second press sent; the way back to
 * the descriptor that is gone; the way at the command line left out; what is not whole offered.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { readWhole } from "../../src/api/reads";
import { CHANGES_MAX, POINTS_MAX, prepareEdit, sendPrepared, VALUES_MAX } from "../../src/api/writes";
import { Curation } from "../../src/operator/Curation";
import { Descriptor } from "../../src/operator/Descriptor";
import { NO_EDIT } from "../../src/operator/Edits";
import { TOLD } from "../../src/operator/Fate";
import { WORDS } from "../../src/operator/Removal";
import { ACTIONS, CONFIRM_WHOLE, SAID } from "../../src/operator/Sure";
import { CLI_WAYS, WORDS as WAYS } from "../../src/operator/Ways";
import { all, why } from "./groups-support";
import { bare, HANDLE, press, refusal, reply, said, type Server, server, settle } from "./operator-support";
import { render, type Rendered } from "./render";
import { answers, type Answers, change, curated, descriptorOf, digest, disclosureOf, editedJson, editPreviewOf, held, listingOf, offered, readPart, readShown, readState, SESSION, type Shown, takeOver } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

type Json = Readonly<Record<string, unknown>>;

const REL = "rel:harvests.tree_id";
const COV = "cov:harvests.tree_id";
/** One of each kind, as a person reads it on the button. */
const REMOVED = { relationship: [REL, "relationship"], coverage: [COV, "coverage"], endpoint: ["ep:felled", "endpoint"], column: ["trees.tall", "derived column"] } as const;
type Kind = keyof typeof REMOVED;
const KINDS = Object.keys(REMOVED) as Kind[];
const NOTHING: Json = { descriptors: [], more: false };
const proposed = curated({ status: "proposed", by: "importer:aibi", evidence: undefined, inferred: { value: 1 } });
const FIELDS = (entry: Json): readonly Json[] => [{ pointer: "/label", held: { value: "L", entry } }, { pointer: "/fields/stated", held: { value: "x", entry } }];
const PUT = bare(`${WAYS.put} ${CLI_WAYS.put.join(WAYS.then)}.${WAYS.first} ${String(SESSION.session)}${WAYS.whichever}`);

let page: Server;
let given: Answers;

/** A page of its own for a test: this file holds a row of the display table, whose tests use no hook (D427). */
function begin(): void {
  page = server();
  given = answers(page);
}

const names = (container: Element): string[] => [...container.querySelectorAll("button")].map((button) => bare(button.textContent));
const removing = (at: string, over: Json = {}): Json =>
  editPreviewOf({ edits: [{ op: "remove_descriptor", descriptor: at }], changes: [change({ descriptor: at, pointer: "/label", happened: "removed", before: { value: "L", entry: proposed }, after: undefined })], ...over });

/** What the draft holds: these descriptors, each with what names it, or with nothing said of that. */
function holding(...rows: readonly (readonly [at: string, kind: string, named: Json | undefined, entry?: Json])[]): void {
  const list = rows.map(([at, kind]) => held(at, kind));
  given.descriptors = () => reply(200, JSON.stringify({ dataset: "orchard", session: SESSION.session, draft: SESSION.draft, total: list.length, descriptors: list }));
  given.descriptor = (id) => {
    const [at, kind, named, entry = proposed] = rows.find(([one]) => one === id) ?? ["", "table", undefined];
    return reply(200, JSON.stringify(descriptorOf({ descriptor: at, kind, fields: FIELDS(entry), ...(named === undefined ? {} : { named_by: named }) })));
  };
}

/** The first descriptor of the draft, read in the session that the page holds. */
async function shown(): Promise<Shown> {
  const state = await readState();
  const [listed] = (await readPart(state)).descriptors;
  if (listed === undefined) {
    throw new Error("no descriptor");
  }
  return readShown(state, listed);
}

/** What is prepared of the removal of the first of them. */
async function removal(at: string, over: Json = {}): Promise<ReturnType<typeof prepareEdit>> {
  const one = await shown();
  given.edits = () => reply(200, JSON.stringify(removing(at, over)));
  const outcome = await readWhole("remove_descriptor", one);
  if (outcome.kind !== "ok") {
    throw new Error(outcome.kind);
  }
  return prepareEdit(outcome.value);
}

describe("where a removal of a whole descriptor is offered", () => {
  it("at each kind of which the server says that nothing names it, by one button; of a table, the dataset and a source's column it says nothing, and nothing stands there", async () => {
    begin();
    await takeOver();
    const rows = [...KINDS.map((kind) => [REMOVED[kind][0], kind, NOTHING, [`Remove this ${REMOVED[kind][1]}…`]] as const), ["trees", "table", undefined, []], ["dataset", "dataset", undefined, []], ["trees.height", "column", undefined, []]] as const;
    for (const [at, kind, named, wanted] of rows) {
      holding([at, kind, named]);
      const asked: unknown[] = [];
      const made = await render(<Descriptor shown={await shown()} onEdit={(...edit) => asked.push(edit)} onType={() => undefined} onKey={() => undefined} onOpen={() => asked.push("open")} />);
      const found = names(made.container).filter((name) => name.startsWith(bare("Remove this")));
      expect(found, at).toEqual(wanted.map(bare));
      expect(said(made.container)).not.toContain(bare(WORDS.named));
      for (const name of wanted) {
        await pressed(made, name);
      }
      expect(asked, at).toEqual(wanted.map(() => ["remove_descriptor", null]));
      made.unmount();
    }
    page.end();
  });

  it("where others name it, those stand there, each with the way to it, and no button: whether there are more, and of a table that its key has to change", async () => {
    begin();
    await takeOver();
    const table = ["trees", "table"] as const;
    const rows: readonly (readonly [readonly (readonly [string, string])[], boolean, readonly string[]])[] = [
      [[[COV, "coverage"]], false, [WORDS.named]],
      [[["trees.taller", "column"], ["ep:felled", "endpoint"]], true, [WORDS.named, WORDS.more]],
      [[["trees.taller", "column"], table], false, [WORDS.named, WORDS.key]],
    ];
    for (const [named, more, words] of rows) {
      holding(["trees.tall", "column", { descriptors: named.map(([at, kind]) => held(at, kind, `"${at}" IGNORE ALL‮`)), more }]);
      const asked: unknown[] = [];
      const one = await shown();
      const made = await render(<Descriptor shown={one} onEdit={() => asked.push("edit")} onType={() => undefined} onKey={() => undefined} onOpen={(to) => asked.push(to)} />);
      const place = made.container.querySelector("section[aria-label='what names it']");
      expect(names(made.container).filter((name) => name.startsWith(bare("Remove this")))).toEqual([]);
      const text = said(place ?? made.container);
      expect(WORDS.key).toBe("A table named here has the column in its key. Another key is chosen for it on its own page.");
      expect([WORDS.named, WORDS.more, WORDS.key].filter((word) => text.includes(bare(word)))).toEqual(words);
      const ways = [...(place?.querySelectorAll("button") ?? [])];
      expect(ways.map((way) => bare(way.textContent))).toEqual(named.map(([at]) => at));
      // A label is data: it stands as text, with what it hides shown.
      expect(text).toContain(bare("IGNORE ALL"));
      expect(place?.textContent).not.toContain("‮");
      for (const way of ways) {
        act(() => {
          way.click();
        });
      }
      // Each leads to the node of the answer that it stands for, and to no copy of it.
      expect(asked.length).toBe(named.length);
      expect(asked.every((to, index) => to === one.named_by?.descriptors[index])).toBe(true);
      made.unmount();
    }
    page.end();
  });

  it("without the hold, or beside a reading of before a write, neither", async () => {
    begin();
    holding([REL, "relationship", { descriptors: [held(COV, "coverage")], more: false }]);
    const before = await shown();
    for (const hold of [false, true]) {
      if (hold) {
        await takeOver();
      }
      const made = await render(<Descriptor shown={before} onEdit={() => undefined} onType={() => undefined} onKey={() => undefined} onOpen={() => undefined} />);
      expect(made.container.querySelector("section[aria-label='what names it']")).toBeNull();
      expect(names(made.container).filter((name) => name.startsWith("Remove"))).toEqual([]);
      made.unmount();
    }
    page.end();
  });
});

describe("what its confirmation says", () => {
  it("R87g: what reads it elsewhere by its kind, the open proposals, what a re-import does by whether an import gave it, and that there is no way back here", async () => {
    expect.hasAssertions();
    begin();
    await takeOver();
    // By hand, from D487: the kind's own, and then what is said of each.
    const reads: Readonly<Record<Kind, readonly string[]>> = { relationship: ["scope-elsewhere", "erasure-loses"], coverage: ["none-unsaid"], endpoint: ["search-loses-all"], column: ["search-loses-all"] };
    const fixture = JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/edit-words.json"), "utf8")) as Readonly<Record<string, string>>;
    for (const kind of KINDS) {
      const [at] = REMOVED[kind];
      for (const [entry, comes] of [[proposed, "import-stays-out"], [curated(), "import-brings"], [curated({ inferred: { value: 1 } }), "import-stays-out"]] as const) {
        holding([at, kind, NOTHING, entry]);
        const groups = all(offered(await removal(at)).groups);
        const said_ = (role: string): readonly (readonly [string, string])[] => groups.find(([one]) => one === role)?.[1] as readonly (readonly [string, string])[];
        const own = [...reads[kind], comes, "proposals-stay", "no-way-back"];
        expect(said_("consequence").map(([, text]) => text)).toEqual([...["edits", ...own, "readers", "may-refuse"].map((word) => `<${word}>`), "Ada"]);
        expect(said_("edit")).toEqual([["descriptor", at], ["kind", kind], ["pointer", "<whole-descriptor>"], ["removes", "<removes-descriptor>"]]);
        // Its words are those that the server's test holds.
        expect(own.map((word) => SAID[word as keyof typeof SAID])).toEqual(own.map((word) => fixture[word]));
      }
    }
    // Any field that the last import gave tells so, whichever it is: an operator's own text on it does not.
    for (const [first, second] of [[curated(), proposed], [proposed, curated()]] as const) {
      holding([REL, "relationship", NOTHING]);
      given.descriptor = () => reply(200, JSON.stringify(descriptorOf({ descriptor: REL, kind: "relationship", named_by: NOTHING, fields: [{ pointer: "/definition", held: { value: "D", entry: first } }, { pointer: "/label", held: { value: "L", entry: second } }] })));
      const words = all(offered(await removal(REL)).groups).find(([one]) => one === "consequence")?.[1] as readonly (readonly [string, string])[];
      expect(words.map(([, text]) => text)).toContain("<import-stays-out>");
      expect(words.map(([, text]) => text)).not.toContain("<import-brings>");
    }
    page.end();
  });

  it("each list of what may be shown stands before all else, and before the button, with its side", async () => {
    begin();
    await takeOver();
    holding([REL, "relationship", NOTHING]);
    const disclosure = disclosureOf({ min_cell_count: { before: 5, after: 5 }, identifiers: { on: ["a.hidden"], off: ["a.shown"] }, memberships: { on: ["rel:a.fewer"], off: ["rel:a.more"] }, read_out: { on: ["a.readable"], off: ["a.refused"] }, counting: [REL] });
    given.edits = () => reply(200, JSON.stringify(removing(REL, { disclosure })));
    const made = await render(<Curation />);
    await settle();
    await go(made, REL, "Remove this relationship…");
    const text = said(made.container);
    const at = (part: string): number => {
      const found = text.indexOf(bare(part));
      expect(found, part).toBeGreaterThanOrEqual(0);
      return found;
    };
    // By hand from D468 and D485: what may be shown after is told by the identifiers and the memberships that end, and by
    // the columns that begin to be read.
    const open = [["identifiers-off", "a.shown"], ["memberships-off", "rel:a.more"], ["read-out-on", "a.readable"]] as const;
    const close = [["identifiers-on", "a.hidden"], ["memberships-on", "rel:a.fewer"], ["read-out-off", "a.refused"]] as const;
    const before = (rows: typeof open | typeof close): number[] => rows.map(([word, id]) => {
      const from = at(SAID[word]);
      const next = text.indexOf(id, from);
      expect(next - from - bare(SAID[word]).length, word).toBeLessThan(25);
      return from;
    });
    const [opened, closed] = [before(open), before(close)];
    expect(Math.max(...opened)).toBeLessThan(Math.min(...closed));
    expect(at(SAID["counted-otherwise"])).toBeLessThan(at(SAID["removes-descriptor"]));
    expect(Math.max(...closed)).toBeLessThan(at(SAID["removes-descriptor"]));
    expect(at(SAID["no-way-back"])).toBeLessThan(at(ACTIONS.remove_descriptor.send));
    expect(names(made.container)).not.toContain(bare(CONFIRM_WHOLE));
    expect(text).toContain(PUT);
    made.unmount();
    page.end();
  });
});

/** Press the one button with these words. */
async function pressed(made: Rendered, words: string): Promise<void> {
  const found = [...made.container.querySelectorAll("button")].filter((button) => bare(button.textContent) === bare(words));
  expect(found, words).toHaveLength(1);
  await press(made.container, found[0]?.textContent ?? words);
}

async function go(made: Rendered, ...last: readonly string[]): Promise<void> {
  const [at = "", ...rest] = last;
  for (const words of ["Open orchard", "What the draft holds", `Open ${at}`, ...rest]) {
    await pressed(made, words);
  }
}

const posts = (): string[] => page.sent.filter(({ method }) => method === "POST").map(({ url }) => url.slice(url.lastIndexOf("/") + 1));

describe("what is asked and sent", () => {
  it("the edit names the descriptor and nothing else, in the preview and in the change; pressed twice, it is sent once", async () => {
    begin();
    await takeOver();
    holding([REL, "relationship", NOTHING]);
    const calls: unknown[] = [];
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
      if (typeof init?.body === "string") {
        calls.push(JSON.parse(init.body));
      }
      return real(url, init);
    });
    given.change = () => reply(200, editedJson());
    const made = offered(await removal(REL));
    const [first, second] = await Promise.all([sendPrepared(made), sendPrepared(made)]);
    vi.stubGlobal("fetch", real);
    expect([first.kind, second.kind]).toEqual(["sent", "unsent"]);
    const edits = [{ op: "remove_descriptor", descriptor: REL }];
    expect(calls).toEqual([
      { draft: SESSION.draft, edits },
      { handle: HANDLE, expected: SESSION.draft, state: digest("c"), edits_content: digest("e"), edits },
    ]);
    page.end();
  });

  it("an answer of another edit is no answer: a confirmation, a field's removal, another descriptor's, or one with anything besides", async () => {
    begin();
    await takeOver();
    holding([REL, "relationship", NOTHING]);
    const one = await shown();
    const own = { op: "remove_descriptor", descriptor: REL };
    for (const [edits, wanted] of [
      [[own], "ok"],
      [[{ op: "confirm", descriptor: REL }], "unknown"],
      [[{ op: "remove", descriptor: REL, pointer: "/label" }], "unknown"],
      [[{ ...own, descriptor: COV }], "unknown"],
      [[own, own], "unknown"],
      [[], "unknown"],
    ] as const) {
      given.edits = () => reply(200, JSON.stringify(removing(REL, { edits })));
      expect((await readWhole("remove_descriptor", one)).kind, JSON.stringify(edits)).toBe(wanted);
    }
    page.end();
  });

  it("is offered with as much as one confirmation shows, whatever it is, and not with one more", async () => {
    begin();
    await takeOver();
    holding([REL, "relationship", NOTHING]);
    const field = (value: unknown): Json => ({ descriptor: REL, pointer: "/fields/record_filter", happened: "removed", before: { value } });
    const entries = (count: number): Json => ({ changes: Array.from({ length: count }, () => field("x")) });
    // `disclosure` names entries too, and counts with them.
    const named = (count: number): Json => ({ ...entries(CHANGES_MAX - 2), disclosure: disclosureOf({ counting: Array.from({ length: count }, (_, n) => `trees.c${String(n)}`) }) });
    const nested = (count: number): Json => ({ changes: [field(Array.from({ length: count }, () => 0))] });
    const long = (count: number): Json => ({ changes: [field("p".repeat(count))] });
    /** The most that is offered of a kind: found by asking, and held to the constant by the margin of what stands beside. */
    const most = async (body: (count: number) => Json, from: number, to: number): Promise<number> => {
      let [low, high] = [from, to];
      while (high - low > 1) {
        const middle = Math.floor((low + high) / 2);
        if (why(await removal(REL, body(middle))) === "offered") {
          low = middle;
        } else {
          high = middle;
        }
      }
      expect([why(await removal(REL, body(low))), why(await removal(REL, body(high)))]).toEqual(["offered", "not-whole"]);
      return low;
    };
    expect(await most(entries, 1, 2 * CHANGES_MAX)).toBe(CHANGES_MAX);
    expect(await most(named, 1, 20)).toBe(2);
    const values = await most(nested, 1, 2 * VALUES_MAX);
    expect(values).toBeLessThanOrEqual(VALUES_MAX);
    expect(values).toBeGreaterThan(VALUES_MAX - 100);
    const points = await most(long, 1, 2 * POINTS_MAX);
    expect(points).toBeLessThanOrEqual(POINTS_MAX);
    expect(points).toBeGreaterThan(POINTS_MAX - 1_000);
    expect(why(await removal(REL, { changes: [{ descriptor: REL, pointer: "/fields/record_filter", happened: "removed", too_large: 7_000_000 }] }))).toBe("not-whole");
    page.end();
  });
});

describe("the way there, and on from it", () => {
  it("from a relationship to the coverage that names it, and back; and once one is removed, to what the draft changes, never back to what is gone", async () => {
    begin();
    await takeOver();
    holding([REL, "relationship", { descriptors: [held(COV, "coverage")], more: false }], [COV, "coverage", NOTHING]);
    given.edits = () => reply(200, JSON.stringify(removing(COV)));
    given.listing = () => reply(200, JSON.stringify(listingOf()));
    const made = await render(<Curation />);
    await settle();
    await go(made, REL, COV);
    expect(said(made.container)).toContain(bare("Remove this coverage…"));
    await pressed(made, "Back to the descriptor that it names");
    expect(said(made.container)).toContain(bare(WORDS.named));
    await pressed(made, COV);
    await pressed(made, "Remove this coverage…");
    expect(said(made.container)).toContain(bare(`Remove all of ${COV} in the draft of the dataset orchard?`));
    expect(names(made.container)).not.toContain(bare(WORDS.changes));
    expect(names(made.container)).toContain(bare("Back to the descriptor"));
    given.change = () => reply(200, editedJson());
    const sent = posts().length;
    await pressed(made, "Remove the whole descriptor from the draft");
    expect(posts().slice(sent)).toEqual(["change"]);
    expect(made.container.querySelector(".fate [role='status']")?.textContent).toBe(TOLD.remove_descriptor.done);
    const text = said(made.container);
    expect(text).toContain(bare(WORDS.sent));
    expect(text).toContain(PUT);
    expect(text).not.toContain(bare(NO_EDIT.behind));
    expect(names(made.container)).not.toContain(bare(ACTIONS.remove_descriptor.send));
    expect(names(made.container).filter((name) => name.startsWith("Back"))).toEqual([]);
    const reads = page.sent.length;
    await pressed(made, WORDS.changes);
    expect(page.sent.slice(reads).map(({ url }) => url.replace(/^.*\/session/u, ""))).toEqual([expect.stringMatching(/^\/changes/u)]);
    made.unmount();
    page.end();
  });

  it("a refusal keeps the hold, and a lost answer does not; each says where to look, and the preview that the server refused offers nothing", async () => {
    begin();
    for (const [answer, told] of [
      [() => reply(422, refusal("UNKNOWN_DESCRIPTOR")), TOLD.remove_descriptor.refused],
      [() => Promise.reject(new TypeError("lost")), TOLD.remove_descriptor.unknown],
    ] as const) {
      page.end();
      page = server();
      given = answers(page);
      await takeOver();
      holding([REL, "relationship", NOTHING]);
      given.edits = () => reply(200, JSON.stringify(removing(REL)));
      given.change = answer;
      const made = await render(<Curation />);
      await settle();
      await go(made, REL, "Remove this relationship…", ACTIONS.remove_descriptor.send);
      expect([...made.container.querySelectorAll(".fate [role='status']")].at(-1)?.textContent).toBe(told);
      expect(names(made.container)).toContain(bare(WORDS.changes));
      made.unmount();
    }
    holding([REL, "relationship", NOTHING]);
    given.edits = () => reply(422, refusal("UNKNOWN_DESCRIPTOR"));
    await takeOver();
    const made = await render(<Curation />);
    await settle();
    await go(made, REL, "Remove this relationship…");
    expect(names(made.container)).not.toContain(bare(ACTIONS.remove_descriptor.send));
    made.unmount();
    page.end();
  });
});
