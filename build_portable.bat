@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

set "VENV_PYTHON=.venv\Scripts\python.exe"
set "NO_PAUSE=0"
if /i "%~1"=="--no-pause" set "NO_PAUSE=1"

echo =============================================
echo Antigravity Browser Manager - Portable Build
echo =============================================

where py >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python Launcher ^(py^) not found.
  echo Install Python 3.11 or newer and enable the Python Launcher.
  goto :failed
)

if not exist "%VENV_PYTHON%" (
  echo [INFO] Creating virtual environment...
  py -3 -m venv .venv
  if errorlevel 1 goto :failed
)

if not exist "%VENV_PYTHON%" (
  echo [ERROR] Virtual environment Python was not created.
  goto :failed
)

echo [INFO] Checking Python version...
"%VENV_PYTHON%" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
  echo [ERROR] Python 3.11 or newer is required.
  echo Delete the .venv folder and run this script again after installing Python 3.11+.
  goto :failed
)
"%VENV_PYTHON%" --version

echo.
echo [1/4] Installing build dependencies...
"%VENV_PYTHON%" -m pip install --upgrade pip
if errorlevel 1 goto :failed
"%VENV_PYTHON%" -m pip install -r requirements-dev.txt
if errorlevel 1 goto :failed

echo.
echo [2/4] Running unit tests...
"%VENV_PYTHON%" -m unittest discover -s tests -v
if errorlevel 1 goto :failed

echo.
echo [3/4] Building portable EXE...
"%VENV_PYTHON%" -m PyInstaller --noconfirm --clean AntigravityBrowserManager.spec
if errorlevel 1 goto :failed

echo.
echo [4/4] Verifying build output...
if not exist "dist\AntigravityBrowserManager.exe" (
  echo [ERROR] EXE file was not created.
  goto :failed
)

for %%F in ("dist\AntigravityBrowserManager.exe") do echo [SUCCESS] %%~fF ^(%%~zF bytes^)
echo.
echo Chrome must be installed separately.
if "%NO_PAUSE%"=="0" pause
exit /b 0

:failed
echo.
echo [ERROR] Build or tests failed. Review the output above.
if "%NO_PAUSE%"=="0" pause
exit /b 1
