# 🧊 TRELLIS 3D Generator

Convert a single 2D image into a high-quality 3D model (GLB/OBJ) using the
[TRELLIS](https://github.com/microsoft/TRELLIS) architecture — optimised for
consumer GPUs down to **6 GB VRAM** via fp16 + automatic CPU offloading.

---

## Hardware requirements

| Component | Minimum | Recommended |
|-----------|---------|-------------|
| GPU | NVIDIA 8 GB VRAM (RTX 3070 / 4060) | RTX 4080 16 GB |
| System RAM | 16 GB | 32 GB |
| CUDA | 12.1+ | 12.1+ |
| Storage | 20 GB free | 40 GB free |

---

## Quick start (Linux / WSL2)

```bash
# 1. Clone
git clone <this-repo> trellis-app && cd trellis-app

# 2. Install everything (≈20–40 min first run)
chmod +x scripts/install.sh
./scripts/install.sh

# 3. Start all services
chmod +x scripts/start.sh
./scripts/start.sh

# 4. Open browser
xdg-open http://localhost:8000
```

## Quick start (Windows)

```bat
scripts\install.bat
scripts\start.bat
```

Open **http://localhost:8000** in your browser.

---

## Docker Compose

```bash
cp .env.example .env
# Build frontend first:
cd frontend && npm install && npm run build && cd ..
docker compose up --build
```

---

## Architecture overview

```
Browser ──HTTP/WebSocket──► FastAPI (port 8000)
                                │
                           Redis Queue
                                │
                          Celery Worker (GPU)
                          ┌─────────────────────────────┐
                          │ Stage 1: Validate + resize   │ CPU
                          │ Stage 2: Background removal  │ CPU (rembg)
                          │ Stage 3: Image encoding      │ GPU ~3 GB
                          │ Stage 4: Sparse structure    │ GPU ~6 GB ← bottleneck
                          │ Stage 5: SLAT decode         │ GPU ~4 GB
                          │ Stage 6: Mesh post-process   │ CPU (trimesh)
                          │ Stage 7: Export + thumbnail  │ CPU
                          └─────────────────────────────┘
```

### OOM recovery ladder

If Stage 4 exceeds available VRAM, the system automatically degrades:

| Level | Steps | Resolution | Offload |
|-------|-------|-----------|---------|
| L0 Normal | 12 | 64 | None |
| L1 Reduced | 8 | 48 | None |
| L2 CPU hooks | 8 | 48 | accelerate |
| L3 Full CPU | 6 | 32 | Full (slow) |

---

## API reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/generate` | Upload image, get task ID |
| `GET`  | `/api/tasks/{id}` | Task status + metadata |
| `GET`  | `/api/tasks` | Paginated history |
| `DEL`  | `/api/tasks/{id}` | Cancel + delete |
| `GET`  | `/api/download/{id}/glb` | Download GLB |
| `GET`  | `/api/download/{id}/obj` | Download OBJ |
| `GET`  | `/api/download/{id}/thumbnail` | Preview JPEG |
| `GET`  | `/api/settings` | Current inference settings |
| `POST` | `/api/settings` | Update settings |
| `WS`   | `/ws/{task_id}` | Real-time progress stream |
| `GET`  | `/api/health` | GPU/worker status |

---

## Configuration (.env)

Key settings — see `.env.example` for the full list:

```env
LOW_VRAM_MODE=false      # Force CPU offload (for <6 GB VRAM)
SLAT_STEPS=12            # More steps = better quality, more time
SPARSE_RESOLUTION=64     # Voxel grid size (reduce to 48 for low VRAM)
TARGET_FACE_COUNT=100000 # Mesh complexity after decimation
```

---

## Project structure

```
trellis-app/
├── backend/
│   ├── main.py              ← FastAPI app
│   ├── tasks.py             ← Celery GPU task
│   ├── config.py            ← All settings (pydantic-settings)
│   ├── preflight.py         ← Environment validator
│   ├── pipeline/
│   │   ├── memory.py        ← VRAMManager + stage context manager
│   │   ├── preprocess.py    ← Validate, resize, BG remove
│   │   ├── trellis_runner.py← TRELLIS inference + OOM recovery
│   │   └── postprocess.py   ← Mesh export, thumbnail
│   ├── models/db.py         ← SQLAlchemy ORM + session
│   └── api/
│       ├── routes.py        ← All HTTP + WebSocket routes
│       └── schemas.py       ← Pydantic I/O models
├── frontend/
│   └── src/
│       ├── App.jsx          ← Root layout
│       ├── components/      ← DropZone, Viewer, Stepper, …
│       ├── store/           ← Zustand state
│       └── hooks/           ← WebSocket, health polling
├── migrations/              ← Alembic schema migrations
├── scripts/
│   ├── install.sh / .bat   ← Full dependency installer
│   └── start.sh / .bat     ← Launch all services
└── docker-compose.yml
```

---

## Troubleshooting

**CUDA OOM on Stage 4**
Set `LOW_VRAM_MODE=true` in `.env` — the system will automatically use CPU
offloading for the sparse structure stage.

**nvdiffrast compile error**
Ensure `nvcc` is in `PATH` and matches your PyTorch CUDA version:
```bash
nvcc --version          # should show 12.x
python -c "import torch; print(torch.version.cuda)"  # should match
```

**Celery worker not connecting**
```bash
redis-cli ping          # should return PONG
celery -A backend.tasks inspect active  # check active tasks
```

**Model download slow / fails**
Models are downloaded from Hugging Face on first use.
Set `MODEL_CACHE_DIR` to a fast drive and ensure internet access.

---

## Cleanup & Freeing Disk Space

You can automatically clean up all installed dependencies, build artifacts, models, and runtime files created by the installation script by running:
```bat
# Windows
scripts\clean.bat
```
```bash
# Linux / WSL
./scripts/clean.sh
```

Alternatively, you can manually delete specific directories if you only want to clear partial space:
- `model_cache/`: Contains downloaded Hugging Face models and ONNX files (~4-5GB). The app will automatically redownload them on the next run.
- `outputs/` & `inputs/`: Contains all user-uploaded images and generated 3D meshes (OBJ/GLB files).
- `logs/`: Contains API and Celery logs.
- `.venv/` & `frontend/node_modules/`: Contains installed Python dependencies and Node.js packages (~5-8GB). You will need to rerun the installation scripts if you delete these.

---

## License
This project is released under MIT. TRELLIS and its weights are subject to
[Microsoft's TRELLIS license](https://github.com/microsoft/TRELLIS/blob/main/LICENSE).
