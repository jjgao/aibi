/**
 * The confirmation of a write (D464; row R80): all of what a prepared write would do, in the order it gives
 * it, and only then the button that sends it; sent once, by a press; said to be out while it is, closed at
 * its end; and not confirmed by what was pressed for another write.
 *
 * Mutants: an item or a group left out, or shown after the button; the button given again while the write is
 * out; `onClose` told that a cancelled write was sent, or called for one that was not; a write put in the
 * place of another that keeps its state; a reason not said, or left from the press before; the button's focus
 * lost after one; a part with no name, or another's; a box that names another item than it holds; the evidence
 * in its line.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import type { Group, Item, Prepared } from "../../src/api/writes";
import { boxText } from "../../src/api/box";
import { fates } from "../../src/api/writes";
import { wholeJson, wholeText } from "../../src/api/text";
import { ACTIONS, LABELS, SAID, Sure, TITLES, UNSENT, WORDS } from "../../src/operator/Sure";
import { bare, boxed, buttons, press, proposal, queueJson, queueOf, ready, REJECTED, reply, said, server, settle } from "./operator-support";
import { render } from "./render";

const SEND = ACTIONS.reject.send;

/** A whole value, which the test requires there to be. */
function held<T>(whole: T | null): T {
  if (whole === null) {
    throw new Error("not whole");
  }
  return whole;
}

/** Where, in the words of a tree, each of these stands, in order: each after the one before it. */
function inOrder(text: string, parts: readonly string[]): void {
  let from = 0;
  for (const part of parts) {
    const at = text.indexOf(bare(part), from);
    expect(at, `${part.slice(0, 60)} after ${String(from)}`).toBeGreaterThanOrEqual(0);
    from = at + bare(part).length;
  }
}

describe("the confirmation of a write", () => {
  it("R80: a write shows every part of what it would do, uncut, before the one button that sends it, and is sent by that press alone, once", async () => {
    expect.hasAssertions();
    const page = server();
    const long = `${"a long reason ".repeat(700)}and its last words`;
    page.answer = (url) => (url.endsWith("/reject") ? reply(200, REJECTED) : reply(200, queueJson({ proposals: [proposal({ evidence: long, value: Array.from({ length: 900 }, (_, index) => `value ${String(index)}`) }), proposal({ id: 42 })] })));
    const queue = await queueOf();
    const closed = vi.fn();
    const shown = await render(<Sure prepared={ready(queue)} onClose={closed} />);
    inOrder(said(shown.container), [
      TITLES.where, LABELS.dataset, "orchard", LABELS.label, "7", LABELS.manifest, `sha256:${"a".repeat(64)}`,
      TITLES.proposal, LABELS.number, "41", LABELS.proposer, "assistant:proposer", LABELS.time, "2026-12-01T10:00:00Z", LABELS.against, `sha256:${"b".repeat(64)}`, LABELS.standing, SAID.current,
      TITLES.change, LABELS.descriptor, "tab:trees", LABELS.pointer, "/label", LABELS.value, ...Array.from({ length: 900 }, (_, index) => `value ${String(index)}`),
      TITLES.evidence, LABELS.evidence, long,
      TITLES.effect, SAID["rejection-final"], SAID["nothing-changes"], LABELS["recorded-as"], "Ada",
      SEND, WORDS.cancel,
    ]);
    // Nothing was sent by showing it.
    const sends = (): number => page.sent.filter((request) => request.method === "POST").length;
    expect([sends(), fates.live().length]).toEqual([0, 0]);

    let release: (response: Response) => void = () => undefined;
    page.answer = () => new Promise((resolve) => (release = resolve));
    await press(shown.container, SEND);
    expect(sends()).toBe(1);
    // Out: no button at all, and it says so.
    expect([...shown.container.querySelectorAll("button")]).toEqual([]);
    expect(said(shown.container)).toContain(bare(ACTIONS.reject.out));
    expect(closed).not.toHaveBeenCalled();
    release(reply(200, REJECTED));
    await settle();
    expect(closed.mock.calls).toEqual([[true]]);
    expect(sends()).toBe(1);
    shown.unmount();
    page.end();
  });

  it("shows every item of any groups, whatever they are, each once and in order, before the button", async () => {
    const queue = boxed("queue", queueJson({ proposals: [proposal({ id: 97531 })], label: 86420 }));
    const number = queue.proposals[0]?.id;
    if (number === undefined) {
      throw new Error("no proposal");
    }
    let made = 0;
    let seed = 7;
    const next = (below: number): number => {
      seed = (seed * 48271) % 2147483647;
      return seed % below;
    };
    const roles = Object.keys(LABELS) as Item["role"][];
    const words = Object.keys(SAID) as (keyof typeof SAID)[];
    const titles = Object.keys(TITLES) as Group["role"][];
    for (let round = 0; round < 60; round += 1) {
      const expected: string[] = [];
      const groups = Array.from({ length: 1 + next(6) }, (): Group => {
        const role = titles[next(titles.length)] ?? "where";
        expected.push(TITLES[role]);
        const itemOf = (depth: number): Item => {
          made += 1;
          const of = roles[next(roles.length)] ?? "value";
          expected.push(LABELS[of]);
          const kind = next(depth === 0 ? 5 : 4);
          if (kind === 4) {
            // One of a list, with items of its own (D465).
            return { role: of, kind: "items", shown: Array.from({ length: next(5) }, () => itemOf(1)) } as Item;
          }
          if (kind === 0) {
            expected.push("97531");
            return { role: of, kind: "number", shown: number } as Item;
          }
          if (kind === 1) {
            const word = words[next(words.length)] ?? "stale";
            expected.push(SAID[word]);
            return { role: of, kind: "word", shown: word } as Item;
          }
          const text = `text ${String(made)} ${"x".repeat(next(3000))} end ${String(made)}`;
          expected.push(text);
          return { role: of, kind: "whole", shown: held(kind === 2 ? wholeText(boxText(text)) : wholeJson(boxText(text))) } as Item;
        };
        return { role, items: Array.from({ length: next(6) }, () => itemOf(0)) };
      });
      const shown = await render(<Sure prepared={{ operation: "reject", groups, serial: round } as unknown as Prepared} onClose={vi.fn()} />);
      inOrder(said(shown.container), [...expected, SEND]);
      expect(shown.container.querySelectorAll(".item")).toHaveLength(groups.flatMap((group) => group.items.flatMap((item) => (item.kind === "items" ? [item, ...item.shown] : [item]))).length);
      expect(shown.container.querySelectorAll("section")).toHaveLength(groups.length);
      shown.unmount();
    }
    expect(made).toBeGreaterThan(300);
  });

  it("each part is named by its title, each box by what it holds, and the evidence alone stands apart from its line", async () => {
    const page = server();
    const texts = { value: "a value", evidence: "a reason", pointer: "/label" };
    page.answer = () => reply(200, queueJson({ proposals: [proposal(texts), proposal({ id: 42, value: "v".repeat(2001), evidence: "e".repeat(2001), pointer: `/${"p".repeat(2001)}` })] }));
    const queue = await queueOf();
    const short = await render(<Sure prepared={ready(queue)} onClose={vi.fn()} />);
    const sections = [...short.container.querySelectorAll("section")];
    expect(sections.map((section) => section.getAttribute("aria-label"))).toEqual(ready(queue).groups.map((group) => TITLES[group.role]));
    expect(sections.map((section) => section.getAttribute("aria-label"))).toEqual(sections.map((section) => section.querySelector(".title")?.textContent));
    expect([...short.container.querySelectorAll(".block")].map((block) => block.textContent)).toEqual([texts.evidence]);
    const long = await render(<Sure prepared={ready(queue, 1)} onClose={vi.fn()} />);
    const boxes = [...long.container.querySelectorAll(".scrolls")];
    expect(boxes.map((box) => [box.getAttribute("aria-label"), box.textContent.replaceAll('"', "").slice(0, 2)])).toEqual([
      ["the whole text, in a box that scrolls", "/p"],
      ["the whole value, in a box that scrolls", "vv"],
      ["the whole evidence, in a box that scrolls", "ee"],
    ]);
    for (const one of [short, long]) {
      one.unmount();
    }
    page.end();
  });

  it("a reason stands until the next press, and not while that one is out", async () => {
    const page = server();
    page.answer = () => reply(200, queueJson({ proposals: [proposal(), proposal({ id: 42 })] }));
    const queue = await queueOf();
    const releases: ((response: Response) => void)[] = [];
    page.answer = () => new Promise((resolve) => releases.push(resolve));
    const first = await render(<Sure prepared={ready(queue, 0)} onClose={vi.fn()} />);
    const second = await render(<Sure prepared={ready(queue, 1)} onClose={vi.fn()} />);
    await press(first.container, SEND);
    await press(second.container, SEND);
    expect(second.container.querySelector('[role="alert"]')?.textContent).toBe(UNSENT.reject.busy);
    releases[0]?.(reply(200, REJECTED));
    await settle();
    await press(second.container, SEND);
    expect([releases.length, second.container.querySelectorAll('[role="alert"]').length]).toEqual([2, 0]);
    expect(said(second.container)).toContain(bare(ACTIONS.reject.out));
    for (const one of [first, second]) {
      one.unmount();
    }
    page.end();
  });

  it("Cancel sends nothing and says so to its caller", async () => {
    const page = server();
    page.answer = () => reply(200, queueJson({ proposals: [proposal()] }));
    const closed = vi.fn();
    const shown = await render(<Sure prepared={ready(await queueOf())} onClose={closed} />);
    await press(shown.container, WORDS.cancel);
    expect(closed.mock.calls).toEqual([[false]]);
    expect([page.sent.filter((request) => request.method === "POST"), fates.live()]).toEqual([[], []]);
    shown.unmount();
    page.end();
  });

  it("another write put in its place starts from nothing: not being sent, with no word of the first", async () => {
    const page = server();
    page.answer = () => reply(200, queueJson({ proposals: [proposal(), proposal({ id: 42 }), proposal({ id: 43 })] }));
    const queue = await queueOf();
    const [first, second, third] = [ready(queue, 0), ready(queue, 1), ready(queue, 2)];
    page.answer = () => new Promise(() => undefined);
    const shown = await render(<Sure prepared={first} onClose={vi.fn()} />);
    await press(shown.container, SEND);
    expect(buttons(shown.container, SEND)).toHaveLength(0);
    await act(async () => {
      shown.root.render(<Sure prepared={second} onClose={vi.fn()} />);
      await Promise.resolve();
    });
    expect(buttons(shown.container, SEND)).toHaveLength(1);
    // The first is still out: this one is not sent, says why, and its button is there, with the focus.
    await press(shown.container, SEND);
    expect(shown.container.querySelector('[role="alert"]')?.textContent).toBe(UNSENT.reject.busy);
    expect(document.activeElement).toBe(buttons(shown.container, SEND)[0]);
    await act(async () => {
      shown.root.render(<Sure prepared={third} onClose={vi.fn()} />);
      await Promise.resolve();
    });
    expect(shown.container.querySelector('[role="alert"]')).toBeNull();
    expect(page.sent.filter((request) => request.method === "POST")).toHaveLength(1);
    shown.unmount();
    page.end();
  });

  it("a write that did not leave the page says why, and closes nothing", async () => {
    const page = server();
    page.answer = (url) => (url.endsWith("/reject") ? reply(200, REJECTED) : reply(200, queueJson({ proposals: [proposal()] })));
    const queue = await queueOf();
    const [one, two] = [ready(queue), ready(queue)];
    const closed = vi.fn();
    const shown = await render(<Sure prepared={one} onClose={closed} />);
    await press(shown.container, SEND);
    expect(closed).toHaveBeenCalledTimes(1);
    const other = await render(<Sure prepared={two} onClose={closed} />);
    await press(other.container, SEND);
    expect(other.container.querySelector('[role="alert"]')?.textContent).toBe(UNSENT.reject.spent);
    page.end();
    await press(other.container, SEND);
    expect(other.container.querySelector('[role="alert"]')?.textContent).toBe(UNSENT.reject.locked);
    expect(closed).toHaveBeenCalledTimes(1);
    const again = server();
    again.answer = () => reply(200, queueJson({ proposals: [proposal()] }));
    const before = ready(await queueOf());
    again.end();
    const last = server();
    last.answer = () => reply(200, queueJson({ proposals: [proposal()] }));
    await queueOf();
    const old = await render(<Sure prepared={before} onClose={closed} />);
    await press(old.container, SEND);
    expect(old.container.querySelector('[role="alert"]')?.textContent).toBe(UNSENT.reject.refused);
    expect(closed).toHaveBeenCalledTimes(1);
    for (const one_ of [shown, other, old]) {
      one_.unmount();
    }
    last.end();
  });
});
