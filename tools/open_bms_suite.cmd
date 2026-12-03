@echo off
setlocal
set "BMS_PYTHON=%LOCALAPPDATA%\Programs\Python\Python312"
if not exist "%BMS_PYTHON%\pythonw.exe" (
    echo Python 3.12 was not found under %BMS_PYTHON%.
    pause
    exit /b 1
)
start "" "%BMS_PYTHON%\pythonw.exe" "%~dp0bms_monitor.py" --suite
