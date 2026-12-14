---
paths:
  - "web/**"
  - "schemas/openapi.json"
  - "schemas/visible-form.json"
---

# The web bundle (`web/`)

Moved from CLAUDE.md's Status section (issue #206); it loads when these paths are touched.

`web/` (D418): the web bundle's package (React, react-router's hash router, Vite 8), so far a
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
