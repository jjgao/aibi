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
 * where the element holds no slot (a plain app type). `tests/gates/display-flow-iterables.test.ts` holds that every probe type-checks (a probe that does not is a
 * type `any`, and reads as another).
 *
 * Not read, a stated residual (RESIDUAL probes below): an `Iterator<T>` with no `[Symbol.iterator]` (nothing yields from it but its `next`, a default-lib member).
 */
import type { Expected, Probe } from "./display-flow-types";

/** The declarations every probe reads, and the file it is linted at. */
export const ITERABLE_HEADER = [
  'import type { ReactElement, ReactNode } from "react";',
  'import { createHashRouter, type RouteObject } from "react-router";',
  "declare const raw: string;",
  "declare const el: ReactElement;",
  'function* genR() { yield { path: "/", element: raw }; }',
  "declare const ents: readonly (readonly [string, { path: string; element: string }])[];",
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

/** The stated residual: an `Iterator<T>` that is not iterable has nothing to yield from but its `next`, a default-lib member that is never stepped into. */
export function iteratorResidual(): readonly Probe[] {
  return [
    probe("IT residual Iterator<ReactNode> from a generator", undefined, "function* gen() { yield raw; }\nconst src = gen();\nconst t: Iterator<ReactNode> = src; return t;", "RESIDUAL", "a bare `Iterator<ReactNode>` has no `[Symbol.iterator]`: its `next` is a default-lib member, never stepped into (D419)"),
  ];
}
