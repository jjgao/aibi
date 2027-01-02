/**
 * The operator screens' seam gives reads alone (D462), and its table is the document's. Beside the
 * lint's rows and the import-graph test, which hold who may import what (`operator.test.ts`,
 * `request-half.test.ts` (d), `api-graph.test.ts`):
 *
 * (a) **`src/api/reads.ts` is held exactly.** Its run-time exports are a reviewed list, each function
 *     by its exact signature, as it is written (the boxed types it names are held by the conformance of
 *     (c)); it names the client only as the callee of a call of one of its reads or of `refusesText`, so no export, however it is
 *     written, hands the client on or calls a method that writes. The allowed members are a list of
 *     what reads, so a method added to the client is refused here until someone adds it. At run time
 *     each exported read is called and sends a `GET`, and nothing else (`tests/unit/reads.test.ts`).
 * (b) **`src/operator/Shell.tsx` uses the client itself, and hands it to nobody**: it names it only as
 *     the object of a call of `unlock`, `forget`, `view` or `subscribe`, and exports a reviewed list.
 * (c) **The operator's table is one document's with the types** (`takers.ts`' `conformance`, as the
 *     public table's), it names no component it lacks, and the public table carries none of it.
 * (d) **`src/api/writes.ts` is held exactly (D464, D465, D467, D479)**: its run-time exports by name, its functions by
 *     their signatures; it names the client only to call the writes with a screen (`rejectProposal`,
 *     `open`, `takeOver`, `discard`, `acceptProposal`, `change`, `publish` and an import's two), each once, `recordedAs`, `held`, `behind`, `view` and `subscribe`. The client's
 *     other methods that write are listed with the part
 *     of the plan that gives each a screen, so that one more, or one made reachable, is reviewed here. The
 *     twelve modules of a write hand on nothing of the seam: their run-time exports are components and
 *     fixed words.
 */
import { readFileSync } from "node:fs";
import path from "node:path";

import ts from "typescript";
import { beforeAll, describe, expect, it } from "vitest";

import { OPERATOR_READS as READ_PATHS, OPERATOR_WRITES as WRITE_PATHS, operatorShapesOf, renderOperatorShapes, renderShapes, ShapeError } from "../../scripts/generate-shapes.mjs";
import * as table from "../../src/api/generated/operator-shapes";
import { OPERATIONS, type Shape, SHAPES } from "../../src/api/generated/shapes";
import { check, type Checked, WEB } from "./program";
import { conformance, gives } from "./takers";

const READS = "src/api/reads.ts";
const SHELL = "src/operator/Shell.tsx";
const READS_TEXT = readFileSync(path.join(WEB, READS), "utf8");
const SHELL_TEXT = readFileSync(path.join(WEB, SHELL), "utf8");

/** The run-time exports of the seam, each by the signature the checker prints. */
const EXPORTS: Readonly<Record<string, string>> = {
  readDatasets: '(): Promise<ReadOutcome<ReadAnswer<"datasets">>>',
  readDataset: '(dataset: DatasetId): Promise<ReadOutcome<ReadAnswer<"dataset_state">>>',
  readQueue: '(dataset: DatasetId): Promise<ReadOutcome<ReadAnswer<"queue">>>',
  readReplaces: '(dataset: DatasetId): Promise<ReadOutcome<ReadAnswer<"replaces">>>',
  readQueueAt: '(label: ReleaseLabel): Promise<ReadOutcome<ReadAnswer<"queue">>>',
  readChanges: '(session: OpenSession): Promise<ReadOutcome<ReadAnswer<"session_changes">>>',
  readDescriptors: '(session: OpenSession, before: HeldList | null): Promise<ReadOutcome<ReadAnswer<"session_descriptors">>>',
  readDescriptor: '(session: OpenSession, listed: NamedDescriptor): Promise<ReadOutcome<ReadAnswer<"session_descriptor">>>',
  readPreview: '(proposal: OpenProposal): Promise<ReadOutcome<ReadAnswer<"accept_preview">>>',
  readEdit: '(op: "confirm" | "remove", shown: ShownDescriptor, field: ShownField, evidence: string | null): Promise<ReadOutcome<ReadAnswer<"edits_preview">>>',
  readWhole: '(op: "confirm" | "remove_descriptor", shown: ShownDescriptor): Promise<ReadOutcome<ReadAnswer<"edits_preview">>>',
  readText: '(pointer: TypedPointer, shown: ShownDescriptor, text: string, evidence: string | null): Promise<ReadOutcome<ReadAnswer<"edits_preview">>>',
  readKey: '(shown: ShownDescriptor, columns: readonly ShownColumn[] | null): Promise<ReadOutcome<ReadAnswer<"edits_preview">>>',
  refusesText: "no function this module declares",
  heldAt: "no function this module declares",
  REMOVABLE: "no function this module declares",
  editOf: "no function this module declares",
  isStatement: "({ kind }: ShownDescriptor): boolean",
  editsOf: "(shown: ShownDescriptor, { pointer, held }: ShownField): { readonly confirm: boolean; readonly remove: boolean }",
  fieldOf: "no function this module declares",
  wordOf: "<K extends OperatorVocabulary>(text: ServerText, vocabulary: K): WordOf<K> | null",
};

/** The client's reads: thirteen (D462, D465, D467, D475, D480, D481, D483, D486, D489). */
const READING = ["changes", "dataset", "datasets", "descriptor", "descriptors", "preview", "previewEdit", "previewKey", "previewText", "previewWhole", "queue", "queueAt", "replaces"];

/** The client's members the seam may call: the reads, and why a typed text is not sent (D483). */
const ASKING = [...READING, "refusesText"].sort();

/** The client's members the shell may call: to unlock and to forget, and to know which (D462). */
const SHELL_CALLS = ["forget", "subscribe", "unlock", "view"];

/** A function's signature as its declaration writes it, or what an export that is no function
 * declaration is. */
function written(source: ts.SourceFile, symbol: ts.Symbol): string {
  const declaration = symbol.declarations?.[0];
  if (declaration === undefined || !ts.isFunctionDeclaration(declaration) || declaration.getSourceFile() !== source) {
    return "no function this module declares";
  }
  const generics = (declaration.typeParameters ?? []).map((one) => one.getText(source)).join(", ");
  return `${generics === "" ? "" : `<${generics}>`}(${declaration.parameters.map((one) => one.getText(source)).join(", ")}): ${declaration.type?.getText(source) ?? "?"}`;
}

/** The run-time exports of a module, by name, with their signatures. */
function exportsOf(checked: Checked, file: string): Record<string, string> {
  const source = checked.source(file);
  const module = checked.checker.getSymbolAtLocation(source);
  const found = module === undefined ? [] : checked.checker.getExportsOfModule(module);
  return Object.fromEntries(
    found.flatMap((symbol) => {
      const target = (symbol.flags & ts.SymbolFlags.Alias) !== 0 ? checked.checker.getAliasedSymbol(symbol) : symbol;
      return (target.flags & ts.SymbolFlags.Value) === 0 ? [] : [[symbol.name, written(source, target)]];
    }),
  );
}

/** Each use of the operator client in a file that is not `<client>.<member>(...)` with a member of
 * `allowed`, but its import's own name; and how many allowed calls there are, by member. The client is
 * told by its symbol, through any alias; an import of the module by another form is refused. */
function uses(checked: Checked, file: string, allowed: readonly string[]): { wrong: string[]; calls: string[] } {
  const source = checked.source(file);
  const client = checked.checker.getExportsOfModule(checked.checker.getSymbolAtLocation(checked.source("src/api/operator.ts")) ?? never()).find((symbol) => symbol.name === "operator") ?? never();
  const wrong: string[] = [];
  const calls: string[] = [];
  const visit = (node: ts.Node): void => {
    if ((ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) && node.moduleSpecifier !== undefined && ts.isStringLiteral(node.moduleSpecifier) && /(^|\/)(operator|curator)(\.\w+)?$/u.test(node.moduleSpecifier.text)) {
      const typeOnly = ts.isImportDeclaration(node) ? node.importClause?.phaseModifier === ts.SyntaxKind.TypeKeyword : node.isTypeOnly;
      const names = ts.isImportDeclaration(node) && node.importClause?.namedBindings !== undefined && ts.isNamedImports(node.importClause.namedBindings) ? node.importClause.namedBindings.elements : undefined;
      const others = names?.filter((name) => !name.isTypeOnly && (name.propertyName ?? name.name).text !== "operator") ?? [];
      if (!typeOnly && (names === undefined || others.length > 0)) {
        wrong.push(node.getText(source));
      }
      return;
    }
    if (ts.isIdentifier(node)) {
      const local = ts.isShorthandPropertyAssignment(node.parent) ? checked.checker.getShorthandAssignmentValueSymbol(node.parent) : checked.checker.getSymbolAtLocation(node);
      const symbol = local !== undefined && (local.flags & ts.SymbolFlags.Alias) !== 0 ? checked.checker.getAliasedSymbol(local) : local;
      if (symbol === client) {
        const access = node.parent;
        if (ts.isPropertyAccessExpression(access) && access.expression === node && ts.isCallExpression(access.parent) && access.parent.expression === access && allowed.includes(access.name.text)) {
          calls.push(access.name.text);
        } else {
          wrong.push(access.getText(source));
        }
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return { wrong, calls };
}

function never(): never {
  throw new Error("no operator client");
}

/** The operator table's components, and a file that gives each one's `Boxed` type (`B0`, `B1`, ...). */
const COMPONENTS = Object.keys(table.OPERATOR_SHAPES);
const BOXED = "src/probe-boxed.ts";

/** A component's `Boxed` type. */
function boxed(checked: Checked, index: number): ts.Type {
  const module = checked.checker.getSymbolAtLocation(checked.source(BOXED));
  const found = module === undefined ? undefined : checked.checker.getExportsOfModule(module).find((symbol) => symbol.name === `B${String(index)}`);
  if (found === undefined) {
    throw new Error(`no B${String(index)}`);
  }
  return checked.checker.getDeclaredTypeOfSymbol(found);
}

let real: Checked;

beforeAll(() => {
  real = check({
    "src/probe-seam.ts": "export * from './api/reads';\nexport { Shell } from './operator/Shell';\nexport { Operator } from './operator/Operator';\nexport * as writes from './api/writes';\n",
    [BOXED]: `import type { Boxed, components } from "./api";\ntype S = components["schemas"];\n${COMPONENTS.map((name, index) => `export type B${String(index)} = Boxed<S[${JSON.stringify(name)}]>;\n`).join("")}`,
  });
}, 120_000);

describe("(a) reads.ts gives reads alone (D462)", () => {
  it("exports exactly the reviewed functions, by their signatures", () => {
    expect(exportsOf(real, READS)).toEqual(EXPORTS);
  });

  it("names the client only to call one of its thirteen reads and `refusesText`, each once", () => {
    const { wrong, calls } = uses(real, READS, ASKING);
    expect(wrong).toEqual([]);
    expect(calls.sort()).toEqual(ASKING);
  });

  /** What a lazy hand might add to the seam, each a way to the client's writes; `exports` and `uses`
   * say which of the two checks sees it (every one is seen by at least one, and an added export by the
   * first whatever its body). */
  const ADDED: readonly (readonly [string, string, { readonly exports: boolean; readonly uses: boolean }])[] = [
    ["the client itself", "export { operator };\n", { exports: true, uses: true }],
    ["the client under another name", "export const client = operator;\n", { exports: true, uses: true }],
    ["a write, bare", "export const publish = operator.publish;\n", { exports: true, uses: true }],
    ["a write, called", "export async function withdraw(dataset: DatasetId, manifest: string): Promise<void> {\n  await operator.withdraw(dataset, manifest);\n}\n", { exports: true, uses: true }],
    ["a write by a computed member", "export const f = (name: 'publish') => operator[name];\n", { exports: true, uses: true }],
    ["the client spread", "export const all = { ...operator };\n", { exports: true, uses: true }],
    ["the client in a shorthand", "export const held = { operator };\n", { exports: true, uses: true }],
    ["the client destructured", "const { publish } = operator;\nexport const f = publish;\n", { exports: true, uses: true }],
    ["the client bound", "const kept = operator;\nexport const f = () => kept.publish('d');\n", { exports: true, uses: true }],
    ["a read, uncalled (its raw outcome)", "export const raw = operator.queue;\n", { exports: true, uses: true }],
    ["a read's raw outcome, called", "export const raw = () => operator.queue('d');\n", { exports: true, uses: false }],
    ["the maker", 'import { createCurator } from "./curator";\nexport const f = createCurator;\n', { exports: true, uses: true }],
    ["the client's module as a namespace", 'import * as whole from "./operator";\nexport const f = whole;\n', { exports: true, uses: true }],
    ["the client's module re-exported", 'export * from "./operator";\n', { exports: true, uses: true }],
    ["the decoded node of a boxed one", "export { linkedOf };\n", { exports: true, uses: false }],
    ["the word of any list", "export { memberIn };\n", { exports: true, uses: false }],
    ["a write inside, exporting nothing", "void operator.discard('d');\n", { exports: false, uses: true }],
  ];

  it.each(ADDED)("sees %s", (_case, added, seen) => {
    const checked = check({ [READS]: `${READS_TEXT}\n${added}` });
    expect(JSON.stringify(exportsOf(checked, READS)) !== JSON.stringify(exportsOf(real, READS))).toBe(seen.exports);
    expect(uses(checked, READS, ASKING).wrong.length > 0).toBe(seen.uses);
  });

  it.each([
    ["a read that takes a string for a dataset", "readQueue(dataset: DatasetId)", "readQueue(dataset: string)"],
    ["a queue as of a release that takes anything", "readQueueAt(label: ReleaseLabel)", "readQueueAt(label: unknown)"],
    ["a queue as of a release that takes a dataset beside", "readQueueAt(label: ReleaseLabel)", "readQueueAt(label: ReleaseLabel, dataset?: DatasetId)"],
    ["a preview of a proposal's number alone", "readPreview(proposal: OpenProposal)", "readPreview(proposal: OpenProposal[\"id\"])"],
    ["a read that gives the client's outcome", 'readDatasets(): Promise<ReadOutcome<ReadAnswer<"datasets">>>', 'readDatasets(): Promise<ReadOutcome<ReadAnswer<"datasets">> | Outcome>'],
  ])("pins a signature: %s", (_case, from, to) => {
    expect(READS_TEXT).toContain(from);
    expect(exportsOf(check({ [READS]: READS_TEXT.replace(from, to) }), READS)).not.toEqual(EXPORTS);
  });
});

describe("(b) the shell uses the client and hands it to nobody (D462)", () => {
  it("names it only to unlock, to forget and to know which", () => {
    const { wrong, calls } = uses(real, SHELL, SHELL_CALLS);
    expect(wrong).toEqual([]);
    expect([...new Set(calls)].sort()).toEqual(SHELL_CALLS);
  });

  it("exports the reviewed list", () => {
    expect(Object.keys(exportsOf(real, SHELL)).sort()).toEqual(["LOCKED_WORDS", "Shell", "UNLOCKED_WORDS", "UNLOCK_WORDS", "unlockWords"]);
  });

  it.each([
    ["handed to a screen as a prop", "export function Queue({ client }: { readonly client: typeof operator }) {\n  return client.view().locked ? null : null;\n}\nexport const held = <Queue client={operator} />;\n"],
    ["re-exported", "export { operator };\n"],
    ["a write", "export const f = () => operator.publish('d');\n"],
    ["a read past the seam", "export const f = () => operator.queue('d');\n"],
    ["a method handed on", "export const f = operator.withdraw;\n"],
  ])("sees the client %s", (_case, added) => {
    expect(uses(check({ [SHELL]: `${SHELL_TEXT}\n${added}` }), SHELL, SHELL_CALLS).wrong.length).toBeGreaterThan(0);
  });
});

/** The run-time exports of the write seam (D464): each function by its signature, and its values. */
const WRITE_EXPORTS: Readonly<Record<string, string>> = {
  FORGED_WRITE: "no function this module declares",
  SLOW_MS: "no function this module declares",
  fates: "no function this module declares",
  CHANGES_MAX: "no function this module declares",
  POINTS_MAX: "no function this module declares",
  VALUES_MAX: "no function this module declares",
  changesNothing: "no function this module declares",
  prepareAccept: '(preview: Preview): Prepared | NotOffered<"accept">',
  prepareDiscard: '(listing: Listing): Prepared | NotOffered<"discard">',
  prepareEdit: '(preview: EditPreview): Prepared | NotOffered<AskedEdit["op"]>',
  keepsTyped: "(now: boolean): void",
  prepareImport: '({ dataset, file, original, name }: Importing): Prepared | NotOffered<"import_dataset">',
  namesFor: "(replaces: Replaces, file: File, original: string): FileNames | null",
  nameOver: "({ name }: Replaces): Sent | null",
  refusesReimport: '(replaces: Replaces): NotOffered<"reimport"> | null',
  prepareReimport: '(replaces: Replaces, file: File, original: string | null): Prepared | NotOffered<"reimport">',
  prepareOpen: '(state: State): Prepared | NotOffered<"open">',
  preparePublish: '(listing: Listing): Prepared | NotOffered<"publish">',
  prepareReject: '(queue: Queue, proposal: Proposal): Prepared | NotOffered<"reject">',
  prepareTakeOver: '(state: State): Prepared | NotOffered<"take_over">',
  sendPrepared: "(given: Prepared): Promise<Sending>",
};

/** The client's writes the write seam sends (D464, D465, D467, D473, D479): each has its screen; the import's two
 * requests are one prepared write's (D474; `operator.test.ts` holds the lint row). */
const SCREENED = ["acceptProposal", "change", "discard", "importUploaded", "open", "publish", "rejectProposal", "takeOver", "upload"];

/** The client's members the write seam may call (D464, D465). */
const WRITING = [...SCREENED, "behind", "held", "recordedAs", "refuses", "reimporting", "replaceable", "subscribe", "view"].sort();

/** The client's methods that write and that no screen reaches yet, by the part that gives each one its
 * screen (D464): until then none is called from `src/` but by the harness. */
const WAITING: Readonly<Record<string, string>> = {
  withdraw: "M5.5-act-c2",
};

/** The client's members that neither read from nor write to a release: the shell's, the harness's; the
 * name a write is recorded as; why a chosen file can not be imported (D473), what its re-import would be and why there is none (D475), and why a typed text is not sent (D483); and what the client knows of an answer (D465). */
const OTHERS = ["behind", "forget", "held", "install", "recordedAs", "refuses", "refusesText", "reimporting", "replaceable", "subscribe", "unlock", "view"];

describe("(d) writes.ts gives eight writes, and no other is reachable (D464, D465, D467, D473, D479, D481)", () => {
  const WRITES = "src/api/writes.ts";
  const WRITES_TEXT = readFileSync(path.join(WEB, WRITES), "utf8");

  it("exports exactly the reviewed names, its functions by their signatures", () => {
    expect(exportsOf(real, WRITES)).toEqual(WRITE_EXPORTS);
  });

  it("names the client only to send each of its writes, once, to know whose name one is recorded as, what it holds and what an answer is behind, and to hear of a lock", () => {
    const { wrong, calls } = uses(real, WRITES, WRITING);
    expect(wrong).toEqual([]);
    expect([...new Set(calls)].sort()).toEqual(WRITING);
    expect(calls.filter((call) => SCREENED.includes(call)).sort()).toEqual(SCREENED);
  });

  it("every member of the client is a read, a write with a screen, one that waits for its part, or neither", () => {
    const client = real.checker.getExportsOfModule(real.checker.getSymbolAtLocation(real.source("src/api/operator.ts")) ?? never()).find((symbol) => symbol.name === "operator") ?? never();
    const members = real.checker.getTypeOfSymbol(client).getProperties().map((member) => member.name);
    expect(members.sort()).toEqual([...READING, ...SCREENED, ...Object.keys(WAITING), ...OTHERS].sort());
    // Neither seam, nor the shell, names one that waits.
    for (const file of [READS, WRITES, SHELL]) {
      expect(uses(real, file, members).calls.filter((call) => Object.hasOwn(WAITING, call)), file).toEqual([]);
    }
  });

  it.each([
    ["the client itself", "export { operator };\n", true],
    ["a write that waits, called", "export const f = () => operator.withdraw('d', 'x');\n", true],
    ["a write that waits, inside", "void operator.withdraw('d', 'x');\n", false],
    ["the rejection, bare", "export const f = operator.rejectProposal;\n", true],
    ["the discard, bare", "export const f = operator.discard;\n", true],
    ["the publish, bare", "export const f = operator.publish;\n", true],
    ["the opening, bare", "export const f = operator.open;\n", true],
    ["the accept, bare", "export const f = operator.acceptProposal;\n", true],
    ["the change, bare", "export const f = operator.change;\n", true],
    ["the upload, bare", "export const f = operator.upload;\n", true],
    ["the import, bare", "export const f = operator.importUploaded;\n", true],
    ["a member of the client that says what it holds, bare", "export const f = operator.held;\n", true],
    ["a prepared write's request", "export { requestOf };\n", true],
    ["what makes one", "export { make };\n", true],
    ["the class of a prepared write", "export { PreparedWrite };\n", true],
    ["the decoded node of a boxed one", "export { linkedOf };\n", true],
  ])("sees %s", (_case, added, exported) => {
    const checked = check({ [WRITES]: `${WRITES_TEXT}\n${added}` });
    const differs = JSON.stringify(exportsOf(checked, WRITES)) !== JSON.stringify(exportsOf(real, WRITES));
    expect(differs).toBe(exported);
    expect(differs || uses(checked, WRITES, WRITING).wrong.length > 0).toBe(true);
  });

  it.each([
    ["a rejection of a proposal alone, with no queue", "export function prepareReject(queue: Queue, proposal: Proposal)", "export function prepareReject(proposal: Proposal, queue: Queue)"],
    ["a take-over of a session alone, with no state", "export function prepareTakeOver(state: State)", "export function prepareTakeOver(state: State[\"session\"])"],
    ["a discard that takes the state for the listing", "export function prepareDiscard(listing: Listing)", "export function prepareDiscard(listing: Listing | State)"],
    ["a publish that takes the state for the listing", "export function preparePublish(listing: Listing)", "export function preparePublish(listing: Listing | State)"],
    ["an opening of a dataset alone, with no state", "export function prepareOpen(state: State)", "export function prepareOpen(state: State[\"dataset\"])"],
    ["an accept that takes the proposal for the preview", "export function prepareAccept(preview: Preview)", "export function prepareAccept(preview: Preview | Proposal)"],
    ["an edit of a field alone, with no preview", "export function prepareEdit(preview: EditPreview)", "export function prepareEdit(preview: EditPreview | ShownField)"],
    ["an import of a file alone, whatever it is given beside", "export function prepareImport({ dataset, file, original, name }: Importing)", "export function prepareImport({ dataset, file, original, name }: Importing, _pack?: string)"],
    ["a re-import of a dataset alone, with nothing of what it replaces", "export function prepareReimport(replaces: Replaces,", "export function prepareReimport(replaces: Replaces[\"dataset\"],"],
    ["a sending that takes anything", "export async function sendPrepared(given: Prepared)", "export async function sendPrepared(given: Prepared, _again?: boolean)"],
  ])("pins a signature: %s", (_case, from, to) => {
    expect(WRITES_TEXT).toContain(from);
    expect(exportsOf(check({ [WRITES]: WRITES_TEXT.replace(from, to) }), WRITES)).not.toEqual(WRITE_EXPORTS);
  });

  it("the twelve modules of a write export components, hooks that give a boolean or a key of fixed words, and fixed words alone", () => {
    expect(["Reject", "Open", "Session", "Accept", "Import", "Reimport", "Publish", "Released", "Edits", "Sure", "Fate", "LockedFate"].map((name) => Object.keys(exportsOf(real, `src/operator/${name}.tsx`)).sort())).toEqual([
      ["NOT_OFFERED", "Reject", "WORDS"],
      ["NO_OPEN", "Open", "WORDS"],
      ["Ask", "Asking", "Discard", "NO_DISCARD", "NO_TAKE_OVER", "SessionActs", "WORDS"],
      ["Accept", "AcceptButton", "BESIDE", "NO_ACCEPT", "NO_OFFER", "Offer", "REFUSED", "Refused", "WORDS"],
      ["Import", "Imported", "MADE", "NO_IMPORT", "WORDS"],
      ["NO_REIMPORT", "Reimport", "ReimportButton", "WORDS"],
      ["NO_PUBLISH", "Publish", "WORDS"],
      ["LeftOut", "Released", "Skipped", "WORDS"],
      ["Edit", "EditRefused", "Edited", "NO_EDIT", "REFUSED", "WORDS"],
      ["ACTIONS", "CONFIRM_WHOLE", "LABELS", "SAID", "Sure", "TITLES", "UNSENT", "WORDS"],
      ["AGAIN", "ASKS", "BEHIND", "Behind", "EARLY", "Fates", "Keeps", "OWN", "TITLES", "TOLD", "UNCHANGED", "WITHDRAWN", "WORDS", "useBehind", "useHeld", "useSending", "useUnlisted"],
      ["ASKS", "COMPARE", "DROPPED", "EARLY", "LockedFates", "ONE_OF_THEM", "SETTLE", "TOLD", "UNCHANGED", "WITHDRAWN", "WORDS"],
    ]);
  });
});

const DOCUMENT = JSON.parse(readFileSync(path.join(WEB, "../schemas/openapi.json"), "utf8")) as Record<string, unknown>;

/** The document with one value of it replaced, by its path. */
function changed(at: readonly string[], value: unknown): Record<string, unknown> {
  const copy = structuredClone(DOCUMENT);
  let node: Record<string, unknown> = copy;
  for (const step of at.slice(0, -1)) {
    node = node[step] as Record<string, unknown>;
  }
  expect(Object.hasOwn(node, at.at(-1) ?? "")).toBe(true);
  node[at.at(-1) ?? ""] = value;
  return copy;
}

describe("(c) the operator's table (D462)", () => {
  it("holds the reads' paths, and no component it lacks", () => {
    expect([...READ_PATHS]).toEqual([
      ["datasets", "/operator/datasets"],
      ["dataset_state", "/operator/datasets/{dataset}"],
      ["queue", "/operator/datasets/{dataset}/queue"],
      ["replaces", "/operator/datasets/{dataset}/replaces"],
      ["session_changes", "/operator/datasets/{dataset}/session/changes"],
      ["accept_preview", "/operator/datasets/{dataset}/session/proposals/{proposal}"],
      ["session_descriptors", "/operator/datasets/{dataset}/session/descriptors"],
      ["session_descriptor", "/operator/datasets/{dataset}/session/descriptors/{descriptor}"],
      ["edits_preview", "/operator/datasets/{dataset}/session/preview"],
    ]);
    expect(table.OPERATOR_READS).toEqual({ datasets: "Datasets", dataset_state: "DatasetState", queue: "CurationQueue", replaces: "Replaces", session_changes: "DraftChanges", accept_preview: "AcceptPreview", session_descriptors: "DraftDescriptors", session_descriptor: "DraftDescriptorShown", edits_preview: "EditsPreview" });
    const named = [...JSON.stringify(table.OPERATOR_SHAPES).matchAll(/"t":"ref","n":"([^"]+)"/gu)].map(([, name]) => name);
    // The writes (D464, D465, D467, D473, D479): each a POST, with the one status whose body says it was done. An opening
    // and a take-over are not among them: their answer holds the handle, so no walk boxes it (`verdict.ts`).
    expect([...WRITE_PATHS]).toEqual([
      ["change", "/operator/datasets/{dataset}/session/change"],
      ["discard", "/operator/datasets/{dataset}/session/discard"],
      ["import_dataset", "/operator/datasets/{dataset}/import"],
      ["publish", "/operator/datasets/{dataset}/session/publish"],
      ["reimport", "/operator/datasets/{dataset}/reimport"],
      ["reject", "/operator/datasets/{dataset}/proposals/{proposal}/reject"],
      ["upload", "/operator/datasets/{dataset}/uploads"],
    ]);
    expect(table.OPERATOR_WRITES).toEqual({ change: { status: 200, component: "DraftChanged" }, reject: { status: 200, component: "Rejected" }, discard: { status: 200, component: "SessionEnded" }, publish: { status: 200, component: "SessionPublishedOut" }, import_dataset: { status: 200, component: "ImportPublished" }, reimport: { status: 200, component: "ImportPublished" }, upload: { status: 200, component: "Uploaded" } });
    expect(Object.keys(table.OPERATOR_SHAPES).filter((name) => /handle/iu.test(JSON.stringify(table.OPERATOR_SHAPES[name as keyof typeof table.OPERATOR_SHAPES])))).toEqual([]);
    expect(new Set([...named, ...Object.values(table.OPERATOR_READS), ...Object.values(table.OPERATOR_WRITES).map((write) => write.component)])).toEqual(new Set(Object.keys(table.OPERATOR_SHAPES)));
  });

  it("is frozen through and through, and its closed words are the enums of its table", () => {
    const frozen = (value: unknown): boolean => typeof value !== "object" || value === null || (Object.isFrozen(value) && Object.values(value).every(frozen));
    for (const [name, value] of Object.entries(table)) {
      expect(frozen(value), name).toBe(true);
    }
    // Every enum of the table, wherever it stands, and every const, is a vocabulary of the same words, and there is no other.
    const enums = [...JSON.stringify(table.OPERATOR_SHAPES).matchAll(/"t":"enum","v":(\[[^\]]*\])/gu)].map(([, words]) => words);
    const consts = [...JSON.stringify(table.OPERATOR_SHAPES).matchAll(/"t":"const","v":("[^"]*")/gu)].map(([, word]) => `[${String(word)}]`);
    expect([enums.length, consts.length]).toEqual([15, 1]);
    expect(Object.values(table.OPERATOR_VOCABULARIES).map((words) => JSON.stringify(words)).sort()).toEqual([...enums, ...consts].sort());
  });

  it("conforms, node by node, to the Boxed types of the components it holds, none of which gives a raw string or a door", () => {
    const giving = gives(real.program, real.checker);
    const against = (shapes: Readonly<Record<string, Shape>>): string[] => {
      const conforms = conformance(real.checker, shapes);
      return COMPONENTS.flatMap((name, index) => {
        const shape = shapes[name];
        return shape === undefined ? [`${name}: no shape`] : conforms(boxed(real, index), shape, name);
      });
    };
    expect(real.codes(BOXED)).toEqual([]);
    expect(COMPONENTS).toHaveLength(46);
    expect(against(table.OPERATOR_SHAPES)).toEqual([]);
    expect(COMPONENTS.flatMap((name, index) => giving(boxed(real, index), name))).toEqual([]);
    // The control: a member of the table that the types do not have.
    expect(against({ ...table.OPERATOR_SHAPES, LabelState: { t: "rec", p: { label: { t: "str" } }, r: ["label"] } })).not.toEqual([]);
  });

  it("the public table carries no component or word of the operator's own, and is what it was without it", () => {
    // The components both tables hold, by name: one of the operator's own that reached the public table
    // would be a third here (counting only the names the public table lacks would not see it).
    const shared = ["NotEstimableReason", "OutputJson"];
    expect(COMPONENTS.filter((name) => Object.hasOwn(SHAPES, name)).sort()).toEqual(shared);
    const own = COMPONENTS.filter((name) => !shared.includes(name));
    expect(own).toHaveLength(44);
    const text = readFileSync(path.join(WEB, "src/api/generated/shapes.ts"), "utf8");
    expect(own.filter((name) => text.includes(`"${name}"`))).toEqual([]);
    expect(Object.keys(OPERATIONS)).not.toEqual(expect.arrayContaining(["datasets"]));
    expect(renderShapes(DOCUMENT, readFileSync(path.join(WEB, "../schemas/openapi.json"), "utf8"))).toBe(text);
    expect(renderOperatorShapes(DOCUMENT)).toBe(readFileSync(path.join(WEB, "src/api/generated/operator-shapes.ts"), "utf8"));
  });

  const WRITE = ["paths", "/operator/datasets/{dataset}/proposals/{proposal}/reject", "post"];
  const RESPONSES = ["paths", "/operator/datasets", "get", "responses"];
  it.each([
    ["another operation at a read's path", ["paths", "/operator/datasets", "get", "operationId"], "all_datasets"],
    ["a refusal of another component", [...RESPONSES, "401", "content", "application/json", "schema"], { $ref: "#/components/schemas/Datasets" }],
    ["a 200 with a keyword beside its $ref", [...RESPONSES, "200", "content", "application/json", "schema"], { $ref: "#/components/schemas/Datasets", maxProperties: 0 }],
    ["a 200 written in place", [...RESPONSES, "200", "content", "application/json", "schema"], { type: "object" }],
    ["no 200", [...RESPONSES], {}],
    ["a member whose schema the walk cannot check", ["components", "schemas", "LabelState", "properties", "manifest"], { type: "string", format: "digest" }],
    ["a record left open", ["components", "schemas", "LabelState", "additionalProperties"], { type: "string" }],
    ["a word read fail-closed, which this door does not read", ["components", "schemas", "LabelState", "properties", "status"], { $ref: "#/components/schemas/Severity" }],
    ["another operation at a write's path", [...WRITE, "operationId"], "accept"],
    ["a write's refusal of another component", [...WRITE, "responses", "409", "content", "application/json", "schema"], { $ref: "#/components/schemas/Rejected" }],
    ["a write with no 200", [...WRITE, "responses"], {}],
    ["a write's answer whose member the walk cannot check", ["components", "schemas", "Rejected", "properties", "proposal"], { type: "integer", multipleOf: 2 }],
  ])("refuses to generate for %s", (_case, at, value) => {
    expect(() => operatorShapesOf(changed(at, value))).toThrow(ShapeError);
  });

  it("refuses a 201 beside the 200 (a 2xx the seam would read as unreadable)", () => {
    const responses = structuredClone((DOCUMENT["paths"] as Record<string, Record<string, Record<string, unknown>>>)["/operator/datasets"]?.["get"]?.["responses"]) as Record<string, unknown>;
    expect(() => operatorShapesOf(changed(RESPONSES, { ...responses, "201": responses["200"] }))).toThrow(ShapeError);
  });

  it("a document changed at a read's answer changes the table (the generation reads it): a member, a required one, a word", () => {
    const before = JSON.stringify(operatorShapesOf(DOCUMENT));
    for (const [at, value] of [
      [["components", "schemas", "LabelState", "required"], ["label"]],
      [["components", "schemas", "LabelState", "properties", "status", "enum"], ["published"]],
      [["components", "schemas", "Rejected", "required"], ["dataset"]],
    ] as const) {
      expect(JSON.stringify(operatorShapesOf(changed(at, value)))).not.toBe(before);
    }
  });
});
