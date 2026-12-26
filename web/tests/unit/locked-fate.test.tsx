/**
 * What became of a write once the page has locked (D464; row R100): fixed words above the shell, through
 * failed unlocks and a new one, and nothing of what the server gave.
 *
 * Mutants: a write that was out at the lock said to be done, refused or not sent, or not said at all; the
 * dataset's id or the proposal's number kept; the notice lost by a failed unlock, or shown below the
 * shell; the region put on the page with its words; another state's words.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { operator } from "../../src/api/operator";
import { TOLD, WORDS } from "../../src/operator/LockedFate";
import { ACTIONS } from "../../src/operator/Sure";
import { DATASETS, holding, never, opened, press, proposal, queueJson, refusal, REJECTED, renamed, reply, type Server, server, settle, STATE, TOKEN } from "./operator-support";
import type { Rendered } from "./render";

const SAYS = TOLD.reject;

/** The page with a rejection sent from its queue, answered by `post`. */
async function sent(page: Server, post: () => Response | Promise<Response>): Promise<Rendered> {
  page.answer = (url) =>
    url.endsWith("/reject")
      ? post()
      : url === "/operator/datasets"
        ? reply(200, renamed(DATASETS, "orchard_of_locks"))
        : url.endsWith("/queue")
          ? reply(200, queueJson({ proposals: [proposal({ id: 86420 })] }).replace('"orchard"', '"orchard_of_locks"'))
          : reply(200, renamed(STATE, "orchard_of_locks"));
  const shown = await opened();
  await rejects(shown);
  return shown;
}

/** From the list of datasets, the queue's first proposal rejected. */
async function rejects(shown: Rendered): Promise<void> {
  await press(shown.container, "Open orchard_of_locks");
  await press(shown.container, "Queue");
  const ask = [...shown.container.querySelectorAll("button")].find((button) => button.textContent.startsWith("Reject proposal"));
  await press(shown.container, ask?.textContent ?? "no button");
  await press(shown.container, ACTIONS.reject.send);
}

/** Lock the page. */
async function lock(): Promise<void> {
  await act(async () => {
    operator.forget();
    await Promise.resolve();
  });
  await settle();
}

const region = (shown: Rendered): Element | null => [...shown.container.querySelectorAll('[role="status"]')].find((found) => found.closest("section") === null && !found.classList.contains("told")) ?? null;
const words = (shown: Rendered): string[] => [...(region(shown)?.querySelectorAll(".fate > p:first-child") ?? [])].map((line) => line.textContent);

describe("what became of a write before a lock", () => {
  it("R100: a write that was out when the page locked is told as one of which nothing is known, above the shell, through failed unlocks and a new one, with nothing the server gave; the others as what they are", async () => {
    expect.hasAssertions();
    const done = `{"dataset":"orchard_of_locks","proposal":86420}`;
    const cases: readonly (readonly [string, () => Response | Promise<Response>, string])[] = [
      ["out", never, SAYS.interrupted],
      ["unknown", () => reply(500, "{}"), SAYS.unknown],
      ["done", () => reply(200, done), SAYS.done],
      ["refused", () => reply(409, refusal("CONFLICT")), SAYS.refused],
      ["no longer open", () => reply(404, refusal("UNKNOWN_PROPOSAL")), "The server refused a rejection sent before this page locked: the proposal was no longer open. An earlier rejection of yours may be why."],
    ];
    for (const [name, post, told] of cases) {
      const page = server();
      const shown = await sent(page, post);
      const before = region(shown);
      expect([before === null, words(shown)], name).toEqual([false, []]);
      await act(async () => {
        operator.forget();
        await Promise.resolve();
      });
      await settle();
      expect(region(shown), name).toBe(before);
      expect(words(shown), name).toEqual([told]);
      expect([holding(shown.container, "orchard_of_locks"), holding(shown.container, "86420"), holding(shown.container, "Ada"), holding(shown.container, TOKEN)], name).toEqual([0, 0, 0, 0]);
      const shell = shown.container.querySelector('section[aria-label="token"]');
      expect(shell !== null && (region(shown)?.compareDocumentPosition(shell) ?? 0) & Node.DOCUMENT_POSITION_FOLLOWING, name).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
      // An unlock that fails, and one that does not: it stands.
      await act(async () => {
        await operator.unlock("not a token", "Ada");
      });
      expect(words(shown), name).toEqual([told]);
      await act(async () => {
        await operator.unlock(TOKEN, "Ada");
      });
      await settle();
      expect(words(shown), name).toEqual([told]);
      await press(shown.container, WORDS.dismiss);
      expect(words(shown), name).toEqual([]);
      expect(document.activeElement?.textContent, name).toBe(WORDS.dismissed);
      page.end();
    }
  });

  it("two of one state are two notices, each dismissed alone; and the line that one was goes once another is told", async () => {
    const page = server();
    const shown = await sent(page, () => reply(500, "{}"));
    const again = async (): Promise<void> => {
      await act(async () => {
        await operator.unlock(TOKEN, "Ada");
      });
      await settle();
      await rejects(shown);
      await lock();
    };
    await lock();
    await again();
    expect(words(shown)).toEqual([SAYS.unknown, SAYS.unknown]);
    const [, second] = region(shown)?.querySelectorAll(".fate") ?? [];
    await press(shown.container, WORDS.dismiss, 0);
    expect([...(region(shown)?.querySelectorAll(".fate") ?? [])]).toEqual([second]);
    expect(region(shown)?.querySelector(".fate") === second).toBe(true);
    const dismissed = (): number => [...shown.container.querySelectorAll("p")].filter((one) => one.textContent === WORDS.dismissed).length;
    expect([dismissed(), document.activeElement?.textContent]).toEqual([1, WORDS.dismissed]);
    await again();
    expect(words(shown)).toEqual([SAYS.unknown, SAYS.unknown]);
    expect([dismissed(), document.activeElement?.textContent === WORDS.dismissed]).toEqual([0, false]);
    page.end();
  });

  it("a write whose own answer locks the page was not made, and one the idle limit stopped was not sent", async () => {
    const page = server();
    const shown = await sent(page, () => reply(401, refusal("TOKEN_REQUIRED"), { "WWW-Authenticate": 'Bearer realm="aibi-operator"' }));
    await settle();
    expect(words(shown)).toEqual([SAYS["not-made"]]);
    page.end();

    const other = server();
    const now = Date.now();
    const clock = vi.spyOn(Date, "now").mockReturnValue(now);
    // The first is another dataset's answer: unknown.
    const late = await sent(other, () => reply(200, REJECTED));
    try {
      await press(late.container, "Read the queue again");
      const ask = [...late.container.querySelectorAll("button")].find((button) => button.textContent.startsWith("Reject proposal"));
      await press(late.container, ask?.textContent ?? "no button");
      const button = [...late.container.querySelectorAll("button")].find((found) => found.textContent === ACTIONS.reject.send);
      clock.mockReturnValue(now + 11 * 60 * 1000);
      await act(async () => {
        button?.dispatchEvent(new MouseEvent("click", { bubbles: true }));
        await Promise.resolve();
      });
      await settle();
    } finally {
      clock.mockRestore();
    }
    expect(operator.view().locked).toBe(true);
    // The second never left the page.
    expect(words(late)).toEqual([SAYS.unknown, SAYS.unsent]);
    expect(other.sent.filter((request) => request.method === "POST")).toHaveLength(1);
    other.end();
  });
});
