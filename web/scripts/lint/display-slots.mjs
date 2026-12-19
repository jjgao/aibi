// @ts-check
/**
 * R90g (D419, D429; owner 2b-1L3): what the display lint adds for the component slots, the pure definitions over the checker kit. A *component
 * target* is a type a component is handed to: a route's `Component`, `ErrorBoundary` or `HydrateFallback`, a `lazy`'s module record, a render
 * prop, a context's value of a component type. It is defined by what the target does, by type alone and never by the name of a member:
 *
 * - (i) a member of the type (after removing `null` and `undefined`) has a call signature whose return IS a slot (`k.slot` of the return's own
 *   type, the sink's own predicate, not the reachability walk `holds`): `ComponentType`, `FunctionComponent`, `ElementType`, a render prop's
 *   function type, a context's `ComponentType` value;
 * - (ii) a member has a construct signature whose instance type has a `render` member whose return is a slot (`ComponentClass<P>`).
 *
 * The narrow reading is the plan's decision (R90g plan, rounds 2 and 3): "a return that HOLDS a slot" or "any construct signature" moves six stated
 * residuals (S-bind/S2 and the r5 group: default-lib members, out of scope) and refuses ordinary classes (`customElements.define('w', W)`, an `Error`
 * subclass given to `new (...a: never[]) => Error`, a `Map` of constructors, `PromiseConstructorLike`).
 *
 * The call is `display-flow.mjs`'s (`FN.componentTarget`, replaceable by the mutant gate): where the walk relates a value (a function, a class, a lazy,
 * a memo, a `forwardRef`, an exotic type) to a component target, the value is read by the rule's one reader of a component value's returns,
 * `tagReturns`, which is not copied here. This module holds the definitions the tests also read.
 */
import { membersOf } from "./display-shared.mjs";

/** @typedef {import("./display-flow.mjs").Kit} Kit */
/** @typedef {import("typescript").Type} Type */

/**
 * What an instance's `render` returns: the return types of the call signatures of its `render` member (none for an instance with no `render`).
 * @param {Kit} k @param {Type} instance @returns {Type[]}
 */
const renderReturns = (k, instance) => {
  const render = k.checker.getPropertyOfType(instance, "render");
  return render === undefined
    ? []
    : k.checker
        .getTypeOfSymbol(render)
        .getCallSignatures()
        .map((signature) => signature.getReturnType());
};

/**
 * What a component target's members return, after removing `null` and `undefined`: each call signature's return, and, for a construct signature,
 * what its instance's `render` returns. Where the walk relates a component value to the target, these are the types it is read against.
 * @param {Kit} k @param {Type} type @returns {Type[]}
 */
export const targetReturns = (k, type) =>
  membersOf(k.checker.getNonNullableType(type)).flatMap((member) => [
    ...member.getCallSignatures().map((signature) => signature.getReturnType()),
    ...member.getConstructSignatures().flatMap((signature) => renderReturns(k, signature.getReturnType())),
  ]);

/**
 * Whether a type is a component target: some member has a call signature whose return is a slot (i), or a construct signature whose instance's
 * `render` returns a slot (ii).
 * @param {Kit} k @param {Type} type @returns {boolean}
 */
export const componentTarget = (k, type) => targetReturns(k, type).some((returned) => k.slot(returned));
