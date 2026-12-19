/**
 * Lints the corpora of `display/raw-flow` (R90f, `display-flow-corpora.ts`) through `eslint.config.mjs`, as `display-lint.ts` does the
 * other rows' (the canary that the rule is wired), and judges each probe by its class. A group is one probe file: its header and its
 * probes' lines, one `lintText`; each probe's reports are those on its own lines. `tests/unit/lint-display-flow.test.ts` reads the
 * outcomes (`display-flow-run.ts` runs them at load), `display-coverage.test.ts` runs them under coverage.
 */
import path from "node:path";

import { flowGroups, type Group, type Probe } from "./display-flow-corpora";
import { PROBES } from "./display-lint";
import { Linter } from "./linter";
import { WEB } from "./program";

/** A report of a `display/*` rule: the rule by its short name, its message and its position. */
export interface Report {
  readonly rule: string;
  readonly text: string;
  readonly line: number;
  readonly column: number;
}

/** A probe and the reports on its lines. */
export interface Outcome {
  readonly group: string;
  readonly probe: Probe;
  readonly reports: readonly Report[];
}

/** What a run of the corpora came to: each probe's outcome, and any parse failure (a group that does not parse tests nothing). */
export interface FlowRun {
  readonly outcomes: readonly Outcome[];
  readonly fatal: readonly string[];
}

/** The parser's options for a probe file: the project service told of the probe paths, as `displayLinter` does. */
export const PARSER = { languageOptions: { parserOptions: { projectService: { allowDefaultProject: PROBES, defaultProject: "tsconfig.app.json", maximumDefaultProjectFileMatchCount_THIS_WILL_SLOW_DOWN_LINTING: 16 } } } };

/** What a linter of the corpora is told: `bare` switches R90's `raw-text` off too (a probe on which that rule itself overflows the stack,
 * `Loop`'s recursion, whose tag `raw-flow`'s `seen` set reads), `mutate` runs `raw-flow` as one of its mutants (the rule's `mutate` option). */
export interface FlowOptions {
  readonly bare?: boolean;
  readonly mutate?: string;
}

/** The rules a linter of the corpora switches off: every rule `eslint.config.mjs` gives a probe file but the `display/*` rules (and
 * `display/raw-text` too for `bare`). The corpora's verdicts are the `display/*` rules', and the type-aware rules of the rest cost about
 * as much again on 120 probe files as the rule does. */
export async function offRules(bare: boolean): Promise<Record<string, "off">> {
  const probe = new Linter({ cwd: WEB, overrideConfig: PARSER });
  const config = (await probe.calculateConfigForFile(path.join(WEB, "src/catalogue/probe-display.tsx"))) as { readonly rules?: Readonly<Record<string, unknown>> } | undefined;
  const rules: Record<string, "off"> = {};
  for (const rule of Object.keys(config?.rules ?? {})) {
    if (!rule.startsWith("display/") || (bare && rule === "display/raw-text")) {
      rules[rule] = "off";
    }
  }
  return rules;
}

/** A linter through `eslint.config.mjs` that runs the `display/*` rules alone. */
export async function flowLinter({ bare = false, mutate }: FlowOptions = {}): Promise<Linter> {
  const rules: Record<string, unknown> = await offRules(bare);
  if (mutate !== undefined) {
    rules["display/raw-flow"] = ["error", { mutate }];
  }
  return new Linter({ cwd: WEB, overrideConfig: [PARSER, { rules: rules as Record<string, "off"> }] });
}

/** A group as the one file it is linted as: its text, and the lines (from, to) of each probe. */
export function layout(group: Group): { readonly text: string; readonly ranges: readonly (readonly [Probe, number, number])[] } {
  const lines = group.header.split("\n");
  const ranges: (readonly [Probe, number, number])[] = [];
  for (const probe of group.probes) {
    const start = lines.length + 1;
    lines.push(...probe.code.split("\n"));
    ranges.push([probe, start, lines.length]);
  }
  return { text: `${lines.join("\n")}\n`, ranges };
}

/** Lint every group: with `linter` (by default the display rules alone, or the mutant's) for the groups that read R90's rules, with a
 * `bare` one for the others; the reports of a probe are those on its lines. */
export async function lintFlow(options: FlowOptions = {}, groups: readonly Group[] = flowGroups()): Promise<FlowRun> {
  const outcomes: Outcome[] = [];
  const fatal: string[] = [];
  const linter = await flowLinter(options);
  const bare = groups.some((group) => group.bare) ? await flowLinter({ ...options, bare: true }) : linter;
  for (const group of groups) {
    const { text, ranges } = layout(group);
    const [result] = await (group.bare ? bare : linter).lintText(text, { filePath: path.join(WEB, group.file) });
    const messages = result?.messages ?? [];
    fatal.push(...messages.filter((message) => message.fatal === true).map((message) => `${group.name}: ${message.message}`));
    const display = messages.flatMap((message) => (message.ruleId?.startsWith("display/") === true ? [{ rule: message.ruleId.slice("display/".length), text: message.message, line: message.line, column: message.column }] : []));
    for (const [probe, start, end] of ranges) {
      outcomes.push({ group: group.name, probe, reports: display.filter(({ line }) => line >= start && line <= end) });
    }
  }
  return { outcomes, fatal };
}

/** The reports of one rule. */
const byRule = (reports: readonly Report[], rule: string): Report[] => reports.filter((report) => report.rule === rule);

/** What an outcome differs in from its probe's class, or `undefined` when it holds:
 * - `REFUSED`: `raw-flow` reports (as many as the probe pins, each message matching its pattern, the first at its column; a pattern without a
 *   count: at least one report matches);
 * - `ONCE`: one report in all, by `raw-flow` and `raw-text` together;
 * - `REFUSED-BASE`: no `raw-flow` report, and R90's own rule (`raw-text`, or `elements` where the probe says) reports;
 * - the rest (`ACCEPTED`, `DEFERRED`, `RESIDUAL`): no `raw-flow` report. */
export function wrong({ group, probe, reports }: Outcome): string | undefined {
  const flow = byRule(reports, "raw-flow");
  const said = `${group}/${probe.id}`;
  const got = reports.length === 0 ? "nothing" : reports.map(({ rule, line, column, text }) => `${rule}@${String(line)}:${String(column)} ${text.slice(0, 60)}`).join(" | ");
  const fail = (what: string): string => `${said}: ${probe.expected} but ${what} (got ${got})`;
  if (probe.expected === "ONCE") {
    return flow.length + byRule(reports, "raw-text").length === 1 ? undefined : fail("not one report in all");
  }
  if (probe.col !== undefined && flow[0]?.column !== probe.col) {
    return fail(`the first raw-flow report is not at column ${String(probe.col)}`);
  }
  if (probe.count !== undefined) {
    const pattern = new RegExp(probe.says ?? "");
    if (flow.length !== probe.count || !flow.every(({ text }) => pattern.test(text))) {
      return fail(`raw-flow does not report ${String(probe.count)} time(s) saying ${probe.says ?? ""}`);
    }
  }
  if (probe.expected === "REFUSED" && probe.says !== undefined && probe.count === undefined && !flow.some(({ text }) => new RegExp(probe.says ?? "").test(text))) {
    // A pin of the words without a count: one of the reports says it (round 1 of #216: `says` was read only beside a `count`, so these pins held nothing).
    return fail(`no raw-flow report says ${probe.says}`);
  }
  switch (probe.expected) {
    case "REFUSED":
      return flow.length > 0 ? undefined : fail("raw-flow is silent");
    case "REFUSED-BASE":
      return flow.length === 0 && byRule(reports, probe.base ?? "raw-text").length > 0 ? undefined : fail(`not ${probe.base ?? "raw-text"} alone`);
    default:
      return flow.length === 0 ? undefined : fail("raw-flow reports");
  }
}
