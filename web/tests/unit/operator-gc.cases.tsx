/**
 * After a lock nothing holds an operator's answer: the cases (D462, R97), which `operator-gc.test.ts` runs in
 * a process started with `--expose-gc` and which no other run collects (the name is no test's). A `WeakRef`
 * to every node of what each place shows, taken while it is shown; then the lock, a forced collection,
 * and every one of them is gone. It is the half no scan can see: a closure, a store, the tab's queue of
 * calls, the link of a release to its decoded node.
 *
 * The controls: an answer kept in a module's variable, all of which is held; and one release kept from a
 * dataset's state, which is held alone, with its decoded node and what the two hold.
 */
import { act } from "react";
import { describe, expect, it } from "vitest";

import { idOfAddress } from "../../src/api";
import { BoxedMap, entriesOf, isServerNumber, ServerText } from "../../src/api/box";
import { linkedOf } from "../../src/api/link";
import { operator } from "../../src/api/operator";
import { readDataset, type ReleaseLabel } from "../../src/api/reads";
import { buttons, never, opened, press, rereads, server, settle } from "./operator-support";

/** The forced collection: `--expose-gc`'s, without which nothing here means anything. */
const gc: unknown = Reflect.get(globalThis, "gc");
if (typeof gc !== "function") {
  throw new Error("these cases are run by operator-gc.test.ts, with --expose-gc");
}
const collect: () => unknown = () => Reflect.apply(gc, undefined, []) as unknown;

/** The control's module variable. */
let kept: unknown = null;

/** Every object an answer is made of, from a value that holds it: the records, the lists, the boxes, and
 * the decoded node each linked record was made from. */
function parts(value: unknown, found = new Set<object>()): Set<object> {
  if (typeof value !== "object" || value === null || found.has(value) || value instanceof Node || value instanceof Window) {
    return found;
  }
  found.add(value);
  if (ServerText.holds(value) || isServerNumber(value)) {
    return found;
  }
  if (BoxedMap.holds(value)) {
    for (const [key, member] of entriesOf(value)) {
      parts(key, found);
      parts(member, found);
    }
    return found;
  }
  const node = linkedOf(value);
  if (typeof node === "object" && node !== null) {
    parts(node, found);
  }
  Object.values(value).forEach((member) => parts(member, found));
  return found;
}

/** The answers the screens of a page were given: what their `answer`, `state`, `value` and `label` props hold. */
function answersOf(container: Element): object[] {
  const key = Object.keys(container).find((name) => name.startsWith("__reactContainer$"));
  const found = new Set<object>();
  const fibers: unknown[] = [key === undefined ? undefined : Reflect.get(container, key)];
  const visited = new Set<unknown>();
  while (fibers.length > 0) {
    const fiber = fibers.pop();
    if (typeof fiber !== "object" || fiber === null || visited.has(fiber)) {
      continue;
    }
    visited.add(fiber);
    const props: unknown = Reflect.get(fiber, "memoizedProps");
    if (typeof props === "object" && props !== null && typeof Reflect.get(fiber, "type") === "function") {
      for (const name of ["answer", "state", "value", "label"]) {
        parts(Reflect.get(props, name), found);
      }
    }
    fibers.push(Reflect.get(fiber, "child"), Reflect.get(fiber, "sibling"), Reflect.get(fiber, "alternate"));
  }
  return [...found];
}

/** Force the collector until nothing more goes, and count the references still alive. */
async function alive(references: readonly WeakRef<object>[]): Promise<number> {
  let last = -1;
  for (let round = 0; round < 20; round += 1) {
    // A `deref` keeps its target until the job ends: count, then let the job end, then collect.
    await new Promise((resolve) => setTimeout(resolve, 5));
    collect();
    await new Promise((resolve) => setTimeout(resolve, 5));
    const now = references.reduce((count, reference) => count + (reference.deref() === undefined ? 0 : 1), 0);
    if (now === last && round > 5) {
      break;
    }
    last = now;
  }
  return last;
}

const PLACES: Readonly<Record<string, readonly string[]>> = {
  list: [],
  dataset: ["Open d"],
  queue: ["Open d", "Queue"],
  "queue as of a release": ["Open d", "Queue as of release @2"],
};

/** A place opened, then its lock: how many parts of the answers shown there, and at every place on the way
 * (a release chosen at the dataset is what the queue as of it was asked with), and how many are held
 * after it. `keep` sees the last place's answers while they are shown. */
async function locked(place: string, pending: boolean, keep: (answers: readonly object[]) => void = () => undefined): Promise<{ readonly taken: number; readonly left: number }> {
  const page = server();
  const shown = await opened();
  const references: WeakRef<object>[] = [];
  // Each object once: the dataset's id is shown at every place, in the node the list gave.
  const counted = new WeakSet<object>();
  const take = (keeps: (answers: readonly object[]) => void): void => {
    const answers = answersOf(shown.container);
    keeps(answers);
    for (const answer of answers) {
      if (!counted.has(answer)) {
        counted.add(answer);
        references.push(new WeakRef(answer));
      }
    }
  };
  const ways = PLACES[place] ?? [];
  for (const words of ways) {
    take(() => undefined);
    await press(shown.container, words);
  }
  take(keep);
  if (pending) {
    page.answer = never;
    act(() => {
      buttons(shown.container, rereads(shown.container)[0] ?? "")[0]?.click();
    });
    await settle();
  }
  act(() => {
    operator.forget();
  });
  await settle();
  const left = await alive(references);
  page.end();
  return { taken: references.length, left };
}

describe("what a lock leaves for the collector", () => {
  for (const place of Object.keys(PLACES)) {
    for (const pending of [false, true]) {
      it(`${place}, ${pending ? "with a read pending" : "read"}: nothing of an answer is held`, async () => {
        const { taken, left } = await locked(place, pending);
        // The list's one dataset: its record, its lists, its releases and their texts, their decoded nodes.
        expect(taken).toBeGreaterThanOrEqual(19);
        expect(left).toBe(0);
      });
    }
  }

  it("control: an answer kept in a module's variable is held, all of it", async () => {
    const { taken, left } = await locked("queue", false, (answers) => {
      kept = answers;
    });
    // Of the last place: what was shown on the way there is gone.
    expect(left).toBe((kept as object[]).length);
    expect(taken).toBeGreaterThan(left);
    expect(kept).not.toBeNull();
    kept = null;
  });

  it("control: one release kept is held with its decoded node, and nothing else", async () => {
    const page = server();
    await opened();
    const id = idOfAddress("d");
    const answer = id === null ? null : await readDataset(id);
    const label = answer?.kind === "ok" ? answer.value.labels[0] : undefined;
    if (label === undefined) {
      throw new Error("no release");
    }
    const own = parts(label).size;
    page.end();
    const { taken, left } = await locked("dataset", false, (answers) => {
      kept = answers.find((one) => "manifest" in one && linkedOf(one as ReleaseLabel) !== null);
    });
    expect(kept).toBeDefined();
    // The release, its number, its manifest and status, and the decoded node, which holds the same number.
    expect(own).toBe(5);
    expect(left).toBe(own);
    expect(taken).toBeGreaterThan(own);
    kept = null;
  });
});
