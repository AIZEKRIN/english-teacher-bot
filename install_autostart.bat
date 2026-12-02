@echo off
chcp 65001 >nul
title Установка автозапуска English Teacher Bot

echo ═══════════════════════════════════════════════════════
echo    🔧 Установка автозапуска при входе в Windows
echo ═══════════════════════════════════════════════════════
echo.

set "BOT_DIR=C:\english-bot-v2"
set "SHORTCUT_NAME=English Teacher Bot.lnk"
set "STARTUP_DIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"

echo 📁 Проект: %BOT_DIR%
echo 📁 Startup: %STARTUP_DIR%
echo.

REM ─── Создаём ярлык через PowerShell ───
powershell -NoProfile -Command ^
  "$ws = New-Object -ComObject WScript.Shell; " ^
  "$sc = $ws.CreateShortcut('%STARTUP_DIR%\%SHORTCUT_NAME%'); " ^
  "$sc.TargetPath = '%BOT_DIR%\run.bat'; " ^
  "$sc.WorkingDirectory = '%BOT_DIR%'; " ^
  "$sc.WindowStyle = 7; " ^
  "$sc.Description = 'English Teacher Bot autostart'; " ^
  "$sc.Save()"

if %errorlevel%==0 (
    echo ✅ Ярлык создан в папке «Автозагрузка».
) else (
    echo ❌ Не удалось создать ярлык.
    pause
    exit /b 1
)

echo.
echo ═══════════════════════════════════════════════════════
echo    Готово! Бот будет запускаться при входе в Windows.
echo ═══════════════════════════════════════════════════════
echo.
echo ℹ️  Чтобы отключить автозапуск — удали ярлык:
echo    %STARTUP_DIR%\%SHORTCUT_NAME%
echo.
echo ℹ️  Или запусти uninstall_autostart.bat (лежит рядом).
echo.
pause