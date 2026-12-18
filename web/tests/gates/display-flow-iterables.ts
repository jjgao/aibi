/**
 * The iterable corpus of `display/raw-flow` (R90f, round 1 of #216, M1): the default lib's containers crossed with what they hold and with the places a
 * container is handed to a type that imposes its element. The rule reads an iterable by what it yields (`yieldedBy`, in `holds` and between a source and a
 * target that both have one), because the default lib's own members are never stepped into, so a `Map<string, RouteObject>` is read through its iterator
 * alone. This corpus is generated, so that a class is tested and not its instances:
 *
 * - the containers (source and the types it is handed to): `Map` (as a `Map`, a `ReadonlyMap` and an `Iterable` of entries), its `values()` and
 *   `entries()`, `Set` (as a `Set`, a `ReadonlySet` and an `Iterable`) and its `values()`, a generator (as a `Generator`, an `Iterable` and an
 *   `IterableIterator`), an array as an `Iterable`, and an array's iterator;
 * - the element a container is handed to: a `ReactNode` (a slot), a `RouteObject` (a package type that holds a slot), an app type with a `ReactNode` field,
 *   and a plain app type that holds none;
 * - the entry: an annotation, a helper's parameter, a return, an array spread, `Array.from` (inferred and with a type argument), and a constructor (`new Set<E>`,
 *   `new Map<string, E>`) given an array, entries, a generator.
 * Each probe builds the container APART from the place that imposes the element (a literal at the place is read at its leaf, not through the iterator). A container
 * of a text, or of an object that holds one where the element has a slot, is REFUSED; a container of an element (`el`) is ACCEPTED, and so is a container of text
 * where the element holds no slot (a plain app type). `tests/gates/display-flow-iterables.test.ts` holds that every probe of this corpus and of the generics' type-checks (a probe that does not is a
 * type `any`, and reads as another).
 *
 * Round 2 of #216 (M2, the minors): the reviewer's probes that killed the mutants of the yield step (a container below the top of a target, a source that holds a slot as well as
 * text, an iterator with several results or signatures, one typed `any`, a clean `IterableIterator` whose return is `any`), and the other library generics that carry a value out
 * of a member (`AsyncIterable`, `WeakMap`, `WeakRef`, `PromiseSettledResult`, `IteratorResult`, a structural `get` over a `Map`): all generic over the default lib, so the rule reads
 * the type arguments of a library generic (`display-flow-generics.ts` crosses every generic the default lib declares, in one shape only, `G<Raw>` handed to `G<RouteObject>`: a generic held
 * through an intersection, a heritage clause, a mapped wrapper or an optional member is the M3 residual of `display-flow-derived.ts`).
 *
 * Not read, a stated residual (the generic gate and the hand probes): a library signature BOUND (`map.get.bind(map)`, S8), a value built apart and typed `unknown`.
 */
import type { Expected, Probe } from "./display-flow-types";

/** The declarations every probe reads, and the file it is linted at. */
export const ITERABLE_HEADER = [
  'import type { ReactElement, ReactNode } from "react";',
  'import { createHashRouter, type Fetcher, type RouteObject } from "react-router";',
  "declare const raw: string;",
  "declare const el: ReactElement;",
  'function* genR() { yield { path: "/", element: raw }; }',
  "declare const ents: readonly (readonly [string, { path: string; element: string }])[];",
  "type Rt = { path: string; element: string };",
  "type Rc = { path: string; element: ReactElement };",
  "declare const rawSet: Set<Rt>;",
  "declare const anyv: any;",
  "declare const key: object;",
].join("\n");
export const ITERABLE_FILE = "src/catalogue/probe-display.tsx";

/** What a container holds: the element type a container is handed to, the value that carries a text to it, the value that carries an element, and the local
 * declarations it needs; `plain` holds no slot, so the text is no raw text there. */
interface Element {
  readonly name: string;
  readonly type: string;
  readonly text: string;
  readonly clean?: string;
  readonly declaration?: string;
}

const ELEMENTS: readonly Element[] = [
  { name: "ReactNode", type: "ReactNode", text: "raw", clean: "el" },
  { name: "RouteObject", type: "RouteObject", text: '{ path: "/", element: raw }', clean: '{ path: "/", element: el }' },
  { name: "Holder", type: "Holder", text: "{ label: raw }", clean: "{ label: el }", declaration: "type Holder = { readonly label: ReactNode };" },
  { name: "Plain", type: "Plain", text: "{ label: raw }", declaration: "type Plain = { readonly label: string };" },
];

/** A container: how it is built from a value, the types it is handed to, and how it is read as a list of its elements (`values`). */
interface Shape {
  readonly name: string;
  readonly build: (value: string) => string;
  readonly targets: (element: string) => readonly string[];
  /** The expression of the container's elements, for the spread and `Array.from` (absent: not a list of the element, a map's entries). */
  readonly values?: string;
}

const SHAPES: readonly Shape[] = [
  { name: "Map", build: (v) => `const src = new Map([["a", ${v}]]);`, targets: (e) => [`Map<string, ${e}>`, `ReadonlyMap<string, ${e}>`, `Iterable<readonly [string, ${e}]>`], values: "src.values()" },
  { name: "Map.values()", build: (v) => `const src = new Map([["a", ${v}]]).values();`, targets: (e) => [`Iterable<${e}>`, `IterableIterator<${e}>`], values: "src" },
  { name: "Map.entries()", build: (v) => `const src = new Map([["a", ${v}]]).entries();`, targets: (e) => [`Iterable<[string, ${e}]>`] },
  { name: "Set", build: (v) => `const src = new Set([${v}]);`, targets: (e) => [`Set<${e}>`, `ReadonlySet<${e}>`, `Iterable<${e}>`], values: "src" },
  { name: "Set.values()", build: (v) => `const src = new Set([${v}]).values();`, targets: (e) => [`IterableIterator<${e}>`], values: "src" },
  { name: "generator", build: (v) => `function* gen() { yield ${v}; }\nconst src = gen();`, targets: (e) => [`Generator<${e}, void, unknown>`, `Iterable<${e}>`, `IterableIterator<${e}>`], values: "src" },
  { name: "array", build: (v) => `const src = [${v}];`, targets: (e) => [`Iterable<${e}>`], values: "src" },
  { name: "array iterator", build: (v) => `const src = [${v}][Symbol.iterator]();`, targets: (e) => [`IterableIterator<${e}>`], values: "src" },
];

/** The entries that impose a target TYPE on a container: the code after the container's, given the target. */
const IMPOSED: readonly (readonly [name: string, code: (target: string) => string])[] = [
  ["annotation", (t) => `const t: ${t} = src; return t;`],
  ["helper parameter", (t) => `function take(x: ${t}) { return x; }\nreturn take(src);`],
  ["return", (t) => `function give(): ${t} { return src; }\nreturn give;`],
];

/** The entries that impose the ELEMENT on a list of the container's elements. */
const LISTED: readonly (readonly [name: string, code: (element: string, values: string) => string])[] = [
  ["spread", (e, v) => `const a: ${e}[] = [...${v}]; return a;`],
  ["Array.from", (e, v) => `const a: ${e}[] = Array.from(${v}); return a;`],
  ["Array.from<E>", (e, v) => `const a = Array.from<${e}>(${v}); return a;`],
];

/** The constructors: a container built apart, given to `new Set<E>` or `new Map<string, E>`. */
const CONSTRUCTED: readonly (readonly [name: string, build: (value: string) => string, code: (element: string) => string])[] = [
  ["new Set<E>(array)", (v) => `const src = [${v}];`, (e) => `return new Set<${e}>(src);`],
  ["new Set<E>(generator)", (v) => `function* gen() { yield ${v}; }\nconst src = gen();`, (e) => `return new Set<${e}>(src);`],
  ["new Map<string, E>(entries)", (v) => `const src = [["a", ${v}] as const];`, (e) => `return new Map<string, ${e}>(src);`],
  ["new Map<string, E>(Map.entries())", (v) => `const src = new Map([["a", ${v}]]).entries();`, (e) => `return new Map<string, ${e}>(src);`],
];

/** The pin of an entry that hands the container to a type: the report says what an iterable yields. */
const SAYS = "an iterable of";

/** A probe, `IT <element>[ text|clean] <container> -> <entry> <target>`. */
function probe(id: string, declaration: string | undefined, code: string, expected: Expected, why: string, says?: string): Probe {
  const fn = `it_${id.replace(/\W/gu, "_")}`;
  const text = `export function ${fn}() { ${declaration === undefined ? "" : `${declaration}\n`}${code} }`;
  return { id, code: text, expected, why, ...(says === undefined ? {} : { says }) };
}

/** The first review's probes (round 1 of #216, M1): a raw text carried to a real router's `element` by a container that is not an array, one for each way the review
 * found, all of them accepted by the rule before the iterated type was read. */
const REVIEWED: readonly (readonly [id: string, code: string])[] = [
  ["RV m1 Map of app objects widened to Map<string, RouteObject>", 'const m1 = new Map([["a", { path: "/", element: raw }]]);\nconst mr1: Map<string, RouteObject> = m1;\nexport const r1 = createHashRouter([...mr1.values()]);'],
  ["RV m2 generator into Iterable<RouteObject>", 'function* g2() { yield { path: "/", element: raw }; }\nconst it2: Iterable<RouteObject> = g2();\nexport const r2 = createHashRouter([...it2]);'],
  ["RV m3 Set into ReadonlySet<RouteObject>", 'const s3 = new Set([{ path: "/", element: raw }]);\nconst ss3: ReadonlySet<RouteObject> = s3;\nexport const r3x = createHashRouter(Array.from(ss3));'],
  ["RV n61 Map<string, RouteObject> from entries built apart", 'const e61 = [["a", { path: "/", element: raw }]] as const;\nconst m61 = new Map<string, RouteObject>(e61);\nexport const r61 = createHashRouter([...m61.values()]);'],
  ["RV n62 Map<string, RouteObject> from typed entries", "const m62 = new Map<string, RouteObject>(ents);\nexport const r62 = createHashRouter([...m62.values()]);"],
  ["RV n63 Set<RouteObject> from an array built apart", 'const a63 = [{ path: "/", element: raw }];\nconst s63 = new Set<RouteObject>(a63);\nexport const r63 = createHashRouter([...s63]);'],
  ["RV n64 Array.from<RouteObject> of a generator", "export const r64 = createHashRouter(Array.from<RouteObject>(genR()));"],
  ["RV n66 a helper that takes an Iterable<RouteObject>", "function build(rs: Iterable<RouteObject>) { return createHashRouter([...rs]); }\nexport const r66 = build(genR());"],
];

/** The iterable corpus: every container x every element x every entry; see the header. */
export function iterableProbes(): readonly Probe[] {
  const probes: Probe[] = REVIEWED.map(([id, code]) => ({ id, code, expected: "REFUSED", why: "a raw text reaches the real router's `element` through a container that is not an array: the iterator's yield is read into the package type that holds a slot", says: SAYS }));
  for (const element of ELEMENTS) {
    const variants: readonly (readonly [string, string, Expected])[] = [["text", element.text, element.clean === undefined ? "ACCEPTED" : "REFUSED"], ...(element.clean === undefined ? [] : [["clean", element.clean, "ACCEPTED"] as const])];
    for (const [variant, value, expected] of variants) {
      const label = `${element.name} ${variant}`;
      const why = (shape: string, entry: string): string =>
        expected === "ACCEPTED"
          ? `a ${shape} of ${variant === "clean" ? "elements" : "text"} handed to ${element.name} by ${entry}: ${variant === "clean" ? "no raw text" : "the element holds no slot, so the text is no raw text"}`
          : `a ${shape} of a raw text handed to ${element.name} by ${entry}: the iterator's yield is read into the element type that holds a slot`;
      for (const shape of SHAPES) {
        const built = shape.build(value);
        for (const target of shape.targets(element.type)) {
          for (const [entry, code] of IMPOSED) {
            probes.push(probe(`IT ${label} ${shape.name} -> ${entry} ${target}`, `${element.declaration ?? ""}\n${built}`, code(target), expected, why(shape.name, entry), expected === "REFUSED" ? SAYS : undefined));
          }
        }
        if (shape.values !== undefined) {
          for (const [entry, code] of LISTED) {
            probes.push(probe(`IT ${label} ${shape.name} -> ${entry}`, `${element.declaration ?? ""}\n${built}`, code(element.type, shape.values), expected, why(shape.name, entry)));
          }
        }
      }
      for (const [entry, build, code] of CONSTRUCTED) {
        probes.push(probe(`IT ${label} ${entry}`, `${element.declaration ?? ""}\n${build(value)}`, code(element.type), expected, why(entry, entry)));
      }
    }
  }
  return probes;
}

/** A probe of the round-2 list: id, code, class, why. */
type Row = readonly [id: string, code: string, expected: Expected, why: string, says?: string];

/** What round 2 of #216 found or killed: see the header. The ids are unique in the corpora (`KILLS` names them). */
const REVIEWED_2: readonly Row[] = [
  ["RV2 H1 AsyncIterable of a generator, for await into the router", 'async function* g() { yield { path: "/", element: raw }; }\nexport async function h1() { const it: AsyncIterable<RouteObject> = g(); const rs: RouteObject[] = []; for await (const r of it) rs.push(r); return createHashRouter(rs); }', "REFUSED", "an async iterable is read by what it yields (`[Symbol.asyncIterator]`)"],
  ["RV2 H1b AsyncGenerator<RouteObject>", 'async function* g1b() { yield { path: "/", element: raw }; }\nexport function h1b() { const it: AsyncGenerator<RouteObject> = g1b(); return it; }', "REFUSED", "an async generator into an async generator of a slot-holding type"],
  ["RV2 H1c AsyncIterableIterator<RouteObject>", 'async function* g1c() { yield { path: "/", element: raw }; }\nexport function h1c() { const it: AsyncIterableIterator<RouteObject> = g1c(); return it; }', "REFUSED", "an async generator into an async iterable iterator"],
  ["RV2 H1d AsyncIterable<ReactNode> of text, for await into a render", "async function* g8() { yield raw; }\nexport async function h8(render: (x: ReactNode) => void) { const it: AsyncIterable<ReactNode> = g8(); for await (const x of it) render(x); }", "REFUSED", "an async iterable of text into an async iterable of a slot"],
  ["RV2 H2 WeakMap get into the router", 'export function h2() { const w: WeakMap<object, RouteObject> = new WeakMap([[key, { path: "/", element: raw }]]); const r = w.get(key); return r === undefined ? null : createHashRouter([r]); }', "REFUSED", "the type arguments of a library generic are read pairwise (`WeakMap<object, S>` into `WeakMap<object, T>`)"],
  ["RV2 H2b WeakMap built apart", "declare const wr: WeakMap<object, Rt>;\nexport function h2b() { const w: WeakMap<object, RouteObject> = wr; return w; }", "REFUSED", "the same, a typed source"],
  ["RV2 H3 Promise.allSettled values into the router", 'export async function h3() { const rs: PromiseSettledResult<RouteObject>[] = await Promise.allSettled([Promise.resolve({ path: "/", element: raw })]); return createHashRouter(rs.flatMap((r) => (r.status === "fulfilled" ? [r.value] : []))); }', "REFUSED", "an alias of a union of generics: each member of the same generic pairwise"],
  ["RV2 H3b PromiseFulfilledResult built apart", "declare const pf: PromiseFulfilledResult<Rt>;\nexport const h3b: PromiseFulfilledResult<RouteObject> = pf;", "REFUSED", "the generic of a settled result"],
  ["RV2 H4 IteratorResult value into the router", 'function* g4() { yield { path: "/", element: raw }; }\nexport function h4() { const r: IteratorResult<RouteObject, void> = g4().next(); return r.done === true ? null : createHashRouter([r.value]); }', "REFUSED", "a generator's `next()` result read through its type arguments"],
  ["RV2 H5 WeakRef deref into the router", 'export function h5() { const w: WeakRef<RouteObject> = new WeakRef({ path: "/", element: raw }); const r = w.deref(); return r === undefined ? null : createHashRouter([r]); }', "REFUSED", "a reference whose only member gives its argument out"],
  ["RV2 H6 structural getter over a Map", 'declare const rawMap: Map<string, Rt>;\nexport function h6() { const g: { get(k: string): RouteObject | undefined } = rawMap; const r = g.get("a"); return r === undefined ? null : createHashRouter([r]); }', "REFUSED", "an app type with a `get`, given a library container: what its member gives out (the signature's return, instantiated) flows into the target's member of that name"],
  ["RV2 H6b Pick of a Map's get", "declare const rawMap2: Map<string, Rt>;\nexport const h6b: Pick<Map<string, RouteObject>, \"get\"> = rawMap2;", "REFUSED", "the same through `Pick`, a mapped type over a library generic"],
  ["RV2 A41 TypedPropertyDescriptor built apart", 'const d41 = { value: { path: "/", element: raw } };\nexport const t41: TypedPropertyDescriptor<RouteObject> = d41;', "REFUSED", "a library generic's member holds the type argument: the property edge reads it"],
  ["RV2 H9 TypedPropertyDescriptor<ReactNode> into defineProperty", 'export function h9() { const r: RouteObject = { path: "/" }; const d: TypedPropertyDescriptor<ReactNode> = { value: raw }; Object.defineProperty(r, "element", d); return createHashRouter([r]); }', "REFUSED", "the text is read at its own position, into a slot-typed property"],
  ["RV2 K62 any into WeakMap<object, RouteObject>", "export function k62() { const w: WeakMap<object, RouteObject> = anyv; return w; }", "REFUSED", "an `any` into a library generic whose arguments hold a slot fails closed, as into a `Set` of slots (D07)"],
  ["RV2 C07 an iterable parameter given where a ReactNode is wanted", "const hc07 = { m(x: Iterable<ReactNode>) { void x; } };\nexport const r8c: { m(x: ReactNode): void } = hc07;", "REFUSED", "legal TypeScript only through method bivariance, and a ReactNode may be a string, which is an iterable: it fails closed (D429); `src/` has none", "a function that is given an iterable of"],
  ["RV2 K02a an object holding an Iterable<RouteObject>, built apart", "export function k02a() { const s = { routes: rawSet }; const o: { readonly routes: Iterable<RouteObject> } = s; return o; }", "REFUSED", "a container below the top of a target (the yield is one step of the walk)"],
  ["RV2 K02b a Record of Iterable<RouteObject>", "export function k02b() { const s = { a: rawSet }; const o: Record<string, Iterable<RouteObject>> = s; return o; }", "REFUSED", "a container below the top, through an index signature"],
  ["RV2 K08 a source iterable that yields two kinds, the second raw", "type Two2 = { [Symbol.iterator](): { next(): { done?: false; value: Rc } | { done?: false; value: Rt } | { done: true; value: undefined } } };\ndeclare const two2: Two2;\nexport function k08() { const t: Iterable<RouteObject> = two2; return t; }", "REFUSED", "every yield of the source is read, not the first"],
  ["RV2 K09b a target iterable that yields two kinds, the slot in the second", "type Two4 = { [Symbol.iterator](): { next(): { done?: false; value: { readonly n: string } } | { done?: false; value: RouteObject } | { done: true; value: undefined } } };\ntype Src4 = { [Symbol.iterator](): { next(): { done?: false; value: { readonly n: string } } | { done?: false; value: Rt } | { done: true; value: undefined } } };\ndeclare const s4: Src4;\nexport function k09b() { const t: Two4 = s4; return t; }", "REFUSED", "every yield of the target is read, not the first"],
  ["RV2 K00b an intersection target, the slot in the second iterable", "export function k00b() { const t: Iterable<{ readonly path?: string }> & Iterable<RouteObject> = rawSet; return t; }", "REFUSED", "every iterator signature of the target is read"],
  ["RV2 K12 a Map of objects that hold a slot and a text", "type Both = { readonly node: ReactElement; readonly label: string; readonly extra: ReactNode };\ndeclare const mb: Map<string, Both>;\nexport function k12() { const t: ReadonlyMap<string, { readonly node: ReactNode; readonly label: ReactNode; readonly extra: ReactNode }> = mb; return t; }", "REFUSED", "a source that holds a slot as well as a text is read all the same"],
  ["RV2 K12b a Set of a route whose element is a ReactNode", "declare const sb: Set<{ path: string; element: ReactNode }>;\nexport function k12b() { const t: Iterable<RouteObject> = sb; return t; }", "REFUSED", "a slot-typed value is read into a slot"],
  ["RV2 K16 an iterator property typed any", "declare const w16: { [Symbol.iterator]: any };\nexport function k16() { const t: Iterable<RouteObject> = w16; return t; }", "REFUSED", "an iterator that cannot be read yields `any`, which fails closed"],
  ["RV2 K17 an iterator that returns any", "declare const w17: { [Symbol.iterator](): any };\nexport function k17() { const t: Iterable<RouteObject> = w17; return t; }", "REFUSED", "the same, a signature whose return is `any`"],
  ["RV2 K19 an intersection of two iterables, the raw second", "declare const w19: Iterable<Rc> & Iterable<Rt>;\nexport function k19() { const t: Iterable<RouteObject> = w19; return t; }", "REFUSED", "every iterator signature of the source is read"],
  ["RV2 K11 a clean IterableIterator", "declare const ii: IterableIterator<Rc>;\nexport function k11() { const t: Iterable<RouteObject> = ii; return t; }", "ACCEPTED", "a clean iterable iterator: no raw text"],
  ["RV2 K11b a clean Generator whose return type is any", "declare const gi: Generator<Rc, any>;\nexport function k11b() { const t: Iterable<RouteObject> = gi; return t; }", "ACCEPTED", "the `done: true` result is not a yield: its `any` is not read"],
  ["RV2 K11c a clean Set", "declare const sc: Set<Rc>;\nexport function k11c() { const t: Iterable<RouteObject> = sc; return t; }", "ACCEPTED", "a clean Set"],
  ["RV2 K82 a generic function that returns text, given a union of a slot-returning one and a number", "declare const gf: <T>(x: T) => string;\nexport function k82() { const f: (<T>(x: T) => ReactNode) | number = gf; return f; }", "REFUSED", "a callable member of the target is read though the union has another"],
  ["RV2 K82b the same with no union", "declare const gf2: <T>(x: T) => string;\nexport function k82b() { const f: <T>(x: T) => ReactNode = gf2; return f; }", "REFUSED", "a generic function that returns text into one that returns a slot"],
  ["RV2 P1 a text into an Iterable<ReactNode>, read nowhere", "export function p1() { const t: Iterable<ReactNode> = raw; return t; }", "ACCEPTED", "a primitive source is not read by the yield edge (the walk steps between objects): a `string` is an iterable of strings, held at the read, where the binding goes into a slot (P2)"],
  ["RV2 P2 the same text read into a slot", "declare function showP2(x: ReactNode): void;\nexport function p2() { const t: Iterable<ReactNode> = raw; showP2(t); }", "REFUSED", "the binding typed `Iterable<ReactNode>` is read into a slot: refused where it is read"],
  ["RV2 FA an alias with a type argument, Fetcher<S> into Fetcher<T>", "declare const fa: Fetcher<Rt>;\nexport const fb: Fetcher<RouteObject> = fa;", "REFUSED", "an alias of a union of types that differ in their type argument alone: its arguments pairwise (a union's members lose the alias)"],
  ["RV2 FAc the same, a clean route", "declare const fc: Fetcher<Rc>;\nexport const fd: Fetcher<RouteObject> = fc;", "ACCEPTED", "no raw text in the argument"],
  ["RV2 A32 a structural forEach given a Map", "declare const rawMap32: Map<string, Rt>;\ntype Each32 = { forEach(cb: (v: RouteObject) => void): void };\nexport function a32() { const e: Each32 = rawMap32; const rs: RouteObject[] = []; e.forEach((r) => rs.push(r)); return createHashRouter(rs); }", "REFUSED", "what the library's `forEach` calls its callback with (its parameters, instantiated) flows into the target's callback's"],
  ["RV2 A32b the same, a clean Map", "declare const cleanMap32: Map<string, Rc>;\ntype Each32b = { forEach(cb: (v: RouteObject) => void): void };\nexport function a32b() { const e: Each32b = cleanMap32; return e; }", "ACCEPTED", "no raw text"],
  ["RV2 A32c the same, a Set", "type Each32c = { forEach(cb: (v: RouteObject) => void): void };\nexport function a32c() { const e: Each32c = rawSet; return e; }", "REFUSED", "a Set's `forEach`"],
  ["RV2 A32d the same, an array", "declare const rawArr32: Rt[];\ntype Each32d = { forEach(cb: (v: RouteObject) => void): void };\nexport function a32d() { const e: Each32d = rawArr32; return e; }", "REFUSED", "an array given an app type that has only some of its members: its own members are read as a library generic's are"],
  ["RV2 NI NoInfer<RouteObject> given a route that holds a text", "declare const rawRoute: Rt;\nexport const ni: NoInfer<RouteObject> = rawRoute;", "REFUSED", "a substitution type over a type that is not deferred is read as what it stands for"],
  ["RV2 NIc NoInfer<RouteObject> given a clean route", "declare const cleanRoute: Rc;\nexport const nic: NoInfer<RouteObject> = cleanRoute;", "ACCEPTED", "the same, no raw text"],
];

/** The round-2 probes of this corpus. */
export function reviewedProbes(): readonly Probe[] {
  return REVIEWED_2.map(([id, code, expected, why, says]) => ({ id, code, expected, why, ...(says === undefined ? {} : { says }) }));
}

/** An `Iterator<T>` that is not iterable has nothing to yield from but its `next`: the library's own member of that name is read (`next()` gives `IteratorResult<T>`, whose
 * type arguments are the source's). */
export function iteratorProbes(): readonly Probe[] {
  return [
    probe("IT Iterator<ReactNode> from a generator of text", undefined, "function* gen() { yield raw; }\nconst src = gen();\nconst t: Iterator<ReactNode> = src; return t;", "REFUSED", "a bare `Iterator<ReactNode>` has no `[Symbol.iterator]`: the library's `next` gives what the generator yields (`IteratorResult`'s type arguments)"),
    probe("IT Iterator<ReactNode> from a generator of elements", undefined, "function* gen() { yield el; }\nconst src = gen();\nconst t: Iterator<ReactNode> = src; return t;", "ACCEPTED", "the same, a clean generator (`Generator<ReactElement, void, unknown>`: the `void` and `unknown` arguments are not read)"),
  ];
}
