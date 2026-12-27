@echo off
setlocal EnableExtensions
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" goto :not_installed

".venv\Scripts\python.exe" "tools\check_compat.py" --runtime-only >nul
if errorlevel 1 goto :wrong_version

".venv\Scripts\python.exe" -c "import streamlit, pandas, msoffcrypto" >nul 2>nul
if errorlevel 1 goto :not_installed

echo [SpendWise AI] Starting a local-only server...
".venv\Scripts\python.exe" "tools\launch.py"
if errorlevel 1 goto :failed
exit /b 0

:not_installed
echo [ERROR] The local environment is not ready.
echo Run install.bat first, then retry.
pause
exit /b 1

:wrong_version
echo [ERROR] This release requires 64-bit CPython 3.11-3.15.
echo See INSTALL.md and run install.bat after replacing the incompatible .venv manually.
pause
exit /b 1

:failed
echo.
echo [ERROR] SpendWise AI stopped with an error. Review the messages above.
echo The app only binds to 127.0.0.1 and does not stop processes using its selected port.
pause
exit /b 1

