/**
 * What an open draft holds, listed (D480; row R103a): each descriptor of the part the server gave, with its kind, its id, its
 * label and the button that reads it, a table's columns with that table; that it is a draft; how many it holds and what stands
 * before and after the part. The oracle of what stands where is each test's own list, read off the page in its order. The
 * parts are synthetic, but for the server's own (`operator-answers.json`), which `curation-flow.test.tsx` walks.
 *
 * Mutants: a column with another table than the one before it, or with none said; a kind the page does not know left out, or
 * taken for a column; columns shown before they are asked for, or not at all where they have no table; a part said to be all
 * of the list where others stand before or after it; the button of the next part offered at the end; a button that reads
 * another descriptor than it names; a draft called a release; an answer behind a write not said to be.
 */
import { describe, expect, it } from "vitest";

import { boxText } from "../../src/api/box";
import type { HeldDescriptor } from "../../src/api/reads";
import { Descriptors, WORDS } from "../../src/operator/Descriptors";
import { BEHIND } from "../../src/operator/Fate";
import { HOSTILE, leafSweep, leavesOf } from "./injection";
import { bare, boxed, press, reply, said, server } from "./operator-support";
import { render, type Rendered } from "./render";
import { answers, digest, held, type Part, partOf, readPart, readState, takeOver } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

const nothing = (): void => undefined;
const shows = (part: Part, first = true, onOpen: (listed: HeldDescriptor) => void = nothing, onNext: () => void = nothing): Promise<Rendered> => render(<Descriptors part={part} first={first} onOpen={onOpen} onNext={onNext} />);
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
      await press(shown.container, button(shown, `Read ${String(one["descriptor"])}`));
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
    const found = [...shown.container.querySelectorAll("button")].filter((one) => one.textContent === WORDS.next);
    expect(found).toHaveLength(more ? 1 : 0);
    if (more) {
      await press(shown.container, WORDS.next);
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
    const after = await render(<Descriptors part={await readPart(await readState())} first onOpen={nothing} onNext={nothing} />);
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
  });

  it("a part that begins with columns shows them, and says that their table stands in the part before; one of nothing says none", async () => {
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
    const make = (value: Part): React.ReactElement => <Descriptors part={value} first={false} onOpen={nothing} onNext={nothing} />;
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
