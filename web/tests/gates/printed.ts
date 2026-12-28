/**
 * The one printer of a type for a test: the checker's text, whole, with the members of each union in one order.
 *
 * TypeScript keeps a union's members by the order in which its checker first met each of them, and prints them so. The text of
 * `"confirm" | "remove"` therefore depends on what a test asked the same checker before, and with it on the order in which the
 * tests run. A test that compares printed types prints them here, and orders the text it compares with (`ordered`) alike.
 *
 * Only the order within a union is given up, since a union has none. How many members it has, each of them, and every other
 * part of the text (an intersection's order, a parameter's name, a tuple's order) are as the checker printed them.
 */
import ts from "typescript";

/** What a printed text can be: a type, or a signature as a member of an interface. */
const WRAPS = [
  ["type Printed = ", ";"],
  ["interface Printed { ", " }"],
] as const;

/** The text of a node, the members of each union in it in the order of their own texts, at any depth. */
function textOf(source: ts.SourceFile, node: ts.Node): string {
  if (ts.isUnionTypeNode(node)) {
    return node.types
      .map((member) => textOf(source, member))
      .sort()
      .join(" | ");
  }
  let text = "";
  let at = node.getStart(source);
  ts.forEachChild(node, (child) => {
    const from = child.getStart(source);
    text += source.text.slice(at, from) + textOf(source, child);
    at = child.end;
  });
  return text + source.text.slice(at, node.end);
}

/** A type's or a signature's text with the members of each union in one order, or `null` where it is neither: some of what the
 * checker prints is no source (an anonymous class). */
export function orderedOrNull(text: string): string | null {
  for (const [before, after] of WRAPS) {
    const source = ts.createSourceFile("printed.ts", `${before}${text}${after}`, ts.ScriptTarget.Latest, true);
    const { parseDiagnostics } = source as unknown as { readonly parseDiagnostics: readonly ts.Diagnostic[] };
    const [statement] = source.statements;
    if (parseDiagnostics.length === 0 && source.statements.length === 1 && statement !== undefined) {
      return textOf(source, statement).slice(before.length, -after.length);
    }
  }
  return null;
}

/** `orderedOrNull`, and the text itself where that is `null`: it is then compared as it is, which can only refuse. */
export const ordered = (text: string): string => (text.includes("|") ? (orderedOrNull(text) ?? text) : text);

/** A type, printed whole. */
export const printedType = (checker: ts.TypeChecker, type: ts.Type): string => ordered(checker.typeToString(type, undefined, ts.TypeFormatFlags.NoTruncation));

/** A call signature, printed whole: `(a: A): B`. */
export const printedSignature = (checker: ts.TypeChecker, signature: ts.Signature): string =>
  ordered(checker.signatureToString(signature, undefined, ts.TypeFormatFlags.NoTruncation, ts.SignatureKind.Call));
