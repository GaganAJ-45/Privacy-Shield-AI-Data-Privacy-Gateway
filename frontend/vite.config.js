import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    cors: false,
    // Preserve the original Host for Django's same-origin CSRF check.
    proxy: { '/api/': { target: 'http://127.0.0.1:8000', changeOrigin: false, xfwd: false } },
  },
})
