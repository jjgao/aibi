/**
 * What a notice of a write points to, it shows (D479): every notice there is, by its operation and its state, laid out by the
 * component that shows them, a state that no answer of a server brings to an unlocked page among them (`not-made`, whose answer
 * locks it). The states are given to the component as the seam would give them; that they come so is `fate.test.tsx`'s,
 * `publish.test.tsx`'s and `writes.test.ts`'s to hold.
 *
 * Mutants: the session's number left off a take-over that was refused, or not made, or off any write of which nothing is
 * known; the manifest left off a publish of which nothing is known; a notice that says "below" of something else; the field or
 * the descriptor of an edit cut in its notice's heading.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it, vi } from "vitest";

import { boxText } from "../../src/api/box";
import type { About, Fate, FateState } from "../../src/api/writes";
import { ASKS, EARLY, Fates, TITLES, TOLD, UNCHANGED, WITHDRAWN, WORDS } from "../../src/operator/Fate";
import { NO_IMPORT } from "../../src/operator/Import";
import { ASKS as LOCKED_ASKS, TOLD as LOCKED, UNCHANGED as LOCKED_UNCHANGED, WITHDRAWN as LOCKED_WITHDRAWN } from "../../src/operator/LockedFate";
import { CLI_LATEST, LATEST, ToReplace } from "../../src/operator/Ways";
import { bare, boxed, OPEN, proposal, queueJson, said, sentName, STATE } from "./operator-support";
import { render } from "./render";

const LIVE = vi.hoisted((): { fates: readonly unknown[] } => ({ fates: [] }));
vi.mock("../../src/api/writes", async (original) => {
  const real = await original<typeof import("../../src/api/writes")>();
  return { ...real, fates: { ...real.fates, live: () => LIVE.fates } };
});

const TREES = "tab:trees";
const { session } = boxed("dataset_state", STATE);
const [asked] = boxed("queue", queueJson({ proposals: [proposal({ id: 41, descriptor: TREES })] })).proposals;
if (session === null || asked === undefined) {
  throw new Error("no session or no proposal in the fixtures");
}
const MANIFEST = `sha256:${"c".repeat(64)}`;
/** One write of every operation. */
const ABOUT: Readonly<Record<Fate["operation"], About>> = {
  import_dataset: { operation: "import_dataset" },
  reimport: { operation: "reimport", replaced: { label: session.session, release: boxText(MANIFEST) }, sent: { original: sentName("trees.csv"), name: sentName("The trees") } },
  open: { operation: "open" },
  accept: { operation: "accept", proposal: asked.id, descriptor: asked.descriptor, session: session.session },
  reject: { operation: "reject", proposal: asked.id, descriptor: asked.descriptor },
  take_over: { operation: "take_over", session: session.session },
  publish: { operation: "publish", draft: boxText(MANIFEST), session: session.session },
  discard: { operation: "discard", session: session.session },
  confirm: { operation: "confirm", session: session.session, descriptor: boxText(TREES), pointer: boxText("/label") },
  remove: { operation: "remove", session: session.session, descriptor: boxText(TREES), pointer: boxText("/definition") },
  remove_descriptor: { operation: "remove_descriptor", session: session.session, descriptor: boxText(TREES), pointer: null },
  set: { operation: "set", session: session.session, descriptor: boxText(TREES), pointer: boxText("/label") },
};

const refused = { kind: "refused", status: 409, refusals: [], retryAfter: null } as const;
const STATES: readonly FateState[] = [
  { kind: "out", slow: false },
  { kind: "out", slow: true },
  { kind: "done" },
  { ...refused, gone: false },
  { ...refused, gone: true },
  { kind: "not-made" },
  { kind: "unknown" },
];
/** A re-import's, besides: one that the server asks about, and one that gives the latest release again (D475). */
const REIMPORTS: readonly FateState[] = [
  { ...refused, gone: false, asks: true },
  { ...refused, gone: false, unchanged: true },
];
/** An import's and a re-import's, besides: how far it had come, and one whose releases were all withdrawn. */
const IMPORTS: readonly FateState[] = [
  ...(["uploading", "uploaded", "importing"] as const).flatMap((phase): readonly FateState[] => [
    { kind: "out", slow: false, phase },
    { kind: "out", slow: true, phase },
    { kind: "unknown", phase },
  ]),
  { kind: "unknown", phase: "changed" },
  { ...refused, gone: true, withdrawn: true },
];

const moreOf = ({ operation }: About): readonly FateState[] => (operation === "import_dataset" ? IMPORTS : operation === "reimport" ? [...IMPORTS.filter((state) => !("withdrawn" in state)), ...REIMPORTS] : []);

const NUMBER = bare(`${WORDS.session} ${String(OPEN.session)}`);
const RELEASE = bare(`${WORDS.manifest} ${MANIFEST}`);
/** The command that prints the descriptor the write is of, and no other: of an accept and a rejection the proposal's, and of
 * an edit its own (`TREES`, which is the same one here). */
const COMMAND = bare(`${LATEST} ${CLI_LATEST} orchard ${TREES}.`);
/** Everything that a notice can point to, by the words that do, and how it stands there. */
const POINTS: readonly (readonly [words: string, shown: string])[] = [
  ["the session with the number below", NUMBER],
  ["with the manifest below", RELEASE],
  ["the command below", COMMAND],
  ["the one that was to be replaced, named below", bare(`${WORDS.replaced} @${String(OPEN.session)} · manifest ${MANIFEST}`)],
];

describe("what a notice is of", () => {
  it("an edit's names the descriptor and the field whole, however long, whatever became of it (D481)", async () => {
    const [descriptor, pointer] = [`trees.${"d".repeat(3_000)}e`, `/extensions/onco/${"p".repeat(3_000)}q`];
    for (const operation of ["confirm", "remove"] as const) {
      for (const state of STATES) {
        LIVE.fates = [{ operation, session: session.session, descriptor: boxText(descriptor), pointer: boxText(pointer), id: 1, dataset: boxText("orchard"), state }];
        const shown = await render(<Fates onAgain={() => undefined} />);
        expect(bare(shown.container.querySelector("legend")?.textContent ?? ""), `${operation}, ${state.kind}`).toBe(bare(`${TITLES[operation]} ${pointer} of ${descriptor} of the dataset orchard`));
        shown.unmount();
      }
    }
  });
});

describe("what a notice says is below", () => {
  it("R89: every notice that says so shows it, of every write and every state", async () => {
    const lines = new Set<string>();
    const pointing: string[] = [];
    for (const about of Object.values(ABOUT)) {
      for (const state of [...STATES, ...moreOf(about)]) {
        const fate = { ...about, id: 1, dataset: boxText("orchard"), state } as Fate;
        LIVE.fates = [fate];
        const shown = await render(<Fates onAgain={() => undefined} />);
        const line = shown.container.querySelector('[role="status"]')?.textContent ?? "";
        const rest = said(shown.container);
        const name = `${about.operation}, ${JSON.stringify(state)}`;
        lines.add(line);
        const points = POINTS.filter(([words]) => line.includes(words));
        for (const [words, there] of points) {
          expect(rest.includes(there), `${name}: ${words}`).toBe(true);
          expect(rest.indexOf(there), `${name}: ${words}`).toBeGreaterThan(rest.indexOf(bare(line)));
        }
        // Whatever else is said to be below is of neither kind, and has to be thought about here. The form of a typed text is
        // the page's and not the notice's, and is said to be there only if it is (D483: `typed-edits.test.tsx`).
        const rests = line.replace("from the form if it still stands below", "");
        expect(/\bbelow\b/u.test(points.reduce((left, [words]) => left.replaceAll(words, ""), rests)), name).toBe(false);
        if (points.length > 0) {
          pointing.push(`${about.operation} ${state.kind}`);
        }
        shown.unmount();
      }
    }
    expect(pointing).toEqual(["reimport unknown", "reimport unknown", "accept unknown", "reject unknown", "take_over refused", "take_over not-made", "take_over unknown", "publish unknown", "discard unknown", "confirm unknown", "remove unknown", "remove_descriptor unknown", "set unknown"]);
    // Every notice there is was laid out.
    const all = [...Object.values(TOLD), ...Object.values(EARLY)].flatMap((told): readonly string[] => Object.values(told));
    expect([...all, WITHDRAWN, ASKS, UNCHANGED].filter((text) => !lines.has(text))).toEqual([]);
  });

  it("every command that a notice names is one that the server's tests give to the command line, before a lock and after one (`notice-commands.json`)", async () => {
    const COMMANDS = /\baibi [a-z]+(?: --[a-z-]+(?:=<[a-z' ]+>)?| --| <[a-z]+>)*/gu;
    const named = new Map<string, Set<string>>();
    const names = (operation: string, text: string): void => {
      expect(text.split("aibi ").length - 1, text).toBe([...text.matchAll(COMMANDS)].length);
      for (const [command] of text.matchAll(COMMANDS)) {
        named.set(command, (named.get(command) ?? new Set()).add(operation));
      }
    };
    for (const about of Object.values(ABOUT)) {
      for (const state of [...STATES, ...moreOf(about)]) {
        LIVE.fates = [{ ...about, id: 1, dataset: boxText("orchard"), state }];
        const shown = await render(<Fates onAgain={() => undefined} />);
        names(about.operation, shown.container.textContent.replace(`orchard ${TREES}`, "<dataset> <descriptor>"));
        shown.unmount();
      }
      for (const text of Object.values(LOCKED[about.operation])) {
        names(about.operation, text);
      }
    }
    for (const text of [LOCKED_WITHDRAWN, NO_IMPORT.published, NO_IMPORT.withdrawn]) {
      names("import_dataset", text);
    }
    // What a dataset is re-imported with that this page does not re-import (R88a), whether or not one name keeps its own.
    for (const from of ["file", "source", "unsaid"] as const) {
      for (const name of [sentName("The trees"), null]) {
        const shown = await render(<ToReplace dataset={boxText("orchard")} manifest={boxText(MANIFEST)} name={name} from={from} />);
        names("not offered", shown.container.textContent);
        shown.unmount();
      }
    }
    names("reimport", LOCKED_ASKS);
    names("reimport", LOCKED_UNCHANGED);
    const listed = Object.fromEntries([...named].map(([command, operations]) => [command, [...operations].sort()]));
    expect(listed).toEqual(JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/notice-commands.json"), "utf8")));
  });

  it("R100: after a lock nothing is left to show, and no notice says that something is below", () => {
    expect(Object.values(LOCKED).flatMap((told): readonly string[] => Object.values(told)).filter((text) => /\bbelow\b/u.test(text))).toEqual([]);
  });
});
