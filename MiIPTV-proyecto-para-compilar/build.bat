@echo off
chcp 65001 >nul
cd /d "%~dp0"
set PY=py -3
%PY% --version >nul 2>&1 || set PY=python
%PY% --version >nul 2>&1 || (echo No se encuentra Python. Instalalo desde python.org & goto error)

echo [1/3] Preparando entorno...
if not exist .venv\Scripts\python.exe %PY% -m venv .venv || goto error

echo [2/3] Instalando componentes (puede tardar)...
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto error

echo [3/3] Creando el programa...
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --onedir --name MiIPTV main.py || goto error

echo.
echo LISTO. Tu programa esta en dist\MiIPTV\MiIPTV.exe
explorer dist\MiIPTV
pause
exit /b 0

:error
echo.
echo Algo ha fallado. Haz una foto o copia el texto de arriba.
pause
exit /b 1
