import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// پوسته راهبر فرانت‌اند؛ خود صفحات برنا از بک‌اند FastAPI سرو می‌شوند
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
  },
});
