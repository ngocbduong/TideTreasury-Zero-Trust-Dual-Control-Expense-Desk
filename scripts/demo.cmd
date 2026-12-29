@echo off
rem Starts the demo: backend on port 8000 and UI on port 5174. Close both windows to stop it.
rem   demo.cmd         identity switcher, no sign-in
rem The invoice agent uses the local models when get_local_models.cmd has installed them, otherwise a rule-based stand-in.
rem   demo.cmd login   real sign-in with TideCloak (needs Docker Desktop and setup.py, see README)
cd /d "%~dp0.."
if not exist backend\.venv\Scripts\python.exe (
  echo Create backend\.venv and install backend\requirements.txt first.
  pause
  exit /b 1
)
set AGENT_MODE=baseline
where ollama >nul 2>nul && ollama list 2>nul | findstr /b "nuextract3-text" >nul && set AGENT_MODE=local
echo Invoice agent: %AGENT_MODE%
set TIDETREASURY_DB=demo.db
if /i "%~1"=="login" (
  set AUTH_MODE=tidecloak
  set TIDETREASURY_DB=demo-login.db
  docker compose --profile tidecloak up -d tidecloak
  if errorlevel 1 (
    echo Start Docker Desktop first.
    pause
    exit /b 1
  )
)
set PYTHONPATH=.
start "TideTreasury API" /d backend cmd /k .venv\Scripts\python -m uvicorn app.adapters.http_api:app --port 8000
npm run dev -- --open
