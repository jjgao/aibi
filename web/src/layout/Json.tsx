/**
 * A JSON value of an operator's answer (D462; D427's R98): a descriptor's value, as the curation
 * queue holds it, in its structure and types. A string stands in quotes, through `Text` (isolated,
 * escaped, cut by R01); a number is its server text, through `Num`; `true`, `false` and `null` are the
 * page's words; a list's members stand in order, and a map's by name, each key through `Text`.
 *
 * **What is shown is `jsonOf`'s** (`src/api/text.tsx`): the order of a map's members and the one
 * budget of a value (its nodes, its levels and its code points) are settled inside that door, so that
 * nothing here cuts, counts or sorts, and the text a value gives the page is bounded however the
 * value is made. Where the budget ends stands `REST`, once, at that place. `BY_NAME` stands under any
 * value that shows a map of its own: the order is the page's, never the data's (D426).
 */
import type { ReactElement } from "react";

import { type BoxedJson, type JsonShown, jsonOf, Num } from "../api";
import { keyOf } from "./key";
import { Text } from "./Text";

/** The words where the budget of a value ends: fixed. */
export const REST = "the rest of this value is not shown";

/** The words under a value that holds a map: fixed. */
export const BY_NAME = "members sorted by name";

/** The words of an empty list and of an empty map: fixed. */
export const EMPTY = { list: "an empty list", map: "an empty map" } as const;

/** Where the rest of a value begins. */
function Rest(): ReactElement {
  return <span className="rest">{REST}</span>;
}

/** One value of the tree; `null`, the rest. */
function Value({ shown }: { readonly shown: JsonShown | null }): ReactElement {
  if (shown === null) {
    return <Rest />;
  }
  switch (shown.kind) {
    case "text":
      return (
        <span className="string">
          &quot;
          <Text value={shown.text} />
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
        <div role="list" className="json-list">
          {shown.items.map((item, index) => (
            <div role="listitem" key={keyOf(index)}>
              <Value shown={item} />
            </div>
          ))}
          {shown.rest ? (
            <div role="listitem">
              <Rest />
            </div>
          ) : null}
        </div>
      );
    case "map":
      return shown.members.length === 0 && !shown.rest ? (
        <span className="word">{EMPTY.map}</span>
      ) : (
        <div role="list" className="json-map">
          {shown.members.map((member, index) => (
            <div role="listitem" key={keyOf(index)}>
              <span className="key">
                <Text value={member.key} />
              </span>
              : <Value shown={member.value} />
            </div>
          ))}
          {shown.rest ? (
            <div role="listitem">
              <Rest />
            </div>
          ) : null}
        </div>
      );
  }
}

/** Whether a map with a member shown stands in the tree. */
function holdsMap(shown: JsonShown | null): boolean {
  return shown !== null && ((shown.kind === "map" && shown.members.length > 0) || (shown.kind === "list" && shown.items.some(holdsMap)));
}

/** A JSON value, shown. */
export function Json({ value }: { readonly value: BoxedJson }): ReactElement {
  const shown = jsonOf(value);
  return (
    <div className="json">
      <Value shown={shown} />
      {holdsMap(shown) ? <p className="note">{BY_NAME}</p> : null}
    </div>
  );
}
