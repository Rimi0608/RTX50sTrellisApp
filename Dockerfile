FROM pytorch/pytorch:2.6.0-cuda12.8-cudnn9-devel

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends     git build-essential ninja-build redis-tools     libgl1-mesa-glx libglib2.0-0 libgomp1     && rm -rf /var/lib/apt/lists/*

# Python deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# CUDA extensions
RUN pip install --no-cache-dir xformers==0.0.35       --index-url https://download.pytorch.org/whl/cu128 || true
RUN pip install --no-cache-dir ninja &&     pip install --no-cache-dir git+https://github.com/NVlabs/nvdiffrast.git || true
RUN pip install --no-cache-dir spconv-cu126 || true

# TRELLIS
RUN git clone --depth=1 https://github.com/microsoft/TRELLIS.git /tmp/trellis &&     pip install --no-cache-dir -e /tmp/trellis || true

# Copy app
COPY backend/ ./backend/
COPY migrations/ ./migrations/
COPY alembic.ini .
COPY .env.example .env

# Copy frontend build (run npm build locally first, or build in separate stage)
COPY frontend/dist ./frontend/dist

RUN mkdir -p outputs inputs model_cache logs

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1

RUN alembic upgrade head || true
