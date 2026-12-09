@echo off
title En Garde Gear - Automated Pytest Suite (A12)
cd /d "%~dp0"

echo ============================================================
echo   En Garde Gear - Running Automated Tests (Requirement A12)
echo ============================================================
echo.

".venv\Scripts\python.exe" -m pytest -v

echo.
pause
