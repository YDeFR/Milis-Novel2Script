@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion

:: Novel2Script One-Click Runner for Windows
:: Usage: run.bat input.txt [--update] [--verbose] [-o output_dir]

set "INPUT_FILE=%~1"

if "%INPUT_FILE%"=="" (
    echo Usage: run.bat ^<novel.txt^> [extra args]
    echo.
    echo Examples:
    echo   run.bat input.txt                    # Full conversion
    echo   run.bat input.txt --update           # Incremental mode
    echo   run.bat input.txt -o my_output\      # Custom output dir
    exit /b 1
)

:: Collect extra args
set "EXTRA_ARGS="
:parse_args
shift
if "%~1"=="" goto :done_parsing
set "EXTRA_ARGS=!EXTRA_ARGS! %~1"
goto :parse_args
:done_parsing

:: CD to script directory
cd /d "%~dp0"

echo ============================================
echo   Novel2Script
echo ============================================
echo.

:: Check input file
if not exist "%INPUT_FILE%" (
    echo [ERROR] File not found: %INPUT_FILE%
    pause
    exit /b 1
)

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
    echo [INFO] Installing dependencies...
    %PYTHON% -m pip install -e ".[dev]" -q
    if errorlevel 1 (
        echo [ERROR] Install failed. Run manually: pip install -e ".[dev]"
        pause
        exit /b 1
    )
    echo [OK] Dependencies installed
) else (
    echo [OK] novel2script already installed
)

:: Check API Key
set "HAS_KEY=0"
if not "%DEEPSEEK_API_KEY%"=="" set "HAS_KEY=1"
if not "%OPENAI_API_KEY%"=="" set "HAS_KEY=1"

echo !EXTRA_ARGS! | findstr /c:"--api-key" >nul 2>&1
if not errorlevel 1 set "HAS_KEY=1"

if "%HAS_KEY%"=="0" (
    if exist "config.yaml" (
        %PYTHON% -c "import yaml; cfg=yaml.safe_load(open('config.yaml','r',encoding='utf-8')); k=cfg.get('llm',{}).get('api_key',''); exit(0 if k else 1)" 2>nul
        if !errorlevel!==0 set "HAS_KEY=1"
    )
)

if "%HAS_KEY%"=="0" (
    echo.
    echo ============================================
    echo   No API Key found.
    echo   Set one of these env vars:
    echo     DEEPSEEK_API_KEY
    echo     OPENAI_API_KEY
    echo   Or use: run.bat input.txt --api-key YOUR_KEY
    echo ============================================
    echo.
    set /p "confirm=Continue anyway? (y/N): "
    if /i not "!confirm!"=="y" exit /b 1
)

:: Run pipeline
echo.
echo [INFO] Starting pipeline...
echo   Input: %INPUT_FILE%
echo.

%PYTHON% -m novel2script convert "%INPUT_FILE%" %EXTRA_ARGS%

set "EC=%errorlevel%"
echo.
if %EC%==0 (
    echo ============================================
    echo   Done!
    echo ============================================
) else (
    echo [ERROR] Pipeline failed (exit code: %EC%)
)
pause
exit /b %EC%
