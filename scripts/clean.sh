#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==================================================="
echo " TRELLIS 3D Generator - Clean Installation"
echo "==================================================="
echo ""
echo "This will remove all files and folders created by install.sh:"
echo "  - Python virtual environment (.venv)"
echo "  - Cloned TRELLIS repo (trellis_src)"
echo "  - Downloaded Redis (redis)"
echo "  - Frontend build and dependencies (frontend/node_modules, frontend/dist)"
echo "  - Database (trellis.db)"
echo "  - Runtime directories (outputs, inputs, model_cache, logs)"
echo ""

read -r -p "Are you sure you want to clean everything? [Y/n] (default Y): " CONFIRM
CONFIRM="${CONFIRM:-Y}"
if [[ ! "$CONFIRM" =~ ^[Yy]$ ]]; then
    echo "[INFO] Clean cancelled."
    exit 0
fi

echo ""

# 1. Virtual Environment
if [ -d "$ROOT/.venv" ]; then
    echo "[INFO] Removing .venv..."
    rm -rf "$ROOT/.venv" && echo "[OK] Removed .venv"
else
    echo "[SKIP] .venv not found"
fi

# 2. TRELLIS repository
if [ -d "$ROOT/trellis_src" ]; then
    echo "[INFO] Removing trellis_src..."
    rm -rf "$ROOT/trellis_src" && echo "[OK] Removed trellis_src"
else
    echo "[SKIP] trellis_src not found"
fi

# 3. Local Redis
if [ -d "$ROOT/redis" ]; then
    echo "[INFO] Removing local redis folder..."
    rm -rf "$ROOT/redis" && echo "[OK] Removed redis"
else
    echo "[SKIP] local redis folder not found"
fi

# 4. Frontend node_modules & dist
if [ -d "$ROOT/frontend/node_modules" ]; then
    echo "[INFO] Removing frontend/node_modules..."
    rm -rf "$ROOT/frontend/node_modules" && echo "[OK] Removed frontend/node_modules"
else
    echo "[SKIP] frontend/node_modules not found"
fi

if [ -d "$ROOT/frontend/dist" ]; then
    echo "[INFO] Removing frontend/dist..."
    rm -rf "$ROOT/frontend/dist" && echo "[OK] Removed frontend/dist"
else
    echo "[SKIP] frontend/dist not found"
fi

# 5. Database file
if [ -f "$ROOT/trellis.db" ]; then
    echo "[INFO] Removing trellis.db..."
    rm -f "$ROOT/trellis.db" && echo "[OK] Removed trellis.db"
else
    echo "[SKIP] trellis.db not found"
fi

# 6. Runtime directories
for D in outputs inputs model_cache logs; do
    if [ -d "$ROOT/$D" ]; then
        echo "[INFO] Removing $D..."
        rm -rf "$ROOT/$D" && echo "[OK] Removed $D"
    else
        echo "[SKIP] $D not found"
    fi
done

echo ""
echo "==================================================="
echo " Clean complete!"
echo "==================================================="
