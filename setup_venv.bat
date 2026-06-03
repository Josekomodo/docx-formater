@echo off
REM Crea el entorno virtual e instala dependencias (Windows)

set VENV_DIR=.venv

echo Creando entorno virtual en "%VENV_DIR%"...
python -m venv %VENV_DIR%

echo Activando entorno e instalando dependencias...
call %VENV_DIR%\Scripts\activate.bat
pip install --upgrade pip
pip install -r requirements.txt

echo.
echo Listo. Para ejecutar el programa:
echo   .venv\Scripts\activate
echo   python organizar_docx.py
