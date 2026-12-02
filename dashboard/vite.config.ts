import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// In dev, the browser calls /api/* on the Vite server, which forwards to the backend.
// Same origin for the browser = no CORS issues, and the same paths work behind CloudFront later.
const apiTarget = process.env.API_PROXY_TARGET ?? 'http://localhost:8000'

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      '/api': {
        target: apiTarget,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, ''),
      },
    },
  },
})
