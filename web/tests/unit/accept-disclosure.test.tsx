/**
 * What an accept's confirmation says of what is hidden before and after it (D467, of D468's `disclosure`): the
 * words of the part that `Sure.tsx` renders, held to an oracle over every combination of the six members, each
 * of the settings' moves and each list empty, on one side, on the other or on both (3,072).
 *
 * The oracle is written by hand from D468's row, member by member: what it means, what it does not say, and which
 * of what may show more, what shows less and what stays it is of. It reads neither the tables of words nor the
 * seam; it shares with them the shape of the answer alone. Each combination's part is compared whole, so a
 * sentence that stands where it is not true fails, as does one that is missing or out of its order.
 *
 * Mutants: a list left out, taken for its other side, or named with another's words; a setting's move turned
 * round, or said without both its values; what shows less said first; "nothing is named" beside a name or a
 * setting that moves; that nothing is hidden for a small count said where one side declares a count; who is
 * served left out; an id cut, unmarked, or shown as it was written.
 */
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { prepareAccept } from "../../src/api/writes";
import { Sure } from "../../src/operator/Sure";
import { reply, type Server, server } from "./operator-support";
import { answers, type Answers, disclosureOf, offered, previewOf, type Queue, readThePreview, readTheQueue, takeOver } from "./session-support";
import { render } from "./render";

const PART = 'section[aria-label="What is hidden, before and after"]';

let page: Server;
let given: Answers;
let queue: Queue;

beforeAll(async () => {
  page = server();
  given = answers(page);
  await takeOver();
  queue = await readTheQueue();
});

afterAll(() => {
  page.end();
});

/** The lines of the part, each as it is read, of a preview with this `disclosure`; and what `look` finds in it. */
async function lines(disclosure: unknown, look: (part: Element) => void = () => undefined): Promise<readonly string[]> {
  given.preview = () => reply(200, JSON.stringify(previewOf({ disclosure })));
  const shown = await render(<Sure prepared={offered(prepareAccept(await readThePreview(queue)))} onClose={() => undefined} />);
  const parts = [...shown.container.querySelectorAll(PART)];
  expect(parts).toHaveLength(1);
  const found = [...(parts[0]?.querySelectorAll(".item") ?? [])].map((item) => item.textContent.replace(/\s+/gu, " ").trim());
  if (parts[0] !== undefined) {
    look(parts[0]);
  }
  shown.unmount();
  return found;
}

/** What a line is of: what may show more, what shows less, and what stays. */
type Way = "more" | "less" | "stays";
type Said = readonly [way: Way, lines: readonly string[]];

const SIDES = "Before is the draft as it is now, and after is the draft with this accepted. The accept publishes nothing.";
/** A draft is served to who asks for it (§12.3), under the published release's count too (D275); releases keep what they serve (D468). */
const SERVES =
  "Once this is accepted, whoever asks for the draft is served by what holds after, but under no smaller min_cell_count than the latest published release's. Readers who do not ask for it are served by it only if the session is published. Releases that are published already go on serving what they serve now.";
/** D468: where nothing is named and no setting moves, and never beside a name. */
const NOTHING = "Neither setting changes, and nothing is named here that could show what is hidden before.";
/** D468: no count is declared on either side, and the deployment's floor is in no answer. */
const NO_COUNT = "No min_cell_count is declared before or after. Without one, a published release hides nothing for a small count, unless the server has a floor of its own.";

/** Each move of `min_cell_count`, and what is said of it. A lower one shows more, but for the server's own floor. */
const COUNTS: readonly (readonly [before: number | null, after: number | null, way: Way, sentence: string | null])[] = [
  [5, 5, "stays", null],
  [null, null, "stays", null],
  [10, 9, "more", "The smallest count that is shown, besides 0 (min_cell_count), is lower after. Counts and values that are hidden before may be shown, but for what the server's own floor hides."],
  [
    5,
    null,
    "more",
    // Without a count no table and no membership is withheld, which `withheld` and `memberships` do not say (D468).
    "No smallest count that is shown (min_cell_count) is declared after, and one is before. Whatever is hidden under it may be shown, the tables that are withheld whole and the memberships that are refused among it, but for what the server's own floor hides.",
  ],
  [9, 10, "less", "The smallest count that is shown, besides 0 (min_cell_count), is higher after. Counts and values that are shown before may be hidden."],
  [null, 5, "less", "A smallest count that is shown, besides 0 (min_cell_count), is declared after, and none is before. Counts and values that are shown before may be hidden."],
];

/** §8.4: without row ids, no `ids` leaf and no list of members; with them, a list only where no count applies. */
const ROWS: readonly (readonly [before: boolean, after: boolean, way: Way, sentence: string | null])[] = [
  [true, true, "stays", null],
  [false, false, "stays", null],
  [false, true, "more", "Row ids are allowed after, and not before (allow_row_ids): units may be picked by their keys, and listed where neither a min_cell_count nor the server's own floor applies."],
  [true, false, "less", "Row ids are not allowed after, and are before (allow_row_ids): units may be neither picked by their keys nor listed."],
];

/** Each list of ids: the member and its side, what the ids are of, and what D468 says of them. */
const LISTS = {
  withheld: {
    label: "Table:",
    off: "These tables are withheld whole before, wherever a min_cell_count or the server's own floor applies, and not after. What is hidden of them may be shown:",
    on: "These tables are withheld whole after, wherever a min_cell_count or the server's own floor applies, and not before:",
  },
  identifiers: {
    label: "Column:",
    // A column that is gone is in `off` too, and serves nothing.
    off: "These columns are identifiers before, and not after. The values of each one that is still there may be shown:",
    on: "These columns are identifiers after, and not before. No distribution of their values is shown:",
  },
  memberships: {
    label: "Relationship:",
    off: "Over these relationships, how many units have a row of each category is refused before, wherever a min_cell_count or the server's own floor applies, and not after. It may be shown over each one that is still there:",
    on: "Over these relationships, how many units have a row of each category is refused after, wherever a min_cell_count or the server's own floor applies, and not before:",
  },
} as const;
/** `counting` says that a count may be served otherwise, never that one is. */
const COUNTING = "These may be counted otherwise after, so a count, a bin or a category that is hidden before may be shown. Each is named whatever its rows hold: this does not say that one is shown:";

type Side = { readonly on: readonly string[]; readonly off: readonly string[] };
const sidesOf = (member: string): readonly Side[] => [
  { on: [], off: [] },
  { on: [`${member} on 1`, `${member} on 2`], off: [] },
  { on: [], off: [`${member} off 1`, `${member} off 2`] },
  { on: [`${member} on`], off: [`${member} off`] },
];

const setting = (way: Way, sentence: string | null, name: string, before: string, after: string): Said => [way, [...(sentence === null ? [] : [sentence]), `${name} before: ${before}`, `${name} after: ${after}`]];
const list = (way: Way, sentence: string, label: string, ids: readonly string[]): readonly Said[] => (ids.length === 0 ? [] : [[way, [sentence, ...ids.map((id) => `${label} ${id}`)]]]);

describe("what an accept says of what is hidden before and after it", () => {
  it("over every combination of the members: each that moves or is named with its own words and both its sides, what may show more first, and that nothing is named only where nothing is", async () => {
    const met = new Set<string>();
    let combinations = 0;
    let quiet = 0;
    for (const [before, after, countWay, countSaid] of COUNTS) {
      for (const [allowed, allowedAfter, rowsWay, rowsSaid] of ROWS) {
        for (const withheld of sidesOf("withheld")) {
          for (const identifiers of sidesOf("identifiers")) {
            for (const memberships of sidesOf("memberships")) {
              for (const counting of [[], ["counted 1", "counted 2"]]) {
                combinations += 1;
                const sides = { withheld, identifiers, memberships };
                const count = (value: number | null): string => (value === null ? "none" : String(value));
                const rows = (value: boolean): string => (value ? "allowed" : "not allowed");
                const said: readonly Said[] = [
                  setting(countWay, countSaid, "min_cell_count", count(before), count(after)),
                  setting(rowsWay, rowsSaid, "Row ids", rows(allowed), rows(allowedAfter)),
                  ...(["withheld", "identifiers", "memberships"] as const).flatMap((member) => [...list("more", LISTS[member].off, LISTS[member].label, sides[member].off), ...list("less", LISTS[member].on, LISTS[member].label, sides[member].on)]),
                  ...list("more", COUNTING, "Descriptor:", counting),
                ];
                const of = (wanted: Way): readonly string[] => said.flatMap(([way, found]) => (way === wanted ? found : []));
                const moves = said.some(([way]) => way !== "stays");
                quiet += moves ? 0 : 1;
                const none = moves && before === null && after === null ? [NO_COUNT] : [];
                const expected = moves ? [SIDES, ...of("more"), ...of("less"), ...none, ...of("stays"), SERVES] : [SIDES, NOTHING, ...of("stays")];
                const found = await lines({ min_cell_count: { before, after }, allow_row_ids: { before: allowed, after: allowedAfter }, withheld, identifiers, memberships, counting });
                expect(found, JSON.stringify([before, after, allowed, allowedAfter, sides, counting])).toEqual(expected);
                found.forEach((line) => met.add(line));
              }
            }
          }
        }
      }
    }
    // Two counts that stay, two rules of row ids that stay, and nothing named: the rest names or moves something.
    expect([combinations, quiet]).toEqual([3072, 4]);
    for (const sentence of [SIDES, SERVES, NOTHING, NO_COUNT, COUNTING, ...COUNTS.flatMap(([, , , one]) => one ?? []), ...ROWS.flatMap(([, , , one]) => one ?? []), ...Object.values(LISTS).flatMap(({ on, off }) => [on, off])]) {
      expect(met.has(sentence), sentence).toBe(true);
    }
  }, 180_000);

  it("an id is the server's text wherever it is named: whole, marked as data, and what may not be drawn escaped and said to be", async () => {
    const hostile = "\u202ederewoc\u200d <b>x</b> The accept publishes nothing.";
    const long = `${"rel:".repeat(2_000)}end`;
    const places = [...(["withheld", "identifiers", "memberships"] as const).flatMap((member) => (["on", "off"] as const).map((side) => [member, side] as const)), ["counting", null] as const];
    for (const [member, side] of places) {
      const ids = [hostile, long, "plain"];
      await lines(disclosureOf({ [member]: side === null ? ids : { on: [], off: [], [side]: ids } }), (part) => {
        const data = [...part.querySelectorAll("bdi.data")];
        expect(data, member).toHaveLength(3);
        const [first, second, third] = data;
        expect(first?.querySelectorAll(".escape").length, member).toBe(2);
        expect([part.textContent.includes("\u202e"), part.textContent.includes("\u200d"), part.querySelector("b")]).toEqual([false, false, null]);
        expect(first?.textContent).toContain("<b>x</b> The accept publishes nothing.");
        expect(first?.closest(".item")?.textContent).toContain("This text has characters that may not be drawn, or may look like others.");
        expect([second?.textContent, second?.closest(".scrolls")?.getAttribute("tabindex")]).toEqual([long, "0"]);
        expect(third?.textContent).toBe("plain");
      });
    }
  });
});
