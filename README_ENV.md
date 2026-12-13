# Launching the whole stack (HTTPS)

One command. The first run installs everything that is missing; later runs just start.

| OS            | Command                                                   |
| ------------- | --------------------------------------------------------- |
| Windows       | `start.bat` (or `.\start.ps1`)  /  `start.bat lan`        |
| Linux / macOS | `./start.sh`  /  `./start.sh lan`  /  `./start.sh 192.168.1.42` |

- no argument / `local` -> this PC only: <https://localhost:5173>
- `lan` or an IP -> reachable from phones / ESP32 on the same network

## What the script does

1. Installs missing tools: Python, Node.js, mkcert, Mosquitto (MQTT), Redis (portable download on Windows), PostgreSQL
   (winget on Windows; apt / dnf / pacman / brew on Linux and macOS)
2. Creates the Python venv and runs `pip install -r Backend/requirements.txt` (Daphne + TLS, paho-mqtt 1.x)
3. Runs `npm install` in `Frontend/frontend` (includes the `mqtt` package)
4. Generates a trusted HTTPS certificate in `certs/` (mkcert; covers localhost, agrismart.local and the LAN IP;
   regenerated automatically when the IP changes)
5. Creates `Backend/.env` (random SECRET_KEY / API_KEY_ESP32) and keeps `LAN_HOST` in sync
6. Starts Mosquitto (`infra/mosquitto.conf`: 1883 MQTT, 9001 MQTT-over-WebSocket) and Redis if not already running
7. Creates the database and loads `Database/sql/*.sql` if empty (skipped when `DATABASE_URL` is remote, e.g. Neon)
8. Starts Daphne (HTTPS/WSS :8000), the MQTT subscriber, and Vite (HTTPS :5173), then opens the browser

Ctrl-C stops everything.

## Notes

- Local PostgreSQL superuser password defaults to `steevy` (same as `Database/sql/setup.sh`).
- Sample login comes from `Database/sql/07_sample_data.sql` (`admin_user`).
- Phone / other PC: to avoid the certificate warning, install the mkcert root CA (`mkcert -CAROOT` -> `rootCA.pem`).
- Windows LAN mode: run the terminal once as Administrator so the script can open firewall ports 5173, 8000, 1883, 9001.
- ESP32: set `MQTT_HOST` in `secrets.h` to the LAN IP printed by the script (plain MQTT on 1883).
- Alert e-mails: fill `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` in `Backend/.env`.
