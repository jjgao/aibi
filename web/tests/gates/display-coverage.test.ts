/**
 * The display lint's blocks against its corpora (D429; MA-3 of round 1 of #119, MA-2 of round 2):
 * every block of `scripts/lint/display.mjs`, `display-shared.mjs` (the helpers it imports and
 * re-exports), `display-flow.mjs` and `display-visit.mjs` (R90f's rule and its visit table) that V8's
 * precise coverage sees is EXECUTED by the rows' corpora (R90f's 3,371 probes among them, and the
 * scenarios below: the real app, the entries, the router module, the harness, the seam, a stale site,
 * the rule's mutants' alternatives, a few probes the corpora have none like), or it is in `UNREACHED`,
 * each with the reason no corpus can reach it. This gate
 * counts execution, not assertion: a block a corpus runs passes here whatever that corpus asserts (the
 * rows' tests assert, and the mutation pass measures them: its survivors are seven equivalent and one stricter
 * than the rule, each with its reason in D429). So a block added to the rule that no
 * corpus executes fails here, and so does a corpus that no longer executes its block. The coverage is
 * read from the module ESLint itself loads (`eslint.config.mjs`'s import), started before it loads.
 */
import { readFileSync } from "node:fs";
import { Session } from "node:inspector/promises";
import path from "node:path";

import { createRequire } from "node:module";

import { expect, it } from "vitest";

import { ADDRESS, ATTRIBUTES, CALLS, ELEMENTS, ENTRY_SPECIFIERS, LITERAL_ATTRIBUTES, ROUTER_SPECIFIERS } from "../../scripts/lint/display.mjs";
import { flowGroups } from "./display-flow-corpora";
import { lintFlow } from "./display-flow-lint";
import { ANSWERS_CASES, ANSWERS_HEADER, type Case, corpora, displayLinter, lintCases, RAW_HEADER } from "./display-lint";
import { WEB } from "./program";
import { MODULE } from "./router-scan";

/** The blocks no corpus reaches, by their first line, each with its reason. */
const UNREACHED: Readonly<Record<string, string>> = {
  "return Array.isArray(value) ? value : NONE; ⟶ : NONE": "A list field of an ESTree node (arguments, properties, elements, params, ...) is an array in every tree the parser makes.",
  "return constraint === type ? undefined : constraint; ⟶ ? undefined": "The checker gives no deferred type itself as its base constraint; the guard keeps the walk from reading a type as its own constraint if a release did.",
  " ⟶ return undefined;": "A node is one of its parent's fields, so the loop of `slotOf` (`display-visit.mjs`) finds it.",
  "if (!isRecord(parent)) { ⟶ {": "`slotOf` is asked of a node in an expression position, which has a parent (`Program` alone has none).",
  "label: (_node, parent, slot) => [\"LabeledStatement\", \"BreakStatement\", \"ContinueStatement\"].includes(kindOf(parent)) &&  ⟶ && slot === \"label\"": "The one expression-kind child of a labelled, `break` or `continue` statement is its label (a labelled statement's body is a statement), so the slot test never differs from the kind test; it names the position.",
  "at = /** @type {readonly ts.Node[]} */ (parent.arguments ?? []).indexOf(top); ⟶ ?? []": "`arguments` is typed optional (`new X` has none); the node is one of the call's arguments, so it is present.",
  "const at = /** @type {readonly ts.Node[]} */ (call.arguments ?? []).indexOf(spread); ⟶ ?? []": "As above: the spread is one of the call's arguments.",
  "const declared = resolved === undefined ? undefined : k.paramAt(resolved, at, call); ⟶ ? undefined": "The checker gives a signature for every call, `new` and tagged template the rule reads (the unknown signature where it cannot resolve one); the guard is for the API's `| undefined`.",
  "if (signature === undefined) { ⟶ {": "As above, for a spread argument's call.",
  "if (k.slot(to)) { ⟶ {": "A union that holds a slot member is itself a slot (assignability is monotone under union), so `flow` returned at `k.slot(target)` before it reached the member.",
  "return declaration !== undefined && (ts.isParameter(declaration) || ts.isBindingElement(declaration)) && declaration.dot ⟶ || ts.isBindingElement(declaration)": "The parameter symbols of a signature are declared by `Parameter` nodes (a destructured rest, `...[a, b]: [number, string]`, is one `__0`; measured on TypeScript 5.9.3); the clause is kept for a release that lists the elements.",
  "type = checker.getBaseConstraintOfType(type) ?? type; ⟶ ?? type": "A rest parameter's type parameter extends an array type (TS2370), so it has a constraint.",
};

const RULE_FILE = path.join(WEB, "scripts/lint/display.mjs");
/** The modules whose blocks are held: the rule's, the helpers it shares, and `display/raw-flow`'s (R90f) with its visit table. Not held:
 * `display-flow-mutations.mjs`, a table of the mutants' replacement behaviours (its functions run only under a mutant, which
 * `display-flow-mutants-1.test.ts` to `-6.test.ts`, R90f's mutant gate, run against the corpora and hold with their own identity check). */
const HELD_FILES = ["display.mjs", "display-shared.mjs", "display-flow.mjs", "display-visit.mjs"].map((file) => path.join(WEB, "scripts/lint", file));

interface Range {
  readonly startOffset: number;
  readonly endOffset: number;
  readonly count: number;
}

interface ScriptCoverage {
  readonly url: string;
  readonly functions: readonly { readonly functionName: string; readonly ranges: readonly Range[] }[];
}

/** Probes written for the blocks no corpus probe reaches (executed, not asserted: the rows' tests assert). */
const SCENARIOS: readonly Case[] = [
  { id: "a new with no arguments", code: "export const noArguments = new Date;", refused: [] },
  { id: "an anonymous component reads its own children into a slot", code: "export default function ({ children }: { readonly children: ReactNode }) { show(children); return null; }", refused: [] },
  { id: "a component bound to a pattern reads its own children into a slot", code: "export const { length } = ({ children }: { readonly children: ReactNode }) => { show(children); return null; };", refused: [] },
];

const session = new Session();
session.connect();
await session.post("Profiler.enable");
await session.post("Profiler.startPreciseCoverage", { callCount: true, detailed: true });

const linter = displayLinter();
for (const corpus of corpora({ elements: ELEMENTS, attributes: ATTRIBUTES, literal: LITERAL_ATTRIBUTES, calls: [...CALLS.keys()], address: ADDRESS })) {
  await lintCases(linter, corpus.file, corpus.header, corpus.cases);
}
await lintCases(linter, "src/api/probe-display.ts", ANSWERS_HEADER, ANSWERS_CASES);
// `display/raw-flow`'s corpora (R90f: 3,371 probes, `display-flow-corpora.ts`) as the row's test lints them.
await lintFlow();
// The alternatives of its table of behaviours (`FN`) and of its rows (`NODE_TABLE`'s flips), which the mutants' `mutate` option swaps in, each over
// the groups of probes that reach it.
const MUTANTS: readonly (readonly [string, readonly string[]])[] = [
  ["declared-constraint-off", ["twins", "r3-pins"]],
  ["param-skip-pkg", ["twins", "r3-pins"]],
  ["binder-skip-pkg", ["twins", "r3-pins"]],
  ["assign-spread-off", ["twins", "r3-pins"]],
  ["cannot-off", ["failclosed"]],
  ["row:Identifier", ["r3-rows"]],
];
for (const [mutate, names] of MUTANTS) {
  await lintFlow({ mutate }, flowGroups().filter(({ name }) => names.includes(name)));
}
// Code the corpora have no probe for: a `new` with no arguments, an anonymous component and a component bound to a pattern that read their own `children`.
await lintCases(linter, "src/catalogue/probe-display.tsx", RAW_HEADER, SCENARIOS);
/** Each allowed name of a table, imported in a file that has the table. */
const allowed = (table: Readonly<Record<string, { readonly values: readonly string[] }>>): Case[] =>
  Object.entries(table).flatMap(([specifier, { values }]) => values.map((name, index) => ({ id: `${specifier}: ${name}`, code: `import { ${name} as a${String(index)}${specifier.replace(/\W/gu, "_")} } from "${specifier}";`, refused: [] })));
await lintCases(linter, "src/catalogue/main.tsx", "", allowed(ENTRY_SPECIFIERS));
await lintCases(linter, MODULE, "", allowed(ROUTER_SPECIFIERS));
await lintCases(linter, "src/harness/probe-display.tsx", "declare const raw: string;", [{ id: "a data attribute", code: "export const d = <output data-codes={raw} />;", refused: [] }]);
await linter.lintFiles(["src"]);
const shell = readFileSync(path.join(WEB, "src/operator/Shell.tsx"), "utf8");
await linter.lintText(shell.replace('field.value = "";', ""), { filePath: path.join(WEB, "src/operator/Shell.tsx") });
await linter.lintText(shell, { filePath: path.join(WEB, "src/operator/Shell.tsx") });

// The rule's module as ESLint loaded it (Node's own instance, `require` of an ES module), for the
// branch no lint reaches: a lint with no type information.
const native = createRequire(import.meta.url)(RULE_FILE) as typeof import("../../scripts/lint/display.mjs");
const nativeFlow = createRequire(import.meta.url)(path.join(WEB, "scripts/lint/display-flow.mjs")) as typeof import("../../scripts/lint/display-flow.mjs");
const nativeVisit = createRequire(import.meta.url)(path.join(WEB, "scripts/lint/display-visit.mjs")) as typeof import("../../scripts/lint/display-visit.mjs");
const bare = { sourceCode: { parserServices: {} }, cwd: WEB, filename: path.join(WEB, "src/probe.ts"), options: [] };
const unservedRules = [...Object.entries(native.RULES), ...Object.entries(nativeFlow.RULES)].filter(([, rule]) => {
  try {
    rule.create(bare as unknown as Parameters<typeof rule.create>[0]);
    return true;
  } catch {
    return false;
  }
});

// A program with no `@types/react`, which `raw-flow` refuses to read types without; and the node table's totality, through the module ESLint loaded.
const noReact = { ...bare, sourceCode: { parserServices: { program: { getTypeChecker: () => ({}), getSourceFiles: () => [] }, esTreeNodeToTSNodeMap: new WeakMap() } } };
const noReactSaid = ((): string => {
  try {
    nativeFlow.RULES["raw-flow"].create(noReact as unknown as Parameters<typeof nativeFlow.RULES["raw-flow"]["create"]>[0]);
    return "";
  } catch (error) {
    return error instanceof Error ? error.message : "";
  }
})();
const nodeTable = nativeVisit.TABLE_TOTAL();

const taken = await session.post("Profiler.takePreciseCoverage");
await session.post("Profiler.stopPreciseCoverage");
session.disconnect();

/** The blocks of a held module that ran no time, by their first line (trimmed). */
function unreachedIn(file: string): string[] {
  const scripts: readonly ScriptCoverage[] = taken.result;
  const source = readFileSync(file, "utf8");
  // The module as Node loads it (vitest's own transform of it, for the tests' imports, is another
  // script of the same name, whose text is not the file's): the one whose ranges end at the file's end.
  const suffix = `/scripts/lint/${path.basename(file)}`;
  const candidates = scripts.filter(({ url }) => url.endsWith(suffix));
  const script = candidates.find(({ functions }) => functions.some(({ ranges }) => ranges.some(({ endOffset }) => endOffset === source.length)));
  if (script === undefined) {
    throw new Error(`the rule's module ${path.basename(file)} was not loaded under coverage (${String(candidates.length)} scripts of its name)`);
  }
  const found = new Set<string>();
  for (const { ranges } of script.functions) {
    for (const range of ranges) {
      if (range.count === 0) {
        const block = (source.slice(range.startOffset, range.endOffset).trim().split("\n")[0] ?? "").trim().slice(0, 60);
        const start = source.lastIndexOf("\n", range.startOffset) + 1;
        const end = source.indexOf("\n", range.startOffset);
        found.add(`${source.slice(start, end === -1 ? source.length : end).trim().slice(0, 120)} ⟶ ${block}`);
      }
    }
  }
  return [...found];
}

/** The blocks of the held modules that ran no time, by their first line (trimmed). */
const unreached = (): string[] => HELD_FILES.flatMap(unreachedIn).sort();

it("runs the branch no lint reaches through the module itself: each rule that reads types refuses a lint with no types", () => {
  expect(unservedRules.map(([name]) => name)).toEqual(["answers"]);
  expect(noReactSaid).toMatch(/needs @types\/react/u);
  expect(nodeTable).toEqual({ missing: [], extra: [] });
});

it("executes every block of the display lint's rules under the corpora, but the listed with their reasons (execution, not assertion)", () => {
  expect(unreached()).toEqual(Object.keys(UNREACHED).sort());
  expect(Object.values(UNREACHED).every((reason) => reason.length > 10)).toBe(true);
}, 600_000);
