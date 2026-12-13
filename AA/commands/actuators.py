"""
actuator list
actuator turn-on  --id <uuid>  [--notes "..."] [--dry-run]
actuator turn-on  --all        [--type pump|ventilation|lighting] [--notes "..."] [--dry-run] [--yes]
actuator turn-off --id <uuid>  [--notes "..."] [--dry-run]
actuator turn-off --all        [--type pump|ventilation|lighting] [--notes "..."] [--dry-run] [--yes]
"""
import auth
import config
import logger
import display

ACTUATOR_TYPES = ('pump', 'ventilation', 'lighting')


def _fetch_all() -> list:
    resp = auth.request_with_auth('GET', f'{config.API_URL}/api/actuators/', timeout=10)
    resp.raise_for_status()
    return resp.json()


def _trigger_one(actuator_id: str, action_type: str, notes: str) -> dict:
    resp = auth.request_with_auth(
        'POST',
        f'{config.API_URL}/api/actuators/{actuator_id}/action/',
        json={'action_type': action_type, 'source': 'cli', 'notes': notes},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()


def cmd_list(args) -> None:
    command = 'actuator list'
    try:
        actuators = _fetch_all()

        if not actuators:
            print('No actuators found.')
            logger.log(command, 'No actuators found.')
            return

        if args.json:
            display.as_json(actuators)
            logger.log(command, f'{len(actuators)} actuator(s) listed (JSON).')
            return

        display.section('Actuators')
        print(f'  {"ID":<38}  {"Name":<25}  {"Type":<15}  Status')
        display.sep(95)
        for a in actuators:
            print(f'  {a["id"]:<38}  {a["name"]:<25}  {a["type"]:<15}  {display.status_badge(a["status"])}')

        logger.log(command, f'{len(actuators)} actuator(s) listed.')
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def cmd_turn_on(args)  -> None: _trigger(args, 'turn_on')
def cmd_turn_off(args) -> None: _trigger(args, 'turn_off')


def _trigger(args, action_type: str) -> None:
    label   = 'turn-on' if action_type == 'turn_on' else 'turn-off'
    notes   = getattr(args, 'notes', '') or ''
    use_all = getattr(args, 'all', False)
    by_type = getattr(args, 'type', None)
    dry_run = getattr(args, 'dry_run', False)
    skip    = getattr(args, 'yes', False)

    # ── Single actuator ───────────────────────────────────────────────────────
    if not use_all:
        command = f'actuator {label} --id {args.id}'
        if notes:
            command += f' --notes "{notes}"'

        if dry_run:
            display.dry_run_notice()
            display.dry_run_item(f'Would {label} actuator {args.id}')
            return

        try:
            data     = _trigger_one(args.id, action_type, notes)
            actuator = data['actuator']
            result   = f'{actuator["name"]} is now {actuator["status"].upper()}.'
            display.ok(result)
            logger.log(command, result)
        except Exception as exc:
            display.error_exit(str(exc), command, logger.log)
        return

    # ── Bulk ─────────────────────────────────────────────────────────────────
    command = f'actuator {label} --all'
    if by_type:
        command += f' --type {by_type}'
    if notes:
        command += f' --notes "{notes}"'

    try:
        all_actuators = _fetch_all()
    except Exception as exc:
        display.error_exit(f'Failed to fetch actuators: {exc}', command, logger.log)

    targets = [a for a in all_actuators if not by_type or a['type'] == by_type]

    if not targets:
        msg = f'No actuators found{f" of type {by_type}" if by_type else ""}.'
        print(msg)
        logger.log(command, msg)
        return

    label_upper = 'ON' if action_type == 'turn_on' else 'OFF'

    # Dry-run: just show what would happen
    if dry_run:
        display.dry_run_notice()
        print(f'  Would switch {len(targets)} actuator(s) {label_upper}:')
        display.sep(55)
        for a in targets:
            current = a['status'].upper()
            skip_it = (action_type == 'turn_on' and a['status'] == 'on') or \
                      (action_type == 'turn_off' and a['status'] == 'off')
            suffix = '  (already, skip)' if skip_it else f'  → {label_upper}'
            display.dry_run_item(f'{a["name"]:<25}{suffix}')
        return

    # Confirm before bulk destructive action
    if not display.confirm(
        f'Switch {len(targets)} actuator(s) {label_upper}?', skip=skip
    ):
        print('Cancelled.')
        return

    display.section(f'Switching {len(targets)} actuator(s) {label_upper}')
    ok_count = 0
    fail_count = 0

    for a in targets:
        try:
            data   = _trigger_one(a['id'], action_type, notes)
            status = data['actuator']['status'].upper()
            display.ok(f'{a["name"]:<25}  → {display.status_badge(status)}')
            ok_count += 1
        except Exception as exc:
            display.fail(f'{a["name"]:<25}  {exc}')
            fail_count += 1

    display.blank()
    print(display.bulk_summary(ok_count, len(targets), 'switched'))
    result = f'{ok_count}/{len(targets)} succeeded'
    if fail_count:
        result += f', {fail_count} failed'
    logger.log(command, result, success=(fail_count == 0))


def register(subparsers):
    p = subparsers.add_parser('actuator', help='Manage actuators')
    sub = p.add_subparsers(dest='actuator_cmd', required=True)

    p_list = sub.add_parser('list', help='List all actuators and their current status')
    p_list.add_argument('--json', action='store_true', help='Output as JSON')

    for cmd_name in ('turn-on', 'turn-off'):
        verb = 'on' if cmd_name == 'turn-on' else 'off'
        p_cmd = sub.add_parser(cmd_name, help=f'Turn {verb} one or all actuators')
        grp = p_cmd.add_mutually_exclusive_group(required=True)
        grp.add_argument('--id',  help='Actuator UUID')
        grp.add_argument('--all', action='store_true', help='Target all actuators')
        p_cmd.add_argument('--type',    choices=ACTUATOR_TYPES, default=None,
                           help='Filter by type when using --all')
        p_cmd.add_argument('--notes',   default='', help='Optional note recorded in the action')
        p_cmd.add_argument('--dry-run', action='store_true',
                           help='Preview what would happen without making changes')
        p_cmd.add_argument('--yes', '-y', action='store_true', help='Skip confirmation prompt')


def dispatch(args):
    if args.actuator_cmd == 'list':
        cmd_list(args)
    elif args.actuator_cmd == 'turn-on':
        cmd_turn_on(args)
    elif args.actuator_cmd == 'turn-off':
        cmd_turn_off(args)
