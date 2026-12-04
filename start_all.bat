@echo off
chcp 65001 >nul
title English Bot Launcher
cd /d "%~dp0"

echo ============================================
echo   English Teacher Bot — start_all
echo ============================================
echo.

REM ─── Защита от двойного запуска ───
REM Если бот уже слушает health-порт 8081 — не запускаем второй экземпляр.
netstat -ano | findstr /r "127\.0\.0\.1:8081.*LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [!] Бот уже запущен ^(порт 8081 занят^). Второй экземпляр не запускаем.
    pause
    exit /b 1
)

REM ─── 1. Прокси-мост tgwsapiproxy (отдельное окно) ───
REM Если мост уже слушает 8080 — пропускаем запуск.
netstat -ano | findstr /r "127\.0\.0\.1:8080.*LISTENING" >nul 2>&1
if %errorlevel%==0 (
    echo [1/2] Мост tgwsapiproxy уже запущен — используем существующий.
) else (
    echo [1/2] Запускаю мост tgwsapiproxy в отдельном окне...
    start "tgwsapiproxy bridge" cmd /k "chcp 65001 >nul & "%~dp0.venv\Scripts\tgwsapiproxy.exe" --worker-host small-sea-9447.vasek88abdukarimov.workers.dev"
    echo       Пауза 2 секунды на поднятие моста...
    timeout /t 2 /nobreak >nul
)

REM ─── 2. Бот (в этом окне) ───
echo [2/2] Запускаю бота...
echo       Остановка: Ctrl+C в этом окне; окно моста закройте вручную.
echo.
"%~dp0.venv\Scripts\python.exe" -m src.main

REM ─── Корректное завершение моста после остановки бота ───
echo.
echo Бот остановлен. Завершаю мост tgwsapiproxy...
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r "127\.0\.0\.1:8080.*LISTENING"') do (
    taskkill /pid %%p /t /f >nul 2>&1
)
echo Готово. Все процессы завершены.
pause