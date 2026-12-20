/**
 * The corpora of `display/raw-flow` (R90f, D419, D429; `scripts/lint/display-flow.mjs`): 4,920 probes as hand-written data and generators (R90f's 4,152, and the 768 of R90g's: the 720 of its slot corpus and 48 paren twins of the re-classed probes, `display-slots-corpus.ts`: the leaf kinds, the positions, every type `react` and `react-router` export with a signature, and the named probes).
 *
 * The hand probes are data (`display-flow-hand-named.ts`, `display-flow-hand-reviewed.ts`, their headers in `display-flow-headers.ts`):
 * the 29 and 3 that R90's flow class left open, the holes, the controls, the exotic tags, the residuals, the reviewers' files. The rest
 * are generated here, so that a class is tested and not its instances, and so that a new member of a class cannot be added without its
 * probe:
 * - the twins: every sink written once against an app-declared stand-in and once against the real package declaration (`createRoot`'s
 *   `Root`, `createHashRouter`, a `useState` setter), so that a stand-in cannot pass where the real sink would not;
 * - the spread forms crossed with rest and positional parameters, app stand-ins and the real `hydrateRoot`, `push`, `createElement`;
 * - the JSX value positions and the ONCE corpus: one raw text under each wrapper, in a child and in an attribute, reported once;
 * - the depth bound (34 steps) crossed with ten ways to enter a type, and the route tables of the first review;
 * - one probe for each expression row of `NODE_TABLE`, and the seven rows that have a stated reason instead (`rowsTotal`);
 * - the paren corpus: every REFUSED probe re-emitted with its raw text in parentheses, doubled, non-null, and both. It re-emits 511 of
 *   the 804 REFUSED probes before it (64%): 273 have no raw token to wrap (an object built apart, an `any`, a typed structure) and 10
 *   do not parse after the rewrite; both are counted (`PAREN`), not "every";
 * - the iterables (`display-flow-iterables.ts`, after the paren corpus, which does not re-emit them): the containers (a `Map`, a `Set`, a generator,
 *   an array iterator) crossed with the element types and the ways in (an annotation, a call argument, a spread, `Array.from`, a constructor,
 *   a helper's parameter, a return); the depth bound also crossed, in odd steps, with ten ways to enter an object that wraps a route;
 * - the generics (`display-flow-generics.ts`): every generic the default lib declares, one probe each, from a table the class test holds against the checker;
 * - the derived generics (`display-flow-derived.ts`, group `r5-derived-generics`): the 38 RESIDUAL probes of M3, a default-lib generic held through an intersection, a class
 *   or an interface that extends it, a mapped wrapper or an optional member (accepted today, should be refused), and the review's minors (group `r5-reviewed`, 12 probes).
 * - the slot corpus (`display-slots-corpus.ts`, R90g, groups `r90g-*`, after the paren corpus, which does not re-emit it): the leaf kinds a component can be (raw and clean body, own `children`) at
 *   eleven kinds of slot (the eight of the plan, and three that take a `Context`: an `ElementType`, a `ComponentType<any>` and a `ComponentType<ProviderProps<string>>`), the positions R90f's walk reads
 *   crossed with the eight, every type `react` and `react-router` export with a signature, and the named probes (103: the merged values of rounds 2 and 3 among them); 720 probes. The cross of merged values (`display-slots-cross.ts`) is the class test of `display-slots-cross.test.ts`, not a corpus. Only the placements `tsc` accepts are probes (a program that does not
 *   compile is no input of the rule): 70 of the grid's and 70 of the exports' 97 are rejected, counted and written to no probe (`tests/unit/lint-display-slots.test.ts`). The expected class of each is
 *   the closed form of `display-slots-table.ts`, which reads nothing of the rule's code (but for a `Context`'s slot: D429).
 * A group is linted as one file (`display-flow-lint.ts`); the counts below are asserted by `tests/unit/lint-display-flow.test.ts`.
 */
import ts from "typescript";

import { NODE_TABLE } from "../../scripts/lint/display-visit.mjs";
import { HAND_NAMED } from "./display-flow-hand-named";
import { HAND_REVIEWED } from "./display-flow-hand-reviewed";
import { HEADERS } from "./display-flow-headers";
import { DERIVED_FILE, DERIVED_HEADER, derivedProbes, REVIEWED_5_HEADER, reviewed5Probes } from "./display-flow-derived";
import { GENERIC_FILE, GENERIC_HEADER, genericProbes } from "./display-flow-generics";
import { slotGroups } from "./display-slots-corpus";
import { ITERABLE_FILE, ITERABLE_HEADER, iterableProbes, iteratorProbes, reviewedProbes } from "./display-flow-iterables";
import type { Expected, Group, HandGroup, Pins, Probe } from "./display-flow-types";

export type { Expected, Group, Pins, Probe } from "./display-flow-types";

/** The corpus's size, by class (the classes overlap by reading: a probe is in one). */
export const COUNTS = { total: 4920, REFUSED: 3771, ACCEPTED: 987, RESIDUAL: 63, "REFUSED-BASE": 16, ONCE: 83 } as const;

/** The paren corpus: the REFUSED probes before it, how many it re-emits, how many have no raw token to wrap and how many do not parse
 * once rewritten (the re-emitted ones are 4 forms each), and its probes. */
export const PAREN = { refused: 804, reemitted: 511, noToken: 273, unparsable: 10, probes: 2084 } as const;

/** The path the `.ts` probe is linted at (a `.tsx` file reads `<T>x` as JSX). */
const TS_FILE = "src/api/probe-display.ts";
const TSX_FILE = "src/catalogue/probe-display.tsx";

const wrapped = (id: string, code: string): string => `export function ${id.replace(/\W/gu, "_")}() { ${code} }`;

/** A generated probe. */
function made(id: string, code: string, expected: Expected, why: string, pins: Pins = {}): Probe {
  return { id, code, expected, why, ...pins };
}

/** A generated probe whose code is one function's body. */
function body(id: string, code: string, expected: Expected, why: string): Probe {
  return made(id, wrapped(id, code), expected, why);
}

// ---- the twins: a template for each sink, emitted for an app stand-in and for the real declaration

interface Stand {
  readonly ROOT: string;
  readonly ROUTER: string;
}

const STANDS: Readonly<Record<"app" | "real", Stand>> = { app: { ROOT: "root", ROUTER: "routerOf" }, real: { ROOT: "realRoot", ROUTER: "createHashRouter" } };
const fill = (template: string, stand: Stand): string => template.replace(/ROOT/gu, stand.ROOT).replace(/ROUTER/gu, stand.ROUTER);

type Template = readonly [id: string, template: string, why: string];

/** A raw text reaches the real or stand-in sink by a method reference, bound, called, or through a property or an element (REFUSED on both). */
const TWIN_REFUSED: readonly Template[] = [
  ["then", "void promised.then(ROOT.render);", "method reference handed to then"],
  ["then-bind", "void promised.then(ROOT.render.bind(ROOT));", "bound method handed to then"],
  ["forEach", "list.forEach(ROOT.render);", "method reference handed to forEach"],
  ["var", "const f: (x: string) => void = ROOT.render; f(raw);", "method assigned to a string callback"],
  ["call", "ROOT.render.call(ROOT, raw);", ".call"],
  ["apply", "ROOT.render.apply(ROOT, [raw]);", ".apply"],
  ["bind", "const f = ROOT.render.bind(ROOT); f(raw);", ".bind then called"],
  ["router-call", 'ROUTER.call(null, [{ path: "/", element: raw }]);', "router builder .call"],
  ["router-apply", 'ROUTER.apply(null, [[{ path: "/", element: raw }]]);', "router builder .apply"],
  ["obj-prop", "const o = { cb: ROOT.render }; const g: { cb: (x: string) => void } = o; g.cb(raw);", "method in an object literal, widened"],
  ["array-el", "const fs: ((x: string) => void)[] = [ROOT.render]; fs[0]?.(raw);", "method in an array literal"],
  ["array-apart", "const a = [ROOT.render]; const fs: ((x: string) => void)[] = a; fs[0]?.(raw);", "method in an array built apart"],
];

/** The same with elements: ACCEPTED on both. */
const TWIN_ACCEPTED: readonly Template[] = [
  ["ok-then-el", "void promisedEl.then(ROOT.render);", "elements into render"],
  ["ok-call-el", "ROOT.render.call(ROOT, <p>x</p>);", "an element through .call"],
  ["ok-forEach-el", "[<p key='a'>x</p>].forEach(ROOT.render);", "elements through forEach"],
  ["ok-router-call", 'ROUTER.call(null, [{ path: "/", element: <p>x</p> }]);', "an element through .call"],
  ["ok-str-var", "const f: (x: ReactElement) => void = ROOT.render; f(el);", "an element callback"],
];

/** The receiver itself read as an object with a method that takes a string: refused for the stand-in, a stated gap for the real `Root`. */
const TWIN_RECEIVER: Template = ["recv-obj", "const t: { render(x: string): void } = ROOT; t.render(raw);", "the receiver itself read as an object with a string-taking method"];
const TWIN_RECEIVER_GAP =
  "the real Root.render is a package PROPERTY (not stepped into at the source). Measured: stepping into a package property that is callable closes it but refuses `const t: Root = r` (ReactNode parameter read against itself, K35) so it is a false refusal for every package object with a ReactNode method; left open, stated (D419)";

/** A state setter handed to a promise, a loop, a callback type, an object of callbacks, or `.call`: the app's, and a real `useState` one. */
const TWIN_SETTERS: readonly Template[] = [
  ["set-then", "void promised.then(SET);", "setter handed to then"],
  ["set-forEach", "list.forEach(SET);", "setter handed to forEach"],
  ["set-var", "const f: (x: string) => void = SET; f(raw);", "setter in a string callback"],
  ["set-obj", "const hs: { on: (x: string) => void } = { on: SET }; hs.on(raw);", "setter in an object of callbacks"],
  ["set-call", "SET.call(null, raw);", "setter .call"],
];

/** The twins' probes: every template once for each stand-in, `TW <id> [app]` and `TW <id> [real]`. */
export function twinProbes(): readonly Probe[] {
  const probes: Probe[] = [];
  for (const [name, stand] of Object.entries(STANDS)) {
    for (const [id, template, why] of TWIN_REFUSED) {
      probes.push(body(`TW ${id} [${name}]`, fill(template, stand), "REFUSED", why));
    }
    for (const [id, template, why] of TWIN_ACCEPTED) {
      probes.push(body(`TW ${id} [${name}]`, fill(template, stand), "ACCEPTED", why));
    }
  }
  const [id, template, why] = TWIN_RECEIVER;
  probes.push(body(`TW ${id} [app]`, fill(template, STANDS.app), "REFUSED", why));
  probes.push(body(`TW ${id} [real]`, fill(template, STANDS.real), "RESIDUAL", TWIN_RECEIVER_GAP));
  for (const [setter, text, reason] of TWIN_SETTERS) {
    const name = setter.replace(/\W/gu, "_");
    probes.push(made(`TW ${setter} [app]`, `export function TWS_${name}_app() { ${text.replace(/SET/gu, "setApp")} }`, "REFUSED", reason));
    probes.push(made(`TW ${setter} [real]`, `export function TWS_${name}_real() { const [, setReal] = useState<ReactNode>(null); ${text.replace(/SET/gu, "setReal")} return null; }`, "REFUSED", reason));
  }
  return probes;
}

// ---- the depth bound over route tables built apart

/** `levels` levels of `{ path, children: [..] }` round a route that holds `leaf` as its element. */
function nested(levels: number, leaf: string): string {
  let text = `{ index: true, element: ${leaf} }`;
  for (let level = 0; level < levels; level++) {
    text = `{ path: "p${String(level)}", children: [${text}] }`;
  }
  return text;
}

/** Levels 1 to 20 of a table of elements and of a raw text, and the odd and even starts: the bound is 34 steps, so a clean table is read
 * through 16 levels and refused from 17 (failing closed), and a raw one is refused throughout. */
export function depthSweep(): readonly Probe[] {
  const clean: Probe[] = [];
  const raw: Probe[] = [];
  const odd: Probe[] = [];
  for (let level = 1; level <= 20; level++) {
    const k = String(level);
    clean.push(
      made(`SW-legit L${k}`, `const gn${k} = ${nested(level, "<p>x</p>")};\nexport const gd${k} = createHashRouter([gn${k}]);`, level <= 16 ? "ACCEPTED" : "REFUSED", `array start: ${String(2 * level + 2)} steps, limit 34`),
    );
    raw.push(made(`SW-raw L${k}`, `const rn${k} = ${nested(level, "raw")};\nexport const rd${k} = createHashRouter([rn${k}]);`, "REFUSED", level <= 16 ? "raw found" : "too deep (fails closed)"));
  }
  for (const level of [15, 16, 17]) {
    const k = String(level);
    odd.push(made(`SW-odd O${k}`, `const on${k} = ${nested(level, "<p>x</p>")};\nexport const ro${k}: RouteObject = on${k};`, level <= 16 ? "ACCEPTED" : "REFUSED", `object start: ${String(2 * level + 1)} steps`));
    odd.push(made(`SW-even A${k}`, `const an${k} = [${nested(level, "<p>x</p>")}];\nexport const ra${k}: RouteObject[] = an${k};`, level <= 16 ? "ACCEPTED" : "REFUSED", `array start: ${String(2 * level + 2)} steps`));
  }
  return [...clean, ...raw, ...odd];
}

// ---- the spread forms

type Spread = readonly [form: string, declaration: string, spread: string];

interface Sink {
  readonly name: string;
  readonly call: (spread: string) => string;
  /** Whether an array may be spread into it (a rest parameter); a positional sink takes tuples alone. */
  readonly rest: boolean;
  readonly arity?: number;
  /** A string parameter first, then a rest. */
  readonly mixed?: boolean;
}

const SPREAD_SINKS: readonly Sink[] = [
  { name: "app rest", call: (s) => `restApp(${s});`, rest: true },
  { name: "app positional", call: (s) => `pos2(${s});`, rest: false, arity: 2 },
  { name: "app mixed", call: (s) => `mixedApp(${s});`, rest: false, mixed: true },
  { name: "createElement", call: (s) => `createElement("p", null, ${s});`, rest: true },
  { name: "cloneElement", call: (s) => `cloneElement(el, undefined, ${s});`, rest: true },
  { name: "Array.prototype.push", call: (s) => `nodes.push(${s});`, rest: true },
  { name: "root.render", call: (s) => `realRoot.render(${s});`, rest: false, arity: 1 },
];

/** A spread of a tuple, a literal, a conditional and an array into every sink, a bad one (a string) and a good one (an element), and
 * the real `hydrateRoot` and `push` of route objects with the spread at each offset. */
export function spreadProbes(): readonly Probe[] {
  const probes: Probe[] = [];
  const spreadBody = (id: string, code: string, bad: boolean, why: string): void => {
    probes.push(body(id, code, bad ? "REFUSED" : "ACCEPTED", why));
  };
  for (const sink of SPREAD_SINKS) {
    const arity = sink.arity ?? 2;
    for (const bad of [true, false]) {
      const item = bad ? "raw" : "el";
      const type = bad ? "string" : "ReactElement";
      const many = Array.from({ length: arity }, () => item).join(", ");
      const tuple = `const t: [${Array.from({ length: arity }, () => type).join(", ")}] = [${many}];`;
      const forms: Spread[] = [
        ["tuple var", tuple, "...t"],
        ["tuple var parens", tuple, "...(t)"],
        ["literal", "", `...[${many}]`],
        ["literal parens", "", `...([${many}])`],
        ["literal as const", "", `...([${many}] as const)`],
        ["tuple var non-null", tuple, "...t!"],
      ];
      if (sink.rest) {
        const array = bad ? "list" : "els";
        forms.push(["array var", "", `...${array}`], ["array var parens", "", `...(${array})`], ["conditional literal", "", `...(maybe ? [${item}] : [])`], ["literal of a spread", "", `...[...${array}]`], ["mapped", "", `...${array}.map((x) => x)`]);
      }
      for (const [form, declaration, spread] of forms) {
        if (sink.mixed === true && !/\bt\b/u.test(spread) && !spread.includes("[")) {
          continue;
        }
        let code = declaration === "" ? "" : `${declaration} `;
        if (sink.mixed === true) {
          // the first element goes to the string parameter, the second to the rest
          code = code.replace(/\[string, string\]|\[ReactElement, ReactElement\]/u, bad ? "[string, string]" : "[string, ReactElement]").replace(/= \[[^\]]*\]/u, bad ? "= [raw, raw]" : "= [raw, el]");
        }
        const spreadText = sink.mixed === true ? spread.replace(/\[raw, raw\]|\[el, el\]/u, bad ? "[raw, raw]" : "[raw, el]") : spread;
        spreadBody(`SP ${sink.name} ${form} ${bad ? "bad" : "ok"}`, code + sink.call(spreadText), bad, `${sink.name}: spread as ${form}`);
      }
    }
  }
  for (const bad of [true, false]) {
    const verdict = bad ? "bad" : "ok";
    const text = bad ? "raw" : "el";
    const type = bad ? "string" : "ReactElement";
    spreadBody(`SP hydrateRoot tuple var ${verdict}`, `const a: [Element, ${type}] = [document.body, ${text}]; hydrateRoot(...a);`, bad, "real hydrateRoot, a tuple spread");
    spreadBody(`SP hydrateRoot tuple parens ${verdict}`, `const a: [Element, ${type}] = [document.body, ${text}]; hydrateRoot(...(a));`, bad, "real hydrateRoot, a parenthesised tuple spread");
    spreadBody(`SP hydrateRoot as const ${verdict}`, `hydrateRoot(...([document.body, ${text}] as const));`, bad, "real hydrateRoot, `as const` literal spread");
    spreadBody(`SP hydrateRoot literal ${verdict}`, `hydrateRoot(...[document.body, ${text}]);`, bad, "real hydrateRoot, a literal spread");
    spreadBody(`SP hydrateRoot offset ${verdict}`, `const c: [${type}] = [${text}]; hydrateRoot(document.body, ...c);`, bad, "real hydrateRoot, a spread at offset 1");
    spreadBody(`SP hydrateRoot offset literal ${verdict}`, `hydrateRoot(document.body, ...([${text}] as const));`, bad, "real hydrateRoot, a literal spread at offset 1");
    // route objects pushed (the real Array.prototype.push, a slot one step down)
    const route = bad ? "raw" : "<p>x</p>";
    const extra = bad ? "extra" : "extraOk";
    spreadBody(`SP rs.push literal ${verdict}`, `rs.push(...[{ path: "/", element: ${route} }]);`, bad, "route objects pushed by a literal spread");
    spreadBody(`SP rs.push literal parens ${verdict}`, `rs.push(...([{ path: "/", element: ${route} }]));`, bad, "the same, parenthesised");
    spreadBody(`SP rs.push array var ${verdict}`, `rs.push(...${extra});`, bad, "route objects pushed by an array spread");
    spreadBody(`SP rs.push array var parens ${verdict}`, `rs.push(...(${extra}));`, bad, "the same, parenthesised");
    spreadBody(`SP rs.push conditional ${verdict}`, `rs.push(...(maybe ? [{ path: "/", element: ${route} }] : []));`, bad, "the same, a conditional literal");
    spreadBody(`SP router spread ${verdict}`, `createHashRouter([{ path: "/" }, ...${extra}]);`, bad, "an array literal spread of routes into the real router");
    spreadBody(`SP router spread parens ${verdict}`, `createHashRouter([{ path: "/" }, ...(${extra})]);`, bad, "the same, parenthesised");
  }
  return probes;
}

// ---- ONCE: one raw text, however it is wrapped, is one report in all

/** The ways to wrap a raw text that R90 reads at a JSX position whose context is a slot (the JSX value positions' list). */
const VALUE_WRAPS: readonly (readonly [name: string, wrap: (text: string) => string])[] = [
  ["bare", (x) => x],
  ["paren", (x) => `(${x})`],
  ["double paren", (x) => `((${x}))`],
  ["non-null", (x) => `${x}!`],
  ["paren non-null", (x) => `(${x}!)`],
  ["as", (x) => `(${x} as string)`],
  ["satisfies", (x) => `(${x} satisfies string)`],
  ["conditional", (x) => `maybe ? ${x} : null`],
  ["paren conditional", (x) => `(maybe ? ${x} : null)`],
  ["and", (x) => `maybe && ${x}`],
  ["paren and", (x) => `(maybe && ${x})`],
  ["or", (x) => `${x} || null`],
  ["nullish", (x) => `${x} ?? null`],
  ["nested conditional", (x) => `maybe ? (maybe ? ${x} : null) : null`],
];

/** The JSX value positions: a child and an attribute whose context is a slot, under each wrapper: R90's, and the sink is silent. */
export function jsxValueProbes(): readonly Probe[] {
  const probes: Probe[] = [];
  for (const [name, wrap] of VALUE_WRAPS) {
    probes.push(body(`JV child ${name}`, `return <Given>{${wrap("raw")}}</Given>;`, "ONCE", "a JSX child whose context is a slot"));
    probes.push(body(`JV attribute ${name}`, `return <Panel2 label={${wrap("raw")}} />;`, "ONCE", "a JSX attribute whose context is a slot"));
  }
  return probes;
}

/** The wrappers of the ONCE corpus (`X` is the raw text): the paren corpus's, with the comma, the assignment and the template. */
const ONCE_WRAPS: readonly (readonly [name: string, template: string])[] = [
  ["paren", "(X)"],
  ["pp", "((X))"],
  ["nonnull", "X!"],
  ["as", "X as ReactNode"],
  ["as-paren", "(X as ReactNode)"],
  ["satisfies", "X satisfies ReactNode"],
  ["comma-right", "(0, X)"],
  ["comma-right2", "(maybe, X)"],
  ["cond-then", "maybe ? X : null"],
  ["cond-else", "maybe ? null : X"],
  ["cond-both", "maybe ? X : X"],
  ["and", "maybe && X"],
  ["or", "X || null"],
  ["nullish", "X ?? null"],
  ["nested", "(maybe ? (X as ReactNode) : null)!"],
  ["seq-paren", "((0, (X)))"],
  ["assign", "(v = X)"],
  ["template", "`${X}`"],
];

/** The awaits of the ONCE corpus: a raw text from a promise (`praw`). */
const ONCE_AWAITS: readonly (readonly [name: string, text: string])[] = [
  ["await", "await praw"],
  ["await-paren", "(await praw)"],
  ["await-as", "(await praw) as ReactNode"],
  ["await-comma", "(0, await praw)"],
];

/** The ONCE corpus: 18 wrappers and 4 awaits, each at a JSX child and at an attribute whose context is a slot, and the left of a comma
 * (accepted: it is discarded). */
export function onceProbes(): readonly Probe[] {
  const probes: Probe[] = [];
  const positions: readonly (readonly [string, (text: string) => string])[] = [
    ["child", (w) => `<Given>{${w}}</Given>`],
    ["attr", (w) => `<Panel2 label={${w}} />`],
  ];
  for (const [position, place] of positions) {
    for (const [name, template] of ONCE_WRAPS) {
      const fn = `on_${position}_${name.replace("-", "_")}`;
      probes.push(
        made(`ON ${position} ${name}`, `export function ${fn}() { ${name === "assign" ? "let v = raw; " : ""}return ${place(template.replaceAll("X", "raw"))}; }`, "ONCE", "R90 reads this wrapper in a slot position: the sink stays silent (valueTop climbs it)"),
      );
    }
    for (const [name, text] of ONCE_AWAITS) {
      probes.push(made(`ON ${position} ${name}`, `export async function on_${position}_${name.replace("-", "_")}() { return ${place(text)}; }`, "ONCE", "R90 reads `await` in a slot position: the sink stays silent"));
    }
    probes.push(made(`ON ${position} comma-left`, `export function on_${position}_comma_left() { return ${place("(raw, 0)")}; }`, "ACCEPTED", "the LEFT of a comma is discarded: nothing reaches the slot"));
  }
  return probes;
}

// ---- the depth bound crossed with every entry

/** `levels` levels of `{ path, children: [..] }` as a TYPE. */
function nestedType(levels: number, leaf: string): string {
  let text = leaf;
  for (let level = 0; level < levels; level++) {
    text = `{ readonly path: string; readonly children: readonly [${text}] }`;
  }
  return text;
}

/** Ten ways to hand a structure to a sink (`X` the structure, `XS` an array of one-element arrays of it). */
const ENTRIES: readonly (readonly [name: string, template: string])[] = [
  ["plain", "createHashRouter([X]);"],
  ["call", "createHashRouter.call(null, [X]);"],
  ["apply", "createHashRouter.apply(null, [[X]]);"],
  ["bind", "createHashRouter.bind(null, [X]);"],
  ["spread-lit", "createHashRouter(...[[X]]);"],
  ["spread-arr", "createHashRouter(...XS);"],
  ["assign", "Object.assign(routeIn, X);"],
  ["push", "rs.push(X);"],
  ["new", "new BoxRO(X);"],
  ["binding", "const o: RouteObject = X; return o;"],
];

/** The bound is 34 steps and a level is two: every entry but `apply` (its list is one array level deeper) crosses it between 16 and 17
 * levels of a structure that holds no raw text, and past it a type that holds a slot is refused (failing closed). */
export function entryDepthProbes(): readonly Probe[] {
  const probes: Probe[] = [];
  for (const levels of [15, 16, 17, 18]) {
    for (const [entry, template] of ENTRIES) {
      const leaf = "{ readonly element: ReactElement }";
      const k = String(levels);
      const name = `nr${k}_${entry.replace("-", "_")}`;
      let declaration = `declare const ${name}: ${nestedType(levels, leaf)};\n`;
      if (template.includes("XS")) {
        declaration += `declare const ${name}s: readonly (readonly [${nestedType(levels, leaf)}])[];\n`;
      }
      const code = template.replace("XS", `${name}s`).replace("X", name);
      const refused = levels >= 17 || (entry === "apply" && levels === 16);
      probes.push(
        made(
          `DE ${entry} k${k}`,
          `${declaration}export function de_${entry.replace("-", "_")}${k}() { ${code} }`,
          refused ? "REFUSED" : "ACCEPTED",
          refused ? "past the depth bound a type that holds a slot is refused, by every entry" : "a clean structure inside the bound",
          refused ? { count: 1, says: "too deep" } : {},
        ),
      );
    }
  }
  return probes;
}

/** Ten entries (as `ENTRIES`) into a sink whose parameter wraps the route in ONE property (`{ route: RouteObject }`), so that the walk starts a step
 * later: the bound is crossed in levels of two steps, and an entry that starts one step off (a mutant of its start) differs only where the structure's own
 * start is odd. `X` the wrapped structure, `XS` an array of one-element arrays of it. The wrapper's name `W`. */
const WRAPPED: readonly (readonly [name: string, template: string, declarations: string, offset: number])[] = [
  ["plain", "wr([WX]);", "declare function wr(rs: readonly { route: RouteObject }[]): void;", 1],
  ["call", "wr.call(null, [WX]);", "declare function wr(rs: readonly { route: RouteObject }[]): void;", 1],
  ["apply", "wr.apply(null, [[WX]]);", "declare function wr(rs: readonly { route: RouteObject }[]): void;", 2],
  ["bind", "wr.bind(null, [WX]);", "declare function wr(rs: readonly { route: RouteObject }[]): void;", 1],
  ["spread-lit", "wr(...[[WX]]);", "declare function wr(rs: readonly { route: RouteObject }[]): void;", 1],
  ["spread-arr", "wr(...WXS);", "declare function wr(rs: readonly { route: RouteObject }[]): void;", 1],
  ["assign", "Object.assign(wi, WX);", "declare const wi: { route: RouteObject };", 0],
  ["push", "wl.push(WX);", "declare const wl: { route: RouteObject }[];", 0],
  ["new", "new WB(WX);", "declare class WB { constructor(r: { route: RouteObject }); }", 0],
  ["binding", "const o: { route: RouteObject } = WX; return o;", "", 0],
];

/** The depth bound over the wrapped entries (the odd starts). The leaf is read after `offset` steps of the entry (an array it hands the structure in), one
 * for the wrapper's property, two for each level and one for the leaf's own property: refused once that is over 34, by every entry, with a count of one. */
export function entryOddDepthProbes(): readonly Probe[] {
  const probes: Probe[] = [];
  for (const levels of [15, 16, 17, 18]) {
    for (const [entry, template, declarations, offset] of WRAPPED) {
      const k = String(levels);
      const name = `wn${k}_${entry.replace("-", "_")}`;
      const structure = `{ readonly route: ${nestedType(levels, "{ readonly element: ReactElement }")} }`;
      let declaration = `${declarations.replaceAll("wr", `wr${k}_${entry.replace("-", "_")}`).replaceAll("wi", `wi${k}_${entry.replace("-", "_")}`).replaceAll("wl", `wl${k}_${entry.replace("-", "_")}`).replaceAll("WB", `WB${k}_${entry.replace("-", "_")}`)}\ndeclare const ${name}: ${structure};\n`;
      if (template.includes("WXS")) {
        declaration += `declare const ${name}s: readonly (readonly [${structure}])[];\n`;
      }
      const code = template
        .replace("WXS", `${name}s`)
        .replaceAll("WX", name)
        .replaceAll("wr", `wr${k}_${entry.replace("-", "_")}`)
        .replaceAll("wi", `wi${k}_${entry.replace("-", "_")}`)
        .replaceAll("wl", `wl${k}_${entry.replace("-", "_")}`)
        .replaceAll("WB", `WB${k}_${entry.replace("-", "_")}`);
      const refused = offset + 1 + 2 * levels + 1 > 34;
      probes.push(
        made(
          `DO ${entry} k${k}`,
          `${declaration}export function do_${entry.replace("-", "_")}${k}() { ${code} }`,
          refused ? "REFUSED" : "ACCEPTED",
          refused ? `the leaf is read at step ${String(offset + 1 + 2 * levels + 1)} (the entry's ${String(offset)}, the wrapper's property, ${String(levels)} levels of two, the leaf's property): past the bound of 34` : "a clean structure inside the bound, the walk starting a step later than the plain entry's",
          refused ? { count: 1, says: "too deep" } : {},
        ),
      );
    }
  }
  return probes;
}

// ---- one probe for each expression row of NODE_TABLE

/** A row's probe: the code (the body of a function, `async` for `true`, a generator for `"gen"`), and the kind of the TS node the report is at. */
type RowProbe = readonly [code: string, kind: string, mode?: true | "gen"];

/** One probe for each `expression` row of `NODE_TABLE`: a raw text reaches a slot THROUGH that node kind, and the report is AT that node
 * (`says` pins the node's own kind), so flipping the row changes the report. */
export const ROW_PROBES: Readonly<Record<string, RowProbe>> = {
  ArrayExpression: ["restApp(...[raw]);", "ArrayLiteralExpression"],
  ArrowFunctionExpression: ["takeStr((x: ReactNode) => undefined);", "ArrowFunction"],
  AssignmentExpression: ["let s = raw; show(s = raw);", "BinaryExpression"],
  AwaitExpression: ["mount(await praw);", "AwaitExpression", true],
  BinaryExpression: ["show(raw + '!');", "BinaryExpression"],
  CallExpression: ["show(textOf());", "CallExpression"],
  ClassExpression: ["show2(class { static label: string = raw; });", "ClassExpression"],
  ConditionalExpression: ["restApp(...(maybe ? raws : raws));", "ConditionalExpression"],
  FunctionExpression: ["takeStr(function (x: ReactNode) { return undefined; });", "FunctionExpression"],
  Identifier: ["const o = { element: raw }; return createHashRouter([o]);", "Identifier"],
  LogicalExpression: ["restApp(...(optRaws ?? raws));", "BinaryExpression"],
  MemberExpression: ["show(rec.a);", "PropertyAccessExpression"],
  MetaProperty: ["showU(import.meta);", "MetaProperty"],
  NewExpression: ["class Box { constructor(readonly label: string) {} } show2(new Box(raw));", "NewExpression"],
  ObjectExpression: ["show2({ get label() { return textOf(); } });", "ObjectLiteralExpression"],
  SequenceExpression: ["restApp(...(0, raws));", "BinaryExpression"],
  TaggedTemplateExpression: ["show(tagS`a${1}`);", "TaggedTemplateExpression"],
  TemplateLiteral: ["show(`${raw}!`);", "TemplateExpression"],
  ThisExpression: ["class RThis { label = raw; m() { show2(this); } } return RThis;", "ThisKeyword"],
  UnaryExpression: ["show(-n);", "PrefixUnaryExpression"],
  UpdateExpression: ["let c = n; show(c++);", "PostfixUnaryExpression"],
  YieldExpression: ["show(yield el);", "YieldExpression", "gen"],
  SpreadElement: ["const r: ReactNode[] = [...list]; return r;", "SpreadElement"],
  TSAsExpression: ["show(anyv as string);", "AsExpression"],
  TSInstantiationExpression: ["renderWith(mkS<string>);", "ExpressionWithTypeArguments"],
  TSNonNullExpression: ["restApp(...rawsMaybe!);", "NonNullExpression"],
  TSSatisfiesExpression: ["show(raw satisfies string);", "SatisfiesExpression"],
};

/** The one row that only a `.ts` file can write: `<T>x` is JSX in a `.tsx` file. */
export const ROW_TS = "TSTypeAssertion";

/** The expression rows that cannot be a probe site, each with its reason (a new `expression` row is in neither table: `rowsTotal` fails). */
export const ROW_REASONS: Readonly<Record<string, string>> = {
  ChainExpression: "`a?.b` is a ChainExpression over a MemberExpression: ONE TS node (the property access) behind both ESTree nodes, and the sink visits a TS node once; the member row reads it (visit-table:ChainExpression=no is equivalent)",
  ImportExpression: "an `import()` yields a Promise of a module namespace: raw text could reach a slot only through an export typed `string`, and the app has none (every export is a literal-typed const or a function; a package's exports are never stepped into)",
  JSXElement: "the type of a JSX element is the package's JSX.Element: no raw text flows through it; its children and attributes are read as their own nodes (R90 and the JSX positions)",
  JSXFragment: "as JSXElement",
  Literal: "a literal's type is a literal type, which R90 allows as text (J09, J10: both silent); nothing flows through it",
  PrivateIdentifier: "appears only as `#x in o` (left of `in`: a boolean) or as a member name (the member-property position): never in a position with a contextual type",
  Super: "`super` is only the object or callee of a member access or call: never a position with a contextual type",
};

/** The totality of the row corpus over `NODE_TABLE`: every `expression` row has a probe or a reason, nothing else is listed, and no row
 * has both. All three lists are empty when it holds. */
export function rowsTotal(): { readonly missing: readonly string[]; readonly extra: readonly string[]; readonly both: readonly string[] } {
  const expression = Object.keys(NODE_TABLE).filter((row) => NODE_TABLE[row] === "expression");
  const probed = [...Object.keys(ROW_PROBES), ROW_TS];
  const listed = new Set([...probed, ...Object.keys(ROW_REASONS)]);
  return { missing: expression.filter((row) => !listed.has(row)), extra: [...listed].filter((row) => !expression.includes(row)), both: probed.filter((row) => row in ROW_REASONS) };
}

function rowProbes(): Probe[] {
  return Object.entries(ROW_PROBES).map(([row, [code, kind, mode]]) => {
    const name = `row_${row}`;
    const text =
      mode === "gen" ? `export function* ${name}(): Generator<ReactElement, void, string> { ${code} }` : mode === true ? `export async function ${name}() { ${code} }` : `export function ${name}() { ${code} }`;
    return made(`ROW ${row}`, text, "REFUSED", `raw text reaches a slot through a ${row} and the report is AT that node (kind ${kind}), so the row is necessary`, { count: 1, says: `^FLOW: ${kind} ` });
  });
}

/** The `.ts` row's probe: the report is at the TypeAssertion node. */
const rowProbeTs = (): Probe[] => [made(`ROW ${ROW_TS}`, "export function row_TSTypeAssertion() { show(<string>(raw as unknown)); }", "REFUSED", "a `<T>x` assertion: the report is at the TypeAssertion node", { count: 1, says: "^FLOW: TypeAssertionExpression " })];

// ---- the paren corpus

const FORMS: readonly (readonly [name: string, wrap: (text: string) => string])[] = [
  ["P", (x) => `(${x})`],
  ["PP", (x) => `((${x}))`],
  ["N", (x) => `${x}!`],
  ["PN", (x) => `(${x}!)`],
];

/** Every identifier of these declarations is a raw text (a string, a string array, a promise of one). */
const RAW_TOKEN = /(?<![\w$])(?<![^.]\.)(raw|textOf\(\)|praw|raws|optRaws|list)(?![\w$:])/gu;
const HAS_RAW_TOKEN = new RegExp(RAW_TOKEN.source, "u");

const parses = (code: string): boolean => (ts.transpileModule(code, { reportDiagnostics: true, compilerOptions: { jsx: ts.JsxEmit.Preserve, target: ts.ScriptTarget.ESNext } }).diagnostics ?? []).length === 0;

/** What the paren corpus came to: the REFUSED probes it read, those it re-emitted (by group and id), those with no raw token to wrap and
 * those whose rewrite did not parse or changed nothing. */
export interface ParenStats {
  readonly refused: number;
  readonly reemitted: readonly string[];
  readonly noToken: readonly string[];
  readonly unparsable: readonly string[];
}

/** Re-emit every REFUSED probe of `groups` with its raw text wrapped four ways (one group for each form, so that the declarations of a probe
 * stay unique in a file); a shorthand property (`{ raw }`) is left alone. */
export function parenGroups(groups: readonly Group[]): { readonly groups: readonly Group[]; readonly stats: ParenStats } {
  const out: Group[] = [];
  const reemitted = new Set<string>();
  const noToken: string[] = [];
  const unparsable: string[] = [];
  let refused = 0;
  for (const group of groups) {
    for (const [form, wrap] of FORMS) {
      const probes: Probe[] = [];
      for (const probe of group.probes) {
        if (probe.expected !== "REFUSED" || group.bare) {
          continue;
        }
        const where = `${group.name}/${probe.id}`;
        if (form === "P") {
          refused++;
        }
        if (!HAS_RAW_TOKEN.test(probe.code)) {
          if (form === "P") {
            noToken.push(where);
          }
          continue;
        }
        const code = probe.code.replace(RAW_TOKEN, (match: string, _token: string, offset: number, whole: string) => {
          const before = whole.slice(0, offset).trimEnd().slice(-1);
          const after = whole.slice(offset + match.length).trimStart()[0];
          return (before === "{" || before === ",") && (after === "}" || after === ",") && /\{[^{}[\]]*$/u.test(whole.slice(0, offset)) ? match : wrap(match);
        });
        if (code === probe.code || !parses(code)) {
          if (form === "P") {
            unparsable.push(where);
          }
          continue;
        }
        reemitted.add(where);
        probes.push(made(`${probe.id} ${form}`, code, "REFUSED", `the REFUSED probe ${group.name}/${probe.id.split(" ")[0] ?? ""} with its raw text as ${form}`));
      }
      if (probes.length > 0) {
        out.push({ name: `paren-${form}:${group.name}`, file: group.file, header: group.header, bare: false, probes });
      }
    }
  }
  return { groups: out, stats: { refused, reemitted: [...reemitted], noToken, unparsable } };
}

// ---- the corpus

const fromHand = (hand: HandGroup, before: readonly Probe[] = []): Group => ({
  name: hand.name,
  file: hand.file,
  header: HEADERS[hand.header],
  bare: hand.name.endsWith("noBase"),
  probes: [...before, ...hand.probes.map(([id, code, expected, why, pins]) => made(id, code, expected, why ?? hand.why, pins))],
});

const handNamed = (name: string): HandGroup => {
  const found = [...HAND_NAMED, ...HAND_REVIEWED].find((hand) => hand.name === name);
  if (found === undefined) {
    throw new Error(`no hand group named ${name}`);
  }
  return found;
};

const generated = (name: string, header: keyof typeof HEADERS, probes: readonly Probe[], file = TSX_FILE): Group => ({ name, file, header: HEADERS[header], bare: false, probes });

let cache: { readonly groups: readonly Group[]; readonly paren: ParenStats } | undefined;

function built(): { readonly groups: readonly Group[]; readonly paren: ParenStats } {
  if (cache === undefined) {
    const first: readonly Group[] = [
      ...HAND_NAMED.map((hand) => fromHand(hand)),
      generated("depth-sweep", "wid", depthSweep()),
      fromHand(handNamed("twins"), twinProbes()),
      generated("spreads", "spreads", spreadProbes()),
      generated("jsx-value", "spreads", jsxValueProbes()),
      ...["rv-a2", "opk", "opk-aug-ctx", "opk-aug-prov", "opk-aug-class", "r3-pins"].map((name) => fromHand(handNamed(name))),
      generated("r3-depth", "r3-pins", [...entryDepthProbes(), ...entryOddDepthProbes()]),
      generated("r3-once", "r3-pins", onceProbes()),
      generated("r3-rows", "r3-pins", rowProbes()),
      generated("r3-rows-ts", "r3-rows-ts", rowProbeTs(), TS_FILE),
    ];
    const { groups: paren, stats } = parenGroups(first);
    // The iterable corpus comes after the paren corpus, which does not re-emit it: its raw text is one leaf of a container built apart, and four rewrites of it each would
    // be 4 x its REFUSED probes for no other class.
    const iterables: Group = { name: "r4-iterables", file: ITERABLE_FILE, header: ITERABLE_HEADER, bare: false, probes: [...iterableProbes(), ...iteratorProbes(), ...reviewedProbes()] };
    const generics: Group = { name: "r4-generics", file: GENERIC_FILE, header: GENERIC_HEADER, bare: false, probes: genericProbes() };
    const derived: Group = { name: "r5-derived-generics", file: DERIVED_FILE, header: DERIVED_HEADER, bare: false, probes: derivedProbes() };
    const reviewed: Group = { name: "r5-reviewed", file: DERIVED_FILE, header: REVIEWED_5_HEADER, bare: false, probes: reviewed5Probes() };
    cache = { groups: [...first, ...paren, iterables, generics, derived, reviewed, ...slotGroups()], paren: stats };
  }
  return cache;
}

/** Every group of the corpus, in the order the probes were written: the hand probes, the generated, the paren corpus last. */
export function flowGroups(): readonly Group[] {
  return built().groups;
}

/** What the paren corpus came to. */
export function parenStats(): ParenStats {
  return built().paren;
}

/** The probes of the corpus, each with its group's name. */
export function flowProbes(): readonly { readonly group: Group; readonly probe: Probe }[] {
  return flowGroups().flatMap((group) => group.probes.map((probe) => ({ group, probe })));
}
