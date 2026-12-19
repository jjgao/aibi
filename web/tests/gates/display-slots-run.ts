/**
 * The run of the slot corpus (R90g, `display-slots-corpus.ts`) and the programs `tests/unit/lint-display-slots.test.ts` reads, built at load, as `display-flow-run.ts` does the
 * rest: one ESLint run through `eslint.config.mjs` over every group, the checker's program of the table of target types (and its diagnostics: the table's types are well formed), and the
 * types `react` and `react-router` export with a signature. The test imports them statically, so the work is the file's collection, not the test's time (a test has 5 s).
 */
import ts from "typescript";

import { lintFlow } from "./display-flow-lint";
import { SLOT_FILE, slotGroups } from "./display-slots-corpus";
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
        names.push(`${pkg}.${symbol.name}`);
      }
    }
  }
  return names;
}

/** The types the packages export with a signature, found at collection: building a program is the slow part of the test (a test has 5 s). */
export const FOUND = exportsOf();

