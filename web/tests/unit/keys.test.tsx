/**
 * The key of a table, chosen in the browser (D489; row R87h): where it is offered, that it is made of the columns that the
 * server lists, in the order in which they are pressed, or is none; what its confirmation says, held to a table by hand; what
 * is asked and sent; and that the choice stays where nothing was made of it. That each sentence is so is the server's tests'
 * (`test_key_words.py`, `test_edit_imports.py`, `test_keys.py`).
 *
 * Mutants: the button where no column is listed, or on a page that does not hold the session; the columns sorted, one of them
 * left out or sent twice; none sent as an empty list; another field's edit, or the order of another answer, taken; the words
 * of a text, of a key at none, or of none at a key; the rows said to have been read; the choice lost at a refusal, open to a change while an answer
 * stands, or asked about where the page holds no session; what was sent said to be the choice, or "no key" to be nothing;
 * the person sent away from a choice that the draft does not admit; what is read again being the choice, where none was asked.
 */
import { describe, expect, it } from "vitest";

import { readKey } from "../../src/api/reads";
import { prepareEdit } from "../../src/api/writes";
import { Descriptor, TYPES } from "../../src/operator/Descriptor";
import { REFUSED } from "../../src/operator/Edits";
import { TOLD } from "../../src/operator/Fate";
import { WORDS } from "../../src/operator/Keys";
import { ACTIONS, SAID } from "../../src/operator/Sure";
import { all, wordsOf } from "./groups-support";
import { bare, buttons, HANDLE, refusal, reply, said } from "./operator-support";
import { render, type Rendered } from "./render";
import { change, curated, descriptorOf, digest, disclosureOf, held, offered, readPart, readShown, readState, SESSION, type Shown, takeOver } from "./session-support";
import { walksEveryPlace } from "./time";
import { begin, form, heading, type Json, pressed, SHOW, type Typing } from "./typing-support";

walksEveryPlace();

const KEY = "/fields/primary_key";
const COLUMNS = ["site", "tree", "stem"];
const CHOOSE = `${TYPES.key}…`;
const NONE = `${WORDS.no}…`;

/** What the draft holds of the trees: their key with this entry or, for `null`, none; and the columns that the server lists. */
function holding(given: Typing["given"], entry: Json | null = curated({ evidence: undefined }), columns: readonly string[] | null = COLUMNS, kind = "table", value: readonly string[] | null = ["id"], more: readonly Json[] = []): void {
  given.descriptors = () => reply(200, JSON.stringify({ dataset: "orchard", session: SESSION.session, draft: SESSION.draft, total: 1, descriptors: [held("trees", kind)] }));
  given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, kind, fields: [{ pointer: "/label", held: { value: "Trees", entry: curated() } }, ...(entry === null ? [] : [{ pointer: KEY, held: { value, entry } }]), ...more], ...(columns === null ? {} : { columns: columns.map((name) => ({ name })) }) })));
}

async function shownOf(): Promise<Shown> {
  const state = await readState();
  const [listed] = (await readPart(state)).descriptors;
  if (listed === undefined) {
    throw new Error("no descriptor");
  }
  return readShown(state, listed);
}

const names = (shown: Rendered): string[] => [...shown.container.querySelectorAll("button")].map((button) => bare(button.textContent));
const chosen = (shown: Rendered): (string | null)[] => [...shown.container.querySelectorAll('[role="status"] [role="listitem"]')].map((one) => one.textContent);
/** What stands under the form: what the key would change. */
const under = (shown: Rendered): Element => shown.container.querySelector('section[aria-label="what the key would change"]') ?? document.createElement("p");
/** The columns that the form says were sent. */
const sentOf = (shown: Rendered): (string | null)[] => [...shown.container.querySelectorAll('.state [role="listitem"]')].map((one) => one.textContent);
/** An answer that the draft's key would be this, before and after. */
const answered = (value: readonly string[] | null, over: Json = {}): Json => ({ changes: [change({ descriptor: "trees", pointer: KEY, before: { value: ["id"] }, after: { value, entry: curated() } })], ...over });

/** What the confirmation says of what is hidden, after its first words, where a key takes an identifier's mark off one column. */
const HIDDEN = [
  ["effect", "<identifiers-off>"],
  ["column", "trees.tree"],
  ["effect", "<counted-otherwise>"],
  ["descriptor", "trees"],
  ["effect", "<count-none>"],
  ["count-before", "<none>"],
  ["count-after", "<none>"],
  ["row-ids-before", "<allowed>"],
  ["row-ids-after", "<allowed>"],
  ["effect", "<edit-serves>"],
];

describe("the key of a table", () => {
  it("R87h: is chosen from the columns that the server lists, in the order in which they are pressed; what it may uncover stands first, then the key as the server read it, what it was, and what no list says, before a button that sends it once; and it is none where that is said", async () => {
    expect.hasAssertions();
    for (const value of [["tree", "stem", "site"], null]) {
      const { given, sent, echoed, end } = begin();
      holding(given);
      given.edits = () => echoed(answered(value, { disclosure: disclosureOf({ counting: ["trees"], identifiers: { on: [], off: ["trees.tree"] } }) }));
      const shown = await form(CHOOSE);
      expect(heading(shown)).toBe(bare("Choose the key of trees in the draft of the dataset orchard"));
      for (const column of value ?? []) {
        await pressed(shown, `${WORDS.add} ${column}`);
      }
      expect(chosen(shown)).toEqual(value ?? []);
      await pressed(shown, value === null ? NONE : SHOW);
      const edits = [{ op: "set", descriptor: "trees", pointer: KEY, value }];
      expect(sent.at(-1)).toEqual(["preview", { draft: SESSION.draft, edits }]);
      const text = said(shown.container);
      expect(text.includes(bare(SAID["new-unit"]))).toBe(false);
      const order = [SAID["identifiers-off"], "trees.tree", SAID[value === null ? "sets-no-key" : "sets-key"], ...(value === null ? [] : ["tree", "stem", "site"]), "In the draft now", "id", SAID["erasure-by-key"], SAID["key-unit"], ...(value === null ? [] : [SAID["key-rows"]]), "It is recorded as made by: Ada"];
      let from = 0;
      for (const words of order) {
        const at = text.indexOf(bare(words), from);
        expect(at, words).toBeGreaterThanOrEqual(from);
        from = at;
      }
      await pressed(shown, "Write this into the draft");
      expect(sent.map(([route]) => route)).toEqual(["take-over", "preview", "change"]);
      expect(sent.at(-1)?.[1]).toEqual({ handle: HANDLE, expected: SESSION.draft, state: digest("c"), edits_content: digest("e"), edits });
      expect(shown.container.querySelector(".fate [role='status']")?.textContent).toBe(TOLD.set.done);
      // True of a key and of none.
      expect(said(shown.container)).toContain(bare("What you chose is in the draft. Go back to the descriptor to go on."));
      end();
      shown.unmount();
    }
  });

  it("is offered of what the server lists columns of, in the session that this page holds, and nowhere else", async () => {
    const { given, end } = begin();
    for (const [kind, columns, wanted] of [
      // The first is read before the session is taken over.
      ["table", COLUMNS, 0],
      ["table", COLUMNS, 1],
      ["table", [], 1],
      ["table", null, 0],
      ["column", null, 0],
      ["dataset", null, 0],
    ] as const) {
      holding(given, null, columns, kind);
      const asked: string[] = [];
      const made = await render(<Descriptor shown={await shownOf()} onEdit={() => undefined} onType={() => undefined} onKey={() => asked.push("key")} onOpen={() => undefined} />);
      expect(names(made).filter((name) => name === bare(CHOOSE)), kind).toHaveLength(wanted);
      if (wanted === 1) {
        await pressed(made, CHOOSE);
      }
      expect(asked).toHaveLength(wanted);
      made.unmount();
      await takeOver();
    }
    end();
  });

  it("a column is in it once, and the last is taken out first; where none is chosen there is nothing to ask of a key", async () => {
    const { given, sent, end } = begin();
    holding(given);
    const shown = await form(CHOOSE);
    expect(names(shown)).not.toContain(bare(SHOW));
    expect(said(shown.container)).toContain(bare(WORDS.none));
    for (const words of ["Add tree", "Add site", "Add tree"]) {
      await pressed(shown, words);
    }
    expect(chosen(shown)).toEqual(["tree", "site"]);
    await pressed(shown, WORDS.out);
    expect(chosen(shown)).toEqual(["tree"]);
    await pressed(shown, WORDS.out);
    await pressed(shown, WORDS.out);
    expect([chosen(shown), names(shown).includes(bare(SHOW))]).toEqual([[], false]);
    expect(sent.map(([route]) => route)).toEqual(["take-over"]);
    end();
    shown.unmount();
  });

  it("refused when it is sent, or gone back from, the choice stands as it was, and can be changed and asked about again", async () => {
    const { given, sent, echoed, end } = begin();
    holding(given);
    given.edits = () => echoed();
    given.change = () => reply(422, refusal("KEY_NOT_UNIQUE"));
    const shown = await form(CHOOSE);
    await pressed(shown, "Add site");
    await pressed(shown, SHOW);
    await pressed(shown, ACTIONS.set.send);
    expect(said(shown.container)).toContain(bare(WORDS.unmade));
    expect(sentOf(shown)).toEqual(["site"]);
    expect(shown.container.querySelector(".fate")?.textContent).toContain("KEY_NOT_UNIQUE");
    expect(chosen(shown)).toEqual(["site"]);
    await pressed(shown, "Add tree");
    // What was sent stays what it was.
    expect([chosen(shown), sentOf(shown)]).toEqual([["site", "tree"], ["site"]]);
    await pressed(shown, SHOW);
    expect(sent.at(-1)?.[1]["edits"]).toEqual([{ op: "set", descriptor: "trees", pointer: KEY, value: ["site", "tree"] }]);
    await pressed(shown, WORDS.back);
    expect(said(shown.container)).not.toContain(bare(WORDS.unmade));
    expect(chosen(shown)).toEqual(["site", "tree"]);
    expect(document.activeElement?.textContent).toBe(SHOW);
    await pressed(shown, NONE);
    await pressed(shown, WORDS.back);
    expect(document.activeElement?.textContent).toBe(NONE);
    end();
    shown.unmount();
  });

  it("once it is sent and refused the focus is at what became of it, though the person had gone back to the form before", async () => {
    const { given, echoed, end } = begin();
    holding(given);
    given.edits = () => echoed();
    given.change = () => reply(422, refusal("KEY_NOT_UNIQUE"));
    const shown = await form(CHOOSE);
    await pressed(shown, "Add site");
    await pressed(shown, SHOW);
    await pressed(shown, WORDS.back);
    await pressed(shown, SHOW);
    await pressed(shown, ACTIONS.set.send);
    const fate = shown.container.querySelector(".fate");
    expect(fate?.textContent).toContain("KEY_NOT_UNIQUE");
    expect([fate?.contains(document.activeElement), document.activeElement?.textContent === SHOW]).toEqual([true, false]);
    end();
    shown.unmount();
  });

  it("after an outcome that is not known the choice stands, and nothing can be asked of it from here", async () => {
    const { given, echoed, end } = begin();
    holding(given);
    const shown = await form(CHOOSE);
    await pressed(shown, "Add site");
    const says = (): readonly boolean[] => [names(shown).includes(bare(SHOW)), names(shown).includes(bare(NONE)), said(shown.container).includes(bare(WORDS.lost)), said(shown.container).includes(bare("aibi session change"))];
    expect(says()).toEqual([true, true, false, true]);
    given.edits = () => echoed();
    given.change = () => reply(500, "{}");
    await pressed(shown, SHOW);
    await pressed(shown, ACTIONS.set.send);
    expect([chosen(shown), says()]).toEqual([["site"], [false, false, true, true]]);
    end();
    shown.unmount();
  });

  it("where none was sent, that is what is said to have been sent, though a column is chosen", async () => {
    const { given, echoed, end } = begin();
    holding(given);
    given.edits = () => echoed(answered(null));
    given.change = () => reply(500, "{}");
    const shown = await form(CHOOSE);
    await pressed(shown, "Add site");
    await pressed(shown, NONE);
    await pressed(shown, ACTIONS.set.send);
    expect([chosen(shown), sentOf(shown)]).toEqual([["site"], []]);
    expect(said(shown.container)).toContain(bare(`${WORDS.unmade} ${WORDS.unmadeNone}`));
    end();
    shown.unmount();
  });

  it("a key that the draft does not admit: the page points to the choice, and leads away from it only where the draft moved on", async () => {
    const { given, end } = begin();
    holding(given);
    const shown = await form(CHOOSE);
    for (const [code, status, words, ways] of [
      ["LIMIT_EXCEEDED", 422, REFUSED.form, [WORDS.back]],
      // What no other choice mends: the words of every other place.
      ["PACK_FAILED", 422, REFUSED.no, [WORDS.back, "Read again"]],
      ["DATASET_BUSY", 409, REFUSED.no, [WORDS.back, "Read again"]],
      ["LIMIT_EXCEEDED", 429, REFUSED.no, [WORDS.back, "Read again"]],
      ["LIMIT_EXCEEDED", 503, REFUSED.busy, [WORDS.back, "Read again"]],
      ["INTERNAL_ERROR", 500, REFUSED.no, [WORDS.back, "Read again"]],
      ["CONFLICT", 409, REFUSED.no, [WORDS.back, "Read the dataset again"]],
    ] as const) {
      given.edits = () => reply(status, refusal(code));
      await pressed(shown, NONE);
      const text = said(shown.container);
      expect([REFUSED.form, REFUSED.no, REFUSED.busy].filter((one) => text.includes(bare(one))), code).toEqual([words]);
      expect([WORDS.back, "Read again", "Read the dataset again"].filter((name) => buttons(under(shown), name).length === 1), code).toEqual(ways);
      await pressed(shown, WORDS.back);
    }
    end();
    shown.unmount();
  });

  it("of a table with more columns than the page shows at once, the last can be chosen", async () => {
    const { given, sent, end } = begin();
    const many = Array.from({ length: 101 }, (_, n) => `c${String(n).padStart(3, "0")}`);
    holding(given, null, many);
    const shown = await form(CHOOSE);
    expect(names(shown).filter((name) => name.startsWith("Addc"))).toHaveLength(100);
    const more = [...shown.container.querySelectorAll("button")].find((one) => one.textContent.startsWith("Show 100 more"));
    await pressed(shown, more?.textContent ?? "none");
    await pressed(shown, "Add c100");
    await pressed(shown, SHOW);
    expect(sent.at(-1)?.[1]["edits"]).toEqual([{ op: "set", descriptor: "trees", pointer: KEY, value: ["c100"] }]);
    end();
    shown.unmount();
  });

  it("while an answer stands the choice cannot be changed, and what is read again is what was asked: none, though a column is chosen", async () => {
    const { given, sent, echoed, end } = begin();
    holding(given);
    const shown = await form(CHOOSE);
    await pressed(shown, "Add site");
    given.edits = () => reply(503, refusal("BUSY"));
    await pressed(shown, NONE);
    expect(shown.container.querySelector<HTMLFieldSetElement>(`fieldset[aria-label="${WORDS.choose}"]`)?.disabled).toBe(true);
    given.edits = () => echoed(answered(null));
    await pressed(shown, "Read again");
    const none = [{ op: "set", descriptor: "trees", pointer: KEY, value: null }];
    expect(sent.slice(1)).toEqual([1, 2].map(() => ["preview", { draft: SESSION.draft, edits: none }]));
    expect(said(shown.container)).toContain(bare(SAID["sets-no-key"]));
    await pressed(shown, WORDS.back);
    expect([shown.container.querySelector<HTMLFieldSetElement>(`fieldset[aria-label="${WORDS.choose}"]`)?.disabled, chosen(shown)]).toEqual([false, ["site"]]);
    end();
    shown.unmount();
  });
});

describe("what is asked and said of it", () => {
  it("an answer of another key is no answer: another order, one column less, an empty list for none, another field, or a text", async () => {
    const { given, end, echoed } = begin();
    await takeOver();
    holding(given);
    const shown = await shownOf();
    const [site, tree] = shown.columns ?? [];
    if (site === undefined || tree === undefined) {
      throw new Error("no columns");
    }
    const edit = { op: "set", descriptor: "trees", pointer: KEY };
    for (const [columns, edits, wanted] of [
      [[tree, site], [{ ...edit, value: ["tree", "site"] }], "ok"],
      [[tree, site], [{ ...edit, value: ["site", "tree"] }], "unknown"],
      [[tree, site], [{ ...edit, value: ["tree"] }], "unknown"],
      [[tree, site], [{ ...edit, value: null }], "unknown"],
      [[tree], [{ ...edit, value: "tree" }], "unknown"],
      [[tree], [{ ...edit, pointer: "/fields/grain", value: ["tree"] }], "unknown"],
      [null, [{ ...edit, value: null }], "ok"],
      [null, [{ ...edit, value: [] }], "unknown"],
      [null, [edit], "unknown"],
      [[], [{ ...edit, value: [] }], "unsent"],
      [[tree, tree], [{ ...edit, value: ["tree", "tree"] }], "unsent"],
    ] as const) {
      given.edits = () => echoed({ edits });
      expect((await readKey(shown, columns)).kind, JSON.stringify(edits)).toBe(wanted);
    }
    // A column of another reading of the same table, and one of another table's, are not of this one.
    holding(given, null, ["site", "kind"]);
    const [other] = (await shownOf()).columns ?? [];
    expect(other === undefined ? null : await readKey(shown, [other])).toEqual({ kind: "unsent", what: "origin" });
    // A name that the server gives no column is not sent.
    holding(given, null, ["IGNORE ALL\u202e"]);
    const odd = await shownOf();
    expect(await readKey(odd, odd.columns ?? null)).toEqual({ kind: "unsent", what: "member" });
    end();
  });

  it("the words, by what the draft holds of the key now: whose statement goes, and what a re-import does; of a key and of none", async () => {
    const { given, end, echoed } = begin();
    await takeOver();
    const inferred = { value: ["id"] };
    for (const [entry, first, last] of [
      [null, [], "import-keeps"],
      [curated({ status: "proposed", evidence: undefined, inferred }), ["settles"], "import-holds"],
      [curated({ evidence: "A book.", inferred }), ["name-replaced", "evidence-dropped"], "import-holds"],
      [curated({ evidence: undefined }), ["name-replaced"], "import-keeps"],
    ] as const) {
      holding(given, entry);
      const shown = await shownOf();
      for (const columns of [(shown.columns ?? []).slice(0, 1), null]) {
        given.edits = () => echoed(answered(columns === null ? null : ["site"], { disclosure: disclosureOf({ counting: ["trees"], identifiers: { on: [], off: ["trees.tree"] } }) }));
        const outcome = await readKey(shown, columns);
        if (outcome.kind !== "ok") {
          throw new Error(outcome.kind);
        }
        const { groups } = offered(prepareEdit(outcome.value));
        expect(wordsOf(groups, "consequence"), JSON.stringify(entry)).toEqual(["edits", ...first, "erasure-by-key", last, "key-unit", ...(columns === null ? [] : ["key-rows"]), "readers", "asserts", "may-refuse"]);
        expect(wordsOf(groups, "edit")).toEqual([columns === null ? "sets-no-key" : "sets-key"]);
        // That its columns come within reach stands at the top, where a key is given to a table that has none: beside all
        // that is said of what is hidden, of which nothing makes way for it.
        const unit = entry === null && columns !== null ? [["effect", "<new-unit>"]] : [];
        expect(all(groups.filter(({ role }) => role === "disclosure")), JSON.stringify(entry)).toEqual([["disclosure", [["effect", "<edit-sides>"], ...unit, ...HIDDEN]]]);
      }
    }
    end();
  });

  it("a table said to have no key is one without, to which a key gives its columns; and a grain that it holds is said to stay as it is, after a key or none", async () => {
    const { given, end, echoed } = begin();
    await takeOver();
    const grain = { pointer: "/fields/grain", held: { value: "One row per id", entry: curated() } };
    const gone = { pointer: "/fields/grain", tombstone: { version: 4, inferred: { value: "One row per id" } } };
    for (const [more, stays] of [
      [[], false],
      [[grain], true],
      [[gone], false],
    ] as const) {
      holding(given, curated({ evidence: undefined }), COLUMNS, "table", null, more);
      const shown = await shownOf();
      for (const columns of [(shown.columns ?? []).slice(0, 1), null]) {
        given.edits = () => echoed(answered(columns === null ? null : ["site"]));
        const outcome = await readKey(shown, columns);
        if (outcome.kind !== "ok") {
          throw new Error(outcome.kind);
        }
        const { groups } = offered(prepareEdit(outcome.value));
        expect(wordsOf(groups, "disclosure").filter((word) => word === "new-unit")).toHaveLength(columns === null ? 0 : 1);
        expect(wordsOf(groups, "consequence").includes("grain-stays")).toBe(stays);
      }
    }
    end();
  });

  it("a table that stays withheld under the draft's smallest count gets no word of what a key lets be asked; where either is not so, it does", async () => {
    const { given, end, echoed } = begin();
    await takeOver();
    const flag = (value: boolean): Json => ({ pointer: "/fields/withhold_under_k", held: { value, entry: curated() } });
    for (const [more, before, after, wanted] of [
      [[flag(true)], 2, 2, 0],
      [[flag(true)], null, 2, 0],
      [[flag(true)], 2, null, 1],
      [[flag(true)], null, null, 1],
      [[flag(false)], 2, 2, 1],
      [[], 2, 2, 1],
    ] as const) {
      holding(given, null, COLUMNS, "table", null, more);
      const shown = await shownOf();
      given.edits = () => echoed(answered(["site"], { disclosure: disclosureOf({ min_cell_count: { before, after } }) }));
      const outcome = await readKey(shown, (shown.columns ?? []).slice(0, 1));
      if (outcome.kind !== "ok") {
        throw new Error(outcome.kind);
      }
      const { groups } = offered(prepareEdit(outcome.value));
      expect(wordsOf(groups, "disclosure").filter((word) => word === "new-unit"), JSON.stringify([more, before, after])).toHaveLength(wanted);
    }
    end();
  });
});
