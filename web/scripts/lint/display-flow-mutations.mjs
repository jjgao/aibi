// @ts-check
/**
 * The mutants of `display/raw-flow` (R90f): each replaces ONE entry of `FN` (`display-flow.mjs`'s table of replaceable behaviours) by a
 * one-line variant, named by the rule's `mutate` option. `tests/gates/display-flow-mutants-1.test.ts` to `-6.test.ts` run the rule with each (one test for each mutant, in six shards) and hold that
 * the corpora kill it, but for the survivors below, each with the argument that it changes nothing the rule can say (a survivor is data on the
 * corpus, a stated reason, not a proof: closing one is a deliberate edit). 96 mutants: 85 killed, 11 survive.
 *
 * `ROW_MUTATIONS` flips every row of `NODE_TABLE` (expression to not, not to expression): the gate runs the 28 flips of the expression rows that
 * their own probe kills (`row:<kind>`); the seven expression rows with no probe are stated with their reasons (`ROW_REASONS`), and the 133 flips of a row that
 * is no expression belong to an operator pass over the rule, which is not the gate's.
 */
import ts from "typescript";

import { declarationsOf, fieldOf, inPackage, membersOf } from "./display-shared.mjs";
import { NODE_TABLE, POSITIONS, visits } from "./display-visit.mjs";

/** @typedef {import("./display-flow.mjs").Behaviours} Behaviours */
/** @typedef {import("./display-flow.mjs").Kit} Kit */

const F = ts.TypeFlags;

/** @param {ts.Type} type @param {number} flags */
const has = (type, flags) => (type.flags & flags) !== 0;

/** @param {{ anyOk?: boolean, keepNull?: boolean, noString?: boolean, noElement?: boolean, noSymbol?: boolean }} opts @returns {(k: Kit, type: ts.Type) => boolean} */
const slotWith = (opts) => (k, type) => {
  if (opts.anyOk !== true && membersOf(type).some((member) => has(member, F.Any | F.Unknown))) {
    return false;
  }
  const slot = opts.keepNull === true ? type : k.checker.getNonNullableType(type);
  const assignable = (/** @type {ts.Type} */ from) => k.checker.isTypeAssignableTo(from, slot);
  return !has(slot, F.Never) && (opts.noString === true || assignable(k.checker.getStringType())) && (opts.noElement === true || assignable(k.react.element)) && (opts.noSymbol === true || !assignable(k.checker.getESSymbolType()));
};

/** @param {string} kind @returns {Partial<Behaviours>} */
const steps = (kind) => ({ stepsInto: (_k, other) => other !== kind });

/** A symbol's alias resolved. @param {Kit} k @param {ts.Node} tag */
const symbolOfTag = (k, tag) => {
  let symbol = k.checker.getSymbolAtLocation(tag);
  if (symbol !== undefined && (symbol.flags & ts.SymbolFlags.Alias) !== 0) {
    symbol = k.checker.getAliasedSymbol(symbol);
  }
  return symbol;
};

/** `ownChildrenComponent` of `display-flow.mjs`, as the mutant `value-definition` reads it (a copy: that module imports this one). @param {ts.Node | undefined} declaration */
const ownChildrenComponentOf = (declaration) => {
  if (declaration === undefined || !(ts.isFunctionDeclaration(declaration) || ts.isArrowFunction(declaration) || ts.isFunctionExpression(declaration))) {
    return false;
  }
  const own = declaration.parent;
  const name = ts.isFunctionDeclaration(declaration) ? declaration.name?.text : ts.isVariableDeclaration(own) && ts.isIdentifier(own.name) ? own.name.text : undefined;
  const first = declaration.parameters[0]?.name;
  return (
    /^[A-Z]/u.test(name ?? "") &&
    first !== undefined &&
    ts.isObjectBindingPattern(first) &&
    first.elements.some((element) => element.dotDotDotToken === undefined && fieldOf(element.propertyName ?? element.name, "text") === "children")
  );
};

/** @param {ts.Signature} signature @returns {ts.SignatureDeclaration | undefined} */
const declarationOf = (signature) => /** @type {ts.SignatureDeclaration | undefined} */ (signature.getDeclaration());

/** @type {Readonly<Record<string, Partial<Behaviours>>>} */
export const MUTATIONS = {
  // slotOf (P1)
  "slot-nosymbol": { slotOf: slotWith({ noSymbol: true }) },
  "slot-noelement": { slotOf: slotWith({ noElement: true }) },
  "slot-nostring": { slotOf: slotWith({ noString: true }) },
  // SURVIVES (equivalent): a union with any/unknown collapses to it; getNonNullableType(unknown) is `{}`, and a symbol is assignable to `{}`, so the symbol clause refuses it anyway.
  "slot-anyok": { slotOf: slotWith({ anyOk: true }) },
  // SURVIVES (equivalent): null and undefined are assignable to none of string, ReactElement or symbol, so a type that keeps them is a slot only if its other members are.
  "slot-keepnull": { slotOf: slotWith({ keepNull: true }) },
  "slot-never": { slotOf: () => false },
  "slot-always": { slotOf: () => true },
  // depthLimit (P4)
  "depth-16": { depthLimit: () => 16 },
  "depth-33": { depthLimit: () => 33 },
  "depth-35": { depthLimit: () => 35 },
  "depth-100": { depthLimit: () => 100 },
  // stepsInto (P4)
  "steps-no-awaited": steps("awaited"),
  "steps-no-element": steps("element"),
  "steps-no-tuple": steps("tuple"),
  "steps-no-yield": steps("yield"),
  "steps-no-arg": steps("arg"),
  "steps-no-out": steps("out"),
  "steps-no-index": steps("index"),
  "steps-no-return": steps("return"),
  "steps-no-param": steps("param"),
  "steps-no-prop": steps("prop"),
  // cannotRelate (P4)
  "cannot-off": { cannotRelate: () => false },
  "cannot-unconstrained-ok": { cannotRelate: (_k, member) => has(member, F.Any | F.Unknown) },
  "cannot-deferred-always": { cannotRelate: (_k, member) => has(member, F.Any | F.Unknown | F.TypeParameter | F.IndexedAccess | F.Conditional | F.Substitution | F.Index) },
  // exemptTag (P3)
  "exempt-never": { exemptTag: () => false },
  "exempt-all": { exemptTag: () => true },
  "exempt-property-ok": {
    exemptTag: (k, tag) => {
      const symbol = symbolOfTag(k, tag);
      return symbol !== undefined && declarationsOf(symbol).length > 0 && declarationsOf(symbol).every(inPackage);
    },
  },
  "exempt-no-context-type": {
    exemptTag: (k, tag) => {
      const symbol = symbolOfTag(k, tag);
      return (
        symbol !== undefined &&
        declarationsOf(symbol).length > 0 &&
        declarationsOf(symbol).every(inPackage) &&
        (symbol.flags & (ts.SymbolFlags.Variable | ts.SymbolFlags.Function | ts.SymbolFlags.Class)) !== 0 &&
        (symbol.flags & ts.SymbolFlags.Property) === 0
      );
    },
  },
  "exempt-by-type-name-any": {
    exemptTag: (k, tag) =>
      membersOf(k.checker.getTypeAtLocation(tag)).every((member) => {
        const named = /** @type {ts.Symbol | undefined} */ (member.aliasSymbol ?? member.symbol);
        return named !== undefined && declarationsOf(named).some(inPackage);
      }),
  },
  // viaValue (P2)
  "value-off": { viaValue: () => false },
  "value-callee-ok": {
    viaValue: (k, e) =>
      !(ts.isCallExpression(e.parent) && e.parent.expression === e) &&
      membersOf(k.checker.getTypeAtLocation(e)).some((member) =>
        member.getCallSignatures().some((signature) => {
          const d = declarationOf(signature);
          const first = d?.parameters[0];
          return (
            d !== undefined &&
            declarationsOf(k.checker.getSymbolAtLocation(e)).length >= 0 &&
            /^[A-Z]/u.test(ts.isFunctionDeclaration(d) ? (d.name?.text ?? "") : ts.isVariableDeclaration(d.parent) ? d.parent.name.getText() : "") &&
            first !== undefined &&
            ts.isObjectBindingPattern(first.name) &&
            first.name.elements.some((element) => fieldOf(element.propertyName ?? element.name, "text") === "children")
          );
        }),
      ),
  },
  "value-no-uppercase": {
    viaValue: (k, e) =>
      membersOf(k.checker.getTypeAtLocation(e)).some((member) =>
        member.getCallSignatures().some((signature) => {
          const d = declarationOf(signature);
          const first = d?.parameters[0];
          return (
            d !== undefined &&
            first !== undefined &&
            ts.isObjectBindingPattern(first.name) &&
            first.name.elements.some((element) => fieldOf(element.propertyName ?? element.name, "text") === "children") &&
            (ts.isFunctionDeclaration(d) || ts.isArrowFunction(d) || ts.isFunctionExpression(d))
          );
        }),
      ),
  },
  // innermost (P1)
  "innermost-off": { innermost: (found) => found },
  "innermost-outer": {
    innermost: (found) =>
      found.filter(
        (report) => !found.some((other) => other !== report && other.range[0] <= report.range[0] && other.range[1] >= report.range[1] && (other.range[0] !== report.range[0] || other.range[1] !== report.range[1])),
      ),
  },
  // propertySkip / signatureSkip (P4)
  "property-skip-never": { propertySkip: () => false },
  "property-skip-always": { propertySkip: () => true },
  // SURVIVES (identical to the rule): the default lib lives under node_modules/typescript/lib, so the `isSourceFileDefaultLibrary` disjunct `k.lib` once had was dead (plan, round 4, m7) and
  // is deleted: `k.lib` is `inPackage`, and this mutant is the rule. It stays so that the table's count and the shards' names do not change.
  "property-skip-pkg-only": { propertySkip: (_k, property) => declarationsOf(property).length > 0 && declarationsOf(property).every(inPackage) },
  "signature-skip-never": { signatureSkip: () => false },
  "signature-skip-always": { signatureSkip: () => true },
  // jsxSkip / contextOf
  "jsx-skip-off": { jsxSkip: () => false },
  "jsx-skip-all": { jsxSkip: (_k, e) => e.parent.kind === ts.SyntaxKind.JsxExpression || ts.isJsxAttribute(e.parent) },
  "context-no-declared": { contextOf: (k, e) => k.checker.getContextualType(/** @type {ts.Expression} */ (e)) },
  // The visit set (`display-visit.mjs`): each named position exclusion off, and some rows of the table flipped.
  // SURVIVE, each with its argument (`poscount.json`: the positions have no contextual type, or `jsxSkip` already skips them):
  //   visit-pos-off:label, visit-pos-off:meta-property, visit-pos-off:object-member, visit-pos-off:jsx-attribute-value;
  //   visit-table:JSXElement=no (the type JSX.Element carries no raw text), visit-table:ChainExpression=no (the same TS node as its member),
  //   visit-table:JSXOpeningElement=expression (its type is JSX.Element) and visit-table:TSTypeReference=expression (under a type, which `under-a-type` excludes).
  ...Object.fromEntries(Object.keys(POSITIONS).map((name) => [`visit-pos-off:${name}`, { visits: (/** @type {unknown} */ node) => visits(node, Object.keys(POSITIONS).filter((other) => other !== name)) }])),
  ...Object.fromEntries(
    [
      ["JSXMemberExpression", "expression"],
      ["JSXIdentifier", "expression"],
      ["JSXOpeningElement", "expression"],
      ["TemplateElement", "expression"],
      ["Property", "expression"],
      ["TSTypeReference", "expression"],
      ["TSAsExpression", "no"],
      ["SpreadElement", "no"],
      ["ChainExpression", "no"],
      ["JSXElement", "no"],
      ["TSNonNullExpression", "no"],
      ["ArrowFunctionExpression", "no"],
    ].map(([row, value]) => [`visit-table:${String(row)}=${String(value)}`, { visits: (/** @type {unknown} */ node) => visits(node, undefined, { ...NODE_TABLE, [String(row)]: String(value) }) }]),
  ),
  // The package signatures' parameters, the gate, `Object.assign`.
  "param-skip-pkg": { paramSkip: () => true },
  "binder-skip-pkg": { binderSkip: () => true },
  "gate-target-only": { gate: (inTarget) => inTarget },
  "gate-source-only": { gate: (_inTarget, inSource) => inSource },
  "mutator-off": { mutator: () => false },
  "mutator-any-lib-assign": { mutator: (_k, declaration) => /** @type {ts.NamedDeclaration} */ (declaration).name?.getText() === "assign" },
  "assign-spread-off": { assignSpread: () => false },
  // The behaviours the first review found unmutated, and their neighbours.
  "apply-as-call": { applyPairs: (_k, type, _count, param) => [[type, param(0)]] },
  "apply-tuple-as-array": {
    applyPairs: (k, type, count, param) => {
      const elements = k.args(type);
      return elements === undefined ? [[type, param(0)]] : Array.from({ length: Math.max(count, 1) }, (_, index) => [/** @type {ts.Type} */ (elements[0]), param(index)]);
    },
  },
  "apply-array-off": {
    applyPairs: (k, type, _count, param) => {
      const elements = k.args(type);
      return elements !== undefined && k.checker.isTupleType(type) ? elements.map((element, index) => [element, param(index)]) : [];
    },
  },
  "apply-first-only": {
    applyPairs: (k, type, _count, param) => {
      const elements = k.args(type);
      return elements === undefined ? [[type, param(0)]] : [[/** @type {ts.Type} */ (elements[0]), param(0)]];
    },
  },
  "rest-element-off": { restElement: () => false },
  "spread-positional-off": { spreadPositional: () => false },
  "read-constraint-off": { readConstraint: () => false },
  "tag-inner-off": { tagInner: () => false },
  "tag-lazy-off": { tagLazy: () => false },
  // The behaviours the operator pass found unmutated.
  "deep-open-off": { deepOpen: () => false }, // `holds` runs out of depth: a slot may lie beyond
  "param-exempt-off": { paramExempt: () => false },
  "deferred-holds-off": { deferredHolds: () => false },
  "yield-holds-off": { yieldHolds: () => false },
  "args-hold-off": { argsHold: () => false },
  "async-yields-off": { asyncYields: () => false },
  "noinfer-read-off": { noInferRead: () => false },
  "declared-constraint-off": { declaredConstraint: () => false },
  "assign-spread-open": { assignSpreadClosed: () => false },
  // KILLED (round 4, m1): a reversed parameter flow whose `from` is a slot and `to` holds one without being one (`m(x: ReactNode | { a: ReactNode })` given `m(x: { a: ReactNode })`).
  "param-exempt-from-only": { paramExempt: (k, from) => k.slot(from) },
  // R90g: a component value handed to a component target (`display-slots.mjs`, `edges`'s branch). The predicate off and always, each of its two clauses alone, and the
  // `tagReturns` read at the target off (the value is then read by the signature loop, as before R90g). The own-children read (P2) is the existing `viaValue` seam (`value-off`).
  "target-off": { componentTarget: () => false },
  "target-always": { componentTarget: () => true },
  "target-call-only": { componentTarget: (k, type) => membersOf(k.checker.getNonNullableType(type)).some((member) => member.getCallSignatures().some((signature) => k.slot(signature.getReturnType()))) },
  "target-construct-only": {
    componentTarget: (k, type) =>
      membersOf(k.checker.getNonNullableType(type)).some((member) =>
        member.getConstructSignatures().some((signature) => {
          const render = k.checker.getPropertyOfType(signature.getReturnType(), "render");
          return render !== undefined && k.checker.getTypeOfSymbol(render).getCallSignatures().some((call) => k.slot(call.getReturnType()));
        }),
      ),
  },
  "component-read-off": { componentRead: () => false },
  "class-read-off": { classRead: () => false },
  // The arrow that IS the definition is a use.
  "value-definition": { viaValue: (k, e) => membersOf(k.checker.getTypeAtLocation(e)).some((member) => member.getCallSignatures().some((signature) => ownChildrenComponentOf(declarationOf(signature)))) },
};

/** EVERY row of `NODE_TABLE` flipped (expression to not, not to expression): the per-row test runs them, apart from the shards of `MUTATIONS`.
 * @type {Readonly<Record<string, Partial<Behaviours>>>} */
export const ROW_MUTATIONS = Object.fromEntries(
  Object.keys(NODE_TABLE).map((row) => [`row:${row}`, { visits: (/** @type {unknown} */ node) => visits(node, undefined, { ...NODE_TABLE, [row]: NODE_TABLE[row] === "expression" ? "not an expression (mutant)" : "expression" }) }]),
);
