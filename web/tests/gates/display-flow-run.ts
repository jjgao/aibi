/**
 * The run of the flow rule's corpora, at load (R90f): one ESLint run through `eslint.config.mjs`, the repo's parser and its project
 * service, over every group of `display-flow-corpora.ts` (about 17 s). `tests/unit/lint-display-flow.test.ts` imports it statically, so
 * the run is the file's collection, not a hook of the test.
 */
import { lintFlow } from "./display-flow-lint";

export const FLOW_RUN = await lintFlow();
