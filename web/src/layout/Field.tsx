/**
 * `Field`, `TextArea` and `Typed` (D428, D483): what the person types, the one kind of text an `<input>`'s `value` is
 * in the app (never a server text, which throws there, and never an address's or an operator's raw
 * text). The two are `Typed`'s one mint (this module's one type assertion: what the field holds is
 * what the person typed); a test refuses any other module that mints one (an assertion, a type
 * predicate or an overload signature that gives a `Typed`). A `Typed` is a request's material (M5.3),
 * a string to the generated request types; it is never shown as data. What a field is filled in with is
 * the name of a file the person chose on their own device (`nameOf`, D474), for them to change: like what
 * they type, no server gave it.
 *
 * A field draws its text in the direction of the first strong letter (`dir="auto"`), as a `<bdi>` draws a text from data: so
 * what is typed stands in the order in which the confirmation shows it (D483). A field of several lines would give each
 * paragraph its own; `operator.css` gives it one, as a `<bdi>` has. The two differ where a character that is shown as an escape
 * stands before the first strong letter: the escape's own letter comes first there, and the shown text runs left to right.
 */
import type { ReactElement, ReactNode } from "react";

declare const typedBrand: unique symbol;

/** What the person typed, made by `Field` alone. */
export type Typed = string & { readonly [typedBrand]: true };

/** What the person typed into the field. */
function typed(raw: string): Typed {
  return raw as Typed;
}

/** A field that has not been typed into. */
export const UNTYPED: Typed = typed("");

/** The name of a chosen file, without its ending. */
export const nameOf = (file: File): Typed => typed(file.name.slice(0, file.name.length - endingOf(file).length));

/** The ending of a chosen file's name, its last dot and what follows it, in lower case; nothing where it has none. */
export function endingOf(file: File): string {
  const at = file.name.lastIndexOf(".");
  return at < 0 ? "" : file.name.slice(at).toLowerCase();
}

/** A field of one line: `children` is its label's words, `value` what it holds, `onChange` handed
 * what the person types. */
export function Field({ children, value, onChange }: { readonly children: ReactNode; readonly value: Typed; readonly onChange: (value: Typed) => void }): ReactElement {
  return (
    <label>
      {children}
      <input
        type="text"
        autoComplete="off"
        autoCorrect="off"
        autoCapitalize="off"
        spellCheck={false}
        dir="auto"
        value={value}
        onChange={(event) => {
          onChange(typed(event.currentTarget.value));
        }}
      />
    </label>
  );
}

/** A field that takes line breaks too, each as a line feed, whatever was typed or pasted (D483). The browser changes nothing
 * of what is typed: it corrects no spelling and makes no letter a capital. */
export function TextArea({ children, value, onChange }: { readonly children: ReactNode; readonly value: Typed; readonly onChange: (value: Typed) => void }): ReactElement {
  return (
    <label>
      {children}
      <textarea
        rows={6}
        autoComplete="off"
        autoCorrect="off"
        autoCapitalize="off"
        spellCheck={false}
        dir="auto"
        value={value}
        onChange={(event) => {
          onChange(typed(event.currentTarget.value));
        }}
      />
    </label>
  );
}
