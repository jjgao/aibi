// @vitest-environment node
/**
 * R90f's row (D427, D429; owner 2b-1L2): `display/raw-flow`, the flow class of the display lint, linted THROUGH `eslint.config.mjs`
 * (the canary that the rule is wired) over the corpora of `tests/gates/display-flow-corpora.ts`: 4,934 probes (4,152 of R90f and the 782 of R90g's: the 734 of its slot corpus and 48 paren twins of the re-classed probes), hand-written data and
 * generators (the twins of every sink, the spread forms, the depth bound crossed with ten entry paths, the paren corpus, the ONCE
 * corpus, one probe for each expression row of `NODE_TABLE`). They are linted once, when `display-flow-run.ts` loads (about 17 s: the
 * unit project's 20 s is a test's, not a collection's), and this test holds what each came to: REFUSED with the reports it pins (a
 * probe that stops reporting cannot pass vacuously), ONCE reported once in all, ACCEPTED and
 * RESIDUAL (D419's stated gaps, each a probe) silent for `raw-flow`, REFUSED-BASE reported by R90's own rule and not by `raw-flow`.
 * Changing a RESIDUAL probe's class is a deliberate edit of what the rule leaves open (R90g closed the component slots: the 31 probes that were DEFERRED are REFUSED, and so is D06; the class is deleted).
 */
import { expect, it } from "vitest";

import { RULES } from "../../scripts/lint/display-flow.mjs";
import { COUNTS, flowProbes, PAREN, parenStats, ROW_PROBES, ROW_REASONS, ROW_TS, rowsTotal } from "../gates/display-flow-corpora";
import { wrong } from "../gates/display-flow-lint";
import { FLOW_RUN } from "../gates/display-flow-run";

it("R90f: raw-flow refuses a raw text that reaches a render slot other than at a JSX position, reports each once, and lets the controls and the stated gaps through", () => {
  expect.hasAssertions();
  expect(Object.keys(RULES)).toEqual(["raw-flow"]);
  expect(FLOW_RUN.fatal).toEqual([]);

  // The corpus is the reference's: its size, by class, and each probe once.
  const probes = flowProbes();
  const classes: Record<string, number> = {};
  for (const { probe } of probes) {
    classes[probe.expected] = (classes[probe.expected] ?? 0) + 1;
  }
  expect({ total: probes.length, ...classes }).toEqual(COUNTS);
  // Fifty probes repeat an earlier one of their group verbatim (ten of the reviewers' files, `rv-a2`, which two of them wrote, and their
  // four re-emissions each): kept, so that the corpus is the one the rule was signed off on, and counted, so that no other repeats.
  const codes = new Map<string, string>();
  let repeats = 0;
  for (const { group, probe } of probes) {
    const key = `${group.name}/${probe.id}`;
    repeats += codes.has(key) ? 1 : 0;
    expect(codes.get(key) ?? probe.code).toBe(probe.code);
    codes.set(key, probe.code);
  }
  expect(repeats).toBe(50);
  expect(FLOW_RUN.outcomes.length).toBe(probes.length);

  // The paren corpus re-emits 511 of the 804 REFUSED probes before it; the 273 with no raw token and the 10 that do not parse are counted.
  const paren = parenStats();
  expect({ refused: paren.refused, reemitted: paren.reemitted.length, noToken: paren.noToken.length, unparsable: paren.unparsable.length, probes: probes.filter(({ group }) => group.name.startsWith("paren-")).length }).toEqual(PAREN);
  // The ten that do not parse once rewritten (an id's first word, for each): two of the first review's holes, a reviewers' file twice, four of
  // the third review's, and the two rows whose probes are code of their own (a generator, a `.ts` file).
  expect(paren.unparsable.map((where) => where.split(" ")[0])).toEqual(["holes65/H18", "holes65/H44", "rv-a2/RV", "rv-a2/RV", "r3-pins/w09", "r3-pins/w10", "r3-pins/w11", "r3-pins/w12", "r3-rows/ROW", "r3-rows-ts/ROW"]);
  // The ten repeats above are REFUSED probes, counted in the 804 and, as one probe, once among the re-emitted.
  expect(paren.reemitted.length + paren.noToken.length + paren.unparsable.length + 10).toBe(paren.refused);

  // One probe for each expression row of `NODE_TABLE`, or a stated reason: a new expression row without either fails here.
  expect(rowsTotal()).toEqual({ missing: [], extra: [], both: [] });
  expect(Object.keys(ROW_REASONS)).toEqual(["ChainExpression", "ImportExpression", "JSXElement", "JSXFragment", "Literal", "PrivateIdentifier", "Super"]);
  expect(Object.values(ROW_REASONS).every((reason) => reason.length > 10)).toBe(true);
  expect(Object.keys(ROW_PROBES).length + 1 + Object.keys(ROW_REASONS).length).toBe(35);
  expect(ROW_TS).toBe("TSTypeAssertion");

  // Every probe came to its class.
  expect(FLOW_RUN.outcomes.flatMap((outcome) => wrong(outcome) ?? [])).toEqual([]);
});
