/// <reference types="vitest/config" />
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import { fileURLToPath, URL } from 'node:url'

// Vite 配置：开发服务器默认 5173 端口；
// 配置 /api 与 /uploads 代理到后端 (http://localhost:8000)，
// 这样真实后端联调时无需处理 CORS。
//
// 端口与代理目标支持环境变量覆盖（VITE_PORT / VITE_PROXY_TARGET），
// 供本地自动化验收另起一套隔离实例（独立端口 + 独立数据库），
// 避免与人工调试争用同一份数据；不设变量时行为与原先完全一致。
const API_TARGET = process.env.VITE_PROXY_TARGET || 'http://127.0.0.1:8000'
const DEV_PORT = Number(process.env.VITE_PORT) || 5175

export default defineConfig({
  plugins: [
    vue(),
    // 审查 P2（2026-09-24）：Element Plus 按需引入——模板组件编译期按需注册，
    // 取代 main.ts 的全量 app.use(ElementPlus)（主 chunk 由此砍掉约一半 JS）。
    // 样式仍走全局 CSS（main.ts），故 importStyle 关闭避免重复；ElMessage 等
    // JS-API 组件的样式由全局 CSS 覆盖。
    Components({
      resolvers: [ElementPlusResolver({ importStyle: false })],
      dts: false,
    }),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: true,
    // v19（2026-09-25）：5173 → 5175 固定端口——RAG 助手占 5174，两项目并行开发互不冲突；
    // strictPort 防占用漂移（端口被占直接报错退出，绝不静默换端口造成"地址变了"的困惑）
    port: DEV_PORT,
    strictPort: true,
    // 允许任意 host（含 ngrok/cpolar 等内网穿透域名，每次地址会变，不能写死）
    allowedHosts: true,
    proxy: {
      '/api': {
        target: API_TARGET,
        changeOrigin: true,
      },
      '/uploads': {
        target: API_TARGET,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    chunkSizeWarningLimit: 1500,
  },
  // 审查 P1（2026-09-24）：前端最小测试门禁——vitest 单测（jsdom 环境，令牌存取/信封解包等纯逻辑）
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.ts'],
  },
})
