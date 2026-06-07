@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

:: Novel2Script Web UI Launcher for Windows
:: Usage: run_web.bat [--host 0.0.0.0] [--port 8080] [--tasks-dir tasks]

:: CD to script directory
cd /d "%~dp0"

echo ============================================
echo   Novel2Script Web Interface
echo ============================================
echo.

:: Find Python
set "PYTHON="
where python >nul 2>&1
if !errorlevel!==0 set "PYTHON=python"
if "%PYTHON%"=="" (
    where python3 >nul 2>&1
    if !errorlevel!==0 set "PYTHON=python3"
)
if "%PYTHON%"=="" (
    where py >nul 2>&1
    if !errorlevel!==0 set "PYTHON=py"
)
if "%PYTHON%"=="" (
    echo [ERROR] Python 3.10+ not found
    echo         Download: https://www.python.org/downloads/
    pause
    exit /b 1
)

%PYTHON% --version 2>&1
echo.

:: Check / install dependencies
echo [INFO] Checking dependencies...
%PYTHON% -c "import novel2script" 2>nul
if errorlevel 1 (
    echo [INFO] Installing dependencies (including web extras)...
    %PYTHON% -m pip install -e ".[web]" -q
    if errorlevel 1 (
        echo [ERROR] Install failed. Run manually: pip install -e ".[web]"
        pause
        exit /b 1
    )
    echo [OK] Dependencies installed
) else (
    echo [OK] novel2script already installed
)

:: Check web-specific deps
%PYTHON% -c "import fastapi, uvicorn" 2>nul
if errorlevel 1 (
    echo [INFO] Installing web dependencies...
    %PYTHON% -m pip install -e ".[web]" -q
    if errorlevel 1 (
        echo [ERROR] Web deps install failed. Run: pip install -e ".[web]"
        pause
        exit /b 1
    )
    echo [OK] Web dependencies installed
)

:: Collect extra args (pass through to novel2script web)
set "EXTRA_ARGS="
:parse_args
if "%~1"=="" goto :done_parsing
set "EXTRA_ARGS=!EXTRA_ARGS! %~1"
shift
goto :parse_args
:done_parsing

:: Resolve default host:port
set "HOST=127.0.0.1"
set "PORT=8000"

echo !EXTRA_ARGS! | findstr /c:"--host" >nul 2>&1
if errorlevel 1 if "!EXTRA_ARGS!"=="" set "EXTRA_ARGS=--host 127.0.0.1 --port 8000"

echo.
echo [INFO] Starting web server...
echo.
echo   Open in browser: http://%HOST%:%PORT%
echo   Press Ctrl+C to stop
echo.

%PYTHON% -m novel2script web !EXTRA_ARGS!

pause
