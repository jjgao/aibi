/**
 * A session opened, on the page (D467; row R87e): where the opening is offered, what its confirmation shows before
 * its button, where the focus goes, and what the page says where it does not offer one. What the confirmation
 * holds is held to the answer by `accept-writes.test.ts`; that it is all rendered, by `sure.test.tsx`.
 *
 * Mutants: an opening offered beside an open session, without a release, or beside a state of before a write; a
 * reason left out, or another's; the release's number or manifest, or a sentence of what a session does, left out;
 * the focus left behind, or not given back at Cancel; a button that sends what no confirmation showed.
 */
import { act } from "react";
import { describe, expect, it, vi } from "vitest";

import { boxText } from "../../src/api/box";
import { operator } from "../../src/api/operator";
import { fates, prepareOpen, sendPrepared } from "../../src/api/writes";
import { Dataset } from "../../src/operator/Datasets";
import { AGAIN, Fates, TOLD } from "../../src/operator/Fate";
import { NO_OPEN, Open, WORDS } from "../../src/operator/Open";
import { WORDS as SESSION_WORDS } from "../../src/operator/Session";
import { ACTIONS, SAID } from "../../src/operator/Sure";
import { bare, HANDLE, holding as holds, press, refusal, reply, said, server } from "./operator-support";
import { render, type Rendered } from "./render";
import { answers, digest, offered, readState, type State, stateJson } from "./session-support";

const OPEN = bare("Open a curation session on the dataset orchard…");
const names = (container: Element): string[] => [...container.querySelectorAll("button")].map((button) => bare(button.textContent));
const alert = (container: Element): string | undefined => container.querySelector('[role="alert"]')?.textContent;
const closed = (over: Readonly<Record<string, unknown>> = {}): string => stateJson({ session: null, ...over });
const shows = (state: State): Promise<Rendered> => render(<Dataset state={state} onQueue={() => undefined} onQueueAt={() => undefined} onChanges={() => undefined} />);

async function open(container: Element): Promise<void> {
  const [button] = [...container.querySelectorAll("button")].filter((one) => bare(one.textContent) === OPEN);
  await press(container, button?.textContent ?? "no opening");
}

describe("an opening on the page", () => {
  it("R87e: an opening is offered where no session is open and a release is published, and shows the release it is of, by number and manifest, all of what a session does until it ends, who sees its draft, and whose name is recorded", async () => {
    expect.hasAssertions();
    const page = server();
    const given = answers(page);
    given.state = () => reply(200, closed({ labels: [{ label: 1, manifest: digest("9"), status: "published" }, { label: 2, manifest: digest("a"), status: "published" }] }));
    const posts = (): string[] => page.sent.filter(({ method }) => method === "POST").map(({ url }) => url);
    const shown = await shows(await readState());
    expect(names(shown.container).filter((name) => name === OPEN)).toHaveLength(1);
    await open(shown.container);
    expect(posts()).toEqual([]);
    // Each sentence as D467 has it: written here by hand, not read from the table the page reads.
    let from = 0;
    const text = said(shown.container);
    for (const part of [
      "Open a curation session on the dataset orchard?",
      "Dataset: orchard",
      "The latest published release: @2",
      `That release's manifest: ${digest("a")}`,
      "A curation session is opened, and this page holds it.",
      "Its draft starts as a copy of this release, which does not change.",
      "Until the session ends, imports, re-imports, withdrawals and erasures of this dataset are refused.",
      "If this page locks, is closed or is reloaded, it loses its hold and the session stays open: it has to be taken over to go on.",
      "Readers see the draft only if they ask for it (as @draft, or by its hash), from now until the session ends.",
      "It is recorded as made by: Ada",
      "Open the session",
      "Cancel",
    ]) {
      const at = text.indexOf(bare(part), from);
      expect(at, `${part} after ${String(from)}`).toBeGreaterThanOrEqual(0);
      from = at + bare(part).length;
    }
    // The other release is nowhere in the confirmation.
    expect(shown.container.querySelector(".asking")?.textContent).not.toContain(digest("9"));
    await press(shown.container, ACTIONS.open.send);
    expect(posts()).toEqual(["/operator/datasets/orchard/session/open"]);
    // What was read before it offers no other: it says that it is behind, and the next reading that it is held.
    expect(names(shown.container)).not.toContain(OPEN);
    expect(shown.container.querySelectorAll(".behind")).toHaveLength(1);
    shown.unmount();
    given.state = () => reply(200, stateJson({ session: { session: 4, base: digest("a"), draft: digest("a"), opened_by: "operator:Ada" } }));
    const after = await shows(await readState());
    expect(said(after.container)).toContain(bare(SESSION_WORDS.held));
    expect(names(after.container)).not.toContain(OPEN);
    expect(document.documentElement.outerHTML).not.toContain(HANDLE);
    after.unmount();
    page.end();
  });

  it("is not offered where a session is open, or no release is published", async () => {
    const page = server();
    const given = answers(page);
    for (const [state, times] of [
      [closed(), 1],
      [stateJson(), 0],
      [closed({ latest: null, labels: [{ label: 2, manifest: digest("a"), status: "withdrawn" }] }), 0],
      [closed({ latest: null, labels: [] }), 0],
    ] as const) {
      given.state = () => reply(200, state);
      const shown = await shows(await readState());
      expect(names(shown.container).filter((name) => name === OPEN), state).toHaveLength(times);
      shown.unmount();
    }
    page.end();
  });

  it("says why it offers none, each reason that a person can meet at the button", async () => {
    const page = server();
    const given = answers(page);
    given.state = () => reply(200, closed());
    const told = async (state: State, before: () => void = () => undefined): Promise<string | undefined> => {
      const shown = await render(<Open state={state} />);
      before();
      await open(shown.container);
      const words = alert(shown.container);
      shown.unmount();
      return words;
    };
    const state = await readState();
    expect(await told({ ...state })).toBe(NO_OPEN.node);
    // Its latest is not listed; or it is, and is not published, which no server says.
    for (const over of [{ latest: 9 }, { latest: 2, labels: [{ label: 2, manifest: digest("a"), status: "withdrawn" }] }]) {
      given.state = () => reply(200, closed(over));
      expect(await told(await readState())).toBe(NO_OPEN["no-release"]);
    }
    given.state = () => reply(200, stateJson());
    expect(await told(await readState())).toBe(NO_OPEN["held-by"]);
    // Refused before it was made: the state is not behind, and was sent from once.
    given.state = () => reply(200, closed());
    given.open = () => reply(403, refusal("CSRF_REQUIRED"));
    const spent = await readState();
    const real = globalThis.fetch;
    vi.stubGlobal("fetch", (url: string, init?: RequestInit) => (url === "/operator/csrf" ? Promise.resolve(reply(500, "{}")) : real(url, init)));
    await act(async () => {
      await sendPrepared(offered(prepareOpen(spent)));
    });
    vi.stubGlobal("fetch", real);
    expect(await told(spent)).toBe(NO_OPEN.spent);
    expect(await told(await readState(), () => {
      operator.forget();
    })).toBe(NO_OPEN.locked);
    // Every reason has words of its own.
    expect(new Set(Object.values(NO_OPEN)).size).toBe(Object.keys(NO_OPEN).length);
    page.end();
  });

  it("the confirmation is headed by what was prepared, takes the focus as it opens, and gives it back at Cancel with nothing sent", async () => {
    const page = server();
    const given = answers(page);
    given.state = () => reply(200, closed());
    const state = await readState();
    const shown = await render(<Open state={state} />);
    expect(document.activeElement).toBe(document.body);
    await open(shown.container);
    expect(document.activeElement).toBe(shown.container.querySelector("legend h3"));
    await act(async () => {
      shown.root.render(<Open state={{ ...state, dataset: boxText("meadow") }} />);
      await Promise.resolve();
    });
    expect(bare(shown.container.querySelector("legend h3")?.textContent ?? "")).toBe(bare("Open a curation session on the dataset orchard?"));
    expect(said(shown.container)).not.toContain("meadow");
    await press(shown.container, "Cancel");
    expect([document.activeElement?.tagName, bare(document.activeElement?.textContent ?? "")]).toEqual(["BUTTON", bare("Open a curation session on the dataset meadow…")]);
    expect([page.sent.filter(({ method }) => method === "POST"), fates.live()]).toEqual([[], []]);
    shown.unmount();
    page.end();
  });

  it("what became of it is told at the top, whatever the answer, and sends a person back to the dataset", async () => {
    const page = server();
    const given = answers(page);
    const fate = (container: Element): string => [...container.querySelectorAll(".fate [role='status']")].map((one) => one.textContent).join("|");
    for (const [answer, words, held] of [
      [() => reply(200, JSON.stringify({ dataset: "orchard", session: 4, base: digest("a"), draft: digest("a"), handle: HANDLE })), TOLD.open.done, true],
      [() => reply(200, JSON.stringify({ dataset: "orchard", session: 4, base: digest("9"), draft: digest("9"), handle: HANDLE })), TOLD.open.unknown, false],
      [() => reply(409, refusal("CONFLICT")), TOLD.open.gone, false],
      [() => reply(409, refusal("SESSION_OPEN")), TOLD.open.refused, false],
      [() => reply(500, "{}"), TOLD.open.unknown, false],
      [() => Promise.reject(new TypeError("lost")), TOLD.open.unknown, false],
    ] as const) {
      given.state = () => reply(200, closed());
      given.open = answer;
      const asked: unknown[] = [];
      const top = await render(<Fates onAgain={(what) => asked.push(what)} />);
      const shown = await render(<Open state={await readState()} />);
      await open(shown.container);
      await press(shown.container, ACTIONS.open.send);
      expect(fate(top.container)).toBe(words);
      await press(top.container, AGAIN.dataset);
      expect(asked).toEqual(["dataset"]);
      expect(holds(top.container, HANDLE)).toBe(0);
      given.state = () => reply(200, stateJson({ session: { session: 4, base: digest("a"), draft: digest("a"), opened_by: "operator:Ada" } }));
      const { session } = await readState();
      expect(session !== null && fates.held(session), words).toBe(held);
      top.unmount();
      shown.unmount();
      operator.forget();
    }
    page.end();
  });

  it("no sentence of an opening calls its draft published or hidden", () => {
    const texts = [...Object.values(WORDS), ...Object.values(NO_OPEN), ...Object.values(TOLD.open), SAID.opens, SAID.readers];
    expect(texts.filter((text) => /publish/iu.test(text))).toEqual([NO_OPEN["no-release"]]);
    expect(texts.filter((text) => /hidden|nobody|no one|private/iu.test(text))).toEqual([]);
  });
});
