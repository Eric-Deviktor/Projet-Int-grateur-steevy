// Centralized runtime config for the frontend.
// All HTTP/WebSocket URLs are derived from VITE_API_URL.
// Set VITE_API_URL in:
//   - Frontend/frontend/.env.development  (npm run dev)
//   - Frontend/frontend/.env.production   (npm run build)
//
// Examples:
//   VITE_API_URL=http://localhost:8000        (work on this Mac only)
//   VITE_API_URL=http://192.168.1.114:8000    (LAN — phone, other PC)
//   VITE_API_URL=https://api.mydomain.com     (production)

// On this PC, "localhost" and "127.0.0.1" are different sites for cookies: the API must be
// called with the SAME host the page was opened on, or the refresh cookie is dropped (401).
const _api = new URL(import.meta.env.VITE_API_URL ?? 'https://localhost:8000');
const _loopback = ['localhost', '127.0.0.1'];
if (_loopback.includes(_api.hostname) && _loopback.includes(window.location.hostname)) {
  _api.hostname = window.location.hostname;
}
export const API_URL = _api.origin;

// Derive the WebSocket URL from API_URL so we only configure ONE variable.
export const WS_URL =
  API_URL.replace(/^https/, 'wss').replace(/^http/, 'ws') + '/ws/dashboard/';
