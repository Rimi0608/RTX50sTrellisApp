#!/usr/bin/env bash
# Start Redis, Celery worker, and FastAPI in one terminal session.
# Press Ctrl+C to stop all processes.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/.."
VENV="$ROOT/.venv"
LOGS="$ROOT/logs"
mkdir -p "$LOGS"

source "$VENV/bin/activate"
export PYTHONPATH="$ROOT:$ROOT/trellis_src:$ROOT/kaolin:$ROOT/spconv"

echo "Starting Redis..."
redis-server --daemonize yes \
  --logfile "$LOGS/redis.log" \
  --bind 127.0.0.1 \
  --protected-mode yes 2>/dev/null || true
sleep 1
redis-cli ping >/dev/null && echo "  Redis OK" || echo "  Redis may already be running"

echo "Starting Celery worker (GPU queue)..."
celery -A backend.tasks worker \
  --concurrency=1 \
  --loglevel=info \
  --logfile="$LOGS/celery.log" \
  -Q gpu_jobs &
CELERY_PID=$!
echo "  Celery PID: $CELERY_PID"

sleep 2

echo "Starting FastAPI..."
uvicorn backend.main:app \
  --host 0.0.0.0 \
  --port 8000 \
  --workers 1 \
  --log-level info \
  --log-config "$ROOT/scripts/log_config.json" 2>/dev/null || \
uvicorn backend.main:app \
  --host 0.0.0.0 \
  --port 8000 \
  --workers 1 &
API_PID=$!
echo "  FastAPI PID: $API_PID"

echo ""
echo "  TRELLIS 3D running at http://localhost:8000"
echo "  Press Ctrl+C to stop all services"
echo ""

trap "echo 'Stopping...'; kill $CELERY_PID $API_PID 2>/dev/null; redis-cli shutdown 2>/dev/null; exit 0" INT TERM
wait
