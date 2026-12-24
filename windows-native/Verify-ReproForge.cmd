@echo off
rem Double-click to run the complete OFFLINE verification in your normal Windows session and save a timestamped report.
rem No Gemini request is made (the launcher clears the key). Docker Desktop should be running for the sandbox tests;
rem if it is not, those tests are reported as SKIPPED (never as passed). Nothing is uploaded anywhere.
setlocal
cd /d "%~dp0"
for /f %%t in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd-HHmmss"') do set "TS=%%t"
set "OUT=verification\reports\%TS%"
mkdir "%OUT%" >nul 2>&1
echo ReproForge offline verification %TS% > "%OUT%\environment.txt"
ver >> "%OUT%\environment.txt"
echo --- docker version >> "%OUT%\environment.txt"
docker version --format "client {{.Client.Version}} / server {{.Server.Version}} {{.Server.Os}}" >> "%OUT%\environment.txt" 2>&1
echo --- sandbox image >> "%OUT%\environment.txt"
docker image inspect reproforge-sandbox:latest --format "{{.Id}} user={{.Config.User}}" >> "%OUT%\environment.txt" 2>&1
set "JUNIT=%CD:\=/%/%OUT:\=/%/junit.xml"
set "PYTEST_ADDOPTS=--junitxml="%JUNIT%" -rA"
echo Running the full offline test suite (about 5-10 minutes). Output: %OUT%
call Start-ReproForge.cmd --test > "%OUT%\pytest-output.txt" 2>&1
set "RC=%ERRORLEVEL%"
set "PYTEST_ADDOPTS="
if exist "%OUT%\junit.xml" (
  py -3.13 -I -S -B verification\summarize_junit.py "%OUT%\junit.xml" > "%OUT%\SUMMARY.txt" 2>&1
) else (
  echo No JUnit file was produced. See pytest-output.txt > "%OUT%\SUMMARY.txt"
)
echo pytest exit code %RC% >> "%OUT%\SUMMARY.txt"
type "%OUT%\SUMMARY.txt"
echo.
echo Report folder: %CD%\%OUT%
pause
endlocal
