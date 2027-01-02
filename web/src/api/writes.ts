/**
 * The operator screens' write seam (D464, D465, D467, D473, D475, D479, D481), beside `reads.ts`: what a write would do, made to be shown
 * whole before it is sent (`prepareReject`, `prepareOpen`, `prepareTakeOver`, `prepareDiscard`, `preparePublish`,
 * `prepareAccept`, `prepareEdit`, `prepareImport` and `prepareReimport`),
 * the one way to send it (`sendPrepared`), and what became of every write this tab sent (`fates`). Its importers
 * are named: the modules that offer a write (`src/operator/Reject.tsx`, `Open.tsx`, `Session.tsx`, `Publish.tsx`, `Accept.tsx`, `Edits.tsx`, `Import.tsx`, `Reimport.tsx`),
 * the one that confirms it (`Sure.tsx`) and the two that tell its fate (`Fate.tsx`, `LockedFate.tsx`), each of its
 * own names alone (a lint row, the import-graph test). It gives no client, no raw part of an answer and no
 * number's or text's own characters.
 *
 * **What a write shows.** A `Prepared` holds, in private fields, its request and its `groups`: every part of
 * what the write would do, the text and the values each a `Whole` (`text.tsx`), so that nothing of it is
 * cut. It is made here alone, from the nodes a read's walk made: a queue and a proposal of it, a dataset's
 * state and its session or its latest release, a listing of a draft's changes, or a preview of an accept or an edit
 * (`linkedOf`: a copy of one, or a proposal of another answer, is `node`). Where a part cannot be shown
 * whole, or all of a discard's, a publish's, an accept's or an edit's are more than one confirmation shows (`CHANGES_MAX`, `VALUES_MAX`,
 * `POINTS_MAX`), there is no `Prepared` but `not-offered`, with why. What this holds, exactly: no write is sent
 * but one whose groups were given to the component that can send it; `tests/unit/sure.test.tsx` holds that
 * component to show every item of every group before its button.
 *
 * **Sending.** One write at a time in the tab (`busy`, until the write's own end), a `Prepared` once and what
 * it is of once from one reading of it (`spent`; the client holds it too, by its era), and never
 * again by itself, but for D423's one resend after `CSRF_REQUIRED`.
 *
 * **What became of it** (`FateState`):
 * - `out`: sent, no answer yet; `slow` once 45 seconds have passed;
 * - `done`: the write's own status and answer, each of whose members that names the write is what was shown
 *   and sent (`verdict.ts`, which alone judges an answer: this module tells what it says);
 * - `refused`: a 4xx with refusals the walk reads: the server's own no (`verdict.ts` has the one 5xx that is one too);
 *   `asks`, of a re-import, where every one of them asks about something that an operator set (D475), and `unchanged`, where the
 *   file gives the release that is there;
 *   `gone` where one says that what was shown is not so any more (`GONE`: no such proposal open, another session or
 *   draft, or none; of an import, a dataset under the id that no list showed), and `withdrawn` of an import where that
 *   dataset's every release was withdrawn (D472, D474);
 * - `not-made`: refused before anything ran, for its token. Its own 401 and too many refused tokens lock the
 *   page, so that it is told after the lock;
 * - `unknown`: anything else, and a write that may have arrived twice (D477). It may have been made: nothing
 *   says it was not.
 *
 * **An import (D473)** is one write to the person and two requests: its file's upload and the import of what was
 * uploaded, both out as one. Its fate has a `phase`: `uploading`; `uploaded`, the upload's answer is in and the
 * import has not left; `importing`, set in the step that hands the import to `fetch`; and `changed`, of one that ended
 * since the browser no longer read the file it had sent, whose import did not leave. Nothing is imported before
 * `importing`, so what is told of an import that was lost or locked away in another phase is that nothing was imported,
 * and in that one that nothing is known. The phase is kept over a lock. This page sends nothing again by itself: each press
 * uploads its file anew. A `done` import holds the release its answer gave, which goes at a lock with every other box; so
 * does a `done` publish (D479), whose fate names from its start the manifest its release has if it is made. **A re-import
 * (D475)** is the same write over a dataset that is there; its fate names the release that it was to replace, and the two
 * names it sends. Its confirmation says besides what stays, what goes, when the server asks and what it does not ask about, each in
 * fixed words that `tests/core/operator/test_reimport_words.py` holds to the server.
 *
 * **Where that is kept.** In this module, not in a component, so that no navigation, new reading or lock
 * loses one. While the page is unlocked a fate holds the dataset's id and the proposal's number as the
 * server gave them (`fates.live`); at a lock both go (R97), with every other box, and what stays is the
 * operation's word and its state (`fates.past`), which outlives failed unlocks. A person dismisses a fate,
 * never one that is `out`; the store keeps every one of which nothing is known, and of the others the
 * latest. All of it ends with the document. Dismissing one changes no rule of sending.
 *
 * **What the client knows** is read through the same subscription, which tells after every write's end:
 * whether an answer was asked for before a write to its dataset ended (`fates.behind`), and whether this page
 * holds the session an answer shows (`fates.held`, D465). Of the list of datasets, which an import may have made
 * too short, the client cannot say it, since the dataset is in no node of it: `fates.imports` counts the imports that
 * have ended so (D474).
 */
import type { ServerNumber, ServerText } from "./box";
import type { Importing, ImportOutcome, NotImportable, NotReimportable, PublishOutcome, Reimporting, UploadOutcome, WriteOutcome } from "./curator";
import type { JsonOut } from "./json";
import { linkedOf } from "./link";
import { listsAll, movedOf } from "./numbers";
import { operator } from "./operator";
import { extensionOf, latestOf, nodesAt } from "./provenance";
import { type AskedEdit, editOf, fieldOf, isStatement, type OpenSession, type ReadAnswer, type ShownDescriptor, type ShownField, type WordOf, wordOf } from "./reads";
import { chosenText, idOf, isWhole, kindOf, sizeOf, listIn, textIn, untoldOf, type Whole, wholeJson, wholeText } from "./text";
import type { BoxedJson, BoxedRefusals } from "./typed";
import type { Published, RefusedWrite, Released, WriteOperation } from "./verdict";

export type { Published, Released, WriteOperation } from "./verdict";

type Queue = ReadAnswer<"queue">;
type Proposal = Queue["proposals"][number];
type State = ReadAnswer<"dataset_state">;
type Listing = ReadAnswer<"session_changes">;
type Preview = ReadAnswer<"accept_preview">;
type EditPreview = ReadAnswer<"edits_preview">;
/** What a draft holds: a part of the list, or one descriptor (D480). */
type Holding = ReadAnswer<"session_descriptors"> | ShownDescriptor;
type Replaces = ReadAnswer<"replaces">;
type Change = Listing["changes"][number];
type Side = NonNullable<Change["before"]>;
/** What one set of descriptors declares of disclosure and another does (D468): of a preview, or of a listing. */
type Hiding = Preview["disclosure"];

/** The bounds of what the confirmation of a discard, a publish, an accept or an edit shows (D465, D467, D479), over all its
 * groups together: the changes and the proposals accepted (of an accept and an edit, the tables and the other proposals; of an
 * accept and a publish, what `disclosure` names too), the values of its JSON values (each list and map counted), and the code points of its texts. Measured: at
 * each bound Chromium shows the slowest confirmation tried within four seconds; at twice the points,
 * right-to-left letters and escapes by turns took it over six. The other writes show one thing each, which
 * `text.tsx` bounds. */
export const CHANGES_MAX = 1_000;
export const VALUES_MAX = 32_768;
export const POINTS_MAX = 65_536;

// ---------------------------------------------------------------------------------------------
// What a write shows.

/** A fixed word of an item, which the screen says in words of its own. */
export type Word =
  | "current"
  | "stale"
  | "whole-descriptor"
  | "removes-field"
  | "removes-descriptor"
  | "contradicts"
  | "no-evidence"
  | "rejection-final"
  | "nothing-changes"
  | "the-descriptor"
  | "added"
  | "removed"
  | "changed"
  | "curation"
  | "tombstone"
  | "not-there"
  | "no-entry"
  | "none"
  | "differs"
  | "same"
  | "serves-new"
  | "file-seen"
  | "settings-stay"
  | "rest-goes"
  | "asks-first"
  | "shows-unasked"
  | "file-kept"
  | "proposals-wait"
  | "takes-over"
  | "ends"
  | "opens"
  | "readers"
  | "removes-some"
  | "curation-replaced"
  | "curation-given"
  | "holds-it"
  | "evidence-not-written"
  | "rebuilds"
  | "no-rebuilds"
  | "counts-again"
  | "no-counts"
  | "report-may"
  | "report-same"
  | "other-may"
  | "other-same"
  | "others-stale"
  | "others-stay"
  | "others-change"
  | "accepts"
  | "accepts-nothing"
  | "asserts"
  | "may-refuse"
  | "no-name"
  | "names-table"
  | "names-sheets"
  | "names-files"
  | "imports"
  | "readers-see"
  | "no-limit"
  | "file-stays"
  | "locks"
  | "publishes"
  | "marks-accepted"
  | "marks-none"
  | "not-undone"
  | "proposers-run"
  | "publish-may-refuse"
  | "confirms-field"
  | "edits"
  | "name-replaced"
  | "evidence-dropped"
  | "settles"
  | "maps"
  | "import-replaces"
  | "import-yields"
  | "import-holds"
  | "import-follows"
  | "import-label"
  | "import-keeps"
  | "import-withholds"
  | "import-returns"
  | "import-out"
  | "import-gives"
  | "search-loses"
  | "sets-field"
  | "typed-edges"
  | "typed-blank"
  | "typed-spelled"
  | "typed-seen"
  | "evidence-seen"
  | "import-typed"
  | "search-reads"
  | "confirms-whole"
  | "names-replaced"
  | "evidence-all-dropped"
  | "settles-all"
  | "joins-elsewhere"
  | "import-asks"
  | "import-fills"
  | "import-stays"
  | "import-goes"
  | "scope-elsewhere"
  | "erasure-loses"
  | "erasure-by-key"
  | "key-rows"
  | "key-unit"
  | "grain-stays"
  | "new-unit"
  | "sets-key"
  | "sets-no-key"
  | "none-unsaid"
  | "search-loses-all"
  | "proposals-stay"
  | "import-stays-out"
  | "import-brings"
  | "no-way-back"
  | "withheld"
  | "not-withheld"
  | HidingWord;

/** What is said of what is hidden before and after a write (`hidingItems`). */
type HidingWord =
  | "accept-sides"
  | "accept-serves"
  | "edit-sides"
  | "edit-serves"
  | "publish-sides"
  | "publish-serves"
  | "publish-count-on"
  | "publish-count-off"
  | "count-moves"
  | "count-off"
  | "count-on"
  | "count-none"
  | "row-ids-on"
  | "row-ids-off"
  | "allowed"
  | "not-allowed"
  | "withheld-off"
  | "withheld-on"
  | "identifiers-off"
  | "identifiers-on"
  | "memberships-off"
  | "memberships-on"
  | "read-out-on"
  | "read-out-off"
  | "counted-otherwise"
  | "hides-same";

/** What a change of a draft stands between, and what is said of a member in each: the release its session was
 * opened from and the draft, or the draft as it is now and as it would be once it is changed. */
type SideName = "base" | "draft" | "now" | "after";
type SideRole = `${SideName}-${"value" | "status" | "by" | "time" | "evidence" | "inferred" | "tombstone" | "tombstone-version"}`;

/** One thing to be shown: a text or a value whole, a number of the server's, or a fixed word. */
export type Item =
  | {
      readonly role:
        | "dataset"
        | "manifest"
        | "proposer"
        | "time"
        | "against"
        | "descriptor"
        | "pointer"
        | "value"
        | "evidence"
        | "recorded-as"
        | "opened-by"
        | "base"
        | "draft"
        | "kind"
        | "cells"
        | "statistics"
        | "table"
        | "column"
        | "relationship"
        | "content"
        | "edits-content"
        | "state"
        | "chosen"
        | "file-name"
        | "format"
        | "release-name"
        | "held-label"
        | "held-name"
        | "table-label"
        | "table-name"
        | SideRole;
      readonly kind: "whole";
      readonly shown: Whole;
    }
  | { readonly role: "label" | "latest" | "number" | "session" | "reopened" | "held-again" | "held-count" | "count-before" | "count-after" | SideRole; readonly kind: "number"; readonly shown: ServerNumber }
  | {
      readonly role: "standing" | "pointer" | "removes" | "contradicts" | "evidence" | "effect" | "happened" | "cells" | "statistics" | "report" | "other" | "entry" | "release-name" | "count-before" | "count-after" | "row-ids-before" | "row-ids-after" | "held-label" | "held-name" | "held-count" | "held-row-ids" | "table-name" | "table-withheld" | SideRole;
      readonly kind: "word";
      readonly shown: Word;
    }
  /** The size of the file of an import. */
  | { readonly role: "size"; readonly kind: "size"; readonly shown: { readonly size: number } }
  /** One of a list, a change or a proposal accepted: its own items. */
  | { readonly role: "entry"; readonly kind: "items"; readonly shown: readonly Item[] };

/** The items of one part of a write, in the order they are read. */
export interface Group {
  readonly role: "where" | "proposal" | "change" | "evidence" | "effect" | "session" | "changes" | "flags" | "accepted" | "release" | "accepting" | "edit" | "typed" | "editing" | "tables" | "disclosure" | "others" | "names" | "replaced" | "replaced-tables" | "file" | "consequence";
  readonly items: readonly Item[];
}

/** What a write is, and what of the server's its fate names beside the dataset: a rejection's or an accept's
 * proposal and the descriptor it is of, the descriptor and the field of an edit (D481; `null` where it is of all of them, D486, D487), and the draft a publish makes a release of, whose manifest is the release's (D479). */
export type About = NodeAbout | FileAbout;

/** A name that a re-import sent: the text, shown whole, and what its exact form does not tell of it (D483). */
export interface Sent {
  readonly shown: Whole;
  readonly untold: readonly ("edges" | "blank" | "spelled")[];
}

/** A re-import names the release that it is to replace, by its label and its manifest, and the two names it sends (D475). */
type FileAbout =
  | { readonly operation: "import_dataset" }
  | { readonly operation: "reimport"; readonly replaced: { readonly label: ServerNumber; readonly release: ServerText }; readonly sent: { readonly original: Sent; readonly name: Sent } };

/** A write that is of a node of an answer: every one but an import, a re-import included. */
type NodeWrite = Exclude<WriteOperation, FileAbout["operation"]>;
type NodeAbout =
  | { readonly operation: "open" }
  | { readonly operation: "reject"; readonly proposal: ServerNumber; readonly descriptor: ServerText }
  | { readonly operation: "accept"; readonly proposal: ServerNumber; readonly descriptor: ServerText; readonly session: ServerNumber }
  | { readonly operation: AskedEdit["op"]; readonly session: ServerNumber; readonly descriptor: ServerText; readonly pointer: ServerText | null }
  | { readonly operation: "take_over" | "discard"; readonly session: ServerNumber }
  | { readonly operation: "publish"; readonly draft: ServerText; readonly session: ServerNumber };

/** What a `Prepared` sends, and what its fate says of it: `of`, the boxed node it is of (a write is sent once
 * from one), and `node`, the decoded one the client is given. An import is of no answer: it is of its
 * file (each choice of one gives another), and `by`, the name the unlock it was shown in records it as, binds it to
 * that unlock, as its era binds every other write's node. */
type Writing =
  | { readonly about: NodeAbout; readonly dataset: ServerText; readonly of: Proposal | State | OpenSession | Listing | Preview | EditPreview; readonly node: JsonOut; readonly importing?: never }
  | { readonly about: FileAbout; readonly dataset: ServerText; readonly of: File; readonly importing: Importing | Reimporting; readonly by: Whole };

/** The words of a refused construction: fixed. */
export const FORGED_WRITE = "A write is prepared by this module alone (D464).";

const TOKEN: unique symbol = Symbol("aibi.prepared");

let make: (groups: readonly Group[], request: Writing) => Prepared;
let requestOf: (prepared: Prepared) => Writing;

/** How many writes were prepared: each one's serial number. */
let prepared = 0;

/** A write that can be sent, with all it would do. No module is given the class: its type alone is exported. */
class PreparedWrite {
  readonly #groups: readonly Group[];
  readonly #request: Writing;
  readonly #serial: number;

  private constructor(token: typeof TOKEN, groups: readonly Group[], request: Writing) {
    if (token !== TOKEN) {
      throw new TypeError(FORGED_WRITE);
    }
    prepared += 1;
    this.#groups = groups;
    this.#request = Object.freeze(request);
    this.#serial = prepared;
    Object.freeze(this);
  }

  static {
    make = (groups, request) => new PreparedWrite(TOKEN, groups, request);
    requestOf = (given) => given.#request;
  }

  /** Which write it is: what `Sure` is sent. */
  get operation(): WriteOperation {
    return this.#request.about.operation;
  }

  /** The dataset and, of a rejection or an accept, the proposal it is of, or, of an edit, the descriptor and the field, for the confirmation's heading: the
   * request's own, whatever is on the page beside it. */
  get dataset(): ServerText {
    return this.#request.dataset;
  }

  get proposal(): ServerNumber | null {
    const { about } = this.#request;
    return "proposal" in about ? about.proposal : null;
  }

  get field(): { readonly descriptor: ServerText; readonly pointer: ServerText | null } | null {
    const { about } = this.#request;
    return "pointer" in about ? about : null;
  }

  /** All of what must be shown. */
  get groups(): readonly Group[] {
    return this.#groups;
  }

  /** Its number among the writes this page prepared: the key of the component that confirms it, so that
   * another write put in its place starts unconfirmed. */
  get serial(): number {
    return this.#serial;
  }
}

Object.freeze(PreparedWrite.prototype);
Object.freeze(PreparedWrite);

export type Prepared = PreparedWrite;

/** Why each write is not offered: a part of it cannot be shown whole, or all of a discard, a publish or an accept is more
 * than one confirmation shows, or a listing has not as many changes as the server counts (`not-whole`); the
 * proposal is accepted in the open draft, where the server refuses both (`accepted`); one was sent from this
 * reading already (`spent`); the page holds no operator's name to record (`locked`); what it is of is not one
 * the walk made, or a proposal not one of the queue it was given with (`node`); the answer was asked for
 * before a write to its dataset ended, or one is out (`behind`); this page does not hold the session a
 * listing or a preview is of, at that draft (`not-held`); the server has more pages of the listing (`more`); the
 * dataset has no published release to open a session from (`no-release`); a session is open already
 * (`held-by`); or the server would refuse to publish the draft whatever is read again, since it is the release that
 * is published already (`no-change`) or one that was withdrawn (`withdrawn`, D468). Of an import, what the client would refuse of it (`NotImportable`, D473), that its
 * file was sent already, under any id (`spent`), or a name for the server that would not be the one its table gets
 * (`unlike`, D474); and of a re-import what the client says of the release that it would replace (`NotReimportable`, D475). */
interface Whys {
  readonly reimport: "spent" | "locked" | "unlike" | NotReimportable;
  readonly import_dataset: "not-whole" | "spent" | "locked" | "unlike" | NotImportable;
  readonly open: "not-whole" | "spent" | "locked" | "node" | "behind" | "no-release" | "held-by";
  readonly accept: "not-whole" | "accepted" | "spent" | "locked" | "node" | "behind" | "not-held";
  readonly confirm: "not-whole" | "spent" | "locked" | "node" | "behind" | "not-held";
  readonly remove: Whys["confirm"];
  readonly remove_descriptor: Whys["confirm"];
  readonly set: Whys["confirm"];
  readonly reject: "not-whole" | "accepted" | "spent" | "locked" | "node";
  readonly take_over: "not-whole" | "spent" | "locked" | "node" | "behind";
  readonly discard: "not-whole" | "spent" | "locked" | "node" | "behind" | "not-held" | "more";
  readonly publish: "not-whole" | "spent" | "locked" | "node" | "behind" | "not-held" | "more" | "withdrawn" | "no-change";
}

/** Why a write of one operation is not offered. */
export interface NotOffered<O extends WriteOperation = WriteOperation> {
  readonly kind: "not-offered";
  readonly why: Whys[O];
}

const notOffered = <Why extends Whys[WriteOperation]>(why: Why): { readonly kind: "not-offered"; readonly why: Why } => Object.freeze({ kind: "not-offered", why });

/** What a write was sent from, by its boxed nodes: a proposal, a state, a session, a listing, a preview; or
 * by the file that was chosen. */
const SENT = new WeakSet();

/** An item of a text or a value to be shown whole, or `null` where it cannot be. */
function item(role: Extract<Item, { readonly kind: "whole" }>["role"], shown: Whole | null): Item | null {
  return shown === null ? null : { role, kind: "whole", shown };
}

/** Items, each frozen, or `null` where one of them cannot be shown whole. */
function itemsOf(items: readonly (Item | null)[]): readonly Item[] | null {
  const whole = items.filter((one) => one !== null);
  return whole.length === items.length ? Object.freeze(whole.map((one) => Object.freeze(one))) : null;
}

/** One of a list, with its own items, or `null` where one of them cannot be shown whole. */
function entry(items: readonly (Item | null)[]): Item | null {
  const shown = itemsOf(items);
  return shown === null ? null : { role: "entry", kind: "items", shown };
}

/** What some items take of a confirmation's bounds. */
interface Taken {
  values: number;
  points: number;
}

/** Count items into `taken`: whether all of them are still within the bounds of one confirmation. */
function within(items: readonly Item[], taken: Taken): boolean {
  return items.every((one) => {
    if (one.kind === "whole") {
      const { values, points } = sizeOf(one.shown);
      taken.values += values ?? 0;
      taken.points += points;
    } else if (one.kind === "items") {
      return within(one.shown, taken);
    }
    return taken.values <= VALUES_MAX && taken.points <= POINTS_MAX;
  });
}

/** The groups, each frozen, or `null` where an item of one cannot be shown whole. */
function groupsOf(groups: readonly { readonly role: Group["role"]; readonly items: readonly (Item | null)[] }[]): readonly Group[] | null {
  const made: Group[] = [];
  for (const { role, items } of groups) {
    const whole = itemsOf(items);
    if (whole === null) {
      return null;
    }
    made.push(Object.freeze({ role, items: whole }));
  }
  return Object.freeze(made);
}

/** What a proposal says it would do: both members of one that contradicts itself (a removal that carries a
 * value). */
function changeOf(proposal: Proposal): readonly (Item | null)[] {
  const whole = isWhole(proposal.pointer);
  const removes: Item = { role: "removes", kind: "word", shown: whole ? "removes-descriptor" : "removes-field" };
  const value = item("value", wholeJson(proposal.value));
  return [
    item("descriptor", wholeText(proposal.descriptor)),
    whole ? { role: "pointer", kind: "word", shown: "whole-descriptor" } : item("pointer", wholeText(proposal.pointer)),
    ...(!proposal.remove ? [value] : proposal.value === null ? [removes] : [removes, value, { role: "contradicts", kind: "word", shown: "contradicts" } as const]),
  ];
}

/** What a proposal is, but what it proposes. */
function proposalItems(proposal: Proposal): readonly (Item | null)[] {
  return [
    { role: "number", kind: "number", shown: proposal.id },
    item("proposer", wholeText(proposal.proposer)),
    item("time", wholeText(proposal.at)),
    item("against", wholeText(proposal.release)),
    { role: "standing", kind: "word", shown: proposal.stale ? "stale" : "current" },
  ];
}

/** The evidence a proposal gives, or that it gives none. */
const evidenceItem = (proposal: Proposal): Item | null => (proposal.evidence === undefined ? { role: "evidence", kind: "word", shown: "no-evidence" } : item("evidence", wholeText(proposal.evidence)));

/** The rejection of an open proposal of a queue, with all it shows, or why it is not offered. Both are the
 * queue seam's own nodes (`readQueue`, `readQueueAt`): the queue names the dataset and the release. */
export function prepareReject(queue: Queue, proposal: Proposal): Prepared | NotOffered<"reject"> {
  const node = linkedOf(proposal);
  if (node === null || !nodesAt(linkedOf(queue), "proposals[]").some((one) => one === node)) {
    return notOffered("node");
  }
  if (proposal.accepted_in_draft) {
    return notOffered("accepted");
  }
  if (SENT.has(proposal)) {
    return notOffered("spent");
  }
  const name = operator.recordedAs();
  if (name === null) {
    return notOffered("locked");
  }
  const groups = groupsOf([
    {
      role: "where",
      items: [item("dataset", wholeText(queue.dataset)), { role: "label", kind: "number", shown: queue.label }, item("manifest", wholeText(queue.release))],
    },
    { role: "proposal", items: proposalItems(proposal) },
    { role: "change", items: changeOf(proposal) },
    { role: "evidence", items: [evidenceItem(proposal)] },
    {
      role: "effect",
      items: [{ role: "effect", kind: "word", shown: "rejection-final" }, { role: "effect", kind: "word", shown: "nothing-changes" }, item("recorded-as", name)],
    },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "reject", proposal: proposal.id, descriptor: proposal.descriptor }), dataset: queue.dataset, of: proposal, node });
}

/** A session, as every write to it says which it is, with what the answer the write is of says of it besides:
 * whose it is, and the release it was opened from. */
function sessionItems(dataset: ServerText, { session, base, draft, opened_by }: Pick<OpenSession, "session" | "draft"> & { readonly base?: ServerText; readonly opened_by?: ServerText }): readonly (Item | null)[] {
  return [
    item("dataset", wholeText(dataset)),
    { role: "session", kind: "number", shown: session },
    ...(opened_by === undefined ? [] : [item("opened-by", wholeText(opened_by))]),
    ...(base === undefined ? [] : [item("base", wholeText(base))]),
    item("draft", wholeText(draft)),
  ];
}

/** The opening of a session on a dataset, from the dataset's own state (`readDataset`), with all it shows, or
 * why it is not offered (D467): it is of the state's latest published release, which the request names. */
export function prepareOpen(state: State): Prepared | NotOffered<"open"> {
  const node = linkedOf(state);
  if (node === null) {
    return notOffered("node");
  }
  if (SENT.has(state)) {
    return notOffered("spent");
  }
  if (state.session !== null) {
    return notOffered("held-by");
  }
  if (fates.behind(state)) {
    return notOffered("behind");
  }
  const latest = latestOf(node);
  const release = state.labels.find((label) => latest !== null && linkedOf(label) === latest);
  if (release === undefined) {
    return notOffered("no-release");
  }
  const name = operator.recordedAs();
  if (name === null) {
    return notOffered("locked");
  }
  const groups = groupsOf([
    { role: "release", items: [item("dataset", wholeText(state.dataset)), { role: "latest", kind: "number", shown: release.label }, item("manifest", wholeText(release.manifest))] },
    {
      role: "consequence",
      items: [{ role: "effect", kind: "word", shown: "opens" }, { role: "effect", kind: "word", shown: "readers" }, item("recorded-as", name)],
    },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "open" }), dataset: state.dataset, of: state, node });
}

/** The take-over of the open session of a dataset, from the dataset's own state (`readDataset`), with all it
 * shows, or why it is not offered (D465). */
export function prepareTakeOver(state: State): Prepared | NotOffered<"take_over"> {
  const { session } = state;
  const node = linkedOf(session);
  if (session === null || node === null || !nodesAt(linkedOf(state), "session").some((one) => one === node)) {
    return notOffered("node");
  }
  if (SENT.has(session)) {
    return notOffered("spent");
  }
  if (fates.behind(state)) {
    return notOffered("behind");
  }
  const name = operator.recordedAs();
  if (name === null) {
    return notOffered("locked");
  }
  const groups = groupsOf([
    { role: "session", items: sessionItems(state.dataset, session) },
    { role: "consequence", items: [{ role: "effect", kind: "word", shown: "takes-over" }, item("recorded-as", name)] },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "take_over", session: session.session }), dataset: state.dataset, of: session, node });
}

/** A JSON value of a side of a change. */
const sideJson = (role: SideRole, value: BoxedJson): Item | null => item(role, wholeJson(value));

/** What a member of a descriptor holds in one of the two releases, value and curation entry. */
function sideItems(name: SideName, side: Side | undefined): readonly (Item | null)[] {
  if (side === undefined) {
    return [{ role: `${name}-value`, kind: "word", shown: "not-there" }];
  }
  const { value, entry: curated } = side;
  if (curated === undefined) {
    return [sideJson(`${name}-value`, value), { role: `${name}-status`, kind: "word", shown: "no-entry" }];
  }
  return [
    sideJson(`${name}-value`, value),
    item(`${name}-status`, wholeText(curated.status)),
    item(`${name}-by`, wholeText(curated.by)),
    item(`${name}-time`, wholeText(curated.at)),
    curated.evidence === undefined ? { role: `${name}-evidence`, kind: "word", shown: "no-evidence" } : item(`${name}-evidence`, wholeText(curated.evidence)),
    ...(curated.inferred === undefined ? [] : [sideJson(`${name}-inferred`, curated.inferred.value)]),
  ];
}

/** The tombstone of a member in one of the two releases, where it has one. */
function tombstoneItems(name: SideName, tombstone: Change["tombstone_before"]): readonly (Item | null)[] {
  return tombstone === undefined ? [] : [...(tombstone.inferred === undefined ? [] : [sideJson(`${name}-tombstone`, tombstone.inferred.value)]), { role: `${name}-tombstone-version`, kind: "number", shown: tombstone.version }];
}

/** The field a change or an accepted proposal is of, or that it is of the descriptor itself. */
const pointerItem = (pointer: ServerText): Item | null => (isWhole(pointer) ? { role: "pointer", kind: "word", shown: "the-descriptor" } : item("pointer", wholeText(pointer)));

/** What happens to a member, in a word: of what a change would write where the value stays, whether it
 * replaces a curation entry or gives one where there is none. */
function happenedOf(change: Change, to: SideName): Word | null {
  const happened = wordOf(change.happened, "DraftChange.happened");
  if (happened !== "curation" || to !== "after" || change.after?.entry === undefined) {
    return happened;
  }
  return change.before?.entry === undefined ? "curation-given" : "curation-replaced";
}

/** One change of a draft, all of it, `from` one side `to` the other, or `null` where the server did not send all
 * of it (`too_large`) or a part of it cannot be shown whole. */
function draftChange(change: Change, from: SideName, to: SideName): Item | null {
  const happened = happenedOf(change, to);
  if (change.too_large !== undefined || happened === null) {
    return null;
  }
  return entry([
    item("descriptor", wholeText(change.descriptor)),
    ...(change.kind === undefined ? [] : [item("kind", wholeText(change.kind))]),
    pointerItem(change.pointer),
    { role: "happened", kind: "word", shown: happened },
    // At the descriptor itself the server gives neither side: its members follow, each a change of its own.
    ...(isWhole(change.pointer) && change.before === undefined && change.after === undefined ? [] : [...sideItems(from, change.before), ...sideItems(to, change.after)]),
    ...tombstoneItems(from, change.tombstone_before),
    ...tombstoneItems(to, change.tombstone_after),
  ]);
}

/** The tables a flag of a listing names, or that there is none; `null` in it where the server did not send the
 * flag. */
function tableItems(role: "cells" | "statistics", tables: readonly ServerText[] | undefined): readonly (Item | null)[] {
  if (tables === undefined) {
    return [null];
  }
  return tables.length === 0 ? [{ role, kind: "word", shown: "none" }] : tables.map((table) => item(role, wholeText(table)));
}

/** A fixed sentence. */
const say = (shown: Word): Item => ({ role: "effect", kind: "word", shown });

/** The entries of a list, or that it has none. */
const listed = (entries: readonly (Item | null)[]): readonly (Item | null)[] => (entries.length === 0 ? [{ role: "entry", kind: "word", shown: "none" }] : entries);

/** What is sent from a listing of the changes of the draft this page holds, a discard or a publish: its node and the
 * name it is recorded as; or why neither can be. */
function endingOf(listing: Listing) {
  const node = linkedOf(listing);
  if (node === null) {
    return notOffered("node");
  }
  if (SENT.has(listing)) {
    return notOffered("spent");
  }
  const name = operator.recordedAs();
  if (name === null) {
    return notOffered("locked");
  }
  if (!fates.held(listing)) {
    return notOffered("not-held");
  }
  return fates.behind(listing) ? notOffered("behind") : ({ kind: "ending", node, name } as const);
}

/** What a draft holds against the release its session was opened from, as a listing says it, each part a group. */
const draftGroups = (listing: Listing) =>
  ({
    session: { role: "session", items: sessionItems(listing.dataset, listing) },
    changes: { role: "changes", items: listed(listing.changes.map((change) => draftChange(change, "base", "draft"))) },
    flags: {
      role: "flags",
      items: [
        ...tableItems("cells", listing.cells),
        ...tableItems("statistics", listing.statistics),
        { role: "report", kind: "word", shown: listing.report ? "differs" : "same" },
        { role: "other", kind: "word", shown: listing.other ? "differs" : "same" },
      ],
    },
    accepted: {
      role: "accepted",
      items: listed(listing.accepted.map((one) => entry([{ role: "number", kind: "number", shown: one.id }, item("descriptor", wholeText(one.descriptor)), pointerItem(one.pointer)]))),
    },
  }) as const;

/** The groups of a confirmation, or `null` where a part of them cannot be shown whole or all of them are more than
 * one confirmation shows. */
function boundedGroups(given: Parameters<typeof groupsOf>[0]): readonly Group[] | null {
  const groups = groupsOf(given);
  const taken: Taken = { values: 0, points: 0 };
  return groups?.every(({ items }) => within(items, taken)) === true ? groups : null;
}

/** The discard of the session this page holds, from a listing of all its draft changes (`readChanges`), with
 * all it shows, or why it is not offered (D465). */
export function prepareDiscard(listing: Listing): Prepared | NotOffered<"discard"> {
  const ending = endingOf(listing);
  if (ending.kind === "not-offered") {
    return ending;
  }
  if (listing.next !== undefined) {
    return notOffered("more");
  }
  if (!listsAll(listing) || listing.changes.length + listing.accepted.length > CHANGES_MAX) {
    return notOffered("not-whole");
  }
  const { session, changes, flags, accepted } = draftGroups(listing);
  const groups = boundedGroups([session, changes, flags, accepted, { role: "consequence", items: [{ role: "effect", kind: "word", shown: "ends" }, item("recorded-as", ending.name)] }]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "discard", session: listing.session }), dataset: listing.dataset, of: listing, node: ending.node });
}

/** The tables of a list, after the word that says what a change makes of them, or the word that there is
 * none. */
const tablesOf = (tables: readonly ServerText[], some: Word, none: Word): readonly (Item | null)[] => [
  { role: "effect", kind: "word", shown: tables.length === 0 ? none : some },
  ...tables.map((table) => item("table", wholeText(table))),
];

/** What is said of the two sides of a `disclosure`, by the write that has it: which they are, who is served by which, and
 * a count that is declared `on` one side alone, whose sentence says what else can bind there: of a draft the server's
 * floor and the latest release's count (D275), of a release the floor alone. */
type Sides = Readonly<Record<"sides" | "serves" | "on" | "off", HidingWord>>;
const ACCEPT_SIDES: Sides = { sides: "accept-sides", serves: "accept-serves", on: "count-on", off: "count-off" };
const EDIT_SIDES: Sides = { sides: "edit-sides", serves: "edit-serves", on: "count-on", off: "count-off" };
const PUBLISH_SIDES: Sides = { sides: "publish-sides", serves: "publish-serves", on: "publish-count-on", off: "publish-count-off" };

/** What a write changes of what is hidden (D468), `before` and `after` being the two sides that `sides` says, and
 * `serves` who is served by which: what may show more first, then what may show less, then the settings that stay. A
 * count that moves is among the first, whichever way it goes: a higher one pools the small counts otherwise, so
 * what a lower one hides may be shown. No sentence promises that something is hidden from every answer (D467), and
 * only where no setting moves and nothing is named is it said that nothing named could show what is hidden. The part
 * is of any answer that has a `disclosure`. */
function hidingItems({ min_cell_count: count, allow_row_ids: rows, withheld, identifiers, memberships, read_out: readOut, counting }: Hiding, { sides, serves, on, off }: Sides): readonly (Item | null)[] {
  const moved = movedOf(count);
  if (moved === null) {
    return [null];
  }
  const smallest = (role: "count-before" | "count-after", shown: ServerNumber | null): Item => (shown === null ? { role, kind: "word", shown: "none" } : { role, kind: "number", shown });
  const counts = [smallest("count-before", count.before), smallest("count-after", count.after)];
  const allowed = (["before", "after"] as const).map((side): Item => ({ role: `row-ids-${side}`, kind: "word", shown: rows[side] ? "allowed" : "not-allowed" }));
  const named = (word: HidingWord, role: "table" | "column" | "relationship" | "descriptor", ids: readonly ServerText[]): readonly (Item | null)[] => (ids.length === 0 ? [] : [say(word), ...ids.map((id) => item(role, wholeText(id)))]);
  const more = [
    ...(moved === "same" || moved === "none" ? [] : [say(moved === "moves" ? "count-moves" : { on, off }[moved]), ...counts]),
    ...(rows.after && !rows.before ? [say("row-ids-on"), ...allowed] : []),
    ...named("withheld-off", "table", withheld.off),
    ...named("identifiers-off", "column", identifiers.off),
    ...named("memberships-off", "relationship", memberships.off),
    ...named("read-out-on", "column", readOut.on),
    ...named("counted-otherwise", "descriptor", counting),
  ];
  const less = [
    ...(rows.before && !rows.after ? [say("row-ids-off"), ...allowed] : []),
    ...named("withheld-on", "table", withheld.on),
    ...named("identifiers-on", "column", identifiers.on),
    ...named("memberships-on", "relationship", memberships.on),
    ...named("read-out-off", "column", readOut.off),
  ];
  const stays = [...(moved === "same" || moved === "none" ? counts : []), ...(rows.before === rows.after ? allowed : [])];
  if (more.length + less.length === 0) {
    return [say(sides), say("hides-same"), ...stays];
  }
  return [say(sides), ...more, ...less, ...(moved === "none" ? [say("count-none")] : []), ...stays, say(serves)];
}

/** How many ids what a write changes of what is hidden names: entries of its confirmation. */
const hidingEntries = ({ withheld, identifiers, memberships, read_out: readOut, counting }: Hiding): number => [withheld, identifiers, memberships, readOut].reduce((sum, { on, off }) => sum + on.length + off.length, counting.length);

/** Whether a draft is the release its session was opened from: exactly where its first page lists no change and no flag
 * (D463). */
export const changesNothing = ({ changes, cells, statistics, report, other }: Listing): boolean => changes.length === 0 && cells?.length === 0 && statistics?.length === 0 && !report && !other;

/** The publish of the draft this page holds as the dataset's next release, from a listing of all its changes
 * (`readChanges`), with all it shows, or why it is not offered (D479). What it changes of what is hidden comes before the
 * changes themselves, among which a setting is one of a thousand. */
export function preparePublish(listing: Listing): Prepared | NotOffered<"publish"> {
  const ending = endingOf(listing);
  if (ending.kind === "not-offered") {
    return ending;
  }
  if (listing.withdrawn) {
    return notOffered("withdrawn");
  }
  if (listing.next !== undefined) {
    return notOffered("more");
  }
  if (changesNothing(listing)) {
    return notOffered("no-change");
  }
  const { disclosure } = listing;
  if (disclosure === undefined || !listsAll(listing) || listing.changes.length + listing.accepted.length + hidingEntries(disclosure) > CHANGES_MAX) {
    return notOffered("not-whole");
  }
  const { session, changes, flags, accepted } = draftGroups(listing);
  const groups = boundedGroups([
    session,
    { role: "disclosure", items: hidingItems(disclosure, PUBLISH_SIDES) },
    changes,
    flags,
    accepted,
    { role: "names", items: [item("state", wholeText(listing.state))] },
    {
      role: "consequence",
      items: [say("publishes"), say(listing.accepted.length === 0 ? "marks-none" : "marks-accepted"), say("others-stale"), say("proposers-run"), say("not-undone"), say("publish-may-refuse"), item("recorded-as", ending.name)],
    },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "publish", draft: listing.draft, session: listing.session }), dataset: listing.dataset, of: listing, node: ending.node });
}

/** Whether a change would write a curation entry that says `asserted` at a change. */
function asserts(change: Change): boolean {
  const entry = change.after?.entry;
  return entry !== undefined && wordOf(change.happened, "DraftChange.happened") !== "tombstone" && wordOf(entry.status, "DraftEntry.status") === "asserted";
}

/** What a change would do to the draft: the removals first, and said, since what goes is what a list of
 * what comes hides (D467); or that the draft holds all of it already. */
function acceptingItems(changes: readonly Change[]): readonly (Item | null)[] {
  if (changes.length === 0) {
    return [{ role: "effect", kind: "word", shown: "holds-it" }];
  }
  const removed = changes.filter((change) => wordOf(change.happened, "DraftChange.happened") === "removed");
  const others = changes.filter((change) => !removed.includes(change));
  const shown = [...removed, ...others].map((change) => draftChange(change, "now", "after"));
  return removed.length === 0 ? shown : [{ role: "effect", kind: "word", shown: "removes-some" }, ...shown];
}

/** What a change of the draft this page holds shows, whichever it is, from what it would change, the two sides of what is
 * hidden being `sides`; or why it is not offered. */
function changingOf(preview: Preview | EditPreview, sides: Sides) {
  const { changes, rebuilds, statistics, disclosure, no_longer_accepted: reopened, accepted_again: heldAgain } = preview;
  if (SENT.has(preview)) {
    return notOffered("spent");
  }
  const name = operator.recordedAs();
  if (name === null) {
    return notOffered("locked");
  }
  if (!fates.held(preview)) {
    return notOffered("not-held");
  }
  if (fates.behind(preview)) {
    return notOffered("behind");
  }
  if (changes.length + rebuilds.length + statistics.length + reopened.length + heldAgain.length + hidingEntries(disclosure) > CHANGES_MAX) {
    return notOffered("not-whole");
  }
  return {
    kind: "changing",
    name,
    session: { role: "session", items: sessionItems(preview.dataset, { session: preview.session, draft: preview.draft }) },
    disclosure: { role: "disclosure", items: hidingItems(disclosure, sides) },
    changing: acceptingItems(changes),
    tables: {
      role: "tables",
      items: [...tablesOf(rebuilds, "rebuilds", "no-rebuilds"), ...tablesOf(statistics, "counts-again", "no-counts"), say(preview.report_may_change ? "report-may" : "report-same"), say(preview.other_may_change ? "other-may" : "other-same")],
    },
    others: [
      say(reopened.length + heldAgain.length === 0 ? "others-stay" : "others-change"),
      ...reopened.map((id) => ({ role: "reopened", kind: "number", shown: id }) as const),
      ...heldAgain.map((id) => ({ role: "held-again", kind: "number", shown: id }) as const),
    ],
  } as const;
}

/** The accept of a proposal into the session this page holds, from what it would change (`readPreview`), with
 * all it shows, or why it is not offered (D467). */
export function prepareAccept(preview: Preview): Prepared | NotOffered<"accept"> {
  const node = linkedOf(preview);
  const { proposal } = preview;
  if (node === null || !nodesAt(node, "proposal").some((one) => one === linkedOf(proposal))) {
    return notOffered("node");
  }
  if (proposal.accepted_in_draft) {
    return notOffered("accepted");
  }
  const change = changingOf(preview, ACCEPT_SIDES);
  if (change.kind === "not-offered") {
    return change;
  }
  const { name, session, changing, tables, disclosure, others } = change;
  const groups = boundedGroups([
    session,
    { role: "proposal", items: proposalItems(proposal) },
    { role: "change", items: changeOf(proposal) },
    { role: "evidence", items: [evidenceItem(proposal), say("evidence-not-written")] },
    { role: "accepting", items: changing },
    tables,
    disclosure,
    { role: "others", items: others },
    { role: "names", items: [item("state", wholeText(preview.state)), item("content", wholeText(preview.content)), item("edits-content", wholeText(preview.edits_content))] },
    {
      role: "consequence",
      items: [say(preview.changes.length === 0 ? "accepts-nothing" : "accepts"), say("readers"), ...(preview.changes.some(asserts) ? [say("asserts")] : []), say("may-refuse"), item("recorded-as", name)],
    },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "accept", proposal: proposal.id, descriptor: proposal.descriptor, session: preview.session }), dataset: preview.dataset, of: preview, node });
}

/** The fields whose text the catalogue's search reads, by the kind (`removable-fields.json`'s `searched`). */
const WORDS_OF = ["/label", "/definition"] as const;
const SEARCHED: Readonly<Record<WordOf<"DraftDescriptorShown.kind">, readonly (string | null)[]>> = {
  dataset: [...WORDS_OF, "/fields/name", "/fields/description", "/fields/domain_tags"],
  table: [...WORDS_OF, "/fields/grain"],
  column: WORDS_OF,
  relationship: [],
  coverage: [],
  endpoint: ["/label"],
};

/** The fields, by the kind, that no public tool serves less by: the server's closed list, `curated.ALIKE` (D476), without a
 * provenance, which no edit has. A field that is not here is said to be asked for, as the server treats it. */
const HIDES_NOTHING: Readonly<Record<Exclude<WordOf<"DraftDescriptorShown.kind">, "dataset">, readonly (string | null)[]>> = {
  table: ["/label", "/definition", "/fields/grain", "/fields/maps_to", "/fields/time_origin"],
  column: ["/label", "/definition", "/fields/concepts", "/fields/completeness"],
  relationship: ["/label", "/definition"],
  coverage: ["/label", "/definition"],
  endpoint: ["/label", "/definition", "/fields/time_origin"],
};

/** Whether the last import gave any field of a descriptor. One that it did not is an operator's and is carried (D239), or was
 * given before and kept since over a source that gives none of it (D482). */
const wasGiven = ({ fields }: ShownDescriptor): boolean => fields.some(({ held }) => held?.entry?.inferred !== undefined);

/** Whether a re-import may take a relationship, a coverage or an endpoint that an import gave out without asking, once its
 * importer proposes it no more (D239, D482): no operator states what of it can hide anything; `all`, once all of it is stated. A
 * removal is no reason to ask. */
function mayGo(shown: ShownDescriptor, all: boolean): boolean {
  const kind = wordOf(shown.kind, "DraftDescriptorShown.kind");
  const words = kind === null || kind === "dataset" ? [] : HIDES_NOTHING[kind];
  const stated = ({ held }: ShownField): boolean => held !== undefined && (all || (held.entry !== undefined && wordOf(held.entry.status, "DraftEntry.status") === "asserted"));
  return !shown.fields.some((one) => stated(one) && !words.includes(fieldOf(one.pointer)));
}

/** What a re-import makes of a field that was confirmed or removed. It compares what the source gives now with what an import
 * gave last, which the entry holds (`inferred`): a value that no import gave is never replaced, and once it is removed nothing
 * keeps the source's out (D239, D240). What stands on any descriptor but the dataset is kept while the source gives the
 * same, and asked for once it does not, unless it can hide nothing (`HIDES_NOTHING`), as all can that the page
 * removes, which stays out (D482). Three fields have a
 * rule of their own: which packs a dataset uses is never the source's to say, a table that is withheld stays so (D451), and
 * how a file is read follows the file. A text that a person typed is compared as any (D483). The label and the definition of a
 * relationship, a coverage or an endpoint that an import gave can go with what they are of (`mayGo`, D486). */
function importWords({ op, shown }: AskedEdit, field: ReturnType<typeof fieldOf>, inferred: boolean): readonly Word[] {
  const kind = wordOf(shown.kind, "DraftDescriptorShown.kind");
  if (op === "remove") {
    return [inferred ? (kind === "dataset" ? "import-returns" : "import-out") : "import-gives"];
  }
  if (isStatement(shown) && wasGiven(shown)) {
    return [inferred ? "import-yields" : "import-stays", ...(mayGo(shown, false) ? (["import-goes"] as const) : [])];
  }
  if (!inferred || (kind === "dataset" && field === "/fields/packs")) {
    return ["import-keeps"];
  }
  if (kind === "table" && field === "/fields/withhold_under_k") {
    return ["import-withholds"];
  }
  if (kind !== "dataset") {
    const yields = kind !== null && HIDES_NOTHING[kind].includes(field);
    return [field === "/fields/source" ? "import-follows" : yields ? "import-yields" : "import-holds"];
  }
  const replaces = op === "set" ? "import-typed" : "import-replaces";
  return field === "/label" ? [replaces, "import-label"] : [replaces];
}

/** What a confirmation or a removal of a field does besides what the server says of the draft (D481): whether the
 * descriptor counts as settled by one field more, since an analysis asks of every entry of one that it uses whether
 * somebody stated it; what a confirmation writes over; what the catalogue and the packs make of the field; and what a
 * re-import can do to it. */
function editWords(asked: AskedEdit, pointer: ServerText): readonly Word[] {
  const { op, shown, field: of, evidence } = asked;
  const kind = wordOf(shown.kind, "DraftDescriptorShown.kind");
  const entry = of?.held?.entry;
  const status = entry === undefined ? null : wordOf(entry.status, "DraftEntry.status");
  const field = fieldOf(pointer);
  return [
    ...(op !== "remove" && status === "asserted" ? (["name-replaced"] as const) : []),
    ...(op !== "remove" && entry?.evidence !== undefined ? (["evidence-dropped"] as const) : []),
    ...(op === "set" && field !== KEY ? (["typed-seen"] as const) : []),
    ...(evidence ? (["evidence-seen"] as const) : []),
    ...(status === "imported_default" || status === "proposed" ? (["settles"] as const) : []),
    ...(op === "confirm" && field === "/fields/maps_to" ? (["maps"] as const) : []),
    ...(op === "set" && field === KEY ? (["erasure-by-key"] as const) : []),
    ...importWords(asked, field, (entry ?? of?.tombstone)?.inferred !== undefined),
    ...(op === "confirm" || kind === null || !SEARCHED[kind].includes(field) ? [] : ([op === "remove" ? "search-loses" : "search-reads"] as const)),
  ];
}

/** What a confirmation of every field of a descriptor does besides (D486): the same, each with the fields of which it is so. */
function wholeWords({ shown }: AskedEdit): readonly (Item | null)[] {
  const kind = wordOf(shown.kind, "DraftDescriptorShown.kind");
  const named = (word: Word, so: (entry: NonNullable<Side["entry"]>) => boolean): readonly (Item | null)[] => {
    const of = shown.fields.filter(({ held }) => held?.entry !== undefined && so(held.entry));
    return of.length === 0 ? [] : [say(word), ...of.map(({ pointer }) => pointerItem(pointer))];
  };
  const status = (entry: NonNullable<Side["entry"]>): string | null => wordOf(entry.status, "DraftEntry.status");
  const imports = !wasGiven(shown) ? (["import-keeps"] as const) : mayGo(shown, true) ? (["import-yields", "import-goes"] as const) : (["import-asks"] as const);
  return [
    ...named("names-replaced", (entry) => status(entry) === "asserted"),
    ...named("evidence-all-dropped", (entry) => entry.evidence !== undefined),
    ...named("settles-all", (entry) => status(entry) === "imported_default" || status(entry) === "proposed"),
    ...(shown.fields.some(({ pointer, held }) => held !== undefined && fieldOf(pointer) === "/fields/maps_to") ? [say("maps")] : []),
    ...(kind === "coverage" ? [say("joins-elsewhere")] : []),
    ...imports.map(say),
    say("import-fills"),
  ];
}

/** What the removal of a whole descriptor does besides (D487): what a list of its own members does not say of what else reads
 * it, by its kind, of the search, of the open proposals and of a re-import, and that this page has no way back. */
function removalWords({ shown }: AskedEdit): readonly Word[] {
  const kind = wordOf(shown.kind, "DraftDescriptorShown.kind");
  return [
    ...(kind === "relationship" ? (["scope-elsewhere", "erasure-loses"] as const) : kind === "coverage" ? (["none-unsaid"] as const) : (["search-loses-all"] as const)),
    wasGiven(shown) ? "import-stays-out" : "import-brings",
    "proposals-stay",
    "no-way-back",
  ];
}

/** The field that has a table's key. */
const KEY = "/fields/primary_key";

/** The field that says what one row of a table is. */
const GRAIN = "/fields/grain";

/** The setting that hides a table whole under a smallest count (D451). */
const WITHHELD = "/fields/withhold_under_k";

/** What each edit does to its field, or to the whole descriptor. */
const SAYS = { confirm: "confirms-field", remove: "removes-field", remove_descriptor: "removes-descriptor", set: "sets-field" } as const satisfies Readonly<Record<AskedEdit["op"], Word>>;

/** What a person typed, whole, as the server read it, with what its exact form does not tell (D483). */
const typedItems = (role: "value" | "evidence", text: ServerText): readonly (Item | null)[] => [item(role, wholeText(text)), ...untoldOf(text).map((word) => say(`typed-${word}`))];

/** The confirmation or the removal of one field of the draft this page holds, the confirmation of all of a descriptor (D486) or its removal (D487),
 * or a text or a table's key written into it (D483, D489), from what it would change (`readEdit`, `readWhole`, `readText`, `readKey`), with all it shows, or why it is not offered (D481). What was typed is shown from the
 * server's reading of the edit. What it changes of what is hidden stands first. */
export function prepareEdit(preview: EditPreview): Prepared | NotOffered<AskedEdit["op"]> {
  const node = linkedOf(preview);
  const asked = editOf(preview);
  // The client took the answer only as one of the edit that was asked for, member for member.
  const [read] = preview.edits;
  const whole = asked?.op === "remove_descriptor" || (asked?.op === "confirm" && asked.field === null);
  const pointer = asked?.field?.pointer ?? textIn(read, "pointer");
  if (node === null || asked === null || (pointer === null) !== whole) {
    return notOffered("node");
  }
  const { op, shown } = asked;
  const [value, evidence] = [textIn(read, "value"), textIn(read, "evidence")];
  // A key (D489): the columns as the server read them, `null` for none.
  const keyed = op === "set" && pointer !== null && fieldOf(pointer) === KEY;
  const key = keyed ? listIn(read, "value") : null;
  const heldOf = (at: string) => shown.fields.find((one) => fieldOf(one.pointer) === at)?.held;
  // Where the table has no key now, its columns and the categories of the tables that it leads to come within reach by its rows, which no
  // list of what is hidden names: but not where it stays withheld, and so counts nothing (D489). That it is a coverage table, or withheld by
  // the smallest count of a release, the words leave open, since this answer does not say it.
  const unit = key !== null && !Array.isArray(asked.field?.held?.value) && !(heldOf(WITHHELD)?.value === true && preview.disclosure.min_cell_count.after !== null);
  const change = changingOf(preview, EDIT_SIDES);
  if (change.kind === "not-offered") {
    return change;
  }
  const { name, session, changing, tables, disclosure, others } = change;
  const groups = boundedGroups([
    session,
    unit ? { ...disclosure, items: [...disclosure.items.slice(0, 1), say("new-unit"), ...disclosure.items.slice(1)] } : disclosure,
    { role: "edit", items: [item("descriptor", wholeText(shown.descriptor)), item("kind", wholeText(shown.kind)), pointer === null ? { role: "pointer", kind: "word", shown: "whole-descriptor" } : item("pointer", wholeText(pointer)), { role: "removes", kind: "word", shown: whole && op === "confirm" ? "confirms-whole" : !keyed ? SAYS[op] : key === null ? "sets-no-key" : "sets-key" }, ...(key === null ? [] : [item("value", wholeJson(key))])] },
    ...(value === null ? [] : [{ role: "typed", items: typedItems("value", value) } as const]),
    ...(evidence === null ? [] : [{ role: "evidence", items: typedItems("evidence", evidence) } as const]),
    { role: "editing", items: changing },
    tables,
    { role: "accepted", items: others },
    { role: "names", items: [item("state", wholeText(preview.state)), item("edits-content", wholeText(preview.edits_content))] },
    {
      role: "consequence",
      items: [say("edits"), ...(op === "remove_descriptor" ? removalWords(asked).map(say) : pointer === null ? wholeWords(asked) : editWords(asked, pointer).map(say)), ...(keyed ? [say("key-unit"), ...(heldOf(GRAIN) !== undefined ? [say("grain-stays")] : []), ...(key === null ? [] : [say("key-rows")])] : []), say("readers"), ...(preview.changes.some(asserts) ? [say("asserts")] : []), say("may-refuse"), item("recorded-as", name)],
    },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: op, session: preview.session, descriptor: shown.descriptor, pointer }), dataset: preview.dataset, of: preview, node });
}

/** What the names of an import's tables are, by the format the file is read as (D225): the file's own, its sheets', or
 * those of the files in it. */
const NAMES: Readonly<Partial<Record<string, Word>>> = Object.freeze({
  csv: "names-table",
  tsv: "names-table",
  txt: "names-table",
  parquet: "names-table",
  xlsx: "names-sheets",
  xlsm: "names-sheets",
  ods: "names-sheets",
  zip: "names-files",
});

/** Whether the server names the file's one table with this name, whole: it takes what follows the last slash, less its
 * last ending, and puts the upload's own ending after it. */
const keeps = (original: string, extension: string): boolean => original.endsWith(`.${extension}`) && original.length > extension.length + 1 && !original.includes("/");

/** The import of a file as a dataset's release, with all that is sent and what it makes public, or why it is not
 * offered (D473, D474). */
export function prepareImport({ dataset, file, original, name }: Importing): Prepared | NotOffered<"import_dataset"> {
  const importing: Importing = Object.freeze({ dataset, file, original, name });
  const refused = operator.refuses(importing);
  if (refused !== null) {
    return notOffered(refused);
  }
  if (SENT.has(file)) {
    return notOffered("spent");
  }
  const by = operator.recordedAs();
  if (by === null) {
    return notOffered("locked");
  }
  const extension = extensionOf(file.name) ?? "";
  if (!keeps(original, extension)) {
    return notOffered("unlike");
  }
  const names = NAMES[extension];
  const shown = chosenText(dataset);
  const groups = groupsOf([
    { role: "where", items: [item("dataset", wholeText(shown))] },
    {
      role: "file",
      items: [
        item("chosen", wholeText(chosenText(file.name))),
        { role: "size", kind: "size", shown: Object.freeze({ size: file.size }) },
        item("format", wholeText(chosenText(extension))),
        item("file-name", wholeText(chosenText(original))),
        names === undefined ? null : { role: "effect", kind: "word", shown: names },
        name === null ? { role: "release-name", kind: "word", shown: "no-name" } : item("release-name", wholeText(chosenText(name))),
      ],
    },
    {
      role: "consequence",
      items: [
        { role: "effect", kind: "word", shown: "imports" },
        { role: "effect", kind: "word", shown: "readers-see" },
        { role: "effect", kind: "word", shown: "no-limit" },
        { role: "effect", kind: "word", shown: "file-stays" },
        { role: "effect", kind: "word", shown: "locks" },
        item("recorded-as", by),
      ],
    },
  ]);
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "import_dataset" }), dataset: shown, of: file, importing, by });
}

/** A value of the release, or that there is none. */
const heldItem = (role: "held-label" | "held-name" | "table-name", value: ServerText | null): Item | null => (value === null ? { role, kind: "word", shown: "none" } : item(role, wholeText(value)));

/** A name that a re-import sends, to show; `null` where it cannot be shown whole. */
function sentAs(name: string): Sent | null {
  return toldWhole(chosenText(name));
}

/** A name whole, with what that form does not tell of it. */
function toldWhole(text: ServerText): Sent | null {
  const shown = wholeText(text);
  return shown === null ? null : Object.freeze({ shown, untold: untoldOf(text) });
}

/** The one name that keeps the dataset's label and name, for the command line (D475); `null` where there is none. */
export function nameOver({ name }: Replaces): Sent | null {
  return name === null ? null : toldWhole(name);
}

/** What a re-import does, in the order in which it is said (D475, R88a). */
const OVER = ["imports", "serves-new", "file-seen", "settings-stay", "rest-goes", "asks-first", "shows-unasked", "proposals-wait", "file-kept", "locks"] as const satisfies readonly Word[];

/** Why no file is re-imported from this page over the release that `replaces` shows, whatever the file (D475); `null` where
 * one can be. */
export function refusesReimport(replaces: Replaces): NotOffered<"reimport"> | null {
  const why = operator.replaceable(linkedOf(replaces));
  return why !== null ? notOffered(why) : replaces.tables.length > CHANGES_MAX ? notOffered("not-whole") : null;
}

/** The two names that a file's one table can get (D475), each to be shown whole: `kept`, the name by which the release's one table is
 * found again, and `own`, as the file is named for the server now, `original`, `null` where that cannot be shown; and whether the file's
 * name on the person's device is that table's already, so that there is nothing to choose. */
export interface FileNames {
  readonly same: boolean;
  readonly kept: Sent;
  readonly own: Sent | null;
}

/** Those names of a chosen file, or `null` where there is no such choice: the release has not exactly one table with a name, the
 * file is not one that names its table, or the server would not take that table's name for it. */
export function namesFor(replaces: Replaces, file: File, original: string): FileNames | null {
  const importing = operator.reimporting(linkedOf(replaces), file, null);
  const extension = extensionOf(file.name) ?? "";
  if (typeof importing === "string" || NAMES[extension] !== "names-table" || !keeps(importing.original, extension)) {
    return null;
  }
  const name = importing.original.slice(0, -extension.length - 1);
  const kept = sentAs(name);
  return kept === null ? null : Object.freeze({ same: file.name.slice(0, -extension.length - 1) === name, kept, own: sentAs(original) });
}

/** The import of a file as the release after the one that `replaces` shows, with all that is sent and all of what it
 * replaces, or why it is not offered (D475). `original` is the file's name for the server, `null` for the one table's that
 * is there and the file's ending. */
export function prepareReimport(replaces: Replaces, file: File, original: string | null): Prepared | NotOffered<"reimport"> {
  const importing = operator.reimporting(linkedOf(replaces), file, original);
  if (typeof importing === "string") {
    return notOffered(importing);
  }
  if (SENT.has(file)) {
    return notOffered("spent");
  }
  const by = operator.recordedAs();
  if (by === null) {
    return notOffered("locked");
  }
  const extension = extensionOf(file.name) ?? "";
  const names = NAMES[extension];
  if (names === undefined || (original === null && names !== "names-table")) {
    return notOffered("table");
  }
  if (!keeps(importing.original, extension)) {
    return notOffered("unlike");
  }
  if (replaces.tables.length > CHANGES_MAX) {
    return notOffered("not-whole");
  }
  const [asked, name] = [sentAs(importing.original), sentAs(importing.name)];
  if (asked === null || name === null) {
    return notOffered("not-whole");
  }
  const sent = Object.freeze({ original: asked, name });
  const groups = boundedGroups([
    { role: "where", items: [item("dataset", wholeText(replaces.dataset))] },
    {
      role: "replaced",
      items: [
        { role: "latest", kind: "number", shown: replaces.label },
        item("manifest", wholeText(replaces.release)),
        heldItem("held-label", replaces.label_held.value),
        heldItem("held-name", replaces.name_held.value),
        replaces.min_cell_count === null ? { role: "held-count", kind: "word", shown: "none" } : { role: "held-count", kind: "number", shown: replaces.min_cell_count },
        { role: "held-row-ids", kind: "word", shown: replaces.allow_row_ids ? "allowed" : "not-allowed" },
      ],
    },
    {
      role: "replaced-tables",
      items: replaces.tables.map((table) =>
        entry([item("table", wholeText(table.id)), item("table-label", wholeText(table.label)), heldItem("table-name", table.name), { role: "table-withheld", kind: "word", shown: table.withheld ? "withheld" : "not-withheld" }]),
      ),
    },
    {
      role: "file",
      items: [
        item("chosen", wholeText(chosenText(file.name))),
        { role: "size", kind: "size", shown: Object.freeze({ size: file.size }) },
        item("format", wholeText(chosenText(extension))),
        item("file-name", sent.original.shown),
        { role: "effect", kind: "word", shown: names },
        item("release-name", sent.name.shown),
      ],
    },
    { role: "consequence", items: [...OVER.map(say), item("recorded-as", by)] },
  ]);
  const replaced = Object.freeze({ label: replaces.label, release: replaces.release });
  return groups === null ? notOffered("not-whole") : make(groups, { about: Object.freeze({ operation: "reimport", replaced, sent }), dataset: replaces.dataset, of: file, importing, by });
}

// ---------------------------------------------------------------------------------------------
// What became of the writes.

/** How long without an answer a write is said to be `slow`: as long as a read waits (`load.ts`). */
export const SLOW_MS = 45_000;

/** How far an import has come (module docstring): its import leaves with `importing` and not before, and never where
 * the file `changed` while it was sent. */
export type Phase = "uploading" | "uploaded" | "changed" | "importing";

/** What became of a write (module docstring). An import's `phase` stands where nothing is known of the write yet or any
 * more; `asks` and `unchanged` of a `refused` re-import are as the module docstring has them; `published` is what a `done` import made, `released` what a `done` publish did, and `own` says of a `refused` one that the dataset was busy, and
 * that an import this page sent, of which nothing is known, may be why; `withdrawn`, of a `gone` one, that every release
 * of the dataset was withdrawn. `said` holds the refusals of an answer to an
 * import that does not say what became of it (`verdict.ts`). */
export type FateState =
  | { readonly kind: "out"; readonly slow: boolean; readonly phase?: Phase }
  | { readonly kind: "done"; readonly published?: Published; readonly released?: Released }
  | { readonly kind: "refused"; readonly status: number; readonly refusals: BoxedRefusals; readonly retryAfter: number | null; readonly gone: boolean; readonly withdrawn?: true; readonly asks?: true; readonly unchanged?: true; readonly own?: true }
  | { readonly kind: "not-made" }
  | { readonly kind: "unknown"; readonly phase?: Phase; readonly said?: RefusedWrite };

/** A write this tab sent, while the page is unlocked: what it was, and what became of it. */
export type Fate = About & {
  readonly id: number;
  readonly dataset: ServerText;
  readonly state: FateState;
};

/** A write sent before a lock: its operation and its state in one word, and nothing the server gave.
 * `gone`: refused, since what was shown was not so any more, `withdrawn`, an import for D472's reason, and `asks` and `unchanged`, a re-import for its own; `interrupted`: it was out at the lock, and
 * nothing is known of it; `unsent`: the lock came first. An import's `phase` says how far it had come (D473). */
export interface PastFate {
  readonly id: number;
  readonly operation: WriteOperation;
  readonly state: "done" | "refused" | "gone" | "withdrawn" | "asks" | "unchanged" | "not-made" | "unknown" | "interrupted" | "unsent";
  readonly phase?: Phase;
}

/** What became of the writes, as the screens read it. `behind`: whether an answer was asked for before the end
 * of a write to its dataset, or one is out, so that it may show what is so no longer; `held`: whether this page
 * holds the session an answer shows, at the draft it shows (both the client's own, D465); `imports`: how many imports
 * have ended since the page was loaded that may have made a dataset, or that met one (D474). */
export interface Fates {
  readonly subscribe: (listener: () => void) => () => void;
  readonly live: () => readonly Fate[];
  readonly past: () => readonly PastFate[];
  readonly behind: (answer: Queue | State | Replaces | Listing | Preview | EditPreview | Holding) => boolean;
  readonly held: (shown: OpenSession | Listing | Preview | EditPreview | ShownDescriptor) => boolean;
  readonly imports: () => number;
  readonly dismiss: (id: number) => void;
  /** Whether a lock dropped a text that a person had typed and that was not known to be in a draft (D483), until it is
   * dismissed. */
  readonly dropped: () => boolean;
  readonly dismissDropped: () => void;
}

/** Whether a form holds a typed text that is not known to be in a draft, as the form says (`keepsTyped`), and whether a lock
 * dropped one: never the text itself. */
let typing = false;
let dropped = false;

/** A form's word on whether it holds such a text now: the browser asks before the page is closed or loaded anew while it
 * does, and a lock, which drops the text with the form, is told of it. */
export function keepsTyped(now: boolean): void {
  typing = now;
}

window.addEventListener("beforeunload", (event) => {
  if (typing) {
    event.preventDefault();
  }
});

const NONE: readonly never[] = Object.freeze([]);

let live: readonly Fate[] = NONE;
let past: readonly PastFate[] = NONE;
let ids = 0;

/** The write that is out: its fate's id, until its own end. */
let out: number | null = null;

/** The imports that have ended with a release, with a dataset there already, its releases withdrawn or not, or with
 * nothing known (`fates.imports`). */
let imports = 0;

const listeners = new Set<() => void>();

function tell(): void {
  for (const listener of [...listeners]) {
    listener();
  }
}

/** The states of which nothing is known. */
const UNKNOWN: readonly string[] = ["unknown", "interrupted"];

/** Whether nothing is known of a write: every fate of one is kept until a person dismisses it. An import that was
 * never sent is no such write, whatever became of its upload. */
const doubtful = (state: string, phase: Phase | undefined): boolean => UNKNOWN.includes(state) && (phase === undefined || phase === "importing");

/** A fate's phase, where it has one. */
const phaseOf = (state: FateState): Phase | undefined => ("phase" in state ? state.phase : undefined);

/** The fates that stay once a write has ended or the page has locked, so that none is out, in the order their
 * writes were sent: each of which nothing is known, and the latest of the others. */
function kept<One>(all: readonly One[], isDoubtful: (one: One) => boolean): readonly One[] {
  const others = all.filter((one) => !isDoubtful(one));
  return Object.freeze(all.filter((one) => !others.includes(one) || one === others.at(-1)));
}

/** A fate's word once the page is locked. */
function pastOf(state: FateState): PastFate["state"] {
  if (state.kind === "out") {
    return "interrupted";
  }
  if (state.kind === "refused") {
    return state.withdrawn === true ? "withdrawn" : state.asks === true ? "asks" : state.unchanged === true ? "unchanged" : state.gone ? "gone" : "refused";
  }
  return state.kind;
}

/** A fate as it is kept over a lock. */
const pastFate = (id: number, operation: WriteOperation, word: PastFate["state"], phase: Phase | undefined): PastFate =>
  Object.freeze({ id, operation, state: word, ...(phase === undefined ? {} : { phase }) });

const keptPast = (all: readonly PastFate[]): readonly PastFate[] => kept(all, (one) => doubtful(one.state, one.phase));

/** What is left at a lock: of the fates a word and a state, and of every box this module held, nothing. */
function atLock(): void {
  if (!operator.view().locked || (live.length === 0 && !typing)) {
    return;
  }
  dropped ||= typing;
  typing = false;
  past = keptPast([...past, ...live.map(({ id, operation, state }) => pastFate(id, operation, pastOf(state), phaseOf(state)))]);
  live = NONE;
  tell();
}

operator.subscribe(atLock);

/** A write goes out: its fate, which `sendPrepared` tells once the client has the write. */
function begin({ about, dataset, importing }: Writing): Fate {
  ids += 1;
  const fate: Fate = Object.freeze({ ...about, id: ids, dataset, state: Object.freeze({ kind: "out", slow: false, ...(importing === undefined ? {} : { phase: "uploading" }) }) });
  out = fate.id;
  live = Object.freeze([...live, fate]);
  return fate;
}

/** A fate's new state, where it still stands. */
function state(id: number, next: FateState): void {
  live = Object.freeze(live.map((fate) => (fate.id === id ? Object.freeze({ ...fate, state: Object.freeze(next) }) : fate)));
}

/** A write's own end: what became of it, before or after a lock; `null`, nothing was sent. */
function end(fate: Fate, next: FateState | null): void {
  out = null;
  const { id } = fate;
  if (fate.operation === "import_dataset" && next !== null && (next.kind === "done" || (next.kind === "refused" && next.gone) || doubtful(next.kind, phaseOf(next)))) {
    imports += 1;
  }
  if (live.some((one) => one.id === id)) {
    if (next === null) {
      live = Object.freeze(live.filter((one) => one.id !== id));
    } else {
      state(id, next);
      live = kept(live, (one) => doubtful(one.state.kind, phaseOf(one.state)));
    }
  } else {
    // Locked while it was out. An answer that came in time says more than the lock did, and so does an import that
    // is known not to have left.
    past = keptPast(past.map((one) => (one.id === id ? later(one, next) : one)));
  }
  tell();
}

/** What a write's end says of a fate that a lock has passed over. */
function later(one: PastFate, next: FateState | null): PastFate {
  if (next === null) {
    return pastFate(one.id, one.operation, "unsent", undefined);
  }
  if (next.kind === "unknown") {
    return next.phase === undefined ? one : pastFate(one.id, one.operation, one.state, next.phase);
  }
  return pastFate(one.id, one.operation, pastOf(next), undefined);
}

export const fates: Fates = Object.freeze({
  subscribe(listener: () => void) {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  },
  live: () => live,
  past: () => past,
  behind: (answer: Queue | State | Replaces | Listing | Preview | EditPreview | Holding) => operator.behind(linkedOf(answer)),
  held: (shown: OpenSession | Listing | Preview | EditPreview | ShownDescriptor) => operator.held(linkedOf(shown)),
  imports: () => imports,
  dismiss(id: number) {
    if (id === out) {
      return;
    }
    live = Object.freeze(live.filter((fate) => fate.id !== id));
    past = Object.freeze(past.filter((fate) => fate.id !== id));
    tell();
  },
  dropped: () => dropped,
  dismissDropped() {
    dropped = false;
    tell();
  },
});

// ---------------------------------------------------------------------------------------------
// Sending.

/** Whether a write was sent, and then whether the server said that it was made, or why not: another is still out (`busy`), it was sent already (`spent`), the
 * page is locked, or the client refused its node (`refused`). What became of a sent one is its fate's. */
export type Sending = { readonly kind: "sent"; readonly made: boolean } | { readonly kind: "unsent"; readonly why: "busy" | "spent" | "locked" | "refused" };

const unsent = (why: Extract<Sending, { readonly kind: "unsent" }>["why"]): Sending => Object.freeze({ kind: "unsent", why });

/** The refusals of each write that say that what it was of, as it was shown, is not so any more: no such
 * proposal open; the session, its draft or its changes, what the proposal proposes or the latest release no
 * longer the ones shown, or no session open; a dataset that has a release, or had some, where an import would have made its first. */
const GONE = {
  import_dataset: ["DATASET_EXISTS", "PROTECTION_LOST"],
  reimport: ["CONFLICT", "UNKNOWN_DATASET", "UNKNOWN_RELEASE"],
  reject: ["UNKNOWN_PROPOSAL"],
  open: ["CONFLICT"],
  accept: ["CONFLICT", "NO_SESSION", "UNKNOWN_PROPOSAL"],
  confirm: ["CONFLICT", "NO_SESSION"],
  remove: ["CONFLICT", "NO_SESSION"],
  remove_descriptor: ["CONFLICT", "NO_SESSION"],
  set: ["CONFLICT", "NO_SESSION"],
  take_over: ["CONFLICT", "NO_SESSION"],
  discard: ["CONFLICT", "NO_SESSION"],
  publish: ["CONFLICT", "NO_SESSION"],
} as const satisfies Readonly<Record<WriteOperation, readonly string[]>>;

/** Whether a refusal of these is one of `codes`. */
const refusedFor = (refusals: BoxedRefusals, codes: readonly (string | null)[]): boolean => refusals.some((refusal) => codes.includes(kindOf(refusal.code, "RefusalCode")));

/** The refusals of a re-import that ask what is to become of something that an operator set (D475): this page gives no
 * answer, so each says that nothing was published and that the same can be asked and answered at the command line. */
const ASKS: readonly (string | null)[] = ["CURATION_MOVED", "PROTECTION_LOST"];

/** Whether an import of a dataset, its first or a later one, is one of which nothing is known: a fate of these alone has a
 * phase. After a lock no fate names a dataset (R97), so any may be of this one. */
function doubted(dataset: ServerText): boolean {
  return (
    live.some((one) => phaseOf(one.state) === "importing" && one.state.kind === "unknown" && idOf(one.dataset) === idOf(dataset)) ||
    past.some((one) => one.phase === "importing")
  );
}

/** What a write ended with; a file that changed is an import's phase. */
type Ended = WriteOutcome | Exclude<UploadOutcome, { readonly kind: "changed" }> | ImportOutcome | PublishOutcome;

/** What the client's outcome makes of a write's fate; `null`, nothing was sent. `phase`: how far an import had come. */
function fateOf({ about: { operation }, dataset }: Writing, outcome: Ended, phase?: Phase): FateState | null {
  switch (outcome.kind) {
    case "unsent":
      return null;
    case "refused": {
      const own = phase !== undefined && refusedFor(outcome.refusals, ["DATASET_BUSY"]) && doubted(dataset);
      // An import loses nothing but what withdrawn releases declared: this code of one says no more (D472).
      const withdrawn = operation === "import_dataset" && refusedFor(outcome.refusals, ["PROTECTION_LOST"]);
      const asks = operation === "reimport" && outcome.refusals.every((refusal) => ASKS.includes(kindOf(refusal.code, "RefusalCode")));
      const unchanged = operation === "reimport" && refusedFor(outcome.refusals, ["NO_CHANGE"]);
      return { ...outcome, gone: refusedFor(outcome.refusals, GONE[operation]), ...(withdrawn ? { withdrawn } : {}), ...(asks ? { asks } : {}), ...(unchanged ? { unchanged } : {}), ...(own ? { own } : {}) };
    }
    case "unknown":
      return { kind: "unknown", ...(phase === undefined ? {} : { phase }), ...(outcome.said === undefined ? {} : { said: outcome.said }) };
    case "done":
      return { kind: "done", ...("published" in outcome ? { published: outcome.published } : {}), ...("released" in outcome ? { released: outcome.released } : {}) };
    case "not-made":
      return { kind: "not-made" };
  }
}

/** The client's own flow of each write but an import, given the node the write is of. */
function flow(operation: NodeWrite, node: JsonOut): Promise<WriteOutcome | PublishOutcome> {
  switch (operation) {
    case "reject":
      return operator.rejectProposal(node);
    case "open":
      return operator.open(node);
    case "accept":
      return operator.acceptProposal(node);
    case "confirm":
    case "remove":
    case "remove_descriptor":
    case "set":
      return operator.change(node);
    case "take_over":
      return operator.takeOver(node);
    case "discard":
      return operator.discard(node);
    case "publish":
      return operator.publish(node);
  }
}

/** What an import's two requests came to: the outcome that ended it and how far it had come then. `reach` is told of
 * each step as it is taken: `importing` in the step in which the client was given the import, so that no lock comes
 * between the two. */
async function imported(importing: Importing | Reimporting, reach: (phase: Phase) => void): Promise<{ readonly outcome: Ended; readonly phase: Phase }> {
  const uploaded = await operator.upload(importing);
  if (uploaded.kind === "changed") {
    return { outcome: { kind: "unknown" }, phase: "changed" };
  }
  if (uploaded.kind !== "done") {
    return { outcome: uploaded, phase: "uploading" };
  }
  reach("uploaded");
  const sending = operator.importUploaded(uploaded.uploaded);
  reach("importing");
  const outcome = await sending;
  // The file went and its import did not: the page locked between the two.
  return outcome.kind === "unsent" ? { outcome: { kind: "unknown" }, phase: "uploaded" } : { outcome, phase: "importing" };
}

/** Send a write that was prepared, once: `Sure.tsx`'s alone. It ends with the write's own end, an import's with
 * its import's or with the upload that failed, and its fate is told from the moment it goes out. */
export async function sendPrepared(given: Prepared): Promise<Sending> {
  const request = requestOf(given);
  if (out !== null) {
    return unsent("busy");
  }
  if (operator.view().locked) {
    return unsent("locked");
  }
  if (SENT.has(request.of)) {
    return unsent("spent");
  }
  // Prepared in an unlock that has ended: its confirmation named who that was.
  if (request.importing !== undefined && operator.recordedAs() !== request.by) {
    return unsent("refused");
  }
  SENT.add(request.of);
  const fate = begin(request);
  let phase = phaseOf(fate.state);
  const waiting = (): ReturnType<typeof setTimeout> => {
    const at = phase;
    return setTimeout(() => {
      state(fate.id, { kind: "out", slow: true, ...(at === undefined ? {} : { phase: at }) });
      tell();
    }, SLOW_MS);
  };
  let slow = waiting();
  const reach = (next: Phase): void => {
    phase = next;
    clearTimeout(slow);
    slow = waiting();
    state(fate.id, { kind: "out", slow: false, phase: next });
    tell();
  };
  let outcome: Ended;
  try {
    const sending = request.importing === undefined ? flow(request.about.operation, request.node) : imported(request.importing, reach);
    // Told once the client has it, so that who asks then whether an answer is behind is told that it is.
    tell();
    const ended = await sending;
    if ("outcome" in ended) {
      ({ outcome, phase } = ended);
    } else {
      outcome = ended;
    }
  } catch {
    // The client gives an outcome and never throws; if it did, the write may have gone out.
    outcome = { kind: "unknown" };
  }
  clearTimeout(slow);
  end(fate, fateOf(request, outcome, phase));
  return outcome.kind === "unsent" ? unsent(outcome.why === "locked" || outcome.why === "spent" ? outcome.why : "refused") : Object.freeze({ kind: "sent", made: outcome.kind === "done" });
}
