"""
MQTT message handler.

Topics consumed:
  {prefix}/readings/{sensor_type}            payload: {"value": <number>, "zone"?: <zone>}
  {prefix}/readings/{zone}/{sensor_type}     payload: {"value": <number>}
  {prefix}/status/{sensor_type}              payload: "online" | "offline" | "error"
  {prefix}/status/{zone}/{sensor_type}       payload: same

sensor_type must match one of Sensor.Type choices.
zone is 'serre' or 'exterieur' (defaults to 'serre' if missing).
"""
import json
import logging

from django.utils import timezone
from channels.layers import get_channel_layer
from apps.iot.email import notify_alert, notify_sensor_offline
from asgiref.sync import async_to_sync
from config.debug_log import debug_log

from websocket.events import (
    DASHBOARD_GROUP,
    SENSOR_READING,
    ALERT_NEW,
    SENSOR_STATUS,
)

logger = logging.getLogger(__name__)

_channel_layer = None

# ---------------------------------------------------------------------------
# Selective-save state
# ---------------------------------------------------------------------------
# Track when each sensor type was last persisted to DB.
# Readings within threshold are saved at most every SAVE_INTERVAL seconds.
# Readings that cross a threshold are always saved immediately.
_last_saved: dict = {}   # {sensor_type: datetime}
SAVE_INTERVAL = 600      # 10 minutes


def _get_channel_layer():
    global _channel_layer
    if _channel_layer is None:
        _channel_layer = get_channel_layer()
    return _channel_layer


def _broadcast(event: dict):
    """Send an event to the dashboard group via Redis channel layer.
    Catches exceptions so a Redis outage never crashes the MQTT subscriber."""
    try:
        async_to_sync(_get_channel_layer().group_send)(DASHBOARD_GROUP, event)
    except Exception:
        # region agent log
        debug_log(
            location="apps/iot/handler.py:41",
            message="broadcast_failed",
            data={"event_type": event.get("type")},
            hypothesisId="B",
        )
        # endregion
        logger.exception('Failed to broadcast event type=%s', event.get('type'))


# ---------------------------------------------------------------------------
# Entry point — passed as on_message to paho
# ---------------------------------------------------------------------------

def _parse_topic(topic: str):
    """Return (category, zone, sensor_type) from an MQTT topic.

    Supports both legacy and zoned formats:
      {prefix}/readings/{sensor_type}            -> zone defaults from payload or 'serre'
      {prefix}/readings/{zone}/{sensor_type}
    """
    parts = topic.split('/')
    if len(parts) < 3:
        return None, None, None

    # New zoned format: prefix/category/zone/sensor_type
    if len(parts) >= 4 and parts[-2] in ('serre', 'exterieur'):
        return parts[-3], parts[-2], parts[-1]

    # Legacy format: prefix/category/sensor_type
    return parts[-2], None, parts[-1]


def process_message(client, userdata, msg):
    topic   = msg.topic
    payload = msg.payload.decode('utf-8').strip()

    category, zone, sensor_type = _parse_topic(topic)
    if category is None:
        logger.warning('Ignored malformed topic: %s', topic)
        return

    try:
        # region agent log
        debug_log(
            location="apps/iot/handler.py:62",
            message="mqtt_message_received",
            data={
                "topic": topic,
                "category": category,
                "zone": zone,
                "sensor_type": sensor_type,
                "payload_len": len(payload),
            },
            hypothesisId="A",
        )
        # endregion
        if category == 'readings':
            _handle_reading(sensor_type, payload, zone=zone)
        elif category == 'status':
            _handle_status(sensor_type, payload, zone=zone)
        else:
            logger.debug('Ignored unknown category "%s" on topic %s', category, topic)
    except Exception:
        # region agent log
        debug_log(
            location="apps/iot/handler.py:83",
            message="mqtt_message_unhandled_exception",
            data={"topic": topic, "category": category, "sensor_type": sensor_type},
            hypothesisId="A",
        )
        # endregion
        logger.exception('Unhandled error processing MQTT topic %s', topic)


# ---------------------------------------------------------------------------
# Reading handler
# ---------------------------------------------------------------------------

def _crosses_threshold(value: float, threshold) -> bool:
    """Return True if value is outside the threshold bounds."""
    if threshold is None:
        return False
    if threshold.min_value is not None and value < float(threshold.min_value):
        return True
    if threshold.max_value is not None and value > float(threshold.max_value):
        return True
    return False


def _handle_reading(sensor_type: str, raw_payload: str, zone: str = None):
    from apps.sensors.models import Sensor, SensorReading
    from apps.sensors.models import Threshold
    from apps.alerts.models  import Alert
    from apps.iot.monitor import validate_incoming_reading

    # Parse payload
    try:
        data = json.loads(raw_payload)
        value = float(data['value'])
        # Allow payload to override zone if topic didn't carry one
        if zone is None:
            zone = data.get('zone')
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        logger.warning('Bad reading payload for %s: %r', sensor_type, raw_payload)
        return

    # Default zone
    if zone not in ('serre', 'exterieur'):
        zone = 'serre'

    # Resolve sensor (filter by zone first, fall back to type only)
    qs = Sensor.objects.filter(type=sensor_type, is_active=True, zone=zone)
    sensor = qs.first()
    if sensor is None:
        sensor = Sensor.objects.filter(type=sensor_type, is_active=True).first()
        if sensor is None:
            logger.warning('No active sensor for type="%s" zone="%s" — reading dropped.', sensor_type, zone)
            return

    # Validate reading (range check, stuck sensor detection)
    should_process, validation_msg = validate_incoming_reading(sensor, value)
    if not should_process:
        logger.warning('Invalid reading rejected for %s: %s', sensor.name, validation_msg)
        return
    elif validation_msg == "stuck_warning":
        logger.warning('Stuck sensor detected for %s but processing anyway', sensor.name)

    # Always broadcast to frontend via WebSocket
    now = timezone.now()
    _broadcast({
        'type':        SENSOR_READING,
        'sensor_id':   str(sensor.id),
        'value':       value,
        'measured_at': now.isoformat(),
        'unit':        sensor.unit,
    })

    # Decide whether to persist this reading to the DB
    threshold      = Threshold.objects.filter(sensor_type=sensor_type).first()
    crosses        = _crosses_threshold(value, threshold)
    save_key       = str(sensor.id)
    last_saved     = _last_saved.get(save_key)
    interval_elapsed = (last_saved is None or (now - last_saved).total_seconds() >= SAVE_INTERVAL)

    if not crosses and not interval_elapsed:
        logger.debug('Reading skipped (within threshold, last saved %ss ago): %s = %s',
                     int((now - last_saved).total_seconds()) if last_saved else '∞',
                     sensor.name, value)
        return

    # Persist reading — DB trigger creates alert if threshold is crossed
    _last_saved[save_key] = now
    ingested_at = now
    SensorReading.objects.create(sensor=sensor, value=value)

    # Query alerts created by the DB trigger
    new_alerts = (
        Alert.objects
        .filter(sensor=sensor, triggered_at__gte=ingested_at)
        .select_related('sensor', 'actuator')
    )

    for alert in new_alerts:
        _broadcast({
            'type':          ALERT_NEW,
            'alert_id':      str(alert.id),
            'alert_type':    alert.type,
            'severity':      alert.severity,
            'message':       alert.message,
            'sensor_name':   alert.sensor.name   if alert.sensor   else None,
            'actuator_name': alert.actuator.name if alert.actuator else None,
            'triggered_at':  alert.triggered_at.isoformat(),
        })
        if alert.severity == 'high':
            notify_alert(alert)

    logger.info(
        'Reading saved: %s = %s %s%s',
        sensor.name, value, sensor.unit,
        f'  +{len(new_alerts)} alert(s)' if new_alerts else '',
    )


# ---------------------------------------------------------------------------
# Status handler
# ---------------------------------------------------------------------------

def _handle_status(sensor_type: str, raw_payload: str, zone: str = None):
    from apps.sensors.models import Sensor

    status_value = raw_payload.lower()
    if status_value not in ('online', 'offline', 'error'):
        logger.warning('Unknown status %r for sensor type "%s".', status_value, sensor_type)
        return

    if zone not in ('serre', 'exterieur'):
        zone = 'serre'

    sensor = Sensor.objects.filter(type=sensor_type, zone=zone).first()
    if sensor is None:
        sensor = Sensor.objects.filter(type=sensor_type).first()
        if sensor is None:
            logger.warning('No sensor found for type="%s" zone="%s".', sensor_type, zone)
            return

    new_active = (status_value == 'online')

    if sensor.is_active != new_active:
        sensor.is_active = new_active
        # trg_log_sensor_status DB trigger fires automatically on this UPDATE
        sensor.save(update_fields=['is_active'])

        # Broadcast only when the status actually changed
        _broadcast({
            'type':      SENSOR_STATUS,
            'sensor_id': str(sensor.id),
            'status':    status_value,
            'reason':    None,
        })

        if status_value in ('offline', 'error'):
            notify_sensor_offline(sensor, status_value)

        logger.info('Status update: %s → %s', sensor.name, status_value)
    else:
        logger.debug('Status unchanged for %s (%s) — no broadcast.', sensor.name, status_value)
