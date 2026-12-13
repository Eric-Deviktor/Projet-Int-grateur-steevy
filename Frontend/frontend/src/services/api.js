import { API_URL as BASE_URL } from '../config';

let _accessToken = null;
let _refreshPromise = null;
let _tokenResolvers = [];

export const setToken = (t) => {
  _accessToken = t;
  // Resolve any pending waiters
  while (_tokenResolvers.length > 0) {
    const resolve = _tokenResolvers.shift();
    resolve(t);
  }
};

export const getToken = () => _accessToken;

export const clearToken = () => {
  _accessToken = null;
  _tokenResolvers = [];
};

// Wait for token to be set (used after login)
function waitForToken(timeoutMs = 5000) {
  if (_accessToken) return Promise.resolve(_accessToken);
  return new Promise((resolve, reject) => {
    _tokenResolvers.push(resolve);
    setTimeout(() => {
      const idx = _tokenResolvers.indexOf(resolve);
      if (idx > -1) _tokenResolvers.splice(idx, 1);
      reject(new Error('Timeout waiting for token'));
    }, timeoutMs);
  });
}

async function _doRefresh() {
  const res = await fetch(`${BASE_URL}/api/auth/token/refresh/`, {
    method: 'POST',
    credentials: 'include',
  });
  if (!res.ok) throw new Error('Session expired');
  const data = await res.json();
  setToken(data.access_token);
  return data.access_token;
}

function _refreshOnce() {
  if (!_refreshPromise) {
    _refreshPromise = _doRefresh().finally(() => { _refreshPromise = null; });
  }
  return _refreshPromise;
}

export async function request(method, path, body = null, retry = true) {
  // If no token and we're not on login page, wait a bit for token (post-login scenario)
  if (!_accessToken && typeof window !== 'undefined' && window.location.pathname !== '/') {
    try {
      await waitForToken(500);
    } catch {
      // Token didn't arrive in time, continue anyway (will trigger refresh or fail)
    }
  }

  const headers = {};
  if (body !== null) headers['Content-Type'] = 'application/json';
  // Only send Authorization header if we have a token
  // This prevents 401 on public endpoints and allows proper refresh flow
  if (_accessToken) {
    headers['Authorization'] = `Bearer ${_accessToken}`;
  }

  const opts = { method, headers, credentials: 'include' };
  if (body !== null) opts.body = JSON.stringify(body);

  const res = await fetch(`${BASE_URL}${path}`, opts);

  // Handle 401 - try to refresh token and retry once
  if (res.status === 401 && retry) {
    // Wait for any ongoing refresh, or trigger a new one
    try {
      await _refreshOnce();
      // After successful refresh, retry the request with the new token
      return request(method, path, body, false);
    } catch {
      // Refresh failed - clear everything and redirect
      clearToken();
      localStorage.removeItem('agrismart_user');
      window.dispatchEvent(new Event('auth:expired'));
      if (window.location.pathname !== '/') {
        window.location.href = '/';
      }
      throw new Error('Session expirée. Veuillez vous reconnecter.');
    }
  }

  if (!res.ok) {
    let detail = `Erreur HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || Object.values(err).flat().join(' ') || detail;
    } catch { /* ignore */ }
    throw new Error(detail);
  }

  const text = await res.text();
  return text ? JSON.parse(text) : null;
}

export const get   = (path)       => request('GET',   path);
export const post  = (path, body) => request('POST',  path, body);
export const patch = (path, body) => request('PATCH', path, body);

// Like request() but returns the raw Response (for CSV/blob downloads).
export async function download(method, path, body = null, retry = true) {
  const headers = {};
  if (body !== null) headers['Content-Type'] = 'application/json';
  if (_accessToken)  headers['Authorization'] = `Bearer ${_accessToken}`;

  const opts = { method, headers, credentials: 'include' };
  if (body !== null) opts.body = JSON.stringify(body);

  const res = await fetch(`${BASE_URL}${path}`, opts);

  if (res.status === 401 && retry) {
    try {
      await _refreshOnce();
      return download(method, path, body, false);
    } catch {
      clearToken();
      window.dispatchEvent(new Event('auth:expired'));
      throw new Error('Session expirée. Veuillez vous reconnecter.');
    }
  }

  if (!res.ok) {
    let detail = `Erreur HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || Object.values(err).flat().join(' ') || detail;
    } catch { /* ignore */ }
    throw new Error(detail);
  }

  return res;
}
