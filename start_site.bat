@echo off
setlocal
cd /d "%~dp0"

set "DEBUG=true"
set "PYTHONUTF8=1"
set "PYTHON=.venv\Scripts\python.exe"

if not exist "%PYTHON%" (
  echo [ERROR] .venv not found at %~dp0.venv\Scripts\python.exe
  echo         Run: python -m venv .venv  then install requirements-backend.txt
  pause
  exit /b 1
)

echo [1/3] Prepare backend: create .env and run migrations...
"%PYTHON%" scripts\run_backend.py --prepare-only
if errorlevel 1 (
  echo [ERROR] Backend preparation failed. See the output above.
  pause
  exit /b 1
)

echo [2/3] Start backend on http://127.0.0.1:8000
start "backend-8000" cmd /k ""%PYTHON%" scripts\run_backend.py --host 127.0.0.1 --port 8000"

echo [3/3] Start frontend on http://127.0.0.1:5175
start "frontend-5175" cmd /k "cd /d ""%~dp0web"" && npm.cmd run dev -- --host 127.0.0.1"

echo.
echo Two windows opened. Keep them running.
echo Frontend  : http://127.0.0.1:5175/#/market
echo API docs  : http://127.0.0.1:8000/docs
echo Stop: press Ctrl+C in each window, or close it.
ping -n 4 127.0.0.1 >nul 2>&1
endlocal
