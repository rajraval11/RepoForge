@echo off
rem ReproForge AI - start the backend and frontend, then open the browser.
rem   Start-ReproForge.cmd           start offline
rem   Start-ReproForge.cmd --gemini  start online with free-tier confirmation
rem   Start-ReproForge.cmd --check   only check prerequisites, start nothing
setlocal
cd /d "%~dp0"
set "CHECK_ONLY="
set "RF_PROVIDER=offline"
set "RF_MODE="
if not "%~2"=="" goto usage
if /i "%~1"=="--check" set "CHECK_ONLY=1"
if /i "%~1"=="--gemini" (
  set "RF_PROVIDER=gemini"
  set "RF_MODE=--gemini"
)
if not "%~1"=="" if not defined CHECK_ONLY if not defined RF_MODE goto usage
if defined RF_MODE if not "%RF_FREE_TIER_CONFIRMED%"=="1" (
  echo Online runs send paper content to Google Gemini and use API quota.
  echo This launcher cannot verify the billing tier. No billing settings will change.
  choice /C YN /M "Have you confirmed this API key belongs to a free-tier project"
  if errorlevel 2 goto declined
  if not errorlevel 1 goto declined
  set "RF_FREE_TIER_CONFIRMED=1"
)
echo ReproForge AI - checking prerequisites
echo.

rem 1. Node.js for the frontend
where node >nul 2>&1
if errorlevel 1 (
  echo [X] Node.js was not found. Install Node.js 24 LTS from https://nodejs.org and run this file again.
  goto fail
)
for /f "delims=" %%v in ('node --version') do echo [OK] Node.js %%v

rem 2. Python 3.13 and the pinned backend packages (offline provider)
call windows-native\Start-ReproForge.cmd --check >"%TEMP%\rf-check.txt" 2>&1
if errorlevel 1 (
  type "%TEMP%\rf-check.txt"
  echo [X] The backend environment is not ready. Follow "Clean installation" in windows-native\README.md.
  goto fail
)
for /f "delims=" %%v in ('type "%TEMP%\rf-check.txt"') do echo [OK] Backend: %%v
del "%TEMP%\rf-check.txt" >nul 2>&1
cd /d "%~dp0"

rem 3. Docker Desktop (generated code runs ONLY inside the sandbox; there is no host fallback)
docker version --format "{{.Server.Version}}" >nul 2>&1
if errorlevel 1 (
  if defined CHECK_ONLY (
    echo [!] Docker engine is not running. Start Docker Desktop before starting a run.
  ) else (
    echo [..] Docker engine is not running. Starting Docker Desktop, this can take a minute...
    if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
    powershell -NoProfile -Command "for($i=0;$i -lt 40;$i++){ docker version --format '{{.Server.Version}}' 2>$null | Out-Null; if($LASTEXITCODE -eq 0){exit 0}; Start-Sleep 3 }; exit 1"
    if errorlevel 1 echo [!] Docker is still not ready. The app opens, but runs stay disabled until Docker Desktop is running.
  )
)
docker version --format "{{.Server.Version}}" >nul 2>&1
if not errorlevel 1 (
  echo [OK] Docker engine is running
  docker image inspect reproforge-sandbox:latest >nul 2>&1
  if errorlevel 1 (
    echo [!] The sandbox image reproforge-sandbox:latest is missing.
    if defined CHECK_ONLY (
      echo     Build it with: docker build -t reproforge-sandbox:latest windows-native\backend\sandbox
    ) else (
      choice /m "Build it now (needs internet, a few minutes)"
      if not errorlevel 2 docker build -t reproforge-sandbox:latest windows-native\backend\sandbox
    )
  ) else (
    echo [OK] Sandbox image reproforge-sandbox:latest
  )
)

rem 4. Frontend dependencies
if not exist "frontend\node_modules\.bin\vite.cmd" (
  if defined CHECK_ONLY (
    echo [!] Frontend dependencies are not installed. Run: cd frontend ^& npm ci --ignore-scripts
  ) else (
    echo [..] Installing frontend dependencies with npm ci...
    pushd frontend
    call npm.cmd ci --ignore-scripts
    if errorlevel 1 (popd & echo [X] npm ci failed. Check your internet connection. & goto fail)
    popd
  )
) else (
  echo [OK] Frontend dependencies
)

rem 5. Ports
for %%p in (8000 5173) do (
  powershell -NoProfile -Command "if(Get-NetTCPConnection -LocalPort %%p -State Listen -ErrorAction SilentlyContinue){exit 1}" >nul 2>&1
  if errorlevel 1 (
    echo [X] Port %%p is already in use. Close the program or earlier ReproForge window that uses it.
    goto fail
  )
)
echo [OK] Ports 8000 and 5173 are free
echo.
if defined CHECK_ONLY (
  echo Prerequisite check finished. Nothing was started.
  exit /b 0
)

echo Starting the %RF_PROVIDER% backend and the frontend in two windows.
start "ReproForge backend" /d "%~dp0windows-native" cmd /k "Start-ReproForge.cmd %RF_MODE%"
start "ReproForge frontend" /d "%~dp0frontend" cmd /k "Start-Frontend.cmd"
rem Uvicorn binds IPv4 127.0.0.1 while Windows resolves "localhost" to IPv6 first; Vite binds "localhost" (::1).
rem Check each on the address it really listens on, otherwise a short timeout never sees the backend as ready.
powershell -NoProfile -Command "for($i=0;$i -lt 90;$i++){ try{ $health=Invoke-RestMethod http://127.0.0.1:8000/api/v1/health -TimeoutSec 3; if($health.llm_provider -ne $env:RF_PROVIDER -or ($env:RF_PROVIDER -eq 'gemini' -and -not $health.gemini_configured)){exit 2}; $b=$true }catch{ $b=$false }; try{ Invoke-WebRequest http://localhost:5173 -UseBasicParsing -TimeoutSec 3 | Out-Null; $f=$true }catch{ $f=$false }; if($b -and $f){exit 0}; Start-Sleep 1 }; exit 1"
if errorlevel 2 (
  echo [X] The backend did not confirm the requested %RF_PROVIDER% configuration. Check the backend window.
  goto fail
)
if errorlevel 1 (
  echo [X] The services did not become ready in 90 seconds. Read the two new windows for errors.
  goto fail
)
echo.
echo ReproForge is running. Opening http://localhost:5173
start "" "http://localhost:5173"
echo Stop it by closing the two ReproForge windows (or press Ctrl+C in each).
endlocal
exit /b 0

:declined
echo Gemini startup cancelled. No services started.
exit /b 2

:usage
echo Usage: Start-ReproForge.cmd [--check ^| --gemini]
exit /b 2

:fail
echo.
echo Startup stopped. See README.md ("Troubleshooting") for help.
if not defined CHECK_ONLY pause
endlocal
exit /b 1
