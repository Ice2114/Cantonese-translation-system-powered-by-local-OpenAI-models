@echo off
cd /d "%~dp0"
title Whisper Translator Launcher

echo ========================================================
echo Starting Whisper Server (RTX 4060 GPU Mode)...
echo Please do not close this window.
echo ========================================================
echo.

taskkill /f /im python.exe >nul 2>&1

start "Whisper Server Process" cmd /k ""%~dp0python\python.exe" "%~dp0server.py""

echo Waiting for Whisper model to load into GPU memory...

set WAIT=0
:WAITLOOP
timeout /t 3 /nobreak > nul
set /a WAIT+=3

curl -s -o nul http://127.0.0.1:5000/health
if %errorlevel%==0 (
    echo.
    echo [SUCCESS] Server is ready! (Total time: %WAIT%s)
    goto SERVER_READY
)

echo Still loading GPU model... (%WAIT%s)
if %WAIT% LSS 300 goto WAITLOOP

echo [ERROR] Startup timeout. Check the "Whisper Server Process" CMD window.
goto END

:SERVER_READY
timeout /t 1 /nobreak > nul
start http://127.0.0.1:5000
echo System is running at http://127.0.0.1:5000

:END
pause