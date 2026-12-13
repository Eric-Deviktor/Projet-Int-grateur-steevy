import json
from pathlib import Path


def _as_float(v, default=None):
    if v is None:
        return default
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _as_int(v, default=None):
    f = _as_float(v, None)
    if f is None:
        return default
    return int(round(f))


def main():
    repo_root = Path(__file__).resolve().parent
    src = repo_root / 'thresholds.json'
    if not src.exists():
        raise SystemExit(f'Missing file: {src}')

    data = json.loads(src.read_text(encoding='utf-8') or '{}')
    thr = (data.get('thresholds') or {})

    # Map backend threshold keys -> Arduino Settings fields
    temperature = thr.get('temperature') or {}
    co2 = thr.get('co2') or {}
    luminosity = thr.get('luminosity') or {}
    water_level = thr.get('water_level') or {}

    # Arduino config defaults if absent in JSON
    out = {
        'TEMP_MAX': _as_float(temperature.get('max'), 30.0),
        'TEMP_CHAUD': 35.0,
        'TEMP_FROID': _as_float(temperature.get('min'), 15.0),
        'SOL_HUM_MIN': 35,
        'GAZ_MAX': _as_int(co2.get('max'), 1000),
        'LDR_MIN_LUX': _as_int(luminosity.get('min'), 300),
        'NIVEAU_EAU_MIN': _as_int(water_level.get('min'), 20),
        'RESERVOIR_HAUTEUR': 20.0,
        'RESERVOIR_OFFSET': 2.0,
    }

    dst = repo_root / 'main_code_arduino' / 'thresholds_generated.h'
    dst.parent.mkdir(parents=True, exist_ok=True)

    lines = []
    lines.append('#pragma once')
    lines.append('')
    lines.append('// Auto-generated from thresholds.json')
    for k, v in out.items():
        if isinstance(v, float):
            lines.append(f'#define TH_{k} {v:.4f}f')
        else:
            lines.append(f'#define TH_{k} {v}')
    lines.append('')

    dst.write_text('\n'.join(lines), encoding='utf-8')
    print(f'Generated {dst}')


if __name__ == '__main__':
    main()
