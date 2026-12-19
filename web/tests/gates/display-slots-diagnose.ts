/**
 * What `tsc` says of the placements of a slot corpus (R90g; round 1 of PR 217's review, M1): the codes of each probe of each group, but an unused declaration. A probe of the rule is a program
 * that compiles, so a placement with a code is no probe. Apart from `display-slots-run.ts`, which lints the slot corpus at load, so that the cross (`display-slots-cross.test.ts`) reads it without that work.
 */
import type { Group } from "./display-flow-types";
import { layout } from "./display-flow-lint";
import { check } from "./program";

/** "Declared and never read": a probe's declarations need not all be used (`program.ts`'s own list). */
const UNUSED = new Set([6133, 6192, 6196, 6198, 6199, 6205]);

/** The codes `tsc` gives each probe of each group (but an unused declaration), by `group/probe id`: the groups are one program, each its own file (a probe file's names are its own). */
export function diagnose(groups: readonly Group[]): ReadonlyMap<string, readonly number[]> {
  const files = groups.map((group, index) => ({ group, file: `src/catalogue/probe-diag-${String(index)}.tsx`, laid: layout(group) }));
  const checked = check(Object.fromEntries(files.map(({ file, laid }) => [file, laid.text])));
  const found = new Map<string, readonly number[]>();
  for (const { group, file, laid } of files) {
    const source = checked.source(file);
    const byLine = new Map<number, number[]>();
    for (const diagnostic of checked.diagnostics(file)) {
      if (!UNUSED.has(diagnostic.code)) {
        const line = source.getLineAndCharacterOfPosition(diagnostic.start ?? 0).line + 1;
        byLine.set(line, [...(byLine.get(line) ?? []), diagnostic.code]);
      }
    }
    for (const [probe, start, end] of laid.ranges) {
      found.set(`${group.name}/${probe.id}`, Array.from({ length: end - start + 1 }, (_, offset) => byLine.get(start + offset) ?? []).flat());
    }
  }
  return found;
}

