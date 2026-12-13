from django.utils import timezone
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync

from apps.alerts.models import Alert
from apps.alerts.serializers import AlertSerializer
from apps.users.permissions import IsAdmin

from websocket.events import DASHBOARD_GROUP, ALERT_ACKNOWLEDGED


class AlertListView(APIView):
    """GET /api/alerts/ — optional filters: ?severity= &acknowledged= &from= &to= &limit= &type="""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        alerts = Alert.objects.select_related(
            'sensor', 'actuator', 'acknowledged_by'
        ).all()

        severity     = request.query_params.get('severity')
        acknowledged = request.query_params.get('acknowledged')
        from_date    = request.query_params.get('from')
        to_date      = request.query_params.get('to')
        alert_type   = request.query_params.get('type')
        limit        = request.query_params.get('limit')

        if severity:
            alerts = alerts.filter(severity=severity)
        if acknowledged is not None:
            alerts = alerts.filter(is_acknowledged=acknowledged.lower() == 'true')
        if from_date:
            alerts = alerts.filter(triggered_at__gte=from_date)
        if to_date:
            alerts = alerts.filter(triggered_at__lte=to_date)
        if alert_type:
            alerts = alerts.filter(type=alert_type)

        # Default: only show last 7 days to prevent overload, unless specific date filters applied
        if not from_date and not acknowledged:
            from datetime import timedelta
            week_ago = timezone.now() - timedelta(days=7)
            alerts = alerts.filter(triggered_at__gte=week_ago)

        # Order by newest first
        alerts = alerts.order_by('-triggered_at')

        # Apply limit (default 50, max 200)
        try:
            limit_val = int(limit) if limit else 50
            limit_val = min(max(limit_val, 1), 200)
        except ValueError:
            limit_val = 50
        alerts = alerts[:limit_val]

        return Response(AlertSerializer(alerts, many=True).data)


class AlertAcknowledgeView(APIView):
    """POST /api/alerts/:id/acknowledge/ — admin only."""
    permission_classes = [IsAdmin]

    def post(self, request, alert_id):
        try:
            alert = Alert.objects.select_related(
                'sensor', 'actuator', 'acknowledged_by'
            ).get(id=alert_id)
        except Alert.DoesNotExist:
            return Response({'detail': 'Alert not found.'}, status=status.HTTP_404_NOT_FOUND)

        if alert.is_acknowledged:
            return Response(
                {'detail': 'Alert already acknowledged.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        alert.is_acknowledged = True
        alert.acknowledged_by = request.user
        alert.acknowledged_at = timezone.now()
        alert.save(update_fields=['is_acknowledged', 'acknowledged_by', 'acknowledged_at'])

        _broadcast_alert_acknowledged(alert)

        return Response(AlertSerializer(alert).data)


class AlertBulkAcknowledgeView(APIView):
    """POST /api/alerts/acknowledge-all/ — bulk acknowledge all pending alerts."""
    permission_classes = [IsAdmin]

    def post(self, request):
        alert_type = request.data.get('type')  # Optional: filter by type
        severity = request.data.get('severity')  # Optional: filter by severity

        # Build queryset of pending alerts
        pending = Alert.objects.filter(is_acknowledged=False)

        if alert_type:
            pending = pending.filter(type=alert_type)
        if severity:
            pending = pending.filter(severity=severity)

        count = pending.count()

        if count == 0:
            return Response({'message': 'No pending alerts to acknowledge.', 'count': 0})

        # Bulk update
        now = timezone.now()
        pending.update(
            is_acknowledged=True,
            acknowledged_by=request.user,
            acknowledged_at=now
        )

        return Response({
            'message': f'{count} alert(s) acknowledged successfully.',
            'count': count
        })


class AlertStatsView(APIView):
    """GET /api/alerts/stats/ — get alert statistics summary."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.db.models import Count
        from datetime import timedelta

        now = timezone.now()
        today = now.replace(hour=0, minute=0, second=0, microsecond=0)

        stats = {
            'total_pending': Alert.objects.filter(is_acknowledged=False).count(),
            'total_acknowledged': Alert.objects.filter(is_acknowledged=True).count(),
            'today': Alert.objects.filter(triggered_at__gte=today).count(),
            'this_week': Alert.objects.filter(triggered_at__gte=now - timedelta(days=7)).count(),
            'by_severity': dict(Alert.objects.filter(is_acknowledged=False)
                .values('severity').annotate(count=Count('id'))
                .values_list('severity', 'count')),
            'by_type': dict(Alert.objects.filter(is_acknowledged=False)
                .values('type').annotate(count=Count('id'))
                .values_list('type', 'count')),
        }

        return Response(stats)


def _broadcast_alert_acknowledged(alert):
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        DASHBOARD_GROUP,
        {
            'type':            ALERT_ACKNOWLEDGED,
            'alert_id':        str(alert.id),
            # acknowledged_by is a FK to User — send username if available
            'acknowledged_by': alert.acknowledged_by.username if alert.acknowledged_by else None,
            'acknowledged_at': alert.acknowledged_at.isoformat(),
        },
    )
