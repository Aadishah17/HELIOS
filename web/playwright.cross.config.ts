import { defineConfig } from '@playwright/test'
import base from './playwright.config'

// Run separately from the Chromium benchmark so the local API budget stays predictable.
export default defineConfig({
  ...base,
  testIgnore: '**/performance.spec.ts',
  use: { ...base.use, launchOptions: {} },
  projects: [
    // Firefox does not support Playwright's isMobile option. The narrow Winter Walk test still runs.
    { name: 'firefox', use: { browserName: 'firefox' }, grepInvert: /narrow and touch screens/ },
    { name: 'webkit', use: { browserName: 'webkit' } },
  ],
})
