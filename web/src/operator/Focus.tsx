/**
 * Where the keyboard's focus goes on the operator screens (D462), so that a press whose button goes away
 * leaves nobody at the top of the page: `Heading`, a place's (or the session's), `Entry`, one of a
 * list's, `Line`, one that says what a press did, and `Press`, a button a person comes back to (D464). Each
 * takes the focus once, as it is put into the page with `taken` (a `Line`, always), and is no stop of the
 * tab key's but the button, which is one as every button is; one that is to take it again is another mount
 * (its caller's keys).
 *
 * This is a reviewed module of D429 (`REF_MODULES`): the node its `ref` is given is focused and nothing
 * else, and never kept; `Present` gives its caller whether there is one, never the node.
 */
import type { ReactElement, ReactNode } from "react";

/** Focus an element as it is put into the page: one function, so that React calls it at the mount alone. */
function take(node: HTMLElement | null): void {
  node?.focus();
}

/** A heading that takes the focus as it is mounted, or does not. */
export function Heading({ level, taken, children }: { readonly level: 2 | 3; readonly taken: boolean; readonly children: ReactNode }): ReactElement {
  const ref = taken ? take : null;
  return level === 2 ? (
    <h2 tabIndex={-1} ref={ref}>
      {children}
    </h2>
  ) : (
    <h3 tabIndex={-1} ref={ref}>
      {children}
    </h3>
  );
}

/** An entry of a list that takes the focus as it is mounted, or does not. */
export function Entry({ taken, children }: { readonly taken: boolean; readonly children: ReactNode }): ReactElement {
  return taken ? (
    <div role="listitem" tabIndex={-1} ref={take}>
      {children}
    </div>
  ) : (
    <div role="listitem">{children}</div>
  );
}

/** A line of fixed words that takes the focus as it is mounted: what a press did whose button is gone. */
export function Line({ children }: { readonly children: ReactNode }): ReactElement {
  return (
    <p tabIndex={-1} ref={take}>
      {children}
    </p>
  );
}

/** A button, which takes the focus as it is mounted or does not. */
export function Press({ taken, onPress, children }: { readonly taken: boolean; readonly onPress: () => void; readonly children: ReactNode }): ReactElement {
  return (
    <button type="button" ref={taken ? take : null} onClick={onPress}>
      {children}
    </button>
  );
}

/** Tells its caller whether it is in the page: for what ends after a press whose screen may be gone by then. */
export function Present({ onPresent, children }: { readonly onPresent: (present: boolean) => void; readonly children: ReactNode }): ReactElement {
  return (
    <div
      ref={(node) => {
        onPresent(node !== null);
      }}
    >
      {children}
    </div>
  );
}
