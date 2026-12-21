/**
 * What kills each mutant of the flow rule, and what survives and why (R90f's mutant gate; `display-flow-mutants.ts` says what a kill is).
 *
 * `KILLS` maps each of the 113 mutants that die to the probes (by `<group>/<id>`, each unique in the corpora, none RESIDUAL) that must
 * come to another verdict with the mutant on: `verdict` (`raw-flow` reports another number of times on the probe), or `pin` (the same number, the
 * probe's own pin fails: a *message-pin* kill, kept for the six expression rows whose flip moves the report to another node and for
 * `visit-pos-off:member-property`, which moves it to another column; each probe pins the kind of the node the report is AT, or its column). Every probe named must differ, not one of them: a probe that stops killing its mutant fails here.
 * Measured by running each of the 124 mutants over all 4,934 probes (the reference's `mut.mjs`, with the identity check first), then choosing two
 * verdict kills for each from the smallest hand-written groups.
 *
 * `SURVIVORS` are the 11 mutants no probe kills, each with its reason (a survivor is data on the corpus, a stated reason, not a proof; closing one is
 * a deliberate edit): a survivor that starts dying fails, an unlisted mutant that survives fails. (`param-exempt-from-only` is no survivor now: the
 * probe `r3-pins/pe3` kills it, round 4's m1.)
 *
 * The operator mutants the third review of #216 ran over the round-3 code (a first overload only, a first iterator property only, the package crossing removed, the alias guard's
 * conjunction weakened, the `out` edge taken into iterable targets) are not these 96 behaviours: their kill probes are the corpus's (`r5-reviewed`, `display-flow-derived.ts`), held by the
 * corpus's own verdicts, and this table is unchanged by them (124 mutants, 113 killed, 11 survivors).
 */

/** The probes a mutant must differ on. */
export interface Kill {
  readonly verdict?: readonly string[];
  readonly pin?: readonly string[];
}

export const KILLS: Readonly<Record<string, Kill>> = {
  "slot-nosymbol": { verdict: ["pins/SL1 {} is not a slot", "pins/SL2 Object is not a slot"] },
  "slot-noelement": { verdict: ["ctl88:specifiers/an import named at run time (another rule's)", "C-tags/C3 faked Context via Object.assign, tag"] },
  "slot-nostring": { verdict: ["r3-pins/p07 cloneElement props apart", "opk/Q01 a string into a ReactElement context"] },
  "slot-never": { verdict: ["r3-rows-ts/ROW TSTypeAssertion", "X-ctx/X1 routes through a context value attribute, built apart"] },
  "slot-always": { verdict: ["ctl88:specifiers/an import named at run time (another rule's)", "open-runtime3/RT open: a class field named children, in a direct call"] },
  "depth-16": { verdict: ["r3-depth/DE apply k15", "r3-depth/DE assign k15"] },
  "depth-33": { verdict: ["r3-depth/DE bind k16", "r3-depth/DE call k16"] },
  "depth-35": { verdict: ["r3-depth/DE apply k16", "r3-depth/DE assign k17"] },
  "depth-100": { verdict: ["r3-depth/DE apply k16", "r3-depth/DE apply k17"] },
  "steps-no-awaited": { verdict: ["opk/E07 array into a promise of an array", "opk/E08 a promise of an array into an array"] },
  "steps-no-element": { verdict: ["X-ctx/X1 routes through a context value attribute, built apart", "A-lazy-fn/H1 a fn returning a route table, apart"] },
  "steps-no-tuple": { verdict: ["pins/TP1 tuple built apart into a tuple of slots", "r3-depth/DE apply k16"] },
  "steps-no-yield": { verdict: ["N-lib/N1b Set<string> into Iterable<ReactNode>", "pins/IT1 iterator of a target that also holds a slot"] },
  "steps-no-arg": { verdict: ["r4-iterables/RV2 H2b WeakMap built apart", "r4-iterables/RV2 H4 IteratorResult value into the router"] },
  "steps-no-out": { verdict: ["r4-iterables/RV2 H6 structural getter over a Map", "r4-iterables/RV2 H6b Pick of a Map's get"] },
  "steps-no-index": { verdict: ["open29/O15 an index signature (ArrayLike of ReactNode)", "holes65/H57 Object.entries(...) of strings into a slot table"] },
  "steps-no-return": { verdict: ["A-lazy-fn/J3 attr fn returning object with raw", "A-lazy-fn/Z10c route.lazy fn form built apart, element raw"] },
  "steps-no-param": { verdict: ["r3-rows/ROW ArrowFunctionExpression", "r3-rows/ROW FunctionExpression"] },
  "steps-no-prop": { verdict: ["X-ctx/X1 routes through a context value attribute, built apart", "open-runtime3/RT open: a class field named children, in a direct call"] },
  "cannot-off": { verdict: ["failclosed/FC1 any into a route", "failclosed/FC2 unknown into a prop object"] },
  "cannot-unconstrained-ok": { verdict: ["failclosed/FC3 unconstrained T into a prop object", "failclosed/FC4 T[K] into a prop object"] },
  "cannot-deferred-always": { verdict: ["pins/DC1 deferred T with a useful constraint", "twins/CD deferred source control"] },
  "exempt-never": { verdict: ["opk-aug-ctx/A01 Context merged with an app member", "opk-aug-ctx/A02 Provider of it"] },
  "exempt-all": { verdict: ["opk-aug-class/A04 package class merged with an app interface", "opk-aug-prov/A03 Provider declared again by the app"] },
  "exempt-property-ok": { verdict: ["opk-aug-ctx/A01 Context merged with an app member", "X-ctx/X1 routes through a context value attribute, built apart"] },
  "exempt-no-context-type": { verdict: ["opk-aug-ctx/A01 Context merged with an app member", "opk-aug-ctx/A02 Provider of it"] },
  "exempt-by-type-name-any": { verdict: ["opk-aug-class/A04 package class merged with an app interface", "opk-aug-prov/A03 Provider declared again by the app"] },
  "value-off": {
    verdict: [
      "open-runtime3/RT open: a class field named children, in a direct call",
      "open-runtime3/RT open: a getter named children, in a direct call",
      // P2 at a component slot (R90g): an own-children function is refused by value whatever its body, which only `viaValue` reads (a clean body is no `tagReturns` refusal).
      "r90g-leaf:Component/Component fn raw own",
      "r90g-leaf:Component/Component fn clean own",
    ],
  },
  "value-callee-ok": { verdict: ["open-runtime3/RT open: a class field named children, in a direct call", "open-runtime3/RT open: a getter named children, in a direct call"] },
  "value-no-uppercase": { verdict: ["pins/P2c lower-case own-children fn by value, not a component", "holes65/H37 lower-case function component called directly with its own children"] },
  "innermost-off": { verdict: ["X-ctx/X2 same, value in place", "open-runtime3/RT open: a route's element built apart"] },
  "innermost-outer": { verdict: ["controls35/K27 lazy of a named own-children component via default", "r3-pins/f17 setter functional update"] },
  "property-skip-never": { verdict: ["X-ctx/X1 routes through a context value attribute, built apart", "ctl88:raw, components/a lazy component and a prop typed by what they return (an element)"] },
  "property-skip-always": { verdict: ["X-ctx/X1 routes through a context value attribute, built apart", "open-runtime3/RT open: a class field named children, in a direct call"] },
  "signature-skip-never": { verdict: ["X-ctx/X1 routes through a context value attribute, built apart", "open29/O19 a context typed ExoticComponent"] },
  "signature-skip-always": { verdict: ["A-lazy-fn/J3 attr fn returning object with raw", "A-lazy-fn/Z10c route.lazy fn form built apart, element raw"] },
  "jsx-skip-off": { verdict: ["J-jsx/J10 logical child", "J-jsx/J12 children as function to RP-like via children attr"] },
  "jsx-skip-all": { verdict: ["X-ctx/X1 routes through a context value attribute, built apart", "A-lazy-fn/J3 attr fn returning object with raw"] },
  "context-no-declared": { verdict: ["r3-rows/ROW AwaitExpression", "holes65/H01 generic helper, slot behind T extends ReactNode"] },
  "visit-pos-off:member-property": { pin: ["twins/VS member property by value"] },
  "visit-pos-off:under-a-type": { verdict: ["twins/VS member property by value", "twins/VS member tag name"] },
  "visit-pos-off:property-key": { verdict: ["X-ctx/X2 same, value in place", "open-runtime3/RT open: a route's element built apart"] },
  "visit-pos-off:import-export": { verdict: ["twins/VS import specifier"] },
  "visit-pos-off:binding": { verdict: ["open-runtime3/RT open: a getter named children, in a direct call", "W-L-N/W6 namespace member call"] },
  "visit-table:JSXMemberExpression=expression": { verdict: ["twins/VS member tag name"] },
  "visit-table:JSXIdentifier=expression": { verdict: ["ctl88:answers/a member named at run time, shown", "X-ctx/X1 routes through a context value attribute, built apart"] },
  "visit-table:TemplateElement=expression": { verdict: ["holes65/H44 tagged template span", "r3-pins/w11 tagged template ReactNode rest"] },
  "visit-table:Property=expression": { verdict: ["W-L-N/W7 destructured", "holes65/H38 Row called by member of an object"] },
  "visit-table:TSAsExpression=no": { verdict: ["r3-rows/ROW TSAsExpression", "holes65/H49 unknown laundering"] },
  "visit-table:SpreadElement=no": { verdict: ["r3-pins/f17 setter functional update"] },
  "visit-table:TSNonNullExpression=no": { verdict: ["spreads/SP Array.prototype.push tuple var non-null bad", "spreads/SP app mixed tuple var non-null bad"] },
  "visit-table:ArrowFunctionExpression=no": { verdict: ["r3-rows/ROW ArrowFunctionExpression", "r3-pins/f06 items.filter"] },
  "param-skip-pkg": { verdict: ["open29/O12 a state setter handed to then", "twins/TW array-apart [real]"] },
  "binder-skip-pkg": { verdict: ["twins/TW call [real]", "twins/TW router-call [real]"] },
  "gate-target-only": { verdict: ["twins/TW array-apart [app]", "twins/TW array-apart [real]"] },
  "gate-source-only": { verdict: ["X-ctx/X1 routes through a context value attribute, built apart", "open-runtime3/RT open: a class field named children, in a direct call"] },
  "mutator-off": { verdict: ["twins/MU assign array target", "twins/MU assign children"] },
  "mutator-any-lib-assign": { verdict: ["opk/P08 an assign of an app ObjectConstructor"] },
  "assign-spread-off": { verdict: ["twins/MU assign spread source", "r3-pins/u03 Object.assign target holding a slot, a spread of a Set (fails closed)"] },
  "apply-as-call": { verdict: ["twins/CD apply tuple positions", "opk/B15 a nested apply receiver that is not overloaded"] },
  "apply-tuple-as-array": { verdict: ["twins/CD apply tuple control", "rv-a2/RV p07 hydrateRoot.apply"] },
  "apply-array-off": { verdict: ["twins/CD apply array of rest", "opk/B14 a doubly parenthesised apply callee"] },
  "apply-first-only": { verdict: ["twins/CD apply tuple positions", "opk/B15 a nested apply receiver that is not overloaded"] },
  "rest-element-off": { verdict: ["r3-rows/ROW ArrayExpression", "twins/CD apply array of rest"] },
  "spread-positional-off": { verdict: ["twins/CD spread tuple control", "spreads/SP app mixed literal as const ok"] },
  "read-constraint-off": { verdict: ["r3-rows/ROW ThisExpression", "twins/CD deferred source"] },
  "tag-inner-off": { verdict: ["twins/CD memo of an element component", "r90g-leaf:Component/Component memo clean"] },
  "tag-lazy-off": {
    verdict: [
      "exo-E15-noBase/E15 interface Loop extends LazyExoticComponent<Loop>",
      "ctl88:raw, components/a lazy component and a prop typed by what they return (an element)",
      // At a component slot (R90g, plan 4.6): `tagReturns` of a lazy with a clean body, read at the route's `Component`.
      "r90g-leaf:Component/Component lazy clean",
    ],
  },
  "deep-open-off": { verdict: ["r3-pins/d35 call", "r3-pins/d35 plain"] },
  "param-exempt-off": { verdict: ["twins/TW apply [app]", "twins/TW ok-call-el [app]"] },
  "deferred-holds-off": { verdict: ["r3-pins/k06d put's body returns any as T extends RouteObject", "r3-pins/k09 any into generic body"] },
  "declared-constraint-off": { verdict: ["r3-rows/ROW AwaitExpression", "holes65/H01 generic helper, slot behind T extends ReactNode"] },
  "yield-holds-off": { verdict: ["r4-iterables/RV2 K00b an intersection target, the slot in the second iterable"] },
  "args-hold-off": { verdict: ["r4-iterables/RV2 H2 WeakMap get into the router", "r4-iterables/RV2 H5 WeakRef deref into the router"] },
  "async-yields-off": { verdict: ["r4-iterables/RV2 H1 AsyncIterable of a generator, for await into the router", "r4-iterables/RV2 H1d AsyncIterable<ReactNode> of text, for await into a render"] },
  "noinfer-read-off": { verdict: ["r4-iterables/RV2 NI NoInfer<RouteObject> given a route that holds a text", "r4-generics/GN NoInfer"] },
  "assign-spread-open": { verdict: ["r3-pins/u03 Object.assign target holding a slot, a spread of a Set (fails closed)", "r3-pins/u03b the same with a clean source (still refused: nothing is read)"] },
  "target-off": { verdict: ["r90g-leaf:Component/Component class raw", "r90g-leaf:Component/Component fc clean"] },
  "target-always": { verdict: ["r90g-named/a package function that returns any, given where an element is returned", "r90g-named/a package function that returns any, assigned where an element is returned"] },
  "target-call-only": { verdict: ["r90g-leaf:Component/Component component-class raw", "r90g-leaf:Component/Component component-class clean"] },
  "target-construct-only": { verdict: ["r90g-leaf:render prop/render prop pkg String", "r90g-leaf:render prop/render prop fc clean"] },
  "class-read-off": { verdict: ["r90g-leaf:Component/Component class-function clean", "r90g-named/a class merged with a function, as a tag"] },
  "component-read-off": { verdict: ["r90g-leaf:Component/Component class raw", "r90g-leaf:Component/Component fc clean"] },
  "param-exempt-from-only": { verdict: ["r3-pins/pe3 method parameter holding a slot"] },
  "value-definition": { verdict: ["opk/O01 arrow component, own children", "opk/O02 function expression component, own children"] },
  "row:ArrayExpression": { verdict: ["r3-rows/ROW ArrayExpression"] },
  "row:ArrowFunctionExpression": { verdict: ["r3-rows/ROW ArrowFunctionExpression"] },
  "row:AssignmentExpression": { verdict: ["r3-rows/ROW AssignmentExpression"] },
  "row:AwaitExpression": { verdict: ["r3-rows/ROW AwaitExpression"] },
  "row:BinaryExpression": { verdict: ["r3-rows/ROW BinaryExpression"] },
  "row:CallExpression": { verdict: ["r3-rows/ROW CallExpression"] },
  "row:ClassExpression": { verdict: ["r3-rows/ROW ClassExpression"] },
  "row:ConditionalExpression": { pin: ["r3-rows/ROW ConditionalExpression"] },
  "row:FunctionExpression": { verdict: ["r3-rows/ROW FunctionExpression"] },
  "row:Identifier": { pin: ["r3-rows/ROW Identifier"] },
  "row:LogicalExpression": { pin: ["r3-rows/ROW LogicalExpression"] },
  "row:MemberExpression": { verdict: ["r3-rows/ROW MemberExpression"] },
  "row:MetaProperty": { verdict: ["r3-rows/ROW MetaProperty"] },
  "row:NewExpression": { verdict: ["r3-rows/ROW NewExpression"] },
  "row:ObjectExpression": { verdict: ["r3-rows/ROW ObjectExpression"] },
  "row:SequenceExpression": { pin: ["r3-rows/ROW SequenceExpression"] },
  "row:TaggedTemplateExpression": { verdict: ["r3-rows/ROW TaggedTemplateExpression"] },
  "row:TemplateLiteral": { verdict: ["r3-rows/ROW TemplateLiteral"] },
  "row:ThisExpression": { verdict: ["r3-rows/ROW ThisExpression"] },
  "row:UnaryExpression": { verdict: ["r3-rows/ROW UnaryExpression"] },
  "row:UpdateExpression": { verdict: ["r3-rows/ROW UpdateExpression"] },
  "row:YieldExpression": { verdict: ["r3-rows/ROW YieldExpression"] },
  "row:SpreadElement": { pin: ["r3-rows/ROW SpreadElement"] },
  "row:TSAsExpression": { verdict: ["r3-rows/ROW TSAsExpression"] },
  "row:TSInstantiationExpression": { verdict: ["r3-rows/ROW TSInstantiationExpression"] },
  "row:TSNonNullExpression": { pin: ["r3-rows/ROW TSNonNullExpression"] },
  "row:TSSatisfiesExpression": { verdict: ["r3-rows/ROW TSSatisfiesExpression"] },
  "row:TSTypeAssertion": { verdict: ["r3-rows-ts/ROW TSTypeAssertion"] },
};

/** The mutants no probe kills, each with the reason it changes nothing the rule can say. */
export const SURVIVORS: Readonly<Record<string, string>> = {
  "slot-anyok": "a union with any or unknown collapses to it, and getNonNullableType(unknown) is `{}`, to which a symbol is assignable, so the symbol clause refuses the type as a slot anyway",
  "slot-keepnull": "null and undefined are assignable to none of string, ReactElement or symbol, so a type that keeps them is a slot only if its other members are",
  "property-skip-pkg-only": "identical to the rule: the default lib lives under node_modules/typescript/lib, so the `isSourceFileDefaultLibrary` disjunct the reference had was dead (round 4, m7) and is deleted; `k.lib` is `inPackage` and this mutant is the rule",
  "visit-pos-off:label": "no label has a contextual type on any instance of the corpora (the reference's count of the position, `poscount.json`: none of its nodes has one), so the sink returns at it whether or not the position is excluded",
  "visit-pos-off:meta-property": "no `new.target` or `import.meta` in the position has a contextual type on any instance of the corpora (`poscount.json`: none), so the sink returns at it whether or not the position is excluded",
  "visit-pos-off:object-member": "no object member (a getter, a method, a spread member) in the position has a contextual type on any instance of the corpora (`poscount.json`: none), so the sink returns at it whether or not the position is excluded",
  "visit-pos-off:jsx-attribute-value": "an attribute value of a slot type is R90's and `jsxSkip` skips it already: the position is excluded twice (`poscount.json`: 297 nodes with a slot context, all skipped by `jsxSkip`)",
  "visit-table:JSXElement=no": "the type of a JSX element is the package's JSX.Element, which carries no raw text; its children and attributes are read as their own nodes",
  "visit-table:ChainExpression=no": "`a?.b` is a ChainExpression over a MemberExpression: one TypeScript node behind both ESTree nodes, which the member row reads",
  "visit-table:JSXOpeningElement=expression": "an opening element's type is JSX.Element: no raw text flows through it",
  "visit-table:TSTypeReference=expression": "a type reference is under a type, which `under-a-type` excludes whatever the table says",
};
