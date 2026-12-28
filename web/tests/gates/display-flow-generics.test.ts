/**
 * The class test of R90f's library generics (round 2 of #216, M2; the data is `display-flow-generics.ts`): the generics the checker finds, not the ones the rule was written
 * against. Round 1's M1 found a raw text reaching the router's `element` through a `Map`, a `Set` and a generator; the round-2 review found the same through an async
 * generator, a `WeakMap`, a `WeakRef`, `Promise.allSettled`, `IteratorResult` and a structural `get`: each a default-lib generic whose members the walk never steps into.
 *
 * - **Enumerated.** Every generic interface, class and type alias of the default lib (and of its namespaces) with a type parameter, found by reading the lib's own source files
 *   through the checker (`program.isSourceFileDefaultLibrary`), must be an entry of `GENERICS`, with its arity, and every entry a generic the lib has: a generic a release adds fails
 *   here until it is stated.
 * - **Probed.** An entry's probe, `G<Raw>` given where a `G<RouteObject>` is wanted, type-checks if and only if its outcome is not EXEMPT; a REFUSED entry is refused by `raw-flow` and
 *   an ACCEPTED one is not (`wrong()` over the group, as the corpus's own test holds it).
 * - **The oracle** is the gate's own and reads nothing of the rule: the checker's instance of `G<Marker>` (a type no part of the rule knows) has the marker in an OUTPUT position (a
 *   property, a signature's return, a parameter of a parameter: a polarity walk over the instance's members) or not. A generic whose marker comes out can never be ACCEPTED; a REFUSED
 *   one whose marker does not come out says that it fails closed.
 * - **The packages.** The same crossing, with no table, over the generics `react` and `react-router` export (the checker's export list of each): a probe that type-checks and whose
 *   marker comes out must be refused, but for the names `PACKAGE_GAPS` states with their reasons. Counted.
 */
import ts from "typescript";
import { expect, it } from "vitest";

import { genericCode, GENERIC_FILE, GENERIC_HEADER, GENERICS, genericProbes } from "./display-flow-generics";
import { lintFlow, wrong } from "./display-flow-lint";
import { printedType } from "./printed";
import { check } from "./program";

/** The generic declarations of the default lib, by qualified name, with their arity: through the checker's program, the declarations of the lib's own files (those of a namespace
 * qualified by it). */
function enumerate(): ReadonlyMap<string, number> {
  const { program } = check({ [GENERIC_FILE]: `${GENERIC_HEADER}\n` });
  const found = new Map<string, number>();
  const walk = (statements: readonly ts.Statement[], prefix: string): void => {
    for (const statement of statements) {
      if ((ts.isInterfaceDeclaration(statement) || ts.isClassDeclaration(statement) || ts.isTypeAliasDeclaration(statement)) && statement.name !== undefined) {
        const arity = statement.typeParameters?.length ?? 0;
        const name = `${prefix}${statement.name.text}`;
        if (arity > 0 && !found.has(name)) {
          found.set(name, arity);
        }
      } else if (ts.isModuleDeclaration(statement) && statement.body !== undefined && ts.isModuleBlock(statement.body)) {
        walk(statement.body.statements, `${prefix}${statement.name.text}.`);
      }
    }
  };
  for (const file of program.getSourceFiles().filter((source) => program.isSourceFileDefaultLibrary(source))) {
    walk(file.statements, "");
  }
  return found;
}

/** The 0-based lines of a file that carry a diagnostic of the checker (syntactic or semantic). */
function badLines(text: string): ReadonlySet<number> {
  const checked = check({ [GENERIC_FILE]: text });
  const source = checked.source(GENERIC_FILE);
  return new Set(checked.diagnostics(GENERIC_FILE).flatMap((diagnostic) => (diagnostic.start === undefined ? [] : [source.getLineAndCharacterOfPosition(diagnostic.start).line])));
}

const lines = (text: string): number => text.split("\n").length;

/**
 * Whether the marker comes out of an instance: the polarity walk over the instance's members. A property keeps the polarity, a signature's return keeps it, its parameters flip
 * it; the marker is found at the positive polarity. The walk is bounded and never visits a type twice at one polarity.
 */
function comesOut(checker: ts.TypeChecker, instance: ts.Type, marker: ts.Type): boolean {
  const seen = new Set<string>();
  const ids = new Map<ts.Type, number>();
  const idOf = (type: ts.Type): number => {
    let id = ids.get(type);
    if (id === undefined) {
      id = ids.size;
      ids.set(type, id);
    }
    return id;
  };
  const walk = (type: ts.Type, polarity: 1 | -1, depth: number): boolean => {
    if (type === marker) {
      return polarity > 0;
    }
    const key = `${String(idOf(type))}:${String(polarity)}`;
    if (seen.has(key) || depth > 8) {
      return false;
    }
    seen.add(key);
    if (type.isUnionOrIntersection()) {
      return type.types.some((part) => walk(part, polarity, depth));
    }
    if ((type.flags & ts.TypeFlags.Object) === 0) {
      return false;
    }
    if (checker.getPropertiesOfType(type).some((property) => walk(checker.getTypeOfSymbol(property), polarity, depth + 1))) {
      return true;
    }
    for (const signature of type.getCallSignatures()) {
      if (walk(signature.getReturnType(), polarity, depth + 1) || signature.getParameters().some((parameter) => walk(checker.getTypeOfSymbol(parameter), polarity > 0 ? -1 : 1, depth + 1))) {
        return true;
      }
    }
    return [ts.IndexKind.String, ts.IndexKind.Number].some((kind) => {
      const index = checker.getIndexTypeOfType(type, kind);
      return index !== undefined && walk(index, polarity, depth + 1);
    });
  };
  return walk(instance, 1, 0);
}

/** For each declared `m<i>` of `text` (a variable statement per generic), whether its marker comes out; the marker is the interface `Mk`. */
function oracle(text: string, count: number): readonly boolean[] {
  const checked = check({ [GENERIC_FILE]: text });
  const source = checked.source(GENERIC_FILE);
  const symbol = checked.checker.getSymbolsInScope(source, ts.SymbolFlags.Interface).find((candidate) => candidate.name === "Mk");
  if (symbol === undefined) {
    throw new Error("the marker is not in scope");
  }
  const marker = checked.checker.getDeclaredTypeOfSymbol(symbol);
  const declared = new Map<string, ts.Type>();
  for (const statement of source.statements) {
    if (ts.isVariableStatement(statement)) {
      const declaration = statement.declarationList.declarations[0];
      if (declaration !== undefined && ts.isIdentifier(declaration.name)) {
        declared.set(declaration.name.text, checked.checker.getTypeAtLocation(declaration.name));
      }
    }
  }
  return Array.from({ length: count }, (_, index) => {
    const instance = declared.get(`m${String(index)}`);
    return instance !== undefined && comesOut(checked.checker, instance, marker);
  });
}

const MARKER = "interface Mk { readonly __mk: 1 }";

it("the table names every generic of the default lib once and nothing else, with its arity", () => {
  const found = enumerate();
  expect([...found.keys()].sort()).toEqual(Object.keys(GENERICS).sort());
  expect(Object.fromEntries([...found].filter(([name, arity]) => GENERICS[name]?.arity !== arity))).toEqual({});
  expect(found.size).toBe(125);
  for (const row of Object.values(GENERICS)) {
    expect(row.why.length).toBeGreaterThan(20);
    if (row.args !== undefined) {
      expect(row.args[0].length).toBe(row.arity);
      expect(row.args[1].length).toBe(row.arity);
    }
  }
  expect({
    REFUSED: Object.values(GENERICS).filter(({ outcome }) => outcome === "REFUSED").length,
    ACCEPTED: Object.values(GENERICS).filter(({ outcome }) => outcome === "ACCEPTED").length,
    EXEMPT: Object.values(GENERICS).filter(({ outcome }) => outcome === "EXEMPT").length,
  }).toEqual({ REFUSED: 84, ACCEPTED: 31, EXEMPT: 10 });
});

it("a probe type-checks iff its entry is not EXEMPT, the oracle agrees, and the rule gives each entry's outcome", async () => {
  const entries = Object.entries(GENERICS);
  const code = entries.map(([name, row], index) => genericCode(name, row, index));
  const bad = badLines(`${GENERIC_HEADER}\n${code.join("\n")}\n`);
  const first = lines(GENERIC_HEADER);
  const invalid = entries.flatMap(([name], index) => (bad.has(first + 2 * index) || bad.has(first + 2 * index + 1) ? [name] : []));
  expect(invalid.sort()).toEqual(entries.filter(([, row]) => row.outcome === "EXEMPT").map(([name]) => name).sort());

  // The oracle: the marker in place of `Raw`, on every entry with the default arguments.
  const instances = entries.map(([name, row], index) => `declare const m${String(index)}: ${name}<${(row.args?.[0] ?? Array.from({ length: row.arity }, () => "Raw")).map((argument) => (argument === "Raw" ? "Mk" : argument)).join(", ")}>;`);
  const out = oracle(`${GENERIC_HEADER}\n${MARKER}\n${instances.join("\n")}\n`, entries.length);
  const closed: string[] = [];
  entries.forEach(([name, row], index) => {
    if (row.outcome === "EXEMPT" || row.args !== undefined) {
      return;
    }
    if (out[index] === true) {
      expect(row.outcome, `${name}: a value of its argument comes out, so it is refused`).toBe("REFUSED");
    } else if (row.outcome === "REFUSED") {
      closed.push(name);
    }
  });
  // A REFUSED entry whose argument does not come out says that it fails closed.
  for (const name of closed) {
    expect(GENERICS[name]?.why, name).toMatch(/^fails closed/u);
  }
  expect(closed.length).toBe(13);

  const { outcomes, fatal } = await lintFlow({}, [{ name: "r4-generics", file: GENERIC_FILE, header: GENERIC_HEADER, bare: false, probes: genericProbes() }]);
  expect(fatal).toEqual([]);
  expect(outcomes.length).toBe(115);
  expect(outcomes.flatMap((outcome) => wrong(outcome) ?? [])).toEqual([]);
});

/** The package generics the rule does not refuse although a value of the argument comes out of a member, each with its reason (none: the type arguments of a package generic are read too). */
const PACKAGE_GAPS: Readonly<Record<string, string>> = {};

it("the generics `react` and `react-router` export are read the same way: a probe that type-checks and gives its argument out is refused", async () => {
  const header = [GENERIC_HEADER, 'import type * as R from "react";', 'import type * as RR from "react-router";'].join("\n");
  const entries: { readonly name: string; readonly source: string; readonly target: string }[] = [];
  const checked = check({ [GENERIC_FILE]: `${header}\n` });
  const { checker } = checked;
  const file = checked.source(GENERIC_FILE);
  const raw = checker.getDeclaredTypeOfSymbol(checker.getSymbolsInScope(file, ts.SymbolFlags.TypeAlias).find((symbol) => symbol.name === "Raw") as ts.Symbol);
  const route = checker.getDeclaredTypeOfSymbol(checker.getAliasedSymbol(checker.getSymbolsInScope(file, ts.SymbolFlags.Alias).find((symbol) => symbol.name === "RouteObject") as ts.Symbol));
  for (const [prefix, specifier] of [["R", "react"], ["RR", "react-router"]] as const) {
    const imported = file.statements.find((statement): statement is ts.ImportDeclaration => ts.isImportDeclaration(statement) && ts.isStringLiteral(statement.moduleSpecifier) && statement.moduleSpecifier.text === specifier);
    const symbol = imported === undefined ? undefined : checker.getSymbolAtLocation(imported.moduleSpecifier);
    if (symbol === undefined) {
      throw new Error(`${specifier} is not in the program`);
    }
    for (const exported of checker.getExportsOfModule(symbol)) {
      const resolved = (exported.flags & ts.SymbolFlags.Alias) !== 0 ? checker.getAliasedSymbol(exported) : exported;
      const declaration = resolved.declarations?.find((candidate) => ts.isInterfaceDeclaration(candidate) || ts.isClassDeclaration(candidate) || ts.isTypeAliasDeclaration(candidate)) as ts.InterfaceDeclaration | undefined;
      if (declaration === undefined || (resolved.flags & (ts.SymbolFlags.Interface | ts.SymbolFlags.TypeAlias | ts.SymbolFlags.Class)) === 0 || (declaration.typeParameters?.length ?? 0) === 0) {
        continue;
      }
      const given = (declaration.typeParameters ?? []).map((parameter) => {
        const constraint = checker.getBaseConstraintOfType(checker.getTypeAtLocation(parameter));
        const unconstrained = constraint === undefined || (constraint.flags & (ts.TypeFlags.Unknown | ts.TypeFlags.TypeParameter)) !== 0;
        return unconstrained || (checker.isTypeAssignableTo(raw, constraint) && checker.isTypeAssignableTo(route, constraint))
          ? (["Raw", "RouteObject"] as const)
          : ([printedType(checker, constraint), printedType(checker, constraint)] as const);
      });
      entries.push({ name: `${prefix}.${exported.name}`, source: given.map(([from]) => from).join(", "), target: given.map(([, to]) => to).join(", ") });
    }
  }
  const code = entries.map(({ name, source, target }, index) => `declare const gs${String(index)}: ${name}<${source}>;\nexport const gt${String(index)}: ${name}<${target}> = gs${String(index)};`);
  const bad = badLines(`${header}\n${code.join("\n")}\n`);
  const first = lines(header);
  const valid = entries.map((_, index) => !bad.has(first + 2 * index) && !bad.has(first + 2 * index + 1));
  const instances = entries.map(({ name, source }, index) => `declare const m${String(index)}: ${name}<${source.replaceAll("Raw", "Mk")}>;`);
  const out = oracle(`${header}\n${MARKER}\n${instances.join("\n")}\n`, entries.length);
  const probes = entries.flatMap(({ name }, index) => (valid[index] === true ? [{ id: name, code: code[index] as string, expected: "ACCEPTED" as const, why: "" }] : []));
  const run = await lintFlow({}, [{ name: "r4-packages", file: GENERIC_FILE, header, bare: false, probes }]);
  expect(run.fatal).toEqual([]);
  const refused = new Set(run.outcomes.filter((outcome) => outcome.reports.some(({ rule }) => rule === "raw-flow")).map((outcome) => outcome.probe.id));
  const gaps = entries.flatMap(({ name }, index) => (valid[index] === true && out[index] === true && !refused.has(name) ? [name] : []));
  expect(Object.fromEntries(gaps.map((name) => [name, PACKAGE_GAPS[name] ?? "no reason"]))).toEqual(PACKAGE_GAPS);
  expect({
    generics: entries.length,
    valid: valid.filter(Boolean).length,
    comeOut: entries.filter((_, index) => valid[index] === true && out[index] === true).length,
    refused: probes.filter(({ id }) => refused.has(id)).length,
  }).toEqual({ generics: 198, valid: 143, comeOut: 55, refused: 133 });
}, 300_000);
