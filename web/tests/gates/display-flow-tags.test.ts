/**
 * The tag enumeration R90f's row requires (D429, R90f's `must`): every type `react` exports with a call or construct signature, found
 * through the type checker (54 on `@types/react` as pinned), each placed as a JSX tag in a probe program, and what the rule and `tsc` say of
 * it, from a table that names every type. A type `react` adds with a signature has no entry and fails here, as does an entry for a type
 * it drops; so does a type whose outcome changes.
 *
 * Three outcomes, derived and counted (not listed alone):
 * - **a valid tag** (`tsc` has no diagnostic on the placed tag) the rule refuses: it reads what the tag returns, and a `ReactNode`, a
 *   `string`, an `unknown` or an `any` is refused (`raw-flow`'s `TAG:`; a `ComponentType` or an `FC` also by R90's `raw-text`);
 * - **a valid tag** it exempts, `Context`: a package declares it, and a context is not read (its children are, at their own positions);
 * - **not a valid tag at all** (`tsc` refuses the placed tag: "cannot be used as a JSX component", a callback or an event handler), where
 *   the rule says nothing, or, for a type whose call signatures return what a component may (`Ref`, `Usable`, `Reducer`), refuses as well.
 *
 * Besides: the twelve probes D429 stated open (a tag typed as one of React's exotic components), now refused; the legitimate set
 * (Fragment, StrictMode, Suspense, a context's `Provider` and `Consumer`, `lazy(() => import(...))`, `RouterProvider`) accepted;
 * `interface Loop extends LazyExoticComponent<Loop> {}`, which recursed until ESLint crashed, read without a crash; `<route.Component />`
 * still refused. One ESLint run (`display-flow-lint.ts`, the repo's parser and project service) and one program of `tsc`, at load.
 */
import ts from "typescript";
import { expect, it } from "vitest";

import { flowGroups, type Group, type Probe } from "./display-flow-corpora";
import { lintFlow, type Outcome } from "./display-flow-lint";
import { RAW_HEADER, RAW_FLOW_FORMER_OPEN } from "./display-lint";
import { check } from "./program";

const FILE = "src/catalogue/probe-display.tsx";

/** What a placed tag comes to. */
type Kind = "refused" | "exempt" | "invalid";

/** One type: the arguments it is given (`react`'s generics are placed with `any` or `unknown`), the tag as written (`#` is its name; a
 * context's tags are given the props they need), its outcome, and what `raw-flow` says of it (`undefined`: nothing). */
interface Entry {
  readonly args?: string;
  readonly tag?: string;
  readonly kind: Kind;
  readonly says?: string;
}

const STRING = "string returned by a component";
const UNKNOWN = "unknown returned by a component";
const ANY = "any returned by a component";
const OPAQUE = "a tag of string, any or unknown type";
const WITH_VALUE = "<# value={undefined} />";
const EVENT = { args: "Element", kind: "invalid" } as const;

/** Every type `react` exports with a call or construct signature. */
const TABLE: Readonly<Record<string, Entry>> = {
  ElementType: { args: "any", kind: "refused", says: OPAQUE },
  ComponentType: { args: "any", kind: "refused", says: UNKNOWN },
  JSXElementConstructor: { args: "any", kind: "refused", says: STRING },
  RefCallback: { args: "unknown", kind: "invalid" },
  Ref: { args: "unknown", kind: "invalid", says: UNKNOWN },
  LegacyRef: { args: "unknown", kind: "invalid", says: UNKNOWN },
  ExoticComponent: { args: "any", kind: "refused", says: STRING },
  NamedExoticComponent: { args: "any", kind: "refused", says: STRING },
  ProviderExoticComponent: { args: "any", kind: "refused", says: STRING },
  Provider: { args: "unknown", tag: WITH_VALUE, kind: "refused", says: STRING },
  Consumer: { args: "unknown", tag: "<#>{() => null}</#>", kind: "refused", says: STRING },
  Context: { args: "unknown", tag: WITH_VALUE, kind: "exempt" },
  ProfilerOnRenderCallback: { kind: "invalid" },
  FC: { args: "any", kind: "refused", says: STRING },
  FunctionComponent: { args: "any", kind: "refused", says: STRING },
  ForwardedRef: { args: "unknown", kind: "invalid", says: UNKNOWN },
  ForwardRefRenderFunction: { args: "unknown, any", kind: "invalid", says: STRING },
  ComponentClass: { args: "any", kind: "refused", says: UNKNOWN },
  ClassicComponentClass: { args: "any", kind: "refused", says: UNKNOWN },
  ClassType: { args: "any, any, any", kind: "refused", says: OPAQUE },
  GetDerivedStateFromProps: { args: "any, any", kind: "invalid" },
  GetDerivedStateFromError: { args: "any, any", kind: "invalid" },
  ForwardRefExoticComponent: { args: "any", kind: "refused", says: STRING },
  MemoExoticComponent: { args: "any", kind: "refused", says: UNKNOWN },
  LazyExoticComponent: { args: "any", kind: "refused", says: UNKNOWN },
  SetStateAction: { args: "unknown", kind: "invalid", says: OPAQUE },
  Dispatch: { args: "unknown", kind: "invalid" },
  DispatchWithoutAction: { kind: "invalid" },
  ActionDispatch: { args: "[]", kind: "invalid" },
  Reducer: { args: "any, any", kind: "invalid", says: ANY },
  ReducerWithoutAction: { args: "any", kind: "refused", says: ANY },
  EffectCallback: { kind: "invalid" },
  TransitionFunction: { kind: "invalid" },
  TransitionStartFunction: { kind: "invalid" },
  Usable: { args: "unknown", kind: "invalid", says: STRING },
  EventHandler: { args: "any", kind: "invalid" },
  ReactEventHandler: EVENT,
  ClipboardEventHandler: EVENT,
  CompositionEventHandler: EVENT,
  DragEventHandler: EVENT,
  FocusEventHandler: EVENT,
  FormEventHandler: EVENT,
  ChangeEventHandler: { args: "Element", kind: "invalid" },
  InputEventHandler: EVENT,
  KeyboardEventHandler: EVENT,
  MouseEventHandler: EVENT,
  SubmitEventHandler: EVENT,
  TouchEventHandler: EVENT,
  PointerEventHandler: EVENT,
  UIEventHandler: EVENT,
  WheelEventHandler: EVENT,
  AnimationEventHandler: EVENT,
  ToggleEventHandler: EVENT,
  TransitionEventHandler: EVENT,
};

/** What `@types/react` gives, counted: the types with a signature, and, of the placed tags, the outcomes. */
const COUNTS = { types: 54, refused: 17, exempt: 1, invalid: 36, invalidRefused: 7, invalidSilent: 29 } as const;

/** The CODES of `tsc`: "cannot be used as a JSX component", and "does not have any construct or call signatures". */
const NOT_A_TAG = new Set([2786, 2604]);

/** The types `react` exports that have a call or construct signature, by name, through the checker: an interface, a type alias or a class, or
 * a union of which a member has one. Read from a program that imports `react`. */
function enumerate(): readonly string[] {
  const checked = check({ [FILE]: 'import type * as R from "react";\nexport type Placed = R.ReactNode;\n' });
  const { checker } = checked;
  const file = checked.program.getSourceFiles().find(({ fileName }) => /node_modules[\\/]@types[\\/]react[\\/]index\.d\.ts$/u.test(fileName));
  const module = file === undefined ? undefined : checker.getSymbolAtLocation(file);
  if (module === undefined) {
    throw new Error("@types/react is not in the program");
  }
  const signed = (type: ts.Type): boolean => type.getCallSignatures().length > 0 || type.getConstructSignatures().length > 0;
  const names: string[] = [];
  for (const exported of checker.getExportsOfModule(module)) {
    const symbol = (exported.flags & ts.SymbolFlags.Alias) !== 0 ? checker.getAliasedSymbol(exported) : exported;
    if ((symbol.flags & (ts.SymbolFlags.Interface | ts.SymbolFlags.TypeAlias | ts.SymbolFlags.Class)) === 0) {
      continue;
    }
    const type = checker.getDeclaredTypeOfSymbol(symbol);
    if ((type.isUnion() ? type.types : [type]).some(signed)) {
      names.push(symbol.name);
    }
  }
  return names;
}

const NAMES = enumerate();
const LISTED = NAMES.filter((name) => name in TABLE);

/** The probe of one type: its declaration and its tag, on one line (a line of the file is a probe's). */
const tagProbe = (name: string, index: number): Probe => {
  const entry = TABLE[name] as Entry;
  const at = `Tag${String(index)}`;
  const tag = (entry.tag ?? "<# />").replaceAll("#", at);
  return { id: name, code: `declare const ${at}: R.${name}${entry.args === undefined ? "" : `<${entry.args}>`}; export const placed${String(index)} = ${tag};`, expected: "ACCEPTED", why: `a ${name} placed as a tag` };
};

const TAGS: Group = { name: "tags", file: FILE, header: 'import type * as R from "react";', bare: false, probes: LISTED.map(tagProbe) };

/** The twelve probes D429 stated open, a tag typed as one of React's exotic components (display-lint.ts's `RAW_FLOW_FORMER_OPEN`). */
const D429 = RAW_FLOW_FORMER_OPEN.filter(({ id }) => /ExoticComponent|Provider<string>|ComponentClass/u.test(id));
const D429_GROUP: Group = { name: "d429", file: FILE, header: RAW_HEADER, bare: false, probes: D429.map(({ id, code }) => ({ id, code, expected: "REFUSED", why: "a tag typed as one of React's exotic components" })) };

/** The groups of the corpora the legitimate set, `Loop` and the route's members are in. */
const CORPUS_GROUPS = flowGroups().filter(({ name }) => ["exo-E", "exo-E15-noBase", "exo-route-members", "C-tags"].includes(name));

const RUN = await lintFlow({}, [TAGS, D429_GROUP, ...CORPUS_GROUPS]);

/** The diagnostics `tsc` gives each placed tag (by the probe's line), from the program of the same text. */
const DIAGNOSTICS = ((): ReadonlyMap<number, readonly number[]> => {
  const text = `${[TAGS.header, ...TAGS.probes.map(({ code }) => code)].join("\n")}\n`;
  const checked = check({ [FILE]: text });
  const source = checked.source(FILE);
  const byLine = new Map<number, number[]>();
  for (const diagnostic of checked.diagnostics(FILE)) {
    const line = source.getLineAndCharacterOfPosition(diagnostic.start ?? 0).line + 1;
    byLine.set(line, [...(byLine.get(line) ?? []), diagnostic.code]);
  }
  return byLine;
})();

const outcomesOf = (group: string): readonly Outcome[] => RUN.outcomes.filter((outcome) => outcome.group === group);
const flowOf = (outcome: Outcome): readonly string[] => outcome.reports.filter(({ rule }) => rule === "raw-flow").map(({ text }) => text);
const textOf = (outcome: Outcome): readonly string[] => outcome.reports.filter(({ rule }) => rule === "raw-text").map(({ text }) => text);

/** What a placed tag came to: `invalid` where `tsc` has a diagnostic on it, else `exempt` where the rule says nothing, else `refused`. */
function kindOf(outcome: Outcome, index: number): Kind {
  if ((DIAGNOSTICS.get(index + 2) ?? []).length > 0) {
    return "invalid";
  }
  return flowOf(outcome).length + textOf(outcome).length === 0 ? "exempt" : "refused";
}

it("R90f: every type react exports with a call or construct signature, placed as a tag, is refused, exempt or not a tag, each as the table says", () => {
  expect.hasAssertions();
  expect(RUN.fatal).toEqual([]);

  // The enumeration is the checker's, and the table names exactly it.
  expect(NAMES.length).toBe(COUNTS.types);
  expect(new Set(NAMES).size).toBe(NAMES.length);
  expect(NAMES.filter((name) => !(name in TABLE))).toEqual([]);
  expect(Object.keys(TABLE).filter((name) => !NAMES.includes(name))).toEqual([]);

  const tags = outcomesOf("tags");
  expect(tags.map(({ probe }) => probe.id)).toEqual(LISTED);
  const kinds = tags.map((outcome, index) => kindOf(outcome, index));

  // The partition, counted from what `tsc` and the rule said, and what the table says of each.
  const count = (kind: Kind): number => kinds.filter((found) => found === kind).length;
  expect({ refused: count("refused"), exempt: count("exempt"), invalid: count("invalid") }).toEqual({ refused: COUNTS.refused, exempt: COUNTS.exempt, invalid: COUNTS.invalid });
  expect(count("refused") + count("exempt") + count("invalid")).toBe(COUNTS.types);
  const invalid = tags.filter((_outcome, index) => kinds[index] === "invalid");
  expect({ refused: invalid.filter((outcome) => flowOf(outcome).length > 0).length, silent: invalid.filter((outcome) => flowOf(outcome).length === 0).length }).toEqual({ refused: COUNTS.invalidRefused, silent: COUNTS.invalidSilent });

  const wrong: string[] = [];
  tags.forEach((outcome, index) => {
    const name = outcome.probe.id;
    const entry = TABLE[name] as Entry;
    if (kinds[index] !== entry.kind) {
      wrong.push(`${name}: ${kinds[index] ?? ""}, not ${entry.kind}`);
    }
    const codes = DIAGNOSTICS.get(index + 2) ?? [];
    if (entry.kind === "invalid" ? !codes.some((code) => NOT_A_TAG.has(code)) : codes.length > 0) {
      wrong.push(`${name}: tsc says ${codes.join(", ")}`);
    }
    // The reason: every report of `raw-flow` on the tag is its `TAG:` line, and says what the table says.
    const said = flowOf(outcome);
    const want = entry.says === undefined ? [] : [`TAG: ${entry.says}`];
    if (said.length !== want.length || said.some((text, at) => !text.startsWith(want[at] ?? ""))) {
      wrong.push(`${name}: raw-flow says ${said.join(" | ")}, not ${want.join(" | ")}`);
    }
  });
  expect(wrong).toEqual([]);
});

it("R90f: the twelve tags typed as one of React's exotic components that D429 left open are refused, each by the rule's TAG: report", () => {
  expect.hasAssertions();
  expect(D429.length).toBe(12);
  const outcomes = outcomesOf("d429");
  expect(outcomes.length).toBe(12);
  for (const outcome of outcomes) {
    expect(flowOf(outcome).some((text) => text.startsWith("TAG: ")), outcome.probe.id).toBe(true);
  }
});

/** The probes of the corpora's group, by the first word of their ids. */
const named = (group: string, ids: readonly string[]): readonly Outcome[] => outcomesOf(group).filter(({ probe }) => ids.includes(probe.id.split(" ")[0] ?? ""));

it("R90f: Fragment, StrictMode, Suspense, a context's tags, lazy(() => import(...)) and RouterProvider are accepted, with no report of either rule", () => {
  expect.hasAssertions();
  const legitimate = [...named("exo-E", ["E01", "E02", "E03", "E04", "E05", "E06", "E07", "E08", "E12", "E13"]), ...named("C-tags", ["G1"])];
  expect(legitimate.map(({ probe }) => probe.id.split(" ")[0])).toEqual(["E01", "E02", "E03", "E04", "E05", "E06", "E07", "E08", "E12", "E13", "G1"]);
  for (const outcome of legitimate) {
    expect(outcome.reports.filter(({ rule }) => rule === "raw-flow" || rule === "raw-text"), outcome.probe.id).toEqual([]);
  }
});

it("R90f: a type that extends its own lazy tag (interface Loop extends LazyExoticComponent<Loop>) is read to its end, and the route's own members are still refused as tags", () => {
  expect.hasAssertions();
  // `Loop` recursed until ESLint crashed (the stack of `raw-text` itself, and `raw-flow`'s walk without a `seen` set): the group that holds it
  // is linted with `raw-text` off, and the run's having come to its end, with no fatal message, is the assertion.
  const loop = named("exo-E15-noBase", ["E15"]);
  expect(loop.length).toBe(1);
  expect(flowOf(loop[0] as Outcome)).toEqual([]);
  expect(RUN.fatal).toEqual([]);
  // `<route.Component />`, `<route.ErrorBoundary />` and the rest of a route's members are read, not exempted as a package's property.
  for (const outcome of named("exo-route-members", ["rv"])) {
    const id = outcome.probe.id.split(" ")[1] ?? "";
    if (["X1", "X2", "X3", "X4", "X5"].includes(id)) {
      expect(flowOf(outcome).some((text) => text.startsWith("TAG: ")), outcome.probe.id).toBe(true);
    }
  }
});
