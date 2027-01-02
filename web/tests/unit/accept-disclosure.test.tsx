/**
 * What the confirmations of an accept, an edit, a publish and a withdrawal say of what is hidden before and after it (D467, D479, D481, D490, of D468's `disclosure`): the
 * words of the part that `Sure.tsx` renders, held to an oracle over every combination of the six members, each
 * of the settings' moves and each list empty, on one side, on the other or on both (3,072), for each of the four.
 *
 * The oracle is written by hand from D468's row, member by member: which sentence is said of it, and which of what
 * may show more, what shows less and what stays it is of. The sentences are those of
 * `tests/fixtures/disclosure-words.json`, the command line's too, which `server/tests/core/catalog/test_disclosure_words.py`
 * holds word for word, each part as a claim that the server's answers before and after an accept, an edit, a publish or a withdrawal bear out, as a phrase
 * that is allowed with its reason, or as the rest: a sentence changed on the page alone fails here, and one changed in
 * the file fails there. The oracle reads neither the page's tables of words nor the seam; it shares with them the
 * shape of the answer alone. Each combination's part is compared whole, so a sentence that stands where it is not
 * true fails, as does one that is missing or out of its order.
 *
 * Mutants: a list left out, taken for its other side, or named with another's words; a setting's move turned
 * round, or said without both its values; what shows less said first; "nothing is named" beside a name or a
 * setting that moves; that nothing is hidden for a small count said where one side declares a count; who is
 * served left out; one write's sentence said of the other; an id cut, unmarked, or shown as it was written.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { type Prepared, prepareAccept, prepareEdit, preparePublish, prepareWithdraw } from "../../src/api/writes";
import { Sure } from "../../src/operator/Sure";
import { reply, type Server, server } from "./operator-support";
import { answers, type Answers, disclosureOf, editPreviewOf, listingOf, offered, previewOf, type Queue, readListing, readPart, readShown, readState, readTheEdit, readThePreview, readTheQueue, readTheWithdrawal, type Shown, type State, takeOver, withdrawalOf } from "./session-support";
import { render } from "./render";

const PART = 'section[aria-label="What is hidden, before and after"]';

let page: Server;
let given: Answers;
let queue: Queue;
let state: State;
let shown: Shown;

beforeAll(async () => {
  page = server();
  given = answers(page);
  await takeOver();
  queue = await readTheQueue();
  state = await readState();
  const [, listed] = (await readPart(state)).descriptors;
  if (listed === undefined) {
    throw new Error("the draft holds one descriptor alone");
  }
  shown = await readShown(state, listed);
});

afterAll(() => {
  page.end();
});

/** Each write that says it, prepared from an answer with this `disclosure`: a preview (a withdrawal's is of the latest release), or a listing of the draft's changes. */
const PREPARED = {
  accept: async (disclosure: unknown): Promise<Prepared> => {
    given.preview = () => reply(200, JSON.stringify(previewOf({ disclosure })));
    return offered(prepareAccept(await readThePreview(queue)));
  },
  edit: async (disclosure: unknown): Promise<Prepared> => {
    given.edits = () => reply(200, JSON.stringify(editPreviewOf({ disclosure })));
    return offered(prepareEdit(await readTheEdit("confirm", shown)));
  },
  publish: async (disclosure: unknown): Promise<Prepared> => {
    given.listing = () => reply(200, JSON.stringify(listingOf({ disclosure })));
    return offered(preparePublish(await readListing(state)));
  },
  withdraw: async (disclosure: unknown): Promise<Prepared> => offered(prepareWithdraw(await readTheWithdrawal(given, withdrawalOf({ disclosure })))),
} as const;
type Write = keyof typeof PREPARED;

/** The lines of the part, each as it is read, of the write from an answer with this `disclosure`; and what `look` finds in it. */
async function lines(write: Write, disclosure: unknown, look: (part: Element) => void = () => undefined): Promise<readonly string[]> {
  const shown = await render(<Sure prepared={await PREPARED[write](disclosure)} onClose={() => undefined} />);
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

/** The sentences, as the server's own test holds them. */
const HELD = JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/disclosure-words.json"), "utf8")) as Readonly<Record<string, string>>;
const used = new Set<string>();
/** The sentence of a name, which the file has. */
function held(name: string): string {
  const sentence = HELD[name];
  if (sentence === undefined) {
    throw new Error(`the file has no ${name}`);
  }
  used.add(name);
  return sentence;
}

/** Of an accept and of an edit: a draft is served to who asks for it (§12.3), under the published release's count too (D275). Of a publish: the next
 * release is served to who names none. Releases keep what they serve (D468). Of a withdrawal: the release served next is, which
 * the first sentence says, so that there is no other (D490). */
const SIDES = { accept: held("accept-sides"), edit: held("edit-sides"), publish: held("publish-sides"), withdraw: held("withdraw-sides") } as const;
const SERVES = { accept: held("accept-serves"), edit: held("edit-serves"), publish: held("publish-serves"), withdraw: null } as const;
/** A first count, or the last one gone: of a draft the latest release's count can bind too, of a release the floor alone. */
const FIRST = { accept: held("count-on"), edit: held("count-on"), publish: held("publish-count-on"), withdraw: held("publish-count-on") } as const;
const LAST = { accept: held("count-off"), edit: held("count-off"), publish: held("publish-count-off"), withdraw: held("publish-count-off") } as const;
/** D468: where nothing is named and no setting moves, and never beside a name. */
const NOTHING = held("hides-same");
/** D468: no count is declared on either side, and the deployment's floor is in no answer. */
const NO_COUNT = held("count-none");

/** Each move of `min_cell_count`, and what is said of it. Every one may show more: a lower one what it hides no longer, and a
 * higher one, or a first one beside a floor, what it pools otherwise. Up and down are said alike, beside both counts. */
const countsOf = (write: Write): readonly (readonly [before: number | null, after: number | null, way: Way, sentence: string | null])[] => [
  [5, 5, "stays", null],
  [null, null, "stays", null],
  [10, 9, "more", held("count-moves")],
  // Without a count no table and no membership is withheld, which `withheld` and `memberships` do not say (D468).
  [5, null, "more", LAST[write]],
  [9, 10, "more", held("count-moves")],
  [null, 5, "more", FIRST[write]],
];

/** §8.4: with row ids, `ids` leaves, lists of members and the values of identifier columns, but where a count applies; without them,
 * some of these from fewer answers. */
const ROWS: readonly (readonly [before: boolean, after: boolean, way: Way, sentence: string | null])[] = [
  [true, true, "stays", null],
  [false, false, "stays", null],
  [false, true, "more", held("row-ids-on")],
  [true, false, "less", held("row-ids-off")],
];

/** Each list of ids: what the ids are of, and of which side those are that may show more after, and less, and what is said of
 * them. */
const LISTS = {
  withheld: { label: "Table:", more: ["off", held("withheld-off")], less: ["on", held("withheld-on")] },
  // A column or a relationship that is gone is in `off` too, and serves nothing.
  identifiers: { label: "Column:", more: ["off", held("identifiers-off")], less: ["on", held("identifiers-on")] },
  memberships: { label: "Relationship:", more: ["off", held("memberships-off")], less: ["on", held("memberships-on")] },
  // It names what may be shown, and the others what may not (D485).
  read_out: { label: "Column:", more: ["on", held("read-out-on")], less: ["off", held("read-out-off")] },
} as const;
const MEMBERS = ["withheld", "identifiers", "memberships", "read_out"] as const;
/** `counting` says that a count may be served otherwise, never that one is. */
const COUNTING = held("counted-otherwise");

type Side = { readonly on: readonly string[]; readonly off: readonly string[] };
const sidesOf = (member: string): readonly Side[] => [
  { on: [], off: [] },
  { on: [`${member} on 1`, `${member} on 2`], off: [] },
  { on: [], off: [`${member} off 1`, `${member} off 2`] },
  { on: [`${member} on`], off: [`${member} off`] },
];

const setting = (way: Way, sentence: string | null, name: string, before: string, after: string): Said => [way, [...(sentence === null ? [] : [sentence]), `${name} before: ${before}`, `${name} after: ${after}`]];
const list = (way: Way, sentence: string, label: string, ids: readonly string[]): readonly Said[] => (ids.length === 0 ? [] : [[way, [sentence, ...ids.map((id) => `${label} ${id}`)]]]);

describe.each(["accept", "edit", "publish", "withdraw"] as const)("what %s says of what is hidden before and after it", (write) => {
  it("over every combination of the members, `read_out` by a Latin square over the other lists and alone: each that moves or is named with its own words and both its sides, what may show more first, and that nothing is named only where nothing is", async () => {
    const met = new Set<string>();
    let combinations = 0;
    let quiet = 0;
    for (const [before, after, countWay, countSaid] of countsOf(write)) {
      for (const [allowed, allowedAfter, rowsWay, rowsSaid] of ROWS) {
        for (const [first, withheld] of sidesOf("withheld").entries()) {
          for (const [second, identifiers] of sidesOf("identifiers").entries()) {
            for (const [third, memberships] of sidesOf("memberships").entries()) {
              for (const counting of [[], ["counted 1", "counted 2"]]) {
                // One of its four for each three of the others, so that each meets each of every other member's; and all four
                // where the others are empty, so that it is named alone too.
                const alone = first + second + third === 0;
                for (const readOut of sidesOf("read_out").filter((_, fourth) => alone || fourth === (first + second + third) % 4)) {
                  combinations += 1;
                  const sides = { withheld, identifiers, memberships, read_out: readOut };
                  const count = (value: number | null): string => (value === null ? "none" : String(value));
                  const rows = (value: boolean): string => (value ? "allowed" : "not allowed");
                  const said: readonly Said[] = [
                    setting(countWay, countSaid, "min_cell_count", count(before), count(after)),
                    setting(rowsWay, rowsSaid, "Row ids", rows(allowed), rows(allowedAfter)),
                    ...MEMBERS.flatMap((member) => (["more", "less"] as const).flatMap((way) => list(way, LISTS[member][way][1], LISTS[member].label, sides[member][LISTS[member][way][0]]))),
                    ...list("more", COUNTING, "Descriptor:", counting),
                  ];
                  const of = (wanted: Way): readonly string[] => said.flatMap(([way, found]) => (way === wanted ? found : []));
                  const moves = said.some(([way]) => way !== "stays");
                  quiet += moves ? 0 : 1;
                  const none = moves && before === null && after === null ? [NO_COUNT] : [];
                  const expected = moves ? [SIDES[write], ...of("more"), ...of("less"), ...none, ...of("stays"), ...(SERVES[write] === null ? [] : [SERVES[write]])] : [SIDES[write], NOTHING, ...of("stays")];
                  const found = await lines(write, { min_cell_count: { before, after }, allow_row_ids: { before: allowed, after: allowedAfter }, ...sides, counting });
                  expect(found, JSON.stringify([before, after, allowed, allowedAfter, sides, counting])).toEqual(expected);
                  found.forEach((line) => met.add(line));
                }
              }
            }
          }
        }
      }
    }
    // Every sentence of the file is one of the page's: the others of a withdrawal stand in its other parts (`withdraw.test.tsx`).
    expect([...used].sort()).toEqual(Object.keys(HELD).filter((word) => word === "withdraw-sides" || !word.startsWith("withdraw")).sort());
    // Two counts that stay, two rules of row ids that stay, and nothing named: the rest names or moves something.
    expect([combinations, quiet]).toEqual([3216, 4]);
    for (const sentence of [SIDES[write], ...(SERVES[write] === null ? [] : [SERVES[write]]), NOTHING, NO_COUNT, COUNTING, ...countsOf(write).flatMap(([, , , one]) => one ?? []), ...ROWS.flatMap(([, , , one]) => one ?? []), ...Object.values(LISTS).flatMap(({ more, less }) => [more[1], less[1]])]) {
      expect(met.has(sentence), sentence).toBe(true);
    }
  }, 180_000);

  it("an id is the server's text wherever it is named: whole, marked as data, and what may not be drawn escaped and said to be", async () => {
    const hostile = "\u202ederewoc\u200d <b>x</b> The accept publishes nothing.";
    const long = `${"rel:".repeat(2_000)}end`;
    const places = [...MEMBERS.flatMap((member) => (["on", "off"] as const).map((side) => [member, side] as const)), ["counting", null] as const];
    for (const [member, side] of places) {
      const ids = [hostile, long, "plain"];
      await lines(write, disclosureOf({ [member]: side === null ? ids : { on: [], off: [], [side]: ids } }), (part) => {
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
