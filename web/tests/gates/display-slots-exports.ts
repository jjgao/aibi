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
import { SLOT_SAYS, type Verdict } from "./display-slots-table";

/** The package a type is exported by. */
export type Package = "react" | "react-router";

/** One placement of a type: its type arguments, its class, and the kind that gives it. */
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
// Seven of the 39 router types (the React Server Components helpers: `BrowserCreateFromReadableStreamFunction`, `DecodeActionFunction` and five more) are listed in the
// module's exports, but `RR.<name>` does not resolve in the program (TS2724: the program finds no such member; measured, not explained), so the
// placed type collapses to `any`. They are placed all the same and read as `any` (refused, fail-closed): the table says so, so that a type that later resolves is a failure
// of this table, to be read by kind.
const COLLAPSED = "its type does not resolve in the program (any): refused, it fails closed";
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
  "react-router.BrowserCreateFromReadableStreamFunction": [refused(COLLAPSED)],
  "react-router.DecodeActionFunction": [refused(COLLAPSED)],
  "react-router.DecodeFormStateFunction": [refused(COLLAPSED)],
  "react-router.DecodeReplyFunction": [refused(COLLAPSED)],
  "react-router.EncodeReplyFunction": [refused(COLLAPSED)],
  "react-router.LoadServerActionFunction": [refused(COLLAPSED)],
  "react-router.SSRCreateFromReadableStreamFunction": [refused(COLLAPSED)],
};

/** The path the export probes are linted at, and the header they share. */
export const EXPORT_FILE = "src/catalogue/probe-display.tsx";
export const EXPORT_HEADER = ['import type * as R from "react";', 'import type { Component, ComponentClass, ComponentType, ReactElement } from "react";', 'import type * as RR from "react-router";', 'import type { RouteObject } from "react-router";', 'import { createHashRouter } from "react-router";'].join("\n");

/** The probes: each placement, as a route's `Component` (the type's declaration and its use on lines of the probe's own). */
export function exportProbes(): readonly Probe[] {
  const probes: Probe[] = [];
  let n = 0;
  for (const [key, placements] of Object.entries(EXPORTS)) {
    const [pkg, name] = key.split(".") as [Package, string];
    for (const { args, verdict, kind } of placements) {
      const type = `${pkg === "react" ? "R" : "RR"}.${name}${args === undefined ? "" : `<${args}>`}`;
      const code = `declare const X${String(n)}: ${type};\nexport const e${String(n)} = createHashRouter([{ path: "/", Component: X${String(n)} }]);`;
      probes.push({ id: `${key}${args === undefined ? "" : `<${args}>`}`, code, expected: verdict, why: kind, ...(verdict === "REFUSED" ? { says: SLOT_SAYS } : {}) });
      n++;
    }
  }
  return probes;
}

/** The export probes as the one group they are linted in. */
export const exportGroup = (): Group => ({ name: "r90g-exports", file: EXPORT_FILE, header: EXPORT_HEADER, bare: false, probes: exportProbes() });
