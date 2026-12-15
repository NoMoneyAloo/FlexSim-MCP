@echo off
setlocal DisableDelayedExpansion
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo Run install.bat first. 1>&2
    exit /b 1
)
"%~dp0.venv\Scripts\python.exe" -X utf8 "%~dp0run.py" doctor
exit /b %errorlevel%
