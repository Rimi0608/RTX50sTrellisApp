@echo off
setlocal
set SPARSE_ATTN_BACKEND=sdpa
set ROOT=%~dp0..
set VENV=%ROOT%\.venv
set PYTHONPATH=%ROOT%;%ROOT%\trellis_src

set HF_HOME=%ROOT%\model_cache\huggingface
set U2NET_HOME=%ROOT%\model_cache\u2net
set TORCH_HOME=%ROOT%\model_cache\torch

:: flash_attn is Linux-only; use xformers (already installed) for attention on Windows
set ATTN_BACKEND=xformers
set SPARSE_ATTN_BACKEND=xformers

call "%VENV%\Scripts\activate.bat"

echo Starting FastAPI (TRELLIS 3D Generator)...
start "TRELLIS FastAPI Server" cmd /k "uvicorn backend.main:app --host 0.0.0.0 --port 8000"

echo.
echo TRELLIS 3D running at http://localhost:8000
echo Close the FastAPI window to stop.
