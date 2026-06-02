@echo off
setlocal
set ROOT=%~dp0..
set VENV=%ROOT%\.venv

echo ===================================================
echo  TRELLIS 3D Generator - Clean virtual environment
echo ===================================================
echo.

if exist "%VENV%" (
    echo [INFO] Deleting virtual environment at %VENV%...
    rmdir /s /q "%VENV%"
    if errorlevel 1 (
        echo [FAIL] Failed to delete %VENV%. Please make sure no terminal or process is using it.
        exit /b 1
    )
    echo [OK] Virtual environment deleted successfully.
) else (
    echo [INFO] No virtual environment found at %VENV% to delete.
)

echo.
echo ===================================================
echo  Clean complete!
echo ===================================================
