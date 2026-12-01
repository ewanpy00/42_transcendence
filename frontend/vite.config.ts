import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Backend for `npm run dev`; in Docker, nginx does the same routing.
const backend = process.env.VITE_DEV_BACKEND ?? 'http://localhost:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': backend,
      '/ws': { target: backend, ws: true },
    },
  },
})
