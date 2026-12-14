@echo off
cd /d %~dp0
if not exist .venv (
    echo First run: creating virtual environment and installing packages...
    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
)
echo Starting Messy Intelligence (NiceGUI edition) on http://localhost:8505
.venv\Scripts\python main.py
pause
