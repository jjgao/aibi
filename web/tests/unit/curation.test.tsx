/**
 * The operator screens as a whole (D462): the four rows `src/operator/Curation.tsx` holds, each through
 * the page's own client and seam against a fake server. Where the person can go, and what is asked on the
 * way, is `curation-flow.test.tsx`'s; what each screen shows of an answer is its own row's test.
 *
 * Mutants: an unknown read said to be empty, or an unreadable one unknown; the last answer left beside
 * the next read; a read asked again by itself; a reason's words given to another; the token written into
 * a prop, a ref, a state or a box; a raw body read by a screen; a screen that imports the client; the
 * screens left mounted on a lock, for one reason of six; an answer kept in a module.
 */
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { act, useRef, useState } from "react";
import { describe, expect, it, vi } from "vitest";

import { boxText } from "../../src/api/box";
import { operator } from "../../src/api/operator";
import type { ReadOutcome } from "../../src/api/reads";
import { fates } from "../../src/api/writes";
import { Text } from "../../src/layout/Text";
import { Curation, type Held, Result } from "../../src/operator/Curation";
import { REFUSED } from "../../src/operator/Edits";
import { DROPPED } from "../../src/operator/LockedFate";
import { LOCKED_WORDS } from "../../src/operator/Shell";
import { hold, holds } from "./holds";
import { bare, brief as answered, buttons, CSRF, DATASETS, DESCRIPTOR, HANDLE, heldTexts, holding, never, opened, OPEN, PART, press, PREVIEW, CHANGES, EDIT as EDITED, QUEUE, refusal, reply, rereads, type Server, server, served, settle, STATE, TOKEN, WITHDRAWAL, WITHDRAWN } from "./operator-support";
import { render, type Rendered } from "./render";
import { walksEveryPlace } from "./time";

walksEveryPlace();

const AGAIN = "Read again";

const ACCEPT = "what accepting a proposal would change";
const EDIT = "what an edit of the draft would change";
/** The places that show what a change would do: they are offered to the page that holds the session alone. */
const TYPED = "what a typed evidence would change";
/** Of a dataset with no session open, which a withdrawal waits for (D490). */
const WITHDRAW = "what a withdrawal would change";
const HOLDING = [ACCEPT, EDIT, TYPED];
const EVIDENCE = "Seen in the README";
/** The page is on the form of a typed evidence, whose preview answers of it as the server's does (D483). */
let typing = false;
/** The dataset has no session open, as the server answered it once one was discarded. */
let closed = false;

/** The places a person can stand in, each with the presses that lead to it from the list. */
const PLACES: Readonly<Record<string, readonly string[]>> = {
  list: [],
  dataset: ["Open d"],
  queue: ["Open d", "Queue"],
  "queue as of a release": ["Open d", "Queue as of release @2"],
  "what the draft changes": ["Open d", "What the draft changes"],
  "what the draft holds": ["Open d", "What the draft holds"],
  "a descriptor of the draft": ["Open d", "What the draft holds", "Next part of the list", "Open sites"],
  [ACCEPT]: ["Open d", "Queue", "Accept proposal 2…"],
  [EDIT]: ["Open d", "What the draft holds", "Next part of the list", "Open sites", "Confirm /definition…"],
  [WITHDRAW]: ["Open d", "Withdraw release @2…"],
  [TYPED]: ["Open d", "What the draft holds", "Next part of the list", "Open sites", "Confirm /definition with evidence…", "Show what this would change…"],
};

/** What the server answers, and to a preview of a typed evidence that very evidence. */
const brief: typeof answered = (url) => {
  if (closed && url === "/operator/datasets/d") {
    return reply(200, JSON.stringify({ ...(JSON.parse(STATE) as object), session: null }));
  }
  if (!typing || !url.endsWith("/session/preview")) {
    return answered(url);
  }
  const body = JSON.parse(EDITED) as { edits: object[] };
  return reply(200, JSON.stringify({ ...body, edits: body.edits.map((edit) => ({ ...edit, evidence: EVIDENCE })) }));
};

async function goTo(page: Rendered, place: string): Promise<void> {
  if (HOLDING.includes(place)) {
    await act(async () => {
      await hold(operator, "d", { session: OPEN.session, base: OPEN.base, draft: OPEN.draft }, HANDLE);
    });
  }
  typing = place === TYPED;
  closed = place === WITHDRAW;
  await presses(page.container, PLACES[place] ?? []);
}

/** Press each, with an evidence typed before what shows what it would change. */
async function presses(container: Element, all: readonly string[]): Promise<void> {
  for (const words of all) {
    if (words === "Show what this would change…") {
      typeInto(container, EVIDENCE);
    }
    await press(container, words);
  }
}

/** Type into the one field of the place's form. */
function typeInto(container: Element, text: string): void {
  const field = container.querySelector("section.curation textarea");
  if (!(field instanceof HTMLTextAreaElement)) {
    throw new Error("no field");
  }
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value")?.set?.call(field, text);
    field.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

/** Texts of the fixture's answers, one of each at least on every place once it is read. */
const OF_THE_ANSWERS = ["Ada Lovelace", "sha256:", "agent:helper", "visits", "importer:aibi"];

/** Which of them a page still holds, in its DOM or in React's state. */
function still(page: Rendered): string[] {
  const held = heldTexts(page.container);
  return OF_THE_ANSWERS.filter((text) => held.some((one) => one.includes(text)));
}

describe("the operator screens", () => {
  it("R81: a read that gave no answer to show is said for what it is, never as an empty or an earlier answer, and is not sent again by itself", async () => {
    expect.hasAssertions();
    type Unknown = Extract<ReadOutcome<never>, { readonly kind: "unknown" }>["reason"];
    type Unsent = Extract<ReadOutcome<never>, { readonly kind: "unsent" }>["what"];
    const unknown: Readonly<Record<Unknown, string>> = {
      network: "Nothing is known of this read: no answer came from the server.",
      aborted: "Nothing is known of this read: it was ended before its answer came.",
      interrupted: "Nothing is known of this read: its answer was cut off.",
      tooLarge: "The answer is larger than this page reads, and reading again will not help. Use the aibi command line, which reads it whole.",
      notJson: "Nothing is known of this read: what came back is not JSON.",
      notUtf8: "Nothing is known of this read: what came back is not UTF-8 text.",
      undecodable: "Nothing is known of this read: what came back is JSON this page cannot decode.",
      failed: "Nothing is known of this read: this page failed at reading what came back.",
      stale: "Nothing is known of this read: its answer came after the token was forgotten or locked.",
      repeated: "Nothing is known of this read: the server says that it was sent before, and does not answer it again.",
      session: "The session has changed: the server answered of another curation session on the dataset than the one this was asked of. Nothing of the answer is shown.",
    };
    const reopen = "Open the dataset again and choose it there.";
    const unsent: Readonly<Record<Unsent, string>> = {
      token: "Not sent: the curator token is not in its form.",
      name: "Not sent: the operator's name is not one the server accepts.",
      dataset: "Not sent: the dataset's id is not in its form.",
      edits: "Not sent: the edits are not ones this page sends.",
      session: "Not sent: this page holds no curation session on the dataset, or holds it at another draft than the one shown. Open the dataset again.",
      busy: "Not sent: this page waits for its answer to another such question, and asks one at a time. Read again once that one has ended.",
      node: `Not sent: the release, the session, the proposal, the descriptor or its field was not taken from an answer that this page read. ${reopen}`,
      origin: `Not sent: the release, the session, the proposal, the descriptor or its field was taken from another answer than the one it is chosen in. ${reopen}`,
      stale: `Not sent: the release, the session, the proposal, the descriptor or its field was read before the last lock. ${reopen}`,
      member: "Not sent: the release or the proposal has no number, the session no draft, the descriptor no id, or its field no pointer that the page can ask for.",
      id: "Not sent: the release's or the proposal's number is not one the page can ask for.",
    };
    // Each outcome alone: its own words, and "Read again" but where that cannot help.
    const cases: readonly (readonly [Held<never>, string, boolean])[] = [
      ...Object.entries(unknown).map(([reason, words]) => [{ kind: "unknown", reason: reason as Unknown }, words, reason !== "tooLarge"] as const),
      ...Object.entries(unsent).map(([what, words]) => [{ kind: "unsent", what: what as Unsent }, words, true] as const),
      [{ kind: "pending" }, "Reading…", false],
      [{ kind: "unreadable" }, "The server answered, but this page cannot read the answer, so nothing of it is shown.", true],
      [{ kind: "failed" }, "This page failed to make the read. Nothing is known of it.", true],
      [
        { kind: "deadline" },
        "No answer came within 45 seconds. Nothing is known of this read. Reading again asks again once an earlier read ends; if no answer comes, forgetting the token and unlocking again ends the waiting reads.",
        true,
      ],
      [{ kind: "locked", reason: "idle" }, "", false],
    ];
    for (const [held, words, again] of cases) {
      let asked = 0;
      const page = await render(
        <Result
          held={held}
          show={() => <p>shown</p>}
          onAgain={() => {
            asked += 1;
          }}
        />,
      );
      expect(page.words(), JSON.stringify(held)).toBe(`${words}${again ? ` ${AGAIN}` : ""}`);
      for (const button of page.container.querySelectorAll("button")) {
        button.click();
      }
      expect(asked).toBe(again ? 1 : 0);
      page.unmount();
    }
    // Where the read was asked of a node of an earlier answer, or in a session, that is what is read anew, if it is what failed.
    const anew = new Set(["unknown session", "unsent node", "unsent origin", "unsent stale", "unsent member", "unsent id", "unsent session"]);
    for (const [held, words, again] of cases) {
      const pressed: string[] = [];
      const key = `${held.kind} ${"reason" in held ? held.reason : "what" in held ? held.what : ""}`;
      const page = await render(<Result held={held} show={() => <p>shown</p>} onAgain={() => pressed.push("again")} of={{ gone: [], fixed: false, form: false, onDataset: () => pressed.push("dataset") }} />);
      expect(page.words(), key).toBe(`${words}${anew.has(key) ? " Read the dataset again" : again ? ` ${AGAIN}` : ""}`);
      for (const button of page.container.querySelectorAll("button")) {
        button.click();
      }
      expect(pressed, key).toEqual(anew.has(key) ? ["dataset"] : again ? ["again"] : []);
      page.unmount();
    }
    // At every place, through the client: what comes back instead of an answer, asked once; and an
    // answer that was there is gone while the next one is awaited, and after it fails.
    const replies: readonly (readonly [string, () => Response | Promise<Response>, string])[] = [
      ["a dropped connection", () => Promise.reject(new TypeError("Failed to fetch")), unknown.network],
      ["a page of HTML", () => new Response("<html>", { status: 502, headers: { "Content-Type": "text/html" } }), unknown.notJson],
      ["another answer's shape", () => reply(200, '{"datasets":7}'), "The server answered, but this page cannot read the answer, so nothing of it is shown."],
      ["a refusal", () => reply(409, refusal("DATASET_BUSY")), "The request was refused. DATASET_BUSY at the document as a whole : The server's words."],
      ["a refusal that says when", () => reply(503, refusal("LIMIT_EXCEEDED"), { "Retry-After": "7" }), "The request was refused. LIMIT_EXCEEDED at the document as a whole : The server's words."],
      ["a body of no refusal", () => reply(409, '{"refusals":[]}'), "The server answered, but this page cannot read the answer, so nothing of it is shown."],
    ];
    for (const place of Object.keys(PLACES)) {
      const page = server();
      page.answer = brief;
      const shown = await opened();
      await goTo(shown, place);
      const again = rereads(shown.container);
      expect(again).toEqual([AGAIN]);
      const reads = place.startsWith("queue") ? 2 : 1;
      // The release, the session or the proposal a person chose is the place itself, and is kept until they leave it.
      const chosen = place === "queue as of a release" || place === WITHDRAW ? ["sha256:"] : ["what the draft changes", "what the draft holds", "a descriptor of the draft"].includes(place) ? ["Ada Lovelace", "sha256:"] : place === ACCEPT ? ["sha256:", "agent:helper"] : place === EDIT || place === TYPED ? ["Ada Lovelace", "sha256:", "importer:aibi"] : [];
      for (const [name, came, words] of replies) {
        // The answer is there, then the same reads bring `came`: each asked once more, and no more.
        page.answer = brief;
        for (const words_ of again) {
          await press(shown.container, words_);
        }
        expect(still(shown), `${place}: ${name}, before`).not.toEqual([]);
        page.answer = came;
        const sent = page.sent.length;
        for (const words_ of again) {
          await press(shown.container, words_);
        }
        await settle();
        expect(page.sent.length - sent, `${place}: ${name}, sent`).toBe(reads);
        expect(still(shown), `${place}: ${name}`).toEqual(chosen);
        // An answer that is not of the change, the session and the draft a preview was asked for is none (D467, D481).
        const said = HOLDING.includes(place) && name === "another answer's shape" ? unknown.undecodable : words;
        expect(bare(shown.container.textContent).split(bare(said)).length - 1, `${place}: ${name}`).toBe(reads);
      }
      page.answer = brief;
      for (const words_ of again) {
        await press(shown.container, words_);
      }
      page.answer = never;
      for (const button of again.flatMap((words_) => buttons(shown.container, words_))) {
        act(() => {
          button.click();
        });
      }
      await settle();
      expect(still(shown), `${place}, awaited`).toEqual(chosen);
      expect(shown.container.textContent.split("Reading…").length - 1, place).toBe(reads);
      page.end();
    }
  });

  it("a read that would only be refused again is not offered again, at any place: the dataset is read anew in its place (D480)", async () => {
    // The server's refusals of each read, by status and code (`test_read_refusals.py`), and the oracle: each is of one of
    // these, and what says that a thing is gone, or that the draft as it is has no such answer, is for good.
    const GIVEN = JSON.parse(readFileSync(path.join(import.meta.dirname, "../fixtures/read-refusals.json"), "utf8")) as Readonly<Record<string, readonly (readonly [number, string])[]>>;
    const READS: Readonly<Record<string, string>> = {
      list: "datasets",
      dataset: "dataset_state",
      queue: "queue",
      "queue as of a release": "queue",
      "what the draft changes": "session_changes",
      "what the draft holds": "session_descriptors",
      "a descriptor of the draft": "session_descriptor",
      [ACCEPT]: "accept_preview",
      [EDIT]: "edits_preview",
      [TYPED]: "edits_preview",
      [WITHDRAW]: "withdraw_preview",
    };
    const drafts = ["what the draft changes", "what the draft holds", "a descriptor of the draft", ACCEPT, EDIT, TYPED];
    const GONE: Readonly<Record<string, readonly string[]>> = {
      "409 CONFLICT": drafts,
      "409 NO_SESSION": drafts,
      "404 UNKNOWN_PROPOSAL": [ACCEPT],
      "404 NOT_FOUND": ["a descriptor of the draft"],
      "409 RELEASE_WITHDRAWN": ["queue as of a release", WITHDRAW],
      "404 UNKNOWN_RELEASE": [WITHDRAW],
    };
    // What passes, wherever it comes: the page's own hold on the server, a limit, a place that was taken, work under way, a
    // failure; what another can still bring about; and what no request of this page's is refused with.
    const PASSES = ["400 HOST_NOT_ALLOWED", "400 OPERATOR_REQUIRED", "401 TOKEN_REQUIRED", "403 CSRF_REQUIRED", "403 ORIGIN_NOT_ALLOWED", "408 LIMIT_EXCEEDED", "429 LIMIT_EXCEEDED", "503 LIMIT_EXCEEDED", "409 DATASET_BUSY", "500 INTERNAL_ERROR", "404 UNKNOWN_DATASET", "404 UNKNOWN_RELEASE", "405 METHOD_NOT_ALLOWED", "409 ALREADY_SENT", "413 LIMIT_EXCEEDED", "415 UNSUPPORTED_MEDIA_TYPE", "422 PACK_FAILED"];
    // The 422s, each marked by its code: of a draft, which does not change, the same request is answered the same, for good.
    // One passes instead, and stands below: a pack that failed (`PACK_FAILED`).
    const SAME = ["422 CARDINALITY_VIOLATED", "422 COHORTS_OVERLAP", "422 COLUMNS_CHANGED", "422 CONFLICTING_MEMBERS", "422 CROSS_DATASET_ONLY", "422 DANGLING_REFERENCE", "422 DUPLICATE_ENTRY", "422 INTEGER_OUT_OF_RANGE", "422 INVALID_EXTENSION", "422 INVALID_VALUE", "422 KEY_NOT_UNIQUE", "422 LIMIT_EXCEEDED", "422 MISSING_MEMBER", "422 NON_FINITE_NUMBER", "422 NULL_NOT_ALLOWED", "422 PATH_NOT_CONFINED", "422 UNITS_UNCONVERTIBLE", "422 UNKNOWN_DESCRIPTOR", "422 UNKNOWN_KIND", "422 UNKNOWN_MEMBER", "422 UNPARSEABLE_SOURCE", "422 WRONG_TYPE"];
    const TO_STATE = "Read the dataset again";
    const WORDS = {
      gone: "The same read would only be refused again. Read the dataset again, and go on from there.",
      same: "The same read would only be refused again, as long as the draft is as it is: the refusal says why.",
    } as const;
    expect(Object.keys(READS).sort()).toEqual(Object.keys(PLACES).sort());
    const met = new Set<string>();
    for (const [place, read] of Object.entries(READS)) {
      const page = server();
      page.answer = brief;
      const shown = await opened();
      await goTo(shown, place);
      for (const [status, code] of GIVEN[read] ?? []) {
        const name = `${String(status)} ${code}`;
        const gone = GONE[name] ?? [];
        const wanted = gone.includes(place) ? "gone" : SAME.includes(name) && drafts.includes(place) ? "same" : null;
        // Each refusal that the server gives is marked, once; one that passes at a place can be for good at another.
        const passes = PASSES.includes(name) && !gone.includes(place);
        expect([gone.length > 0 && !passes, SAME.includes(name), passes].filter(Boolean).length, `${place}: ${name}`).toBe(1);
        met.add(name);
        if (status === 401) {
          // The page locks, and nothing of the place is left (`curation-flow.test.tsx`).
          continue;
        }
        page.answer = () => reply(status, refusal(code));
        await press(shown.container, AGAIN);
        const words = shown.words();
        // What the page says of an edit that is not offered: only under a form, and only of what another text there can mend,
        // that it is to be changed; of every other refusal what it says where there is no form. `ALREADY_SENT` is read as no refusal (D477).
        if (place === EDIT || place === TYPED) {
          const wants = status === 503 ? "busy" : place === TYPED && wanted === "same" ? "form" : "no";
          const finds = (["busy", "form", "no"] as const).filter((one) => bare(shown.container.textContent).includes(bare(REFUSED[one])));
          expect(finds, `${place}: ${name}`).toEqual(code === "ALREADY_SENT" ? [] : [wants]);
        }
        // Under a form, of a draft that is still there, neither: what was typed is changed, and asked about again (D489).
        const mends = place === TYPED && wanted === "same";
        expect([buttons(shown.container, AGAIN).length, buttons(shown.container, TO_STATE).length, words.includes(WORDS.gone), words.includes(WORDS.same)], `${place}: ${name}`).toEqual(
          wanted === null ? [1, 0, false, false] : [0, mends ? 0 : 1, wanted === "gone", wanted === "same"],
        );
        page.answer = brief;
        if (mends) {
          await press(shown.container, "Change what you typed");
          await press(shown.container, "Show what this would change…");
          continue;
        }
        if (wanted !== null) {
          const sent = page.sent.length;
          await press(shown.container, TO_STATE);
          if (place === TYPED) {
            // What was typed is asked about first (D483).
            expect(page.sent.length).toBe(sent);
            await press(shown.container, "Leave, and drop what I typed");
          }
          expect(page.sent.slice(sent).map(({ url }) => url)).toEqual(["/operator/datasets/d"]);
          expect(bare(shown.container.querySelector(".curation h2")?.textContent ?? "")).toBe("Datasetd");
          expect(document.activeElement).toBe(shown.container.querySelector(".curation h2"));
          await presses(shown.container, (PLACES[place] ?? []).slice(1));
        }
      }
      if (drafts.includes(place)) {
        // A pack that failed among other refusals: the next answer can be another, so it is offered again.
        const listed = ["INVALID_VALUE", "PACK_FAILED"].map((code) => ({ code, path: null, message: [{ text: "No" }], alternatives: [] }));
        page.answer = () => reply(422, JSON.stringify({ refusals: listed }));
        await press(shown.container, AGAIN);
        expect([buttons(shown.container, AGAIN).length, buttons(shown.container, TO_STATE).length, shown.words().includes(WORDS.same)], place).toEqual([1, 0, false]);
        expect(bare(shown.container.textContent).includes(bare(REFUSED.form)), place).toBe(false);
      }
      page.end();
    }
    // Every line of the three tables is a refusal that some read has.
    expect([...Object.keys(GONE), ...SAME, ...PASSES].filter((name) => !met.has(name))).toEqual([]);
  });

  it("what was asked of one session and answered of the next one, of the same draft, shows nothing of it, and says that the session has changed (D480)", async () => {
    for (const place of ["what the draft changes", "what the draft holds", "a descriptor of the draft", ...HOLDING]) {
      const page = server();
      page.answer = brief;
      const shown = await opened();
      await goTo(shown, place);
      const before = still(shown).length;
      page.answer = async (url) => {
        const answer = brief(url);
        return reply(answer.status, (await answer.text()).replace('"session":2,', '"session":4,'));
      };
      await press(shown.container, AGAIN);
      expect(shown.words(), place).toContain("The session has changed: the server answered of another curation session on the dataset");
      expect([buttons(shown.container, AGAIN).length, buttons(shown.container, "Read the dataset again").length], place).toEqual([0, 1]);
      // The place's own nodes alone are left: the state's session, and what was chosen in the list.
      expect(shown.container.querySelector(".curation .title, .curation .meta"), place).toBeNull();
      expect(before).toBeGreaterThan(0);
      page.end();
    }
  });

  it("R82: no screen's DOM or state holds the curator token, the CSRF token or a session's handle, whatever it shows", async () => {
    expect.hasAssertions();
    const secrets = { token: TOKEN, csrf: CSRF, handle: HANDLE };
    const held = (container: Element): string[] => {
      const texts = heldTexts(container);
      return Object.entries(secrets).flatMap(([name, secret]) => (texts.some((text) => text.includes(secret)) ? [name] : []));
    };
    // The scan's own controls: a secret in a box, a ref, a state, a prop, the DOM; each alone is seen.
    const box = boxText(TOKEN);
    function InState() {
      useState({ deep: [box] });
      return null;
    }
    function InRef() {
      useRef(`x${HANDLE}x`);
      return null;
    }
    for (const [control, name] of [
      [<InState key="s" />, "token"],
      [<InRef key="r" />, "handle"],
      [<Text key="t" value={box} />, "token"],
      [<p key="p" title={CSRF} />, "csrf"],
    ] as const) {
      const page = await render(control);
      expect(held(page.container)).toEqual([name]);
      page.unmount();
    }
    const answers: readonly (readonly [string, (url: string) => Response | Promise<Response>])[] = [
      ["read", brief],
      ["pending", never],
      ["refused", () => reply(409, WITHDRAWN)],
      ["unreadable", () => reply(200, "{}")],
      ["unknown", () => Promise.reject(new TypeError("Failed to fetch"))],
    ];
    for (const place of Object.keys(PLACES)) {
      for (const [name, answer] of answers) {
        const page = server();
        page.answer = brief;
        const shown = await opened();
        // The client holds a handle, as after a take-over.
        await act(async () => {
          await hold(operator, "d", { session: OPEN.session, base: OPEN.base, draft: OPEN.draft }, HANDLE);
        });
        expect(await holds(operator, "d")).toBe(true);
        page.answer = brief;
        await goTo(shown, place);
        page.answer = answer;
        for (const button of rereads(shown.container).flatMap((words) => buttons(shown.container, words))) {
          act(() => {
            button.click();
          });
        }
        await settle();
        expect(held(shown.container), `${place}, ${name}`).toEqual([]);
        act(() => {
          operator.forget();
        });
        expect(held(shown.container), `${place}, ${name}, locked`).toEqual([]);
        page.end();
      }
    }
  });

  it("R86: a screen is given the seam's boxed copy, never the client's own body, and nothing that writes", async () => {
    expect.hasAssertions();
    // The client's outcomes, each body readable once: the seam's read. A second reader throws.
    const SENTINEL = "not-a-word-of-the-table";
    const bodies = { "/operator/datasets": DATASETS, state: served("/operator/datasets/d"), queue: QUEUE, changes: CHANGES };
    const stateBody = await bodies.state.text();
    vi.resetModules();
    const { decode } = await import("../../src/api/decode");
    let reads = 0;
    let throws = 0;
    let spoil = false;
    let statement = false;
    let ended = false;
    const outcome = (body: string) => () => {
      let taken = false;
      return Promise.resolve({
        kind: "answer",
        status: 200,
        get body() {
          reads += 1;
          if (taken) {
            throws += 1;
            throw new Error("the body is read again");
          }
          taken = true;
          return decode(spoil ? body.replace("{", `{"${SENTINEL}":"${SENTINEL}",`).replace(/"status":"\w+"/gu, `"status":"${SENTINEL}"`) : body);
        },
      });
    };
    const refuse = (): never => {
      throw new Error("a screen wrote");
    };
    const asked: string[] = [];
    const reader = (name: string, body: string) => () => {
      asked.push(name);
      return outcome(body)();
    };
    const asks: Readonly<Record<string, unknown>> = { datasets: reader("datasets", bodies["/operator/datasets"]), dataset: () => reader("dataset", ended ? JSON.stringify({ ...(JSON.parse(stateBody) as object), session: null }) : stateBody)(), queue: reader("queue", QUEUE), queueAt: reader("queueAt", QUEUE), changes: reader("changes", bodies.changes), withdrawal: reader("withdrawal", WITHDRAWAL), preview: reader("preview", PREVIEW), descriptors: reader("descriptors", PART), descriptor: () => reader("descriptor", statement ? DESCRIPTOR.replace(/"kind":"\w+"/u, '"kind":"coverage"') : DESCRIPTOR)(), previewEdit: reader("previewEdit", EDITED), previewKey: reader("previewKey", EDITED), previewText: reader("previewText", EDITED), previewWhole: reader("previewWhole", EDITED) };
    // The write seam hears of a lock (D464), and asks what the page holds and what is behind a write (D465):
    // neither reads nor writes.
    const quiet: Readonly<Record<string, unknown>> = { ...asks, behind: () => false, held: () => true, recordedAs: () => null, refusesText: () => null, subscribe: () => () => undefined, view: () => ({ locked: false }) };
    const stub = new Proxy(quiet, {
      get: (target, name) => (typeof name === "string" && Object.hasOwn(target, name) ? target[name] : refuse()),
    });
    vi.doMock("../../src/api/operator", () => ({ operator: stub }));
    const fresh = await import("../../src/operator/Curation");
    vi.doUnmock("../../src/api/operator");
    expect(fresh.Curation).not.toBe(Curation);
    const page = await render(<fresh.Curation />);
    await settle();
    // Every button of every place, "Read again" at each of its places too.
    const again = async (): Promise<void> => {
      for (const words of rereads(page.container)) {
        await press(page.container, words);
      }
    };
    await again();
    for (const queue of ["Queue", "Queue as of release @2"]) {
      await press(page.container, "Open d");
      await again();
      await press(page.container, queue);
      await again();
      await press(page.container, "This dataset");
      await press(page.container, queue);
      await press(page.container, "All datasets");
    }
    await press(page.container, "Open d");
    await press(page.container, "What the draft changes");
    await again();
    await press(page.container, "This dataset");
    await press(page.container, "What the draft holds");
    await again();
    await press(page.container, "Next part of the list");
    await press(page.container, "First part of the list");
    await press(page.container, "Open dataset");
    await again();
    await press(page.container, "Confirm /label…");
    await again();
    await press(page.container, "Back to the descriptor");
    await press(page.container, "Change the definition…");
    typeInto(page.container, "Where visits are made");
    await press(page.container, "Show what this would change…");
    await again();
    await press(page.container, "Back to the descriptor");
    await press(page.container, "Leave, and drop what I typed");
    await press(page.container, "Choose its key…");
    await press(page.container, "Show what it would change to say that the table has no key…");
    await again();
    await press(page.container, "Back to the descriptor");
    // The same descriptor as a coverage, which is confirmed whole (D486).
    statement = true;
    await press(page.container, "Read again");
    await press(page.container, "Confirm all…");
    await again();
    await press(page.container, "Back to the descriptor");
    await press(page.container, "Back to what the draft holds");
    await press(page.container, "This dataset");
    await press(page.container, "Queue");
    await press(page.container, "Accept proposal 2…");
    await again();
    // With no session open, a release can be withdrawn (D490).
    await press(page.container, "All datasets");
    ended = true;
    await press(page.container, "Open d");
    await press(page.container, "Withdraw release @2…");
    await again();
    expect([...new Set(asked)].sort()).toEqual(["changes", "dataset", "datasets", "descriptor", "descriptors", "preview", "previewEdit", "previewKey", "previewText", "previewWhole", "queue", "queueAt", "withdrawal"]);
    expect(reads).toBe(asked.length);
    expect(throws).toBe(0);
    // An answer that is not the document's: nothing of it reaches a screen.
    spoil = true;
    const spoiled = await render(<fresh.Curation />);
    await settle();
    expect(spoiled.words()).toContain("this page cannot read the answer");
    expect(holding(spoiled.container, SENTINEL)).toBe(0);
    spoiled.unmount();
    page.unmount();
    // No module of the screens names the client, or any module of `src/api/` but the index and the seam.
    const directory = path.join(import.meta.dirname, "../../src/operator");
    const shell = new Set(["Shell.tsx", "Operator.tsx", "main.tsx", "url.ts"]);
    // The twelve modules of a write (D464, D465, D467, D474, D479, D481, D490), each with the write seam's own names alone (a lint row).
    const writers = new Set(["Accept.tsx", "Edits.tsx", "Fate.tsx", "Import.tsx", "LockedFate.tsx", "Open.tsx", "Publish.tsx", "Reject.tsx", "Released.tsx", "Session.tsx", "Sure.tsx", "Withdraw.tsx"]);
    const screens = readdirSync(directory).filter((name) => /\.tsx?$/u.test(name) && !shell.has(name) && !writers.has(name));
    expect(screens.sort()).toEqual(["Changes.tsx", "Curation.tsx", "Datasets.tsx", "Descriptor.tsx", "Descriptors.tsx", "Focus.tsx", "Keys.tsx", "Notes.tsx", "Paged.tsx", "Proposals.tsx", "Queue.tsx", "Removal.tsx", "Typed.tsx", "Ways.tsx"]);
    for (const name of screens) {
      const source = readFileSync(path.join(directory, name), "utf8");
      const imported = [...source.matchAll(/\bfrom\s+"([^"]+)"|\bimport\s*\(?\s*"([^"]+)"/gu)].map(([, from, bare_]) => from ?? bare_ ?? "");
      expect(imported.filter((from) => from.includes("/api") && from !== "../api" && from !== "../api/reads"), name).toEqual([]);
      expect(imported.filter((from) => from.startsWith("./Shell") || from.startsWith("./Operator")), name).toEqual([]);
    }
  });

  it("R97: a lock, for any reason, from any place, with its reads shown or pending, leaves nothing of an answer on the page or in React's state", async () => {
    expect.hasAssertions();
    const refused = (status: number, code: string, limit: object = {}): Response => reply(status, JSON.stringify({ refusals: [{ code, path: null, message: [{ text: "No" }], alternatives: [], ...limit }] }), { "WWW-Authenticate": 'Bearer realm="aibi-operator"', "Retry-After": "60" });
    /** Each reason a lock can have once unlocked, and what brings it. */
    const reasons: Readonly<Record<Exclude<keyof typeof LOCKED_WORDS, "start">, (page: Server) => void>> = {
      forgotten: () => {
        operator.forget();
      },
      idle: () => {
        const now = Date.now();
        const clock = vi.spyOn(Date, "now").mockReturnValue(now + 11 * 60 * 1000);
        document.dispatchEvent(new Event("visibilitychange", { bubbles: true }));
        clock.mockRestore();
      },
      page: () => {
        window.dispatchEvent(new PageTransitionEvent("pagehide"));
      },
      restored: () => {
        window.dispatchEvent(new PageTransitionEvent("pageshow", { persisted: true }));
      },
      token: (page) => {
        page.answer = () => refused(401, "TOKEN_REQUIRED");
        void operator.datasets();
      },
      failures: (page) => {
        page.answer = () => refused(429, "LIMIT_EXCEEDED", { limit: { name: "token_failures", max: 5 } });
        void operator.datasets();
      },
    };
    fates.dismissDropped();
    for (const place of Object.keys(PLACES)) {
      for (const [reason, bring] of Object.entries(reasons)) {
        for (const pending of [false, true]) {
          const at = `${place}, ${reason}, ${pending ? "with a read pending" : "read"}`;
          const page = server();
          page.answer = brief;
          const shown = await opened();
          await goTo(shown, place);
          expect(still(shown), at).not.toEqual([]);
          if (pending) {
            // The place's first read is asked again, and its answer never comes: beside a queue, the
            // other read's answer still stands.
            page.answer = never;
            const [first] = buttons(shown.container, rereads(shown.container)[0] ?? "");
            act(() => {
              first?.click();
            });
            await settle();
            expect(shown.words(), at).toContain("Reading…");
          }
          await act(async () => {
            bring(page);
            await Promise.resolve();
          });
          await settle();
          expect(operator.view(), at).toEqual({ locked: true, reason });
          // A text that was typed and not sent is gone too, which is said until it is dismissed (D483).
          const dropped = place === TYPED ? `${DROPPED} Dismiss this notice ` : "";
          expect(shown.words(), at).toBe(`aibi operator ${dropped}${LOCKED_WORDS[reason as keyof typeof LOCKED_WORDS]} Your name Curator token Unlock The catalogue`);
          expect(still(shown), at).toEqual([]);
          expect(heldTexts(shown.container).length, at).toBeGreaterThan(0);
          const sent = page.sent.length;
          await settle();
          expect(page.sent.length, at).toBe(sent);
          fates.dismissDropped();
          page.end();
        }
      }
    }
  });
});
