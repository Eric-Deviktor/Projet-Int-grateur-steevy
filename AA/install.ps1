# =============================================================================
# AgriSmart AA — Automatic Installer
# =============================================================================
# Run this single command on any Windows PC on the LAN:
#
#   Option A — from GitHub (requires public repo):
#     irm https://raw.githubusercontent.com/Steevy-prog/Projet-Int-grateur/WebApp/AA/install.ps1 | iex
#
#   Option B — from the server network share (fully offline):
#     \\192.168.1.114\agrismart\install.ps1
#
# What it does:
#   1. Checks if Python is installed — installs it if not
#   2. Downloads / copies the AA folder
#   3. Installs Python dependencies
#   4. Adds the AA folder to the user PATH
#   5. Launches "agrismart config" to set credentials
# =============================================================================

$ErrorActionPreference = 'Stop'

$AA_DEST       = "$env:USERPROFILE\AgriSmart-AA"
$GITHUB_ZIP    = "https://github.com/Steevy-prog/Projet-Int-grateur/archive/refs/heads/WebApp.zip"
$PYTHON_MIN    = [Version]"3.10.0"

# ── Helpers ──────────────────────────────────────────────────────────────────

function Write-Step($msg) {
    Write-Host "`n[$msg]" -ForegroundColor Cyan
}

function Write-OK($msg) {
    Write-Host "  OK — $msg" -ForegroundColor Green
}

function Write-Warn($msg) {
    Write-Host "  WARN — $msg" -ForegroundColor Yellow
}

function Refresh-Path {
    $env:PATH = [System.Environment]::GetEnvironmentVariable("PATH","Machine") +
                ";" +
                [System.Environment]::GetEnvironmentVariable("PATH","User")
}

# ── Step 1: Python ────────────────────────────────────────────────────────────

Write-Step "1/4  Checking Python"

$pythonOk = $false
try {
    $ver = & python --version 2>&1
    if ($ver -match "Python (\d+\.\d+\.\d+)") {
        $installed = [Version]$Matches[1]
        if ($installed -ge $PYTHON_MIN) {
            Write-OK "Python $installed already installed."
            $pythonOk = $true
        } else {
            Write-Warn "Python $installed found but $PYTHON_MIN+ is required. Upgrading…"
        }
    }
} catch {}

if (-not $pythonOk) {
    Write-Host "  Python not found. Installing via winget…" -ForegroundColor Yellow

    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        winget install Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
        Refresh-Path
        Write-OK "Python installed via winget."
    } else {
        # Fallback: download installer from python.org
        Write-Host "  winget not available. Downloading Python installer…" -ForegroundColor Yellow
        $installer = "$env:TEMP\python-installer.exe"
        Invoke-WebRequest "https://www.python.org/ftp/python/3.12.3/python-3.12.3-amd64.exe" -OutFile $installer
        Start-Process $installer -ArgumentList "/quiet InstallAllUsers=0 PrependPath=1" -Wait
        Remove-Item $installer
        Refresh-Path
        Write-OK "Python installed from python.org."
    }
}

# Verify pip is available
$pip = Get-Command pip -ErrorAction SilentlyContinue
if (-not $pip) {
    python -m ensurepip --upgrade | Out-Null
    Refresh-Path
}

# ── Step 2: Download / copy AA folder ────────────────────────────────────────

Write-Step "2/4  Getting the AA folder"

if (Test-Path $AA_DEST) {
    Write-Warn "Folder already exists at $AA_DEST — updating files."
    Remove-Item $AA_DEST -Recurse -Force
}

# Try GitHub first, fall back to local network share
$downloaded = $false
try {
    Write-Host "  Downloading from GitHub…" -ForegroundColor Yellow
    $zipPath = "$env:TEMP\agrismart.zip"
    Invoke-WebRequest $GITHUB_ZIP -OutFile $zipPath -TimeoutSec 30
    Expand-Archive $zipPath -DestinationPath "$env:TEMP\agrismart-src" -Force

    # The ZIP extracts as Projet-Int-grateur-WebApp\AA\
    $extracted = Get-ChildItem "$env:TEMP\agrismart-src" -Directory | Select-Object -First 1
    Copy-Item "$($extracted.FullName)\AA" $AA_DEST -Recurse -Force

    Remove-Item $zipPath -Force
    Remove-Item "$env:TEMP\agrismart-src" -Recurse -Force
    $downloaded = $true
    Write-OK "AA folder downloaded from GitHub."
} catch {
    Write-Warn "GitHub unavailable ($_). Trying network share…"
}

if (-not $downloaded) {
    # Offline fallback — copy from the server network share
    $share = "\\192.168.1.114\agrismart\AA"
    if (Test-Path $share) {
        Copy-Item $share $AA_DEST -Recurse -Force
        Write-OK "AA folder copied from network share."
    } else {
        Write-Host "`n  ERROR: Could not reach GitHub or the network share ($share)." -ForegroundColor Red
        Write-Host "  Make sure you are connected to the LAN or have internet access." -ForegroundColor Red
        exit 1
    }
}

# ── Step 3: Install dependencies ─────────────────────────────────────────────

Write-Step "3/4  Installing Python dependencies"
pip install -r "$AA_DEST\requirements.txt" --quiet
Write-OK "Dependencies installed."

# ── Step 4: Add AA folder to user PATH ───────────────────────────────────────

Write-Step "4/4  Adding AgriSmart to PATH"

$currentPath = [Environment]::GetEnvironmentVariable("PATH", "User")
if ($currentPath -notlike "*$AA_DEST*") {
    [Environment]::SetEnvironmentVariable("PATH", "$currentPath;$AA_DEST", "User")
    Refresh-Path
    Write-OK "PATH updated. Close and reopen your terminal after setup."
} else {
    Write-OK "Already in PATH — nothing to change."
}

# ── Done ─────────────────────────────────────────────────────────────────────

Write-Host "`n" + ("=" * 60) -ForegroundColor Cyan
Write-Host "  Installation complete!" -ForegroundColor Green
Write-Host ("=" * 60) -ForegroundColor Cyan
Write-Host @"

  Next step — configure your credentials:

    agrismart config

  You will be asked for:
    - Server URL  (e.g. http://192.168.1.114:8000)
    - Your admin email
    - Your admin password

  After that, all commands are available:

    agrismart actuator list
    agrismart sensor latest --type temperature
    agrismart alert list --severity high

"@ -ForegroundColor White

# Offer to launch config wizard immediately
$answer = Read-Host "  Run 'agrismart config' now? (Y/n)"
if ($answer -eq '' -or $answer -match '^[Yy]') {
    & "$AA_DEST\agrismart.bat" config
}
