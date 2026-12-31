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
rem No pipe here: this command may start Ollama in the background, which would keep the pipe open forever
where ollama >nul 2>nul && ollama show nuextract3-text >nul 2>nul && set AGENT_MODE=local
echo Invoice agent: %AGENT_MODE%
if "%AGENT_MODE%"=="local" echo The models load in the background. The first scan can take two minutes; e-invoices work at once.
set TIDETREASURY_DB=demo.db
set AUTH_MODE=demo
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
start "TideTreasury API" /d backend cmd /k .venv\Scripts\python -m uvicorn app.main:app --port 8000
echo Waiting for the backend...
curl -s -o nul --retry 60 --retry-delay 1 --retry-connrefused http://127.0.0.1:8000/api/health
if errorlevel 1 (
  echo The backend did not start. See the "TideTreasury API" window.
  pause
  exit /b 1
)
npm run dev -- --open
