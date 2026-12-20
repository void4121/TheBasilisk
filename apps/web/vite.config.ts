import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const repoRoot = fileURLToPath(new URL("../..", import.meta.url));

// In dev, API calls are proxied to the FastAPI server (make dev-api).
// Plugin frontends (plugins/<id>/frontend) live outside this folder: they import only "@osint/plugin-ui",
// and React is deduped so they share the app's single copy (ADR 0004).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@osint/plugin-ui": fileURLToPath(new URL("./src/plugin-ui/sdk.ts", import.meta.url)) },
    dedupe: ["react", "react-dom"],
  },
  server: { proxy: { "/api": "http://127.0.0.1:8000" }, fs: { allow: [repoRoot] } },
  build: { chunkSizeWarningLimit: 1000 },
});
