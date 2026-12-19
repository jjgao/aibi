/**
 * The run of the slot corpus (R90g, `display-slots-corpus.ts`) and the programs `tests/unit/lint-display-slots.test.ts` reads, built at load, as `display-flow-run.ts` does the
 * rest: one ESLint run through `eslint.config.mjs` over every group, the checker's program of the table of target types (and its diagnostics: the table's types are well formed), and the
 * types `react` and `react-router` export with a signature. The test imports them statically, so the work is the file's collection, not the test's time (a test has 5 s).
 */
import ts from "typescript";

import type { Group } from "./display-flow-types";
import { layout, lintFlow } from "./display-flow-lint";
import { leafGroups, SLOT_FILE, slotGroups } from "./display-slots-corpus";
import { EXPORT_FILE, EXPORT_HEADER, EXPORT_SLOTS, exportCandidates, invalidExports, SLOT_OF } from "./display-slots-exports";
import { TARGETS } from "./display-slots-table";
import { check } from "./program";

export const SLOT_RUN = await lintFlow({}, slotGroups());

const HEADER = [
  'import type { ComponentClass, ComponentType, Context, ElementType, ExoticComponent, FC, LazyExoticComponent, ReactElement, ReactNode } from "react";',
  'import { Component } from "react";',
  'import type { RouteObject } from "react-router";',
].join("\n");

/** The program of the target table: one `declare const` for each type, on a line of its own. */
export const CHECKED = check({ [SLOT_FILE]: `${HEADER}\n${TARGETS.map(({ type }, index) => `declare const t${String(index)}: ${type};`).join("\n")}\n` });

export const CODES = CHECKED.codes(SLOT_FILE);

/** The types a package exports with a call or construct signature, found through the checker (an interface, a type alias or a class, or a union of which a member has one). */
function exportsOf(): readonly string[] {
  const checked = check({ [SLOT_FILE]: 'import type * as R from "react";\nimport type * as RR from "react-router";\nexport type Placed = R.ReactNode | RR.RouteObject;\n' });
  const names: string[] = [];
  for (const statement of checked.source(SLOT_FILE).statements) {
    if (!(ts.isImportDeclaration(statement) && ts.isStringLiteral(statement.moduleSpecifier))) {
      continue;
    }
    const pkg = statement.moduleSpecifier.text;
    const module = checked.checker.getSymbolAtLocation(statement.moduleSpecifier);
    if (module === undefined) {
      throw new Error(`${pkg} is not in the program`);
    }
    for (const exported of checked.checker.getExportsOfModule(module)) {
      const symbol = (exported.flags & ts.SymbolFlags.Alias) !== 0 ? checked.checker.getAliasedSymbol(exported) : exported;
      if ((symbol.flags & (ts.SymbolFlags.Interface | ts.SymbolFlags.TypeAlias | ts.SymbolFlags.Class)) === 0) {
        continue;
      }
      const type = checked.checker.getDeclaredTypeOfSymbol(symbol);
      if ((type.isUnion() ? type.types : [type]).some((member) => member.getCallSignatures().length > 0 || member.getConstructSignatures().length > 0)) {
        names.push(`${pkg}.${exported.name}`); // the name it is exported under (`unstable_DecodeActionFunction`), which is the one `RR.<name>` resolves
      }
    }
  }
  return names;
}

/** The types the packages export with a signature, found at collection: building a program is the slow part of the test (a test has 5 s). */
export const FOUND = exportsOf();


// ---- what `tsc` says of every placement (round 1 of PR 217's review, M1): a probe of the rule is a program that compiles

/** "Declared and never read": a probe's declarations need not all be used (`program.ts`'s own list). */
const UNUSED = new Set([6133, 6192, 6196, 6198, 6199, 6205]);

/** The codes `tsc` gives each probe of each group (but an unused declaration), by `group/probe id`: the groups are one program, each its own file (a probe file's names are its own). */
export function diagnose(groups: readonly Group[]): ReadonlyMap<string, readonly number[]> {
  const files = groups.map((group, index) => ({ group, file: `src/catalogue/probe-diag-${String(index)}.tsx`, laid: layout(group) }));
  const checked = check(Object.fromEntries(files.map(({ file, laid }) => [file, laid.text])));
  const found = new Map<string, readonly number[]>();
  for (const { group, file, laid } of files) {
    const source = checked.source(file);
    const byLine = new Map<number, number[]>();
    for (const diagnostic of checked.diagnostics(file)) {
      if (!UNUSED.has(diagnostic.code)) {
        const line = source.getLineAndCharacterOfPosition(diagnostic.start ?? 0).line + 1;
        byLine.set(line, [...(byLine.get(line) ?? []), diagnostic.code]);
      }
    }
    for (const [probe, start, end] of laid.ranges) {
      found.set(`${group.name}/${probe.id}`, Array.from({ length: end - start + 1 }, (_, offset) => byLine.get(start + offset) ?? []).flat());
    }
  }
  return found;
}

/** The probes of the rule: every one compiles (`[]`). */
export const VALID_CODES = diagnose(slotGroups());

/** The placements the rule is not given, because `tsc` rejects them: the grid's (`leafGroups(…, "invalid")`) and the exports' at every slot they might be written at (one group for each slot). */
const INVALID_GROUPS: readonly Group[] = [
  ...leafGroups(undefined, undefined, "invalid").filter((group) => group.probes.length > 0),
  ...EXPORT_SLOTS.map((slot) => ({
    name: `r90g-invalid-exports:${slot}`,
    file: EXPORT_FILE,
    header: EXPORT_HEADER,
    bare: false,
    probes: invalidExports().map(({ id, codes }) => ({ id, code: codes[EXPORT_SLOTS.indexOf(slot)] as string, expected: "ACCEPTED" as const, why: "invalid" })),
  })),
];
export const INVALID_CODES = diagnose(INVALID_GROUPS);

/** The first slot of `EXPORT_SLOTS` at which a placement written at another is rejected: a placement of `SLOT_OF` at "element type" must fail as a route's `Component`. */
export const ELEMENT_TYPE_AT_COMPONENT = diagnose([
  {
    name: "r90g-export-candidates",
    file: EXPORT_FILE,
    header: EXPORT_HEADER,
    bare: false,
    probes: exportCandidates()
      .filter(({ id, slot }) => slot === "Component" && SLOT_OF[id] === "element type")
      .map(({ id, code }) => ({ id, code, expected: "ACCEPTED" as const, why: "candidate" })),
  },
]);
