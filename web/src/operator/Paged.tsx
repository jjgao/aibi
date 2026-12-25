/**
 * A long list, a step at a time (D462): the first `step` members, then a button for the next ones. It
 * holds the elements it has made, so that a step makes the new members' alone and React renders no
 * entry twice (an element it has already rendered is skipped by its identity); it is why `members` and
 * `each` are read as each member is first shown: a list that changes is another mount (`Curation`'s
 * keys). It makes no count: it says that more follow, never how many.
 *
 * It shows its caller's elements and fixed words, and no text of its own.
 */
import { type ReactElement, useState } from "react";

import { type Key, keyOf } from "../layout/key";

/** The steps, and the words of each one's button: fixed. */
export const STEPS = { 20: "Show 20 more", 100: "Show 100 more" } as const;

/** The words under a list with members not shown yet: fixed. */
export const FOLLOW = "More entries follow";

/** The members of a list from `from`, a step of them, as `each` shows them. */
function made<T>(members: readonly T[], each: (member: T, at: Key) => ReactElement, from: number, step: number): readonly ReactElement[] {
  return members.slice(from, from + step).map((member, index) => each(member, keyOf(from + index)));
}

/** The list; `end` stands after its last member, once that is shown. */
export function Paged<T>({
  members,
  each,
  step,
  end = null,
}: {
  readonly members: readonly T[];
  readonly each: (member: T, at: Key) => ReactElement;
  readonly step: keyof typeof STEPS;
  readonly end?: ReactElement | null;
}): ReactElement {
  const [shown, setShown] = useState(() => made(members, each, 0, step));
  return (
    <>
      <div role="list" className="entries">
        {shown}
      </div>
      {shown.length < members.length ? (
        <p className="more">
          {FOLLOW}{" "}
          <button
            type="button"
            onClick={() => {
              setShown((before) => [...before, ...made(members, each, before.length, step)]);
            }}
          >
            {STEPS[step]}
          </button>
        </p>
      ) : (
        end
      )}
    </>
  );
}
