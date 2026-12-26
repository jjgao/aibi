/**
 * A JSON value of an operator's answer (D462; D427's R98): a descriptor's value, as the curation
 * queue holds it, in its structure and types. A string stands in quotes, through `Lined` (isolated,
 * escaped, cut by R01, and in a block of its own where it holds a line feed); a number is its server text, through `Num`; `true`, `false` and `null` are the
 * page's words; a list's members stand in order, and a map's by name, each key through `Lined`.
 *
 * **Its structure is in its words** as well as in its rules and roles: a list or a map with a member says
 * which it is before its members, and one inside another says where it ends (without that, a list of `1`
 * and `2` in a list, and a list of `1` in a list before a `2`, would read alike). Where the budget ends
 * inside one, `REST` is the last thing said, and no end is.
 *
 * **What is shown is `jsonOf`'s** (`src/api/text.tsx`): the order of a map's members and the one
 * budget of a value (its nodes, its levels and its code points) are settled inside that door, so that
 * nothing here cuts, counts or sorts, and the text a value gives the page is bounded however the
 * value is made. Where the budget ends stands `REST`, once, at that place. `BY_NAME` stands under any
 * value that shows a map of its own: the order is the page's, never the data's (D426).
 */
import type { ReactElement } from "react";

import { type BoxedJson, type JsonShown, jsonOf, Num } from "../api";
import { Lined } from "./Block";
import { keyOf } from "./key";

/** The words where the budget of a value ends: fixed. */
export const REST = "the rest of this value is not shown";

/** The words under a value that holds a map: fixed. */
export const BY_NAME = "members sorted by name";

/** The words of an empty list and of an empty map: fixed. */
export const EMPTY = { list: "an empty list", map: "an empty map" } as const;

/** The words before a list's or a map's members, and after them where it stands in another: fixed. */
const STARTS = { list: "a list:", map: "a map:" } as const;
const ENDS = { list: "end of the list", map: "end of the map" } as const;

/** Where the rest of a value begins. */
function Rest(): ReactElement {
  return <span className="rest">{REST}</span>;
}

/** Whether the value's bound ends inside this part of it: nothing is shown after it. */
function isCut(shown: JsonShown | null): boolean {
  if (shown === null) {
    return true;
  }
  if (shown.kind === "list") {
    return shown.rest || (shown.items.length > 0 && isCut(shown.items[shown.items.length - 1] ?? null));
  }
  return shown.kind === "map" && (shown.rest || (shown.members.length > 0 && isCut(shown.members[shown.members.length - 1]?.value ?? null)));
}

/** One value of the tree; `null`, the rest. `inside` another, a list or a map says where it ends; a text
 * and a key are cut (R01) but in an `exact` value. */
function Value({ shown, inside, exact }: { readonly shown: JsonShown | null; readonly inside: boolean; readonly exact: boolean }): ReactElement {
  if (shown === null) {
    return <Rest />;
  }
  switch (shown.kind) {
    case "text":
      return (
        <span className="string">
          &quot;
          <Lined value={shown.text} exact={exact} />
          &quot;
        </span>
      );
    case "number":
      return <Num value={shown.number} />;
    case "true":
    case "false":
    case "null":
      return <span className="word">{shown.kind}</span>;
    case "list":
      return shown.items.length === 0 && !shown.rest ? (
        <span className="word">{EMPTY.list}</span>
      ) : (
        <>
          <span className="word">{STARTS.list}</span>
          <div role="list" className="json-list">
            {shown.items.map((item, index) => (
              <div role="listitem" key={keyOf(index)}>
                <Value shown={item} inside exact={exact} />
              </div>
            ))}
            {shown.rest ? (
              <div role="listitem">
                <Rest />
              </div>
            ) : null}
          </div>
          {inside && !isCut(shown) ? <span className="word">{ENDS.list}</span> : null}
        </>
      );
    case "map":
      return shown.members.length === 0 && !shown.rest ? (
        <span className="word">{EMPTY.map}</span>
      ) : (
        <>
          <span className="word">{STARTS.map}</span>
          <div role="list" className="json-map">
            {shown.members.map((member, index) => (
              <div role="listitem" key={keyOf(index)}>
                <span className="key">
                  <Lined value={member.key} exact={exact} />
                </span>
                : <Value shown={member.value} inside exact={exact} />
              </div>
            ))}
            {shown.rest ? (
              <div role="listitem">
                <Rest />
              </div>
            ) : null}
          </div>
          {inside && !isCut(shown) ? <span className="word">{ENDS.map}</span> : null}
        </>
      );
  }
}

/** Whether a map with a member shown stands in the tree. */
function holdsMap(shown: JsonShown | null): boolean {
  return shown !== null && ((shown.kind === "map" && shown.members.length > 0) || (shown.kind === "list" && shown.items.some(holdsMap)));
}

/** A tree, shown: an `exact` one (`Whole.tsx`'s, D464) with nothing of a text of it cut or dropped. */
export function Tree({ shown, exact }: { readonly shown: JsonShown | null; readonly exact: boolean }): ReactElement {
  return (
    <div className="json">
      <Value shown={shown} inside={false} exact={exact} />
      {holdsMap(shown) ? <p className="note">{BY_NAME}</p> : null}
    </div>
  );
}

/** A JSON value, shown. */
export function Json({ value }: { readonly value: BoxedJson }): ReactElement {
  return <Tree shown={jsonOf(value)} exact={false} />;
}
