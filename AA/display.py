"""
Shared display helpers: colors, tables, confirmation prompts, JSON output.
All command modules import from here instead of printing directly.
"""
import sys
import json as _json
from colorama import init, Fore, Style, Back

init(autoreset=True)

# ── Color shortcuts ───────────────────────────────────────────────────────────

def ok(msg: str)   -> None: print(f'{Fore.GREEN}  OK  — {msg}{Style.RESET_ALL}')
def fail(msg: str) -> None: print(f'{Fore.RED}  FAIL— {msg}{Style.RESET_ALL}', file=sys.stderr)
def warn(msg: str) -> None: print(f'{Fore.YELLOW}  WARN— {msg}{Style.RESET_ALL}')
def info(msg: str) -> None: print(f'{Fore.CYAN}{msg}{Style.RESET_ALL}')
def bold(msg: str) -> None: print(f'{Style.BRIGHT}{msg}{Style.RESET_ALL}')
def sep(width: int = 95)  -> None: print(Fore.WHITE + '─' * width + Style.RESET_ALL)
def blank() -> None: print()


def step(n: int, total: int, msg: str) -> None:
    print(f'\n{Fore.CYAN}[{n}/{total}] {msg}{Style.RESET_ALL}')


def section(title: str) -> None:
    blank()
    print(f'{Style.BRIGHT}{Fore.WHITE}{title}{Style.RESET_ALL}')
    sep(len(title) + 2)


def status_badge(value: str) -> str:
    """Return a colored ON/OFF/online/offline badge string."""
    v = value.lower()
    if v in ('on', 'online', 'active', 'true'):
        return f'{Fore.GREEN}{value.upper()}{Style.RESET_ALL}'
    if v in ('off', 'offline', 'inactive', 'false'):
        return f'{Fore.RED}{value.upper()}{Style.RESET_ALL}'
    if v == 'error':
        return f'{Fore.RED}{value.upper()}{Style.RESET_ALL}'
    return f'{Fore.YELLOW}{value}{Style.RESET_ALL}'


def severity_badge(value: str) -> str:
    colors = {'high': Fore.RED, 'medium': Fore.YELLOW, 'low': Fore.BLUE}
    color  = colors.get(value.lower(), Fore.WHITE)
    return f'{color}{value.upper()}{Style.RESET_ALL}'


def role_badge(value: str) -> str:
    return f'{Fore.MAGENTA}{value}{Style.RESET_ALL}' if value == 'admin' else value


# ── Table helpers ─────────────────────────────────────────────────────────────

def table_header(*cols: tuple) -> None:
    """
    cols: list of (label, width) tuples.
    Prints a bold header row followed by a separator.
    """
    row = '  '.join(f'{Style.BRIGHT}{label:<{width}}{Style.RESET_ALL}' for label, width in cols)
    print(row)
    sep(sum(w for _, w in cols) + 2 * (len(cols) - 1))


# ── Confirmation prompt ───────────────────────────────────────────────────────

def confirm(msg: str, skip: bool = False) -> bool:
    """
    Ask for confirmation. Returns True if user agrees.
    If skip=True (--yes flag), returns True immediately without prompting.
    """
    if skip:
        return True
    answer = input(f'{Fore.YELLOW}  {msg} (y/N): {Style.RESET_ALL}').strip().lower()
    return answer == 'y'


# ── Dry-run notice ────────────────────────────────────────────────────────────

def dry_run_notice() -> None:
    print(f'\n{Back.YELLOW}{Fore.BLACK}  DRY RUN — no changes will be applied  {Style.RESET_ALL}\n')


def dry_run_item(msg: str) -> None:
    print(f'{Fore.YELLOW}  ~   {msg}{Style.RESET_ALL}')


# ── JSON output ───────────────────────────────────────────────────────────────

def as_json(data) -> None:
    """Print data as formatted JSON to stdout."""
    print(_json.dumps(data, indent=2, ensure_ascii=False, default=str))


# ── Error / exit ──────────────────────────────────────────────────────────────

def error_exit(msg: str, command: str = '', log_fn=None) -> None:
    """Print error in red and exit with code 1. Optionally logs via logger."""
    print(f'\n{Fore.RED}Error: {msg}{Style.RESET_ALL}', file=sys.stderr)
    if log_fn and command:
        log_fn(command, msg, success=False)
    sys.exit(1)


# ── Bulk summary ──────────────────────────────────────────────────────────────

def bulk_summary(ok_count: int, total: int, label: str = 'completed') -> str:
    fail_count = total - ok_count
    color = Fore.GREEN if fail_count == 0 else Fore.YELLOW
    result = f'{ok_count}/{total} {label}'
    if fail_count:
        result += f', {Fore.RED}{fail_count} failed{color}'
    return f'{color}{result}{Style.RESET_ALL}'
