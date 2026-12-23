// `docs/ui-scenarios.md` (SPEC §15, D427): the list of biai's end-to-end scenarios, held to its own rules.
// The list is not the proof that any scenario passes: that is display row R95's, at M5.6, which puts its
// test in this file; so there is no hook here and no test takes its context, which the gate then refuses.
import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { OWNERS, ROWS } from "../../src/display/rows.js";

// Extracted by command from jjgao/biai tests/e2e at commit 0f7be63, never typed. CI cannot compare it with biai.
const BIAI: readonly string[] = [
  "advanced-filters.spec.ts: numeric range filter with custom min/max",
  "advanced-filters.spec.ts: NOT filter toggle on categorical filter",
  "advanced-filters.spec.ts: remove individual filter via chip close button",
  "chart-types.spec.ts: histogram renders for numeric columns",
  "chart-types.spec.ts: pie chart renders for categorical columns with few values",
  "chart-types.spec.ts: bar chart renders for categorical columns with many values",
  "chart-types.spec.ts: map chart renders for geographic state columns",
  "chart-types.spec.ts: charts respond to filter interactions",
  "count-by.spec.ts: count-by dropdown shows parent table options for child table",
  "count-by.spec.ts: selecting parent count-by updates chart labels",
  "count-by.spec.ts: count-by selection persists after tab switch",
  "count-by.spec.ts: count-by affects filter aggregation",
  "count-by.spec.ts: switching count-by back to rows restores row counts",
  "cross-table.spec.ts: filtering parent table filters child table",
  "cross-table.spec.ts: filtering child table filters parent table",
  "dashboard.spec.ts: pin chart, save, clear, load, and delete dashboard",
  "data-exploration.spec.ts: view charts",
  "data-exploration.spec.ts: filter by clicking chart",
  "data-exploration.spec.ts: clear filters",
  "data-exploration.spec.ts: tab switching",
  "database-connection.spec.ts: list databases and connect to ClickHouse",
  "dataset-management.spec.ts: create and list dataset",
  "dataset-management.spec.ts: upload CSV to dataset",
  "dataset-management.spec.ts: delete dataset",
  "directory-import.spec.ts: import dataset from local path",
  "filter-presets.spec.ts: save filter preset",
  "filter-presets.spec.ts: load filter preset",
  "filter-presets.spec.ts: URL sharing",
  "navigation.spec.ts: home page shows dataset list",
  "navigation.spec.ts: invalid dataset ID shows error",
  "navigation.spec.ts: invalid manage page shows not found",
  "navigation.spec.ts: navigate from dataset list to explorer and back",
  "settings.spec.ts: percentage labels toggle persists",
  "settings.spec.ts: view preference (chart/table) toggles and persists",
  "spreadsheet-import.spec.ts: sheet preview",
  "spreadsheet-import.spec.ts: import spreadsheet sheets",
  "table-management.spec.ts: rename table",
  "table-management.spec.ts: manage columns metadata",
  "table-management.spec.ts: manage keys and relationships",
  "table-management.spec.ts: delete table",
];

/** §15's two named exclusions: the only rows that `§15` alone may rule out. */
const EXCLUDED = new Set([
  "chart-types.spec.ts: map chart renders for geographic state columns",
  "dashboard.spec.ts: pin chart, save, clear, load, and delete dashboard",
]);
/** The questions that are about the whole list, so no row has to name them. */
const WHOLE_LIST = new Set(["p"]);
const DISPOSITIONS = new Set(["same", "adapted", "out", "open"]);
const OWNER_ANSWER = /^owner: https:\/\/github\.com\/jjgao\/aibi\/(issues|pull)\/\d+#issuecomment-\d+$/;

const list = readFileSync(path.join(import.meta.dirname, "../../../docs/ui-scenarios.md"), "utf8");
const spec = readFileSync(path.join(import.meta.dirname, "../../../SPEC.md"), "utf8");

const HEADER = "| id | biai test | disposition | settled by | decided by | in aibi | drops | owners | rows | question |";

type Scenario = Record<"id" | "test" | "disposition" | "settled" | "decided" | "aibi" | "drops" | "owners" | "rows" | "question", string>;

function scenarios(): Scenario[] {
  const lines = list.split("\n");
  const start = lines.indexOf(HEADER);
  expect(start).toBeGreaterThan(-1);
  const found: Scenario[] = [];
  for (const line of lines.slice(start + 2)) {
    if (!line.startsWith("|")) {
      break;
    }
    const cells = line.split("|").slice(1, -1).map((cell) => cell.trim());
    expect(cells, line).toHaveLength(10);
    const [id, test, disposition, settled, decided, aibi, drops, owners, rows, question] = cells as [string, string, string, string, string, string, string, string, string, string];
    found.push({ id, test, disposition, settled, decided, aibi, drops, owners, rows, question });
  }
  return found;
}

const members = (cell: string): string[] => (cell === "" ? [] : cell.split(",").map((member) => member.trim()));
const questions = (): string[] => [...list.matchAll(/^- \*\*([a-z]\d*):\*\*/gm)].map((match) => match[1] as string);
const escaped = (text: string): string => text.replace(/[.]/g, "\\.");

/** Whether SPEC (or, for a row id, the display table) holds what a `settled by` member names. */
function exists(reference: string): boolean {
  if (/^§\d+$/.test(reference)) {
    return new RegExp(`^## ${reference.slice(1)}\\. `, "m").test(spec);
  }
  if (/^§\d+\.\d+$/.test(reference)) {
    return new RegExp(`^### ${escaped(reference.slice(1))} `, "m").test(spec);
  }
  if (/^A\d+$/.test(reference)) {
    return spec.includes(`**${reference} — `);
  }
  if (/^D\d+$/.test(reference)) {
    return spec.includes(`\n| ${reference} |`);
  }
  return ROWS.some((row) => row.id === reference);
}

describe("the scenario list", () => {
  it("holds each of biai's scenarios once, in order", () => {
    expect.hasAssertions();
    const found = scenarios();
    expect(found.map((scenario) => scenario.test)).toEqual(BIAI);
    // A row outside the one table would be read by no other test here.
    expect(list.match(/^\| S\d+ /gm)).toHaveLength(found.length);
    expect(found.map((scenario) => scenario.id)).toEqual(BIAI.map((_, index) => `S${String(index + 1).padStart(2, "0")}`));
    expect(BIAI).toHaveLength(40);
  });

  it("names only what exists", () => {
    expect.hasAssertions();
    for (const { id, disposition, settled, owners, rows } of scenarios()) {
      expect(DISPOSITIONS.has(disposition), id).toBe(true);
      if (settled !== "none") {
        expect(members(settled).length, id).toBeGreaterThan(0);
        for (const reference of members(settled)) {
          expect(exists(reference), `${id}: ${reference}`).toBe(true);
        }
      }
      for (const owner of members(owners)) {
        expect(OWNERS as readonly string[], id).toContain(owner);
      }
      for (const row of members(rows)) {
        expect(ROWS.map((each) => each.id), id).toContain(row);
      }
    }
  });

  it("leaves a scenario open only where nothing has decided it", () => {
    expect.hasAssertions();
    for (const { id, test, disposition, settled, decided, drops, question } of scenarios()) {
      const answered = OWNER_ANSWER.test(decided);
      expect(answered || decided === "proposed" || decided === "§15", `${id}: ${decided}`).toBe(true);
      if (disposition === "open") {
        expect([settled, decided], id).toEqual(["none", "proposed"]);
        expect(question, id).not.toBe("");
        expect(drops, id).toBe("none");
      } else if (settled === "none") {
        expect(answered, id).toBe(true);
      }
      if (decided === "§15") {
        expect([disposition, EXCLUDED.has(test)], id).toEqual(["out", true]);
      }
      if (disposition === "out") {
        expect(answered || decided === "§15", id).toBe(true);
      }
    }
  });

  it("states what a kept scenario loses and who builds it", () => {
    expect.hasAssertions();
    for (const { id, disposition, aibi, drops, owners } of scenarios()) {
      if (disposition === "same" || disposition === "adapted") {
        expect(drops, id).not.toBe("");
        expect(members(owners), id).not.toEqual([]);
        expect(aibi, id).not.toBe("");
      }
    }
  });

  it("defines each shared loss it names, and names each it defines", () => {
    expect.hasAssertions();
    const defined = [...list.matchAll(/^- \*\*([A-Z]{2,}):\*\*/gm)].map((match) => match[1] as string);
    const named = new Set(scenarios().flatMap((scenario) => scenario.drops.split(";").map((drop) => drop.trim()).filter((drop) => /^[A-Z]{2,}$/.test(drop))));
    expect([...named].sort()).toEqual([...defined].sort());
  });

  it("asks each question it lists, and lists each it asks", () => {
    expect.hasAssertions();
    const listed = questions();
    expect(new Set(listed).size).toBe(listed.length);
    const named = new Set(scenarios().flatMap((scenario) => members(scenario.question)));
    for (const question of named) {
      expect(listed).toContain(question);
    }
    for (const question of listed) {
      expect(named.has(question) || WHOLE_LIST.has(question), question).toBe(true);
    }
  });
});
