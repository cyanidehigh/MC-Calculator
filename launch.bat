@echo off
setlocal
cd /d "%~dp0"

for %%P in ("py" "py -3.10" "python" "py -3.11" "py -3.12" "py -3.13" "py -3.14") do (
  %%~P -c "import sys; assert sys.version_info >= (3,10); from PySide6.QtWidgets import QApplication" >nul 2>nul
  if not errorlevel 1 (
    set "runner=%%~P"
    goto run
  )
)
echo MCCalculator requires Python 3.10 or newer and PySide6 Essentials.
echo Install the dependency using: py -m pip install -r requirements.txt
pause
exit /b 1

:run
%runner% desktop_app.py
if not errorlevel 1 exit /b 0
pause
exit /b 1
