const { defineConfig, devices } = require('@playwright/test');

module.exports = defineConfig({
  testDir: 'tests/browser',
  timeout: 60000,
  workers: 1,
  reporter: [['list'], ['json', { outputFile: 'reviews/MNFZ_REDESIGN_REVIEW/evidence/browser_results.json' }]],
  use: { baseURL: `http://127.0.0.1:${process.env.MNFZ_TEST_PORT || 8765}`, serviceWorkers: 'block' },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'webkit', use: { ...devices['Desktop Safari'] } },
  ],
  webServer: {
    command: '.venv311/bin/python tests/browser/testserver.py',
    url: `http://127.0.0.1:${process.env.MNFZ_TEST_PORT || 8765}/connect`,
    reuseExistingServer: false,
    timeout: 60000,
  },
});
