/**
 * The shapes of the flow rule's corpora (`display-flow-corpora.ts`, R90f): a probe, a group of probes that share a header and a file,
 * and the rows of the hand-written data.
 */
import type { HEADERS } from "./display-flow-headers";

/** What a probe is held to: `REFUSED` (reported by `display/raw-flow`), `ONCE` (one report in all, by `raw-flow` and `raw-text`),
 * `ACCEPTED`, `DEFERRED` (a component slot, R90g's, 2b-1L3) and `RESIDUAL` (a stated gap, D419), none of which `raw-flow` reports, and
 * `REFUSED-BASE` (reported by R90's own rules, `raw-text` or `elements`, and not by `raw-flow`). */
export type Expected = "REFUSED" | "ONCE" | "ACCEPTED" | "DEFERRED" | "RESIDUAL" | "REFUSED-BASE";

/** What a probe's reports are held to besides its class: how many `raw-flow` reports and a pattern for their messages, the column of
 * the first, and, for `REFUSED-BASE`, which of R90's rules reports (`raw-text` unless `elements`). */
export interface Pins {
  readonly count?: number;
  readonly says?: string;
  readonly col?: number;
  readonly base?: "elements";
}

/** A probe: its code is one or more lines after its group's header. */
export interface Probe extends Pins {
  readonly id: string;
  readonly code: string;
  readonly expected: Expected;
  readonly why: string;
}

/** A group of probes linted as one file: `file` is the path it is linted at, `header` its declarations, `bare` that R90's own rules are
 * switched off for it (a probe on which `raw-text` itself overflows the stack). */
export interface Group {
  readonly name: string;
  readonly file: string;
  readonly header: string;
  readonly bare: boolean;
  readonly probes: readonly Probe[];
}

/** A row of the hand-written data: `[id, code, class, reason (the group's when left out), pins]`. */
export type HandRow = readonly [id: string, code: string, expected: Expected, why?: string, pins?: Pins];

/** A group of the hand-written data. */
export interface HandGroup {
  readonly name: string;
  readonly file: string;
  readonly header: keyof typeof HEADERS;
  readonly why: string;
  readonly probes: readonly HandRow[];
}
