/**
 * The slot corpus of R90g (`display/raw-flow` at the component slots, D419, D429; owner 2b-1L3): the leaf kinds a component can be, written with a raw
 * and with a clean body (and with their own `children`, where a kind can), placed at every kind of slot, with the expected class from the closed
 * form of `display-slots-table.ts`, which reads nothing of the rule's code (but for a `Context`'s slot, which it takes from R90f's behaviour: D429). The positions R90f's walk reads (in place, apart, `Object.assign`, a spread,
 * `Map.get`, a conditional, a tuple, `.map`, a default parameter, an assignment) are crossed with the slots and a payload that is a lazy.
 * One group is one probe file (`display-flow-lint.ts`).
 */
import { BODY_KINDS, type Body, classOf, invalidAt, LEAF_KINDS, type LeafKind, OWN_KINDS, SLOT_SAYS, type Verdict } from "./display-slots-table";
import type { Group, Probe } from "./display-flow-types";
import { exportGroup } from "./display-slots-exports";

/** The report counts pinned at the `Component` slot, by `kind body own`: a component with its own `children` is refused by the name's own report (P2, `viaValue`) and by the walk
 * where it is wrapped (`memo(Row)`, `lazy(Row)`), so that a rule that no longer reads P2 at a slot changes a count, and a `forwardRef` with a raw body is refused at its declaration
 * and at the slot. Every report of these probes is the name's, or a flow report (`PINNED_SAYS`). */
export const PINNED: Readonly<Record<string, number>> = {
  "fn raw own": 2,
  "fn clean own": 1,
  "lazy raw own": 3,
  "lazy clean own": 2,
  "memo raw own": 3,
  "memo clean own": 2,
  "forward-ref raw": 2,
};
const PINNED_SAYS = "^(a component with its own children|FLOW: )";

/** The path the slot groups are linted at. */
export const SLOT_FILE = "src/catalogue/probe-display.tsx";

/** The declarations the slot probes read: the packages' own values and types, a raw text, and a context of a component type. */
export const SLOT_HEADER = [
  'import { Component, createContext, forwardRef, Fragment, lazy, memo, StrictMode, Suspense, type ComponentClass, type ComponentType, type ConsumerProps, type Context, type ElementType, type FC, type ProviderProps, type ReactElement, type ReactNode } from "react";',
  'import { createHashRouter, Outlet, type RouteObject } from "react-router";',
  "declare const raw: string;",
  "declare const cond: boolean;",
  "declare const rt: RouteObject;",
  "declare function renderProp(p: { readonly render: (p: {}) => ReactNode | Promise<ReactNode> }): void;",
  "declare function Box(p: { readonly as: ElementType }): ReactElement | null;",
  "declare function anyProps(c: ComponentType<any>): void;",
  "declare function providerProps(c: ComponentType<ProviderProps<string>>): void;",
  "const CT = createContext<ComponentType | null>(null);",
].join("\n");

/** A slot: the expression that hands the value `v` to a component slot. */
export type Slot = (v: string) => string;

/** The kinds of slot (the places a package or the app calls a component or a render function from). */
export const SLOTS: Readonly<Record<string, Slot>> = {
  Component: (v) => `createHashRouter([{ path: "/", Component: ${v} }])`,
  ErrorBoundary: (v) => `createHashRouter([{ path: "/", ErrorBoundary: ${v} }])`,
  HydrateFallback: (v) => `createHashRouter([{ path: "/", HydrateFallback: ${v} }])`,
  "lazy function": (v) => `createHashRouter([{ path: "/", lazy: async () => ({ Component: ${v} }) }])`,
  "lazy object": (v) => `createHashRouter([{ path: "/", lazy: { Component: async () => ${v} } }])`,
  "render prop": (v) => `renderProp({ render: ${v} })`,
  "context value": (v) => `<CT value={${v}}><p>x</p></CT>`,
  assignment: (v) => `(rt.Component = ${v})`,
  // The slots whose props a `Context` fits or does not (a `Context<string>` is callable as its `Provider`, which takes `ProviderProps<string>`): an `ElementType` and a `ComponentType<any>` take any props,
  // `ComponentType<ProviderProps<string>>` takes those of a provider.
  "element type": (v) => `<Box as={${v}} />`,
  "any-props component": (v) => `anyProps(${v})`,
  "provider-props component": (v) => `providerProps(${v})`,
};

/** The slots of the plan's eight kinds (a route's three members, `lazy` in both forms, a render prop, a context's value and an assignment): the positions are crossed with these. */
export const BASE_SLOTS: readonly string[] = ["Component", "ErrorBoundary", "HydrateFallback", "lazy function", "lazy object", "render prop", "context value", "assignment"];

/** The text a body is. */
const text = (body: Body): string => (body === "raw" ? "raw" : "<p>x</p>");

/** An app function component named `name`, with the given body, and, where `own`, its own `children`. */
function appFunction(name: string, body: Body, own: boolean): string {
  if (own) {
    return `function ${name}({ children }: { readonly children?: ReactNode }) { return ${body === "raw" ? "raw" : "<div>{children}</div>"}; }`;
  }
  return body === "raw" ? `function ${name}() { return raw; }` : `function ${name}(): ReactElement { return <p>x</p>; }`;
}

/** A leaf: what to declare and the expression that is the value. A `generic` leaf is a function's parameter, so it has a function around the use. */
export interface Leaf {
  readonly decl: string;
  readonly value: string;
  readonly generic?: true;
}

/** A leaf of `kind` with `body`, its own `children` where `own`, its names made unique by `n`. */
export function leafOf(kind: LeafKind, body: Body, own: boolean, n: number): Leaf {
  const name = `Leaf${String(n)}`;
  const fn = `${name}Fn`;
  switch (kind) {
    case "fn":
      return { decl: appFunction(name, body, own), value: name };
    case "class":
      return { decl: `class ${name} extends Component { override render()${body === "raw" ? "" : ": ReactElement"} { return ${text(body)}; } }`, value: name };
    case "class-function":
      return {
        decl: `class ${name}C extends Component { override render()${body === "raw" ? "" : ": ReactElement"} { return ${text(body)}; } }\n${appFunction(fn, body, false)}`,
        value: `Object.assign(${name}C, ${fn})`,
      };
    case "pkg":
      return { decl: "", value: body === "raw" ? "String" : "Outlet" };
    case "fc":
      return { decl: `const ${name}: FC = () => ${text(body)};`, value: name };
    case "component-type":
      return { decl: `const ${name}: ComponentType = () => ${text(body)};`, value: name };
    case "component-class":
      return { decl: `const ${name}: ComponentClass = class extends Component { override render() { return ${text(body)}; } };`, value: name };
    case "lazy":
      return { decl: `${appFunction(fn, body, own)}\nconst ${name} = lazy(async () => ({ default: ${fn} }));`, value: name };
    case "memo":
      return { decl: `${appFunction(fn, body, own)}\nconst ${name} = memo(${fn});`, value: name };
    case "forward-ref":
      return { decl: `const ${name} = forwardRef<HTMLParagraphElement>(() => ${text(body)});`, value: name };
    case "exotic-fragment":
      return { decl: "", value: "Fragment" };
    case "exotic-suspense":
      return { decl: "", value: "Suspense" };
    case "exotic-strict":
      return { decl: "", value: "StrictMode" };
    case "context":
      return { decl: `const ${name} = createContext("a");`, value: name };
    case "provider":
      return { decl: `const ${name} = createContext("a");`, value: `${name}.Provider` };
    case "consumer":
      return { decl: `const ${name} = createContext("a");`, value: `${name}.Consumer` };
    case "forged":
      return {
        decl: `const ${name}P = lazy(async () => ({ default: (p: ProviderProps<string>) => ${text(body)} }));\nconst ${name}: Context<string> = Object.assign(${name}P, { Provider: ${name}P, Consumer: lazy(async () => ({ default: (p: ConsumerProps<string>) => ${text(body)} })) });`,
        value: name,
      };
    case "union":
      return { decl: `${appFunction(fn, body, own)}\nfunction ${name}Ok(): ReactElement { return <p>x</p>; }\nconst ${name} = cond ? ${fn} : ${name}Ok;`, value: name };
    case "optional":
      return { decl: `${appFunction(fn, body, own)}\nconst ${name}: typeof ${fn} | null = cond ? ${fn} : null;`, value: name };
    case "generic":
      return { decl: "", value: "c", generic: true };
    case "any":
      return { decl: `declare const ${name}: any;`, value: name };
  }
}

/** The code of one probe: the leaf's declarations, and the slot's use of its value, `export`ed under a name the probe's number makes unique. */
export function codeOf(leaf: Leaf, slot: Slot, n: number): string {
  const use = slot(leaf.value);
  const line = leaf.generic === true ? `export function g${String(n)}<T extends ComponentType>(c: T) { return ${use}; }` : `export const s${String(n)} = ${use};`;
  return leaf.decl === "" ? line : `${leaf.decl}\n${line}`;
}

const bodiesOf = (kind: LeafKind): readonly Body[] => (BODY_KINDS.includes(kind) ? ["raw", "clean"] : ["clean"]);

/** The reason a class is the table's: what the kind is read as. */
const reasonOf = (kind: LeafKind, body: Body, own: boolean, verdict: Verdict): string =>
  `${kind} (${BODY_KINDS.includes(kind) ? `${body} body` : "no body of its own"}${own ? ", own children" : ""}): ${verdict} by the closed form of the table, read as a tag is read (by type alone)`;

/** The leaf cases of a list of kinds: each kind with each body, and, for the kinds that can, with and without its own `children`. */
export function leafCases(kinds: readonly LeafKind[]): readonly { readonly kind: LeafKind; readonly body: Body; readonly own: boolean }[] {
  return kinds.flatMap((kind) => bodiesOf(kind).flatMap((body) => (OWN_KINDS.includes(kind) ? [false, true] : [false]).map((own) => ({ kind, body, own }))));
}

/** The grid of the leaf kinds across the slots: one group for each slot (a slot's probes share a file, so their names are numbered across it). The placements `tsc` accepts are the
 * probes (`placement: "valid"`, `r90g-leaf:<slot>`); those it rejects (`invalidAt`) are the groups `r90g-invalid:<slot>`, which the rule does not lint and the test holds rejected. */
export function leafGroups(kinds: readonly LeafKind[] = LEAF_KINDS, slots: readonly string[] = Object.keys(SLOTS), placement: "valid" | "invalid" = "valid"): readonly Group[] {
  return slots.map((slot) => {
    const probes: Probe[] = leafCases(kinds).flatMap(({ kind, body, own }, n) => {
      if (invalidAt(kind, body, slot) !== (placement === "invalid")) {
        return [];
      }
      const expected = classOf(kind, body, own, slot);
      const id = `${slot} ${kind} ${kind === "pkg" ? (body === "raw" ? "String" : "Outlet") : body}${own ? " own" : ""}`;
      const pinned = slot === "Component" ? PINNED[`${kind} ${body}${own ? " own" : ""}`] : undefined;
      const pins = pinned === undefined ? (expected === "REFUSED" ? { says: SLOT_SAYS } : {}) : { count: pinned, says: PINNED_SAYS };
      return [{ id, code: codeOf(leafOf(kind, body, own, n), SLOTS[slot] as Slot, n), expected, why: reasonOf(kind, body, own, expected), ...pins }];
    });
    return { name: `${placement === "valid" ? "r90g-leaf" : "r90g-invalid"}:${slot}`, file: SLOT_FILE, header: SLOT_HEADER, bare: false, probes };
  });
}

/** A position R90f's walk reads a value through: the declaration it needs, and the expression of the same value (`v`) it comes out as. */
export interface Position {
  readonly name: string;
  readonly make: (v: string, n: number) => { readonly decl: string; readonly value: string };
}

/** The positions (the relation kinds of the walk: a property, an element, an index, a call's return and parameter, what an iterable yields): the value
 * in place, apart, in a record, by `Object.assign`, spread, by `Map.get`, in a conditional, a tuple, `.map`, a default parameter and an assignment. */
export const POSITIONS: readonly Position[] = [
  { name: "in place", make: (v) => ({ decl: "", value: v }) },
  { name: "apart", make: (v, n) => ({ decl: `const ap${String(n)} = ${v};`, value: `ap${String(n)}` }) },
  { name: "record", make: (v, n) => ({ decl: `const rec${String(n)} = { C: ${v} };`, value: `rec${String(n)}.C` }) },
  { name: "Object.assign", make: (v) => ({ decl: "", value: `Object.assign({}, { C: ${v} }).C` }) },
  { name: "spread", make: (v) => ({ decl: "", value: `({ ...{ C: ${v} } }).C` }) },
  { name: "Map.get", make: (v) => ({ decl: "", value: `new Map([["x", ${v}]]).get("x")!` }) },
  { name: "conditional", make: (v) => ({ decl: "", value: `(cond ? ${v} : ${v})` }) },
  { name: "tuple", make: (v) => ({ decl: "", value: `([${v}, ${v}] as const)[0]` }) },
  { name: ".map", make: (v) => ({ decl: "", value: `[${v}].map((c) => c)[0]!` }) },
  { name: "default parameter", make: (v) => ({ decl: "", value: `((c = ${v}) => c)()` }) },
  { name: "assignment", make: (v, n) => ({ decl: `let as${String(n)} = ${v};`, value: `(as${String(n)} = ${v})` }) },
];

/** The positions crossed with the slots, for a payload that is a lazy with a raw or a clean body: refused where the body is raw, accepted where it is clean,
 * whatever the position and the slot. One group for each slot. */
export function positionGroups(slots: readonly string[] = BASE_SLOTS): readonly Group[] {
  return slots.map((slot) => {
    const probes: Probe[] = [];
    for (const body of ["raw", "clean"] as const) {
      for (const position of POSITIONS) {
        const n = probes.length;
        const leaf = leafOf("lazy", body, false, n);
        const placed = position.make(leaf.value, n);
        const expected = classOf("lazy", body, false);
        const decl = [leaf.decl, placed.decl].filter((part) => part !== "").join("\n");
        probes.push({
          id: `${slot} ${position.name} ${body}`,
          code: `${decl}\nexport const s${String(n)} = ${(SLOTS[slot] as Slot)(placed.value)};`,
          expected,
          why: `a lazy with a ${body} body, ${position.name}, at ${slot}: ${expected} whatever the position (the walk reads the value where it is handed to the slot)`,
          ...(expected === "REFUSED" ? { says: SLOT_SAYS } : {}),
        });
      }
    }
    return { name: `r90g-pos:${slot}`, file: SLOT_FILE, header: SLOT_HEADER, bare: false, probes };
  });
}

// ---- the named probes: ordinary code that stays accepted, the refusals by type, the classes of the plan's review, and the one stated residual

/** The declarations of the named probes. */
export const NAMED_HEADER = [
  'import { createContext, lazy, memo, forwardRef, Component, PureComponent, useContext, useMemo, useState, type ComponentType, type ComponentClass, type FC, type ReactElement, type ReactNode, type ElementType, type Provider, type Consumer, type ProviderProps, type ConsumerProps, type LazyExoticComponent, type MemoExoticComponent, type ForwardRefExoticComponent, type FunctionComponent, type NamedExoticComponent } from "react";',
  'import { createHashRouter, generatePath, Outlet, useRouteError, type RouteObject } from "react-router";',
  'import { Suspense } from "react";',
  "declare const raw: string;",
  "declare const cond: boolean;",
  "function Page(): ReactElement { return <p>x</p>; }",
  "function RawPage() { return raw; }",
  "declare function renderProp(p: { readonly render: (n: number) => ReactNode }): void;",
  "declare function onEach(f: (n: number) => ReactElement): void;",
  "declare function providerProps(c: ComponentType<ProviderProps<string>>): void;",
  "class RawClass extends Component { override render() { return raw; } }",
  "const LClean = lazy(async () => ({ default: Page }));",
  "declare function BoxH(p: { readonly as: ElementType }): ReactElement | null;",
  "const CTH = createContext<ComponentType | null>(null);",
  "declare const MemoCleanH: MemoExoticComponent<() => ReactElement>;",
  "declare const ForwardedH: ForwardRefExoticComponent<{}>;",
  "class CleanClassH extends Component { override render(): ReactElement { return <p>x</p>; } }",
].join("\n");

type Row = readonly [id: string, code: string, expected: "REFUSED" | "ACCEPTED" | "RESIDUAL", why: string, pins?: { readonly count?: number; readonly says?: string }];

const NAMED: readonly Row[] = [
  // Ordinary code the rule must keep accepting: a component read through its own clean signature, a clean lazy or memo (also nested), a module record, a HOC typed by its return.
  ["lazy of a clean memo", "const B2 = lazy(async () => ({ default: memo(Page) }));\nexport const b2 = createHashRouter([{ path: '/', Component: B2 }]);", "ACCEPTED", "a lazy is read through its `_result`, which is a memo, through its `type`: a clean body"],
  ["memo of a clean lazy", "const B3 = memo(lazy(async () => ({ default: Page })));\nexport const b3 = createHashRouter([{ path: '/', Component: B3 }]);", "ACCEPTED", "a memo is read through its `type`, which is a lazy, through its `_result`: a clean body"],
  ["error boundary as a function", "function RouteError(): ReactElement { const e = useRouteError(); return <p>{e === null ? 'a' : 'b'}</p>; }\nexport const b5 = createHashRouter([{ path: '/', Component: Page, ErrorBoundary: RouteError, HydrateFallback: () => null }]);", "ACCEPTED", "an ErrorBoundary must be a function component under R90 (app class components stay impossible): its own clean signature is read"],
  ["a Suspense shell around an Outlet", "function Shell(): ReactElement { return <Suspense fallback={null}><Outlet /></Suspense>; }\nexport const b6 = createHashRouter([{ path: '/', Component: Shell, children: [{ index: true, Component: Page }] }]);", "ACCEPTED", "an app component that renders a package's tags (their tags are read at their own positions)"],
  ["a route module through the function form of lazy", "declare function load(): Promise<{ readonly Component: () => ReactElement; readonly ErrorBoundary: () => ReactElement }>;\nexport const b7 = createHashRouter([{ path: '/', lazy: async () => { const m = await load(); return { Component: m.Component, ErrorBoundary: m.ErrorBoundary }; } }]);", "ACCEPTED", "a module record typed by what its components return (`() => ReactElement`: not a component target)"],
  ["a route module that exports a memo", "declare function load8(): Promise<{ readonly Component: ReturnType<typeof memo<() => ReactElement>> }>;\nexport const b8 = createHashRouter([{ path: '/', lazy: async () => ({ Component: (await load8()).Component }) }]);", "ACCEPTED", "a memo of a component that returns an element: its `type` is read"],
  ["a context of function components", "const CF9 = createContext<(() => ReactElement) | null>(null);\nexport const b9 = <CF9 value={Page}><p>x</p></CF9>;", "ACCEPTED", "a context's value whose type returns an element: not a component target"],
  ["a ComponentType context given a clean lazy", "const CC10 = createContext<ComponentType | null>(null);\nconst L10c = lazy(async () => ({ default: Page }));\nexport const b10 = <CC10 value={L10c}><p>x</p></CC10>;", "ACCEPTED", "a lazy of a clean component, read through its `_result`, at a component target"],
  ["a HOC typed by the function it returns", "function withZ(C: () => ReactElement): () => ReactElement { return () => <div>{C()}</div>; }\nexport const b11 = createHashRouter([{ path: '/', Component: withZ(Page) }]);", "ACCEPTED", "a result typed `() => ReactElement` is an app signature that returns an element"],
  ["a callback that builds routes from a promise", "declare const p4: Promise<{ readonly Page: () => ReactElement }>;\nexport const fp4 = p4.then((m): RouteObject => ({ path: '/', Component: m.Page }));", "ACCEPTED", "ordinary code, an app function given to a library"],
  ["a node factory for useMemo", "export function F3() { const n = useMemo((): ReactElement => <p>x</p>, []); return n; }", "ACCEPTED", "ordinary code"],
  ["array map to elements", "declare const ids: readonly string[];\nexport const fp5: readonly ReactElement[] = ids.map((i) => <p key={i}>x</p>);", "ACCEPTED", "ordinary code"],
  ["a package function cast to a slot-returning function", "export function F6() { const f: () => ReactElement | null = Outlet as () => ReactElement | null; return f(); }", "ACCEPTED", "an element or null returned: no text"],
  ["an app callback to a function that returns an element", "onEach((n) => <p>{n === 1 ? 'a' : 'b'}</p>);", "ACCEPTED", "ordinary code"],
  // Ordinary classes handed to other targets: none is a component target (the definition is narrow on purpose: round 2 of the plan's review).
  ["an Error subclass to a constructor parameter", "class E1 extends Error {}\nfunction isA(C: new (...a: never[]) => Error, x: unknown) { return x instanceof C; }\nexport const fp1 = isA(E1, null);", "ACCEPTED", "a construct signature whose instance has no render: no component target"],
  ["a custom element defined from an app class", "class W2 extends HTMLElement {}\ncustomElements.define('w-2', W2);", "ACCEPTED", "an ordinary class handed to the DOM's CustomElementConstructor"],
  ["an Error class in a Map of constructors", "class E8 extends Error {}\nexport const m8 = new Map<string, new () => Error>([['a', E8]]);", "ACCEPTED", "a Map of constructors, the instance has no render"],
  ["an Error subclass with a static node handed to a constructor type that holds a slot", "class E10 extends Error { static readonly label: ReactElement = <p>x</p>; }\nfunction takes(c: { new (...a: never[]): Error; readonly label: ReactNode }) { return c; }\nexport const fp10 = takes(E10);", "ACCEPTED", "the walk reaches the construct signature (the target holds a slot), whose instance has no render: no component target"],
  ["a Promise subclass as PromiseConstructorLike", "class Q9<T> extends Promise<T> {}\nexport const q9: PromiseConstructorLike = Q9;", "ACCEPTED", "a constructor of promises: no render"],
  // Refused by type, as at a tag.
  ["a HOC that returns an FC", "function withF(C: () => ReactElement): FC { return () => <div>{C()}</div>; }\nexport const b12 = createHashRouter([{ path: '/', Component: withF(Page) }]);", "REFUSED", "a result typed FC says only ReactNode, as an FC tag is read", { says: SLOT_SAYS }],
  ["a memo of a lazy with a raw body", "const B4 = memo(lazy(async () => ({ default: RawPage })));\nexport const b4 = createHashRouter([{ path: '/', Component: B4 }]);", "REFUSED", "a memo read through its `type`, a lazy through its `_result`: the raw body is read (two reports: the memo's call, the slot)", { count: 2, says: "^FLOW: " }],
  ["a real Provider at a ComponentType of its props", "const RC2 = createContext('a');\nexport const pc2: ComponentType<ProviderProps<string>> = RC2.Provider;", "REFUSED", "a Provider type is not exempt at a slot (the tags table refuses it as a tag): it returns a ReactNode", { says: SLOT_SAYS }],
  ["a raw lazy typed Consumer through a generic identity", "function id3<T>(x: T): T { return x; }\nconst LR3 = lazy(async () => ({ default: (p: ConsumerProps<string>) => raw }));\nexport const pc3: Consumer<string> = id3(LR3);\nexport const pc3u: ComponentType<ConsumerProps<string>> = pc3;", "REFUSED", "the raw lazy is read where it is handed to the Consumer-typed target", { says: SLOT_SAYS }],
  ["a raw lazy cast to Consumer", "const LR4 = lazy(async () => ({ default: (p: ConsumerProps<string>) => raw }));\nconst c4: Consumer<string> = LR4 as Consumer<string>;\nexport const pc4: ComponentType<ConsumerProps<string>> = c4;", "REFUSED", "as above, through an `as`", { says: SLOT_SAYS }],
  ["a Provider typed value at an ElementType prop", "declare const PV1: Provider<string>;\nfunction Box1({ as: As }: { readonly as: ElementType }) { return <p>{As === 'p' ? 1 : 2}</p>; }\nexport const pc1 = <Box1 as={PV1} />;", "REFUSED", "a Provider at a component target: refused by its type", { says: "FLOW: " }],
  ["a context of component type given a cast context", "const RC7 = createContext('a');\nconst CC7 = createContext<ComponentType | null>(null);\nexport const k7 = <CC7 value={RC7 as unknown as ComponentType}><p>x</p></CC7>;", "REFUSED", "an `as unknown` is opaque: refused where the walk cannot relate", { says: "a type too opaque to read" }],
  ["a package class as the Component", "export const s16 = createHashRouter([{ path: '/', Component: PureComponent }]);", "REFUSED", "a class is read as unknown", { says: SLOT_SAYS }],
  ["useContext of a ComponentType context at Component", "const CT23 = createContext<ComponentType | null>(null);\nexport function U23() { const C = useContext(CT23); return createHashRouter([{ path: '/', Component: C }]); }", "REFUSED", "a ComponentType is read by its type, as the tag is", { says: SLOT_SAYS }],
  ["Number as a render prop", "renderProp({ render: Number });", "REFUSED", "a package function read by its declared return (number)", { says: SLOT_SAYS }],
  ["a memo of a raw function as an ElementType prop", "function Box({ as: As }: { readonly as: ElementType }) { return <p>{As === 'p' ? 1 : 2}</p>; }\nexport const n2 = <Box as={memo(RawPage)} />;", "REFUSED", "ElementType is a component target: the memo is read through its `type`", { says: SLOT_SAYS }],
  // Probes written from an operator pass over `display-slots.mjs` and the branch of `edges` (hand-made mutants that no corpus probe killed): each names one reading of the plan's algorithm.
  ["an app type named Context with a package signature", "interface Context extends Provider<string> {}\ndeclare const AC1: Context;\nproviderProps(AC1);", "REFUSED", "only a Context a package declares is exempt by type (an app type of the same name is read as a Provider: a ReactNode), here at the slot whose props a provider fits", { says: SLOT_SAYS }],
  ["a union of a Context and a clean function", "const RC5 = createContext('a');\nproviderProps(cond ? RC5 : Page);", "ACCEPTED", "a union is read member by member: the Context is exempt by type (the slot's props are a provider's) and the clean function is read through its own signature"],
  ["a package function intersected with an app function", "declare const FP: FC & (() => ReactElement);\nexport const o3 = createHashRouter([{ path: '/', Component: FP }]);", "REFUSED", "a function is read through its own signature only where every call signature is the app's: the FC's returns a ReactNode", { says: SLOT_SAYS }],
  ["a package's `_result` kept beside an app signature that returns an element", "declare const PL: Pick<LazyExoticComponent<() => string>, '_result'> & (() => ReactElement);\nexport const o4 = createHashRouter([{ path: '/', Component: PL }]);", "REFUSED", "an app signature alone is no reason to read the type through it: a package's `_result` is read first, as at a tag, and its body is raw", { says: SLOT_SAYS }],
  ["a package's `type` kept beside an app signature that returns an element", "declare const PM: Pick<MemoExoticComponent<() => string>, 'type'> & (() => ReactElement);\nexport const o5 = createHashRouter([{ path: '/', Component: PM }]);", "REFUSED", "as above, a package's `type`, read as a memo's", { says: SLOT_SAYS }],
  ["a class given where the instance's second render overload returns a slot", "class K8 { render(): ReactElement { return <p>x</p>; } }\ndeclare function mountA(c: new () => { render(a: 1): void; render(a: 2): ReactNode }): void;\nmountA(K8);", "REFUSED", "every call signature of the instance's render is read, not the first alone: a class is read as unknown", { says: SLOT_SAYS }],
  ["a raw lazy given where the second call signature returns a slot", "const LR9 = lazy(async () => ({ default: RawPage }));\ndeclare function mountB(f: { (a: 1): void; (a: 2): ReactNode }): void;\nmountB(LR9);", "REFUSED", "every call signature of the target is read, both as the predicate and as what the value is read against: the raw body", { says: SLOT_SAYS }],
  ["a lazy of a union of a clean and a raw component, the clean one first", "declare const UL1: LazyExoticComponent<(() => ReactElement) | (() => string)>;\nexport const o10 = createHashRouter([{ path: '/', Component: UL1 }]);", "REFUSED", "every member of the lazy's `_result` is read, not the first alone: the raw body", { says: SLOT_SAYS }],
  ["a lazy of a union of a raw and a clean component, the raw one first", "declare const UL2: LazyExoticComponent<(() => string) | (() => ReactElement)>;\nexport const o11 = createHashRouter([{ path: '/', Component: UL2 }]);", "REFUSED", "every member of the lazy's `_result` is read, whichever order the checker holds them in: the raw body", { says: SLOT_SAYS }],
  // Round 1 of PR 217's review: the mutants it made that no probe killed, and the class merged with a function.
  ["a class given where the second construct signature's instance renders", "class K12 extends Component { override render() { return raw; } }\ndeclare function mount12(c: { new (a: 1): {}; new (p: {}): Component }): void;\nmount12(K12);", "REFUSED", "every construct signature of the target is read, not the first alone: the class is read as unknown", { says: SLOT_SAYS }],
  ["a class given where the instance is a mapped type", "class K13 { render(): ReactElement { return <p>x</p>; } }\ndeclare function mount13(c: new () => Readonly<{ render(): ReactNode }>): void;\nmount13(K13);", "REFUSED", "an instance whose `render` has no declaration of its own (a mapped type) is read all the same", { says: SLOT_SAYS }],
  ["a function and a package function in the reverse order", "declare const FP14: (() => ReactElement) & FC;\nexport const o14 = createHashRouter([{ path: '/', Component: FP14 }]);", "REFUSED", "every call signature must be the app's for a function to be read through its own: the FC's returns a ReactNode (the order of an intersection does not decide)", { says: SLOT_SAYS }],
  ["overloaded app signatures beside a package `_result`", "declare const PL15: Pick<LazyExoticComponent<() => string>, '_result'> & { (): ReactElement; (a: 1): ReactElement };\nexport const o15 = createHashRouter([{ path: '/', Component: PL15 }]);", "REFUSED", "a package's `_result` is read first however many signatures the app gives beside it: the raw body", { says: SLOT_SAYS }],
  ["a class merged with a function by Object.assign", "class K16 extends Component { override render() { return raw; } }\nfunction F16(): ReactElement { return <p>x</p>; }\nexport const o16 = createHashRouter([{ path: '/', Component: Object.assign(K16, F16) }]);", "REFUSED", "any construct signature makes a class (React constructs it and renders its `render`): read as unknown, whatever the function beside it", { says: SLOT_SAYS }],
  ["a class and a function by a mixin helper", "class K17 extends Component { override render() { return raw; } }\nfunction F17(): ReactElement { return <p>x</p>; }\ndeclare function mix<A, B>(a: A, b: B): A & B;\nexport const o17 = createHashRouter([{ path: '/', Component: mix(K17, F17) }]);", "REFUSED", "the same by type: `A & B` has a construct signature", { says: SLOT_SAYS }],
  ["a class merged with a function, as a tag", "class K18 extends Component { override render() { return raw; } }\nfunction F18(): ReactElement { return <p>x</p>; }\nconst X18 = Object.assign(K18, F18);\nexport const o18 = <X18 />;", "REFUSED", "the tag's reading (`tagReturns`, shared) reads a class as unknown even where it has a call signature too: refused", { says: "^TAG: unknown returned by a component" }],
  // Round 2 of PR 217's review (MA1): a merged value is read by each of its readings (a class, a lazy, a memo, an app function, a property), none dropped for another: React dispatches on `typeof type === 'function'` and then
  // `prototype.isReactComponent`, not on `$$typeof`, so a value that is a class, a function and a lazy at once is all three. All were accepted at the head of round 1.
  ["a class merged with a lazy", "export const rh1 = createHashRouter([{ path: '/', Component: Object.assign(RawClass, LClean) }]);", "REFUSED", "a class is a class whatever else the value is (`Object.assign` gives `typeof RawClass & Lazy`): read as unknown, beside the lazy's clean `_result`", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a class merged with a memo", "export const rh2 = createHashRouter([{ path: '/', Component: Object.assign(RawClass, memo(Page)) }]);", "REFUSED", "the same with a memo: the class is read beside the memo's `type`", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a class merged with a lazy, as a tag", "const XH3 = Object.assign(RawClass, LClean);\nexport const rh3 = <XH3 />;", "REFUSED", "the shared reader (`tagReturns`) reads every reading of the value at a tag too", { says: "^TAG: unknown returned by a component" }],
  ["a raw function merged with a lazy", "export const rh4 = createHashRouter([{ path: '/', Component: Object.assign(RawPage, LClean) }]);", "REFUSED", "the function's own raw signature is read beside the lazy's clean `_result` (React calls the function)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a raw function merged with a memo", "export const rh5 = createHashRouter([{ path: '/', Component: Object.assign(RawPage, memo(Page)) }]);", "REFUSED", "the function's own raw signature is read beside the memo's clean `type`", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a raw function merged with a lazy, as a tag", "const XH6 = Object.assign(RawPage, LClean);\nexport const rh6 = <XH6 />;", "REFUSED", "the shared reader reads the function's signature beside the lazy's `_result`, at a tag", { says: "^TAG: string returned by a component" }],
  ["a raw function merged with a lazy, at an ElementType", "export const rh7 = <BoxH as={Object.assign(RawPage, LClean)} />;", "REFUSED", "the same at an `ElementType` prop", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a raw function merged with a lazy, as a context's value", "export const rh8 = <CTH value={Object.assign(RawPage, LClean)}><p>x</p></CTH>;", "REFUSED", "the same as the value of a context of a `ComponentType`", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a class merged with a lazy, at ErrorBoundary", "export const rh9 = createHashRouter([{ path: '/', ErrorBoundary: Object.assign(RawClass, LClean) }]);", "REFUSED", "the same at the route's `ErrorBoundary`", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a class merged with a lazy by a mixin helper", "declare function mixH<A, B>(a: A, b: B): A & B;\nexport const rh10 = createHashRouter([{ path: '/', Component: mixH(RawClass, LClean) }]);", "REFUSED", "the same by type: `A & B` has a construct signature and a lazy's `_result`", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a declared class type intersected with a clean lazy", "declare const XH11: typeof RawClass & LazyExoticComponent<() => ReactElement>;\nexport const rh11 = createHashRouter([{ path: '/', Component: XH11 }]);", "REFUSED", "the same as a declared type", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a lazy with an app signature that returns text", "declare const XH12: LazyExoticComponent<() => ReactElement> & (() => string);\nexport const rh12 = createHashRouter([{ path: '/', Component: XH12 }]);", "REFUSED", "a package's `_result` is read, and so is an app-declared signature beside it: the text it returns", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["an interface that extends a lazy and calls with text", "interface EH13 extends LazyExoticComponent<() => ReactElement> { (): string }\ndeclare const XH13: EH13;\nexport const rh13 = createHashRouter([{ path: '/', Component: XH13 }]);", "REFUSED", "the same as an interface: the signature of its own returns text", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a lazy given a component member that is raw", "declare function mountS2(c: ComponentType & { readonly Fallback: ComponentType }): void;\nmountS2(Object.assign(LClean, { Fallback: RawPage }));", "REFUSED", "the component reading adds to the walk and drops nothing: the properties of a value are still related to the target's", { says: "Fallback: a function that returns" }],
  ["a lazy given a render member that is raw", "declare function mountS3(c: ComponentType & { readonly label: () => ReactNode }): void;\nmountS3(Object.assign(LClean, { label: () => raw }));", "REFUSED", "the same for a render function member", { says: "label: a function that returns" }],
  ["a lazy given a node member that is raw", "declare function mountS5(c: ComponentType & { readonly fallback: ReactNode }): void;\nmountS5(Object.assign(LClean, { fallback: raw }));", "REFUSED", "the same for a node member: text into a `ReactNode`", { says: "fallback: string" }],
  ["a memo given a component member that is raw", "declare function mountS6(c: ComponentType & { readonly Fallback: ComponentType }): void;\nmountS6(Object.assign(memo(Page), { Fallback: RawPage }));", "REFUSED", "the same for a memo", { says: "Fallback: a function that returns" }],
  ["a lazy given a node member of a compound target", "interface SlottedH { (p: {}): ReactNode; readonly header: ReactNode }\ndeclare function mountS7(c: SlottedH): void;\nmountS7(Object.assign(LClean, { header: raw }));", "REFUSED", "the same where the target is an interface with a call signature and a member", { says: "header: string" }],
  ["a package function that returns any, given where an element is returned", "declare function takesElement(f: (s: string) => ReactElement): void;\ntakesElement(JSON.parse);", "ACCEPTED", "D419 trusts a package's `any` (its result is the package's; at run time `JSON.parse` may return a text, and the rule does not read it), and a callback that returns an element is no component target: a type that is none must not be read as one (`target-always` reads `any` into `ReactElement`)"],
  ["a package function that returns any, assigned where an element is returned", "export const pf2: (s: string) => ReactElement = JSON.parse;", "ACCEPTED", "the same by assignment: D419 trusts a package's `any`, and the callback type is no component target"],
  // Round 3 of PR 217's review (MA2): a wrapper merged with a package's or the default lib's function is read by that function too: every call signature but the one the wrapper itself inherits (React's `ExoticComponent`'s, found by its declaration). The text those functions return reached the DOM at every slot and at a tag.
  ["a render prop given a lib function that returns text", "renderProp({ render: encodeURIComponent });", "REFUSED", "the part alone (u01): the lib's function returns a `string`", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["an ElementType given JSON.stringify", "export const bu3 = <BoxH as={JSON.stringify} />;", "REFUSED", "the part alone (u03)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["an ErrorBoundary given JSON.stringify", "export const bu9 = createHashRouter([{ path: '/', ErrorBoundary: JSON.stringify }]);", "REFUSED", "the part alone (u09)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a context value given JSON.stringify", "export const bu10 = <CTH value={JSON.stringify}><p>x</p></CTH>;", "REFUSED", "the part alone (u10)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a lazy merged with a lib function that returns text, at Component", "export const bw2 = createHashRouter([{ path: '/', Component: Object.assign(encodeURIComponent, LClean) }]);", "REFUSED", "the merged value is a function (React dispatches on `typeof type === 'function'`) and renders the text `encodeURIComponent` returns (round 3 measured `%5Bobject%20Object%5D` with `react-dom/server`): every call signature but the wrapper's own is read (w02)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a memo merged with a lib function that returns text, at Component", "export const bw3 = createHashRouter([{ path: '/', Component: Object.assign(encodeURIComponent, memo(Page)) }]);", "REFUSED", "the same with a memo (w03)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a lazy merged with JSON.stringify, at ErrorBoundary", "export const bw4 = createHashRouter([{ path: '/', ErrorBoundary: Object.assign(JSON.stringify, LClean) }]);", "REFUSED", "the same at the route's `ErrorBoundary` (w04)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a lazy merged with a react-router function, at Component", "export const bw11 = createHashRouter([{ path: '/', Component: Object.assign(generatePath, LClean) }]);", "REFUSED", "a router's function returns a `string` (w11)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a memo merged with escape, at HydrateFallback", "export const bw13 = createHashRouter([{ path: '/', HydrateFallback: Object.assign(escape, MemoCleanH) }]);", "REFUSED", "the same at `HydrateFallback`, a declared memo (w13)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a render prop given a lib function merged with a lazy", "renderProp({ render: Object.assign(encodeURIComponent, LClean) });", "REFUSED", "the same at a render prop (u02)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a render prop given a bound lib function merged with a memo", "renderProp({ render: Object.assign((1).toFixed.bind(1), memo(Page)) });", "REFUSED", "a `.bind` result is a function that returns text (u08)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["an ElementType given JSON.stringify merged with a memo", "export const bu4 = <BoxH as={Object.assign(JSON.stringify, memo(Page))} />;", "REFUSED", "the same at an `ElementType` prop (u04)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a context value given JSON.stringify merged with a lazy", "export const bu11 = <CTH value={Object.assign(JSON.stringify, LClean)}><p>x</p></CTH>;", "REFUSED", "the same as a context's value (u11)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["JSON.stringify merged with a memo, as a tag", "const XU6 = Object.assign(JSON.stringify, memo(Page));\nexport const tu6 = <XU6 />;", "REFUSED", "the shared reader at a tag: R90f's own path (u06)", { says: "^TAG: " }],
  ["a declared lazy intersected with an FC", "declare const XV1: LazyExoticComponent<() => ReactElement> & FC;\nexport const bv1 = createHashRouter([{ path: '/', Component: XV1 }]);", "REFUSED", "an `FC`'s call signature is a function's (not the wrapper's own: it is declared by `FunctionComponent`) and returns a `ReactNode`, read beside the lazy's `_result` (v01)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a declared memo intersected with an FC", "declare const XV2: MemoExoticComponent<() => ReactElement> & FC;\nexport const bv2 = createHashRouter([{ path: '/', Component: XV2 }]);", "REFUSED", "the same with a memo (v02)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a declared lazy intersected with a forwardRef's type", "declare const XV4: LazyExoticComponent<() => ReactElement> & ForwardRefExoticComponent<{}>;\nexport const bv4 = createHashRouter([{ path: '/', Component: XV4 }]);", "REFUSED", "a `forwardRef`'s type shares the wrapper's own call signature (`ExoticComponent`'s) and cannot be told from it by declaration: a wrapper that carries one is read as unknown, fail closed (stated; a `forwardRef` is refused whatever its body) (v04)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a declared lazy intersected with an FC, as a tag", "declare const XV6: LazyExoticComponent<() => ReactElement> & FC;\nexport const tv6 = <XV6 />;", "REFUSED", "the same at a tag (v06)", { says: "^TAG: " }],
  ["a declared FC alone", "declare const XV7: FC;\nexport const bv7 = createHashRouter([{ path: '/', Component: XV7 }]);", "REFUSED", "stated: an `FC`, `ComponentType` or `forwardRef` type is refused whatever its body (v07)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a declared forwardRef's type alone", "export const bv8 = createHashRouter([{ path: '/', Component: ForwardedH }]);", "REFUSED", "stated: refused whatever its body (v08)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["an interface that extends a lazy and an FC", "interface LFH extends LazyExoticComponent<() => ReactElement>, FunctionComponent {}\ndeclare const XF9: LFH;\nexport const bf9 = createHashRouter([{ path: '/', Component: XF9 }]);", "REFUSED", "the same as an interface (f09)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a lazy intersected with a memo that returns text", "declare const XK16: LazyExoticComponent<() => ReactElement> & MemoExoticComponent<() => string>;\nexport const bk16 = createHashRouter([{ path: '/', Component: XK16 }]);", "REFUSED", "a member carries two wrappers and reads each: the memo's `type` beside the lazy's `_result` (K16)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a lazy intersected with a memo that returns text, as a tag", "declare const XK16T: LazyExoticComponent<() => ReactElement> & MemoExoticComponent<() => string>;\nexport const tk16 = <XK16T />;", "REFUSED", "the same at a tag (K16t)", { says: "^TAG: " }],
  ["a memo of a union of a clean and a raw component", "declare const XK11: MemoExoticComponent<(() => ReactElement) | (() => string)>;\nexport const bk11 = createHashRouter([{ path: '/', Component: XK11 }]);", "REFUSED", "every member of the memo's `type` is read, not the first alone: the memo twin of the lazy's (K11b)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a lazy under a mapped wrapper intersected with a class", "declare const XK18: Readonly<LazyExoticComponent<() => ReactElement>> & typeof RawClass;\nexport const bk18 = createHashRouter([{ path: '/', Component: XK18 }]);", "REFUSED", "a mapped wrapper drops the call signatures, and the class is read as unknown all the same, not as the lazy's clean `_result` alone (K18)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a picked lazy intersected with a clean class", "declare const XK18B: Pick<LazyExoticComponent<() => ReactElement>, '_result' | '$$typeof'> & typeof CleanClassH;\nexport const bk18b = createHashRouter([{ path: '/', Component: XK18B }]);", "REFUSED", "a class is a class whatever its body or the wrapper beside it (K18b)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a class whose render has overloads, given to a target of two overloads", "class KR17 extends Component { override render(): string; override render(x: number): number; override render(x?: number): string | number { return x ?? raw; } }\ndeclare function mk17(c: new (p: {}) => { render(): ReactNode; render(x: number): number }): void;\nmk17(KR17);", "REFUSED", "every overload of the target instance's `render` is read, the last included: the first returns a `ReactNode` (K17)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["an app interface named ExoticComponent beside a lazy, as a tag", "interface ExoticComponent { (): string }\ndeclare const XN3: LazyExoticComponent<() => ReactElement> & ExoticComponent;\nexport const tn3 = <XN3 />;", "REFUSED", "a signature is the wrapper's own by the declaration React's `ExoticComponent` has, never by a name: an app's interface of that name returns text and is read. At a tag, where no argument flow reads the signature (at a slot R90f's walk does), the shared reader is the only one (N3)", { says: "^TAG: " }],
  // Round 4 of PR 217's review (m3, m1): a `forwardRef`'s type beside a function is refused wherever nothing wraps, and a function widened before a merge is the stated residual.
  ["a forwardRef's type beside a function, as a tag", "declare const XA3: ForwardRefExoticComponent<{}> & (() => ReactElement);\nexport const ta3 = <XA3 />;", "REFUSED", "a `forwardRef`'s type is refused whatever a function beside it returns: its own signature is read where nothing wraps (no `_result`, no memo `type`), never skipped as a wrapper's inherited one (KA3: the mutant that skips it everywhere accepts it)", { says: "^TAG: " }],
  ["a forwardRef's type beside a function, at a route's Component", "declare const XA3B: ForwardRefExoticComponent<{}> & (() => ReactElement);\nexport const ba3 = createHashRouter([{ path: '/', Component: XA3B }]);", "REFUSED", "the same at a slot (KA3b)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a named exotic component beside a function, as a tag", "declare const XA3C: NamedExoticComponent<{}> & (() => ReactElement);\nexport const ta3c = <XA3C />;", "REFUSED", "`NamedExoticComponent` has the `ExoticComponent` call signature, read where nothing wraps (KA3c)", { says: "^TAG: " }],
  ["a picked propTypes of a forwardRef's type beside a function, as a tag", "declare const XA4: Pick<ForwardRefExoticComponent<{}>, 'propTypes'> & (() => ReactElement);\nexport const ta4 = <XA4 />;", "ACCEPTED", "the part carries `propTypes` and no call signature, so nothing of it is read: a type that is not a `forwardRef`'s (it has no signature) beside a clean function. A reading that refused any `propTypes` would refuse it (KA4: stricter, harmless)"],
  ["a lib function widened to {} then merged with a lazy", "const wu1: {} = encodeURIComponent;\nexport const wr1 = createHashRouter([{ path: '/', Component: Object.assign(wu1, LClean) }]);", "RESIDUAL", "a function flowed into a type that does not say so (R91's twin, D429): `tsc` gives the merge exactly a lazy's type, so no reader of the type sees the function. Stated, not read; 423cca1 and `main` accept it too"],
  ["JSON.stringify widened to object then merged with a memo", "const wu2: object = JSON.stringify;\nexport const wr2 = createHashRouter([{ path: '/', Component: Object.assign(wu2, memo(Page)) }]);", "RESIDUAL", "a function flowed into a type that does not say so (R91's twin, D429): `tsc` gives the merge exactly a lazy's type, so no reader of the type sees the function. Stated, not read; 423cca1 and `main` accept it too"],
  ["a lib function widened to Function then merged with a lazy", "const wu3: Function = encodeURIComponent;\nexport const wr3 = createHashRouter([{ path: '/', Component: Object.assign(wu3, LClean) }]);", "RESIDUAL", "a function flowed into a type that does not say so (R91's twin, D429): `tsc` gives the merge exactly a lazy's type, so no reader of the type sees the function. Stated, not read; 423cca1 and `main` accept it too"],
  ["an app's raw component widened to {} then merged with a lazy", "const wu5: {} = RawPage;\nexport const wr5 = createHashRouter([{ path: '/', Component: Object.assign(wu5, LClean) }]);", "RESIDUAL", "a function flowed into a type that does not say so (R91's twin, D429): `tsc` gives the merge exactly a lazy's type, so no reader of the type sees the function. Stated, not read; 423cca1 and `main` accept it too"],
  ["a lib function cast to {} then merged with a lazy", "export const wr26 = createHashRouter([{ path: '/', Component: Object.assign(encodeURIComponent as {}, LClean) }]);", "RESIDUAL", "a function flowed into a type that does not say so (R91's twin, D429): `tsc` gives the merge exactly a lazy's type, so no reader of the type sees the function. Stated, not read; 423cca1 and `main` accept it too"],
  ["a lib function widened by a map of {} then merged with a lazy", "const wm4 = new Map<string, {}>([['a', encodeURIComponent]]);\nexport const wr4 = createHashRouter([{ path: '/', Component: Object.assign(wm4.get('a')!, LClean) }]);", "RESIDUAL", "a function flowed into a type that does not say so (R91's twin, D429): `tsc` gives the merge exactly a lazy's type, so no reader of the type sees the function. Stated, not read; 423cca1 and `main` accept it too"],
  ["a raw component widened by useState<{}> then merged with a memo", "export function WC5() { const [wu] = useState<{}>(() => RawPage); return createHashRouter([{ path: '/', Component: Object.assign(wu, memo(Page)) }]); }", "RESIDUAL", "a function flowed into a type that does not say so (R91's twin, D429): `tsc` gives the merge exactly a lazy's type, so no reader of the type sees the function. Stated, not read; 423cca1 and `main` accept it too"],
  ["a Function widened lib function merged with a memo, as a tag", "const ww7: Function = JSON.stringify;\nconst WX7 = Object.assign(ww7, memo(Page));\nexport const wt7 = <WX7 />;", "RESIDUAL", "a function flowed into a type that does not say so (R91's twin, D429): `tsc` gives the merge exactly a lazy's type, so no reader of the type sees the function. Stated, not read; 423cca1 and `main` accept it too"],
  // Round 2 of PR 217's review (m1, m2): a default-lib constructor with both signatures is a class and is refused (stated, not exempted: fails closed), and the readings of a target that three hand-made mutants changed unseen.
  ["Boolean as a render prop", "renderProp({ render: Boolean });", "REFUSED", "`Boolean` (the default lib's `BooleanConstructor`) has a call and a construct signature: a class is read as unknown. Stated, not exempted (it fails closed): a default-lib constructor with both signatures is a class", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a call-and-construct target given a class with a function", "declare function mountK4(c: { (p: {}): ReactElement; new (p: {}): { render(): ReactNode } }): void;\nmountK4(Object.assign(RawClass, Page));", "REFUSED", "a target with both signatures is a component target by its construct signature too (the instance renders a slot), where the call signature's return is not one", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a generic render prop given a raw lazy", "declare const LRawK5: LazyExoticComponent<() => string>;\ndeclare function renderK5(p: { readonly render: <U extends object>(x: U) => ReactNode }): void;\nrenderK5({ render: LRawK5 });", "REFUSED", "a generic call signature of a target is read (a target of a generic render function is a component target)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a two-parameter render prop given a raw lazy", "declare const LRawK24: LazyExoticComponent<() => string>;\ndeclare function renderK24(p: { readonly render: (a: number, b: number) => ReactNode }): void;\nrenderK24({ render: LRawK24 });", "REFUSED", "a target of two parameters is a component target (its parameters do not matter, only what it returns)", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a class with a constructor of its own merged with a function", "class KC6 extends Component { constructor(p: {}) { super(p); } override render() { return raw; } }\nfunction FC6(): ReactElement { return <p>x</p>; }\nexport const rk6 = createHashRouter([{ path: '/', Component: Object.assign(KC6, FC6) }]);", "REFUSED", "a class that declares its own constructor has exactly one construct signature (none inherited alone): any construct signature makes a class", { says: "a component that returns|a function that returns|a type too opaque to read" }],
  ["a class with a constructor of its own merged with a function, as a tag", "class KC7 extends Component { constructor(p: {}) { super(p); } override render() { return raw; } }\nfunction FC7(): ReactElement { return <p>x</p>; }\nconst XC7 = Object.assign(KC7, FC7);\nexport const rk7 = <XC7 />;", "REFUSED", "the same at a tag", { says: "^TAG: unknown returned by a component" }],
  // The stated residual (D419): a value that lies about its type.
  ["a declared constant that lies", "declare const Lie1: () => ReactElement;\nexport const l1 = createHashRouter([{ path: '/', Component: Lie1 }]);", "RESIDUAL", "a type that lies (`declare const C: () => ReactElement`, D419): its body is not known, and the type says an element is returned"],
  ["a raw function downcast to an element function", "declare const f2: () => ReactElement | string;\nconst Lie2 = f2 as () => ReactElement;\nexport const l2 = createHashRouter([{ path: '/', Component: Lie2 }]);", "RESIDUAL", "a type that lies (`as` between compatible types, D419): the downcast erases that the function may return text"],
  ["a raw function cast through unknown to an element function", "const Lie3 = RawPage as unknown as () => ReactElement;\nexport const l3 = createHashRouter([{ path: '/', Component: Lie3 }]);", "REFUSED", "the compilable spelling of the lie between incompatible types: an `as unknown` is opaque, refused where the walk cannot relate (D419)", { says: "a type too opaque to read" }],
  ["a generic render item given String", "declare function list<R extends ReactNode>(p: { readonly item: (n: number) => R }): void;\nlist({ item: String });", "RESIDUAL", "R90f's stated residual (a type parameter inside a compound parameter type), not a component target's: R is instantiated to string"],
];

/** The named probes as the group they are linted in. */
export const namedGroup = (): Group => ({
  name: "r90g-named",
  file: SLOT_FILE,
  header: NAMED_HEADER,
  bare: false,
  probes: NAMED.map(([id, code, expected, why, pins]) => ({ id, code, expected, why, ...pins })),
});

/** The named probe that augments `react` (y01, round 4's review, m2): in a file of its own, as a `declare module` is of the whole program. An app's `interface ExoticComponent<P>` merged into React's
 * is not React's declaration: its signature, which returns text, is no wrapper's own and is read. */
export const augmentedGroup = (): Group => ({
  name: "r90g-named-augmented",
  file: SLOT_FILE,
  header: `${NAMED_HEADER}\ndeclare module 'react' { interface ExoticComponent<P> { (props: P, legacy: 1): string } }`,
  bare: false,
  probes: [
    {
      id: "a module augmentation of React's ExoticComponent beside a lazy, as a tag",
      code: "export const ty01 = <LClean />;",
      expected: "REFUSED",
      why: "a declaration of `ExoticComponent` in the app's file (`declare module 'react'`) is not React's: its signature is read, so the lazy that carries it is refused (y01). Taking the signature as inherited by the symbol's declarations, whatever file, accepted it",
      says: "^TAG: ",
    },
  ],
});

/** Every group of the slot corpus. */
export const slotGroups = (): readonly Group[] => [...leafGroups(), ...positionGroups(), exportGroup(), namedGroup(), augmentedGroup()];
