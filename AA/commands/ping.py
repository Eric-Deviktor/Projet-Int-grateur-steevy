"""
agrismart ping   — check if the backend is reachable and measure response time
agrismart version — show CLI version
"""
import time
import requests
import config
import display

VERSION = '1.0.0'


def cmd_ping(args) -> None:
    url = f'{config.API_URL}/api/auth/login/'
    display.info(f'Pinging {config.API_URL} …')
    try:
        start = time.monotonic()
        resp  = requests.post(url, json={}, timeout=8)
        ms    = int((time.monotonic() - start) * 1000)

        # A 400 (bad request / missing fields) means the server is up and responding
        if resp.status_code in (200, 400, 401, 403, 422):
            display.ok(f'Server reachable at {config.API_URL}  ({ms} ms)')
        else:
            display.warn(f'Server responded with unexpected status {resp.status_code}  ({ms} ms)')
    except requests.ConnectionError:
        display.fail(f'Cannot reach server at {config.API_URL}')
        display.warn('Check that the backend is running and AA_API_URL is correct in your .env')
        display.warn('Run  agrismart config  to update the server URL.')
    except requests.Timeout:
        display.fail(f'Connection timed out after 8 seconds.')
        display.warn('The server may be overloaded or the URL is wrong.')


def cmd_version(args) -> None:
    display.bold(f'AgriSmart AA — CLI v{VERSION}')
    display.info(f'Server : {config.API_URL}')
    display.info(f'User   : {config.EMAIL}')


def register(subparsers):
    subparsers.add_parser('ping',    help='Check if the backend server is reachable')
    subparsers.add_parser('version', help='Show CLI version and current configuration')


def dispatch(args):
    if args.command == 'ping':
        cmd_ping(args)
    elif args.command == 'version':
        cmd_version(args)
