@echo off
rem Starts Factory Tantra with the system Python (no virtual environment needed). First run sets everything up.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 run_server.py %* & goto :done)
where python >nul 2>nul && (python run_server.py %* & goto :done)
echo Python 3.10 or newer was not found. Install Python 3.12 from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
:done
echo.
echo The server has stopped. Read any message above, then press a key to close this window.
pause >nul
