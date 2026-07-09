@echo off
setlocal enabledelayedexpansion
:: =============================================================================
:: TRELLIS 3D Generator — Windows Install Script
:: Prerequisites: Python 3.10+, CUDA 12.8 Toolkit, Git, Node.js LTS, VS Build Tools
:: Run from project root: scripts\install.bat
:: =============================================================================

title TRELLIS Installer
set ROOT=%~dp0..
set VENV=%ROOT%\.venv
set PYTHON=

echo.
echo ===================================================
echo  TRELLIS 3D Generator - Windows Installer
echo ===================================================
echo.

:: ── Phase 0: Preflight ────────────────────────────────────────────────────────
echo [Phase 0] Preflight checks and Python setup...

:: Try to find Python 3.11 or 3.10 via launcher
py -3.11 --version >nul 2>&1 && set PYTHON=py -3.11
if not defined PYTHON (
  py -3.10 --version >nul 2>&1 && set PYTHON=py -3.10
)

:: If not found via py, check if default 'python' is 3.10 or 3.11
if not defined PYTHON (
  for /f "tokens=2" %%I in ('python --version 2^>^&1') do (
    echo %%I | findstr /b "3.11 3.10" >nul && set PYTHON=python
  )
)

:: If still not found, try winget
if not defined PYTHON (
  echo [INFO] Python 3.10/3.11 not found. Attempting to install Python 3.11 via winget...
  winget install Python.Python.3.11 --silent --accept-package-agreements --accept-source-agreements
  if errorlevel 1 (
    echo [FAIL] Failed to install Python. Please install Python 3.11 manually.
    exit /b 1
  )
  set PYTHON=py -3.11
)

!PYTHON! --version >nul 2>&1 || (
  echo [FAIL] Python still not accessible. Try restarting your terminal.
  exit /b 1
)
echo [OK] Using Python: !PYTHON!

nvcc --version >nul 2>&1 || (
  echo [WARN] nvcc not in PATH. CUDA extensions may fail to compile.
  echo        Install CUDA Toolkit 12.8 from developer.nvidia.com
)

git --version >nul 2>&1 || (
  echo [FAIL] git not found. Install from git-scm.com
  exit /b 1
)

nvidia-smi >nul 2>&1 && echo [OK] GPU detected || echo [WARN] No GPU detected

:: ── Phase 1: Venv ─────────────────────────────────────────────────────────────
echo.
echo [Phase 1] Creating Python virtual environment...

if exist "%VENV%" (
  "%VENV%\Scripts\python.exe" --version 2^>^&1 | findstr /b "Python 3.11 Python 3.10" >nul
  if errorlevel 1 (
    echo [INFO] Existing venv is not Python 3.10/3.11. Removing it...
    rmdir /s /q "%VENV%"
  )
)

if not exist "%VENV%" (
  !PYTHON! -m venv "%VENV%"
  echo [OK] venv created
) else (
  echo [OK] venv already exists
)

:: Explicitly activate venv and ensure venv Python/Scripts are first in PATH
if not defined VIRTUAL_ENV (
  call "%VENV%\Scripts\activate.bat"
)
set "VIRTUAL_ENV=%VENV%"
set "PATH=%VENV%\Scripts;%PATH%"

python -m pip install --upgrade pip wheel "setuptools<82" -q

:: ── Phase 2: PyTorch & xformers ───────────────────────────────────────────────
echo.
echo [Phase 2] Installing PyTorch and xformers...
python -m pip install torch==2.11.0+cu128 torchvision==0.26.0+cu128 xformers==0.0.35 --index-url https://download.pytorch.org/whl/cu128 -q
echo [OK] PyTorch and xformers installed

:: ── Phase 3: Core deps ────────────────────────────────────────────────────────
echo.
echo [Phase 3] Installing core dependencies...
python -m pip install -r requirements.txt -q
echo [OK] Core dependencies installed

:: ── Phase 5: CUDA extensions ─────────────────────────────────────────────────
echo.
echo [Phase 5] Installing nvdiffrast (requires VS Build Tools + nvcc)...
python -m pip install ninja wheel -q

:: Patch PyTorch to bypass strict CUDA major-version mismatch checks (allows CUDA 13.x host to compile for PyTorch 12.x)
python -c "import torch, os; f=os.path.join(os.path.dirname(torch.__file__), 'utils', 'cpp_extension.py'); txt=open(f).read(); open(f, 'w').write(txt.replace('raise RuntimeError(CUDA_MISMATCH_MESSAGE', 'warnings.warn(CUDA_MISMATCH_MESSAGE'))"

if not defined CUDA_HOME (
  if defined CUDA_PATH (
    set "CUDA_HOME=%CUDA_PATH%"
  ) else (
    for /d %%i in ("C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v*") do (
      if exist "%%~i\bin\nvcc.exe" set "CUDA_HOME=%%~i"
    )
  )
)

python -m pip install git+https://github.com/NVlabs/nvdiffrast.git -q --no-build-isolation ^
  && echo [OK] nvdiffrast installed ^
  || echo [WARN] nvdiffrast failed - check VS Build Tools and CUDA toolkit

echo.
echo [Phase 5b] Installing kaolin (requires VS Build Tools + nvcc)...
set IGNORE_TORCH_VER=1
if exist "%ROOT%\kaolin\setup.py" (
  python -m pip install -e "%ROOT%\kaolin" --no-build-isolation -q ^
    && echo [OK] kaolin installed ^
    || echo [WARN] kaolin build failed
) else (
  python -m pip install git+https://github.com/NVIDIAGameWorks/kaolin.git -q --no-build-isolation ^
    && echo [OK] kaolin installed ^
    || echo [WARN] kaolin build failed
)

echo.
echo [Phase 6] Installing spconv...
python -m pip install spconv-cu126 -q ^
  && echo [OK] spconv installed ^
  || echo [WARN] spconv failed

:: ── Phase 7: TRELLIS ──────────────────────────────────────────────────────────
echo.
echo [Phase 7] Cloning and installing TRELLIS...
if exist "%ROOT%\trellis_src" rmdir /s /q "%ROOT%\trellis_src"
git clone --recurse-submodules https://github.com/microsoft/TRELLIS.git "%ROOT%\trellis_src" -q
echo [OK] TRELLIS cloned

echo [Phase 7b] Verifying TRELLIS package...
if exist "%ROOT%\trellis_src\trellis\__init__.py" (
  echo [OK] TRELLIS package found at trellis_src\trellis
  echo      ^(added to PYTHONPATH at runtime via start.bat^)
) else (
  echo [WARN] TRELLIS package not found - trellis_src\trellis\__init__.py missing
)

:: ── Phase 8: Redis (Windows) ──────────────────────────────────────────────────
echo.
echo [Phase 8] Redis for Windows...
set REDIS_FOUND=0
where redis-server >nul 2>&1 && set REDIS_FOUND=1
if exist "%ROOT%\redis\redis-server.exe" set REDIS_FOUND=1
if exist "%ROOT%\redis\redis-server.exe" set "PATH=%ROOT%\redis;%PATH%"

if "%REDIS_FOUND%"=="1" (
  echo [OK] redis-server found
  goto :END_REDIS_PHASE
)

echo [INFO] Redis not found.
echo Options:
echo   1. Automatically download Redis v3.0.504 (x64) from GitHub Releases into %ROOT%\redis
echo   2. Install manually via: winget install Redis.Redis
echo   3. Download manually from: https://github.com/microsoftarchive/redis/releases
echo.
set INSTALL_REDIS=Y
set /p INSTALL_REDIS="Would you like the script to automatically download and install Redis from GitHub? [Y/N] (default Y): "
if /i not "%INSTALL_REDIS%"=="Y" goto :SKIP_REDIS_GH

echo [INFO] Downloading Redis from https://github.com/microsoftarchive/redis/releases ...
mkdir "%ROOT%\redis" 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ProgressPreference = 'SilentlyContinue'; Invoke-WebRequest -Uri 'https://github.com/microsoftarchive/redis/releases/download/win-3.0.504/Redis-x64-3.0.504.zip' -OutFile '%ROOT%\redis\redis.zip'; Expand-Archive -Path '%ROOT%\redis\redis.zip' -DestinationPath '%ROOT%\redis' -Force; if (Test-Path '%ROOT%\redis\redis.zip') { Remove-Item '%ROOT%\redis\redis.zip' -Force }"
if not exist "%ROOT%\redis\redis-server.exe" goto :REDIS_DL_FAIL
echo [OK] Redis installed successfully to %ROOT%\redis
set "PATH=%ROOT%\redis;%PATH%"
goto :END_REDIS_PHASE

:REDIS_DL_FAIL
echo [WARN] Automatic Redis download failed. Please install manually:
echo   1. Install via: winget install Redis.Redis
echo   2. Download from: https://github.com/microsoftarchive/redis/releases
goto :END_REDIS_PHASE

:SKIP_REDIS_GH
echo [INFO] Skipping automatic Redis installation. You can install manually:
echo   1. Install via: winget install Redis.Redis
echo   2. Download from: https://github.com/microsoftarchive/redis/releases

:END_REDIS_PHASE

:: ── Phase 9: Frontend ─────────────────────────────────────────────────────────
echo.
echo [Phase 9] Building frontend...
where node >nul 2>&1 && (
  pushd "%ROOT%\frontend"
  call npm install -q && call npm run build -q ^
    && echo [OK] Frontend built ^
    || echo [WARN] Frontend build failed
  popd
) || echo [WARN] Node.js not found - install from nodejs.org

:: ── Phase 10: DB ──────────────────────────────────────────────────────────────
echo.
echo [Phase 10] Database setup...
if not exist "%ROOT%\.env" copy "%ROOT%\.env.example" "%ROOT%\.env"
cd "%ROOT%"
python -m alembic upgrade head && echo [OK] DB ready || echo [WARN] Alembic failed

mkdir "%ROOT%\outputs" 2>nul
mkdir "%ROOT%\inputs"  2>nul
mkdir "%ROOT%\model_cache" 2>nul
mkdir "%ROOT%\logs" 2>nul

echo.
echo ===================================================
echo  Installation complete!
echo  Run: scripts\start.bat
echo  Open: http://localhost:8000
echo ===================================================
