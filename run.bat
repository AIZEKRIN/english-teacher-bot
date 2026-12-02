@echo off
chcp 65001 >nul
title English Teacher Bot
cd /d "%~dp0"

if not exist ".env" (
  echo [ERROR] .env not found. Copy .env.example to .env and set BOT_TOKEN.
  pause
  exit /b 1
)

where python >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python is not available in PATH.
  pause
  exit /b 1
)

echo ===============================================
echo   English Teacher Bot - starting
echo ===============================================
echo.
python -m src.main
if errorlevel 1 (
  echo.
  echo [ERROR] Bot stopped with exit code %errorlevel%.
)
pause
