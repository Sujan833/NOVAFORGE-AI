@echo off
rem Starts NovaForge with the project's own Python environment (backend\.venv).
cd /d "%~dp0backend"
if not exist ".venv\Scripts\python.exe" (
  echo Creating backend\.venv ...
  py -3.13 -m venv .venv || py -3 -m venv .venv
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" app.py
