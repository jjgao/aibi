/**
 * A long list, a step at a time (D462): the first `step` members, then a button for the next ones, which
 * says of what (`what`, so that no two lists of a screen have a button of one name); the first of them
 * takes the focus, which the button had. It holds the elements it has made, so that a step makes the new
 * members' alone and React renders no entry twice (an element it has already rendered is skipped by its
 * identity); it is why `members` and `each` are read as each member is first shown: a list that changes
 * is another mount (`Curation`'s keys). It makes no count: it says that more follow, never how many.
 *
 * `through` finds a member that is to be shown from the start: every step up to its own is then made at once.
 *
 * It shows its caller's elements and fixed words, and no text of its own.
 */
import { type ReactElement, useState } from "react";

import { keyOf } from "../layout/key";
import { Entry } from "./Focus";

/** The steps, and the words of each one's button, before what it shows more of: fixed. */
export const STEPS = { 20: "Show 20 more", 100: "Show 100 more" } as const;

/** The words under a list with members not shown yet: fixed. */
export const FOLLOW = "More entries follow";

/** Where the first steps of a list end: the first one's end, or that of the step that holds the member `through` finds. */
function reach<T>(members: readonly T[], step: number, through: (member: T) => boolean): number {
  const at = members.findIndex(through);
  let to = step;
  while (at >= to) {
    to += step;
  }
  return to;
}

/** The members of a list from `from` to `to`, as `each` shows them; of a later step, the first
 * takes the focus. */
function made<T>(members: readonly T[], each: (member: T) => ReactElement, from: number, to: number): readonly ReactElement[] {
  return members.slice(from, to).map((member, index) => (
    <Entry key={keyOf(from + index)} taken={from > 0 && index === 0}>
      {each(member)}
    </Entry>
  ));
}

/** The list; `end` stands after its last member, once that is shown. */
export function Paged<T>({
  members,
  each,
  step,
  what,
  end = null,
  through = () => false,
}: {
  readonly members: readonly T[];
  readonly each: (member: T) => ReactElement;
  readonly step: keyof typeof STEPS;
  readonly what: ReactElement;
  readonly end?: ReactElement | null;
  readonly through?: (member: T) => boolean;
}): ReactElement {
  const [shown, setShown] = useState(() => made(members, each, 0, reach(members, step, through)));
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
              setShown((before) => [...before, ...made(members, each, before.length, before.length + step)]);
            }}
          >
            {STEPS[step]} {what}
          </button>
        </p>
      ) : (
        end
      )}
    </>
  );
}
