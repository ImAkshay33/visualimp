import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'
import basicSsl from '@vitejs/plugin-basic-ssl'

// Phone browsers only allow camera/mic access on HTTPS. The dev server serves HTTPS with a
// self-signed cert and proxies /ws and /api to the FastAPI backend, so the phone connects to a
// single secure origin (no mixed-content errors, no Chrome flags).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backend = env.BACKEND_URL || 'http://localhost:8000'
  return {
    plugins: [react(), basicSsl()],
    server: {
      host: true,
      port: 5173,
      proxy: {
        '/ws': { target: backend, ws: true, changeOrigin: true },
        '/api': { target: backend, changeOrigin: true },
      },
    },
  }
})
