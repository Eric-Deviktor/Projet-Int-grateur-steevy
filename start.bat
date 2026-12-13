@echo off
REM start.bat — thin wrapper around start.ps1 so cmd / double-click users work.
REM Usage:
REM   start.bat              (PC only)
REM   start.bat local        (PC only)
REM   start.bat lan          (auto-detect LAN IP)
REM   start.bat 192.168.1.42 (explicit IP)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
