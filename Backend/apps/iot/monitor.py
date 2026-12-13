"""
Sensor health monitoring - detects silent/faulty sensors.
Run this via Django management command or Celery beat schedule.
"""
from django.utils import timezone
from datetime import timedelta
from apps.sensors.models import Sensor, SensorReading, SensorStatusLog
from apps.alerts.models import Alert
from apps.iot.email import notify_sensor_offline
from config.debug_log import debug_log
import logging

logger = logging.getLogger(__name__)

# Configuration
SILENCE_TIMEOUT = timedelta(minutes=5)      # 5 min without data = offline
STUCK_THRESHOLD = 10                        # 10 identical readings = stuck
VALID_RANGES = {
    'humidity': (0, 100),        # %
    'temperature': (-40, 80),    # °C
    'air_humidity': (0, 100),    # %
    'co2': (0, 10000),           # ppm
    'luminosity': (0, 100000),   # lux
    'water_level': (0, 100),     # %
}


def validate_reading(sensor_type: str, value: float) -> tuple[bool, str]:
    """
    Validate if sensor reading is within plausible range.
    Returns (is_valid, error_message)
    """
    min_val, max_val = VALID_RANGES.get(sensor_type, (float('-inf'), float('inf')))
    
    if value < min_val or value > max_val:
        return False, f"Value {value} out of valid range [{min_val}, {max_val}] for {sensor_type}"
    
    return True, "OK"


def is_sensor_stuck(sensor: Sensor, current_value: float) -> bool:
    """
    Check if sensor is returning the same value (possible hardware failure).
    Returns True if last STUCK_THRESHOLD readings are identical.
    """
    recent = SensorReading.objects.filter(
        sensor=sensor,
        measured_at__gte=timezone.now() - timedelta(hours=1)
    ).order_by('-measured_at')[:STUCK_THRESHOLD]
    
    if len(recent) < STUCK_THRESHOLD:
        return False  # Not enough data to determine
    
    values = [r.value for r in recent]
    # Check if all values are within 0.01 of each other
    return all(abs(float(v) - float(current_value)) < 0.01 for v in values)


def check_silent_sensors():
    """
    Main monitoring task - detect sensors that stopped sending data.
    Should be run every 1-2 minutes via cron or Celery.
    """
    now = timezone.now()
    checked = 0
    flagged = 0
    
    for sensor in Sensor.objects.filter(is_active=True):
        checked += 1
        
        # Get last reading timestamp
        last_reading = sensor.readings.first()
        
        if last_reading:
            last_time = last_reading.measured_at
            silence_duration = now - last_time
        else:
            # Never sent any reading since creation
            last_time = sensor.created_at
            silence_duration = now - last_time
        
        # Check for prolonged silence
        if silence_duration > SILENCE_TIMEOUT:
            flagged += 1
            
            # Mark as offline
            sensor.is_active = False
            sensor.save(update_fields=['is_active'])
            
            # Create alert
            alert = Alert.objects.create(
                sensor=sensor,
                type=Alert.Type.SENSOR_FAILURE,
                severity=Alert.Severity.HIGH,
                message=f"Capteur '{sensor.name}' ne répond plus depuis {silence_duration}. Dernière lecture: {last_reading.value if last_reading else 'N/A'}"
            )
            
            # Log status change
            SensorStatusLog.objects.create(
                sensor=sensor,
                status='offline',
                reason=f'No data received for {silence_duration}'
            )
            
            # Notify admins
            notify_sensor_offline(sensor, 'silent_timeout')
            
            logger.warning(
                'Sensor %s (type=%s) marked offline - silent for %s',
                sensor.name, sensor.type, silence_duration
            )
            
            # Debug log for AI tracking
            debug_log(
                location="apps/iot/monitor.py:check_silent_sensors",
                message="sensor_marked_offline",
                data={
                    "sensor_id": str(sensor.id),
                    "sensor_type": sensor.type,
                    "silence_duration_sec": silence_duration.total_seconds(),
                    "alert_id": str(alert.id)
                },
                hypothesisId="C"
            )
    
    logger.info('Sensor health check complete: %d checked, %d flagged offline', checked, flagged)
    return {'checked': checked, 'flagged': flagged}


def validate_incoming_reading(sensor: Sensor, value: float) -> tuple[bool, str]:
    """
    Validates a reading before processing. Called by handler._handle_reading().
    Returns (should_process, reason_if_rejected)
    """
    # 1. Range validation
    is_valid, error = validate_reading(sensor.type, value)
    if not is_valid:
        logger.warning('Rejecting invalid reading from %s: %s', sensor.name, error)
        
        # Create alert for repeated invalid readings
        recent_invalid = SensorStatusLog.objects.filter(
            sensor=sensor,
            status='error',
            logged_at__gte=timezone.now() - timedelta(hours=1)
        ).count()
        
        if recent_invalid >= 3:
            Alert.objects.get_or_create(
                sensor=sensor,
                type=Alert.Type.SENSOR_FAILURE,
                defaults={
                    'severity': Alert.Severity.HIGH,
                    'message': f"Capteur {sensor.name} retourne des valeurs aberrantes: {error}",
                    'is_acknowledged': False
                }
            )
        
        return False, error
    
    # 2. Stuck sensor detection
    if is_sensor_stuck(sensor, value):
        logger.warning('Sensor %s appears stuck (same value for %d readings)', 
                      sensor.name, STUCK_THRESHOLD)
        
        Alert.objects.get_or_create(
            sensor=sensor,
            type=Alert.Type.SENSOR_FAILURE,
            defaults={
                'severity': Alert.Severity.MEDIUM,
                'message': f"Capteur {sensor.name} semble bloqué (valeur constante depuis 1h)",
                'is_acknowledged': False
            }
        )
        
        # Still process the reading, but flag the sensor
        return True, "stuck_warning"
    
    return True, "OK"


# Celery task (if Celery is configured)
try:
    from celery import shared_task
    
    @shared_task(bind=True, max_retries=3)
    def monitor_sensors_task(self):
        """Celery task to run sensor monitoring."""
        try:
            result = check_silent_sensors()
            return result
        except Exception as exc:
            logger.exception('Sensor monitoring task failed')
            raise self.retry(exc=exc, countdown=60)

except ImportError:
    # Celery not installed, ignore
    pass
