/**
 * What became of a write, told while the page is unlocked (D464; row R89): on the whole operator entry,
 * against a fake server, since what is held is that no place, reading or answer loses one.
 *
 * Mutants: an unknown fate said to be done, refused or not made; a done one told on another answer; one that was not made said to be done; the words
 * of a refusal cut out; `UNKNOWN_PROPOSAL` said as any refusal; a fate lost by a navigation; the notice of a
 * write that is out dismissed; the region (`role="status"`) made anew at a change; the focus left behind;
 * the queue read before a rejection's end not said to be.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { SLOW_MS } from "../../src/api/writes";
import { AGAIN, BEHIND, TITLES, TOLD, WORDS } from "../../src/operator/Fate";
import { ACTIONS } from "../../src/operator/Sure";
import { bare, buttons, DATASETS, never, opened, press, proposal, queueJson, refusal, REJECTED, renamed, reply, said, type Server, server, settle, STATE } from "./operator-support";
import type { Rendered } from "./render";

const SAYS = TOLD.reject;

/** The operator entry at orchard's queue of two proposals, with `post` the answer to a write. */
async function atQueue(page: Server, post: () => Response | Promise<Response>): Promise<Rendered> {
  const open = new Set([41, 42]);
  page.answer = (url) => {
    if (url.endsWith("/reject")) {
      return post();
    }
    return url === "/operator/datasets" ? reply(200, renamed(DATASETS, "orchard")) : url.endsWith("/queue") ? reply(200, queueJson({ proposals: [...open].map((id) => proposal({ id })) })) : reply(200, renamed(STATE, "orchard"));
  };
  const shown = await opened();
  await press(shown.container, "Open orchard");
  await press(shown.container, "Queue");
  return shown;
}

/** An answer of two refusals. */
const both = (...codes: readonly string[]): string => JSON.stringify({ refusals: codes.flatMap((code) => (JSON.parse(refusal(code)) as { refusals: unknown[] }).refusals) });

/** Reject the `nth` proposal of the queue on the page: its button, then the confirmation's. */
async function reject(shown: Rendered, nth = 0): Promise<void> {
  const asks = [...shown.container.querySelectorAll("button")].filter((button) => button.textContent.startsWith("Reject proposal"));
  await press(shown.container, asks[nth]?.textContent ?? "no such button");
  await press(shown.container, ACTIONS.reject.send);
}

const fate = (shown: Rendered): Element | null => shown.container.querySelector(".fate");
const line = (shown: Rendered): Element | null => fate(shown)?.querySelector('[role="status"]') ?? null;
const posts = (page: Server): number => page.sent.filter((request) => request.method === "POST").length;

/** One answer to a rejection: its name, what gives it, what is told of it, and the answer to the page's asking for a CSRF token, where
 * that is not the usual one. */
type Case = readonly [name: string, post: () => Response | Promise<Response>, told: string, csrf?: () => Response];

/** Rejects a proposal on the whole entry and holds what is told of it, wherever the person goes, until it is dismissed. Each is a page
 * of its own, a fifth of a second and up to a third on a loaded machine, so the thirteen are three tests. */
async function toldOf([name, post, told, csrf]: Case): Promise<void> {
  const page = server();
  const shown = await atQueue(page, post);
  page.csrf = csrf ?? page.csrf;
  expect(fate(shown), name).toBeNull();
  await reject(shown);
  expect(line(shown)?.textContent, name).toBe(told);
  expect(bare(fate(shown)?.querySelector("h2")?.textContent ?? ""), name).toBe(bare(`${TITLES.reject} 41 ${WORDS.of} orchard`));
  // A group named by its heading, which is its legend, and nothing else names it.
  const group = fate(shown);
  expect([group?.tagName, group?.firstElementChild?.tagName, group?.hasAttribute("aria-label"), group?.querySelectorAll("legend").length], name).toEqual(["FIELDSET", "LEGEND", false, 1]);
  expect(group?.querySelector("legend")?.textContent, name).toBe(group?.querySelector("h2")?.textContent);
  // The other states' words stand nowhere.
  for (const other of Object.values(SAYS)) {
    expect(said(shown.container).includes(bare(other)), `${name}: ${other}`).toBe(other === told);
  }
  // A refusal's own words, as data; nothing of a body that is not read.
  expect(fate(shown)?.textContent.includes("The server's words."), name).toBe(told === SAYS.refused || told === SAYS.gone);
  expect(posts(page), name).toBe(1);
  // Gone elsewhere, and read again: it still stands.
  await press(shown.container, "All datasets");
  expect(line(shown)?.textContent, name).toBe(told);
  await press(shown.container, AGAIN.queue);
  expect(line(shown)?.textContent, name).toBe(told);
  expect(bare(shown.container.querySelector(".curation h2")?.textContent ?? ""), name).toBe(bare("Curation queue of orchard"));
  await press(shown.container, WORDS.dismiss);
  expect(fate(shown), name).toBeNull();
  expect(document.activeElement?.textContent, name).toBe(WORDS.dismissed);
  page.end();
}

describe("what became of a write", () => {
  it("R89: a write that the server answered for is told as done or as refused, with the server's words, until it is dismissed, wherever the person goes", async () => {
    expect.hasAssertions();
    for (const one of [
      ["done", () => reply(200, REJECTED), SAYS.done],
      ["refused", () => reply(409, refusal("CONFLICT")), SAYS.refused],
      ["no longer open", () => reply(404, refusal("UNKNOWN_PROPOSAL")), "The server refused this rejection: the proposal was no longer open. An earlier rejection of yours may be why."],
      ["no longer open, beside another refusal", () => reply(404, both("UNKNOWN_PROPOSAL", "CONFLICT")), SAYS.gone],
      ["no longer open, after another refusal", () => reply(404, both("CONFLICT", "UNKNOWN_PROPOSAL")), SAYS.gone],
    ] satisfies readonly Case[]) {
      await toldOf(one);
    }
  });

  it("R89: an unknown fate is told as unknown, never as done, refused or not made, with what to read again, until it is dismissed, wherever the person goes: an answer of the server's that says neither", async () => {
    expect.hasAssertions();
    for (const one of [
      ["its CSRF token refused, and no other given", () => reply(403, refusal("CSRF_REQUIRED")), SAYS.unknown, () => reply(500, "{}")],
      ["a 500 with refusals", () => reply(500, refusal("INTERNAL_ERROR")), SAYS.unknown],
      ["a 502 with refusals", () => reply(502, refusal("CONFLICT")), SAYS.unknown],
      ["a 201 with the answer", () => reply(201, REJECTED), SAYS.unknown],
    ] satisfies readonly Case[]) {
      await toldOf(one);
    }
  });

  it("R89: an unknown fate is told as unknown, the same: an answer that is of something else, one that is no refusal, and none", async () => {
    expect.hasAssertions();
    for (const one of [
      ["another dataset's", () => reply(200, '{"dataset":"meadow","proposal":41}'), SAYS.unknown],
      ["another proposal's", () => reply(200, '{"dataset":"orchard","proposal":42}'), SAYS.unknown],
      ["a 409 of no refusals", () => reply(409, "<html>", { "Content-Type": "text/html" }), SAYS.unknown],
      ["no answer", () => Promise.reject(new TypeError("Failed to fetch")), SAYS.unknown],
    ] satisfies readonly Case[]) {
      await toldOf(one);
    }
  });

  it("says that it is out, then that it is slow, then its end, in one region that stays, with the focus on its heading and nothing to press before the end", async () => {
    const page = server();
    let release: (response: Response) => void = () => undefined;
    const shown = await atQueue(page, () => new Promise((resolve) => (release = resolve)));
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"], shouldAdvanceTime: true });
    try {
      await reject(shown);
      const region = line(shown);
      expect(region?.textContent).toBe(SAYS.out);
      expect(document.activeElement).toBe(fate(shown)?.querySelector("h2"));
      expect(fate(shown)?.querySelectorAll("button")).toHaveLength(0);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(SLOW_MS);
      });
      expect(line(shown)).toBe(region);
      expect(region?.textContent).toBe(SAYS.slow);
      expect(SAYS.slow).toContain(`${String(SLOW_MS / 1000)} seconds`);
      expect(fate(shown)?.querySelectorAll("button")).toHaveLength(0);
      release(reply(200, REJECTED));
      await settle();
      expect(line(shown)).toBe(region);
      expect(region?.textContent).toBe(SAYS.done);
    } finally {
      vi.useRealTimers();
    }
    page.end();
  });

  it("the queue read before a rejection ended says so, and so does the session's state beside it, and none read after it does", async () => {
    const page = server();
    const shown = await atQueue(page, () => reply(200, REJECTED));
    const behind = (): string[] => [...shown.container.querySelectorAll(".behind")].map((one) => one.textContent);
    expect(behind()).toEqual([]);
    await reject(shown);
    expect(behind()).toEqual([BEHIND.state, BEHIND.queue]);
    await press(shown.container, AGAIN.queue);
    expect(behind()).toEqual([]);
    page.end();
  });

  it("the line that a notice was dismissed goes, and takes no focus, once another write goes out", async () => {
    const page = server();
    const shown = await atQueue(page, () => reply(200, REJECTED));
    await reject(shown, 0);
    await press(shown.container, WORDS.dismiss);
    const dismissed = (): number => [...shown.container.querySelectorAll("p")].filter((one) => one.textContent === WORDS.dismissed).length;
    expect([dismissed(), document.activeElement?.textContent]).toEqual([1, WORDS.dismissed]);
    let release: (response: Response) => void = () => undefined;
    const before = page.answer;
    page.answer = (url) => (url.endsWith("/reject") ? new Promise((resolve) => (release = resolve)) : before(url));
    await reject(shown, 1);
    expect([dismissed(), document.activeElement === fate(shown)?.querySelector("h2")]).toEqual([0, true]);
    release(reply(500, "{}"));
    await settle();
    expect([dismissed(), document.activeElement === fate(shown)?.querySelector("h2")]).toEqual([0, true]);
    page.end();
  });

  it("each write of which nothing is known has a notice of its own", async () => {
    const page = server();
    const shown = await atQueue(page, () => reply(500, "{}"));
    await reject(shown, 0);
    await reject(shown, 1);
    expect([...shown.container.querySelectorAll(".fate h2")].map((heading) => bare(heading.textContent))).toEqual([41, 42].map((id) => bare(`${TITLES.reject} ${String(id)} ${WORDS.of} orchard`)));
    await press(shown.container, WORDS.dismiss, 0);
    expect([...shown.container.querySelectorAll(".fate h2")].map((heading) => bare(heading.textContent))).toEqual([bare(`${TITLES.reject} 42 ${WORDS.of} orchard`)]);
    page.end();
  });

  it("a refusal's Retry-After is shown with it, and nothing is sent again by itself", async () => {
    const page = server();
    const shown = await atQueue(page, () => reply(429, refusal("LIMIT_EXCEEDED", { limit: { name: "requests", max: 5 } }), { "Retry-After": "17" }));
    await reject(shown);
    expect(line(shown)?.textContent).toBe(SAYS.refused);
    expect(bare(fate(shown)?.textContent ?? "")).toContain("17");
    await settle(20);
    expect(posts(page)).toBe(1);
    page.end();
  });

  it("while one is out another is not sent, and the first's notice is the one that stands", async () => {
    const page = server();
    const shown = await atQueue(page, never);
    await reject(shown, 0);
    // The first entry's confirmation still says that it is out: the other button is the one left.
    await reject(shown, 0);
    expect(posts(page)).toBe(1);
    expect(shown.container.querySelectorAll(".fate")).toHaveLength(1);
    expect(buttons(shown.container, ACTIONS.reject.send)).toHaveLength(1);
    page.end();
  });
});
