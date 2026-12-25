/** The one run of `operator-gc.cases.tsx`: jsdom, and a process whose collector a test can force. It
 * includes that file alone, so a run of it starts no other. */
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  define: { __AIBI_E2E__: "false" },
  test: { environment: "jsdom", include: ["tests/unit/operator-gc.cases.tsx"], pool: "forks", execArgv: ["--expose-gc"], maxWorkers: 1 },
});
