/**
 * A long list, a step at a time (D462, `src/operator/Paged.tsx`): the members shown after each press,
 * for every length around the steps; the words under them; and that a step renders the new entries
 * alone, counted, whatever stands around the list and however often that renders again.
 *
 * Mutants: a step more or fewer; the list from its start again at a step (an entry rendered twice, or
 * made twice); `end` shown while entries are still hidden, or not at all; the button left at the end; a
 * count of the members in the words.
 */
import { act, useState } from "react";
import { describe, expect, it } from "vitest";

import { keyOf, type Key } from "../../src/layout/key";
import { Paged } from "../../src/operator/Paged";
import { buttons, press } from "./operator-support";
import { render } from "./render";

const list = (length: number): readonly string[] => Array.from({ length }, (_, index) => `m${String(index)}`);

describe("a list a step at a time", () => {
  it.each([20, 100] as const)("shows %i entries more at each press, then its end and no button", async (step) => {
    for (const length of [0, 1, step - 1, step, step + 1, 2 * step, 2 * step + 1, 5 * step - 1]) {
      const members = list(length);
      const page = await render(<Paged members={members} step={step} each={(member: string, at: Key) => <p key={at}>{member}</p>} end={<h1>The end</h1>} />);
      for (let shown = Math.min(step, length); ; shown = Math.min(shown + step, length)) {
        const at = `${String(length)} members, ${String(shown)} shown`;
        expect([...page.container.querySelectorAll('[role="list"] > p')].map((entry) => entry.textContent), at).toEqual(members.slice(0, shown));
        const more = shown < length;
        expect(page.container.querySelector("h1") === null, at).toBe(more);
        expect(buttons(page.container, `Show ${String(step)} more`), at).toHaveLength(more ? 1 : 0);
        expect(page.container.querySelector(".more")?.textContent ?? "", at).toBe(more ? `More entries follow Show ${String(step)} more` : "");
        if (!more) {
          break;
        }
        await press(page.container, `Show ${String(step)} more`);
      }
      page.unmount();
    }
  });

  it("renders each entry once: a step the new ones alone, and a render around the list none", async () => {
    const renders = new Map<string, number>();
    let made = 0;
    function Entry({ name }: { readonly name: string }) {
      renders.set(name, (renders.get(name) ?? 0) + 1);
      return <p>{name}</p>;
    }
    const members = list(70);
    let again = (): void => undefined;
    function Around() {
      const [turn, setTurn] = useState(0);
      again = () => {
        setTurn(turn + 1);
      };
      return (
        <Paged
          members={members}
          step={20}
          each={(member: string, at: Key) => {
            made += 1;
            return <Entry key={at} name={member} />;
          }}
        />
      );
    }
    const page = await render(<Around />);
    expect([renders.size, made]).toEqual([20, 20]);
    for (const shown of [40, 60, 70]) {
      await press(page.container, "Show 20 more");
      expect([renders.size, made]).toEqual([shown, shown]);
      act(() => {
        again();
      });
    }
    expect([...renders.values()].every((times) => times === 1)).toBe(true);
    expect(made).toBe(70);
    page.unmount();
  });

  it("keys each entry by its place", async () => {
    const page = await render(<Paged members={list(30)} step={20} each={(member: string, at: Key) => <p key={at} title={at === keyOf(Number(member.slice(1))) ? "its place" : "another"}>{member}</p>} />);
    await press(page.container, "Show 20 more");
    expect(page.container.querySelectorAll('p[title="its place"]')).toHaveLength(30);
    page.unmount();
  });
});
