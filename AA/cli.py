#!/usr/bin/env python3
"""
AgriSmart AA — Command-Line Automation Tool  v1.0.0

Single commands:
  agrismart ping
  agrismart version
  agrismart config

  agrismart actuator list  [--json]
  agrismart actuator turn-on  --id <uuid>  [--dry-run]
  agrismart actuator turn-on  --all  [--type pump|ventilation|lighting]  [--dry-run]  [--yes]
  agrismart actuator turn-off --id <uuid>  [--dry-run]
  agrismart actuator turn-off --all  [--type pump|ventilation|lighting]  [--dry-run]  [--yes]

  agrismart sensor list  [--json]
  agrismart sensor latest  --type <type>  [--json]
  agrismart sensor history --type <type>  [--from YYYY-MM-DD]  [--to YYYY-MM-DD]  [--limit N]  [--json]

  agrismart alert list  [--severity high|medium|low]  [--from YYYY-MM-DD]  [--to YYYY-MM-DD]  [--json]
  agrismart alert ack   --id <uuid>  [--dry-run]
  agrismart alert ack   --all  [--severity high|medium|low]  [--dry-run]  [--yes]

  agrismart threshold list  [--json]
  agrismart threshold update --type <type>  --min <val>  --max <val>  [--dry-run]
  agrismart threshold update --all          --min <val>  --max <val>  [--dry-run]  [--yes]

  agrismart user list  [--json]
  agrismart user create  --email <email>  [--role admin|viewer]  [--language fr|en]
  agrismart user deactivate --id <uuid>  [--yes]
  agrismart user activate   --id <uuid>  [--yes]
  agrismart user reset-password --id <uuid>  [--yes]

  agrismart export generate --type readings|actions|alerts  [--from YYYY-MM-DD]  [--to YYYY-MM-DD]  [--save file.csv]
  agrismart export list  [--json]

Batch script file (run a sequence of commands from a file):
  agrismart run script.txt

  script.txt format — one command per line, no 'agrismart' prefix:
    # This is a comment
    actuator turn-off --all --yes
    alert ack --all --severity high --yes
    sensor latest --type temperature
"""
import argparse
import sys
import shlex

import display
import auth
from commands import actuators, sensors, alerts, exports, configure, ping, thresholds, users, scripts


VERSION = '1.0.0'

NO_AUTH_COMMANDS = {'config', 'ping', 'version', 'run', 'scripts'}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='agrismart',
        description=f'AgriSmart AA — Automation CLI v{VERSION}',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest='command', required=True)

    configure.register(sub)
    ping.register(sub)
    actuators.register(sub)
    sensors.register(sub)
    alerts.register(sub)
    thresholds.register(sub)
    users.register(sub)
    exports.register(sub)
    scripts.register(sub)

    # batch script runner
    p_run = sub.add_parser('run', help='Execute a batch script file (one command per line)')
    p_run.add_argument('file', help='Path to the script file')
    p_run.add_argument('--yes', '-y', action='store_true',
                       help='Auto-confirm all prompts in the script')

    return parser


def _dispatch(args) -> None:
    """Route parsed args to the correct command module."""
    c = args.command
    if c == 'config':
        configure.dispatch(args)
    elif c in ('ping', 'version'):
        ping.dispatch(args)
    elif c == 'actuator':
        actuators.dispatch(args)
    elif c == 'sensor':
        sensors.dispatch(args)
    elif c == 'alert':
        alerts.dispatch(args)
    elif c == 'threshold':
        thresholds.dispatch(args)
    elif c == 'user':
        users.dispatch(args)
    elif c == 'export':
        exports.dispatch(args)
    elif c == 'scripts':
        scripts.dispatch(args)


def _run_batch(script_path: str, global_yes: bool) -> None:
    """Parse and execute a batch script file line by line."""
    try:
        lines = open(script_path, encoding='utf-8').readlines()
    except FileNotFoundError:
        display.error_exit(f'Script file not found: {script_path}')

    parser = build_parser()

    commands = [
        l.strip() for l in lines
        if l.strip() and not l.strip().startswith('#')
    ]

    if not commands:
        display.warn('Script file contains no commands.')
        return

    display.info(f'Running {len(commands)} command(s) from {script_path}')
    display.sep()

    ok_count = 0
    fail_count = 0

    for i, line in enumerate(commands, 1):
        display.info(f'\n[{i}/{len(commands)}]  agrismart {line}')
        try:
            tokens = shlex.split(line)
            # inject --yes if global flag set and command supports it
            if global_yes and '--yes' not in tokens and '-y' not in tokens:
                tokens.append('--yes')
            args = parser.parse_args(tokens)

            # batch scripts never re-authenticate; token is already loaded
            if args.command not in NO_AUTH_COMMANDS:
                _dispatch(args)
            else:
                _dispatch(args)
            ok_count += 1
        except SystemExit as e:
            # command called sys.exit(1) on error — keep going
            fail_count += 1
            if e.code not in (0, None):
                display.warn(f'Command failed — continuing with next line.')
        except Exception as exc:
            display.fail(str(exc))
            fail_count += 1

    display.sep()
    print(display.bulk_summary(ok_count, len(commands), 'commands succeeded'))


def main():
    parser = build_parser()
    args   = parser.parse_args()

    # Commands that don't need authentication
    if args.command in NO_AUTH_COMMANDS:
        if args.command == 'run':
            # Authenticate once before running the batch
            try:
                auth.login()
            except RuntimeError as exc:
                display.error_exit(f'Authentication failed: {exc}\nRun  agrismart config  to set your credentials.')
            script_path = scripts.ensure_script_exists(args.file)
            _run_batch(str(script_path), getattr(args, 'yes', False))
        else:
            _dispatch(args)
        return

    # Authenticate once for all other commands
    try:
        auth.login()
    except RuntimeError as exc:
        display.error_exit(
            f'Authentication failed: {exc}\n'
            'Run  agrismart config  to set your credentials.'
        )

    _dispatch(args)


if __name__ == '__main__':
    main()
