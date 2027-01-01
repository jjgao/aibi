/**
 * The key of a table, chosen in the browser (D489; row R87h): where it is offered, that it is made of the columns that the
 * server lists, in the order in which they are pressed, or is none; what its confirmation says, held to a table by hand; what
 * is asked and sent; and that the choice stays where nothing was made of it. That each sentence is so is the server's tests'
 * (`test_key_words.py`, `test_edit_imports.py`, `test_keys.py`).
 *
 * Mutants: the button where no column is listed, or on a page that does not hold the session; the columns sorted, one of them
 * left out or sent twice; none sent as an empty list; another field's edit, or the order of another answer, taken; the words
 * of a text, of a key at none, or of none at a key; the rows said to have been read; the choice lost at a refusal, open to a change while an answer
 * stands, or asked about where the page holds no session; what is read again being the choice, where none was asked.
 */
import { describe, expect, it } from "vitest";

import { readKey } from "../../src/api/reads";
import { prepareEdit } from "../../src/api/writes";
import { Descriptor, TYPES } from "../../src/operator/Descriptor";
import { TOLD } from "../../src/operator/Fate";
import { WORDS } from "../../src/operator/Keys";
import { ACTIONS, SAID } from "../../src/operator/Sure";
import { wordsOf } from "./groups-support";
import { bare, HANDLE, refusal, reply, said } from "./operator-support";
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
function holding(given: Typing["given"], entry: Json | null = curated({ evidence: undefined }), columns: readonly string[] | null = COLUMNS, kind = "table"): void {
  given.descriptors = () => reply(200, JSON.stringify({ dataset: "orchard", session: SESSION.session, draft: SESSION.draft, total: 1, descriptors: [held("trees", kind)] }));
  given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, kind, fields: [{ pointer: "/label", held: { value: "Trees", entry: curated() } }, ...(entry === null ? [] : [{ pointer: KEY, held: { value: ["id"], entry } }])], ...(columns === null ? {} : { columns: columns.map((name) => ({ name })) }) })));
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
/** An answer that the draft's key would be this, before and after. */
const answered = (value: readonly string[] | null, over: Json = {}): Json => ({ changes: [change({ descriptor: "trees", pointer: KEY, before: { value: ["id"] }, after: { value, entry: curated() } })], ...over });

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
      expect(said(shown.container)).toContain(bare(WORDS.made));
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
    expect(shown.container.querySelector(".fate")?.textContent).toContain("KEY_NOT_UNIQUE");
    expect(chosen(shown)).toEqual(["site"]);
    await pressed(shown, "Add tree");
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
        given.edits = () => echoed(answered(columns === null ? null : ["site"]));
        const outcome = await readKey(shown, columns);
        if (outcome.kind !== "ok") {
          throw new Error(outcome.kind);
        }
        const { groups } = offered(prepareEdit(outcome.value));
        expect(wordsOf(groups, "consequence"), JSON.stringify(entry)).toEqual(["edits", ...first, "erasure-by-key", last, "key-unit", ...(columns === null ? [] : ["key-rows"]), "readers", "asserts", "may-refuse"]);
        expect(wordsOf(groups, "edit")).toEqual([columns === null ? "sets-no-key" : "sets-key"]);
      }
    }
    end();
  });
});
