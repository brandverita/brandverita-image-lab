import { defineConfig } from "vitest/config";
import tsconfigPaths from "vite-tsconfig-paths";

export default defineConfig({
  plugins: [tsconfigPaths()],
  resolve: { alias: { "@": `${process.cwd()}/src` } },
  test: {
    environment: "jsdom",
    include: ["**/prompt-enhancement/tests/*.test.tsx"],
    maxWorkers: 2,
  },
});
