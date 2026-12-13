import { defineConfig } from '@playwright/test'

// End-to-end tests against `vite preview` (port 4180) with the real local data
// (QUIZ_DATA_DIR, default ../tools/car-catalogue/data/export).
// Screenshots go to $SCREENSHOT_DIR (default test-results/screenshots).
export default defineConfig({
  testDir: 'e2e',
  timeout: 90_000,
  expect: { timeout: 10_000 },
  fullyParallel: true,
  workers: 2,
  reporter: [['list']],
  use: {
    baseURL: 'http://localhost:4180/quiz/',
    browserName: 'chromium',
    locale: 'de-AT',
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: 'phone',
      use: { viewport: { width: 390, height: 844 }, deviceScaleFactor: 3, isMobile: true, hasTouch: true },
    },
    {
      name: 'desktop',
      use: { viewport: { width: 1280, height: 800 }, deviceScaleFactor: 1 },
    },
  ],
  webServer: {
    command: 'npm run build && npm run preview',
    url: 'http://localhost:4180/quiz/',
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
})
