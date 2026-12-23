import { defineConfig, devices } from '@playwright/test'

const chrome = process.env.PLAYWRIGHT_CHROME
const baseURL = process.env.PLAYWRIGHT_FRONTEND_URL ?? 'http://localhost:5173'
const verifyModel = process.env.PLAYWRIGHT_VERIFY_MODEL === '1'
const verifyProfile = process.env.PLAYWRIGHT_FACTORY_PROFILE === '1'
const verifyCloseout = verifyProfile || process.env.PLAYWRIGHT_FACTORY_CLOSEOUT === '1'
const verifyExperiments = process.env.PLAYWRIGHT_EXPERIMENTS === '1'
const verifyFactory = process.env.PLAYWRIGHT_FACTORY === '1'
export default defineConfig({
  testDir: 'e2e',
  testMatch: verifyExperiments ? '**/experiments.spec.ts' : verifyModel ? '**/model.spec.ts' : verifyCloseout ? '**/factory-closeout.spec.ts' : verifyFactory ? '**/factory.spec.ts' : '**/console.spec.ts',
  outputDir: verifyExperiments ? 'test-results-experiments' : verifyModel ? 'test-results-ml' : verifyProfile ? 'test-results-factory-profile' : verifyCloseout ? 'test-results-factory-closeout' : verifyFactory ? 'test-results-factory' : 'test-results',
  // Give the sustained GPU observation its own browser worker while keeping simulator mutations serial.
  projects: verifyFactory ? [
    { name: 'factory-regression', grepInvert: /drives selected spindle/ },
    { name: 'factory-sustained', grep: /drives selected spindle/, dependencies: ['factory-regression'] },
  ] : verifyProfile ? [{ name: 'factory-profile', grep: /sustained rendering/ }] : verifyCloseout ? [
    { name: 'factory-population', grep: /full real factory/ },
    { name: 'factory-recovery', grep: /loses and recovers/ },
    { name: 'factory-demos', grep: /demo presets|scenario rejection/ },
    { name: 'factory-touch', grep: /emulated touch/ },
  ] : undefined,
  workers: 1,
  timeout: 45_000,
  use: {
    ...devices['Desktop Chrome'], baseURL, viewport: { width: 1440, height: 1000 },
    trace: 'retain-on-failure', launchOptions: chrome ? { executablePath: chrome } : undefined,
  },
})
