/**
 * A field of a draft confirmed or removed, on the page (D481; row R87c), and a whole relationship, coverage or endpoint
 * confirmed (D486; row R87d; what it says and sends is `whole-edits.test.ts`'s): where it is offered on a descriptor's fields, what
 * the page says where it is not, what the place of an edit shows before its button, what it says of a preview the server
 * refused, or gave too late, and what becomes of the edit. What the confirmation holds is held to the answer by
 * `edit-writes.test.ts`; what is said besides, to the server by `server/tests/core/catalog/test_edit_words.py`,
 * `test_disclosure_words.py` and `test_removable_fields.py`; that all of it is rendered, by `sure.test.tsx`; the way there and
 * back, by `curation-flow.test.tsx`.
 *
 * Mutants: an edit offered without the hold, at another draft, beside a reading of before a write, or of a field by
 * itself that is confirmed with its whole descriptor; a removal of a field that something reads; a button that hands on another field or the other edit; a part of the
 * confirmation left out, or what is hidden told after the rest; an edit prepared again after it was sent; a second press sent;
 * a refusal said to be a lack of a place, or the reverse; a preview asked for again by the page itself; the way at the command
 * line left out, or named where reading again helps; Cancel that sends, or goes elsewhere.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { operator } from "../../src/api/operator";
import { type AskedEdit, readText, REMOVABLE } from "../../src/api/reads";
import { fates } from "../../src/api/writes";
import { Curation } from "../../src/operator/Curation";
import { Descriptor, OFFERS } from "../../src/operator/Descriptor";
import { Edit, NO_EDIT, REFUSED } from "../../src/operator/Edits";
import { AGAIN, Fates, TOLD } from "../../src/operator/Fate";
import { WORDS as REMOVAL } from "../../src/operator/Removal";
import { ACTIONS, CONFIRM_WHOLE, SAID } from "../../src/operator/Sure";
import { CLI_WAYS, WORDS as WAYS } from "../../src/operator/Ways";
import { bare, HANDLE, holding as holds, press, refusal, reply, said, type Server, server, settle } from "./operator-support";
import { render, type Rendered } from "./render";
import { answers, type Answers, change, curated, descriptorOf, digest, disclosureOf, editedJson, editJson, editPreviewOf, readPart, readShown, readState, readTheEdit, readTheRemoval, SESSION, type Shown, type State, stateJson, takeOver } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

const names = (container: Element): string[] => [...container.querySelectorAll("button")].map((button) => bare(button.textContent));
const posts = (page: Server): string[] => page.sent.filter(({ method }) => method === "POST").map(({ url }) => url.slice(url.lastIndexOf("/") + 1));
const offer = (container: Element): string[] => [...container.querySelectorAll(".offer")].map((one) => one.textContent);
const WAY = bare(`${WAYS.change} ${CLI_WAYS.change.join(WAYS.then)}.${WAYS.first} ${String(SESSION.session)}${WAYS.whichever}`);

/** The first descriptor that the draft of a state holds. */
async function shownOf(state: State): Promise<Shown> {
  const listed = (await readPart(state)).descriptors[1];
  if (listed === undefined) {
    throw new Error("no descriptor");
  }
  return readShown(state, listed);
}

const FIELDS = [
  { pointer: "/label", held: { value: "Trees", entry: curated() } },
  { pointer: "/definition", held: { value: "Fruit trees", entry: curated() } },
  { pointer: "/fields/grain", tombstone: { version: 4, inferred: { value: "A row for each tree" } } },
  { pointer: "/fields/primary_key", held: { value: ["id"] } },
];

describe("an edit on the fields of a descriptor", () => {
  it("is offered at each field with a value, a removal at those alone that nothing reads, where this page holds the session at the draft that was read; else what to do is said once", async () => {
    const page = server();
    const given = answers(page);
    given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, fields: FIELDS })));
    const cases = async (shown: Shown, wanted: readonly string[], words: string, way: boolean): Promise<void> => {
      const made = await render(<Descriptor onKey={() => undefined} onOpen={() => undefined} onType={() => undefined} shown={shown} onEdit={() => undefined} />);
      expect([names(made.container).filter((name) => /^(?:Confirm|Remove)/u.test(name)), offer(made.container), said(made.container).includes(WAY)]).toEqual([wanted.map(bare), [words], way]);
      made.unmount();
    };
    const before = await shownOf(await readState());
    await cases(before, [], OFFERS["not-held"], false);
    await takeOver();
    await cases(before, [], OFFERS.behind, false);
    const now = await shownOf(await readState());
    await cases(now, ["Confirm /label…", "Confirm /label with evidence…", "Confirm /definition…", "Confirm /definition with evidence…", "Remove /definition…", "Confirm /fields/primary_key…", "Confirm /fields/primary_key with evidence…"], OFFERS.offered, true);
    // What is confirmed whole (D486), its label and its definition by themselves too.
    for (const kind of ["relationship", "coverage", "endpoint"]) {
      given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, kind, fields: FIELDS })));
      await cases(await shownOf(await readState()), ["Confirm all…", "Confirm /label…", "Confirm /label with evidence…", "Confirm /definition…", "Confirm /definition with evidence…", "Remove /definition…"], OFFERS.statement, true);
    }
    // The session at another draft than the page's hold, as after a change in another window.
    given.state = () => reply(200, stateJson({ session: { ...SESSION, draft: digest("7") } }));
    given.descriptors = () => reply(200, JSON.stringify({ ...descriptorsOf(), draft: digest("7") }));
    for (const kind of ["table", "relationship", "coverage", "endpoint"]) {
      given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, kind, draft: digest("7"), fields: FIELDS })));
      await cases(await shownOf(await readState()), [], OFFERS["not-held"], false);
    }
    // And once nothing is known of a write since: the page holds nothing, and what it shows is of before that write.
    const last = await shownOf(await readState());
    given.takeOver = () => reply(500, "{}");
    await takeOver();
    await cases(last, [], OFFERS.behind, false);
    page.end();
  });

  it("each button hands on its own edit and the field it stands at, and sends nothing", async () => {
    const page = server();
    const given = answers(page);
    given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, fields: FIELDS })));
    await takeOver();
    const shown = await shownOf(await readState());
    const asked: unknown[] = [];
    const made = await render(<Descriptor onKey={() => undefined} onOpen={() => undefined} onType={() => undefined} shown={shown} onEdit={(...[op, field]) => void asked.push([op, field === null ? null : shown.fields.indexOf(field)])} />);
    const sent = page.sent.length;
    for (const words of ["Remove /definition…", "Confirm /definition…", "Confirm /label…", "Confirm /fields/primary_key…"]) {
      await pressed(made, words);
    }
    expect(asked).toEqual([["remove", 1], ["confirm", 1], ["confirm", 0], ["confirm", 3]]);
    expect(page.sent.length).toBe(sent);
    made.unmount();
    page.end();
  });

  it("the page's lists and its words are those that the server's tests hold", () => {
    const read = (name: string): Readonly<Record<string, unknown>> => JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures", name), "utf8")) as Readonly<Record<string, unknown>>;
    const { searched, ...removable } = read("removable-fields.json");
    expect(removable).toEqual(REMOVABLE);
    expect(Object.keys(searched as object)).toEqual(Object.keys(REMOVABLE));
    const { offered, statement, ...words } = read("edit-words.json");
    expect([OFFERS.offered, OFFERS.statement]).toEqual([offered, statement]);
    expect(Object.fromEntries(Object.keys(words).map((word) => [word, SAID[word as keyof typeof SAID]]))).toEqual(words);
  });
});

function descriptorsOf(): object {
  return { dataset: "orchard", session: SESSION.session, draft: SESSION.draft, total: 2, descriptors: [{ descriptor: "dataset", kind: "dataset", label: "Orchard" }, { descriptor: "trees", kind: "table", label: "Trees" }] };
}

/** Press the one button with these words, whatever isolates stand in them. */
async function pressed(shown: Rendered, words: string): Promise<void> {
  const found = [...shown.container.querySelectorAll("button")].filter((button) => bare(button.textContent) === bare(words));
  expect(found, words).toHaveLength(1);
  await press(shown.container, found[0]?.textContent ?? words);
}

async function go(shown: Rendered, last: string): Promise<void> {
  for (const words of ["Open orchard", "What the draft holds", "Open trees", last]) {
    await pressed(shown, words);
  }
}

/** The screens brought to the place of an edit, by a person's presses. */
async function atEdit(page: Server, over: Partial<Answers> = {}, last = "Confirm /definition…"): Promise<{ readonly shown: Rendered; readonly given: Answers }> {
  const given = answers(page, { descriptor: (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, fields: FIELDS }))), edits: () => reply(200, JSON.stringify(CONFIRMING)), change: () => reply(200, editedJson()), ...over });
  await takeOver();
  const shown = await render(<Curation />);
  await settle();
  await go(shown, last);
  return { shown, given };
}

/** What is said of a preview that was refused for good, word for word. */
const NOT_OFFERED = "So this page does not offer the change. Nothing was changed. Read the dataset again before you go on.";

const DEFINITION = curated({ by: "operator:Bo" });
const CONFIRMING = editPreviewOf({
  edits: [editJson("confirm", "trees", "/definition")],
  changes: [change({ descriptor: "trees", pointer: "/definition", happened: "curation", before: { value: "Fruit trees", entry: DEFINITION }, after: { value: "Fruit trees", entry: curated({ evidence: undefined }) } })],
  disclosure: disclosureOf({ min_cell_count: { before: 5, after: 5 }, withheld: { on: ["fruits"], off: [] }, counting: ["trees.height"] }),
});
const SETTING = editPreviewOf({
  edits: [{ op: "set", descriptor: "trees", pointer: "/definition", value: "Quinces" }],
  changes: [change({ descriptor: "trees", pointer: "/definition", happened: "curation", before: { value: "Fruit trees", entry: DEFINITION }, after: { value: "Quinces", entry: curated({ evidence: undefined }) } })],
});
const REMOVING = editPreviewOf({
  edits: [editJson("remove", "trees", "/definition")],
  changes: [change({ descriptor: "trees", pointer: "/definition", happened: "removed", before: { value: "Fruit trees", entry: DEFINITION }, after: undefined })],
});

/** That these parts stand in a text, in this order. */
function inOrder(text: string, parts: readonly string[]): void {
  let from = 0;
  for (const part of parts) {
    const at = text.indexOf(bare(part), from);
    expect(at, `${part} after ${String(from)}`).toBeGreaterThanOrEqual(0);
    from = at + bare(part).length;
  }
}

const HEAD = ["Dataset: orchard", "Session: 3", `Its draft: ${digest("b")}`, "Before is the draft as it is now, and after is the draft with this change. The change publishes nothing."];
const TAIL = [
  `This change, as the request names it: ${digest("e")}`,
  "This is written into the session's draft, and nowhere else: the published release does not change.",
];

describe("the place of an edit", () => {
  it("R87c: a confirmation shows, from the server's answer for the draft this page holds, the session, what is hidden before and after with what may show more first, the field, what changes with both its sides, the tables, what the request names, and what it does and does not do, before its button; and is sent by that press alone, once", async () => {
    expect.hasAssertions();
    const page = server();
    const { shown, given } = await atEdit(page);
    expect(posts(page)).toEqual(["take-over", "preview"]);
    // Written by hand from D481, never from the tables the page reads.
    inOrder(said(shown.container), [
      "Confirm /definition of trees in the draft of the dataset orchard",
      "Confirm /definition of trees in the draft of the dataset orchard?",
      ...HEAD,
      "These may be counted otherwise after",
      "Descriptor: trees.height",
      "These tables are set to be withheld (withhold_under_k) after, and not before.",
      "Table: fruits",
      "min_cell_count before: 5",
      "min_cell_count after: 5",
      "Once this change is made, whoever asks for the draft is served by what holds after, but under no smaller min_cell_count than the latest published release's.",
      "Descriptor: trees",
      "/definition",
      "its value stays, and is recorded as stated by whoever confirms it",
      'In the draft now: "Fruit trees"',
      "In the draft now, set by: operator:Bo",
      "In the draft now, its evidence: The source says so.",
      'Afterwards: "Fruit trees"',
      "Afterwards, set by: operator:Ada",
      "Afterwards, its evidence: none given",
      "The cells of no table are read again.",
      ...TAIL,
      "Somebody stated this value already. Their name is replaced by the one below.",
      "The evidence it has now is not kept",
      "Readers see the draft only if they ask for it",
      "It is recorded as made by: Ada",
      "Confirm this field in the draft",
    ]);
    let release: (response: Response) => void = () => undefined;
    given.change = () => new Promise<Response>((resolve) => (release = resolve));
    const [send] = [...shown.container.querySelectorAll("button")].filter((button) => button.textContent === ACTIONS.confirm.send);
    // Two presses of the one button are one.
    for (let presses = 0; presses < 2; presses += 1) {
      act(() => {
        send?.click();
      });
    }
    await settle();
    expect(posts(page)).toEqual(["take-over", "preview", "change"]);
    expect(names(shown.container)).not.toContain(bare(ACTIONS.confirm.send));
    release(reply(200, editedJson()));
    await settle();
    expect(shown.container.querySelector(".fate [role='status']")?.textContent).toBe(TOLD.confirm.done);
    // The same reading offers no second one, and says that it is of before the first.
    expect(said(shown.container)).toContain(bare(NO_EDIT.behind));
    expect(names(shown.container)).not.toContain(bare(ACTIONS.confirm.send));
    expect(posts(page)).toEqual(["take-over", "preview", "change"]);
    expect(holds(shown.container, HANDLE)).toBe(0);
    page.end();
  });

  it("R87d: all of a coverage is confirmed by one press: the place shows every column it names, each field before and after, whose statement is replaced, and where its tables are said, before the button; and is told at the top", async () => {
    expect.hasAssertions();
    const page = server();
    const given = answers(page);
    const ID = "cov:harvests.tree_id";
    const proposed = curated({ status: "proposed", by: "importer:aibi", evidence: undefined, inferred: { value: 1 } });
    const stated = curated({ by: "operator:Bo", evidence: "Bo saw it.", inferred: { value: 1 } });
    const scope = { relationship: "rel:trees.site_id", filter: { "harvests.grade": ["A"] } };
    const sides = (entry: object, value: unknown): object => ({ before: { value, entry }, after: { value, entry: curated({ evidence: undefined, inferred: { value: 1 } }) } });
    const body = {
      changes: [
        change({ descriptor: ID, kind: "coverage", pointer: "/fields/relationship", happened: "curation", ...sides(stated, scope.relationship) }),
        change({ descriptor: ID, kind: "coverage", pointer: "/fields/record_filter", happened: "curation", ...sides(proposed, scope.filter) }),
      ],
    };
    const fields = [{ pointer: "/label", held: { value: "Harvests", entry: proposed } }, { pointer: "/fields/relationship", held: { value: scope.relationship, entry: stated } }, { pointer: "/fields/record_filter", held: { value: scope.filter, entry: proposed } }];
    given.descriptors = () => reply(200, JSON.stringify({ dataset: "orchard", session: SESSION.session, draft: SESSION.draft, total: 1, descriptors: [{ descriptor: ID, kind: "coverage", label: "Harvests" }] }));
    given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, kind: "coverage", fields })));
    given.edits = () => reply(200, JSON.stringify(editPreviewOf({ edits: [{ op: "confirm", descriptor: ID }], ...body })));
    given.change = () => reply(200, editedJson());
    await takeOver();
    const shown = await render(<Curation />);
    await settle();
    for (const words of ["Open orchard", "What the draft holds", `Open ${ID}`, "Confirm all…"]) {
      await pressed(shown, words);
    }
    // Written by hand from D486, never from the tables the page reads.
    inOrder(said(shown.container), [
      `Confirm all of ${ID} in the draft of the dataset orchard`,
      `Confirm all of ${ID} in the draft of the dataset orchard?`,
      "What is edited",
      `Descriptor: ${ID}`,
      "the whole descriptor",
      "each value it has stays, and is recorded as stated by whoever confirms it",
      'In the draft now: "rel:trees.site_id"',
      "In the draft now, set by: operator:Bo",
      "Afterwards, set by: operator:Ada",
      "harvests.grade",
      "Somebody stated these fields already. Their name is replaced by the one below:",
      "/fields/relationship",
      "The evidence that these fields have now is not kept:",
      "/fields/relationship",
      "Analyses may no longer say that they rest on something unconfirmed, since this descriptor then counts as settled by these fields more:",
      "/label",
      "/fields/record_filter",
      "Which tables and columns it joins is said by its relationship, which is named above, and not here. Read that one first: it is in the list of what the draft holds.",
      "A re-import does not replace or end what is confirmed here, whatever its source gives, without asking first, and nothing is published until that is answered.",
      "It is recorded as made by: Ada",
      "Confirm the whole descriptor in the draft",
    ]);
    // It says nothing of a removal and has no way of one, before it is sent and after (D487).
    const ofRemoval = (): readonly boolean[] => [REMOVAL.sent, REMOVAL.changes, WAYS.put].map((words) => said(shown.container).includes(bare(words)));
    expect(ofRemoval()).toEqual([false, false, false]);
    await pressed(shown, CONFIRM_WHOLE);
    expect(ofRemoval()).toEqual([false, false, false]);
    expect(said(shown.container)).toContain(bare(NO_EDIT.behind));
    const fate = shown.container.querySelector(".fate");
    expect([fate?.querySelector("[role='status']")?.textContent, bare(fate?.querySelector("h2")?.textContent ?? "")]).toEqual([TOLD.confirm.done, bare(`Confirmation of all of ${ID} of the dataset orchard`)]);
    expect([...shown.container.querySelectorAll("button")].map((button) => button.textContent)).not.toContain(CONFIRM_WHOLE);
    expect(holds(shown.container, HANDLE)).toBe(0);
    page.end();
  });

  it("R87c: a removal says that it is one, what it takes out first, and what is lost with it", async () => {
    expect.hasAssertions();
    const page = server();
    const { shown } = await atEdit(page, { edits: () => reply(200, JSON.stringify(REMOVING)) }, "Remove /definition…");
    const text = said(shown.container);
    inOrder(text, [
      "Remove /definition of trees in the draft of the dataset orchard?",
      ...HEAD,
      "Neither setting changes, and nothing is named beside them that could show what is hidden before.",
      "removes this field",
      "This takes something out of the draft. What it takes out is listed first.",
      "What happened: removed",
      'In the draft now: "Fruit trees"',
      "In the draft now, set by: operator:Bo",
      "Afterwards: nothing there",
      ...TAIL,
      "Once the draft is published, the catalogue's search no longer finds the dataset by this text, unless the text stands elsewhere in it too.",
      "Remove this field from the draft",
    ]);
    for (const one of [SAID["name-replaced"], SAID["evidence-dropped"], SAID["import-replaces"], SAID["confirms-field"], ACTIONS.confirm.send]) {
      expect(text, one).not.toContain(bare(one));
    }
    await press(shown.container, ACTIONS.remove.send);
    expect(posts(page)).toEqual(["take-over", "preview", "change"]);
    expect(shown.container.querySelector(".fate [role='status']")?.textContent).toBe(TOLD.remove.done);
    page.end();
  });

  it("where all of it cannot be shown there is no button, the page says why, and names the way at the command line, there alone", async () => {
    const page = server();
    const { shown } = await atEdit(page, { edits: () => reply(200, JSON.stringify({ ...CONFIRMING, changes: [{ descriptor: "trees", pointer: "/definition", happened: "changed", too_large: 7_000_000 }] })) });
    expect(said(shown.container)).toContain(bare(NO_EDIT["not-whole"]) + WAY);
    expect(names(shown.container)).not.toContain(bare(ACTIONS.confirm.send));
    page.end();
  });

  it("a preview refused for want of a place is said to be that, with the server's words, and is asked again by a press alone; another refusal says that the change is not offered", async () => {
    const page = server();
    const { shown, given } = await atEdit(page, { edits: () => reply(503, refusal("LIMIT_EXCEEDED"), { "Retry-After": "2" }) });
    const previews = (): number => posts(page).filter((one) => one === "preview").length;
    const said_ = (): readonly boolean[] => [said(shown.container).includes(bare(REFUSED.busy)), said(shown.container).includes(bare(REFUSED.no))];
    expect([said_(), previews(), shown.container.textContent.includes("LIMIT_EXCEEDED")]).toEqual([[true, false], 1, true]);
    expect(REFUSED.no).toBe(NOT_OFFERED);
    // The page waits for no time to pass, and asks nothing by itself.
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "setInterval", "Date"] });
    try {
      await act(async () => {
        await vi.advanceTimersByTimeAsync(60_000);
      });
    } finally {
      vi.useRealTimers();
    }
    expect(previews()).toBe(1);
    given.edits = () => reply(200, JSON.stringify(CONFIRMING));
    await press(shown.container, "Read again");
    expect([previews(), names(shown.container).includes(bare(ACTIONS.confirm.send))]).toEqual([2, true]);
    for (const [status, code] of [
      [429, "LIMIT_EXCEEDED"],
      [500, "INTERNAL_ERROR"],
      [409, "CONFLICT"],
      [422, "UNKNOWN_DESCRIPTOR"],
      [422, "INVALID_VALUE"],
    ] as const) {
      given.edits = () => reply(status, refusal(code));
      if (names(shown.container).includes(bare("Read again"))) {
        await press(shown.container, "Read again");
      } else {
        // The last refusal was for good (D480): the way on is the dataset.
        await press(shown.container, "All datasets");
        await go(shown, "Confirm /definition…");
      }
      expect([said_(), shown.container.textContent.includes(code), names(shown.container).includes(bare(ACTIONS.confirm.send))], code).toEqual([[false, true], true, false]);
    }
    // A preview is a read: whatever it was refused for, the page holds the session as before, and nothing was sent.
    const { session } = await readState();
    expect(session !== null && fates.held(session)).toBe(true);
    expect(posts(page)).not.toContain("change");
    page.end();
  });

  it("Cancel sends nothing and goes to the descriptor, read again", async () => {
    const page = server();
    const { shown } = await atEdit(page);
    const reads = (): number => page.sent.filter(({ url }) => url.includes("/descriptors/trees?")).length;
    const before = reads();
    await press(shown.container, "Cancel");
    expect(bare(shown.container.querySelector(".curation h2")?.textContent ?? "")).toContain("trees");
    expect([posts(page), reads() - before]).toEqual([["take-over", "preview"], 1]);
    expect(names(shown.container)).toContain(bare("Confirm /definition…"));
    expect(document.activeElement).toBe(shown.container.querySelector(".curation h2"));
    page.end();
  });

  it("a session lost while the preview was read, or a write that ended meanwhile, offers no edit; nor does a locked page", async () => {
    const page = server();
    const given = answers(page);
    await takeOver();
    const asked = async (): Promise<Parameters<typeof Edit>[0]["preview"]> => readTheEdit("confirm", await shownOf(await readState()));
    const preview = await asked();
    const none = async (of: typeof preview, why: string): Promise<void> => {
      const made = await render(<Edit preview={of} onCancel={() => undefined} />);
      expect([said(made.container), names(made.container)]).toEqual([bare(why), []]);
      made.unmount();
    };
    const first = await render(<Edit preview={preview} onCancel={() => undefined} />);
    expect(names(first.container)).toContain(bare(ACTIONS.confirm.send));
    first.unmount();
    // Taken over again at the same draft: the same hold, but the preview is of before it.
    await takeOver();
    await none(preview, NO_EDIT.behind);
    const other = await asked();
    given.takeOver = () => reply(500, "{}");
    await takeOver();
    await none(other, NO_EDIT["not-held"]);
    // No answer that this page read: of one field or of all of a descriptor, so the words fit either.
    await none({ ...other }, NO_EDIT.node);
    expect(NO_EDIT.node).toContain("Go back to the descriptor, and ask for it again there.");
    page.end();
  });

  it("what became of an edit is told at the top, whatever the answer; the page keeps its hold but where nothing is known or the session is another's", async () => {
    const page = server();
    const given = answers(page);
    const typed = async (shown: Shown): Promise<Parameters<typeof Edit>[0]["preview"]> => {
      const outcome = await readText("/definition", shown, "Quinces", null);
      if (outcome.kind !== "ok") {
        throw new Error(outcome.kind);
      }
      return outcome.value;
    };
    // By every edit that this page asks about, so that a new one is a row here or does not compile.
    const edits: Readonly<Record<AskedEdit["op"], { readonly title: string; readonly of?: string; readonly answer: unknown; readonly ask: (shown: Shown) => ReturnType<typeof typed> }>> = {
      confirm: { title: "Confirmation", answer: CONFIRMING, ask: (shown) => readTheEdit("confirm", shown, shown.fields[1]) },
      remove: { title: "Removal", answer: REMOVING, ask: (shown) => readTheEdit("remove", shown, shown.fields[1]) },
      remove_descriptor: { title: "Removal", of: "all", answer: editPreviewOf({ edits: [{ op: "remove_descriptor", descriptor: "trees" }] }), ask: readTheRemoval },
      set: { title: "Change", answer: SETTING, ask: typed },
    };
    for (const op of Object.keys(edits) as AskedEdit["op"][]) {
      const { title, of = "/definition", answer: preview, ask } = edits[op];
      const cases: readonly (readonly [string, () => Response | Promise<Response>, string, boolean])[] = [
        ["done", () => reply(200, editedJson()), TOLD[op].done, true],
        ["with a proposal", () => reply(200, editedJson({ accepted: [42] })), TOLD[op].unknown, false],
        ["other edits", () => reply(200, editedJson({ edits_content: digest("9") })), TOLD[op].unknown, false],
        ["another dataset's", () => reply(200, editedJson({ dataset: "meadow" })), TOLD[op].unknown, false],
        ["a refusal of the data", () => reply(422, refusal("INVALID_VALUE")), TOLD[op].refused, true],
        ["busy", () => reply(409, refusal("DATASET_BUSY")), TOLD[op].refused, true],
        ["another draft", () => reply(409, refusal("CONFLICT")), TOLD[op].gone, false],
        ["no session", () => reply(409, refusal("NO_SESSION")), TOLD[op].gone, false],
        ["lost", () => Promise.reject(new TypeError("lost")), TOLD[op].unknown, false],
        ["a failure", () => reply(500, "{}"), TOLD[op].unknown, false],
      ];
      for (const [name, answer, words, kept] of cases) {
        given.state = () => reply(200, stateJson());
        given.descriptor = (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, fields: FIELDS })));
        given.edits = () => reply(200, JSON.stringify(preview));
        await takeOver();
        given.change = answer;
        const asked: unknown[] = [];
        const top = await render(<Fates onAgain={(what) => asked.push(what)} />);
        const shown = await shownOf(await readState());
        const place = await render(<Edit preview={await ask(shown)} onCancel={() => undefined} />);
        await press(place.container, ACTIONS[op].send);
        const fate = [...top.container.querySelectorAll(".fate")].at(-1);
        expect(fate?.querySelector("[role='status']")?.textContent, name).toBe(words);
        expect(bare(fate?.querySelector("h2")?.textContent ?? ""), name).toBe(bare(`${title} of ${of} of trees of the dataset orchard`));
        const [button] = [...(fate?.querySelectorAll("button") ?? [])];
        expect(button?.textContent, name).toBe(AGAIN.dataset);
        act(() => {
          button?.click();
        });
        expect(asked, name).toEqual(["dataset"]);
        if (name === "done") {
          given.state = () => reply(200, stateJson({ session: { ...SESSION, draft: digest("f") } }));
        }
        const { session } = await readState();
        expect(session !== null && fates.held(session), name).toBe(kept);
        top.unmount();
        place.unmount();
        operator.forget();
      }
    }
    page.end();
  });
});
