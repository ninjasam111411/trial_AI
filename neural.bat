@echo off
REM Neural in the terminal (Windows). Run start.bat once first.
cd /d "%~dp0"
set PYTHONUTF8=1
if not exist .venv\Scripts\python.exe (
  echo Open start.bat once first. It sets up Python for Neural.
  pause
  exit /b 1
)
.venv\Scripts\python neural_cli.py %*
if "%~1"=="" pause
exit /b
