import os
from django.core.asgi import get_asgi_application
from channels.routing import ProtocolTypeRouter, URLRouter
from channels.security.websocket import AllowedHostsOriginValidator

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.development')

from config.debug_log import debug_log
# region agent log
debug_log(
    location="config/asgi.py:10",
    message="asgi_module_imported",
    data={"DJANGO_SETTINGS_MODULE": os.environ.get("DJANGO_SETTINGS_MODULE")},
    hypothesisId="D",
)
# endregion

django_asgi_app = get_asgi_application()

from websocket.middleware import JWTAuthMiddlewareStack
import websocket.routing

application = ProtocolTypeRouter({
    'http': django_asgi_app,
    'websocket': AllowedHostsOriginValidator(
        JWTAuthMiddlewareStack(
            URLRouter(websocket.routing.websocket_urlpatterns)
        )
    ),
})
