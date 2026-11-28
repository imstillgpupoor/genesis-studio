import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// `npm run build` writes straight into the Python package so `pip install` ships the client.
// `npm run dev` serves on :5173 and proxies the WebSocket to a running `gs-studio` on :8765.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: "../python/genesis_studio/web_dist",
    emptyOutDir: true,
    chunkSizeWarningLimit: 1500,
  },
  server: {
    proxy: { "/ws": { target: "ws://127.0.0.1:8765", ws: true } },
  },
});
