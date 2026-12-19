/**
 * Every type `react` and `react-router` export with a call or construct signature, placed at a component slot (R90g, D419, D429; owner 2b-1L3):
 * the table that names each, the arguments it is given, and what it comes to, BY KIND of what the type declares (its signature's return), not by
 * what the rule says. The test (`tests/unit/lint-display-slots.test.ts`) finds the types through the checker and fails on one the table does not
 * list, as `display-flow-tags.test.ts` does for the tags; the probes are in the corpora (`exportProbes`), so the mutant gate's identity check reads them.
 *
 * - **A type that takes a component as its type argument** (`LazyExoticComponent<T>`, `MemoExoticComponent<T>`) takes a body, and is placed with
 *   both (`() => string`, `() => ReactElement`), and with a `ComponentType`, whose body its type does not say. It is never given `any`, which the
 *   tags table's blind spot was (a lazy or a memo of `any` is read as `unknown`: refused whatever the body).
 * - **The rest take props** (`FC<P>`, `ComponentClass<P>`, `ExoticComponent<P>`) or are no component: they are placed once, and their class is
 *   the kind's, by what the signature returns (`ReactNode`, `unknown`, `any`, a `string` or a `number`: refused; `void`, a `boolean`, a `Response`,
 *   a promise of one, a list of descriptors: nothing reaches a slot) or has (a construct signature alone: its instance is not read, so refused;
 *   `Context`: exempt by type).
 */
import type { Group, Probe } from "./display-flow-types";
import { PROVIDER_SLOTS, SLOT_SAYS, type Verdict } from "./display-slots-table";

/** The package a type is exported by. */
export type Package = "react" | "react-router";

/** The slots a placement can be written at, in the order they are tried: a route's `Component` (`ComponentType<{}> | null`), an `ElementType`, a `ComponentType<any>`, a
 * `ComponentType<ProviderProps<string>>` and a render prop (`(p: {}) => ReactNode | Promise<ReactNode>`: a type that compiles only there, if one is, is no `invalid` one). A type that fits none of them is `invalid` (`tsc`
 * rejects it at every one): it is no probe, and is counted. */
export const EXPORT_SLOTS = ["Component", "element type", "any-props component", "provider-props component", "render prop"] as const;
export type ExportSlot = (typeof EXPORT_SLOTS)[number];

/** One placement of a type: its type arguments, its class (by kind, at the slot `slot`: `Component` unless `INVALID` or `SLOT_OF` say otherwise), and the kind that gives it. */
export interface Placement {
  readonly args?: string | undefined;
  readonly verdict: Verdict;
  readonly kind: string;
}

const SLOT = "its call signature returns a ReactNode (a slot): refused, as a tag of that type is (it may return text)";
const CLASS = "a construct signature alone: the instance is not read, so the class is refused (read as unknown)";
const UNKNOWN = "its call signature returns unknown: refused (it may return text)";
const TEXT = "its call signature returns a string or a number: raw text";
const NOTHING = "its call signature returns no text (void, a boolean, a promise or an object of no text): nothing reaches a slot";
const RECORD = "its call signature returns an iterable of strings (HeadersInit): raw text";
const BY_TYPE = "an exotic component or a class component of any props: read as a tag of that type is read, by what it says (ReactNode or unknown)";

const refused = (kind: string, args?: string): Placement => ({ args, verdict: "REFUSED", kind });
const accepted = (kind: string, args?: string): Placement => ({ args, verdict: "ACCEPTED", kind });

/** The table, by `package.Name`: each placement of the type. */
export const EXPORTS: Readonly<Record<string, readonly Placement[]>> = {
  "react.ElementType": [refused(BY_TYPE, "any")],
  "react.ComponentType": [refused(BY_TYPE, "any")],
  "react.JSXElementConstructor": [refused(SLOT, "any")],
  "react.RefCallback": [accepted(NOTHING, "unknown")],
  "react.Ref": [accepted(NOTHING, "unknown")],
  "react.LegacyRef": [accepted(NOTHING, "unknown")],
  "react.ExoticComponent": [refused(BY_TYPE, "any")],
  "react.NamedExoticComponent": [refused(BY_TYPE, "any")],
  "react.ProviderExoticComponent": [refused(BY_TYPE, "any")],
  "react.Provider": [refused(SLOT, "unknown")],
  "react.Consumer": [refused(SLOT, "unknown")],
  "react.Context": [accepted("a Context, exempt by type as at a tag", "unknown")],
  "react.ProfilerOnRenderCallback": [accepted(NOTHING)],
  "react.FC": [refused(SLOT, "any")],
  "react.FunctionComponent": [refused(SLOT, "any")],
  "react.ForwardedRef": [accepted(NOTHING, "unknown")],
  "react.ForwardRefRenderFunction": [refused(SLOT, "unknown, any")],
  "react.ComponentClass": [refused(CLASS, "any")],
  "react.ClassicComponentClass": [refused(CLASS, "any")],
  "react.ClassType": [refused(CLASS, "{}, Component, ComponentClass")],
  "react.GetDerivedStateFromProps": [accepted(NOTHING, "any, any")],
  "react.GetDerivedStateFromError": [accepted(NOTHING, "any, any")],
  "react.ForwardRefExoticComponent": [refused(SLOT, "any")],
  // A type that takes a component: its body is read (a lazy through its `_result`, a memo through its `type`), and a `ComponentType` says only a ReactNode.
  "react.MemoExoticComponent": [refused("the memoised component returns a string: its `type` is read", "() => string"), accepted("the memoised component returns an element", "() => ReactElement"), refused(SLOT, "ComponentType")],
  "react.LazyExoticComponent": [refused("the lazy component returns a string: its `_result` is read", "() => string"), accepted("the lazy component returns an element", "() => ReactElement"), refused(SLOT, "ComponentType")],
  "react.SetStateAction": [refused(TEXT, "string")],
  "react.Dispatch": [accepted(NOTHING, "unknown")],
  "react.DispatchWithoutAction": [accepted(NOTHING)],
  "react.ActionDispatch": [accepted(NOTHING, "[]")],
  "react.Reducer": [refused(TEXT, "string, never")],
  "react.ReducerWithoutAction": [refused(TEXT, "string")],
  "react.EffectCallback": [accepted(NOTHING)],
  "react.TransitionFunction": [accepted(NOTHING)],
  "react.TransitionStartFunction": [accepted(NOTHING)],
  "react.Usable": [accepted("a thenable (no call signature: not a component) or a Context (exempt by type)", "string")],
  "react.EventHandler": [accepted(NOTHING, "any")],
  "react.ReactEventHandler": [accepted(NOTHING, "Element")],
  "react.ClipboardEventHandler": [accepted(NOTHING, "Element")],
  "react.CompositionEventHandler": [accepted(NOTHING, "Element")],
  "react.DragEventHandler": [accepted(NOTHING, "Element")],
  "react.FocusEventHandler": [accepted(NOTHING, "Element")],
  "react.FormEventHandler": [accepted(NOTHING, "Element")],
  "react.ChangeEventHandler": [accepted(NOTHING, "Element")],
  "react.InputEventHandler": [accepted(NOTHING, "Element")],
  "react.KeyboardEventHandler": [accepted(NOTHING, "Element")],
  "react.MouseEventHandler": [accepted(NOTHING, "Element")],
  "react.SubmitEventHandler": [accepted(NOTHING, "Element")],
  "react.TouchEventHandler": [accepted(NOTHING, "Element")],
  "react.PointerEventHandler": [accepted(NOTHING, "Element")],
  "react.UIEventHandler": [accepted(NOTHING, "Element")],
  "react.WheelEventHandler": [accepted(NOTHING, "Element")],
  "react.AnimationEventHandler": [accepted(NOTHING, "Element")],
  "react.ToggleEventHandler": [accepted(NOTHING, "Element")],
  "react.TransitionEventHandler": [accepted(NOTHING, "Element")],
  "react-router.ActionFunction": [refused(UNKNOWN)],
  "react-router.BlockerFunction": [accepted(NOTHING)],
  "react-router.ClientActionFunction": [refused(UNKNOWN)],
  "react-router.ClientLoaderFunction": [refused(UNKNOWN)],
  "react-router.ClientOnErrorFunction": [accepted(NOTHING)],
  "react-router.CreateRequestHandlerFunction": [accepted(NOTHING)],
  "react-router.DataStrategyFunction": [accepted(NOTHING)],
  "react-router.FetcherSubmitFunction": [accepted(NOTHING)],
  "react-router.GetScrollPositionFunction": [refused(TEXT)],
  "react-router.GetScrollRestorationKeyFunction": [refused(TEXT)],
  "react-router.HandleDataRequestFunction": [accepted(NOTHING)],
  "react-router.HandleDocumentRequestFunction": [accepted(NOTHING)],
  "react-router.HandleErrorFunction": [accepted(NOTHING)],
  "react-router.HeadersFunction": [refused(RECORD)],
  "react-router.InstrumentRequestHandlerFunction": [accepted(NOTHING)],
  "react-router.InstrumentRouteFunction": [accepted(NOTHING)],
  "react-router.InstrumentRouterFunction": [accepted(NOTHING)],
  "react-router.IsCookieFunction": [accepted(NOTHING)],
  "react-router.IsSessionFunction": [accepted(NOTHING)],
  "react-router.LazyRouteFunction": [accepted(NOTHING, "RouteObject")],
  "react-router.LinksFunction": [accepted(NOTHING)],
  "react-router.LoaderFunction": [refused(UNKNOWN)],
  "react-router.MetaFunction": [accepted(NOTHING)],
  "react-router.MiddlewareFunction": [refused(UNKNOWN)],
  "react-router.NavigateFunction": [accepted(NOTHING)],
  "react-router.PatchRoutesOnNavigationFunction": [accepted(NOTHING)],
  "react-router.RedirectFunction": [accepted(NOTHING)],
  "react-router.RequestHandler": [accepted(NOTHING)],
  "react-router.RouterSubscriber": [accepted(NOTHING)],
  "react-router.SetURLSearchParams": [accepted(NOTHING)],
  "react-router.ShouldRevalidateFunction": [accepted(NOTHING)],
  "react-router.SubmitFunction": [accepted(NOTHING)],
  "react-router.unstable_BrowserCreateFromReadableStreamFunction": [accepted(NOTHING)],
  "react-router.unstable_DecodeActionFunction": [accepted(NOTHING)],
  "react-router.unstable_DecodeFormStateFunction": [accepted(NOTHING)],
  "react-router.unstable_DecodeReplyFunction": [accepted(NOTHING)],
  "react-router.unstable_EncodeReplyFunction": [accepted(NOTHING)],
  "react-router.unstable_LoadServerActionFunction": [accepted(NOTHING)],
  "react-router.unstable_SSRCreateFromReadableStreamFunction": [accepted(NOTHING)],
};

/** The path the export probes are linted at, and the header they share. */
export const EXPORT_FILE = "src/catalogue/probe-display.tsx";
export const EXPORT_HEADER = [
  'import type * as R from "react";',
  'import type { Component, ComponentClass, ComponentType, ProviderProps, ReactElement, ReactNode } from "react";',
  'import type * as RR from "react-router";',
  'import type { RouteObject } from "react-router";',
  'import { createHashRouter } from "react-router";',
  "declare function Box(p: { readonly as: R.ElementType }): ReactElement | null;",
  "declare function anyProps(c: ComponentType<any>): void;",
  "declare function providerProps(c: ComponentType<ProviderProps<string>>): void;",
  "declare function renderProp(p: { readonly render: (p: {}) => ReactNode | Promise<ReactNode> }): void;",
].join("\n");

/** The expression that hands `v` to the slot. */
const USE: Readonly<Record<ExportSlot, (v: string) => string>> = {
  Component: (v) => `createHashRouter([{ path: "/", Component: ${v} }])`,
  "element type": (v) => `<Box as={${v}} />`,
  "any-props component": (v) => `anyProps(${v})`,
  "provider-props component": (v) => `providerProps(${v})`,
  "render prop": (v) => `renderProp({ render: ${v} })`,
};

/** The placements whose first valid slot is an `ElementType` (`tsc` rejects them as a route's `Component`). */
const AT_ELEMENT_TYPE: readonly string[] = [
  "react.ElementType<any>",
  "react.Provider<unknown>",
  "react.Consumer<unknown>",
  "react.ReducerWithoutAction<string>",
  "react-router.BlockerFunction",
  "react-router.ShouldRevalidateFunction",
];

/** The placements `tsc` rejects at every slot of `EXPORT_SLOTS`: 70 of the 97 (event handlers, reducers, refs, the router's loaders, actions and handlers: no component and no function of one). */
const INVALID: readonly string[] = [
  "react.RefCallback<unknown>",
  "react.Ref<unknown>",
  "react.LegacyRef<unknown>",
  "react.ProfilerOnRenderCallback",
  "react.ForwardedRef<unknown>",
  "react.ForwardRefRenderFunction<unknown, any>",
  "react.GetDerivedStateFromProps<any, any>",
  "react.GetDerivedStateFromError<any, any>",
  "react.SetStateAction<string>",
  "react.Dispatch<unknown>",
  "react.DispatchWithoutAction",
  "react.ActionDispatch<[]>",
  "react.Reducer<string, never>",
  "react.EffectCallback",
  "react.TransitionFunction",
  "react.TransitionStartFunction",
  "react.Usable<string>",
  "react.EventHandler<any>",
  "react.ReactEventHandler<Element>",
  "react.ClipboardEventHandler<Element>",
  "react.CompositionEventHandler<Element>",
  "react.DragEventHandler<Element>",
  "react.FocusEventHandler<Element>",
  "react.FormEventHandler<Element>",
  "react.ChangeEventHandler<Element>",
  "react.InputEventHandler<Element>",
  "react.KeyboardEventHandler<Element>",
  "react.MouseEventHandler<Element>",
  "react.SubmitEventHandler<Element>",
  "react.TouchEventHandler<Element>",
  "react.PointerEventHandler<Element>",
  "react.UIEventHandler<Element>",
  "react.WheelEventHandler<Element>",
  "react.AnimationEventHandler<Element>",
  "react.ToggleEventHandler<Element>",
  "react.TransitionEventHandler<Element>",
  "react-router.ActionFunction",
  "react-router.ClientActionFunction",
  "react-router.ClientLoaderFunction",
  "react-router.ClientOnErrorFunction",
  "react-router.CreateRequestHandlerFunction",
  "react-router.DataStrategyFunction",
  "react-router.FetcherSubmitFunction",
  "react-router.GetScrollRestorationKeyFunction",
  "react-router.HandleDataRequestFunction",
  "react-router.HandleDocumentRequestFunction",
  "react-router.HandleErrorFunction",
  "react-router.HeadersFunction",
  "react-router.InstrumentRequestHandlerFunction",
  "react-router.InstrumentRouteFunction",
  "react-router.InstrumentRouterFunction",
  "react-router.LazyRouteFunction<RouteObject>",
  "react-router.LinksFunction",
  "react-router.LoaderFunction",
  "react-router.MetaFunction",
  "react-router.MiddlewareFunction",
  "react-router.NavigateFunction",
  "react-router.PatchRoutesOnNavigationFunction",
  "react-router.RedirectFunction",
  "react-router.RequestHandler",
  "react-router.RouterSubscriber",
  "react-router.SetURLSearchParams",
  "react-router.SubmitFunction",
  "react-router.unstable_BrowserCreateFromReadableStreamFunction",
  "react-router.unstable_DecodeActionFunction",
  "react-router.unstable_DecodeFormStateFunction",
  "react-router.unstable_DecodeReplyFunction",
  "react-router.unstable_EncodeReplyFunction",
  "react-router.unstable_LoadServerActionFunction",
  "react-router.unstable_SSRCreateFromReadableStreamFunction",
];

/** The slot a placement is written at, by its id (`package.Name` and its arguments), where it is not the route's `Component`: the first of `EXPORT_SLOTS` at which `tsc` accepts it, measured and
 * asserted both ways by the test; `invalid` where it accepts it at none (the type is no component and no function of one: a handler, a reducer, a router's function). */
export const SLOT_OF: Readonly<Record<string, ExportSlot | "invalid">> = {
  ...Object.fromEntries(AT_ELEMENT_TYPE.map((id) => [id, "element type" as const])),
  ...Object.fromEntries(INVALID.map((id) => [id, "invalid" as const])),
  // A `Context` is written where its props fit (a provider's), so that its exemption by type is a probe: at an `ElementType` (any props) it is refused.
  "react.Context<unknown>": "provider-props component",
};

/** The slot of a placement. */
export const slotOf = (id: string): ExportSlot | "invalid" => SLOT_OF[id] ?? "Component";

/** The id of a placement: the type and its arguments. */
const idOf = (key: string, args: string | undefined): string => `${key}${args === undefined ? "" : `<${args}>`}`;

/** The code of a placement at a slot. */
function codeAt(n: number, key: string, args: string | undefined, slot: ExportSlot): string {
  const [pkg, name] = key.split(".") as [Package, string];
  const type = `${pkg === "react" ? "R" : "RR"}.${name}${args === undefined ? "" : `<${args}>`}`;
  return `declare const X${String(n)}: ${type};\nexport const e${String(n)} = ${USE[slot](`X${String(n)}`)};`;
}

/** The class of a placement at its slot: by kind (the table's verdict), but for a `Context`, whose props fit a provider slot alone (`classOf`'s case). */
const verdictAt = (key: string, verdict: Verdict, slot: ExportSlot): Verdict => (key === "react.Context" ? (PROVIDER_SLOTS.includes(slot) ? "ACCEPTED" : "REFUSED") : verdict);

/** Every placement with the slot it is written at (`invalid` ones included, written at the route's `Component`, where `tsc` rejects them). */
function placements(): readonly { readonly key: string; readonly args: string | undefined; readonly verdict: Verdict; readonly kind: string; readonly slot: ExportSlot | "invalid" }[] {
  return Object.entries(EXPORTS).flatMap(([key, list]) => list.map(({ args, verdict, kind }) => ({ key, args, verdict, kind, slot: slotOf(idOf(key, args)) })));
}

/** The probes: each placement `tsc` accepts, at its slot (the type's declaration and its use on lines of the probe's own). */
export function exportProbes(): readonly Probe[] {
  const probes: Probe[] = [];
  let n = 0;
  for (const { key, args, verdict, kind, slot } of placements()) {
    if (slot !== "invalid") {
      const expected = verdictAt(key, verdict, slot);
      probes.push({ id: `${idOf(key, args)}${slot === "Component" ? "" : ` at ${slot}`}`, code: codeAt(n, key, args, slot), expected, why: kind, ...(expected === "REFUSED" ? { says: SLOT_SAYS } : {}) });
    }
    n++;
  }
  return probes;
}

/** The placements `tsc` is to reject at every slot (`invalid`), as one program text each: the test asserts that none compiles. */
export function invalidExports(): readonly { readonly id: string; readonly codes: readonly string[] }[] {
  return placements().flatMap(({ key, args, slot }, n) => (slot === "invalid" ? [{ id: idOf(key, args), codes: EXPORT_SLOTS.map((candidate) => codeAt(n, key, args, candidate)) }] : []));
}

/** Every placement at every slot: what the measurement (and the test of `SLOT_OF`) reads. */
export function exportCandidates(): readonly { readonly id: string; readonly slot: ExportSlot; readonly code: string }[] {
  return placements().flatMap(({ key, args }, n) => EXPORT_SLOTS.map((slot) => ({ id: idOf(key, args), slot, code: codeAt(n, key, args, slot) })));
}

/** The export probes as the one group they are linted in. */
export const exportGroup = (): Group => ({ name: "r90g-exports", file: EXPORT_FILE, header: EXPORT_HEADER, bare: false, probes: exportProbes() });
