@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo =============================================
echo Antigravity Browser Manager - Portable Build
echo =============================================

where py >nul 2>nul
if errorlevel 1 (
  echo [ERROR] Python Launcher (py) not found. Install Python 3.11+.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv
  if errorlevel 1 goto :failed
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto :failed
pip install -r requirements-dev.txt
if errorlevel 1 goto :failed
python -m unittest discover -s tests -v
if errorlevel 1 goto :failed
pyinstaller --noconfirm --clean AntigravityBrowserManager.spec
if errorlevel 1 goto :failed

echo.
echo [SUCCESS] dist\AntigravityBrowserManager.exe
echo Chrome must be installed separately.
pause
exit /b 0

:failed
echo.
echo [ERROR] Build failed. Review the output above.
pause
exit /b 1
