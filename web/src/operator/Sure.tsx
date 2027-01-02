/**
 * The one confirmation of every write (D464; D427's R80): all that a prepared write would do, and then its
 * button. It is the only module that can send a write (`sendPrepared`; a lint row), and what it is given to
 * send is what it shows: a `Prepared` holds its request with the parts it must be shown with, and this
 * module renders every item of every group, in the order given, each uncut (`src/layout/Whole.tsx`), before
 * the button. The tables of words are total by type: a group, an item or a fixed word that a later write
 * adds does not compile until it has words here.
 *
 * It is keyed by its write's number, so that another write put in its place starts from nothing: not
 * confirmed, not being sent. While its write is out it says so and offers nothing; it closes at the write's
 * own end, whose outcome is told above the places (`Fate.tsx`), wherever the person has gone. A write that
 * did not leave the page is told here, and the button is there again.
 */
import { type ReactElement, useRef, useState } from "react";

import { FileSize, Num } from "../api";
import { type Group, type Item, type Prepared, type Sending, sendPrepared, type Word } from "../api/writes";
import { keyOf } from "../layout/key";
import { Whole } from "../layout/Whole";
import { Present, Press } from "./Focus";

/** The title of each part: fixed. */
export const TITLES = {
  where: "Where",
  proposal: "The proposal",
  change: "What it proposes",
  evidence: "Its evidence",
  effect: "What rejecting it does",
  session: "The session",
  changes: "What its draft changes",
  flags: "What else of the draft differs from the release it was opened from",
  accepted: "The proposals accepted in it",
  release: "The release it is opened from",
  accepting: "What accepting it changes in the draft",
  edit: "What is edited",
  typed: "What you typed, as the draft would keep it",
  editing: "What it changes in the draft",
  tables: "What else of the draft it changes",
  disclosure: "What is hidden, before and after",
  others: "The other proposals accepted in this session",
  names: "What the request names",
  file: "The file",
  withdrawn: "The release that is withdrawn",
  served: "What readers who name no release are served",
  otherwise: "What else is served otherwise afterwards",
  consequence: "What this does",
} as const satisfies Readonly<Record<Group["role"], string>>;

/** What each item is: fixed. */
export const LABELS = {
  dataset: "Dataset:",
  label: "Release this queue is of:",
  manifest: "That release's manifest:",
  number: "Proposal:",
  proposer: "Proposed by:",
  time: "Proposed at:",
  against: "Made against the release:",
  standing: "Where it stands:",
  descriptor: "Descriptor:",
  pointer: "Field:",
  value: "Value:",
  removes: "Change:",
  contradicts: "Note:",
  evidence: "Evidence:",
  effect: "",
  "recorded-as": "It is recorded as made by:",
  session: "Session:",
  "opened-by": "Opened by:",
  base: "Opened from the release:",
  draft: "Its draft:",
  kind: "Kind:",
  happened: "What happened:",
  cells: "Tables whose cells differ:",
  statistics: "Tables whose statistics differ:",
  table: "Table:",
  column: "Column:",
  relationship: "Relationship:",
  "count-before": "min_cell_count before:",
  "count-after": "min_cell_count after:",
  "row-ids-before": "Row ids before:",
  "row-ids-after": "Row ids after:",
  latest: "The latest published release:",
  reopened: "Held by the draft now, and no longer afterwards: proposal",
  "held-again": "Not held by the draft now, and held again afterwards: proposal",
  state: "The session's draft and the proposals accepted in it, as the request names them:",
  content: "What the proposal proposes, as the request names it:",
  "edits-content": "This change, as the request names it:",
  chosen: "The file you chose:",
  "file-name": "Its name, as the server is given it:",
  format: "Read as:",
  size: "Size:",
  "release-name": "Name of the dataset:",
  report: "The import report's notes:",
  other: "Anything else of the release:",
  gone: "Label:",
  "served-now": "Now:",
  "served-next": "Afterwards:",
  "releases-state": "The dataset's releases, each published or withdrawn, as the request names them:",
  entry: "",
  "base-value": "In the release:",
  "base-status": "In the release, its status:",
  "base-by": "In the release, set by:",
  "base-time": "In the release, set at:",
  "base-evidence": "In the release, its evidence:",
  "base-inferred": "In the release, inferred by the importer:",
  "base-tombstone": "In the release, a tombstone keeps out:",
  "base-tombstone-version": "In the release, the tombstone is of the descriptor's version:",
  "draft-value": "In the draft:",
  "draft-status": "In the draft, its status:",
  "draft-by": "In the draft, set by:",
  "draft-time": "In the draft, set at:",
  "draft-evidence": "In the draft, its evidence:",
  "draft-inferred": "In the draft, inferred by the importer:",
  "draft-tombstone": "In the draft, a tombstone keeps out:",
  "draft-tombstone-version": "In the draft, the tombstone is of the descriptor's version:",
  "now-value": "In the draft now:",
  "now-status": "In the draft now, its status:",
  "now-by": "In the draft now, set by:",
  "now-time": "In the draft now, set at:",
  "now-evidence": "In the draft now, its evidence:",
  "now-inferred": "In the draft now, inferred by the importer:",
  "now-tombstone": "In the draft now, a tombstone keeps out:",
  "now-tombstone-version": "In the draft now, the tombstone is of the descriptor's version:",
  "after-value": "Afterwards:",
  "after-status": "Afterwards, its status:",
  "after-by": "Afterwards, set by:",
  "after-time": "Afterwards, set at:",
  "after-evidence": "Afterwards, its evidence:",
  "after-inferred": "Afterwards, inferred by the importer:",
  "after-tombstone": "Afterwards, a tombstone keeps out:",
  "after-tombstone-version": "Afterwards, the tombstone is of the descriptor's version:",
} as const satisfies Readonly<Record<Item["role"], string>>;

/** The fixed words an item can be. */
export const SAID = {
  current: "made against the latest published release",
  stale: "not made against the latest published release",
  "whole-descriptor": "the whole descriptor",
  "removes-field": "removes this field",
  "removes-descriptor": "removes the whole descriptor",
  contradicts: "this proposal contradicts itself: it says that it removes, and it carries a value",
  "no-evidence": "none given",
  "rejection-final":
    "This is final: this proposal cannot be opened again. If a pack made it, the same version of the pack will not make it again with the same value and evidence. An agent or a model can propose the same again, and it would be listed as a new proposal.",
  "nothing-changes": "Nothing of the release changes, and nothing of an open draft.",
  "the-descriptor": "the descriptor itself",
  added: "added",
  removed: "removed",
  changed: "its value is changed",
  curation: "its value is the same, and its curation entry is not",
  tombstone: "nothing but its tombstone differs",
  "not-there": "nothing there",
  "no-entry": "no curation entry",
  none: "none",
  differs: "different",
  same: "the same",
  "takes-over":
    "Whoever holds the session now can no longer change, publish or discard it. The draft stays as it is. If this page locks, is closed or is reloaded, it loses its hold and the session stays open.",
  ends: "The session ends. The draft is never published, and its contents are deleted. The audit trail keeps that it was changed, and where. This cannot be undone. The proposals accepted in it stay open, and nothing else that is not listed here is lost.",
  opens:
    "A curation session is opened, and this page holds it. Its draft starts as a copy of this release, which does not change. Until the session ends, imports, re-imports, withdrawals and erasures of this dataset are refused. If this page locks, is closed or is reloaded, it loses its hold and the session stays open: it has to be taken over to go on.",
  readers: "Readers see the draft only if they ask for it (as @draft, or by its hash), from now until the session ends.",
  "removes-some": "This takes something out of the draft. What it takes out is listed first.",
  "curation-replaced": "its value stays; who stated it, when and on what evidence is replaced",
  "curation-given": "its value stays; it has no curation entry now, and is given one",
  "holds-it": "The draft holds this already: no descriptor of it changes.",
  "evidence-not-written": "The accept writes neither the proposal's evidence nor its proposer into the draft.",
  rebuilds: "The cells of these tables are read again from their source. Their values, missing cells and statistics may change:",
  "no-rebuilds": "The cells of no table are read again.",
  "counts-again": "The statistics of these tables are counted again, and which columns show their values may change:",
  "no-counts": "The statistics of no other table are counted again.",
  "report-may": "The import report may change: a note on a column's declared assumption is written, dropped or counted again.",
  "report-same": "The import report does not change.",
  "other-may": "The coverage of a table that an importer reshaped may be checked again, and a digest of what that check reads, which the draft keeps, may change.",
  "other-same": "Nothing else of the draft changes.",
  "others-stay": "The draft holds the ones it holds now, and no other.",
  "others-change": "Which of them the draft holds changes. A publish marks accepted the ones the draft holds then; one that it does not hold is open again.",
  accepts:
    "This is written into the session's draft, and nowhere else: the published release does not change. The proposal is marked accepted when the session is published, if the draft still holds it; if the session is discarded, the proposal stays open.",
  "accepts-nothing": "The proposal is marked accepted only if the session is published, which needs a draft that differs from its release.",
  asserts: "Each value written is recorded as asserted, under the name below, at the time the server writes it: the time shown for it above is that of this reading.",
  "may-refuse": "The server checks the data, and runs the packs' checks, when this is sent, and may still refuse it. If it refuses, the draft stays as it is.",
  "no-name": "none given: it is named after the file's name as the server is given it, without the ending",
  "names-table": "The dataset gets one table, which takes this name. Readers see it.",
  "names-sheets":
    "Each sheet that is not empty becomes a table named after the sheet, hidden sheets, rows and columns included. Readers see the names of all its sheets. This page has not read the file and cannot list them.",
  "names-files":
    "Each file in it that the server reads becomes a table named after that file, or one for each sheet of a workbook, hidden sheets, rows and columns included. Readers see the names of all of these files and sheets. They also see the name of each file that is left out, a hidden one too, with the folders it is in. This page has not read the file and cannot list them.",
  imports: "The file is sent to the server and then imported as a release of this dataset, which is published at once: readers see it.",
  "readers-see":
    "Take all of it as seen by readers from then on: the dataset's id and its name, the names of its tables and columns, its values and counts, and the ids of its rows. They also see the file's SHA-256, by which anyone who has the same file knows it.",
  "no-limit":
    "The import sets no limit on what readers see. One can be set only afterwards, by publishing another release from a curation session; this one can still be read until it is withdrawn.",
  "file-stays": "The server keeps the file, even where the import is refused. No command deletes the file of a dataset that has no release.",
  locks:
    "If this page locks or closes while the file is being sent, the sending stops and nothing is imported. If it locks or closes while the import is being made, the import goes on, and this page cannot say how it ended. The page locks after ten minutes without a key, a click, the wheel, a touch or a change in a field; moving the mouse does not count.",
  publishes:
    "The draft becomes the dataset's next release at once, under the next label, which the server gives. Readers who name no release are served it from then on. The release the session was opened from stays published for whoever names it. The session ends.",
  "marks-accepted": "The proposals accepted in it, all of them listed above, are marked accepted. None of them can be opened again.",
  "marks-none": "No proposal is marked accepted.",
  "not-undone":
    "This cannot be undone. The release can be withdrawn afterwards, from the dataset's own page here or from the command line (aibi withdraw): readers who name no release are then served the latest one that is still published. What was read before a withdrawal stays read.",
  "others-stale":
    "Every other open proposal stays open. It is then listed as not made against the latest published release, unless it was made against the same contents or its proposer makes it again. One that changes a field of a descriptor which this draft removes, or removes that descriptor, can then only be rejected, unless the descriptor is put back first; one that proposes the whole descriptor can still be accepted, and would put it back.",
  "proposers-run": "The packs' proposers run once it is published, before the server answers, and may add proposals to the queue.",
  "publish-may-refuse": "The server may still refuse this when it is sent. If it refuses, nothing is published and the draft stays as it is.",
  "accept-sides": "Before is the draft as it is now, and after is the draft with this accepted. The accept publishes nothing.",
  "accept-serves":
    "Once this is accepted, whoever asks for the draft is served by what holds after, but under no smaller min_cell_count than the latest published release's. Readers who do not ask for it are served by it only if the session is published. Releases that are published already go on serving what they serve now.",
  "count-moves":
    "The dataset's own smallest count besides 0 that may be shown (min_cell_count) changes. Small counts may be pooled otherwise, so some numbers that are hidden before may be shown, and some that are shown may be hidden.",
  "count-on":
    "The dataset declares a smallest count besides 0 that may be shown (min_cell_count) after, and none before. Some numbers that are shown before may be hidden. Where the server's floor or the latest release's count hid some already, some of those may be shown, since small counts may be pooled otherwise.",
  "count-off":
    "The dataset declares no smallest count besides 0 that may be shown (min_cell_count) after, and one before. Whatever that one alone hid may be shown, withheld tables and refused memberships among it. Where the server's floor or the latest release's count applies, some numbers that are shown may be hidden.",
  "edit-sides": "Before is the draft as it is now, and after is the draft with this change. The change publishes nothing.",
  "edit-serves":
    "Once this change is made, whoever asks for the draft is served by what holds after, but under no smaller min_cell_count than the latest published release's. Readers who do not ask for it are served by it only if the session is published. Releases that are published already go on serving what they serve now.",
  "publish-sides": "Before is the latest published release, which the session was opened from. After is the draft, as the next release.",
  "publish-serves":
    "Once this is published, readers who name no release are served by what holds after. Releases that are published already go on serving what they serve now.",
  "publish-count-on":
    "The dataset declares a smallest count besides 0 that may be shown (min_cell_count) after, and none before. Some numbers that are shown before may be hidden. Where the server's floor hid some already, some of those may be shown, since small counts may be pooled otherwise.",
  "publish-count-off":
    "The dataset declares no smallest count besides 0 that may be shown (min_cell_count) after, and one before. Whatever that one alone hid may be shown, withheld tables and refused memberships among it. Where the server's floor applies, some numbers that are shown may be hidden.",
  "count-none": "No min_cell_count is declared before or after. Without one, a published release hides nothing for a small count, unless the server has a floor of its own.",
  "row-ids-on": "Row ids are allowed after, and not before (allow_row_ids). Units' keys and the values of identifier columns may be shown, and used to pick units.",
  "row-ids-off":
    "Row ids are not allowed after, and are before (allow_row_ids). Fewer answers may show or use units' keys and the values of identifier columns; this does not hide them from every answer.",
  allowed: "allowed",
  "not-allowed": "not allowed",
  "withheld-off": "These tables are set to be withheld (withhold_under_k) before, and not after. What that hides of them may be shown:",
  "withheld-on": "These tables are set to be withheld (withhold_under_k) after, and not before. Fewer answers may show or use their rows; this does not hide them from every answer:",
  "identifiers-off": "These columns are identifiers before, and not after. The values of each one that is still there may be shown:",
  "identifiers-on": "These columns are identifiers after, and not before. Fewer answers may show their values; this does not hide them from every answer:",
  "memberships-off":
    "Under a smallest count, how units spread over the categories of these relationships' rows may be refused before, and not after. It may be shown over each one that is still there:",
  "memberships-on":
    "Under a smallest count, how units spread over the categories of these relationships' rows may be refused after, and not before. Fewer answers may show it; this does not hide it from every answer:",
  "read-out-on":
    "Under a smallest count, a distribution or a comparison withholds the values of these columns before, because they may tell records apart, and not after. They may be shown:",
  "read-out-off":
    "Under a smallest count, a distribution or a comparison withholds the values of these columns after, because they may tell records apart, and not before. Fewer answers may show them; this does not hide them from every answer:",
  "counted-otherwise":
    "These may be counted otherwise after, so a count, a bin or a category that is hidden before may be shown. Each is named whatever its rows hold: this does not say that one is shown:",
  "confirms-field": "its value stays, and is recorded as stated by whoever confirms it",
  edits: "This is written into the session's draft, and nowhere else: the published release does not change. It is published with the rest of the draft, or deleted if the session is discarded.",
  "name-replaced": "Somebody stated this value already. Their name is replaced by the one below.",
  "evidence-dropped": "The evidence it has now is not kept.",
  "sets-field": "it is given the text below, in place of any value it has now",
  "typed-edges": "This text begins or ends with a space, a tab or a line break. That is kept.",
  "typed-blank": "This text is nothing but spaces, tabs or line breaks. It is kept as it is.",
  "typed-spelled": "This text has, as plain characters, what this page writes for a character that may not be drawn (such as \\u200b). It is kept as those plain characters.",
  "typed-seen": "Whoever is served this descriptor sees this text and the name below: from now on whoever asks for the draft, and every reader once the draft is published.",
  "evidence-seen": "Readers see this evidence too, unless a smallest count applies to what they are served: then it is left out for them, and operators still see it.",
  "import-typed": "A re-import keeps this text as long as its source gives here what the last import gave. If it gives another value, that may replace this text; if it gives none, this text may be removed. Your name and any evidence then go too, and what the re-import makes is published at once.",
  "search-reads": "Once the draft is published, the catalogue's search reads this text in place of the one before.",
  settles: "This descriptor then counts as settled by one field more. Analyses may no longer say that they rest on something unconfirmed.",
  maps: "The catalogue finds the dataset by a mapping's concept only once the mapping is confirmed and published. A pack can refuse a question, or answer it otherwise, until the mapping is confirmed: of the draft, it may then answer as soon as this is made.",
  "import-replaces": "A re-import keeps this value and its confirmation as long as its source gives here what the last import gave. If it gives another value, that may replace this one; if it gives none, this one may be removed. The confirmation then goes too, and what the re-import makes is published at once.",
  "import-yields": "A re-import keeps this value and its confirmation unless its source gives another one here than the last import gave. That one replaces it, confirmed by nobody, and is published at once.",
  "import-holds": "A re-import keeps this value. Once its source gives something else here, it asks whether to keep this or to give it up, and nothing is published until that is answered.",
  "import-follows": "A re-import takes what its source gives here now, and keeps what an operator has changed in it. Once the source gives something else there, it asks whether to keep that or to give it up.",
  "import-label": "A dataset's label comes from the name of its file, unless the import gives another.",
  "import-keeps": "A re-import does not replace or end this value, whatever its source gives, without asking first. It can end with a table or a column that is no longer in the source.",
  "import-withholds": "A re-import does not end a withhold_under_k that is true, whatever its source gives; its confirmation goes if the source gives true where the last import did not. Another value than true may be replaced by the source's, and the confirmation then goes too.",
  "import-returns": "What an import gave here stays out only as long as every re-import gives the same. One that gives another value puts that in, confirmed by nobody, and publishes it at once.",
  "import-out": "What an import gave here stays out, whatever the source of a re-import gives, until an operator sets a value here.",
  "import-gives": "The release has nothing here that the last import gave, so nothing keeps the field out later: a re-import whose source gives a value puts that in, confirmed by nobody, and publishes it at once.",
  "search-loses": "Once the draft is published, the catalogue's search no longer finds the dataset by this text, unless the text stands elsewhere in it too.",
  "confirms-whole": "each value it has stays, and is recorded as stated by whoever confirms it",
  "names-replaced": "Somebody stated these fields already. Their name is replaced by the one below:",
  "evidence-all-dropped": "The evidence that these fields have now is not kept:",
  "settles-all": "Analyses may no longer say that they rest on something unconfirmed, since this descriptor then counts as settled by these fields more:",
  "joins-elsewhere": "Which tables and columns it joins is said by its relationship, which is named above, and not here. Read that one first: it is in the list of what the draft holds.",
  "import-asks": "A re-import does not replace or end what is confirmed here, whatever its source gives, without asking first, and nothing is published until that is answered. Only a label, a definition and a time_origin can be replaced without asking, by another one that its source gives.",
  "import-fills": "A field of it that has no value now can come to have one that the source of a re-import gives, confirmed by nobody, without asking.",
  "import-stays": "A re-import does not replace this value, whatever its source gives.",
  "import-goes": "A re-import whose source no longer gives this relationship, coverage or endpoint can take it out without asking first, and its label and its definition with it.",
  "scope-elsewhere": "Questions over a coverage whose scope is looked up through this relationship may be refused, answered otherwise, or answered where they were refused, afterwards.",
  "erasure-loses": "Once every release that declares it is withdrawn, an erasure no longer follows it: rows that it alone leads to stay, and nothing says so.",
  "erasure-by-key": "An erasure finds a row by the key that its table has in each release. Where the releases have different keys for this table, the same columns in another order too, or some have none, an erasure by one key can leave the row in those that have another or none, or take another row for it, and nothing says so.",
  "key-rows": "The rows are read only when this is sent. It is refused then where a row has no value, or a list, in a column of the key, or where two rows have the same key.",
  "grain-stays": "What the table says that one of its rows is, its grain, does not change. Read it again: it may name the key before.",
  "key-unit": "The table can be what a question counts only while it has a key. Without one, its rows are still read in questions about a table that it leads to.",
  "new-unit": "This table has no key now. With one, a question can count its rows, unless it is withheld under a smallest count or is a coverage table. Each of its columns, and of those of the tables that it leads to, can then be asked about by its rows, and its values shown as far as a smallest count allows: a category that is hidden now, too.",
  "sets-key": "it is given this key, its columns in this order, in place of any that it has now:",
  "sets-no-key": "it is said to have no key, in place of any that it has now",
  "none-unsaid": "Without it, that no row is there does not mean that there is none: answers over its relationship can change, whether or not a smallest count applies. A question that its scope alone kept from being answered may be answered.",
  "search-loses-all": "Once the draft is published, the catalogue's search no longer finds the dataset by this descriptor's id, by its label, by a column's definition or by a concept confirmed of it, unless these stand elsewhere in it too.",
  "proposals-stay": "Open proposals about it stay open. While the draft does not hold it, one about a field of it is refused if it is accepted. One that proposes the whole descriptor can still be accepted, and puts it back.",
  "import-stays-out": "A re-import does not put it back, whatever its source gives, unless an operator gives its removal up. It may ask about that, and publishes nothing until it is answered.",
  "import-brings": "The last import did not give it, so nothing keeps it out later: a re-import whose source gives it can put it in, published at once and confirmed by nobody.",
  "no-way-back": "Otherwise this page cannot write it anew. The command line can, from a file that says all of it. A discard of the session undoes the removal, and every other change in its draft too.",
  "withdraw-sides": "Before is this release, the latest published one. After is the one served next, which readers who name no release are then served.",
  "withdraw-tables-on": "These tables are served again:",
  "withdraw-tables-off": "These tables are served no longer:",
  "withdraw-tables-otherwise": "The rows of these tables are stored otherwise; the release served next may have rows, columns or values that this one has not:",
  "withdraw-words": "What is said of these differs, or one of the two releases alone has them: a label, a definition, a description, terms of use, a type or another field, a setting named above, or who stated a thing and whether it is confirmed. Readers are then served what the release served next says, also where that was corrected or taken out since:",
  "withdraw-notes": "The curation queue then takes its notes of the import from the release served next, and may list some that it does not list for this one. A note may give the name of a source that was skipped, or a name that a table or a column had in it.",
  withdraws: "Every label of this release is withdrawn. Whoever names it then is refused, and its data is deleted, but for what another published release has too.",
  "withdraw-final": "This cannot be undone, and this release is never published again: a re-import that would give the same one is refused. What was read before stays read.",
  "withdraw-next": "The next session starts from the release served next, and a re-import carries over what that one says.",
  "withdraw-none": "No release is left. An import under this id starts anew, without the curation and the settings of the releases before, from the command line alone (aibi import --after-withdrawal).",
  "withdraw-others": "The other published releases keep their data and their settings. Where a table is withheld, a later one may list fewer notes of its import.",
  "withdraw-erases-none": "This erases nobody: uploads, proposals and the log stay. If somebody is to be erased, do not withdraw first: an erasure (aibi erase) finds their rows, and what else names them, in the releases that are published, and withdraws those that hold them. It is refused while the latest one holds them: re-import from a source without them before it. Of a release withdrawn before, only the key that is given can be looked for (aibi erase --redact-only).",
  "hides-same": "Neither setting changes, and nothing is named beside them that could show what is hidden before.",
} as const satisfies Readonly<Record<Word, string>>;

/** The button of each write, and what is said while it is out: fixed. */
export const ACTIONS = {
  import_dataset: { send: "Send the file, import it and publish it", out: "The import is being sent. What becomes of it is told at the top of these screens." },
  open: { send: "Open the session", out: "The opening is being sent. What becomes of it is told at the top of these screens." },
  accept: { send: "Accept this proposal into the draft", out: "The accept is being sent. What becomes of it is told at the top of these screens." },
  confirm: { send: "Confirm this field in the draft", out: "The confirmation is being sent. What becomes of it is told at the top of these screens." },
  set: { send: "Write this into the draft", out: "The change is being sent. What becomes of it is told at the top of these screens." },
  remove: { send: "Remove this field from the draft", out: "The removal is being sent. What becomes of it is told at the top of these screens." },
  remove_descriptor: { send: "Remove the whole descriptor from the draft", out: "The removal is being sent. What becomes of it is told at the top of these screens." },
  publish: { send: "Publish this draft as a release", out: "The publish is being sent. What becomes of it is told at the top of these screens." },
  take_over: { send: "Take over this session", out: "The take-over is being sent. What becomes of it is told at the top of these screens." },
  discard: { send: "Discard this session and its draft", out: "The discard is being sent. What becomes of it is told at the top of these screens." },
  withdraw: { send: "Withdraw this release", out: "The withdrawal is being sent. What becomes of it is told at the top of these screens." },
  reject: { send: "Reject this proposal", out: "The rejection is being sent. What becomes of it is told at the top of these screens." },
} as const satisfies Readonly<Record<Prepared["operation"], { readonly send: string; readonly out: string }>>;

/** The button of a confirmation of every field of a descriptor (D486): fixed. */
export const CONFIRM_WHOLE = "Confirm the whole descriptor in the draft";

const BUSY = "Not sent: another write is still waiting for its answer. What became of it is told at the top of these screens; this one can be sent once that one has ended.";
const LOCKED = "Not sent: this page is locked.";

const EDIT = {
  busy: BUSY,
  spent: "Not sent: this was sent from this reading already. To go on, go back to the descriptor.",
  locked: LOCKED,
  refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since this was asked for. Go back to the descriptor.",
} as const;

/** Why a write did not leave the page, by its operation: fixed. */
export const UNSENT = {
  import_dataset: {
    busy: BUSY,
    spent: "Not sent: this import was sent already. What became of it is told at the top of these screens. To send the file again, choose it again.",
    locked: LOCKED,
    refused: "Not sent: the file, its name or the dataset's id is not one this page can send, or the page was locked after this was shown. Choose the file again.",
  },
  open: {
    busy: BUSY,
    spent: "Not sent: an opening was sent from this reading of the dataset already. Read the dataset again; if no session is open then, one can be opened from there.",
    locked: LOCKED,
    refused: "Not sent: the release is not one this page can send back, or a write to the dataset has ended since it was asked for. Read the dataset again, and open a session from there.",
  },
  accept: {
    busy: BUSY,
    spent: "Not sent: the accept was sent from this reading already. Read the queue again; if the proposal is still listed and not accepted, it can be accepted from there.",
    locked: LOCKED,
    refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since this was asked for. Read the queue again, and accept the proposal from there.",
  },
  reject: {
    busy: BUSY,
    spent: "Not sent: a rejection of this proposal was sent from this reading of the queue already. Read the queue again; if the proposal is still listed, it can be rejected from there.",
    locked: LOCKED,
    refused: "Not sent: the proposal is not one this page can send back. Read the queue again, and reject it from there.",
  },
  confirm: EDIT,
  remove: EDIT,
  remove_descriptor: { ...EDIT, spent: "Not sent: a removal was sent from this reading already. To go on, read the dataset again." },
  set: EDIT,
  publish: {
    busy: BUSY,
    spent: "Not sent: a publish or a discard was sent from this reading of the changes already. Read the dataset again; if this session is still open, take it over from there.",
    locked: LOCKED,
    refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since its changes were asked for. Read the dataset again, and what the draft changes from there.",
  },
  withdraw: {
    busy: BUSY,
    spent: "Not sent: the withdrawal was sent from this reading already. Read the dataset again; if the release is still published, it can be withdrawn from there.",
    locked: LOCKED,
    refused: "Not sent: the release is not one this page can send back, or a write to the dataset has ended since this was asked for. Read the dataset again, and withdraw the release from there.",
  },
  take_over: {
    busy: BUSY,
    spent: "Not sent: a take-over was sent from this reading of the dataset already. Read the dataset again; if this session is still open and this page does not hold it, it can be taken over from there.",
    locked: LOCKED,
    refused: "Not sent: the session is not one this page can send back, or a write to the dataset has ended since it was asked for. Read the dataset again; if this session is still open, it can be taken over from there.",
  },
  discard: {
    busy: BUSY,
    spent: "Not sent: a discard or a publish was sent from this reading of the changes already. Read the dataset again; if this session is still open, take it over from there.",
    locked: LOCKED,
    refused: "Not sent: this page no longer holds the session at this draft, or a write to the dataset has ended since its changes were asked for. Read the dataset again, and what the draft changes from there.",
  },
} as const satisfies Readonly<Record<Prepared["operation"], Readonly<Record<Extract<Sending, { readonly kind: "unsent" }>["why"], string>>>>;

/** The other fixed words. */
export const WORDS = { cancel: "Cancel" } as const;

/** The box an item's text or value scrolls in, by what it is: a value, a free text, or any other text. */
function boxOf(role: Item["role"]): "value" | "evidence" | "text" {
  switch (role) {
    case "evidence":
    case "base-evidence":
    case "draft-evidence":
    case "now-evidence":
    case "after-evidence":
      return "evidence";
    case "value":
    case "base-value":
    case "base-inferred":
    case "base-tombstone":
    case "draft-value":
    case "draft-inferred":
    case "draft-tombstone":
    case "now-value":
    case "now-inferred":
    case "now-tombstone":
    case "after-value":
    case "after-inferred":
    case "after-tombstone":
      return "value";
    default:
      return "text";
  }
}

/** The numbers that are a release's label, written as one is named. */
const AT: readonly Item["role"][] = ["label", "latest", "gone", "served-now", "served-next"];

/** What an item shows. */
function Shown({ item }: { readonly item: Item }): ReactElement {
  switch (item.kind) {
    case "whole": {
      const box = boxOf(item.role);
      return <Whole value={item.shown} box={box} apart={box === "evidence"} />;
    }
    case "number":
      return AT.includes(item.role) ? (
        <>
          @<Num value={item.shown} />
        </>
      ) : (
        <Num value={item.shown} />
      );
    case "size":
      return <FileSize of={item.shown} />;
    case "word":
      return <>{SAID[item.shown]}</>;
    case "items":
      return <Items items={item.shown} />;
  }
}

/** Every item of a list of them, each with what it is. */
function Items({ items }: { readonly items: readonly Item[] }): ReactElement {
  return (
    <>
      {items.map((item, index) => (
        <div className={item.kind === "items" ? "item one" : "item"} key={keyOf(index)}>
          {LABELS[item.role]} <Shown item={item} />
        </div>
      ))}
    </>
  );
}

/** One part of what a write would do: every item of it. */
function Part({ group }: { readonly group: Group }): ReactElement {
  return (
    <section aria-label={TITLES[group.role]}>
      <p className="title">{TITLES[group.role]}</p>
      <Items items={group.items} />
    </section>
  );
}

/** One write to confirm, from nothing. */
function Asked({ prepared, onClose }: { readonly prepared: Prepared; readonly onClose: (sent: boolean, made: boolean) => void }): ReactElement {
  const [out, setOut] = useState(false);
  const [why, setWhy] = useState<Extract<Sending, { readonly kind: "unsent" }>["why"] | null>(null);
  const [tries, setTries] = useState(0);
  const words = ACTIONS[prepared.operation];
  // Off the page (a lock, a navigation) nothing is set: React keeps a state set after the unmount, and with
  // it the proposal and its queue, until its next render, which no lock has to bring (R97).
  const present = useRef(false);
  const send = (): void => {
    setOut(true);
    setWhy(null);
    void sendPrepared(prepared).then((sending) => {
      if (!present.current) {
        return;
      }
      if (sending.kind === "sent") {
        onClose(true, sending.made);
        return;
      }
      setOut(false);
      setWhy(sending.why);
      setTries((before) => before + 1);
    });
  };
  return (
    <Present
      onPresent={(now) => {
        present.current = now;
      }}
    >
      {prepared.groups.map((group, index) => (
        <Part key={keyOf(index)} group={group} />
      ))}
      {out ? (
        <p className="state">{words.out}</p>
      ) : (
        <p>
          <Press key={keyOf(tries)} taken={tries > 0} onPress={send}>
            {prepared.operation === "confirm" && prepared.field?.pointer === null ? CONFIRM_WHOLE : words.send}
          </Press>{" "}
          <button
            type="button"
            onClick={() => {
              onClose(false, false);
            }}
          >
            {WORDS.cancel}
          </button>
        </p>
      )}
      {why === null ? null : <p role="alert">{UNSENT[prepared.operation][why]}</p>}
    </Present>
  );
}

/** The confirmation of a prepared write; `onClose` with whether it was sent, and whether the server said that it was made. */
export function Sure({ prepared, onClose }: { readonly prepared: Prepared; readonly onClose: (sent: boolean, made: boolean) => void }): ReactElement {
  return <Asked key={keyOf(prepared.serial)} prepared={prepared} onClose={onClose} />;
}
