@echo off
title Saki AI Launcher
cd /d "%~dp0"

if "%~1"=="--console" goto CONSOLE_LAUNCH
if "%~1"=="--app" goto DESKTOP_APP

if exist venv\Scripts\pythonw.exe (
    if exist "%~dp0launch_saki_silent.vbs" (
        wscript.exe //B //Nologo "%~dp0launch_saki_silent.vbs"
        exit /b 0
    )
    start "" /B "venv\Scripts\pythonw.exe" "%~dp0start_saki.py" --monitor %*
    exit /b 0
)

if exist venv\Scripts\python.exe (
    venv\Scripts\python.exe "%~dp0start_saki.py" --monitor %*
    exit /b %ERRORLEVEL%
)

python "%~dp0start_saki.py" %*
exit /b %ERRORLEVEL%

:DESKTOP_APP
if exist venv\Scripts\pythonw.exe (
    start "" /B "venv\Scripts\pythonw.exe" "%~dp0start_saki_desktop.py" --gui
    exit /b 0
)
venv\Scripts\python.exe "%~dp0start_saki_desktop.py"
exit /b %ERRORLEVEL%

:CONSOLE_LAUNCH
if exist venv\Scripts\python.exe (
    venv\Scripts\python.exe "%~dp0start_saki.py" --console
) else (
    python "%~dp0start_saki.py" --console
)
