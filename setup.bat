@echo off
setlocal
cd /d "%~dp0"

echo ==========================================
echo English Bot v2 - setup
echo ==========================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Failed to create .venv
        pause
        exit /b 1
    )
) else (
    echo [1/4] Virtual environment already exists.
)

echo [2/4] Activating virtual environment...
call ".venv\Scripts\activate.bat"
if errorlevel 1 (
    echo ERROR: Failed to activate .venv
    pause
    exit /b 1
)

echo [3/4] Installing dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m pip install -e ".[dev]"
if errorlevel 1 (
    echo.
    echo ERROR: Dependency installation failed.
    pause
    exit /b 1
)

if not exist ".env" (
    echo [4/4] Creating .env from .env.example...
    copy /Y ".env.example" ".env" >nul
) else (
    echo [4/4] .env already exists - keeping it unchanged.
)

echo.
echo ==========================================
echo Setup complete.
echo Next: edit .env, then run:
echo     python doctor.py
echo ==========================================
pause
