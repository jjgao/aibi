/**
 * The write seam's publish (D479): what its confirmation shows, held to the listing it was prepared from by the answer's
 * JSON and the generated table alone, never by the seam; what it is sent with; what became of it; and why it is not
 * offered, every reason reached.
 *
 * - **Every leaf counts, and none is excused.** A listing with every member the generated table gives a `DraftChanges` is
 *   changed at one leaf at a time, and left without one optional member at a time: what the publish shows differs each
 *   time, or the publish is not offered. A discard's test excuses what is of a publish (`session-writes.test.ts`): this
 *   one has no such list.
 * - **It is sent with the state that was shown**, so that the server publishes nothing but what was listed (D468).
 *
 * Mutants: a side of `disclosure`, a flag or an accepted proposal left out; the ids of `disclosure` not counted to the
 * bound; a draft that is its base, or a withdrawn release, offered; `no-change` said where a flag alone is set; more pages
 * offered; a publish sent from a listing whose discard was sent; the state left out of the request, or another's; the
 * manifest of the fate another than the draft's; a done one without its release; a refusal that ends the hold said as one
 * that does not; the manifest or the release kept over a lock.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { isServerNumber, readText, textOf } from "../../src/api/box";
import { operator } from "../../src/api/operator";
import { CHANGES_MAX, fates, type Group, prepareDiscard, preparePublish, sendPrepared } from "../../src/api/writes";
import { all, another, leaves, put, shaped, why, without } from "./groups-support";
import { HANDLE, refusal, reply, type Server, server } from "./operator-support";
import { answers, type Answers, digest, disclosureOf, FULL_LISTING as FULL, holding, listingAfter, listingOf, offered, publishedJson, readListing, readState, SESSION, takeOver } from "./session-support";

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

async function publishOf(listing: Json): Promise<ReturnType<typeof preparePublish>> {
  return preparePublish(await listingAfter(given, listing));
}

const groupsOf = async (listing: Json): Promise<readonly Group[]> => offered(await publishOf(listing)).groups;

describe("what a publish shows", () => {
  const TABLE = shaped({ t: "ref", n: "DraftChanges" });

  it("changes with every leaf of the listing, one at a time, or is not offered: none is excused", async () => {
    const before = JSON.stringify(all(await groupsOf(FULL)));
    expect(JSON.stringify(all(await groupsOf(FULL)))).toBe(before);
    const outcomes: Record<string, number> = {};
    for (const path of leaves(FULL)) {
      const name = without(path);
      if (name === "dataset") {
        // Another dataset's is not given at all (D480).
        await expect(publishOf(put(FULL, path, { to: "plots" }) as Json)).rejects.toThrow("no listing: unknown");
        continue;
      }
      const found = TABLE.find((one) => one.path === name) ?? null;
      const old = path.reduce<unknown>((value, step) => (value as Record<string | number, unknown>)[step], FULL);
      const made = await publishOf(put(FULL, path, { to: ["session", "draft", "state"].includes(name) ? (name === "session" ? 4 : digest("d")) : another(found?.shape ?? null, old) }) as Json);
      const outcome = "why" in made ? made.why : JSON.stringify(all(made.groups)) === before ? `the same after ${path.join("/")}` : "shown";
      outcomes[outcome] = (outcomes[outcome] ?? 0) + 1;
      if (outcome !== "shown") {
        expect([name, outcome]).toEqual([name, { session: "not-held", draft: "not-held", total: "not-whole", withdrawn: "withdrawn" }[name]]);
      }
    }
    expect(outcomes["shown"]).toBeGreaterThan(40);
    expect(Object.keys(outcomes).filter((one) => one.startsWith("the same"))).toEqual([]);
  }, 60_000);

  it("changes, or is not offered, without each optional member of the listing", async () => {
    const before = JSON.stringify(all(await groupsOf(FULL)));
    const optional = TABLE.filter((one) => one.optional && one.path !== "changes.[].too_large" && !one.path.startsWith("next"));
    // The thirteen of a discard, and `disclosure`.
    expect(optional.map(({ path }) => path)).toContain("disclosure");
    expect(optional).toHaveLength(14);
    for (const { path } of optional) {
      const made = await publishOf(put(FULL, path.split(".").map((step) => (step === "[]" ? 0 : step)), null) as Json);
      expect("why" in made ? made.why : JSON.stringify(all(made.groups)) !== before, path).toBe(["cells", "statistics", "disclosure"].includes(path) ? "not-whole" : true);
    }
  }, 60_000);

  it("the session; what is hidden, before the changes; the changes, the flags, the proposals; the state it is sent with; and what it does, in this order and whole", async () => {
    const shown = all(await groupsOf(FULL));
    expect(shown.map(([role]) => role)).toEqual(["session", "disclosure", "changes", "flags", "accepted", "names", "consequence"]);
    expect([shown[0], ...shown.slice(3)]).toEqual([
      ["session", [["dataset", "orchard"], ["session", { number: "3" }], ["base", digest("a")], ["draft", digest("b")]]],
      ["flags", [["cells", "tab:trees"], ["statistics", "tab:plots"], ["report", "<differs>"], ["other", "<same>"]]],
      ["accepted", [["entry", [["number", { number: "41" }], ["descriptor", "col:trees.height"], ["pointer", "/label"]]]]],
      ["names", [["state", digest("c")]]],
      ["consequence", [["effect", "<publishes>"], ["effect", "<marks-accepted>"], ["effect", "<others-stale>"], ["effect", "<proposers-run>"], ["effect", "<not-undone>"], ["effect", "<publish-may-refuse>"], ["recorded-as", "Ada"]]],
    ]);
    // The changes and the flags are those a discard of the same listing shows, to the word.
    const discard = all(offered(prepareDiscard((await holding()).listing)).groups);
    expect(shown.filter(([role]) => ["session", "changes", "flags", "accepted"].includes(role))).toEqual(discard.filter(([role]) => role !== "consequence"));
    // Without one, it is said that none is marked accepted.
    expect(all(await groupsOf(listingOf())).at(-1)?.[1]).toContainEqual(["effect", "<marks-none>"]);
  });

  it("the changes, the accepted proposals and what `disclosure` names count together to the bound of one confirmation", async () => {
    const ids = (count: number): readonly string[] => Array.from({ length: count }, (_, index) => `tab:t${String(index)}`);
    const small = { descriptor: "t", pointer: "/x", happened: "removed" };
    const of = async (changes: number, accepted: number, over: Json): Promise<string> =>
      why(await publishOf(listingOf({ changes: Array.from({ length: changes }, () => small), accepted: Array.from({ length: accepted }, (_, index) => ({ id: index + 1, descriptor: "t", pointer: "/x" })), disclosure: disclosureOf(over) })));
    expect([await of(CHANGES_MAX, 0, {}), await of(CHANGES_MAX + 1, 0, {}), await of(CHANGES_MAX, 1, {})]).toEqual(["offered", "not-whole", "not-whole"]);
    for (const over of [
      { withheld: { on: ids(9), off: [] } },
      { withheld: { on: [], off: ids(9) } },
      { identifiers: { on: ids(9), off: [] } },
      { identifiers: { on: [], off: ids(9) } },
      { memberships: { on: ids(9), off: [] } },
      { memberships: { on: [], off: ids(9) } },
      { read_out: { on: ids(9), off: [] } },
      { read_out: { on: [], off: ids(9) } },
      { counting: ids(9) },
    ]) {
      expect([await of(CHANGES_MAX - 10, 1, over), await of(CHANGES_MAX - 9, 1, over)], Object.keys(over)[0]).toEqual(["offered", "not-whole"]);
    }
  }, 60_000);
});

describe("why a publish is not offered", () => {
  it("node, locked and not-held: a copy or a proxy; a session another holds, or at another draft", async () => {
    const { listing } = await holding();
    expect(why(preparePublish(listing))).toBe("offered");
    expect([why(preparePublish({ ...listing })), why(preparePublish(new Proxy(listing, {})))]).toEqual(["node", "node"]);
    for (const over of [{ session: 4 }, { draft: digest("e") }]) {
      expect(why(await publishOf(listingOf(over))), JSON.stringify(over)).toBe("not-held");
    }
    given.listing = () => reply(200, JSON.stringify(listingOf()));
    operator.forget();
    expect(why(preparePublish(listing))).toBe("locked");
    expect(why(preparePublish(await readListing(await readState())))).toBe("not-held");
  });

  it("withdrawn, more, no-change, and not-whole: what no reading of this draft changes", async () => {
    expect(why(await publishOf(listingOf({ withdrawn: true })))).toBe("withdrawn");
    expect(why(await publishOf(listingOf({ next: { state: digest("c"), start: 1 } })))).toBe("more");
    expect(why(await publishOf(listingOf({ total: 2 })))).toBe("not-whole");
    expect(why(await publishOf(listingOf({ changes: [{ descriptor: "t", pointer: "/x", happened: "changed", too_large: 7_000_000 }] })))).toBe("not-whole");
    // The draft is its base exactly where nothing is listed and no flag is set (D463): each alone is a change.
    expect(why(await publishOf(listingOf({ changes: [] })))).toBe("no-change");
    for (const over of [{ cells: ["tab:trees"] }, { statistics: ["tab:trees"] }, { report: true }, { other: true }]) {
      expect(why(await publishOf(listingOf({ changes: [], ...over }))), JSON.stringify(over)).toBe("offered");
    }
  });

  it("spent: a publish or a discard was sent from this reading; behind: a write to the dataset ended since", async () => {
    for (const [first, prepare] of [
      ["publish", preparePublish],
      ["discard", prepareDiscard],
    ] as const) {
      const { listing } = await holding();
      given[first] = () => reply(403, refusal("CSRF_REQUIRED"));
      await sendPrepared(offered(prepare(listing)));
      expect([why(preparePublish(listing)), why(prepareDiscard(listing))], first).toEqual(["spent", "spent"]);
    }
    const { listing } = await holding();
    await takeOver();
    expect(why(preparePublish(listing))).toBe("behind");
  });
});

describe("what is sent, and what became of it", () => {
  /** The bodies of the publishes sent while `run` runs. */
  async function bodies(run: () => Promise<unknown>): Promise<unknown[]> {
    const found: unknown[] = [];
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
      if (url.endsWith("/session/publish")) {
        found.push(JSON.parse(typeof init?.body === "string" ? init.body : "null"));
      }
      return real(url, init);
    });
    await run();
    vi.stubGlobal("fetch", real);
    return found;
  }

  it("the handle, the draft and the state that was shown, once; the release its answer gives is the fate's, and the session is no longer held", async () => {
    const { listing } = await holding();
    const made = offered(preparePublish(listing));
    let during: unknown = null;
    given.publish = () => {
      const [fate] = fates.live().slice(-1);
      during = fate !== undefined && "draft" in fate ? [fate.operation, readText(fate.draft), fate.state.kind] : null;
      return reply(200, publishedJson({ label: 7 }));
    };
    expect(await bodies(() => sendPrepared(made))).toEqual([{ handle: HANDLE, expected: SESSION.draft, state: digest("c") }]);
    expect(during).toEqual(["publish", SESSION.draft, "out"]);
    const fate = fates.live().at(-1);
    const released = fate?.state.kind === "done" ? fate.state.released : undefined;
    expect([isServerNumber(released?.label) ? textOf(released.label) : null, released === undefined ? null : readText(released.manifest)]).toEqual(["7", SESSION.draft]);
    expect(await sendPrepared(made)).toMatchObject({ kind: "unsent" });
    expect(why(preparePublish(await readListing(await readState())))).toBe("not-held");
    // A lock leaves its kind and what became of it alone: no manifest and no release.
    operator.forget();
    expect(fates.live()).toEqual([]);
    expect(fates.past().map((one) => [one.operation, one.state])).toEqual(expect.arrayContaining([["publish", "done"]]));
    expect(JSON.stringify(fates.past())).not.toMatch(/sha256|orchard|draft/u);
  });

  it("an answer of another session or manifest is unknown, and so is one of another dataset: never done", async () => {
    for (const over of [{ session: 4 }, { manifest: digest("9") }, { dataset: "meadow" }, { label: null }, { proposers: { release: null } }]) {
      const { listing } = await holding();
      given.publish = () => reply(200, publishedJson(over));
      await sendPrepared(offered(preparePublish(listing)));
      expect(fates.live().at(-1)?.state, JSON.stringify(over)).toEqual({ kind: "unknown" });
      operator.forget();
    }
  });

  it("a refusal ends the hold by CONFLICT and NO_SESSION alone, and is told so; every other leaves the session to this page", async () => {
    for (const [code, status, gone] of [
      ["CONFLICT", 409, true],
      ["NO_SESSION", 409, true],
      ["NO_CHANGE", 409, false],
      ["RELEASE_WITHDRAWN", 409, false],
      ["DATASET_BUSY", 409, false],
      ["INVALID_VALUE", 422, false],
      ["onco.CONFLICT", 422, false],
    ] as const) {
      const { listing } = await holding();
      given.publish = () => reply(status, refusal(code));
      await sendPrepared(offered(preparePublish(listing)));
      const state = fates.live().at(-1)?.state;
      expect([state?.kind, state?.kind === "refused" ? state.gone : null], code).toEqual(["refused", gone]);
      expect(why(preparePublish(await readListing(await readState()))), code).toBe(gone ? "not-held" : "offered");
      operator.forget();
    }
  });
});
