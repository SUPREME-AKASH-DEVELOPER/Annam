import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Listen on every interface so 127.0.0.1 works alongside localhost, and
    // so the barcode scanner can be opened from a phone on the same Wi-Fi.
    host: true,
    proxy: {
      // The browser talks to one origin, so there is no CORS to configure
      // in development and no API base URL to remember.
      "/api": { target: "http://127.0.0.1:8000", changeOrigin: true },
      "/api/v1/ws": { target: "ws://127.0.0.1:8000", ws: true },
    },
  },
  build: { outDir: "dist", sourcemap: false, chunkSizeWarningLimit: 1200 },
});
