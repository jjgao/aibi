// @ts-check
/**
 * The display lint's visit set for `display/raw-flow` (R90f, D429): which ESTree nodes the sink reads. ONE table,
 * `NODE_TABLE`, keyed by every member of `AST_NODE_TYPES` (`@typescript-eslint/types`) says which node types are
 * expressions, and a short list of named position exclusions, `POSITIONS`, takes out the node types that are
 * expressions in some positions only (a name, a key, a label). `tests/gates/display-flow-deps.test.ts` asserts the
 * table is total over `AST_NODE_TYPES` and holds nothing else (`TABLE_TOTAL`).
 */
import { AST_NODE_TYPES } from "@typescript-eslint/types";

import { fieldOf, isRecord, kindOf } from "./display-shared.mjs";

const E = "expression";
/** @param {string} why */
const N = (why) => `not an expression (${why})`;
/** Every `AST_NODE_TYPES` member -> "expression" | "not an expression (reason)". `Identifier`, `Literal` and `PrivateIdentifier` are
 * expressions in an expression POSITION only: `POSITIONS` below removes the others.
 * @type {Readonly<Record<string, string>>} */
export const NODE_TABLE = {
  // ---- ESTree: expressions
  ArrayExpression: E, ArrowFunctionExpression: E, AssignmentExpression: E, AwaitExpression: E, BinaryExpression: E, CallExpression: E, ChainExpression: E,
  ClassExpression: E, ConditionalExpression: E, FunctionExpression: E, Identifier: E, ImportExpression: E, JSXElement: E, JSXFragment: E, Literal: E,
  LogicalExpression: E, MemberExpression: E, MetaProperty: E, NewExpression: E, ObjectExpression: E, PrivateIdentifier: E, SequenceExpression: E,
  SpreadElement: E, Super: E, TaggedTemplateExpression: E, TemplateLiteral: E, ThisExpression: E, UnaryExpression: E, UpdateExpression: E, YieldExpression: E,
  // ---- ESTree: not expressions
  AccessorProperty: N("a class member"), ArrayPattern: N("a pattern: binding names are written, not read"), AssignmentPattern: N("a pattern; its `right` default is an expression of its own"),
  BlockStatement: N("statement"), BreakStatement: N("statement"), CatchClause: N("clause"), ClassBody: N("class body"), ClassDeclaration: N("declaration"),
  ContinueStatement: N("statement"), DebuggerStatement: N("statement"), Decorator: N("decorator; its expression is one"), DoWhileStatement: N("statement"), EmptyStatement: N("statement"),
  ExportAllDeclaration: N("declaration"), ExportDefaultDeclaration: N("declaration"), ExportNamedDeclaration: N("declaration"), ExportSpecifier: N("specifier"),
  ExpressionStatement: N("statement"), ForInStatement: N("statement"), ForOfStatement: N("statement"), ForStatement: N("statement"), FunctionDeclaration: N("declaration"),
  IfStatement: N("statement"), ImportAttribute: N("import attribute"), ImportDeclaration: N("declaration"), ImportDefaultSpecifier: N("specifier"),
  ImportNamespaceSpecifier: N("specifier"), ImportSpecifier: N("specifier"), JSXAttribute: N("an attribute: its value is an expression of its own"),
  JSXClosingElement: N("a tag"), JSXClosingFragment: N("a tag"), JSXEmptyExpression: N("empty"), JSXExpressionContainer: N("braces: the expression inside is one"),
  JSXIdentifier: N("a JSX name"), JSXMemberExpression: N("a tag name (read by the tag rule P3)"), JSXNamespacedName: N("a JSX name"), JSXOpeningElement: N("a tag (read by the tag rule P3)"),
  JSXOpeningFragment: N("a tag"), JSXSpreadAttribute: N("an attribute: its argument is an expression of its own"), JSXSpreadChild: N("braces: the expression inside is one"), JSXText: N("text"),
  LabeledStatement: N("statement"), MethodDefinition: N("a class member"), ObjectPattern: N("a pattern: binding names are written, not read"), Program: N("program"),
  Property: N("a member of an object literal or pattern: key and value are visited by position"), PropertyDefinition: N("a class member"), RestElement: N("a pattern"),
  ReturnStatement: N("statement"), StaticBlock: N("class member"), SwitchCase: N("clause"), SwitchStatement: N("statement"), TemplateElement: N("a part of a template literal"),
  ThrowStatement: N("statement"), TryStatement: N("statement"), VariableDeclaration: N("declaration"), VariableDeclarator: N("declarator"), WhileStatement: N("statement"), WithStatement: N("statement"),
  // ---- TS*: expression wrappers
  TSAsExpression: E, TSInstantiationExpression: E, TSNonNullExpression: E, TSSatisfiesExpression: E, TSTypeAssertion: E,
  // ---- TS*: declarations, members and clauses
  TSAbstractAccessorProperty: N("a class member"), TSAbstractMethodDefinition: N("a class member"), TSAbstractPropertyDefinition: N("a class member"),
  TSCallSignatureDeclaration: N("a type member"), TSClassImplements: N("a heritage clause"), TSConstructSignatureDeclaration: N("a type member"), TSDeclareFunction: N("declaration"),
  TSEmptyBodyFunctionExpression: N("a bodiless function (an overload or abstract signature)"), TSEnumBody: N("declaration"), TSEnumDeclaration: N("declaration"), TSEnumMember: N("a member; its initializer is an expression"),
  TSExportAssignment: N("declaration; its expression is one"), TSExternalModuleReference: N("a module specifier"), TSImportEqualsDeclaration: N("declaration"), TSIndexSignature: N("a type member"),
  TSInterfaceBody: N("a type"), TSInterfaceDeclaration: N("declaration"), TSInterfaceHeritage: N("a heritage clause"), TSMethodSignature: N("a type member"),
  TSModuleBlock: N("declaration"), TSModuleDeclaration: N("declaration"), TSNamespaceExportDeclaration: N("declaration"), TSParameterProperty: N("a parameter"),
  TSPropertySignature: N("a type member"), TSTypeAliasDeclaration: N("declaration"), TSTypeAnnotation: N("a type"), TSTypeParameter: N("a type"),
  TSTypeParameterDeclaration: N("a type"), TSTypeParameterInstantiation: N("a type"),
  // ---- TS*: modifier keywords
  TSAbstractKeyword: N("a modifier"), TSAsyncKeyword: N("a modifier"), TSDeclareKeyword: N("a modifier"), TSExportKeyword: N("a modifier"), TSPrivateKeyword: N("a modifier"),
  TSProtectedKeyword: N("a modifier"), TSPublicKeyword: N("a modifier"), TSReadonlyKeyword: N("a modifier"), TSStaticKeyword: N("a modifier"),
  // ---- TS*: types
  TSAnyKeyword: N("a type"), TSArrayType: N("a type"), TSBigIntKeyword: N("a type"), TSBooleanKeyword: N("a type"), TSConditionalType: N("a type"), TSConstructorType: N("a type"),
  TSFunctionType: N("a type"), TSImportType: N("a type"), TSIndexedAccessType: N("a type"), TSInferType: N("a type"), TSIntersectionType: N("a type"), TSIntrinsicKeyword: N("a type"),
  TSLiteralType: N("a type"), TSMappedType: N("a type"), TSNamedTupleMember: N("a type"), TSNeverKeyword: N("a type"), TSNullKeyword: N("a type"), TSNumberKeyword: N("a type"),
  TSObjectKeyword: N("a type"), TSOptionalType: N("a type"), TSQualifiedName: N("a type name"), TSRestType: N("a type"), TSStringKeyword: N("a type"), TSSymbolKeyword: N("a type"),
  TSTemplateLiteralType: N("a type"), TSThisType: N("a type"), TSTupleType: N("a type"), TSTypePredicate: N("a type"), TSTypeLiteral: N("a type"), TSTypeOperator: N("a type"),
  TSTypeQuery: N("a type"), TSTypeReference: N("a type"), TSUndefinedKeyword: N("a type"), TSUnionType: N("a type"), TSUnknownKeyword: N("a type"), TSVoidKeyword: N("a type"),
};

/** The slot of `node` in its parent: the visitor key that holds it. @param {unknown} node @returns {string | undefined} */
const slotOf = (node) => {
  const parent = fieldOf(node, "parent");
  if (!isRecord(parent)) {
    return undefined;
  }
  for (const [key, value] of Object.entries(parent)) {
    if (key !== "parent" && (value === node || (Array.isArray(value) && value.includes(node)))) {
      return key;
    }
  }
  return undefined;
};
const FUNCTIONS = new Set(["FunctionDeclaration", "FunctionExpression", "ArrowFunctionExpression", "TSDeclareFunction", "TSEmptyBodyFunctionExpression"]);
const KEYED = new Set(["Property", "PropertyDefinition", "MethodDefinition", "AccessorProperty", "TSAbstractMethodDefinition", "TSAbstractPropertyDefinition", "TSAbstractAccessorProperty", "TSPropertySignature", "TSMethodSignature"]);
/** The TS* parents that hold an expression of their own, and in which field (every other TS* parent holds a type, a name or a modifier). @type {Readonly<Record<string, string>>} */
const TS_HOLDS = {
  TSAsExpression: "expression",
  TSSatisfiesExpression: "expression",
  TSNonNullExpression: "expression",
  TSTypeAssertion: "expression",
  TSInstantiationExpression: "expression",
  TSExportAssignment: "expression",
  TSEnumMember: "initializer",
};
/** @typedef {(node: unknown, parent: unknown, slot: string | undefined) => boolean} Exclusion */
/** The named position exclusions: a function that is true when the node is NOT an expression in its position.
 * @type {Readonly<Record<string, Exclusion>>} */
export const POSITIONS = {
  // The children of a type, a name, a heritage clause, a signature, a modifier.
  "under-a-type": (_node, parent, slot) => kindOf(parent).startsWith("TS") && TS_HOLDS[kindOf(parent)] !== slot,
  "property-key": (_node, parent, slot) => KEYED.has(kindOf(parent)) && slot === "key" && fieldOf(parent, "computed") !== true,
  "member-property": (_node, parent, slot) => kindOf(parent) === "MemberExpression" && slot === "property" && fieldOf(parent, "computed") !== true,
  label: (_node, parent, slot) => ["LabeledStatement", "BreakStatement", "ContinueStatement"].includes(kindOf(parent)) && slot === "label",
  "import-export": (_node, parent, slot) =>
    ["ImportSpecifier", "ImportDefaultSpecifier", "ImportNamespaceSpecifier", "ExportSpecifier", "ImportAttribute"].includes(kindOf(parent)) ||
    (["ImportDeclaration", "ExportNamedDeclaration", "ExportAllDeclaration"].includes(kindOf(parent)) && (slot === "source" || slot === "exported")),
  "meta-property": (_node, parent) => kindOf(parent) === "MetaProperty",
  // A string literal value; `{...}` values are JSXExpressionContainer.
  "jsx-attribute-value": (_node, parent, slot) => kindOf(parent) === "JSXAttribute" && slot === "value",
  // An object literal's method, getter or setter shares its TS node with its function: read as part of the literal's type; a spread member: likewise.
  "object-member": (node, parent) =>
    (kindOf(node) === "FunctionExpression" &&
      ((kindOf(parent) === "Property" && (fieldOf(parent, "method") === true || fieldOf(parent, "kind") !== "init")) || kindOf(parent) === "MethodDefinition" || kindOf(parent) === "TSAbstractMethodDefinition")) ||
    (kindOf(node) === "SpreadElement" && kindOf(parent) === "ObjectExpression"),
  binding: (node, parent, slot) =>
    kindOf(node) === "Identifier" &&
    ((kindOf(parent) === "VariableDeclarator" && slot === "id") ||
      (FUNCTIONS.has(kindOf(parent)) && (slot === "params" || slot === "id")) ||
      ((kindOf(parent) === "ClassDeclaration" || kindOf(parent) === "ClassExpression") && slot === "id") ||
      (kindOf(parent) === "CatchClause" && slot === "param") ||
      kindOf(parent) === "ArrayPattern" ||
      kindOf(parent) === "RestElement" ||
      (kindOf(parent) === "AssignmentPattern" && slot === "left") ||
      (kindOf(parent) === "Property" && slot === "value" && kindOf(fieldOf(parent, "parent")) === "ObjectPattern")),
};
const ALL = Object.keys(POSITIONS);

/** Whether the sink reads this ESTree node. `on` names the position exclusions that are enabled (all of them, but for a mutant); `table` is the node table.
 * @param {unknown} node @param {readonly string[]} [on] @param {Readonly<Record<string, string>>} [table] */
export const visits = (node, on = ALL, table = NODE_TABLE) => {
  const parent = fieldOf(node, "parent");
  if (table[kindOf(node)] !== E || !isRecord(parent)) {
    return false;
  }
  const slot = slotOf(node);
  return !Object.entries(POSITIONS).some(([name, excludes]) => on.includes(name) && excludes(node, parent, slot));
};

/** The node types the table lacks and the table's names that are no node type. @returns {{ missing: string[], extra: string[] }} */
export const TABLE_TOTAL = () => {
  const all = Object.keys(AST_NODE_TYPES);
  const held = Object.keys(NODE_TABLE);
  return { missing: all.filter((key) => !(key in NODE_TABLE)), extra: held.filter((key) => !all.includes(key)) };
};
