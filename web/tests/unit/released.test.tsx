/**
 * What the server says a publish made, in its notice (D479; row R102b), over every shape its answer can have.
 *
 * Mutants: the label or the manifest left out or cut; nothing said of the proposers read as that they recorded none; the
 * release they read taken for the one published; how many the server left out dropped, or the page's own count of what it
 * shows given; a skipped proposal's name shown as the page's words, or the server's words as data; a code left out.
 */
import { describe, expect, it } from "vitest";

import { fates, preparePublish, type Released as Release, sendPrepared } from "../../src/api/writes";
import { FOLLOW } from "../../src/operator/Paged";
import { Released, WORDS } from "../../src/operator/Released";
import { bare, press, reply, said, server } from "./operator-support";
import { render, type Rendered } from "./render";
import { answers, digest, holding, offered, publishedJson } from "./session-support";
import { operator } from "../../src/api/operator";

/** What a publish answered with this shows. */
async function released(over: Readonly<Record<string, unknown>>): Promise<Rendered> {
  const page = server();
  const given = answers(page);
  given.publish = () => reply(200, publishedJson(over));
  const { listing } = await holding();
  await sendPrepared(offered(preparePublish(listing)));
  const state = fates.live().at(-1)?.state;
  if (state?.kind !== "done" || state.released === undefined) {
    throw new Error(`not done: ${String(state?.kind)}`);
  }
  const release: Release = state.released;
  operator.forget();
  page.end();
  return render(<Released release={release} />);
}

const HEAD = bare(`${WORDS.published} @12. ${WORDS.manifest} ${digest("b")}`);
const skipped = (over: Readonly<Record<string, unknown>> = {}): Readonly<Record<string, unknown>> => ({ pack: "onco", descriptor: "col:trees.x", pointer: "/label", codes: ["UNKNOWN_COLUMN"], ...over });

describe("what a publish made", () => {
  it("R102b: the label, the manifest whole, and what the proposers did as the answer says it: not known where it says nothing, which is not that they recorded none", async () => {
    expect.hasAssertions();
    for (const [over, wanted] of [
      [{ proposers: undefined }, WORDS.unknown],
      [{ proposers: { release: null, proposals: [], skipped: [] } }, WORDS.none],
      [{ proposers: { release: digest("e"), proposals: [], skipped: [] } }, `${WORDS.read} ${digest("e")}. ${WORDS.noProposals} ${WORDS.noSkipped}`],
      [{ proposers: { release: digest("b"), proposals: [51, 52], skipped: [skipped()] } }, `${WORDS.read} ${digest("b")}. ${WORDS.proposals} 51 52 ${WORDS.noSkipped}`],
    ] as const) {
      const shown = await released({ label: 12, ...over });
      const words = said(shown.container);
      if ("proposers" in over && over.proposers !== undefined && over.proposers.skipped.length > 0) {
        expect(words).toBe(HEAD + bare(`${WORDS.read} ${digest("b")}. ${WORDS.proposals} 51 52 ${WORDS.skipped} onco: col:trees.x /label, ${WORDS.reasons} UNKNOWN_COLUMN`));
      } else {
        expect(words).toBe(HEAD + bare(wanted));
      }
      shown.unmount();
    }
  });

  it("a skipped proposal is data, but where the server's own words stand for a name; one without a descriptor says so", async () => {
    const hostile = "\u202eevil <b>x</b>";
    const shown = await released({
      proposers: {
        release: digest("b"),
        proposals: [],
        skipped: [skipped({ descriptor: hostile, pointer: undefined }), skipped({ descriptor: { text: "a name that is not shown" }, pointer: undefined, codes: [] }), { pack: "onco", codes: ["pack.FAILED", "LIMIT_EXCEEDED"] }],
      },
    });
    const [first, second, third] = [...shown.container.querySelectorAll(".skipped-proposal")];
    expect([first?.querySelector("b"), first?.textContent.includes("\u202e"), first?.querySelectorAll("bdi.data").length]).toEqual([null, false, 3]);
    expect(second?.textContent).toContain("a name that is not shown");
    // The server's words are not marked as data; the pack's name is.
    expect([...(second?.querySelectorAll("bdi.data") ?? [])].map((one) => one.textContent)).toEqual(["onco"]);
    expect(bare(third?.textContent ?? "")).toBe(bare(`onco: ${WORDS.noName}, ${WORDS.reasons} pack.FAILED LIMIT_EXCEEDED`));
    shown.unmount();
  });

  it("long lists are shown in steps, each with how many the server left out beside it, and no count of the page's", async () => {
    const shown = await released({
      proposers: { release: digest("b"), proposals: Array.from({ length: 45 }, (_, index) => 1_000 + index), proposals_truncated: 7, skipped: Array.from({ length: 21 }, (_, index) => skipped({ pointer: `/p${String(index)}` })), truncated: 3 },
    });
    const words = (): string => said(shown.container);
    expect([shown.container.querySelectorAll(".skipped-proposal").length, words().includes("1019"), words().includes("1020")]).toEqual([20, true, false]);
    expect(words().split(bare(FOLLOW)).length - 1).toBe(2);
    expect([...shown.container.querySelectorAll(".truncated")].map((one) => bare(one.textContent))).toEqual([bare(`${WORDS.leftOut} 7`), bare(`${WORDS.leftOut} 3`)]);
    await press(shown.container, "Show 20 more recorded proposals");
    await press(shown.container, "Show 20 more recorded proposals");
    expect([words().includes("1044"), words().split(bare(FOLLOW)).length - 1]).toEqual([true, 1]);
    expect(words()).not.toMatch(/45|21 /u);
    shown.unmount();
  });
});
