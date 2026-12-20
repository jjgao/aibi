// @ts-check
/**
 * `display/raw-flow` (R90f, D419, D429): the flow class of the display lint. R90 (`display/raw-text`, `display.mjs`) reads a
 * JSX position; this rule reads every other place a render slot can be reached from, by type. A *slot* is a contextual type
 * a string and a React element are both assignable to (`ReactNode`, `ReactElement | string`) and a symbol is not. In four pieces:
 *
 * - **P1, the sink.** Every expression (`display-visit.mjs`: one table over all of `AST_NODE_TYPES`, and nine named position
 *   exclusions): its contextual type `C`, after the parentheses and, for a call argument whose declared parameter names a type
 *   parameter with a slot constraint, that constraint. In a slot, the type of the expression must hold no raw text (`rawIn`);
 *   otherwise, if its type may reach a slot, P4. A JSX child or attribute value whose own contextual type is a slot is R90's
 *   (skipped); one raw value is reported once, at the innermost position.
 * - **P2, a component named by value.** An expression that is no tag name and no declaration name and whose type has a call
 *   signature declared by an own-`children` component is refused, and so are `.call`, `.apply`, `.bind` and `Object.assign` read
 *   against the signature or the target they reach.
 * - **P3, the exotic tag.** A tag is exempt only where a package declares a value (or a context's `Provider`/`Consumer`); any other
 *   is read per union member through its constraint, a package `_result`, a package `type`, or its call signatures' returns; a
 *   tag of string, any or unknown type is refused (it fails closed).
 * - **P4, the walk over app data.** `holds(T)`: a slot is reachable from `T` within `depthLimit` steps (breadth first, cached,
 *   failing closed at the bound); `flow(S, T)` then reads whether a raw text in `S` reaches a slot of `T` (property, element,
 *   index, call return, call parameter, await, what an iterable yields, and the type arguments of a generic). The default lib's own members are never stepped into
 *   (`holds` leaves out its properties; the package skip is on the source side of an edge: `RouteObject`'s own members are never walked), so what they hold is read
 *   through four steps of the walk, each one step like another and failing closed like the rest:
 *   - what an iterable yields (`yieldedBy`: the `next` results that are not `done: true` of its `[Symbol.iterator]`, and of its `[Symbol.asyncIterator]`), in `holds` and
 *     between a source and a target that both have one (a `Map` yields `[K, V]`, a tuple of two);
 *   - the type arguments of a default-lib generic: `holds` takes them (a `WeakMap<object, RouteObject>` holds what `RouteObject` holds), and an edge relates those of the
 *     SAME generic pairwise (a package's generic too, where they differ; an alias such as `Fetcher<S>` into `Fetcher<T>` last);
 *   - a default-lib generic into something that is no iterable and holds a slot (an app type with a `get`, a `then`, a `next`): the library's own member of each name the
 *     target has (`Map<string, S>.get` returns `S | undefined`) into the target's member of that name;
 *   - an `any` or an `unknown` handed to a generic whose arguments hold a slot is opaque, and refused.
 *   What is not read, a stated residual: a library signature BOUND or read through a value of its own type (`map.get.bind(map)`, `strs.pop` into a slot-typed function: S8, D06),
 *   a package's generic read through its members (D419: only its type arguments are related, pairwise), and a type that lies (`as`, an annotation that erases a type).
 *   Also not read, the M3 residual of the third and fourth reviews of #216 (`display-flow-derived.ts`, 38 probes asserted accepted): a default-lib or package generic held through a
 *   DERIVED type (an intersection with a brand, a class or an interface that extends it, a mapped wrapper such as `Readonly`, `Pick`, `Omit` or `Partial`) or through an OPTIONAL
 *   member of the target. What stays open, as a cross of ten generics with seven derivations measured it: a type that is no iterable (`WeakMap`, `WeakRef`, `MessageEvent`,
 *   `CustomEvent`, `PromiseFulfilledResult`, a package's `Fetcher` or `RefObject`) under any derivation but a `Readonly<...>` target of a default-lib generic, which is refused; an
 *   iterable handed to a `Partial<...>` target; and a library member read into an app type (`Map.get`). An iterable or an awaitable under a brand, a heritage clause or `Readonly` is
 *   read through what it yields or awaits, and is refused. The `arg` and `out` edges fire only where the type is itself a reference to a generic the default lib declares
 *   (`libraryReference`), and `holds` and `propertySkip` leave the default lib's members out whatever holds them. The generic gate (`display-flow-generics.ts`) crosses only `G<Raw>`
 *   handed to `G<RouteObject>`, so it is no test of the class beyond that shape. Closing it is a member-keyed walk (a default-lib member read by its instantiated type, whatever its
 *   holder), a plan of its own, not built here.
 *   Refused by design, though clean (it fails closed; `src/` has none): `Generator<ReactElement>` into `Iterator<ReactNode>` (A5b), and a container built with no arguments, which
 *   TypeScript types `any` (`const m: Map<string, RouteObject> = new Map()`, `new Set()`, `Array(3).fill(el)`: E1 to E4; `new Map<string, RouteObject>()` passes).
 *
 * R90g (`display-slots.mjs`): a component slot (a route's `Component`, `ErrorBoundary`, `lazy`, a render prop, a context value) is a component target, a type one of whose members
 * returns a slot; a component VALUE handed to one is read by `tagReturns` against what the target returns, by type alone (`edges`), IN ADDITION to every edge R90f's walk reads (a merged value is read by each of its readings: the walk's property, index, yield and library edges stay, and every call signature of a wrapped value but the wrapper's own is read, an app's, a package's or the lib's), except an app function (its own signature) and a `Context`.
 *
 * `FN` is the table of every replaceable behaviour: the rule's `mutate` option names one entry of `MUTATIONS` (or `ROW_MUTATIONS`,
 * `display-flow-mutations.mjs`), which replaces it, so that the mutant gate runs the rule with one behaviour changed. No
 * behaviour is read from anywhere else, but for two predicates of R90g's reading of a wrapper that the mutant gate does not replace, `inherited` (which call signature a wrapper's own: React's `ExoticComponent`'s, by its
 * declaration in the package) and `forwardRef` (a type carrying `ForwardRefExoticComponent`'s `propTypes`): the class test (`tests/gates/display-slots-enum.ts`, which holds them to React's run time) and the named probes
 * hold them, and they were mutated by hand (PR 217, round 4: not in `FN`, a decision). Only the public API of `typescript` is used (`tests/gates/display-flow-deps.test.ts`
 * holds that every member exists in its declarations).
 */
import ts from "typescript";

import { MUTATIONS, ROW_MUTATIONS } from "./display-flow-mutations.mjs";
import { BRANDS, declarationsOf, fieldOf, inPackage, kindOf, membersOf, nameOf, rawIn, yieldedBy } from "./display-shared.mjs";
import { componentTarget, targetReturns } from "./display-slots.mjs";
import { visits } from "./display-visit.mjs";

const F = ts.TypeFlags;
const DEFERRED = F.TypeParameter | F.IndexedAccess | F.Conditional | F.Substitution | F.Index;
const OBJ = F.Object | F.Intersection;
const COMPONENT = /^[A-Z]/u;

/** A type's identity, for the `seen` keys of the walk. @type {WeakMap<ts.Type, number>} */
const IDS = new WeakMap();
let NEXT = 0;
/** @param {ts.Type} type @returns {number} */
const idOf = (type) => {
  let id = IDS.get(type);
  if (id === undefined) {
    id = NEXT++;
    IDS.set(type, id);
  }
  return id;
};

/** Whether a type has a flag. @param {ts.Type} type @param {number} flags */
const has = (type, flags) => (type.flags & flags) !== 0;

/** A signature's declaration (none for a signature the checker makes up, which its type does not say). @param {ts.Signature} signature @returns {ts.SignatureDeclaration | undefined} */
const declarationOf = (signature) => /** @type {ts.SignatureDeclaration | undefined} */ (signature.getDeclaration());

/** Whether a parameter symbol is a rest parameter. @param {ts.Symbol} symbol */
const isRest = (symbol) => {
  const declaration = symbol.valueDeclaration;
  return declaration !== undefined && (ts.isParameter(declaration) || ts.isBindingElement(declaration)) && declaration.dotDotDotToken !== undefined;
};

/**
 * @typedef {object} Kit What the rule's behaviours read: the checker and what one place derives from it.
 * @property {ts.TypeChecker} checker
 * @property {ts.Program} program
 * @property {string[]} brands
 * @property {(declaration: ts.Node) => boolean} lib Whether a declaration is a package's (the default lib is a package's, under `node_modules/typescript/lib`: no second test for it).
 * @property {{ element: ts.Type, exotic: readonly ts.Node[], forwarded: readonly ts.Node[] }} react `ReactElement`, and the declarations of React's `ExoticComponent` (the call signature a lazy and a memo inherit) and `ForwardRefExoticComponent`, resolved once through the checker.
 * @property {(type: ts.Type) => boolean} slot
 * @property {(type: ts.Type) => readonly ts.Type[] | undefined} args The type arguments of an array or a tuple.
 * @property {(node: ts.Node) => { top: ts.Node, parent: ts.Node }} place The node that sits in the position, through parentheses only, and its parent.
 * @property {(node: ts.Node) => { top: ts.Node, parent: ts.Node }} valueTop The same, also through the wrappers that keep the value (what R90 reads).
 * @property {(type: ts.Type) => ts.Type | undefined} slotConstraint
 * @property {(signature: ts.Signature, index: number, at?: ts.Node) => ts.Type | undefined} paramDecl
 * @property {(signature: ts.Signature, index: number, at?: ts.Node) => ts.Type | undefined} paramAt
 */

/** @typedef {{ node: import("eslint").Rule.Node, range: readonly [number, number] } & ({ id: "value" } | { id: "sink", data: Record<string, string> })} Found */

/**
 * @typedef {object} Behaviours The table of replaceable behaviours (`FN`): each entry is one behaviour a mutant replaces.
 * @property {() => boolean} deferredHolds
 * @property {() => boolean} yieldHolds
 * @property {() => boolean} argsHold
 * @property {() => boolean} asyncYields
 * @property {() => boolean} noInferRead
 * @property {() => boolean} declaredConstraint
 * @property {() => boolean} assignSpreadClosed
 * @property {() => boolean} deepOpen
 * @property {() => number} depthLimit
 * @property {(k: Kit, type: ts.Type) => boolean} slotOf
 * @property {(node: unknown) => boolean} visits
 * @property {(k: Kit, e: ts.Node, contextual: ts.Type) => boolean} jsxSkip
 * @property {(k: Kit, e: ts.Node) => ts.Type | undefined} contextOf
 * @property {(k: Kit, property: ts.Symbol) => boolean} propertySkip
 * @property {(k: Kit, signature: ts.Signature) => boolean} signatureSkip
 * @property {(k: Kit, declaration: ts.Declaration) => boolean} mutator
 * @property {(inTarget: boolean, inSource: boolean) => boolean} gate
 * @property {(k: Kit, from: ts.Type, to: ts.Type) => boolean} paramExempt
 * @property {(k: Kit, signature: ts.Signature) => boolean} paramSkip
 * @property {(k: Kit, signature: ts.Signature) => boolean} binderSkip
 * @property {(k: Kit, kind: string) => boolean} stepsInto
 * @property {() => boolean} readConstraint
 * @property {() => boolean} restElement
 * @property {() => boolean} spreadPositional
 * @property {(k: Kit, type: ts.Type, count: number, param: (index: number) => ts.Type | undefined) => [ts.Type, ts.Type | undefined][]} applyPairs
 * @property {() => boolean} tagInner
 * @property {() => boolean} assignSpread
 * @property {() => boolean} tagLazy
 * @property {(k: Kit, member: ts.Type) => boolean} cannotRelate
 * @property {(found: Found[]) => Found[]} innermost
 * @property {(k: Kit, e: ts.Node) => boolean} viaValue
 * @property {(k: Kit, tag: ts.Node) => boolean} exemptTag
 * @property {(k: Kit, type: ts.Type) => boolean} componentTarget
 * @property {() => boolean} componentRead
 * @property {() => boolean} classRead
 */

/** `ownChildrenComponent`'s reading of a declaration: a function named as a component whose first parameter destructures `children`. @param {ts.Node | undefined} declaration */
export function ownChildrenComponent(declaration) {
  if (declaration === undefined || !(ts.isFunctionDeclaration(declaration) || ts.isArrowFunction(declaration) || ts.isFunctionExpression(declaration))) {
    return false;
  }
  const own = declaration.parent;
  const name = ts.isFunctionDeclaration(declaration) ? declaration.name?.text : ts.isVariableDeclaration(own) && ts.isIdentifier(own.name) ? own.name.text : undefined;
  const first = declaration.parameters[0]?.name;
  return (
    COMPONENT.test(name ?? "") &&
    first !== undefined &&
    ts.isObjectBindingPattern(first) &&
    first.elements.some((element) => element.dotDotDotToken === undefined && fieldOf(element.propertyName ?? element.name, "text") === "children")
  );
}

/** @type {Behaviours} */
export const FN = {
  // [P4] `holds` reads a deferred type (T extends RouteObject) through its base constraint: `any` into such a T is refused.
  deferredHolds: () => true,
  // [P4] `holds` reads what an iterable yields (a `Set<RouteObject>` holds what a `RouteObject` holds): the default lib's own members are skipped, so this is how a container is read.
  yieldHolds: () => true,
  // [P4] A library generic's type arguments are read: `holds` takes them (a `WeakMap<object, RouteObject>` holds what `RouteObject` holds).
  argsHold: () => true,
  // [P4] What an iterable yields includes what an ASYNC iterable yields (`[Symbol.asyncIterator]`'s `next` results).
  asyncYields: () => true,
  // [P4] A `NoInfer<T>` (a substitution type over a type that is not deferred) is read as `T`.
  noInferRead: () => true,
  // [P1] A declared parameter that names a type parameter with a slot constraint (optional, union, rest, tagged-template substitution) is read against the constraint.
  declaredConstraint: () => true,
  // [P2] `Object.assign(t, ...iterable)`: a spread that is no array or tuple is refused where the target holds a slot.
  assignSpreadClosed: () => true,
  // [P4] Where `holds` runs out of depth with types left unread: true (it fails closed).
  deepOpen: () => true,
  // [P4] The steps (a step: a property, an element, an index, a return, a parameter, an await).
  depthLimit: () => 34,
  // [P1] SLOT(C): after removing null and undefined, not any or unknown; string and ReactElement assignable; symbol not.
  slotOf: (k, type) => {
    if (membersOf(type).some((member) => has(member, F.Any | F.Unknown))) {
      return false;
    }
    const slot = k.checker.getNonNullableType(type);
    const assignable = (/** @type {ts.Type} */ from) => k.checker.isTypeAssignableTo(from, slot);
    return !has(slot, F.Never) && assignable(k.checker.getStringType()) && assignable(k.react.element) && !assignable(k.checker.getESSymbolType());
  },
  // [P1] The ESTree nodes the sink reads: expressions only (`display-visit.mjs`).
  visits: (node) => visits(node),
  // [P1] A JSX child or attribute value is R90's (raw-text) only when its contextual type is itself a slot; the position is that of the outermost
  // expression whose value `e` is (through parentheses, `!`, `as`, `satisfies` and the branches of `?:`, `&&`, `||`, `??`: R90 reads those).
  jsxSkip: (k, e, contextual) => {
    const parent = k.valueTop(e).parent;
    return (parent.kind === ts.SyntaxKind.JsxExpression || ts.isJsxAttribute(parent)) && k.slot(contextual);
  },
  // [P1] An argument whose declared parameter is a type parameter with a slot constraint reads against the constraint. The position is the argument's, through
  // parentheses (`k.place`); the declared parameter is read by the one reader `k.paramDecl` (a rest parameter's element) through `k.paramAt` (its slot constraint).
  contextOf: (k, e) => {
    const { top, parent } = k.place(e);
    /** @type {ts.CallExpression | ts.NewExpression | ts.TaggedTemplateExpression | undefined} */
    let call;
    let at = -1;
    if ((ts.isCallExpression(parent) || ts.isNewExpression(parent)) && /** @type {readonly ts.Node[]} */ (parent.arguments ?? []).includes(top)) {
      call = parent;
      at = /** @type {readonly ts.Node[]} */ (parent.arguments ?? []).indexOf(top);
    } else if (ts.isTemplateSpan(parent) && ts.isTemplateExpression(parent.parent) && ts.isTaggedTemplateExpression(parent.parent.parent)) {
      // A tag's substitutions are its arguments after the strings.
      call = parent.parent.parent;
      at = 1 + parent.parent.templateSpans.indexOf(parent);
    }
    // A spread argument is read by `spreadPairs`, element by element.
    if (call !== undefined && !ts.isSpreadElement(top)) {
      const resolved = k.checker.getResolvedSignature(call);
      const declared = resolved === undefined ? undefined : k.paramAt(resolved, at, call);
      if (declared !== undefined && k.slot(declared)) {
        return declared; // a declared parameter that is a slot, or names a type parameter whose constraint is one (a slot is a slot instantiated or not)
      }
    }
    return k.checker.getContextualType(/** @type {ts.Expression} */ (e));
  },
  // [P4] A property of the SOURCE declared in a package is never stepped into (the default lib lives in `node_modules/typescript/lib`: a package's).
  propertySkip: (k, property) => declarationsOf(property).length > 0 && declarationsOf(property).every(k.lib),
  // [P4] The RETURN of a call signature of the SOURCE is walked only when the app declared it (its parameters are always walked).
  signatureSkip: (k, signature) => {
    const declaration = declarationOf(signature);
    return declaration === undefined || k.lib(declaration);
  },
  // [P2] A call whose declaration is a library mutator read by `viaAssign`: the lib's `ObjectConstructor.assign`.
  mutator: (k, declaration) =>
    k.program.isSourceFileDefaultLibrary(declaration.getSourceFile()) &&
    /** @type {ts.NamedDeclaration} */ (declaration).name?.getText() === "assign" &&
    ts.isInterfaceDeclaration(declaration.parent) &&
    declaration.parent.name.text === "ObjectConstructor",
  // [P4] The gate of a relation: a slot is reachable in the TARGET (the value flows in), or in the SOURCE (a parameter flows the other way).
  gate: (inTarget, inSource) => inTarget || inSource,
  // [P4] A reversed (parameter) flow whose two ends are BOTH slots is exempt: sound under the read invariant (a slot-typed binding is refused where it is read into a slot).
  paramExempt: (k, from, to) => k.slot(from) && k.slot(to),
  // [P4] A SOURCE call signature whose PARAMETERS are not walked (none: a package-declared signature's parameters always are).
  paramSkip: () => false,
  // [P2] `.call/.apply/.bind` on a receiver whose signature is skipped (none: a package receiver's parameters are read too).
  binderSkip: () => false,
  // [P4] Which relation kinds the walk takes: awaited | element | tuple | yield | arg | out | index | return | param | prop.
  stepsInto: () => true,
  // [P1] A deferred SOURCE type (type parameter, indexed access, conditional) is read through its base constraint.
  readConstraint: () => true,
  // [P1] A rest parameter (`...xs: T[]`) takes its element type, for a declared constraint and for the parameters of `.call/.apply/.bind`.
  restElement: () => true,
  // [P1] A spread of a TUPLE into `f(...t)` is read by position; an array's element against every parameter from that position.
  spreadPositional: () => true,
  // [P2] `f.apply(this, xs)`: the [source, parameter] pairs of the argument array `xs` (a tuple by position, an array against every parameter).
  applyPairs: (k, type, count, param) => {
    const elements = k.args(type);
    if (elements !== undefined && k.checker.isTupleType(type)) {
      return elements.map((element, index) => [element, param(index)]);
    }
    if (elements !== undefined) {
      return Array.from({ length: Math.max(count, 1) }, (_, index) => [/** @type {ts.Type} */ (elements[0]), param(index)]);
    }
    return [[type, param(0)]];
  },
  // [P3] An exotic tag with a package `type` (memo, forwardRef) and a call signature is read through that `type`; a lazy through its package `_result`.
  tagInner: () => true,
  // [P2] `Object.assign(target, ...sources)`: the elements of a spread source array are read as sources.
  assignSpread: () => true,
  tagLazy: () => true,
  // [P4] "Cannot relate": the source member is any or unknown, or a deferred type with no constraint of use (the target holds a slot).
  cannotRelate: (k, member) => {
    const constraint = has(member, DEFERRED) ? k.checker.getBaseConstraintOfType(member) : member;
    return constraint === undefined || (constraint === member && has(member, DEFERRED)) || has(constraint, F.Any | F.Unknown);
  },
  // [P1] One report per raw text, at the innermost position.
  innermost: (found) =>
    found.filter(
      (report) => !found.some((other) => other !== report && other.range[0] >= report.range[0] && other.range[1] <= report.range[1] && (other.range[0] !== report.range[0] || other.range[1] !== report.range[1])),
    ),
  // [P2] A non-tag, non-declaration-name expression whose type has a call signature declared by an own-children component; the function expression that
  // IS the declaration (`const Row = ({ children }) => ...`) is the component's definition, not a use of it.
  viaValue: (k, e) =>
    membersOf(k.checker.getTypeAtLocation(e)).some((member) => member.getCallSignatures().some((signature) => signature.getDeclaration() !== e && ownChildrenComponent(declarationOf(signature)))),
  // [P3] A tag is exempt: its symbol (alias resolved) is a package-declared VALUE; X.Provider/X.Consumer of a package Context; or its type is a Context.
  exemptTag: (k, tag) => {
    const checker = k.checker;
    let symbol = checker.getSymbolAtLocation(tag);
    if (symbol !== undefined && (symbol.flags & ts.SymbolFlags.Alias) !== 0) {
      symbol = checker.getAliasedSymbol(symbol);
    }
    if (
      symbol !== undefined &&
      declarationsOf(symbol).length > 0 &&
      declarationsOf(symbol).every(inPackage) &&
      (symbol.flags & (ts.SymbolFlags.Variable | ts.SymbolFlags.Function | ts.SymbolFlags.Class)) !== 0 &&
      (symbol.flags & ts.SymbolFlags.Property) === 0
    ) {
      return true;
    }
    if (
      ts.isPropertyAccessExpression(tag) &&
      symbol !== undefined &&
      ["Provider", "Consumer"].includes(symbol.name) &&
      declarationsOf(symbol).length > 0 &&
      declarationsOf(symbol).every((declaration) => inPackage(declaration) && ts.isInterfaceDeclaration(declaration.parent) && declaration.parent.name.text === "Context")
    ) {
      return true;
    }
    return membersOf(checker.getTypeAtLocation(tag)).every((member) => {
      const named = /** @type {ts.Symbol | undefined} */ (member.aliasSymbol ?? member.symbol); // a primitive or an anonymous type has none
      return named?.name === "Context" && declarationsOf(named).some(inPackage);
    });
  },
  // [P4, R90g] A component target (`display-slots.mjs`): a type with a member whose call signature returns a slot, or whose construct signature's instance has a `render` that returns one.
  componentTarget: (k, type) => componentTarget(k, type),
  // [P4, R90g] A component VALUE (a function, a class, a lazy, a memo, a `forwardRef`, an exotic type) related to a component target is read by `tagReturns`, the one reader
  // of a component value's returns, against what the target returns: by type alone, as a tag is read (G-FC, G-lazy-import and the 31 probes of the component slots). The reading ADDS to the walk's
  // (the walk's own edges are all kept: a value is read by each of its readings).
  componentRead: () => true,
  // [P3, P4, R90g] A type with ANY construct signature is a class (React constructs it and renders what its `render` returns): `tagReturns` reads it as `unknown` beside every other reading the type has, even where it also has a
  // call signature or a lazy's `_result` (`Object.assign(RawClass, Page)`, a mixin `A & B`: React sees the class), and an app function read through its own signature has none.
  classRead: () => true,
};

/** The type services of a lint, or a loud failure: this rule reads types. @param {import("eslint").Rule.RuleContext} context */
function servicesOf(context) {
  const given = /** @type {unknown} */ (context.sourceCode.parserServices);
  const services = /** @type {{ program?: ts.Program | null, esTreeNodeToTSNodeMap?: WeakMap<object, ts.Node> }} */ (given);
  const { program, esTreeNodeToTSNodeMap: nodes } = services;
  if (program === null || program === undefined || nodes === undefined) {
    throw new Error("display/raw-flow needs type information (parserOptions.projectService)");
  }
  return { program, nodes };
}

const OPAQUE = "a type too opaque to read";
const DEEP = "a type too deep to read";
const NOT_READ = "a spread that is no array or tuple is not read";

/** An ESLint node's range (every node of a parsed tree has one). @param {import("eslint").Rule.Node} node @returns {readonly [number, number]} */
const rangeOf = (node) => /** @type {readonly [number, number]} */ (node.range);

/** @typedef {[string, ts.Type | undefined, ts.Type | undefined, string]} Edge [kind, source part, target part, label] */

/** `display/raw-flow` (R90f). @type {import("eslint").Rule.RuleModule} */
const rawFlow = {
  meta: {
    type: "problem",
    schema: [{ type: "object", properties: { mutate: { type: "string" } }, additionalProperties: false }],
    // The words are the reference's: its probes pin them (`FLOW:`, `TAG:`); a prose of the repo's own is a later change, with the probes.
    messages: {
      sink: "FLOW: {{what}} ({{type}} into {{slot}})",
      value: "a component with its own children is named other than as a tag",
      tag: "TAG: {{what}}",
    },
  },
  create(context) {
    const { program, nodes } = servicesOf(context);
    const checker = program.getTypeChecker();
    const given = fieldOf(/** @type {unknown} */ (context.options[0]), "mutate");
    const option = typeof given === "string" ? given : undefined;
    /** @type {Behaviours} */
    const fn = { ...FN, ...(option === undefined ? undefined : (MUTATIONS[option] ?? ROW_MUTATIONS[option])) };
    const reactFile = program.getSourceFiles().find((file) => /node_modules[\\/]@types[\\/]react[\\/]index\.d\.ts$/u.test(file.fileName));
    const reactModule = reactFile === undefined ? undefined : checker.getSymbolAtLocation(reactFile);
    const reactExports = reactModule === undefined ? [] : checker.getExportsOfModule(reactModule);
    const element = reactExports.find((symbol) => symbol.name === "ReactElement");
    const exotic = reactExports.find((symbol) => symbol.name === "ExoticComponent");
    const forwarded = reactExports.find((symbol) => symbol.name === "ForwardRefExoticComponent");
    // A release of @types/react without one of them fails the rule closed: a wrapper's inherited signature, and a `forwardRef`'s type, are found by these declarations alone.
    if (element === undefined || exotic === undefined || forwarded === undefined) {
      throw new Error("display/raw-flow needs @types/react (ReactElement, ExoticComponent, ForwardRefExoticComponent)");
    }
    /** @type {readonly ts.Node[]} */
    const exoticDeclarations = declarationsOf(exotic).filter(inPackage);
    /** @type {readonly ts.Node[]} */
    const forwardedDeclarations = declarationsOf(forwarded).filter(inPackage);
    /** @type {WeakMap<ts.Type, boolean>} */
    const slots = new WeakMap();
    /** @type {WeakMap<ts.Type, boolean>} */
    const holdsCache = new WeakMap();
    // The kit is filled below, member by member, as the readers that need one another are defined.
    const k = /** @type {Kit} */ ({ checker, program, brands: BRANDS.map(({ type }) => type), lib: inPackage, react: { element: checker.getDeclaredTypeOfSymbol(element), exotic: exoticDeclarations, forwarded: forwardedDeclarations } });
    k.slot = (type) => {
      let found = slots.get(type);
      if (found === undefined) {
        found = fn.slotOf(k, type);
        slots.set(type, found);
      }
      return found;
    };
    /** @param {ts.Type} type */
    const raw = (type) => rawIn(checker, type, k.brands);
    /** @param {ts.Type} type */
    const awaited = (type) => {
      const result = checker.getAwaitedType(type);
      return result !== undefined && result !== type ? result : undefined;
    };
    /** @param {ts.Type} type @param {ts.IndexKind} kind */
    const idx = (type, kind) => checker.getIndexTypeOfType(type, kind);
    /** @param {ts.Symbol} symbol */
    const typeOf = (symbol) => checker.getTypeOfSymbol(symbol);
    k.args = (type) => (checker.isArrayType(type) || checker.isTupleType(type) ? checker.getTypeArguments(/** @type {ts.TypeReference} */ (type)) : undefined);
    const args = k.args;
    /** A generic type of the DEFAULT LIB (an interface or a class instance, `WeakMap<object, T>`: a package's own members are walked, the lib's are not), as its reference (an array is one: its own target is read by `args` first); with `packages`, a package's too (the type arguments of the same generic are related pairwise). @param {ts.Type} type @param {boolean} [packages] @returns {ts.TypeReference | undefined} */
    const libraryReference = (type, packages = false) => {
      if (!has(type, F.Object) || (/** @type {ts.ObjectType} */ (type).objectFlags & ts.ObjectFlags.Reference) === 0) {
        return undefined;
      }
      const reference = /** @type {ts.TypeReference} */ (type);
      return declarationsOf(reference.target.symbol).length > 0 && declarationsOf(reference.target.symbol).every((declaration) => (packages ? k.lib(declaration) : program.isSourceFileDefaultLibrary(declaration.getSourceFile()))) && checker.getTypeArguments(reference).length > 0 ? reference : undefined;
    };
    /** The type arguments of a library generic (the `this` type left out), or of an alias (`Pick<Map<K, V>, "get">`). @param {ts.Type} type @returns {readonly ts.Type[]} */
    const typeArguments = (type) => [...referenceArguments(libraryReference(type)), ...(type.aliasTypeArguments ?? [])];
    /** The type arguments of a reference, the `this` type left out. @param {ts.TypeReference | undefined} reference @returns {readonly ts.Type[]} */
    const referenceArguments = (reference) => (reference === undefined ? [] : checker.getTypeArguments(reference).slice(0, /** @type {readonly ts.TypeParameter[]} */ (reference.target.typeParameters).length));
    /** A type's members, a `NoInfer<RouteObject>` (a substitution type over a type that is not deferred) read as the type it stands for. @param {ts.Type} type @returns {readonly ts.Type[]} */
    const members = (type) =>
      membersOf(type).flatMap((member) => {
        const base = fn.noInferRead() && has(member, F.Substitution) ? /** @type {ts.SubstitutionType} */ (member).baseType : undefined;
        return base === undefined || has(base, DEFERRED) ? [member] : members(base);
      });
    /** What an iterable yields, an async iterable's included. @param {ts.Type} type */
    const yields = (type) => yieldedBy(checker, type, fn.asyncYields());
    // [P1] The ONE position helper: `place(e)` is the node that sits in the position and its parent. It climbs PARENTHESES ONLY (ParenthesizedExpression has no
    // ESTree node of its own: the TS parent of the inner node is the parenthesis). The wrappers that keep the value (`!`, `as`, `satisfies`, `<T>`, the branches
    // of `?:` `&&` `||` `??`, the right of a comma, `await`) are climbed by `valueTop` alone, which the JSX value position (R90's) reads; every other parent test reads `place`.
    k.place = (e) => {
      let top = e;
      while (ts.isParenthesizedExpression(top.parent)) {
        top = top.parent;
      }
      return { top, parent: top.parent };
    };
    /** The same climb downwards. @param {ts.Node} node */
    const bare = (node) => {
      while (ts.isParenthesizedExpression(node)) {
        node = node.expression;
      }
      return node;
    };
    // The value position: `place`, and also through the wrappers that keep the value (as above: the ones R90 reads).
    k.valueTop = (e) => {
      let top = e;
      for (;;) {
        const { top: placed, parent } = k.place(top);
        top = placed;
        const through =
          ts.isNonNullExpression(parent) ||
          ts.isAsExpression(parent) ||
          ts.isSatisfiesExpression(parent) ||
          ts.isTypeAssertionExpression(parent) ||
          ts.isAwaitExpression(parent) ||
          (ts.isBinaryExpression(parent) && parent.operatorToken.kind === ts.SyntaxKind.CommaToken && parent.right === top) ||
          (ts.isConditionalExpression(parent) && parent.condition !== top) ||
          (ts.isBinaryExpression(parent) && [ts.SyntaxKind.AmpersandAmpersandToken, ts.SyntaxKind.BarBarToken, ts.SyntaxKind.QuestionQuestionToken].includes(parent.operatorToken.kind));
        if (!through) {
          return { top, parent };
        }
        top = parent;
      }
    };
    // [P1] A DECLARED parameter type that names a type parameter whose base constraint is a slot (`T extends ReactNode`; also `T | null`, `x?: T`, a union of
    // such): the constraint, which is what the parameter takes. Not read, RESIDUAL by design: a type parameter inside a compound parameter type
    // (`readonly T[]`, `{ v: T }`, `() => T`): reading it needs the signature instantiated with the constraints, which the public API does not offer
    // (no react, react-dom or react-router declaration has such a constraint, and an app body is refused where its T is read into a slot).
    k.slotConstraint = (type) => {
      if (!fn.declaredConstraint()) {
        return undefined;
      }
      for (const member of membersOf(type)) {
        if (!has(member, F.TypeParameter)) {
          continue;
        }
        const constraint = checker.getBaseConstraintOfType(member);
        if (constraint !== undefined && constraint !== member && k.slot(constraint)) {
          return constraint;
        }
      }
      return undefined;
    };
    // [P1] The ONE reader of a parameter's type: that of the i-th argument of `signature`; a rest parameter takes its element type (a rest tuple, by position;
    // a rest typed by a type parameter, through its constraint). Used (as `paramDecl`, or as `paramAt`, which takes a slot constraint) by `contextOf`,
    // `spreadPairs` and `viaBinder`: no other place reads a rest parameter.
    k.paramDecl = (signature, index, at) => {
      const parameters = signature.getParameters();
      const count = parameters.length;
      const last = parameters[count - 1];
      if (last === undefined) {
        return undefined;
      }
      const rest = isRest(last);
      const parameter = parameters[rest ? Math.min(index, count - 1) : index];
      if (parameter === undefined) {
        return undefined;
      }
      let type = at === undefined ? typeOf(parameter) : checker.getTypeOfSymbolAtLocation(parameter, at);
      if (!(rest && index >= count - 1 && fn.restElement())) {
        return type;
      }
      if (has(type, F.TypeParameter)) {
        type = checker.getBaseConstraintOfType(type) ?? type;
      }
      return checker.isTupleType(type)
        ? checker.getTypeArguments(/** @type {ts.TypeReference} */ (type))[index - (count - 1)]
        : checker.isArrayType(type)
          ? checker.getTypeArguments(/** @type {ts.TypeReference} */ (type))[0]
          : type;
    };
    // What the i-th argument of `signature` is read against: the parameter's type, or, where the DECLARATION names a type parameter whose constraint is a slot
    // (`T extends ReactNode`, also in a union, optional or rest), that constraint: the resolved signature has T inferred (to the argument's own type).
    k.paramAt = (signature, index, at) => {
      const declaration = declarationOf(signature);
      const generic = declaration === undefined ? undefined : checker.getSignatureFromDeclaration(declaration);
      const declared = generic === undefined ? undefined : k.paramDecl(generic, index);
      const parameters = generic?.getParameters() ?? [];
      const last = parameters[parameters.length - 1];
      // `...xs: T`, T extends ReactNode[]: `declared` is the constraint's element.
      const viaRest = last !== undefined && isRest(last) && index >= parameters.length - 1 && has(typeOf(last), F.TypeParameter);
      const constraint = declared === undefined ? undefined : (k.slotConstraint(declared) ?? (viaRest && k.slot(declared) ? declared : undefined));
      return constraint ?? k.paramDecl(signature, index, at);
    };
    // [P4] holds(T): a slot is reachable from T within the depth limit (breadth first, so the bound is exact); cached by type identity.
    // `holds` DOES step into package properties (RouteObject.element is one: a slot lives there); it leaves out only the default lib's own properties.
    // The skip of package properties is on the SOURCE side of a relation, `propertySkip` in `edges`.
    /** @param {ts.Type} root @returns {boolean} */
    const holds = (root) => {
      const cached = holdsCache.get(root);
      if (cached !== undefined) {
        return cached;
      }
      const seen = new Set([root]);
      let level = [root];
      let found = false;
      for (let depth = 0; level.length > 0 && !found && depth <= fn.depthLimit(); depth++) {
        /** @type {ts.Type[]} */
        const next = [];
        for (const type of level) {
          for (const member of k.slot(type) ? [type] : members(type)) {
            if (k.slot(member)) {
              found = true;
              break;
            }
            if (has(member, DEFERRED) && fn.deferredHolds()) {
              // A deferred type (T extends RouteObject) holds what its constraint holds.
              const constraint = checker.getBaseConstraintOfType(member);
              if (constraint !== undefined && constraint !== member && !seen.has(constraint)) {
                seen.add(constraint);
                next.push(constraint);
              }
              continue;
            }
            if (!has(member, OBJ)) {
              continue;
            }
            /** @type {(ts.Type | undefined)[]} */
            const parts = [awaited(member), ...(args(member) ?? []), idx(member, ts.IndexKind.String), idx(member, ts.IndexKind.Number)];
            for (const signature of member.getCallSignatures()) {
              if ((signature.getTypeParameters()?.length ?? 0) === 0) {
                parts.push(signature.getReturnType(), ...signature.getParameters().map(typeOf));
              }
            }
            for (const property of checker.getPropertiesOfType(member)) {
              if (!(declarationsOf(property).length > 0 && declarationsOf(property).every((declaration) => program.isSourceFileDefaultLibrary(declaration.getSourceFile())))) {
                parts.push(typeOf(property));
              }
            }
            if (fn.yieldHolds()) {
              parts.push(...(yields(member) ?? []));
            }
            if (fn.argsHold()) {
              parts.push(...typeArguments(member));
            }
            for (const part of parts) {
              if (part !== undefined && !seen.has(part)) {
                seen.add(part);
                next.push(part);
              }
            }
          }
        }
        level = next;
      }
      if (!found && level.length > 0) {
        found = fn.deepOpen(); // the search ran out of depth with types unread: a slot may lie beyond, which is refused, never accepted
      }
      holdsCache.set(root, found);
      return found;
    };
    // [P4] The relations between a source object type and a target object type: [kind, source part, target part, label].
    /** @param {ts.Type} source @param {ts.Type} target @returns {Generator<Edge>} */
    function* edges(source, target) {
      const sourceArgs = args(source);
      const targetArgs = args(target);
      if (targetArgs !== undefined) {
        // Array element / tuple positions by index (a non-array source through its number index).
        const from = sourceArgs ?? [idx(source, ts.IndexKind.Number)];
        const tupleSource = sourceArgs !== undefined && checker.isTupleType(source);
        if (checker.isTupleType(target)) {
          for (let index = 0; index < targetArgs.length; index++) {
            yield [tupleSource ? "tuple" : "element", tupleSource ? from[index] : from[0], targetArgs[index], ""];
          }
        } else {
          for (const part of from) {
            yield ["element", part, targetArgs[0], ""];
          }
        }
        return;
      }
      // [R90g] A component value (not called) handed to a component target is ALSO read as a tag is read (`tagReturns`: every reading it permits, its `_result`, its `type`, its app-declared call
      // signatures' returns, `unknown` for a construct signature) against what the target returns. This ADDS to the walk below, which still reads every edge of the value (the app-declared signatures, the
      // properties, the index signatures, what it yields, the library's reading): a merged value is read by each of its readings. A `Context` (exempt by type, as at a tag) and an app function (read
      // through its own signature) add nothing.
      if (fn.componentRead() && fn.componentTarget(k, target)) {
        const returned = componentReturns(source);
        if (returned !== undefined) {
          for (const from of returned) {
            for (const to of targetReturns(k, target)) {
              yield ["return", from, to, "a component that returns "];
            }
          }
        }
      }
      for (const sourceSignature of source.getCallSignatures()) {
        for (const targetSignature of target.getCallSignatures()) {
          // The SOURCE's return of a package-declared signature is not walked (its result is the package's, D419); its parameters always are.
          const skip = fn.signatureSkip(k, sourceSignature);
          if (!skip) {
            yield ["return", sourceSignature.getReturnType(), targetSignature.getReturnType(), "a function that returns "];
          }
          if (skip && fn.paramSkip(k, sourceSignature)) {
            continue;
          }
          const count = Math.min(sourceSignature.getParameters().length, targetSignature.getParameters().length);
          for (let index = 0; index < count; index++) {
            // The target's parameter flows INTO the source's.
            const from = typeOf(/** @type {ts.Symbol} */ (targetSignature.getParameters()[index]));
            const to = typeOf(/** @type {ts.Symbol} */ (sourceSignature.getParameters()[index]));
            if (!fn.paramExempt(k, from, to)) {
              yield ["param", from, to, "a function that is given "];
            }
          }
        }
      }
      if (!fn.gate(holds(target), holds(source))) {
        return; // a slot reachable in the target, or (a reversed, parameter flow) in the source
      }
      // What an iterable yields flows into what the target's iterable yields (a `Map<string, V>` yields `[string, V]`): the one way a library container is read.
      const targetYields = yields(target);
      if (targetYields !== undefined) {
        for (const from of yields(source) ?? []) {
          for (const to of targetYields) {
            yield ["yield", from, to, "an iterable of "];
          }
        }
      }
      // The type arguments of a library generic: those of the SAME generic pairwise (`WeakMap<object, S>` into `WeakMap<object, T>`); and, from a library generic into
      // anything else that holds a slot and is no iterable (a type with a `get`, a `then`, a `next`: its contents may come out anywhere typed T; an iterable is read by
      // what it yields), each argument into each part the target reads out (a property's type, a method's return).
      const sourceReference = libraryReference(source, true);
      const targetReference = libraryReference(target, true);
      if (sourceReference !== undefined && targetReference !== undefined && sourceReference.target === targetReference.target) {
        const from = referenceArguments(sourceReference);
        const to = referenceArguments(targetReference);
        for (let index = 0; index < Math.min(from.length, to.length); index++) {
          if (from[index] !== to[index]) {
            yield ["arg", /** @type {ts.Type} */ (from[index]), /** @type {ts.Type} */ (to[index]), "a type argument of "];
          }
        }
      } else if (sourceReference !== undefined && libraryReference(source) !== undefined && targetYields === undefined && holds(target)) {
        // What the library's own member gives out (its signature's return, instantiated: `Map<string, S>.get` gives `S | undefined`), into the target's member of that name.
        for (const property of checker.getPropertiesOfType(target)) {
          const own = checker.getPropertyOfType(source, property.name);
          if (own === undefined) {
            continue;
          }
          const from = typeOf(own);
          const to = typeOf(property);
          if (from.getCallSignatures().length === 0 || to.getCallSignatures().length === 0) {
            yield ["out", from, to, `${property.name}: `];
          }
          for (const ownSignature of from.getCallSignatures()) {
            for (const targetSignature of to.getCallSignatures()) {
              yield ["out", ownSignature.getReturnType(), targetSignature.getReturnType(), `${property.name}() gives `];
              // A callback the member is given (`forEach(callbackfn)`): what the library calls it with (its parameters, instantiated) flows into the target's callback's.
              const count = Math.min(ownSignature.getParameters().length, targetSignature.getParameters().length);
              for (let index = 0; index < count; index++) {
                const ownCallback = typeOf(/** @type {ts.Symbol} */ (ownSignature.getParameters()[index]));
                const targetCallback = typeOf(/** @type {ts.Symbol} */ (targetSignature.getParameters()[index]));
                if (ownCallback.getCallSignatures().length > 0 && targetCallback.getCallSignatures().length > 0) {
                  yield ["out", targetCallback, ownCallback, `${property.name}() calls back with `];
                }
              }
            }
          }
        }
      }
      for (const kind of [ts.IndexKind.String, ts.IndexKind.Number]) {
        const targetIndex = idx(target, kind);
        if (targetIndex === undefined) {
          continue;
        }
        const sourceIndex = idx(source, kind);
        if (sourceIndex !== undefined) {
          yield ["index", sourceIndex, targetIndex, "[index]: "];
        }
        for (const property of checker.getPropertiesOfType(source)) {
          if (!fn.propertySkip(k, property)) {
            yield ["index", typeOf(property), targetIndex, `${property.name}: `];
          }
        }
      }
      for (const property of checker.getPropertiesOfType(target)) {
        const own = checker.getPropertyOfType(source, property.name);
        const sourceIndex = own === undefined ? idx(source, ts.IndexKind.String) : undefined;
        if (own === undefined ? sourceIndex !== undefined : !fn.propertySkip(k, own)) {
          yield ["prop", own === undefined ? sourceIndex : typeOf(own), typeOf(property), `${property.name}: `];
        }
      }
    }
    // [P4] Does a raw text in S reach a slot of T? It fails closed at the depth limit and where S cannot be related to a T that holds a slot.
    // The raw text of S, named by the TYPE that holds it when that type is itself a slot (`ReactNode`, whose `string` member rawIn names).
    /** @param {ts.Type} source @returns {string | null} */
    const named = (source) => {
      const found = raw(source);
      return found !== null && k.slot(source) ? `${checker.typeToString(source)} (a slot-typed value: it may hold ${found})` : found;
    };
    /** @param {ts.Type} source @param {ts.Type} target @param {number} depth @param {Set<string>} seen @returns {string | null} */
    function flow(source, target, depth, seen) {
      if (depth > fn.depthLimit()) {
        return holds(target) ? DEEP : null;
      }
      if (k.slot(target)) {
        return named(source);
      }
      if (!fn.gate(holds(target), holds(source)) && !members(target).some((member) => member.getCallSignatures().length > 0)) {
        return null;
      }
      const awaitedSource = awaited(source);
      const awaitedTarget = awaited(target);
      if ((awaitedSource !== undefined || awaitedTarget !== undefined) && fn.stepsInto(k, "awaited")) {
        const found = flow(awaitedSource ?? source, awaitedTarget ?? target, depth + 1, seen);
        if (found !== null) {
          return found;
        }
      }
      for (const original of members(source)) {
        let from = original;
        if (fn.cannotRelate(k, original)) {
          if (holds(target)) {
            return `${OPAQUE} (${checker.typeToString(original)})`;
          }
          continue;
        }
        if (has(original, DEFERRED) && fn.readConstraint()) {
          from = checker.getBaseConstraintOfType(original) ?? original;
        }
        if (!has(from, OBJ)) {
          continue;
        }
        for (const to of members(target)) {
          const key = `${String(idOf(original))}:${String(idOf(to))}`;
          if (seen.has(key)) {
            continue;
          }
          seen.add(key);
          if (k.slot(to)) {
            const found = named(from);
            if (found !== null) {
              return found;
            }
            continue;
          }
          if (!has(to, OBJ)) {
            continue;
          }
          for (const [kind, a, b, label] of edges(from, to)) {
            if (a !== undefined && b !== undefined && fn.stepsInto(k, kind)) {
              const found = flow(a, b, depth + 1, seen);
              if (found !== null) {
                return label + found;
              }
            }
          }
        }
      }
      // The same alias (`Fetcher<S>` into `Fetcher<T>`, a union of types that differ in their type argument alone): its arguments pairwise.
      if (source.aliasSymbol !== undefined && source.aliasSymbol === target.aliasSymbol && fn.stepsInto(k, "arg")) {
        const to = target.aliasTypeArguments ?? [];
        for (const [index, from] of (source.aliasTypeArguments ?? []).entries()) {
          const found = to[index] === undefined || to[index] === from ? null : flow(from, /** @type {ts.Type} */ (to[index]), depth + 1, seen);
          if (found !== null) {
            return `a type argument of ${found}`;
          }
        }
      }
      return null;
    }
    // [P1] A spread argument `f(...xs)`: a tuple's elements by position, an array's element against every parameter from that position (rest included).
    /** @param {ts.Node} e @param {ts.SpreadElement} spread @returns {[ts.Type, ts.Type][]} */
    const spreadPairs = (e, spread) => {
      const call = /** @type {ts.CallExpression | ts.NewExpression} */ (spread.parent);
      const signature = checker.getResolvedSignature(call);
      const at = /** @type {readonly ts.Node[]} */ (call.arguments ?? []).indexOf(spread);
      const type = checker.getTypeAtLocation(e);
      const elements = args(type) ?? [];
      if (signature === undefined) {
        return [];
      }
      const count = Math.max(signature.getParameters().length, at + 1);
      return elements
        .flatMap((element, index) => {
          /** @type {[ts.Type, ts.Type | undefined][]} */
          const pairs =
            checker.isTupleType(type) && fn.spreadPositional()
              ? [[element, k.paramAt(signature, at + index, call)]]
              : Array.from({ length: count - at }, (_, offset) => [element, k.paramAt(signature, at + offset, call)]);
          return pairs;
        })
        .flatMap(([from, to]) => (to === undefined ? [] : [[from, to]]));
    };
    // [P1] R90's exemption: the own `children` of a component (an unwritten destructured parameter).
    /** @param {import("eslint").Rule.Node} node */
    const ownChildren = (node) => {
      if (node.type !== "Identifier") {
        return false;
      }
      /** @type {import("eslint").Scope.Variable | undefined} */
      let variable;
      for (let scope = /** @type {import("eslint").Scope.Scope | null} */ (context.sourceCode.getScope(node)); scope !== null && variable === undefined; scope = scope.upper) {
        variable = scope.set.get(node.name);
      }
      const definition = variable?.defs.length === 1 ? variable.defs[0] : undefined;
      const component = definition?.node;
      const property = fieldOf(definition?.name, "parent");
      const key = fieldOf(property, "key");
      const params = fieldOf(component, "params");
      return (
        variable !== undefined &&
        definition?.type === "Parameter" &&
        !variable.references.some((reference) => reference.isWrite()) &&
        COMPONENT.test(
          kindOf(component) === "FunctionDeclaration"
            ? (nameOf(fieldOf(component, "id")) ?? "")
            : kindOf(fieldOf(component, "parent")) === "VariableDeclarator"
              ? (nameOf(fieldOf(fieldOf(component, "parent"), "id")) ?? "")
              : "",
        ) &&
        kindOf(property) === "Property" &&
        fieldOf(property, "computed") !== true &&
        (fieldOf(key, "name") ?? fieldOf(key, "value")) === "children" &&
        Array.isArray(params) &&
        /** @type {unknown} */ (params[0]) === fieldOf(property, "parent")
      );
    };
    // [P3] The reading of an exotic tag, and (R90g) of a component value: per union member, through a constraint, EVERY reading the member permits: a package `_result`, a package `type`, the call signatures' returns (all of them where it has
    // neither, the app-declared ones beside either), and `unknown` for a construct signature.
    /** @param {ts.Type} type @param {string} name */
    const pkgProp = (type, name) => {
      const property = checker.getPropertyOfType(type, name);
      return property !== undefined && declarationsOf(property).some(inPackage) ? property : undefined;
    };
    // The call signature a wrapper inherits: declared by React's `ExoticComponent` (a lazy's and a memo's alike), compared by its declaration node, never by a name.
    /** @param {ts.Signature} signature */
    const inherited = (signature) => {
      const parent = declarationOf(signature)?.parent;
      return parent !== undefined && k.react.exotic.includes(parent);
    };
    // Whether a type carries `ForwardRefExoticComponent`'s own member (`propTypes`, which `FunctionComponent` and the wrappers do not declare): a `forwardRef`'s type, by declaration.
    /** @param {ts.Type} member */
    const forwardRef = (member) => declarationsOf(checker.getPropertyOfType(member, "propTypes")).some((declaration) => k.react.forwarded.includes(declaration.parent));
    /** @param {ts.Type} type @param {Set<ts.Type>} [seen] @returns {ts.Type[]} */
    const tagReturns = (type, seen = new Set()) =>
      membersOf(type).flatMap((member) => {
        if (seen.has(member)) {
          return [];
        }
        seen.add(member);
        if (has(member, DEFERRED) && fn.deferredHolds()) {
          const constraint = checker.getBaseConstraintOfType(member);
          return constraint === undefined || constraint === member ? [checker.getUnknownType()] : tagReturns(constraint, seen);
        }
        const lazy = pkgProp(member, "_result");
        const inner = pkgProp(member, "type");
        const calls = member.getCallSignatures();
        // Every reading the member permits, not the first that matches (React dispatches on `typeof type === 'function'`, then `prototype.isReactComponent`, not on `$$typeof`): the package's `_result`, the package's
        // `type` (a wrapper with a call signature), EVERY call signature but the one the wrapper itself inherits (`ExoticComponent`'s `(props) => ReactNode`, found by its declaration: a merged value
        // `Object.assign(encodeURIComponent, memo(Page))` is read by its text-returning function too, an app's, a package's or the default lib's), and, for any construct signature, `unknown`. A wrapper that
        // carries a `forwardRef`'s type besides (`Lazy & ForwardRefExoticComponent`) shares that inherited signature and cannot be told from it: read as `unknown`, fail closed (a `forwardRef` is refused whatever its body).
        const wrapped = (lazy !== undefined && fn.tagLazy()) || (inner !== undefined && calls.length > 0 && fn.tagInner());
        /** @type {ts.Type[]} */
        const readings = [];
        if (lazy !== undefined && fn.tagLazy()) {
          for (const returned of tagReturns(typeOf(lazy), seen)) {
            readings.push(returned);
          }
        }
        if (inner !== undefined && calls.length > 0 && fn.tagInner()) {
          for (const returned of tagReturns(typeOf(inner), seen)) {
            readings.push(returned);
          }
        }
        for (const signature of calls) {
          if (!wrapped || !inherited(signature)) {
            readings.push(signature.getReturnType());
          }
        }
        if (wrapped && forwardRef(member)) {
          readings.push(checker.getUnknownType());
        }
        if (fn.classRead() && member.getConstructSignatures().length > 0) {
          readings.push(checker.getUnknownType());
        }
        return wrapped || readings.length > 0 ? readings : [checker.getUnknownType()]; // any, or a type with no reading: nothing read, so refused (a wrapper whose inner type is seen already reads nothing more)
      });
    // [R90g] What a component VALUE of `source` returns where the walk relates it to a component target, or `undefined` where the walk below reads it: a type with no call or
    // construct signature is no component value; a `Context` is exempt by type (as `exemptTag` exempts it at a tag; the walk below still reads its parameter, which at a target of `any` props is opaque and refused); an app function (every call signature app-declared, no package
    // `_result` or `type`, no construct signature) is read through its own signature. All the rest (a package's value, a lazy, a memo, a class, an exotic) is read by `tagReturns`.
    /** @param {ts.Type} source @returns {ts.Type[] | undefined} */
    const componentReturns = (source) => {
      const parts = membersOf(source);
      if (!parts.some((member) => member.getCallSignatures().length > 0 || member.getConstructSignatures().length > 0)) {
        return undefined;
      }
      const context = parts.every((member) => {
        const named = /** @type {ts.Symbol | undefined} */ (member.aliasSymbol ?? member.symbol);
        return named?.name === "Context" && declarationsOf(named).some(inPackage);
      });
      const calls = source.getCallSignatures();
      const own = calls.length > 0 && calls.every((signature) => !fn.signatureSkip(k, signature)) && pkgProp(source, "_result") === undefined && pkgProp(source, "type") === undefined && !(fn.classRead() && source.getConstructSignatures().length > 0);
      return context || own ? undefined : tagReturns(source);
    };
    // [P2] `.call/.apply/.bind`: the arguments read against the parameters of the receiver's signatures (a package receiver's too; overloads: every one).
    // `Function.prototype.call.call(f, this, ...a)` (the receiver is itself a `.call`/`.apply`; so is `.call.bind(f, this, ...a)`): `f` is the first argument and the rest is read as `f.call(this, ...a)`.
    /** @param {ts.Node} e @returns {{ kind: string, recv: ts.Node, args: readonly ts.Node[] } | null} */
    const binderOf = (e) => {
      if (!ts.isCallExpression(e)) {
        return null;
      }
      const callee = bare(e.expression);
      if (!(ts.isPropertyAccessExpression(callee) && ["call", "apply", "bind"].includes(callee.name.text))) {
        return null;
      }
      const inner = bare(callee.expression);
      const first = e.arguments[0];
      if (ts.isPropertyAccessExpression(inner) && ["call", "apply"].includes(inner.name.text) && first !== undefined) {
        return { kind: inner.name.text, recv: first, args: e.arguments.slice(1) };
      }
      return { kind: callee.name.text, recv: callee.expression, args: e.arguments };
    };
    /** @param {ts.Node} e @returns {[string, ts.Type, ts.Type] | null} */
    const viaBinder = (e) => {
      const binder = binderOf(e);
      if (binder === null) {
        return null;
      }
      for (const signature of checker.getTypeAtLocation(binder.recv).getCallSignatures()) {
        if (fn.signatureSkip(k, signature) && fn.binderSkip(k, signature)) {
          continue;
        }
        const param = (/** @type {number} */ index) => k.paramAt(signature, index);
        const pairs =
          binder.kind === "apply"
            ? binder.args.slice(1, 2).flatMap((applied) => fn.applyPairs(k, checker.getTypeAtLocation(applied), signature.getParameters().length, param))
            : binder.args.slice(1).map((applied, index) => /** @type {[ts.Type, ts.Type | undefined]} */ ([checker.getTypeAtLocation(applied), param(index)]));
        for (const [from, to] of pairs) {
          const found = to === undefined ? null : flow(from, to, 0, new Set());
          if (found !== null && to !== undefined) {
            return [found, to, from];
          }
        }
      }
      return null;
    };
    // [P2] A library mutator: `Object.assign(target, ...sources)` (called directly, or by `.call`/`.apply`) writes each source's properties into the TARGET
    // argument's type, which the literal argument alone (contextually typed by the unconstrained `U`) never reads: each source (the elements of a spread)
    // is read against the target's type.
    /** @param {readonly ts.Node[]} list @returns {{ t: ts.Type, spread: boolean }[]} */
    const argList = (list) => list.map((argument) => ({ t: checker.getTypeAtLocation(ts.isSpreadElement(argument) ? argument.expression : argument), spread: ts.isSpreadElement(argument) }));
    /** @param {{ t: ts.Type, spread: boolean }[]} list @returns {[string, ts.Type, ts.Type] | null} */
    const readAssign = (list) => {
      const target = list[0];
      if (list.length < 2 || target === undefined || target.spread) {
        return null;
      }
      const T = target.t;
      for (const { t, spread } of list.slice(1)) {
        if (spread && fn.assignSpread() && fn.assignSpreadClosed() && args(t) === undefined && holds(T)) {
          return [`${NOT_READ} (a spread of ${checker.typeToString(t)} into Object.assign)`, T, t]; // an iterable that is no array or tuple: its elements are not read, so refused
        }
        for (const source of spread ? (fn.assignSpread() ? (args(t) ?? []) : []) : [t]) {
          const found = flow(source, T, 0, new Set());
          if (found !== null) {
            return [found, T, source];
          }
        }
      }
      return null;
    };
    /** @param {ts.Node} e @returns {[string, ts.Type, ts.Type] | null} */
    const viaAssign = (e) => {
      if (!ts.isCallExpression(e)) {
        return null;
      }
      const declaration = /** @type {ts.Signature | undefined} */ (checker.getResolvedSignature(e))?.getDeclaration();
      if (declaration !== undefined && fn.mutator(k, declaration)) {
        return readAssign(argList(e.arguments));
      }
      const callee = bare(e.expression);
      if (!(ts.isPropertyAccessExpression(callee) && ["call", "apply"].includes(callee.name.text))) {
        return null;
      }
      if (
        !checker
          .getTypeAtLocation(callee.expression)
          .getCallSignatures()
          .some((signature) => {
            const declared = declarationOf(signature);
            return declared !== undefined && fn.mutator(k, declared);
          })
      ) {
        return null;
      }
      if (callee.name.text === "call") {
        return readAssign(argList(e.arguments.slice(1)));
      }
      const second = e.arguments[1];
      const applied = second === undefined ? undefined : bare(second);
      const type = applied === undefined ? undefined : checker.getTypeAtLocation(applied);
      return readAssign(
        applied !== undefined && ts.isArrayLiteralExpression(applied)
          ? argList(applied.elements)
          : type !== undefined && checker.isTupleType(type)
            ? checker.getTypeArguments(/** @type {ts.TypeReference} */ (type)).map((part) => ({ t: part, spread: false }))
            : [],
      );
    };
    // [P1] The sink: the type of `e` against its contextual type (a slot: read it; else walk).
    /** @param {ts.Node} e @param {import("eslint").Rule.Node} node @returns {[string, ts.Type, ts.Type] | null} */
    const sinkOf = (e, node) => {
      const type = checker.getTypeAtLocation(e);
      /** @param {string | null} found @param {ts.Type} contextual @returns {[string, ts.Type, ts.Type] | null} */
      const hit = (found, contextual) => (found === null ? null : [found, contextual, type]);
      const { parent: place } = k.place(e);
      if (ts.isSpreadElement(place) && (ts.isCallExpression(place.parent) || ts.isNewExpression(place.parent))) {
        for (const [source, parameter] of spreadPairs(e, place)) {
          const found = flow(source, parameter, 0, new Set());
          if (found !== null) {
            return [found, parameter, source];
          }
        }
        return null;
      }
      // No catch: an internal error is an ESLint crash, which fails the lint (closed); `getContextualType` and the declared-parameter reads do not
      // throw for a visited expression (probed over `src/` and every probe).
      const contextual = fn.contextOf(k, e);
      if (contextual === undefined) {
        return null;
      }
      if (fn.jsxSkip(k, e, contextual)) {
        return null;
      }
      if (k.slot(contextual)) {
        return ownChildren(node) ? null : hit(raw(type), contextual);
      }
      return has(type, OBJ | F.Union | F.Any | F.Unknown | DEFERRED) ? hit(flow(type, contextual, 0, new Set()), contextual) : null;
    };
    /** @type {Found[]} */
    const found = [];
    const visited = new Set();
    return {
      /** @param {import("eslint").Rule.Node} node */
      "*"(node) {
        const e = nodes.get(node);
        // Two ESTree nodes may share one TS node (a shorthand property's key and value).
        if (e?.parent === undefined || !fn.visits(node) || visited.has(e)) {
          return;
        }
        visited.add(e);
        if (fn.viaValue(k, e)) {
          found.push({ node, range: rangeOf(node), id: "value" });
        }
        const read = viaBinder(e) ?? viaAssign(e) ?? sinkOf(e, node);
        if (read !== null) {
          found.push({
            node,
            range: rangeOf(node),
            id: "sink",
            data: { what: `${ts.SyntaxKind[e.kind]} ${read[0]}`, type: checker.typeToString(read[2]).slice(0, 80), slot: checker.typeToString(read[1]).slice(0, 80) },
          });
        }
      },
      /** [P3] @param {import("eslint").Rule.Node} node */
      JSXOpeningElement(node) {
        const name = fieldOf(node, "name");
        const written = nameOf(name);
        if (kindOf(name) === "JSXIdentifier" && written !== null && /^[a-z]/u.test(written)) {
          return;
        }
        const tag = /** @type {ts.Node} */ (nodes.get(/** @type {object} */ (name)));
        const type = checker.getTypeAtLocation(tag);
        if (membersOf(type).some((member) => has(member, F.StringLike | F.Any | F.Unknown))) {
          context.report({ node, messageId: "tag", data: { what: "a tag of string, any or unknown type" } });
          return;
        }
        if (fn.exemptTag(k, tag)) {
          return;
        }
        for (const returned of tagReturns(type)) {
          const raws = raw(returned);
          if (raws !== null) {
            context.report({ node, messageId: "tag", data: { what: `${raws} returned by a component` } });
            return;
          }
        }
      },
      "Program:exit"() {
        for (const report of fn.innermost(found)) {
          context.report(report.id === "value" ? { node: report.node, messageId: "value" } : { node: report.node, messageId: "sink", data: report.data });
        }
      },
    };
  },
};

export const RULES = { "raw-flow": rawFlow };

export const flow = { rules: RULES };
