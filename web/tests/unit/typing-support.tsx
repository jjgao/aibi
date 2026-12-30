/** The form of a text that a person types (D483), as `typed-form.test.tsx` and `typed-edits.test.tsx` have it on the operator's
 * page, with the server's answers to it. */
import { act } from "react";
import { expect, vi } from "vitest";

import { fates } from "../../src/api/writes";
import { TYPES } from "../../src/operator/Descriptor";
import { WORDS } from "../../src/operator/Typed";
import { bare, opened, press, reply, said, type Server, server } from "./operator-support";
import type { Rendered } from "./render";
import { answers, type Answers, change, curated, descriptorOf, editedJson, editPreviewOf, takeOver } from "./session-support";

export type Json = Readonly<Record<string, unknown>>;

export const FIELDS = [
  { pointer: "/label", held: { value: "Trees", entry: curated({ evidence: undefined }) } },
  { pointer: "/fields/primary_key", held: { value: ["id"] } },
];

/** The server of one test, with what it answers and what it was sent. */
export interface Typing {
  readonly page: Server;
  readonly given: Answers;
  /** The bodies of the POSTs, by the last step of their route. */
  readonly sent: (readonly [string, Json])[];
  /** What the server answers to a preview: of the very edits that were asked about. */
  readonly echoed: (over?: Json) => Response;
  readonly end: () => void;
}

/** A server that answers a preview of the very edits it was asked about, and makes every change. */
export function begin(): Typing {
  const page = server();
  const sent: (readonly [string, Json])[] = [];
  const real = globalThis.fetch;
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    if (typeof init?.body === "string") {
      sent.push([url.slice(url.lastIndexOf("/") + 1), JSON.parse(init.body) as Json]);
    }
    return real(url, init);
  });
  const echoed = (over: Json = {}): Response => {
    const edits = sent.findLast(([route]) => route === "preview")?.[1]["edits"] as readonly Json[];
    const [edit] = edits;
    const after = { value: edit?.["value"] ?? "Trees", entry: curated({ evidence: edit?.["evidence"] }) };
    return reply(200, JSON.stringify(editPreviewOf({ edits, changes: [change({ descriptor: "trees", pointer: edit?.["pointer"] ?? "/label", after })], ...over })));
  };
  const given = answers(page, { descriptor: (id) => reply(200, JSON.stringify(descriptorOf({ descriptor: id, fields: FIELDS }))), edits: echoed, change: () => reply(200, editedJson()) });
  return {
    page,
    given,
    sent,
    echoed,
    end: () => {
      page.end();
      if (fates.dropped()) {
        fates.dismissDropped();
      }
    },
  };
}

export const LABEL = `${TYPES["/label"]}…`;
export const DEFINITION = `${TYPES["/definition"]}…`;
export const SHOW = `${WORDS.show}…`;

/** Press the one button with these words, whatever isolates stand in them. */
export async function pressed(shown: Rendered, words: string): Promise<void> {
  const found = [...shown.container.querySelectorAll("button")].filter((button) => bare(button.textContent) === bare(words));
  expect(found, words).toHaveLength(1);
  await press(shown.container, found[0]?.textContent ?? words);
}

/** The operator's page brought to the form behind a button of the descriptor. */
export async function form(last: string): Promise<Rendered> {
  const shown = await opened();
  await takeOver();
  for (const words of ["Open orchard", "What the draft holds", "Open trees", last]) {
    await pressed(shown, words);
  }
  return shown;
}

export const fields = (shown: Rendered): (HTMLInputElement | HTMLTextAreaElement)[] => [...shown.container.querySelectorAll<HTMLInputElement | HTMLTextAreaElement>("input, textarea")];

/** Put a text into the `nth` field, as a person's typing does. */
export function type(shown: Rendered, nth: number, text: string): void {
  const at = fields(shown)[nth];
  if (at === undefined) {
    throw new Error(`no field ${String(nth)}`);
  }
  typeInto(at, text);
}

/** The same of a field that a caller has: one found by a selector is one that jsdom keeps (`operator-gc.cases.tsx`). */
export function typeInto(at: HTMLInputElement | HTMLTextAreaElement, text: string): void {
  act(() => {
    Reflect.set(at instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype, "value", text, at);
    at.dispatchEvent(new Event("input", { bubbles: true }));
  });
}

export const alerts = (shown: Rendered): string[] => [...shown.container.querySelectorAll('[role="alert"]')].map((one) => one.textContent);
export const asks = (shown: Rendered): boolean => said(shown.container).includes(bare(WORDS.leaving));
export const heading = (shown: Rendered): string => bare(shown.container.querySelector(".curation h2")?.textContent ?? "");
/** Whether the browser is told to ask before the page goes. */
export const holds = (): boolean => !window.dispatchEvent(new Event("beforeunload", { cancelable: true }));
