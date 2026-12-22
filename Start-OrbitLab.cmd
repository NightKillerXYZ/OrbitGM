@echo off
setlocal
cd /d "%~dp0"
set "ORBITLAB_V3=1"
set "ORBITLAB_LOCAL_BETA=1"
set "ORBITLAB_MINISTRAL_CANARY=0"
set "ORBITLAB_DEMO_MODE=true"
set "ORBITLAB_RUN_DIR=%LOCALAPPDATA%\OrbitLab-Beta\runs"
set "PYTHONUTF8=1"
if not defined GMAT_PATH if exist "%~dp0tools\gmat\bin\GmatConsole.exe" set "GMAT_PATH=%~dp0tools\gmat\bin\GmatConsole.exe"
if not defined GMAT_PATH (
  echo Set GMAT_PATH to the absolute path of GMAT R2026a bin\GmatConsole.exe.
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo First run: py -m venv .venv and .venv\Scripts\python.exe -m pip install -r requirements.txt
  exit /b 1
)
".venv\Scripts\python.exe" -B scripts\desktop_app.py --demo
if errorlevel 1 pause
endlocal
