/**
 * What is said of an import (D473): in its confirmation, while its file is sent, while it is made, and once it has
 * ended or the page has locked. The import is prepared and sent by the seam here, on the whole operator entry, whose
 * notices of a write are the ones held; the screen that offers one is `import.test.tsx`'s (D474).
 *
 * Mutants, each killed here: an import whose answer was lost told as not made, or its file's loss as an import of
 * which nothing is known; the words of one phase for another's, those between the two requests included; a server's
 * reason left out, or said to refuse an import of which nothing is known; a sentence left out; a lock's words without the other
 * operator's release; the dataset, the file's name or the release's name in what is told after a lock; a read offered
 * of a dataset that was never made; an own import not named beside a busy dataset, or named where none is in doubt.
 */
import { act } from "react";
import { flushSync } from "react-dom";
import { describe, expect, it, vi } from "vitest";

import { fates, type Prepared, prepareImport, sendPrepared, SLOW_MS } from "../../src/api/writes";
import { operator } from "../../src/api/operator";
import { REFUSED, UNSETTLED } from "../../src/layout/Refusal";
import { AGAIN, EARLY, OWN, TITLES, TOLD, WITHDRAWN, WORDS } from "../../src/operator/Fate";
import { EARLY as LOCKED_EARLY, TOLD as LOCKED, WITHDRAWN as LOCKED_WITHDRAWN } from "../../src/operator/LockedFate";
import { ACTIONS, LABELS, SAID, Sure, TITLES as PARTS, UNSENT, WORDS as SURE } from "../../src/operator/Sure";
import { bare, buttons, holding, never, opened, press, refusal, reply, said, type Server, server, settle, TOKEN } from "./operator-support";
import { render } from "./render";

const ACTIVITY = "after ten minutes without a key, a click, the wheel, a touch or a change in a field; moving the mouse does not count.";

const LOST = "If the dataset is there and every release of it was withdrawn, this import may have published one of them: do not import the file again, under any id, before you know why.";
const BEFORE = "An earlier import of this file may have published one of them: before you import it again, under any id, find out why it was withdrawn.";

/** What a person must be told, from D473 and its plan and never from the tables held: each sentence with its reason. */
const MUST = {
  confirm: {
    imports: ["The file is sent to the server and then imported as a release of this dataset, which is published at once: readers see it."],
    // What is public the moment it is done, and that nothing limits it (D474).
    "readers-see": [
      "Take all of it as seen by readers from then on: the dataset's id and its name, the names of its tables and columns, its values and counts, and the ids of its rows.",
      "They also see the file's SHA-256, by which anyone who has the same file knows it.",
    ],
    "no-limit": ["The import sets no limit on what readers see.", "One can be set only afterwards, by publishing another release from a curation session; this one can still be read until it is withdrawn."],
    "file-stays": ["The server keeps the file, even where the import is refused.", "No command deletes the file of a dataset that has no release."],
    // The lock's rule, before the send.
    locks: [
      "If this page locks or closes while the file is being sent, the sending stops and nothing is imported.",
      "If it locks or closes while the import is being made, the import goes on, and this page cannot say how it ended.",
      `The page locks ${ACTIVITY}`,
    ],
  },
  uploading: {
    out: ["The file is being sent to the server.", "Nothing is imported until all of it has arrived.", "If this page locks or closes before that, the sending stops and nothing is imported."],
    slow: [
      "The file is still being sent, or the server has not answered yet: a large file can take many minutes.",
      "Nothing is imported until all of it has arrived.",
      "If this page locks or closes before that, the sending stops and nothing is imported.",
      `It locks ${ACTIVITY}`,
    ],
    unknown: ["Nothing was imported: no answer that this page can use came, so the import of the file was not sent.", "The file may be on the server.", "A file that changed after it was chosen can be why.", "To try again, choose the file again."],
  },
  uploaded: {
    out: ["The file is on the server.", "Its import has not been sent yet, and nothing is imported."],
    slow: ["The file is on the server.", "Its import has not been sent yet, and nothing is imported."],
    unknown: ["Nothing was imported: the file reached the server and can still be there, and its import was not sent.", "To try again, choose the file again."],
  },
  // It is told once it has ended, and never while it is out.
  changed: {
    unknown: [
      "Nothing was imported: the file changed while it was being sent, or cannot be read any more, so its import was not sent.",
      "What reached the server can stay there, and it can be a mixture of the file before and after the change.",
      "To try again, choose the file again.",
    ],
  },
  importing: {
    out: [
      "The file is on the server, and its import is being made.",
      "Nothing is known of it yet.",
      "If this page locks or closes now, the import goes on, and this page cannot say how it ended.",
    ],
    slow: [
      "No answer has come in 45 seconds, and nothing is known of this import yet: a large file can take many minutes.",
      "This page goes on waiting, and sends no other write until it ends.",
      "If this page locks or closes, the import goes on, and this page cannot say how it ended.",
      `It locks ${ACTIVITY}`,
    ],
    done: ["The file was imported, and its release is published: readers see it now.", "Read the dataset again to see it."],
    refused: ["The server refused this import, so nothing was imported.", "A file that reached the server can stay there.", "To try again, choose the file again."],
    gone: [
      "The server refused this import, so nothing was imported: a release of the dataset is published already, by another operator or by an earlier import of yours.",
      "Read the dataset before you go on.",
      // The way that there is: an operator who meant a new release has it nowhere on these screens (D474).
      "This page imports no new release of a dataset; the command line does.",
      // Under the names that are there: a file is often called otherwise on a disk.
      "There, aibi replaces <dataset> shows its latest release: the manifest, the dataset's name and its tables' names.",
      "To send a file over that release and no other: aibi reimport --upload --original-name=<file name> --name=<dataset's name> --expected=<manifest> -- <dataset> <file>.",
      "The file name is its table's name with the ending of the file.",
    ],
    "not-made": [
      "Nothing was imported: the server refused this page's request before it did anything.",
      "A file that reached the server can stay there.",
      "To try again, choose the file again.",
    ],
    unknown: [
      "Nothing is known of this import.",
      // A 500 that still publishes, and a lost answer.
      "It may still be running, and its release can appear later: that none is there yet does not say that it failed.",
      // A second id for the same file would be a second dataset.
      "Read the datasets before you import again, and do not import the file under another id until this is settled.",
      "A new release there may also be another operator's.",
      // And one withdrawn since would be there for readers once more.
      LOST,
    ],
  },
  // D472's: the id is taken by a dataset that readers see nothing of, so the list is what to read, and there is one more way.
  withdrawn: [
    "The server refused this import, so nothing was imported: there is a dataset with this id, and every release of it was withdrawn.",
    "A file that reached the server can stay there.",
    "Read the list of datasets again before you go on.",
    BEFORE,
    "To import the file, give another id, or import it under this one from the command line, with the names it was to have here: aibi import --after-withdrawal --upload --original-name=<file name> --name=<dataset's name> -- <dataset> <file>.",
  ],
  lockedWithdrawn: [
    "The server refused an import sent before this page locked, so nothing was imported: there is a dataset with that id, and every release of it was withdrawn.",
    BEFORE,
    "To import the file, give another id, or import it under that one from the command line, with the names it was to have here: aibi import --after-withdrawal --upload --original-name=<file name> --name=<dataset's name> -- <dataset> <file>.",
  ],
  // An answer that settles nothing, shown with what the server says in it.
  unsettled: ["The server answered, and its answer does not say what became of the request:"],
  own: ["If the server names no open session above, what holds the dataset may be an import that this page sent before and of which nothing is known: it may still be running, and may still publish."],
  locked: {
    interrupted: [
      "An import was out when the page locked.",
      "It may still be running, and its release can appear later: that none is there yet does not say that it failed.",
      "Read the datasets before you import again, and do not import the file under another id until this is settled.",
      "A new release there may also be another operator's.",
      LOST,
    ],
    unknown: [
      "Nothing is known of an import sent before this page locked.",
      "It may still be running, and its release can appear later: that none is there yet does not say that it failed.",
      "Read the datasets before you import again, and do not import the file under another id until this is settled.",
      "A new release there may also be another operator's.",
      LOST,
    ],
    done: ["An import sent before this page locked was made: its release is published, and readers see it."],
    refused: ["The server refused an import sent before this page locked, so nothing was imported.", "A file that reached the server can stay there."],
    gone: ["The server refused an import sent before this page locked, so nothing was imported: a release of the dataset was published already."],
    "not-made": ["Nothing was imported: this page's request was refused before the server did anything.", "A file that reached the server can stay there."],
    unsent: ["An import was not sent: this page locked first.", "Nothing was imported."],
  },
  lockedEarly: {
    uploading: [
      "The file of an import was being sent before this page locked, and its import was not.",
      "Nothing was imported.",
      "The file may be on the server.",
      "To import it, choose it again after unlocking.",
    ],
    uploaded: ["The file of an import was sent before this page locked, and its import was not.", "Nothing was imported.", "The file reached the server and can still be there.", "To import it, choose it again after unlocking."],
    changed: [
      "The file of an import sent before this page locked changed while it was being sent, or could not be read any more, so its import was not sent.",
      "Nothing was imported.",
      "What reached the server can stay there.",
      "To import the file, choose it again after unlocking.",
    ],
  },
} as const;

/** A table's words as the page has them, against the sentences above. */
const joined = (table: Readonly<Record<string, readonly string[]>>): Record<string, string> => Object.fromEntries(Object.entries(table).map(([key, sentences]) => [key, sentences.join(" ")]));

const FILE = "private_zebra.csv";
const RELEASE = "Zebra crossings";
const HEX = "ab".repeat(32);

function prepared(dataset = "orchard"): Prepared {
  const made = prepareImport({ dataset, file: new File(["tree\n1\n"], FILE), original: FILE, name: RELEASE });
  if ("kind" in made) {
    throw new Error(made.why);
  }
  return made;
}

const uploadedJson = (dataset = "orchard"): string => JSON.stringify({ dataset, upload: `${HEX}.csv`, bytes: 7 });
const publishedJson = (dataset = "orchard"): string => JSON.stringify({ dataset, label: 1, manifest: `sha256:${"c".repeat(64)}`, notes: [], changes: [] });

type Given = () => Response | Promise<Response>;
const lost: Given = () => Promise.reject(new TypeError("Failed to fetch"));

/** A server that answers the two requests so. */
function serving(page: Server, upload: Given, made: Given): void {
  const read = page.answer;
  page.answer = (url) => (url.includes("/uploads") ? upload() : url.endsWith("/import") ? made() : read(url));
}

async function sends(given: Prepared): Promise<void> {
  await act(async () => {
    void sendPrepared(given);
    await Promise.resolve();
  });
  await settle();
}

const lines = (container: Element): string[] => [...container.querySelectorAll(".fate")].map((one) => one.querySelector("p")?.textContent ?? "");

describe("the words of an import", () => {
  it("each table says every sentence it must and no other, in this order", () => {
    expect({ imports: SAID.imports, "readers-see": SAID["readers-see"], "no-limit": SAID["no-limit"], "file-stays": SAID["file-stays"], locks: SAID.locks }).toEqual(joined(MUST.confirm));
    expect(TOLD.import_dataset).toEqual(joined(MUST.importing));
    expect(EARLY).toEqual({ uploading: joined(MUST.uploading), uploaded: joined(MUST.uploaded), changed: joined(MUST.changed) });
    expect([WITHDRAWN, LOCKED_WITHDRAWN]).toEqual([MUST.withdrawn.join(" "), MUST.lockedWithdrawn.join(" ")]);
    expect(OWN).toBe(MUST.own.join(" "));
    expect(UNSETTLED).toBe(MUST.unsettled.join(" "));
    expect(LOCKED.import_dataset).toEqual(joined(MUST.locked));
    expect(LOCKED_EARLY).toEqual(joined(MUST.lockedEarly));
  });

  it("what made nothing says so, and what may have made something never does", () => {
    const nothing = /\bnothing (?:was|is) imported\b/iu;
    const early = [...Object.values(EARLY).flatMap((words) => Object.values(words)), ...Object.values(LOCKED_EARLY)];
    const { out, slow, done, unknown, ...none } = TOLD.import_dataset;
    const { interrupted, unknown: lockedUnknown, done: lockedDone, ...lockedNone } = LOCKED.import_dataset;
    for (const text of [...early, ...Object.values(none), ...Object.values(lockedNone), WITHDRAWN, LOCKED_WITHDRAWN]) {
      expect(text).toMatch(nothing);
    }
    for (const text of [out, slow, done, unknown, interrupted, lockedUnknown, lockedDone]) {
      expect(text).not.toMatch(nothing);
    }
    expect(`${out} ${slow}`).toContain(String(SLOW_MS / 1000));
  });

  it("an import that did not leave the page says why, and what to do", () => {
    expect(UNSENT.import_dataset).toEqual({
      busy: "Not sent: another write is still waiting for its answer. What became of it is told at the top of these screens; this one can be sent once that one has ended.",
      spent: "Not sent: this import was sent already. What became of it is told at the top of these screens. To send the file again, choose it again.",
      locked: "Not sent: this page is locked.",
      refused: "Not sent: the file, its name or the dataset's id is not one this page can send, or the page was locked after this was shown. Choose the file again.",
    });
  });
});

describe("the confirmation of an import", () => {
  it("shows the dataset, the file chosen, its size and format, its name for the server and what that names, the release's name, what it does and the lock's rule, and then the button; its press sends both requests", async () => {
    const page = server();
    await act(async () => {
      await operator.unlock(TOKEN, "Ada");
    });
    serving(page, () => reply(200, uploadedJson()), () => reply(200, publishedJson()));
    const closed = vi.fn();
    const shown = await render(<Sure prepared={prepared()} onClose={closed} />);
    const text = said(shown.container);
    let from = 0;
    for (const part of [
      PARTS.where, LABELS.dataset, "orchard",
      PARTS.file, LABELS.chosen, FILE, LABELS.size, "7 bytes", LABELS.format, "csv", LABELS["file-name"], FILE, SAID["names-table"], LABELS["release-name"], RELEASE,
      PARTS.consequence, MUST.confirm.imports.join(" "), MUST.confirm["readers-see"].join(" "), MUST.confirm["no-limit"].join(" "), MUST.confirm["file-stays"].join(" "), MUST.confirm.locks.join(" "), LABELS["recorded-as"], "Ada",
      ACTIONS.import_dataset.send, SURE.cancel,
    ]) {
      const at = text.indexOf(bare(part), from);
      expect(at, part).toBeGreaterThanOrEqual(from);
      from = at + bare(part).length;
    }
    const posts = (): string[] => page.sent.filter((request) => request.method === "POST").map((request) => request.url);
    expect(posts()).toEqual([]);
    await press(shown.container, ACTIONS.import_dataset.send);
    await settle();
    expect(posts()).toEqual(["/operator/datasets/orchard/uploads?extension=csv", "/operator/datasets/orchard/import"]);
    expect(closed.mock.calls).toEqual([[true, true]]);
    shown.unmount();
    page.end();
  });

  it("with no name for the release, says what the server names it after", async () => {
    const page = server();
    await act(async () => {
      await operator.unlock(TOKEN, "Ada");
    });
    const made = prepareImport({ dataset: "orchard", file: new File(["a"], FILE), original: FILE, name: null });
    if ("kind" in made) {
      throw new Error(made.why);
    }
    const shown = await render(<Sure prepared={made} onClose={() => undefined} />);
    expect(said(shown.container)).toContain(bare("none given: it is named after the file's name as the server is given it, without the ending"));
    shown.unmount();
    page.end();
  });
});

describe("what became of an import", () => {
  const CASES: readonly (readonly [string, Given, Given, readonly string[], readonly string[], boolean])[] = [
    // What answers, what is told before a lock and after one, and whether the dataset is there to be read again.
    ["the file is being sent", never, never, MUST.uploading.out, MUST.lockedEarly.uploading, false],
    ["the sending was lost", lost, never, MUST.uploading.unknown, MUST.lockedEarly.uploading, false],
    ["the server had no place for the file", () => reply(503, refusal("LIMIT_EXCEEDED")), never, MUST.importing.refused, MUST.locked.refused, false],
    ["the server failed at the file", () => reply(500, "{}"), never, MUST.uploading.unknown, MUST.lockedEarly.uploading, false],
    ["the file was refused", () => reply(413, refusal("LIMIT_EXCEEDED")), never, MUST.importing.refused, MUST.locked.refused, false],
    ["the import is being made", () => reply(200, uploadedJson()), never, MUST.importing.out, MUST.locked.interrupted, false],
    ["the import's answer was lost", () => reply(200, uploadedJson()), lost, MUST.importing.unknown, MUST.locked.unknown, true],
    ["the import came twice", () => reply(200, uploadedJson()), () => reply(409, refusal("ALREADY_SENT")), MUST.importing.unknown, MUST.locked.unknown, true],
    ["the server failed at the import", () => reply(200, uploadedJson()), () => reply(500, refusal("INTERNAL_ERROR")), MUST.importing.unknown, MUST.locked.unknown, true],
    ["the server had no place for the import", () => reply(200, uploadedJson()), () => reply(503, refusal("LIMIT_EXCEEDED", { limit: { name: "concurrent_imports", max: 2 } })), MUST.importing.refused, MUST.locked.refused, false],
    ["the server gave another limit at the import", () => reply(200, uploadedJson()), () => reply(503, refusal("LIMIT_EXCEEDED", { limit: { name: "tool_seconds", max: 2 } })), MUST.importing.unknown, MUST.locked.unknown, true],
    ["every release of the dataset was withdrawn", () => reply(200, uploadedJson()), () => reply(409, refusal("PROTECTION_LOST")), MUST.withdrawn, MUST.lockedWithdrawn, true],
    ["the import's answer is of another dataset", () => reply(200, uploadedJson()), () => reply(200, publishedJson("grove")), MUST.importing.unknown, MUST.locked.unknown, true],
    ["the import was refused", () => reply(200, uploadedJson()), () => reply(422, refusal("CONFLICT")), MUST.importing.refused, MUST.locked.refused, false],
    ["a release was there", () => reply(200, uploadedJson()), () => reply(409, refusal("DATASET_EXISTS")), MUST.importing.gone, MUST.locked.gone, true],
    ["the import was made", () => reply(200, uploadedJson()), () => reply(200, publishedJson()), MUST.importing.done, MUST.locked.done, true],
  ];

  it.each(CASES)("%s: told before a lock and after it as what it is, and after it with nothing that was chosen", async (_what, upload, made, before, afterwards, read) => {
    const page = server();
    const shown = await opened();
    serving(page, upload, made);
    await sends(prepared());
    expect(lines(shown.container)).toEqual([before.join(" ")]);
    expect(bare(shown.container.querySelector(".fate h2")?.textContent ?? "")).toBe(bare(`${TITLES.import_dataset} ${WORDS.of} orchard`));
    expect(buttons(shown.container, AGAIN.dataset).length).toBe(read ? 1 : 0);
    await act(async () => {
      operator.forget();
      await Promise.resolve();
    });
    await settle();
    expect(lines(shown.container)).toEqual([afterwards.join(" ")]);
    expect(["orchard", "zebra", "Zebra", HEX, TOKEN].map((text) => holding(shown.container, text))).toEqual([0, 0, 0, 0, 0]);
    page.end();
  });

  it("a file that changed while it was sent is told as such, before a lock and after one, with nothing to read again", async () => {
    const page = server();
    const shown = await opened();
    serving(page, () => reply(200, uploadedJson()), never);
    const file = new File(["tree\n1\n"], FILE);
    file.slice = () => Object.assign(new Blob(["t"]), { arrayBuffer: () => Promise.reject(new DOMException("unreadable", "NotReadableError")) });
    const made = prepareImport({ dataset: "orchard", file, original: FILE, name: RELEASE });
    if ("kind" in made) {
      throw new Error(made.why);
    }
    await sends(made);
    expect(lines(shown.container)).toEqual([MUST.changed.unknown.join(" ")]);
    expect(buttons(shown.container, AGAIN.dataset)).toHaveLength(0);
    await act(async () => {
      operator.forget();
      await Promise.resolve();
    });
    await settle();
    expect(lines(shown.container)).toEqual([MUST.lockedEarly.changed.join(" ")]);
    page.end();
  });

  it("a page that got no CSRF token sent nothing, and says that nothing was imported", async () => {
    const page = server();
    const shown = await opened();
    page.csrf = () => reply(500, "{}");
    await sends(prepared());
    expect(lines(shown.container)).toEqual([MUST.uploading.unknown.join(" ")]);
    expect(page.sent.filter((request) => request.method === "POST")).toEqual([]);
    page.end();
  });

  it("a server with no place free: its reason and when to try again are shown, at the file and at the import as a refusal; a failure at the import, as an answer that settles nothing", async () => {
    const page = server();
    const shown = await opened();
    const full: Given = () => new Response(refusal("LIMIT_EXCEEDED", { limit: { name: "concurrent_imports", max: 2 } }), { status: 503, headers: { "Content-Type": "application/json", "Retry-After": "30" } });
    const reason = ["LIMIT_EXCEEDED", "concurrent_imports", "Try again after 30 seconds"];
    const has = (texts: readonly string[]): boolean[] => texts.map((text) => said(shown.container).includes(bare(text)));
    serving(page, full, never);
    await sends(prepared());
    expect(lines(shown.container)).toEqual([MUST.importing.refused.join(" ")]);
    expect(has([...reason, REFUSED, UNSETTLED])).toEqual([true, true, true, true, false]);
    // What a screen reader calls each block of a server's words.
    const named = (): (string | null)[] => [...shown.container.querySelectorAll(".fate section.refused")].map((one) => one.getAttribute("aria-label"));
    expect(named()).toEqual(["refused"]);
    serving(page, () => reply(200, uploadedJson()), full);
    await sends(prepared());
    expect([lines(shown.container), named(), has([...reason, REFUSED, UNSETTLED])]).toEqual([[MUST.importing.refused.join(" ")], ["refused"], [true, true, true, true, false]]);
    const failed: Given = () => new Response(refusal("INTERNAL_ERROR"), { status: 500, headers: { "Content-Type": "application/json", "Retry-After": "30" } });
    serving(page, () => reply(200, uploadedJson()), failed);
    await sends(prepared());
    // Nothing is known of this one, so it is never said to be refused.
    expect(lines(shown.container)).toEqual([MUST.importing.refused.join(" "), MUST.importing.unknown.join(" ")]);
    const second = shown.container.querySelectorAll(".fate")[1];
    expect(named()).toEqual(["refused", "answered"]);
    const text = bare(second?.textContent ?? "");
    expect(["INTERNAL_ERROR", "Try again after 30 seconds", UNSETTLED, REFUSED].map((one) => text.includes(bare(one)))).toEqual([true, true, true, false]);
    // A lock leaves nothing of what the server said.
    await act(async () => {
      operator.forget();
      await Promise.resolve();
    });
    await settle();
    expect(has(["concurrent_imports", "INTERNAL_ERROR", UNSETTLED])).toEqual([false, false, false]);
    page.end();
  });

  it("the words between the two requests are the ones of a file that arrived, and of nothing imported", async () => {
    const page = server();
    const shown = await opened();
    serving(page, () => reply(200, uploadedJson()), never);
    const seen = new Set<string>();
    const stop = fates.subscribe(() => {
      // Drawn at once: the step after this one comes with no turn between.
      flushSync(() => undefined);
      const [fate] = fates.live();
      if (fate?.state.kind === "out") {
        seen.add(`${String(fate.state.phase)}: ${lines(shown.container).join()}`);
      }
    });
    await sends(prepared());
    stop();
    expect([...seen]).toEqual((["uploading", "uploaded", "importing"] as const).map((phase) => `${phase}: ${MUST[phase].out.join(" ")}`));
    page.end();
  });

  it("a lock between the two is told as a file that is on the server, and as nothing imported", async () => {
    const page = server();
    const shown = await opened();
    serving(page, () => reply(200, uploadedJson()), never);
    const stop = fates.subscribe(() => {
      const [fate] = fates.live();
      if (fate?.state.kind === "out" && fate.state.phase === "uploaded") {
        operator.forget();
      }
    });
    await sends(prepared());
    stop();
    await settle();
    expect(lines(shown.container)).toEqual([MUST.lockedEarly.uploaded.join(" ")]);
    page.end();
  });

  it("a busy dataset: the page's own import of which nothing is known is named, and only where there is one", async () => {
    const page = server();
    const shown = await opened();
    const busy: Given = () => reply(409, refusal("DATASET_BUSY"));
    serving(page, () => reply(200, uploadedJson()), busy);
    await sends(prepared());
    expect([lines(shown.container), said(shown.container).includes(bare(OWN))]).toEqual([[MUST.importing.refused.join(" ")], false]);
    serving(page, () => reply(200, uploadedJson()), lost);
    await sends(prepared());
    serving(page, () => reply(200, uploadedJson()), busy);
    await sends(prepared());
    expect(lines(shown.container)).toEqual([MUST.importing.unknown.join(" "), MUST.importing.refused.join(" ")]);
    expect(said(shown.container).split(bare(OWN)).length - 1).toBe(1);
    page.end();
  });

  it("45 seconds of either phase are told in the one line, in its phase's words", async () => {
    const page = server();
    const shown = await opened();
    let arrive: (response: Response) => void = () => undefined;
    serving(page, () => new Promise((resolve) => (arrive = resolve)), never);
    const given = prepared();
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"], shouldAdvanceTime: true });
    try {
      await sends(given);
      const region = shown.container.querySelector('.fate [role="status"]');
      const wait = (): Promise<void> =>
        act(async () => {
          await vi.advanceTimersByTimeAsync(SLOW_MS);
        });
      await wait();
      expect(region?.textContent).toBe(MUST.uploading.slow.join(" "));
      arrive(reply(200, uploadedJson()));
      await settle();
      expect(region?.textContent).toBe(MUST.importing.out.join(" "));
      await wait();
      expect(region?.textContent).toBe(MUST.importing.slow.join(" "));
      expect(shown.container.querySelector('.fate [role="status"]')).toBe(region);
      // Nothing to press while it is out.
      expect(shown.container.querySelectorAll(".fate button")).toHaveLength(0);
    } finally {
      vi.useRealTimers();
    }
    expect(fates.live()).toHaveLength(1);
    page.end();
  });
});
