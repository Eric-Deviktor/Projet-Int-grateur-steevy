import hmac
from django.conf import settings
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from apps.script_logs.models import ScriptLog
from apps.script_logs.serializers import ScriptLogSerializer, ScriptLogCreateSerializer
from apps.users.permissions import IsAdmin


class ScriptLogListView(APIView):
    """
    GET  /api/script-logs/ — admin only, with optional filters
    POST /api/script-logs/ — CLI scripts post their execution record (API key auth)
    """

    def get_permissions(self):
        if self.request.method == 'POST':
            return []  # Auth handled manually in post() — API key OR JWT admin
        return [IsAdmin()]

    def get(self, request):
        logs = ScriptLog.objects.select_related('executed_by').all()

        from_date = request.query_params.get('from')
        to_date   = request.query_params.get('to')

        if from_date:
            logs = logs.filter(executed_at__gte=from_date)
        if to_date:
            logs = logs.filter(executed_at__lte=to_date)

        return Response(ScriptLogSerializer(logs, many=True).data)

    def post(self, request):
        """
        Two accepted auth paths:
          1. X-API-Key header  — ESP32 / external scripts (no user context)
          2. JWT Bearer token  — CLI admin (user resolved from token)
        """
        user = None

        api_key = request.headers.get('X-API-Key', '')
        if api_key:
            # Path 1: API key (ESP32 / legacy scripts)
            if not hmac.compare_digest(api_key, settings.API_KEY_ESP32):
                return Response({'detail': 'Invalid API key.'}, status=status.HTTP_401_UNAUTHORIZED)
        else:
            # Path 2: JWT admin token (AA CLI)
            from apps.authentication.authentication import JWTAuthentication
            try:
                auth_result = JWTAuthentication().authenticate(request)
                if auth_result is None:
                    raise ValueError('No credentials provided.')
                user, _ = auth_result
                if not (user.is_active and user.role == 'admin'):
                    return Response({'detail': 'Admin access required.'}, status=status.HTTP_403_FORBIDDEN)
            except Exception:
                return Response(
                    {'detail': 'Provide a valid X-API-Key or admin JWT token.'},
                    status=status.HTTP_401_UNAUTHORIZED,
                )

        serializer = ScriptLogCreateSerializer(
            data=request.data,
            context={'user': user},
        )
        serializer.is_valid(raise_exception=True)
        log = serializer.save()

        return Response(ScriptLogSerializer(log).data, status=status.HTTP_201_CREATED)
