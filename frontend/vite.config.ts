import { defineConfig } from "vite";

// The Python service listens on 8000 by default; `backend/tools/dev.sh` prints
// the matching `npm run dev` instruction.
const apiTarget = "http://localhost:8000";

// Vite root is `frontend/`; `npm run build` writes `frontend/dist`, which
// `backend/server.py` serves at `/`. Dev requests proxy to the Python service
// so the frontend never needs CORS or a second port.
//
// GitHub Pages project sites need a non-root base path. Set
// `VITE_BASE_PATH=/<repo>/` at build time; every static URL in the app already
// goes through `import.meta.env.BASE_URL`.
const base =
  (globalThis as { process?: { env?: Record<string, string | undefined> } })
    .process?.env?.VITE_BASE_PATH || "/";

export default defineConfig({
  base,
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: true,
  },
  server: {
    port: 5173,
    proxy: {
      "/health": apiTarget,
      "/talents": apiTarget,
      "/categories": apiTarget,
      "/vault": apiTarget,
      "/players": apiTarget,
      "/builder/": apiTarget,
    },
  },
});
