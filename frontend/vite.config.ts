import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, ".", "VITE_");
  const apiTarget = env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

  return {
    plugins: [react()],
    server: {
      host: "0.0.0.0",
      port: 5173,
      strictPort: true,
      proxy: {
        "/api": { target: apiTarget, changeOrigin: true },
        "/reports/figures": { target: apiTarget, changeOrigin: true },
      },
    },
    build: {
      rollupOptions: {
        output: {
          manualChunks(id) {
            if (id.includes("/node_modules/react-dom/") || id.includes("/node_modules/react/")) {
              return "react-vendor";
            }
            if (id.includes("/node_modules/recharts/") || id.includes("/node_modules/d3-")) {
              return "charts";
            }
            if (id.includes("/node_modules/react-router")) {
              return "router";
            }
          },
        },
      },
    },
  };
});
