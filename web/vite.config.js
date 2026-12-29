import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run dev` serves the page on :5173 and forwards /api to the Python server on :8765
// (or AZPLOT_PORT, when start.sh reports another port).
export default defineConfig({
  plugins: [react()],
  server: { fs: { allow: [".", "../CITATION.cff"] },       // the About tab reads that file, which lies beside web/
    proxy: { "/api": `http://127.0.0.1:${process.env.AZPLOT_PORT || 8765}` } },
  build: { outDir: "dist", emptyOutDir: true },
});
