@echo off
cd /d "%~dp0"
.venv\Scripts\python -m pytest -v
echo.
.venv\Scripts\python scripts\evaluar_ia.py
pause
