/**
 * The slot corpus of R90g (`display/raw-flow` at the component slots, D419, D429; owner 2b-1L3): the leaf kinds a component can be, written with a raw
 * and with a clean body (and with their own `children`, where a kind can), placed at every kind of slot, with the expected class from the closed
 * form of `display-slots-table.ts`, which reads nothing of the rule. The positions R90f's walk reads (in place, apart, `Object.assign`, a spread,
 * `Map.get`, a conditional, a tuple, `.map`, a default parameter, an assignment) are crossed with the slots and a payload that is a lazy.
 * One group is one probe file (`display-flow-lint.ts`).
 */
import { BODY_KINDS, type Body, classOf, LEAF_KINDS, type LeafKind, OWN_KINDS, type Verdict } from "./display-slots-table";
import type { Group, Probe } from "./display-flow-types";

/** The path the slot groups are linted at. */
export const SLOT_FILE = "src/catalogue/probe-display.tsx";

/** The declarations the slot probes read: the packages' own values and types, a raw text, and a context of a component type. */
export const SLOT_HEADER = [
  'import { Component, createContext, forwardRef, Fragment, lazy, memo, StrictMode, Suspense, type ComponentClass, type ComponentType, type ConsumerProps, type Context, type FC, type ProviderProps, type ReactElement, type ReactNode } from "react";',
  'import { createHashRouter, Outlet, type RouteObject } from "react-router";',
  "declare const raw: string;",
  "declare const cond: boolean;",
  "declare const rt: RouteObject;",
  "declare function renderProp(p: { readonly render: (n: number) => ReactNode }): void;",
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
};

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
      return { decl: `${appFunction(fn, body, own)}\nconst ${name}: typeof ${fn} | undefined = cond ? ${fn} : undefined;`, value: name };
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

/** The grid of the leaf kinds across the slots: one group for each slot (a slot's probes share a file, so their names are numbered across it). */
export function leafGroups(kinds: readonly LeafKind[] = LEAF_KINDS, slots: readonly string[] = Object.keys(SLOTS)): readonly Group[] {
  return slots.map((slot) => {
    const probes: Probe[] = leafCases(kinds).map(({ kind, body, own }, n) => {
      const expected = classOf(kind, body, own);
      const id = `${slot} ${kind} ${kind === "pkg" ? (body === "raw" ? "String" : "Outlet") : body}${own ? " own" : ""}`;
      return { id, code: codeOf(leafOf(kind, body, own, n), SLOTS[slot] as Slot, n), expected, why: reasonOf(kind, body, own, expected) };
    });
    return { name: `r90g-leaf:${slot}`, file: SLOT_FILE, header: SLOT_HEADER, bare: false, probes };
  });
}
