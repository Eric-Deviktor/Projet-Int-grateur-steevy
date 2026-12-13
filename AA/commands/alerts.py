"""
alert list  [--severity high|medium|low]  [--from YYYY-MM-DD]  [--to YYYY-MM-DD]  [--json]
alert ack   --id <uuid>
alert ack   --all  [--severity high|medium|low]  [--dry-run]  [--yes]
"""
import auth
import config
import logger
import display


def cmd_list(args) -> None:
    command = 'alert list'
    params  = {}
    if args.severity:
        params['severity'] = args.severity
        command += f' --severity {args.severity}'
    if args.from_date:
        params['from'] = args.from_date
        command += f' --from {args.from_date}'
    if args.to_date:
        params['to'] = args.to_date
        command += f' --to {args.to_date}'

    try:
        resp = auth.request_with_auth(
            'GET', f'{config.API_URL}/api/alerts/', params=params, timeout=10
        )
        resp.raise_for_status()
        alerts = resp.json()

        if not alerts:
            print('No alerts found.')
            logger.log(command, 'No alerts found.')
            return

        if args.json:
            display.as_json(alerts)
            logger.log(command, f'{len(alerts)} alert(s) listed (JSON).')
            return

        display.section('Alerts')
        print(f'  {"ID":<38}  {"Type":<25}  {"Severity":<10}  {"Sensor":<20}  Triggered at')
        display.sep(115)
        for a in alerts:
            sensor = (a.get('sensor_name') or 'N/A')[:20]
            print(
                f'  {a["id"]:<38}  {a["type"]:<25}  '
                f'{display.severity_badge(a["severity"]):<10}  '
                f'{sensor:<20}  {a["triggered_at"]}'
            )

        result = f'{len(alerts)} alert(s) listed.'
        display.blank()
        print(result)
        logger.log(command, result)
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def _ack_one(alert_id: str) -> None:
    resp = auth.request_with_auth(
        'POST',
        f'{config.API_URL}/api/alerts/{alert_id}/acknowledge/',
        json={},
        timeout=10,
    )
    resp.raise_for_status()


def cmd_ack(args) -> None:
    use_all  = getattr(args, 'all', False)
    severity = getattr(args, 'severity', None)
    dry_run  = getattr(args, 'dry_run', False)
    skip     = getattr(args, 'yes', False)

    # ── Single alert ──────────────────────────────────────────────────────────
    if not use_all:
        command = f'alert ack --id {args.id}'

        if dry_run:
            display.dry_run_notice()
            display.dry_run_item(f'Would acknowledge alert {args.id}')
            return

        try:
            _ack_one(args.id)
            result = f'Alert {args.id} acknowledged.'
            display.ok(result)
            logger.log(command, result)
        except Exception as exc:
            display.error_exit(str(exc), command, logger.log)
        return

    # ── Bulk acknowledge ──────────────────────────────────────────────────────
    command = 'alert ack --all'
    if severity:
        command += f' --severity {severity}'

    params = {'acknowledged': 'false'}
    if severity:
        params['severity'] = severity

    try:
        resp = auth.request_with_auth(
            'GET', f'{config.API_URL}/api/alerts/', params=params, timeout=10
        )
        resp.raise_for_status()
        alerts = resp.json()
    except Exception as exc:
        display.error_exit(f'Failed to fetch alerts: {exc}', command, logger.log)

    pending = [a for a in alerts if not a.get('acknowledged_at')]

    if not pending:
        msg = f'No unacknowledged alerts found{f" with severity {severity}" if severity else ""}.'
        print(msg)
        logger.log(command, msg)
        return

    sev_label = f' [{severity}]' if severity else ''

    # Dry-run preview
    if dry_run:
        display.dry_run_notice()
        print(f'  Would acknowledge {len(pending)} alert(s){sev_label}:')
        display.sep(60)
        for a in pending:
            display.dry_run_item(
                f'{a["type"]:<28}  {display.severity_badge(a["severity"])}'
            )
        return

    # Confirm
    if not display.confirm(
        f'Acknowledge {len(pending)} alert(s){sev_label}?', skip=skip
    ):
        print('Cancelled.')
        return

    display.section(f'Acknowledging {len(pending)} alert(s){sev_label}')
    ok_count = 0
    fail_count = 0

    for a in pending:
        label = f'{a["type"]:<28}  {display.severity_badge(a["severity"])}'
        try:
            _ack_one(a['id'])
            display.ok(label)
            ok_count += 1
        except Exception as exc:
            display.fail(f'{label}  {exc}')
            fail_count += 1

    display.blank()
    print(display.bulk_summary(ok_count, len(pending), 'acknowledged'))
    result = f'{ok_count}/{len(pending)} acknowledged'
    if fail_count:
        result += f', {fail_count} failed'
    logger.log(command, result, success=(fail_count == 0))


def register(subparsers):
    p = subparsers.add_parser('alert', help='Manage alerts')
    sub = p.add_subparsers(dest='alert_cmd', required=True)

    p_list = sub.add_parser('list', help='List alerts with optional filters')
    p_list.add_argument('--severity', choices=['high', 'medium', 'low'], default=None)
    p_list.add_argument('--from', dest='from_date', default=None, metavar='YYYY-MM-DD')
    p_list.add_argument('--to',   dest='to_date',   default=None, metavar='YYYY-MM-DD')
    p_list.add_argument('--json', action='store_true', help='Output as JSON')

    p_ack = sub.add_parser('ack', help='Acknowledge one or all alerts')
    grp = p_ack.add_mutually_exclusive_group(required=True)
    grp.add_argument('--id',  help='Alert UUID')
    grp.add_argument('--all', action='store_true', help='Acknowledge all unacknowledged alerts')
    p_ack.add_argument('--severity', choices=['high', 'medium', 'low'], default=None,
                       help='Filter by severity when using --all')
    p_ack.add_argument('--dry-run', action='store_true',
                       help='Preview what would be acknowledged without making changes')
    p_ack.add_argument('--yes', '-y', action='store_true', help='Skip confirmation')


def dispatch(args):
    if args.alert_cmd == 'list':
        cmd_list(args)
    elif args.alert_cmd == 'ack':
        cmd_ack(args)
