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
 * - `Message`: a message of the server's (a note's), its data tokens told apart: in a block always.
 *
 * Each makes its block around the one text it is given and takes no children, so that no word of the
 * page's can stand inside one.
 */
import type { ReactElement } from "react";

import { type BoxedSegment, holdsLineFeed, type ServerText } from "../api";
import { Segments } from "./Segments";
import { Ref, Text } from "./Text";

/** A text, in its line or, where it holds a line feed, in a block of its own. */
export function Lined({ value, whole = false }: { readonly value: ServerText; readonly whole?: boolean }): ReactElement {
  const shown = whole ? <Ref value={value} /> : <Text value={value} />;
  return holdsLineFeed(value) ? <span className="block">{shown}</span> : shown;
}

/** A free text, in a block of its own. */
export function Passage({ value }: { readonly value: ServerText }): ReactElement {
  return (
    <span className="block">
      <Text value={value} />
    </span>
  );
}

/** A message, in a block of its own. */
export function Message({ value }: { readonly value: readonly BoxedSegment[] }): ReactElement {
  return (
    <span className="block">
      <Segments value={value} />
    </span>
  );
}
