/**
 * The time limit of a file whose tests walk every place of the operator screens, or every outcome of its reads:
 * each such test renders the entry, or loads its modules, many times over. Alone most take 1 to 4 s and the
 * longest (`operator-sweep.test.tsx`) 9 s; beside other work twice that and more, and the unit project's limit is 20 s. The limit is the
 * file's, by one call at its top, since a row's test takes no options (D427).
 */
import { vi } from "vitest";

export function walksEveryPlace(): void {
  vi.setConfig({ testTimeout: 180_000 });
}
