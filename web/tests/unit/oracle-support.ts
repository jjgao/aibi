/**
 * The oracle of the walk's tables (D426), which reads no table: `@redocly/ajv`'s JSON Schema 2020-12
 * validator over the document's own components, read as the walk reads them. `typed-oracle.test.ts`
 * (whose header says what is removed, and why) holds the public tools' table to it, and
 * `reads-oracle.test.ts` the operator's (D462).
 */
import Ajv2020 from "@redocly/ajv/dist/2020";

import { ANNOTATIONS, FAIL_CLOSED, RESIDUAL } from "../../scripts/generate-shapes.mjs";

export type Json = Record<string, unknown>;

/** The keywords the oracle does not check: the walk's residuals and the annotations (the one list). */
export const DROPPED: ReadonlySet<string> = new Set([...RESIDUAL, ...ANNOTATIONS]);

/** The keys of these are names (of a member, of a pattern, of a component), not keywords. */
export const NAMES = new Set(["properties", "patternProperties", "schemas"]);

/** A schema as the oracle reads it: without what the walk does not check, and as the walk reads it. */
export function stripped(value: unknown, parentKey: string, dropped: ReadonlySet<string> = DROPPED): unknown {
  if (Array.isArray(value)) {
    return value.map((member) => stripped(member, "", dropped));
  }
  if (typeof value !== "object" || value === null) {
    return value;
  }
  const schema = value as Json;
  if (NAMES.has(parentKey)) {
    return Object.fromEntries(Object.entries(schema).map(([name, member]) => [name, stripped(member, "", dropped)]));
  }
  if (typeof schema["const"] === "number") {
    return { type: "number" };
  }
  const out: Json = {};
  for (const [keyword, member] of Object.entries(schema)) {
    if (dropped.has(keyword) || keyword === "x-aibi-json") {
      // Only the mark of an opaque value goes: its `anyOf` stays, read as the JSON types it is held to be
      // (the generator's census holds it, `jsonArms`), so an arm that narrowed it makes the two disagree.
      continue;
    }
    if (keyword === "oneOf") {
      out["anyOf"] = stripped(member, keyword, dropped);
    } else if (keyword === "type") {
      out[keyword] = member === "integer" ? "number" : Array.isArray(member) ? (member as unknown[]).map((one) => (one === "integer" ? "number" : one)) : member;
    } else if (keyword === "enum" || keyword === "const" || keyword === "required") {
      out[keyword] = member;
    } else {
      out[keyword] = stripped(member, keyword, dropped);
    }
  }
  return out;
}

/** The oracle's validator of a component, over a document read as the walk reads it. */
export function oracleOf(schemas: Json): (component: string, value: unknown) => boolean {
  const own = stripped(schemas, "schemas") as Json;
  for (const name of FAIL_CLOSED.keys()) {
    own[name] = { type: "string" };
  }
  const ajv = new Ajv2020({ strict: false, allowUnionTypes: true, validateFormats: false });
  ajv.addSchema({ $id: "aibi", components: { schemas: own } });
  const compiled = new Map<string, (value: unknown) => boolean>();
  return (component, value) => {
    let validate = compiled.get(component);
    if (validate === undefined) {
      const found = ajv.compile({ $ref: `aibi#/components/schemas/${component}` });
      validate = (input: unknown) => found(input);
      compiled.set(component, validate);
    }
    return validate(value);
  };
}
