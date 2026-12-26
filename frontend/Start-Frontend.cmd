@echo off
setlocal
cd /d "%~dp0"
if not exist "node_modules\.bin\vite.cmd" (
  echo Install Node.js 24 and run npm.cmd ci --ignore-scripts from the frontend directory first.
  pause
  exit /b 1
)
echo Open http://localhost:5173 once Vite is ready. Keep this window open.
call npm.cmd run dev
if errorlevel 1 (
  echo Startup failed. Check Node.js and port 5173.
  pause
  exit /b 1
)
