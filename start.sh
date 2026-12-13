#!/usr/bin/env bash
# start.sh - one-command HTTPS launcher for the whole stack (Linux + macOS).
#
#   ./start.sh                 -> this PC only   (https://localhost:5173)
#   ./start.sh lan             -> auto-detect LAN IP, reachable by phone / ESP32
#   ./start.sh 192.168.1.42    -> explicit LAN IP
#
# First run installs what is missing (apt / dnf / pacman / brew): Python venv,
# Node.js, mkcert, Mosquitto (MQTT), Redis, PostgreSQL; then pip + npm install
# (incl. the "mqtt" npm package), HTTPS certificate, Backend/.env, database.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
BACKEND="$ROOT/Backend"
FRONTEND="$ROOT/Frontend/frontend"
CERTS="$ROOT/certs"
INFRA="$ROOT/infra"
SQLDIR="$ROOT/Database/sql"
PG_PASS="lune"   # same superuser password as Database/sql/setup.sh

step() { echo "-> $*"; }
warn() { echo "!  $*"; }
die()  { echo "X  $*" >&2; exit 1; }
has()  { command -v "$1" >/dev/null 2>&1; }
port_open() { (exec 3<>"/dev/tcp/$1/$2") 2>/dev/null; }
wait_port() { for _ in $(seq 1 "$3"); do port_open "$1" "$2" && return 0; sleep 1; done; return 1; }
SUDO=""; [ "$(id -u)" -ne 0 ] && has sudo && SUDO="sudo"

# ---- package manager abstraction -------------------------------------
OS="$(uname -s)"
if   has apt-get; then PM=apt
elif has dnf;     then PM=dnf
elif has pacman;  then PM=pacman
elif has brew;    then PM=brew
else PM=""; fi
pm_install() {  # pm_install pkg...   (best effort, returns failure instead of exiting)
  [ -n "$PM" ] || return 1
  case "$PM" in
    apt)    $SUDO apt-get update -qq; $SUDO DEBIAN_FRONTEND=noninteractive apt-get install -y "$@" ;;
    dnf)    $SUDO dnf install -y "$@" ;;
    pacman) $SUDO pacman -S --noconfirm --needed "$@" ;;
    brew)   brew install "$@" ;;
  esac
}

# ---- .env helpers ----------------------------------------------------
if sed --version >/dev/null 2>&1; then SED_I=(-i); else SED_I=(-i ''); fi
set_env() {  # set_env FILE KEY VALUE
  if grep -qE "^$2=" "$1"; then sed "${SED_I[@]}" "s|^$2=.*|$2=$3|" "$1"; else printf '\n%s=%s\n' "$2" "$3" >> "$1"; fi
}
get_env() { grep -E "^$2=" "$1" 2>/dev/null | head -1 | cut -d= -f2- || true; }

# ================================================================ 1. HOST
arg="${1:-}"
case "$arg" in
  ""|local) HOST="127.0.0.1" ;;
  lan|auto)
    if [ "$OS" = "Darwin" ]; then HOST=$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || true)
    else HOST=$(ip route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1)
         [ -n "${HOST:-}" ] || HOST=$(hostname -I 2>/dev/null | awk '{print $1}'); fi
    [ -n "${HOST:-}" ] || die "Could not detect LAN IP. Pass it explicitly: ./start.sh 192.168.1.42" ;;
  *) HOST="$arg" ;;
esac
if [ "$HOST" = "127.0.0.1" ] || [ "$HOST" = "localhost" ]; then MODE=local; HOST=127.0.0.1; BIND=127.0.0.1
else MODE=lan; BIND=0.0.0.0; fi
step "MODE=$MODE  HOST=$HOST"

# ================================================================ 2. TOOLS
if ! has python3 || ! python3 -c 'import venv, ensurepip' 2>/dev/null; then
  step "Installing Python 3 + venv"
  case "$PM" in apt) pm_install python3 python3-venv python3-pip ;; brew) pm_install python ;; *) pm_install python3 python3-pip ;; esac \
    || die "Install Python 3 (with venv) manually."
fi

node_ok() { has node && has npm && node -e 'const [a,b]=process.versions.node.split(".").map(Number);process.exit(a>22||(a===22&&b>=12)||(a===20&&b>=19)?0:1)'; }
if ! node_ok; then
  step "Installing Node.js (Vite needs >= 20.19)"
  if [ "$PM" = apt ]; then
    pm_install curl ca-certificates
    curl -fsSL https://deb.nodesource.com/setup_22.x | $SUDO -E bash - && pm_install nodejs || true
  elif [ "$PM" = pacman ]; then pm_install nodejs npm
  elif [ "$PM" = dnf ];    then pm_install nodejs npm
  else pm_install node || true; fi
  node_ok || die "Node.js >= 20.19 required. Install it (https://nodejs.org) and re-run."
fi

# ================================================================ 3. PYTHON VENV + DEPS
PY_VENV=""
for v in "$HOME/.venvs/agrismart" "$HOME/.virtualenvs/agrismart" "$BACKEND/venv"; do
  [ -x "$v/bin/python" ] && { PY_VENV="$v"; break; }
done
if [ -z "$PY_VENV" ]; then
  PY_VENV="$BACKEND/venv"; step "Creating Python venv: $PY_VENV"
  python3 -m venv "$PY_VENV"
fi
PY="$PY_VENV/bin/python"; DAPHNE="$PY_VENV/bin/daphne"
req_hash=$(cksum < "$BACKEND/requirements.txt")
if [ "$(cat "$PY_VENV/.req_hash" 2>/dev/null)" != "$req_hash" ]; then
  step "pip install -r requirements.txt (Django, Daphne+TLS, paho-mqtt, ...)"
  "$PY" -m pip install --upgrade pip -q
  "$PY" -m pip install -r "$BACKEND/requirements.txt"
  echo "$req_hash" > "$PY_VENV/.req_hash"
fi

# ================================================================ 4. NPM DEPS (incl. mqtt)
pkg_hash=$(cksum < "$FRONTEND/package.json")
if [ ! -d "$FRONTEND/node_modules" ] || [ "$(cat "$FRONTEND/node_modules/.pkg_hash" 2>/dev/null)" != "$pkg_hash" ]; then
  step "npm install (react, vite, mqtt, ...)"
  (cd "$FRONTEND" && npm install --no-audit --no-fund)
  echo "$pkg_hash" > "$FRONTEND/node_modules/.pkg_hash"
fi

# ================================================================ 5. HTTPS CERTIFICATE
mkdir -p "$CERTS"
CERT="$CERTS/cert.pem"; KEY="$CERTS/key.pem"
NAMES=(localhost 127.0.0.1 ::1 agrismart.local)
[ "$HOST" != "127.0.0.1" ] && NAMES+=("$HOST")
SIG="${NAMES[*]}"
if [ ! -f "$CERT" ] || [ ! -f "$KEY" ] || [ "$(cat "$CERTS/.names" 2>/dev/null)" != "$SIG" ]; then
  has mkcert || { step "Installing mkcert"; case "$PM" in apt) pm_install mkcert libnss3-tools ;; brew) pm_install mkcert nss ;; *) pm_install mkcert ;; esac || true; }
  if has mkcert; then
    step "Generating trusted HTTPS certificate for: $SIG"
    mkcert -install || warn "mkcert -install failed (browser will warn once)."
    mkcert -cert-file "$CERT" -key-file "$KEY" "${NAMES[@]}"
  elif has openssl; then
    warn "mkcert unavailable - using a self-signed cert (browser will warn once)."
    SAN=$(printf '%s\n' "${NAMES[@]}" | awk '/^[0-9.:]+$/{printf "IP:%s,",$0;next}{printf "DNS:%s,",$0}' | sed 's/,$//')
    openssl req -x509 -newkey rsa:2048 -nodes -days 825 -keyout "$KEY" -out "$CERT" -subj "/CN=agrismart" -addext "subjectAltName=$SAN" 2>/dev/null
  else die "Need mkcert or openssl to create the HTTPS certificate."; fi
  echo "$SIG" > "$CERTS/.names"
fi
export SSL_CERT_FILE="$CERT" SSL_KEY_FILE="$KEY"

# ================================================================ 6. Backend/.env
ENVF="$BACKEND/.env"
if [ ! -f "$ENVF" ]; then
  step "Creating Backend/.env"
  cp "$BACKEND/.env.example" "$ENVF"
  set_env "$ENVF" SECRET_KEY "$("$PY" -c 'import secrets;print(secrets.token_urlsafe(50))')"
  set_env "$ENVF" API_KEY_ESP32 "$("$PY" -c 'import secrets;print(secrets.token_urlsafe(24))')"
  warn "Set EMAIL_HOST_USER / EMAIL_HOST_PASSWORD in Backend/.env to enable alert e-mails."
fi
set_env "$ENVF" LAN_HOST "$HOST"
DB_URL=$(get_env "$ENVF" DATABASE_URL)

# ================================================================ 7. SERVICES
PIDS=()

# Redis (Django Channels)
if ! port_open 127.0.0.1 6379; then
  has redis-server || { step "Installing Redis"; case "$PM" in apt) pm_install redis-server ;; *) pm_install redis ;; esac || die "Install Redis manually."; }
  if ! port_open 127.0.0.1 6379; then redis-server --port 6379 --save "" >/dev/null & PIDS+=($!); fi
  wait_port 127.0.0.1 6379 10 || die "Redis is not reachable on 6379."
fi
step "Redis OK (6379)"

# MQTT broker (Mosquitto) - started by this script with infra/mosquitto.conf
if ! port_open 127.0.0.1 1883; then
  if ! has mosquitto; then
    step "Installing Mosquitto"
    pm_install mosquitto || die "Install Mosquitto manually."
    # distro service would grab 1883 on localhost only -> we run our own config
    has systemctl && $SUDO systemctl disable --now mosquitto >/dev/null 2>&1 || true
    [ "$PM" = brew ] && brew services stop mosquitto >/dev/null 2>&1 || true
  fi
  mosquitto -c "$INFRA/mosquitto.conf" & PIDS+=($!)
  wait_port 127.0.0.1 1883 10 || die "Mosquitto did not start on 1883 (port busy?)."
fi
step "MQTT broker OK (1883 mqtt, 9001 websocket)"

# PostgreSQL - only managed here when DATABASE_URL points to this PC
if [[ "$DB_URL" =~ @(localhost|127\.0\.0\.1)[:/] ]]; then
  if ! port_open 127.0.0.1 5432; then
    if ! has psql; then
      step "Installing PostgreSQL"
      case "$PM" in apt) pm_install postgresql postgresql-contrib ;; brew) pm_install postgresql@16 ;; dnf) pm_install postgresql-server postgresql-contrib ;; *) pm_install postgresql ;; esac \
        || die "Install PostgreSQL manually."
    fi
    if has systemctl; then
      [ "$PM" = dnf ] && { $SUDO postgresql-setup --initdb >/dev/null 2>&1 || true; }
      $SUDO systemctl enable --now postgresql >/dev/null 2>&1 || true
    elif [ "$PM" = brew ]; then brew services start postgresql@16 >/dev/null 2>&1 || true; fi
    wait_port 127.0.0.1 5432 30 || die "PostgreSQL is not reachable on 5432."
    # make sure a 'postgres' superuser with the shared password exists
    if [ "$OS" = Darwin ]; then
      psql -d postgres -qc "DO \$\$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='postgres') THEN CREATE ROLE postgres SUPERUSER LOGIN; END IF; END \$\$; ALTER ROLE postgres PASSWORD '$PG_PASS';" || true
    else
      if [ -n "$SUDO" ]; then $SUDO -u postgres psql -qc "ALTER USER postgres PASSWORD '$PG_PASS';" 2>/dev/null || true
      else su postgres -c "psql -qc \"ALTER USER postgres PASSWORD '$PG_PASS';\"" 2>/dev/null || true; fi
    fi
  fi
  [[ "$DB_URL" =~ ^postgres(ql)?://([^:]+):([^@]*)@([^:/]+):?([0-9]*)/([^?]+) ]] || die "Cannot parse DATABASE_URL in Backend/.env"
  DB_USER="${BASH_REMATCH[2]}"; DB_PASS="${BASH_REMATCH[3]}"; DB_NAME="${BASH_REMATCH[6]}"
  export PGPASSWORD="$DB_PASS"
  P() { psql -U "$DB_USER" -h 127.0.0.1 "$@"; }
  P -d postgres -tAc "SELECT 1" >/dev/null 2>&1 || die "Cannot log in to PostgreSQL as '$DB_USER'. Fix DATABASE_URL in Backend/.env (default password: $PG_PASS)."
  [ -n "$(P -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'")" ] || { step "Creating database $DB_NAME"; P -d postgres -qc "CREATE DATABASE $DB_NAME ENCODING 'UTF8' TEMPLATE template0"; }
  if [ -z "$(P -d "$DB_NAME" -tAc "SELECT to_regclass('public.users')")" ]; then
    step "Building database schema from Database/sql ..."
    P -d postgres -qc "DO \$\$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='agri_app') THEN CREATE ROLE agri_app LOGIN PASSWORD 'AgriApp@SecurePass2025'; END IF; IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='agri_migration') THEN CREATE ROLE agri_migration LOGIN PASSWORD 'AgriMigration@SecurePass2025'; END IF; END \$\$;" >/dev/null
    for f in 01_extensions 02_enums 03_tables 04_indexes 05_views 06_triggers 07_sample_data 08_permissions 09_zones 10_refill_pump; do
      P -d "$DB_NAME" -v ON_ERROR_STOP=1 -q -f "$SQLDIR/$f.sql" >/dev/null || die "SQL step $f.sql failed (run it manually to see the error)."
    done
    step "Database ready (sample admin: admin_user, see Database/sql/07_sample_data.sql)"
  fi
  unset PGPASSWORD
else
  step "Remote DATABASE_URL detected - skipping local PostgreSQL."
fi

# ================================================================ 8. FRONTEND ENV
API_HOST="$HOST"; [ "$MODE" = local ] && API_HOST=localhost
cat > "$FRONTEND/.env.development" <<EOF
# Auto-generated by start.sh - do not edit.
VITE_API_URL=https://$API_HOST:8000
EOF
DISPLAY_HOST="$HOST"; [ "$MODE" = local ] && DISPLAY_HOST=localhost

# ================================================================ 9. LAUNCH
cleanup() {
  echo; step "Stopping..."
  trap - INT TERM EXIT
  kill $(jobs -p) ${PIDS[@]:-} 2>/dev/null || true
  wait 2>/dev/null || true
  exit 0
}
trap cleanup INT TERM EXIT

step "Daphne (HTTPS/WSS) on $BIND:8000"
(cd "$BACKEND" && exec "$PY" -m daphne -e "ssl:port=8000:interface=$BIND:privateKey=$KEY:certKey=$CERT" config.asgi:application) &
step "MQTT subscriber"
(cd "$BACKEND" && exec "$PY" manage.py mqtt_subscriber) &
step "HTTP->MQTT bridge (ESP-01 / AT 1.x) on $BIND:8081"
(cd "$BACKEND" && exec "$PY" manage.py http_bridge --bind "$BIND" --port 8081) &
(cd "$BACKEND" && sleep 4 && "$PY" manage.py publish_thresholds >/dev/null 2>&1 || true) &
step "Vite (HTTPS) on $BIND:5173"
(cd "$FRONTEND" && exec npm run dev -- --host "$BIND" --port 5173 --strictPort) &

URL="https://$DISPLAY_HOST:5173"
echo
echo "OK  Stack starting ($MODE mode)"
echo "    Frontend : $URL"
echo "    API      : https://$HOST:8000"
echo "    MQTT     : $HOST:1883  (websocket :9001)"
echo "    Bridge   : http://$HOST:8081/ingest  (devices without MQTT/TLS)"
if [ "$MODE" = lan ]; then
  echo "    Phone: to trust HTTPS, install the mkcert root CA ('mkcert -CAROOT' -> rootCA.pem) on the phone."
  echo "    ESP32: set MQTT_HOST to $HOST. Open ports 5173, 8000, 8081, 1883, 9001 in your firewall if needed."
fi
echo "    Ctrl-C stops everything."
echo
( sleep 4; if [ "$OS" = Darwin ]; then open "$URL"; else xdg-open "$URL"; fi ) >/dev/null 2>&1 &
wait
