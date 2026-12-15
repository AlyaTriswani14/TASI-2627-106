/// <reference types="vitest/config" />
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { createLogger, defineConfig } from "vite";

// Proksi Vite mencatat URL lengkap (termasuk query `q`) saat backend gagal dihubungi.
// Pesan itu diganti dengan teks tetap agar log tidak memuat URL/query (FR-038, KT-29).
const baseLogger = createLogger();
const logger = {
  ...baseLogger,
  error(msg: string, options?: Parameters<typeof baseLogger.error>[1]) {
    if (msg.includes("proxy error")) {
      baseLogger.error("galat proksi /api: backend tidak dapat dihubungi (URL tidak dicatat)");
      return;
    }
    baseLogger.error(msg, options);
  },
};

export default defineConfig({
  plugins: [react(), tailwindcss()],
  customLogger: logger,
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://localhost:8000", changeOrigin: false },
    },
  },
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
  },
});
