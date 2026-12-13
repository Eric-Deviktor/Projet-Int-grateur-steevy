import { useEffect, useRef, useCallback } from 'react';
import { getToken, clearToken } from '../services/api';
import { WS_URL } from '../config';

// WebSocket close codes that indicate auth failure
const AUTH_ERROR_CODES = [1008, 1011]; // Policy Violation, Internal Error
const MAX_AUTH_RETRIES = 5;

export function useWebSocket(onMessage) {
  const wsRef      = useRef(null);
  const timerRef   = useRef(null);
  const mountedRef = useRef(true);
  const onMsgRef   = useRef(onMessage);
  const retryRef   = useRef(0);
  const authFailRef = useRef(0);
  onMsgRef.current = onMessage;

  const connect = useCallback(() => {
    const token = getToken();
    if (!token || !mountedRef.current) return;

    const url = `${WS_URL}?token=${token}`;
    const ws  = new WebSocket(url);
    wsRef.current = ws;

    ws.onopen = () => {
      retryRef.current = 0;
      authFailRef.current = 0;
    };

    ws.onmessage = (e) => {
      try {
        const data = JSON.parse(e.data);
        onMsgRef.current?.(data);
      } catch { /* ignore malformed frame */ }
    };

    ws.onclose = (event) => {
      if (!mountedRef.current) return;

      // Detect auth failures: immediate close after connection
      // or abnormal closure without successful connection
      const wasAuthError = AUTH_ERROR_CODES.includes(event.code) ||
                          (event.code === 1006 && authFailRef.current > 0);

      if (wasAuthError || (event.code === 1006 && retryRef.current === 0)) {
        authFailRef.current += 1;
      }

      // If too many auth failures, trigger logout and redirect
      if (authFailRef.current >= MAX_AUTH_RETRIES) {
        clearToken();
        window.dispatchEvent(new Event('auth:expired'));
        return;
      }

      // Exponential back-off: 1s, 2s, 4s, 8s … capped at 30s
      const delay = Math.min(1000 * 2 ** retryRef.current, 30000);
      retryRef.current += 1;
      timerRef.current = setTimeout(connect, delay);
    };

    // onerror is always followed by onclose — no need to call ws.close() here.
    // Calling close() on a CONNECTING socket causes a browser warning.
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    connect();
    return () => {
      mountedRef.current = false;
      clearTimeout(timerRef.current);
      const ws = wsRef.current;
      if (!ws) return;
      if (ws.readyState === WebSocket.CONNECTING) {
        // Don't close mid-handshake — wait for open then close silently.
        ws.onopen  = () => ws.close();
        ws.onclose = null;
      } else {
        ws.close();
      }
    };
  }, [connect]);
}
