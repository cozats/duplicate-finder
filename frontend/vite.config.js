import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Preserve the browser's Host header so the API can reject foreign origins.
const port = Number(process.env.DF_BACKEND_PORT || 8000);
const proxy = { "/api": { target: "http://127.0.0.1:" + port, changeOrigin: false } };

export default defineConfig({
  base: "./",
  plugins: [react()],
  server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy, cors: false },
  preview: { host: "127.0.0.1", proxy, cors: false },
});
