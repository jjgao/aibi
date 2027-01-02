/**
 * Refusals (D430; D427's R42a, R70, R72a and R73; A3, §8.6). `Refusals` shows a refused outcome
 * (D426: a well-formed `{refusals}` body at any status of 400 or more) as refusals, every one, in the
 * server's order, with its `Retry-After` where the server gave one (`RetryAfter`); `Refusal` shows
 * one: its code, its `path` as data (or the document's top level for a `null` path), its message
 * from its segments, its alternatives **listed, never applied** (text, never a control that would
 * act on one), the limit it hit (its name, and its maximum through `Num`) and, for a refusal that
 * carries cohort counts, the counts, each shown as cohort counts are (D427's R71, D433: `Counted`,
 * with its `Population`). `WITHHELD_UNDER_K`
 * (§8.4, D353) is led by fixed words: the output is withheld under the disclosure setting its
 * message names, no value is shown, and its alternatives (`count_cohort` and the disclosed
 * analyses) are offered instead, never run. A code, a path, a message, an alternative or a limit's
 * name that holds a line feed stands in a block of its own (`Block.tsx`, D462), on the public screens too,
 * which share this module; one that holds none stands in its line.
 */
import { Fragment, type ReactElement } from "react";

import { type BoxedRefusals, kindOf, Num, type Refused, RetryAfter } from "../api";
import { Lined, Message } from "./Block";
import { keyOf } from "./key";
import { Counted } from "./Population";

/** A refusal, as the typed answers give it. */
export type BoxedRefusal = BoxedRefusals[number];

/** The words over a refused outcome: fixed. */
export const REFUSED = "The request was refused.";

/** The words of a `null` path: fixed. */
export const DOCUMENT_LEVEL = "the document as a whole";

/** The words that lead a refusal withheld under the disclosure setting: fixed. */
export const WITHHELD = "Withheld under the disclosure setting (§8.4): no value is shown. The message names the setting that binds; the alternatives below are offered instead, and none is run.";

/** The words before a refusal's cohort counts: fixed (R71 shows them, with `Population`). */
export const CARRIES_COUNTS = "This refusal carries cohort counts:";

/** One refusal: its code, where, its message, its alternatives, its limit. */
export function Refusal({ value }: { readonly value: BoxedRefusal }): ReactElement {
  const withheld = kindOf(value.code, "RefusalCode") === "WITHHELD_UNDER_K";
  const alternatives = value.alternatives ?? [];
  const counts = value.counts ?? [];
  return (
    <div role="listitem" className={withheld ? "refusal withheld" : "refusal"}>
      {withheld ? <p className="withheld">{WITHHELD}</p> : null}
      <p>
        <Lined value={value.code} whole /> at {value.path === null ? DOCUMENT_LEVEL : <Lined value={value.path} whole />}: <Message value={value.message} lined />
      </p>
      {alternatives.length === 0 ? null : (
        <div className="alternatives">
          {withheld ? "Offered instead (not run): " : "Available (not applied): "}
          <span role="list">
            {alternatives.map((alternative, index) => (
              <Fragment key={keyOf(index)}>
                {index === 0 ? null : ", "}
                <span role="listitem">
                  <Message value={[alternative]} lined />
                </span>
              </Fragment>
            ))}
          </span>
        </div>
      )}
      {value.limit === undefined ? null : (
        <p className="limit">
          Limit: <Lined value={value.limit.name} whole />, at most <Num value={value.limit.max} />.
        </p>
      )}
      {counts.length === 0 ? null : (
        <div className="counts">
          <p>{CARRIES_COUNTS}</p>
          <div role="list">
            {counts.map((count, index) => (
              <div role="listitem" key={keyOf(index)}>
                <Counted value={count} />
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/** The words over the refusals of an answer that does not settle a write (D473): fixed. */
export const UNSETTLED = "The server answered, and its answer does not say what became of the request:";

/** Every refusal of a list, in the server's order. */
const listed = (refusals: BoxedRefusals): ReactElement => (
  <div role="list">
    {refusals.map((refusal, index) => (
      <Refusal key={keyOf(index)} value={refusal} />
    ))}
  </div>
);

/** A refused outcome: every refusal in the server's order, and its `Retry-After`. `unsettled`: the answer to a write
 * of which nothing is known all the same, which is not said to be refused. `list` shows them otherwise, where they can be
 * many (D475). */
export function Refusals({ refused, unsettled = false, list = listed }: { readonly refused: Refused; readonly unsettled?: boolean; readonly list?: ((refusals: BoxedRefusals) => ReactElement) | undefined }): ReactElement {
  return (
    <section className="refused" aria-label={unsettled ? "answered" : "refused"}>
      <p>{unsettled ? UNSETTLED : REFUSED}</p>
      {list(refused.refusals)}
      <RetryAfter refused={refused} />
    </section>
  );
}
