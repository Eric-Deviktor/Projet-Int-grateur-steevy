# start.ps1 - one-command HTTPS launcher for the whole stack (Windows).
#
#   .\start.ps1                  -> this PC only   (https://localhost:5173)
#   .\start.ps1 lan              -> auto-detect LAN IP, reachable by phone / ESP32
#   .\start.ps1 192.168.1.42     -> explicit LAN IP
#
# First run installs everything that is missing (via winget): Python, Node.js,
# mkcert, Mosquitto (MQTT), Redis (portable), PostgreSQL; creates the venv,
# runs pip + npm install (incl. the "mqtt" npm package), generates the HTTPS
# certificate, creates Backend\.env, builds the database. Next runs are fast.
#
# If scripts are blocked:  Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
# (or just use start.bat, which bypasses it).

param([string]$Arg = "")

$ErrorActionPreference = "Stop"
$ROOT     = Split-Path -Parent $MyInvocation.MyCommand.Path
$BACKEND  = Join-Path $ROOT "Backend"
$FRONTEND = Join-Path $ROOT "Frontend\frontend"
$CERTS    = Join-Path $ROOT "certs"
$INFRA    = Join-Path $ROOT "infra"
$SQLDIR   = Join-Path $ROOT "Database\sql"
$PG_PASS  = "steevy"   # same superuser password as Database\sql\setup.sh

function Step($m) { Write-Host "-> $m" -ForegroundColor Cyan }
function Warn($m) { Write-Host "!  $m" -ForegroundColor Yellow }
function Die($m)  { Write-Host "X  $m" -ForegroundColor Red; exit 1 }
function Has($n)  { [bool](Get-Command $n -ErrorAction SilentlyContinue) }
function Update-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}
function Test-Port($h, $p) {
    try {
        $c = New-Object Net.Sockets.TcpClient
        $r = $c.BeginConnect($h, $p, $null, $null)
        $ok = $r.AsyncWaitHandle.WaitOne(500) -and $c.Connected
        $c.Close(); return $ok
    } catch { return $false }
}
function Wait-Port($h, $p, $sec) {
    for ($i = 0; $i -lt $sec; $i++) { if (Test-Port $h $p) { return $true }; Start-Sleep -Seconds 1 }
    return $false
}
function Test-Admin {
    ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Install-Winget($id, $override, $needsAdmin = $false) {
    if ($needsAdmin -and -not (Test-Admin)) {
        Die "Installing $id needs Administrator rights. Close this window, open PowerShell with 'Run as administrator', cd to the project and run start.bat again."
    }
    if (-not (Has winget)) { Die "winget not found. Install '$id' manually, then re-run." }
    Step "Installing $id (winget)..."
    $a = @("install", "-e", "--id", $id, "--accept-package-agreements", "--accept-source-agreements", "--silent")
    if ($override) { $a += @("--override", $override) }
    & winget @a
    if ($LASTEXITCODE -ne 0) { Die "winget failed to install $id (exit $LASTEXITCODE). Retry as Administrator." }
    Update-Path
}
function Find-Exe($name, $globs) {
    $c = Get-Command $name -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($g in $globs) {
        $f = Get-ChildItem $g -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
        if ($f) { return $f.FullName }
    }
    return $null
}
function Get-Hash($path) { (Get-FileHash $path -Algorithm SHA1).Hash }
function Set-EnvVar($file, $key, $val) {
    # Read AND write as UTF-8. Windows PowerShell's Get-Content defaults to the ANSI
    # code page, which re-encoded every accent on each run and made .env double in size.
    $t = [IO.File]::ReadAllText($file, [Text.Encoding]::UTF8)
    if ($t -match "(?m)^$key=") { $t = [regex]::Replace($t, "(?m)^$key=[^\r\n]*", "$key=$val") }
    else { $t = $t.TrimEnd() + "`r`n$key=$val`r`n" }
    [IO.File]::WriteAllText($file, $t, (New-Object Text.UTF8Encoding($false)))
}
function Get-EnvVar($file, $key) {
    $m = Select-String -Path $file -Pattern "^$key=(.*)$" | Select-Object -First 1
    if ($m) { return $m.Matches[0].Groups[1].Value.Trim() } else { return "" }
}

# ---------------------------------------------------------------- 1. HOST
switch ($Arg) {
    { $_ -eq "" -or $_ -eq "local" } { $HOST_IP = "127.0.0.1" }
    { $_ -eq "lan" -or $_ -eq "auto" } {
        $HOST_IP = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object { $_.IPAddress -notmatch '^(127\.|169\.254\.)' -and
                           $_.InterfaceAlias -notmatch 'Loopback|vEthernet|WSL|Hyper-V|VirtualBox|VMware' } |
            Select-Object -First 1 -ExpandProperty IPAddress
        if (-not $HOST_IP) { Die "Could not detect LAN IP. Pass it explicitly: .\start.ps1 192.168.1.42" }
    }
    default { $HOST_IP = $Arg }
}
if ($HOST_IP -eq "127.0.0.1" -or $HOST_IP -eq "localhost") { $MODE = "local"; $HOST_IP = "127.0.0.1"; $BIND = "127.0.0.1" }
else { $MODE = "lan"; $BIND = "0.0.0.0" }
Step "MODE=$MODE  HOST=$HOST_IP"

# ---------------------------------------------------------------- 2. TOOLS
Update-Path
if (-not (Has py) -and -not (Has python)) { Install-Winget "Python.Python.3.13" $null }
$PYBOOT = if (Has py) { "py" } else { "python" }

if (-not (Has npm)) { Install-Winget "OpenJS.NodeJS.LTS" $null }
if (-not (Has npm)) { Die "Node.js installed but not on PATH yet. Close this window, open a new one, run again." }

# ---------------------------------------------------------------- 3. PYTHON VENV + DEPS
$PY_VENV = $null
foreach ($v in @("$env:USERPROFILE\.venvs\agrismart", "$env:USERPROFILE\.virtualenvs\agrismart", (Join-Path $BACKEND "venv"))) {
    if (Test-Path (Join-Path $v "Scripts\python.exe")) { $PY_VENV = $v; break }
}
if (-not $PY_VENV) {
    $PY_VENV = Join-Path $BACKEND "venv"
    Step "Creating Python venv: $PY_VENV"
    if ($PYBOOT -eq "py") { & py -3 -m venv $PY_VENV } else { & python -m venv $PY_VENV }
    if ($LASTEXITCODE -ne 0) { Die "venv creation failed" }
}
$PY     = Join-Path $PY_VENV "Scripts\python.exe"
$DAPHNE = Join-Path $PY_VENV "Scripts\daphne.exe"
$reqFile = Join-Path $BACKEND "requirements.txt"
$reqMark = Join-Path $PY_VENV ".req_hash"
if ((-not (Test-Path $reqMark)) -or ((Get-Content $reqMark -Raw).Trim() -ne (Get-Hash $reqFile)) ) {
    Step "pip install -r requirements.txt (Django, Daphne+TLS, paho-mqtt, ...)"
    & $PY -m pip install --upgrade pip --quiet
    & $PY -m pip install -r $reqFile
    if ($LASTEXITCODE -ne 0) { Die "pip install failed" }
    Set-Content -Path $reqMark -Value (Get-Hash $reqFile)
}

# ---------------------------------------------------------------- 4. NPM DEPS (incl. mqtt)
$pkgFile = Join-Path $FRONTEND "package.json"
$pkgMark = Join-Path $FRONTEND "node_modules\.pkg_hash"
if ((-not (Test-Path $pkgMark)) -or ((Get-Content $pkgMark -Raw).Trim() -ne (Get-Hash $pkgFile))) {
    Step "npm install (react, vite, mqtt, ...)"
    Push-Location $FRONTEND
    & npm.cmd install --no-audit --no-fund
    $rc = $LASTEXITCODE
    Pop-Location
    if ($rc -ne 0) { Die "npm install failed" }
    Set-Content -Path $pkgMark -Value (Get-Hash $pkgFile)
}

# ---------------------------------------------------------------- 5. HTTPS CERTIFICATE
New-Item -ItemType Directory -Force $CERTS | Out-Null
$CERT = Join-Path $CERTS "cert.pem"
$KEY  = Join-Path $CERTS "key.pem"
$certNames = @("localhost", "127.0.0.1", "::1", "agrismart.local")
if ($HOST_IP -ne "127.0.0.1") { $certNames += $HOST_IP }
$certSig  = ($certNames -join ",")
$certMark = Join-Path $CERTS ".names"
if ((-not (Test-Path $CERT)) -or (-not (Test-Path $KEY)) -or (-not (Test-Path $certMark)) -or ((Get-Content $certMark -Raw).Trim() -ne $certSig)) {
    $mk = Find-Exe "mkcert" @("$env:LOCALAPPDATA\Microsoft\WinGet\Packages\FiloSottile.mkcert*\mkcert.exe")
    if (-not $mk) { Install-Winget "FiloSottile.mkcert" $null; $mk = Find-Exe "mkcert" @("$env:LOCALAPPDATA\Microsoft\WinGet\Packages\FiloSottile.mkcert*\mkcert.exe") }
    if ($mk) {
        Step "Generating trusted HTTPS certificate for: $certSig"
        & $mk -install
        & $mk -cert-file $CERT -key-file $KEY @certNames
        if ($LASTEXITCODE -ne 0) { Die "mkcert failed" }
    } elseif (Has openssl) {
        Warn "mkcert unavailable - using a self-signed cert (browser will warn once)."
        $san = ($certNames | ForEach-Object { if ($_ -match '^[0-9.:]+$') { "IP:$_" } else { "DNS:$_" } }) -join ","
        $ErrorActionPreference = "Continue"
        & openssl req -x509 -newkey rsa:2048 -nodes -days 825 -keyout $KEY -out $CERT -subj "/CN=agrismart" -addext "subjectAltName=$san" 2>$null
        $ErrorActionPreference = "Stop"
    } else { Die "Need mkcert or openssl to create the HTTPS certificate." }
    Set-Content -Path $certMark -Value $certSig
}
$env:SSL_CERT_FILE = $CERT
$env:SSL_KEY_FILE  = $KEY

# ---------------------------------------------------------------- 6. Backend\.env
$envPath = Join-Path $BACKEND ".env"
if (-not (Test-Path $envPath)) {
    Step "Creating Backend\.env"
    Copy-Item (Join-Path $BACKEND ".env.example") $envPath
    $sk = & $PY -c "import secrets;print(secrets.token_urlsafe(50))"
    $ak = & $PY -c "import secrets;print(secrets.token_urlsafe(24))"
    Set-EnvVar $envPath "SECRET_KEY" $sk
    Set-EnvVar $envPath "API_KEY_ESP32" $ak
    Warn "Set EMAIL_HOST_USER / EMAIL_HOST_PASSWORD in Backend\.env to enable alert e-mails."
}
Set-EnvVar $envPath "LAN_HOST" $HOST_IP
$dbUrl = Get-EnvVar $envPath "DATABASE_URL"

# ---------------------------------------------------------------- 7. SERVICES: Redis, MQTT, Postgres
$procs = @()

# Redis (Django Channels) - portable Redis 5 for Windows, no installer / no admin needed
if (-not (Test-Port "127.0.0.1" 6379)) {
    $redisDir = Join-Path $INFRA "redis"
    $redisExe = Join-Path $redisDir "redis-server.exe"
    if (-not (Test-Path $redisExe)) {
        Step "Downloading portable Redis 5.0.14 ..."
        New-Item -ItemType Directory -Force $redisDir | Out-Null
        $zip = Join-Path $env:TEMP "redis-win.zip"
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/tporadowski/redis/releases/download/v5.0.14.1/Redis-x64-5.0.14.1.zip" -OutFile $zip
        Expand-Archive -Path $zip -DestinationPath $redisDir -Force
        Remove-Item $zip -ErrorAction SilentlyContinue
    }
    if (-not (Test-Path $redisExe)) { Die "Redis download failed. Download Redis-x64-5.0.14.1.zip from github.com/tporadowski/redis and unzip it into infraedis." }
    $procs += Start-Process -FilePath $redisExe -ArgumentList "--port", "6379", "--save", "`"`"" -WorkingDirectory $redisDir -PassThru -NoNewWindow
    if (-not (Wait-Port "127.0.0.1" 6379 15)) { Die "Redis is not reachable on 6379." }
}
Step "Redis OK (6379)"

# MQTT broker (Mosquitto) - started by this script with infra\mosquitto.conf
if (-not (Test-Port "127.0.0.1" 1883)) {
    $mq = Find-Exe "mosquitto" @("C:\Program Files\mosquitto\mosquitto.exe", "C:\Program Files (x86)\mosquitto\mosquitto.exe")
    if (-not $mq) { Install-Winget "EclipseFoundation.Mosquitto" $null $true; $mq = Find-Exe "mosquitto" @("C:\Program Files\mosquitto\mosquitto.exe") }
    if (-not $mq) { Die "Mosquitto not found after install." }
    $svc = Get-Service -Name "mosquitto" -ErrorAction SilentlyContinue
    if ($svc -and $svc.Status -eq "Running") { Warn "Mosquitto service already running but port 1883 unreachable - check its config." }
    $procs += Start-Process -FilePath $mq -ArgumentList "-c", "`"$INFRA\mosquitto.conf`"" -PassThru -NoNewWindow
    if (-not (Wait-Port "127.0.0.1" 1883 10)) { Die "Mosquitto did not start on 1883." }
}
Step "MQTT broker OK (1883 mqtt, 9001 websocket)"

# PostgreSQL - only managed here when DATABASE_URL points to this PC
$isLocalDb = $dbUrl -match '@(localhost|127\.0\.0\.1)[:/]'
$PSQL = Find-Exe "psql" @("C:\Program Files\PostgreSQL\*\bin\psql.exe")
if ($isLocalDb) {
    if (-not (Test-Port "127.0.0.1" 5432)) {
        if (-not $PSQL) {
            Install-Winget "PostgreSQL.PostgreSQL.16" "--mode unattended --unattendedmodeui none --superpassword $PG_PASS" $true
            $PSQL = Find-Exe "psql" @("C:\Program Files\PostgreSQL\*\bin\psql.exe")
        }
        if (-not (Wait-Port "127.0.0.1" 5432 30)) { Die "PostgreSQL is not reachable on 5432 (start its Windows service)." }
    }
    if (-not $PSQL) { Die "psql.exe not found; install PostgreSQL client tools." }
    if (-not ($dbUrl -match '^postgres(ql)?://([^:]+):([^@]*)@([^:/]+):?(\d*)/([^?]+)')) { Die "Cannot parse DATABASE_URL in Backend\.env" }
    $dbUser = $Matches[2]; $dbPass = $Matches[3]; $dbName = $Matches[6]
    $env:PGPASSWORD = $dbPass
    $q = { param($db, $sql) (& $PSQL -U $dbUser -h 127.0.0.1 -d $db -tAc $sql) }
    $exists = (& $q "postgres" "SELECT 1 FROM pg_database WHERE datname='$dbName'")
    if ($LASTEXITCODE -ne 0) { Die "Cannot log in to PostgreSQL as '$dbUser'. Fix the password in Backend\.env DATABASE_URL (default: $PG_PASS)." }
    if (-not $exists) {
        Step "Creating database $dbName"
        & $PSQL -U $dbUser -h 127.0.0.1 -d postgres -c "CREATE DATABASE $dbName ENCODING 'UTF8' TEMPLATE template0" | Out-Null
    }
    $hasTables = (& $q $dbName "SELECT to_regclass('public.users')")
    if (-not $hasTables) {
        Step "Building database schema from Database\sql ..."
        & $PSQL -U $dbUser -h 127.0.0.1 -d postgres -v ON_ERROR_STOP=0 -c "DO `$`$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='agri_app') THEN CREATE ROLE agri_app LOGIN PASSWORD 'AgriApp@SecurePass2025'; END IF; IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='agri_migration') THEN CREATE ROLE agri_migration LOGIN PASSWORD 'AgriMigration@SecurePass2025'; END IF; END `$`$;" | Out-Null
        foreach ($f in "01_extensions","02_enums","03_tables","04_indexes","05_views","06_triggers","07_sample_data","08_permissions","09_zones","10_refill_pump") {
            & $PSQL -U $dbUser -h 127.0.0.1 -d $dbName -v ON_ERROR_STOP=1 -q -f (Join-Path $SQLDIR "$f.sql") | Out-Null
            if ($LASTEXITCODE -ne 0) { Die "SQL step $f.sql failed (run it manually to see the error)." }
        }
        Step "Database ready (sample admin: admin_user, see Database\sql\07_sample_data.sql)"
    }
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
} else {
    Step "Remote DATABASE_URL detected - skipping local PostgreSQL."
}

# ---------------------------------------------------------------- 8. FRONTEND ENV
$API_HOST = if ($MODE -eq "local") { "localhost" } else { $HOST_IP }
$feEnv = Join-Path $FRONTEND ".env.development"
"# Auto-generated by start.ps1 - do not edit.`r`nVITE_API_URL=https://${API_HOST}:8000`r`n" | Set-Content -Path $feEnv -NoNewline
$DISPLAY_HOST = if ($MODE -eq "local") { "localhost" } else { $HOST_IP }

# ---------------------------------------------------------------- 9. LAN firewall (best effort)
if ($MODE -eq "lan") {
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($admin) {
        if (-not (Get-NetFirewallRule -DisplayName "AgriSmart" -ErrorAction SilentlyContinue)) {
            New-NetFirewallRule -DisplayName "AgriSmart" -Direction Inbound -Protocol TCP -LocalPort 5173,8000,8081,1883,9001 -Action Allow | Out-Null
            Step "Firewall rule added (5173, 8000, 8081, 1883, 9001)"
        }
    } else { Warn "Phones/ESP32 blocked? Run once as Administrator to open ports 5173, 8000, 8081, 1883, 9001." }
}

# ---------------------------------------------------------------- 10. LAUNCH
Push-Location $BACKEND
$tlsPath = { param($p) ($p -replace '\\', '/') -replace ':', '\:' }
$endpoint = "ssl:port=8000:interface=${BIND}:privateKey=$(& $tlsPath $KEY):certKey=$(& $tlsPath $CERT)"
Step "Daphne (HTTPS/WSS) on ${BIND}:8000"
$procs += Start-Process -FilePath $PY -ArgumentList "-m", "daphne", "-e", "`"$endpoint`"", "config.asgi:application" -WorkingDirectory $BACKEND -PassThru -NoNewWindow
Step "MQTT subscriber"
$procs += Start-Process -FilePath $PY -ArgumentList "manage.py", "mqtt_subscriber" -WorkingDirectory $BACKEND -PassThru -NoNewWindow
Step "HTTP->MQTT bridge (ESP-01 / AT 1.x) on ${BIND}:8081"
$procs += Start-Process -FilePath $PY -ArgumentList "manage.py", "http_bridge", "--bind", $BIND, "--port", "8081" -WorkingDirectory $BACKEND -PassThru -NoNewWindow
Pop-Location

Start-Job -ScriptBlock {
    param($py, $cwd)
    Start-Sleep -Seconds 4
    Push-Location $cwd; & $py manage.py publish_thresholds 2>&1 | Out-Null; Pop-Location
} -ArgumentList $PY, $BACKEND | Out-Null

Step "Vite (HTTPS) on ${BIND}:5173"
$procs += Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev", "--", "--host", $BIND, "--port", "5173", "--strictPort" -WorkingDirectory $FRONTEND -PassThru -NoNewWindow

$URL = "https://${DISPLAY_HOST}:5173"
Write-Host ""
Write-Host "OK  Stack starting ($MODE mode)" -ForegroundColor Green
Write-Host "    Frontend : $URL"
Write-Host "    API      : https://${HOST_IP}:8000"
Write-Host "    MQTT     : ${HOST_IP}:1883  (websocket :9001)"
Write-Host "    Bridge   : http://${HOST_IP}:8081/ingest  (devices without MQTT/TLS)"
if ($MODE -eq "lan") {
    Write-Host "    Phone: install the mkcert root CA to trust HTTPS -> run 'mkcert -CAROOT', copy rootCA.pem to the phone and install it." -ForegroundColor Yellow
    Write-Host "    ESP32: set MQTT_HOST to $HOST_IP" -ForegroundColor Yellow
}
Write-Host "    Ctrl-C stops everything."
Write-Host ""
Start-Job -ScriptBlock { param($u) Start-Sleep -Seconds 4; Start-Process $u } -ArgumentList $URL | Out-Null

try {
    while ($true) {
        Start-Sleep -Seconds 1
        if (-not ($procs | Where-Object { $_ -and -not $_.HasExited })) { break }
    }
} finally {
    Write-Host "`n-> Stopping..." -ForegroundColor Yellow
    foreach ($p in $procs) {
        if ($p -and -not $p.HasExited) {
            & taskkill /PID $p.Id /T /F 2>&1 | Out-Null   # /T also kills node/vite children
        }
    }
    Get-Job | Stop-Job -ErrorAction SilentlyContinue
    Get-Job | Remove-Job -ErrorAction SilentlyContinue
}
