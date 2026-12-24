@echo off
setlocal
cd /d "%~dp0"
set "MODE="
if /i "%~1"=="--check" set "MODE=--check"
if /i "%~1"=="--smoke" set "MODE=--smoke"
if /i "%~1"=="--test" set "MODE=--test"
if /i "%~1"=="--gemini" set "MODE=--gemini"
if not "%~1"=="" if not defined MODE exit /b 2
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -I -B run_windows.py %MODE%
  goto done
)
py -3.13 -I -S -B -c "import sys;sys.exit(sys.version_info[:2] != (3,13))" >nul 2>&1
if not errorlevel 1 (
  py -3.13 -I -S -B run_windows.py %MODE%
  goto done
)
python -I -S -B -c "import sys;sys.exit(sys.version_info[:2] != (3,13))" >nul 2>&1
if not errorlevel 1 (
  python -I -S -B run_windows.py %MODE%
  goto done
)
rem Optional existing x64 CPython distribution on this PC. No MySQL service is used.
set "BUNDLED=%ProgramFiles%\MySQL\MySQL Workbench 8.0 CE\swb\shell"
if exist "%BUNDLED%\lib\Python3.13\python.exe" (
  echo Using the bundled Windows Python 3.13 interpreter in isolation.
  set "PATH=%BUNDLED%\bin;%PATH%"
  "%BUNDLED%\lib\Python3.13\python.exe" -I -S -B run_windows.py %MODE%
  goto done
)
echo Windows Python 3.13 is required. See README.md for the standard setup.
pause
exit /b 1
:done
if errorlevel 1 (
  echo Startup failed. See README.md for diagnostics.
  if not defined MODE pause
  exit /b 1
)
endlocal
