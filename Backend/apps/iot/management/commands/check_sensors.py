"""
Django management command to check sensor health.

Usage:
    python manage.py check_sensors
    python manage.py check_sensors --cron  # Run in loop for cron
"""
from django.core.management.base import BaseCommand
from apps.iot.monitor import check_silent_sensors
import time
import logging

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Check sensor health and flag unresponsive sensors'

    def add_arguments(self, parser):
        parser.add_argument(
            '--cron',
            action='store_true',
            help='Run continuously in a loop (for cron/docker)',
        )
        parser.add_argument(
            '--interval',
            type=int,
            default=120,
            help='Check interval in seconds (default: 120)',
        )

    def handle(self, *args, **options):
        if options['cron']:
            self.stdout.write(self.style.SUCCESS(
                f'Starting sensor monitoring loop (interval: {options["interval"]}s)'
            ))
            try:
                while True:
                    result = check_silent_sensors()
                    self.stdout.write(
                        f'Checked {result["checked"]} sensors, '
                        f'{result["flagged"]} flagged offline'
                    )
                    time.sleep(options['interval'])
            except KeyboardInterrupt:
                self.stdout.write(self.style.WARNING('Monitoring stopped'))
        else:
            # Single run
            self.stdout.write('Running sensor health check...')
            result = check_silent_sensors()
            
            if result['flagged'] > 0:
                self.stdout.write(
                    self.style.WARNING(
                        f'⚠️  {result["flagged"]} sensor(s) flagged as offline'
                    )
                )
            else:
                self.stdout.write(
                    self.style.SUCCESS(
                        f'✅ All {result["checked"]} sensors are healthy'
                    )
                )
