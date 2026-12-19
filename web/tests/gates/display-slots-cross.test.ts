// @vitest-environment node
/**
 * The class test of R90g's component reading (PR 217's review, round 2, MA1: a merged value read by only one of its readings; the branch's early `return` dropped the property, index, yield and library edges
 * of the walk, and `tagReturns` read the first reading a member matched). An oracle that is independent of the rule's own reasoning, in two parts:
 *
 * 1. MONOTONE. The rule with the component reading off (`mutate: "component-read-off"`: R90f's walk alone) and with it on are run over the whole corpus (`flowGroups()`, the slot corpus and the cross below):
 *    no probe refused with it off is accepted with it on, and none is reported fewer times: R90g only ADDS reads. A branch that returns (dropping the walk's other edges), or a reading that replaces
 *    another, fails here whatever the probe.
 * 2. THE CROSS (`display-slots-cross.ts`). A component target whose extra member is of each kind a target can have (none, a node, a component, a render function, an index signature), and a tag, given a lazy, a memo, a
 *    `forwardRef`, a package function, an app function or a class, merged by `Object.assign` with nothing, an app function, a class, a lazy, a memo or an object holding text: the class is the closed form
 *    (refused if any part is raw, a class or says only `ReactNode`; accepted only where every part is clean), which reads nothing of the rule. Only the placements `tsc` accepts are probes.
 */
import { expect, it } from "vitest";

import { flowGroups } from "./display-flow-corpora";
import { lintFlow, wrong } from "./display-flow-lint";
import type { Group } from "./display-flow-types";
import { CROSS_BASES, CROSS_PARTS, CROSS_TARGETS, crossGroups } from "./display-slots-cross";
import { diagnose } from "./display-slots-diagnose";

/** The cross's placements, each with the codes `tsc` gives it: the probes are those with none. */
const ALL = crossGroups();
const CODES = diagnose(ALL);
const PROBES: readonly Group[] = ALL.map((group) => ({ ...group, probes: group.probes.filter(({ id }) => (CODES.get(`${group.name}/${id}`) ?? [1]).length === 0) }));

it("R90g: the component reading only adds reads to R90f's walk (no probe refused without it is accepted with it, or reported fewer times), and the cross of merged values comes to its closed form", async () => {
  expect.hasAssertions();
  const groups = [...flowGroups(), ...PROBES];
  const off = await lintFlow({ mutate: "component-read-off" }, groups);
  const on = await lintFlow({}, groups);
  expect(off.fatal).toEqual([]);
  expect(on.fatal).toEqual([]);
  expect(on.outcomes.length).toBe(off.outcomes.length);
  const flowOf = (reports: readonly { readonly rule: string }[]): number => reports.filter(({ rule }) => rule === "raw-flow").length;
  const fewer = on.outcomes.flatMap(({ group, probe, reports }, index) => {
    const before = flowOf((off.outcomes[index] ?? { reports: [] }).reports);
    const after = flowOf(reports);
    return after < before ? [`${group}/${probe.id}: ${String(before)} then ${String(after)}`] : [];
  });
  expect(fewer).toEqual([]);

  // The cross: every placement tsc accepts is held to the closed form, under the rule.
  const cross = on.outcomes.filter(({ group }) => group.startsWith("r90g-cross:"));
  expect(cross.flatMap((outcome) => wrong(outcome) ?? [])).toEqual([]);
  // The shape: 5 targets and a tag, of 10 values merged with 10 parts, and how many of them tsc accepts (a placement it rejects is no probe: counted, written to no probe), pinned by what it said.
  expect(CROSS_TARGETS.length * CROSS_BASES.length * CROSS_PARTS.length).toBe(600);
  expect(cross.length).toBe(PROBES.reduce((sum, group) => sum + group.probes.length, 0));
  const byTarget = Object.fromEntries(PROBES.map(({ name, probes }) => [name, `${String(probes.filter(({ expected }) => expected === "REFUSED").length)} refused, ${String(probes.filter(({ expected }) => expected === "ACCEPTED").length)} accepted`]));
  expect(byTarget).toEqual({
    "r90g-cross:no extra member": "76 refused, 24 accepted",
    "r90g-cross:a ReactNode member": "80 refused, 20 accepted",
    "r90g-cross:a component member": "80 refused, 20 accepted",
    "r90g-cross:a render function member": "80 refused, 20 accepted",
    "r90g-cross:an index signature": "16 refused, 4 accepted",
    "r90g-cross:a tag": "76 refused, 24 accepted",
  });
  expect({ placed: cross.length, rejected: CROSS_TARGETS.length * CROSS_BASES.length * CROSS_PARTS.length - cross.length }).toEqual({ placed: 520, rejected: 80 });
  expect([...diagnose(PROBES).values()].filter((codes) => codes.length > 0)).toEqual([]);
  // Every target has probes of both classes (a target none of whose placements compile with a clean value would hold nothing).
  for (const group of PROBES) {
    expect(group.probes.some(({ expected }) => expected === "ACCEPTED"), group.name).toBe(true);
    expect(group.probes.some(({ expected }) => expected === "REFUSED"), group.name).toBe(true);
  }
}, 900_000);
