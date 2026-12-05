import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// Сборка кладётся прямо в бэкенд: FastAPI отдаёт её как обычную статику.
// В режиме разработки (npm run dev) запросы к API проксируются на uvicorn :8020.
const backend = process.env.SHOPBOT_API ?? "http://127.0.0.1:8020";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    outDir: "../backend/app/web",
    emptyOutDir: true,
    chunkSizeWarningLimit: 900,
  },
  server: {
    host: "0.0.0.0",
    port: 5173,
    allowedHosts: true,
    proxy: {
      "/api": backend,
      "/media": backend,
      "/pay": backend,
      "/docs": backend,
      "/openapi.json": backend,
    },
  },
});
