// @vitest-environment node
/**
 * The class test of R90g's component reading (PR 217's review, rounds 2 and 3: MA1 and MA2, a merged value read by only one of its readings). An oracle that is independent of the rule's own
 * reasoning, in three parts, over ONE run of the corpus with the component reading off and ONE with it on (the run is the test's time):
 *
 * 1. MONOTONE. The rule with the component reading off (`mutate: "component-read-off"`: R90f's walk alone) and with it on are run over the whole corpus (`flowGroups()`: the slot corpus and the
 *    paren twins too), the cross and the enumerated domain: no probe refused with it off is accepted with it on, and none is reported fewer times: R90g only ADDS reads. A branch that returns
 *    (dropping the walk's other edges), or a reading that replaces another, fails here whatever the probe.
 * 2. THE ENUMERATED DOMAIN (`display-slots-enum.ts`, round 3, MA2), which holds the MERGED reading. Every callable export of `react` and `react-router`, every callable global of the default lib and
 *    the result of `.bind` of each (391 parts) is crossed with a lazy and a memo of a clean and of a raw inner type, and written as a DECLARED intersection, an interface that extends both, and
 *    a tag: no `Object.assign`, no generic and no call, so no argument flow reads a part, and the test asserts that the refusal sits at the slot or the tag itself (every report is on the line of
 *    the use, at the identifier handed there or at the tag). The class is a closed form derived from each part's declared return and construct signature by the checker, and not by the rule's reasoning: the closed form
 *    shares with the rule one thing, the identity of React's `ExoticComponent` and `ForwardRefExoticComponent` declarations (a signature is a wrapper's own, a type a `forwardRef`'s, by the declaration its parent is,
 *    in `@types/react`). Where that identity could be wrong the test holds it to something else: for a value export of a package, `wrapper-own` and `forwarded` are held to React's run time (`typeof` of the export, and
 *    the `$$typeof` of an object: what React dispatches on, no declaration read); and six parts mix an inherited signature with one of their own, or share its name (an app's `interface ExoticComponent`), so a
 *    closed form that took a part as wrapper-own on SOME inherited signature, or by a name, is told apart.
 * 3. THE CROSS (`display-slots-cross.ts`), written with `Object.assign`, which holds the merged reading only where no argument flow does: `Object.assign<T, U>(t: T, u: U)` makes each part's own
 *    type a parameter type, so a part that is itself a component target (a lazy, a memo, a `forwardRef`, `String`) is refused at the argument whatever the merged value's reading (round 3 measured
 *    188 of the head's merged refusals there). The cross holds the app functions, `Outlet`, a class, the objects held and the tag placements; the merged reading of a package's or the lib's
 *    function is the enumerated domain's. Its class is a closed form too (refused if any part is raw, a class or says only `ReactNode`; accepted only where every part is clean).
 *
 * Only the placements `tsc` accepts are probes (the others are counted, asserted rejected, and linted by nothing), as in the slot corpus.
 */
import { expect, it } from "vitest";

import { flowGroups } from "./display-flow-corpora";
import { layout, lintFlow, wrong } from "./display-flow-lint";
import type { Group } from "./display-flow-types";
import { CROSS_BASES, CROSS_PARTS, CROSS_TARGETS, crossGroups } from "./display-slots-cross";
import { diagnose } from "./display-slots-diagnose";
import { disagreements, enumGroups, OVER_REFUSED, parts, WRAPPERS } from "./display-slots-enum";

/** The placements, each with the codes `tsc` gives it: the probes are those with none. */
const compiling = (all: readonly Group[]): readonly Group[] => {
  const codes = diagnose(all);
  return all.map((group) => ({ ...group, probes: group.probes.filter(({ id }) => (codes.get(`${group.name}/${id}`) ?? [1]).length === 0) }));
};
const ALL = crossGroups();
const PROBES = compiling(ALL);
const DOMAIN = parts();
const ENUM_ALL = enumGroups(DOMAIN);
const ENUM = compiling(ENUM_ALL);
const count = (groups: readonly Group[]): number => groups.reduce((sum, group) => sum + group.probes.length, 0);

it("R90g: the component reading only adds reads to R90f's walk (no probe refused without it is accepted with it, or reported fewer times), and the enumerated domain and the cross of merged values come to their closed forms", async () => {
  expect.hasAssertions();
  const groups = [...flowGroups(), ...PROBES, ...ENUM];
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
  expect(cross.length).toBe(count(PROBES));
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
  // The enumerated domain: every callable of the packages and the default lib, with a lazy and a memo of both bodies, written three ways, held to the closed form of the declared types.
  const enumerated = on.outcomes.filter(({ group }) => group.startsWith("r90g-enum:"));
  expect(enumerated.flatMap((outcome) => wrong(outcome) ?? [])).toEqual([]);
  expect(enumerated.length).toBe(count(ENUM));
  // The closed form's wrapper-own and forwarded for a value export agree with React's run time.
  expect(disagreements(DOMAIN)).toEqual([]);
  // NO ARGUMENT FLOW: every placement is a declared type and a use, so a refusal sits at the slot or the tag itself: each `raw-flow` report is on the line of the use, at the identifier handed to the slot or at the tag.
  const lines = new Map(ENUM.flatMap((group) => layout(group).ranges.map(([probe, , end]) => [`${group.name}/${probe.id}`, end] as const)));
  const misplaced = enumerated.flatMap(({ group, probe, reports }) =>
    reports.filter(({ rule, line, text }) => rule === "raw-flow" && !(line === lines.get(`${group}/${probe.id}`) && /^(FLOW: Identifier |TAG: )/u.test(text))).map(({ line, text }) => `${group}/${probe.id}: ${String(line)} ${text.slice(0, 60)}`),
  );
  expect(misplaced).toEqual([]);
  // The shape: the parts by where they come from and by kind (a kind is the closed form's reading of the declared type), 14 components that take `children` left to R90f's P2, and the placements tsc accepts.
  const tally = (key: (part: (typeof DOMAIN)[number]) => string): Record<string, number> => DOMAIN.reduce<Record<string, number>>((found, part) => ({ ...found, [key(part)]: (found[key(part)] ?? 0) + 1 }), {});
  expect(tally((part) => part.origin)).toEqual({ react: 41, "react-router": 131, lib: 70, bound: 52, type: 97 });
  expect(tally((part) => part.kind)).toEqual({ clean: 229, text: 93, "wrapper-own": 22, class: 28, children: 14, forwarded: 5 });
  expect({ placed: count(ENUM_ALL), compiled: count(ENUM), refused: enumerated.filter(({ probe }) => probe.expected === "REFUSED").length, accepted: enumerated.filter(({ probe }) => probe.expected === "ACCEPTED").length }).toEqual({ placed: 4524, compiled: 4462, refused: 2985, accepted: 1477 });
  // A part of each origin and each form is accepted and refused (the domain is not vacuous), and the stated over-refusals are refused as their kind says they are not.
  for (const origin of ["react", "react-router", "lib", "bound", "type"] as const) {
    const ids = new Set(DOMAIN.filter((part) => part.origin === origin).map(({ id }) => id));
    const placed = enumerated.filter(({ probe }) => ids.has(probe.id.split(" & ")[0] ?? ""));
    expect(placed.some(({ probe }) => probe.expected === "ACCEPTED"), origin).toBe(true);
    expect(placed.some(({ probe }) => probe.expected === "REFUSED"), origin).toBe(true);
  }
  for (const id of Object.keys(OVER_REFUSED)) {
    expect(DOMAIN.find((part) => part.id === id)?.kind, id).toBe("clean");
  }
  expect(WRAPPERS.length).toBe(4);
  // Every target has probes of both classes (a target none of whose placements compile with a clean value would hold nothing).
  for (const group of PROBES) {
    expect(group.probes.some(({ expected }) => expected === "ACCEPTED"), group.name).toBe(true);
    expect(group.probes.some(({ expected }) => expected === "REFUSED"), group.name).toBe(true);
  }
}, 900_000);
