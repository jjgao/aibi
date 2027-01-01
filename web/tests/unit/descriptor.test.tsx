/**
 * One descriptor as an open draft holds it (D480; row R103b): every member the server gave, by its pointer, with its value and
 * its curation entry, or that it has none, or no value, the importer's own value beside another, and the tombstone that keeps
 * one out; that it is a draft. Each member's words are the test's own, looked for in that member's entry alone.
 *
 * Mutants: a member left out, or its value, status, author, time, evidence, inference or tombstone; one member's shown at
 * another's; a member without an entry, without evidence or without a value not said to be; a descriptor called a release's;
 * a button that would change something; a long value cut with no word of where the whole of it is; a pointer cut; what holds
 * of a setting that is not declared left out, or said of another kind.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { boxText } from "../../src/api/box";
import { WORDS as CHANGES } from "../../src/operator/Changes";
import { Descriptor, UNDECLARED, WORDS } from "../../src/operator/Descriptor";
import { WORDS as LIST } from "../../src/operator/Descriptors";
import { BEHIND } from "../../src/operator/Fate";
import { CLI_SHOW, WHOLE } from "../../src/operator/Ways";
import { HOSTILE, leafSweep, leavesOf } from "./injection";
import { bare, boxed, press, reply, said, server } from "./operator-support";
import { render } from "./render";
import { answers, curated, descriptorOf, digest, readPart, readShown, readState, type Shown, takeOver } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

const shownWith = (over: Readonly<Record<string, unknown>>): Shown => boxed("session_descriptor", JSON.stringify(descriptorOf(over)));

describe("a descriptor of the draft", () => {
  it("R103b: every member is shown by its pointer, with its value, who gave it, when and with what evidence, or what it lacks, the importer's own value and the tombstone, as a draft's; and nothing is offered to change it", async () => {
    expect.hasAssertions();
    const page = server();
    const given = answers(page);
    given.descriptor = (id) =>
      reply(200, JSON.stringify(descriptorOf({
        descriptor: id,
        fields: [
          { pointer: "/definition", held: { value: "Fruit trees", entry: curated({ evidence: undefined, status: "imported_default", by: "importer:aibi", at: "T1" }) }, tombstone: { version: 4, inferred: { value: "old" } } },
          { pointer: "/fields/primary_key", held: { value: ["plot", "id"], entry: curated({ by: "operator:Ida", at: "T2", evidence: "Read from the sheet.", inferred: { value: ["id"] } }) } },
          { pointer: "/fields/unit", tombstone: { version: 5, inferred: { value: "cm" } } },
          { pointer: "/label", held: { value: null } },
          { pointer: "" },
        ],
      })));
    const state = await readState();
    const part = await readPart(state);
    const listed = part.descriptors[1];
    if (listed === undefined) {
      throw new Error("no descriptor");
    }
    const shown = await render(<Descriptor onKey={() => undefined} onOpen={() => undefined} onType={() => undefined} onEdit={() => undefined} shown={await readShown(state, listed)} />);
    const words = said(shown.container);
    for (const one of ["Dataset orchard, session 3, table trees", `Draft ${digest("b")}`, LIST.draft, WORDS.every, `${WHOLE.before} ${CLI_SHOW[0]} orchard trees ${CLI_SHOW[1]}. ${WHOLE.after}`]) {
      expect(words, one).toContain(bare(one));
    }
    expect([...shown.container.querySelectorAll(".member")].map((one) => bare(one.textContent))).toEqual(
      [
        `/definition Value: "Fruit trees" imported_default, by importer:aibi at T1 Evidence: no evidence given A tombstone: it keeps out the importer's "old", removed at the descriptor's version 4`,
        `/fields/primary_key Value: a list: "plot" "id" asserted, by operator:Ida at T2 Evidence: Read from the sheet. Inferred by the importer: a list: "id"`,
        `/fields/unit ${WORDS.gone} A tombstone: it keeps out the importer's "cm", removed at the descriptor's version 5`,
        `/label Value: null ${CHANGES.noEntry}`,
        `${CHANGES.descriptor} ${WORDS.gone}`,
      ].map(bare),
    );
    expect(shown.container.querySelectorAll("button")).toHaveLength(0);
    shown.unmount();
    page.end();
  });

  it("asked for before a write to the dataset ended, it says so", async () => {
    const page = server();
    answers(page);
    const state = await readState();
    const part = await readPart(state);
    const [listed] = part.descriptors;
    if (listed === undefined) {
      throw new Error("no descriptor");
    }
    const shown = await render(<Descriptor onKey={() => undefined} onOpen={() => undefined} onType={() => undefined} onEdit={() => undefined} shown={await readShown(state, listed)} />);
    expect(shown.container.querySelector(".behind")).toBeNull();
    await takeOver();
    expect([shown.container.querySelector(".behind")?.textContent]).toEqual([BEHIND.descriptors]);
    const after = await render(<Descriptor onKey={() => undefined} onOpen={() => undefined} onType={() => undefined} onEdit={() => undefined} shown={await readShown(await readState(), listed)} />);
    expect(after.container.querySelector(".behind")).toBeNull();
    after.unmount();
    shown.unmount();
    page.end();
  });

  it("a kind it does not know is shown as data; no member at all is said; many stand a step at a time, each once and in the server's order", async () => {
    const odd = await render(<Descriptor onKey={() => undefined} onOpen={() => undefined} onType={() => undefined} onEdit={() => undefined} shown={{ ...shownWith({ fields: [] }), kind: boxText("sort") }} />);
    expect(said(odd.container)).toContain(bare("kind not known to this page: sort trees"));
    expect(said(odd.container)).toContain(bare(WORDS.none));
    odd.unmount();
    const pointers = Array.from({ length: 130 }, (_, index) => `/extensions/x${String(index)}`);
    const many = await render(<Descriptor onKey={() => undefined} onOpen={() => undefined} onType={() => undefined} onEdit={() => undefined} shown={shownWith({ fields: pointers.map((pointer) => ({ pointer, held: { value: 1 } })) })} />);
    const places = (): string[] => [...many.container.querySelectorAll(".member .place")].map((one) => bare(one.textContent));
    expect(places()).toEqual(pointers.slice(0, 100));
    await press(many.container, "Show 100 more fields");
    expect(places()).toEqual(pointers);
    many.unmount();
  });

  it("a pointer is shown whole however long it is, and a long value is cut", async () => {
    // The longest a pointer may be (`MAX_POINTER`); a value of as many characters is cut, and marked.
    const pointer = `/fields/${"p".repeat(16_376)}`;
    const shown = await render(<Descriptor onKey={() => undefined} onOpen={() => undefined} onType={() => undefined} onEdit={() => undefined} shown={shownWith({ fields: [{ pointer, held: { value: "v".repeat(16_384) } }] })} />);
    expect(shown.container.querySelector(".member .place")?.textContent.replaceAll("\u200b", "")).toBe(pointer);
    const text = shown.container.querySelector(".member")?.textContent ?? "";
    expect(text).not.toContain("v".repeat(16_384));
    expect(text).toContain("…");
    shown.unmount();
  });

  it("says of each kind what the server does where a setting of what is hidden is not declared, and nothing else of it, whatever is listed", async () => {
    // Word for word what `server/tests/core/catalog/test_undeclared_words.py` holds to the server's tools.
    const HELD = JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/undeclared-words.json"), "utf8")) as Readonly<Record<string, string>>;
    // A kind that declares no such setting has no sentence.
    expect(Object.entries(UNDECLARED).filter(([, words]) => words !== null)).toEqual(Object.entries(HELD).filter(([kind]) => kind !== "draft"));
    const fields = [{ pointer: "/fields/identifier", held: { value: false } }, { pointer: "/fields/withhold_under_k", held: { value: true } }];
    for (const kind of Object.keys(UNDECLARED)) {
      for (const listed of [[], fields]) {
        const shown = await render(<Descriptor onKey={() => undefined} onOpen={() => undefined} onType={() => undefined} onEdit={() => undefined} shown={shownWith({ kind, fields: listed })} />);
        const words = said(shown.container);
        expect(Object.entries(HELD).filter(([, one]) => words.includes(bare(one))).map(([one]) => one), kind).toEqual([kind, "draft"].filter((one) => one in HELD));
        shown.unmount();
      }
    }
    // The two screens' other fixed words say nothing of what is hidden or read by others; one folds a table's columns.
    const others = [...Object.values(WORDS), ...Object.values(LIST)].filter((one) => one !== HELD["draft"] && one !== LIST.hide);
    expect(others.filter((one) => /hid|withh|identifier|row ids|smallest|reader|release/iu.test(one))).toEqual([]);
  });

  it("no text of the answer is ever more than text, and each is shown", async () => {
    const answer = shownWith({ fields: [{ pointer: "/fields/role", held: { value: { list: ["one", 2], text: "two" }, entry: curated({ inferred: { value: "three" } }) }, tombstone: { version: 1, inferred: { value: "four" } } }] });
    const make = (value: Shown): React.ReactElement => <Descriptor onKey={() => undefined} onOpen={() => undefined} onType={() => undefined} onEdit={() => undefined} shown={value} />;
    const own = ["P", "DIV", "H3", "SECTION", "SPAN"];
    const classes = ["status", "string", "word", "key", "number", "rest", "block", "command"];
    expect((await leafSweep(answer, make, own, classes, HOSTILE)).problems).toEqual([]);
    const seen = new Set<string>();
    await leafSweep(answer, make, own, classes, [{ name: "a sentinel", text: "SENTINEL-7", raw: false }], (at, row, container) => {
      if (container.textContent.includes(row.text)) {
        seen.add(at.join("/"));
      }
      return [];
    });
    expect(leavesOf(answer).map((at) => at.join("/")).filter((at) => !seen.has(at))).toEqual([]);
  });
});
