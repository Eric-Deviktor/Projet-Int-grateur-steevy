import json
import os
import tempfile
from datetime import datetime, timezone

from django.conf import settings

from apps.sensors.models import Threshold


def export_thresholds_to_repo_root(filename: str = 'thresholds.json') -> str:
    """Export Threshold rows into a JSON file at the repository root.

    Returns the absolute path of the generated file.
    """

    repo_root = settings.BASE_DIR.parent
    out_path = repo_root / filename

    thresholds = Threshold.objects.all().order_by('sensor_type')

    payload = {
        'updated_at': datetime.now(timezone.utc).isoformat(),
        'thresholds': {
            t.sensor_type: {
                'min': float(t.min_value) if t.min_value is not None else None,
                'max': float(t.max_value) if t.max_value is not None else None,
            }
            for t in thresholds
        },
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_path = tempfile.mkstemp(prefix=f'.{filename}.', dir=str(out_path.parent))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write('\n')
        os.replace(tmp_path, out_path)
    finally:
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass

    return str(out_path)
