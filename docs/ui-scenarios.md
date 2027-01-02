# UI scenarios: biai's end-to-end tests and what aibi does about each

SPEC §15 makes M5's exit "the in-scope subset of biai's e2e scenarios, listed in `docs/ui-scenarios.md`
(dashboards and map charts excluded), passes". This is that list: the 40 tests of `jjgao/biai` `tests/e2e/`
at commit `0f7be63`. **Listed is not passing.** Display row R95 holds the proof at M5.6 (SPEC D427,
Appendix C); until then a disposition is a proposal, unless its `decided by` says otherwise.

Rows R88 and R88a (M5.5-import, D462, D473) cover the browser's import screens.

## How to read the table

- **disposition:** `same` (aibi does what the test does, though not in the same words), `adapted` (the same
  need, met another way), `out`, or `open`.
- **settled by:** the SPEC sections, principles, decisions or display rows that say whether aibi has the
  capability, or `none`.
- **decided by:** `§15` (its two named exclusions), `owner: <comment URL>` or `proposed`.
- **drops:** what the biai test asserts that aibi will not, or `none`. A word in capitals is one of the
  shared losses below. Completeness was reviewed against every `expect` line, and is not checked by a test.
- **question:** required on an `open` row; on another row, the answer that would change it. None is asked now.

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
| S22 | dataset-management.spec.ts: create and list dataset | adapted | §15, §12.3 | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | an import creates the dataset; the catalogue lists it | a create form; an empty dataset; an "Explore Data" link | M5.5-import-new | R88 | |
| S23 | dataset-management.spec.ts: upload CSV to dataset | adapted | §15, §11.2, §13.1 | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | upload and import on the operator screens | adding a table to an existing dataset; a delimiter choice beside the file | M5.5-import-new | R88 | |
| S24 | dataset-management.spec.ts: delete dataset | adapted | §15, §12.3, D273, R80 | proposed | withdraw every release, each confirmed (one withdrawal leaves an older release listed) | one click and a browser dialog; a redirect to the list | M5.5-act-c2 | R80, R102a | |
| S25 | directory-import.spec.ts: import dataset from local path | adapted | §11.2 | proposed | the CLI imports; the dataset page shows the tables (biai's test, too, imports by API) | TABS | M5.2-min | | |
| S26 | filter-presets.spec.ts: save filter preset | out | none | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | no named preset is kept by the server; a cohort is shared by its address (S28) | none | | | |
| S27 | filter-presets.spec.ts: load filter preset | out | none | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | no named preset is kept by the server; a cohort is shared by its address (S28) | none | | | |
| S28 | filter-presets.spec.ts: URL sharing | adapted | A2, R09 | proposed | the document in the address | CLICK; CHIPS; AUTO | M5.3-rest | R09 | |
| S29 | navigation.spec.ts: home page shows dataset list | adapted | §15 | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | the catalogue; datasets are created from the operator entry (`/curate`) | a create button on the home page; the names "BIAI" and "Datasets" in the navbar | M5.2-min, M5.5-import-new | | |
| S30 | navigation.spec.ts: invalid dataset ID shows error | same | §15, §8.6 | proposed | the server's refusal on the page | the words "Error 404" or "Dataset not found" | M5.2-min | | |
| S31 | navigation.spec.ts: invalid manage page shows not found | out | none | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | the operator entry goes on reading nothing from its address (D412, D462), so no address names an unknown page | none | | | |
| S32 | navigation.spec.ts: navigate from dataset list to explorer and back | adapted | §15 | proposed | the catalogue to the dataset; the browser's Back | an "Explore Data" link; a "Datasets" navbar link; a create button on return; TABS | M5.2-min | | |
| S33 | settings.spec.ts: percentage labels toggle persists | out | none | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | no such setting: a proportion always shows its numerator and denominator (R12) | none | | | |
| S34 | settings.spec.ts: view preference (chart/table) toggles and persists | out | none | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | no such setting | none | | | |
| S35 | spreadsheet-import.spec.ts: sheet preview | out | none | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | no preview: each non-empty sheet becomes a table at import | none | | | |
| S36 | spreadsheet-import.spec.ts: import spreadsheet sheets | adapted | §15, §13.1 | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | upload and import; each non-empty sheet becomes a table | the sheet list before import; choosing sheets | M5.5-import-new | R88 | |
| S37 | table-management.spec.ts: rename table | adapted | §15, §12.3 | proposed | curate the table's label in a session, then publish | renaming in place; INSTANT | M5.5-act-b4t, M5.5-act-c1 | R87f, R102 | |
| S38 | table-management.spec.ts: manage columns metadata | adapted | §15, §5.4 | proposed | curate a column's label and definition | hiding a column; saving on blur; INSTANT | M5.5-act-b4t, M5.5-act-c1 | R87f, R102 | |
| S39 | table-management.spec.ts: manage keys and relationships | adapted | §15, §5.3, §5.5 | proposed | curate keys and relationships | two dialogs; INSTANT | M5.5-act-b5a, M5.5-act-b5b, M5.5-act-b5c, M5.5-act-c1 | R87d, R87g, R87h, R102 | |
| S40 | table-management.spec.ts: delete table | adapted | D239, D245 | owner: https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074 | import again without the table (no edit removes one); where something that can hide is set on it, the server asks first, and that is answered at the command line | a delete button on each table; INSTANT | M5.5-import-again | R88a | |

## The owner's answers

Given on 2026-12-25 (https://github.com/jjgao/aibi/issues/20#issuecomment-8069563074). The dispositions they do not decide are still `proposed`.

- **Import (d, d2):** the browser imports, and imports again, as §15 has it; the last of M5.5's screens to land. A
  database connection stays server configuration (D305), and an empty dataset has no counterpart (§12.3).
- **Settings and presets (g):** no percentage toggle (S33), no saved chart or table preference (S34) and no named
  filter presets (S26, S27).
- **The unknown manage page (i):** out (S31). The operator entry's address stays unread.
- **Sheets (j):** no preview (S35) and no choice of sheets before import (S36).
- **"Passes" (p):** a Playwright test in `web/e2e/` against the real server, one for each kept scenario.
