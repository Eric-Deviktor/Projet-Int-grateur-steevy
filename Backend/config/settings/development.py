from .base import *
from decouple import config

DEBUG = True

# Single variable you edit when you move to a new network: LAN_HOST.
# Everything below is built from it.
FRONTEND_PORT = config('FRONTEND_PORT', default=5173, cast=int)

_default_hosts = ['localhost', '127.0.0.1', '0.0.0.0', 'agrismart.local']
if LAN_HOST and LAN_HOST not in _default_hosts:
    _default_hosts.append(LAN_HOST)

# Still allow override via .env if someone wants to add a domain/tunnel.
ALLOWED_HOSTS = config(
    'ALLOWED_HOSTS',
    default=','.join(_default_hosts),
    cast=lambda v: [s.strip() for s in v.split(',') if s.strip()]
)


LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'handlers': {
        'console': {'class': 'logging.StreamHandler'},
    },
    'root': {
        'handlers': ['console'],
        'level': 'WARNING',
    },
    'loggers': {
        'websocket': {'handlers': ['console'], 'level': 'DEBUG', 'propagate': False},
        'django': {'handlers': ['console'], 'level': 'INFO',    'propagate': False},
    },
}

def _origins_for(hosts, port):
    return [f'{scheme}://{h}:{port}' for h in hosts for scheme in ('https', 'http')]

_default_origins = _origins_for(_default_hosts, FRONTEND_PORT)

CORS_ALLOWED_ORIGINS = config(
    'CORS_ALLOWED_ORIGINS',
    default=','.join(_default_origins),
    cast=lambda v: [s.strip() for s in v.split(',') if s.strip()],
)
CORS_ALLOW_CREDENTIALS = True

# In dev: allow all origins so a phone or another LAN device can connect.
# Set CORS_ALLOW_ALL=False in .env to restrict to CORS_ALLOWED_ORIGINS.
CORS_ALLOW_ALL_ORIGINS = config('CORS_ALLOW_ALL', default=True, cast=bool)

CSRF_TRUSTED_ORIGINS = config(
    'CSRF_TRUSTED_ORIGINS',
    default=','.join(_default_origins),
    cast=lambda v: [s.strip() for s in v.split(',') if s.strip()],
)
