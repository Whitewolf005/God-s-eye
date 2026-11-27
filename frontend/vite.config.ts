import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Both development and production-preview UI must forward /api to the local API.
// Preview is local-only, not a secure production deployment topology.
const apiProxy = { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true } }

export default defineConfig({
  plugins: [react()],
  server: { host: '127.0.0.1', port: 5173, proxy: apiProxy },
  preview: { host: '127.0.0.1', port: 4173, proxy: apiProxy },
})
