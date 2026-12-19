/**
 * The mutant gate's own tests (R90f): that its tables are whole, and that its harness cannot be fooled by what it runs. The shards
 * (`display-flow-mutants-1.test.ts` to `-6.test.ts`) run the mutants; this file holds what they rely on:
 * - the mutants (96 of `FN`, 28 flips of an expression row of `NODE_TABLE` that their own probe kills) are each in exactly one of the six
 *   shards, and `KILLS` and `SURVIVORS` name each of them once, with probes that exist and are unique in the corpora;
 * - the seven expression rows with no probe are stated with their reasons, not run, and the 133 flips of a row that is no expression belong to the
 *   operator pass over the rule, which is not this gate's;
 * - a rule that breaks the option path (it reads nothing when given an option) makes the identity check FAIL, and a mutant it would then count
 *   killed is `aborted`, not killed;
 * - an error thrown by a mutant is its own outcome, `crash` (`TypeError`) or `harness` (`ReferenceError`), never a kill.
 */
import type { Rule } from "eslint";
import { expect, it } from "vitest";

import { NODE_TABLE } from "../../scripts/lint/display-visit.mjs";
import { MUTATIONS, ROW_MUTATIONS } from "../../scripts/lint/display-flow-mutations.mjs";
import { RULES } from "../../scripts/lint/display-flow.mjs";
import { flowGroups, flowProbes, ROW_PROBES, ROW_REASONS, ROW_TS } from "./display-flow-corpora";
import { KILLS, SURVIVORS } from "./display-flow-kills";
import { FN_MUTANTS, holds, IDENTITY, identityOf, judge, keyOf, known, lintRig, MUTANTS, mutantsOf, PLAIN, ROW_MUTANTS, rigOf, SHARDS, shardOf } from "./display-flow-mutants";

it("R90f: the mutants are the 96 of FN and the 28 flips of an expression row their probe kills, each in exactly one of six shards", () => {
  expect.hasAssertions();
  expect(SHARDS).toBe(6);
  expect(FN_MUTANTS.length).toBe(96);
  expect(Object.keys(MUTATIONS)).toEqual(FN_MUTANTS);
  expect(ROW_MUTANTS.length).toBe(28);
  expect(MUTANTS.length).toBe(124);
  expect(new Set(MUTANTS).size).toBe(MUTANTS.length);
  expect(MUTANTS.every(known)).toBe(true);
  expect(known(IDENTITY)).toBe(false);
  expect(IDENTITY in KILLS || IDENTITY in SURVIVORS).toBe(false);

  // Every mutant is in exactly one shard, and the shards together are the mutants.
  const dealt = Array.from({ length: SHARDS }, (_shard, index) => mutantsOf(index));
  expect(dealt.flat().sort()).toEqual([...MUTANTS].sort());
  for (const mutant of MUTANTS) {
    expect(dealt.filter((shard) => shard.includes(mutant)).length, mutant).toBe(1);
    expect(dealt[shardOf(mutant)]).toContain(mutant);
  }
  // The deal is even to within one mutant, so that no shard is the slow one by its count.
  const sizes = dealt.map((shard) => shard.length);
  expect(Math.max(...sizes) - Math.min(...sizes)).toBeLessThanOrEqual(1);
  expect(sizes).toEqual([21, 21, 21, 21, 20, 20]);
  // A survivor costs a pass over every probe (about 20 s) and a mutant that dies about a second: no shard has more than two survivors.
  const survivors = dealt.map((shard) => shard.filter((mutant) => mutant in SURVIVORS).length);
  expect(survivors).toEqual([2, 2, 2, 2, 2, 1]);
});

it("R90f: the flips of NODE_TABLE are the 28 of the expression rows with a probe, the 7 with no probe stated with a reason, and the others the operator pass's", () => {
  expect.hasAssertions();
  const expression = Object.keys(NODE_TABLE).filter((row) => NODE_TABLE[row] === "expression");
  expect(expression.length).toBe(35);
  expect(ROW_MUTANTS).toEqual([...Object.keys(ROW_PROBES), ROW_TS].map((row) => `row:${row}`));
  expect(ROW_MUTANTS.every((mutant) => mutant in ROW_MUTATIONS)).toBe(true);
  expect(Object.keys(ROW_REASONS)).toEqual(["ChainExpression", "ImportExpression", "JSXElement", "JSXFragment", "Literal", "PrivateIdentifier", "Super"]);
  expect([...ROW_MUTANTS.map((mutant) => mutant.slice(4)), ...Object.keys(ROW_REASONS)].sort()).toEqual([...expression].sort());
  // The flips of the other 133 rows are in `ROW_MUTATIONS` (the rule can run them) and in no shard.
  expect(Object.keys(ROW_MUTATIONS).length).toBe(Object.keys(NODE_TABLE).length);
  expect(Object.keys(NODE_TABLE).length - expression.length).toBe(133);
  expect(MUTANTS.filter((mutant) => mutant.startsWith("row:")).length).toBe(28);
});

it("R90f: KILLS and SURVIVORS name each mutant once, the 11 survivors each with a reason, and every probe KILLS names exists once in the corpora", () => {
  expect.hasAssertions();
  expect(Object.keys(KILLS).length).toBe(113);
  expect(Object.keys(SURVIVORS).length).toBe(11);
  expect(Object.keys(KILLS).filter((mutant) => mutant in SURVIVORS)).toEqual([]);
  expect([...Object.keys(KILLS), ...Object.keys(SURVIVORS)].sort()).toEqual([...MUTANTS].sort());
  expect(Object.keys(SURVIVORS).sort()).toEqual(
    [
      "property-skip-pkg-only",
      "slot-anyok",
      "slot-keepnull",
      "visit-pos-off:jsx-attribute-value",
      "visit-pos-off:label",
      "visit-pos-off:meta-property",
      "visit-pos-off:object-member",
      "visit-table:ChainExpression=no",
      "visit-table:JSXElement=no",
      "visit-table:JSXOpeningElement=expression",
      "visit-table:TSTypeReference=expression",
    ].sort(),
  );
  expect(Object.values(SURVIVORS).every((reason) => reason.length > 40)).toBe(true);
  // `param-exempt-from-only` is killed now (round 4, m1): the probe `pe3` is in the corpora and KILLS names it.
  expect(KILLS["param-exempt-from-only"]?.verdict).toEqual(["r3-pins/pe3 method parameter holding a slot"]);

  const counts = new Map<string, number>();
  const classes = new Map<string, string>();
  for (const { group, probe } of flowProbes()) {
    counts.set(keyOf(group.name, probe), (counts.get(keyOf(group.name, probe)) ?? 0) + 1);
    classes.set(keyOf(group.name, probe), probe.expected);
  }
  for (const [mutant, kill] of Object.entries(KILLS)) {
    const named = [...(kill.verdict ?? []), ...(kill.pin ?? [])];
    expect(named.length, mutant).toBeGreaterThan(0);
    for (const key of named) {
      expect(counts.get(key), `${mutant}: ${key} is one probe of the corpora`).toBe(1);
      expect(["RESIDUAL"], `${mutant}: ${key} is a probe the rule is held to`).not.toContain(classes.get(key));
    }
  }
  // A row's flip is killed by its own probe.
  for (const mutant of ROW_MUTANTS) {
    const row = mutant.slice(4);
    const own = [...(KILLS[mutant]?.verdict ?? []), ...(KILLS[mutant]?.pin ?? [])];
    expect(own.some((key) => key.endsWith(`/ROW ${row}`)), mutant).toBe(true);
  }
});

it("R90g: the component slots' mutants are each killed by a probe of the slot corpus or by the existing probes the entry names, and P2 and the tags are killed at a slot", () => {
  expect.hasAssertions();
  const slot = (mutant: string): readonly string[] => [...(KILLS[mutant]?.verdict ?? []), ...(KILLS[mutant]?.pin ?? [])].filter((key) => key.startsWith("r90g-"));
  // The six behaviours R90g adds to `FN`: the predicate off and always, each clause alone, the `tagReturns` read at a target, and a construct signature read as a class.
  for (const mutant of ["target-off", "target-always", "target-call-only", "target-construct-only", "component-read-off", "class-read-off"]) {
    expect(FN_MUTANTS, mutant).toContain(mutant);
    expect(mutant in KILLS, `${mutant} is killed`).toBe(true);
  }
  for (const mutant of ["target-off", "target-call-only", "target-construct-only", "component-read-off", "class-read-off"]) {
    expect(slot(mutant).length, `${mutant} is killed by a probe of the slot corpus`).toBeGreaterThanOrEqual(2);
  }
  // `target-always` reads a value at a type that is no target: since the branch adds its reading to the walk's (round 2 of PR 217's review) the walk's own edges stay, and it is killed by the two named probes of a package function
  // that returns `any` given where an element is returned (a package's result is the package's), which are probes of the slot corpus's named group, and by the stated residuals (S2, the derived generics), which are not held.
  expect(slot("target-always")).toEqual(["r90g-named/a package function that returns any, given where an element is returned", "r90g-named/a package function that returns any, assigned where an element is returned"]);
  // P2 is the existing `viaValue` seam: an own-children function at a slot, raw body or clean, is refused by it alone.
  expect(slot("value-off")).toEqual(["r90g-leaf:Component/Component fn raw own", "r90g-leaf:Component/Component fn clean own"]);
  // The tags' two behaviours, killed at a slot by a clean body (a count at the tags' own probes is not all that holds them).
  expect(slot("tag-lazy-off")).toEqual(["r90g-leaf:Component/Component lazy clean"]);
  expect(slot("tag-inner-off")).toEqual(["r90g-leaf:Component/Component memo clean"]);
});

/** A rule that behaves as the plain one but where it is given a name it is to throw for: a `TypeError`, or a `ReferenceError`. */
const throwing: Rule.RuleModule = {
  ...RULES["raw-flow"],
  create(context) {
    const named = (context.options[0] as { readonly mutate?: string } | undefined)?.mutate;
    if (named === "crashes") {
      throw new TypeError("a mutant read a member of undefined");
    }
    if (named === "unknown-name") {
      throw new ReferenceError("a name the harness lacks");
    }
    return RULES["raw-flow"].create(context);
  },
};

/** A rule whose option path is broken: given any option it reads nothing (a harness whose `mutate` never reaches the rule). */
const unread: Rule.RuleModule = {
  ...RULES["raw-flow"],
  create: (context) => (context.options.length > 0 ? {} : RULES["raw-flow"].create(context)),
};

/** Groups with REFUSED probes of every kind of position, small enough to run twice in a test. */
const SMALL = flowGroups().filter(({ name }) => ["open29", "pins", "failclosed"].includes(name));

it("R90f: an error a mutant throws is a crash or a harness error, never a kill, and the run's other outcomes are not counted either", async () => {
  expect.hasAssertions();
  const rig = await rigOf([PLAIN, IDENTITY, "crashes", "unknown-name", "slot-never"], throwing);
  const identity = await identityOf(rig, SMALL);
  expect(identity.compared).toBeGreaterThan(50);
  expect(holds(identity)).toBe(true);

  // `slot-never` reads no slot: it is killed here (REFUSED probes come to another verdict), the control that the same run is not mute.
  const control = judge(identity, "slot-never", await lintRig(rig, ["slot-never"], SMALL));
  expect(control.kind).toBe("killed");

  // A `TypeError` is a crash and a `ReferenceError` a harness error; neither is a kill, and a thrown error does not become one by what was read before it.
  const crash = judge(identity, "crashes", await lintRig(rig, ["crashes"], SMALL));
  expect(crash.kind).toBe("crash");
  expect(crash.kind === "crash" ? crash.failure.name : "").toBe("TypeError");
  const harness = judge(identity, "unknown-name", await lintRig(rig, ["unknown-name"], SMALL));
  expect(harness.kind).toBe("harness");
  expect(harness.kind === "harness" ? harness.failure.name : "").toBe("ReferenceError");
  // The rig is left as it was found: nothing is on after a run that threw.
  expect(rig.active.size).toBe(0);
  const after = judge(identity, "slot-never", await lintRig(rig, ["slot-never"], SMALL));
  expect(after.kind).toBe("killed");
});

it("R90f: with the option path broken the identity check FAILS, and a mutant the broken path would count killed is aborted", async () => {
  expect.hasAssertions();
  const rig = await rigOf([PLAIN, IDENTITY, "slot-always"], unread);
  const identity = await identityOf(rig, SMALL);
  // The option path's rule reads nothing where the plain rule refuses: the check fails, on the probes the plain rule refuses.
  expect(holds(identity)).toBe(false);
  expect(identity.differences.length).toBeGreaterThan(10);
  expect(identity.unmet).toEqual([]);

  const ran = await lintRig(rig, ["slot-always"], SMALL);
  // Were the check not held, every probe the plain rule refuses would come to another verdict, and the mutant would be counted killed.
  const naive = judge({ ...identity, differences: [] }, "slot-always", ran);
  expect(naive.kind).toBe("killed");
  // As the gate judges, with the check failing, nothing counts.
  const gated = judge(identity, "slot-always", ran);
  expect(gated.kind).toBe("aborted");
  // A run that compared nothing, or whose plain rule does not meet its probes, aborts as well.
  expect(holds({ ...identity, differences: [], compared: 0 })).toBe(false);
  expect(holds({ ...identity, differences: [], unmet: ["g/p: REFUSED but raw-flow is silent"] })).toBe(false);
  expect(judge({ ...identity, differences: [], failed: ["g: a parse error"] }, "slot-always", ran).kind).toBe("aborted");
});
