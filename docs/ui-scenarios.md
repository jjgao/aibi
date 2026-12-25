# UI scenarios: biai's end-to-end tests and what aibi does about each

SPEC §15 makes M5's exit "the in-scope subset of biai's e2e scenarios, listed in `docs/ui-scenarios.md`
(dashboards and map charts excluded), passes". This is that list: the 40 tests of `jjgao/biai` `tests/e2e/`
at commit `0f7be63`. **Listed is not passing.** Display row R95 holds the proof at M5.6 (SPEC D427,
Appendix C); until then a disposition is a proposal, unless its `decided by` says otherwise.

Row R88 (M5.5-import, D462) covers the browser's import screens.

## How to read the table

- **disposition:** `same` (aibi does what the test does, though not in the same words), `adapted` (the same
  need, met another way), `out`, or `open`.
- **settled by:** the SPEC sections, principles, decisions or display rows that say whether aibi has the
  capability, or `none`.
- **decided by:** `§15` (its two named exclusions), `owner: <comment URL>` or `proposed`.
- **drops:** what the biai test asserts that aibi will not, or `none`. A word in capitals is one of the
  shared losses below. Completeness was reviewed against every `expect` line, and is not checked by a test.
- **question:** required on an `open` row; on another row, the answer that would change it.

Scope and loss are separate. A row is `open` when no SPEC section or decision says whether aibi has the
capability, and the owner has not answered. A lost assertion on a decided capability is a drop, never a
reason to leave the row open: confirming a row confirms its drops. A question whose answer would amend SPEC
does not open a row. A row is `out` only under §15's named exclusions or an owner's answer.

## Shared losses

- **AUTO:** opening a table draws a Plotly chart for every column, unasked.
- **CHIPS:** an "Active Filters:" row of removable chips.
- **CLICK:** a filter is made by clicking a chart.
- **TABS:** a dataset's tables, and its dashboard, are tabs.
- **TOTALS:** each table shows its filtered and total row counts.
- **INSTANT:** an edit takes effect at once, with no publish.

## Scenarios

| id | biai test | disposition | settled by | decided by | in aibi | drops | owners | rows | question |
|---|---|---|---|---|---|---|---|---|---|
| S01 | advanced-filters.spec.ts: numeric range filter with custom min/max | adapted | §15, §6.4 | proposed | a range condition in the builder | the chart card's From/To popover; CHIPS; TOTALS; AUTO | M5.3-rest | | |
| S02 | advanced-filters.spec.ts: NOT filter toggle on categorical filter | adapted | §15, §6.3 | proposed | negate a condition | a NOT badge toggled on a chip; CHIPS; CLICK; AUTO | M5.3-rest | | |
| S03 | advanced-filters.spec.ts: remove individual filter via chip close button | adapted | §15 | proposed | remove a condition | the chip's close button; CHIPS; CLICK; AUTO | M5.3-min | | |
| S04 | chart-types.spec.ts: histogram renders for numeric columns | adapted | §9.5, §8.5 | proposed | `summary.distribution`'s chart of a column | AUTO | M5.C | R30 | |
| S05 | chart-types.spec.ts: pie chart renders for categorical columns with few values | adapted | §9.5, §8.5 | proposed | the server's chart of categories | a pie; AUTO | M5.C | R30 | |
| S06 | chart-types.spec.ts: bar chart renders for categorical columns with many values | adapted | §9.5, §8.5 | proposed | the server's chart of categories | a map as an alternative to the bars; AUTO | M5.C | R30 | |
| S07 | chart-types.spec.ts: map chart renders for geographic state columns | out | §15 | §15 | map charts are excluded; the test also passes on bars, which S06 covers | none | | | |
| S08 | chart-types.spec.ts: charts respond to filter interactions | adapted | §15 | proposed | live counts and a new run | CLICK; CHIPS; TOTALS; a chart redrawn in place | M5.3-rest, M5.C | R40b | |
| S09 | count-by.spec.ts: count-by dropdown shows parent table options for child table | adapted | §7.1 | proposed | the unit is chosen in the document | a count-by menu on each chart; AUTO | M5.3-min | | |
| S10 | count-by.spec.ts: selecting parent count-by updates chart labels | adapted | §7.1, §7.7 | proposed | readbacks and results name the unit | the chart button's title; AUTO | M5.3-min, M5.C | | |
| S11 | count-by.spec.ts: count-by selection persists after tab switch | adapted | §7.1 | proposed | the document holds the unit | TABS; the chart button's title; AUTO | M5.3-min | | |
| S12 | count-by.spec.ts: count-by affects filter aggregation | adapted | §7.1, §9.2 | proposed | unit and aggregate stated in the document | CLICK; CHIPS; the chart button's title; AUTO | M5.3-rest | | |
| S13 | count-by.spec.ts: switching count-by back to rows restores row counts | adapted | §7.1, §9.2 | proposed | change the unit back, or `count: "rows"` | the chart button's title; AUTO | M5.3-rest | | |
| S14 | cross-table.spec.ts: filtering parent table filters child table | adapted | §6.1, §7.2 | proposed | a condition on a parent table's column; the readback states the path | TABS; CLICK; CHIPS; TOTALS; a "propagated from related tables" badge; AUTO | M5.3-min | | |
| S15 | cross-table.spec.ts: filtering child table filters parent table | adapted | §6.1, §6.5, §7.2 | proposed | an existence condition over the child table | TABS; CLICK; CHIPS; TOTALS; a "propagated from related tables" badge; AUTO | M5.3-rest | | |
| S16 | dashboard.spec.ts: pin chart, save, clear, load, and delete dashboard | out | §15 | §15 | dashboards are excluded | none | | | |
| S17 | data-exploration.spec.ts: view charts | adapted | §9.5, §15 | proposed | dataset and column pages, and `summary.distribution` | AUTO | M5.2-min, M5.C | | |
| S18 | data-exploration.spec.ts: filter by clicking chart | adapted | §15, A2 | proposed | add the condition in the builder | CLICK; CHIPS; AUTO | M5.3-rest | | |
| S19 | data-exploration.spec.ts: clear filters | adapted | §15 | proposed | remove each condition | a single "Clear All"; CLICK; CHIPS; AUTO | M5.3-min | | |
| S20 | data-exploration.spec.ts: tab switching | adapted | §15 | proposed | every table on one dataset page; a column's page and back | TABS; the empty-dashboard message; AUTO | M5.2-min | | |
| S21 | database-connection.spec.ts: list databases and connect to ClickHouse | adapted | §11.2, §13.1, D305, R60 | proposed | the CLI imports from a configured connection; the catalogue lists the dataset; its page shows `source` | listing a server's databases; ClickHouse as a source; the card's "Connected" and "Host:" | M5.2-min, M5.2-rest | R60 | |
| S22 | dataset-management.spec.ts: create and list dataset | adapted | §15, §12.3 | proposed | an import creates the dataset; the catalogue lists it | a create form; an empty dataset; an "Explore Data" link | M5.5-import | R88 | d |
| S23 | dataset-management.spec.ts: upload CSV to dataset | adapted | §15, §11.2, §13.1 | proposed | upload and import on the operator screens | adding a table to an existing dataset; a delimiter choice beside the file | M5.5-import | R88 | d |
| S24 | dataset-management.spec.ts: delete dataset | adapted | §15, §12.3, D273, R80 | proposed | withdraw every release, each confirmed (one withdrawal leaves an older release listed) | one click and a browser dialog; a redirect to the list | M5.5-act | R80 | |
| S25 | directory-import.spec.ts: import dataset from local path | adapted | §11.2 | proposed | the CLI imports; the dataset page shows the tables (biai's test, too, imports by API) | TABS | M5.2-min | | |
| S26 | filter-presets.spec.ts: save filter preset | open | none | proposed | a document can be shared (A2); a named preset kept by the server is undecided | none | | | g |
| S27 | filter-presets.spec.ts: load filter preset | open | none | proposed | as S26 | none | | | g |
| S28 | filter-presets.spec.ts: URL sharing | adapted | A2, R09 | proposed | the document in the address | CLICK; CHIPS; AUTO | M5.3-rest | R09 | |
| S29 | navigation.spec.ts: home page shows dataset list | adapted | §15 | proposed | the catalogue; datasets are created from the operator entry (`/curate`) | a create button on the home page; the names "BIAI" and "Datasets" in the navbar | M5.2-min, M5.5-import | | d |
| S30 | navigation.spec.ts: invalid dataset ID shows error | same | §15, §8.6 | proposed | the server's refusal on the page | the words "Error 404" or "Dataset not found" | M5.2-min | | |
| S31 | navigation.spec.ts: invalid manage page shows not found | open | none | proposed | the operator entry reads nothing from its address (D412), which lets M5.5 give back a read-only one | none | | | i |
| S32 | navigation.spec.ts: navigate from dataset list to explorer and back | adapted | §15 | proposed | the catalogue to the dataset; the browser's Back | an "Explore Data" link; a "Datasets" navbar link; a create button on return; TABS | M5.2-min | | |
| S33 | settings.spec.ts: percentage labels toggle persists | open | none | proposed | a proportion shows its numerator and denominator whatever a setting says (R12) | none | | | g |
| S34 | settings.spec.ts: view preference (chart/table) toggles and persists | open | none | proposed | | none | | | g |
| S35 | spreadsheet-import.spec.ts: sheet preview | open | none | proposed | | none | | | j |
| S36 | spreadsheet-import.spec.ts: import spreadsheet sheets | adapted | §15, §13.1 | proposed | upload and import; each non-empty sheet becomes a table | the sheet list before import; choosing sheets | M5.5-import | R88 | d, j |
| S37 | table-management.spec.ts: rename table | adapted | §15, §12.3 | proposed | curate the table's label in a session, then publish | renaming in place; INSTANT | M5.5-act | R87 | |
| S38 | table-management.spec.ts: manage columns metadata | adapted | §15, §5.4 | proposed | curate a column's label and definition | hiding a column; saving on blur; INSTANT | M5.5-act | R87 | |
| S39 | table-management.spec.ts: manage keys and relationships | adapted | §15, §5.3, §5.5 | proposed | curate keys and relationships | two dialogs; INSTANT | M5.5-act | R87 | |
| S40 | table-management.spec.ts: delete table | adapted | D239, D245 | proposed | import again without the table (no edit removes one) | a delete button on each table; INSTANT | M5.5-import | R88 | d, d2 |

## Questions for the owner

The owner answered these on 2026-12-25; D462 states the answers to d, d2, i and j. The rows take the answers, and this
section goes, once the owner's comment that `decided by` has to link to exists.

- **d:** amend §15 to drop the browser's import screens? SPEC has them. A database connection stays server
  configuration either way (D305), and an empty dataset has no counterpart (§12.3).
- **d2:** do §15's import screens include importing a dataset again?
- **g:** does aibi have a percentage toggle (S33), a chart or table preference that persists (S34), and named
  filter presets (S26, S27)?
- **i:** is the unknown manage page (S31) out, or does it wait for the read-only address D412 lets M5.5 give back?
- **j:** are a spreadsheet's sheets previewed, and chosen, before import (S35, S36)?
- **p:** what does "passes" mean: a Playwright test in `web/e2e/`, or a unit-level test?
