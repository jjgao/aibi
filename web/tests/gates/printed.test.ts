/**
 * The one printer of types for the tests (`printed.ts`): that the order in which a checker met a union's members does not
 * reach the text; that nothing else is lost; that each pinned text can be put in that order; and that no test prints a type
 * around it.
 */
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";

import ts from "typescript";
import { describe, expect, it } from "vitest";

import { ordered, orderedOrNull, printedSignature, printedType } from "./printed";
import { check, WEB } from "./program";
import { GENERICS, PINS } from "./surface";

const MEMBERS = ['"zz_a"', '"zz_b"', '"zz_c"', "ZzOne", "ZzTwo"] as const;

/** Every order of a list. */
const ordersOf = <T>(given: readonly T[]): T[][] => (given.length < 2 ? [[...given]] : given.flatMap((one, index) => ordersOf([...given.slice(0, index), ...given.slice(index + 1)]).map((rest) => [one, ...rest])));

/** What a program prints of `subject` and of a signature that takes it, once its checker has met the members in an order. */
function printedAfter(met: readonly string[], subject: string): { readonly raw: string; readonly type: string; readonly signature: string } {
  const text = `export interface ZzOne { readonly one: 1 }\nexport interface ZzTwo { readonly two: 2 }\n${met.map((member, index) => `export type Met${String(index)} = ${member};`).join("\n")}\nexport declare function subject(given: ${subject}): Promise<${subject}>;\n`;
  const checked = check({ "src/probe-printed.ts": text });
  const { checker } = checked;
  const { statements } = checked.source("src/probe-printed.ts");
  statements.filter(ts.isTypeAliasDeclaration).forEach(({ type }) => checker.getTypeFromTypeNode(type));
  const signature = checker.getSignatureFromDeclaration(statements.find(ts.isFunctionDeclaration) as ts.FunctionDeclaration) as ts.Signature;
  const [given] = signature.getParameters();
  const type = checker.getTypeOfSymbol(given as ts.Symbol);
  return { raw: checker.typeToString(type, undefined, ts.TypeFormatFlags.NoTruncation), type: printedType(checker, type), signature: printedSignature(checker, signature) };
}

describe("a printed type", () => {
  it("is one text in whatever order the checker met a union's members, literals and named types, and the checker's own text is not (the control)", () => {
    const subject = `readonly (${MEMBERS.join(" | ")})[]`;
    // Each member first and last at least once, and each pair in both orders.
    const met = [MEMBERS, [...MEMBERS].reverse(), ...MEMBERS.map((_, turn) => [...MEMBERS.slice(turn), ...MEMBERS.slice(0, turn)])];
    const printed = met.map((order) => printedAfter(order, subject));
    expect(new Set(printed.map(({ raw }) => raw)).size).toBeGreaterThan(1);
    expect(new Set(printed.map(({ type }) => type))).toEqual(new Set([subject]));
    expect(new Set(printed.map(({ signature }) => signature))).toEqual(new Set([`(given: ${subject}): Promise<${subject}>`]));
  }, 120_000);

  it("is one text for every order of a union's members, at every depth, and another for one more, one less, one renamed or one met twice", () => {
    const at: readonly ((union: string) => string)[] = [
      (union) => union,
      (union) => `(op: ${union}, shown: JsonOut) => Promise<Outcome>`,
      (union) => `(op: ${union}): Promise<Outcome>`,
      (union) => `<K extends ${union}>(name: K): Member<${union}> | null`,
      (union) => `{ readonly a?: readonly [B, (${union})?]; readonly [key: string]: C & (${union}); }`,
      (union) => `(() => ${union}) | "a | b"`,
    ];
    const union = (members: readonly string[]): string => members.join(" | ");
    const own = ['"confirm"', '"remove"', "null", '"a | b"'];
    for (const place of at) {
      const one = orderedOrNull(place(union(own)));
      expect(one, place("U")).not.toBeNull();
      expect(new Set(ordersOf(own).map((order) => orderedOrNull(place(union(order)))))).toEqual(new Set([one]));
      for (const other of [[...own, '"third"'], own.slice(1), ['"confirms"', ...own.slice(1)], [...own, '"remove"']]) {
        expect(ordersOf(other).map((order) => orderedOrNull(place(union(order))))).not.toContain(one);
      }
    }
  });

  it("differs where any other part does: an intersection's order, a parameter's order or name, a tuple's, a flag, a return", () => {
    const text = 'readonly [A & B, (a: "x" | "y", b?: C) => D]';
    const others = ['readonly [B & A, (a: "x" | "y", b?: C) => D]', 'readonly [A & B, (b?: C, a: "x" | "y") => D]', 'readonly [A & B, (c: "x" | "y", b?: C) => D]', 'readonly [(a: "x" | "y", b?: C) => D, A & B]', 'readonly [A & B, (a: "x" | "y", b: C) => D]', 'readonly [A & B, (a: "x" | "y", b?: C) => E]', '[A & B, (a: "x" | "y", b?: C) => D]'];
    expect(ordered(text)).toBe(text);
    expect(others.map(ordered).filter((other) => other === text)).toEqual([]);
  });

  it("is left as it is where it is no source", () => {
    for (const text of ['typeof (Anonymous class) | "b" | "a"', '"b" | "a"; type More = 1', "b | a }; interface More {"]) {
      expect([orderedOrNull(text), ordered(text)]).toEqual([null, text]);
    }
  });
});

describe("the tests that compare printed types", () => {
  it("pin the surface's generic by a text that can be put in one order, and each of its shapes in that order already", () => {
    expect(Object.values(GENERICS).filter(({ shape }) => orderedOrNull(shape) === null)).toEqual([]);
    const shapes = Object.values(PINS).map(({ shape }) => shape);
    expect(shapes.filter((shape) => ordered(shape) !== shape)).toEqual([]);
    expect(shapes.length).toBeGreaterThan(50);
  });

  it("print a type by this printer alone: no other file of the tests asks the checker for a type's text", () => {
    const own = ["tests/gates/printed.ts", "tests/gates/printed.test.ts"];
    const asks = /\.(?:typeToString|signatureToString|typeToTypeNode|signatureToSignatureDeclaration|writeType|writeSignature|typePredicateToString)\b/u;
    const files = ["tests/gates", "tests/unit"].flatMap((directory) => readdirSync(path.join(WEB, directory), { recursive: true, encoding: "utf8" }).map((file) => `${directory}/${file}`)).filter((file) => /\.tsx?$/u.test(file));
    expect(files.length).toBeGreaterThan(200);
    expect(files.filter((file) => asks.test(readFileSync(path.join(WEB, file), "utf8"))).sort()).toEqual([...own].sort());
  });
});
