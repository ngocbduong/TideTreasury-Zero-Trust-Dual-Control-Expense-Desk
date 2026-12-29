import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

/** TideCloak's login window opens this page to check the browser's DPoP key. The path carries parameters. */
function tideDpopPage() {
  return {
    name: "tide-dpop-page",
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        if (req.url.startsWith("/tide_dpop/")) {
          req.url = "/tide_dpop_auth.html";
          res.setHeader("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'");
          res.setHeader("Allow-CSP-From", "*");
        }
        next();
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), tideDpopPage()],
  server: {
    host: "localhost",
    port: 5174,
    strictPort: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
