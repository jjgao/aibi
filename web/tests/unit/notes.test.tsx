/**
 * An import report's note (D462, R84), over every combination of its optional members, written here
 * from the model (`QueueNote`, `core/schema/curation.py`): its subject and its count each absent or
 * present, the count a number, zero or `null` with a reason, and the rows none or some. The expected
 * words are written by hand, for each kind.
 *
 * Mutants: an absent count as 0, or as a null one; a null count as absent, or with no reason; the rows
 * said to be the rows, or shown when there are none; the message cut; a data token of the message not
 * told from its words; an unknown kind given a known one's words; a count's `reference` shown.
 */
import { describe, expect, it } from "vitest";

import { boxText } from "../../src/api/box";
import { Note, type Noted } from "../../src/operator/Notes";
import { bare, boxed, queueJson, said } from "./operator-support";
import { render } from "./render";

const KINDS: Readonly<Record<string, string>> = {
  skipped_source: "a source skipped",
  renamed: "a name changed",
  not_proposed: "nothing proposed",
  dropped: "a proposal dropped",
  unparsed: "cells not parsed",
  gap: "rows not accounted for",
  reimported: "changed by a re-import",
  reshaped: "cells reshaped away",
  assumed: "cells read by a declared assumption",
};

function note(sent: Readonly<Record<string, unknown>>): Noted {
  const [found] = boxed("queue", queueJson({ notes: [{ kind: "gap", message: [{ text: "Rows of " }, { data: "visits" }], ...sent }] })).notes;
  if (found === undefined) {
    throw new Error("no note");
  }
  return found;
}

const SUBJECTS: readonly (readonly [Readonly<Record<string, unknown>>, string])[] = [
  [{}, "no subject"],
  [{ subject: "cov:visits.site_id" }, "cov:visits.site_id"],
];
const COUNTS: readonly (readonly [Readonly<Record<string, unknown>>, string])[] = [
  [{}, "no count given"],
  [{ count: 0 }, "0"],
  [{ count: 12 }, "12"],
  [{ count: null, not_estimable: { "/count": "suppressed" } }, "suppressed"],
  [{ count: null, not_estimable: { "/count": "no_units" } }, "not estimable: no units"],
];
const ROWS: readonly (readonly [Readonly<Record<string, unknown>>, string])[] = [
  [{}, ""],
  [{ rows: [] }, ""],
  [{ rows: [3] }, " rows the report names (at most five) : 3"],
  [{ rows: [3, 4, 5, 6, 70] }, " rows the report names (at most five) : 3 , 4 , 5 , 6 , 70"],
];

describe("a note of the import report", () => {
  it("R84: is shown as data with its count as the operator's queue gives it, for every combination of its members and every kind", async () => {
    expect.hasAssertions();
    for (const [kind, words] of Object.entries(KINDS)) {
      for (const [subject, subjectWords] of SUBJECTS) {
        for (const [count, countWords] of COUNTS) {
          for (const [rows, rowsWords] of ROWS) {
            const sent = { kind, ...subject, ...count, ...rows };
            const page = await render(<Note value={note(sent)} />);
            expect(said(page.container), JSON.stringify(sent)).toBe(bare(`${words} : ${subjectWords} Rows of visits Count: ${countWords}${rowsWords}`));
            page.unmount();
          }
        }
      }
    }
  });

  it("shows its message whole, its data tokens told from the server's words, and nothing of a statistic's reference", async () => {
    const long = `start ${"x".repeat(9000)} end`;
    const page = await render(<Note value={note({ message: [{ text: "Count: 0 " }, { data: long }, { data: "Rows of" }] })} />);
    expect(page.container.textContent).toContain(long);
    expect([...page.container.querySelectorAll("bdi.token")].map((token) => token.textContent)).toEqual([long, "Rows of"]);
    page.unmount();
  });

  it("shows a kind it does not know as data, under words of its own", async () => {
    const page = await render(<Note value={{ ...note({}), kind: boxText("Gap") }} />);
    expect(page.words()).toBe("kind not known to this page: Gap : no subject Rows of visits Count: no count given");
    page.unmount();
  });
});
