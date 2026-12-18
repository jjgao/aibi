/**
 * The generated corpora of R90f's library containers type-check (round 2 of #216, minor 1): a probe of `display-flow-iterables.ts` or of the generics'
 * (`display-flow-generics.ts`) that does not is a type `any` for the checker, and reads as another thing than the probe says (a header's declaration a probe
 * redeclares was one: `RV2 C07` was silent until it was found). The program is the app's own (`program.ts`), every group one file, as the rule's lint reads it.
 */
import { expect, it } from "vitest";

import { flowGroups } from "./display-flow-corpora";
import { layout } from "./display-flow-lint";
import { check } from "./program";

for (const name of ["r4-iterables", "r4-generics"]) {
  it(`every probe of ${name} type-checks`, () => {
    const group = flowGroups().find((candidate) => candidate.name === name);
    if (group === undefined) {
      throw new Error(`no group ${name}`);
    }
    const { text } = layout(group);
    const checked = check({ [group.file]: text });
    expect(checked.codes(group.file)).toEqual([]);
    expect(group.probes.length).toBeGreaterThan(100);
  });
}
