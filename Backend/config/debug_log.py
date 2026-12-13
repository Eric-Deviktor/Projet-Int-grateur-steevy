import json
import os
import time
import uuid
import urllib.request
import sys

SESSION_ID = "bfaa85"
INGEST_URLS = [
    "http://127.0.0.1:7666/ingest/9df06e0a-dac2-4323-958b-4903f4767ab4",
    # Common inside-Docker way to reach the host on macOS/Windows.
    "http://host.docker.internal:7666/ingest/9df06e0a-dac2-4323-958b-4903f4767ab4",
]

# Prefer a path that exists both on host and in Docker bind-mounts.
# (Some setups do not mount the repo's `.cursor/` directory into containers.)
_WORKSPACE_FALLBACK = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LOG_PATHS = [
    "/Users/steevytongoue/Documents/GitHub/Projet-Int-grateur/.cursor/debug-bfaa85.log",
    os.path.join(_WORKSPACE_FALLBACK, "debug-bfaa85.log"),
]


def _try_ship_http(payload: dict) -> bool:
    # Disabled: the Cursor debug ingest sidecar isn't running in this setup,
    # and the 0.35s-per-URL timeout was adding up to 700ms of blocking per call
    # on every MQTT / WebSocket / HTTP event. Set DEBUG_LOG_SHIP=1 to re-enable.
    if os.environ.get("DEBUG_LOG_SHIP") != "1":
        return False
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    for url in INGEST_URLS:
        try:
            req = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "X-Debug-Session-Id": SESSION_ID,
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=0.35) as _:
                return True
        except Exception:
            continue
    return False


def debug_log(*, location: str, message: str, data: dict | None = None, runId: str = "pre", hypothesisId: str = "X"):
    payload = {
        "sessionId": SESSION_ID,
        "id": f"log_{int(time.time() * 1000)}_{uuid.uuid4().hex[:8]}",
        "timestamp": int(time.time() * 1000),
        "location": location,
        "message": message,
        "data": data or {},
        "runId": runId,
        "hypothesisId": hypothesisId,
    }
    if _try_ship_http(payload):
        return
    for path in LOG_PATHS:
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(payload, ensure_ascii=False) + "\n")
            return
        except Exception:
            continue
    # Never let logging break the app.
    return


# region agent log
try:
    sys.stderr.write(
        f"[debug_log] loaded session={SESSION_ID} paths={LOG_PATHS} ingest_urls={INGEST_URLS}\n"
    )
except Exception:
    pass
# endregion

