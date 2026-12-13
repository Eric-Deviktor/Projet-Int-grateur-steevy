"""
sensor list
sensor latest  --type <sensor_type>  [--json]
sensor history --type <sensor_type>  [--from YYYY-MM-DD]  [--to YYYY-MM-DD]  [--limit N]  [--json]
"""
import auth
import config
import logger
import display

SENSOR_TYPES = ('humidity', 'air_humidity', 'temperature', 'co2', 'luminosity', 'water_level')


def _get_sensor_id(sensor_type: str) -> str:
    resp = auth.request_with_auth('GET', f'{config.API_URL}/api/sensors/', timeout=10)
    resp.raise_for_status()
    for s in resp.json():
        if s['type'] == sensor_type and s.get('is_active', True):
            return s['id']
    raise ValueError(f'No active sensor found for type "{sensor_type}".')


def cmd_list(args) -> None:
    command = 'sensor list'
    try:
        resp = auth.request_with_auth('GET', f'{config.API_URL}/api/sensors/', timeout=10)
        resp.raise_for_status()
        sensors = resp.json()

        if not sensors:
            print('No sensors found.')
            logger.log(command, 'No sensors found.')
            return

        if args.json:
            display.as_json(sensors)
            logger.log(command, f'{len(sensors)} sensor(s) listed (JSON).')
            return

        display.section('Sensors')
        print(f'  {"ID":<38}  {"Name":<20}  {"Type":<15}  {"Unit":<6}  Active')
        display.sep(95)
        for s in sensors:
            active = display.status_badge('active' if s.get('is_active') else 'inactive')
            print(f'  {s["id"]:<38}  {s["name"]:<20}  {s["type"]:<15}  {s.get("unit",""):<6}  {active}')

        logger.log(command, f'{len(sensors)} sensor(s) listed.')
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def cmd_latest(args) -> None:
    command = f'sensor latest --type {args.type}'
    try:
        sensor_id = _get_sensor_id(args.type)
        resp = auth.request_with_auth(
            'GET', f'{config.API_URL}/api/sensors/{sensor_id}/latest/', timeout=10
        )
        resp.raise_for_status()
        data = resp.json()

        if args.json:
            display.as_json(data)
            logger.log(command, f'Latest reading for {args.type} returned (JSON).')
            return

        value = data.get('value', 'N/A')
        unit  = data.get('unit', '')
        ts    = data.get('measured_at', '')
        display.section(f'Latest — {args.type}')
        print(f'  Value      : {display.status_badge(str(value))} {unit}')
        print(f'  Measured at: {ts}')
        result = f'{args.type}: {value} {unit} @ {ts}'
        logger.log(command, result)
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def cmd_history(args) -> None:
    command = f'sensor history --type {args.type}'
    if args.from_date:
        command += f' --from {args.from_date}'
    if args.to_date:
        command += f' --to {args.to_date}'
    if args.limit:
        command += f' --limit {args.limit}'

    try:
        sensor_id = _get_sensor_id(args.type)
        params = {}
        if args.from_date:
            params['from'] = args.from_date
        if args.to_date:
            params['to'] = args.to_date

        resp = auth.request_with_auth(
            'GET',
            f'{config.API_URL}/api/sensors/{sensor_id}/readings/',
            params=params,
            timeout=15,
        )
        resp.raise_for_status()
        readings = resp.json()

        limit    = args.limit or len(readings)
        readings = readings[:limit]

        if not readings:
            print('No readings found for the given filters.')
            logger.log(command, 'No readings found.')
            return

        if args.json:
            display.as_json(readings)
            logger.log(command, f'{len(readings)} reading(s) returned (JSON).')
            return

        display.section(f'History — {args.type}  ({len(readings)} reading(s))')
        print(f'  {"Measured at":<30}  Value')
        display.sep(50)
        for r in readings:
            print(f'  {r["measured_at"]:<30}  {r["value"]}')

        result = f'{len(readings)} reading(s) displayed.'
        display.blank()
        print(result)
        logger.log(command, result)
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def register(subparsers):
    p = subparsers.add_parser('sensor', help='Read sensor data')
    sub = p.add_subparsers(dest='sensor_cmd', required=True)

    p_list = sub.add_parser('list', help='List all sensors')
    p_list.add_argument('--json', action='store_true')

    p_lat = sub.add_parser('latest', help='Show the latest reading for a sensor type')
    p_lat.add_argument('--type', required=True, choices=SENSOR_TYPES)
    p_lat.add_argument('--json', action='store_true')

    p_hist = sub.add_parser('history', help='Show reading history for a sensor type')
    p_hist.add_argument('--type',  required=True, choices=SENSOR_TYPES)
    p_hist.add_argument('--from',  dest='from_date', default=None, metavar='YYYY-MM-DD')
    p_hist.add_argument('--to',    dest='to_date',   default=None, metavar='YYYY-MM-DD')
    p_hist.add_argument('--limit', type=int, default=None)
    p_hist.add_argument('--json',  action='store_true')


def dispatch(args):
    if args.sensor_cmd == 'list':
        cmd_list(args)
    elif args.sensor_cmd == 'latest':
        cmd_latest(args)
    elif args.sensor_cmd == 'history':
        cmd_history(args)
