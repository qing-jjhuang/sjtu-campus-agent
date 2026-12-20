@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -X utf8 run_agent.py --open
) else (
  python -X utf8 run_agent.py --open
)
if errorlevel 1 pause
