/**
 * What the server says a publish made (D479; D427's R102), in the notice of that write (`Fate.tsx`) until it is dismissed
 * or the page locks: the release's label and manifest, and what the packs' curation proposers did after it (D249, D468).
 *
 * **Nothing is said that the answer does not.** Where it has nothing of the proposers it is not known what they did.
 * Where they ran, the release they read is named, which can be another than the one published, and no proposal is said to
 * be of either. A proposal that was skipped is shown as data, its pack, descriptor, pointer and codes, but where the
 * server's own words stand for a name it did not give; a list that the server cut says how many it leaves out. An
 * import's answer has the same list, shown by the same part (`Skipped`, D474).
 */
import type { ReactElement } from "react";

import { isPositive, Num, type ServerNumber } from "../api";
import type { Released as Release } from "../api/writes";
import { Lined } from "../layout/Block";
import { keyOf } from "../layout/key";
import { Segments } from "../layout/Segments";
import { Paged } from "./Paged";

type Ran = NonNullable<Release["proposers"]>;
type Skip = Ran["skipped"][number];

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
  skipped: "Proposals of the packs that were not recorded:",
  why: "why:",
  noCodes: "no reason given",
  failed: "the pack's proposer failed",
  left: "More of these, left out of this answer:",
} as const;

/** How many the answer leaves out of a list, where it leaves any out. */
export function LeftOut({ count }: { readonly count: ServerNumber | undefined }): ReactElement | null {
  return count === undefined || !isPositive(count) ? null : (
    <p className="rest">
      {WORDS.left} <Num value={count} />
    </p>
  );
}

/** A name that a pack gave, or the server's own words where it does not show it (D403). */
function Named({ value }: { readonly value: NonNullable<Skip["descriptor"]> }): ReactElement {
  return "kind" in value ? <Segments value={[value]} /> : <Lined value={value} whole />;
}

/** A pack's proposal that was not recorded, or a proposer that failed. */
function One({ value }: { readonly value: Skip }): ReactElement {
  const reasons = value.codes;
  return (
    <div className="entry">
      <p>
        <Lined value={value.pack} whole />: {value.descriptor === undefined ? WORDS.failed : <Named value={value.descriptor} />}
        {value.pointer === undefined ? null : (
          <>
            {" "}
            <Named value={value.pointer} />
          </>
        )}
        ; {WORDS.why}{" "}
        {reasons.length === 0
          ? WORDS.noCodes
          : reasons.map((code, index) => (
              <span key={keyOf(index)}>
                {index === 0 ? null : ", "}
                <Lined value={code} whole />
              </span>
            ))}
      </p>
    </div>
  );
}

/** The proposals of the packs that a write's answer says were not recorded, an import's (D474) or a publish's: each, in
 * steps, and how many the answer leaves out; nothing where there is none. */
export function Skipped({ members, leftOut }: { readonly members: readonly Skip[]; readonly leftOut: ServerNumber | undefined }): ReactElement {
  return (
    <>
      {members.length === 0 ? null : (
        <>
          <p>{WORDS.skipped}</p>
          <Paged members={members} step={20} what={<>skipped proposals</>} each={(one) => <One value={one} />} />
        </>
      )}
      <LeftOut count={leftOut} />
    </>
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
      {ran.skipped.length === 0 ? <p>{WORDS.noSkipped}</p> : null}
      <Skipped members={ran.skipped} leftOut={ran.truncated} />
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
