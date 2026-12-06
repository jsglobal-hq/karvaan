@echo off
title Shop ERP - keep this window open
cd /d "%~dp0"
set PY=
python --version >nul 2>nul && set PY=python
if not defined PY py --version >nul 2>nul && set PY=py
if not defined PY goto nopy
start "" cmd /c "timeout /t 3 /nobreak >nul & start http://localhost:8000"
%PY% server.py
pause
exit /b
:nopy
echo.
echo Python is not installed on this computer.
echo The download page will open now. Install it, tick "Add Python to PATH", then double-click run.bat again.
start https://www.python.org/downloads/
pause
