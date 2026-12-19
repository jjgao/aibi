/**
 * One shard of the flow rule's mutant gate (R90f): `display-flow-mutants-1.test.ts` to `-6.test.ts` each call `defineShard` once, at load.
 * The shard loads ONE lint program and runs the identity check over every probe there (top-level await, no hook: the load is the file's
 * collection), then registers ONE TEST PER MUTANT, so that vitest's 120 s limit (`vitest.config.ts`, never raised) is a single mutant's, about
 * 1 to 6 s, and not a shard's. A mutant's test:
 * - holds the identity check first (nothing counts while it fails);
 * - a mutant in `KILLS` is run over the groups of the probes it names, and every one of them must come to another verdict (or, marked, to
 *   another pin);
 * - a mutant in `SURVIVORS` is run over EVERY group, and no probe may come to another verdict;
 * - a mutant in neither fails (`display-flow-mutants-harness.test.ts` holds that the two tables name every mutant once).
 * An error thrown by the rule is a `crash` or a `harness` outcome and fails the test: it is never a kill.
 */
import { expect, it } from "vitest";

import { COUNTS, flowGroups } from "./display-flow-corpora";
import { KILLS, SURVIVORS } from "./display-flow-kills";
import { groupsOf, type Judgement, loadShard, mutantsOf, runMutant, SHARDS } from "./display-flow-mutants";

/** What a judgement says, for a failure's message. */
const told = (judgement: Judgement): string => {
  switch (judgement.kind) {
    case "aborted":
      return `aborted: the identity check does not hold: ${judgement.why}`;
    case "harness":
    case "crash":
      return `${judgement.kind}, never a kill: ${judgement.failure.name}: ${judgement.failure.message}`;
    case "killed":
      return `killed by ${[...judgement.by].map(([key, how]) => `${key} (${how})`).join("; ")}`;
    case "survived":
      return "survived";
  }
};

export async function defineShard(shard: number): Promise<void> {
  const loaded = await loadShard(shard);
  const mine = mutantsOf(shard);

  it(`shard ${String(shard + 1)} of ${String(SHARDS)}: the rule given the mutate option that mutates nothing gives the plain rule's reports on every probe`, () => {
    expect.hasAssertions();
    expect(loaded.identity.failed).toEqual([]);
    expect(loaded.identity.differences).toEqual([]);
    expect(loaded.identity.unmet).toEqual([]);
    expect(loaded.identity.compared).toBe(COUNTS.total);
  });

  for (const mutant of mine) {
    it(mutant, async () => {
      expect.hasAssertions();
      expect(loaded.identity.compared, "the identity check ran").toBe(COUNTS.total);
      expect([...loaded.identity.differences, ...loaded.identity.unmet, ...loaded.identity.failed], "the identity check holds").toEqual([]);
      const kill = KILLS[mutant];
      const survivor = SURVIVORS[mutant];
      expect(kill === undefined, `${mutant} is in KILLS or SURVIVORS, not both and not neither`).not.toBe(survivor === undefined);
      if (kill === undefined) {
        expect(told(await runMutant(loaded, mutant, flowGroups())), `${mutant} was to survive: ${survivor ?? ""}`).toBe("survived");
        return;
      }
      const verdicts = kill.verdict ?? [];
      const pins = kill.pin ?? [];
      const judgement = await runMutant(loaded, mutant, groupsOf([...verdicts, ...pins]), new Set(pins));
      expect(judgement.kind, `${mutant} was to be killed: ${told(judgement)}`).toBe("killed");
      if (judgement.kind === "killed") {
        const found = [...judgement.by];
        for (const key of verdicts) {
          expect(found, `${mutant}: ${key} was to come to another verdict`).toContainEqual([key, "verdict"]);
        }
        for (const key of pins) {
          expect(found, `${mutant}: ${key} was to come to another pin`).toContainEqual([key, "pin"]);
        }
      }
    });
  }
}
