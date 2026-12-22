@echo off
REM Double-click to start Neural on Windows. Needs internet only the first time.
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo First run: setting things up, this takes a few minutes...
  python -m venv .venv
)
.venv\Scripts\python -c "import flask, torch, tokenizers, spellchecker, requests, pptx" >nul 2>&1
if errorlevel 1 (
  echo Installing what Neural needs, this can take a few minutes...
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
)
.venv\Scripts\python launcher.py
if errorlevel 1 pause
exit /b
