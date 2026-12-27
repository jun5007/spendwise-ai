@echo off
setlocal EnableExtensions
cd /d "%~dp0"

echo [SpendWise AI] Windows installation for 64-bit CPython 3.11-3.15
echo This creates a local .venv only. Administrator rights are not required.
echo Selection priority: SPENDWISE_PYTHON, Python Launcher 3.15 to 3.11, PATH, active Conda, Conda environment list.

set "SW_PYTHON="
set "SW_PY_ARGS="

if defined SPENDWISE_PYTHON (
  call :try_python "%SPENDWISE_PYTHON%"
  if defined SW_PYTHON echo [INFO] Using SPENDWISE_PYTHON after runtime validation.
)

if defined SW_PYTHON goto :python_found
where py >nul 2>nul
if not errorlevel 1 (
  for %%V in (15 14 13 12 11) do if not defined SW_PYTHON call :try_launcher %%V
)

if not defined SW_PYTHON (
  for /f "delims=" %%P in ('where python 2^>nul') do if not defined SW_PYTHON call :try_python "%%P"
)

if not defined SW_PYTHON if defined CONDA_PREFIX call :try_python "%CONDA_PREFIX%\python.exe"

if not defined SW_PYTHON (
  where conda >nul 2>nul
  if not errorlevel 1 call :try_conda_envs
)

if not defined SW_PYTHON goto :python_missing

:python_found
"%SW_PYTHON%" %SW_PY_ARGS% "tools\check_compat.py" --runtime-only
if errorlevel 1 goto :python_missing
if /i "%SPENDWISE_TEST_DISCOVERY_ONLY%"=="1" exit /b 0

if exist ".venv\Scripts\python.exe" goto :check_existing
if exist ".venv" goto :broken_venv

echo [1/5] Creating .venv with the selected Python...
"%SW_PYTHON%" %SW_PY_ARGS% -m venv ".venv"
if errorlevel 1 goto :failed
goto :install_packages

:check_existing
echo [1/5] Reusing an existing supported .venv...
".venv\Scripts\python.exe" "tools\check_compat.py" --runtime-only
if errorlevel 1 goto :wrong_venv

:install_packages
echo [2/5] Installing version-selected dependencies from requirements.txt...
echo Internet access may be required. pip errors will remain visible below.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r "requirements.txt"
if not errorlevel 1 goto :packages_installed
echo.
echo [WARNING] The first package installation attempt failed.
echo A file lock such as WinError 32 can be temporary. Waiting 3 seconds and retrying once without the pip cache...
timeout /t 3 /nobreak >nul
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-cache-dir -r "requirements.txt"
if errorlevel 1 goto :install_failed

:packages_installed
echo [3/5] Checking installed dependency consistency...
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto :failed

echo [4/5] Running runtime, import, and deterministic calculation checks...
".venv\Scripts\python.exe" "tools\check_compat.py"
if errorlevel 1 goto :failed

echo [5/5] Checking synthetic demo data...
if not exist "data\samples\sample_kakao_bank.xlsx" (
  ".venv\Scripts\python.exe" "scripts\generate_samples.py"
  if errorlevel 1 goto :failed
)

echo.
echo [SUCCESS] Installation completed in this folder only.
echo Run: run.bat
exit /b 0

:python_missing
echo.
echo [ERROR] A supported 64-bit CPython 3.11-3.15 runtime was not found.
echo Checked SPENDWISE_PYTHON, Python Launcher 3.15-3.11, PATH, active Conda, and Conda environment list.
echo Install a supported CPython version from https://www.python.org/downloads/ or set SPENDWISE_PYTHON.
echo See INSTALL.md for details.
pause
exit /b 1

:broken_venv
echo.
echo [ERROR] A .venv folder exists but .venv\Scripts\python.exe is missing.
echo Rename the incomplete environment manually, then retry. No files were deleted.
pause
exit /b 1

:wrong_venv
echo.
echo [ERROR] The existing .venv is not 64-bit CPython 3.11-3.15.
echo Rename it manually and run install.bat again. No environment was deleted.
pause
exit /b 1

:failed
echo.
echo [ERROR] Installation or compatibility verification failed. Review the messages above.
echo Check internet access, package wheel availability, free disk space, and INSTALL.md.
pause
exit /b 1

:install_failed
echo.
echo [ERROR] Dependency installation failed after one limited retry.
echo If the output contains WinError 32, close Python, Streamlit, editor test runners, and File Explorer previews using this folder, then retry.
echo Do not disable antivirus protection and administrator rights are not required.
echo No existing environment or user data was deleted.
pause
exit /b 1

:try_launcher
if defined SW_PYTHON exit /b 0
py -3.%~1 -c "import platform,struct,sys; raise SystemExit(0 if platform.python_implementation()=='CPython' and struct.calcsize('P')==8 and sys.version_info[0]==3 and sys.version_info[1] in (11,12,13,14,15) else 1)" >nul 2>nul
if errorlevel 1 exit /b 1
set "SW_PYTHON=py"
set "SW_PY_ARGS=-3.%~1"
exit /b 0

:try_python
if defined SW_PYTHON exit /b 0
if "%~1"=="" exit /b 1
if not exist "%~1" exit /b 1
set "SW_CANDIDATE=%~f1"
if /i not "%SW_CANDIDATE:\Microsoft\WindowsApps\python.exe=%"=="%SW_CANDIDATE%" exit /b 1
"%~1" -c "import platform,struct,sys; raise SystemExit(0 if platform.python_implementation()=='CPython' and struct.calcsize('P')==8 and sys.version_info[0]==3 and sys.version_info[1] in (11,12,13,14,15) else 1)" >nul 2>nul
if errorlevel 1 exit /b 1
set "SW_PYTHON=%~1"
set "SW_PY_ARGS="
exit /b 0

:try_conda_envs
echo [INFO] Checking Python 3.11-3.15 executables reported by Conda...
set "SW_CONDA_RUN_ID="
for /f "delims=" %%G in ('powershell.exe -NoProfile -Command "[guid]::NewGuid().ToString('N')"') do set "SW_CONDA_RUN_ID=%%G"
if not defined SW_CONDA_RUN_ID set "SW_CONDA_RUN_ID=%RANDOM%_%RANDOM%_%RANDOM%_%RANDOM%"
set "SW_CONDA_JSON=%TEMP%\SpendWise_AI_conda_%SW_CONDA_RUN_ID%.json"
set "SW_CONDA_PATHS=%TEMP%\SpendWise_AI_conda_paths_%SW_CONDA_RUN_ID%.txt"
set "SW_CONDA_DIAG=%TEMP%\SpendWise_AI_conda_diag_%SW_CONDA_RUN_ID%.txt"

call conda env list --json >"%SW_CONDA_JSON%" 2>"%SW_CONDA_DIAG%"
if errorlevel 1 goto :conda_scan_failed

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "tools\select_conda_python.ps1" -JsonPath "%SW_CONDA_JSON%" >"%SW_CONDA_PATHS%" 2>>"%SW_CONDA_DIAG%"
if errorlevel 1 goto :conda_scan_failed

for /f "usebackq delims=" %%P in ("%SW_CONDA_PATHS%") do if not defined SW_PYTHON call :try_python "%%P"
if not defined SW_PYTHON echo [INFO] Conda did not report a supported 64-bit CPython 3.11-3.15 environment.
goto :conda_scan_cleanup

:conda_scan_failed
echo [WARNING] Conda environment discovery failed. Diagnostic output follows:
if exist "%SW_CONDA_DIAG%" type "%SW_CONDA_DIAG%"
echo [WARNING] Continuing without changing PATH, the registry, or Conda settings.

:conda_scan_cleanup
if exist "%SW_CONDA_JSON%" erase /q "%SW_CONDA_JSON%"
if exist "%SW_CONDA_PATHS%" erase /q "%SW_CONDA_PATHS%"
if exist "%SW_CONDA_DIAG%" erase /q "%SW_CONDA_DIAG%"
set "SW_CONDA_JSON="
set "SW_CONDA_PATHS="
set "SW_CONDA_DIAG="
set "SW_CONDA_RUN_ID="
exit /b 0

