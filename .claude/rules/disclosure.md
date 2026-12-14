---
paths:
  - "server/src/aibi/core/analyses/**"
  - "server/src/aibi/core/engine/**"
  - "server/src/aibi/core/catalog/**"
  - "server/tests/core/analyses/**"
  - "server/tests/core/domain/**"
---

# Disclosure under *k*

Moved from CLAUDE.md's Status section (issue #206); it loads when these paths are touched.

Disclosure under *k* (§8.4) is per analysis and per form: `registry.CoreAnalysis` states the class and
`withheld_forms` the forms withheld under any *k*. Row counts (`count: "rows"`) are withheld under
any *k* (D379: `registry.withheld_form`, `views._withheld_form`). Category memberships (`each:
"category"`) are disclosed under *k* only on a list or one open down step from the unit to another
table (D383, D384: `disclosure.membership_shown`, `resolve.open_path`, `resolve.open_step`,
`resolve.GATE_CHECKS`), and are otherwise withheld (`distribution.withheld_under_k`). Read those
before touching either.
