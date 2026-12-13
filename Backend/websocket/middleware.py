import logging
from urllib.parse import parse_qs
from django.utils import timezone
from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from config.debug_log import debug_log

logger = logging.getLogger(__name__)


class JWTAuthMiddleware(BaseMiddleware):
    """
    Reads the access token from the WebSocket query string:
        ws://domain/ws/dashboard/?token=<access_token>

    WebSocket connections cannot send custom headers after the HTTP upgrade,
    so the token is passed as a query parameter instead.

    Sets scope['user'] to the authenticated User, or None if invalid.
    """

    async def __call__(self, scope, receive, send):
        token_str = _extract_token(scope)

        if token_str:
            # region agent log
            debug_log(
                location="websocket/middleware.py:29",
                message="ws_auth_token_present",
                data={},
                hypothesisId="D",
            )
            # endregion
            scope['user'] = await _resolve_user(token_str)
        else:
            # region agent log
            debug_log(
                location="websocket/middleware.py:40",
                message="ws_auth_no_token",
                data={},
                hypothesisId="D",
            )
            # endregion
            scope['user'] = None

        return await super().__call__(scope, receive, send)


def _extract_token(scope):
    query_string = scope.get('query_string', b'').decode('utf-8')
    params       = parse_qs(query_string)
    tokens       = params.get('token', [])
    return tokens[0] if tokens else None


@database_sync_to_async
def _resolve_user(raw_token):
    from apps.authentication.utils import hash_token
    from apps.authentication.models import AccessToken

    token_hash = hash_token(raw_token)
    try:
        token = (
            AccessToken.objects
            .select_related('user', 'session')
            .get(token_hash=token_hash)
        )
    except AccessToken.DoesNotExist:
        # region agent log
        debug_log(
            location="websocket/middleware.py:68",
            message="ws_auth_token_not_found",
            data={"token_hash_prefix": token_hash[:8]},
            hypothesisId="D",
        )
        # endregion
        logger.warning('WS auth: token not found in DB (hash prefix: %s)', token_hash[:8])
        return None
    except Exception as exc:
        # region agent log
        debug_log(
            location="websocket/middleware.py:80",
            message="ws_auth_db_error",
            data={"error": str(exc)},
            hypothesisId="B",
        )
        # endregion
        logger.error('WS auth: DB error looking up token: %s', exc)
        return None

    if token.revoked_at is not None:
        logger.warning('WS auth: token revoked (user=%s)', token.user_id)
        return None
    if token.expires_at <= timezone.now():
        logger.warning('WS auth: token expired (user=%s)', token.user_id)
        return None
    if not token.session.is_active:
        logger.warning('WS auth: session revoked (user=%s)', token.user_id)
        return None
    if not token.user.is_active:
        logger.warning('WS auth: user inactive (user=%s)', token.user_id)
        return None

    # region agent log
    debug_log(
        location="websocket/middleware.py:109",
        message="ws_auth_user_resolved",
        data={"user_id": str(token.user_id)},
        hypothesisId="D",
    )
    # endregion
    return token.user


def JWTAuthMiddlewareStack(inner):
    """Wraps the inner application with JWT auth middleware."""
    return JWTAuthMiddleware(inner)
