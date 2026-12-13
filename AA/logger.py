"""
Posts a script execution record to POST /api/script-logs/ after every command.
Uses the static API key (not JWT) — same auth as the ESP32.
Failures are printed as warnings but never crash the CLI.
"""
import auth
import config


def log(command: str, result: str, success: bool = True) -> None:
    """Record this command execution in the backend script_logs table using the JWT token."""
    payload = {
        'command': command,
        'result':  result if success else f'ERROR: {result}',
        'source':  'cli',
    }

    try:
        resp = auth.request_with_auth(
            'POST',
            f'{config.API_URL}/api/script-logs/',
            json=payload,
            timeout=5,
        )
        if resp.status_code not in (200, 201):
            print(f'  [warn] script-log not saved ({resp.status_code}): {resp.text}')
    except Exception as exc:
        print(f'  [warn] script-log request failed: {exc}')
