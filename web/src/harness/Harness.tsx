/** The end-to-end harness. It is in the end-to-end build alone; `scripts/check-bundle.mjs` looks
 * for `HARNESS_MARKER` in the scripts of a build, and refuses a production build that holds it
 * and an end-to-end build that does not. Its controls have no words (the page's words stay the
 * marker).
 *
 * - The run-time oracle's flow (D419): its button sends requests through the client to `/api` and
 *   `/operator`, answers and refusals (`oracle.ts`'s `exercise`: the public tools through the typed
 *   answers' seam, D426), and then writes how many bodies the decoder was given to its
 *   `data-oracle`; the matrix compares that with the responses the page received.
 * - The operator's flows (D423): a button for each operation of the page's operator client (the
 *   one the shell unlocks), over the dataset, manifest and descriptor its fields hold; the request
 *   half's four (D425) read the node they send back from through the client first, and pass it
 *   whole: a take-over the dataset state's `session`, a discard the listing of its draft's changes, an opening
 *   the dataset's state, a rejection the first of the queue's `proposals` whose `descriptor` is the field's, an
 *   acceptance the preview read from that proposal (D467), a named release's queue the dataset
 *   state's `labels` element whose `manifest` is the field's (the harness never sees a number's
 *   value, only the node), an import the file its file input holds, sent to the dataset's uploads and then imported
 *   from that answer's node (D473; `upload` and `import_uploaded` are its two halves, the second from the node the
 *   first kept, so that a lock can be put between them), and a take-over from a copy of the session's node, which the client
 *   refuses unsent; the outcome
 *   is written to `output`'s data attributes: its kind, status, refusal codes, reason, what was
 *   invalid, why a write was not made or not sent (D464), whether the client holds the session of the dataset state
 *   that the button `held` reads (D465; empty for every other button), and the decoder's count. Never the
 *   token, a handle or the CSRF token, which the client gives no one.
 * - The injection corpus (D428): its button renders the oracle's corpus (boxes the walk made)
 *   through each component that opens a box (`Text`, `Ref`, `Segments`, `Option`), for the policy
 *   matrix's cell, which asserts that no text became an element and nothing violated the policy.
 */
import { useRef, useState } from "react";

import { type BoxedSegment, isServerNumber, kindOf } from "../api";
import { corpus, decodedCount, exercise } from "../api/oracle";
import { type ImportOutcome, operator, type Outcome, type UploadOutcome, type WriteOutcome } from "../api/operator";
import { keyOf } from "../layout/key";
import { Option } from "../layout/Option";
import { Segments } from "../layout/Segments";
import { Ref, Text } from "../layout/Text";

export const HARNESS_MARKER = "aibi-e2e-harness-1b6f0c";

/** What an operation answers: a write a screen sends says what is known of it (D464, D465). */
type Answered = Outcome | WriteOutcome | UploadOutcome | ImportOutcome | { readonly kind: "held"; readonly holds: boolean };

/** A decoded node of the operator client's raw answers (the operator side stays raw, D426). */
type JsonOut = Extract<Outcome, { readonly kind: "answer" }>["body"];

/** A member of a decoded record, `null` for anything else (read by its entries: the harness asserts
 * no type). */
function member(value: JsonOut, key: string): JsonOut {
  if (typeof value !== "object" || value === null || Array.isArray(value) || isServerNumber(value)) {
    return null;
  }
  return Object.entries(value).find(([name]) => name === key)?.[1] ?? null;
}

/** The first element of a record's list member whose string member `key` is `wanted`. */
function first(value: JsonOut, list: string, key: string, wanted: string): JsonOut {
  const items = member(value, list);
  if (typeof items !== "object" || items === null || isServerNumber(items)) {
    return null;
  }
  return Object.values(items).find((item) => member(item, key) === wanted) ?? null;
}

/** The body of a read's outcome, the read itself when it is no answer. */
async function read(outcome: Promise<Outcome>, then: (body: JsonOut) => Promise<Answered>): Promise<Answered> {
  const found = await outcome;
  return found.kind === "answer" ? then(found.body) : found;
}

/** What the fields hold when an operation runs. */
interface Fields {
  readonly dataset: string;
  readonly manifest: string;
  readonly descriptor: string;
  readonly file: File | null;
}

/** The answer's node of the last upload that was done. */
let uploaded: JsonOut = null;

/** Send the file to the dataset's uploads; no file is an empty one. */
async function upload({ dataset, file }: Fields): Promise<UploadOutcome> {
  const outcome = await (file === null ? Promise.resolve({ kind: "unsent", why: "empty" } as const) : operator.upload({ dataset, file, original: file.name, name: null }));
  uploaded = outcome.kind === "done" ? outcome.uploaded : uploaded;
  return outcome;
}

/** Confirm or remove one field of a descriptor of the open session's draft. */
function edited(op: "confirm" | "remove", pointer: string, { dataset, descriptor }: Fields): Promise<Answered> {
  return read(operator.dataset(dataset), (state) =>
    read(operator.descriptors(member(state, "session"), null), (part) =>
      read(operator.descriptor(member(state, "session"), first(part, "descriptors", "descriptor", descriptor)), (shown) => read(operator.previewEdit(op, shown, first(shown, "fields", "pointer", pointer), null), (preview) => operator.change(preview))),
    ),
  );
}

/** The names of the operations the harness drives: its buttons' keys and labels, literals (D429). */
const OPERATION_NAMES = ["datasets", "dataset", "queue", "open", "confirm", "remove", "publish", "discard", "withdraw", "take_over", "reject", "accept", "queue_at", "take_over_copy", "held", "upload", "import_uploaded", "import"] as const;

/** The operations the harness drives, by the name of their button. */
const OPERATIONS: Readonly<Record<(typeof OPERATION_NAMES)[number], (fields: Fields) => Promise<Answered>>> = {
  datasets: () => operator.datasets(),
  dataset: ({ dataset }) => operator.dataset(dataset),
  queue: ({ dataset }) => operator.queue(dataset),
  open: ({ dataset }) => read(operator.dataset(dataset), (state) => operator.open(state)),
  // What the edit would change, asked of the descriptor as the draft holds it, and then the edit (D481).
  confirm: (fields) => edited("confirm", "/label", fields),
  remove: (fields) => edited("remove", "/definition", fields),
  // The state, then its draft's changes, whose listing the discard, or the publish, is sent from (D465, D479).
  discard: ({ dataset }) => read(operator.dataset(dataset), (state) => read(operator.changes(member(state, "session")), (listing) => operator.discard(listing))),
  publish: ({ dataset }) => read(operator.dataset(dataset), (state) => read(operator.changes(member(state, "session")), (listing) => operator.publish(listing))),
  // What the withdrawal of the release with this manifest would change, and then the withdrawal (D490).
  withdraw: ({ dataset, manifest }) => read(operator.dataset(dataset), (state) => read(operator.withdrawal(first(state, "labels", "manifest", manifest)), (preview) => operator.withdraw(preview))),
  take_over: ({ dataset }) => read(operator.dataset(dataset), (state) => operator.takeOver(member(state, "session"))),
  reject: ({ dataset, descriptor }) => read(operator.queue(dataset), (queue) => operator.rejectProposal(first(queue, "proposals", "descriptor", descriptor))),
  accept: ({ dataset, descriptor }) => read(operator.queue(dataset), (queue) => read(operator.preview(first(queue, "proposals", "descriptor", descriptor)), (preview) => operator.acceptProposal(preview))),
  queue_at: ({ dataset, manifest }) => read(operator.dataset(dataset), (state) => operator.queueAt(first(state, "labels", "manifest", manifest))),
  held: ({ dataset }) => read(operator.dataset(dataset), (state) => Promise.resolve({ kind: "held", holds: operator.held(member(state, "session")) })),
  upload,
  import_uploaded: () => operator.importUploaded(uploaded),
  import: async (fields) => {
    const outcome = await upload(fields);
    return outcome.kind === "done" ? operator.importUploaded(outcome.uploaded) : outcome;
  },
  // A copy of the session's node (its own members, boxes and all): no node the client decoded, so
  // refused before anything is sent (D425's run-time oracle for a forged input).
  take_over_copy: ({ dataset }) => read(operator.dataset(dataset), (state) => operator.takeOver(Object.fromEntries(Object.entries(member(state, "session") ?? {})))),
};

/** The corpus through every component that opens a box. */
function Corpus({ segments }: { readonly segments: readonly BoxedSegment[] }) {
  const boxes = segments.map((segment) => (segment.kind === "text" ? segment.text : segment.data));
  return (
    <div data-corpus="">
      {boxes.map((box, index) => (
        <p key={keyOf(index)}>
          <Text value={box} /> <Ref value={box} />
        </p>
      ))}
      <p>
        <Segments value={segments} />
      </p>
      <select aria-label="corpus list">
        {boxes.map((box, index) => (
          <Option key={keyOf(index)} label={box} name={box} at={keyOf(index)} />
        ))}
      </select>
    </div>
  );
}

/** The codes of a refusal: a write's are in its answer's refusals, as the walk boxed them (D464). */
function codesOf(outcome: Answered | undefined): string {
  if (outcome === undefined) {
    return "";
  }
  return "refusals" in outcome ? outcome.refusals.map((refusal) => kindOf(refusal.code, "RefusalCode") ?? "").join(" ") : "codes" in outcome ? outcome.codes.join(" ") : "";
}

interface Shown {
  readonly outcome: Answered;
  readonly holds: boolean | null;
  readonly decoded: number;
  readonly runs: number;
}

export default function Harness() {
  const [count, setCount] = useState<number | null>(null);
  const [shown, setShown] = useState<Shown | null>(null);
  const [segments, setSegments] = useState<readonly BoxedSegment[] | null>(null);
  const runs = useRef(0);
  const dataset = useRef<HTMLInputElement>(null);
  const manifest = useRef<HTMLInputElement>(null);
  const descriptor = useRef<HTMLInputElement>(null);
  const file = useRef<HTMLInputElement>(null);
  const outcome = shown?.outcome;
  return (
    <p data-harness="">
      {HARNESS_MARKER}
      <button
        type="button"
        aria-label="oracle"
        data-oracle={count ?? ""}
        onClick={() => {
          void exercise().then(setCount);
        }}
      />
      <button
        type="button"
        aria-label="corpus"
        onClick={() => {
          setSegments(corpus());
        }}
      />
      {segments === null ? null : <Corpus segments={segments} />}
      <input ref={dataset} aria-label="dataset" type="text" autoComplete="off" />
      <input ref={manifest} aria-label="manifest" type="text" autoComplete="off" />
      <input ref={descriptor} aria-label="descriptor" type="text" autoComplete="off" />
      <input ref={file} aria-label="file" type="file" />
      {OPERATION_NAMES.map((name) => (
        <button
          key={name}
          type="button"
          aria-label={name}
          onClick={() => {
            const [chosen = null] = file.current?.files ?? [];
            const fields = { dataset: dataset.current?.value ?? "", manifest: manifest.current?.value ?? "", descriptor: descriptor.current?.value ?? "", file: chosen };
            void OPERATIONS[name](fields).then((found) => {
              runs.current += 1;
              setShown({ outcome: found, holds: found.kind === "held" ? found.holds : null, decoded: decodedCount(), runs: runs.current });
            });
          }}
        />
      ))}
      <output
        aria-label="outcome"
        data-runs={shown?.runs ?? 0}
        data-kind={outcome?.kind ?? ""}
        data-status={outcome !== undefined && "status" in outcome ? outcome.status : ""}
        data-codes={codesOf(outcome)}
        data-reason={outcome !== undefined && "reason" in outcome ? outcome.reason : ""}
        data-what={outcome?.kind === "invalid" ? outcome.what : ""}
        data-why={outcome !== undefined && "why" in outcome ? outcome.why : ""}
        data-holds={shown === null || shown.holds === null ? "" : shown.holds ? "yes" : "no"}
        data-decoded={shown?.decoded ?? ""}
      />
    </p>
  );
}
