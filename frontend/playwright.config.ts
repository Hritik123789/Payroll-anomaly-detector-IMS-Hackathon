import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  timeout: 90000,
  use: {
    baseURL: process.env.PAYGUARD_E2E_URL || 'http://127.0.0.1:5173',
    viewport: { width: 1450, height: 1030 },
    launchOptions: { executablePath: process.env.PAYGUARD_CHROME || undefined },
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
  },
});
