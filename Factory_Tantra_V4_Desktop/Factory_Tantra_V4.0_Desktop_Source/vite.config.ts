/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

// The production build is served by FastAPI under /desktop/ (same origin as the API: no CORS, cookie stays first-party).
export default defineConfig({
  base: "/desktop/",
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(__dirname, "src") } },
  server: {
    port: 5173,
    // dev only: forward API calls to the FastAPI server so the HttpOnly cookie works against one origin
    proxy: Object.fromEntries(
      ["/auth", "/dev", "/orders", "/users", "/drawings", "/help", "/excel", "/inventory", "/tasks", "/owner", "/storage", "/status", "/health",
       "/audit", "/departments", "/machines", "/notifications", "/reports", "/sheet-inventory", "/companies", "/components", "/dashboard",
       "/processes", "/labels", "/employees", "/materials", "/sheet-sizes", "/job-titles", "/roles", "/permissions", "/settings", "/xp",
       "/performance", "/leaderboard", "/leaderboards", "/me", "/achievements", "/workspaces", "/workspace", "/attachments", "/system", "/anomalies", "/rework", "/corrections", "/team", "/order-claims"]
        .map((p) => [p, { target: "http://127.0.0.1:8000", changeOrigin: false }]),
    ),
  },
  build: { outDir: "dist", sourcemap: false, chunkSizeWarningLimit: 900 },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"], css: false },
});
