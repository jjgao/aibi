/**
 * The takers of a server text (D426): the one module that reads a `ServerText`'s text
 * (`readText`, `box.ts`'s, which the lint and the import-graph test let this module alone import),
 * and gives back what is not data: a vocabulary's member (`kindOf`), an id that only its grammar
 * makes (`idOf`, a `DatasetId`; `columnOf`, a `ColumnId`), an opaque choice of a role (`choiceFor`, `document.ts`'s alone,
 * D432), a boolean (`sameText`) or an order (`compareText`). Each the index exports is pinned by its
 * exact signature in the index's gate (`tests/gates/api-graph.test.ts`), and no other export of the
 * index takes a box but the document seam's, each pinned there by identity (D432).
 *
 * - **`kindOf(text, vocabulary)`**: the member of a generated vocabulary (`VOCABULARIES`, by place
 *   in the document: `"Severity"`, `"ApplicableAnalysis.status"`, ...) that the text is, or `null`
 *   (an open union's other member, such as a pack's caveat or refusal code, which is shown through
 *   `Text`, never dropped); a fail-closed vocabulary (`FALLBACKS`: `Severity`) never gives `null`:
 *   an unknown severity is read as `block`. The member returned is the vocabulary's own word, a
 *   literal of the code, never the box's text.
 * - **`idOf(text)`**: a `DatasetId`, a string whose grammar (`CatalogHit.dataset`'s pattern,
 *   length and `not`, generated from the document: `GRAMMARS.dataset`) bounds its characters, so it
 *   can stand in a request and a fragment; `null` otherwise. The brand proves the form, not the
 *   provenance: a label that happens to match the grammar makes a valid `DatasetId`.
 * - **`Choice<R>`** (D432): a picker's choice of a role (`Role`: a document's `unit` table, a value
 *   leaf's `leaf` column, an analysis's `view` column), an opaque object that holds the box, its role
 *   (an ES private member typed `R`, so `Choice<"unit">` is no `Choice<"leaf">`) and the answer it was
 *   minted from (never a string, so it is no React child). It is made by `choiceFor` and read by
 *   `choiceText`, internals that `document.ts` alone imports (a lint row, the import-graph test):
 *   `optionsOf` mints every choice from a `describe_dataset` answer the walk returned, and
 *   `documentOf` reads each at its role's position. The index exports the type alone.
 * - **`memberOf(map, name)`**: the value of a map's member named by the page's own word (a
 *   values table's `numerator`, `estimate`, a `not_estimable` pointer: the members of an
 *   `x-aibi-json` value, which the walk does not check, m4 of round 4), as `{found: true, value}`,
 *   or `{found: false}`, which the page shows fail-closed ("not shown: the page and the server
 *   disagree"), never as a figure without it. It reads the keys' text and gives a value, never a key.
 * - **`sameText(a, b)`** and **`compareText(a, b)`**: the sanctioned equality and order (a box is
 *   never `===` another of the same text, and `sort`, `localeCompare` and `Intl.Collator` throw on
 *   one): the order of the texts' UTF-16 code units, as `Array.prototype.sort`'s default,
 *   locale-free. Both take two server texts: a component cannot box a string of its own, so neither
 *   compares a box with a text the page chose.
 * - **`showText(text)`** (D428): **the one door from a server text to the DOM**, a React element
 *   that renders the text's visible form (`visible.ts`: cut at 2,000 code points, a carriage return
 *   before a line feed dropped, each run of unsafe code points escaped in a `<span class="escape">`,
 *   the cut marked; its runs grouped in spans of `GROUP`, D464). The element holds the box, not its text (its type is this module's `Shown`,
 *   its props `{text}`, typed `unknown` to the caller), and its text is read as it renders. The
 *   position it renders in chooses the form through the layout's `FORM` context (`src/layout/form.ts`:
 *   `cut`, the default; `whole`, not cut, for pointers, references, data tokens and the server's
 *   words; `exact`, what a write's confirmation shows, not cut and with every character that may not be drawn escaped, D464 and D467;
 *   `flat`, an `<option>`'s text, the escapes as literal text with no span); the layout's
 *   `Text`, `Ref`, `Exact` and `Segments` add the `<bdi>`, the data mark and the server's cut mark, and
 *   `Option` adds none of them (an option holds text alone: its id, then ` — ` and its name, D441).
 *   Every form escapes the same code points. Residuals (D419's boundary, deliberate code): narrowing
 *   the element's `props` gives the box back, never its text; a detached `createRoot` and its
 *   `textContent`, or `react-dom/server`, read the visible form's text (closed in the app by D429's
 *   specifier allow-list, `react-dom/client` in the entries alone).
 * - **`isWhole(pointer)`** (D462): whether a pointer is the empty text, true for `""` alone: a
 *   curation pointer that names no field (the whole descriptor, or a coverage nobody declared), which
 *   shown as a text would be nothing at all. It gives a boolean.
 * - **`holdsLineFeed(text)`** (D462): whether a text holds a line feed, the one break of a line that the
 *   visible form keeps: the layout stands such a text in a block of its own (`src/layout/Block.tsx`). It
 *   gives a boolean.
 * - **`untoldOf(text)`** (D483): what of a text its exact form does not tell: that it begins or ends with a space, a
 *   tab or a line feed, holds nothing else, or spells an escape in plain characters. It gives words of its own.
 * - **`textIn(value, name)`** (D483): the text that is a map's member named by the page's own word, or `null`: what an edit
 *   the server read back says of itself.
 * - **`listIn(value, name)`** (D489): the same of a list, as the value it is.
 * - **`jsonOf(value)`** (D462, R98): an `x-aibi-json` value as a tree of the page's own kinds, bounded:
 *   the first `JSON_NODES` values in order, `JSON_LEVELS` deep, and no text or key begun once
 *   `JSON_POINTS` code points are spent (one that begins is whole: `Text` cuts it as it cuts any, so
 *   each spends at most the visible form's cut). A map's members are sorted by `compareText` before
 *   anything is left out, because a map's own order is the engine's (D426). Where a bound is met the
 *   walk ends, and `rest` stands at that one place. Every leaf is the box the server's value was
 *   given in: no text, no number and no count comes out.
 * - **`Whole`** (D464): a text or a JSON value that is shown whole or not at all: what a write would
 *   assert, replace or remove. `wholeText` and `wholeJson` (`writes.ts`'s alone) measure first and give
 *   `null` over a bound (`WHOLE_NODES`, `WHOLE_LEVELS`, `WHOLE_POINTS`: whatever value the server takes in
 *   a proposal is within them; and `WHOLE_TABS`, which one of tabs alone can pass), and `wholeName` (`curator.ts`'s alone) makes one of the operator's own name.
 *   It is the one exception to R01's, R98's and D312's cuts. `shownWhole` gives the layout the tree with
 *   no rest in it, and `sizeOf` its size to `format.tsx`.
 * - **`idOfAddress(raw)`** (D428): the one door for a dataset id from the address (a hash route's
 *   parameter, as the router decoded it, or the raw path segment of `/datasets/<id>`, never
 *   decoded): the grammar of `idOf`, so a text that is not of it gives `null`, which the router
 *   module shows in fixed words, never echoed.
 * - **`columnOf(text)`** and **`columnOfAddress(raw)`** (D443): a `ColumnId`, the same for a column
 *   (`GRAMMARS.column`, `ColumnBrief.id`'s grammar, which the generator holds equal to
 *   `ColumnDescription.column`'s and `DescribeColumn.column`'s): `columnOf` mints it from a column's
 *   id in an answer (the dataset screen's link to a column), `columnOfAddress` from the column
 *   route's parameter (the router module's second door), and neither from anything else.
 */
import { Fragment, type ReactElement, type ReactNode, useContext } from "react";

import { FORM } from "../layout/form";
import { BoxedMap, boxText, entriesOf, isServerNumber, readText, type ServerNumber, ServerText } from "./box";
import { FALLBACKS, GRAMMARS, VOCABULARIES } from "./generated/shapes";
import type { BoxedJson } from "./typed";
import { ENGINE, escapesExactly, type Run, spellsEscape, visibleForm } from "./visible";
import { CUT, UNSAFE } from "./visible-ranges";

/** The name of a generated vocabulary. */
export type VocabularyName = keyof typeof VOCABULARIES;

/** What `kindOf` gives for a vocabulary: one of its members, or `null` unless it is read
 * fail-closed. */
export type Kind<K extends VocabularyName> = K extends keyof typeof FALLBACKS ? (typeof VOCABULARIES)[K][number] : (typeof VOCABULARIES)[K][number] | null;

/** Whether a value is what `kindOf` may give for a vocabulary: one of its members, or `null` where
 * it is not read fail-closed (a checked predicate: the step from the vocabulary's words to the
 * literal type). */
function isKind<K extends VocabularyName>(vocabulary: K, value: string | null): value is Kind<K> {
  const members: readonly string[] = VOCABULARIES[vocabulary];
  return value === null ? !Object.hasOwn(FALLBACKS, vocabulary) : members.includes(value);
}

/** The word of a closed list that a text is, or `null`: the list's own word, never the text's.
 * `kindOf`'s, and the operator's door to its own vocabularies' (`reads.ts`'s `wordOf`, D462). */
export function memberIn<W extends string>(text: ServerText, words: readonly W[]): W | null {
  const raw = readText(text);
  return words.find((word) => word === raw) ?? null;
}

/** The member of `vocabulary` that `text` is (a fail-closed vocabulary's fallback, or `null`, for
 * any other text). */
export function kindOf<K extends VocabularyName>(text: ServerText, vocabulary: K): Kind<K> {
  const members: readonly string[] = VOCABULARIES[vocabulary];
  const fallbacks: { readonly [name: string]: string | undefined } = FALLBACKS;
  const found = memberIn(text, members) ?? fallbacks[vocabulary] ?? null;
  if (!isKind(vocabulary, found)) {
    throw new TypeError(UNREACHABLE);
  }
  return found;
}

/** The words of a step the predicates make unreachable: fixed. */
const UNREACHABLE = "A vocabulary's member is its own (D426).";

/** The name of an id position's grammar. */
export type GrammarName = keyof typeof GRAMMARS;

/** The compiled patterns, by their text. */
const COMPILED = new Map<string, RegExp>();

function compiled(pattern: string): RegExp {
  const found = COMPILED.get(pattern) ?? new RegExp(pattern, "u");
  COMPILED.set(pattern, found);
  return found;
}

/** Whether a text matches an id position's grammar: its pattern, its length in code points, and
 * none of the patterns it may not match. */
function matches(raw: string, grammar: GrammarName): boolean {
  const { p, m, x } = GRAMMARS[grammar];
  return compiled(p).test(raw) && Array.from(raw).length <= m && !x.some((refused) => compiled(refused).test(raw));
}

declare const datasetBrand: unique symbol;

/** A dataset's id, made by `idOf` alone: a string of `GRAMMARS.dataset`'s form. */
export type DatasetId = string & { readonly [datasetBrand]: true };

/** Whether a string is of the dataset grammar (a checked predicate: the brand's one mint). */
function isDatasetId(raw: string): raw is DatasetId {
  return matches(raw, "dataset");
}

/** The dataset id a text is, or `null` if it is not of the grammar. */
export function idOf(text: ServerText): DatasetId | null {
  const raw = readText(text);
  return isDatasetId(raw) ? raw : null;
}

/** The dataset id an address names, or `null` if the text is not of the grammar (the router
 * module's door: a hash route's decoded parameter, or a path segment as written). */
export function idOfAddress(raw: string): DatasetId | null {
  return isDatasetId(raw) ? raw : null;
}

declare const columnBrand: unique symbol;

/** A column's id, made by `columnOf` or `columnOfAddress` alone: a string of `GRAMMARS.column`'s form
 * (`<table>.<column>`, its characters bounded, so it can stand in a request and a fragment). */
export type ColumnId = string & { readonly [columnBrand]: true };

/** Whether a string is of the column grammar (a checked predicate: the brand's one mint). */
function isColumnId(raw: string): raw is ColumnId {
  return matches(raw, "column");
}

/** The column id a text is, or `null` if it is not of the grammar. */
export function columnOf(text: ServerText): ColumnId | null {
  const raw = readText(text);
  return isColumnId(raw) ? raw : null;
}

/** The column id an address names, or `null` if the text is not of the grammar (the router
 * module's door: the column route's decoded parameter). */
export function columnOfAddress(raw: string): ColumnId | null {
  return isColumnId(raw) ? raw : null;
}

/** The words of a refused construction of a choice: fixed. */
export const FORGED_CHOICE = "A choice is made by optionsOf alone (D432).";

const CHOICE_TOKEN: unique symbol = Symbol("aibi.choice");

/** The roles a choice stands in (D432): a document's unit table, a value leaf's column, and a
 * column of an analysis's view. */
export type Role = "unit" | "leaf" | "view";

/** The grammar of each role's position: a table's id, or a column's. */
const GRAMMAR_OF: { readonly [R in Role]: GrammarName } = Object.freeze({ unit: "table", leaf: "column", view: "column" });

/** A choice's text and the token of the answer it was minted from, as `choiceText` gives them. */
export interface ChoiceRead {
  readonly text: string;
  readonly source: symbol;
}

let makeChoice: <R extends Role>(text: ServerText, role: R, source: symbol) => Choice<R>;
let readChoice: (choice: unknown, role: Role) => ChoiceRead | null;

/** A picker's choice of a role: the box of an answer's id that matched its role's grammar, the
 * role, and the token of the answer it came from, opaque (`document.ts` reads it through `choiceText`). */
export class Choice<R extends Role> {
  readonly #text: ServerText;
  readonly #role: R;
  readonly #source: symbol;

  private constructor(token: typeof CHOICE_TOKEN, text: ServerText, role: R, source: symbol) {
    if (token !== CHOICE_TOKEN) {
      throw new TypeError(FORGED_CHOICE);
    }
    this.#text = text;
    this.#role = role;
    this.#source = source;
    Object.freeze(this);
  }

  static {
    makeChoice = (text, role, source) => new Choice(CHOICE_TOKEN, text, role, source);
    readChoice = (choice, role) =>
      typeof choice === "object" && choice !== null && #role in choice && choice.#role === role ? Object.freeze({ text: readText(choice.#text), source: choice.#source }) : null;
  }

  /** Whether `value` is a choice this class made. */
  static holds(value: unknown): value is Choice<Role> {
    return typeof value === "object" && value !== null && #text in value;
  }
}

Object.freeze(Choice.prototype);
Object.freeze(Choice);

/** `document.ts`'s alone (D432): a choice of the role, minted from the answer `source` stands for
 * (a symbol `document.ts` makes per answer), if the box's text matches the role's grammar; `null`
 * otherwise. */
export function choiceFor<R extends Role>(text: ServerText, role: R, source: symbol): Choice<R> | null {
  return matches(readText(text), GRAMMAR_OF[role]) ? makeChoice(text, role, source) : null;
}

/** `document.ts`'s alone (D432): a choice's text and source, if it is a choice this class made of
 * that role; `null` otherwise (another role, or no choice at all). */
export function choiceText(choice: Choice<Role>, role: Role): ChoiceRead | null {
  return readChoice(choice, role);
}

/** `document.ts`'s alone (D432): whether a column id's table part (before its one dot, which the
 * column grammar gives it) is the table's id. */
export function ofTable(column: ServerText, table: ServerText): boolean {
  const raw = readText(column);
  const dot = raw.indexOf(".");
  return dot > 0 && raw.slice(0, dot) === readText(table);
}

/** What `memberOf` gives: the member's value, or that the map has none of that name. */
export type Member<V> = { readonly found: true; readonly value: V } | { readonly found: false };

const MISSING: Member<never> = Object.freeze({ found: false });

/** The value of the map's member whose key is `name` (the first, should a map hold two: JSON gives
 * none), or `{found: false}`. */
export function memberOf<V>(map: BoxedMap<V>, name: string): Member<V> {
  for (const [key, value] of entriesOf(map)) {
    if (readText(key) === name) {
      return Object.freeze({ found: true, value });
    }
  }
  return MISSING;
}

/** Whether two server texts are the same text. */
export function sameText(a: ServerText, b: ServerText): boolean {
  return readText(a) === readText(b);
}

/** The order of two server texts: negative, zero or positive, by their UTF-16 code units. */
export function compareText(a: ServerText, b: ServerText): number {
  const first = readText(a);
  const second = readText(b);
  return first < second ? -1 : first > second ? 1 : 0;
}

/** Whether a pointer is the empty text: one that names no field. */
export function isWhole(pointer: ServerText): boolean {
  return readText(pointer) === "";
}

/** Whether a pointer names a field that an edit can be of (§5.1, D245): the label, the definition, a field or an
 * extension's. The other members of a descriptor have no curation entry. */
export function isCurated(pointer: ServerText): boolean {
  return /^\/(?:label|definition|fields\/[^/]+|extensions\/[^/]+\/[^/]+)$/u.test(readText(pointer));
}

/** The text that is a map's member of a name of the page's own, or `null`: no map, no such member, or one of another kind. */
export function textIn(value: BoxedJson | undefined, name: string): ServerText | null {
  const found = value instanceof BoxedMap ? memberOf(value, name) : { found: false as const };
  return found.found && ServerText.holds(found.value) ? found.value : null;
}

/** The list or the `null` that is a map's member of a name of the page's own (D489), or `null` for any other. */
export function listIn(value: BoxedJson | undefined, name: string): BoxedJson | null {
  const found = value instanceof BoxedMap ? memberOf(value, name) : { found: false as const };
  return found.found && Array.isArray(found.value) ? found.value : null;
}

/** What of a text its exact form does not tell (D483): `edges`, it begins or ends with a space, a tab or a line feed;
 * `blank`, it holds nothing else; `spelled`, it holds, as plain characters, what that form writes for a character that may
 * not be drawn. */
export function untoldOf(text: ServerText): readonly ("edges" | "blank" | "spelled")[] {
  const raw = readText(text);
  return Object.freeze([
    ...(/^[ \t\n]+$/u.test(raw) ? (["blank"] as const) : /^[ \t\n]|[ \t\n]$/u.test(raw) ? (["edges"] as const) : []),
    ...(spellsEscape(raw) ? (["spelled"] as const) : []),
  ]);
}

/** Whether a text holds a line feed, which the visible form keeps: one that takes lines of its own. */
export function holdsLineFeed(text: ServerText): boolean {
  return readText(text).includes("\n");
}

/** The values of one JSON value that are shown at most, its lists and maps counted (R98). */
export const JSON_NODES = 200;

/** How deep a JSON value is shown: the value itself is the first level (R98). */
export const JSON_LEVELS = 8;

/** The code points of texts and keys after which no other one begins (R98). */
export const JSON_POINTS = 2000;

/** A member of a map, as shown: its key and its value (`null` where the rest begins at the value). */
export interface JsonMember {
  readonly key: ServerText;
  readonly value: JsonShown | null;
}

/** A JSON value as shown (R98): `rest`, on a list or a map, says that what follows its last member
 * shown, and everything after it, is left out. */
export type JsonShown =
  | { readonly kind: "text"; readonly text: ServerText }
  | { readonly kind: "number"; readonly number: ServerNumber }
  | { readonly kind: "true" }
  | { readonly kind: "false" }
  | { readonly kind: "null" }
  | { readonly kind: "list"; readonly items: readonly JsonShown[]; readonly rest: boolean }
  | { readonly kind: "map"; readonly members: readonly JsonMember[]; readonly rest: boolean };

const JSON_WORDS = Object.freeze({ true: Object.freeze({ kind: "true" }), false: Object.freeze({ kind: "false" }), null: Object.freeze({ kind: "null" }) } as const);

/** What a walk of one JSON value has spent, and whether it has ended. */
interface Spending {
  nodes: number;
  points: number;
  ended: boolean;
}

/** What a walk may spend: its values, its levels and its code points. */
interface Bounds {
  readonly nodes: number;
  readonly levels: number;
  readonly points: number;
}

/** The bounds of a value shown beside others (R98). */
const PART: Bounds = Object.freeze({ nodes: JSON_NODES, levels: JSON_LEVELS, points: JSON_POINTS });

/** None: of a value already measured (`wholeJson`). */
const ALL: Bounds = Object.freeze({ nodes: Infinity, levels: Infinity, points: Infinity });

/** Spend a text's code points, at most the cut it is shown to: `false`, and the walk ends, when none
 * may begin. */
function begins(text: ServerText, spending: Spending, bounds: Bounds): boolean {
  if (spending.points >= bounds.points) {
    spending.ended = true;
    return false;
  }
  // Two code units a code point at most, so the slice holds the cut's worth of any longer text.
  const { length } = Array.from(readText(text).slice(0, 2 * CUT));
  spending.points += length > CUT ? CUT : length;
  return true;
}

/** Whether a value is a list (`Array.isArray` narrows no read-only list). */
function isItems(value: BoxedJson): value is readonly BoxedJson[] {
  return Array.isArray(value);
}

/** One value of the walk, or `null` where it may not begin (the walk then has ended). */
function shownOf(value: BoxedJson, level: number, spending: Spending, bounds: Bounds): JsonShown | null {
  if (spending.nodes >= bounds.nodes || level > bounds.levels || (ServerText.holds(value) && !begins(value, spending, bounds))) {
    spending.ended = true;
    return null;
  }
  spending.nodes += 1;
  if (ServerText.holds(value)) {
    return Object.freeze({ kind: "text", text: value });
  }
  if (isServerNumber(value)) {
    return Object.freeze({ kind: "number", number: value });
  }
  if (value === null) {
    return JSON_WORDS.null;
  }
  if (typeof value === "boolean") {
    return value ? JSON_WORDS.true : JSON_WORDS.false;
  }
  if (isItems(value)) {
    const items: JsonShown[] = [];
    for (const item of value) {
      const shown = shownOf(item, level + 1, spending, bounds);
      if (shown !== null) {
        items.push(shown);
      }
      if (spending.ended) {
        return Object.freeze({ kind: "list", items: Object.freeze(items), rest: shown === null });
      }
    }
    return Object.freeze({ kind: "list", items: Object.freeze(items), rest: false });
  }
  const members: JsonMember[] = [];
  for (const [key, member] of [...entriesOf(value)].sort((a, b) => compareText(a[0], b[0]))) {
    if (spending.nodes >= bounds.nodes || !begins(key, spending, bounds)) {
      spending.ended = true;
      return Object.freeze({ kind: "map", members: Object.freeze(members), rest: true });
    }
    members.push(Object.freeze({ key, value: shownOf(member, level + 1, spending, bounds) }));
    if (spending.ended) {
      break;
    }
  }
  return Object.freeze({ kind: "map", members: Object.freeze(members), rest: false });
}

/** A JSON value of an answer, as shown (the module's docstring); `null`, the rest, for no value
 * there is, since a first one always begins. */
export function jsonOf(value: BoxedJson): JsonShown | null {
  return shownOf(value, 1, { nodes: 0, points: 0, ended: false }, PART);
}

/** The most values a whole value has, its lists and maps counted: a proposal's value is at most 64 KiB
 * of JSON (the server's `MAX_PROPOSAL_BYTES`), and `n` values take `2n - 1` bytes at least. */
export const WHOLE_NODES = 32_768;

/** The most lists and maps of a whole value that stand one inside another (the server's `MAX_DEPTH`);
 * what the innermost holds stands inside them. */
export const WHOLE_LEVELS = 64;

/** The most code points of a whole value's texts and keys together: each takes a byte of the 64 KiB at
 * least. */
export const WHOLE_POINTS = 65_536;

/** The size of a whole value: how many values a JSON value holds (`null` for a text), and the code points
 * of its texts and keys. */
export interface Size {
  readonly values: number | null;
  readonly points: number;
}

/** What a `Whole` holds, as the layout reads it: a text or a JSON value; whether it is `long`: over a
 * bound at which the form beside others (R01, R98) would have cut it, or of more than `WHOLE_FEEDS` line
 * feeds; and whether it is `escaped`: a character of it, or of a key, is shown as an escape. */
export type WholeShown =
  | { readonly kind: "text"; readonly text: ServerText; readonly long: boolean; readonly escaped: boolean }
  | { readonly kind: "json"; readonly tree: JsonShown; readonly long: boolean; readonly escaped: boolean };

/** The most line feeds a text or a value shown whole may have, its texts' and keys' together, and stand
 * outside a box: a text of line feeds alone is as high as it has them, however few its characters are. */
export const WHOLE_FEEDS = 40;

/** The most tabs that may stand in a row in a text or a key shown whole (D467): what a browser spends on such a
 * run grows with its square (Chromium, 320 px: 10,000 a quarter of a second, 60,000 six), and with anything
 * between them it does not. */
const WHOLE_TABS = 1_000;

/** The words of a refused construction of a whole value: fixed. */
export const FORGED_WHOLE = "A whole value is made by its measure alone (D464).";

const WHOLE_TOKEN: unique symbol = Symbol("aibi.whole");

let makeWhole: (shown: WholeShown, size: Size) => WholeValue;
let readWhole: (whole: WholeValue) => { readonly shown: WholeShown; readonly size: Size };

/** A text or a JSON value that is shown whole or not at all (D464): made by `wholeText`, `wholeJson` and
 * `wholeName`, each `null` over a bound, and read by `shownWhole` and `sizeOf`. */
export class WholeValue {
  readonly #shown: WholeShown;
  readonly #size: Size;

  private constructor(token: typeof WHOLE_TOKEN, shown: WholeShown, size: Size) {
    if (token !== WHOLE_TOKEN) {
      throw new TypeError(FORGED_WHOLE);
    }
    this.#shown = Object.freeze(shown);
    this.#size = Object.freeze(size);
    Object.freeze(this);
  }

  static {
    makeWhole = (shown, size) => new WholeValue(WHOLE_TOKEN, shown, size);
    readWhole = (whole) => ({ shown: whole.#shown, size: whole.#size });
  }

  /** Whether `value` is one this class made. */
  static holds(value: unknown): value is WholeValue {
    return typeof value === "object" && value !== null && #shown in value;
  }
}

Object.freeze(WholeValue.prototype);
Object.freeze(WholeValue);

/** What `WholeValue` makes, as the rest of the page names it: the type alone, never the class. */
export type Whole = WholeValue;

/** What a measure has counted. */
interface Measure {
  values: number;
  points: number;
  levels: number;
  feeds: number;
  escaped: boolean;
}

const TOO_MANY_TABS = "\t".repeat(WHOLE_TABS + 1);

/** Count a text's code points and its line feeds: whether the whole is still within its bounds. */
function pointed(text: ServerText, measure: Measure): boolean {
  const raw = readText(text);
  // Two code units a code point at most: a longer text is over without counting it.
  measure.points += raw.length > 2 * WHOLE_POINTS ? raw.length : Array.from(raw).length;
  measure.feeds += raw.split("\n").length - 1;
  if (measure.points > WHOLE_POINTS || raw.includes(TOO_MANY_TABS)) {
    return false;
  }
  measure.escaped ||= escapesExactly(raw);
  return true;
}

/** Count a value `inside` so many lists and maps, with all it holds: whether the whole is within its bounds. */
function measured(value: BoxedJson, inside: number, measure: Measure): boolean {
  measure.values += 1;
  measure.levels = inside + 1 > measure.levels ? inside + 1 : measure.levels;
  if (measure.values > WHOLE_NODES) {
    return false;
  }
  if (ServerText.holds(value)) {
    return pointed(value, measure);
  }
  if (isServerNumber(value) || value === null || typeof value === "boolean") {
    return true;
  }
  if (inside >= WHOLE_LEVELS) {
    return false;
  }
  return isItems(value) ? value.every((item) => measured(item, inside + 1, measure)) : entriesOf(value).every(([key, member]) => pointed(key, measure) && measured(member, inside + 1, measure));
}

/** A JSON value to show whole, or `null` where it is over a bound. `writes.ts`'s alone. */
export function wholeJson(value: BoxedJson): Whole | null {
  const measure: Measure = { values: 0, points: 0, levels: 0, feeds: 0, escaped: false };
  const tree = measured(value, 0, measure) ? shownOf(value, 1, { nodes: 0, points: 0, ended: false }, ALL) : null;
  const long = measure.values > JSON_NODES || measure.points > JSON_POINTS || measure.levels > JSON_LEVELS || measure.feeds > WHOLE_FEEDS;
  return tree === null ? null : makeWhole({ kind: "json", tree, long, escaped: measure.escaped }, { values: measure.values, points: measure.points });
}

/** A text to show whole, or `null` where it is over the bound. `writes.ts`'s alone. */
export function wholeText(text: ServerText): Whole | null {
  const measure: Measure = { values: 1, points: 0, levels: 1, feeds: 0, escaped: false };
  return pointed(text, measure) ? makeWhole({ kind: "text", text, long: measure.points > CUT || measure.feeds > WHOLE_FEEDS, escaped: measure.escaped }, { values: null, points: measure.points }) : null;
}

/** The operator's own name to show whole: the one text of a `Whole` that no answer carried.
 * `curator.ts`'s alone, for the name a person typed at the last unlock (D464). */
export function wholeName(name: string): Whole | null {
  return wholeText(boxText(name));
}

/** A text that a person typed or chose on this page, a dataset's id or a file's name, boxed as a server's is, so
 * that it is shown whole and in its visible form like any other text from data (D473). `writes.ts`'s alone. */
export function chosenText(text: string): ServerText {
  return boxText(text);
}

/** What a whole value holds: `src/layout/Whole.tsx`'s, which shows all of it (a lint row). */
export function shownWhole(whole: Whole): WholeShown {
  return readWhole(whole).shown;
}

/** A whole value's size: `format.tsx`'s alone, which shows it. */
export function sizeOf(whole: Whole): Size {
  return readWhole(whole).size;
}

/** The most children an element of the visible form has. One text can be tens of thousands of runs, and
 * the time a browser takes over a `<bdi>` grows with the square of its children (Chromium: 9 s for
 * 65,000 runs side by side, 24 ms for the same runs in groups; D464). */
export const GROUP = 256;

/** Elements in spans of `GROUP`, spans of spans where there are more: `GROUP` at most at the top. */
function grouped(parts: readonly ReactElement[]): readonly ReactElement[] {
  if (parts.length <= GROUP) {
    return parts;
  }
  const groups: ReactElement[] = [];
  for (let from = 0; from < parts.length; from += GROUP) {
    groups.push(<span key={from}>{parts.slice(from, from + GROUP)}</span>);
  }
  return grouped(groups);
}

/** The elements of some runs, each escaped one in its span, in groups. */
function elementsOf(runs: readonly Run[]): readonly ReactElement[] {
  return grouped(
    runs.map((run, index) =>
      run.escaped ? (
        <span key={index} className="escape">
          {run.text}
        </span>
      ) : (
        <Fragment key={index}>{run.text}</Fragment>
      ),
    ),
  );
}

/** Runs parted after every `GROUP`th line feed. */
function linesOf(runs: readonly Run[]): readonly (readonly Run[])[] {
  const parts: Run[][] = [[]];
  let feeds = 0;
  for (const run of runs) {
    let from = 0;
    for (let at = run.text.indexOf("\n"); at !== -1; at = run.text.indexOf("\n", at + 1)) {
      feeds += 1;
      if (feeds % GROUP === 0) {
        parts.at(-1)?.push({ escaped: run.escaped, text: run.text.slice(from, at + 1) });
        parts.push([]);
        from = at + 1;
      }
    }
    if (from < run.text.length) {
      parts.at(-1)?.push({ escaped: run.escaped, text: run.text.slice(from) });
    }
  }
  return parts.at(-1)?.length === 0 ? parts.slice(0, -1) : parts;
}

/** The exact form (D464): a text of more lines than a group has them stands in blocks of so many, each with
 * the data's own mark (`.lines`), since the time a browser takes over the lines of one block grows with
 * their square too (Chromium: 2.5 to 4.3 s for 32,700 short lines, 0.04 to 0.07 s for the same in blocks).
 * A line feed at the end of a block ends its last line and makes no other, and the element around the blocks
 * has no border (`visible.css`), so the lines are the text's own. */
function exactly(runs: readonly Run[]): readonly ReactElement[] {
  const parts = linesOf(runs);
  return parts.length <= 1
    ? elementsOf(runs)
    : parts.map((part, index) => (
        <span key={index} className="lines">
          <span>{elementsOf(part)}</span>
        </span>
      ));
}

/** The visible form of the box's text, rendered in the form its position asks for. */
function Shown({ text }: { readonly text: ServerText }): ReactNode {
  const form = useContext(FORM);
  const { runs, truncated } = visibleForm(readText(text), UNSAFE, ENGINE, form === "whole" || form === "exact" ? null : CUT, form === "exact");
  if (form === "flat") {
    return `${runs.map((run) => run.text).join("")}${truncated ? "\u2026" : ""}`;
  }
  return (
    <>
      {form === "exact" ? exactly(runs) : elementsOf(runs)}
      {truncated ? (
        <span className="cut" title="cut">
          {"\u2026"}
        </span>
      ) : null}
    </>
  );
}

/** The element that shows a server text: its visible form (the module's docstring). */
export function showText(text: ServerText): ReactElement {
  return <Shown text={text} />;
}
