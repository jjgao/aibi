// @vitest-environment node
/**
 * R90g's row (D419, D429; owner 2b-1L3): `display/raw-flow` at the component slots. The test holds the component-target predicate
 * (`scripts/lint/display-slots.mjs`, imported by value) to a table of types that reads nothing of the rule's code
 * (`tests/gates/display-slots-table.ts`: what a component target is, and the ordinary types around it that must not be), and runs the slot corpus
 * through the linter, THROUGH `eslint.config.mjs` (`tests/gates/display-slots-corpus.ts`): the leaf kinds a component can be, each with a raw and a clean
 * body and its own `children` where it can, at eleven kinds of slot (eight, and three that take a `Context`); the positions R90f's walk reads, crossed with the slots; every type `react` and
 * `react-router` export with a call or construct signature, placed at the slot it compiles at (`display-slots-exports.ts`); and the named probes. Only a placement `tsc` accepts is a probe (every group's codes but an unused declaration are `[]`; the rejected ones are counted and asserted rejected). The expected
 * class of each is the table's closed form, which reads nothing of the rule's code (but for a `Context`'s slot, from R90f's behaviour: D429), so a class is held by an oracle of its own and not by the rule's own code. The merged values of round 2's review (MA1) are held by `tests/gates/display-slots-cross.test.ts`.
 *
 * The 31 probes R90f accepted by name (DEFERRED) are REFUSED now, with D06; the class is deleted. The stated residuals that stay are asserted by their
 * class: S2 and the 38 of the derived generics (the default lib's members, out of scope), and the one the lie is (a type that says an element is returned).
 */
import ts from "typescript";
import { expect, it } from "vitest";

import { FN, type Kit } from "../../scripts/lint/display-flow.mjs";
import { componentTarget, targetReturns } from "../../scripts/lint/display-slots.mjs";
import { flowProbes } from "../gates/display-flow-corpora";
import { wrong } from "../gates/display-flow-lint";
import { leafCases, POSITIONS, SLOT_FILE, SLOTS } from "../gates/display-slots-corpus";
import { EXPORTS, invalidExports } from "../gates/display-slots-exports";
import { CHECKED, CODES, ELEMENT_TYPE_AT_COMPONENT, FOUND, INVALID_CODES, SLOT_RUN, VALID_CODES } from "../gates/display-slots-run";
import { LEAF_KINDS, TARGETS } from "../gates/display-slots-table";
import { printedType } from "../gates/printed";

/** The kit the predicate reads (the rule's own, as `create` builds it: the checker, the sink's predicate, and `ReactElement`). */
function kitOf(): Kit {
  const { checker, program } = CHECKED;
  const file = program.getSourceFiles().find(({ fileName }) => /node_modules[\\/]@types[\\/]react[\\/]index\.d\.ts$/u.test(fileName));
  const module = file === undefined ? undefined : checker.getSymbolAtLocation(file);
  const element = module === undefined ? undefined : checker.getExportsOfModule(module).find(({ name }) => name === "ReactElement");
  if (element === undefined) {
    throw new Error("@types/react is not in the program");
  }
  const kit = { checker, program, react: { element: checker.getDeclaredTypeOfSymbol(element) } } as unknown as Kit;
  kit.slot = (type) => FN.slotOf(kit, type);
  return kit;
}

/** The type of each declared constant of the table, by its line. */
function typesOf(): readonly ts.Type[] {
  const source = CHECKED.source(SLOT_FILE);
  const found: ts.Type[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && /^t\d+$/u.test(node.name.text)) {
      found[Number(node.name.text.slice(1))] = CHECKED.checker.getTypeAtLocation(node.name);
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return found;
}

/** The 31 probes R90f accepted by name (DEFERRED, the component slots), by `group/id` (the first word of the id): REFUSED now. */
const RECLASSED = [
  "z-c-g/Z1", "z-c-g/Z2", "z-c-g/Z3", "z-c-g/Z3b", "z-c-g/Z7", "z-c-g/Z9", "z-c-g/Z10", "z-c-g/Z12", "z-c-g/C1", "z-c-g/C2", "z-c-g/C3", "z-c-g/G-FC", "z-c-g/G-ComponentType", "z-c-g/G-Suspense",
  "X-ctx/X3", "J-jsx/J11", "A-lazy/A1", "A-lazy/A2", "A-lazy/A2b", "A-lazy/A3", "A-lazy/A4", "A-lazy/A5", "A-lazy/A6", "A-lazy/A7", "A-lazy/A8", "A-lazy/A9", "A-lazy-fn/Z10b", "Q-ctx/Q1", "Q-ctx/Q2", "C-tags/C3", "C-tags/C4",
];

/** Everything the test reads, computed at collection: building the checker's programs and reading the corpus is the slow part, and a test has 5 s (the unit project's
 * default) while the other tests of the project run beside it. */
const FACTS = (() => {
  const kit = kitOf();
  const types = typesOf();
  const wronglyPredicated: string[] = [];
  for (const [index, { id, target }] of TARGETS.entries()) {
    const type = types[index] as ts.Type;
    if (componentTarget(kit, type) !== target || FN.componentTarget(kit, type) !== target) {
      wronglyPredicated.push(`${id}: ${String(!target)}, not ${String(target)}`);
    }
  }
  const returned = (id: string): readonly string[] => targetReturns(kit, types[TARGETS.findIndex((entry) => entry.id === id)] as ts.Type).map((type) => printedType(CHECKED.checker, type));
  const classes: Record<string, number> = {};
  for (const { probe } of SLOT_RUN.outcomes) {
    classes[probe.expected] = (classes[probe.expected] ?? 0) + 1;
  }
  const outcomes = (prefix: string): number => SLOT_RUN.outcomes.filter(({ group }) => group.startsWith(prefix)).length;
  const probes = flowProbes();
  const classOf = (group: string, id: string): string | undefined => probes.find((entry) => entry.group.name === group && entry.probe.id.startsWith(id))?.probe.expected;
  return {
    codes: CODES,
    // `tsc`'s codes (but an unused declaration) over every probe of the corpus: none, so every probe is a program that compiles; and over every placement the rule is NOT given: each has one.
    ill: [...VALID_CODES].flatMap(([key, codes]) => (codes.length > 0 ? [`${key}: ${codes.join(",")}`] : [])),
    wellTyped: [...INVALID_CODES].flatMap(([key, codes]) => (codes.length === 0 ? [key] : [])),
    invalid: { leaf: [...INVALID_CODES.keys()].filter((key) => key.startsWith("r90g-leaf") || key.startsWith("r90g-invalid:")).length, exports: invalidExports().length },
    elementTypeAtComponent: [...ELEMENT_TYPE_AT_COMPONENT.values()].filter((codes) => codes.length === 0).length,
    types: types.length,
    wronglyPredicated,
    returned: { renderProp: returned("render prop"), renderConstructor: returned("a render constructor"), errorConstructor: returned("Error constructor"), componentTypeOrNull: returned("ComponentType | null").length, undefined: returned("undefined") },
    shape: { leaf: outcomes("r90g-leaf:"), positions: outcomes("r90g-pos:"), exports: outcomes("r90g-exports"), named: outcomes("r90g-named") },
    wrong: SLOT_RUN.outcomes.flatMap((outcome) => wrong(outcome) ?? []),
    classes,
    reclassed: RECLASSED.filter((key) => new Map(probes.map(({ group, probe }) => [`${group.name}/${probe.id.split(" ")[0] ?? ""}`, probe.expected])).get(key) !== "REFUSED"),
    d06: classOf("opk", "D06"),
    s2: classOf("S-bind", "S2"),
    derived: probes.filter(({ group }) => group.name === "r5-derived-generics").map(({ probe }) => probe.expected),
    allClasses: new Set(probes.map(({ probe }) => probe.expected)),
  };
})();

it("R90g: a component target is a type with a call signature that returns a slot, or a construct signature whose instance renders one, and no ordinary class or default-lib member is; the slot corpus comes to the table's classes at every slot, position and export", () => {
  expect.hasAssertions();
  expect(FACTS.codes).toEqual([]);
  expect(FACTS.ill).toEqual([]);
  expect(FACTS.wellTyped).toEqual([]);
  expect(FACTS.elementTypeAtComponent).toBe(0);
  expect(FACTS.types).toBe(TARGETS.length);

  // The predicate is held to the table, and the rule's behaviour (`FN.componentTarget`) is the predicate: the one the mutant gate replaces.
  expect(FACTS.wronglyPredicated).toEqual([]);
  expect(TARGETS.filter(({ target }) => target).length).toBe(20);
  expect(TARGETS.filter(({ target }) => !target).length).toBe(19);
  expect(new Set(TARGETS.map(({ id }) => id)).size).toBe(TARGETS.length);

  // What the predicate reads against: each call signature's return, and an instance's `render` return, never a bare construct signature's instance.
  expect(FACTS.returned).toEqual({ renderProp: ["ReactNode"], renderConstructor: ["ReactNode"], errorConstructor: [], componentTypeOrNull: 2, undefined: [] });

  // The slot corpus: its shape (so that a kind or a position cannot be dropped), then each probe against its class, and no probe silent where the table says it is refused.
  expect(LEAF_KINDS.length).toBe(21);
  expect(Object.keys(SLOTS).length).toBe(11);
  expect(leafCases(LEAF_KINDS).length).toBe(44);
  expect(POSITIONS.length).toBe(11);
  // 44 leaf cases at 11 slots, less the 70 placements `tsc` rejects; 97 export placements, 70 of them rejected at every slot (counted here, written to no probe); the positions at the eight base slots.
  expect(FACTS.invalid).toEqual({ leaf: 70, exports: 70 });
  expect(FACTS.shape).toEqual({ leaf: 44 * 11 - FACTS.invalid.leaf, positions: POSITIONS.length * 2 * 8, exports: 97 - FACTS.invalid.exports, named: 117 });
  expect(SLOT_RUN.fatal).toEqual([]);
  expect(FACTS.wrong).toEqual([]);
  expect(FACTS.classes).toEqual({ REFUSED: 542, ACCEPTED: 181, RESIDUAL: 11 });

  // Every type `react` and `react-router` export with a signature is in the export table, and nothing else is: a new one fails here, to be placed and given its class.
  expect(FOUND.filter((name) => name.startsWith("react.")).length).toBe(54);
  expect(FOUND.filter((name) => name.startsWith("react-router.")).length).toBe(39);
  expect(FOUND.filter((name) => !(name in EXPORTS))).toEqual([]);
  expect(Object.keys(EXPORTS).filter((name) => !FOUND.includes(name))).toEqual([]);
  // The types that take a component are placed with both bodies and with a `ComponentType`, never with `any`.
  for (const name of ["react.LazyExoticComponent", "react.MemoExoticComponent"]) {
    expect((EXPORTS[name] ?? []).map(({ args, verdict }) => `${String(args)} ${verdict}`)).toEqual(["() => string REFUSED", "() => ReactElement ACCEPTED", "ComponentType REFUSED"]);
  }

  // The 31 probes of the component slots that R90f accepted by name are REFUSED, with D06; S2 and the derived generics stay RESIDUAL; no probe has the old class.
  expect(RECLASSED.length).toBe(31);
  expect(FACTS.reclassed).toEqual([]);
  expect(FACTS.d06).toBe("REFUSED");
  expect(FACTS.s2).toBe("RESIDUAL");
  expect(FACTS.derived).toEqual(Array.from({ length: 38 }, () => "RESIDUAL"));
  expect(FACTS.allClasses).toEqual(new Set(["REFUSED", "ONCE", "ACCEPTED", "RESIDUAL", "REFUSED-BASE"]));
});
