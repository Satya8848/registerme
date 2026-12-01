import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, /api calls go to the backend running on localhost:8071 (docker compose).
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://localhost:8071" } },
});
