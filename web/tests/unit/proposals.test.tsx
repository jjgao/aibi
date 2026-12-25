/**
 * An open proposal (D462, R83), over every combination of what the server can send of one, written
 * here from the model (`QueueProposal`, `core/schema/curation.py`): whether it removes, its value (a
 * JSON `null` among them), whether its pointer names a field, its evidence, its staleness, whether the
 * open draft accepted it. The expected words are written out by hand, member by member.
 *
 * Mutants: `remove` read after the value (a `null` value read as a removal, a removal as JSON null); a
 * removal's value shown beside it; "the whole descriptor" for a field; stale or accepted dropped, or
 * swapped; no word for absent evidence; `proposed` left out; the proposer or the manifest left out.
 */
import { describe, expect, it } from "vitest";

import { Place, Proposal, type Proposed } from "../../src/operator/Proposals";
import { boxText } from "../../src/api/box";
import { bare, boxed, queueJson, said } from "./operator-support";
import { render } from "./render";

const RELEASE = `sha256:${"c".repeat(64)}`;

interface Sent {
  readonly remove: boolean;
  readonly value: null | string | boolean;
  readonly pointer: string;
  readonly evidence?: string;
  readonly stale: boolean;
  readonly accepted_in_draft: boolean;
}

const ALL: readonly Sent[] = [false, true].flatMap((remove) =>
  [null, "Places", false].flatMap((value) =>
    ["", "/definition"].flatMap((pointer) =>
      [undefined, "The README says so", ""].flatMap((evidence) =>
        [false, true].flatMap((stale) => [false, true].map((accepted): Sent => ({ remove, value, pointer, ...(evidence === undefined ? {} : { evidence }), stale, accepted_in_draft: accepted }))),
      ),
    ),
  ),
);

function proposal(sent: Sent): Proposed {
  const [found] = boxed("queue", queueJson({ proposals: [{ id: 41, descriptor: "sites", proposer: "agent:helper", at: "2026-01-01T00:00:11.000000Z", release: RELEASE, ...sent }] })).proposals;
  if (found === undefined) {
    throw new Error("no proposal");
  }
  return found;
}

/** What it would do, in words. */
function effect({ remove, value, pointer }: Sent): string {
  if (remove && value === null) {
    return pointer === "" ? "removes the whole descriptor" : "removes this field";
  }
  if (remove) {
    return "not shown: this proposal contradicts itself";
  }
  return `Value: ${typeof value === "string" ? `" ${value} "` : String(value)}`;
}

const expected = (sent: Sent): string =>
  [
    sent.pointer === "" ? "sites : the whole descriptor" : "sites : /definition",
    "proposed by agent:helper at 2026-01-01T00:00:11.000000Z · proposal 41",
    effect(sent),
    sent.evidence === undefined ? "Evidence: no evidence given" : `Evidence:${sent.evidence === "" ? "" : ` ${sent.evidence}`}`,
    `Made against the release ${RELEASE}${sent.stale ? " ; not made against the latest published release" : ""}`,
    ...(sent.accepted_in_draft ? ["accepted in the open draft, not published"] : []),
  ].join(" ");

describe("an open proposal", () => {
  it("R83: is shown as proposed, by whom, of what, with what it would do, its evidence, and whether it is stale or accepted, for every combination of them", async () => {
    expect.hasAssertions();
    const met = new Set<string>();
    for (const sent of ALL) {
      const page = await render(<Proposal value={proposal(sent)} />);
      expect(said(page.container), JSON.stringify(sent)).toBe(bare(expected(sent)));
      expect(page.container.querySelectorAll("button, input, a, form")).toHaveLength(0);
      met.add(page.words());
      page.unmount();
    }
    // Every combination reads apart from every other, but a removal that carries a value: which one it
    // carries is not shown, so the 48 of them read as 24.
    expect(ALL).toHaveLength(144);
    expect(met.size).toBe(144 - 24);
  });
});

describe("what an entry is of", () => {
  it("names a kind of the vocabulary in words, and shows one it does not know as data", async () => {
    for (const kind of ["dataset", "table", "column", "relationship", "coverage", "endpoint"]) {
      const page = await render(<Place kind={boxText(kind)} descriptor={boxText("d")} pointer={boxText("/x")} />);
      expect(page.words()).toBe(`${kind} d : /x`);
      expect(page.container.querySelectorAll("bdi")).toHaveLength(2);
      page.unmount();
    }
    const page = await render(<Place kind={boxText("Table")} descriptor={boxText("d")} pointer={boxText(" ")} />);
    expect(page.words()).toBe("kind not known to this page: Table d :");
    expect(page.container.querySelectorAll("bdi")).toHaveLength(3);
    page.unmount();
  });
});
