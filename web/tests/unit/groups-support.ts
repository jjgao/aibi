/**
 * What the tests of the write seam's confirmations share (D465, D467): a reading of a prepared write's groups by
 * their own words, which reads the boxes and not the seam; every leaf of an answer's JSON, and every path of a
 * generated shape, with a copy of the JSON changed at one.
 */
import { isServerNumber, readText, ServerText, textOf } from "../../src/api/box";
import { OPERATOR_SHAPES } from "../../src/api/generated/operator-shapes";
import type { Shape } from "../../src/api/generated/shapes";
import { shownWhole } from "../../src/api/text";
import type { Group, Item } from "../../src/api/writes";

/** A tree of `shownWhole`'s, its boxes opened, as the JSON it stands for: a map as its pairs. */
function jsonOf(tree: unknown): unknown {
  const node = tree as { kind: string; text?: unknown; number?: unknown; items?: unknown[]; members?: { key: unknown; value: unknown }[]; rest?: boolean };
  const text = (value: unknown): string => {
    if (!ServerText.holds(value)) {
      throw new Error("no text");
    }
    return readText(value);
  };
  switch (node.kind) {
    case "text":
      return text(node.text);
    case "number":
      return isServerNumber(node.number) ? { number: textOf(node.number) } : { broken: true };
    case "list":
      return node.rest === false ? (node.items ?? []).map(jsonOf) : { cut: true };
    case "map":
      return node.rest === false ? { map: (node.members ?? []).map(({ key, value }) => [text(key), jsonOf(value)]) } : { cut: true };
    default:
      return { word: node.kind };
  }
}

type Said = readonly [string, unknown];

/** An item, with its role. */
function said(item: Item): Said {
  switch (item.kind) {
    case "number":
      return [item.role, { number: textOf(item.shown) }];
    case "word":
      return [item.role, `<${item.shown}>`];
    case "size":
      return [item.role, { size: item.shown.size }];
    case "items":
      return [item.role, item.shown.map(said)];
    case "whole": {
      const whole = shownWhole(item.shown);
      return [item.role, whole.kind === "text" ? readText(whole.text) : { json: jsonOf(whole.tree) }];
    }
  }
}

export const all = (groups: readonly Group[]): Said[] => groups.map(({ role, items }) => [role, items.map(said)] as const);

/** The fixed words that the groups of a role have, in order. */
export const wordsOf = (groups: readonly Group[], of: Group["role"]): string[] => (JSON.stringify(all(groups.filter(({ role }) => role === of))).match(/"<[a-z-]+>"/gu) ?? []).map((word) => word.slice(2, -2));

/** Every text and every number a tree of `said` holds, but the page's own words and the roles. */
export function leavesSaid(groups: readonly Group[]): string[] {
  const found: string[] = [];
  const json = (value: unknown): void => {
    if (typeof value === "string") {
      found.push(`text ${value}`);
    } else if (Array.isArray(value)) {
      value.forEach(json);
    } else if (typeof value === "object" && value !== null) {
      if ("number" in value) {
        found.push(`number ${String(value.number)}`);
      } else if ("map" in value) {
        (value.map as [string, unknown][]).forEach(([key, member]) => {
          found.push(`key ${key}`);
          json(member);
        });
      } else {
        found.push(`word ${JSON.stringify(value)}`);
      }
    }
  };
  const walk = (item: Item): void => {
    if (item.kind === "items") {
      item.shown.forEach(walk);
      return;
    }
    const [, value] = said(item);
    if (item.kind === "whole" && typeof value === "object" && value !== null && "json" in value) {
      json(value.json);
    } else if (item.kind !== "word") {
      json(value);
    }
  };
  groups.flatMap(({ items }) => items).forEach(walk);
  return found.sort();
}

export type At = readonly (string | number)[];

/** Every leaf of a JSON value, by its path. */
export function leaves(value: unknown, at: At = []): At[] {
  return typeof value === "object" && value !== null ? Object.entries(value).flatMap(([key, member]) => leaves(member, [...at, Array.isArray(value) ? Number(key) : key])) : [at];
}

export const without = (at: At): string => at.map((step) => (typeof step === "number" ? "[]" : step)).join(".");

/** The paths a shape of the generated table has, a JSON value's as one, a list's as its elements'. */
export function shaped(shape: Shape, at = "", optional = false): { readonly path: string; readonly optional: boolean; readonly shape: Shape }[] {
  const join = (step: string): string => (at === "" ? step : `${at}.${step}`);
  switch (shape.t) {
    case "ref": {
      const found: Shape | undefined = (OPERATOR_SHAPES as Readonly<Record<string, Shape>>)[shape.n];
      if (found === undefined) {
        throw new Error(shape.n);
      }
      return found.t === "json" ? [{ path: at, optional, shape: found }] : shaped(found, at, optional);
    }
    case "rec":
      return [{ path: at, optional, shape }, ...Object.entries(shape.p).flatMap(([name, member]) => shaped(member, join(name), !shape.r.includes(name)))];
    case "arr":
      return [{ path: at, optional, shape }, ...shaped(shape.i, join("[]"))];
    default:
      return [{ path: at, optional, shape }];
  }
}

/** A copy of a value with the member at a path replaced, or left out. */
export function put(value: unknown, path: At, by: { readonly to: unknown } | null): unknown {
  const [step, ...rest] = path;
  if (step === undefined) {
    return by?.to;
  }
  if (Array.isArray(value)) {
    return value.map((item: unknown, index) => (index === step ? put(item, rest, by) : item));
  }
  const entries = Object.entries(value as object).flatMap(([key, member]): [string, unknown][] => (key !== step ? [[key, member]] : rest.length === 0 && by === null ? [] : [[key, put(member, rest, by)]]));
  return Object.fromEntries(entries);
}

/** Another value of a leaf's own kind. */
export function another(shape: Shape | null, value: unknown): unknown {
  if (shape?.t === "enum") {
    return shape.v.find((word) => word !== value);
  }
  return typeof value === "string" ? `${value}~` : typeof value === "number" ? value + 1 : typeof value === "boolean" ? !value : "was null";
}

/** Why a write is not offered, or that it is. */
export const why = (made: object): string => ("why" in made ? String(made.why) : "offered");
