/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { quizDataPlugin } from './vite-data-plugin.ts'

// Served at https://martinvolk.me/quiz/ (behind a login handled by Caddy).
export default defineConfig({
  base: '/quiz/',
  plugins: [react(), quizDataPlugin()],
  build: {
    outDir: 'dist',
    // Keep everything in files: the production CSP has no 'unsafe-inline' for scripts.
    assetsInlineLimit: 0,
  },
  server: { port: 5180, strictPort: true },
  preview: { port: 4180, strictPort: true },
  test: {
    include: ['src/**/*.test.ts', '*.test.ts'],
    environment: 'node',
  },
})
