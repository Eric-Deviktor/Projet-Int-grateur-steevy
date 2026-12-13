import fs from 'node:fs'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// HTTPS: start.ps1 / start.sh export SSL_KEY_FILE and SSL_CERT_FILE (mkcert certs).
// Without them (plain `npm run dev`) Vite falls back to HTTP.
const keyFile = process.env.SSL_KEY_FILE
const certFile = process.env.SSL_CERT_FILE
const https =
  keyFile && certFile && fs.existsSync(keyFile) && fs.existsSync(certFile)
    ? { key: fs.readFileSync(keyFile), cert: fs.readFileSync(certFile) }
    : undefined

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    https,
    allowedHosts: true, // reachable by LAN IP, agrismart.local, etc.
  },
})
