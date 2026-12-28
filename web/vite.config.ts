import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  base: "./",
  plugins: [react(), tailwindcss()],
  build: {
    target: "es2022",
    sourcemap: false,
    chunkSizeWarningLimit: 1050,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("node_modules/react/") || id.includes("node_modules/react-dom/")) {
            return "vendor-react";
          }
          if (id.includes("node_modules/three/")) {
            return "vendor-three";
          }
          if (id.includes("node_modules/gsap/")) {
            return "vendor-gsap";
          }
          if (id.includes("node_modules/maplibre-gl/")) {
            return "vendor-maplibre";
          }
          return undefined;
        },
      },
    },
  },
});
