from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status
from channels.layers import get_channel_layer
from asgiref.sync import async_to_sync

from apps.actuators.models import Actuator, Action
from apps.actuators.serializers import ActuatorSerializer, ActionSerializer, TriggerActionSerializer
from apps.users.permissions import IsAdmin
from apps.sensors.mqtt_publisher import publish_actuator_command, publish_fan_speed, publish_auto_mode, publish_actuator_mode

from websocket.events import DASHBOARD_GROUP, ACTUATOR_UPDATED


class ActuatorListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        actuators = Actuator.objects.all().order_by('created_at')
        zone = request.query_params.get('zone')
        if zone in ('serre', 'exterieur'):
            actuators = actuators.filter(zone=zone)
        return Response(ActuatorSerializer(actuators, many=True).data)


class ActuatorActionsView(APIView):
    """GET /api/actuators/actions/ — list all actuator actions, newest first."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Action.objects.select_related('actuator', 'triggered_by').order_by('-triggered_at')

        from_dt = request.query_params.get('from')
        to_dt   = request.query_params.get('to')
        if from_dt:
            qs = qs.filter(triggered_at__gte=from_dt)
        if to_dt:
            qs = qs.filter(triggered_at__lte=to_dt)

        return Response(ActionSerializer(qs[:200], many=True).data)


class ActuatorActionView(APIView):
    """POST /api/actuators/:id/action/ — admin only, triggers on/off."""
    permission_classes = [IsAdmin]

    def post(self, request, actuator_id):
        try:
            actuator = Actuator.objects.get(id=actuator_id)
        except Actuator.DoesNotExist:
            return Response({'detail': 'Actuator not found.'}, status=status.HTTP_404_NOT_FOUND)

        serializer = TriggerActionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        action = Action.objects.create(
            actuator=actuator,
            triggered_by=request.user,
            action_type=serializer.validated_data['action_type'],
            source=serializer.validated_data.get('source', Action.Source.WEB),
            notes=serializer.validated_data.get('notes', ''),
        )

        # trg_actuator_on_action DB trigger updates actuator.status + last_triggered_at.
        # Refresh to get those trigger-managed values before broadcasting.
        actuator.refresh_from_db()

        _broadcast_actuator_update(actuator)

        # Also send command to ESP32 via MQTT so it physically activates.
        # Map DB type values to simpler MQTT actuator_type names.
        mqtt_type_map = {
            'pump':        'pump',
            'refill_pump': 'refill_pump',
            'ventilation': 'fan',
            'lighting':    'light',
        }
        mqtt_type = mqtt_type_map.get(actuator.type, actuator.type)
        publish_actuator_command(
            actuator_type=mqtt_type,
            command=serializer.validated_data['action_type'],
            actuator_id=str(actuator.id),
            zone=actuator.zone,
        )

        return Response({
            'action':   ActionSerializer(action).data,
            'actuator': ActuatorSerializer(actuator).data,
        }, status=status.HTTP_201_CREATED)


def _broadcast_actuator_update(actuator):
    channel_layer = get_channel_layer()
    async_to_sync(channel_layer.group_send)(
        DASHBOARD_GROUP,
        {
            'type':              ACTUATOR_UPDATED,
            'actuator_id':       str(actuator.id),
            'status':            actuator.status,
            'last_triggered_at': (
                actuator.last_triggered_at.isoformat()
                if actuator.last_triggered_at else None
            ),
        },
    )


class FanSpeedView(APIView):
    """POST /api/actuators/fan/speed/ — set fan speed via slider (0-100%)."""
    permission_classes = [IsAdmin]

    def post(self, request):
        speed = request.data.get('speed', None)
        if speed is None:
            return Response({'detail': 'Speed value required (0-100).'}, status=status.HTTP_400_BAD_REQUEST)

        try:
            speed = int(speed)
            if not (0 <= speed <= 100):
                raise ValueError()
        except (ValueError, TypeError):
            return Response({'detail': 'Speed must be an integer between 0 and 100.'}, status=status.HTTP_400_BAD_REQUEST)

        # Publish to MQTT for ESP32
        success = publish_fan_speed(speed)

        if success:
            return Response({'speed': speed, 'message': f'Fan speed set to {speed}%'}, status=status.HTTP_200_OK)
        else:
            return Response({'detail': 'Failed to publish fan speed to MQTT.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


class AutoModeView(APIView):
    """POST /api/actuators/auto/ — resume automatic control for all actuators."""
    permission_classes = [IsAdmin]

    def post(self, request):
        success = publish_auto_mode()
        if success:
            return Response({'message': 'Automatic control resumed for all actuators'}, status=status.HTTP_200_OK)
        else:
            return Response({'detail': 'Failed to resume auto mode via MQTT.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)


class ActuatorModeView(APIView):
    """POST /api/actuators/mode/ — set mode (auto/manual) for specific actuator.

    When switching to MANUAL mode, the actuator is automatically stopped (turn_off)
    to give user full control and prevent unexpected automatic triggers.
    """
    permission_classes = [IsAdmin]

    def post(self, request):
        target = request.data.get('target', '')  # 'fan', 'light', 'pump', 'all'
        mode = request.data.get('mode', '')      # 'auto' or 'manual'
        zone = request.data.get('zone', 'serre')  # 'serre' or 'exterieur'

        if target not in ('fan', 'light', 'pump', 'all'):
            return Response({'detail': 'Target must be fan, light, pump, or all.'}, status=status.HTTP_400_BAD_REQUEST)
        if mode not in ('auto', 'manual'):
            return Response({'detail': 'Mode must be auto or manual.'}, status=status.HTTP_400_BAD_REQUEST)
        if zone not in ('serre', 'exterieur'):
            return Response({'detail': 'Zone must be serre or exterieur.'}, status=status.HTTP_400_BAD_REQUEST)

        # Map target names to actuator types in DB
        type_map = {
            'fan': 'ventilation',
            'light': 'lighting',
            'pump': 'pump',
            # refill_pump': 'pump',  # We don't have a separate actuator type for refill pump, it's just a pump in the DB
        }

        # When switching to MANUAL, stop the actuator immediately (in this zone)
        if mode == 'manual' and target != 'all':
            db_type = type_map.get(target)
            if db_type:
                try:
                    actuator = Actuator.objects.get(type=db_type, zone=zone)
                    if actuator.status == 'on':
                        # Send turn_off command to stop the actuator in this zone
                        publish_actuator_command(
                            actuator_type=target,
                            command='turn_off',
                            actuator_id=str(actuator.id),
                            zone=zone,
                        )
                        # Create action record (DB trigger updates actuator.status)
                        Action.objects.create(
                            actuator=actuator,
                            triggered_by=request.user,
                            action_type='turn_off',
                            source=Action.Source.WEB,
                            notes=f'Stopped when switching to manual mode (zone: {zone})',
                        )
                        actuator.refresh_from_db()
                        _broadcast_actuator_update(actuator)
                except Actuator.DoesNotExist:
                    pass  # Continue with mode change even if actuator not found

        success = publish_actuator_mode(target, mode, zone=zone)
        if success:
            action_msg = ' (actuator stopped)' if mode == 'manual' and target != 'all' else ''
            return Response({
                'target': target,
                'mode': mode,
                'message': f'{target} set to {mode} mode{action_msg}'
            }, status=status.HTTP_200_OK)
        else:
            return Response({'detail': 'Failed to publish mode change to MQTT.'}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
