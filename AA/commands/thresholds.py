"""
threshold list
threshold update --type <sensor_type> --min <value> --max <value>
threshold update --all --min <value> --max <value>   (reset all to same bounds)
"""
import sys
import auth
import config
import logger
import display

SENSOR_TYPES = ('humidity', 'air_humidity', 'temperature', 'co2', 'luminosity', 'water_level')

_UNITS = {
    'humidity':     '%',
    'air_humidity': '%',
    'temperature':  '°C',
    'co2':          'ppm',
    'luminosity':   'lx',
    'water_level':  '%',
}


def cmd_list(args) -> None:
    command = 'threshold list'
    try:
        resp = auth.request_with_auth('GET', f'{config.API_URL}/api/thresholds/', timeout=10)
        resp.raise_for_status()
        thresholds = resp.json()

        if not thresholds:
            print('No thresholds configured.')
            logger.log(command, 'No thresholds found.')
            return

        if args.json:
            display.as_json(thresholds)
            logger.log(command, f'{len(thresholds)} threshold(s) listed (JSON).')
            return

        display.section('Thresholds')
        print(f'  {"Type":<15}  {"Min":>8}  {"Max":>8}  {"Unit":<6}  Updated at')
        display.sep(70)
        for t in thresholds:
            unit = _UNITS.get(t['sensor_type'], '')
            mn   = str(t['min_value']) if t['min_value'] is not None else '—'
            mx   = str(t['max_value']) if t['max_value'] is not None else '—'
            print(f'  {t["sensor_type"]:<15}  {mn:>8}  {mx:>8}  {unit:<6}  {t.get("updated_at","")}')

        logger.log(command, f'{len(thresholds)} threshold(s) listed.')
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def cmd_update(args) -> None:
    use_all = getattr(args, 'all', False)
    targets = list(SENSOR_TYPES) if use_all else [args.type]

    command = f'threshold update --{"all" if use_all else f"type {args.type}"}'
    if args.min is not None:
        command += f' --min {args.min}'
    if args.max is not None:
        command += f' --max {args.max}'

    if args.min is None and args.max is None:
        display.error_exit('Provide at least --min or --max.', command, logger.log)

    payload = {}
    if args.min is not None:
        payload['min_value'] = args.min
    if args.max is not None:
        payload['max_value'] = args.max

    if use_all:
        if not display.confirm(
            f'Update ALL {len(targets)} thresholds with these bounds?', skip=args.yes
        ):
            print('Cancelled.')
            return

    display.section(f'Updating {len(targets)} threshold(s)')
    ok_count = 0
    fail_count = 0

    for sensor_type in targets:
        try:
            resp = auth.request_with_auth(
                'PATCH',
                f'{config.API_URL}/api/thresholds/{sensor_type}/',
                json=payload,
                timeout=10,
            )
            resp.raise_for_status()
            unit = _UNITS.get(sensor_type, '')
            mn   = f'{args.min} {unit}' if args.min is not None else '—'
            mx   = f'{args.max} {unit}' if args.max is not None else '—'
            display.ok(f'{sensor_type:<15}  min={mn}  max={mx}')
            ok_count += 1
        except Exception as exc:
            display.fail(f'{sensor_type:<15}  {exc}')
            fail_count += 1

    display.blank()
    result = f'{ok_count}/{len(targets)} threshold(s) updated'
    if fail_count:
        result += f', {fail_count} failed'
    print(display.bulk_summary(ok_count, len(targets), 'updated'))
    logger.log(command, result, success=(fail_count == 0))


def register(subparsers):
    p = subparsers.add_parser('threshold', help='View and update alert thresholds')
    sub = p.add_subparsers(dest='threshold_cmd', required=True)

    p_list = sub.add_parser('list', help='List all thresholds')
    p_list.add_argument('--json', action='store_true', help='Output as JSON')

    p_upd = sub.add_parser('update', help='Update min/max for one or all sensor types')
    grp = p_upd.add_mutually_exclusive_group(required=True)
    grp.add_argument('--type', choices=SENSOR_TYPES, help='Sensor type to update')
    grp.add_argument('--all',  action='store_true',  help='Update all sensor types')
    p_upd.add_argument('--min',  type=float, default=None, help='New minimum value')
    p_upd.add_argument('--max',  type=float, default=None, help='New maximum value')
    p_upd.add_argument('--yes', '-y', action='store_true', help='Skip confirmation')


def dispatch(args):
    if args.threshold_cmd == 'list':
        cmd_list(args)
    elif args.threshold_cmd == 'update':
        cmd_update(args)
