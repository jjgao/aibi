/**
 * What the draft of an open curation session changes against the release it was opened from (D465, D463; D427's
 * R87a), read at the draft its dataset's state showed: every change the server listed, with both sides of it, in
 * the cut form of the other operator screens, a step at a time; what else differs between the two releases; and
 * the proposals accepted in it. Every text is data.
 *
 * **It is said to be a draft**, and not a release: a reader reads it only by asking for it (`@draft`, §12.3).
 * **What is missing is said**: where the server has more pages, or may have, or counts another number of
 * changes than it sent, how many of them stand here; and a change larger than the server lists by its place and
 * its size, with where its values are to be had. The page reads the first page alone, since more than one is
 * over what one confirmation shows.
 *
 * Each entry leads to its descriptor as the draft holds it (`InDraft`, D481). A listing asked for before a write to the dataset ended says so before anything it lists. The publish of the
 * draft (`Publish.tsx`, D479) and the discard of the session (`Session.tsx`) stand at the end, where the changes have
 * been read.
 */
import type { ReactElement } from "react";

import { ChangesHere, isWhole, listsAll, Num, type ServerText } from "../api";
import { type NamedDescriptor, type ReadAnswer, wordOf } from "../api/reads";
import { Lined } from "../layout/Block";
import { Json } from "../layout/Json";
import { keyOf } from "../layout/key";
import { Behind } from "./Fate";
import { Paged } from "./Paged";
import { Evidence, InDraft, Place } from "./Proposals";
import { Publish } from "./Publish";
import { Discard } from "./Session";
import { SAID } from "./Sure";
import { Way } from "./Ways";

/** The listing, as its read gives it. */
export type Listing = ReadAnswer<"session_changes">;

type Change = Listing["changes"][number];
type Held = NonNullable<Change["before"]>;
type Tombstone = NonNullable<Change["tombstone_before"]>;

/** The fixed words. */
export const WORDS = {
  draft: "This is a draft, not a release: a reader reads it only by asking for the draft. Each change is against the release the session was opened from.",
  all: "The server lists no more changes and no more accepted proposals than these.",
  more: "The server has more pages, or may have.",
  differs: "The server has no more pages, and yet it counts another number of changes than it sent.",
  changes: "Changes",
  flags: "What else differs from that release",
  accepted: "Proposals accepted in the draft",
  none: "None.",
  noneHere: "None on this page of the answer.",
  notSent: "The server did not say.",
  descriptor: "the descriptor itself",
  unknown: "a change not known to this page:",
  notThere: "nothing there",
  noEntry: "no curation entry",
  tooLarge: "Not shown: the change is larger than the server lists by itself. Neither this page nor the command line's list shows its values: only the two releases hold them. Its size in bytes:",
} as const;

/** What each side of a change is called: fixed. */
const SIDES = { base: "In the release:", draft: "In the draft:", baseTombstone: "The release's tombstone:", draftTombstone: "The draft's tombstone:" } as const;

/** What a draft or a release holds of a member: its value, and its curation entry or that it has none. */
export function Side({ title, side: { value, entry } }: { readonly title: typeof SIDES.base | typeof SIDES.draft | "Value:"; readonly side: Held }): ReactElement {
  return (
    <div className="effect">
      {title} <Json value={value} />
      {entry === undefined ? (
        <p>{WORDS.noEntry}</p>
      ) : (
        <>
          <p>
            <span className="status">
              <Lined value={entry.status} />
            </span>
            , by <Lined value={entry.by} /> at <Lined value={entry.at} />
          </p>
          <Evidence value={entry.evidence} />
          {entry.inferred === undefined ? null : (
            <div>
              Inferred by the importer: <Json value={entry.inferred.value} />
            </div>
          )}
        </>
      )}
    </div>
  );
}

/** One side of a change. */
function SideOf({ title, side }: { readonly title: typeof SIDES.base | typeof SIDES.draft; readonly side: Held | undefined }): ReactElement {
  return side === undefined ? (
    <div className="effect">
      {title} {WORDS.notThere}
    </div>
  ) : (
    <Side title={title} side={side} />
  );
}

/** A tombstone of one side: what it keeps out. */
export function TombstoneOf({ title, tombstone }: { readonly title: typeof SIDES.baseTombstone | typeof SIDES.draftTombstone | "A tombstone:"; readonly tombstone: Tombstone | undefined }): ReactElement | null {
  return tombstone === undefined ? null : (
    <div className="effect">
      {title} it keeps out {tombstone.inferred === undefined ? "what the importer may come to infer" : <>the importer&apos;s <Json value={tombstone.inferred.value} /></>}, removed at the descriptor&apos;s version <Num value={tombstone.version} />
    </div>
  );
}

/** One change. */
function Changed({ value, onDescriptor }: { readonly value: Change; readonly onDescriptor: (named: NamedDescriptor) => void }): ReactElement {
  const happened = wordOf(value.happened, "DraftChange.happened");
  return (
    <div className="entry change">
      <Place kind={value.kind ?? null} descriptor={value.descriptor} pointer={value.pointer} whole={WORDS.descriptor} />
      <p>
        <span className="status">
          {happened === null ? (
            <>
              {WORDS.unknown} <Lined value={value.happened} />
            </>
          ) : (
            SAID[happened]
          )}
        </span>
      </p>
      {value.too_large !== undefined ? (
        <p className="state">
          {WORDS.tooLarge} <Num value={value.too_large} />.
        </p>
      ) : (
        <>
          {isWhole(value.pointer) && value.before === undefined && value.after === undefined ? null : (
            <>
              <SideOf title={SIDES.base} side={value.before} />
              <SideOf title={SIDES.draft} side={value.after} />
            </>
          )}
          <TombstoneOf title={SIDES.baseTombstone} tombstone={value.tombstone_before} />
          <TombstoneOf title={SIDES.draftTombstone} tombstone={value.tombstone_after} />
        </>
      )}
      <InDraft named={value} onDescriptor={onDescriptor} />
    </div>
  );
}

/** The tables of a flag. */
function Tables({ title, tables }: { readonly title: "Tables whose cells differ:" | "Tables whose statistics differ:"; readonly tables: readonly ServerText[] | undefined }): ReactElement {
  return (
    <div>
      {title}{" "}
      {tables === undefined
        ? WORDS.notSent
        : tables.length === 0
          ? SAID.none
          : tables.map((table, index) => (
              <span className="table" key={keyOf(index)}>
                <Lined value={table} whole />{" "}
              </span>
            ))}
    </div>
  );
}

/** What the draft changes, its publish, and the discard of its session. */
export function Changes({ listing, onDescriptor }: { readonly listing: Listing; readonly onDescriptor: (named: NamedDescriptor) => void }): ReactElement {
  const more = listing.next !== undefined;
  const all = listsAll(listing);
  return (
    <>
      <p className="title">
        Dataset <Lined value={listing.dataset} whole />, session <Num value={listing.session} />
      </p>
      <p className="meta">
        Draft <Lined value={listing.draft} whole />, opened from the release <Lined value={listing.base} whole />
      </p>
      <Behind answer={listing} what="changes" />
      <p>{WORDS.draft}</p>
      {!all ? (
        <>
          <p className="truncated">
            {more ? WORDS.more : WORDS.differs} This page shows <ChangesHere listing={listing} /> of <Num value={listing.total} /> changes.
          </p>
          <Way to="list" dataset={listing.dataset} />
        </>
      ) : (
        <p>
          Changes: <Num value={listing.total} />. {WORDS.all}
        </p>
      )}
      <section aria-label="changes">
        <h3>{WORDS.changes}</h3>
        {listing.changes.length === 0 ? (
          <p className="state">{all ? WORDS.none : WORDS.noneHere}</p>
        ) : (
          <Paged members={listing.changes} step={20} what={<>changes</>} each={(value) => <Changed value={value} onDescriptor={onDescriptor} />} end={more ? <p className="state">{WORDS.more}</p> : null} />
        )}
      </section>
      <section aria-label="what else differs">
        <h3>{WORDS.flags}</h3>
        <Tables title="Tables whose cells differ:" tables={listing.cells} />
        <Tables title="Tables whose statistics differ:" tables={listing.statistics} />
        <p>The import report&apos;s notes: {listing.report ? SAID.differs : SAID.same}</p>
        <p>Anything else of the release: {listing.other ? SAID.differs : SAID.same}</p>
      </section>
      <section aria-label="accepted proposals">
        <h3>{WORDS.accepted}</h3>
        {listing.accepted.length === 0 ? (
          <p className="state">{all ? WORDS.none : WORDS.noneHere}</p>
        ) : (
          <Paged
            members={listing.accepted}
            step={20}
            what={<>accepted proposals</>}
            each={(value) => (
              <div className="entry accepted-proposal">
                <Place descriptor={value.descriptor} pointer={value.pointer} whole={WORDS.descriptor} />
                <p>
                  proposal <Num value={value.id} />
                </p>
                <InDraft named={value} onDescriptor={onDescriptor} />
              </div>
            )}
          />
        )}
      </section>
      <section aria-label="publish">
        <Publish listing={listing} />
      </section>
      <section aria-label="discard">
        <Discard listing={listing} />
      </section>
    </>
  );
}
