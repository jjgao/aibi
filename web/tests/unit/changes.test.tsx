/**
 * What an open draft changes, on the page (D465; row R103): every change the server listed, with both its
 * sides, what else differs and the proposals accepted, a step at a time; that it is a draft; and what is
 * missing, said, where the server has more or lists a change without its values. The listings are synthetic,
 * and the server's own page (`operator-answers.json`) is walked with the others by `operator-sweep.test.tsx`.
 *
 * Mutants: a side, an entry, a tombstone, a flag or an accepted proposal left out, or shown as the other
 * side's; an empty list said for a page that is not the last, or that all are listed where the server counts
 * others; a count of the page's told as the whole; a size left out, or a way that has the values no more than
 * this page; the discard left off, or offered here without the hold; a draft called a release.
 */
import { act } from "react";
import { describe, expect, it } from "vitest";

import { readText } from "../../src/api/box";
import { Changes, WORDS } from "../../src/operator/Changes";
import { SAID } from "../../src/operator/Sure";
import { HOSTILE, leafSweep } from "./injection";
import { bare, boxed, press, reply, said, type Server, server } from "./operator-support";
import { render, type Rendered } from "./render";
import { answers, change, curated, digest, type Listing, listingOf, readListing, readState } from "./session-support";
import { walksEveryPlace } from "./time";

walksEveryPlace();

async function listing(page: Server, over: Readonly<Record<string, unknown>>): Promise<Listing> {
  const given = answers(page);
  given.listing = () => reply(200, JSON.stringify(listingOf(over)));
  return readListing(await readState());
}

const section = (page: Rendered, name: string): string => bare(page.container.querySelector(`section[aria-label="${name}"]`)?.textContent ?? "no section");

describe("what the draft changes", () => {
  it("R103: every change is shown with both its sides, its entries and its tombstones, with what else differs and the proposals accepted, as a draft against the release it was opened from; and what is not there is said, a change too large by its size", async () => {
    expect.hasAssertions();
    const page = server();
    const named: string[] = [];
    const shown = await render(
      <Changes
        onDescriptor={({ descriptor }) => named.push(readText(descriptor))}
        listing={await listing(page, {
          changes: [
            change({ before: { value: { b: 1, a: "x" }, entry: curated({ status: "imported", by: "importer:aibi", inferred: { value: "guess" } }) }, after: { value: "Fruit trees", entry: curated({ evidence: undefined }) } }),
            change({ descriptor: "tab:gone", pointer: "", kind: undefined, happened: "tombstone", before: undefined, after: undefined, tombstone_before: { version: 4, inferred: { value: "old" } }, tombstone_after: { version: 5, inferred: { value: "new" } } }),
            change({ descriptor: "tab:none", pointer: "", kind: undefined, happened: "tombstone", before: undefined, after: undefined, tombstone_before: { version: 4 }, tombstone_after: undefined }),
            change({ pointer: "/key", happened: "added", before: undefined, after: { value: ["id"] } }),
            change({ pointer: "/fields/size", happened: "removed", before: { value: null }, after: undefined }),
            change({ pointer: "/note", happened: "curation" }),
            { descriptor: "tab:plots", pointer: "/definition", kind: "table", happened: "changed", too_large: 7_000_001 },
          ],
          cells: ["tab:trees", "tab:plots"],
          other: true,
          accepted: [{ id: 41, descriptor: "tab:trees", pointer: "/label" }, { id: 42, descriptor: "tab:x", pointer: "" }],
        })}
      />,
    );
    const words = said(shown.container);
    for (const part of [
      "Dataset orchard, session 3",
      `Draft ${digest("b")}, opened from the release ${digest("a")}`,
      WORDS.draft,
      `Changes: 7. ${WORDS.all}`,
    ]) {
      expect(words, part).toContain(bare(part));
    }
    const entries = [...shown.container.querySelectorAll(".change")].map((one) => bare(one.textContent));
    expect(entries).toHaveLength(7);
    const wanted = [
      [SAID.changed, 'In the release: a map', 'a: "x"', "b: 1", "imported, by importer:aibi at 2026-12-02T09:00:00Z", 'Inferred by the importer: "guess"', 'In the draft: "Fruit trees"', "asserted, by operator:Ada", "Evidence: The source says so."],
      ["tab:gone", WORDS.descriptor, SAID.tombstone, `The release's tombstone: it keeps out the importer's "old", removed at the descriptor's version 4`, `The draft's tombstone: it keeps out the importer's "new", removed at the descriptor's version 5`],
      ["tab:none", "The release's tombstone: it keeps out what the importer may come to infer, removed at the descriptor's version 4"],
      ["/key", SAID.added, `In the release: ${WORDS.notThere}`, 'In the draft: a list', '"id"', WORDS.noEntry],
      ["/fields/size", SAID.removed, "In the release: null", `In the draft: ${WORDS.notThere}`],
      ["/note", SAID.curation],
      ["tab:plots", "/definition", `${WORDS.tooLarge} 7000001.`],
    ] as const;
    wanted.forEach((parts, index) => {
      for (const part of parts) {
        expect(entries[index], part).toContain(bare(part));
      }
    });
    // A tombstone alone has no sides, and a change too large neither side nor any value.
    expect([entries[1], entries[2], entries[6]].filter((one) => one?.includes(bare("In the release:")) === true)).toEqual([]);
    expect(section(shown, "what else differs")).toBe(bare(`${WORDS.flags} Tables whose cells differ: tab:trees tab:plots Tables whose statistics differ: ${SAID.none} The import report's notes: ${SAID.same} Anything else of the release: ${SAID.differs}`));
    const accepted = section(shown, "accepted proposals");
    for (const part of ["tab:trees", "/label", "proposal 41", "tab:x", "proposal 42"]) {
      expect(accepted, part).toContain(bare(part));
    }
    // Held by nobody here: nothing is offered.
    expect(section(shown, "discard")).toContain(bare("This page does not hold this session"));
    // Each entry leads to its descriptor, and to that one (D481); nothing else is here to press.
    const buttons = [...shown.container.querySelectorAll("button")];
    expect(buttons.map((button) => bare(button.textContent)).filter((name) => !/^Open.+inthedraft$/u.test(name))).toEqual([]);
    expect(buttons).toHaveLength(shown.container.querySelectorAll(".change, .accepted-proposal").length);
    for (const button of buttons) {
      act(() => {
        button.click();
      });
    }
    expect(named).toEqual(["tab:trees", "tab:gone", "tab:none", "tab:trees", "tab:trees", "tab:trees", "tab:plots", "tab:trees", "tab:x"]);
    expect(buttons.map((button) => bare(button.textContent))).toEqual(named.map((descriptor) => bare(`Open ${descriptor} in the draft`)));
    shown.unmount();
    page.end();
  });

  it("where the server has more pages it says so, with how many stand here of how many, and says none of a list only where it knows", async () => {
    const page = server();
    const more = await render(<Changes onDescriptor={() => undefined} listing={await listing(page, { total: 5_001, changes: [change(), change({ pointer: "/key" })], cells: undefined, statistics: undefined, next: { state: digest("c"), start: 2 } })} />);
    const words = said(more.container);
    expect(words).toContain(bare(`${WORDS.more} This page shows 2 of 5001 changes.`));
    expect(words).toContain(bare("aibi changes orchard"));
    expect(words).not.toContain(bare(WORDS.all));
    expect(section(more, "changes").endsWith(bare(WORDS.more))).toBe(true);
    expect(section(more, "accepted proposals")).toBe(bare(`${WORDS.accepted} ${WORDS.noneHere}`));
    expect(section(more, "what else differs")).toContain(bare(`Tables whose cells differ: ${WORDS.notSent} Tables whose statistics differ: ${WORDS.notSent}`));
    more.unmount();
    const none = await render(<Changes onDescriptor={() => undefined} listing={await listing(page, { changes: [] })} />);
    expect(section(none, "changes")).toBe(bare(`${WORDS.changes} ${WORDS.none}`));
    expect(section(none, "accepted proposals")).toBe(bare(`${WORDS.accepted} ${WORDS.none}`));
    expect(said(none.container)).toContain(bare(`Changes: 0. ${WORDS.all}`));
    none.unmount();
    const first = await render(<Changes onDescriptor={() => undefined} listing={await listing(page, { changes: [], total: 7, next: { state: digest("c"), start: 1 } })} />);
    expect(section(first, "changes")).toBe(bare(`${WORDS.changes} ${WORDS.noneHere}`));
    first.unmount();
    page.end();
  });

  it("where the server counts another number of changes than it listed, no list is said to be all of it", async () => {
    const page = server();
    for (const [listed, total] of [[2, 3], [2, 1], [0, 1], [1, 0]] as const) {
      const shown = await render(<Changes onDescriptor={() => undefined} listing={await listing(page, { total, changes: Array.from({ length: listed }, (_, index) => change({ pointer: `/fields/f${String(index)}` })) })} />);
      const words = said(shown.container);
      expect(words, String(total)).toContain(bare(`${WORDS.differs} This page shows ${String(listed)} of ${String(total)} changes.`));
      expect(words, String(total)).toContain(bare("aibi changes orchard"));
      for (const never of [WORDS.all, WORDS.more, WORDS.none]) {
        expect(words, `${String(total)}: ${never}`).not.toContain(bare(never));
      }
      expect(section(shown, "accepted proposals")).toBe(bare(`${WORDS.accepted} ${WORDS.noneHere}`));
      shown.unmount();
    }
    page.end();
  });

  it("shows a long list a step at a time, each of its members once and in its order", async () => {
    const page = server();
    const count = 45;
    const shown = await render(
      <Changes onDescriptor={() => undefined} listing={await listing(page, { changes: Array.from({ length: count }, (_, index) => change({ pointer: `/fields/f${String(index)}` })), accepted: Array.from({ length: count }, (_, index) => ({ id: index + 1, descriptor: "t", pointer: `/fields/a${String(index)}` })) })} />,
    );
    const pointers = (kind: string): string[] => [...shown.container.querySelectorAll(kind)].flatMap((one) => bare(one.textContent).match(/\/fields\/[af][0-9]+/u) ?? []);
    for (const [kind, letter, words] of [
      [".change", "f", "Show 20 more changes"],
      [".accepted-proposal", "a", "Show 20 more accepted proposals"],
    ] as const) {
      expect(pointers(kind)).toHaveLength(20);
      await press(shown.container, words);
      await press(shown.container, words);
      expect(pointers(kind)).toEqual(Array.from({ length: count }, (_, index) => `/fields/${letter}${String(index)}`));
    }
    expect([...shown.container.querySelectorAll("button")].filter((button) => button.textContent.startsWith("Show"))).toHaveLength(0);
    act(() => {
      shown.unmount();
    });
    page.end();
  });

  it("no text of it says that readers cannot see the draft, or that it is a release", () => {
    expect(WORDS.draft).toContain("not a release");
    expect(WORDS.draft).toContain("a reader reads it only by asking for the draft");
    expect(Object.values(WORDS).filter((text) => /publish|no reader|cannot see|hidden/iu.test(text))).toEqual([]);
  });

  it("no text of the answer is ever more than text, the dataset's and the draft's too, which the page is given only as it asked for them (D480)", async () => {
    const answer = boxed("session_changes", JSON.stringify(listingOf({ changes: [change()], total: 1 })));
    const own = ["P", "DIV", "H3", "SECTION", "SPAN", "BUTTON"];
    const classes = ["status", "string", "word", "key", "number", "rest", "block", "command"];
    const make = (value: Parameters<typeof Changes>[0]["listing"]): React.ReactElement => <Changes onDescriptor={() => undefined} listing={value} />;
    expect((await leafSweep(answer, make, own, classes, HOSTILE)).problems).toEqual([]);
    const seen = new Set<string>();
    await leafSweep(answer, make, own, classes, [{ name: "a sentinel", text: "SENTINEL-7", raw: false }], (at, row, container) => {
      if (container.textContent.includes(row.text)) {
        seen.add(at.join("/"));
      }
      return [];
    });
    expect(["dataset", "draft"].filter((one) => !seen.has(one))).toEqual([]);
  });
});
