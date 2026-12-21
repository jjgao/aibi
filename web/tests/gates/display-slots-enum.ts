/**
 * The enumerated class test of R90g's merged component values (`display-slots-cross.test.ts`; PR 217's review, round 3, MA2: a wrapper merged with a package's or the default
 * lib's function that returns text was accepted, because the reader skipped every package signature beside a wrapper, not the wrapper's own).
 *
 * THE DOMAIN IS ENUMERATED, NOT PICKED. The parts are every callable export of `react` and `react-router` (a value with a call or construct signature: a function, a hook, a component, a
 * context, a class; and every type they export with one, placed with the arguments of `display-slots-exports.ts`, but the two wrapper types themselves), every callable global of the
 * default lib (`JSON.stringify` is no global callable but `encodeURIComponent`, `escape`, `parseInt`, `String`, `Date`, `alert` and the rest are) and the result of `.bind` of each lib function
 * (`OmitThisParameter<typeof f>`, which is what `CallableFunction.bind` returns). Each is crossed with a lazy and a memo, each of a clean and of a raw inner type, and written three ways:
 * as a DECLARED intersection at a route's `Component` (`declare const X: A & W`), as an interface that extends both (`interface I extends A, W {}`), and as a tag of the intersection. No
 * `Object.assign`, no generic and no call is written, so no argument flow reads a part: a refusal must sit at the slot or tag itself, and the test asserts that (every `raw-flow` report
 * is on the line of the use, none on a declaration).
 *
 * THE CLOSED FORM (`classify`, derived from the declared types by the checker; it reads no reasoning of the rule's, and shares with it one thing: the identity of React's `ExoticComponent` and `ForwardRefExoticComponent`
 * declarations, so a signature is a wrapper's own by the declaration its parent is. The test holds that identity to React's run time for a value export (`runtimeOf`: `typeof` of the export, and the `$$typeof` of an
 * object), and six parts (`MIXED`) put an inherited signature beside one of their own, or share its name, so a closed form that takes a part as the wrapper's own on SOME inherited signature, or by a name, is told apart):
 * - a raw wrapper (the inner type returns a `string`) is refused whatever the part;
 * - a part with a construct signature is a class: refused (React constructs it and renders its `render`);
 * - a part whose every call signature is `ExoticComponent`'s own (`Fragment`, `Suspense`, a context, `NamedExoticComponent`) is no function: an object that shares the wrapper's own
 *   signature, which the rule skips by its declaration; it is clean, but for a `forwardRef`'s type (a part with a call signature whose `propTypes` `ForwardRefExoticComponent` declares, whatever signature sits beside
 *   its own), which cannot be told from the wrapper's own signature by declaration, so the rule reads it as unknown: refused, fail closed (stated in the R90g row; the probes are `v04` and KA3);
 * - any other part is read by its call signatures' declared returns: refused iff one can hold a raw text (a string, a number, a bigint, `any`, `unknown`, a type parameter with no
 *   bound, a union or an intersection with such a member, an array, a tuple or a promise of one, which is what `ReactNode` is), accepted otherwise (a `ReactElement | null`, a
 *   `void`, a `boolean`, an object).
 *
 * A component that takes `children` (14 parts: `Route`, `Await`, the routers) is left out: R90f's P2 refuses one named other than as a tag, by its own rule and corpus (`PINNED`), and the rule
 * does not apply it to every package component, so the closed form does not decide it. The class test counts them.
 *
 * Only a placement `tsc` accepts is a probe (the others are counted and linted by nothing), as in the slot corpus and the cross.
 */
import * as React from "react";
import * as ReactRouter from "react-router";
import ts from "typescript";

import type { Group, Probe } from "./display-flow-types";
import { SLOT_FILE } from "./display-slots-corpus";
import { EXPORTS } from "./display-slots-exports";
import { check } from "./program";

/** The declarations the enumerated probes share. */
export const ENUM_HEADER = [
  'import type * as R from "react";',
  'import type * as RR from "react-router";',
  'import { createHashRouter } from "react-router";',
  "interface ExoticComponent { (): string }", // an app's interface that shares React's name: a part (`mixed: an app's ExoticComponent`), whose signature is no wrapper's own
].join("\n");

/** The wrappers: a lazy and a memo, of a clean and of a raw inner type. */
export const WRAPPERS: readonly { readonly id: string; readonly type: string; readonly raw: boolean }[] = [
  { id: "lazy clean", type: "R.LazyExoticComponent<() => R.ReactElement>", raw: false },
  { id: "lazy raw", type: "R.LazyExoticComponent<() => string>", raw: true },
  { id: "memo clean", type: "R.MemoExoticComponent<() => R.ReactElement>", raw: false },
  { id: "memo raw", type: "R.MemoExoticComponent<() => string>", raw: true },
];

/** The three ways a merged value is written. */
export const FORMS = ["intersection", "interface", "tag"] as const;
export type Form = (typeof FORMS)[number];

/** What a part is to the closed form. */
export type Kind = "clean" | "text" | "class" | "wrapper-own" | "forwarded" | "children";

/** A part: where it comes from, its type as written, and its kind by the closed form. */
export interface Part {
  readonly id: string;
  readonly origin: "react" | "react-router" | "lib" | "bound" | "type";
  readonly type: string;
  readonly kind: Kind;
  /** For a value export of a package: what React sees at run time (a function, a `forwardRef`'s object, any other object or symbol), which decides `wrapper-own` and `forwarded`, and the test holds the type's closed form to it. */
  readonly runtime?: "function" | "forwarded" | "object";
}

/** What a value export of `react` or `react-router` is at run time, the way React dispatches on it (`typeof type === 'function'`, then the `$$typeof` of an object): no declaration is read. */
function runtimeOf(id: string): Part["runtime"] {
  const [pkg, name] = id.split(".") as ["react" | "react-router", string];
  const value = (pkg === "react" ? React : ReactRouter) as unknown as Readonly<Record<string, unknown>>;
  const exported = value[name];
  if (exported === undefined) {
    return undefined; // declared and not exported at run time from the package's entry (`unstable_getRequest`): nothing to hold the type to
  }
  if (typeof exported === "function") {
    return "function";
  }
  return typeof exported === "object" && exported !== null && Reflect.get(exported, "$$typeof") === Symbol.for("react.forward_ref") ? "forwarded" : "object";
}

/** The kind a value export has at run time where it is no function (a function is read by its declared signatures); `undefined` for a function. */
const kindAtRuntime = (runtime: Part["runtime"]): Kind | undefined => (runtime === "forwarded" ? "forwarded" : runtime === "object" ? "wrapper-own" : undefined);

/** The parts whose type's closed form and run time disagree: a function that a type says is a wrapper's own or a `forwardRef`'s, or an object a type says is none. */
export const disagreements = (domain: readonly Part[]): readonly string[] =>
  domain.flatMap((part) => {
    if (part.runtime === undefined) {
      return [];
    }
    const atRuntime = kindAtRuntime(part.runtime);
    return atRuntime === undefined ? (part.kind === "wrapper-own" || part.kind === "forwarded" ? [`${part.id}: a function at run time, ${part.kind} by its type`] : []) : atRuntime === part.kind ? [] : [`${part.id}: ${atRuntime} at run time, ${part.kind} by its type`];
  });

/** The names a part may not be written under (the default lib's own functions of the page: they need no import, but a name that is not a value in scope has no type). */
const typeKeys = (): readonly { readonly key: string; readonly args: string | undefined }[] =>
  Object.entries(EXPORTS)
    .filter(([key]) => key !== "react.LazyExoticComponent" && key !== "react.MemoExoticComponent")
    .flatMap(([key, list]) => list.map(({ args }) => ({ key, args })));

interface Candidate {
  readonly id: string;
  readonly origin: Part["origin"];
  readonly type: string;
}

/** Every callable the packages and the default lib give, as a type written in a probe. */
function candidates(): readonly Candidate[] {
  const file = "src/catalogue/probe-enum.tsx";
  const checked = check({ [file]: `${ENUM_HEADER}\nexport type Placed = R.ReactNode | RR.RouteObject;\n` });
  const { checker, program } = checked;
  const source = checked.source(file);
  const found: Candidate[] = [];
  for (const statement of source.statements) {
    if (!(ts.isImportDeclaration(statement) && ts.isStringLiteral(statement.moduleSpecifier) && statement.importClause?.phaseModifier === ts.SyntaxKind.TypeKeyword)) {
      continue;
    }
    const pkg = statement.moduleSpecifier.text as "react" | "react-router";
    const module = checker.getSymbolAtLocation(statement.moduleSpecifier);
    if (module === undefined) {
      throw new Error(`${pkg} is not in the program`);
    }
    for (const exported of checker.getExportsOfModule(module)) {
      const symbol = (exported.flags & ts.SymbolFlags.Alias) !== 0 ? checker.getAliasedSymbol(exported) : exported;
      if ((symbol.flags & ts.SymbolFlags.Value) === 0) {
        continue;
      }
      const type = checker.getTypeOfSymbol(symbol);
      if (type.getCallSignatures().length > 0 || type.getConstructSignatures().length > 0) {
        found.push({ id: `${pkg}.${exported.name}`, origin: pkg, type: `typeof ${pkg === "react" ? "R" : "RR"}.${exported.name}` });
      }
    }
  }
  const lib: Candidate[] = [];
  for (const symbol of checker.getSymbolsInScope(source, ts.SymbolFlags.Value)) {
    const declarations = symbol.declarations ?? [];
    if (declarations.length === 0 || !declarations.every((declaration) => program.isSourceFileDefaultLibrary(declaration.getSourceFile())) || !/^[A-Za-z_$][\w$]*$/u.test(symbol.name)) {
      continue;
    }
    const type = checker.getTypeOfSymbol(symbol);
    if (type.getCallSignatures().length > 0) {
      lib.push({ id: `lib.${symbol.name}`, origin: "lib", type: `typeof ${symbol.name}` });
    }
  }
  const bound = lib.filter(({ id }) => !/^lib\.[A-Z]/u.test(id)).map(({ id, type }) => ({ id: `${id}.bind`, origin: "bound" as const, type: `OmitThisParameter<${type}>` }));
  const types = typeKeys().map(({ key, args }) => {
    const [pkg, name] = key.split(".") as ["react" | "react-router", string];
    return { id: `${key}${args === undefined ? "" : `<${args}>`}`, origin: "type" as const, type: `${pkg === "react" ? "R" : "RR"}.${name}${args === undefined ? "" : `<${args}>`}` };
  });
  return [...found, ...lib, ...bound, ...types, ...MIXED];
}

/** Parts that mix a signature a wrapper inherits (`ExoticComponent`'s) with one of their own, or share the inherited one's name: what a part of the exports never does (a value has the one or the other). */
const MIXED: readonly Candidate[] = [
  { id: "mixed: ExoticComponent & () => string", origin: "type", type: "R.ExoticComponent<{}> & (() => string)" },
  { id: "mixed: ExoticComponent & () => ReactElement", origin: "type", type: "R.ExoticComponent<{}> & (() => R.ReactElement)" },
  { id: "mixed: ExoticComponent & (p) => string", origin: "type", type: "R.ExoticComponent<{ x: 1 }> & ((p: { x: 1 }) => string)" },
  { id: "mixed: NamedExoticComponent & () => string", origin: "type", type: "R.NamedExoticComponent<{}> & (() => string)" },
  { id: "mixed: ForwardRefExoticComponent & () => ReactElement", origin: "type", type: "R.ForwardRefExoticComponent<{}> & (() => R.ReactElement)" },
  { id: "mixed: an app's ExoticComponent", origin: "type", type: "ExoticComponent" },
];

/** Whether a type can hold a raw text, by what it declares: a non-literal string, number or bigint, `any`, `unknown`, a type parameter, a conditional or an indexed type with no bound that is none, an object a string is assignable to, a function, an iterable, an array, a tuple or a promise of one, or a union of one. */
function textual(checker: ts.TypeChecker, type: ts.Type, seen: Set<ts.Type> = new Set()): boolean {
  if (seen.has(type)) {
    return false;
  }
  seen.add(type);
  // A literal (`"POP"`, `1`) is a fixed word, which D419 allows (R90's rule is about a NON-literal text); a type whose values are unknown is text.
  const text = ts.TypeFlags.Any | ts.TypeFlags.Unknown | ts.TypeFlags.String | ts.TypeFlags.Number | ts.TypeFlags.BigInt | ts.TypeFlags.TemplateLiteral | ts.TypeFlags.StringMapping | ts.TypeFlags.Index;
  if ((type.flags & text) !== 0) {
    return true;
  }
  if ((type.flags & (ts.TypeFlags.TypeParameter | ts.TypeFlags.Conditional | ts.TypeFlags.IndexedAccess | ts.TypeFlags.Substitution)) !== 0) {
    const constraint = checker.getBaseConstraintOfType(type);
    return constraint === undefined || constraint === type || textual(checker, constraint, seen);
  }
  if (type.isUnionOrIntersection()) {
    return type.types.some((member) => textual(checker, member, seen));
  }
  if ((type.flags & ts.TypeFlags.Object) !== 0 && (checker as unknown as { isTypeAssignableTo(source: ts.Type, target: ts.Type): boolean }).isTypeAssignableTo(checker.getStringType(), type)) {
    return true; // an object type a string is assignable to (`{}`, `Object`, a weak type): it may be a text
  }
  if (type.getCallSignatures().length > 0 && type.getCallSignatures().some((signature) => textual(checker, signature.getReturnType(), seen))) {
    return true; // a function that returns text (a component's value that is itself a function)
  }
  const iterator = (type.flags & ts.TypeFlags.Object) === 0 ? undefined : checker.getPropertiesOfType(type).find((property) => property.escapedName.toString().startsWith("__@iterator"));
  if (iterator !== undefined) {
    const returned = checker.getTypeOfSymbol(iterator).getCallSignatures()[0]?.getReturnType();
    if (returned !== undefined && (((returned as ts.ObjectType).objectFlags & ts.ObjectFlags.Reference) !== 0 ? checker.getTypeArguments(returned as ts.TypeReference).some((argument) => textual(checker, argument, seen)) : textual(checker, returned, seen))) {
      return true; // an iterable of text (`URLSearchParams` yields `[string, string]`)
    }
  }
  if ((type.flags & ts.TypeFlags.Object) !== 0 && ((type as ts.ObjectType).objectFlags & ts.ObjectFlags.Reference) !== 0) {
    const name = (type.symbol as ts.Symbol | undefined)?.name ?? "";
    if (checker.isArrayType(type) || checker.isTupleType(type) || ["Promise", "PromiseLike", "Iterable", "Awaited", "ReadonlyArray", "Array", "Set", "Map"].includes(name)) {
      return checker.getTypeArguments(type as ts.TypeReference).some((argument) => textual(checker, argument, seen));
    }
  }
  return false;
}

/** The kind of ONE member of a part's type by the closed form (`exotic` is the declarations of React's `ExoticComponent`, `forwarded` those of `ForwardRefExoticComponent`). */
function kindOf(checker: ts.TypeChecker, type: ts.Type, exotic: readonly ts.Node[], forwarded: readonly ts.Node[]): Kind {
  if (type.getConstructSignatures().length > 0) {
    return "class";
  }
  const calls = type.getCallSignatures();
  const own = (signature: ts.Signature): boolean => {
    const parent = (signature.getDeclaration() as ts.SignatureDeclaration | undefined)?.parent;
    return parent !== undefined && exotic.includes(parent);
  };
  if (calls.length > 0 && (checker.getPropertyOfType(type, "propTypes")?.declarations ?? []).some((declaration) => forwarded.includes(declaration.parent))) {
    return "forwarded"; // a `forwardRef`'s type, whatever signature sits beside its own
  }
  if (calls.length > 0 && calls.every(own)) {
    return "wrapper-own";
  }
  if (calls.some((signature) => !own(signature) && textual(checker, signature.getReturnType()))) {
    return "text";
  }
  // R90f's P2: a package's component that takes `children` is refused by value, and a tag is not: R90f's own rule, held by its own corpus, not decided here.
  const takesChildren = calls.some((signature) => {
    const first = signature.getParameters()[0];
    const property = first === undefined ? undefined : checker.getPropertyOfType(checker.getTypeOfSymbol(first), "children");
    return (property?.declarations ?? []).some((declaration) => /node_modules[\\/](?!typescript)/u.test(declaration.getSourceFile().fileName));
  });
  return takesChildren ? "children" : "clean";
}

/** The kind of a part by the closed form, from its declared type: a union is as its worst member (a class, then a `forwardRef`'s type, then text, then a component with `children`). */
export function classify(checker: ts.TypeChecker, type: ts.Type, exotic: readonly ts.Node[], forwarded: readonly ts.Node[]): Kind {
  const kinds = (type.isUnion() ? type.types : [type]).map((member) => kindOf(checker, member, exotic, forwarded));
  return (["class", "forwarded", "text", "children"] as const).find((kind) => kinds.includes(kind)) ?? (kinds.every((kind) => kind === "wrapper-own") ? "wrapper-own" : "clean");
}

/** The parts of the domain, each with its kind. */
export function parts(): readonly Part[] {
  const given = candidates();
  const file = "src/catalogue/probe-enum-kinds.tsx";
  const names = given.map((_, index) => `P${String(index)}`);
  const checked = check({ [file]: `${ENUM_HEADER}\n${given.map(({ type }, index) => `declare const ${names[index] ?? ""}: ${type};`).join("\n")}\n` });
  const { checker, program } = checked;
  const reactFile = program.getSourceFiles().find((entry) => /node_modules[\\/]@types[\\/]react[\\/]index\.d\.ts$/u.test(entry.fileName));
  const reactModule = reactFile === undefined ? undefined : checker.getSymbolAtLocation(reactFile);
  const declared = (name: string): readonly ts.Node[] => (checker.getExportsOfModule(reactModule as ts.Symbol).find((symbol) => symbol.name === name)?.declarations ?? []).filter((declaration) => /node_modules[\\/]@types[\\/]react[\\/]/u.test(declaration.getSourceFile().fileName));
  const exotic = declared("ExoticComponent");
  const forwarded = declared("ForwardRefExoticComponent");
  const types = new Map<string, ts.Type>();
  const visit = (node: ts.Node): void => {
    if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && /^P\d+$/u.test(node.name.text)) {
      types.set(node.name.text, checker.getTypeAtLocation(node.name));
    }
    ts.forEachChild(node, visit);
  };
  visit(checked.source(file));
  return given.map((candidate, index) => {
    const kind = classify(checker, types.get(names[index] ?? "") as ts.Type, exotic, forwarded);
    const runtime = candidate.origin === "react" || candidate.origin === "react-router" ? runtimeOf(candidate.id) : undefined;
    return { ...candidate, kind, ...(runtime === undefined ? undefined : { runtime }) };
  });
}

/** The parts the rule REFUSES at a slot (not at a tag) although the closed form calls them clean, each with its reason: it fails closed (stated, held both ways by the test, so a part that leaves the list or joins it fails). */
export const OVER_REFUSED: Readonly<Record<string, string>> = {
  "react-router.createRoutesFromChildren": "returns `RouteObject[]`, whose members hold a slot (`element`): the walk reads an array of a type that holds one, and refuses (it cannot tell the route from a node)",
  "react-router.createRoutesFromElements": "the same: returns `RouteObject[]`",
};

/** The class of a placement by the closed form. */
export const classOf = (part: Part, wrapper: (typeof WRAPPERS)[number], form: Form): "REFUSED" | "ACCEPTED" =>
  wrapper.raw || part.kind === "text" || part.kind === "class" || part.kind === "forwarded" || (part.id in OVER_REFUSED && form !== "tag") ? "REFUSED" : "ACCEPTED";

/** The code of a placement. */
function codeOf(part: Part, wrapper: (typeof WRAPPERS)[number], form: Form, n: number): string {
  const x = `X${String(n)}`;
  const slot = `export const s${String(n)} = createHashRouter([{ path: "/", Component: ${x} }]);`;
  switch (form) {
    case "intersection":
      return `declare const ${x}: ${part.type} & ${wrapper.type};\n${slot}`;
    case "interface":
      return `type A${String(n)} = ${part.type};\ninterface I${String(n)} extends A${String(n)}, ${wrapper.type} {}\ndeclare const ${x}: I${String(n)};\n${slot}`;
    case "tag":
      return `declare const ${x}: ${part.type} & ${wrapper.type};\nexport const t${String(n)} = <${x} />;`;
  }
}

const GROUP_SIZE = 120;

/** Every placement of the domain, as groups of one file each (the numbers are unique across a file): all of them, the ones `tsc` rejects included. */
export function enumGroups(domain: readonly Part[] = parts()): readonly Group[] {
  const placed = domain.filter(({ kind }) => kind !== "children").flatMap((part) => WRAPPERS.flatMap((wrapper) => FORMS.map((form) => ({ part, wrapper, form }))));
  const groups: Group[] = [];
  for (let start = 0; start < placed.length; start += GROUP_SIZE) {
    const probes: Probe[] = placed.slice(start, start + GROUP_SIZE).map(({ part, wrapper, form }, offset) => {
      const expected = classOf(part, wrapper, form);
      return {
        id: `${part.id} & ${wrapper.id} (${form})`,
        code: codeOf(part, wrapper, form, offset),
        expected,
        why: `${part.id} (${part.kind}) with a ${wrapper.id}, written as ${form}: ${expected} by the closed form of the declared types`,
      };
    });
    groups.push({ name: `r90g-enum:${String(groups.length)}`, file: SLOT_FILE, header: ENUM_HEADER, bare: false, probes });
  }
  return groups;
}
