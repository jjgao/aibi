/**
 * What an open draft holds, listed (D480; row R103a): each descriptor of the part the server gave, with its kind, its id, its
 * label and the button that reads it, a table's columns with that table; that it is a draft; how many it holds and what stands
 * before and after the part. The oracle of what stands where is each test's own list, read off the page in its order. The
 * parts are synthetic, but for the server's own (`operator-answers.json`), which `curation-flow.test.tsx` walks.
 *
 * Mutants: a column with another table than the one before it, or with none said; a kind the page does not know left out, or
 * taken for a column; columns shown before they are asked for, or not at all where they have no table; a part said to be all
 * of the list where others stand before or after it; the button of the next part offered at the end; a button that reads
 * another descriptor than it names; a draft called a release; an answer behind a write not said to be; a table that a part
 * ends with not said to go on, or only where this part has a column of it, or where it is known to be whole; a table
 * begun two parts before said to stand in the last one, or another table named; all of the list said against the count; the
 * way back to a folded table, or to its first step alone; the way back to a list of the first tables alone; a table before a
 * kind the page does not know not said to go on; a button that has another's name for one table's id.
 *
 * **The list cut anywhere** is an enumerated domain: one list with tables of none, one and three columns, whole and
 * ended after its last table and after its last column, cut at every position and every two and three positions; the oracle is the uncut list, and reads nothing of how a part is grouped.
 */
import { describe, expect, it } from "vitest";

import { boxText, readText } from "../../src/api/box";
import type { HeldDescriptor } from "../../src/api/reads";
import { Descriptors, openOf, WORDS } from "../../src/operator/Descriptors";
import { BEHIND } from "../../src/operator/Fate";
import { HOSTILE, leafSweep, leavesOf } from "./injection";
import { bare, boxed, opened, press, reply, said, server } from "./operator-support";
import { render, type Rendered } from "./render";
import { answers, digest, held, type Part, partOf, readPart, readState, takeOver } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

const nothing = (): void => undefined;
const shows = (part: Part, first = true, onOpen: (listed: HeldDescriptor) => void = nothing, onNext: () => void = nothing): Promise<Rendered> => render(<Descriptors part={part} first={first} carried={null} stood={null} onOpen={onOpen} onNext={onNext} />);
const partWith = (over: Readonly<Record<string, unknown>>): Part => boxed("session_descriptors", JSON.stringify(partOf(over)));

/** The ids that stand on the page, each table's columns in a list after it. */
const ids = (page: Rendered): (string | string[])[] =>
  [...page.container.querySelectorAll(".held")].flatMap((entry) => {
    const own = [...entry.querySelectorAll(":scope > p .held-id")].map((one) => bare(one.textContent));
    const columns = [...entry.querySelectorAll(".columns .held-id")].map((one) => bare(one.textContent));
    return columns.length === 0 ? own : [...own, columns];
  });
const button = (page: Rendered, words: string): string => [...page.container.querySelectorAll("button")].find((one) => bare(one.textContent) === bare(words))?.textContent ?? `no ${words}`;

describe("what the draft holds", () => {
  it("R103a: every descriptor of the part is listed with its kind, its id and its label, a table's columns with that table, as a draft's, with how many it holds; each is read by its own button", async () => {
    expect.hasAssertions();
    const page = server();
    const given = answers(page);
    const listed = [
      held("dataset", "dataset", "The orchard"),
      held("plots", "table"),
      held("plots.id", "column"),
      held("trees", "table"),
      held("trees.height", "column", "Height, in m"),
      held("trees.id", "column"),
      held("empty", "table"),
      held("rel:trees.plot", "relationship"),
      held("cov:trees.plot", "coverage"),
      held("ep:felled", "endpoint"),
    ];
    given.descriptors = () => reply(200, JSON.stringify(partOf({ descriptors: listed, total: 10 })));
    const opened: HeldDescriptor[] = [];
    const part = await readPart(await readState());
    const shown = await shows(part, true, (one) => opened.push(one));
    const words = said(shown.container);
    for (const one of ["Dataset orchard, session 3", `Draft ${digest("b")}`, WORDS.draft, `Descriptors in the draft: 10. ${WORDS.all}`, "dataset dataset: The orchard", "relationship rel:trees.plot: The rel:trees.plot", "coverage cov:trees.plot", "endpoint ep:felled"]) {
      expect(words, one).toContain(bare(one));
    }
    expect(ids(shown)).toEqual(["dataset", "plots", "trees", "empty", "rel:trees.plot", "cov:trees.plot", "ep:felled"]);
    // Columns are behind a button of their table's, which a table without one has not.
    expect([...shown.container.querySelectorAll("button[aria-expanded]")].map((one) => bare(one.textContent))).toEqual([bare(`${WORDS.show} plots`), bare(`${WORDS.show} trees`)]);
    await press(shown.container, button(shown, `${WORDS.show} trees`));
    expect(ids(shown)).toEqual(["dataset", "plots", "trees", ["trees.height", "trees.id"], "empty", "rel:trees.plot", "cov:trees.plot", "ep:felled"]);
    expect(said(shown.container)).toContain(bare("column trees.height: Height, in m"));
    expect(shown.container.querySelector('[aria-expanded="true"]')?.textContent).toBe(button(shown, `${WORDS.hide} trees`));
    await press(shown.container, button(shown, `${WORDS.show} plots`));
    expect(ids(shown).slice(0, 5)).toEqual(["dataset", "plots", ["plots.id"], "trees", ["trees.height", "trees.id"]]);
    await press(shown.container, button(shown, `${WORDS.hide} trees`));
    expect(ids(shown).slice(0, 5)).toEqual(["dataset", "plots", ["plots.id"], "trees", "empty"]);
    await press(shown.container, button(shown, `${WORDS.show} trees`));
    // Each button hands on the node of the descriptor it names, and no other.
    for (const [index, one] of listed.entries()) {
      await press(shown.container, button(shown, `Open ${String(one["descriptor"])}`));
      expect(opened[index]).toBe(part.descriptors[index]);
    }
    expect(opened).toHaveLength(listed.length);
    shown.unmount();
    page.end();
  });

  it.each([
    [true, false, WORDS.all],
    [true, true, WORDS.begins],
    [false, true, WORDS.middle],
    [false, false, WORDS.ends],
  ])("says what stands before and after the part (first: %s, more: %s), and offers the next where there is one", async (first, more, words) => {
    let next = 0;
    const shown = await shows(partWith(more ? { next: "trees.id", total: 9 } : {}), first, nothing, () => {
      next += 1;
    });
    const every = [WORDS.all, WORDS.begins, WORDS.middle, WORDS.ends];
    expect(every.filter((one) => said(shown.container).includes(bare(one)))).toEqual([words]);
    // The part of the support ends inside `trees`, which the button names.
    const found = [...shown.container.querySelectorAll("button")].map((one) => one.textContent).filter((one) => one.startsWith(WORDS.next));
    expect(found.map(bare)).toEqual(more ? [bare(`${WORDS.next}, ${WORDS.onward} trees`)] : []);
    if (more) {
      await press(shown.container, found[0] ?? "");
    }
    expect(next).toBe(more ? 1 : 0);
    shown.unmount();
  });

  it("asked for before a write to the dataset ended, it says so", async () => {
    const page = server();
    answers(page);
    const state = await readState();
    const part = await readPart(state);
    const shown = await shows(part);
    expect(shown.container.querySelector(".behind")).toBeNull();
    await takeOver();
    expect([shown.container.querySelector(".behind")?.textContent]).toEqual([BEHIND.descriptors]);
    const after = await render(<Descriptors part={await readPart(await readState())} first carried={null} stood={null} onOpen={nothing} onNext={nothing} />);
    expect(after.container.querySelector(".behind")).toBeNull();
    after.unmount();
    shown.unmount();
    page.end();
  });

  it("a kind that this page does not know is shown as data, and takes no table's place among its columns", async () => {
    const part = partWith({ descriptors: [held("trees", "table"), held("odd", "endpoint"), held("trees.id", "column")] });
    const shown = await shows({ ...part, descriptors: part.descriptors.map((one, index) => (index === 1 ? { ...one, kind: boxText("sort") } : one)) });
    expect(said(shown.container)).toContain(bare("kind not known to this page: sort odd: The odd"));
    expect(ids(shown)).toEqual(["trees", "odd"]);
    await press(shown.container, button(shown, `${WORDS.show} trees`));
    expect(ids(shown)).toEqual(["trees", ["trees.id"], "odd"]);
    shown.unmount();
    // Last in a part, it does not say that the table before it is whole: only a kind that is known to be none of a table's does.
    for (const [kind, goesOn] of [[boxText("sort"), true], [boxText("endpoint"), false]] as const) {
      const ends = partWith({ descriptors: [held("trees", "table"), held("odd", "endpoint")], total: 9, next: "odd" });
      const last = await shows({ ...ends, descriptors: ends.descriptors.map((one, index) => (index === 1 ? { ...one, kind } : one)) });
      expect(said(last.container).includes(bare(WORDS.goesOn))).toBe(goesOn);
      expect([...last.container.querySelectorAll("button")].map((one) => bare(one.textContent)).at(-1)).toBe(bare(goesOn ? `${WORDS.next}, ${WORDS.onward} trees` : WORDS.next));
      last.unmount();
    }
  });

  it("all of the list is said only where the server counts as many as it sent", async () => {
    for (const [total, words] of [[4, WORDS.all], [3, WORDS.differs], [9, WORDS.differs], [0, WORDS.differs]] as const) {
      const shown = await shows(partWith({ total }));
      expect([WORDS.all, WORDS.differs].filter((one) => said(shown.container).includes(bare(one))), String(total)).toEqual([words]);
      shown.unmount();
    }
  });

  it.each([
    ["relationships, coverages and endpoints after its tables", 0, 11 + 55 + 165],
    ["a table last, with no column", 3, 8 + 28 + 56],
    ["a table's column last", 4, 7 + 21 + 35],
  ])("R103a: a list with %s, cut anywhere, into two, three or four parts: no part shows a table as whole that is not, each names the table it goes on with, and the parts together give the whole list once", async (_, without, ways) => {
    const of = (table: string, columns: readonly string[]): object[] => [held(table, "table"), ...columns.map((one) => held(`${table}.${one}`, "column"))];
    const whole = [held("dataset", "dataset"), ...of("bare", []), ...of("one", ["a"]), ...of("wide", ["a", "b", "c"]), ...of("last", []), held("rel:a", "relationship"), held("cov:a", "coverage"), held("ep:a", "endpoint")].slice(0, 12 - without) as { descriptor: string; kind: string }[];
    const names = whole.map((one) => one.descriptor);
    /** The table at a place of the list, or the one its column is of; `null` for another descriptor. */
    const tableAt = (at: number): string | null => {
      const one = whole[at];
      return one?.kind === "table" ? one.descriptor : one?.kind === "column" ? (one.descriptor.split(".")[0] ?? null) : null;
    };
    const part = (from: number, to: number): Part => partWith({ descriptors: whole.slice(from, to), total: whole.length, ...(to < whole.length ? { next: names[to - 1] } : {}) });
    const cuts = [...names.keys()].slice(1);
    const cut: number[][] = cuts.flatMap((a) => [[a], ...cuts.filter((b) => b > a).flatMap((b) => [[a, b], ...cuts.filter((c) => c > b).map((c) => [a, b, c])])]);
    expect(cut).toHaveLength(ways);
    // What the parts before one hand on of the table it begins inside, whatever the cuts before it.
    const stands = new Map<string, readonly [Part, Part["dataset"] | null]>();
    for (const ends of cut) {
      let carried: Part["dataset"] | null = null;
      for (const [index, to] of [...ends, whole.length].entries()) {
        const from = ends[index - 1] ?? 0;
        const made = part(from, to);
        expect(carried === null ? null : readText(carried), `${String(ends)}: ${String(from)}`).toBe(from === 0 ? null : tableAt(from - 1));
        stands.set(`${String(from)} ${String(to)}`, [made, carried]);
        carried = openOf(made, carried);
      }
    }
    // Every part that any of the cuts gives, shown once.
    const seen = new Map<string, readonly string[]>();
    for (const [key, [made, carried]] of stands) {
      const [from = 0, to = 0] = key.split(" ").map(Number);
      const shown = await render(<Descriptors part={made} first={from === 0} carried={carried} stood={null} onOpen={nothing} onNext={nothing} />);
      const open = to < whole.length ? tableAt(to - 1) : null;
      const goesOn = bare(WORDS.goesOn);
      for (const folded of [true, false]) {
        const entries = [...shown.container.querySelectorAll(".held")];
        for (const entry of entries) {
          const head = entry.querySelector(":scope > p .held-id");
          const table = head === null ? tableAt(from) : bare(head.textContent);
          const text = bare(entry.textContent);
          const later = names.slice(to).some((one) => one.startsWith(`${String(table)}.`));
          // What is not here is said, and nothing of a table that is known to be whole.
          expect(text.includes(goesOn) || !later, `${key}: ${String(table)}`).toBe(true);
          expect(text.includes(goesOn), `${key}: ${String(table)}, ${folded ? "folded" : "shown"}`).toBe(table === open);
          if (head === null) {
            expect(text, key).toContain(bare(`${WORDS.carriedOf} ${String(table)}, ${WORDS.carriedFrom}`));
          }
        }
        if (folded) {
          for (const words of [...shown.container.querySelectorAll('button[aria-expanded="false"]')].map((one) => one.textContent)) {
            await press(shown.container, words);
          }
        }
      }
      const next = [...shown.container.querySelectorAll("button")].map((one) => bare(one.textContent)).filter((one) => one.startsWith(bare(WORDS.next)));
      expect(next, key).toEqual(to === whole.length ? [] : [bare(open === null ? WORDS.next : `${WORDS.next}, ${WORDS.onward} ${open}`)]);
      expect(said(shown.container).includes(bare(WORDS.all)), key).toBe(false);
      seen.set(key, ids(shown).flat());
      shown.unmount();
    }
    for (const ends of cut) {
      expect([...ends, whole.length].flatMap((to, index) => seen.get(`${String(ends[index - 1] ?? 0)} ${String(to)}`) ?? []), String(ends)).toEqual(names);
    }
  });

  it("through the screens: a table over three parts is named in each, and the way back from a column leads to it, its table and its steps shown as they were left", async () => {
    const page = server();
    const given = answers(page);
    const columns = Array.from({ length: 330 }, (_, index) => held(`wide.c${String(index)}`, "column"));
    const list = [held("dataset", "dataset"), held("other", "table"), held("other.a", "column"), held("wide", "table"), ...columns, held("ep:e", "endpoint")];
    const ends = [234, 236, list.length];
    given.descriptors = (after) => {
      const from = after === null ? 0 : list.findIndex((one) => one["descriptor"] === after) + 1;
      const to = ends.find((end) => end > from) ?? list.length;
      return reply(200, JSON.stringify(partOf({ descriptors: list.slice(from, to), total: list.length, ...(to < list.length ? { next: list[to - 1]?.["descriptor"] } : {}) })));
    };
    const shown = await opened();
    await press(shown.container, "Open orchard");
    await press(shown.container, "What the draft holds");
    await press(shown.container, button(shown, `${WORDS.show} wide`));
    await press(shown.container, button(shown, "Show 100 more columns of wide"));
    const before = ids(shown);
    expect(before[3]).toHaveLength(200);
    await press(shown.container, button(shown, "Open wide.c150"));
    await press(shown.container, "Back to what the draft holds");
    expect(ids(shown)).toEqual(before);
    // The first of a step, and the last of one: the step it stands in, and no more.
    for (const [column, steps] of [["wide.c100", 200], ["wide.c99", 100]] as const) {
      await press(shown.container, button(shown, `Open ${column}`));
      await press(shown.container, "Back to what the draft holds");
      expect(ids(shown)[3], column).toHaveLength(steps);
    }
    const onward = button(shown, `${WORDS.next}, ${WORDS.onward} wide`);
    for (const count of [2, 98]) {
      await press(shown.container, onward);
      expect(said(shown.container)).toContain(bare(`${WORDS.carriedOf} wide, ${WORDS.carriedFrom}`));
      expect(ids(shown)[0]).toHaveLength(count);
      // Gone and come back, the part still knows whose columns they are.
      const first = (ids(shown)[0] as string[])[0] ?? "";
      await press(shown.container, button(shown, `Open ${first}`));
      await press(shown.container, "Back to what the draft holds");
      expect(said(shown.container)).toContain(bare(`${WORDS.carriedOf} wide, ${WORDS.carriedFrom}`));
    }
    expect(said(shown.container)).toContain(bare(WORDS.ends));
    shown.unmount();
    page.end();
  });

  it("through the screens: the way back to one of more than a hundred tables, or to a column of one, shows as many steps of the tables as it takes, and no more", async () => {
    const page = server();
    const given = answers(page);
    const tables = Array.from({ length: 330 }, (_, index) => `t${String(index)}`);
    const list = tables.flatMap((name) => [held(name, "table"), held(`${name}.id`, "column")]);
    given.descriptors = () => reply(200, JSON.stringify(partOf({ descriptors: list, total: list.length })));
    const shown = await opened();
    await press(shown.container, "Open orchard");
    await press(shown.container, "What the draft holds");
    const heads = (): string[] => ids(shown).filter((one) => typeof one === "string");
    expect(heads()).toEqual(tables.slice(0, 100));
    await press(shown.container, button(shown, "Show 100 more descriptors"));
    await press(shown.container, button(shown, "Show 100 more descriptors"));
    // The last of a step, the first of one and one inside it: by the table's own row, and by a column of it.
    for (const [table, steps] of [["t299", 300], ["t200", 300], ["t150", 200], ["t100", 200], ["t99", 100]] as const) {
      for (const column of [true, false]) {
        const open = shown.container.querySelector('button[aria-expanded="true"]')?.textContent;
        if (open !== undefined) {
          await press(shown.container, open);
        }
        if (column) {
          await press(shown.container, button(shown, `${WORDS.show} ${table}`));
        }
        await press(shown.container, button(shown, column ? `Open ${table}.id` : `Open ${table}`));
        await press(shown.container, "Back to what the draft holds");
        expect(heads(), table).toEqual(tables.slice(0, steps));
        expect(ids(shown).filter((one) => typeof one !== "string"), table).toEqual(column ? [[`${table}.id`]] : []);
      }
    }
    shown.unmount();
    page.end();
  });

  it("no two buttons have one name, whatever a table's id is: each word that a button of the page ends with is one", async () => {
    const page = server();
    const given = answers(page);
    const names = (shown: Rendered): string[] => [...shown.container.querySelectorAll("button")].map((one) => bare(one.textContent));
    const shown = await opened();
    await press(shown.container, "Open orchard");
    await press(shown.container, "What the draft holds");
    // An id has no space, so it can end a button's words as their last one alone.
    const last = [...shown.container.querySelectorAll("button")].map((one) => one.textContent.split(" ").at(-1) ?? "").filter((one) => /^[a-z_]+$/u.test(one));
    const tables = [...new Set([...last, "again", "dataset", "columns"])];
    expect(tables.length).toBeGreaterThan(4);
    given.descriptors = () => reply(200, JSON.stringify(partOf({ descriptors: tables.flatMap((name) => [held(name, "table"), held(`${name}.${name}`, "column")]), total: 99, next: `${tables.at(-1) ?? ""}.${tables.at(-1) ?? ""}` })));
    await press(shown.container, "Read again");
    for (const folded of shown.container.querySelectorAll('button[aria-expanded="false"]')) {
      await press(shown.container, folded.textContent);
    }
    expect(names(shown).length).toBeGreaterThan(3 * tables.length);
    expect(names(shown).filter((name, index) => names(shown).indexOf(name) !== index)).toEqual([]);
    shown.unmount();
    page.end();
  });

  it("a part that begins with columns shows them, and says that their table stands in an earlier part; one of nothing says none", async () => {
    const shown = await shows(partWith({ descriptors: [held("plots.id", "column"), held("plots.size", "column"), held("trees", "table"), held("trees.id", "column")] }), false);
    expect(ids(shown)).toEqual([["plots.id", "plots.size"], "trees"]);
    expect(said(shown.container)).toContain(bare(WORDS.carried));
    shown.unmount();
    const whole = await shows(partWith({}));
    expect(said(whole.container)).not.toContain(bare(WORDS.carried));
    whole.unmount();
    const none = await shows(partWith({ descriptors: [], total: 0 }));
    expect(said(none.container)).toContain(bare(`Descriptors in the draft: 0. ${WORDS.all} ${WORDS.none}`));
    none.unmount();
  });

  it("a long list and a wide table stand a step at a time, each once and in the server's order", async () => {
    const columns = Array.from({ length: 230 }, (_, index) => held(`wide.c${String(index)}`, "column"));
    const tables = Array.from({ length: 130 }, (_, index) => held(`t${String(index)}`, "table"));
    const shown = await shows(partWith({ descriptors: [held("wide", "table"), ...columns, ...tables], total: 361 }));
    expect(ids(shown)).toHaveLength(100);
    await press(shown.container, button(shown, `${WORDS.show} wide`));
    const wide = (): string[] => ids(shown).find((one) => typeof one !== "string") as string[];
    expect(wide()).toHaveLength(100);
    await press(shown.container, button(shown, "Show 100 more columns of wide"));
    await press(shown.container, button(shown, "Show 100 more columns of wide"));
    expect(wide()).toEqual(columns.map((one) => one["descriptor"]));
    await press(shown.container, button(shown, "Show 100 more descriptors"));
    expect(ids(shown).filter((one) => typeof one === "string")).toEqual(["wide", ...tables.map((one) => one["descriptor"])]);
    shown.unmount();
  });

  it("no text of the answer is ever more than text, and each is shown", async () => {
    // Its first is a column, so that all of the part stands on the page at once.
    const answer = partWith({ descriptors: [held("a.b", "column", "One"), held("t", "table", "Two")], next: "t" });
    const make = (value: Part): React.ReactElement => <Descriptors part={value} first={false} carried={null} stood={null} onOpen={nothing} onNext={nothing} />;
    const SENTINEL = { name: "a sentinel", text: "SENTINEL-7", raw: false };
    const own = ["P", "DIV", "BUTTON", "SPAN"];
    const classes = ["held-id", "block"];
    expect((await leafSweep(answer, make, own, classes, HOSTILE)).problems).toEqual([]);
    const seen = new Set<string>();
    await leafSweep(answer, make, own, classes, [SENTINEL], (at, row, container) => {
      if (container.textContent.includes(row.text)) {
        seen.add(at.join("/"));
      }
      return [];
    });
    // All but where the next part starts, which the button of it sends.
    expect(leavesOf(answer).map((at) => at.join("/")).filter((at) => !seen.has(at))).toEqual(["next"]);
  });
});
