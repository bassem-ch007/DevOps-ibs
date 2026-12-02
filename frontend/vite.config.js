import react, { reactCompilerPreset } from '@vitejs/plugin-react'
import babel from '@rolldown/plugin-babel'
import tailwindcss from '@tailwindcss/vite'
import process from 'node:process'
import { defineConfig, loadEnv } from 'vite'

// The app always calls the API on its own origin under /api (src/api/client.js).
// In development Vite forwards /api to the gateway; in Docker nginx does (frontend/nginx.conf).
// The browser's Origin header is forwarded unchanged, so the gateway's CSRF/Origin check
// still applies: the dev server origin must be listed in the gateway's ALLOWED_ORIGINS.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const gateway = env.GATEWAY_URL || 'http://localhost:8000'
  return {
    plugins: [react(), babel({ presets: [reactCompilerPreset()] }), tailwindcss()],
    server: {
      port: 5173,
      proxy: {
        '/api': {
          target: gateway,
          changeOrigin: false,
          rewrite: (path) => path.replace(/^\/api/, ''),
        },
      },
    },
  }
})
