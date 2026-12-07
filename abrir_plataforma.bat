@echo off
REM Abre el Barometro en este computador.
REM Doble clic en este archivo. Para cerrarlo, cierre esta ventana negra.

cd /d "%~dp0"
set PYTHON=%USERPROFILE%\entornos\barometro\Scripts\python.exe

if not exist "%PYTHON%" (
  echo No se encontro el entorno de Python del proyecto en:
  echo %PYTHON%
  pause
  exit /b 1
)

REM Modo desarrollo: panel del equipo con base local y usuarios de prueba
set BAROMETRO_DESARROLLO=1

start "" http://127.0.0.1:8000
"%PYTHON%" -m shiny run app.py --port 8000 --reload
pause
