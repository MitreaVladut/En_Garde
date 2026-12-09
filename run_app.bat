@echo off
title En Garde Gear - Django Server
cd /d "%~dp0"

echo ============================================================
echo   En Garde Gear - Starting Online Store Server
echo   URL: http://127.0.0.1:8000
echo   Admin Portal: http://127.0.0.1:8000/manage/
echo ============================================================
echo.

".venv\Scripts\python.exe" manage.py migrate --noinput
start "" cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8000"
".venv\Scripts\python.exe" manage.py runserver

echo.
pause
