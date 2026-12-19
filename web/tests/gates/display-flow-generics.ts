/**
 * The generic gate's data (R90f, round 2 of #216, M2): every generic interface, class and type alias the TypeScript default lib declares (125 on the lib the app is
 * checked against), each with the outcome of one generated probe, "a value of `G<Raw>` reaching a `G<RouteObject>`" (`Raw` is a route whose `element` is a text: it
 * is assignable to `RouteObject`, so a `G<Raw>` is a `G<RouteObject>` wherever `G` is covariant in it):
 *
 * - `REFUSED`: the probe type-checks and `display/raw-flow` refuses it. Where an argument of `G` comes out of one of its members (the gate's own oracle: the checker's
 *   instance of `G<Marker>` has the marker in the return of a signature, or in a property, or in a parameter of a parameter) the entry must be REFUSED, never accepted; a `G` that
 *   only takes its argument IN (a `WeakSet`, a writable stream), or computes a mapped type, is refused where the rule reads no variance (its reason says it fails closed);
 * - `ACCEPTED`: the probe type-checks, nothing of the argument comes out (a utility over a function type or a string, an argument constrained to a buffer or a DOM type, which no
 *   route fills), and the rule accepts it;
 * - `EXEMPT`: the probe does not type-check (`G` is contravariant or invariant in its argument, so TypeScript accepts no `G<Raw>` where a `G<RouteObject>` is wanted: the flow reaches
 *   it only through a structural source, read by the property edges, A41).
 *
 * `display-flow-generics.test.ts` enumerates the default lib through the checker, holds that the table names every generic once and nothing else (a generic a new release of
 * TypeScript adds has no entry and fails), that each probe type-checks or does not as its entry says, that the oracle agrees, and the counts; it also runs the same crossing over
 * the generics `react` and `react-router` export. The probes of the REFUSED and ACCEPTED entries are in the corpus (group `r4-generics`, `display-flow-corpora.ts`).
 */
import type { Probe } from "./display-flow-types";

/** The declarations every generic probe reads, and the file it is linted at. */
export const GENERIC_HEADER = [
  'import { type RouteObject } from "react-router";',
  "type Raw = { path: string; element: string };",
].join("\n");
export const GENERIC_FILE = "src/catalogue/probe-display.tsx";

/** What an entry says of its generic. */
export interface GenericRow {
  readonly arity: number;
  readonly outcome: "REFUSED" | "ACCEPTED" | "EXEMPT";
  readonly why: string;
  /** The type arguments of the source and of the target where the default (`Raw`, `RouteObject`, for each parameter) does not type-check or says nothing. */
  readonly args?: readonly [source: readonly string[], target: readonly string[]];
}

/** A group of entries with one outcome and reason: `Name:arity` (arity 1 left out). */
function group(outcome: GenericRow["outcome"], why: string, names: string, args?: Readonly<Record<string, readonly [readonly string[], readonly string[]]>>): [string, GenericRow][] {
  return names.split(/\s+/u).filter((name) => name !== "").map((entry) => {
    const [name = "", arity = "1"] = entry.split(":");
    const given = args?.[name];
    return [name, { arity: Number(arity), outcome, why, ...(given === undefined ? {} : { args: given }) }];
  });
}

const OUT = "a value of the argument comes out of a member of the generic (a method's return, a property, an iterator's result): the walk reads the library's own member, the type arguments pairwise, or what the generic yields";
const CLOSED_INPUT = "fails closed: the argument only goes IN (a parameter of a method), so nothing is read out; the rule reads no variance, so an argument that differs is refused";
const MAPPED = "fails closed: a mapped type over the argument, whose properties are the argument's own (read as such by the property edges, so the argument's text reaches them)";
const UTILITY = "a type-level utility over a function, a constructor or a string type: the instance is a type computed from the argument (a function's parameters and returns are read by the call edges), so no value of the argument comes out and no route fills it";
const CONSTRAINED = "the argument is constrained to a buffer, a DOM or a WebAssembly type, or to a function: no route fills it";
const INVARIANT = "contravariant or invariant in its argument: TypeScript accepts no `G<Raw>` where a `G<RouteObject>` is wanted, so the flow reaches it only through a structural source (A41)";

/** The default lib's generics, by their qualified name. */
export const GENERICS: Readonly<Record<string, GenericRow>> = Object.fromEntries([
  ...group(
    "REFUSED",
    OUT,
    "OmitThisParameter ReadonlyArray ConcatArray Array PromiseLike Promise Awaited ArrayLike Extract:2 NonNullable CustomEventInit MessageEventInit ReadableStreamReadDoneResult ReadableStreamReadValueResult ReadableWritablePair:2 UnderlyingDefaultSource UnderlyingSource CustomEvent MessageEvent ReadableStream ReadableStreamDefaultReader TransformStream:2 LockGrantedCallback TransformerFlushCallback TransformerStartCallback UnderlyingSourcePullCallback UnderlyingSourceStartCallback ReadableStreamReadResult ReadableStreamReader FormDataIterator HeadersIterator MediaKeyStatusMapIterator StylePropertyMapReadOnlyIterator URLSearchParamsIterator Map:2 ReadonlyMap:2 WeakMap:2 Set ReadonlySet Generator:3 IteratorYieldResult IteratorReturnResult IteratorResult:2 Iterator:3 Iterable:3 IterableIterator:3 IteratorObject:3 ArrayIterator MapIterator SetIterator StringIterator AsyncGenerator:3 AsyncIterator:3 AsyncIterable:3 AsyncIterableIterator:3 AsyncIteratorObject:3 PromiseFulfilledResult PromiseSettledResult RegExpStringIterator WeakRef Intl.SegmentIterator ClassGetterDecoratorContext:2 ClassAccessorDecoratorContext:2 ClassAccessorDecoratorTarget:2 ClassAccessorDecoratorResult:2 ClassFieldDecoratorContext:2",
  ),
  ...group("REFUSED", OUT, "Record:2", { Record: [["string", "Raw"], ["string", "RouteObject"]] }),
  ...group("REFUSED", OUT, "FlatArray:2", { FlatArray: [["Raw", "number"], ["RouteObject", "number"]] }),
  ...group("REFUSED", CLOSED_INPUT, "ReadableStreamDefaultController TransformStreamDefaultController WritableStream WritableStreamDefaultWriter ReadableStreamController WeakSet ProxyHandler FinalizationRegistry ClassSetterDecoratorContext:2"),
  ...group("REFUSED", MAPPED, "Partial Readonly"),
  ...group("REFUSED", "fails closed: `NoInfer<T>` is a substitution type that stands for `T` (read as such), and nothing comes out of the intrinsic itself", "NoInfer"),
  ...group("REFUSED", "fails closed: `ThisType<T>` is a marker for `this` in an object literal, whose argument is no member; the rule reads no variance, so an argument that differs is refused", "ThisType"),
  ...group("REFUSED", MAPPED, "Pick:2", { Pick: [["Raw", '"element"'], ["RouteObject", '"element"']] }),
  ...group("REFUSED", MAPPED, "Omit:2", { Omit: [["Raw", '"path"'], ["RouteObject", '"path"']] }),
  ...group("REFUSED", "a computed type: `Exclude<Raw | string, string>` is `Raw`, read as such", "Exclude:2", { Exclude: [["Raw | string", "string"], ["RouteObject | string", "string"]] }),
  ...group("ACCEPTED", UTILITY, "ThisParameterType Parameters ConstructorParameters ReturnType InstanceType Uppercase Lowercase Capitalize Uncapitalize OptionalPostfixToken OptionalPrefixToken", {
    Parameters: [["(...args: any) => any"], ["(...args: any) => any"]],
    ConstructorParameters: [["abstract new (...args: any) => any"], ["abstract new (...args: any) => any"]],
    ReturnType: [["(...args: any) => any"], ["(...args: any) => any"]],
    InstanceType: [["abstract new (...args: any) => any"], ["abstract new (...args: any) => any"]],
    Uppercase: [["string"], ["string"]],
    Lowercase: [["string"], ["string"]],
    Capitalize: [["string"], ["string"]],
    Uncapitalize: [["string"], ["string"]],
    OptionalPostfixToken: [["string"], ["string"]],
    OptionalPrefixToken: [["string"], ["string"]],
  }),
  ...group(
    "ACCEPTED",
    CONSTRAINED,
    "ArrayBufferView DataView Int8Array Uint8Array Uint8ClampedArray Int16Array Uint16Array Int32Array Uint32Array Float32Array Float64Array BigInt64Array BigUint64Array HTMLCollectionOf NodeListOf ProgressEvent ClassDecoratorContext WebAssembly.Global WebAssembly.GlobalDescriptor ClassMethodDecoratorContext:2",
    {
      ArrayBufferView: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      DataView: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      Int8Array: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      Uint8Array: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      Uint8ClampedArray: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      Int16Array: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      Uint16Array: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      Int32Array: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      Uint32Array: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      Float32Array: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      Float64Array: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      BigInt64Array: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      BigUint64Array: [["ArrayBufferLike"], ["ArrayBufferLike"]],
      HTMLCollectionOf: [["Element"], ["Element"]],
      NodeListOf: [["Node"], ["Node"]],
      ProgressEvent: [["EventTarget"], ["EventTarget"]],
      ClassDecoratorContext: [["abstract new (...args: any) => any"], ["abstract new (...args: any) => any"]],
      "WebAssembly.Global": [['"i32"'], ['"i32"']],
      "WebAssembly.GlobalDescriptor": [['"i32"'], ['"i32"']],
      ClassMethodDecoratorContext: [["unknown", "() => void"], ["unknown", "() => void"]],
    },
  ),
  ...group("EXEMPT", INVARIANT, "Required MessageEventTarget QueuingStrategySize UnderlyingSinkWriteCallback TypedPropertyDescriptor Transformer:2 QueuingStrategy UnderlyingSink IDBRequest TransformerTransformCallback:2"),
]);

/** The two sides of a generic's probe: the type arguments of the source and of the target. */
export function argumentsOf(row: GenericRow): readonly [string, string] {
  const [source, target] = row.args ?? [Array.from({ length: row.arity }, () => "Raw"), Array.from({ length: row.arity }, () => "RouteObject")];
  return [source.join(", "), target.join(", ")];
}

/** A generic's probe: a value of `G<source arguments>` given where a `G<target arguments>` is wanted. */
export function genericCode(name: string, row: GenericRow, index: number): string {
  const [source, target] = argumentsOf(row);
  return `declare const gs${String(index)}: ${name}<${source}>;\nexport const gt${String(index)}: ${name}<${target}> = gs${String(index)};`;
}

/** The corpus's probes of the table: one for each REFUSED or ACCEPTED entry (an EXEMPT one does not type-check, so it is not a probe; the gate holds that it does not). */
export function genericProbes(): readonly Probe[] {
  return Object.entries(GENERICS).flatMap(([name, row], index) =>
    row.outcome === "EXEMPT"
      ? []
      : [
          {
            id: `GN ${name}`,
            code: genericCode(name, row, index),
            expected: row.outcome,
            why: row.why,
          },
        ],
  );
}
