/**
 * The write seam's withdrawal (D490): what its confirmation shows, held to the preview it was prepared from by the
 * answer's JSON and the generated table alone, never by the seam; what it is sent with; what became of it; and why it is
 * not offered, every reason reached.
 *
 * - **Every leaf counts, and none is excused.** A preview with something in every list is changed at one leaf at a time:
 *   what the withdrawal shows differs each time, or it is not offered, as where its members no longer agree on which
 *   release is withdrawn and which are served.
 * - **Which sentences stand** is enumerated: of the latest release, of the last one and of an older one, each with one label
 *   and with two, and each with and without something in every list; the sentences that must stand are written here by hand.
 * - **It is sent with the releases it was shown at** (`state`), so that the server withdraws nothing once one was published
 *   or withdrawn since.
 *
 * Mutants: a list, a side or a label left out, or an id from one list since another has it; what is served otherwise said of an older release, or not of the latest; the
 * settings said to be as they are where the last one goes; the key's or the sides' sentence of a publish; ids not counted to
 * the bound; a preview whose members contradict one another offered; the label sent for the manifest; the state left out of
 * the request, or the manifest in its place; another release's answer taken for done; a refusal by `CONFLICT` told as any
 * other; the manifest kept over a lock.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { readText } from "../../src/api/box";
import { OPERATOR_SHAPES } from "../../src/api/generated/operator-shapes";
import type { Shape } from "../../src/api/generated/shapes";
import { operator } from "../../src/api/operator";
import { CHANGES_MAX, fates, type Group, prepareWithdraw, sendPrepared } from "../../src/api/writes";
import { all, leaves, put, without, why, wordsOf } from "./groups-support";
import { refusal, reply, type Server, server } from "./operator-support";
import { answers, type Answers, digest, disclosureOf, LAST, offered, OLDER, readTheWithdrawal, released, withdrawalOf, withdrawnJson } from "./session-support";

type Json = Readonly<Record<string, unknown>>;

let page: Server;
let given: Answers;

beforeEach(() => {
  page = server();
  given = answers(page);
});

afterEach(() => {
  page.end();
});

const withdrawOf = async (preview: Json): Promise<ReturnType<typeof prepareWithdraw>> => prepareWithdraw(await readTheWithdrawal(given, preview));
const groupsOf = async (preview: Json): Promise<readonly Group[]> => offered(await withdrawOf(preview)).groups;

/** Nothing that differs: every list of a comparison empty, and each setting as it was. */
const SAME: Json = { disclosure: disclosureOf(), tables: { on: [], off: [], otherwise: [] }, described: [], notes: false };

/** The paths of a shape's leaves, each arm of a choice but `null` followed. */
function ends(shape: Shape, at = ""): string[] {
  const join = (step: string): string => (at === "" ? step : `${at}.${step}`);
  switch (shape.t) {
    case "ref":
      return ends((OPERATOR_SHAPES as Readonly<Record<string, Shape>>)[shape.n] ?? shape, at);
    case "rec":
      return Object.entries(shape.p).flatMap(([name, member]) => ends(member, join(name)));
    case "arr":
      return ends(shape.i, join("[]"));
    case "or":
      return shape.o.filter(({ t }) => t !== "null").flatMap((arm) => ends(arm, at));
    default:
      return [at];
  }
}

describe("what a withdrawal shows", () => {
  it("changes with every leaf of the preview, one at a time, or is not offered: none is excused", async () => {
    const full = withdrawalOf();
    const before = JSON.stringify(all(await groupsOf(full)));
    expect(JSON.stringify(all(await groupsOf(full)))).toBe(before);
    const outcomes: string[] = [];
    for (const at of leaves(full)) {
      const name = without(at);
      if (name === "dataset") {
        // Another dataset's is not given at all.
        await expect(readTheWithdrawal(given, put(full, at, { to: "plots" }) as Json)).rejects.toThrow("no withdrawal: unknown");
        continue;
      }
      const old = at.reduce<unknown>((value, step) => (value as Record<string | number, unknown>)[step], full);
      const to = old === null ? 7 : typeof old === "string" ? (old.startsWith("sha256:") ? digest("e") : `${old}~`) : typeof old === "number" ? old + 20 : !(old as boolean);
      const made = await withdrawOf(put(full, at, { to }) as Json);
      const outcome = "why" in made ? made.why : JSON.stringify(all(made.groups)) === before ? `the same after ${at.join("/")}` : "shown";
      outcomes.push(outcome);
      // Only where the release that is withdrawn is no longer the latest, and a comparison is given all the same.
      expect([name, outcome]).toEqual([name, name === "manifest" || name === "latest.manifest" ? "not-whole" : "shown"]);
    }
    expect(outcomes.filter((one) => one === "shown").length).toBeGreaterThan(20);
    // And those are all that the table gives a preview.
    expect([...new Set(leaves(full).map(without))].sort()).toEqual(ends({ t: "ref", n: "WithdrawPreview" }).sort());
  }, 60_000);

  it("the release and its labels; what is served now and next; what is hidden; what else is served otherwise; the releases it was worked out from; and what it does, in this order and whole", async () => {
    const shown = all(await groupsOf(withdrawalOf({ labels: [2, 3], next: released(1) })));
    expect(shown.map(([role]) => role)).toEqual(["withdrawn", "served", "disclosure", "otherwise", "names", "consequence"]);
    const number = (found: number): unknown => ({ number: String(found) });
    expect([shown[0], shown[1], ...shown.slice(3)]).toEqual([
      ["withdrawn", [["dataset", "orchard"], ["gone", number(2)], ["gone", number(3)], ["manifest", digest("3")]]],
      ["served", [["served-now", number(3)], ["manifest", digest("3")], ["served-next", number(1)], ["manifest", digest("1")]]],
      [
        "otherwise",
        [
          ["effect", "<withdraw-tables-on>"],
          ["table", "tab:sites"],
          ["effect", "<withdraw-tables-off>"],
          ["table", "tab:soils"],
          ["effect", "<withdraw-tables-otherwise>"],
          ["table", "tab:visits"],
          ["effect", "<withdraw-words>"],
          ["descriptor", "col:trees.height"],
          ["effect", "<withdraw-notes>"],
        ],
      ],
      ["names", [["releases-state", digest("c")]]],
      ["consequence", [...["withdraws", "withdraw-final", "withdraw-next", "withdraw-others", "withdraw-erases-none"].map((word) => ["effect", `<${word}>`]), ["recorded-as", "Ada"]]],
    ]);
  });

  it("says of each kind of release what holds of it, and of no other: the latest, the last and an older one, with one label and with two, with every list and with none", async () => {
    const ALWAYS = ["withdraws", "withdraw-final"];
    const LEFT = ["withdraw-next", "withdraw-others"];
    for (const labels of [1, 2]) {
      for (const [kind, over, after] of [
        ["latest", {}, LEFT],
        ["latest, nothing differs", SAME, LEFT],
        ["last", LAST, ["withdraw-none"]],
        ["older", OLDER, LEFT],
      ] as const) {
        const base = withdrawalOf(over);
        const [own] = base["labels"] as number[];
        const groups = await groupsOf({ ...base, labels: labels === 1 ? [own] : kind === "older" ? [own, 2] : [2, own], ...(labels === 2 && base["next"] !== null && kind !== "older" ? { next: released(1) } : {}) });
        const name = `${kind}, ${String(labels)}`;
        expect(groups.map(({ role }) => role), name).toEqual(["withdrawn", "served", ...(kind.startsWith("latest") ? ["disclosure"] : []), ...(kind === "latest" ? ["otherwise"] : []), "names", "consequence"]);
        expect(wordsOf(groups, "consequence"), name).toEqual([...ALWAYS, ...after, "withdraw-erases-none"]);
        expect(all(groups)[0]?.[1], name).toHaveLength(2 + labels);
        expect(wordsOf(groups, "served"), name).toEqual(kind === "last" ? ["none"] : []);
        const hidden = wordsOf(groups, "disclosure");
        expect(hidden[0] ?? null, name).toBe(kind.startsWith("latest") ? "withdraw-sides" : null);
        // No sentence that is of a publish's or an edit's draft, nor of a dataset's settings where nothing is compared.
        expect(hidden.filter((word) => /^(publish-(sides|serves)|sides|serves)$/u.test(word)), name).toEqual([]);
      }
    }
  });

  it("says each list's own sentence where it names something, and not where it names nothing", async () => {
    const WORDS: Readonly<Record<string, string>> = { on: "withdraw-tables-on", off: "withdraw-tables-off", otherwise: "withdraw-tables-otherwise", described: "withdraw-words", notes: "withdraw-notes" };
    const names = Object.keys(WORDS);
    for (let mask = 0; mask < 2 ** names.length; mask += 1) {
      const has = names.filter((_, bit) => (mask & (1 << bit)) !== 0);
      const list = (name: string): readonly string[] => (has.includes(name) ? [`tab:${name}`] : []);
      const groups = await groupsOf(withdrawalOf({ tables: { on: list("on"), off: list("off"), otherwise: list("otherwise") }, described: list("described"), notes: has.includes("notes") }));
      expect(wordsOf(groups, "otherwise"), has.join()).toEqual(has.map((name) => WORDS[name]));
    }
  });

  it("names one thing in every list that has it: that it may be counted otherwise does not say that its words differ", async () => {
    const same = ["tab:roots"];
    const groups = await groupsOf(withdrawalOf({ disclosure: disclosureOf({ counting: same }), tables: { on: [], off: [], otherwise: same }, described: same, notes: false }));
    const named = (role: string): number => JSON.stringify(all(groups.filter((group) => group.role === role))).split(same[0] ?? "none").length - 1;
    expect([wordsOf(groups, "disclosure").filter((word) => word === "counted-otherwise").length, wordsOf(groups, "otherwise")]).toEqual([1, ["withdraw-tables-otherwise", "withdraw-words"]]);
    expect([named("disclosure"), named("otherwise")]).toEqual([1, 2]);
  });

  it("the labels, and all that it names, count together to the bound of one confirmation", async () => {
    const ids = (count: number): readonly string[] => Array.from({ length: count }, (_, index) => `tab:t${String(index)}`);
    const numbers = (count: number): readonly number[] => Array.from({ length: count }, (_, index) => index + 4);
    const of = async (labels: number, over: Json): Promise<string> => why(await withdrawOf(withdrawalOf({ ...SAME, labels: [3, ...numbers(labels - 1)], ...over })));
    expect([await of(CHANGES_MAX, {}), await of(CHANGES_MAX + 1, {})]).toEqual(["offered", "not-whole"]);
    const TABLES = { on: [], off: [], otherwise: [] };
    for (const [name, over] of [
      ...["on", "off", "otherwise"].map((list) => [list, { tables: { ...TABLES, [list]: ids(9) } }] as const),
      ["described", { described: ids(9) }] as const,
      ["described, and the notes", { described: ids(8), notes: true }] as const,
      ...["withheld", "identifiers", "memberships", "read_out"].flatMap((list) => [[list, { disclosure: disclosureOf({ [list]: { on: ids(9), off: [] } }) }] as const, [list, { disclosure: disclosureOf({ [list]: { on: [], off: ids(9) } }) }] as const]),
      ["counting", { disclosure: disclosureOf({ counting: ids(9) }) }] as const,
    ]) {
      expect([await of(CHANGES_MAX - 9, over), await of(CHANGES_MAX - 8, over)], name).toEqual(["offered", "not-whole"]);
    }
  }, 60_000);
});

describe("why a withdrawal is not offered", () => {
  it("not-whole: no label, or members that do not agree on which release is withdrawn and what is served", async () => {
    for (const [name, over] of [
      ["no label", { labels: [] }],
      ["the latest, with no comparison", { disclosure: null, tables: null, described: null, notes: null }],
      ["the latest, one part not compared", { tables: null }],
      ["the latest, its notes not compared", { notes: null }],
      ["the latest, served next as well", { next: released(3) }],
      ["the last, with a comparison", { next: null }],
      ["an older one, with a comparison", { ...OLDER, described: [] }],
      ["an older one, with its notes compared", { ...OLDER, notes: false }],
      ["an older one, and another is served next", { ...OLDER, next: released(2) }],
      ["an older one, and another under the same label", { ...OLDER, next: { ...released(3), manifest: released(2).manifest } }],
      ["an older one, and the same under another label", { ...OLDER, next: { ...released(3), label: 2 } }],
      ["an older one, and none is left", { ...OLDER, next: null }],
    ] as const) {
      expect(why(await withdrawOf(withdrawalOf(over))), name).toBe("not-whole");
    }
  });

  it("node, locked, spent and behind", async () => {
    const preview = await readTheWithdrawal(given);
    expect([why(prepareWithdraw(preview)), why(prepareWithdraw({ ...preview })), why(prepareWithdraw(new Proxy(preview, {})))]).toEqual(["offered", "node", "node"]);
    const other = await readTheWithdrawal(given);
    given.withdraw = () => reply(409, refusal("DATASET_BUSY"));
    await sendPrepared(offered(prepareWithdraw(preview)));
    expect([why(prepareWithdraw(preview)), why(prepareWithdraw(other))]).toEqual(["spent", "behind"]);
    const last = await readTheWithdrawal(given);
    operator.forget();
    expect(why(prepareWithdraw(last))).toBe("locked");
  });
});

describe("what is sent, and what became of it", () => {
  async function bodies(run: () => Promise<unknown>): Promise<unknown[]> {
    const found: unknown[] = [];
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
      if (url.endsWith("/withdraw")) {
        found.push(JSON.parse(typeof init?.body === "string" ? init.body : "null"));
      }
      return real(url, init);
    });
    await run();
    vi.stubGlobal("fetch", real);
    return found;
  }

  it("the manifest and the releases that were shown, once; the manifest is the fate's, which a lock drops", async () => {
    const made = offered(prepareWithdraw(await readTheWithdrawal(given)));
    expect(page.sent.at(-1)).toEqual({ url: `/operator/datasets/orchard/withdrawal?release=${encodeURIComponent(released(3).manifest)}`, method: "GET" });
    let during: unknown = null;
    given.withdraw = () => {
      const fate = fates.live().at(-1);
      during = fate !== undefined && "manifest" in fate ? [fate.operation, readText(fate.manifest), fate.state.kind] : null;
      return reply(200, withdrawnJson());
    };
    expect(await bodies(() => sendPrepared(made))).toEqual([{ release: released(3).manifest, state: digest("c") }]);
    expect(during).toEqual(["withdraw", released(3).manifest, "out"]);
    expect(fates.live().at(-1)?.state.kind).toBe("done");
    expect(await sendPrepared(made)).toMatchObject({ kind: "unsent" });
    operator.forget();
    expect(fates.past().map((one) => [one.operation, one.state])).toEqual([["withdraw", "done"]]);
    expect(JSON.stringify(fates.past())).not.toMatch(/sha256|orchard|manifest/u);
  });

  it("an answer of another release, other labels or another dataset is unknown: never done", async () => {
    for (const over of [{ manifest: digest("9") }, { labels: [3, 2] }, { labels: [2] }, { labels: [] }, { dataset: "meadow" }, { labels: null }]) {
      const preview = await readTheWithdrawal(given);
      given.withdraw = () => reply(200, withdrawnJson(over));
      await sendPrepared(offered(prepareWithdraw(preview)));
      expect(fates.live().at(-1)?.state, JSON.stringify(over)).toEqual({ kind: "unknown" });
    }
  });

  it("a refusal by CONFLICT alone says that the releases are no longer the ones shown", async () => {
    for (const [code, status, gone] of [
      ["CONFLICT", 409, true],
      ["DATASET_BUSY", 409, false],
      ["RELEASE_WITHDRAWN", 409, false],
      ["NO_SESSION", 409, false],
      ["UNKNOWN_RELEASE", 404, false],
      ["UNKNOWN_DATASET", 404, false],
    ] as const) {
      const preview = await readTheWithdrawal(given);
      given.withdraw = () => reply(status, refusal(code));
      await sendPrepared(offered(prepareWithdraw(preview)));
      const state = fates.live().at(-1)?.state;
      expect([state?.kind, state?.kind === "refused" ? state.gone : null], code).toEqual(["refused", gone]);
    }
  });
});
