import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The font is imported straight from ../fonts so a rebuilt font shows up in the app.
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: { fs: { allow: [".."] } },
  optimizeDeps: { exclude: ["harfbuzzjs"] },
  build: { target: "es2022" },
});
