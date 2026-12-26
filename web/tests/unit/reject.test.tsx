/**
 * The rejection of an open proposal (D464; row R99): its button on the entry, what its confirmation shows,
 * where the focus goes, and why it is not offered where it is not.
 *
 * Mutants: a button on a proposal the draft holds; no reason, or another's; the confirmation of another
 * proposal, or under a heading made from the page beside it; a group its heading does not name; the focus left behind as it opens, or not given back at Cancel; a part of the proposal that the
 * confirmation does not show; the button gone after an answer; a word of the effect left out.
 */
import { act } from "react";
import { describe, expect, it } from "vitest";

import { boxText } from "../../src/api/box";
import { NOT_OFFERED, Reject, WORDS } from "../../src/operator/Reject";
import { ACTIONS, SAID } from "../../src/operator/Sure";
import { bare, buttons, press, proposal, queueJson, queueOf, REJECTED, reply, said, server } from "./operator-support";
import { render, type Rendered } from "./render";

type Queue = Awaited<ReturnType<typeof queueOf>>;

const asks = (container: Element): HTMLButtonElement[] => [...container.querySelectorAll("button")].filter((button) => bare(button.textContent).startsWith(bare(WORDS.action)));

function open(container: Element): Promise<void> {
  const [button] = asks(container);
  return press(container, button?.textContent ?? "no button");
}

async function entry(queue: Queue, nth = 0): Promise<Rendered> {
  const found = queue.proposals[nth];
  if (found === undefined) {
    throw new Error("no proposal");
  }
  return render(<Reject queue={queue} proposal={found} />);
}

describe("the rejection of a proposal", () => {
  it("R99: the confirmation shows all of the proposal, that it is final, what stays as it is and whose name is recorded, and is not offered where it cannot be, saying why", async () => {
    expect.hasAssertions();
    const page = server();
    const odd = proposal({ id: 52, stale: true, remove: true, value: { b: [1, null], a: "kept" }, pointer: "/key" });
    delete odd["evidence"];
    page.answer = () => reply(200, queueJson({ proposals: [proposal(), odd, proposal({ id: 53, accepted_in_draft: true }), proposal({ id: 54, evidence: "e".repeat(65_537) }), proposal({ id: 55, pointer: "", remove: true, value: null })] }));
    const queue = await queueOf();

    const plain = await entry(queue);
    expect(said(plain.container)).toBe(bare("Reject proposal 41…"));
    await open(plain.container);
    const words = said(plain.container);
    expect(words.startsWith(bare("Reject proposal 41 of the dataset orchard?"))).toBe(true);
    for (const part of ["Dataset: orchard", "Release this queue is of: @7", `sha256:${"a".repeat(64)}`, "Proposal: 41", "Proposed by: assistant:proposer", "Proposed at: 2026-12-01T10:00:00Z", `sha256:${"b".repeat(64)}`, SAID.current, "Descriptor: tab:trees", "Field: /label", 'Value: "The trees"', "The source names it so.", SAID["rejection-final"], SAID["nothing-changes"], "It is recorded as made by: Ada"]) {
      expect(words, part).toContain(bare(part));
    }

    const strange = await entry(queue, 1);
    await open(strange.container);
    for (const part of ["Proposal: 52", SAID.stale, "Field: /key", SAID["removes-field"], 'a: "kept"', "b:", "null", SAID.contradicts, `Evidence: ${SAID["no-evidence"]}`]) {
      expect(said(strange.container), part).toContain(bare(part));
    }

    const removes = await entry(queue, 4);
    await open(removes.container);
    for (const part of [`Field: ${SAID["whole-descriptor"]}`, `Change: ${SAID["removes-descriptor"]}`]) {
      expect(said(removes.container), part).toContain(bare(part));
    }
    expect(said(removes.container)).not.toContain(bare("Value:"));

    // The draft holds it: no button, and why.
    const accepted = await entry(queue, 2);
    expect(accepted.container.querySelectorAll("button")).toHaveLength(0);
    expect(accepted.container.textContent).toBe(NOT_OFFERED.accepted);
    // The page cannot show it whole: pressed, it says so and names the way that can.
    const cut = await entry(queue, 3);
    await open(cut.container);
    expect(cut.container.querySelector('[role="alert"]')?.textContent).toBe(NOT_OFFERED["not-whole"]);
    expect(NOT_OFFERED["not-whole"]).toContain("aibi reject");
    expect([asks(cut.container).length, buttons(cut.container, ACTIONS.reject.send).length]).toEqual([1, 0]);
    expect(page.sent.filter((request) => request.method === "POST")).toEqual([]);

    // Locked: nothing to record it as. A node of the queue of before a lock is the same.
    const [first] = queue.proposals;
    page.end();
    const locked = await render(first === undefined ? null : <Reject queue={queue} proposal={first} />);
    await open(locked.container);
    expect(locked.container.querySelector('[role="alert"]')?.textContent).toBe(NOT_OFFERED.locked);
    const copied = await render(first === undefined ? null : <Reject queue={queue} proposal={{ ...first }} />);
    await open(copied.container);
    expect(copied.container.querySelector('[role="alert"]')?.textContent).toBe(NOT_OFFERED.node);
    for (const one of [plain, strange, removes, accepted, cut, locked, copied]) {
      one.unmount();
    }
  });

  it("its heading, which names it, is made from what was prepared, whatever queue and proposal are put beside it", async () => {
    const page = server();
    page.answer = () => reply(200, queueJson({ proposals: [proposal(), proposal({ id: 42 })] }));
    const queue = await queueOf();
    const [first, second] = queue.proposals;
    if (first === undefined || second === undefined) {
      throw new Error("no proposals");
    }
    const shown = await render(<Reject queue={queue} proposal={first} />);
    await open(shown.container);
    const group = shown.container.querySelector(".asking");
    const heading = bare("Reject proposal 41 of the dataset orchard?");
    expect([group?.tagName, group?.firstElementChild?.tagName, group?.hasAttribute("aria-label")]).toEqual(["FIELDSET", "LEGEND", false]);
    expect(bare(group?.querySelector("legend h3")?.textContent ?? "")).toBe(heading);
    await act(async () => {
      shown.root.render(<Reject queue={{ ...queue, dataset: boxText("meadow") }} proposal={second} />);
      await Promise.resolve();
    });
    expect(bare(shown.container.querySelector(".asking legend h3")?.textContent ?? "")).toBe(heading);
    expect(said(shown.container)).toContain(bare("Proposal: 41"));
    expect(said(shown.container)).not.toContain("meadow");
    shown.unmount();
    page.end();
  });

  it("opens with the focus on its heading, gives it back to the button at Cancel, and once sent is a button again that says why it does nothing", async () => {
    const page = server();
    page.answer = (url) => (url.endsWith("/reject") ? reply(200, REJECTED) : reply(200, queueJson({ proposals: [proposal()] })));
    const shown = await entry(await queueOf());
    // It takes no focus by being shown.
    expect(document.activeElement).toBe(document.body);
    await open(shown.container);
    expect(document.activeElement).toBe(shown.container.querySelector("h3"));
    await press(shown.container, "Cancel");
    expect(document.activeElement).toBe(asks(shown.container)[0]);
    await open(shown.container);
    const before = page.sent.length;
    page.answer = () => reply(200, REJECTED);
    await press(shown.container, ACTIONS.reject.send);
    expect(page.sent.length).toBe(before + 1);
    expect(buttons(shown.container, ACTIONS.reject.send)).toHaveLength(0);
    // The focus is the fate's to take, not the button's.
    expect(document.activeElement).not.toBe(asks(shown.container)[0]);
    await open(shown.container);
    expect(shown.container.querySelector('[role="alert"]')?.textContent).toBe(NOT_OFFERED.spent);
    expect(page.sent.length).toBe(before + 1);
    shown.unmount();
    page.end();
  });
});
