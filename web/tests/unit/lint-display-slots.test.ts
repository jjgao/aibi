// @vitest-environment node
/**
 * R90g's row (D419, D429; owner 2b-1L3): `display/raw-flow` at the component slots. The test holds the component-target predicate
 * (`scripts/lint/display-slots.mjs`, imported by value) to a table of types that reads nothing of the rule
 * (`tests/gates/display-slots-table.ts`: what a component target is, and the ordinary types around it that must not be), and runs the slot
 * corpus through the linter, THROUGH `eslint.config.mjs` (`tests/gates/display-slots-corpus.ts`), with the expected class of each probe from the
 * table's closed form.
 */
import ts from "typescript";
import { expect, it } from "vitest";

import { FN, type Kit } from "../../scripts/lint/display-flow.mjs";
import { componentTarget, targetReturns } from "../../scripts/lint/display-slots.mjs";
import { leafGroups, SLOT_FILE } from "../gates/display-slots-corpus";
import { lintFlow, wrong } from "../gates/display-flow-lint";
import { LEAF_KINDS, TARGETS } from "../gates/display-slots-table";
import { check } from "../gates/program";

const HEADER = [
  'import type { ComponentClass, ComponentType, Context, ElementType, ExoticComponent, FC, LazyExoticComponent, ReactElement, ReactNode } from "react";',
  'import { Component } from "react";',
  'import type { RouteObject } from "react-router";',
].join("\n");

/** The program of the target table: one `declare const` for each type, on a line of its own. */
const CHECKED = check({ [SLOT_FILE]: `${HEADER}\n${TARGETS.map(({ type }, index) => `declare const t${String(index)}: ${type};`).join("\n")}\n` });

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

const SLOT_RUN = await lintFlow({}, leafGroups(["fn"]));

it("R90g: a component target is a type with a call signature that returns a slot, or a construct signature whose instance renders one, and no ordinary class or default-lib member is; the slot corpus comes to the table's classes", () => {
  expect.hasAssertions();
  expect(CHECKED.codes(SLOT_FILE)).toEqual([]);
  const kit = kitOf();
  const types = typesOf();
  expect(types.length).toBe(TARGETS.length);

  // The predicate is held to the table, and the rule's behaviour (`FN.componentTarget`) is the predicate: the one the mutant gate replaces.
  const wrongly: string[] = [];
  for (const [index, { id, target }] of TARGETS.entries()) {
    const type = types[index] as ts.Type;
    if (componentTarget(kit, type) !== target || FN.componentTarget(kit, type) !== target) {
      wrongly.push(`${id}: ${String(!target)}, not ${String(target)}`);
    }
  }
  expect(wrongly).toEqual([]);
  expect(TARGETS.filter(({ target }) => target).length).toBe(15);
  expect(TARGETS.filter(({ target }) => !target).length).toBe(19);
  expect(new Set(TARGETS.map(({ id }) => id)).size).toBe(TARGETS.length);

  // What the predicate reads against: each call signature's return, and an instance's `render` return, never a bare construct signature's instance.
  const returned = (id: string): readonly string[] => targetReturns(kit, types[TARGETS.findIndex((entry) => entry.id === id)] as ts.Type).map((type) => CHECKED.checker.typeToString(type));
  expect(returned("render prop")).toEqual(["ReactNode"]);
  expect(returned("a render constructor")).toEqual(["ReactNode"]);
  expect(returned("Error constructor")).toEqual([]);
  expect(returned("ComponentType | null").length).toBe(2);
  expect(returned("undefined")).toEqual([]);

  // The slot corpus (the app function at every kind of slot: its verdict is the same before and after the rule reads a component value, so it holds
  // at this row's first step; the rest of the table's kinds are read once the rule does) comes to the closed form of the table.
  expect(LEAF_KINDS.length).toBe(20);
  expect(SLOT_RUN.fatal).toEqual([]);
  expect(SLOT_RUN.outcomes.length).toBe(32);
  expect(SLOT_RUN.outcomes.flatMap((outcome) => wrong(outcome) ?? [])).toEqual([]);
});
