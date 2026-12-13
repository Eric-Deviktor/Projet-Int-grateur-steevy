"""Publish threshold updates to MQTT so the ESP32 can react in real time.

The ESP32 subscribes to `{prefix}/config/thresholds` (retained).
Whenever an admin edits a threshold from the website, we publish the full
thresholds dictionary as a retained JSON message on that topic.

Using a short-lived client per publish keeps this decoupled from the
long-running `mqtt_subscriber` management command (which handles incoming
readings). For a Django API, "connect -> publish -> disconnect" is simpler
and avoids sharing state across threads.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone

import paho.mqtt.client as mqtt
from django.conf import settings

from apps.sensors.models import Threshold

logger = logging.getLogger(__name__)

CONFIG_TOPIC_SUFFIX = 'config/thresholds'
COMMAND_TOPIC_SUFFIX = 'commands/actuator'


def _serialize_thresholds() -> dict:
    thresholds = Threshold.objects.all().order_by('sensor_type')
    return {
        'updated_at': datetime.now(timezone.utc).isoformat(),
        'thresholds': {
            t.sensor_type: {
                'min': float(t.min_value) if t.min_value is not None else None,
                'max': float(t.max_value) if t.max_value is not None else None,
            }
            for t in thresholds
        },
    }


def publish_thresholds_to_mqtt() -> bool:
    """Publish all thresholds as a retained MQTT message.

    Returns True on success, False otherwise. Never raises.
    """
    client = None
    try:
        payload = json.dumps(_serialize_thresholds(), ensure_ascii=False)
        topic = f'{settings.MQTT_TOPIC_PREFIX}/{CONFIG_TOPIC_SUFFIX}'

        client = mqtt.Client(
            client_id=f'{settings.MQTT_CLIENT_ID}-publisher',
            clean_session=True,
            protocol=mqtt.MQTTv311,
        )
        if settings.MQTT_USERNAME:
            client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)

        # Short connection timeout to avoid blocking Django
        client.connect(
            host=settings.MQTT_BROKER_HOST,
            port=settings.MQTT_BROKER_PORT,
            keepalive=5,
            bind_address='',
            bind_port=0,
        )

        # Use loop() instead of loop_start() to avoid creating threads
        # that can hang and cause the "took too long to shut down" errors
        client.loop(timeout=0.1)

        info = client.publish(topic, payload, qos=1, retain=True)

        # Wait for publish with short timeout, processing network loop
        wait_start = datetime.now(timezone.utc)
        while not info.is_published():
            client.loop(timeout=0.05)
            if (datetime.now(timezone.utc) - wait_start).total_seconds() > 3:
                logger.warning('MQTT publish timeout for thresholds')
                break

        logger.info('Published thresholds retained message to %s', topic)
        return info.is_published()
    except Exception:
        logger.exception('Failed to publish thresholds to MQTT')
        return False
    finally:
        if client:
            try:
                client.disconnect()
                client.loop(timeout=0.1)
            except Exception:
                pass


def publish_actuator_command(actuator_type: str, command: str, actuator_id: str = None, zone: str = 'serre') -> bool:
    """Publish an actuator command (turn_on / turn_off) to MQTT.

    The ESP32 should subscribe to `{prefix}/commands/actuator/{type}` to receive
    manual on/off commands from the Control page. The zone field in the payload
    tells the ESP32 which physical actuator to target (e.g. greenhouse pump
    vs outdoor pump).

    Args:
        actuator_type: e.g. 'fan', 'light', 'pump'
        command: 'turn_on' or 'turn_off'
        actuator_id: optional UUID for tracing
        zone: 'serre' or 'exterieur'

    Returns True on success, False otherwise. Never raises.
    """
    client = None
    try:
        payload = json.dumps({
            'actuator_type': actuator_type,
            'command': command,
            'actuator_id': actuator_id,
            'zone': zone,
            'timestamp': datetime.now(timezone.utc).isoformat(),
        }, ensure_ascii=False)
        topic = f'{settings.MQTT_TOPIC_PREFIX}/{COMMAND_TOPIC_SUFFIX}/{actuator_type}'

        # Generate unique client_id per call to avoid conflicts
        client = mqtt.Client(
            client_id=f'{settings.MQTT_CLIENT_ID}-cmd-{uuid.uuid4().hex[:8]}',
            clean_session=True,
            protocol=mqtt.MQTTv311,
        )
        if settings.MQTT_USERNAME:
            client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)

        # Short timeouts to avoid blocking Django threads
        client.connect(
            host=settings.MQTT_BROKER_HOST,
            port=settings.MQTT_BROKER_PORT,
            keepalive=3,
        )

        # Non-blocking loop - no threads created
        client.loop(timeout=0.1)

        info = client.publish(topic, payload, qos=1, retain=False)

        # Short wait for publish acknowledgment
        wait_start = datetime.now(timezone.utc)
        while not info.is_published():
            client.loop(timeout=0.05)
            if (datetime.now(timezone.utc) - wait_start).total_seconds() > 2:
                logger.warning('MQTT publish timeout for actuator command')
                break

        logger.info('Published actuator command to %s: %s', topic, payload)
        return info.is_published()
    except Exception:
        logger.exception('Failed to publish actuator command to MQTT')
        return False
    finally:
        if client:
            try:
                client.disconnect()
                client.loop(timeout=0.1)
            except Exception:
                pass


def publish_fan_speed(speed_percent: int) -> bool:
    """Publish fan speed value (0-100%) from slider control.

    The ESP32 receives this on `agrismart/commands/actuator/fan_speed`
    and sets the PWM duty cycle directly, overriding auto-threshold control.

    Args:
        speed_percent: 0-100 (0=off, 100=full speed)

    Returns True on success, False otherwise. Never raises.
    """
    client = None
    try:
        # Clamp value to 0-100
        speed_percent = max(0, min(100, speed_percent))

        payload = json.dumps({
            'actuator_type': 'fan_speed',
            'value': speed_percent,
            'timestamp': datetime.now(timezone.utc).isoformat(),
        }, ensure_ascii=False)
        topic = f'{settings.MQTT_TOPIC_PREFIX}/{COMMAND_TOPIC_SUFFIX}/fan_speed'

        client = mqtt.Client(
            client_id=f'{settings.MQTT_CLIENT_ID}-fan-{uuid.uuid4().hex[:8]}',
            clean_session=True,
            protocol=mqtt.MQTTv311,
        )
        if settings.MQTT_USERNAME:
            client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)

        client.connect(
            host=settings.MQTT_BROKER_HOST,
            port=settings.MQTT_BROKER_PORT,
            keepalive=3,
        )
        client.loop(timeout=0.1)

        info = client.publish(topic, payload, qos=1, retain=False)

        wait_start = datetime.now(timezone.utc)
        while not info.is_published():
            client.loop(timeout=0.05)
            if (datetime.now(timezone.utc) - wait_start).total_seconds() > 2:
                logger.warning('MQTT publish timeout for fan speed')
                break

        logger.info('Published fan speed to %s: %d%%', topic, speed_percent)
        return info.is_published()
    except Exception:
        logger.exception('Failed to publish fan speed to MQTT')
        return False
    finally:
        if client:
            try:
                client.disconnect()
                client.loop(timeout=0.1)
            except Exception:
                pass


def publish_auto_mode() -> bool:
    """Publish command to resume automatic control for all actuators.

    Resets manual override flags on the ESP32 so threshold-based
    automation resumes for fan, light, and pump.
    """
    client = None
    try:
        payload = json.dumps({
            'actuator_type': 'auto',
            'command': 'resume_auto',
            'timestamp': datetime.now(timezone.utc).isoformat(),
        }, ensure_ascii=False)
        topic = f'{settings.MQTT_TOPIC_PREFIX}/{COMMAND_TOPIC_SUFFIX}/auto'

        client = mqtt.Client(
            client_id=f'{settings.MQTT_CLIENT_ID}-auto-{uuid.uuid4().hex[:8]}',
            clean_session=True,
            protocol=mqtt.MQTTv311,
        )
        if settings.MQTT_USERNAME:
            client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)

        client.connect(
            host=settings.MQTT_BROKER_HOST,
            port=settings.MQTT_BROKER_PORT,
            keepalive=3,
        )
        client.loop(timeout=0.1)

        info = client.publish(topic, payload, qos=1, retain=False)

        wait_start = datetime.now(timezone.utc)
        while not info.is_published():
            client.loop(timeout=0.05)
            if (datetime.now(timezone.utc) - wait_start).total_seconds() > 2:
                logger.warning('MQTT publish timeout for auto mode')
                break

        logger.info('Published auto mode resume to %s', topic)
        return info.is_published()
    except Exception:
        logger.exception('Failed to publish auto mode to MQTT')
        return False
    finally:
        if client:
            try:
                client.disconnect()
                client.loop(timeout=0.1)
            except Exception:
                pass


def publish_actuator_mode(target: str, mode: str, zone: str = 'serre') -> bool:
    """Publish mode change for a specific actuator or all actuators.

    Args:
        target: 'fan', 'light', 'pump', or 'all'
        mode: 'auto' or 'manual'
        zone: 'serre' or 'exterieur' (which physical zone to target)

    Returns True on success, False otherwise.
    """
    client = None
    try:
        payload = json.dumps({
            'actuator_type': 'mode',
            'target': target,
            'mode': mode,
            'zone': zone,
            'timestamp': datetime.now(timezone.utc).isoformat(),
        }, ensure_ascii=False)
        topic = f'{settings.MQTT_TOPIC_PREFIX}/{COMMAND_TOPIC_SUFFIX}/mode'

        client = mqtt.Client(
            client_id=f'{settings.MQTT_CLIENT_ID}-mode-{uuid.uuid4().hex[:8]}',
            clean_session=True,
            protocol=mqtt.MQTTv311,
        )
        if settings.MQTT_USERNAME:
            client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)

        client.connect(
            host=settings.MQTT_BROKER_HOST,
            port=settings.MQTT_BROKER_PORT,
            keepalive=3,
        )
        client.loop(timeout=0.1)

        info = client.publish(topic, payload, qos=1, retain=False)

        wait_start = datetime.now(timezone.utc)
        while not info.is_published():
            client.loop(timeout=0.05)
            if (datetime.now(timezone.utc) - wait_start).total_seconds() > 2:
                logger.warning('MQTT publish timeout for mode change')
                break

        logger.info('Published mode change to %s: target=%s mode=%s', topic, target, mode)
        return info.is_published()
    except Exception:
        logger.exception('Failed to publish mode change to MQTT')
        return False
    finally:
        if client:
            try:
                client.disconnect()
                client.loop(timeout=0.1)
            except Exception:
                pass
