# CLAUDE.md

aibi is an AI-native system for exploring cohorts in related tables: spreadsheets, files or
database tables. Biomedical data is the reference use case, but the core is domain-agnostic
and domains are added as packs. **`SPEC.md` is the source of truth.** Read §3 (principles)
before changing anything under `core/`. If a change conflicts with the spec, update the spec in
the same PR or don't make the change.

## Status

Milestone M4 (SPEC.md §15) is done (2026-12-13); M1, M2, M3 and M5 are in progress; the roadmap issue lists the
work order and `git log` what has landed. The code is the record of what exists: find a module by its package below,
and read its docstrings and tests. The reference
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
  `withhold_under_k: true`) a re-import never clears (D451), and what a draft changes against its
  base (`changes.py`, D463: every difference is listed or flagged, or the request fails).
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
- `packs/onco/`: the oncology pack (D407), installed by `[packs] modules`: its concepts, validators
  (`OncoTree`, `HGNC`, `NCBIGene`, `SO`), extensions and facet; the importer of a cBioPortal study, which reads
  the clinical files (`study.py`, `clinical.py`, `missing.py`, `build.py`, `importer.py`; D409, D437, D438), the
  MAF and case lists (`mutation.py`, `caselists.py`; D444), structural variants and their site table
  (`structural.py`, `structural_sites.py`; D445, D452, D454), the discrete copy-number matrix (`cna.py`; D446,
  D460), the gene panel matrix and definitions (`panels.py`, `genepanels.py`; D447, D448) and a declared
  assumption for `Mutation_Status` (D450); and the `onco.genomic` leaf kind (`genomic.py`, `properties.py`,
  `required.py`; D455 to D458): a subset of OQL compiled to one `exists` per entry and table, held to a stdlib
  predictor (`tests/packs/onco/genomic_predictor.py`). Read D455 to D458 before changing it. The
  altered-percentage comparison is `compare.existence` over `onco.genomic` predicates (D459:
  `onco.alteration_frequency` is retired, a reserved identifier; its four forms are one table of formulas in
  `tests/packs/onco/test_alteration_frequency.py`, held on every study by the `genomic` job's
  `genomic/test_alteration_frequency_oracle.py`). The pack imports the pack API and, of the
  rest of the core, only what the packs' import-linter contract allows (D438, `tests/packs/test_imports.py`).
- `web/` (D418): the web bundle's package (React, react-router's hash router, Vite 8): the catalogue entry,
  the operator entry and its client, the end-to-end harness, the build's gate and the policy and operator
  matrices. Its rules (D423, D425, the page-object lint, the bundle budget) are in `.claude/rules/web.md`,
  which loads when you touch `web/`.
- Marked suites, which `addopts` deselects and CI runs in jobs of their own (commands under Tooling):
  `tests/core/determinism` (`million`: thread-count determinism over an orchard of a million trees, §9.3,
  D372), `tests/core/domain` (`domain`: grouped coverage, withheld tables and the public queue held to brute
  forces, D449, D451, D453), `tests/core/flagsweep` (D451, D476, D482), `tests/core/histories` (D453),
  `tests/packs/onco/siteclass` (D452, D454, D458) and `tests/packs/onco/genomic` (D455 to D459; a smoke of the
  oracle stays in the default run).

Disclosure under *k* (§8.4) is per analysis and per form; the rules (D379, D383, D384) are in
`.claude/rules/disclosure.md`, which loads when you touch `core/analyses/`, `core/engine/` or `core/catalog/`.
Read them before touching the registry, the views or resolution.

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
uv run pytest tests/core/domain -m domain       # grouped coverage's cells (D449), withheld statements (D451), notes (D453), naming columns (D484), what an edit withholds of them (D485)
uv run pytest tests/core/flagsweep -m flagsweep # the withheld journals (D451), moved ids (D476), kept settings (D482): ~23 minutes
uv run pytest tests/packs/onco/siteclass -m siteclass  # the SV site table's class tests (D452, D454, D458): ~8 minutes
uv run pytest tests/core/histories -m histories # the public queue over label histories (D453): ~8 minutes
uv run pytest tests/packs/onco/genomic -m genomic  # the onco.genomic leaf's oracle and D459's table (D455-D459): about 5 minutes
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

CI runs these in the `webstatic` job, in `webtests` (`npm test` in three shards, by `--shard`), which
`Web checks` (`web`) stands for together, and in `bundles`; the `server` job builds nothing of `web/`. A bundle that outgrows
`web/budget.json` (the measured build and 15%) fails `check-bundle`: measure it again and change
the budget in the same PR, saying why.

## If you touch X, run Y

Each row restates a rule from this file, SPEC.md or CI; the commands are under Tooling. The table is a floor,
not the list: CI runs every job on every pull request.

| You change | Also do |
|---|---|
| A model in `core/schema/`, or a route | Regenerate `schemas/*.schema.json` and `schemas/openapi.json`; then `npm run generate` in `web/` |
| `core/schema/visible.py` | Rewrite `schemas/visible-form.json` under the pinned Python; then `npm run generate` |
| A result envelope; `auth.valid_name` or `encode_operator` | `scripts/export_envelopes.py`; `scripts/export_operator_names.py` (CI fails while stale) |
| A `text()` template or a result's text | Raise `CACHE_WORDING` (`core/schema/output.py`) and write `tests/core/wording.json` and the text-projection golden again with `AIBI_WRITE_GOLDEN=1`; CI compares them with the base's (D374, D399) |
| An analysis's output for the same inputs | Bump its version; the golden id and digest tests fail otherwise |
| `core/engine/` (the evaluator, `sql.py`, `grouped.py`) or `core/analyses/` | `-m million`, `-m domain` and `-m genomic`: the genomic oracle holds the compiler to the evaluator on whole studies by both of D449's paths |
| A table's `withhold_under_k` (`engine/data.py`), grouped coverage (`engine/grouped.py`), import report notes (`catalog/notes.py`) | `-m domain`, `-m flagsweep` and `-m histories` (D449, D451, D453) |
| An onco importer (`cna.py`, `mutation.py`, `panels.py`, `structural.py`, `structural_sites.py`) | `-m siteclass` and `-m genomic`: both import studies through the whole importer (D452, D454, D458) |
| `packs/onco/genomic.py` or an OQL leaf | `-m genomic` (D455 to D459) |
| `packs/onco/{build,clinical,endpoints,facets,importer,validators}.py` | `tests/packs/onco/test_retention_mutants.py -m mutation` (D438; CI's `mutation` job) |
| `CLAUDE.md`, `README.md` or the M4 row, D70, D407, D455, D458, D459 or Q1 of `SPEC.md` | `tests/packs/onco/test_alteration_frequency.py::test_the_exit_is_reworded_and_no_stale_text_is_left` reads them: `CLAUDE.md` must still name D459 and `test_alteration_frequency.py`, `README.md` D459, and every line of `SPEC.md` that names `alteration_frequency` D459 |
| D422's row of `SPEC.md` or a row its tests also read (D247, D265, D278, §14, the count of rendered keywords), a pin it cites (listed in `tests/core/pin_table.py`), or anything the tests that read D422 import from `aibi.core` or read as text (the docstring of `core/mcp/calls.py`) to render or check its sentences (the place limits and the retry, rate and described-column defaults, the keyword lists, a core analysis's `params`) | From `server/`, every test that reads D422 (`grep -rl --include='*.py' D422 tests`; some hits only mention it) and every file `pin_table.py` names, before the push, with `tests/core/test_pins.py` (it checks a pin's source text; that a pin runs is checked only when the pin itself runs): D422's sentences, its list of pins and its pins' needles are held by tests, and a pin added to the SPEC list needs its needles in `pin_table.py` (PRs 209 and 211) |
| Anything under `web/` | The web gates under Tooling; a bundle over `web/budget.json` is measured again in the same PR |

## Working on issues

- Plan before coding: read the spec sections the issue cites, write the plan (modules, tests,
  open decisions) into the PR description, then implement.
- After a PR is written, review it and fix what the review finds before asking for review, with
  the depth scaled to risk (issue #2, "Review", has the full rules). A PR touching security,
  disclosure, erasure or untrusted input gets at least two cold rounds with probes and a mutation
  pass over the changed code. Any other PR gets one cold round, and a second only if the first
  finds a blocker or major. When a finding is another instance of an earlier one (in this PR or a
  lower one), fix the class, with a test that covers it, not the instances. If round 3 still finds
  a blocker or major in the same area, stop: redesign or split the PR and restart at round 1, or,
  when the fix is bounded, run one verification round (round 4: the diff since round 3 only; a
  blocker or major there means redesign or split, never a round 5). Record the choice in the PR
  and in #31. Sign-off means the last round found no blocker or major and its minor fixes are
  pushed with CI green.
- Open the PR from `.github/pull_request_template.md` and fill every section (write "n/a" with a
  reason where one doesn't apply). Run `/retro` (`.claude/skills/retro/`) after a PR merges and at
  the end of a milestone; a new rule in this file must meet its earned-rules bar.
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
  conversation twice.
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
- **Read the real files before settling a grammar, a bound or a refusal that a real study would meet.**
  State in the plan and the PR which outcomes the real data decides and which stay unknown.
- **Never check real study data in** (CC BY-NC-ND 4.0: the probe, not the repository): keep it in the
  scratchpad, and let tests use synthetic fixtures that have the real files' shapes.

## Conventions

- Pydantic models in `core/schema/` are the single definition of every descriptor, document and
  result shape; JSON Schema, OpenAPI, MCP tool schemas and TS types are generated from them.
- Commit messages: `type: description` (`feat`, `fix`, `docs`, `refactor`, `test`, `chore`).
- Branch from `main`; open a draft PR early. Never merge a PR unless asked to.
- A test that claims how a cost grows (a timing, a ratio, a count of work), or that a rule holds for a class
  of inputs, is written from its mutants or from an enumerated domain with an oracle that does not read the rule:
  `.claude/rules/tests.md`, which loads when you touch `server/tests/` or `web/tests/`.
