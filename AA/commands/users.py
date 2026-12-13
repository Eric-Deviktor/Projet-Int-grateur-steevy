"""
user list
user create  --email <email> --password <password> [--role admin|viewer] [--language fr|en]
user deactivate --id <uuid>
user activate   --id <uuid>
user reset-password --id <uuid> --password <new_password>
"""
import sys
import getpass
import auth
import config
import logger
import display


def cmd_list(args) -> None:
    command = 'user list'
    try:
        resp = auth.request_with_auth('GET', f'{config.API_URL}/api/users/', timeout=10)
        resp.raise_for_status()
        users = resp.json()

        if not users:
            print('No users found.')
            logger.log(command, 'No users found.')
            return

        if args.json:
            display.as_json(users)
            logger.log(command, f'{len(users)} user(s) listed (JSON).')
            return

        display.section('Users')
        print(f'  {"ID":<38}  {"Username":<20}  {"Email":<30}  {"Role":<8}  Active')
        display.sep(110)
        for u in users:
            active = display.status_badge('active' if u['is_active'] else 'inactive')
            role   = display.role_badge(u['role'])
            print(f'  {u["id"]:<38}  {u["username"]:<20}  {u["email"]:<30}  {role:<8}  {active}')

        logger.log(command, f'{len(users)} user(s) listed.')
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def cmd_create(args) -> None:
    command = f'user create --email {args.email} --role {args.role}'

    # Get password interactively if not provided via flag
    password = getattr(args, 'password', None)
    if not password:
        password = getpass.getpass(f'  Password for {args.email}: ')
        if not password:
            display.error_exit('Password is required.', command, logger.log)

    payload = {
        'email':    args.email,
        'password': password,
        'role':     args.role,
        'language': args.language,
    }

    # username defaults to the part before @ if not supplied
    username = getattr(args, 'username', None) or args.email.split('@')[0]
    payload['username'] = username

    try:
        resp = auth.request_with_auth(
            'POST', f'{config.API_URL}/api/users/',
            json=payload, timeout=10,
        )
        resp.raise_for_status()
        user   = resp.json()
        result = f'User {user["username"]} ({user["email"]}) created with role {user["role"]}.'
        display.ok(result)
        logger.log(command, result)
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def _set_active(args, active: bool) -> None:
    action  = 'activate' if active else 'deactivate'
    command = f'user {action} --id {args.id}'

    if not display.confirm(
        f'{"Activate" if active else "Deactivate"} user {args.id}?', skip=args.yes
    ):
        print('Cancelled.')
        return

    try:
        resp = auth.request_with_auth(
            'PATCH', f'{config.API_URL}/api/users/{args.id}/',
            json={'is_active': active}, timeout=10,
        )
        resp.raise_for_status()
        user   = resp.json()
        status = 'activated' if active else 'deactivated'
        result = f'User {user["username"]} ({user["email"]}) {status}.'
        display.ok(result)
        logger.log(command, result)
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def cmd_deactivate(args) -> None:
    _set_active(args, False)


def cmd_activate(args) -> None:
    _set_active(args, True)


def cmd_reset_password(args) -> None:
    command = f'user reset-password --id {args.id}'

    password = getattr(args, 'password', None)
    if not password:
        password = getpass.getpass('  New password: ')
        if not password:
            display.error_exit('Password is required.', command, logger.log)

    if not display.confirm(f'Reset password for user {args.id}?', skip=args.yes):
        print('Cancelled.')
        return

    try:
        resp = auth.request_with_auth(
            'POST', f'{config.API_URL}/api/users/{args.id}/reset-password/',
            json={'new_password': password}, timeout=10,
        )
        resp.raise_for_status()
        result = f'Password reset for user {args.id}.'
        display.ok(result)
        logger.log(command, result)
    except Exception as exc:
        display.error_exit(str(exc), command, logger.log)


def register(subparsers):
    p = subparsers.add_parser('user', help='Manage user accounts')
    sub = p.add_subparsers(dest='user_cmd', required=True)

    p_list = sub.add_parser('list', help='List all users')
    p_list.add_argument('--json', action='store_true', help='Output as JSON')

    p_create = sub.add_parser('create', help='Create a new user account')
    p_create.add_argument('--email',    required=True)
    p_create.add_argument('--username', default=None, help='Defaults to email prefix if omitted')
    p_create.add_argument('--password', default=None, help='Prompted securely if omitted')
    p_create.add_argument('--role',     choices=['admin', 'viewer'], default='viewer')
    p_create.add_argument('--language', choices=['fr', 'en'],        default='fr')

    p_deact = sub.add_parser('deactivate', help='Deactivate a user account')
    p_deact.add_argument('--id', required=True, help='User UUID')
    p_deact.add_argument('--yes', '-y', action='store_true', help='Skip confirmation')

    p_act = sub.add_parser('activate', help='Re-activate a user account')
    p_act.add_argument('--id', required=True, help='User UUID')
    p_act.add_argument('--yes', '-y', action='store_true', help='Skip confirmation')

    p_reset = sub.add_parser('reset-password', help='Reset a user password')
    p_reset.add_argument('--id',       required=True, help='User UUID')
    p_reset.add_argument('--password', default=None,  help='Prompted securely if omitted')
    p_reset.add_argument('--yes', '-y', action='store_true', help='Skip confirmation')


def dispatch(args):
    if args.user_cmd == 'list':
        cmd_list(args)
    elif args.user_cmd == 'create':
        cmd_create(args)
    elif args.user_cmd == 'deactivate':
        cmd_deactivate(args)
    elif args.user_cmd == 'activate':
        cmd_activate(args)
    elif args.user_cmd == 'reset-password':
        cmd_reset_password(args)
