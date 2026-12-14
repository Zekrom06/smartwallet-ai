@echo off
cd /d "%~dp0"
python -m venv .venv || goto error
.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install -r requirements.txt || goto error
.venv\Scripts\python configurar.py || goto error
.venv\Scripts\python scripts\datos_demo.py || goto error
echo.
echo LISTO. Ahora abre 2_iniciar.bat
pause
exit /b
:error
echo.
echo HUBO UN ERROR. Toma una foto de esta ventana.
pause
