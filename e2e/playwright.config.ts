import { defineConfig } from '@playwright/test'

// 交易主线浏览器验收配置。产物（截图/报告/trace）落在 e2e/ 内，已被 e2e/.gitignore 忽略。
// channel: 'msedge' 复用系统已安装的 Edge，不下载任何浏览器。
// retries=0：用例会真实写库（预约/审核/异议），重试会造成状态漂移，故只在干净演示库上跑一次。
// E2E_BASE_URL：缺省连日常开发实例 5175；隔离验收时指向独立实例（如 5176 → 独立库）。
const BASE_URL = process.env.E2E_BASE_URL || 'http://127.0.0.1:5175'

export default defineConfig({
  testDir: './specs',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  outputDir: './test-results',
  reporter: [['list'], ['html', { outputFolder: './playwright-report', open: 'never' }]],
  use: {
    baseURL: BASE_URL,
    channel: 'msedge',
    headless: true,
    viewport: { width: 1440, height: 900 },
    actionTimeout: 15_000,
    navigationTimeout: 30_000,
    screenshot: 'only-on-failure',
    trace: 'retain-on-failure',
    video: 'off',
    locale: 'zh-CN',
  },
})
