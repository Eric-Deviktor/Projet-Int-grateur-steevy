"""Seed / refresh the retained MQTT message for thresholds.

Run this once after starting Mosquitto for the first time so that newly
booting ESP32s immediately receive the current thresholds:

    python manage.py publish_thresholds
"""
from django.core.management.base import BaseCommand

from apps.sensors.mqtt_publisher import publish_thresholds_to_mqtt


class Command(BaseCommand):
    help = 'Publish the current thresholds as a retained MQTT message.'

    def handle(self, *args, **options):
        ok = publish_thresholds_to_mqtt()
        if ok:
            self.stdout.write(self.style.SUCCESS('Thresholds published (retained).'))
        else:
            self.stderr.write(self.style.ERROR(
                'Failed to publish thresholds. Check logs and MQTT settings in .env.'
            ))
