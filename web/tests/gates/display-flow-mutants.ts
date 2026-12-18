/**
 * The harness of the flow rule's mutant gate (R90f; `display-flow-mutants-1.test.ts` to `-6.test.ts` run it, `display-flow-mutants-harness.test.ts`
 * holds the harness itself). A *mutant* is the rule run with one behaviour replaced (`display-flow-mutations.mjs`, named by the rule's `mutate`
 * option); it is *killed* when a probe of the corpora (`display-flow-corpora.ts`) comes to another verdict with it on than with the rule as it is.
 *
 * What a kill is, and is not:
 * - a probe comes to another VERDICT: `raw-flow` reports another number of times on it (a REFUSED probe keeps the number of reports the unmutated
 *   rule gives, an ONCE or an ACCEPTED one too: an extra report is a change as much as a missing one); or, the same number of times, a PIN of
 *   the probe fails (the column of the first report, or what the reports say): a *message-pin* kill, marked as such in `KILLS`;
 * - never a kill: an error thrown by the mutant or the harness (`ReferenceError` and `SyntaxError`: the *harness* class, a broken mutant text or
 *   harness; any other, `TypeError` or `RangeError`: the *crash* class), or a mutant that runs out of its budget (a vitest test's 120 s, `vitest.config.ts`:
 *   the test fails by its timeout, it does not count). A thrown error is its own outcome, and a test holds that it is no kill;
 * - never counted before the IDENTITY CHECK: the rule given the `mutate` option with a name that mutates nothing (the option's path, the
 *   `{ ...FN, ...MUTATIONS[name] }` of the rule) must give the reports of the plain rule on every probe of the corpora, and the plain rule must
 *   meet every probe's class; otherwise every judgement is `aborted`, so that a harness whose option path reads nothing counts no mutant killed.
 *
 * One ESLint run, one program: the rule is registered under one name for each mutant (`mut/<name>`, a plugin of the harness's own, the rule's
 * own object), and is active only where the harness says (`Rig.active`), so that a test lints with ONE mutant on, and a mutant costs the rule's
 * run over the groups its probes are in, not another program.
 */
import path from "node:path";

import type { Rule } from "eslint";

import { MUTATIONS, ROW_MUTATIONS } from "../../scripts/lint/display-flow-mutations.mjs";
import { RULES } from "../../scripts/lint/display-flow.mjs";
import { flowGroups, type Group, type Probe, ROW_PROBES, ROW_TS } from "./display-flow-corpora";
import { SURVIVORS } from "./display-flow-kills";
import { layout, type Outcome, offRules, PARSER, type Report, wrong } from "./display-flow-lint";
import { Linter } from "./linter";
import { WEB } from "./program";

/** The shards: the mutants are dealt to them by their place in the deal (`DEAL`) modulo this count, a rule that depends on no clock. */
export const SHARDS = 6;

/** The name that mutates nothing: the identity check's rule is given it (a name in neither table is no behaviour, so the rule runs as it is). */
export const IDENTITY = "identity";

/** The unmutated rule's own name in the rig. */
export const PLAIN = "plain";

/** The mutants of `FN` (83), each replacing one behaviour of the rule's table. */
export const FN_MUTANTS: readonly string[] = Object.keys(MUTATIONS);

/** The flips of `NODE_TABLE`'s expression rows that their own probe kills: the 27 rows with a probe in a `.tsx` group and `TSTypeAssertion`, whose
 * probe is in a `.ts` one (28). The seven expression rows with no probe (`ROW_REASONS`: `ChainExpression`, `ImportExpression`, `JSXElement`,
 * `JSXFragment`, `Literal`, `PrivateIdentifier`, `Super`) are stated with their reasons, not run. The 133 flips of a row that is NOT an expression
 * (to an expression) belong to the operator pass over the rule, a family of its own and not this gate's. */
export const ROW_MUTANTS: readonly string[] = [...Object.keys(ROW_PROBES), ROW_TS].map((row) => `row:${row}`);

/** Every mutant the gate runs, in the order the shards deal them. */
export const MUTANTS: readonly string[] = [...FN_MUTANTS, ...ROW_MUTANTS];

/** The order the shards deal them in: the survivors first, then the mutants that die. A survivor costs the rule's run over every probe (about
 * 20 s), a mutant that dies the groups of its probes (about 1 s), so dealing the survivors round-robin first leaves no shard more than two of them. */
const DEAL: readonly string[] = [...MUTANTS.filter((mutant) => mutant in SURVIVORS), ...MUTANTS.filter((mutant) => !(mutant in SURVIVORS))];

/** The shard a mutant is in: its place in the deal, modulo the shard count. */
export const shardOf = (mutant: string): number => DEAL.indexOf(mutant) % SHARDS;

/** The mutants of a shard, in the deal's order. */
export const mutantsOf = (shard: number): readonly string[] => DEAL.filter((_mutant, index) => index % SHARDS === shard);

/** Whether the rule's tables have the mutant (a name in neither is the identity). */
export const known = (mutant: string): boolean => mutant in MUTATIONS || mutant in ROW_MUTATIONS;

/** A probe by its place in the corpora: `<group>/<id>`. */
export const keyOf = (group: string, probe: Probe): string => `${group}/${probe.id}`;

// ---- the rig: one program, the rule once for each mutant

/** The rule `base` as a mutant `id` of the rig: its own object where the rig has it on, nothing where it is off. */
const rigged = (base: Rule.RuleModule, id: string, active: ReadonlySet<string>): Rule.RuleModule => ({ ...base, create: (context) => (active.has(id) ? base.create(context) : {}) });

/** The linters of one rig: the display rules but `raw-flow`, and the rule registered once for each name; `bare` for the groups where R90's
 * `raw-text` is off too. `active` is the names the rule is on for, now. */
export interface Rig {
  readonly linter: Linter;
  readonly bare: Linter;
  readonly active: Set<string>;
}

/** What the harness's rule is a copy of: the rule as it is, or (the harness's own tests) a rule made to fail in a way a gate must notice. */
export type Base = Rule.RuleModule;

const PLAIN_RULE: Base = RULES["raw-flow"];

/** A rig for the given names: `plain` is the rule given no option, every other name the rule given `{ mutate: name }`. */
export async function rigOf(names: readonly string[], base: Base = PLAIN_RULE): Promise<Rig> {
  const active = new Set<string>();
  const rules: Record<string, Rule.RuleModule> = {};
  const configured: Record<string, unknown> = { "display/raw-flow": "off" };
  for (const name of names) {
    rules[name] = rigged(base, name, active);
    configured[`mut/${name}`] = name === PLAIN ? "error" : ["error", { mutate: name }];
  }
  const linterOf = async (bare: boolean): Promise<Linter> => {
    const off = await offRules(bare);
    return new Linter({ cwd: WEB, overrideConfig: [PARSER, { plugins: { mut: { rules } }, rules: { ...off, ...configured } as Record<string, "off"> }] });
  };
  return { linter: await linterOf(false), bare: await linterOf(true), active };
}

// ---- running

/** An error the rule or the harness threw. `harness`: `ReferenceError` or `SyntaxError` (a broken text, a name the harness lacks), `crash`: any other. */
export interface Failure {
  readonly kind: "harness" | "crash";
  readonly name: string;
  readonly message: string;
}

/** Which class an error is in. */
export function failureOf(error: unknown): Failure {
  const name = error instanceof Error ? error.name : typeof error;
  const message = error instanceof Error ? error.message.split("\n")[0] ?? "" : String(error);
  return { kind: name === "ReferenceError" || name === "SyntaxError" ? "harness" : "crash", name, message: message.slice(0, 200) };
}

/** The outcomes of a run, for each name the rig had on: every probe of the groups, with the `display/*` reports (the base rules', and the name's
 * as `raw-flow`) on its lines. */
export type Ran =
  | { readonly kind: "ran"; readonly outcomes: ReadonlyMap<string, readonly Outcome[]>; readonly fatal: readonly string[] }
  | { readonly kind: "failed"; readonly failure: Failure };

/** Lint the groups with the given names on (and no other). An error the rule or the harness throws is `failed`, with its class. */
export async function lintRig(rig: Rig, names: readonly string[], groups: readonly Group[]): Promise<Ran> {
  const outcomes = new Map<string, Outcome[]>(names.map((name) => [name, []]));
  const fatal: string[] = [];
  rig.active.clear();
  for (const name of names) {
    rig.active.add(name);
  }
  try {
    for (const group of groups) {
      const { text, ranges } = layout(group);
      const [result] = await (group.bare ? rig.bare : rig.linter).lintText(text, { filePath: path.join(WEB, group.file) });
      const messages = result?.messages ?? [];
      fatal.push(...messages.filter((message) => message.fatal === true).map((message) => `${group.name}: ${message.message}`));
      const reports = (name: string): Report[] =>
        messages.flatMap((message) => {
          const id = message.ruleId ?? "";
          const rule = id === `mut/${name}` ? "raw-flow" : id.startsWith("display/") ? id.slice("display/".length) : undefined;
          return rule === undefined ? [] : [{ rule, text: message.message, line: message.line, column: message.column }];
        });
      for (const name of names) {
        const mine = reports(name);
        for (const [probe, start, end] of ranges) {
          outcomes.get(name)?.push({ group: group.name, probe, reports: mine.filter(({ line }) => line >= start && line <= end) });
        }
      }
    }
  } catch (error) {
    return { kind: "failed", failure: failureOf(error) };
  } finally {
    rig.active.clear();
  }
  return { kind: "ran", outcomes, fatal };
}

// ---- the identity check

/** What the identity check found: the probes it compared, those on which the option path's rule differs from the plain rule, those the plain
 * rule does not meet (its class, pins included), and what failed to run. All three lists are empty when it holds. */
export interface Identity {
  readonly compared: number;
  readonly differences: readonly string[];
  readonly unmet: readonly string[];
  readonly failed: readonly string[];
  /** The plain rule's outcome of each probe (by `keyOf`), what a mutant is compared with. */
  readonly plain: ReadonlyMap<string, Outcome>;
}

/** A report as the comparison reads it: its rule, its place and its words. */
const said = (reports: readonly Report[]): string => JSON.stringify(reports.filter(({ rule }) => rule === "raw-flow").map(({ line, column, text }) => [line, column, text]));

/** Run the plain rule and the rule given the identity name over `groups`, and compare them probe by probe; the rig must have both on. */
export async function identityOf(rig: Rig, groups: readonly Group[] = flowGroups()): Promise<Identity> {
  const ran = await lintRig(rig, [PLAIN, IDENTITY], groups);
  if (ran.kind === "failed") {
    return { compared: 0, differences: [], unmet: [], failed: [`${ran.failure.kind}: ${ran.failure.name}: ${ran.failure.message}`], plain: new Map() };
  }
  const plain = ran.outcomes.get(PLAIN) ?? [];
  const identity = ran.outcomes.get(IDENTITY) ?? [];
  const differences: string[] = [];
  plain.forEach((outcome, index) => {
    const other = identity[index];
    if (other === undefined || said(outcome.reports) !== said(other.reports)) {
      differences.push(`${keyOf(outcome.group, outcome.probe)}: ${said(outcome.reports)} is not ${other === undefined ? "missing" : said(other.reports)}`);
    }
  });
  return {
    compared: plain.length,
    differences,
    unmet: plain.flatMap((outcome) => wrong(outcome) ?? []),
    failed: ran.fatal,
    plain: new Map(plain.map((outcome) => [keyOf(outcome.group, outcome.probe), outcome])),
  };
}

/** Whether the identity check holds: nothing differs, nothing is unmet, nothing failed, and something was compared. */
export const holds = (identity: Identity): boolean => identity.compared > 0 && identity.differences.length === 0 && identity.unmet.length === 0 && identity.failed.length === 0;

// ---- the judgement

/** How a probe's outcome with a mutant on differs from the plain rule's: `verdict` (another number of `raw-flow` reports), `pin` (the same number,
 * a pin of the probe fails: its column, or what the reports say), or not at all. */
export function differs(plain: Outcome, mutant: Outcome): "verdict" | "pin" | undefined {
  const count = (outcome: Outcome): number => outcome.reports.filter(({ rule }) => rule === "raw-flow").length;
  if (count(plain) !== count(mutant)) {
    return "verdict";
  }
  return wrong(mutant) === undefined ? undefined : "pin";
}

/** What a mutant came to:
 * - `aborted`: the identity check does not hold, so nothing counts;
 * - `harness` / `crash`: the rule or the harness threw (never a kill);
 * - `killed`: some probe differs by verdict (or by a named pin), `by` lists them (by `keyOf`) with how;
 * - `survived`: none does. */
export type Judgement =
  | { readonly kind: "aborted"; readonly why: string }
  | { readonly kind: "harness" | "crash"; readonly failure: Failure }
  | { readonly kind: "killed"; readonly by: ReadonlyMap<string, "verdict" | "pin"> }
  | { readonly kind: "survived" };

/** Judge a run of one mutant against the plain rule's outcomes. A probe differs by `verdict` anywhere in the run: a kill. A probe differs by `pin` only
 * where the caller names it in `pins` (a `KILLS` entry marked as a message-pin kill): a message can differ by the order the checker made its types
 * (measured: a union's members in `k04`'s report, with a hundred rules on), not by what the mutant changed, so an unnamed pin is no kill. */
export function judge(identity: Identity, mutant: string, ran: Ran, pins: ReadonlySet<string> = new Set()): Judgement {
  if (!holds(identity)) {
    return { kind: "aborted", why: identity.compared === 0 ? "nothing was compared" : [...identity.failed, ...identity.differences, ...identity.unmet].slice(0, 3).join(" | ") };
  }
  if (ran.kind === "failed") {
    return { kind: ran.failure.kind, failure: ran.failure };
  }
  if (ran.fatal.length > 0) {
    return { kind: "harness", failure: { kind: "harness", name: "fatal", message: (ran.fatal[0] ?? "").slice(0, 200) } };
  }
  const by = new Map<string, "verdict" | "pin">();
  for (const outcome of ran.outcomes.get(mutant) ?? []) {
    const key = keyOf(outcome.group, outcome.probe);
    const plain = identity.plain.get(key);
    const found = plain === undefined ? undefined : differs(plain, outcome);
    if (found === "verdict" || (found === "pin" && pins.has(key))) {
      by.set(key, found);
    }
  }
  return by.size > 0 ? { kind: "killed", by } : { kind: "survived" };
}

// ---- the shard's load, and the one test of a mutant

/** A shard once loaded: the rig, the groups, and the identity check's result over every probe. */
export interface Shard {
  readonly rig: Rig;
  readonly identity: Identity;
}

/** Load a shard: the rig for its mutants, the plain rule and the identity name, and the identity check over EVERY probe of the corpora. */
export async function loadShard(shard: number): Promise<Shard> {
  const rig = await rigOf([PLAIN, IDENTITY, ...mutantsOf(shard)]);
  return { rig, identity: await identityOf(rig) };
}

/** The groups of the corpora a set of probes (by `keyOf`) are in. */
export function groupsOf(keys: Iterable<string>): readonly Group[] {
  const wanted = new Set(keys);
  return flowGroups().filter((group) => group.probes.some((probe) => wanted.has(keyOf(group.name, probe))));
}

/** Run one mutant over the groups and judge it. */
export async function runMutant(shard: Shard, mutant: string, groups: readonly Group[], pins: ReadonlySet<string> = new Set()): Promise<Judgement> {
  return judge(shard.identity, mutant, await lintRig(shard.rig, [mutant], groups), pins);
}
