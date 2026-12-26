/**
 * A long list, a step at a time (D462, `src/operator/Paged.tsx`): the members shown after each press,
 * for every length around the steps; the words under them; and that a step renders the new entries
 * alone, counted, whatever stands around the list and however often that renders again.
 *
 * Mutants: a step more or fewer; the list from its start again at a step (an entry rendered twice, or
 * made twice); `end` shown while entries are still hidden, or not at all; the button left at the end; a
 * count of the members in the words; the focus left on the button that is gone, given to the first entry
 * or to each new one, or taken by a list as it is first shown.
 */
import { act, useState } from "react";
import { describe, expect, it } from "vitest";

import { Paged } from "../../src/operator/Paged";
import { buttons, press } from "./operator-support";
import { render } from "./render";

const list = (length: number): readonly string[] => Array.from({ length }, (_, index) => `m${String(index)}`);

describe("a list a step at a time", () => {
  it.each([20, 100] as const)("shows %i entries more at each press, then its end and no button", async (step) => {
    for (const length of [0, 1, step - 1, step, step + 1, 2 * step, 2 * step + 1, 5 * step - 1]) {
      const members = list(length);
      const page = await render(<Paged members={members} step={step} what={<>things</>} each={(member: string) => <p>{member}</p>} end={<h1>The end</h1>} />);
      for (let shown = Math.min(step, length); ; shown = Math.min(shown + step, length)) {
        const at = `${String(length)} members, ${String(shown)} shown`;
        expect([...page.container.querySelectorAll('[role="list"] > [role="listitem"] > p')].map((entry) => entry.textContent), at).toEqual(members.slice(0, shown));
        const more = shown < length;
        expect(page.container.querySelector("h1") === null, at).toBe(more);
        expect(buttons(page.container, `Show ${String(step)} more things`), at).toHaveLength(more ? 1 : 0);
        expect(page.container.querySelector(".more")?.textContent ?? "", at).toBe(more ? `More entries follow Show ${String(step)} more things` : "");
        if (!more) {
          break;
        }
        await press(page.container, `Show ${String(step)} more things`);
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
          what={<>things</>}
          each={(member: string) => {
            made += 1;
            return <Entry name={member} />;
          }}
        />
      );
    }
    const page = await render(<Around />);
    expect([renders.size, made]).toEqual([20, 20]);
    for (const shown of [40, 60, 70]) {
      await press(page.container, "Show 20 more things");
      expect([renders.size, made]).toEqual([shown, shown]);
      act(() => {
        again();
      });
    }
    expect([...renders.values()].every((times) => times === 1)).toBe(true);
    expect(made).toBe(70);
    page.unmount();
  });

  it("keeps the entries it has shown, each the same node, and gives the focus to the first new one alone", async () => {
    for (const length of [21, 40, 41, 60]) {
      const page = await render(<Paged members={list(length)} step={20} what={<>things</>} each={(member: string) => <p>{member}</p>} />);
      const entries = (): Element[] => [...page.container.querySelectorAll('[role="listitem"]')];
      expect(entries().every((entry) => entry !== document.activeElement && !entry.hasAttribute("tabindex"))).toBe(true);
      for (let before = 20; before < length; before += 20) {
        const kept = entries();
        const [button] = buttons(page.container, "Show 20 more things");
        button?.focus();
        expect(document.activeElement).toBe(button);
        await press(page.container, "Show 20 more things");
        expect(entries().slice(0, before)).toEqual(kept);
        expect(entries().indexOf(document.activeElement ?? document.body), `${String(length)}, ${String(before)}`).toBe(before);
        expect(document.activeElement?.textContent).toBe(`m${String(before)}`);
        expect(document.activeElement?.getAttribute("tabindex")).toBe("-1");
      }
      page.unmount();
    }
  });
});
