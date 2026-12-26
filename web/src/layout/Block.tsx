/**
 * A text of an answer that may hold line feeds, apart from the page's words (D462, A6): with them a text
 * from data could stand where a line of the page would, and spell it. So such a text stands in a block of
 * its own (`.block`: a border around it, in `visible.css`), beside the mark each of its lines has
 * (`.data`). Whether a text holds a line feed is `holdsLineFeed`'s to say, the door's: nothing here reads
 * one.
 *
 * - `Lined`: a text or, `whole`, a pointer or an id (`Text`, `Ref`), in a block where it holds one and in
 *   its line where it does not: every text of an operator screen but the two below.
 * - `Passage`: free text a person or an agent wrote (a proposal's evidence): in a block always.
 * - `Message`: a message of the server's, its data tokens told apart: in a block always (a note's) or,
 *   `lined`, where one of its segments holds a line feed (a refusal's: the public screens show it too,
 *   and what holds none stands in its line there as before).
 *
 * Each makes its block around the one text it is given and takes no children, so that no word of the
 * page's can stand inside one. A block is a group with a fixed name, so that a screen reader, which speaks
 * no border and no colour, says where it begins and whose words are in it; a text in its line has no such
 * name (D462's limit).
 */
import type { ReactElement } from "react";

import { type BoxedSegment, holdsLineFeed, type ServerText } from "../api";
import { Segments } from "./Segments";
import { Exact, Ref, Text } from "./Text";

/** A text, in its line or, where it holds a line feed, in a block of its own; `whole`, uncut, and `exact`,
 * with nothing of it dropped besides (`Whole.tsx`'s, D464). */
export function Lined({ value, whole = false, exact = false }: { readonly value: ServerText; readonly whole?: boolean; readonly exact?: boolean }): ReactElement {
  const shown = exact ? <Exact value={value} /> : whole ? <Ref value={value} /> : <Text value={value} />;
  return holdsLineFeed(value) ? (
    <span className="block" role="group" aria-label="text from the data">
      {shown}
    </span>
  ) : (
    shown
  );
}

/** A free text, in a block of its own; `exact`, uncut and with nothing dropped (`Whole.tsx`'s, D464). */
export function Passage({ value, exact = false }: { readonly value: ServerText; readonly exact?: boolean }): ReactElement {
  return (
    <span className="block" role="group" aria-label="text from the data">
      {exact ? <Exact value={value} /> : <Text value={value} />}
    </span>
  );
}

/** A message, in a block of its own or, `lined`, in its line where no segment of it holds a line feed. */
export function Message({ value, lined = false }: { readonly value: readonly BoxedSegment[]; readonly lined?: boolean }): ReactElement {
  const shown = <Segments value={value} />;
  return lined && !value.some((segment) => holdsLineFeed(segment.kind === "text" ? segment.text : segment.data)) ? (
    shown
  ) : (
    <span className="block" role="group" aria-label="message with text from the data">
      {shown}
    </span>
  );
}
