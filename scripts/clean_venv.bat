@echo off
setlocal
set ROOT=%~dp0..

echo ===================================================
echo  TRELLIS 3D Generator - Clean Installation
echo ===================================================
echo.
echo This will remove all files and folders created by install.bat:
echo   - Python virtual environment (.venv)
echo   - Cloned TRELLIS repo (trellis_src)
echo   - Downloaded Redis (redis)
echo   - Frontend build and dependencies (frontend\node_modules, frontend\dist)
echo   - Database (trellis.db)
echo   - Runtime directories (outputs, inputs, model_cache, logs)
echo.
set CONFIRM=Y
set /p CONFIRM="Are you sure you want to clean everything? [Y/N] (default Y): "
if /i not "%CONFIRM%"=="Y" (
    echo [INFO] Clean cancelled.
    exit /b 0
)

echo.
:: 1. Virtual Environment
if exist "%ROOT%\.venv" (
    echo [INFO] Removing .venv...
    rmdir /s /q "%ROOT%\.venv"
    if not exist "%ROOT%\.venv" (echo [OK] Removed .venv) else (echo [WARN] Could not completely remove .venv)
) else (
    echo [SKIP] .venv not found
)

:: 2. TRELLIS repository
if exist "%ROOT%\trellis_src" (
    echo [INFO] Removing trellis_src...
    rmdir /s /q "%ROOT%\trellis_src"
    if not exist "%ROOT%\trellis_src" (echo [OK] Removed trellis_src) else (echo [WARN] Could not completely remove trellis_src)
) else (
    echo [SKIP] trellis_src not found
)

:: 3. Local Redis
if exist "%ROOT%\redis" (
    echo [INFO] Removing local redis folder...
    rmdir /s /q "%ROOT%\redis"
    if not exist "%ROOT%\redis" (echo [OK] Removed redis) else (echo [WARN] Could not completely remove redis)
) else (
    echo [SKIP] local redis folder not found
)

:: 4. Frontend node_modules ^& dist
if exist "%ROOT%\frontend\node_modules" (
    echo [INFO] Removing frontend\node_modules...
    rmdir /s /q "%ROOT%\frontend\node_modules"
    if not exist "%ROOT%\frontend\node_modules" (echo [OK] Removed frontend\node_modules) else (echo [WARN] Could not completely remove frontend\node_modules)
) else (
    echo [SKIP] frontend\node_modules not found
)

if exist "%ROOT%\frontend\dist" (
    echo [INFO] Removing frontend\dist...
    rmdir /s /q "%ROOT%\frontend\dist"
    if not exist "%ROOT%\frontend\dist" (echo [OK] Removed frontend\dist) else (echo [WARN] Could not completely remove frontend\dist)
) else (
    echo [SKIP] frontend\dist not found
)

:: 5. Database file
if exist "%ROOT%\trellis.db" (
    echo [INFO] Removing trellis.db...
    del /f /q "%ROOT%\trellis.db"
    if not exist "%ROOT%\trellis.db" (echo [OK] Removed trellis.db) else (echo [WARN] Could not completely remove trellis.db)
) else (
    echo [SKIP] trellis.db not found
)

:: 6. Runtime directories
for %%D in (outputs inputs model_cache logs) do (
    if exist "%ROOT%\%%D" (
        echo [INFO] Removing %%D...
        rmdir /s /q "%ROOT%\%%D"
        if not exist "%ROOT%\%%D" (echo [OK] Removed %%D) else (echo [WARN] Could not completely remove %%D)
    ) else (
        echo [SKIP] %%D not found
    )
)

echo.
echo ===================================================
echo  Clean complete!
echo ===================================================
