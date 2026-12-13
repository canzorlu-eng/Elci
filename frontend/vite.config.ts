import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const API_TARGET = process.env.ELCI_API_URL ?? 'http://127.0.0.1:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Same-origin /api in dev, so no CORS; nginx does the same in Docker.
    proxy: { '/api': API_TARGET },
    // Pictogram.test.tsx checks icons against the backend's vocabulary, outside this folder.
    fs: { allow: ['.', '../data/vocab_ibb.json'] },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
  },
})
