@echo off
set "PY=%~dp0..\poe2brain\.venv\Scripts\pythonw.exe"
if not exist "%PY%" (
  echo poe2brain was not found next to this folder. See "Set up" in README.md.
  pause
  exit /b 1
)
start "" "%PY%" "%~dp0overlay.pyw"
