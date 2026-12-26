/**
 * The link from a boxed node to the decoded node it was made from (D462), by itself: what `link`
 * takes and refuses, and what `linkedOf` reads. That a screen's copies of a real boxed node carry none,
 * and what the client then does, is `reads.test.ts`'s.
 */
import { describe, expect, it } from "vitest";

import { decode } from "../../src/api/decode";
import { link, linkedOf, UNLINKABLE } from "../../src/api/link";
import { originOf, stamp } from "../../src/api/origin";

const FROM = decode('{"label":1}');

describe("a boxed node's link", () => {
  it("gives back the very decoded node, before the boxed one is frozen and after", () => {
    const made = {};
    link(made, FROM);
    expect(linkedOf(made)).toBe(FROM);
    expect(linkedOf(Object.freeze(made))).toBe(FROM);
  });

  it("refuses a node that is frozen, sealed or not extensible, in fixed words, and links nothing", () => {
    for (const made of [Object.freeze({}), Object.seal({}), Object.preventExtensions({})]) {
      expect(() => {
        link(made, FROM);
      }).toThrow(new TypeError(UNLINKABLE));
      expect(linkedOf(made)).toBe(null);
    }
  });

  it("refuses a second link, and keeps the first", () => {
    const made = {};
    link(made, FROM);
    expect(() => {
      link(made, decode('{"label":2}'));
    }).toThrow(new TypeError(UNLINKABLE));
    expect(linkedOf(made)).toBe(FROM);
  });

  it("is seen by no reflection: no key, no symbol, no text", () => {
    const made = { a: 1 };
    link(made, FROM);
    expect(Reflect.ownKeys(made)).toEqual(["a"]);
    expect(JSON.stringify(made)).toBe('{"a":1}');
    expect(Object.getPrototypeOf(made)).toBe(Object.prototype);
  });

  it("is no origin, and an origin is no link: the two brands are apart", () => {
    const linked = {};
    link(linked, FROM);
    expect(originOf(linked)).toBe(null);
    const stamped = {};
    stamp(stamped, { operation: "dataset_state", path: "labels[]", dataset: "d", era: {}, turn: 0 });
    expect(linkedOf(stamped)).toBe(null);
  });

  it.each([null, undefined, 1, "x", true, {}, [], () => undefined, FROM])("reads null for a value never linked (%#)", (value) => {
    expect(linkedOf(value)).toBe(null);
  });

  it("is not forged through a patched builtin: a WeakMap's get, a Map's get, Reflect", () => {
    const patches = [
      [WeakMap.prototype, "get", () => FROM],
      [Map.prototype, "get", () => FROM],
      [Reflect, "has", () => true],
    ] as const;
    const real = patches.map(([on, name]) => Object.getOwnPropertyDescriptor(on, name) ?? {});
    let found: unknown;
    let forged: unknown;
    try {
      for (const [on, name, value] of patches) {
        Object.defineProperty(on, name, { value, configurable: true, writable: true });
      }
      found = linkedOf({});
      forged = new WeakMap().get({});
    } finally {
      patches.forEach(([on, name], index) => {
        Object.defineProperty(on, name, real[index] ?? {});
      });
    }
    expect(found).toBe(null);
    // The control: a map would have been.
    expect(forged).toBe(FROM);
  });
});
