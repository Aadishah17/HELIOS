import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

const localPort = Number(process.env.HELIOS_LOCAL_API_PORT ?? 8000)
if (!Number.isInteger(localPort) || localPort < 1 || localPort > 65535)
  throw new Error('HELIOS_LOCAL_API_PORT must be a local port number.')
const proxy = { '/api': 'http://127.0.0.1:' + localPort }

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy,
  },
  preview: {
    host: '127.0.0.1',
    port: 4173,
    strictPort: true,
    proxy,
    headers: {
      'Content-Security-Policy':
        "default-src 'self'; connect-src 'self' https: blob:; img-src 'self' blob: data:; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'",
    },
  },
  build: { target: 'es2022', manifest: true },
  test: {
    environment: 'jsdom',
    include: ['test/**/*.test.{ts,tsx}'],
    setupFiles: ['./test/setup.ts'],
    maxWorkers: 2,
    coverage: {
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/*.d.ts', 'src/main.tsx', 'src/contracts.ts'],
      reporter: ['text', 'json', 'html'],
    },
  },
})
