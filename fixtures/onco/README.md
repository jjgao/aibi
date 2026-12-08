# Synthetic cBioPortal studies

`demo_study/` is a small study in cBioPortal's format (meta files, a patient and a sample
clinical file, a mutation profile, a structural variant profile, a discrete copy-number matrix,
a gene panel matrix and two case lists), written by hand for aibi's oncology pack (M4.2a-1b; the structural variants
from M4.2b-4, SPEC D445: three well-known fusions on three samples, which the site table reads as
six rows, SPEC D452; the copy-number matrix from
M4.2b-3, SPEC D446: four genes by eight samples, with a `-1.5`, a sample whose every cell is `NA`
and two samples the matrix leaves out, so that they are not covered; the gene panel matrix from
M4.2b-2a, SPEC D447: nine samples' panels for the mutation, copy-number and structural variant
profiles, `NA` where none is given, the tenth sample left out; the gene panel definitions from
M4.2b-2b-ii slice B, SPEC D448: `gene_panels/` defines `IMPACT468` and `IMPACT341` by short
synthetic gene lists, not MSK-IMPACT's, and the MAF's two rows of one class make its class column
a category, so that the MAF's coverage is built; from M4.2b-2c-2, SPEC D454, both lists also name
`ALK` and `IMPACT468` `EML4`, so that the site table's coverage lists the `EML4`-`ALK` fusion's sample and leaves the
other two events' samples, whose `structural_variants` cell is `NA`, out): no row describes a real
person, and no file is taken from a real study (a study such as `msk_chord_2024` is CC BY-NC-ND
and stays out of the repository). The pack imports its clinical files, its MAF, its case lists,
its structural variants and their sites, its copy-number matrix (with the `<study>_cna` case list it needs), its
gene panel matrix and its gene panel definitions, from which the MAF and the structural variant
sites get their coverage. Its matrix's `-1.5` keeps that level in the copy-number column (pack
0.14.0 lists it only where the file holds one, SPEC D446, D455), so an `onco.genomic` leaf's `HOMDEL`
over it is refused until a curator asserts the column's value map:

```bash
scripts/testsite.sh import-study demo_onco fixtures/onco/demo_study
```

The patient file holds missing values (`NA`, `[Not Available]`, an empty cell), a value with a
trailing space (a padded cell, read as written and noted) and a `BOOLEAN` column; the sample file
holds a bounded number (`>9`, which the core counts as a value it cannot parse).

## The loader's reading of a meta file

`properties/jdk21.tsv` is the pinned table of what JDK 21's `java.util.Properties.load` (through
cBioPortal's `TrimmedProperties`, then `split(",")` and a trim of each item) reads as a mutation
meta's `variant_classification_filter`, one result for each case of the generated corpus
(`server/tests/packs/onco/properties_corpus.py`), run-length encoded: `null` (no key), `EXC` (the
load throws) or `SET<n>:` and the items. Its header names the JDK and the corpus's digest, which
`test_properties.py` compares, so a changed generator fails until the table is written again; CI
needs no Java (SPEC D456). `properties/Probe.java` is the dev tool that writes it. To write it again,
from the repository's root, with a JDK 21:

```bash
(cd server && uv run python tests/packs/onco/properties_corpus.py ../records.bin)
javac -d /tmp/probe fixtures/onco/properties/Probe.java
java -cp /tmp/probe Probe records.bin fixtures/onco/properties/jdk21.tsv
rm records.bin
```

No case is taken from a real study.
