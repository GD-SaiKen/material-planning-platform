@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python not found.
  echo Install Python 3.8+ and enable "Add Python to PATH", then run this again.
  echo.
  pause
  exit /b 1
)

python app\main.py
if errorlevel 1 (
  echo.
  echo [ERROR] The service exited. See the message above.
  pause
)
endlocal
