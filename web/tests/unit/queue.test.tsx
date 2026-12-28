/**
 * The curation queue (D462, R85): what it says of itself, its two entries that stand here, and what the
 * server left out, over all 32 patterns of four sections empty or not and items left out or not. What an
 * empty section may say is decided here by writing the queue out: the sections are the items' order, and
 * the server drops a tail of it, so an empty section is known to be empty exactly when no item dropped
 * could have stood in it.
 *
 * Mutants: "None." for a section whose items were left out, and the reverse; the break said in an earlier
 * section, in each, or not at all; said while entries are hidden; the sections' order; `truncated` left
 * out, or taken for a count of the page's; the as-of words on a latest queue, or missing on the other; an
 * undeclared coverage called a whole descriptor; a field's status, author, time or evidence dropped.
 */
import { describe, expect, it } from "vitest";

import { boxText, readText } from "../../src/api/box";
import { Queue } from "../../src/operator/Queue";
import { bare, boxed, press, QUEUE, queueJson, said, STATE } from "./operator-support";
import { render } from "./render";

const SECTIONS = ["fields", "undeclared", "proposals", "notes"] as const;
const LABELS = { fields: "fields not confirmed", undeclared: "not declared", proposals: "open proposals", notes: "import report" } as const;

/** What each section's button shows more of. */
const MORE = { fields: "fields not confirmed", undeclared: "items not declared", proposals: "open proposals", notes: "notes" } as const;

const field = (over: Readonly<Record<string, unknown>> = {}) => ({ descriptor: "sites", kind: "table", pointer: "/definition", status: "proposed", by: "importer:x@1", at: "T0", value: "Places", ...over });
const proposal = (over: Readonly<Record<string, unknown>> = {}) => ({ id: 1, descriptor: "sites", pointer: "/definition", value: "Places", remove: false, proposer: "agent:helper", at: "T1", release: `sha256:${"a".repeat(64)}`, stale: false, accepted_in_draft: false, ...over });
const ONE = {
  fields: field(),
  undeclared: { descriptor: "cov:visits.site_id", kind: "coverage", pointer: "" },
  proposals: proposal(),
  notes: { kind: "gap", message: [{ text: "Rows" }] },
} as const;

const NONE = bare("None.");
const LEFT = bare("None in this answer: the server left items out.");
const BREAKS = bare("The server left items out from here on.");
const FOLLOW = bare("More entries follow");
const times = (text: string, part: string): number => text.split(part).length - 1;

async function shown(json: string, asOf = false) {
  const page = await render(<Queue onDescriptor={() => undefined} answer={boxed("queue", json)} asOf={asOf} beside={null} onAccept={() => undefined} />);
  const section = (name: (typeof SECTIONS)[number]): Element => {
    const found = page.container.querySelector(`section[aria-label="${LABELS[name]}"]`);
    if (found === null) {
      throw new Error(`no section ${name}`);
    }
    return found;
  };
  return { page, section };
}

describe("the curation queue", () => {
  it("R85: shows its release, what it leaves out and its sections' entries as data, and calls a section empty only where that is known, for all 32 patterns", async () => {
    expect.hasAssertions();
    for (let pattern = 0; pattern < 32; pattern += 1) {
      const held = SECTIONS.filter((_, index) => ((pattern >> index) & 1) === 1);
      const truncated = pattern >= 16 ? 3 : 0;
      const { page, section } = await shown(queueJson({ ...Object.fromEntries(held.map((name) => [name, [ONE[name]]])), truncated }));
      const at = `${held.join(", ")} held, ${String(truncated)} left out`;
      const whole = said(page.container);
      expect(whole, at).toContain(bare(`Dataset orchard, release @7 Manifest sha256:${"a".repeat(64)}`));
      expect(whole, at).toContain(bare("Its values are this release's, not an open draft's."));
      expect(whole.includes(bare("Items the server left out of this answer: 3.")), at).toBe(truncated > 0);
      expect(whole.includes(bare("The server left nothing out of this answer.")), at).toBe(truncated === 0);
      // The last place an item can have been dropped before: the last section with an entry.
      const last = Math.max(-1, ...held.map((name) => SECTIONS.indexOf(name)));
      SECTIONS.forEach((name, index) => {
        const words = said(section(name));
        expect(section(name).querySelectorAll(".entry"), `${at}: ${name}`).toHaveLength(held.includes(name) ? 1 : 0);
        const known = truncated === 0 || index < last;
        expect([words.includes(NONE), words.includes(LEFT)], `${at}: ${name}`).toEqual(held.includes(name) ? [false, false] : [known, !known]);
        expect(words.includes(BREAKS), `${at}: ${name}`).toBe(truncated > 0 && index === last);
        if (words.includes(BREAKS)) {
          expect(words.endsWith(BREAKS), at).toBe(true);
        }
      });
      expect([...page.container.querySelectorAll("section")].map((one) => one.getAttribute("aria-label")), at).toEqual(SECTIONS.map((name) => LABELS[name]));
      page.unmount();
    }
  });

  it("says that the answer breaks off only once every entry before it is shown", async () => {
    for (const name of SECTIONS) {
      const { page, section } = await shown(queueJson({ [name]: Array.from({ length: 45 }, () => ONE[name]), truncated: 9 }));
      for (const count of [20, 40, 45]) {
        expect(section(name).querySelectorAll(".entry")).toHaveLength(count);
        const words = said(page.container);
        expect([times(words, FOLLOW), times(words, BREAKS)], `${name} ${String(count)}`).toEqual(count < 45 ? [1, 0] : [0, 1]);
        if (count < 45) {
          await press(page.container, `Show 20 more ${MORE[name]}`);
        }
      }
      page.unmount();
    }
  });

  it("says of a queue as of a chosen release alone that its proposals are those open now", async () => {
    const words = bare(
      "This queue is as of a release you chose. Its proposals are the ones open now: whether one is made against the latest published release is judged against that release, not this one, and whether one is accepted is judged against the draft open now.",
    );
    for (const asOf of [false, true]) {
      const { page } = await shown(queueJson({ proposals: [proposal({ stale: true, accepted_in_draft: true })] }), asOf);
      expect(said(page.container).includes(words)).toBe(asOf);
      page.unmount();
    }
  });

  it("shows an unconfirmed field with its status in words, who wrote it, when, its value and its evidence", async () => {
    const statuses = { imported_default: "filled in by convention", proposed: "a proposed value the release already carries" };
    for (const [status, words] of Object.entries(statuses)) {
      for (const [evidence, evidenceWords] of [
        [{}, "no evidence given"],
        [{ evidence: "Seen" }, "Seen"],
      ] as const) {
        for (const [pointer, place] of [
          ["", "the whole descriptor"],
          ["/definition", "/definition"],
        ] as const) {
          const { page, section } = await shown(queueJson({ fields: [field({ status, pointer, value: null, ...evidence })] }));
          expect(said(section("fields"))).toBe(bare(`In the release, not confirmed table sites: ${place} ${words}, by importer:x@1 at T0 Value: null Evidence: ${evidenceWords}`));
          page.unmount();
        }
      }
    }
    const answer = boxed("queue", queueJson({ fields: [field()] }));
    const strange = { ...answer, fields: answer.fields.map((one) => ({ ...one, status: boxText("Proposed") })) };
    const page = await render(<Queue onDescriptor={() => undefined} answer={strange} asOf={false} beside={null} onAccept={() => undefined} />);
    expect(said(page.container)).toContain(bare("status not known to this page: Proposed, by importer:x@1"));
    page.unmount();
  });

  it("shows what nobody declared, and an undeclared coverage as that and not as a whole descriptor", async () => {
    const { page, section } = await shown(queueJson({ undeclared: [ONE.undeclared, { descriptor: "visits", kind: "table", pointer: "/fields/grain" }] }));
    expect(said(section("undeclared"))).toBe(bare("Not declared coverage cov:visits.site_id: the coverage is not declared nobody declared this table visits: /fields/grain nobody declared this"));
    page.unmount();
  });

  it("leads from each entry that is of a descriptor to that one in the open session's draft, and from what is no descriptor, or beside no session, to none (D481)", async () => {
    const fields = [field(), field({ descriptor: "rel:visits.site_id", pointer: "" })];
    const undeclared = [ONE.undeclared, { descriptor: "visits", kind: "table", pointer: "/fields/grain" }];
    const answer = boxed("queue", queueJson({ fields, undeclared, proposals: [proposal({ descriptor: "sites.name" })], notes: [ONE.notes] }));
    const state = boxed("dataset_state", STATE);
    for (const [beside, leads] of [
      [state, ["sites", "rel:visits.site_id", "visits", "sites.name"]],
      [{ ...state, session: null }, []],
      ["pending", []],
      [null, []],
    ] as const) {
      const led: unknown[][] = [];
      const page = await render(<Queue onDescriptor={(session, { descriptor }) => led.push([session, readText(descriptor)])} answer={answer} asOf={false} beside={beside} onAccept={() => undefined} />);
      for (const button of page.container.querySelectorAll("button")) {
        if (/^Open .+ in the draft$/u.test(button.textContent)) {
          button.click();
        }
      }
      // The session is the state's own node, which the read of the descriptor is asked with.
      expect(led).toEqual(leads.map((id) => [state.session, id]));
      expect(led.every(([session]) => session === state.session)).toBe(true);
      page.unmount();
    }
  });

  it("says of a proposal of a whole descriptor that there may be none until it is accepted, and of no other; and names the descriptor whole on the way to it (D481)", async () => {
    const adds = "This proposal is of a whole descriptor. If there is none with this id yet, the draft holds it only once the proposal is accepted.";
    const id = `trees.${"d".repeat(3_000)}e`;
    const beside = boxed("dataset_state", STATE);
    for (const [over, wanted] of [
      [{ pointer: "", value: { id } }, true],
      [{ pointer: "", value: null, remove: true }, false],
      [{ pointer: "", value: { id }, accepted_in_draft: true }, false],
      [{ pointer: "/definition" }, false],
    ] as const) {
      const page = await render(<Queue onDescriptor={() => undefined} answer={boxed("queue", queueJson({ proposals: [proposal({ descriptor: id, ...over })] }))} asOf={false} beside={beside} onAccept={() => undefined} />);
      expect(said(page.container).includes(bare(adds)), JSON.stringify(over).slice(0, 60)).toBe(wanted);
      expect([...page.container.querySelectorAll("button")].map((button) => bare(button.textContent))).toContain(bare(`Open ${id} in the draft`));
      page.unmount();
    }
  });

  it("shows a proposal of the value the release holds in both places, and says that this can be", async () => {
    const { page, section } = await shown(queueJson({ fields: [field()], proposals: [proposal()] }));
    expect(said(section("fields"))).toContain(bare('Value: "Places"'));
    expect(said(section("proposals"))).toContain(bare('Value: "Places"'));
    expect(said(section("proposals"))).toContain(bare("A proposal changes nothing until it is accepted and published; the release may already hold the same value."));
    page.unmount();
  });

  it("shows a proposal made against a release since withdrawn as stale, beside the release it was made against", async () => {
    // After a withdrawal the latest published release is an older one: the proposal's own release is not it.
    const { page, section } = await shown(queueJson({ proposals: [proposal({ stale: true, release: `sha256:${"b".repeat(64)}` })] }));
    expect(said(section("proposals"))).toContain(bare(`Made against the release sha256:${"b".repeat(64)}; not made against the latest published release`));
    page.unmount();
  });

  it("shows every entry of the server's own queue, in its order", async () => {
    const raw = JSON.parse(QUEUE) as Record<(typeof SECTIONS)[number], { descriptor?: string }[]>;
    const { page, section } = await shown(QUEUE);
    for (const name of SECTIONS) {
      const entries = [...section(name).querySelectorAll(".entry")];
      expect(entries).toHaveLength(raw[name].length);
      raw[name].forEach((entry, index) => {
        expect(entries[index]?.querySelector(".place bdi")?.textContent ?? undefined).toBe(entry.descriptor);
      });
    }
    page.unmount();
  });
});
