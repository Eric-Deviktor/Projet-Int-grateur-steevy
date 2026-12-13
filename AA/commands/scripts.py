"""
agrismart scripts list              — list all available script files
agrismart scripts init              — create all default templates if they don't exist
agrismart scripts show <name>       — print the content of a script
agrismart scripts edit <name>       — open a script in the default text editor
"""
import os
import subprocess
from pathlib import Path

import display

SCRIPTS_DIR = Path(__file__).parent.parent / 'scripts'

# ---------------------------------------------------------------------------
# Default templates
# Each key is the filename (without .txt), value is the script content.
# ---------------------------------------------------------------------------
DEFAULTS = {

    'morning': """\
# ── Morning Routine ─────────────────────────────────────────────────────────
# Runs at the start of each day.
# Turns on lighting, checks all sensors, lists any overnight alerts.

actuator turn-on --all --type lighting --yes
sensor latest --type temperature
sensor latest --type humidity
sensor latest --type co2
sensor latest --type luminosity
sensor latest --type water_level
alert list --severity high
""",

    'evening': """\
# ── Evening Routine ──────────────────────────────────────────────────────────
# Runs at the end of each day.
# Turns off lighting, acknowledges low-severity alerts, exports today's readings.

actuator turn-off --all --type lighting --yes
alert ack --all --severity low  --yes
alert ack --all --severity medium --yes
export generate --type readings --save ./exports/readings-today.csv
""",

    'emergency': """\
# ── Emergency Shutdown ───────────────────────────────────────────────────────
# Immediately turns off ALL actuators and acknowledges all critical alerts.
# Use when a sensor failure or dangerous reading is detected.

actuator turn-off --all --yes
alert ack --all --severity high --yes
alert list
""",

    'weekly-report': """\
# ── Weekly Report ────────────────────────────────────────────────────────────
# Generates CSV exports for the past 7 days.
# Adjust --from and --to dates before running.

export generate --type readings --save ./exports/weekly-readings.csv
export generate --type alerts   --save ./exports/weekly-alerts.csv
export generate --type actions  --save ./exports/weekly-actions.csv
alert list --severity high
""",

    'irrigation': """\
# ── Manual Irrigation ────────────────────────────────────────────────────────
# Turns on the pump, waits for confirmation, then turns it off.
# Useful for a scheduled watering cycle.

actuator turn-on  --all --type pump --yes
sensor latest --type water_level
actuator turn-off --all --type pump --yes
""",

}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ensure_dir() -> None:
    SCRIPTS_DIR.mkdir(parents=True, exist_ok=True)


def _script_path(name: str) -> Path:
    name = name if name.endswith('.txt') else f'{name}.txt'
    return SCRIPTS_DIR / name


def _create_if_missing(name: str) -> tuple[Path, bool]:
    """Create script from default template if it doesn't exist. Returns (path, created)."""
    path = _script_path(name)
    if path.exists():
        return path, False
    _ensure_dir()
    template = DEFAULTS.get(name, f'# {name} script\n# Add your commands below.\n\n')
    path.write_text(template, encoding='utf-8')
    return path, True


def ensure_script_exists(name: str) -> Path:
    """
    Called by cli.py before running a script.
    If the file doesn't exist and matches a known default, auto-creates it.
    If it doesn't match any default either, creates a blank template.
    Returns the resolved path.
    """
    stem = Path(name).stem   # strip .txt if present
    path = Path(name) if Path(name).is_absolute() else _script_path(stem)

    if not path.exists():
        template = DEFAULTS.get(stem, f'# {stem} script\n# Add your commands below.\n\n')
        _ensure_dir()
        path.write_text(template, encoding='utf-8')
        display.warn(f'Script "{path.name}" did not exist — created from default template.')
        display.info(f'Edit it with:  agrismart scripts edit {stem}')
        display.blank()

    return path


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def cmd_list(args) -> None:
    _ensure_dir()
    files = sorted(SCRIPTS_DIR.glob('*.txt'))

    display.section('Available Scripts')

    if not files:
        display.warn('No scripts found. Run  agrismart scripts init  to create defaults.')
        return

    known_defaults = set(DEFAULTS.keys())
    print(f'  {"Name":<25}  {"Lines":>6}  Path')
    display.sep(75)
    for f in files:
        lines   = len(f.read_text(encoding='utf-8').splitlines())
        is_dflt = '(default)' if f.stem in known_defaults else ''
        print(f'  {f.stem:<25}  {lines:>6}  {is_dflt}')

    display.blank()
    display.info(f'Run a script with:  agrismart run <name>')
    display.info(f'Edit a script with: agrismart scripts edit <name>')


def cmd_init(args) -> None:
    _ensure_dir()
    display.section('Initialising Default Scripts')
    created = 0
    skipped = 0
    for name in DEFAULTS:
        path, was_created = _create_if_missing(name)
        if was_created:
            display.ok(f'{name}.txt  created')
            created += 1
        else:
            display.info(f'  {name}.txt  already exists — skipped')
            skipped += 1

    display.blank()
    print(f'Done — {created} created, {skipped} already existed.')
    display.info(f'Scripts are in: {SCRIPTS_DIR}')
    display.info(f'Run a script with:  agrismart run <name>')


def cmd_show(args) -> None:
    path = ensure_script_exists(args.name)
    display.section(f'Script: {path.name}')
    print(path.read_text(encoding='utf-8'))


def cmd_edit(args) -> None:
    path = ensure_script_exists(args.name)
    display.info(f'Opening {path} in your default editor…')
    try:
        os.startfile(str(path))           # Windows: opens with associated app
    except AttributeError:
        subprocess.call(['xdg-open', str(path)])   # Linux fallback


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------

def register(subparsers):
    p = subparsers.add_parser('scripts', help='Manage batch script files')
    sub = p.add_subparsers(dest='scripts_cmd', required=True)

    sub.add_parser('list', help='List all available script files')
    sub.add_parser('init', help='Create all default script templates')

    p_show = sub.add_parser('show', help='Print the content of a script')
    p_show.add_argument('name', help='Script name (with or without .txt)')

    p_edit = sub.add_parser('edit', help='Open a script in your default text editor')
    p_edit.add_argument('name', help='Script name (with or without .txt)')


def dispatch(args):
    if args.scripts_cmd == 'list':
        cmd_list(args)
    elif args.scripts_cmd == 'init':
        cmd_init(args)
    elif args.scripts_cmd == 'show':
        cmd_show(args)
    elif args.scripts_cmd == 'edit':
        cmd_edit(args)
