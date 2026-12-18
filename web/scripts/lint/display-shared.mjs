// @ts-check
/**
 * What the display lint's rules share (D429, R90f): the brands, the walk of what a type holds (`rawIn`),
 * the readers of ESTree nodes and of the checker's symbols those need, and the name a function is given
 * as a component. Moved verbatim from `display.mjs`, which imports and re-exports the names it exported
 * before; this module imports nothing from it (no cycle).
 */
import ts from "typescript";

// ---------------------------------------------------------------------------------------------
// The brands.

/** The brands a value may carry to a render position (R90): each matched by the declaration of its
 * `unique symbol`, in its file, so that a brand of the same name declared elsewhere is no brand. */
export const BRANDS = [
  {
    type: "DatasetId",
    brand: "datasetBrand",
    file: "src/api/text.tsx",
    reason: "A dataset's id, of the generated grammar (`idOf`, `idOfAddress`, D428): its characters are bounded, so it is shown raw by design.",
  },
  {
    type: "Typed",
    brand: "typedBrand",
    file: "src/layout/Field.tsx",
    reason: "What the person typed into a field (`Field`'s mint, D428): an `<input>`'s value, their own text.",
  },
  {
    type: "ColumnId",
    brand: "columnBrand",
    file: "src/api/text.tsx",
    reason: "A column's id, of the generated grammar (`columnOf`, `columnOfAddress`, D428, D443): its characters are bounded, so it is shown raw by design.",
  },
  { type: "Key", brand: "keyBrand", file: "src/layout/key.ts", reason: "An index (`keyOf`, D428): an element's `key` and an `<option>`'s value, a whole number the page made." },
];

// ---------------------------------------------------------------------------------------------
// Reading ESTree nodes without trusting their shape.

/** @param {unknown} value @returns {value is Record<string, unknown>} */
export const isRecord = (value) => typeof value === "object" && value !== null;

/** @param {unknown} node @returns {string} */
export const kindOf = (node) => String(fieldOf(node, "type"));

/** @param {unknown} node @param {string} key @returns {unknown} */
export const fieldOf = (node, key) => (isRecord(node) ? node[key] : undefined);

/** An empty list, for a list field a well-formed tree always has. @type {readonly never[]} */
export const NONE = Object.freeze([]);

/** @param {unknown} node @returns {string | null} */
export const nameOf = (node) => {
  const name = fieldOf(node, "name");
  return typeof name === "string" ? name : null;
};

// ---------------------------------------------------------------------------------------------
// Reading the checker's symbols and types.

/** Whether a declaration is in a package (`node_modules`). @param {ts.Node} declaration */
export const inPackage = (declaration) => /[\\/]node_modules[\\/]/u.test(declaration.getSourceFile().fileName);

/** A symbol's declarations (none for a symbol the checker makes up). @param {ts.Symbol | undefined} symbol @returns {readonly ts.Declaration[]} */
export const declarationsOf = (symbol) => symbol?.declarations ?? NONE;

/** The first result of `find` over `items` that is not `null`. @template T @param {readonly T[]} items @param {(item: T) => string | null} find @returns {string | null} */
export function firstOf(items, find) {
  for (const item of items) {
    const found = find(item);
    if (found !== null) {
      return found;
    }
  }
  return null;
}

/** A union's members, or the type alone. @param {ts.Type} type @returns {readonly ts.Type[]} */
export const membersOf = (type) => (type.isUnion() ? type.types : [type]);

// ---------------------------------------------------------------------------------------------
// R90: what a type holds.

/** The brands of `BRANDS` an object type carries, by the declaration of its `unique symbol`.
 * @param {ts.TypeChecker} checker @param {ts.Type} type @returns {string[]} */
export function brandsOf(checker, type) {
  return type.getProperties().flatMap((property) =>
    declarationsOf(property).flatMap((declaration) => {
      const name = /** @type {{ name?: ts.Node }} */ (declaration).name;
      const symbol = name !== undefined && ts.isComputedPropertyName(name) ? checker.getSymbolAtLocation(name.expression) : undefined;
      return declarationsOf(symbol).flatMap((held) => {
        const file = held.getSourceFile().fileName.replaceAll("\\", "/");
        return BRANDS.filter(({ brand, file: own }) => ts.isVariableDeclaration(held) && held.name.getText() === brand && file.endsWith(`/${own}`) && !inPackage(held)).map(({ type: branded }) => branded);
      });
    }),
  );
}

/** The types an iterable yields (its iterator's `next` results that are not `done: true`), or
 * `undefined` if the type has no `[Symbol.iterator]`; a part that cannot be read is `any`. With `asynchronous`, an async iterable's
 * (`[Symbol.asyncIterator]`, whose `next` gives a promise of the result) are read too: R90f's walk reads both, R90 only the synchronous.
 * @param {ts.TypeChecker} checker @param {ts.Type} type @param {boolean} [asynchronous] @returns {ts.Type[] | undefined} */
export function yieldedBy(checker, type, asynchronous = false) {
  const prefixes = asynchronous ? ["__@iterator@", "__@asyncIterator@"] : ["__@iterator@"];
  const iterators = type.getProperties().filter((property) => prefixes.some((prefix) => String(property.escapedName).startsWith(prefix)));
  if (iterators.length === 0) {
    return undefined;
  }
  return iterators.flatMap((iterator) => {
    const awaiting = String(iterator.escapedName).startsWith("__@asyncIterator@");
    const signatures = checker.getTypeOfSymbol(iterator).getCallSignatures();
    if (signatures.length === 0) {
      return [checker.getAnyType()];
    }
    return signatures.flatMap((signature) => {
      const next = signature.getReturnType().getProperty("next");
      const steps = next === undefined ? [] : checker.getTypeOfSymbol(next).getCallSignatures();
      if (steps.length === 0) {
        return [checker.getAnyType()];
      }
      return steps.flatMap((step) =>
        membersOf(awaiting ? /** @type {ts.Type} */ (checker.getAwaitedType(step.getReturnType())) : step.getReturnType()).flatMap((member) => {
          const done = member.getProperty("done");
          const value = member.getProperty("value");
          if (done !== undefined && checker.typeToString(checker.getTypeOfSymbol(done)) === "true") {
            return [];
          }
          return [value === undefined ? checker.getAnyType() : checker.getTypeOfSymbol(value)];
        }),
      );
    });
  });
}

export const LITERAL_FLAGS =
  ts.TypeFlags.StringLiteral |
  ts.TypeFlags.NumberLiteral |
  ts.TypeFlags.BigIntLiteral |
  ts.TypeFlags.BooleanLiteral |
  ts.TypeFlags.EnumLiteral |
  ts.TypeFlags.Null |
  ts.TypeFlags.Undefined |
  ts.TypeFlags.Void |
  ts.TypeFlags.Never;

export const DEFERRED_FLAGS = ts.TypeFlags.TypeParameter | ts.TypeFlags.IndexedAccess | ts.TypeFlags.Conditional | ts.TypeFlags.Substitution | ts.TypeFlags.Index;

/** A deferred type's constraint, if it has one of its own. @param {ts.TypeChecker} checker @param {ts.Type} type @returns {ts.Type | undefined} */
export const constraintOf = (checker, type) => {
  const constraint = checker.getBaseConstraintOfType(type);
  return constraint === type ? undefined : constraint;
};

/** What a type holds that may not reach a render position raw (R90), in words, or `null`: a
 * non-literal `string`, `number` or `bigint` anywhere in it, `any`, `unknown`, or a type it cannot
 * read. A value of one of `brands` is allowed.
 * @param {ts.TypeChecker} checker @param {ts.Type} type @param {readonly string[]} brands
 * @param {Set<ts.Type>} [seen] @param {number} [depth] @returns {string | null} */
export function rawIn(checker, type, brands, seen = new Set(), depth = 0) {
  if (depth > 16) {
    return "a type too deep to read";
  }
  if (seen.has(type)) {
    return null;
  }
  seen.add(type);
  const flags = type.flags;
  const inner = (/** @type {ts.Type} */ part) => rawIn(checker, part, brands, seen, depth + 1);
  if ((flags & ts.TypeFlags.Any) !== 0) {
    return "any";
  }
  if ((flags & ts.TypeFlags.Unknown) !== 0) {
    return "unknown";
  }
  if (type.isUnion()) {
    return firstOf(type.types, inner);
  }
  if (type.isIntersection()) {
    return type.types.some((member) => brandsOf(checker, member).some((brand) => brands.includes(brand))) ? null : firstOf(type.types, inner);
  }
  if ((flags & LITERAL_FLAGS) !== 0) {
    return null;
  }
  if ((flags & ts.TypeFlags.TemplateLiteral) !== 0) {
    const found = firstOf(/** @type {ts.TemplateLiteralType} */ (type).types, inner);
    return found === null ? null : `a template of ${found}`;
  }
  if ((flags & ts.TypeFlags.StringMapping) !== 0) {
    const found = inner(/** @type {ts.StringMappingType} */ (type).type);
    return found === null ? null : `a mapping of ${found}`;
  }
  if ((flags & ts.TypeFlags.String) !== 0) {
    return "string";
  }
  if ((flags & ts.TypeFlags.Number) !== 0) {
    return "number";
  }
  if ((flags & ts.TypeFlags.BigInt) !== 0) {
    return "bigint";
  }
  if ((flags & DEFERRED_FLAGS) !== 0) {
    const constraint = constraintOf(checker, type);
    return constraint === undefined ? "a type with no constraint" : inner(constraint);
  }
  if ((flags & ts.TypeFlags.Object) === 0) {
    return null;
  }
  if (checker.isArrayType(type) || checker.isTupleType(type)) {
    const found = firstOf(checker.getTypeArguments(/** @type {ts.TypeReference} */ (type)), inner);
    return found === null ? null : `an array of ${found}`;
  }
  const awaited = checker.getAwaitedType(type);
  const promised = awaited === undefined || awaited === type ? null : inner(awaited);
  if (promised !== null) {
    return `a promise of ${promised}`;
  }
  const yielded = firstOf(yieldedBy(checker, type) ?? [], inner);
  if (yielded !== null) {
    return `an iterable of ${yielded}`;
  }
  // A function at a JSX position may be rendered (a component prop, a render prop, a context's
  // consumer's child): it is read by what each of its call signatures returns (a handler's `void` passes).
  const called = firstOf(
    type.getCallSignatures().map((signature) => signature.getReturnType()),
    inner,
  );
  if (called !== null) {
    return `a function that returns ${called}`;
  }
  return checker.isTypeAssignableTo(checker.getStringType(), type) || checker.isTypeAssignableTo(checker.getNumberType(), type) ? "an object type a string or a number is assignable to" : null;
}

// ---------------------------------------------------------------------------------------------
// R90: the name of a component.

/** The ESTree kinds of a function. */
export const FUNCTIONS = ["FunctionDeclaration", "FunctionExpression", "ArrowFunctionExpression"];

/** The name a function is given as a component: its own, or its variable's. @param {unknown} fn @returns {string | null} */
export function functionName(fn) {
  const parent = fieldOf(fn, "parent");
  return kindOf(fn) === "FunctionDeclaration" ? nameOf(fieldOf(fn, "id")) : kindOf(parent) === "VariableDeclarator" ? nameOf(fieldOf(parent, "id")) : null;
}

/** Whether a function is named as a component (React's convention: a capital letter). @param {unknown} fn */
export const componentNamed = (fn) => /^[A-Z]/u.test(String(functionName(fn)));

/** The function a node stands in (its nearest). @param {unknown} node @returns {unknown} */
export function functionOf(node) {
  let at = fieldOf(node, "parent");
  while (isRecord(at) && !FUNCTIONS.includes(kindOf(at))) {
    at = fieldOf(at, "parent");
  }
  return at;
}
