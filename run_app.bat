@echo off
setlocal
cd /d "%~dp0"
title Annual Fee Recurring Engine - LOCAL
echo ==================================================
echo   Annual Fee Recurring Engine  -  LOCAL MODE
echo ==================================================
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo Python was not found on PATH.
  echo Install Python 3.10 or newer, then run this file again.
  echo.
  pause
  exit /b 1
)

python -c "import streamlit" >nul 2>&1
if errorlevel 1 (
  echo First run: installing dependencies, this takes a few minutes...
  python -m pip install -r requirements-streamlit.txt
  if errorlevel 1 (
    echo.
    echo Dependency install failed. Read the message above.
    pause
    exit /b 1
  )
  echo.
)

echo   Address : http://localhost:8501
echo   Sign in : reco / reco@123   or admin / rfc@2025   or create your own account
echo   Stop    : press Ctrl+C in this window
echo.
start "" "http://localhost:8501"
python -m streamlit run app.py --server.port=8501 --server.address=localhost
echo.
echo Server stopped.
pause
