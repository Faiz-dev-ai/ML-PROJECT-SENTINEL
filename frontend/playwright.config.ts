import { defineConfig, devices } from '@playwright/test'

const chrome = process.env.PLAYWRIGHT_CHROME
const baseURL = process.env.PLAYWRIGHT_FRONTEND_URL ?? 'http://localhost:5173'
const verifyModel = process.env.PLAYWRIGHT_VERIFY_MODEL === '1'
export default defineConfig({
  testDir: 'e2e',
  testMatch: verifyModel ? '**/model.spec.ts' : '**/console.spec.ts',
  outputDir: verifyModel ? 'test-results-ml' : 'test-results',
  workers: 1,
  timeout: 45_000,
  use: {
    ...devices['Desktop Chrome'], baseURL, viewport: { width: 1440, height: 1000 },
    trace: 'retain-on-failure', launchOptions: chrome ? { executablePath: chrome } : undefined,
  },
})
