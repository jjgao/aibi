/**
 * A label or a definition that a person types, and the evidence they give for it or for a confirmation (D483); row R87f has its tests in
 * `typed-form.test.tsx`.
 *
 * - **What the server takes.** `tests/fixtures/typed-texts.json` is a domain of texts with the running server's verdict on
 *   each, as a label, a definition and an evidence, written by `server/tests/core/operator/test_typed_texts.py`: the page
 *   refuses exactly those that the server refuses, sends none of them, and sends each of the others as it is, to the unit.
 * - **What is shown.** What a text's exact form does not tell is said in words, held to the domain by an oracle that reads
 *   the text's own characters and a list written by hand; the text is shown from the server's reading.
 * - **What becomes of it.** The text stays after every end but the one the server calls done; every way out of the form asks
 *   while it is unsent; a lock says that it dropped one.
 *
 * What the sentences say is so is held by `test_edit_words.py` and `test_edit_imports.py`; what a browser makes of a paste,
 * by `e2e/typed.spec.ts`.
 *
 * Mutants: a bound counted in units or bytes, or of another field; a text trimmed, normalised or cut on its way; a secret
 * sent to be refused; a refusal that names the text; the wrong field's words; evidence left out of the request, or sent
 * empty; the edges, the blank or the spelled escape not said, or said of every text; the current value put into the field;
 * a preview of an earlier text shown beside a later one; the field open to change under a preview; the text cleared by a
 * refusal, a cancel or an unknown end, or kept after a done one; a way out that does not ask, or asks with nothing typed;
 * the question at leaving kept over an emptied field, or not put anew by a second way out; another write of the page taken
 * for the form's; a number of the words that is not the client's; the question left standing, or its place forgotten, once the
 * write that was out is made, or dropped by a write that was not; the focus taken from the question or a notice by a write's end;
 * "Stay here" that leaves; a lock that says nothing, or says it where nothing was typed, or keeps the text.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { act } from "react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import { TYPED_LIMITS } from "../../src/api/curator";
import { IDLE_LIMIT_MS, operator } from "../../src/api/operator";
import { heldAt, readEdit, readText, refusesText } from "../../src/api/reads";
import { fates, type Group, prepareEdit, prepareImport, sendPrepared } from "../../src/api/writes";
import { REFUSED } from "../../src/operator/Edits";
import { TOLD } from "../../src/operator/Fate";
import { DROPPED, WORDS as LOCKED } from "../../src/operator/LockedFate";
import { ACTIONS } from "../../src/operator/Sure";
import { NO_TEXT, WORDS } from "../../src/operator/Typed";
import { all, leavesSaid, without, wordsOf } from "./groups-support";
import { bare, buttons, holding, press, refusal, reply, said, settle, TOKEN } from "./operator-support";
import { type Answers, curated, descriptorOf, digest, editedJson, editPreviewOf, held, offered, readPart, readShown, readState, SESSION, type Shown, takeOver } from "./session-support";
import { walksEveryPlace } from "./time";
import { alerts, asks, begin, DEFINITION, fields, FIELDS, form, heading, holds, type Json, LABEL, pressed, SHOW, type, type Typing } from "./typing-support";

walksEveryPlace();

type Of = "label" | "definition" | "evidence";
interface Row extends Readonly<Record<Of, string | null>> {
  readonly name: string;
  readonly text: readonly (readonly [string, number])[];
}

const read = (at: string): unknown => JSON.parse(readFileSync(path.join(import.meta.dirname, at), "utf8"));
const ROWS = (read("../fixtures/typed-texts.json") as readonly Row[]).map((row) => ({ ...row, text: row.text.map(([one, times]) => one.repeat(times)).join("") }));
const OF = ["label", "definition", "evidence"] as const;
const POINTER = { label: "/label", definition: "/definition", evidence: "evidence" } as const;

let page: Typing["page"];
let given: Answers;
let sent: Typing["sent"];
let echoed: Typing["echoed"];
let end: Typing["end"];

beforeEach(() => {
  ({ page, given, sent, echoed, end } = begin());
});

afterEach(() => {
  end();
});

/** A descriptor of a kind with these fields, read in the session the page holds. */
async function shownWith(fields: readonly Json[] = FIELDS, kind = "table"): Promise<Shown> {
  given.descriptors = () => reply(200, JSON.stringify({ dataset: "orchard", session: SESSION.session, draft: SESSION.draft, total: 1, descriptors: [held("trees", kind)] }));
  given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, kind, fields })));
  const state = await readState();
  const [listed] = (await readPart(state)).descriptors;
  if (listed === undefined) {
    throw new Error("no descriptor");
  }
  return readShown(state, listed);
}

const label = (shown: Shown): Shown["fields"][number] => {
  const found = heldAt(shown, "/label");
  if (found === null) {
    throw new Error("no label");
  }
  return found;
};

/** What is prepared of a typed text, as the fake server read it. */
async function prepared(shown: Shown, text: string, evidence: string | null = null, pointer: "/label" | "/definition" = "/label"): Promise<readonly Group[]> {
  const outcome = await readText(pointer, shown, text, evidence);
  if (outcome.kind !== "ok") {
    throw new Error(`no preview: ${JSON.stringify(outcome)}`);
  }
  return offered(prepareEdit(outcome.value)).groups;
}


describe("which texts the page sends, and how", () => {
  it("the domain meets every verdict, for each field", () => {
    expect(ROWS.length).toBeGreaterThan(400);
    for (const of of OF) {
      expect(new Set(ROWS.map((row) => row[of]))).toEqual(new Set([null, "INVALID_JSON", "INVALID_VALUE", "LIMIT_EXCEEDED"]));
    }
  });

  it("refuses exactly those that the server refuses, each for what is wrong with it", async () => {
    await takeOver();
    const wrong: unknown[] = [];
    for (const row of ROWS) {
      for (const of of OF) {
        // INVALID_VALUE is the server's of an empty text and of a secret's form alike: the domain's own names tell them.
        const wanted = row[of] === null ? null : row[of] === "INVALID_JSON" ? "code" : row[of] === "LIMIT_EXCEEDED" ? "long" : row.name === "empty" ? "empty" : "secret";
        const found = refusesText(POINTER[of], row.text);
        if (found !== wanted) {
          wrong.push([row.name, of, wanted, found]);
        }
      }
    }
    expect(wrong).toEqual([]);
    // The page's own token inside a longer word, whose form is no token's, as the server finds its own.
    expect([refusesText("/label", `x${TOKEN}y`), refusesText("evidence", `x${TOKEN}y`)]).toEqual(["secret", "secret"]);
  });

  it("sends each of the others as it is, as the value and as the evidence of either edit, and none of those that are refused", async () => {
    await takeOver();
    const shown = await shownWith();
    const field = label(shown);
    const wrong: unknown[] = [];
    for (const row of ROWS) {
      const cases = [
        ["label", { op: "set", descriptor: "trees", pointer: "/label", value: row.text }, () => readText("/label", shown, row.text, null)],
        ["definition", { op: "set", descriptor: "trees", pointer: "/definition", value: row.text }, () => readText("/definition", shown, row.text, null)],
        ["evidence", { op: "set", descriptor: "trees", pointer: "/label", value: "Pear", evidence: row.text }, () => readText("/label", shown, "Pear", row.text)],
        ["evidence", { op: "confirm", descriptor: "trees", pointers: ["/label"], evidence: row.text }, () => readEdit("confirm", shown, field, row.text)],
      ] as const;
      for (const [of, edit, ask] of cases) {
        sent.length = 0;
        const outcome = await ask();
        const wanted = row[of] === null ? ["ok", [["preview", { draft: SESSION.draft, edits: [edit] }]]] : ["unsent", []];
        if (JSON.stringify([outcome.kind, sent]) !== JSON.stringify(wanted)) {
          wrong.push([row.name, edit.op, of, outcome.kind]);
        }
      }
    }
    expect(wrong).toEqual([]);
  }, 120_000);

  it("a removal takes no evidence, and an answer of another text, another evidence or none is no answer to what was asked", async () => {
    await takeOver();
    const shown = await shownWith();
    sent.length = 0;
    expect((await readEdit("remove", shown, label(shown), "Seen")).kind).toBe("unsent");
    expect(sent).toEqual([]);
    const edit = { op: "set", descriptor: "trees", pointer: "/label", value: "Pear", evidence: "Seen" };
    const others = [{ ...edit, value: "Pears" }, { ...edit, value: "Pear " }, { ...edit, evidence: "seen" }, { ...edit, evidence: undefined }, { ...edit, pointer: "/definition" }, { ...edit, descriptor: "plots" }, { ...edit, op: "remove" }];
    for (const [other, kind] of [[edit, "ok"], ...others.map((one) => [one, "unknown"] as const)] as const) {
      given.edits = () => reply(200, JSON.stringify(editPreviewOf({ edits: [other] })));
      expect((await readText("/label", shown, "Pear", "Seen")).kind, JSON.stringify(other)).toBe(kind);
    }
  });
});

describe("what the confirmation of a typed text shows", () => {
  it("the text, whole, and in words what its exact form does not tell, of the value and of the evidence, for every text the server takes", async () => {
    await takeOver();
    const shown = await shownWith();
    // What the page writes for a character that it does not draw, by hand; the domain's other spellings are of none.
    const spelled = new Set(["\\x00", "a\\xadb", "\\xa0", "\\x0a", "\\u200b", "\\ue000", "\\U000e0041", "\\\\xad"]);
    const blank = new Set([" ", "\t", "\n"]);
    expect(ROWS.filter(({ text }) => spelled.has(text)).length).toBe(spelled.size);
    const wrong: unknown[] = [];
    const met: Record<string, number> = {};
    for (const { name, text, definition } of ROWS) {
      if (definition !== null) {
        continue;
      }
      const wanted = [
        ...(Array.from(text).every((one) => blank.has(one)) ? ["typed-blank"] : blank.has(text.charAt(0)) || blank.has(text.charAt(text.length - 1)) ? ["typed-edges"] : []),
        ...(spelled.has(text) ? ["typed-spelled"] : []),
      ];
      const groups = await prepared(shown, text, text, "/definition");
      const values = groups.flatMap(({ role, items }) => items.flatMap((item) => (item.role === "value" || item.role === "evidence") && (role === "typed" || role === "evidence") ? [JSON.stringify(all([{ role, items: [item] }]))] : []));
      const whole = JSON.stringify([[["typed", [["value", text]]]], [["evidence", [["evidence", text]]]]].map((one) => JSON.stringify(one)));
      if (JSON.stringify([wordsOf(groups, "typed"), wordsOf(groups, "evidence")]) !== JSON.stringify([wanted, wanted]) || JSON.stringify(values) !== whole) {
        wrong.push([name, wanted, wordsOf(groups, "typed"), wordsOf(groups, "evidence")]);
      }
      for (const word of wanted) {
        met[word] = (met[word] ?? 0) + 1;
      }
    }
    expect(wrong).toEqual([]);
    expect(Object.keys(met).sort()).toEqual(["typed-blank", "typed-edges", "typed-spelled"]);
  }, 120_000);

  it("what a text does to the field: whose name and evidence it replaces, who sees it, what a re-import and the search make of it, and whether it settles the descriptor, each where it is so", async () => {
    await takeOver();
    const inferred = { value: "Guess" };
    const proposed = curated({ status: "proposed", by: "importer:aibi", evidence: "A guess.", inferred });
    const cases: readonly (readonly [string, Json | null, string | null, readonly string[]])[] = [
      ["nothing there", null, null, ["typed-seen", "import-keeps", "search-reads"]],
      ["nothing there, with evidence", null, "Seen", ["typed-seen", "evidence-seen", "import-keeps", "search-reads"]],
      ["a removal of an import's", { tombstone: { version: 4, inferred } }, null, ["typed-seen", "import-typed", "search-reads"]],
      ["an import's", { held: { value: "x", entry: proposed } }, null, ["evidence-dropped", "typed-seen", "settles", "import-typed", "search-reads"]],
      ["somebody's over an import's", { held: { value: "x", entry: curated({ inferred }) } }, "Seen", ["name-replaced", "evidence-dropped", "typed-seen", "evidence-seen", "import-typed", "search-reads"]],
      ["somebody's own", { held: { value: "x", entry: curated({ evidence: undefined }) } }, null, ["name-replaced", "typed-seen", "import-keeps", "search-reads"]],
    ];
    // What the edit does to its field, told apart from the others'.
    expect(wordsOf(await prepared(await shownWith(), "Pear"), "edit")).toEqual(["sets-field"]);
    const { searched } = read("../fixtures/removable-fields.json") as { readonly searched: Readonly<Record<string, readonly string[]>> };
    const saidOf = ["import-stays", "import-goes", "import-asks", "import-fills", "name-replaced", "evidence-dropped", "typed-seen", "evidence-seen", "settles", "maps", "import-keeps", "import-typed", "import-yields", "import-holds", "import-replaces", "import-label", "search-reads", "search-loses"];
    for (const kind of ["dataset", "table", "column", "relationship", "coverage", "endpoint"]) {
      for (const pointer of ["/label", "/definition"] as const) {
        for (const [name, field, evidence, of] of cases) {
          // Of any but the dataset, another value of the source's replaces the text, and none does not (D482).
          const wanted = of.flatMap((word) => {
            if (word === "search-reads" && searched[kind]?.includes(pointer) !== true) {
              return [];
            }
            // A relationship, a coverage and an endpoint that an import gave can go with the text (D486).
            const goes = ["relationship", "coverage", "endpoint"].includes(kind) && field !== null && "held" in field;
            return word === "import-typed" && kind !== "dataset" ? ["import-yields", ...(goes ? ["import-goes"] : [])] : [word];
          });
          const shown = await shownWith(field === null ? [] : [{ pointer, ...field }], kind);
          const words = wordsOf(await prepared(shown, "Pear", evidence, pointer), "consequence");
          const own = kind === "dataset" && pointer === "/label" && wanted.includes("import-typed") ? [...wanted, "import-label"] : wanted;
          expect(words.filter((word) => saidOf.includes(word)).sort(), `${kind} ${pointer} ${name}`).toEqual([...own].sort());
        }
      }
    }
    // The evidence of a confirmation: said so, and shown, and nothing said of a text.
    const shown = await shownWith();
    const outcome = await readEdit("confirm", shown, label(shown), " Seen");
    const groups = outcome.kind === "ok" ? offered(prepareEdit(outcome.value)).groups : [];
    expect(groups.map(({ role }) => role)).not.toContain("typed");
    expect([wordsOf(groups, "evidence"), wordsOf(groups, "consequence").includes("evidence-seen"), wordsOf(groups, "consequence").includes("typed-seen")]).toEqual([["typed-edges"], true, false]);
  });

  it("the longest of each, together, in the widest characters, is still offered", async () => {
    await takeOver();
    const shown = await shownWith();
    expect(leavesSaid(await prepared(shown, "\u{1f600}".repeat(10_000), "\u{1f600}".repeat(10_000), "/definition")).length).toBeGreaterThan(10);
  });

  it("changes with the text and with the evidence, and with nothing else of the request", async () => {
    await takeOver();
    const shown = await shownWith();
    const one = JSON.stringify(all(await prepared(shown, "Pear", "Seen")).filter(([role]) => role === "typed" || role === "evidence" || role === "edit"));
    expect(without(["edits", 0, "value"])).toBe("edits.[].value");
    for (const [text, evidence, pointer] of [["Pears", "Seen", "/label"], ["Pear", "seen", "/label"], ["Pear", null, "/label"], ["Pear", "Seen", "/definition"]] as const) {
      expect(JSON.stringify(all(await prepared(shown, text, evidence, pointer)).filter(([role]) => role === "typed" || role === "evidence" || role === "edit"))).not.toBe(one);
    }
  });
});

const routes = (): string[] => sent.map(([route]) => route);

/** Lock the page. */
async function lock(): Promise<void> {
  await act(async () => {
    operator.forget();
    await Promise.resolve();
  });
  await settle();
}

describe("the form", () => {
  it("says why a text is not sent, by what is wrong and with which field, keeps it, and quotes nothing of it", async () => {
    const shown = await form(DEFINITION);
    expect(said(shown.container)).toContain(bare(WORDS.none));
    const cases = [
      ["", "", NO_TEXT.empty["/definition"]],
      ["a".repeat(10_001), "", NO_TEXT.long["/definition"]],
      ["a", "b".repeat(10_001), NO_TEXT.long.evidence],
      ["a\uffff", "", NO_TEXT.code],
      ["a", "\ud800", NO_TEXT.code],
      // Both are wrong: the text comes first, as it stands in the form.
      ["", "\ud800", NO_TEXT.empty["/definition"]],
      [`see ${TOKEN}`, "", NO_TEXT.secret],
      ["a", TOKEN, NO_TEXT.secret],
    ] as const;
    for (const [text, evidence, words] of cases) {
      type(shown, 0, text);
      type(shown, 1, evidence);
      await pressed(shown, SHOW);
      expect([alerts(shown), fields(shown).map((one) => one.value)], words).toEqual([[words], [text, evidence]]);
    }
    expect(routes()).toEqual(["take-over"]);
    type(shown, 0, "a");
    type(shown, 1, "");
    await pressed(shown, SHOW);
    // No evidence is none, never an empty one.
    expect([alerts(shown), sent.at(-1)?.[1]["edits"]]).toEqual([[], [{ op: "set", descriptor: "trees", pointer: "/definition", value: "a" }]]);
  });

  it("asks nothing while characters are being composed", async () => {
    const shown = await form(LABEL);
    type(shown, 0, "n");
    act(() => {
      fields(shown)[0]?.dispatchEvent(new CompositionEvent("compositionstart", { bubbles: true }));
    });
    await pressed(shown, SHOW);
    expect([alerts(shown), routes()]).toEqual([[NO_TEXT.composing], ["take-over"]]);
    act(() => {
      fields(shown)[0]?.dispatchEvent(new CompositionEvent("compositionend", { bubbles: true }));
    });
    await pressed(shown, SHOW);
    expect(routes()).toEqual(["take-over", "preview"]);
  });

  it("shows no answer beside another text than the one it is of: an earlier one that comes late is dropped", async () => {
    const shown = await form(LABEL);
    const late: ((response: Response) => void)[] = [];
    given.edits = () => new Promise<Response>((resolve) => late.push(resolve));
    type(shown, 0, "Pear");
    await pressed(shown, SHOW);
    const first = echoed();
    await pressed(shown, WORDS.back);
    expect([fields(shown)[0]?.value, fields(shown)[0]?.matches(":disabled")]).toEqual(["Pear", false]);
    type(shown, 0, "Plum");
    given.edits = echoed;
    await pressed(shown, SHOW);
    // The client asks one preview at a time: this one waits for the earlier to end, and is asked again by a press.
    expect(shown.container.innerHTML).not.toContain("Plum<");
    late[0]?.(first);
    await settle();
    expect(said(shown.container)).not.toContain("Pear");
    await pressed(shown, "Read again");
    const dialog = bare(shown.container.querySelector('section[aria-label="what the typed text would change"]')?.textContent ?? "");
    expect([dialog.includes("Plum"), dialog.includes("Pear")]).toEqual([true, false]);
  });

  it("keeps the text after a cancel, a preview that was refused, a change that was refused and one that nothing is known of, and says so", async () => {
    const shown = await form(LABEL);
    type(shown, 0, "Pear");
    await pressed(shown, SHOW);
    await pressed(shown, "Cancel");
    expect([fields(shown)[0]?.value, holds()]).toEqual(["Pear", true]);
    given.edits = () => reply(422, refusal("INVALID_VALUE"));
    await pressed(shown, SHOW);
    expect([fields(shown)[0]?.value, said(shown.container).includes("INVALID_VALUE")]).toEqual(["Pear", true]);
    await pressed(shown, WORDS.back);
    given.edits = echoed;
    for (const [answer, told, lost] of [
      [() => reply(422, refusal("INVALID_VALUE")), TOLD.set.refused, false],
      [() => reply(500, "{}"), TOLD.set.unknown, true],
    ] as const) {
      given.change = answer;
      await pressed(shown, SHOW);
      await pressed(shown, ACTIONS.set.send);
      expect([...shown.container.querySelectorAll(".fate [role='status']")].map((one) => one.textContent)).toContain(told);
      expect([fields(shown)[0]?.value, holds(), said(shown.container).includes(bare(WORDS.unmade)), said(shown.container).includes(bare(WORDS.lost))], told).toEqual(["Pear", true, true, lost]);
      // What cannot be sent from here is not offered to be; what can is.
      expect(said(shown.container).includes(bare(SHOW)), told).toBe(!lost);
      if (!lost) {
        // The state that was read is of before the write: what was read of it is asked again first.
        expect(fates.held(await shownWith())).toBe(true);
      }
    }
  });

  it("no way out drops a text without asking: the buttons of the form's own place and of a notice; stay keeps it, leave drops it", async () => {
    const shown = await form(LABEL);
    expect(holds()).toBe(false);
    type(shown, 0, "Pear");
    expect(holds()).toBe(true);
    for (const way of ["All datasets", "This dataset", "Back to the descriptor"]) {
      await pressed(shown, way);
      expect([asks(shown), fields(shown)[0]?.value, heading(shown).startsWith(bare("Change the label"))], way).toEqual([true, "Pear", true]);
      await pressed(shown, WORDS.stay);
      expect([asks(shown), fields(shown)[0]?.value, document.activeElement === shown.container.querySelector(".curation h2")], way).toEqual([false, "Pear", true]);
    }
    given.change = () => reply(422, refusal("INVALID_VALUE"));
    await pressed(shown, SHOW);
    await pressed(shown, ACTIONS.set.send);
    const notice = [...shown.container.querySelectorAll(".fate button")].map((button) => button.textContent);
    await press(shown.container, notice.find((words) => words.startsWith("Read")) ?? "no way from the notice");
    expect([asks(shown), fields(shown)[0]?.value]).toEqual([true, "Pear"]);
    await pressed(shown, WORDS.leave);
    expect([asks(shown), fields(shown).length, holds(), holding(shown.container, "Pear")]).toEqual([false, 0, false, 0]);
    // Evidence alone is a text to lose too; a field emptied again holds none.
    for (const words of ["What the draft holds", "Open trees", LABEL]) {
      await pressed(shown, words);
    }
    type(shown, 1, "Seen");
    await pressed(shown, "All datasets");
    expect([asks(shown), fields(shown)[1]?.value, holds()]).toEqual([true, "Seen", true]);
    await pressed(shown, WORDS.stay);
    type(shown, 1, "");
    type(shown, 0, "Plum");
    type(shown, 0, "");
    await pressed(shown, "All datasets");
    expect([asks(shown), fields(shown).length, holds()]).toEqual([false, 0, false]);
  });

  it("the question at leaving goes with the last character, and does not come back with the next text; each way out puts it anew, and leads to its own place", async () => {
    const shown = await form(LABEL);
    const question = (): Element | undefined => [...shown.container.querySelectorAll("p")].find((one) => one.textContent === WORDS.leaving);
    type(shown, 0, "x");
    await pressed(shown, "All datasets");
    expect(document.activeElement).toBe(question());
    fields(shown)[0]?.focus();
    type(shown, 0, "");
    expect(asks(shown)).toBe(false);
    for (const text of ["P", "Pe", "Pears of the north"]) {
      type(shown, 0, text);
      expect([asks(shown), document.activeElement === fields(shown)[0], fields(shown)[0]?.value], text).toEqual([false, true, text]);
    }
    for (const way of ["All datasets", "All datasets", "This dataset"]) {
      await pressed(shown, way);
      const asked = question();
      expect([asks(shown), asked !== undefined && document.activeElement === asked], way).toEqual([true, true]);
      fields(shown)[0]?.focus();
    }
    // Only an emptied field answers it, no other typing.
    type(shown, 0, "Pears of the south");
    expect([asks(shown), document.activeElement === fields(shown)[0]]).toEqual([true, true]);
    await pressed(shown, WORDS.leave);
    expect([asks(shown), heading(shown)]).toEqual([false, bare("Dataset orchard")]);
  });

  it.each([
    ["made", () => reply(200, editedJson()), "done"],
    ["refused", () => reply(422, refusal("INVALID_VALUE")), "refused"],
    ["unknown", () => reply(500, "{}"), "unknown"],
  ] as const)("a write that ends while the question at leaving stands, %s: the page goes where the person was going only if nothing is left to lose", async (end, answer, state) => {
    for (const [way, place] of [["All datasets", "Datasets"], ["This dataset", "Dataset orchard"]] as const) {
      // After a cancel too: the button that comes back then takes the focus for a press, and never for a write's end.
      for (const cancelled of [false, true]) {
        const shown = await form(LABEL);
        type(shown, 0, "Pear");
        if (cancelled) {
          await pressed(shown, SHOW);
          await pressed(shown, "Cancel");
        }
        let ends: (response: Response) => void = () => undefined;
        given.change = () => new Promise<Response>((resolve) => (ends = resolve));
        await pressed(shown, SHOW);
        await pressed(shown, ACTIONS.set.send);
        await pressed(shown, way);
        const focused = (): string => bare(document.activeElement?.textContent ?? "");
        expect([asks(shown), focused(), fields(shown)[0]?.value]).toEqual([true, bare(WORDS.leaving), "Pear"]);
        ends(answer());
        await settle();
        expect([...shown.container.querySelectorAll(".fate [role='status']")].map((one) => one.textContent)).toContain(TOLD.set[state]);
        const wanted = end === "made" ? [false, bare(place), bare(place), undefined, false] : [true, bare(WORDS.leaving), bare("Change the label of trees in the draft of the dataset orchard"), "Pear", true];
        expect([asks(shown), focused(), heading(shown), fields(shown)[0]?.value, holds()], `${way} ${String(cancelled)}`).toEqual(wanted);
        await lock();
        shown.unmount();
        fates.dismissDropped();
      }
    }
  });

  it("while its own write is out the form says no end and offers no change; another write of the page changes nothing here", async () => {
    const answer = page.answer;
    let uploaded: (response: Response) => void = () => undefined;
    page.answer = (url) => (url.includes("upload") ? new Promise<Response>((resolve) => (uploaded = resolve)) : answer(url));
    const shown = await form(LABEL);
    const says = (): readonly boolean[] => [WORDS.back, WORDS.lost].map((words) => said(shown.container).includes(bare(words)));
    const imported = prepareImport({ dataset: "meadow", file: new File(["tree\n1\n"], "trees.csv"), original: "trees.csv", name: null });
    if ("kind" in imported) {
      throw new Error(imported.why);
    }
    await act(async () => {
      void sendPrepared(imported);
      await Promise.resolve();
    });
    await settle();
    const out = (): string[] => fates.live().filter(({ state }) => state.kind === "out").map(({ operation }) => operation);
    expect(out()).toEqual(["import_dataset"]);
    type(shown, 0, "Pear");
    given.edits = () => reply(422, refusal("INVALID_VALUE"));
    await pressed(shown, SHOW);
    expect(says()).toEqual([true, false]);
    await pressed(shown, WORDS.back);
    expect(fields(shown)[0]?.matches(":disabled")).toBe(false);
    // One write is out at a time: the page's other one ends first.
    uploaded(reply(500, "{}"));
    await settle();
    given.edits = echoed;
    let failed: (response: Response) => void = () => undefined;
    given.change = () => new Promise<Response>((resolve) => (failed = resolve));
    await pressed(shown, SHOW);
    await pressed(shown, ACTIONS.set.send);
    expect([out(), ...says()]).toEqual([["set"], false, false]);
    failed(reply(500, "{}"));
    await settle();
    expect(says()).toEqual([false, true]);
  });

  it("the focus comes back to the button that shows the change after a cancel and a refusal; what was said of an earlier press goes with the next", async () => {
    const shown = await form(LABEL);
    const back = (): string => bare(document.activeElement?.textContent ?? "");
    await pressed(shown, SHOW);
    expect([alerts(shown), back()]).toEqual([[NO_TEXT.empty["/label"]], bare(SHOW)]);
    type(shown, 0, "Pear");
    await pressed(shown, SHOW);
    expect(alerts(shown)).toEqual([]);
    await pressed(shown, "Cancel");
    expect([alerts(shown), back()]).toEqual([[], bare(SHOW)]);
    given.change = () => reply(422, refusal("INVALID_VALUE"));
    await pressed(shown, SHOW);
    await pressed(shown, ACTIONS.set.send);
    expect(said(shown.container)).toContain(bare(WORDS.unmade));
    expect(back()).not.toBe(bare(SHOW));
    await pressed(shown, SHOW);
    expect(said(shown.container)).not.toContain(bare(WORDS.unmade));
    // The notice of the write that was refused still stands: that one is not out.
    await pressed(shown, WORDS.back);
    expect(back()).toBe(bare(SHOW));
  });

  it("a preview that the server had no place for is told apart from one it refused; to read it again gives its heading the focus anew", async () => {
    const shown = await form(LABEL);
    type(shown, 0, "Pear");
    const says = (): readonly boolean[] => [REFUSED.busy, REFUSED.form, REFUSED.no].map((words) => said(shown.container).includes(bare(words)));
    const headed = (): boolean => document.activeElement?.tagName === "H3" && document.activeElement.textContent === WORDS.show;
    given.edits = () => reply(503, refusal("BUSY"));
    await pressed(shown, SHOW);
    expect([says(), headed()]).toEqual([[true, false, false], true]);
    // What the draft does not admit: what was typed is to be changed, and nothing leads away from it.
    given.edits = () => reply(422, refusal("INVALID_VALUE"));
    // As a person's press has it, whose button then goes.
    [...shown.container.querySelectorAll("button")].find((button) => button.textContent === "Read again")?.focus();
    expect(headed()).toBe(false);
    await pressed(shown, "Read again");
    const ways = (): readonly boolean[] => ["Read again", "Read the dataset again", WORDS.back].map((words) => buttons(shown.container.querySelector('section[aria-label="what the typed text would change"]') ?? shown.container, words).length === 1);
    expect([says(), headed(), ways()]).toEqual([[false, true, false], true, [false, false, true]]);
    // A draft that moved on: nothing that is typed mends that.
    await pressed(shown, WORDS.back);
    given.edits = () => reply(409, refusal("CONFLICT"));
    await pressed(shown, SHOW);
    expect([says(), ways()]).toEqual([[false, false, true], [false, true, true]]);
  });

  it("asks for evidence as what may be given with a text, and as what is needed of a confirmation", async () => {
    for (const [last, words] of [[LABEL, WORDS.given], [DEFINITION, WORDS.given], ["Confirm /label with evidence…", WORDS.needed]] as const) {
      const shown = await form(last);
      expect(fields(shown).at(-1)?.closest("label")?.textContent, last).toBe(`${words}. ${WORDS.lines}`);
      shown.unmount();
      await lock();
    }
  });

  it("the numbers in its words are the client's, and its words name each way by which this page locks under a text", () => {
    expect(WORDS.kept).toContain(`after ${IDLE_LIMIT_MS === 600_000 ? "ten minutes" : "another time"} without`);
    expect(WORDS.kept).toContain("press Forget the token.");
    expect(WORDS.kept).toContain("as soon as the server takes your token no more;");
    for (const of of ["/label", "/definition", "evidence"] as const) {
      expect(/[0-9][0-9,]*/u.exec(NO_TEXT.long[of])?.[0], of).toBe(TYPED_LIMITS[of].toLocaleString("en-US"));
    }
  });

  it("what a lock said it dropped is still said after a later lock that drops nothing", async () => {
    const first = await form(LABEL);
    type(first, 0, "Quince");
    await lock();
    const shown = await form(LABEL);
    expect(fates.live().length).toBeGreaterThan(0);
    await lock();
    expect(said(shown.container)).toContain(bare(DROPPED));
  });

  it("a lock says that it dropped a text that was not known to be in the draft, there alone, until it is dismissed; and keeps nothing of it", async () => {
    const shown = await form(LABEL);
    await lock();
    expect(said(shown.container)).not.toContain(bare(DROPPED));
    for (const [send, wanted] of [
      [null, true],
      [() => new Promise<Response>(() => undefined), true],
      [() => reply(422, refusal("INVALID_VALUE")), true],
      [() => reply(200, editedJson()), false],
    ] as const) {
      const again = await form(LABEL);
      type(again, 0, "Quince");
      if (send !== null) {
        given.change = send;
        await pressed(again, SHOW);
        await pressed(again, ACTIONS.set.send);
      }
      await lock();
      expect([said(again.container).includes(bare(DROPPED)), holding(again.container, "Quince"), holds()], String(wanted)).toEqual([wanted, 0, false]);
      if (wanted) {
        const notice = [...again.container.querySelectorAll(".fate")].find((one) => one.textContent.includes(DROPPED));
        await act(async () => {
          notice?.querySelector("button")?.click();
          await Promise.resolve();
        });
        expect([said(again.container).includes(bare(DROPPED)), document.activeElement?.textContent]).toEqual([false, LOCKED.dismissed]);
      }
    }
  });
});

it("the session's draft in these tests is the one the page holds", () => {
  expect(SESSION.draft).toBe(digest("b"));
});
