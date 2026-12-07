import { defineConfig, devices } from '@playwright/test'

const browser = { ...devices['Desktop Chrome'], viewport: { width: 1440, height: 900 }, launchOptions: process.env.PW_CHROME_PATH ? { executablePath: process.env.PW_CHROME_PATH } : {} }

export default defineConfig({
  testDir: 'e2e',
  forbidOnly: true,
  fullyParallel: true,
  retries: 0,
  reporter: [['list']],
  use: { baseURL: 'http://localhost:4173', trace: 'retain-on-failure' },
  webServer: { command: 'npm run build && npx vite preview --port 4173 --strictPort', url: 'http://localhost:4173', reuseExistingServer: true, timeout: 180_000 },
  projects: [
    { name: 'chromium', testIgnore: /performance\.spec/, use: { ...browser } },
    // testy wydajności uruchamiane osobno i sekwencyjnie, żeby inne testy nie zaburzały pomiarów
    // śledzenie zawyża czasy klatek – pomiary wydajności bez niego
    { name: 'perf', testMatch: /performance\.spec/, fullyParallel: false, use: { ...browser, trace: 'off' } },
  ],
})
