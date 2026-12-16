@echo off
cd /d "%~dp0"
where uvw >nul 2>nul
if not errorlevel 1 (
  start "" uvw run --no-project --python ">=3.11" overlay.pyw
  exit /b
)
where pyw >nul 2>nul
if not errorlevel 1 (
  start "" pyw -3 overlay.pyw
  exit /b
)
echo Python was not found. Install it from https://www.python.org/downloads/ and try again.
pause
