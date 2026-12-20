import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// پوسته راهبر فرانت‌اند؛ خود صفحات برنا از بک‌اند FastAPI سرو می‌شوند
// base نسبی تا پوسته روی /shell (مونت FastAPI در استقرار بدون داکر) هم درست کار کند
export default defineConfig({
  base: "./",
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
  },
});
