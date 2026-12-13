"""
Authentication for the AA CLI.

Token caching strategy:
  - After login, access + refresh tokens are saved to ~/.agrismart/session.json
  - On next command, the cached token is reused if it has not expired (14-min window)
  - On 401, a silent refresh is attempted; new tokens are written back to cache
  - Running 'agrismart config' clears the cache so credentials are re-evaluated
"""
import json
import requests
from datetime import datetime, timezone, timedelta
from pathlib import Path

import config

# ── Cache file location ───────────────────────────────────────────────────────
_CACHE_DIR  = Path.home() / '.agrismart'
_CACHE_FILE = _CACHE_DIR / 'session.json'
_TOKEN_TTL  = timedelta(minutes=14)   # 15-min token, 1-min safety buffer

# ── In-memory state ───────────────────────────────────────────────────────────
_access_token  = None
_refresh_token = None
_user_id       = None
_expires_at    = None   # datetime (UTC)


# ── Cache helpers ─────────────────────────────────────────────────────────────

def _save_cache() -> None:
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        _CACHE_FILE.write_text(
            json.dumps({
                'access_token':  _access_token,
                'refresh_token': _refresh_token,
                'user_id':       _user_id,
                'expires_at':    _expires_at.isoformat() if _expires_at else None,
                'api_url':       config.API_URL,
            }),
            encoding='utf-8',
        )
    except Exception:
        pass   # cache failure is never fatal


def _load_cache() -> bool:
    """
    Load tokens from disk. Returns True if a valid, unexpired token was found
    for the current API_URL (different server = different session).
    """
    global _access_token, _refresh_token, _user_id, _expires_at

    if not _CACHE_FILE.exists():
        return False
    try:
        data = json.loads(_CACHE_FILE.read_text(encoding='utf-8'))

        if data.get('api_url') != config.API_URL:
            return False   # cached for a different server

        expires_at = datetime.fromisoformat(data['expires_at'])
        if datetime.now(timezone.utc) >= expires_at:
            return False   # expired

        _access_token  = data['access_token']
        _refresh_token = data['refresh_token']
        _user_id       = data.get('user_id', '')
        _expires_at    = expires_at
        return True
    except Exception:
        return False


def clear_cache() -> None:
    """Delete the session cache (called by 'agrismart config')."""
    try:
        if _CACHE_FILE.exists():
            _CACHE_FILE.unlink()
    except Exception:
        pass


# ── Public API ────────────────────────────────────────────────────────────────

def login() -> None:
    """
    Ensure we have a valid access token.
    Order: 1) valid cache  2) silent refresh  3) fresh login
    """
    global _access_token, _refresh_token, _user_id, _expires_at

    # 1. Try cached token
    if _load_cache():
        return

    # 2. Try refresh if we have a refresh token but access expired
    if _refresh_token and _refresh():
        return

    # 3. Fresh login
    _do_login()


def _do_login() -> None:
    global _access_token, _refresh_token, _user_id, _expires_at

    resp = requests.post(
        f'{config.API_URL}/api/auth/login/',
        json={'email': config.EMAIL, 'password': config.PASSWORD},
        timeout=10,
    )
    if resp.status_code != 200:
        raise RuntimeError(f'Login failed ({resp.status_code}): {resp.text}')

    data           = resp.json()
    _access_token  = data['access_token']
    _refresh_token = resp.cookies.get('refresh_token')
    _user_id       = str(data.get('user', {}).get('id', ''))
    _expires_at    = datetime.now(timezone.utc) + _TOKEN_TTL
    _save_cache()


def _refresh() -> bool:
    global _access_token, _expires_at

    if not _refresh_token:
        return False
    try:
        resp = requests.post(
            f'{config.API_URL}/api/auth/token/refresh/',
            cookies={'refresh_token': _refresh_token},
            timeout=10,
        )
        if resp.status_code == 200:
            _access_token  = resp.json()['access_token']
            new_refresh    = resp.cookies.get('refresh_token')
            if new_refresh:
                _refresh_token = new_refresh
            _expires_at    = datetime.now(timezone.utc) + _TOKEN_TTL
            _save_cache()
            return True
    except Exception:
        pass
    return False


def get_headers() -> dict:
    if not _access_token:
        raise RuntimeError('Not authenticated. Call auth.login() first.')
    return {'Authorization': f'Bearer {_access_token}'}


def get_user_id() -> str:
    return _user_id or ''


def request_with_auth(method: str, url: str, **kwargs):
    """Wrapper that transparently retries once after a token refresh on 401."""
    resp = requests.request(method, url, headers=get_headers(), **kwargs)

    if resp.status_code == 401:
        if _refresh():
            resp = requests.request(method, url, headers=get_headers(), **kwargs)
        if resp.status_code == 401:
            raise RuntimeError('Session expired. Please re-run the command.')

    return resp
