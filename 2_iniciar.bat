@echo off
cd /d "%~dp0"
echo Abre en el navegador: http://127.0.0.1:8000/docs
echo (deja esta ventana abierta; Ctrl+C para apagar)
start "" http://127.0.0.1:8000/docs
.venv\Scripts\python -m uvicorn app.main:app --port 8000
pause
