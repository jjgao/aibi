/**
 * The form of a label, of a definition and of an evidence that a person types (D483), as it stands on the page: row R87f of the
 * display table, whose tests use no hook (D427). The rest of the form is held by `typed-edits.test.tsx`.
 */
import { describe, expect, it } from "vitest";

import { TYPES } from "../../src/operator/Descriptor";
import { TOLD } from "../../src/operator/Fate";
import { ACTIONS, SAID } from "../../src/operator/Sure";
import { NO_TEXT, WORDS } from "../../src/operator/Typed";
import { bare, said } from "./operator-support";
import { SESSION } from "./session-support";
import { walksEveryPlace } from "./time";
import { alerts, asks, begin, fields, form, heading, holds, LABEL, pressed, SHOW, type } from "./typing-support";

walksEveryPlace();

describe("the form", () => {
  it("R87f: shows the value the draft holds above an empty field, who will see the text, and what the browser makes of a line break; then the text as the server read it, uncut, before a button that sends it once; and is empty once it is made", async () => {
    expect.hasAssertions();
    const { sent, end } = begin();
    const shown = await form(LABEL);
    expect(heading(shown)).toBe(bare("Change the label of trees in the draft of the dataset orchard"));
    expect(fields(shown).map((one) => [one.tagName, one.value, one.getAttribute("autocomplete"), one.getAttribute("autocorrect"), one.getAttribute("autocapitalize"), one.getAttribute("spellcheck"), one.getAttribute("maxlength")])).toEqual([
      ["INPUT", "", "off", "off", "off", "false", null],
      ["TEXTAREA", "", "off", "off", "off", "false", null],
    ]);
    for (const words of ['In the draft: "Trees"', "for a line break that you paste, the browser puts a space or nothing", "each line break is kept as a line feed", "Whoever asks for the draft sees it from the moment it is written, and every reader once the draft is published, with the name you unlocked this page with", "It is gone too when this page locks: after ten minutes without", "at once if you press Forget the token"]) {
      expect(said(shown.container), words).toContain(bare(words));
    }
    const text = ` Pear\u202e trees ${"of the north ".repeat(200)}`;
    type(shown, 0, text);
    type(shown, 1, "Seen\nthere");
    await pressed(shown, SHOW);
    expect(sent.at(-1)).toEqual(["preview", { draft: SESSION.draft, edits: [{ op: "set", descriptor: "trees", pointer: "/label", value: text, evidence: "Seen\nthere" }] }]);
    // The fields stand still beside what is shown of them.
    expect(fields(shown).map((one) => one.matches(":disabled"))).toEqual([true, true]);
    for (const words of ["What you typed, as the draft would keep it", text.replace("\u202e", "\\u202e"), SAID["typed-edges"], "Seen\nthere", SAID["typed-seen"], SAID["evidence-seen"], "It is recorded as made by: Ada", "In the draft now"]) {
      expect(said(shown.container), words).toContain(bare(words));
    }
    await pressed(shown, ACTIONS.set.send);
    expect(sent.map(([route]) => route)).toEqual(["take-over", "preview", "change"]);
    expect(shown.container.querySelector(".fate [role='status']")?.textContent).toBe(TOLD.set.done);
    expect([fields(shown).length, said(shown.container).includes(bare(WORDS.made)), shown.container.innerHTML.includes("Pear"), holds()]).toEqual([0, true, false, false]);
    await pressed(shown, "Back to the descriptor");
    expect(asks(shown)).toBe(false);
    end();
  });

  it("R87f: the evidence of a confirmation is typed at a place of its own, and has to be there", async () => {
    expect.hasAssertions();
    const { sent, end } = begin();
    const shown = await form(`Confirm /label ${TYPES.evidence}…`);
    expect(heading(shown)).toBe(bare("Confirm /label of trees in the draft of the dataset orchard, with evidence"));
    expect(fields(shown).map(({ tagName }) => tagName)).toEqual(["TEXTAREA"]);
    await pressed(shown, SHOW);
    expect([alerts(shown), sent.map(([route]) => route)]).toEqual([[NO_TEXT.empty.evidence], ["take-over"]]);
    type(shown, 0, "Seen");
    await pressed(shown, SHOW);
    expect(sent.at(-1)?.[1]["edits"]).toEqual([{ op: "confirm", descriptor: "trees", pointers: ["/label"], evidence: "Seen" }]);
    await pressed(shown, ACTIONS.confirm.send);
    expect(shown.container.querySelector(".fate [role='status']")?.textContent).toBe(TOLD.confirm.done);
    end();
  });
});
