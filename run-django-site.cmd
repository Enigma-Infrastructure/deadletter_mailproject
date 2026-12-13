@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found in "%~dp0".
    echo Create it with:    py -3.13 -m venv .venv
    echo Then install deps: .venv\Scripts\python.exe -m pip install -r requirements.txt
    pause
    exit /b 1
)

".venv\Scripts\python.exe" manage.py runserver %*
pause
