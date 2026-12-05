@echo off
chcp 65001 >nul
rem Автотесты ShopBot на Windows
setlocal
cd /d "%~dp0.."
where py >nul 2>nul && (set PY=py -3) || (set PY=python)
if not exist .venv\Scripts\python.exe %PY% -m venv .venv
.venv\Scripts\python -m pip install -q -r backend\requirements-dev.txt
cd backend
..\.venv\Scripts\python -m pytest -q %*
pause
