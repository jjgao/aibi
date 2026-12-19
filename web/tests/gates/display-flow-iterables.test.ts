/**
 * The generated corpora of R90f's library containers type-check (round 2 of #216, minor 1): a probe of `display-flow-iterables.ts`, of the generics'
 * (`display-flow-generics.ts`) or of the derived generics' (`display-flow-derived.ts`, round 3) that does not is a type `any` for the checker, and reads as another thing
 * than the probe says (a header's declaration a probe redeclares was one: `RV2 C07` was silent until it was found). The program is the app's own (`program.ts`), every group one
 * file, as the rule's lint reads it. The derived group is all RESIDUAL (M3: accepted where it should be refused), and its probes are 38.
 */
import { expect, it } from "vitest";

import { flowGroups } from "./display-flow-corpora";
import { layout } from "./display-flow-lint";
import { check } from "./program";

for (const [name, least] of [
  ["r4-iterables", 100],
  ["r4-generics", 100],
  ["r5-derived-generics", 38],
  ["r5-reviewed", 12],
] as const) {
  it(`every probe of ${name} type-checks`, () => {
    const group = flowGroups().find((candidate) => candidate.name === name);
    if (group === undefined) {
      throw new Error(`no group ${name}`);
    }
    const { text } = layout(group);
    const checked = check({ [group.file]: text });
    expect(checked.codes(group.file)).toEqual([]);
    expect(group.probes.length).toBeGreaterThanOrEqual(least);
  });
}

it("the derived generics are the 38 probes of M3, every one a stated residual (accepted today, to be refused)", () => {
  const group = flowGroups().find((candidate) => candidate.name === "r5-derived-generics");
  expect(group?.probes.length).toBe(38);
  expect(group?.probes.every((probe) => probe.expected === "RESIDUAL")).toBe(true);
  expect(new Set(group?.probes.map((probe) => probe.id)).size).toBe(38);
});
