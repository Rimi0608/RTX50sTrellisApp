#!/usr/bin/env bash
# =============================================================================
# TRELLIS 3D Generator — Full Linux/WSL Install Script
# Tested: Ubuntu 22.04 / WSL2, CUDA 12.8, Python 3.10+
# Run as regular user (not root). Will sudo only when needed.
# =============================================================================
set -euo pipefail
RESET="\033[0m"; BOLD="\033[1m"; RED="\033[31m"; GREEN="\033[32m"
YELLOW="\033[33m"; BLUE="\033[34m"; CYAN="\033[36m"

info()  { echo -e "${BLUE}[INFO]${RESET}  $*"; }
ok()    { echo -e "${GREEN}[OK]${RESET}    $*"; }
warn()  { echo -e "${YELLOW}[WARN]${RESET}  $*"; }
fail()  { echo -e "${RED}[FAIL]${RESET}  $*"; exit 1; }
step()  { echo -e "\n${BOLD}${CYAN}══ $* ${RESET}"; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
VENV="$ROOT/.venv"
PYTHON="${PYTHON:-python3.10}"

cd "$ROOT"

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 0 · Preflight checks"
# ─────────────────────────────────────────────────────────────────────────────
command -v "$PYTHON" >/dev/null 2>&1 || fail "Python 3.10+ not found. Install: sudo apt install python3.10 python3.10-venv"
command -v nvcc >/dev/null 2>&1 || warn "nvcc not in PATH — nvdiffrast compile may fail. Install CUDA toolkit 12.x"
command -v git  >/dev/null 2>&1 || fail "git not found: sudo apt install git"
command -v gcc  >/dev/null 2>&1 || fail "gcc not found: sudo apt install build-essential"

GPU_OK=$(nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null | head -1 || true)
[ -z "$GPU_OK" ] && warn "No GPU detected by nvidia-smi — CPU-only mode will be used"
[ -n "$GPU_OK" ] && ok "GPU: $GPU_OK"

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 1 · Python virtual environment"
# ─────────────────────────────────────────────────────────────────────────────
if [ ! -d "$VENV" ]; then
  "$PYTHON" -m venv "$VENV"
  ok "Created venv at $VENV"
else
  ok "Venv already exists — reusing"
fi
source "$VENV/bin/activate"
pip install --upgrade pip wheel "setuptools<82" -q

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 2 · PyTorch 2.11 + CUDA 12.8"
# ─────────────────────────────────────────────────────────────────────────────
if python -c "import torch; assert torch.cuda.is_available()" 2>/dev/null; then
  ok "PyTorch with CUDA already installed"
else
  info "Installing PyTorch 2.11.0 (cu128)…"
  pip install torch==2.11.0+cu128 torchvision==0.26.0+cu128 \
    --index-url https://download.pytorch.org/whl/cu128 -q
  ok "PyTorch installed"
fi

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 3 · Core Python dependencies"
# ─────────────────────────────────────────────────────────────────────────────
pip install -q \
  fastapi==0.111.0 \
  "uvicorn[standard]==0.30.0" \
  "celery[redis]==5.4.0" \
  redis==5.0.6 \
  sqlalchemy==2.0.30 \
  alembic==1.13.1 \
  "pydantic-settings==2.3.0" \
  python-multipart==0.0.9 \
  aiofiles==23.2.1 \
  "rembg[gpu]==2.0.57" \
  Pillow==10.3.0 \
  numpy==1.26.4 \
  scipy==1.13.0 \
  trimesh==4.3.2 \
  "open3d==0.18.0" \
  accelerate==0.31.0 \
  transformers==4.42.0 \
  diffusers==0.29.0 \
  psutil==5.9.8 \
  python-dotenv==1.0.1
ok "Core dependencies installed"

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 4 · xformers (memory-efficient attention)"
# ─────────────────────────────────────────────────────────────────────────────
pip install xformers==0.0.35 --index-url https://download.pytorch.org/whl/cu128 -q \
  && ok "xformers installed" \
  || warn "xformers install failed — will use default attention (slightly higher VRAM)"

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 5 · nvdiffrast (CUDA extension — requires nvcc)"
# ─────────────────────────────────────────────────────────────────────────────
if python -c "import nvdiffrast" 2>/dev/null; then
  ok "nvdiffrast already installed"
else
  info "Cloning and compiling nvdiffrast…"
  NVDR_DIR="/tmp/nvdiffrast_build"
  rm -rf "$NVDR_DIR"
  git clone https://github.com/NVlabs/nvdiffrast.git "$NVDR_DIR" -q
  pip install ninja -q
  pip install -e "$NVDR_DIR" -q && ok "nvdiffrast compiled and installed" \
    || warn "nvdiffrast compile failed — texture baking will be limited"
fi

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 6 · diff-gaussian-rasterization"
# ─────────────────────────────────────────────────────────────────────────────
if python -c "import diff_gaussian_rasterization" 2>/dev/null; then
  ok "diff-gaussian-rasterization already installed"
else
  info "Cloning and compiling diff-gaussian-rasterization…"
  DGR_DIR="/tmp/diff_gaussian_build"
  rm -rf "$DGR_DIR"
  git clone --recursive https://github.com/graphdeco-inria/diff-gaussian-rasterization.git "$DGR_DIR" -q
  pip install -e "$DGR_DIR" -q && ok "diff-gaussian-rasterization installed" \
    || warn "diff-gaussian-rasterization compile failed — Gaussian output disabled"
fi

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 7 · spconv (sparse convolutions, CUDA 12.6 wheel)"
# ─────────────────────────────────────────────────────────────────────────────
if python -c "import spconv" 2>/dev/null; then
  ok "spconv already installed"
else
  pip install spconv-cu126 -q && ok "spconv installed" \
    || warn "spconv install failed — sparse structure generation may not work"
fi

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 8 · TRELLIS"
# ─────────────────────────────────────────────────────────────────────────────
if python -c "import trellis" 2>/dev/null; then
  ok "TRELLIS already installed"
else
  TRELLIS_DIR="/tmp/trellis_src"
  rm -rf "$TRELLIS_DIR"
  info "Cloning microsoft/TRELLIS…"
  git clone https://github.com/microsoft/TRELLIS.git "$TRELLIS_DIR" -q
  pip install -e "$TRELLIS_DIR" -q && ok "TRELLIS installed" \
    || fail "TRELLIS install failed. Check the error above."
fi

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 9 · pyrender (CPU thumbnail renderer)"
# ─────────────────────────────────────────────────────────────────────────────
pip install pyrender==0.1.45 -q && ok "pyrender installed" \
  || warn "pyrender install failed — thumbnails will be skipped"

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 10 · Redis server"
# ─────────────────────────────────────────────────────────────────────────────
if command -v redis-server >/dev/null 2>&1; then
  ok "redis-server already available"
else
  info "Installing Redis…"
  sudo apt-get install -y redis-server -q && ok "Redis installed" \
    || warn "Redis install failed — install manually: sudo apt install redis-server"
fi

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 11 · Node.js + Frontend build"
# ─────────────────────────────────────────────────────────────────────────────
if ! command -v node >/dev/null 2>&1; then
  warn "Node.js not found. Install from https://nodejs.org (LTS) then run:"
  warn "  cd frontend && npm install && npm run build"
else
  NODE_V=$(node --version)
  ok "Node.js $NODE_V found"
  cd "$ROOT/frontend"
  npm install -q && npm run build -q && ok "Frontend built" || warn "Frontend build failed"
  cd "$ROOT"
fi

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 12 · Database setup"
# ─────────────────────────────────────────────────────────────────────────────
[ ! -f "$ROOT/.env" ] && cp "$ROOT/.env.example" "$ROOT/.env" && info "Created .env from .env.example"
cd "$ROOT"
alembic upgrade head && ok "SQLite migrations applied" || warn "Alembic migration failed — tables will be created on first run"

# ─────────────────────────────────────────────────────────────────────────────
step "Phase 13 · Create output directories"
# ─────────────────────────────────────────────────────────────────────────────
mkdir -p "$ROOT/outputs" "$ROOT/inputs" "$ROOT/model_cache" "$ROOT/logs"
ok "Directories ready"

# ─────────────────────────────────────────────────────────────────────────────
echo ""
echo -e "${GREEN}${BOLD}╔══════════════════════════════════════════════╗${RESET}"
echo -e "${GREEN}${BOLD}║  Installation complete! Run: ./scripts/start.sh  ║${RESET}"
echo -e "${GREEN}${BOLD}╚══════════════════════════════════════════════╝${RESET}"
echo ""
echo -e "  Open browser: ${CYAN}http://localhost:8000${RESET}"
echo ""
