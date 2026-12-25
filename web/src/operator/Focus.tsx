/**
 * Where the keyboard's focus goes on the operator screens (D462), so that a press whose button goes away
 * leaves nobody at the top of the page: `Heading`, a place's (or the session's), and `Entry`, one of a
 * list's. Each takes the focus once, as it is put into the page with `taken`, and is no stop of the tab
 * key's; a heading that is to take it again is another mount (`Curation`'s keys).
 *
 * This is a reviewed module of D429 (`REF_MODULES`): the node its `ref` is given is focused and nothing
 * else, and never kept.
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
