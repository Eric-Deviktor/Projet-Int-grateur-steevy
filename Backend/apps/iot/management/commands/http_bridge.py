"""
HTTP -> MQTT bridge for devices that cannot speak MQTT or TLS (ESP-01 with old AT 1.x firmware).

The device may also send the key and zone with no sensor value, to ask only
for pending commands (it does so every second): the reply is then "ok 0 ...".

Usage:
    python manage.py http_bridge [--bind 0.0.0.0] [--port 8081]

The device sends a plain HTTP GET (no TLS, local network only):

    GET /ingest?key=<API_KEY_ESP32>&zone=serre&temperature=23.4&air_humidity=45.6

For each sensor value the bridge publishes the exact message an ESP32 would publish:

    topic   {prefix}/readings/{zone}/{sensor_type}
    payload {"value": 23.4, "zone": "serre"}

so apps/iot/handler.py (dashboard, thresholds, alerts, DB) handles it with no change.

Actuator commands (app -> device):
    The device cannot subscribe to MQTT, so the bridge subscribes for it. Any MQTT
    message under {prefix}/ (except readings/ and status/) whose topic mentions the
    fan or the pump is stored, then delivered once in the next /ingest reply:

        ok 5 fan=on pump=off

    Every such message is logged at INFO level ("bridge <- ..."), so the real
    command topic used by the app shows up in the console.

Thresholds (app -> device):
    Every 200 reply also carries the thresholds set in the app (thresholds table),
    so the device never needs them hard-coded:

        ok 5 fan=on t_max=35 hr_max=80 sol_min=30 sol_max=80

    A threshold left empty in the app is simply not sent. The device checks each
    value, keeps its own on/off margins and saves them, so it keeps regulating
    with the last known values when the network or the PC is down.
"""
import hmac
import json
import logging
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import paho.mqtt.client as mqtt
from django.conf import settings
from django.core.management.base import BaseCommand

logger = logging.getLogger(__name__)

ZONES = ('serre', 'exterieur')
# sensor_type -> (min, max) plausible range; anything outside is rejected.
LIMITS = {
    'temperature':  (-40.0, 80.0),
    'air_humidity': (0.0, 100.0),
    'humidity':     (0.0, 100.0),
    'co2':          (0.0, 10000.0),
    'luminosity':   (0.0, 200000.0),
    'water_level':  (0.0, 100.0),
}

# ---------------------------------------------------------------------------
# Pending actuator commands: {zone: {'fan': 'on', 'pump': 'off'}}
# ---------------------------------------------------------------------------
_pending = {}
_pending_lock = threading.Lock()

# ---------------------------------------------------------------------------
# Thresholds sent to the device: (sensor_type, 'min'|'max') -> reply key
# ---------------------------------------------------------------------------
# co2 and luminosity are not sent: the device measures them as raw ADC / %,
# not ppm / lux, so the app's values would not mean the same thing there.
THRESHOLD_KEYS = {
    ('temperature', 'max'):  't_max',    # fan starts above this (°C)
    ('air_humidity', 'max'): 'hr_max',   # fan starts above this (% air)
    ('humidity', 'min'):     'sol_min',  # watering starts below this (% soil)
    ('humidity', 'max'):     'sol_max',  # watering never goes above this (% soil)
}
THRESHOLD_CACHE_S = 10   # the app's changes reach the device within ~15 s
_threshold_cache = {'text': '', 'at': 0.0}
_threshold_lock = threading.Lock()


def _format_thresholds(rows):
    """rows: iterable of (sensor_type, min_value, max_value) -> ' t_max=35 ...'."""
    by_type = {sensor_type: {'min': lo, 'max': hi} for sensor_type, lo, hi in rows}
    parts = []
    for (sensor_type, bound), key in THRESHOLD_KEYS.items():
        value = by_type.get(sensor_type, {}).get(bound)
        if value is not None:
            parts.append(f' {key}={float(value):g}')
    return ''.join(parts)


def _thresholds_text():
    """Thresholds for the reply, read from the database at most every 10 s."""
    with _threshold_lock:
        if time.monotonic() - _threshold_cache['at'] < THRESHOLD_CACHE_S:
            return _threshold_cache['text']
        from django.db import connection
        from apps.sensors.models import Threshold
        try:
            rows = Threshold.objects.values_list('sensor_type', 'min_value', 'max_value')
            _threshold_cache['text'] = _format_thresholds(rows)
        except Exception:
            # Keep the last good values; the device keeps its saved ones anyway
            logger.exception('bridge: could not read thresholds from the database')
        finally:
            # Each HTTP request runs in its own thread: don't leak its DB connection
            connection.close()
        _threshold_cache['at'] = time.monotonic()
        return _threshold_cache['text']

# Words in the topic that identify each actuator
ACTUATOR_KEYWORDS = {
    'fan':  ('fan', 'ventil'),
    'pump': ('pump', 'pompe', 'irrig', 'water_pump'),
}
# 'turn_on' / 'turn_off' / 'resume_auto' are what the backend itself publishes
# (apps/sensors/mqtt_publisher.py) when buttons are used on the Control page.
ON_WORDS = {'on', '1', 'true', 'start', 'open', 'marche', 'allume', 'turn_on'}
OFF_WORDS = {'off', '0', 'false', 'stop', 'close', 'closed', 'arret', 'eteint', 'turn_off'}
AUTO_WORDS = {'auto', 'resume_auto'}


def _parse_state(raw: str):
    """Turn a command payload into 'on', 'off', 'auto' or None.

    Accepts plain text (ON, off, 1, true...) or JSON such as
    {"state": "on"}, {"value": 1}, {"command": "OFF"}, {"is_on": true}.
    """
    try:
        data = json.loads(raw)
    except ValueError:
        data = raw
    if isinstance(data, dict):
        for key in ('state', 'command', 'action', 'value', 'status', 'is_on', 'on'):
            if key in data:
                data = data[key]
                break
        else:
            return None
    if isinstance(data, bool):
        return 'on' if data else 'off'
    if isinstance(data, (int, float)):
        return 'on' if data else 'off'
    word = str(data).strip().lower()
    if word in ON_WORDS:
        return 'on'
    if word in OFF_WORDS:
        return 'off'
    if word in AUTO_WORDS:
        return 'auto'
    return None


def _commands_from_message(topic: str, payload: str):
    """Return (zone, {actuator: state}) for one MQTT message, or (None, {}).

    Understands the backend's own command topics (apps/sensors/mqtt_publisher.py):
        {prefix}/commands/actuator/fan|pump    {"command": "turn_on", "zone": ...}
        {prefix}/commands/actuator/fan_speed   {"value": 0-100}  -> on if > 0
        {prefix}/commands/actuator/mode        {"target": "fan|pump|all", "mode": "auto|manual"}
        {prefix}/commands/actuator/auto        {"command": "resume_auto"}
    plus any other topic that names the fan or the pump (legacy / manual tests).
    """
    try:
        data = json.loads(payload)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        data = {}

    topic_lower = topic.lower()
    parts = topic_lower.split('/')
    last = parts[-1]

    # The backend puts the zone in the payload, not in the topic
    zone = data.get('zone')
    if zone not in ZONES:
        zone = 'exterieur' if 'exterieur' in parts else 'serre'

    if last == 'auto':
        # "Resume automatic control" for everything
        return zone, {'fan': 'auto', 'pump': 'auto'}

    if last == 'mode':
        target = str(data.get('target', '')).lower()
        mode = str(data.get('mode', '')).lower()
        targets = ['fan', 'pump'] if target == 'all' else [target]
        targets = [t for t in targets if t in ACTUATOR_KEYWORDS]
        if not targets or mode not in ('auto', 'manual'):
            return None, {}
        # Switching to manual stops the actuator (same behaviour as the ESP32 firmware)
        state = 'auto' if mode == 'auto' else 'off'
        return zone, {t: state for t in targets}

    if 'refill' in topic_lower:
        return None, {}   # this device has no refill pump: never drive the main pump

    actuator = next((name for name, words in ACTUATOR_KEYWORDS.items()
                     if any(w in topic_lower for w in words)), None)
    if actuator is None:
        return None, {}
    state = _parse_state(payload)
    if state is None:
        logger.warning('bridge: unknown command payload for %s: %r', actuator, payload)
        return None, {}
    return zone, {actuator: state}


def _make_mqtt_callbacks(prefix):
    def on_connect(client, *args):
        # Subscribe on every (re)connection
        client.subscribe(f'{prefix}/#', qos=1)
        logger.info('bridge subscribed to %s/# for actuator commands', prefix)

    def on_message(client, userdata, msg):
        if msg.retain:
            return   # ignore old retained commands replayed at startup
        rest = msg.topic[len(prefix) + 1:] if msg.topic.startswith(prefix + '/') else msg.topic
        category = rest.split('/')[0].lower()
        if category in ('readings', 'status'):
            return   # our own publications / sensor traffic

        payload = msg.payload.decode('utf-8', errors='replace').strip()
        logger.info('bridge <- %s %r', msg.topic, payload)

        zone, commands = _commands_from_message(msg.topic, payload)
        if not commands:
            return
        with _pending_lock:
            _pending.setdefault(zone, {}).update(commands)
        logger.info('bridge: command queued for %s: %s', zone,
                    ' '.join(f'{a}={s}' for a, s in commands.items()))

    return on_connect, on_message


def _make_handler(client):
    prefix = settings.MQTT_TOPIC_PREFIX
    expected_key = settings.API_KEY_ESP32

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.0'   # close the connection after each reply

        def _reply(self, code, text):
            body = text.encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            url = urlparse(self.path)
            if url.path == '/health':
                return self._reply(200, 'ok')
            if url.path != '/ingest':
                return self._reply(404, 'not found')

            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            if not hmac.compare_digest(q.get('key', ''), expected_key):
                return self._reply(401, 'invalid key')

            zone = q.get('zone', 'serre')
            if zone not in ZONES:
                return self._reply(400, 'bad zone')

            sent, errors = 0, []
            for sensor_type, (lo, hi) in LIMITS.items():
                if sensor_type not in q:
                    continue
                try:
                    value = float(q[sensor_type])
                except ValueError:
                    errors.append(f'{sensor_type}: not a number')
                    continue
                if not (lo <= value <= hi):
                    errors.append(f'{sensor_type}: out of range')
                    continue
                # The device does not publish its status: each valid reading means online.
                client.publish(f'{prefix}/status/{zone}/{sensor_type}', 'online', qos=1)
                topic = f'{prefix}/readings/{zone}/{sensor_type}'
                payload = json.dumps({'value': value, 'zone': zone})
                client.publish(topic, payload, qos=1)
                logger.info('bridge -> %s %s', topic, payload)
                sent += 1

            if errors:
                return self._reply(400, 'rejected: ' + '; '.join(errors))
            # sent == 0 is a "poll": the device only asks for pending commands
            # (it checks every second, but sends readings every 5 s) -> 'ok 0 ...'

            # Deliver pending actuator commands once
            with _pending_lock:
                commands = _pending.pop(zone, {})
            extra = ''.join(f' {name}={state}' for name, state in commands.items())
            if extra:
                logger.info('bridge: commands delivered to %s:%s', zone, extra)
            return self._reply(200, f'ok {sent}{extra}{_thresholds_text()}')

        def log_message(self, fmt, *args):   # keep the console quiet; publishes are logged above
            logger.debug('http_bridge %s - %s', self.address_string(), fmt % args)

    return Handler


class Command(BaseCommand):
    help = 'HTTP -> MQTT bridge for devices that cannot do MQTT/TLS (e.g. ESP-01 with AT 1.x).'

    def add_arguments(self, parser):
        parser.add_argument('--bind', default='0.0.0.0')
        parser.add_argument('--port', type=int, default=8081)

    def handle(self, *args, **opts):
        client = mqtt.Client(
            client_id=f'{settings.MQTT_CLIENT_ID}-http-bridge-{uuid.uuid4().hex[:6]}',
            clean_session=True,
            protocol=mqtt.MQTTv311,
        )
        if settings.MQTT_USERNAME:
            client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)
        client.on_connect, client.on_message = _make_mqtt_callbacks(settings.MQTT_TOPIC_PREFIX)
        client.reconnect_delay_set(min_delay=2, max_delay=60)
        client.connect(settings.MQTT_BROKER_HOST, settings.MQTT_BROKER_PORT, keepalive=60)
        client.loop_start()

        server = ThreadingHTTPServer((opts['bind'], opts['port']), _make_handler(client))
        self.stdout.write(self.style.SUCCESS(
            f'HTTP->MQTT bridge on http://{opts["bind"]}:{opts["port"]}/ingest'))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
            client.loop_stop()
            client.disconnect()