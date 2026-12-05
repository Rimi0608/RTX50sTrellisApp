@echo off
setlocal
set SPARSE_ATTN_BACKEND=sdpa
set ROOT=%~dp0..
set VENV=%ROOT%\.venv
set "PYTHONPATH=%ROOT%\trellis_src;%ROOT%\kaolin;%ROOT%"

set HF_HOME=%ROOT%\model_cache\huggingface
set U2NET_HOME=%ROOT%\model_cache\u2net
set TORCH_HOME=%ROOT%\model_cache\torch

:: flash_attn is Linux-only; use xformers (already installed) for attention on Windows
set ATTN_BACKEND=xformers
set SPARSE_ATTN_BACKEND=xformers

if exist "%ROOT%\redis_bin\redis-server.exe" set PATH=%ROOT%\redis_bin;%PATH%
if exist "%ROOT%\redis\redis-server.exe" set PATH=%ROOT%\redis;%PATH%

:: Ensure MSVC C++ compiler (cl.exe) is in PATH for spconv/cumm compilation
where cl >nul 2>nul
if %ERRORLEVEL% neq 0 (
    if exist "%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" (
        for /f "usebackq tokens=*" %%i in (`"%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe" -latest -property installationPath`) do (
            if exist "%%i\VC\Auxiliary\Build\vcvars64.bat" call "%%i\VC\Auxiliary\Build\vcvars64.bat" >nul 2>&1
        )
    )
)

call "%VENV%\Scripts\activate.bat"

echo Starting FastAPI (TRELLIS 3D Generator)...
start "TRELLIS FastAPI Server" cmd /k "uvicorn backend.main:app --host 0.0.0.0 --port 8000"

echo.
echo TRELLIS 3D running at http://localhost:8000
echo Close the FastAPI window to stop.
