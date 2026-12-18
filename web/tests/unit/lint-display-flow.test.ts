// @vitest-environment node
/**
 * R90f's row (D427, D429; owner 2b-1L2): `display/raw-flow`, the flow class of the display lint, linted
 * THROUGH `eslint.config.mjs` (the canary that the rule is wired). This file holds the rule's first
 * hand probes, one for each of its four pieces (the sink, a component named by value, the exotic tag, the
 * walk over app data), each with the number of its reports (a probe that stops reporting cannot pass
 * vacuously), and its controls, which the rule must let through. The corpora (the reference's generated
 * and hand probes) and the mutant gate follow in this PR's next commits.
 */
import { expect, it } from "vitest";

import { RULES } from "../../scripts/lint/display-flow.mjs";
import { displayLinter, lintCases, RAW_HEADER } from "../gates/display-lint";

/** A probe: the number of `raw-flow` reports it gets, and a text its message holds. */
interface Probe {
  readonly id: string;
  readonly code: string;
  readonly reports: number;
  readonly says?: string;
}

const PROBES: readonly Probe[] = [
  // P1, the sink: a raw text where a function argument, a property or a render root takes a slot.
  { id: "a route's element in place", code: 'export const routeInPlace: RouteObject[] = [{ path: "/", element: raw }];', reports: 1, says: "FLOW: Identifier string" },
  { id: "a route's element built apart", code: "const homeApart = { index: true, element: raw };\nexport const routeApart: RouteObject[] = [homeApart];", reports: 1, says: "FLOW: Identifier element: string" },
  { id: "an argument typed ReactNode", code: "show(raw);\nshow(n);", reports: 2, says: "string" },
  { id: "a spread argument", code: "show(...[raw]);", reports: 1 },
  { id: "one raw value is reported once, at its innermost position", code: "show((raw));", reports: 1 },
  // P2, a component named by value.
  { id: "a component called as a function", code: "export const called = Row({ children: raw });", reports: 1, says: "named other than as a tag" },
  { id: "a component through call, apply and bind", code: "export const viaCall = Row.call(null, { children: raw });", reports: 1, says: "named other than as a tag" },
  // P3, the exotic tag.
  { id: "a tag of any type", code: "declare const Anything: any;\nexport const anyTag = <Anything />;", reports: 1, says: "TAG: a tag of string, any or unknown type" },
  { id: "a ComponentClass as a tag", code: "declare const OpenClass: ComponentClass;\nexport const exoticClass = <OpenClass />;", reports: 1, says: "TAG: unknown returned by a component" },
  // P4, the walk over app data.
  { id: "a route table that holds a raw text, built apart", code: 'const deepTable = [{ path: "/", children: [{ path: "", children: [{ index: true, element: raw }] }] }];\nexport const routeNested: RouteObject[] = deepTable;', reports: 1 },
  // The controls: what the rule lets through.
  { id: "a literal and an element into a slot", code: 'show("words");\nshow(el);\nshow(null);', reports: 0 },
  { id: "a Key and a DatasetId into a slot", code: "show(id);\nshow(key);", reports: 0 },
  { id: "a route table of elements", code: 'export const routeOk: RouteObject[] = [{ path: "/", element: el }];', reports: 0 },
  { id: "a raw child of a tag is R90's, not the flow's", code: "export const given = <Given>{raw}</Given>;", reports: 0 },
  { id: "a component used as a tag", code: "export const asTag = <Given>{el}</Given>;", reports: 0 },
];

const linted = await lintCases(displayLinter(), "src/catalogue/probe-display.tsx", RAW_HEADER, PROBES.map(({ id, code }) => ({ id, code, refused: [] })));

it("R90f: raw-flow refuses a raw text that reaches a render slot other than at a JSX position, once, and lets the controls through", () => {
  expect.hasAssertions();
  expect(Object.keys(RULES)).toEqual(["raw-flow"]);
  expect(linted.header).toEqual([]);
  expect(linted.fatal).toEqual([]);
  for (const { id, reports, says } of PROBES) {
    const found = (linted.cases.get(id) ?? []).filter((rule) => rule === "raw-flow").length;
    expect([id, found]).toEqual([id, reports]);
    if (says !== undefined) {
      expect((linted.messages.get(id) ?? []).some((message) => message.includes(says))).toBe(true);
    }
  }
});
