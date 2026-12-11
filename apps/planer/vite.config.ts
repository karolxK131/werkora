import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
// @ts-expect-error – zwykły moduł JS bez typów
import { pwaServiceWorker } from './scripts/pwa-plugin.mjs'

export default defineConfig({
  plugins: [react(), pwaServiceWorker()],
  base: './',
  build: { target: 'es2023', chunkSizeWarningLimit: 2000 },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['src/test/setup.ts'],
  },
})
