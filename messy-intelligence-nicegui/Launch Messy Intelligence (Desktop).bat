@echo off
cd /d %~dp0
if not exist .venv (
    echo First run: creating virtual environment and installing packages...
    python -m venv .venv
    .venv\Scripts\pip install -r requirements.txt
)
.venv\Scripts\pip install -q -r requirements-native.txt
echo Starting Messy Intelligence (NiceGUI edition) as a desktop app...
.venv\Scripts\python main.py --native
pause
