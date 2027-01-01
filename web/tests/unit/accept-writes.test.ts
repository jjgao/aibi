/**
 * The write seam's opening and accept (D467): what each shows, held to the answer it was prepared from by oracles
 * that read the answer's JSON and the generated table alone; the bounds of one confirmation; why each is not
 * offered, every reason reached; and what is sent.
 *
 * - **Every leaf counts.** A preview with every member the generated table gives an `AcceptPreview` is changed at
 *   one leaf at a time, and left without one optional member at a time: what the accept shows differs each time,
 *   or it is not offered. There is no leaf that it sends or was given and does not show.
 * - **Nothing cut, nothing added.** Over random previews with hostile text at every string, the texts and the
 *   numbers shown are those of the JSON, each as often as it stands there.
 *
 * Mutants: a side, an entry, a tombstone, a flag, a list or a member of `disclosure` left out, or shown as another's; what an accept takes
 * out listed where it stands, or not said; a value whose entry alone is replaced said to be given one; a proposal
 * whose change the draft holds said to be published; a bound over one group and not over all, or one too many;
 * a preview the page does not hold the session of, at another draft, copied, of an earlier unlock, or from before
 * a write, offered; an opening beside a session, without a release, from a release that is not the latest; a
 * guard of the server's left out of what is sent.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { readText } from "../../src/api/box";
import { operator } from "../../src/api/operator";
import { readPreview } from "../../src/api/reads";
import { link, linkedOf } from "../../src/api/link";
import { CHANGES_MAX, fates, type Group, POINTS_MAX, prepareAccept, prepareOpen, prepareTakeOver, sendPrepared, VALUES_MAX } from "../../src/api/writes";
import { all, another, leaves, leavesSaid, put, shaped, why, without } from "./groups-support";
import { HANDLE, refusal, reply, type Server, server } from "./operator-support";
import { acceptedJson, answers, type Answers, change, curated, digest, disclosureOf, holding, listingOf, newJson, offered, type Preview, previewOf, proposalOf, queueOf, readListing, readState, readThePreview, readTheQueue, SESSION, stateJson, takeOver } from "./session-support";

let page: Server;
let given: Answers;

beforeEach(() => {
  page = server();
  given = answers(page);
});

afterEach(() => {
  page.end();
});

type Json = Readonly<Record<string, unknown>>;

/** A preview read in the session this page holds, its proposal's number the queue's. */
async function preview(body: Json = previewOf()): Promise<Preview> {
  if (!operator.held((await stateNode()) ?? null)) {
    await takeOver();
  }
  const proposal = body["proposal"] as Json;
  given.queue = () => reply(200, JSON.stringify(queueOf({ ...proposalOf(), id: proposal["id"] })));
  given.preview = () => reply(200, JSON.stringify(body));
  return readThePreview();
}

/** The decoded node of the session the state shows. */
async function stateNode(): Promise<Parameters<typeof operator.held>[0] | undefined> {
  await readState();
  const outcome = await operator.dataset("orchard");
  return outcome.kind === "answer" ? (outcome.body as Record<string, Parameters<typeof operator.held>[0]>)["session"] : undefined;
}

const acceptOf = async (body: Json): Promise<ReturnType<typeof prepareAccept>> => prepareAccept(await preview(body));
const groupsOf = async (body: Json): Promise<readonly Group[]> => offered(await acceptOf(body)).groups;

const FULL = previewOf({
  proposal: proposalOf({ remove: true, value: { a: ["x", 1, true, null] }, stale: true }),
  changes: [
    change({
      before: { value: { a: ["x", 1, true, null] }, entry: curated({ status: "imported", by: "importer:aibi", inferred: { value: "guess" } }) },
      after: { value: "Fruit trees", entry: curated({ inferred: { value: 2 } }) },
      tombstone_before: { version: 4, inferred: { value: "gone" } },
      tombstone_after: { version: 5, inferred: { value: ["kept", "out"] } },
    }),
  ],
  rebuilds: ["tab:trees"],
  statistics: ["tab:plots"],
  report_may_change: true,
  other_may_change: true,
  disclosure: { min_cell_count: { before: 5, after: 2 }, allow_row_ids: { before: false, after: true }, withheld: { on: ["trees"], off: ["plots"] }, identifiers: { on: ["trees.a"], off: ["trees.b"] }, memberships: { on: ["rel:trees.a"], off: ["rel:trees.b"] }, read_out: { on: ["trees.c"], off: ["trees.d"] }, counting: ["plots.c"] },
  no_longer_accepted: [7],
  accepted_again: [8],
});

describe("what an accept shows", () => {
  const TABLE = shaped({ t: "ref", n: "AcceptPreview" });

  it("the preview of this test has every member the table gives one, but a change too large to list", () => {
    const own = new Set(leaves(FULL).map(without));
    const missing = TABLE.filter(({ path, shape }) => shape.t !== "rec" && shape.t !== "arr" && ![...own].some((one) => one === path || (shape.t === "json" && one.startsWith(path)))).map(({ path }) => path);
    expect(missing).toEqual(["changes.[].too_large"]);
  });

  it("changes with every leaf of the preview, one at a time, and with nothing else; or is not offered", async () => {
    const before = JSON.stringify(all(await groupsOf(FULL)));
    expect(JSON.stringify(all(await groupsOf(FULL)))).toBe(before);
    const same: string[] = [];
    const others: Record<string, string> = {};
    for (const path of leaves(FULL)) {
      const name = without(path);
      const old = path.reduce<unknown>((value, step) => (value as Record<string | number, unknown>)[step], FULL);
      const found = TABLE.find((one) => one.path === name) ?? null;
      const body = put(FULL, path, { to: another(found?.shape ?? null, old) }) as Json;
      if (["dataset", "session", "draft"].includes(name)) {
        // The client asked for these: an answer that names another is of no use to it, and none reaches a screen.
        given.preview = () => reply(200, JSON.stringify(body));
        const [proposal] = (await readTheQueue()).proposals;
        others[name] = proposal === undefined ? "none" : (await readPreview(proposal)).kind;
        continue;
      }
      const made = await acceptOf(body);
      if ("why" in made) {
        others[name] = made.why;
      } else if (JSON.stringify(all(made.groups)) === before) {
        same.push(name);
      }
    }
    expect(same).toEqual([]);
    // What is no digest or no word of the document does not pass the walk; the rest says why.
    expect(others).toEqual({ dataset: "unknown", session: "unknown", draft: "unknown", "proposal.accepted_in_draft": "accepted" });
  }, 60_000);

  it("changes without each optional member of the preview", async () => {
    const before = JSON.stringify(all(await groupsOf(FULL)));
    const optional = TABLE.filter((one) => one.optional && one.path !== "changes.[].too_large");
    expect(optional.map(({ path }) => path).sort()).toEqual([
      "changes.[].after",
      "changes.[].after.entry",
      "changes.[].after.entry.evidence",
      "changes.[].after.entry.inferred",
      "changes.[].before",
      "changes.[].before.entry",
      "changes.[].before.entry.evidence",
      "changes.[].before.entry.inferred",
      "changes.[].kind",
      "changes.[].tombstone_after",
      "changes.[].tombstone_after.inferred",
      "changes.[].tombstone_before",
      "changes.[].tombstone_before.inferred",
      "proposal.evidence",
    ]);
    for (const { path } of optional) {
      const at = path.split(".").map((step) => (step === "[]" ? 0 : step));
      expect(JSON.stringify(all(await groupsOf(put(FULL, at, null) as Json))), path).not.toBe(before);
    }
  }, 60_000);

  it("the session, the proposal, its value, its evidence, what the draft becomes, the tables, what is hidden, the other proposals, what names it, and the effect, in this order and whole", async () => {
    const body = previewOf({
      disclosure: FULL["disclosure"],
      changes: [change({ happened: "curation", after: { value: "Trees", entry: curated() } }), change({ pointer: "/definition", happened: "removed", before: { value: "Old" }, after: undefined })],
      rebuilds: ["tab:trees", "tab:plots"],
      report_may_change: true,
      no_longer_accepted: [7],
      accepted_again: [8, 9],
    });
    expect(all(await groupsOf(body))).toEqual([
      ["session", [["dataset", "orchard"], ["session", { number: "3" }], ["draft", digest("b")]]],
      ["proposal", [["number", { number: "41" }], ["proposer", "agent:helper"], ["time", "2026-12-01T08:00:00Z"], ["against", digest("a")], ["standing", "<current>"]]],
      ["change", [["descriptor", "tab:trees"], ["pointer", "/label"], ["value", { json: "Fruit trees" }]]],
      ["evidence", [["evidence", "The source says so."], ["effect", "<evidence-not-written>"]]],
      [
        "accepting",
        [
          ["effect", "<removes-some>"],
          ["entry", [["descriptor", "tab:trees"], ["kind", "table"], ["pointer", "/definition"], ["happened", "<removed>"], ["now-value", { json: "Old" }], ["now-status", "<no-entry>"], ["after-value", "<not-there>"]]],
          [
            "entry",
            [
              ["descriptor", "tab:trees"],
              ["kind", "table"],
              ["pointer", "/label"],
              ["happened", "<curation-replaced>"],
              ["now-value", { json: "Trees" }],
              ["now-status", "imported"],
              ["now-by", "importer:aibi"],
              ["now-time", "2026-12-02T09:00:00Z"],
              ["now-evidence", "The source says so."],
              ["after-value", { json: "Trees" }],
              ["after-status", "asserted"],
              ["after-by", "operator:Ada"],
              ["after-time", "2026-12-02T09:00:00Z"],
              ["after-evidence", "The source says so."],
            ],
          ],
        ],
      ],
      ["tables", [["effect", "<rebuilds>"], ["table", "tab:trees"], ["table", "tab:plots"], ["effect", "<no-counts>"], ["effect", "<report-may>"], ["effect", "<other-same>"]]],
      [
        "disclosure",
        [
          ["effect", "<accept-sides>"],
          ["effect", "<count-moves>"], ["count-before", { number: "5" }], ["count-after", { number: "2" }],
          ["effect", "<row-ids-on>"], ["row-ids-before", "<not-allowed>"], ["row-ids-after", "<allowed>"],
          ["effect", "<withheld-off>"], ["table", "plots"],
          ["effect", "<identifiers-off>"], ["column", "trees.b"],
          ["effect", "<memberships-off>"], ["relationship", "rel:trees.b"],
          ["effect", "<read-out-on>"], ["column", "trees.c"],
          ["effect", "<counted-otherwise>"], ["descriptor", "plots.c"],
          ["effect", "<withheld-on>"], ["table", "trees"],
          ["effect", "<identifiers-on>"], ["column", "trees.a"],
          ["effect", "<memberships-on>"], ["relationship", "rel:trees.a"],
          ["effect", "<read-out-off>"], ["column", "trees.d"],
          ["effect", "<accept-serves>"],
        ],
      ],
      ["others", [["effect", "<others-change>"], ["reopened", { number: "7" }], ["held-again", { number: "8" }], ["held-again", { number: "9" }]]],
      ["names", [["state", digest("c")], ["content", digest("d")], ["edits-content", digest("e")]]],
      ["consequence", [["effect", "<accepts>"], ["effect", "<readers>"], ["effect", "<asserts>"], ["effect", "<may-refuse>"], ["recorded-as", "Ada"]]],
    ]);
  });

  it("the words that say what happens, each by what it is of alone", async () => {
    const words = async (over: Json, role: string): Promise<unknown[]> => {
      const group = all(await groupsOf(previewOf(over))).find(([one]) => one === role);
      const found: unknown[] = [];
      JSON.stringify(group?.[1], (_key, value: unknown) => {
        if (typeof value === "string" && /^<.*>$/u.test(value)) {
          found.push(value);
        }
        return value;
      });
      return found;
    };
    const entry = curated();
    // An entry given where there is none, one replaced, one taken away.
    for (const [before, after, word] of [
      [{ value: 1 }, { value: 1, entry }, "<curation-given>"],
      [{ value: 1, entry }, { value: 1, entry }, "<curation-replaced>"],
      [{ value: 1, entry }, { value: 1 }, "<curation>"],
    ] as const) {
      expect((await words({ changes: [change({ happened: "curation", before, after })] }, "accepting"))[0], word).toBe(word);
    }
    // Nothing changes: the draft holds it, and the proposal is marked only by a publish of something else.
    expect(await words({ changes: [] }, "accepting")).toEqual(["<holds-it>"]);
    expect(await words({ changes: [] }, "consequence")).toEqual(["<accepts-nothing>", "<readers>", "<may-refuse>"]);
    // Who is recorded as asserting: where an entry is written, never for a tombstone alone or another status.
    for (const [over, says] of [
      [{}, true],
      [{ after: { value: 1 } }, false],
      [{ after: { value: 1, entry: curated({ status: "imported" }) } }, false],
      [{ happened: "tombstone" }, false],
    ] as const) {
      expect((await words({ changes: [change(over)] }, "consequence")).includes("<asserts>"), JSON.stringify(over)).toBe(says);
    }
    // Each table list and each flag by itself.
    for (const [over, wanted] of [
      [{}, ["<no-rebuilds>", "<no-counts>", "<report-same>", "<other-same>"]],
      [{ rebuilds: ["t"] }, ["<rebuilds>", "<no-counts>", "<report-same>", "<other-same>"]],
      [{ statistics: ["t"] }, ["<no-rebuilds>", "<counts-again>", "<report-same>", "<other-same>"]],
      [{ report_may_change: true }, ["<no-rebuilds>", "<no-counts>", "<report-may>", "<other-same>"]],
      [{ other_may_change: true }, ["<no-rebuilds>", "<no-counts>", "<report-same>", "<other-may>"]],
    ] as const) {
      expect(await words(over, "tables")).toEqual(wanted);
    }
    for (const [over, wanted] of [
      [{}, ["<others-stay>"]],
      [{ no_longer_accepted: [1] }, ["<others-change>"]],
      [{ accepted_again: [1] }, ["<others-change>"]],
    ] as const) {
      expect(await words(over, "others")).toEqual(wanted);
    }
  });

  it("what is taken out is listed before the rest, each part in the server's order", async () => {
    const kinds = ["added", "removed", "changed", "removed", "tombstone", "curation", "removed"];
    const groups = all(await groupsOf(previewOf({ changes: kinds.map((happened, index) => change({ happened, pointer: `/f${String(index)}` })) })));
    const entries = (groups.find(([role]) => role === "accepting")?.[1] as readonly (readonly [string, readonly (readonly [string, unknown])[]])[]).slice(1);
    expect(entries.map(([, items]) => items.find(([role]) => role === "pointer")?.[1])).toEqual(["/f1", "/f3", "/f6", "/f0", "/f2", "/f4", "/f5"]);
  });

  it("over random previews with hostile text everywhere, the texts and numbers shown are the JSON's, each as often", async () => {
    let seed = 20_261_227;
    const next = (below: number): number => {
      seed = (seed * 48_271) % 2_147_483_647;
      return seed % below;
    };
    const TEXTS = ["", "plain", "a\nb", "\u202eevil", "<script>alert(1)</script>", "the draft becomes this", "<none>", "e\u0301", "\u{1f333}".repeat(3), "\u001b[31m", "x".repeat(300), "__proto__", "\ud83c\udf33 tab\t", "\u200b\u2066"];
    const text = (): string => TEXTS[next(TEXTS.length)] ?? "";
    const json = (depth: number): unknown => {
      const kind = next(depth > 3 ? 4 : 6);
      return kind === 0 ? text() : kind === 1 ? next(1_000) : kind === 2 ? next(2) === 0 : kind === 3 ? null : kind === 4 ? Array.from({ length: next(4) }, () => json(depth + 1)) : Object.fromEntries(Array.from({ length: next(4) }, (_, index) => [`${text()}${String(index)}`, json(depth + 1)]));
    };
    const maybe = <T>(value: () => T): T | undefined => (next(3) === 0 ? undefined : value());
    const entry = (): object => ({ status: "asserted", by: text(), at: text(), evidence: maybe(text), inferred: maybe(() => ({ value: json(1) })) });
    const side = (): object => ({ value: json(0), entry: maybe(entry) });
    const tombstone = (): object => ({ version: 1 + next(9), ...(next(4) === 0 ? {} : { inferred: { value: json(1) } }) });
    const texts = (): string[] => Array.from({ length: next(3) }, text);
    const numbers = (): number[] => Array.from({ length: next(3) }, () => 1 + next(99));
    const wanted = (body: Json): string[] => {
      const found: string[] = [];
      const value = (one: unknown): void => {
        if (typeof one === "string") {
          found.push(`text ${one}`);
        } else if (typeof one === "number") {
          found.push(`number ${String(one)}`);
        } else if (one === null || typeof one === "boolean") {
          found.push(`word ${JSON.stringify({ word: String(one) })}`);
        } else if (Array.isArray(one)) {
          one.forEach(value);
        } else {
          Object.entries(one as object).forEach(([key, member]) => {
            found.push(`key ${key}`);
            value(member);
          });
        }
      };
      /** Words of the page's own stand for these. */
      const words = ["report_may_change", "other_may_change", "disclosure.allow_row_ids.before", "disclosure.allow_row_ids.after", "changes.happened", "proposal.remove", "proposal.stale", "proposal.accepted_in_draft"];
      const record = (one: unknown, at: string): void => {
        if (Array.isArray(one)) {
          one.forEach((member) => {
            record(member, at);
          });
        } else if (typeof one === "object" && one !== null) {
          Object.entries(one).forEach(([key, member]) => {
            const path = at === "" ? key : `${at}.${key}`;
            if (key === "value") {
              value(member);
            } else if (!words.includes(path)) {
              record(member, path);
            }
          });
        } else if (one !== undefined && !(one === "" && at.endsWith("pointer")) && !(one === null && at.startsWith("disclosure.min_cell_count."))) {
          value(one);
        }
      };
      record(body, "");
      return [...found, "text Ada"].sort();
    };
    for (let round = 0; round < 60; round += 1) {
      const body = previewOf({
        proposal: { ...proposalOf(), descriptor: text(), pointer: next(3) === 0 ? "" : `/${text()}`, value: json(0), proposer: text(), at: text(), evidence: maybe(text), stale: next(2) === 0 },
        changes: Array.from({ length: next(4) }, () => ({ descriptor: text(), pointer: `/${text()}`, kind: maybe(() => "table"), happened: ["added", "removed", "changed", "curation", "tombstone"][next(5)], before: side(), after: side(), tombstone_before: maybe(tombstone), tombstone_after: maybe(tombstone) })),
        rebuilds: Array.from({ length: next(3) }, text),
        statistics: Array.from({ length: next(3) }, text),
        report_may_change: next(2) === 0,
        other_may_change: next(2) === 0,
        disclosure: {
          min_cell_count: { before: maybe(() => 2 + next(12)) ?? null, after: maybe(() => 2 + next(12)) ?? null },
          allow_row_ids: { before: next(2) === 0, after: next(2) === 0 },
          withheld: { on: texts(), off: texts() },
          identifiers: { on: texts(), off: texts() },
          memberships: { on: texts(), off: texts() },
          read_out: { on: texts(), off: texts() },
          counting: texts(),
        },
        no_longer_accepted: numbers(),
        accepted_again: numbers(),
      });
      const sent = JSON.parse(JSON.stringify(body)) as Json;
      expect(leavesSaid(await groupsOf(sent)), JSON.stringify(sent)).toEqual(wanted(sent));
    }
  }, 60_000);
});

/** The lists of ids that a preview's `disclosure` has, each by its path there, and one with what is given for each. */
const ID_LISTS: readonly string[] = ["withheld.on", "withheld.off", "identifiers.on", "identifiers.off", "memberships.on", "memberships.off", "read_out.on", "read_out.off", "counting"];
const hidden = (ids: (name: string) => readonly unknown[]): unknown => ID_LISTS.reduce<unknown>((made, name) => put(made, name.split("."), { to: ids(name) }), disclosureOf());

describe("the bounds of one accept", () => {
  it("the changes, the tables, what is named of what is hidden and the proposals together, at the bound and one over, whichever is the last", async () => {
    const small = { descriptor: "t", pointer: "/x", happened: "removed" };
    const lists: Readonly<Record<string, () => unknown>> = {
      changes: () => small,
      rebuilds: () => "t",
      statistics: () => "t",
      no_longer_accepted: () => 1,
      accepted_again: () => 1,
      ...Object.fromEntries(ID_LISTS.map((name) => [name, () => "t"])),
    };
    const names = Object.keys(lists);
    expect(names).toHaveLength(14);
    // As many in each list, and what is left over in the first: the bound itself.
    const each = Math.floor(CHANGES_MAX / names.length);
    const body = (extra: string | null): Json => {
      const made = Object.fromEntries(names.map((name, index) => [name, Array.from({ length: each + (index === 0 ? CHANGES_MAX - each * names.length : 0) + (name === extra ? 1 : 0) }, () => lists[name]?.())]));
      return previewOf({ ...Object.fromEntries(Object.entries(made).filter(([name]) => !ID_LISTS.includes(name))), disclosure: hidden((name) => made[name] ?? []) });
    };
    expect(why(await acceptOf(body(null)))).toBe("offered");
    for (const name of names) {
      expect(why(await acceptOf(body(name))), name).toBe("not-whole");
    }
  }, 60_000);

  it("values over the proposal's and the changes' together, at the bound and one over", async () => {
    const half = VALUES_MAX / 2 - 1;
    const body = (extra: number): Json => previewOf({ proposal: proposalOf({ value: Array.from({ length: half }, () => 0) }), changes: [change({ before: undefined, after: { value: Array.from({ length: half + extra }, () => 0) } })] });
    expect([why(await acceptOf(body(0))), why(await acceptOf(body(1)))]).toEqual(["offered", "not-whole"]);
  }, 60_000);

  it("code points over every group, the digests and the operator's name counted, at the bound and one over", async () => {
    const fixed = ["orchard", SESSION.draft, "agent:helper", "2026-12-01T08:00:00Z", SESSION.base, "tab:trees", "/label", "Fruit trees", digest("c"), digest("d"), digest("e"), "tab:trees", "table", "/label", "Ada"];
    const shown = fixed.reduce((sum, text) => sum + Array.from(text).length, 0);
    const half = "\u{1f333}".repeat(20_000);
    const body = (extra: number): Json => previewOf({ proposal: proposalOf({ evidence: half }), changes: [change({ before: { value: half }, after: { value: "c".repeat(POINTS_MAX - shown - 40_000 + extra) } })] });
    expect([why(await acceptOf(body(0))), why(await acceptOf(body(1)))]).toEqual(["offered", "not-whole"]);
  }, 60_000);

  it("code points of an id that is named of what is hidden, of each list of them, at the bound and one over", async () => {
    const fixed = ["orchard", SESSION.draft, "agent:helper", "2026-12-01T08:00:00Z", SESSION.base, "tab:trees", "/label", "Fruit trees", digest("c"), digest("d"), digest("e"), "Ada"];
    const shown = fixed.reduce((sum, text) => sum + Array.from(text).length, 0);
    const half = "\u{1f333}".repeat(20_000);
    for (const name of ID_LISTS) {
      const body = (extra: number): Json => previewOf({ proposal: proposalOf({ evidence: half }), changes: [], disclosure: hidden((one) => (one === name ? ["c".repeat(20_000), "d".repeat(POINTS_MAX - shown - 40_000 + extra)] : [])) });
      expect([why(await acceptOf(body(0))), why(await acceptOf(body(1)))], name).toEqual(["offered", "not-whole"]);
    }
  }, 60_000);

  it("a min_cell_count written as no plain whole number, on either side: nothing says which way it goes, and no accept is offered", async () => {
    await preview();
    for (const [side, other] of [["before", "after"], ["after", "before"]] as const) {
      const body = JSON.stringify(previewOf({ disclosure: disclosureOf({ min_cell_count: { [side]: 77, [other]: 5 } }) }));
      for (const [text, wanted] of [["77", "offered"], ["77.0", "not-whole"], ["7.7e1", "not-whole"]] as const) {
        given.preview = () => reply(200, body.replace(":77", `:${text}`));
        expect(why(prepareAccept(await readThePreview())), `${side} ${text}`).toBe(wanted);
      }
    }
  });

  it("a change the server gives without its values is not one that can be shown, whatever stands beside it", async () => {
    expect(why(await acceptOf(previewOf({ changes: [change(), { descriptor: "t", pointer: "/x", kind: "table", happened: "changed", too_large: 7_000_000 }] })))).toBe("not-whole");
  });
});

describe("why an accept is not offered", () => {
  it("node: a copy, a proxy, a preview with another's proposal; accepted: the draft holds it", async () => {
    const one = await preview();
    const other = await readThePreview();
    expect(why(prepareAccept(one))).toBe("offered");
    expect([why(prepareAccept({ ...one })), why(prepareAccept(new Proxy(one, {}))), why(prepareAccept({ ...one, proposal: other.proposal })), why(prepareAccept({ ...one, proposal: { ...one.proposal } }))]).toEqual(["node", "node", "node", "node"]);
    // One that is linked to the preview's own node and shows the other's proposal: no reading makes it.
    const mixed = { ...one, proposal: other.proposal };
    link(mixed, linkedOf(one));
    expect(why(prepareAccept(mixed))).toBe("node");
    expect(why(await acceptOf(previewOf({ proposal: proposalOf({ accepted_in_draft: true }) })))).toBe("accepted");
  });

  it("not-held and locked: at another draft than the hold's, after a hold is lost, after a lock", async () => {
    const one = await preview();
    const beside = await readThePreview();
    // The first accept is done: the hold is at the draft it made, and the other preview is of the one before.
    await expect(sendPrepared(offered(prepareAccept(one)))).resolves.toEqual({ kind: "sent", made: true });
    expect(fates.live().at(-1)?.state).toEqual({ kind: "done" });
    expect([why(prepareAccept(one)), why(prepareAccept(beside))]).toEqual(["spent", "not-held"]);
    given.preview = () => reply(200, JSON.stringify(previewOf({ draft: digest("f") })));
    const after = await readThePreview();
    expect(why(prepareAccept(after))).toBe("offered");
    // Lost: a refusal that says that the session or its draft is another.
    given.change = () => reply(409, refusal("CONFLICT"));
    await sendPrepared(offered(prepareAccept(after)));
    const lost = await readState();
    expect(operator.view().locked).toBe(false);
    expect(why(prepareTakeOver(lost))).toBe("offered");
    operator.forget();
    expect(why(prepareAccept(beside))).toBe("locked");
  });

  it("spent, and behind: a write to the dataset ended since, which left the draft as it was", async () => {
    const one = await preview();
    const beside = await readThePreview();
    given.change = () => reply(422, refusal("INVALID_VALUE"));
    await sendPrepared(offered(prepareAccept(one)));
    // Refused, and the hold is kept: what was read before it is read again, and the one sent is not sent twice.
    expect([why(prepareAccept(one)), why(prepareAccept(beside)), why(prepareAccept(await readThePreview()))]).toEqual(["spent", "behind", "offered"]);
  });
});

describe("what an opening shows, and why it is not offered", () => {
  const closed = (over: Json = {}): string => stateJson({ session: null, ...over });

  it("the dataset, its latest release by number and manifest, what an opening does, and whose name is recorded", async () => {
    given.state = () => reply(200, closed({ latest: 2, labels: [{ label: 1, manifest: digest("9"), status: "published" }, { label: 2, manifest: digest("a"), status: "published" }, { label: 3, manifest: digest("8"), status: "withdrawn" }] }));
    expect(all(offered(prepareOpen(await readState())).groups)).toEqual([
      ["release", [["dataset", "orchard"], ["latest", { number: "2" }], ["manifest", digest("a")]]],
      ["consequence", [["effect", "<opens>"], ["effect", "<readers>"], ["recorded-as", "Ada"]]],
    ]);
  });

  it("node, no-release, held-by, spent, behind and locked", async () => {
    given.state = () => reply(200, closed());
    const state = await readState();
    expect([why(prepareOpen(state)), why(prepareOpen({ ...state })), why(prepareOpen(new Proxy(state, {})))]).toEqual(["offered", "node", "node"]);
    given.state = () => reply(200, closed({ latest: null, labels: [{ label: 1, manifest: digest("a"), status: "withdrawn" }] }));
    expect(why(prepareOpen(await readState()))).toBe("no-release");
    // A number that no label has is no release.
    given.state = () => reply(200, closed({ latest: 7 }));
    expect(why(prepareOpen(await readState()))).toBe("no-release");
    given.state = () => reply(200, stateJson());
    expect(why(prepareOpen(await readState()))).toBe("held-by");
    given.state = () => reply(200, closed());
    const [first, second] = [await readState(), await readState()];
    given.open = () => reply(409, refusal("CONFLICT"));
    await sendPrepared(offered(prepareOpen(first)));
    expect([why(prepareOpen(first)), why(prepareOpen(second)), why(prepareOpen(await readState()))]).toEqual(["spent", "behind", "offered"]);
    operator.forget();
    expect(why(prepareOpen(state))).toBe("locked");
  });
});

describe("what is sent", () => {
  /** The bodies of the POSTs of a run, by the last step of their route. */
  async function bodies(run: () => Promise<void>): Promise<readonly (readonly [string, unknown])[]> {
    const calls: (readonly [string, unknown])[] = [];
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
      if (typeof init?.body === "string") {
        calls.push([url.replace("/operator/datasets/orchard/session/", ""), JSON.parse(init.body)]);
      }
      return real(url, init);
    });
    await run();
    vi.stubGlobal("fetch", real);
    return calls;
  }

  it("the opening names the release shown, and the accept every guard the server takes, each as it is shown", async () => {
    given.state = () => reply(200, stateJson({ session: null }));
    const calls = await bodies(async () => {
      await sendPrepared(offered(prepareOpen(await readState())));
      // The session the opening gave is held, at its release.
      given.state = () => reply(200, stateJson({ session: { session: 4, base: SESSION.base, draft: SESSION.base, opened_by: "operator:Ada" } }));
      given.preview = () => reply(200, JSON.stringify(previewOf({ session: 4, draft: SESSION.base })));
      const shown = await readThePreview();
      const made = offered(prepareAccept(shown));
      const texts = leavesSaid(made.groups);
      for (const text of [SESSION.base, readText(shown.state), readText(shown.content), readText(shown.edits_content)]) {
        expect(texts).toContain(`text ${text}`);
      }
      expect(texts).toContain("number 41");
      await sendPrepared(made);
    });
    expect(calls).toEqual([
      ["open", { release: SESSION.base }],
      ["change", { handle: HANDLE, expected: SESSION.base, state: digest("c"), edits_content: digest("e"), edits: [{ op: "accept", proposal: 41, content: digest("d") }] }],
    ]);
    // Of two that were done the last is told.
    expect(fates.live().map(({ operation, state }) => [operation, state.kind])).toEqual([["accept", "done"]]);
    // The descriptor that its notice has a person look at is the proposal's own (D481).
    expect(fates.live().map((fate) => ("descriptor" in fate ? readText(fate.descriptor) : null))).toEqual(["tab:trees"]);
  });

  it("an accept after another names the draft the first gave: the listing of its changes is one the page holds", async () => {
    await sendPrepared(offered(prepareAccept(await preview())));
    given.state = () => reply(200, stateJson({ session: { ...SESSION, draft: digest("f") } }));
    given.listing = () => reply(200, JSON.stringify(listingOf({ draft: digest("f") })));
    given.preview = () => reply(200, JSON.stringify(previewOf({ draft: digest("f") })));
    given.change = () => reply(200, acceptedJson({ draft: digest("7") }));
    const listing = await readListing(await readState());
    expect(fates.held(listing)).toBe(true);
    const calls = await bodies(async () => {
      await sendPrepared(offered(prepareAccept(await readThePreview())));
    });
    expect(calls.map(([, body]) => (body as { expected: string }).expected)).toEqual([digest("f")]);
    expect(fates.held(listing)).toBe(false);
  });

  it("an opening's answer that names another release than the one shown gives no hold", async () => {
    given.state = () => reply(200, stateJson({ session: null }));
    given.open = () => reply(200, newJson({ base: digest("9"), draft: digest("9") }));
    await sendPrepared(offered(prepareOpen(await readState())));
    expect(fates.live().at(-1)?.state.kind).toBe("unknown");
    given.state = () => reply(200, stateJson());
    await holding();
  });
});
