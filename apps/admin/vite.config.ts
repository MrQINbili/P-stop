import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 开发时由 Vite 提供页面并把 /api 原样转发给本机 FastAPI；生产构建仍由 FastAPI 同源托管。
export default defineConfig({
  plugins: [vue()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: false,
      },
    },
  },
})
