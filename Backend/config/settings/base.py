from pathlib import Path
from urllib.parse import urlparse
from decouple import config
from datetime import timedelta

BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = config('SECRET_KEY')


def _parse_db_url(url):
    p = urlparse(url)
    return {
        'NAME': p.path.lstrip('/'),
        'USER': p.username,
        'PASSWORD': p.password,
        'HOST': p.hostname,
        'PORT': str(p.port or 5432),
    }


INSTALLED_APPS = [
    'django.contrib.contenttypes',
    'django.contrib.auth',
    # Third-party
    'rest_framework',
    'corsheaders',
    'channels',
    # Project apps
    'apps.authentication',
    'apps.users',
    'apps.sensors',
    'apps.actuators',
    'apps.alerts',
    'apps.script_logs',
    'apps.exports',
    'apps.iot',
]

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'config.urls'
# WSGI_APPLICATION = 'config.wsgi.application'
ASGI_APPLICATION = 'config.asgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        **_parse_db_url(config('DATABASE_URL')),
        'CONN_MAX_AGE': 60,
    }
}

# DATABASES = {
#     'default': {
#         'ENGINE': 'django.db.backends.postgresql',
#         'NAME': config('DB_NAME'),
#         'USER': config('DB_USER'),
#         'PASSWORD': config('DB_PASSWORD'),
#         'HOST': config('DB_HOST'),  # Use unpooled host, no "-pooler"
#         'PORT': config('DB_PORT', default='5432'),
#         'OPTIONS': {
#             'sslmode': 'require',  # ← Add this
#         },
#     }
# }

CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels_redis.core.RedisChannelLayer',
        'CONFIG': {
            'hosts': [config('REDIS_URL', default='redis://127.0.0.1:6379')],
        },
    }
}

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'apps.authentication.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_RENDERER_CLASSES': [
        'rest_framework.renderers.JSONRenderer',
    ],
    'EXCEPTION_HANDLER': 'apps.authentication.exceptions.custom_exception_handler',
}

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(
        minutes=config('ACCESS_TOKEN_LIFETIME_MINUTES', default=60, cast=int)
    ),
    'REFRESH_TOKEN_LIFETIME': timedelta(
        days=config('REFRESH_TOKEN_LIFETIME_DAYS', default=7, cast=int)
    ),
    'ROTATE_REFRESH_TOKENS': False,  # Disabled to prevent race conditions with multiple tabs
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': config('SECRET_KEY'),
    'AUTH_HEADER_TYPES': ('Bearer',),
}

# ESP32 static API key — compared using hmac.compare_digest in IoT auth class
API_KEY_ESP32 = config('API_KEY_ESP32')

# LAN host — the single source of truth for the server's LAN IP.
# Set LAN_HOST in .env (e.g. 192.168.1.114) and it will propagate to:
#   - ALLOWED_HOSTS       (dev settings)
#   - CORS_ALLOWED_ORIGINS / CSRF_TRUSTED_ORIGINS (dev settings)
#   - MQTT_BROKER_HOST     (default below)
#   - CHANNEL_LAYERS Redis (if REDIS_URL not explicitly set)
LAN_HOST = config('LAN_HOST', default='127.0.0.1')

# MQTT broker (Mosquitto). Runs on THIS machine, so always default to loopback.
# LAN_HOST is only relevant for ESP32 / phones reaching into the server — the
# Django process itself talks to the broker locally.
MQTT_BROKER_HOST  = config('MQTT_BROKER_HOST',  default='127.0.0.1')
MQTT_BROKER_PORT  = config('MQTT_BROKER_PORT',  default=1883, cast=int)
MQTT_USERNAME     = config('MQTT_USERNAME',     default='')
MQTT_PASSWORD     = config('MQTT_PASSWORD',     default='')
MQTT_CLIENT_ID    = config('MQTT_CLIENT_ID',    default='agrismart-esp32')
MQTT_TOPIC_PREFIX = config('MQTT_TOPIC_PREFIX', default='agrismart')

# Email notifications
EMAIL_BACKEND      = config('EMAIL_BACKEND', default='django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST         = config('EMAIL_HOST',     default='smtp.gmail.com')
EMAIL_PORT         = config('EMAIL_PORT',     default=587, cast=int)
EMAIL_USE_TLS      = True
EMAIL_HOST_USER    = config('EMAIL_HOST_USER',     default='')
EMAIL_HOST_PASSWORD = config('EMAIL_HOST_PASSWORD', default='')
DEFAULT_FROM_EMAIL = config('EMAIL_HOST_USER',     default='')
ADMIN_EMAIL        = config('ADMIN_EMAIL',         default='')

LANGUAGE_CODE = 'fr-fr'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
