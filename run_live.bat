@echo off
setlocal
cd /d "%~dp0"
title Annual Fee Recurring Engine - LIVE
where python >nul 2>&1
if errorlevel 1 (
  echo Python was not found on PATH.
  pause
  exit /b 1
)

python -c "import streamlit" >nul 2>&1
if errorlevel 1 (
  echo First run: installing dependencies, this takes a few minutes...
  python -m pip install -r requirements-streamlit.txt
  if errorlevel 1 (
    echo Dependency install failed.
    pause
    exit /b 1
  )
)

python serve_live.py
echo.
pause
