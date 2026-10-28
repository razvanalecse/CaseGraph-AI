import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react({ jsxImportSource: '@casegraph/english' }), tailwindcss()],
  resolve: { alias: { '@casegraph/english': fileURLToPath(new URL('./src/i18n', import.meta.url)) } },
  server: { proxy: { '/api': 'http://localhost:8000' } },
})
