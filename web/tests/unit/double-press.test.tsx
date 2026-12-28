/**
 * The second click of a double reaches nothing on the operator entry (D479): a press that sends a write moves the page under
 * the pointer, and what is there then was not meant. The browser's own count of the clicks (`detail`) tells it; the keyboard's
 * press counts none. Nor does its second press give a button or a link the focus, which the next key would press; in a field and
 * in a text it selects, as ever.
 *
 * Mutants: the second click let through; the first one, or the keyboard's, dropped; the rule for one button alone; the second
 * press let give the focus, or kept from a field, or the first one kept from a button; what is inside a button left out.
 */
import { act } from "react";
import { describe, expect, it } from "vitest";

import { ACTIONS } from "../../src/operator/Sure";
import { buttons, DATASETS, opened, press, proposal, queueJson, REJECTED, renamed, reply, server, settle, STATE } from "./operator-support";

/** A click as the browser makes one, the `detail`-th of its run. */
async function click(target: Element | undefined, detail: number): Promise<boolean> {
  const event = new MouseEvent("click", { bubbles: true, cancelable: true, detail });
  await act(async () => {
    target?.dispatchEvent(event);
    await Promise.resolve();
  });
  await settle();
  return event.defaultPrevented;
}

/** Whether the press before a click, the `detail`-th of its run, is kept from doing what the browser does with it. */
function kept(target: Element, detail: number): boolean {
  const event = new MouseEvent("mousedown", { bubbles: true, cancelable: true, detail });
  target.dispatchEvent(event);
  return event.defaultPrevented;
}

describe("a double press", () => {
  it("gives no button and no link the focus by its second press, what is inside one included, and leaves a first press, a field and a text as they are", async () => {
    const page = server();
    page.answer = () => reply(200, renamed(DATASETS, "orchard"));
    const shown = await opened();
    const open = [...shown.container.querySelectorAll("button")].find((button) => button.textContent === "Open orchard");
    const inside = open?.querySelector("*") ?? null;
    const pressable = [...shown.container.querySelectorAll("button, a"), ...(inside === null ? [] : [inside])];
    expect([pressable.length > 2, inside !== null]).toEqual([true, true]);
    for (const target of pressable) {
      expect([0, 1, 2, 3].map((detail) => kept(target, detail)), target.textContent).toEqual([false, false, true, true]);
    }
    const texts = [...shown.container.querySelectorAll("h1, h3, p")];
    expect(texts.length).toBeGreaterThan(2);
    await press(shown.container, "Forget the token");
    const fields = [...shown.container.querySelectorAll("input")];
    expect(fields.length).toBeGreaterThan(0);
    for (const target of [...texts.filter((one) => one.isConnected), ...fields]) {
      expect([1, 2, 3].map((detail) => kept(target, detail)), target.outerHTML).toEqual([false, false, false]);
    }
    page.end();
  });

  it("sends one write, and its second click presses neither what has come under the pointer nor any other button; a press of the keyboard, which counts no click, does", async () => {
    const page = server();
    page.answer = (url) =>
      url.endsWith("/reject")
        ? reply(200, REJECTED)
        : url === "/operator/datasets"
          ? reply(200, renamed(DATASETS, "orchard"))
          : url.endsWith("/queue")
            ? reply(200, queueJson({ proposals: [proposal({ id: 41 })] }))
            : reply(200, renamed(STATE, "orchard"));
    const shown = await opened();
    await press(shown.container, "Open orchard");
    await press(shown.container, "Queue");
    const ask = [...shown.container.querySelectorAll("button")].find((button) => button.textContent.startsWith("Reject proposal"));
    await click(ask, 1);
    const send = buttons(shown.container, ACTIONS.reject.send)[0];
    await click(send, 1);
    const posts = (): number => page.sent.filter(({ method }) => method === "POST").length;
    expect(posts()).toBe(1);
    // The page has moved: whatever is under the pointer now is not pressed, the token's button and the notice's included.
    const before = shown.container.innerHTML;
    const pressable = [...shown.container.querySelectorAll("button, a")];
    expect(pressable.length).toBeGreaterThan(4);
    for (const target of pressable) {
      for (const detail of [2, 3]) {
        expect(await click(target, detail), target.textContent).toBe(true);
      }
    }
    expect([posts(), shown.container.innerHTML === before]).toEqual([1, true]);
    await click(buttons(shown.container, "Dismiss this notice")[0], 0);
    expect(shown.container.querySelector(".fate")).toBeNull();
    await click(buttons(shown.container, "Forget the token")[0], 1);
    expect(buttons(shown.container, "Unlock")).toHaveLength(1);
    page.end();
  });
});
