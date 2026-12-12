import { defineConfig } from '@playwright/test'

// Roadmap Step 5.3: the real backend (PoET, RAG, SQLite) behind the real Vite app, in kiosk
// replay mode. Needs the gitignored PoET export and replay fixtures; specs skip without them.
const API_PORT = 8766
const WEB_PORT = 5198
const E2E_DB = 'data/e2e.db' // gitignored (data/*.db); wiped on every run
// Where the backend can't run natively (e.g. an Intel Mac: no torch/mediapipe wheels), start it
// elsewhere on a fresh database and point the run at it: E2E_API_URL=http://127.0.0.1:8766 make e2e
const EXTERNAL_API = process.env.E2E_API_URL
const API_URL = EXTERNAL_API ?? `http://127.0.0.1:${API_PORT}`

const backend = {
  command:
    `rm -f ${E2E_DB} && DATABASE_PATH=${E2E_DB} WHISPER_ENABLED=false OLLAMA_ENABLED=false ` +
    `HF_HUB_OFFLINE=1 GLOG_minloglevel=2 .venv/bin/uvicorn --factory backend.main:create_app ` +
    `--host 127.0.0.1 --port ${API_PORT}`,
  cwd: '..',
  url: `${API_URL}/api/v1/health`,
  timeout: 180_000,
  reuseExistingServer: false,
}

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1, // one kiosk, one desk, one database: the flows share state like the real device
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: [['list']],
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    channel: 'chrome', // the installed Chrome the demo runs on; no browser download
    trace: 'retain-on-failure',
    // A synthetic webcam, so the live-camera path (MediaPipe in the browser) runs headless too.
    launchOptions: { args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] },
  },
  webServer: [
    ...(EXTERNAL_API ? [] : [backend]),
    {
      command: `npx vite --port ${WEB_PORT} --strictPort`,
      env: { ELCI_API_URL: API_URL },
      url: `http://localhost:${WEB_PORT}/sahne`,
      timeout: 60_000,
      reuseExistingServer: false,
    },
  ],
})
