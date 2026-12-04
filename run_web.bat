@echo off
setlocal
cd /d "%~dp0"
title Annual Fee Recurring Engine - Web
echo ==================================================
echo   Annual Fee Recurring Engine  -  WEB (Flask)
echo ==================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo Python was not found on PATH.
  echo Install Python 3.10 or newer, then run this file again.
  pause
  exit /b 1
)

python -c "import flask" >nul 2>&1
if errorlevel 1 (
  echo First run: installing dependencies, this takes a few minutes...
  python -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Dependency install failed. Read the message above.
    pause
    exit /b 1
  )
  echo.
)

start "" "http://127.0.0.1:8780/login.html"
python web.py
echo.
echo Server stopped.
pause
