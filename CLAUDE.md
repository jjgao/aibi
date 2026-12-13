# CLAUDE.md

aibi is an AI-native system for exploring cohorts in related tables: spreadsheets, files or
database tables. Biomedical data is the reference use case, but the core is domain-agnostic
and domains are added as packs. **`SPEC.md` is the source of truth.** Read §3 (principles)
before changing anything under `core/`. If a change conflicts with the spec, update the spec in
the same PR or don't make the change.

## Status

Milestone M4 (SPEC.md §15) is done (2026-12-13); M1, M2, M3 and M5 are in progress; the roadmap issue lists the
work order and `git log` what has landed. The code is the record of what exists: find a module by its package below,
and read its docstrings and tests rather than a history of the milestones. The reference
evaluator defines the semantics and the SQL compiler agrees with it (§13.3), and every analysis with
a golden test is held to R where a reference fixture exists (`tests/core/analyses/reference/`).

- `core/schema/`: the models of M0 (identifiers, analysis documents, descriptors, results, cohort
  counts, caveats, refusals, the pack API, whose `PackRegistry` keeps core-made copies of what a pack
  gives and hands out `Hook`s, one guard (`guards.py`, `copiers.py`) for each call of pack code),
  `digests.py`, which hashes and digests, `vocabulary.py`, the form renderer's partition of the
  2020-12 keywords (`schemas/vocabulary.json`, D422), and `visible.py`, D312's code-point classes,
  which the server's page and the web share (`schemas/visible-form.json`, D428).
- `core/store/`: blobs, raw snapshots, typed tables, manifests, the app DB, pins, the sweep, erasure,
  the validation gate, the release lifecycle (operation slots, curation sessions with handles, the
  proposal and curation queues), the checks of every descriptor write against the installed packs
  (`writes.py`: extensions, ontology codes, concepts), catalogue statistics (`statistics.py`), the
  derivation log (`derivations.py`, read by `Store.explain`) and the result cache (`cache.py`,
  `Store.results`), the coverage and scope links erasure follows (`links.py`), and the carry of
  curation at a re-import (`carry.py`), whose narrowing fields (`NARROWING_FIELDS`: a table's
  `withhold_under_k: true`) a re-import never clears (D451).
- `core/importers/`: confinement, archives and the upload area, CSV/TSV, workbooks, Parquet and
  database snapshots (read in a worker process that can be killed), `import_dataset` and
  `reimport_dataset`, `checks.py`, which takes a pack importer's result apart before any validator,
  and `reshaped.py`, which records a table a pack's importer unpivoted and has the core rebuild it.
- `core/api/`: the HTTP application: configuration, one request-protection middleware in front of
  every router and mount, refusals as the one error shape, `aibi-server`, `POST /api/tools/<name>`,
  the read-only catalogue pages (`page.py`, `markup.py`, `chrome.py`; HTML without a script),
  `packs.py`, which installs the packs the configuration's `[packs] modules` names, and `bundle.py`,
  which serves the built web bundle; protection records one classification of each request
  (`core/classify.py`, D414) and everything after it reads that record; `openapi.py` (with
  `openapi_normalise.py`, `openapi_vocabulary.py`) generates the OpenAPI document (D416).
- `core/operator/`: the operator router behind the curator token, and `aibi`, the operator CLI,
  which talks to it over HTTP only.
- `core/catalog/`: the catalogue and the service functions of the public tools (`search_catalog`,
  `describe_dataset`, `describe_column`, `curation_queue`, `propose_descriptor`,
  `validate_document`, `count_cohort`, `explain`, `list_analyses` (typed entries),
  `list_leaf_kinds`, `run_analysis`); `core/mcp/` serves them at `/mcp`. `served.py` bounds what
  the two listings serve alike to every call, checked once by the loader for `check` and `serve`.
  `notes.py` is the public queue's rule for import report notes under *k* (D453: `NOTE_READS`,
  total over the note kinds; where a table is withheld no note its rows can decide is served,
  a note on a `rel:`, `cov:` or `ep:` subject judged in the served label and every label before
  it (`Lineage`; any earlier label withdrawn, judged from the label table and never read, or
  unreadable: incomplete, so left out; each label's touches in the bounded `TOUCHES`), and
  the rest are numbered by rank); the operator's queue is the report as written.
- `core/engine/`: canonicalisation, ids and counts, the reference evaluator, the SQL compiler
  (`sql.py`; `grouped.py` admits grouped coverage to its one-group path, D449), the worker
  that runs a document's queries in a child process (the server's process never loads
  DuckDB), readbacks, the disclosure pass over cohort counts (`suppression.py`), the one
  builder of a declared assumption's caveat (`assumed.py`, D450), and in `data.py` the one
  reading of a table's `withhold_under_k` (`withheld_tables`: under *k* the catalogue serves
  none of its statistics, the compiler is told none of its rows, D449, the public queue serves
  none of the notes its rows decide, D453) and the one predicate of
  which tables may be the unit (`Units`), which resolution and applicability share (D451; every
  descriptor field derived from any table's rows is still served under *k*, a stated gap, so a
  pack that flags a table declares all of them from the format, never infers them from rows).
- `core/analyses/`: the registry and applicability (a per-call index of the release, D420), phase 2
  of canonicalisation (`views.py`), result envelopes, charts, disclosure of predicate counts, and
  the analyses: `compare.existence`, `summary.distribution`, `summary.members`, `compare.columns`,
  `survival.km`, `survival.cox` and a pack's analyses (`packs.py`). Their statistical methods
  (`stats.py`, `timetoevent.py`, `coxfit.py`, `coxph.py`, `cone.py`, `cox.py`) are held to R, with
  `ieee.py` doing their arithmetic as C does.
- `packs/onco/`: the oncology pack (D407), installed by `[packs] modules`: its concepts, the `OncoTree`,
  `HGNC`, `NCBIGene` and `SO` validators, its dataset, table and column extensions and its facet, and the
  importer of a cBioPortal study's clinical files with its validator (`study.py`, `clinical.py`,
  `missing.py`, `build.py`, `importer.py`; D409, D437, D438), its MAF and case lists (`mutation.py`,
  `caselists.py`; D444), structural variants (`structural.py`; D445) and their sites, a table of two
  rows an event that the pack flags `withhold_under_k` and declares from the format alone
  (`structural_sites.py`, a second pass over the file's bytes; D452), discrete copy-number matrix
  (`cna.py`; D446; a row the loader keys as an earlier row's ignored as the loader ignores it and
  counted in the report, D460), gene panel matrix (`panels.py`; D447, a table) and gene panel definitions, which
  give the MAF its grouped coverage and row-kind filter (`genepanels.py`; D448) and the site table
  its grouped coverage by the matrix's `structural_variants` column, with no filter (`sv_coverage`;
  D454); a category `Mutation_Status` declares the owner's assumption of its `NA` and empty cells
  (`mutation.status_reading`; D450, slice C2); and the `onco.genomic` leaf kind (`genomic.py`; D455,
  M4.3-1, and D456, M4.3-2a): a subset of OQL compiled to one `exists` per entry and table over the mutations, the
  copy-number calls and the structural variant sites, the filter path reading the MAF's row-kind
  filter and the no-coverage path the pack's ASCII-case lists, `HOMDEL` refused while the matrix
  lists `-1.5` (since 0.14.0 only where it holds one, `build.cna_levels`) unasserted, held to a
  stdlib predictor (`tests/packs/onco/genomic_predictor.py`); its skip set the leaf's `skip`, else
  the study's `variant_classification_filter`, a member of the mutations table the importer always
  writes as cBioPortal's loader reads the meta (`properties.py`, a port of JDK 21's
  `Properties.load` held to a pinned table of Java's outputs, `fixtures/onco/properties/`), else the
  loader's default, the members the leaf requires declared in one registry (`required.py`, class
  rule A); every clause it emits lifted `assessed` over the patient coverage the importer declares
  beside `rel:samples.<patient id>` (`cov:samples.<patient id>`, `parents: "all"`, with the
  relationship's status, and not at all where a patient has no sample; D457, M4.3-2b), so that for
  each table a term reads a patient is TRUE if one of its samples is and FALSE if a sample was
  assessed for that table and every sample assessed for it is FALSE, the entries joined by OR; and
  its profiled terms `MUT_PROFILED` and `SV_PROFILED` (D458, M4.3-2c), each a `covered` clause over
  its table's grouped coverage, answered only where the table's `all_assessed` member, which the
  importer declares from the gene panel matrix and the sample file and never from a row
  (`build.mutations_assessed`, `build.sites_assessed`), says every sample has a defined panel,
  `CNA_PROFILED`, a bare `PROFILED` and a leaf mixing profiled and alteration terms refused; the
  flags join the filter in rule A's registry. It
  imports the pack API and, of the rest of
  the core, only what the packs' import-linter contract allows: `aibi.core.schema`,
  `aibi.core.importers.errors` and `infer`, `aibi.core.store.sources` and `build` (D438,
  `tests/packs/test_imports.py`).
  The altered-percentage comparison is `compare.existence` over `onco.genomic` predicates (D459:
  `onco.alteration_frequency` is retired, a reserved identifier); its four forms are one table of
  formulas in `tests/packs/onco/test_alteration_frequency.py`, held on every study by the
  `genomic` job's `genomic/test_alteration_frequency_oracle.py`.
- `web/` (D418): the web bundle's package (React, react-router's hash router, Vite 8), so far a
  skeleton of fixed words: the catalogue entry (`src/catalogue/`, with a lazy not-found screen)
  and the operator entry (`src/operator/`, which reads nothing from its URL: the token's shell,
  the forget action, the confirmation step), the operator's client (`src/api/curator.ts`; the
  page's one, `src/api/operator.ts`, which the index never re-exports; the token, the CSRF token
  and handles in its closure alone, the epoch, the idle lock: read D423 before touching it; its four
  flows that send an id back take the decoded node and check its provenance, a private-field brand
  stamped as `decode` reads a 2xx answer (`origin.ts`, `provenance.ts`, the grammar in `ids.ts`):
  read D425 before touching them; the lint
  takes the page's objects, `window`, `location`, `history`, `navigator` and `document`, by member
  access alone, by name and by type (`aibi/page-objects`, whatever a value is called, its lists held against `lib.dom` by
  `tests/gates/page-types.test.ts`), and bans the channels out of the page's memory), the
  end-to-end harness (`src/harness/`, in `dist-e2e/` alone, never showing a secret), the build's
  gate (`plugins/gate.ts`: no harness in production, an allow-list for the operator entry's graph,
  no operator module in the catalogue's), `scripts/check-bundle.mjs` (names, hashes, caps, the
  budget, then the real loader) and `scripts/check-licenses.mjs`, and the policy and operator
  matrices (`e2e/`: Playwright against the built bundles served by the real server; a token is
  entered with `locator.evaluate`, never `fill`, whose step title holds the value, and
  `scan-reporter.ts` fails the run on a secret in the report or in the run's output).
- `tests/core/domain/`: grouped coverage's one-group path (D449) held to the evaluator over a
  derived domain, and its cost cells against main's path, the statements' brute force of a
  table withheld under *k* (D451), and the public queue's class test at full width with the
  containment brute force and the repointing brute force, and the per-unit calibration over a
  coverage of a withheld child with the pure brute force to 12 units (D453); they carry the
  `domain` marker, which `addopts` deselects, and CI runs them in a job of their own.
- `tests/core/flagsweep/`: the sweep through the tools of every journal of up to four
  transactions whose entries are withheld under *k* (D451; a coverage over the withheld child is
  held per unit by `tests/core/catalog/test_unit_answers.py`, not swept); it carries the
  `flagsweep` marker, which `addopts` deselects, and CI runs it in a job of its own.
- `tests/core/histories/`: the public queue's brute force over label histories (D453), every
  surface at *k* 2 to 5 of every label of 100 histories; it carries the `histories` marker, which
  `addopts` deselects, and CI runs it in a job of its own.
- `tests/packs/onco/siteclass/`: the structural variant site table's class tests, every surface under
  *k* = 2 to 5 of studies imported with and without the table (D452), with and without its
  coverage (D454), and its `all_assessed` flag with `SV_PROFILED`'s counts (D458); they carry the
  `siteclass` marker, which `addopts` deselects, and CI runs them in a job of its own.
- `tests/packs/onco/genomic/`: the `onco.genomic` leaf held to its independent predictor on whole
  studies at both units (the SQL compiler to the evaluator by both of D449's paths), and its shape
  brute force (D455); they carry the `genomic` marker, which `addopts` deselects, and CI runs them
  in a job of its own (`test_genomic.py` keeps a smoke of the oracle in the default run).
- `tests/core/determinism/`: thread-count determinism tests (§9.3, D372) over an orchard of a
  million trees; they carry the `million` marker, which `addopts` deselects, and CI runs them in a
  job of their own.

Disclosure under *k* (§8.4) is per analysis and per form: `registry.CoreAnalysis` states the class and
`withheld_forms` the forms withheld under any *k*. Row counts (`count: "rows"`) are withheld under
any *k* (D379: `registry.withheld_form`, `views._withheld_form`). Category memberships (`each:
"category"`) are disclosed under *k* only on a list or one open down step from the unit to another
table (D383, D384: `disclosure.membership_shown`, `resolve.open_path`, `resolve.open_step`,
`resolve.GATE_CHECKS`), and are otherwise withheld (`distribution.withheld_under_k`). Read those
before touching either.

## Non-negotiables

These come from SPEC.md and are the easiest to break by accident:

- **The core knows nothing about any domain.** No patients, samples, genes or assays in
  `aibi.core`, and `aibi.core` never imports from `aibi.packs`. If a pack needs something the
  extension points don't offer, add a domain-neutral extension point to the core in its own
  change, with a non-biomedical test.
- **Never** accept SQL from a client or a model, and never build SQL by string concatenation.
  Build SQLGlot expressions; every identifier must come from a descriptor.
- **Missing is not negative.** Query logic is three-valued (§6.3). No related rows means
  "none" only where coverage makes the row closed (§6.5). Never drop, impute or reclassify a
  missing observation without counting it, by reason, in the result. The one exception is the owner's
  named declared assumption (SPEC §3 P2, D450): a column's declared tokens read as one present value,
  stated by `ASSUMED_VALUES` in every output that reads the column.
- **The reference evaluator defines the semantics** (§13.3). The SQL compiler must agree with
  it; when they disagree, fix the spec and both.
- **Never pick a join path silently.** Ambiguous paths through the table graph are refused.
- **No user-chosen name survives canonicalisation** (§7.6). Ids and digests never depend on
  cohort names, notes, JSON key order or rendered text.
- **Operator operations are never tools** (§11.2): import, curation sessions, accepting
  proposals, withdrawal and erasure go through the operator router or CLI with the curator token.
- **Secrets stay put** (D261, D267, D269): the curator token, session handles, erasure keys and
  the CSRF key never appear in URLs, logs, refusals, responses (but the handle `open` and
  `take-over` return), `repr`s or exception messages. The token travels only in `Authorization`,
  handles and keys only in request bodies; tests scan for them.
- **Every result carries its derivation** (§8). Every proportion is an object with numerator,
  denominator and denominator definition, never a bare number.
- **Refuse rather than approximate.** Unsupported input fails with an error that lists what is
  supported.
- **Analyses are only reachable through the registry** (§9). A new analysis is a registry entry
  plus an implementation plus golden tests. Numbers that enter a digest are never aggregated
  with DuckDB DOUBLE aggregates, and never non-finite (§8.2, §9.3).
- **Every analysis has a disclosure class** (§8.4, D353): `disclosed`, citing the §8.4 rule that
  protects what it shows, or `refused` under any *k*. A core analysis states it in
  `registry.CoreAnalysis`; a pack's is always `refused`. An analysis leaves `refused` only with a
  §8.4 rule and a brute force in the same PR.
- Changing an analysis's output for the same inputs requires bumping its version; the golden
  id and digest tests will fail otherwise, and that failure is the point.
- Readbacks are generated from templates, never by a model.
- **Text from data is never an instruction** (A6, §14): labels, definitions, cell values and
  notes are rendered as plain text and treated as data.
- The assistant uses only the public MCP tools.

## Layout (from M0)

```
server/src/aibi/core/{schema,store,importers,catalog,engine,analyses,api,mcp,operator,assistant}
server/src/aibi/packs/onco/
server/tests/core/        # must pass with no pack registered
server/tests/packs/onco/
web/                      # the web bundle's package (D418): src/, plugins/, scripts/, tests/, e2e/
fixtures/
schemas/                  # generated JSON Schemas, checked in
```

## Tooling (from M0)

Python ≥ 3.12.6 with uv. Before pushing, run from `server/`:

```bash
uv run ruff check . && uv run ruff format --check .
uv run pyright
uv run lint-imports      # core must not import packs; the service layers no web framework
uv run pytest tests/core # the core suite must load no pack; it fails if one is loaded
uv run pytest
uv run pytest tests/core/determinism -m million  # a million rows: about 5 minutes and 4 GB
uv run pytest tests/core/domain -m domain       # grouped coverage's cells (D449), withheld statements (D451), notes (D453)
uv run pytest tests/core/flagsweep -m flagsweep # the withheld journals through the tools (D451): ~11 minutes
uv run pytest tests/packs/onco/siteclass -m siteclass  # the SV site table's class tests (D452, D454, D458): ~8 minutes
uv run pytest tests/core/histories -m histories # the public queue over label histories (D453): ~8 minutes
uv run pytest tests/packs/onco/genomic -m genomic  # the onco.genomic leaf's oracle and D459's table (D455-D459): 319 s locally (149 s the table, 143 s the leaf's oracle, 25 s its shape brute force), 134 s on CI at D456
uv run pytest tests/core/measurement -m measurement -s  # by hand: page-load costs, ~4 minutes
```

`addopts` deselects the `million`, `measurement`, `mutation`, `domain`, `flagsweep`, `siteclass`,
`histories` and `genomic` tests, so without `-m million` (`-m domain`, `-m flagsweep`,
`-m siteclass`, `-m histories`, `-m genomic`) that directory selects nothing (pytest exits 5).

Keep command output out of the context. Run each gate above quietly and read only the end, keeping
pytest's exit status (a pipe to `tail` would hide it):
`set -o pipefail; uv run pytest -q --tb=short tests/core 2>&1 | tail -n 30`, and
`uv run ruff check --quiet .`. The full `uv run pytest` takes long enough to run in the
background, to a file in the session's scratchpad directory (`… > <scratchpad>/pytest.log 2>&1`),
whose tail you then read;
`tail` writes nothing until the command ends, so a pipe into it loses everything if the command
is killed. When a run fails, rerun just the failing test (`uv run pytest path::test -x --tb=short`,
with `-m million` for a determinism test, which `addopts` otherwise deselects even by node id)
rather than the suite, and never `cat` a log or a large file: grep it or read the lines you need.
Run a noisy job (the `million` tests, a survey) in a subagent, or in the background to a file.

Run a server and operate it (see `server/aibi.example.toml`):

```bash
uv run aibi-server new-token                        # a curator token, and the hash to configure
uv run aibi-server serve --config aibi.toml
AIBI_TOKEN=… AIBI_OPERATOR="Your Name" uv run aibi status
```

After changing a model in `core/schema/` or a route, regenerate the checked-in JSON Schemas and
the OpenAPI document; a test fails while either is stale:

```bash
uv run python -m aibi.core.schema.export ../schemas   # schemas/*.schema.json, visible-form.json
uv run python -m aibi.core.api.openapi ../schemas     # schemas/openapi.json (generated, never served)
```

`schemas/visible-form.json` is D312's code-point classes (`core/schema/visible.py`, D428) under the
writer's Unicode version, which it records: write it under the pinned Python
(`server/.python-version`; its test compares under that version alone), then run
`npm run generate` in `web/`, which writes `src/api/visible-ranges.ts` from it.

Frontend (`web/`): React + TypeScript + Vite; API types are generated from the server's
OpenAPI document (`schemas/openapi.json`), not written by hand, but for the one exception SPEC
§12.4 records: three JSON-value types and `ServerNumber`, which the generated types reach through
the document's `x-aibi-json` and `x-aibi-server-number` marks (`src/api/json.ts`, `src/api/box.ts`;
D416, D419). After changing the document, run `npm run generate`; after changing a result envelope,
`uv run python scripts/export_envelopes.py` in `server/`, and after changing the operator name's
rules (`auth.valid_name`, `encode_operator`), `uv run python scripts/export_operator_names.py`
(CI fails while any is stale).
Node is pinned in `web/.nvmrc` and every package exactly in `package.json` and its lockfile (v3);
install scripts never run. From `web/` (the matrix starts the real server from `server/.venv`, so
run `uv sync` in `server/` first):

```bash
npm ci --ignore-scripts
npm run licenses && npm audit --omit=dev --audit-level=high
npm run generate:check   # src/api/generated/ is what schemas/openapi.json gives (npm run generate writes it)
npm run typecheck && npm run lint && npm test   # tsc (no skipLibCheck), ESLint, Vitest
npm run build       # dist/ under umask 022 through the build's gate, then check-bundle --mode prod
npm run build:e2e   # dist-e2e/ (with the harness), then check-bundle --mode e2e
AIBI_CHROMIUM=/path/to/chrome npm run e2e     # the policy matrix; CI installs its own Chromium
```

CI's `web` job runs these; the `server` job builds nothing of `web/`. A bundle that outgrows
`web/budget.json` (the measured build and 15%) fails `check-bundle`: measure it again and change
the budget in the same PR, saying why.

## Working on issues

- Plan before coding: read the spec sections the issue cites, write the plan (modules, tests,
  open decisions) into the PR description, then implement.
- After a PR is written, review it and fix what the review finds, for at least two rounds,
  before asking for review.
- Subagents are defined in `.claude/agents/`, each with its model and tools: `cold-reviewer`
  (Opus) for every cold review of a plan or code, carrying issue #2's rules (a cold plan review
  before code; probes and a mutation pass in every round for security, disclosure, erasure or
  untrusted input; the round cap and the verification round after it); `fixer` (Sonnet) for applying settled decisions, restacks and
  gates; `surveyor` (Sonnet) for surveys. Don't override their `model` per call. Their tools
  include no GitHub write tool, but they keep Bash and Write, so "never push, post or merge"
  (and, for the reviewer and the surveyor, "edit nothing tracked") holds by instruction. The
  main thread therefore records `git ls-remote origin refs/heads/<branch>` before delegating,
  checks it is unchanged and reviews every result before anything is pushed.
- Session hygiene: one issue per session. In a delegation prompt, name the files and the SPEC
  sections the subagent should read, so they are read once; don't paste a file or a log into the
  conversation twice. For the operator who starts the session (the agent can't do these): pick the
  model and effort before the first turn, since changing either mid-session breaks the prompt
  cache; check `/context` in a fresh session and turn off connectors the work doesn't use; before
  a long break `/compact` while the cache is warm; between issues `/rename`, then `/clear`.
- Stacked PRs: when the parent gets new commits, rebase the child onto it and push. After the
  parent is squash-merged, change the child's base to `main` (GitHub retargets it only if the
  parent's branch is deleted), replay only the child's own commits onto `main` with
  `git rebase --onto main <parent branch> <child branch>` (the parent's branch still holds the
  commits the squash replaced), and push; retargeting alone doesn't re-run CI.

## Real data for plans and probes

The owner's standing permission (2026-11-21): real public cBioPortal data may be read to plan and to
probe, never to ship.

- **Gene panel definitions:** `https://github.com/cBioPortal/datahub/tree/master/reference_data/gene_panels`
  (63 files, `data_gene_panel_<name>.txt`, including the five msk_chord panels `impact341`, `impact410`,
  `impact468`, `impact505` and `heme400`). The files are Git LFS objects: a clone (`add_repo` with read
  access, then a sparse `GIT_LFS_SKIP_SMUDGE=1` clone) holds only pointer stubs, so fetch the bytes from
  `https://media.githubusercontent.com/media/cBioPortal/datahub/master/reference_data/gene_panels/<file>`.
- **Study data (clinical, MAF, SV, CNA, panel matrix, derived tables):** through the cBioPortal MCP server
  (`get_study_guide`, `clickhouse_list_table_columns`, `clickhouse_run_select_query`) when it is connected
  and authorised; the datahub study files are LFS stubs too and are fetched the same way.
- **Study archives:** a whole study (MAF and SV bodies included) is `https://datahub.assets.cbioportal.org/<study>.tar.gz`
  (for example `msk_chord_2024`, `gbm_tcga_pan_can_atlas_2018`); a panel study's archive holds no gene panel definitions.
- **Read the real files before settling a grammar, a bound or a refusal that a real study would meet** (the
  five panel files each carry a `number_of_profiled_coding_base_pairs` key that a first plan refused).
  State in the plan and the PR which outcomes the real data decides and which stay unknown.
- **Never check real study data in** (CC BY-NC-ND 4.0: the probe, not the repository): keep it in the
  scratchpad, and let tests use synthetic fixtures that have the real files' shapes.

## Conventions

- Pydantic models in `core/schema/` are the single definition of every descriptor, document and
  result shape; JSON Schema, OpenAPI, MCP tool schemas and TS types are generated from them.
- Commit messages: `type: description` (`feat`, `fix`, `docs`, `refactor`, `test`, `chore`).
- Branch from `main`; open a draft PR early. Never merge a PR unless asked to.
