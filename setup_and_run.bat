@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating .venv...
    py -3.14 -m venv .venv
    if errorlevel 1 exit /b 1
)

echo [2/3] Installing dependencies...
".venv\Scripts\python.exe" -m pip install --upgrade pip
if errorlevel 1 exit /b 1
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 exit /b 1

echo [3/3] Running tests...
".venv\Scripts\python.exe" -m pytest -q
if errorlevel 1 (
    echo Tests failed. Bot will not be started.
    exit /b 1
)

echo Starting English Teacher Bot...
".venv\Scripts\python.exe" -m src.main
