/**
 * The link from a boxed node to the decoded node it was made from (D462). The operator's seam gives
 * a screen the walked, boxed copy of an answer, and the operator's client sends an id back only from
 * a node it decoded and stamped (D425), so the seam (`reads.ts`) links the two at the paths that feed
 * a request id, and reads the link back to hand the client its own node. The link gives nothing of a
 * number or a text, and proves nothing by itself: the client checks the node's origin as it always
 * has (`provenance.ts`'s `idAt`).
 *
 * **A private field, not a map,** as `origin.ts`'s: `#from`, which a return-override class adds to the
 * boxed node itself, and which no code outside this module can name. A spread, `Object.create`, a
 * `Proxy`, `structuredClone`, a JSON round trip and a composed object carry none; a module `WeakMap`
 * is forgeable through a patched prototype (D425). A node is linked before it is frozen, and once.
 *
 * `link` is `reads.ts`'s alone, and `linkedOf` its and `writes.ts`'s (D464: a write sends back the node the
 * queue's walk linked), by the lint's table of the internals of `src/api/` and the import-graph test.
 */
import type { JsonOut } from "./json";

/** The words of a refused link: fixed. */
export const UNLINKABLE = "A node is linked before it is frozen, and once (D462).";

let write: (target: object, from: JsonOut) => void;
let read: (value: object) => JsonOut;

/** The base of the return override: its constructor returns its argument, so a subclass's fields
 * are added to that object. */
class Through {
  constructor(target: object) {
    return target;
  }
}

/** The link: `new Link(node, from)` adds `#from` to `node`. */
class Link extends Through {
  readonly #from: JsonOut;

  private constructor(target: object, from: JsonOut) {
    super(target);
    this.#from = from;
  }

  static {
    write = (target, from) => {
      new Link(target, from);
    };
    read = (value) => (#from in value ? value.#from : null);
  }
}

Object.freeze(Through.prototype);
Object.freeze(Through);
Object.freeze(Link.prototype);
Object.freeze(Link);

/** Link a boxed node to the decoded node it was made from: the boxed one must still be extensible
 * (not yet frozen) and not linked already. `reads.ts`'s alone. */
export function link(target: object, from: JsonOut): void {
  if (!Object.isExtensible(target) || read(target) !== null) {
    throw new TypeError(UNLINKABLE);
  }
  write(target, from);
}

/** The decoded node a boxed node was made from, `null` for anything not linked (a copy of a boxed
 * node included). `reads.ts`'s and `writes.ts`'s alone. */
export function linkedOf(value: unknown): JsonOut {
  return typeof value === "object" && value !== null ? read(value) : null;
}
