@echo off
echo ===================================================
echo   Starting AI Video Interviewer Server...
echo ===================================================
cd /d "%~dp0"

if exist "..\venv\Scripts\python.exe" (
    "..\venv\Scripts\python.exe" app.py
) else if exist "venv\Scripts\python.exe" (
    "venv\Scripts\python.exe" app.py
) else (
    python app.py
)
pause
