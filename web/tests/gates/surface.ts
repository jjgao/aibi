/**
 * The operator client's surface gate (D425): an **allow-list** over every place the client's
 * caller hands it a value, never a list of what is dangerous (round 2 of #115's review, MA2: a
 * check that asks "can a box be assigned to this parameter?" missed `Readonly<{ v: unknown }>`,
 * `NonNullable<T>`, `AbortSignal`, a nested member, a returned function and a `this`, and no check
 * of declared types sees an extra member of an object, so it cannot be complete).
 *
 * **The roots** are the client's: every value `src/api/operator.ts`, `src/api/oracle.ts` and the
 * operator screens' seams, `src/api/reads.ts` (D462) and `src/api/writes.ts` (D464), export (the modules outside `src/api/` may import besides the index, which `api-graph.test.ts` holds
 * with its own check, `takers.ts`) and `curator.ts`'s `createCurator`. Each root's type is walked
 * as an **output** (what the client gives); the walk reaches every function type from there:
 *
 * - an output that is an object is looked at member by member, its index signatures, its call
 *   signatures and its construct signatures (every overload); a list (`Array`, `ReadonlyArray`), a
 *   tuple and a `Promise` of the default library by their elements; the boxes (`ServerNumber`, and
 *   `ServerText`, which the harness's oracle gives in its corpus, D428: each frozen, its methods
 *   take nothing and throw) and a primitive are leaves; a `BoxedMap`, frozen as they are, is looked
 *   at by the type of its values (D462); any other output (`unknown`, `any`,
 *   `object`, a type parameter, a conditional or an indexed type), and an object type that a
 *   function is assignable to (`{}`, `{ readonly length: number }`, `{ readonly name: string }`,
 *   `{ readonly toString: () => string }`, `Record<never, string>`: a caller narrows it to a function
 *   by `typeof r === "function"` and calls it with a box, which is the compiler's own rule), is a
 *   problem: the walk cannot see through it; a member that is `any` or `unknown` is one;
 * - a signature is a problem if it is generic, but for the one pinned whole (`GENERICS`), which is
 *   walked at its constraints; its `this` and each parameter (a rest parameter by
 *   its elements, which the call makes) is an **input**, and its return an output;
 * - a member, an index signature or a tuple the caller can write (no `readonly`, a setter, a method
 *   declared as a method, a mutable `Array`) is an input as well, at its written type.
 *
 * **An input** is allowed only if it is a primitive (`string`, `number`, `boolean`, `bigint`,
 * `null`, `undefined`, a literal, an enum, a template literal, and unions of them), or if its place
 * is pinned (`PINS`) and its type is exactly the pin's shape (the printed structure, every member
 * of the program's types expanded; a library type by its name, so a merged declaration of it is
 * printed as structure and differs). Anything else is a problem: `unknown`, `any`, `object`, `{}`,
 * a type parameter, a mapped, conditional or utility type, a library type, a function, an object
 * of strings (whose caller may add a member holding a box: object types are not exact), `void`
 * (a void-typed value can be anything) and `never`.
 *
 * **What a pin leaves:** the body of a pinned member is reviewed code; one that reads more than the
 * pin declares (an undeclared member of a node or of `Targets`, a listener's return value) is
 * deliberate, D419's boundary. The implementation names no `this` and no `arguments` (a function's
 * receiver and its extra arguments are inputs no type declares), which `receivers` holds.
 *
 * **What the walk does not hold, and what does (MA3 of round 3).** The allow-list holds where a
 * value comes from; it cannot hold where a box's digits are read, because any member's body can
 * call whatever its module imports. That is held apart from it: reading a box's text is confined
 * to one function, `provenance.ts`'s `idAt`, which reads only a node the recorder stamped for its
 * feed in its era, by lint rows (`textOf`: `decode.ts` and `provenance.ts`; `requestId`, `originOf`
 * and `stamp`: `provenance.ts`; `idAt`: `curator.ts`), the import-graph test and the build's
 * gate (`request-half.test.ts` (d) and (g)). So a member the allow-list lets pass cannot read a
 * box's digits, and one it does not cannot be added unseen. **`readonly` is held at run time:**
 * assignability ignores it, so `createCurator` freezes the client, and what it retains and hands
 * out, its view, is frozen (`curator.test.ts`).
 */
import path from "node:path";

import ts from "typescript";

import { ordered, printedSignature, printedType } from "./printed";
import { WEB } from "./program";

/** A place the walk found something at, and what. */
export interface Problem {
  readonly at: string;
  readonly why: string;
}

/** A pinned input: the exact shape a reviewed member takes at one place, and why. */
export interface Pin {
  readonly shape: string;
  readonly why: string;
}

/** The DOM's `Event` as the program has it: `@types/react` merges a declaration into the default
 * library's, so it is printed member by member. */
const EVENT =
  "{ cancelBubble: false | true; method composedPath: composedPath; method initEvent: initEvent; method preventDefault: preventDefault; method stopImmediatePropagation: stopImmediatePropagation; method stopPropagation: stopPropagation; readonly AT_TARGET: 2; readonly BUBBLING_PHASE: 3; readonly CAPTURING_PHASE: 1; readonly NONE: 0; readonly bubbles: false | true; readonly cancelable: false | true; readonly composed: false | true; readonly currentTarget: null | { method addEventListener: addEventListener; method dispatchEvent: dispatchEvent; method removeEventListener: removeEventListener }; readonly defaultPrevented: false | true; readonly eventPhase: number; readonly isTrusted: false | true; readonly srcElement: null | { method addEventListener: addEventListener; method dispatchEvent: dispatchEvent; method removeEventListener: removeEventListener }; readonly target: null | { method addEventListener: addEventListener; method dispatchEvent: dispatchEvent; method removeEventListener: removeEventListener }; readonly timeStamp: number; readonly type: string; returnValue: false | true }";

/** `curator.ts`'s `Listens`: the page's `addEventListener`, which the client calls. */
const LISTENS = `{ method addEventListener: (string, (${EVENT}) => void, ?AddEventListenerOptions | undefined) => void }`;

/** A decoded node, `json.ts`'s `JsonOut` (named, where it recurs, by its declaration). */
const NODE = "ReadonlyArray<@src/api/json.ts:JsonOut> | ServerNumber | false | null | string | true | { readonly [string]: @src/api/json.ts:JsonOut }";

/** A boxed JSON value, `typed.ts`' `BoxedJson`, as a proposal's member prints it. */
const VALUE = "ReadonlyArray<@src/api/typed.ts:BoxedJson> | ServerNumber | ServerText | false | null | true | { method [lib.es2015.symbol.wellknown.d.ts:toPrimitive]: () => never; method toJSON: () => never; method toLocaleString: () => never; method toString: () => never; method valueOf: () => never; readonly #entries: ReadonlyArray<readonly [ServerText, @src/api/typed.ts:BoxedJson]> }";

/** An open proposal of the queue's answer, boxed (`reads.ts`' `ReadAnswer<"queue">`). */
const PROPOSAL = `{ readonly accepted_in_draft: false | true; readonly at: ServerText; readonly descriptor: ServerText; readonly evidence?: ServerText | undefined; readonly id: ServerNumber; readonly pointer: ServerText; readonly proposer: ServerText; readonly release: ServerText; readonly remove: false | true; readonly stale: false | true; readonly value: ${VALUE} }`;

/** A curated field of the queue, and a disclosure that it says is not declared. */
const QUEUE_FIELD = `{ readonly at: ServerText; readonly by: ServerText; readonly descriptor: ServerText; readonly evidence?: ServerText | undefined; readonly kind: ServerText; readonly pointer: ServerText; readonly status: ServerText; readonly value: ${VALUE} }`;
const UNDECLARED = "{ readonly descriptor: ServerText; readonly kind: ServerText; readonly pointer: ServerText }";

/** The queue's answer, boxed. */
const QUEUE = `{ readonly dataset: ServerText; readonly fields: ReadonlyArray<${QUEUE_FIELD}>; readonly label: ServerNumber; readonly notes: ReadonlyArray<{ readonly count?: ServerNumber | null | undefined; readonly kind: ServerText; readonly message: ReadonlyArray<{ readonly data: ServerText; readonly kind: "data"; readonly truncated: false | true } | { readonly kind: "text"; readonly text: ServerText }>; readonly not_estimable?: undefined | { method [lib.es2015.symbol.wellknown.d.ts:toPrimitive]: () => never; method toJSON: () => never; method toLocaleString: () => never; method toString: () => never; method valueOf: () => never; readonly #entries: ReadonlyArray<readonly [ServerText, ServerText]> }; readonly reference?: ServerText | undefined; readonly rows?: ReadonlyArray<ServerNumber> | undefined; readonly subject?: ServerText | undefined }>; readonly proposals: ReadonlyArray<${PROPOSAL}>; readonly release: ServerText; readonly truncated: ServerNumber; readonly undeclared: ReadonlyArray<${UNDECLARED}> }`;

/** The open session of a dataset's state, and the state, boxed (`ReadAnswer<"dataset_state">`). */
const SESSION = "{ readonly base: ServerText; readonly draft: ServerText; readonly opened_by: ServerText; readonly session: ServerNumber }";
const STATE = `{ readonly dataset: ServerText; readonly labels: ReadonlyArray<{ readonly label: ServerNumber; readonly manifest: ServerText; readonly status: ServerText }>; readonly latest: ServerNumber | null; readonly session: null | ${SESSION} }`;

/** One side of a change of a draft, a tombstone of one, and a listing of a draft's changes, boxed
 * (`ReadAnswer<"session_changes">`, D465). */
const SIDE = `{ readonly entry?: undefined | { readonly at: ServerText; readonly by: ServerText; readonly evidence?: ServerText | undefined; readonly inferred?: undefined | { readonly value: ${VALUE} }; readonly status: ServerText }; readonly value: ${VALUE} }`;
const TOMBSTONE = `{ readonly inferred?: undefined | { readonly value: ${VALUE} }; readonly version: ServerNumber }`;
/** A change of a draft, in a listing or in a preview. */
const CHANGE = `{ readonly after?: undefined | ${SIDE}; readonly before?: undefined | ${SIDE}; readonly descriptor: ServerText; readonly happened: ServerText; readonly kind?: ServerText | undefined; readonly pointer: ServerText; readonly tombstone_after?: undefined | ${TOMBSTONE}; readonly tombstone_before?: undefined | ${TOMBSTONE}; readonly too_large?: ServerNumber | undefined }`;
const ON_OFF = "{ readonly off: ReadonlyArray<ServerText>; readonly on: ReadonlyArray<ServerText> }";
const DISCLOSURE = `{ readonly allow_row_ids: { readonly after: false | true; readonly before: false | true }; readonly counting: ReadonlyArray<ServerText>; readonly identifiers: ${ON_OFF}; readonly memberships: ${ON_OFF}; readonly min_cell_count: { readonly after: ServerNumber | null; readonly before: ServerNumber | null }; readonly read_out: ${ON_OFF}; readonly withheld: ${ON_OFF} }`;
/** A proposal that a draft holds, as a listing names it. */
const ACCEPTED = "{ readonly descriptor: ServerText; readonly id: ServerNumber; readonly pointer: ServerText }";
const LISTING = `{ readonly accepted: ReadonlyArray<${ACCEPTED}>; readonly base: ServerText; readonly cells?: ReadonlyArray<ServerText> | undefined; readonly changes: ReadonlyArray<${CHANGE}>; readonly dataset: ServerText; readonly disclosure?: undefined | ${DISCLOSURE}; readonly draft: ServerText; readonly next?: undefined | { readonly start: ServerNumber; readonly state: ServerText }; readonly other: false | true; readonly report: false | true; readonly session: ServerNumber; readonly state: ServerText; readonly statistics?: ReadonlyArray<ServerText> | undefined; readonly total: ServerNumber; readonly withdrawn: false | true }`;

/** What an accept would change of a draft, boxed (D466). */
const PREVIEW = `{ readonly accepted_again: ReadonlyArray<ServerNumber>; readonly changes: ReadonlyArray<${CHANGE}>; readonly content: ServerText; readonly dataset: ServerText; readonly disclosure: ${DISCLOSURE}; readonly draft: ServerText; readonly edits_content: ServerText; readonly no_longer_accepted: ReadonlyArray<ServerNumber>; readonly other_may_change: false | true; readonly proposal: ${PROPOSAL}; readonly rebuilds: ReadonlyArray<ServerText>; readonly report_may_change: false | true; readonly session: ServerNumber; readonly state: ServerText; readonly statistics: ReadonlyArray<ServerText> }`;

/** A descriptor as the list of what a draft holds names it, a part of that list, and one descriptor whole, boxed (D480). */
const HELD_DESCRIPTOR = "{ readonly descriptor: ServerText; readonly kind: ServerText; readonly label: ServerText }";
const HELD_LIST = `{ readonly dataset: ServerText; readonly descriptors: ReadonlyArray<${HELD_DESCRIPTOR}>; readonly draft: ServerText; readonly next?: ServerText | undefined; readonly session: ServerNumber; readonly total: ServerNumber }`;
const SHOWN_FIELD = `{ readonly held?: undefined | ${SIDE}; readonly pointer: ServerText; readonly tombstone?: undefined | ${TOMBSTONE} }`;
const DESCRIPTOR = `{ readonly columns?: ReadonlyArray<{ readonly name: ServerText }> | undefined; readonly dataset: ServerText; readonly descriptor: ServerText; readonly draft: ServerText; readonly fields: ReadonlyArray<${SHOWN_FIELD}>; readonly kind: ServerText; readonly named_by?: undefined | { readonly descriptors: ReadonlyArray<{ readonly descriptor: ServerText; readonly kind: ServerText; readonly label: ServerText }>; readonly more: false | true }; readonly session: ServerNumber }`;

/** What an edit of a draft would change, boxed (D471, D481). */
const EDIT_PREVIEW = `{ readonly accepted_again: ReadonlyArray<ServerNumber>; readonly changes: ReadonlyArray<${CHANGE}>; readonly dataset: ServerText; readonly disclosure: ${DISCLOSURE}; readonly draft: ServerText; readonly edits: ReadonlyArray<${VALUE}>; readonly edits_content: ServerText; readonly no_longer_accepted: ReadonlyArray<ServerNumber>; readonly other_may_change: false | true; readonly rebuilds: ReadonlyArray<ServerText>; readonly report_may_change: false | true; readonly session: ServerNumber; readonly state: ServerText; readonly statistics: ReadonlyArray<ServerText> }`;

/** What names a descriptor (`reads.ts`' `NamedDescriptor`, D481): an element of the list, of a queue or of what a draft changes. */
const NAMED = [HELD_DESCRIPTOR, QUEUE_FIELD, UNDECLARED, PROPOSAL, CHANGE, ACCEPTED].sort().join(" | ");

/** The roles of what a member of a draft holds in one of the two releases (`writes.ts`' `SideRole`). */
const SIDES = '"base-by" | "base-evidence" | "base-inferred" | "base-status" | "base-time" | "base-tombstone" | "base-tombstone-version" | "base-value"';
const DRAFT_SIDES = '"draft-by" | "draft-evidence" | "draft-inferred" | "draft-status" | "draft-time" | "draft-tombstone" | "draft-tombstone-version" | "draft-value"';
const NOW_SIDES = '"now-by" | "now-evidence" | "now-inferred" | "now-status" | "now-time" | "now-tombstone" | "now-tombstone-version" | "now-value"';
const AFTER_SIDES = '"after-by" | "after-evidence" | "after-inferred" | "after-status" | "after-time" | "after-tombstone" | "after-tombstone-version" | "after-value"';

/** What a person chose to import (`curator.ts`' `Importing`, D473): no answer gives any of it. */
const IMPORTING = "{ readonly dataset: string; readonly file: File; readonly name: null | string; readonly original: string }";

/** A text or a value that is shown whole (`text.tsx`'s `Whole`), as is the name an unlock records its writes as. */
const WHOLE = `{ readonly #shown: { readonly escaped: false | true; readonly kind: "json"; readonly long: false | true; readonly tree: { readonly items: ReadonlyArray<@src/api/text.tsx:JsonShown>; readonly kind: "list"; readonly rest: false | true } | { readonly kind: "false" } | { readonly kind: "map"; readonly members: ReadonlyArray<{ readonly key: ServerText; readonly value: @src/api/text.tsx:__type | null | { readonly items: ReadonlyArray<@src/api/text.tsx:JsonShown>; readonly kind: "list"; readonly rest: false | true } | { readonly kind: "false" } | { readonly kind: "null" } | { readonly kind: "number"; readonly number: ServerNumber } | { readonly kind: "text"; readonly text: ServerText } | { readonly kind: "true" } }>; readonly rest: false | true } | { readonly kind: "null" } | { readonly kind: "number"; readonly number: ServerNumber } | { readonly kind: "text"; readonly text: ServerText } | { readonly kind: "true" } } | { readonly escaped: false | true; readonly kind: "text"; readonly long: false | true; readonly text: ServerText }; readonly #size: { readonly points: number; readonly values: null | number } }`;

/** Its re-import (`curator.ts`' `Reimporting`, D475): the same, and the decoded node whose release it replaces. */
const REIMPORTING = `{ readonly dataset: string; readonly file: File; readonly name: string; readonly original: string; readonly replaces: ${NODE} }`;
/** A name that a re-import sent, as its fate keeps it (D475): the text, shown whole, and fixed words. */
const SENT_NAME = `{ readonly shown: ${WHOLE}; readonly untold: ReadonlyArray<"blank" | "edges" | "spelled"> }`;

/** What a re-import would replace, boxed (D475). */
const HELD_BY = "{ readonly status: ServerText | null; readonly value: ServerText | null }";
const REPLACES = `{ readonly allow_row_ids: false | true; readonly curated: ServerNumber; readonly dataset: ServerText; readonly importers: ReadonlyArray<ServerText>; readonly label: ServerNumber; readonly label_held: ${HELD_BY}; readonly min_cell_count: ServerNumber | null; readonly name: ServerText | null; readonly name_held: ${HELD_BY}; readonly release: ServerText; readonly tables: ReadonlyArray<{ readonly curated: ServerNumber; readonly id: ServerText; readonly kind: ServerText | null; readonly label: ServerText; readonly name: ServerText | null; readonly original_name: ServerText | null; readonly withheld: false | true }>; readonly tables_truncated?: ServerNumber | undefined }`;

/** The parts of a prepared write (`writes.ts`' `Group`, D464, D465). */
const GROUPS = `ReadonlyArray<{ readonly items: ReadonlyArray<{ readonly kind: "items"; readonly role: "entry"; readonly shown: @lib.es5.d.ts:ReadonlyArray } | { readonly kind: "number"; readonly role: ${AFTER_SIDES} | ${SIDES} | "count-after" | "count-before" | ${DRAFT_SIDES} | "held-again" | "held-count" | "label" | "latest" | ${NOW_SIDES} | "number" | "reopened" | "session"; readonly shown: ServerNumber } | { readonly kind: "size"; readonly role: "size"; readonly shown: { readonly size: number } } | { readonly kind: "whole"; readonly role: ${AFTER_SIDES} | "against" | "base" | ${SIDES} | "cells" | "chosen" | "column" | "content" | "dataset" | "descriptor" | "draft" | ${DRAFT_SIDES} | "edits-content" | "evidence" | "file-name" | "format" | "held-label" | "held-name" | "kind" | "manifest" | ${NOW_SIDES} | "opened-by" | "pointer" | "proposer" | "recorded-as" | "relationship" | "release-name" | "state" | "statistics" | "table" | "table-label" | "table-name" | "time" | "value"; readonly shown: ${WHOLE} } | { readonly kind: "word"; readonly role: ${AFTER_SIDES} | ${SIDES} | "cells" | "contradicts" | "count-after" | "count-before" | ${DRAFT_SIDES} | "effect" | "entry" | "evidence" | "happened" | "held-count" | "held-label" | "held-name" | "held-row-ids" | ${NOW_SIDES} | "other" | "pointer" | "release-name" | "removes" | "report" | "row-ids-after" | "row-ids-before" | "standing" | "statistics" | "table-name" | "table-withheld"; readonly shown: "accept-serves" | "accept-sides" | "accepts" | "accepts-nothing" | "added" | "allowed" | "asks-first" | "asserts" | "changed" | "confirms-field" | "confirms-whole" | "contradicts" | "count-moves" | "count-none" | "count-off" | "count-on" | "counted-otherwise" | "counts-again" | "curation" | "curation-given" | "curation-replaced" | "current" | "differs" | "edit-serves" | "edit-sides" | "edits" | "ends" | "erasure-by-key" | "erasure-loses" | "evidence-all-dropped" | "evidence-dropped" | "evidence-not-written" | "evidence-seen" | "file-kept" | "file-seen" | "file-stays" | "grain-stays" | "hides-same" | "holds-it" | "identifiers-off" | "identifiers-on" | "import-asks" | "import-brings" | "import-fills" | "import-follows" | "import-gives" | "import-goes" | "import-holds" | "import-keeps" | "import-label" | "import-out" | "import-replaces" | "import-returns" | "import-stays" | "import-stays-out" | "import-typed" | "import-withholds" | "import-yields" | "imports" | "joins-elsewhere" | "key-rows" | "key-unit" | "locks" | "maps" | "marks-accepted" | "marks-none" | "may-refuse" | "memberships-off" | "memberships-on" | "name-replaced" | "names-files" | "names-replaced" | "names-sheets" | "names-table" | "new-unit" | "no-counts" | "no-entry" | "no-evidence" | "no-limit" | "no-name" | "no-rebuilds" | "no-way-back" | "none" | "none-unsaid" | "not-allowed" | "not-there" | "not-undone" | "not-withheld" | "nothing-changes" | "opens" | "other-may" | "other-same" | "others-change" | "others-stale" | "others-stay" | "proposals-stay" | "proposals-wait" | "proposers-run" | "publish-count-off" | "publish-count-on" | "publish-may-refuse" | "publish-serves" | "publish-sides" | "publishes" | "read-out-off" | "read-out-on" | "readers" | "readers-see" | "rebuilds" | "rejection-final" | "removed" | "removes-descriptor" | "removes-field" | "removes-some" | "report-may" | "report-same" | "rest-goes" | "row-ids-off" | "row-ids-on" | "same" | "scope-elsewhere" | "search-loses" | "search-loses-all" | "search-reads" | "serves-new" | "sets-field" | "sets-key" | "sets-no-key" | "settings-stay" | "settles" | "settles-all" | "shows-unasked" | "stale" | "takes-over" | "the-descriptor" | "tombstone" | "typed-blank" | "typed-edges" | "typed-seen" | "typed-spelled" | "whole-descriptor" | "withheld" | "withheld-off" | "withheld-on" }>; readonly role: "accepted" | "accepting" | "change" | "changes" | "consequence" | "disclosure" | "edit" | "editing" | "effect" | "evidence" | "file" | "flags" | "names" | "others" | "proposal" | "release" | "replaced" | "replaced-tables" | "session" | "tables" | "typed" | "where" }>`;

/** The pinned inputs, derived from the real client's members: each a place (`root.member(#i)`,
 * the i-th parameter) and the exact shape it takes, with why the client takes it. A pin holds at
 * its place alone: the same type at another place is refused. */
export const PINS: Readonly<Record<string, Pin>> = {
  "operator.unlock(#2)": {
    shape: "AbortSignal | undefined",
    why: "the shell's cancel of an unlock: the client hands it to fetch and listens for its abort, and reads nothing of it",
  },
  "operator.subscribe(#0)": {
    shape: "() => void",
    why: "the shell's listener: the client calls it with nothing and ignores what it returns",
  },
  "operator.install(#0)": {
    shape: `{ readonly document: ${LISTENS}; readonly window: ${LISTENS} }`,
    why: "the page's addEventListener of the window and the document (D423): the client calls them with its own listeners",
  },
  "operator.previewEdit(#1)": { shape: NODE, why: "a decoded node, whose dataset, draft and descriptor are sent back by their origin (D425, D481)" },
  "operator.previewEdit(#2)": { shape: NODE, why: "a decoded node, a field of that descriptor, whose pointer is sent back by its origin (D481)" },
  "operator.previewWhole(#1)": { shape: NODE, why: "a decoded node, whose dataset, draft and descriptor are sent back by their origin (D486, D487)" },
  "operator.previewKey(#0)": { shape: NODE, why: "a decoded node, whose dataset, draft and descriptor are sent back by their origin (D489)" },
  "operator.previewKey(#1)": { shape: `ReadonlyArray<${NODE}> | null`, why: "decoded nodes, columns of that descriptor, whose names are sent back by their origin in this order, or null for no key (D489)" },
  "operator.previewText(#1)": { shape: NODE, why: "a decoded node, whose dataset, draft and descriptor are sent back by their origin; what is typed for it is a string, and no box is one (D483)" },
  "operator.change(#0)": { shape: NODE, why: "a decoded node, sent back by its origin (D425, D481)" },
  "operator.takeOver(#0)": { shape: NODE, why: "a decoded node, sent back by its origin (D425)" },
  "operator.rejectProposal(#0)": { shape: NODE, why: "a decoded node, sent back by its origin (D425)" },
  "operator.acceptProposal(#0)": { shape: NODE, why: "a decoded node, sent back by its origin (D425)" },
  "operator.open(#0)": { shape: NODE, why: "a decoded node, sent back by its origin (D425, D467)" },
  "operator.preview(#0)": { shape: NODE, why: "a decoded node, sent back by its origin (D425, D467)" },
  "operator.changes(#0)": { shape: NODE, why: "a decoded node, sent back by its origin (D425, D465)" },
  "operator.descriptors(#0)": { shape: NODE, why: "a decoded node, whose draft is sent back by its origin (D425, D480)" },
  "operator.descriptors(#1)": { shape: NODE, why: "a decoded node, a part of the list, whose next is sent back by its origin, or null for the first part (D480)" },
  "operator.descriptor(#0)": { shape: NODE, why: "a decoded node, whose draft is sent back by its origin (D425, D480)" },
  "operator.descriptor(#1)": { shape: NODE, why: "a decoded node, an element of the list, of a queue or of what a draft changes, whose descriptor's id is sent back by its origin (D480, D481)" },
  "operator.discard(#0)": { shape: NODE, why: "a decoded node, sent back by its origin (D425, D465)" },
  "operator.publish(#0)": { shape: NODE, why: "a decoded node, sent back by its origin (D425, D479)" },
  "operator.held(#0)": { shape: NODE, why: "a decoded node, known by its origin, whose session's number and draft are compared with those held: a boolean (D465)" },
  "operator.behind(#0)": { shape: NODE, why: "a decoded node, known by its origin alone, of which nothing is read: a boolean (D465)" },
  "operator.refuses(#0)": { shape: IMPORTING, why: "what a person chose (D473): the client reads the file's name and size, and says why it can not be imported" },
  "operator.reimporting(#0)": { shape: NODE, why: "a decoded node, what a re-import would replace: its dataset and its names are read from it and from nothing else (D425, D475)" },
  "operator.reimporting(#1)": { shape: "File", why: "the file a person chose (D475): as what `refuses` takes" },
  "operator.replaceable(#0)": { shape: NODE, why: "a decoded node, what a re-import would replace: why no file is offered over it is read from it and from nothing else (D425, D475)" },
  "operator.upload(#0)": { shape: `${IMPORTING} | ${REIMPORTING}`, why: "what a person chose (D473), with the decoded node of what it replaces where it is a re-import (D475): the file is the request's body, and its name leaves with the import alone" },
  "operator.importUploaded(#0)": { shape: NODE, why: "a decoded node, the upload's own answer: the upload's name is read from it and from nothing else (D425, D473)" },
  "operator.queueAt(#0)": { shape: NODE, why: "a decoded node, sent back by its origin (D425)" },
  "readDataset(#0)": { shape: "string & { readonly [src/api/text.tsx:datasetBrand]: true }", why: "a dataset's id as the page may ask for it: idOf's brand over a string the grammar read, which no box is (D426)" },
  "readReplaces(#0)": { shape: "string & { readonly [src/api/text.tsx:datasetBrand]: true }", why: "a dataset's id, as readDataset's (D475)" },
  "readQueue(#0)": { shape: "string & { readonly [src/api/text.tsx:datasetBrand]: true }", why: "a dataset's id, as readDataset's" },
  "readQueueAt(#0)": { shape: "{ readonly label: ServerNumber; readonly manifest: ServerText; readonly status: ServerText }", why: "a release of a dataset's state, boxed: the seam reads nothing of it, and asks the link which decoded node it was made from, null for any other value (D462)" },
  "readChanges(#0)": { shape: SESSION, why: "the open session of a dataset's state, boxed: as readQueueAt's release (D465)" },
  "readDescriptors(#0)": { shape: SESSION, why: "the open session of a dataset's state, boxed: as readChanges' (D480)" },
  "readDescriptors(#1)": { shape: `null | ${HELD_LIST}`, why: "the part of the list before the one asked for, boxed: as readQueueAt's release; null for the first (D480)" },
  "readDescriptor(#0)": { shape: SESSION, why: "the open session of a dataset's state, boxed: as readChanges' (D480)" },
  "readDescriptor(#1)": { shape: NAMED, why: "a descriptor of the list, or what names one in a queue or in what a draft changes, boxed: as readQueueAt's release (D480, D481)" },
  "readEdit(#1)": { shape: DESCRIPTOR, why: "a descriptor of a draft, boxed: as readQueueAt's release (D481)" },
  "readEdit(#2)": { shape: SHOWN_FIELD, why: "a field of that descriptor, boxed: as readQueueAt's release (D481)" },
  "readWhole(#1)": { shape: DESCRIPTOR, why: "a descriptor of a draft, boxed: as readEdit's (D486, D487)" },
  "readText(#1)": { shape: DESCRIPTOR, why: "a descriptor of a draft, boxed: as readEdit's (D483)" },
  "readKey(#0)": { shape: DESCRIPTOR, why: "a descriptor of a draft, boxed: as readEdit's (D489)" },
  "readKey(#1)": { shape: "ReadonlyArray<{ readonly name: ServerText }> | null", why: "columns of that descriptor, boxed: as readEdit's field; null for no key (D489)" },
  "heldAt(#0)": { shape: DESCRIPTOR, why: "a descriptor of a draft, boxed: one of its own fields is given back, boxed, told by its pointer among the code's own words (D483)" },
  "isStatement(#0)": { shape: DESCRIPTOR, why: "a descriptor of a draft, boxed: its kind is told among the code's own words, and a boolean is given (D486)" },
  "editsOf(#0)": { shape: DESCRIPTOR, why: "a descriptor of a draft, boxed: its kind is told among the code's own words, and two booleans are given (D481)" },
  "editsOf(#1)": { shape: SHOWN_FIELD, why: "a field of it, boxed: its pointer is told among the code's own words, and two booleans are given (D481)" },
  "editOf(#0)": { shape: EDIT_PREVIEW, why: "what an edit would change, boxed: the edit this seam asked about for that answer, null for any other value (D481)" },
  "fieldOf(#0)": { shape: "ServerText", why: "a field's pointer, boxed: compared with the code's own words by memberIn, which gives one of them or null (D481)" },
  "readPreview(#0)": { shape: PROPOSAL, why: "an open proposal of a queue, boxed: as readQueueAt's release (D467)" },
  "prepareOpen(#0)": { shape: STATE, why: "a dataset's state, boxed: as prepareTakeOver's, and its latest release's link must be the state's own (D467)" },
  "prepareAccept(#0)": { shape: PREVIEW, why: "what an accept would change, boxed: as the state, and its proposal's link must be the preview's own (D467)" },
  "prepareEdit(#0)": { shape: EDIT_PREVIEW, why: "what an edit would change, boxed: as the state, and the edit it is of is the one the read seam asked about (D481)" },
  "prepareImport(#0)": { shape: IMPORTING, why: "what a person chose (D473): copied, shown whole, and handed to the client as it was copied" },
  "prepareReimport(#0)": { shape: REPLACES, why: "what a re-import would replace, boxed: as the state, and its decoded node is asked for by the link (D475)" },
  "prepareReimport(#1)": { shape: "File", why: "the file a person chose (D475): handed to the client, and shown whole" },
  "refusesReimport(#0)": { shape: REPLACES, why: "what a re-import would replace, boxed: as prepareReimport's (D475)" },
  "nameOver(#0)": { shape: REPLACES, why: "what a re-import would replace, boxed: its own name, which the server gave, is shown (D475)" },
  "namesFor(#0)": { shape: REPLACES, why: "what a re-import would replace, boxed: as prepareReimport's (D475)" },
  "namesFor(#1)": { shape: "File", why: "the file a person chose (D475): as prepareReimport's, and nothing is sent" },
  "prepareTakeOver(#0)": { shape: STATE, why: "a dataset's state, boxed: the write seam reads its boxed members to hold them whole, and its session's link must be the state's own (D465)" },
  "prepareDiscard(#0)": { shape: LISTING, why: "a listing of a draft's changes, boxed: as the state (D465)" },
  "preparePublish(#0)": { shape: LISTING, why: "a listing of a draft's changes, boxed: as prepareDiscard's (D479)" },
  "changesNothing(#0)": { shape: LISTING, why: "a listing of a draft's changes, boxed: how many it lists is compared with none, and a boolean is given (D479)" },
  "prepareReject(#0)": { shape: QUEUE, why: "the queue's boxed answer: the write seam reads its boxed members to hold them whole, and asks the link which decoded node it was made from, null for any other value (D464)" },
  "prepareReject(#1)": { shape: PROPOSAL, why: "a proposal of that queue, boxed: as the queue, and the link's node of it must be one of the queue's own (D464)" },
  "sendPrepared(#0)": { shape: `{ readonly #groups: ${GROUPS}; readonly #request: { readonly about: { readonly descriptor: ServerText; readonly operation: "accept"; readonly proposal: ServerNumber; readonly session: ServerNumber } | { readonly descriptor: ServerText; readonly operation: "confirm" | "remove" | "remove_descriptor" | "set"; readonly pointer: ServerText | null; readonly session: ServerNumber } | { readonly descriptor: ServerText; readonly operation: "reject"; readonly proposal: ServerNumber } | { readonly draft: ServerText; readonly operation: "publish"; readonly session: ServerNumber } | { readonly operation: "discard" | "take_over"; readonly session: ServerNumber } | { readonly operation: "open" }; readonly dataset: ServerText; readonly importing?: undefined; readonly node: ${NODE}; readonly of: ${[LISTING, PREVIEW, EDIT_PREVIEW, PROPOSAL, SESSION, STATE].sort().join(" | ")} } | { readonly about: { readonly operation: "import_dataset" } | { readonly operation: "reimport"; readonly replaced: { readonly label: ServerNumber; readonly release: ServerText }; readonly sent: { readonly name: ${SENT_NAME}; readonly original: ${SENT_NAME} } }; readonly by: ${WHOLE}; readonly dataset: ServerText; readonly importing: ${IMPORTING} | ${REIMPORTING}; readonly of: File }; readonly #serial: number; readonly dataset: ServerText; readonly field: null | { readonly descriptor: ServerText; readonly pointer: ServerText | null }; readonly groups: ${GROUPS}; readonly operation: "accept" | "confirm" | "discard" | "import_dataset" | "open" | "publish" | "reimport" | "reject" | "remove" | "remove_descriptor" | "set" | "take_over"; readonly proposal: ServerNumber | null; readonly serial: number }`, why: "a prepared write (D464): a class with private fields that no other module can make, read by its own accessors" },
  "fates.subscribe(#0)": { shape: "() => void", why: "a component's listener (useSyncExternalStore's): the store calls it with nothing and ignores what it returns" },
  "fates.behind(#0)": { shape: [LISTING, PREVIEW, EDIT_PREVIEW, QUEUE, REPLACES, STATE, HELD_LIST, DESCRIPTOR].sort().join(" | "), why: "a boxed answer: the client is asked of its decoded node, by the link, null for any other value (D465)" },
  "fates.held(#0)": { shape: [LISTING, PREVIEW, EDIT_PREVIEW, DESCRIPTOR, SESSION].sort().join(" | "), why: "a session, a listing of its draft's changes, a descriptor of its draft, or a preview of an accept into it or of an edit of it, boxed: as behind's (D465, D481)" },
  "wordOf(#0)": { shape: "ServerText", why: "a boxed text: compared with the code's own words by memberIn, which gives one of them or null" },
  "createCurator(#0)": {
    shape: "{ readonly monotonic: () => number; readonly wall: () => number }",
    why: "the clocks, the page's or a test's: called, and read as numbers",
  },
  "createCurator(#1)": {
    shape: "{ readonly clear: (unknown) => void; readonly set: (() => void, number) => unknown }",
    why: "the timer, the page's setInterval and clearInterval or a test's: what set gives is handed back to clear, never read",
  },
};

/** The generic signatures the walk admits, by their place: each whole, as the checker prints it, and
 * walked at its constraints (`surface`). Any other generic is a problem. */
export const GENERICS: Readonly<Record<string, Pin>> = {
  wordOf: {
    shape: "<K extends OperatorVocabulary>(text: ServerText, vocabulary: K): WordOf<K> | null",
    why: "the operator screens' door to a closed word (D462): the name of a vocabulary gives the type of its words, literals of the code, and nothing else follows from it",
  },
};

/** The primitives an input may be: none can hold an object, so no box. */
const PRIMITIVE =
  ts.TypeFlags.String |
  ts.TypeFlags.Number |
  ts.TypeFlags.Boolean |
  ts.TypeFlags.BigInt |
  ts.TypeFlags.Null |
  ts.TypeFlags.Undefined |
  ts.TypeFlags.StringLiteral |
  ts.TypeFlags.NumberLiteral |
  ts.TypeFlags.BooleanLiteral |
  ts.TypeFlags.BigIntLiteral |
  ts.TypeFlags.EnumLiteral |
  ts.TypeFlags.Enum |
  ts.TypeFlags.TemplateLiteral;

/** Whether a type is a primitive of the allow-list, or a union of them. */
export function primitive(type: ts.Type): boolean {
  if (type.isUnion()) {
    return type.types.every(primitive);
  }
  return (type.flags & PRIMITIVE) !== 0 && (type.flags & ~PRIMITIVE) === 0;
}

/** Outputs that are leaves: nothing the caller is given through them takes anything. */
const LEAF = PRIMITIVE | ts.TypeFlags.Void | ts.TypeFlags.Never | ts.TypeFlags.ESSymbol | ts.TypeFlags.UniqueESSymbol;

/** How deep the output walk goes before it gives up (a problem): far beyond the client's own. */
const DEPTH = 24;

/** How many outputs one walk looks at before it gives up (a problem, never a crash: a walk that
 * went into library types, whose methods nest without end, once ran a test out of memory). Thirty
 * times what the brute force's thousand members need together (`Surface.visits`). */
export const BUDGET = 500_000;

/** Whether every declaration of a symbol is the default library's (a merged declaration of the
 * program's makes it not). */
function defaultLibrary(program: ts.Program, symbol: ts.Symbol | undefined): boolean {
  const declarations = symbol?.declarations ?? [];
  return declarations.length > 0 && declarations.every((declaration) => program.isSourceFileDefaultLibrary(declaration.getSourceFile()));
}

/** The default library's container a type is an instance of, by name (`Array`, `ReadonlyArray`,
 * `Promise`), or `undefined`. */
function container(program: ts.Program, type: ts.Type): string | undefined {
  if ((type.flags & ts.TypeFlags.Object) === 0 || ((type as ts.ObjectType).objectFlags & ts.ObjectFlags.Reference) === 0) {
    return undefined;
  }
  const symbol = (type as ts.TypeReference).target.getSymbol();
  const name = symbol?.getName();
  return name !== undefined && ["Array", "ReadonlyArray", "Promise"].includes(name) && defaultLibrary(program, symbol) ? name : undefined;
}

/** Whether a declaration carries `readonly`. */
function readonlyDeclaration(declaration: ts.Declaration): boolean {
  return (ts.getCombinedModifierFlags(declaration) & ts.ModifierFlags.Readonly) !== 0;
}

/** The type a caller can write to a member, or `undefined` if it is read-only: a property declared
 * `readonly` or a getter without a setter. A setter is written at its parameter's type; anything
 * else (a property without `readonly`, a method, a member without a declaration the walk can
 * read, such as a mapped type's) is written at its type. */
function writeType(checker: ts.TypeChecker, member: ts.Symbol): ts.Type | undefined {
  const declarations = member.declarations ?? [];
  const setter = declarations.find(ts.isSetAccessorDeclaration);
  if (setter !== undefined) {
    const [parameter] = setter.parameters;
    return parameter === undefined ? checker.getTypeOfSymbol(member) : checker.getTypeAtLocation(parameter);
  }
  if (declarations.length > 0 && declarations.every((declaration) => ts.isGetAccessorDeclaration(declaration))) {
    return undefined;
  }
  if (declarations.length > 0 && declarations.every((declaration) => (ts.isPropertySignature(declaration) || ts.isPropertyDeclaration(declaration)) && readonlyDeclaration(declaration))) {
    return undefined;
  }
  return checker.getTypeOfSymbol(member);
}

/** Whether a member is declared as a method (its shape says so: a method is writable). */
function isMethod(member: ts.Symbol): boolean {
  return (member.declarations ?? []).some((declaration) => ts.isMethodSignature(declaration) || ts.isMethodDeclaration(declaration));
}

/** Where a symbol is declared, as `file:name` (the file relative to the package, a default library's
 * by its base name): what a name printed by `shapeOf` is told apart by, never the checker's own
 * name, which for a unique symbol is `__@name@<id>`, an id of TypeScript's process-global counter
 * (round 2 of the seam's plan, S2). */
export function declarationOf(program: ts.Program, symbol: ts.Symbol | undefined): string {
  const declaration = symbol?.declarations?.[0];
  if (symbol === undefined || declaration === undefined) {
    return "?";
  }
  const file = declaration.getSourceFile();
  const where = program.isSourceFileDefaultLibrary(file) ? path.basename(file.fileName) : path.relative(WEB, file.fileName);
  const name = ts.getNameOfDeclaration(declaration);
  return `${where}:${name !== undefined && (ts.isIdentifier(name) || ts.isPrivateIdentifier(name)) ? name.text : symbol.getName()}`;
}

/** A member's name as `shapeOf` prints it: its own, or, for a key that is a unique symbol (a brand's,
 * `[Symbol.toPrimitive]`), the declaration of that symbol in brackets, `[file:name]`. */
export function memberName(program: ts.Program, checker: ts.TypeChecker, member: ts.Symbol): string {
  const declared = member.declarations?.[0];
  const name = declared === undefined ? undefined : ts.getNameOfDeclaration(declared);
  if (name !== undefined && ts.isComputedPropertyName(name)) {
    const key = checker.getSymbolAtLocation(name.expression);
    return `[${declarationOf(program, key !== undefined && (key.flags & ts.SymbolFlags.Alias) !== 0 ? checker.getAliasedSymbol(key) : key)}]`;
  }
  // A symbol-keyed member with no computed name to read (a mapped type's): the checker's name, whose
  // id is not stable, so it never equals a pin.
  return member.getName().startsWith("__@") ? `[?${member.getName()}]` : member.getName();
}

/** A tuple's elements as `shapeOf` prints them: each with its flag (`B?`, `...C[]`, `...V`), a
 * union or an intersection in parentheses where a flag stands beside it. */
function tupleElements(target: ts.TupleType, elements: readonly string[]): string[] {
  return elements.map((element, index) => {
    const flag = target.elementFlags[index] ?? ts.ElementFlags.Required;
    const one = flag !== ts.ElementFlags.Required && (element.includes(" | ") || element.includes(" & ")) ? `(${element})` : element;
    return (flag & ts.ElementFlags.Optional) !== 0 ? `${one}?` : (flag & ts.ElementFlags.Rest) !== 0 ? `...${one}[]` : (flag & ts.ElementFlags.Variadic) !== 0 ? `...${one}` : one;
  });
}

/** The exact shape of a type: its structure printed, the program's types expanded member by member
 * (names of parameters left out, members sorted), a library type by its name and type arguments,
 * and a box (`box.ts`'s `ServerNumber` and `ServerText`, whose members are private or throw) by its name. A key that is a
 * unique symbol is printed by its declaration (`memberName`), a tuple with its elements' flags
 * (`readonly [A, B?, ...C[]]`), and a type met again while it is printed as `@` and its declaration
 * (`declarationOf`: the program's types are named by their file, so that a same-named type of
 * another module differs). Kinds without a structure (a conditional type, an indexed one) are
 * printed as `?` and the checker's text, never equal to a pin. */
export function shapeOf(program: ts.Program, checker: ts.TypeChecker, type: ts.Type): string {
  const box = boxOf(program, checker);
  const textBox = boxOf(program, checker, "ServerText");
  const stack: ts.Type[] = [];
  const signature = (found: ts.Signature, kind: "" | "new "): string => {
    const parameters = found.getParameters().map((parameter) => {
      const declaration = parameter.valueDeclaration;
      const optional = declaration !== undefined && ts.isParameter(declaration) && (declaration.questionToken !== undefined || declaration.initializer !== undefined);
      const rest = declaration !== undefined && ts.isParameter(declaration) && declaration.dotDotDotToken !== undefined;
      return `${rest ? "..." : ""}${optional ? "?" : ""}${print(checker.getTypeOfSymbol(parameter))}`;
    });
    const self = found.thisParameter === undefined ? [] : [`this: ${print(checker.getTypeOfSymbol(found.thisParameter))}`];
    const generics = (found.typeParameters ?? []).map((parameter) => printedType(checker, parameter));
    return `${kind}${generics.length > 0 ? `<${generics.join(", ")}>` : ""}(${[...self, ...parameters].join(", ")}) => ${print(found.getReturnType())}`;
  };
  const print = (found: ts.Type): string => {
    if (stack.includes(found)) {
      const named = found.aliasSymbol ?? found.getSymbol();
      return named === undefined ? "@cycle" : `@${declarationOf(program, named)}`;
    }
    if (found === box) {
      return "ServerNumber";
    }
    if (found === textBox) {
      return "ServerText";
    }
    if (found.isUnion() || found.isIntersection()) {
      stack.push(found);
      const members = found.types.map(print).sort();
      stack.pop();
      return members.join(found.isUnion() ? " | " : " & ");
    }
    if ((found.flags & ts.TypeFlags.Object) === 0) {
      const text = printedType(checker, found);
      const plain = ts.TypeFlags.Any | ts.TypeFlags.Unknown | ts.TypeFlags.NonPrimitive | LEAF;
      return (found.flags & ~plain) === 0 ? text : `?${text}`;
    }
    const reference = ((found as ts.ObjectType).objectFlags & ts.ObjectFlags.Reference) !== 0 ? (found as ts.TypeReference) : undefined;
    stack.push(found);
    try {
      if (reference !== undefined && checker.isTupleType(found)) {
        const tuple = reference.target as ts.TupleType;
        return `${tuple.readonly ? "readonly " : ""}[${tupleElements(tuple, checker.getTypeArguments(reference).map(print)).join(", ")}]`;
      }
      const symbol = (reference?.target ?? found).getSymbol();
      if (defaultLibrary(program, symbol)) {
        const typeArguments = reference === undefined ? [] : checker.getTypeArguments(reference);
        return `${symbol?.getName() ?? "?"}${typeArguments.length > 0 ? `<${typeArguments.map(print).join(", ")}>` : ""}`;
      }
      const members = checker
        .getPropertiesOfType(found)
        .map((member) => {
          const optional = (member.flags & ts.SymbolFlags.Optional) !== 0 ? "?" : "";
          const kind = isMethod(member) ? "method " : writeType(checker, member) === undefined ? "readonly " : "";
          return `${kind}${memberName(program, checker, member)}${optional}: ${print(checker.getTypeOfSymbol(member))}`;
        })
        .sort();
      const indexes = checker.getIndexInfosOfType(found).map((info) => `${info.isReadonly ? "readonly " : ""}[${print(info.keyType)}]: ${print(info.type)}`);
      const calls = found.getCallSignatures().map((one) => signature(one, ""));
      const constructs = found.getConstructSignatures().map((one) => signature(one, "new "));
      if (members.length === 0 && indexes.length === 0 && constructs.length === 0 && calls.length === 1) {
        return calls[0] ?? "";
      }
      return `{ ${[...members, ...indexes, ...calls, ...constructs].join("; ")} }`;
    } finally {
      stack.pop();
    }
  };
  return print(type);
}

/** The client's roots: each value a root module exports, by its name, and `createCurator`. */
export const ROOT_MODULES = ["src/api/operator.ts", "src/api/oracle.ts", "src/api/reads.ts", "src/api/writes.ts"] as const;

/** The walk of the client's surface over a program: the problems, and what it looked at. */
export interface Surface {
  readonly problems: readonly Problem[];
  /** The places of every input the walk met, allowed or not. */
  readonly inputs: readonly string[];
  /** How many members the operator client has. */
  readonly members: number;
  /** The roots walked. */
  readonly roots: readonly string[];
  /** How many outputs the walk looked at (`BUDGET` bounds it). */
  readonly visits: number;
}

/** An export of a module of the program, its alias resolved. */
function exportsOf(program: ts.Program, checker: ts.TypeChecker, file: string): ts.Symbol[] {
  const source = program.getSourceFile(path.join(WEB, file));
  const module = source === undefined ? undefined : checker.getSymbolAtLocation(source);
  if (module === undefined) {
    throw new Error(`no module ${file}`);
  }
  return checker.getExportsOfModule(module).map((symbol) => ((symbol.flags & ts.SymbolFlags.Alias) !== 0 ? checker.getAliasedSymbol(symbol) : symbol));
}

/** A box's type, `box.ts`'s `ServerNumber`, `ServerText` or the generic `BoxedMap`. */
function boxOf(program: ts.Program, checker: ts.TypeChecker, name: "ServerNumber" | "ServerText" | "BoxedMap" = "ServerNumber"): ts.Type {
  const box = exportsOf(program, checker, "src/api/box.ts").find((symbol) => symbol.getName() === name);
  if (box === undefined) {
    throw new Error(`box.ts exports no ${name}`);
  }
  return checker.getDeclaredTypeOfSymbol(box);
}

/** The walk (module docstring). */
export function surface(program: ts.Program, checker: ts.TypeChecker, pins: Readonly<Record<string, Pin>> = PINS, budget: number = BUDGET, generics: Readonly<Record<string, Pin>> = GENERICS): Surface {
  const problems: Problem[] = [];
  const inputs: string[] = [];
  const met = new Set<string>();
  const boxType = boxOf(program, checker);
  const textType = boxOf(program, checker, "ServerText");
  const mapType = boxOf(program, checker, "BoxedMap");
  const problem = (at: string, why: string): void => {
    problems.push({ at, why });
  };
  const text = (type: ts.Type): string => printedType(checker, type);
  // The default library's `Function`, what `typeof r === "function"` narrows to.
  const callableFrom = ((): ts.Type | undefined => {
    const symbol = checker.resolveName("Function", undefined, ts.SymbolFlags.Type, false);
    return symbol === undefined ? undefined : checker.getDeclaredTypeOfSymbol(symbol);
  })();
  if (callableFrom === undefined) {
    throw new Error("the default library declares no Function");
  }

  const input = (type: ts.Type, at: string): void => {
    inputs.push(at);
    const pin = pins[at];
    if (pin !== undefined) {
      met.add(at);
      const shape = shapeOf(program, checker, type);
      if (shape !== pin.shape) {
        problem(at, `pinned to ${pin.shape}, takes ${shape}`);
      }
      return;
    }
    if (!primitive(type)) {
      problem(at, `takes ${text(type)}: neither a primitive nor pinned`);
    }
  };

  const signature = (found: ts.Signature, at: string, seen: readonly ts.Type[]): void => {
    if ((found.typeParameters?.length ?? 0) > 0) {
      const generic = generics[at];
      if (generic === undefined) {
        problem(at, "a generic signature");
      } else {
        met.add(at);
        // Pinned whole, by the checker's text, and walked at its constraints: what any caller's
        // instantiation is assignable to. A place without one stays what it is, and is refused below.
        const printed = printedSignature(checker, found);
        if (printed !== ordered(generic.shape)) {
          problem(at, `pinned to ${generic.shape}, is ${printed}`);
        }
        const bound = (type: ts.Type): ts.Type => checker.getBaseConstraintOfType(type) ?? type;
        found.getParameters().forEach((parameter, index) => {
          input(bound(checker.getTypeOfSymbol(parameter)), `${at}(#${String(index)})`);
        });
        output(bound(found.getReturnType()), `${at}()`, seen);
        return;
      }
    }
    if (found.thisParameter !== undefined) {
      input(checker.getTypeOfSymbol(found.thisParameter), `${at}(this)`);
    }
    found.getParameters().forEach((parameter, index) => {
      const declaration = parameter.valueDeclaration;
      const type = checker.getTypeOfSymbol(parameter);
      const place = `${at}(#${String(index)})`;
      if (declaration !== undefined && ts.isParameter(declaration) && declaration.dotDotDotToken !== undefined) {
        // A rest parameter's list is made by the call: what the caller gives are its elements.
        if (checker.isArrayType(type) || checker.isTupleType(type)) {
          checker.getTypeArguments(type as ts.TypeReference).forEach((element, position) => {
            input(element, `${place}[${String(position)}]`);
          });
          return;
        }
      }
      input(type, place);
    });
    output(found.getReturnType(), `${at}()`, seen);
  };

  let visits = 0;
  const output = (type: ts.Type, at: string, ancestors: readonly ts.Type[]): void => {
    visits += 1;
    if (visits > budget) {
      if (visits === budget + 1) {
        problem(at, "the walk exceeded its budget of outputs");
      }
      return;
    }
    // A type met again on its own path is walked already, up the path; a type met on another path
    // is walked again there, so that a member typed as another's (`Curator["takeOver"]`) is a
    // place of its own.
    if (ancestors.includes(type) || (type.flags & ~LEAF) === 0 || type === boxType || type === textType) {
      return;
    }
    const seen = [...ancestors, type];
    if (type.isUnion() || type.isIntersection()) {
      type.types.forEach((member) => {
        output(member, at, seen);
      });
      return;
    }
    if ((type.flags & ts.TypeFlags.Object) === 0) {
      problem(at, `gives ${text(type)}: an output the walk cannot see through`);
      return;
    }
    if (checker.isTupleType(type)) {
      const tuple = (type as ts.TypeReference).target as ts.TupleType;
      checker.getTypeArguments(type as ts.TypeReference).forEach((element, position) => {
        output(element, `${at}[${String(position)}]`, seen);
        if (!tuple.readonly) {
          input(element, `${at}[${String(position)}]=`);
        }
      });
      return;
    }
    if (seen.length > DEPTH) {
      problem(at, "an output nested deeper than the walk looks");
      return;
    }
    if (((type as ts.ObjectType).objectFlags & ts.ObjectFlags.Reference) !== 0 && (type as ts.TypeReference).target === mapType) {
      // A map of the walk's: frozen, its methods take nothing and throw, as the other boxes'; what
      // it holds is what the walk gave.
      checker.getTypeArguments(type as ts.TypeReference).forEach((element) => {
        output(element, `${at}{}`, seen);
      });
      return;
    }
    const kind = container(program, type);
    if (kind !== undefined) {
      const [element] = checker.getTypeArguments(type as ts.TypeReference);
      if (element !== undefined) {
        output(element, kind === "Promise" ? `${at}<>` : `${at}[]`, seen);
        if (kind === "Array") {
          input(element, `${at}[]=`);
        }
      }
      return;
    }
    if (["File"].includes(type.getSymbol()?.getName() ?? "") && defaultLibrary(program, type.getSymbol())) {
      // A chosen file (D473), which a prepared import holds in its private field: bytes and a name. No member of it is
      // the program's, so none is a way to the client.
      return;
    }
    if (defaultLibrary(program, (((type as ts.ObjectType).objectFlags & ts.ObjectFlags.Reference) !== 0 ? (type as ts.TypeReference).target : type).getSymbol())) {
      problem(at, `gives ${text(type)}: a library type the walk does not look into`);
      return;
    }
    // An object type a function is assignable to (`{}`, `NonNullable<unknown>`, `{ readonly length:
    // number }`, `{ readonly name: string }`, `{ readonly toString: () => string }`, `Record<never,
    // string>`) is one a caller narrows to a function by `typeof r === "function"` and calls with a
    // box: the very rule the compiler's narrowing applies (found by the brute force's output forms in
    // round 3 for `{}`, and for the class in round 4, S1b). The walk cannot see through it, so it is
    // refused (an object with a member a function lacks narrows to `never`, and is walked).
    if (checker.isTypeAssignableTo(callableFrom, type)) {
      problem(at, `gives ${text(type)}: an object type a function is assignable to, which a caller narrows to a function and calls with a box`);
      return;
    }
    for (const member of checker.getPropertiesOfType(type)) {
      const place = `${at}.${member.getName()}`;
      output(checker.getTypeOfSymbol(member), place, seen);
      const written = writeType(checker, member);
      if (written !== undefined) {
        input(written, `${place}=`);
      }
    }
    for (const info of checker.getIndexInfosOfType(type)) {
      const place = `${at}[${text(info.keyType)}]`;
      output(info.type, place, seen);
      if (!info.isReadonly) {
        input(info.type, `${place}=`);
      }
    }
    const calls = type.getCallSignatures();
    calls.forEach((found, index) => {
      signature(found, calls.length === 1 ? at : `${at}[${String(index)}]`, seen);
    });
    const constructs = type.getConstructSignatures();
    constructs.forEach((found, index) => {
      signature(found, `${at}.new${constructs.length === 1 ? "" : `[${String(index)}]`}`, seen);
    });
  };

  const roots: string[] = [];
  for (const file of ROOT_MODULES) {
    for (const symbol of exportsOf(program, checker, file)) {
      if ((symbol.flags & ts.SymbolFlags.Value) !== 0) {
        roots.push(symbol.getName());
        output(checker.getTypeOfSymbol(symbol), symbol.getName(), []);
      }
    }
  }
  // The client's maker: its parameters are inputs; what it gives is `operator`'s type, walked there
  // (anything else it gives is walked here).
  const maker = exportsOf(program, checker, "src/api/curator.ts").find((symbol) => symbol.getName() === "createCurator");
  const client = exportsOf(program, checker, "src/api/operator.ts").find((symbol) => symbol.getName() === "operator");
  if (maker === undefined || client === undefined) {
    throw new Error("no createCurator or no operator");
  }
  const clientType = checker.getTypeOfSymbol(client);
  roots.push("createCurator");
  const makerType = checker.getTypeOfSymbol(maker);
  output(makerType, "createCurator", [clientType]);
  if (makerType.getCallSignatures().some((found) => found.getReturnType() !== clientType)) {
    problem("createCurator()", "gives another type than operator's");
  }

  for (const at of [...Object.keys(pins), ...Object.keys(generics)]) {
    if (!met.has(at)) {
      problem(at, "a pin no input meets");
    }
  }
  const members = checker.getPropertiesOfType(clientType).length;
  return { problems, inputs, members, roots, visits };
}

/** The receivers no type declares, in the client's implementation: each `this` and `arguments` of
 * `src/api/curator.ts` and `src/api/operator.ts`, by file and line. */
export function receivers(program: ts.Program): string[] {
  const found: string[] = [];
  for (const file of ["src/api/curator.ts", "src/api/operator.ts"]) {
    const source = program.getSourceFile(path.join(WEB, file));
    if (source === undefined) {
      throw new Error(`no ${file}`);
    }
    const visit = (node: ts.Node): void => {
      if (node.kind === ts.SyntaxKind.ThisKeyword || node.kind === ts.SyntaxKind.ThisType || (ts.isIdentifier(node) && node.text === "arguments")) {
        found.push(`${file}:${String(source.getLineAndCharacterOfPosition(node.getStart(source)).line + 1)}`);
      }
      ts.forEachChild(node, visit);
    };
    visit(source);
  }
  return found;
}

/** The modules of `src/api/` that a file of the program outside it imports or re-exports, by
 * project-relative name: the client's entry points. */
export function entries(program: ts.Program, checker: ts.TypeChecker): string[] {
  const api = path.join(WEB, "src/api");
  const found = new Set<string>();
  for (const source of program.getSourceFiles()) {
    const relative = path.relative(WEB, source.fileName);
    if (relative.startsWith("..") || relative.startsWith("node_modules/") || source.fileName.startsWith(`${api}/`)) {
      continue;
    }
    const visit = (node: ts.Node): void => {
      const specifier =
        (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) && node.moduleSpecifier !== undefined
          ? node.moduleSpecifier
          : ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword
            ? node.arguments[0]
            : undefined;
      const target = specifier === undefined ? undefined : checker.getSymbolAtLocation(specifier)?.declarations?.[0]?.getSourceFile().fileName;
      if (target?.startsWith(`${api}/`) === true) {
        found.add(path.relative(WEB, target));
      }
      ts.forEachChild(node, visit);
    };
    visit(source);
  }
  return [...found].sort();
}
