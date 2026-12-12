# Where aibi's answers differ from cBioPortal's

aibi's oncology pack imports a cBioPortal study and answers questions about it with the
`onco.genomic` leaf (D455) and the core's analyses. This document states the differences between
aibi's answers and the portal's that the M4.5 run found and that the D-rows state, each with the
rule that causes it and the D-row or refusal code that states aibi's side. It is not a proof that
there are no others: the section "Not compared / unknown" says what the run did not reach.

It quotes no figure from the portal. For M4's exit (SPEC §15), two studies were compared through
the cBioPortal MCP: the TCGA GBM PanCancer Atlas study and `msk_chord_2024`. On each, aibi's
altered counts (mutation, copy-number level, fusion) were held to the portal's, and its profiled
denominators where aibi could compute them; on each, the survival arms and events of aibi's
survival views were held to the raw clinical file. That data is CC BY-NC-ND: it was read for the
probe and is not in this repository.

The comparison uses D459's forms. **Altered** is `compare.existence` of `GENE: MUT` (or
`AMP`, `HOMDEL`, `FUSION`). **Profiled** is `GENE: MUT_PROFILED` or `GENE: SV_PROFILED`.
**Wild type** is the profiled leaf combined with `not` the alteration.

## Where the semantics agree

On the two studies compared, these counts at the sample unit were equal to the portal's. They
are observations on those two studies, not rules:

- the altered samples for a copy-number level;
- the altered samples for a fusion;
- the altered samples for a mutation, once the UNKNOWN samples of the first difference below are
  added back (a row whose `Variant_Classification` is `NA` or empty is also `NO_INFORMATION`,
  D448, and the portal's reading of such a row was not compared);
- the profiled samples for a study whose every sample is assigned a defined mutations panel
  (form 2, D458's flag true), where the gene is spelled as the panel lists it (D458: a gene
  spelled by an alias is FALSE where the portal says profiled);
- the copy-number denominator, except for the samples the fourth difference names.

The portal's mutation and structural variant denominators on the whole-exome study could not be
compared (difference 3), and the portal's survival statistics were not compared at all (see "Not
compared / unknown").

## The differences

1. **A mutation row whose status is `UNKNOWN`.** The portal counts the row as a mutation. In
   aibi, the status's missing codes are every ASCII case of `unknown`, `n/a` and `null`
   (`STATUS_CODES`, D448; D444's spellings), and a row with one of them is `NO_INFORMATION`. What
   the empty cell and the `NA` family do depends on the column. Where `Mutation_Status` is a
   category (D450, `mutation.status_reading`), its empty and `NA`-family cells are the owner's
   declared assumption: the assumed value is `Somatic`, or the file's own case variant of it,
   so such a row counts as TRUE evidence and the result states the assumption
   (`ASSUMED_VALUES`). Where the column is not a category, those cells stay UNKNOWN
   (`NO_INFORMATION`) and nothing is assumed. So a sample whose only matching rows have a missing
   code is UNKNOWN, not altered. A sample is TRUE if another of its rows matches. On the studies
   compared, aibi's TRUE plus these UNKNOWN samples equaled the portal's altered count. The
   result counts them in its excluded map, by reason.

2. **The denominator of the altered form.** The portal divides by the samples profiled for the
   gene. aibi's form 1 divides by the units for which the leaf is known (D459). It leaves out a
   `NO_INFORMATION` unit, as it leaves out an unprofiled one (`NOT_COVERED`). A TRUE on a gene
   outside the sample's panel counts in both its numerator and its denominator. Use form 2 for the
   portal's profiled count and form 4 (wild type among profiled) for a profiled-only comparison.
   Forms 1 and 3 do not sum to one (D459).

3. **Whole-exome and whole-genome samples.** On the whole-exome study the portal read the `WXS`
   cells of the gene panel matrix as profiled for every gene (an observation on one study, from a
   probe, not traced to the loader). D448 records `WGS` and `WXS/WGS` as read alike. The pack has
   no definition of those panels, so it builds no coverage from such a cell (D448). On a study profiled only that way, a
   mutation or fusion question is TRUE or UNKNOWN (`NO_INFORMATION`), never FALSE. The `all_assessed`
   flags are false, and `MUT_PROFILED` and `SV_PROFILED` are refused with
   `onco.GENOMIC_NO_COVERAGE` (D458). The numerators still equal the portal's. A study whose every
   sample is assigned a defined panel (D458's flag true) gets FALSE and the profiled forms.

4. **A sample the gene panel matrix assigns to copy number but the copy-number file leaves out.**
   The portal counts the sample as profiled for copy number. aibi's copy-number coverage comes
   from the copy-number file's own columns, so that sample is UNKNOWN (`NOT_COVERED`) to every
   copy-number question (D446). It is in neither the numerator nor the denominator.

5. **`-1.5` copy-number cells.** On one study the portal's deep-deletion counts included the
   `-1.5` cells, which is consistent with the portal reading `-1.5` as `-2`. That is an
   observation, not the loader's rule: D455 keeps the reading unverified against the loader's
   source. aibi proposes the reading as the column's value map. Until a curator asserts the map,
   `HOMDEL` is refused with `onco.GENOMIC_CNA_UNASSERTED` while the column lists `-1.5` or lists
   no values. After the assertion, a `-1.5` cell counts as `HOMDEL` (D455); on the study observed,
   the counts then agreed.

6. **A structural variant site with no gene.** The portal did not count the site (an
   observation from a probe, not traced to the loader). aibi keeps it
   as a site whose gene is unknown. So a `FUSION` question about another gene is UNKNOWN
   (`NO_INFORMATION`) for a sample that has an SV site with an empty gene, where the portal says
   not altered; a sample that also holds a site for the asked gene is TRUE (D452, D455). Reading such a site as no
   gene would need a declared assumption in D450's manner, an owner's decision. The altered
   counts agree, and the denominators differ by these samples.

7. **A gene set in the profiled leaf.** For `TP53: MUT_PROFILED; EGFR: MUT_PROFILED`, aibi means
   profiled for *any* gene of the set. The portal's query means profiled for every gene. Write the
   portal's cohort as an `all` with one profiled leaf per gene (D459).

8. **Copy-number "profiled".** aibi has no `CNA_PROFILED` term: it is refused with
   `onco.GENOMIC_CNA_PROFILED` (D458). A copy-number leaf's known units (TRUE plus FALSE) are
   the profiled samples, apart from those of the fourth difference.

9. **A repeated gene in the copy-number file.** Like cBioPortal's loader, the pack ignores a row
   that repeats an earlier row's key (the Entrez id, else the symbol). It also ignores a row that
   repeats a symbol with the same cells. Two `not_proposed` notes on `cna_calls` count the
   ignored rows (D460). The pack refuses the cases the loader resolves silently, with
   `onco.DUPLICATE_GENE`: a key crossed between an Entrez id and a symbol, a repeated symbol whose
   cells differ, and more than 10,000 symbol repeats.

10. **A row written under a previous symbol of the gene.** A MAF row with an alias (for example
    `MLL2` for `KMT2D`) is not the gene to the leaf. A sample with only such rows is not altered
    for the current symbol, where the portal may count it (issue #177; D455's alias residual).

11. **The patient unit.** The portal's frequency is per sample. At the patients, aibi lifts the
    leaf over a patient's samples (D457). A patient is altered if any sample is, and FALSE only
    where the patient coverage closes it. A patient whose samples are on different panels is
    profiled for a gene if any of them is (D458, D459). A release with a patient who has no
    sample declares no patient coverage, so its patient answers stay open (D457).

12. **Survival.** The portal plots a Kaplan–Meier curve for any two groups. aibi's
    `survival.km` and `survival.cox` need an endpoint that a curator has accepted. The pack
    proposes `ep:os` and the other pairs from the patient file (D439).

    - The endpoint's `entry` is never proposed. Left undeclared, every result carries
      `UNCONFIRMED_SEMANTICS`.
    - A unit whose membership of an arm is UNKNOWN is in neither arm and is counted by reason in
      the result's population.
    - A missing time or status is counted in `analysed` by its reason: `NO_INFORMATION` for an
      empty cell or one of the missing spellings, `NOT_APPLICABLE` for `[Not Applicable]` (which
      raises no `UNKNOWN_EXCLUDED` caveat of its own). A status that is not in the endpoint's
      coding, such as `1:DECEASED ` with a trailing space, is counted `INVALID_VALUE` (D409); in
      a probe the portal counted such a status as an event (an observation, not traced to the
      loader).
    - A curve with more than 2,000 steps is refused with `LIMIT_EXCEEDED` unless the view gives
      grid times (D348).

13. **Disclosure.** The portal shows every count. Under a minimum cell count *k*, aibi withholds
    the following (D297, D320, D424):
    - a count from 1 to *k* − 1;
    - the counts beside such a count;
    - a view of several predicates in which any one count is hidden, withheld whole.

    The structural variant site table is `withhold_under_k` (D452), and the public curation queue
    leaves out the notes its rows decide (D453).

## Limits met

The run met these refusals on questions the portal answers. None is a difference in meaning: each
is a limit aibi states and does not approximate.

- The survival view of an `AMP` copy-number cohort at the patients on the glioblastoma study is
  refused by every server configuration: `LIMIT_EXCEEDED` at `query_seconds`, and with that raised,
  at the tool call's own limit of 30 seconds, which no configuration key sets (issue #201). The
  same leaf at the samples is served.
- The copy-number leaves on that study are refused at the default `query_memory` (issue #199);
  raising the key serves them.
- A study the size of a pan-cancer or an institution-wide cohort is refused `TOO_MANY_CELLS` at
  the default `import_cells`, one of the `[imports]` limits (D233). Raising the limit imports it.
- A curve of more than 2,000 steps is refused without grid times (difference 12, D348).
- `MUT_PROFILED` and `SV_PROFILED` on a study profiled only by whole-exome cells are refused
  `onco.GENOMIC_NO_COVERAGE` (difference 3, D458).

## Not compared / unknown

The run did not reach these, so the document makes no statement about them beyond what is said:

- The portal's Kaplan–Meier curve and log-rank test. The survival comparison was aibi's arms and
  events against the raw clinical file, not against the portal's survival statistics.
- The portal's mutation and structural variant denominators on the whole-exome study (difference
  3): aibi refuses the profiled terms there, so there was nothing to compare.
- Whether the portal's profiled denominator for the samples the gene panel matrix assigns to copy
  number but the copy-number file leaves out (difference 4) comes from the matrix alone: the
  portal's denominator counts them, and the copy-number file has no column for them.
- The patient-unit frequencies (difference 11): the portal's are per sample.
- D455's stated unknowns, the loader's readings that the real data did not decide: the status
  list beyond `UNKNOWN`, the `TERT` rule, and `-1.5` (difference 5, an observation only).
- Gene aliases (difference 10): the genes compared did not exercise the alias residual.
- A row whose `Variant_Classification` is `NA` or empty, which aibi reads as `NO_INFORMATION`
  (D448): the portal's reading of it is unknown.

These statements about the portal rest on a probe alone and are observations, not rules: the
portal counts a status with trailing space as an event (difference 12); it reads a whole-exome
cell as profiled for every gene (difference 3); it leaves out a structural variant site with an
empty gene (difference 6); and its deep-deletion counts include `-1.5` cells (difference 5).
