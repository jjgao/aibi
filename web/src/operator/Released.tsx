/**
 * What the server says a publish made (D479; D427's R102), in the notice of that write (`Fate.tsx`) until it is dismissed
 * or the page locks: the release's label and manifest, and what the packs' curation proposers did after it (D249, D468).
 *
 * **Nothing is said that the answer does not.** Where it has nothing of the proposers it is not known what they did.
 * Where they ran, the release they read is named, which can be another than the one published, and no proposal is said to
 * be of either. A proposal that was skipped is shown as data, its pack, descriptor, pointer and codes, but where the
 * server's own words stand for a name it did not give; a list that the server cut says how many it leaves out.
 */
import type { ReactElement } from "react";

import { type BoxedSegment, Num, type ServerNumber, type ServerText } from "../api";
import type { Released as Release } from "../api/writes";
import { Lined, Message } from "../layout/Block";
import { keyOf } from "../layout/key";
import { Paged } from "./Paged";

type Ran = NonNullable<Release["proposers"]>;
type Skipped = Ran["skipped"][number];

/** The fixed words. */
export const WORDS = {
  published: "Published as",
  manifest: "Its manifest:",
  unknown: "It is not known what the packs' proposers did after it: the dataset's queue lists the proposals that are open.",
  none: "No pack's proposer ran after it.",
  read: "The packs' proposers ran after it, and read the release",
  noProposals: "They recorded no proposal.",
  proposals: "Proposals they recorded, or found open already:",
  noSkipped: "None of their proposals was skipped.",
  skipped: "Proposals of theirs that were skipped, and are not in the queue:",
  leftOut: "Not listed by the server:",
  noName: "no descriptor given",
  reasons: "refused as",
} as const;

/** A name of a skipped proposal: the pack's text, or the server's words where they stand for one. */
function Name({ value }: { readonly value: ServerText | BoxedSegment }): ReactElement {
  return "kind" in value ? <Message value={[value]} lined /> : <Lined value={value} />;
}

/** One skipped proposal. */
function SkippedOne({ value }: { readonly value: Skipped }): ReactElement {
  const reasons = value.codes;
  return (
    <div className="entry skipped-proposal">
      <p>
        <Lined value={value.pack} />: {value.descriptor === undefined ? WORDS.noName : <Name value={value.descriptor} />}
        {value.pointer === undefined ? null : (
          <>
            {" "}
            <Name value={value.pointer} />
          </>
        )}
        {reasons.length === 0 ? null : (
          <>
            , {WORDS.reasons}
            {reasons.map((code, index) => (
              <span className="status" key={keyOf(index)}>
                {" "}
                <Lined value={code} />
              </span>
            ))}
          </>
        )}
      </p>
    </div>
  );
}

/** How many of a list the server left out, where it did. */
function LeftOut({ count }: { readonly count: ServerNumber | undefined }): ReactElement | null {
  return count === undefined ? null : (
    <p className="truncated">
      {WORDS.leftOut} <Num value={count} />
    </p>
  );
}

/** What the proposers did. */
function Proposers({ ran }: { readonly ran: Ran }): ReactElement {
  if (ran.release === null) {
    return <p>{WORDS.none}</p>;
  }
  return (
    <>
      <p>
        {WORDS.read} <Lined value={ran.release} whole />.
      </p>
      {ran.proposals.length === 0 ? (
        <p>{WORDS.noProposals}</p>
      ) : (
        <>
          <p>{WORDS.proposals}</p>
          <Paged members={ran.proposals} step={20} what={<>recorded proposals</>} each={(id) => <Num value={id} />} />
        </>
      )}
      <LeftOut count={ran.proposals_truncated} />
      {ran.skipped.length === 0 ? (
        <p>{WORDS.noSkipped}</p>
      ) : (
        <>
          <p>{WORDS.skipped}</p>
          <Paged members={ran.skipped} step={20} what={<>skipped proposals</>} each={(one) => <SkippedOne value={one} />} />
        </>
      )}
      <LeftOut count={ran.truncated} />
    </>
  );
}

/** What a publish made. */
export function Released({ release }: { readonly release: Release }): ReactElement {
  return (
    <>
      <p>
        {WORDS.published} @<Num value={release.label} />. {WORDS.manifest} <Lined value={release.manifest} whole />
      </p>
      {release.proposers === undefined ? <p>{WORDS.unknown}</p> : <Proposers ran={release.proposers} />}
    </>
  );
}
