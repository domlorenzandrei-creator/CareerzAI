import { defineConfig, devices } from "@playwright/test";

// End-to-end tests drive the real app: React (Vite) → FastAPI → PostgreSQL.
// Playwright starts its own API on the `careermatch_e2e` database and its own Vite server, on
// separate ports, so your development servers and data are never touched.
//
//   cd frontend; npm run e2e
//
// Requirements: Docker DB running, backend venv installed. Settings (all optional):
//   E2E_PYTHON       Python with the backend installed (default: ../.venv)
//   E2E_API_PORT     default 8100        E2E_WEB_PORT  default 5800
//   E2E_CHANNEL      installed browser to use: "msedge" (default), "chrome", or "" for
//                    Playwright's own Chromium (run `npx playwright install chromium` first)
//   E2E_BASE_URL     test an already-running deployment instead (e.g. the Docker stack at
//                    http://localhost:8080); no servers are started and checks of the local
//                    resume folder are skipped
const apiPort = Number(process.env.E2E_API_PORT ?? 8100);
const webPort = Number(process.env.E2E_WEB_PORT ?? 5800);
const python =
  process.env.E2E_PYTHON ??
  (process.platform === "win32" ? "../.venv/Scripts/python.exe" : "../.venv/bin/python");
const channel = process.env.E2E_CHANNEL ?? "msedge";
const external = process.env.E2E_BASE_URL;

export default defineConfig({
  testDir: "./e2e",
  outputDir: "./test-results",
  fullyParallel: false, // one API process and database: keep runs simple and deterministic
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: {
    baseURL: external ?? `http://127.0.0.1:${webPort}`,
    ...devices["Desktop Chrome"],
    ...(channel ? { channel } : {}),
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: external
    ? []
    : [
        {
          command: `"${python}" -m app.scripts.e2e_server --port ${apiPort}`,
          cwd: "../backend",
          url: `http://127.0.0.1:${apiPort}/api/v1/health`,
          timeout: 120_000,
          reuseExistingServer: false,
          stdout: "pipe",
        },
        {
          command: `npx vite --port ${webPort} --strictPort`,
          url: `http://127.0.0.1:${webPort}`,
          env: { API_PROXY_TARGET: `http://127.0.0.1:${apiPort}` },
          timeout: 60_000,
          reuseExistingServer: false,
        },
      ],
});
