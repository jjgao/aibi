/**
 * What `display/raw-flow` (R90f, `scripts/lint/display-flow.mjs`, with R90g's `display-slots.mjs`) depends on, held:
 *
 * - `AST_NODE_TYPES` comes from `@typescript-eslint/types`, a devDependency pinned exactly at the version
 *   `typescript-eslint` itself resolves (one copy, the one the parser builds its trees with), so that the
 *   table of node types (`display-visit.mjs`) is read against the tree the rule is given;
 * - the table is total over `AST_NODE_TYPES` and holds nothing else;
 * - the rule uses the public API of `typescript` alone: every `ts.*` name and every member it reads exists in
 *   `typescript.d.ts`, but the names listed here with the reason they are not TypeScript's; no internal
 *   name (`isExpressionNode`, `__@iterator`) is written in the rule's modules;
 * - `k.lib` is `inPackage` (a declaration under `node_modules`), without the reference's check of
 *   `isSourceFileDefaultLibrary`: that holds only while every TypeScript default-library file of the program is
 *   under `node_modules` (round 1 of #216, minor).
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";
import ts from "typescript";

import { FN } from "../../scripts/lint/display-flow.mjs";
import { NODE_TABLE, TABLE_TOTAL } from "../../scripts/lint/display-visit.mjs";
import { check, WEB } from "./program";

const MODULES = ["display-flow.mjs", "display-flow-mutations.mjs", "display-slots.mjs", "display-visit.mjs"].map((file) => path.join(WEB, "scripts/lint", file));

const read = (file: string): string => readFileSync(file, "utf8");

/** A source without its comments (which may name what the code does not use). */
const codeOf = (source: string): string =>
  source
    .replace(/\/\*[\s\S]*?\*\//gu, "")
    .replace(/^\s*\/\/.*$/gmu, "")
    .replace(/\s\/\/ .*$/gmu, "");

const sources = MODULES.map((file) => codeOf(read(file)));

interface Manifest {
  readonly devDependencies: Readonly<Record<string, string>>;
}
interface Lock {
  readonly packages: Readonly<Record<string, { readonly version?: string; readonly dependencies?: Readonly<Record<string, string>> }>>;
}

const manifest = JSON.parse(read(path.join(WEB, "package.json"))) as Manifest;
const lock = JSON.parse(read(path.join(WEB, "package-lock.json"))) as Lock;

describe("R90f: the pinned dependency", () => {
  it("is @typescript-eslint/types, exact, at the version typescript-eslint resolves, once", () => {
    const pinned = manifest.devDependencies["@typescript-eslint/types"];
    const eslint = lock.packages["node_modules/typescript-eslint"];
    expect(pinned).toMatch(/^\d+\.\d+\.\d+$/u);
    expect(pinned).toBe(manifest.devDependencies["typescript-eslint"]);
    expect(eslint?.version).toBe(pinned);
    expect(lock.packages["node_modules/@typescript-eslint/types"]?.version).toBe(pinned);
    for (const name of ["@typescript-eslint/parser", "@typescript-eslint/typescript-estree", "@typescript-eslint/utils"]) {
      expect(eslint?.dependencies?.[name]).toBe(pinned);
    }
    // One copy: no package nests another.
    expect(Object.keys(lock.packages).filter((key) => key.endsWith("/node_modules/@typescript-eslint/types"))).toEqual([]);
    const installed = JSON.parse(read(path.join(WEB, "node_modules/@typescript-eslint/types/package.json"))) as { readonly version: string };
    expect(installed.version).toBe(pinned);
  });
});

describe("R90f: the node table", () => {
  it("is total over AST_NODE_TYPES and holds nothing else", () => {
    expect(TABLE_TOTAL()).toEqual({ missing: [], extra: [] });
    expect(Object.keys(NODE_TABLE).length).toBe(168);
  });
});

describe("R90f: the library's declarations", () => {
  it("every default-library file of the program is under node_modules, so `inPackage` stands for the reference's `isSourceFileDefaultLibrary`", () => {
    const { program } = check({ "src/probe-lib.ts": "export const x: ReadonlyMap<string, number> = new Map<string, number>();" });
    const libs = program.getSourceFiles().filter((file) => program.isSourceFileDefaultLibrary(file));
    expect(libs.length).toBeGreaterThan(10);
    expect(libs.filter((file) => !/[\\/]node_modules[\\/]/u.test(file.fileName)).map((file) => file.fileName)).toEqual([]);
  });
});

describe("R90f: the public API of typescript alone", () => {
  const declarations = read(path.join(WEB, "node_modules/typescript/lib/typescript.d.ts"));
  const word = (name: string): RegExp => new RegExp(`(?<![\\w$])${name.replaceAll("$", "\\$")}(?![\\w$])`, "u");

  /** The names a member read in the modules is allowed to have without TypeScript declaring them, each with its reason. */
  const NOT_TYPESCRIPT: Readonly<Record<string, string>> = {
    getScope: "ESLint's `SourceCode#getScope`",
    isWrite: "ESLint's `Reference#isWrite`",
    defs: "ESLint's `Variable#defs`",
    sourceCode: "ESLint's `RuleContext#sourceCode`",
    report: "ESLint's `RuleContext#report`",
    isArray: "`Array.isArray`",
    fromEntries: "`Object.fromEntries`",
    keys: "`Object.keys`",
    min: "`Math.min`",
    assign: "the name `Object.assign` is read by (a string compared with, and a property of `ObjectConstructor` in the lib)",
  };
  /** The rule's own names (its behaviours, its kit, its options). */
  const OWN = [
    ...Object.keys(FN),
    "FN",
    "NODE_TABLE",
    "anyOk",
    "keepNull",
    "noElement",
    "noString",
    "noSymbol",
    "brands",
    "mutate",
    "recv",
    "slot",
    "slotConstraint",
    "paramAt",
    "referenceArguments",
    "paramDecl",
    "valueTop",
    "spread",
    "ts$",
  ];

  it("reads no internal name", () => {
    for (const source of sources) {
      expect(source).not.toMatch(/isExpressionNode|__@/u);
    }
  });

  it("uses only names `typescript.d.ts` declares: every `ts.*` export and enum member", () => {
    const used = new Set<string>();
    for (const source of sources) {
      for (const match of source.matchAll(/(?<![\w$.])ts\.([A-Za-z_$][\w$]*)(?:\.([A-Za-z_$][\w$]*))?/gu)) {
        const [, name, member] = match;
        used.add(`${name ?? ""}${member === undefined ? "" : `.${member}`}`);
      }
    }
    expect(used.size).toBeGreaterThan(30);
    const exported = ts as unknown as Record<string, unknown>;
    const missing = [...used].filter((entry) => {
      const [name = "", member] = entry.split(".");
      const declared = new RegExp(`(function|enum|class|const|let|var|interface|type|namespace) ${name}\\b`, "u").test(declarations);
      const live = exported[name] !== undefined && (member === undefined || (exported[name] as Record<string, unknown>)[member] !== undefined);
      return !(declared && live);
    });
    expect(missing).toEqual([]);
  });

  it("uses only members `typescript.d.ts` declares, but the listed", () => {
    const members = new Set<string>();
    for (const source of sources) {
      for (const match of source.matchAll(/(?<![\w$])[\w$)\]]*\.([A-Za-z_$][\w$]*)/gu)) {
        members.add(match[1] ?? "");
      }
    }
    expect(members.size).toBeGreaterThan(100);
    const unknown = [...members].filter((name) => !OWN.includes(name) && !(name in NOT_TYPESCRIPT) && !word(name).test(declarations));
    // What `typescript.d.ts` does not mention by that word is a JavaScript builtin (the `lib` names are not in it): the remainder is exactly these.
    expect(unknown.sort()).toEqual(["find", "flatMap", "indexOf", "push", "slice", "startsWith"]);
    expect(Object.keys(NOT_TYPESCRIPT)).toEqual(expect.arrayContaining(["getScope", "isWrite"]));
    // The two listed names that are not in the declarations at all.
    for (const name of ["getScope", "isWrite"]) {
      expect(declarations.includes(`${name}(`)).toBe(false);
    }
  });
});
