@echo off
rem Start the ScooterRebalancing dashboard on this computer.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Creating a virtual environment in .venv ...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo Python 3.11+ was not found. Install it from https://www.python.org/downloads/ and run this file again.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
echo Starting... then open http://localhost:8501 in your browser
".venv\Scripts\python.exe" -m streamlit run app.py --server.headless true --server.address 127.0.0.1 --server.port 8501
pause
