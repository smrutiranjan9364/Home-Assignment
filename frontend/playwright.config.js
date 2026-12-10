import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: './tests',
  workers: 1,
  use: {
    baseURL: 'http://127.0.0.1:5173',
    channel: process.env.PLAYWRIGHT_CHROMIUM_CHANNEL || 'chrome',
    screenshot: 'only-on-failure',
  },
  reporter: 'list',
});
