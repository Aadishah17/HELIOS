import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: 'e2e',
  outputDir: 'test-results/e2e',
  timeout: 70000,
  expect: { timeout: 20000 },
  workers: 1,
  fullyParallel: false,
  retries: 0,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:4174',
    viewport: { width: 1440, height: 900 },
    reducedMotion: 'reduce',
    trace: 'off',
    screenshot: 'off',
    video: 'off',
    ...(process.env.HELIOS_FULL_CHROMIUM === '1'
      ? { channel: 'chromium' }
      : { launchOptions: { args: ['--enable-unsafe-swiftshader'] } }),
    actionTimeout: 15000,
  },
  webServer: {
    command: 'npm run preview -- --port 4174 --bypass-lock',
    url: 'http://127.0.0.1:4174',
    reuseExistingServer: !process.env.CI,
    timeout: 40000,
  },
})
