/**
 * The tables of R90g's tests (`display/raw-flow` at the component slots, D419, D429; owner 2b-1L3): data that reads nothing of the rule's code (but for one case, below), so that
 * the corpus's expected class and the component-target predicate are held to an oracle of their own (the lesson of PR 216's three reviews: a
 * class is closed by a rule with one principle and a class test whose oracle is independent of the rule).
 *
 * - `TARGETS`: types, each said to be a component target or not by what it declares (`scripts/lint/display-slots.mjs`'s predicate: a member
 *   with a call signature whose return is a slot, or a construct signature whose instance has a `render` that returns one). The ordinary
 *   classes (an `Error` subclass, a custom element, a `Map` of constructors, `PromiseConstructorLike`) and the default lib's own members are
 *   not (round 2 of the plan's review: widening the definition would refuse them).
 * - `classOf`: the closed form of the verdict at a component slot, from the leaf kind, the body (`raw`: it returns a `string`; `clean`: a
 *   `ReactElement`) and whether the component has its own `children` (P2). A value is read as a tag is read, by type alone: its own body where
 *   the type carries it (an app function, a `lazy` through its `_result`, a `memo` through its `type`), and what its type says where it does not
 *   (`FC`, `ComponentType`, `ComponentClass`, a `forwardRef`, an exotic component, a `Provider` and a `Consumer` return a `ReactNode`; an app class
 *   is read as `unknown`; a type with any construct signature is a class, `Object.assign(RawClass, Page)` (the `class-function` kind) and a mixin `A & B` too: React sees the class). `Context` alone is exempt by type, as at a tag, AND ONLY
 *   WHERE ITS PROPS FIT THE SLOT: a `Context<string>` is called as its `Provider` (props `ProviderProps<string>`), and R90f's walk reads a function's parameters against the target's, where a
 *   target of `any` props (an `ElementType`, a `ComponentType<any>`) cannot be related (opaque, refused). So a `Context` is ACCEPTED at a slot typed `ComponentType<ProviderProps<string>>` and
 *   REFUSED at one of any props (the safe direction); that is a case the closed form had to grow (`classOf`'s `slot`), found by the review of PR 217 (round 1, M1). THIS IS THE ONE PLACE THE TABLE ENCODES THE RULE'S BEHAVIOUR (round 2, m5): the slot-dependence of a `Context` (and of a forged one) is R90f's refusal of a parameter it cannot relate (D429), a measured fact, not an assignability one; every other class is by what the type says. A `Provider` and a `Consumer` are NOT
 *   exempt (they are read as the exotic components they are, refused). The plan's section 4.2 once said they were accepted by type; its section 2 (the algorithm, which the prototype and the third
 *   review hold) decides, and this table follows it.
 * - `invalidAt`: the placements `tsc` rejects (a `Context<string>` is no `ComponentType<{}>`, a class no function, `X | null` no `ElementType`): they are not probes of the rule, since a program
 *   that does not compile is no input of it. They are counted (`INVALID_LEAVES`, `INVALID_EXPORTS` in the test), written to groups of their own that the rule does not lint, and the test asserts
 *   that `tsc` rejects every one of them and accepts every placement that IS a probe (the codes but "declared and never read" are `[]` for every group of the corpus).
 */

/** What a refusal at a component slot says: the walk read the value against what the target returns (`a component that returns`, or, for an app function read through its own
 * signature, `a function that returns`), met a type it cannot read, or refused a component named with its own `children`. A refusal at the value's own declaration (a `string`
 * returned where a `ReactNode` is wanted: `FLOW: Identifier string`) is none of these, so a probe cannot pass by a report at its declaration alone. */
export const SLOT_SAYS = "a component that returns|a function that returns|a type too opaque to read|a component with its own children";

/** The body of a leaf: it returns a raw `string`, or a `ReactElement`. */
export type Body = "raw" | "clean";

/** What a probe at a component slot comes to: reported by `display/raw-flow`, or not. */
export type Verdict = "REFUSED" | "ACCEPTED";

/** The kinds of leaf the grid places at every slot. */
export const LEAF_KINDS = [
  "fn",
  "class",
  "class-function",
  "pkg",
  "fc",
  "component-type",
  "component-class",
  "lazy",
  "memo",
  "forward-ref",
  "exotic-fragment",
  "exotic-suspense",
  "exotic-strict",
  "context",
  "provider",
  "consumer",
  "forged",
  "union",
  "optional",
  "generic",
  "any",
] as const;

/** A kind of leaf. */
export type LeafKind = (typeof LEAF_KINDS)[number];

/** The kinds whose component has its own `children` to give (P2: the component is named other than as a tag). */
export const OWN_KINDS: readonly LeafKind[] = ["fn", "lazy", "memo", "union", "optional"];

/** The kinds that have a body of their own to be raw or clean: the rest are one case (the body is the type's, not the code's). */
export const BODY_KINDS: readonly LeafKind[] = ["fn", "class", "class-function", "pkg", "fc", "component-type", "component-class", "lazy", "memo", "forward-ref", "forged", "union", "optional"];

/** The slots of the grid whose props are those of a provider (`ComponentType<ProviderProps<string>>`): a `Context<string>` fits them, and fits no other (the others take no props, or any). */
export const PROVIDER_SLOTS: readonly string[] = ["provider-props component"];

/** The closed form: the class of a leaf of `kind` with `body`, `own` children, at the component slot `slot`. */
export function classOf(kind: LeafKind, body: Body, own: boolean, slot = "Component"): Verdict {
  switch (kind) {
    // The body is the code's and the type carries it (a function's return, a lazy's `_result`, a memo's `type`): refused where the body is raw, and where the
    // component names its own `children` (P2: R90's exemption holds only as far as the callers' JSX positions are read, and a value is none).
    case "fn":
    case "lazy":
    case "memo":
    case "union":
    case "optional":
      return body === "raw" || own ? "REFUSED" : "ACCEPTED";
    // A package function is read by its declared return: `Outlet` returns an element or null, `String` a string.
    case "pkg":
      return body === "raw" ? "REFUSED" : "ACCEPTED";
    // A faked `Context` (a lazy given the members of one) is a `Context` by its type: what it is made of is read where it is made. Where the slot's props do not fit a provider's, refused.
    case "forged":
      return body === "raw" || !PROVIDER_SLOTS.includes(slot) ? "REFUSED" : "ACCEPTED";
    // The type says only `ReactNode` (or nothing at all: a class, `any`, a type parameter that stands for a `ComponentType`): refused whatever the body.
    case "class":
    case "class-function":
    case "fc":
    case "component-type":
    case "component-class":
    case "forward-ref":
    case "exotic-fragment":
    case "exotic-suspense":
    case "exotic-strict":
    case "provider":
    case "consumer":
    case "generic":
    case "any":
      return "REFUSED";
    // A `Context`, by type, as at a tag, where the slot's props are a provider's (above).
    case "context":
      return PROVIDER_SLOTS.includes(slot) ? "ACCEPTED" : "REFUSED";
  }
}

/** A type and whether it is a component target. The declarations are those of `header` in the test that reads it. */
export interface Target {
  readonly id: string;
  /** The type, written as a type. */
  readonly type: string;
  readonly target: boolean;
  readonly why: string;
}

/** The types the predicate is held to: what a component target is, and the ordinary types around it that must not be. */
export const TARGETS: readonly Target[] = [
  // (i): a call signature whose return IS a slot
  { id: "ComponentType", type: "ComponentType", target: true, why: "a function component (its return is a ReactNode) or a class" },
  { id: "ComponentType | null", type: "ComponentType | null", target: true, why: "null and undefined are removed" },
  { id: "FC", type: "FC", target: true, why: "a FunctionComponent returns a ReactNode" },
  { id: "ElementType", type: "ElementType", target: true, why: "a member is a JSXElementConstructor, which returns a ReactNode" },
  { id: "ExoticComponent", type: "ExoticComponent<{}>", target: true, why: "an exotic component is called as one: it returns a ReactNode" },
  { id: "LazyExoticComponent", type: "LazyExoticComponent<ComponentType>", target: true, why: "a lazy is an exotic component" },
  { id: "render prop", type: "(n: number) => ReactNode", target: true, why: "a render prop: its return is a slot" },
  { id: "generic render", type: "<U extends object>(x: U) => ReactNode", target: true, why: "a generic call signature is read all the same: its return is a slot" },
  { id: "two-parameter render", type: "(a: number, b: number) => ReactNode", target: true, why: "the parameters do not decide: its return is a slot" },
  { id: "string | ReactElement thunk", type: "() => string | ReactElement", target: true, why: "a return a string and an element are both assignable to is a slot" },
  { id: "Context", type: "Context<string>", target: true, why: "a Context is callable as a Provider, which returns a ReactNode (exempt as a SOURCE by type, not as a target)" },
  { id: "route Component", type: "NonNullable<RouteObject['Component']>", target: true, why: "react-router's own member is a ComponentType" },
  { id: "route ErrorBoundary", type: "NonNullable<RouteObject['ErrorBoundary']>", target: true, why: "react-router's own member is a ComponentType" },
  { id: "route HydrateFallback", type: "NonNullable<RouteObject['HydrateFallback']>", target: true, why: "react-router's own member is a ComponentType" },
  // (ii): a construct signature whose instance's `render` returns a slot
  { id: "ComponentClass", type: "ComponentClass", target: true, why: "an instance renders a ReactNode" },
  { id: "typeof Component", type: "typeof Component", target: true, why: "the class itself: its instance's render returns a ReactNode" },
  { id: "two construct signatures", type: "{ new (a: 1): {}; new (p: {}): Component }", target: true, why: "every construct signature is read: the second one's instance renders a ReactNode" },
  { id: "mapped instance", type: "new () => Readonly<{ render(): ReactNode }>", target: true, why: "an instance whose `render` comes from a mapped type (it has no declaration of its own) is read all the same" },
  { id: "a render constructor", type: "new () => { render(): ReactNode }", target: true, why: "a construct signature whose instance has a render that returns a slot" },
  { id: "call and construct", type: "{ (p: {}): ReactElement; new (p: {}): { render(): ReactNode } }", target: true, why: "a call signature that returns no slot, and a construct signature whose instance renders one: the construct part is read where the call part is not a slot" },
  // not a target: no call signature that returns a slot, no construct signature whose instance renders one
  { id: "() => ReactElement", type: "() => ReactElement", target: false, why: "a string is not assignable to its return: not a slot (a module record, a HOC's result)" },
  { id: "() => string", type: "() => string", target: false, why: "an element is not assignable to its return" },
  { id: "() => void", type: "() => void", target: false, why: "a handler" },
  { id: "ReactNode", type: "ReactNode", target: false, why: "a value, not a function" },
  { id: "ReactElement", type: "ReactElement", target: false, why: "a value" },
  { id: "string", type: "string", target: false, why: "no signature" },
  { id: "RouteObject", type: "RouteObject", target: false, why: "an object whose MEMBERS are targets, not a target itself" },
  { id: "Error constructor", type: "new (...a: never[]) => Error", target: false, why: "an ordinary class: an Error subclass handed to isA (probe fp1)" },
  { id: "custom element", type: "CustomElementConstructor", target: false, why: "customElements.define('w', W): an ordinary class (probe fp2)" },
  { id: "constructor of Error in a Map", type: "Map<string, new () => Error>", target: false, why: "a Map of constructors (probe fp8)" },
  { id: "PromiseConstructorLike", type: "PromiseConstructorLike", target: false, why: "its constructor builds a promise: no render (probe fp9)" },
  { id: "instance with a clean render", type: "new () => { render(): ReactElement }", target: false, why: "its render's return is not a slot" },
  { id: "instance with a render that is no function", type: "new () => { render: string }", target: false, why: "render is not callable" },
  { id: "instance with no render", type: "new () => { value: ReactNode }", target: false, why: "no render" },
  { id: "WeakMap of routes", type: "WeakMap<object, RouteObject>", target: false, why: "a default-lib member's holder (S2 and the r5 group stay residual, out of scope)" },
  { id: "object with a thunk", type: "{ readonly get?: () => ReactNode }", target: false, why: "a member holds the function: the object is not one (S-bind/S2: stays RESIDUAL)" },
  { id: "any", type: "any", target: false, why: "no signature: read as unknown by the walk's own opacity rule, not by this predicate" },
  { id: "unknown", type: "unknown", target: false, why: "no signature" },
  { id: "undefined", type: "undefined", target: false, why: "nothing left after removing null and undefined" },
];

/** The slots a `Context` can be written at without a type error: those of any props and a provider's (the route's members and a render prop take `{}`). */
const CONTEXT_SLOTS = ["any-props component", "element type", "provider-props component"];

/** Whether `tsc` rejects the leaf `kind` (with `body`) at `slot`, as measured with the app's compiler options: what a value of the kind is not assignable to. The test asserts this both ways. */
export function invalidAt(kind: LeafKind, body: Body, slot: string): boolean {
  const provider = slot === "provider-props component";
  switch (kind) {
    case "context":
    case "forged":
      return !CONTEXT_SLOTS.includes(slot);
    case "provider":
      return !CONTEXT_SLOTS.includes(slot);
    case "consumer":
      return !["any-props component", "element type"].includes(slot);
    case "class":
    case "component-class":
      return provider || slot === "render prop";
    case "generic":
      return provider || slot === "render prop";
    case "pkg":
      return provider && body === "clean";
    case "forward-ref":
      return provider;
    case "optional":
      return provider || slot === "render prop" || slot === "any-props component" || slot === "element type";
    default:
      return false;
  }
}
