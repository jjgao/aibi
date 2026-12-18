/**
 * The derived-generics corpus of `display/raw-flow` (R90f, the third and fourth reviews of #216, M3): a default-lib or package generic that is NOT itself a reference to the generic, but
 * is reached through one that is. This is a STATED RESIDUAL (D419, D429), accepted today where it should be refused, each probe asserted accepted (RESIDUAL) so that closing it
 * is a deliberate edit. The rule reads a library generic's type arguments only where the type is itself a reference to a generic the default lib declares (`libraryReference`:
 * the `arg` and `out` edges of `edges`, the generic gate of `display-flow-generics.ts`, which crosses only `G<Raw>` handed to `G<RouteObject>`), and `holds` and `propertySkip`
 * leave out every default-lib property. So a library generic held through
 *
 * - an INTERSECTION with a brand (`WeakMap<object, Rt> & { tag?: 1 }`, a package's `Fetcher<Rt> & { tag?: 1 }`), as the source and as the target;
 * - a class or an interface that EXTENDS it (`class Store extends Map<string, Rt> {}`), as the source and as the target;
 * - a MAPPED wrapper (`Readonly`, `Pick`, `Omit`, `Partial`), whose type is no reference to the library's;
 * - an OPTIONAL member of the target (`{ get?(k): RouteObject | undefined }`: a union with `undefined` has no call signature, so the `out` edge falls to the property branch and the
 *   source's own member is skipped as a package declaration: the new branch is dead for a callable source);
 * - a PACKAGE's generic read through its members (`RefObject<Rt>` into `{ current: RouteObject }`), or held through a brand, a heritage clause or `Readonly` (the fourth review),
 *
 * is not read: the value comes out typed as the target (a `RouteObject`, a `ReactNode`) and is not walked again. Closing it is a member-keyed walk of the default lib's members (the
 * member's instantiated type read wherever it appears, whatever its holder), a plan of its own, not built here.
 * What stays open is narrower than "every derived generic": a type that is no iterable under any derivation but a `Readonly<...>` target of a default-lib generic, an iterable handed to a
 * `Partial<...>` target, and a library member read into an app type (an iterable or an awaitable under a brand, a heritage clause or `Readonly` is read through what it yields or awaits).
 * The probes were found by the reviews (the third's families F, G, N and O, the fourth's package side and `Map` into a `Partial`), deduplicated to one or a few for each family and side; each type-checks (`display-flow-iterables.test.ts`), so none is a type `any` that reads as another.
 *
 * The second group (`r5-reviewed`) holds the review's minors: the probes that kill the operator mutants the review found alive in the round-3 code (`display-flow-kills.ts`), and the
 * `Generator<ReactElement>` pinned into the three iterator targets, one refused with its reason, and E1 to E4, a container built with no arguments (typed `any`) refused by design.
 */
import { ITERABLE_FILE, ITERABLE_HEADER } from "./display-flow-iterables";
import type { Expected, Probe } from "./display-flow-types";

/** The file and the declarations the two groups read: the iterable corpus's, and the `react` namespace `R` for a package generic (both groups read the same). */
export const DERIVED_FILE = ITERABLE_FILE;
export const REVIEWED_5_HEADER = [ITERABLE_HEADER, 'import * as R from "react";'].join("\n");
export const DERIVED_HEADER = REVIEWED_5_HEADER;

/** A probe of the list: its id and its code. */
type Row = readonly [id: string, code: string];

const NOTE = "a stated residual (D419, D429), accepted where it should be refused: ";
const SOURCE_LIBRARY = "the walk reads a library generic's type arguments only where the type is itself a reference to a generic the default lib declares, and skips its members";

const INTERSECTION_SOURCE: readonly Row[] = [
  ["R5 F1 WeakMap<Rt> & brand into WeakMap<RouteObject>", "declare const f1s: WeakMap<object, Rt> & { tag?: 1 };\nexport const f1: WeakMap<object, RouteObject> = f1s;"],
  ["R5 F1u the same, read into the router", "declare const f1us: WeakMap<object, Rt> & { tag?: 1 };\nexport function f1u() { const t: WeakMap<object, RouteObject> = f1us; return createHashRouter([t.get(key)!]); }"],
  ["R5 G6 PromiseFulfilledResult<Rt> & {} into PromiseFulfilledResult<RouteObject>", "declare const g6s: PromiseFulfilledResult<Rt> & { readonly at: number };\nexport const g6: PromiseFulfilledResult<RouteObject> = g6s;"],
  ["R5 G7 MessageEvent<Rt> & {} into app data", "declare const g7s: MessageEvent<Rt> & { readonly at?: number };\nexport const g7: { readonly data: RouteObject } = g7s;"],
];

const INTERSECTION_TARGET: readonly Row[] = [
  ["R5 F10 WeakMap<Rt> into WeakMap<RouteObject> & brand", "declare const f10s: WeakMap<object, Rt>;\nexport const f10: WeakMap<object, RouteObject> & { tag?: 1 } = f10s;"],
  ["R5 F10u the same, read into the router", "declare const f10us: WeakMap<object, Rt>;\nexport function f10u() { const t: WeakMap<object, RouteObject> & { tag?: 1 } = f10us; return createHashRouter([t.get(key)!]); }"],
  ["R5 F10r WeakRef<Rt> into WeakRef<RouteObject> & brand", "declare const f10r: WeakRef<Rt>;\nexport const f10rt: WeakRef<RouteObject> & { tag?: 1 } = f10r;"],
  ["R5 F26 any into WeakMap<RouteObject> & brand", "export const f26: WeakMap<object, RouteObject> & { tag?: 1 } = anyv;"],
  ["R5 N3 WeakMap<string> & brand into WeakMap<ReactNode>", "declare const n3s: WeakMap<object, string> & { t?: 1 };\nexport const n3: WeakMap<object, ReactNode> = n3s;"],
];

const HERITAGE_SOURCE: readonly Row[] = [
  ["R5 G1 class Store extends Map<Rt> into app get, then router", "class Store1 extends Map<string, Rt> {}\ndeclare const g1s: Store1;\nexport function g1() { const s: { get(k: string): RouteObject | undefined } = g1s; return createHashRouter([s.get(\"/\")!]); }"],
  ["R5 G2 interface RawStore extends Map<Rt> {v} into app get", "interface RawStore2 extends Map<string, Rt> { readonly v: number }\ndeclare const g2s: RawStore2;\nexport const g2: { get(k: string): RouteObject | undefined } = g2s;"],
  ["R5 F3 class extends WeakMap<Rt> into WeakMap<RouteObject>", "class Reg3s extends WeakMap<object, Rt> {}\ndeclare const f3s: Reg3s;\nexport const f3: WeakMap<object, RouteObject> = f3s;"],
  ["R5 F3b generic class extends WeakMap<V>", "class Reg3b<V> extends WeakMap<object, V> {}\ndeclare const f3bs: Reg3b<Rt>;\nexport const f3b: WeakMap<object, RouteObject> = f3bs;"],
  ["R5 F32 class extends Map<Rt> into app get", "class Reg32 extends Map<string, Rt> {}\ndeclare const f32s: Reg32;\nexport const f32: { get(k: string): RouteObject | undefined } = f32s;"],
];

const HERITAGE_TARGET: readonly Row[] = [
  ["R5 F3c WeakMap<Rt> into class extends WeakMap<RouteObject>", "class Reg3c extends WeakMap<object, RouteObject> {}\ndeclare const f3cs: WeakMap<object, Rt>;\nexport const f3c: Reg3c = f3cs;"],
  ["R5 F3cu the same, read into the router", "class Reg3cu extends WeakMap<object, RouteObject> {}\ndeclare const f3cus: WeakMap<object, Rt>;\nexport function f3cu() { const t: Reg3cu = f3cus; return createHashRouter([t.get(key)!]); }"],
  ["R5 F3d any into class extends WeakMap<RouteObject>", "class Reg3d extends WeakMap<object, RouteObject> {}\nexport const f3d: Reg3d = anyv;"],
  ["R5 F4 WeakMap<Rt> into interface extends WeakMap<V>", "interface My4<V> extends WeakMap<object, V> {}\ndeclare const f4s: WeakMap<object, Rt>;\nexport const f4: My4<RouteObject> = f4s;"],
  ["R5 F4c MessageEvent<Rt> into interface extends MessageEvent<RouteObject>", "interface My4c extends MessageEvent<RouteObject> {}\ndeclare const f4cs: MessageEvent<Rt>;\nexport const f4c: My4c = f4cs;"],
  ["R5 G3 CustomEvent<Rt> into class RouteEvent extends CustomEvent<RouteObject>", "class RouteEvent3 extends CustomEvent<RouteObject> {}\ndeclare const g3s: CustomEvent<Rt>;\nexport function g3() { const e: RouteEvent3 = g3s; return createHashRouter([e.detail]); }"],
  ["R5 G10 any into interface extends WeakMap<RouteObject>", "interface W10 extends WeakMap<object, RouteObject> {}\nexport const g10: W10 = anyv;"],
  ["R5 N4 WeakMap<string> into app class extends WeakMap<ReactNode>", "class N4 extends WeakMap<object, ReactNode> {}\ndeclare const n4s: WeakMap<object, string>;\nexport const n4: N4 = n4s;"],
];

const MAPPED: readonly Row[] = [
  ["R5 F2 Readonly<WeakMap<Rt>> into WeakMap<RouteObject>", "declare const f2s: Readonly<WeakMap<object, Rt>>;\nexport const f2: WeakMap<object, RouteObject> = f2s;"],
  ["R5 F14 Pick<Map<Rt>,get> into app get", "declare const f14s: Pick<Map<string, Rt>, \"get\">;\nexport const f14: { get(k: string): RouteObject | undefined } = f14s;"],
  ["R5 F29 Omit<WeakMap<Rt>,delete> into app get", "declare const f29s: Omit<WeakMap<object, Rt>, \"delete\">;\nexport const f29: { get(k: object): RouteObject | undefined } = f29s;"],
  ["R5 G11 unknown narrowed? Omit<Map<string,Rt>, symbol iter> into app get", "declare const g11s: Omit<Map<string, Rt>, typeof Symbol.iterator>;\nexport const g11: { get(k: string): RouteObject | undefined } = g11s;"],
  ["R5 F44 WeakMap<Rt> into Partial<WeakMap<RouteObject>>", "declare const f44s: WeakMap<object, Rt>;\nexport const f44: Partial<WeakMap<object, RouteObject>> = f44s;"],
  ["R5 F45 Map<string,Rt> into Partial<Map<string,RouteObject>>", "declare const f45s: Map<string, Rt>;\nexport const f45: Partial<Map<string, RouteObject>> = f45s;"],
  ["R5 G4 interface extends Pick<Map<RouteObject>, get|has> from Map<Rt>", "interface Lookup4 extends Pick<Map<string, RouteObject>, \"get\" | \"has\"> {}\ndeclare const g4s: Map<string, Rt>;\nexport function g4() { const l: Lookup4 = g4s; return createHashRouter([l.get(\"/\")!]); }"],
];

const OPTIONAL: readonly Row[] = [
  ["R5 K07 WeakMap<Rt> into optional get", "declare const k07s: WeakMap<object, Rt>;\nexport const k07: { get?(k: object): RouteObject | undefined } = k07s;"],
  ["R5 O1 WeakMap<Rt> into optional get, read into router", "declare const o1s: WeakMap<object, Rt>;\nexport function o1() { const t: { get?(k: object): RouteObject | undefined } = o1s; return createHashRouter([t.get?.(key) ?? { path: \"/\" }]); }"],
  ["R5 O2 WeakRef<Rt> into deref property | undefined", "declare const o2s: WeakRef<Rt>;\nexport const o2: { deref: (() => RouteObject | undefined) | undefined } = o2s;"],
  ["R5 O3 WeakMap<Rt> into Partial<{get}>", "declare const o3s: WeakMap<object, Rt>;\nexport const o3: Partial<{ get(k: object): RouteObject | undefined }> = o3s;"],
];

const PACKAGE: readonly Row[] = [
  ["R5 PK9 Fetcher<Rt> & brand into Fetcher<RouteObject>", "declare const pk9s: Fetcher<Rt> & { tag?: 1 };\nexport const pk9: Fetcher<RouteObject> = pk9s;"],
  ["R5 PK10 RefObject<string> & brand into RefObject<ReactNode>", "declare const pk10s: R.RefObject<string> & { tag?: 1 };\nexport const pk10: R.RefObject<ReactNode> = pk10s;"],
  ["R5 PK11 RefObject<Rt> into interface extends RefObject<RouteObject>", "interface Rf11 extends R.RefObject<RouteObject> { v?: 1 }\ndeclare const pk11s: R.RefObject<Rt>;\nexport const pk11: Rf11 = pk11s;"],
  ["R5 PK12 Readonly<RefObject<Rt>> into RefObject<RouteObject>", "declare const pk12s: Readonly<R.RefObject<Rt>>;\nexport const pk12: R.RefObject<RouteObject> = pk12s;"],
];

const MEMBERS: readonly Row[] = [
  ["R5 PK5 RefObject<Rt> into { current: RouteObject }", "declare const pk5s: R.RefObject<Rt>;\nexport const pk5: { current: RouteObject } = pk5s;"],
];

/** The residual's families: a probe's reason says which derivation holds the library generic, and on which side. */
const FAMILIES: readonly (readonly [rows: readonly Row[], why: string])[] = [
  [INTERSECTION_SOURCE, `${NOTE}the library generic is the SOURCE, held through an intersection (\`G<Raw> & Brand\`): ${SOURCE_LIBRARY}, so no \`arg\` or \`out\` edge fires and the value comes out typed as the target, unread`],
  [INTERSECTION_TARGET, `${NOTE}the library generic is the TARGET, held through an intersection (\`G<RouteObject> & Brand\`), which is no reference to the library's: nothing of it is read (the same \`any\` into a \`Readonly<G>\` is refused as opaque)`],
  [HERITAGE_SOURCE, `${NOTE}the library generic is the SOURCE, held through a class or an interface that extends it: ${SOURCE_LIBRARY}, and the heritage clause is not followed to the library's base`],
  [HERITAGE_TARGET, `${NOTE}the library generic is the TARGET, held through a class or an interface that extends it: the type is no reference to the library's generic, so its type arguments are not related to the source's`],
  [MAPPED, `${NOTE}the library generic is held through a mapped wrapper (\`Readonly\`, \`Pick\`, \`Omit\`, \`Partial\`), whose type is no reference to the library's generic: its members are skipped as the default lib's and nothing relates the arguments`],
  [PACKAGE, `${NOTE}a package's generic (\`react\`'s, \`react-router\`'s), not the default lib's, is the source or the target, held through an intersection, a heritage clause or \`Readonly\`: the pairwise reading of its type arguments needs the type to be a reference to the generic itself, so it is not made and the value comes out typed as the target, unread`],
  [MEMBERS, `${NOTE}a package's generic read through its members (\`{ current: RouteObject }\` is no reference to \`RefObject\`): only a package generic's type arguments are related, pairwise (D419), so an app type that holds the same member is not read against the package's type`],
  [OPTIONAL, `${NOTE}the target's member is OPTIONAL (a union with \`undefined\`: no call signature), so the \`out\` edge falls to the property branch, where the source's library member is skipped as a package declaration: the branch is dead for a callable source`],
];

/** The derived-generics probes: the review's, each RESIDUAL. */
export function derivedProbes(): readonly Probe[] {
  return FAMILIES.flatMap(([rows, why]) => rows.map(([id, code]): Probe => ({ id, code, expected: "RESIDUAL", why })));
}

/** A probe of the review's minors: id, code, class, why, and what the report says. */
type Reviewed = readonly [id: string, code: string, expected: Expected, why: string, says?: string];

/** A container built with no arguments is typed `any` by TypeScript, and a library generic of `any` into a generic of slots is refused: it fails closed (`src/` has none). */
const NO_ARGUMENTS = "refused though clean, a stated conservative refusal: a container built with no arguments is typed `any` and fails closed (`new Map<string, RouteObject>()` passes; `src/` has none)";

const REVIEWED_5: readonly Reviewed[] = [
  [
    "R5 A5b Generator<ReactElement> into Iterator<ReactNode>",
    "declare const a5bs: Generator<ReactElement>;\nexport const a5b: Iterator<ReactNode> = a5bs;",
    "REFUSED",
    "refused though clean, a stated conservative refusal: a bare `Iterator<ReactNode>` has no `[Symbol.iterator]`, so the `out` edge reads the library's `next()`, and pairs every member of the source's `IteratorResult` union with every member of the target's: the source's `IteratorReturnResult<any>` meets the target's `IteratorYieldResult<ReactNode>` (it fails closed; `src/` has none)",
    "next\\(\\) gives value: any",
  ],
  [
    "R5 E1 a Map built with no arguments into Map<string, RouteObject>",
    "export const e1: Map<string, RouteObject> = new Map();",
    "REFUSED",
    NO_ARGUMENTS,
  ],
  [
    "R5 E2 useState<Map<string, ReactNode>>(new Map())",
    "export const e2 = R.useState<Map<string, ReactNode>>(new Map());",
    "REFUSED",
    NO_ARGUMENTS,
  ],
  [
    "R5 E3 new Set() into Set<ReactNode>",
    "export const e3: Set<ReactNode> = new Set();",
    "REFUSED",
    NO_ARGUMENTS,
  ],
  [
    "R5 E4 Array(3).fill(el) into ReactNode[]",
    "export const e4: ReactNode[] = Array(3).fill(el);",
    "REFUSED",
    `${NO_ARGUMENTS} (\`Array(3)\` is an \`any[]\`)`,
  ],
  [
    "R5 K03 Generator<ReactElement> into IterableIterator<ReactNode>",
    "declare const k03s: Generator<ReactElement>;\nexport const k03: IterableIterator<ReactNode> = k03s;",
    "ACCEPTED",
    "the same clean generator into an iterable iterator: the target has a `[Symbol.iterator]`, so the yield step reads it and the `out` edge is not taken (the kill of the mutant that takes it into iterable targets too)",
  ],
  [
    "R5 A5e Generator<ReactElement> into Iterable<ReactNode>",
    "declare const a5es: Generator<ReactElement>;\nexport const a5e: Iterable<ReactNode> = a5es;",
    "ACCEPTED",
    "the same, into an iterable: read by what it yields, no raw text",
  ],
  [
    "R5 K09 ReadableStream<Rt> into an app getReader",
    "declare const k09s: ReadableStream<Rt>;\nexport const k09: { getReader(): ReadableStreamDefaultReader<RouteObject> } = k09s;",
    "REFUSED",
    "the library's `getReader` has overloads (`byob` first): every overload of the library's member is read, not the first (the kill of the mutant that reads one)",
  ],
  [
    "R5 K10 WeakMap<Rt> into two overloads, the slot in the second",
    "declare const k10s: WeakMap<object, Rt>;\nexport const k10: { get(k: object): unknown; get(k: object): RouteObject | undefined } = k10s;",
    "REFUSED",
    "every overload of the target's member is read, not the first (the kill of the mutant that reads one)",
  ],
  [
    "R5 K24 a sync then an async iterator, the raw one async",
    "declare const k24s: { [Symbol.iterator](): Iterator<Rc>; [Symbol.asyncIterator](): AsyncIterator<Rt> };\nexport const k24: AsyncIterable<RouteObject> = k24s;",
    "REFUSED",
    "every iterator property of the source is read, the async one too, not the first (the kill of the mutant that reads one)",
  ],
  [
    "R5 K19 react RefObject<Rt> into RefObject<RouteObject>",
    "declare const k19s: R.RefObject<Rt>;\nexport const k19: R.RefObject<RouteObject> = k19s;",
    "REFUSED",
    "a package's generic (not the default lib's) is read pairwise by its type arguments: nothing else of the corpus holds the package crossing, which the generic gate (`display-flow-generics.test.ts`) holds over every generic the packages export (the kill of the mutants that remove it)",
  ],
  [
    "R5 K62 two different aliases over a function-typed phantom",
    "type Tag62<T> = { readonly id: number; readonly __t?: (x: T) => void };\ntype Other62<T> = { readonly id: number; readonly __o?: (x: T) => void };\ndeclare const k62s: Tag62<string>;\nexport const k62: Other62<ReactNode> = k62s;",
    "ACCEPTED",
    "two DIFFERENT aliases over a phantom argument are not related pairwise by it (only the same alias is: the guard is `same alias` AND the `arg` edge), so the `string` does not meet the `ReactNode` (the kill of the mutants that weaken the guard's conjunction)",
  ],
];

/** The review's minors: the kill probes and the `Generator` pins. */
export function reviewed5Probes(): readonly Probe[] {
  return REVIEWED_5.map(([id, code, expected, why, says]) => ({ id, code, expected, why, ...(says === undefined ? {} : { says }) }));
}
