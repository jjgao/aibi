/**
 * The cross of R90g's class test (`display-slots-cross.test.ts`; PR 217's review, round 2, MA1: a merged value read by only one of its readings): a component target, whose extra
 * member is of each kind a target can have, given a value that is each kind of component, merged with each kind of part by `Object.assign`. The expected class is a closed form that
 * reads nothing of the rule: a value is read by EVERY reading it has, so it is refused if any part of it is raw, or a class, or says only `ReactNode`, and accepted only where every
 * part is clean. Only a placement `tsc` accepts is a probe (the others are counted, asserted rejected, and linted by nothing), as in the slot corpus.
 *
 * The parts are declared by type (`declare const`), so that no declaration reports by itself and a probe's class is the placement's: the corpus has the constructed values.
 */
import type { Group, Probe } from "./display-flow-types";
import { SLOT_FILE } from "./display-slots-corpus";

/** The declarations the cross reads: the package types, the app's functions and a class, and a lazy and a memo of each body, declared by type. */
export const CROSS_HEADER = [
  'import { Component, type ComponentType, type ForwardRefExoticComponent, type LazyExoticComponent, type MemoExoticComponent, type ReactElement, type ReactNode } from "react";',
  'import { Outlet } from "react-router";',
  "declare const raw: string;",
  "function CleanFn(): ReactElement { return <p>x</p>; }",
  "function RawFn() { return raw; }",
  "class RawClass extends Component { override render() { return raw; } }",
  "declare const LazyRaw: LazyExoticComponent<() => string>;",
  "declare const LazyClean: LazyExoticComponent<() => ReactElement>;",
  "declare const MemoRaw: MemoExoticComponent<() => string>;",
  "declare const MemoClean: MemoExoticComponent<() => ReactElement>;",
  "declare const Forwarded: ForwardRefExoticComponent<{}>;",
  "declare const RawRecord: { readonly [key: string]: string };",
  "declare const CleanRecord: { readonly [key: string]: ReactElement };",
].join("\n");

/** What a part is to the closed form: clean (it reads nothing that may be text and says what it returns), or not. */
type Part = "clean" | "bad";

/** A kind of target: its type, the extra member it declares (`x`, optional, so a value with none compiles), and the objects a part is merged in that give it one. */
export interface CrossTarget {
  readonly id: string;
  readonly type: string;
  /** The object a raw part is: a member `x` of the kind the target's member takes, whose value is text or returns it (an object of the index signature's kind where the target has one). */
  readonly holder: string;
  /** The same object, holding a clean value. */
  readonly clean: string;
}

export const CROSS_TARGETS: readonly CrossTarget[] = [
  { id: "no extra member", type: "ComponentType", holder: "{ x: raw }", clean: "{ x: <p>x</p> }" },
  { id: "a ReactNode member", type: "ComponentType & { readonly x?: ReactNode }", holder: "{ x: raw }", clean: "{ x: <p>x</p> }" },
  { id: "a component member", type: "ComponentType & { readonly x?: ComponentType }", holder: "{ x: RawFn }", clean: "{ x: CleanFn }" },
  { id: "a render function member", type: "ComponentType & { readonly x?: () => ReactNode }", holder: "{ x: () => raw }", clean: "{ x: () => <p>x</p> }" },
  // A tag (`<X />`, `X` the merged value): R90f's reading of a tag, which `tagReturns` is, shared. No member of it is related to the object a part holds (the target is a JSX element type).
  { id: "a tag", type: "", holder: "{ x: raw }", clean: "{ x: <p>x</p> }" },
  // A source is assignable to an index signature only if a part of it has one: the objects are records.
  { id: "an index signature", type: "ComponentType & { readonly [key: string]: ReactNode }", holder: "RawRecord", clean: "CleanRecord" },
];

/** A value that is a component: its code and whether it is clean. */
export interface Value {
  readonly id: string;
  readonly code: string;
  readonly part: Part;
}

/** The values the targets are given, each of a kind and, where the kind has a body, with each. A class and a `forwardRef` are never clean (read as unknown; the type says only `ReactNode`);
 * a package function is `Outlet` (clean: it returns an element or null) or `String` (text, and a class by its construct signature). */
export const CROSS_BASES: readonly Value[] = [
  { id: "a lazy, raw", code: "LazyRaw", part: "bad" },
  { id: "a lazy, clean", code: "LazyClean", part: "clean" },
  { id: "a memo, raw", code: "MemoRaw", part: "bad" },
  { id: "a memo, clean", code: "MemoClean", part: "clean" },
  { id: "a forwardRef", code: "Forwarded", part: "bad" },
  { id: "a package function, String", code: "String", part: "bad" },
  { id: "a package function, Outlet", code: "Outlet", part: "clean" },
  { id: "an app function, raw", code: "RawFn", part: "bad" },
  { id: "an app function, clean", code: "CleanFn", part: "clean" },
  { id: "a class", code: "RawClass", part: "bad" },
];

/** What is merged into a base by `Object.assign` (`undefined`: nothing). */
export const CROSS_PARTS: readonly (Value | undefined)[] = [
  undefined,
  { id: "an app function, raw", code: "RawFn", part: "bad" },
  { id: "an app function, clean", code: "CleanFn", part: "clean" },
  { id: "a raw class", code: "RawClass", part: "bad" },
  { id: "a lazy, raw", code: "LazyRaw", part: "bad" },
  { id: "a lazy, clean", code: "LazyClean", part: "clean" },
  { id: "a memo, raw", code: "MemoRaw", part: "bad" },
  { id: "a memo, clean", code: "MemoClean", part: "clean" },
  { id: "an object holding raw", code: "", part: "bad" },
  { id: "an object holding a clean value", code: "", part: "clean" },
];

/** The closed form: refused if any part is raw, a class or says only `ReactNode`; accepted only where every part is clean. */
export const crossClass = (base: Value, part: Value | undefined): "REFUSED" | "ACCEPTED" => (base.part === "clean" && (part === undefined || part.part === "clean") ? "ACCEPTED" : "REFUSED");

/** The probe of a target, a base and a part (`undefined`: nothing merged): the target is a parameter type, the value is handed to it. */
function probeOf(target: CrossTarget, base: Value, part: Value | undefined, n: number): Probe {
  const object = part?.id === "an object holding raw" ? target.holder : part?.id === "an object holding a clean value" ? target.clean : part?.code;
  const merged = part === undefined ? base.code : `Object.assign(${base.code}, ${object ?? ""})`;
  const expected = crossClass(base, part);
  // The raw holder is read only where the target has the member to relate it to: where it has none (`ComponentType` alone), the object is no part of what the target reads.
  const unread = part?.id === "an object holding raw" && (target.id === "no extra member" || target.id === "a tag");
  const verdict = unread ? crossClass(base, undefined) : expected;
  return {
    id: `${target.id} <- ${part === undefined ? base.id : `${base.id} + ${part.id}`}`,
    code: target.type === "" ? `const Tag${String(n)} = ${merged};\nexport const tag${String(n)} = <Tag${String(n)} />;` : `declare function mount${String(n)}(c: ${target.type}): void;\nmount${String(n)}(${merged});`,
    expected: verdict,
    why: `${base.id}${part === undefined ? "" : `, merged with ${part.id}`}, ${target.id === "a tag" ? "written as a tag" : `handed to ${target.id}`}: ${verdict} by the closed form (every part is read: refused if any is raw, a class or says only ReactNode)`,
  };
}

/** Every probe of the cross, by target: one group for each target (a group's probes share a file, so their names are numbered across it). */
export function crossGroups(): readonly Group[] {
  return CROSS_TARGETS.map((target) => {
    const probes: Probe[] = [];
    for (const base of CROSS_BASES) {
      for (const part of CROSS_PARTS) {
        probes.push(probeOf(target, base, part, probes.length));
      }
    }
    return { name: `r90g-cross:${target.id}`, file: SLOT_FILE, header: CROSS_HEADER, bare: false, probes };
  });
}
