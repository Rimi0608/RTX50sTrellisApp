"""
Standalone preflight checks — run before install or at startup.
Usage: python -m backend.preflight
"""
import subprocess, sys, shutil, os

G = "\033[92m✓\033[0m"
F = "\033[91m✗\033[0m"
W = "\033[93m!\033[0m"

errors = []

def chk(label, ok, detail="", fatal=True, warn_only=False):
    icon = G if ok else (W if warn_only else F)
    suffix = f"  ({detail})" if detail else ""
    print(f"  {icon} {label}{suffix}")
    if not ok and fatal and not warn_only:
        errors.append(label)

# Python version
v = sys.version_info
chk("Python ≥3.10", v >= (3, 10), f"found {v.major}.{v.minor}")

# NVIDIA GPU
gpu = subprocess.run(
    ["nvidia-smi", "--query-gpu=name,memory.total,driver_version",
     "--format=csv,noheader"],
    capture_output=True, text=True,
)
chk("NVIDIA GPU visible", gpu.returncode == 0,
    gpu.stdout.strip()[:80] if gpu.returncode == 0 else gpu.stderr.strip()[:60])

if gpu.returncode == 0:
    import re
    m = re.search(r"(\d+) MiB", gpu.stdout)
    if m:
        vram_gb = int(m.group(1)) / 1024
        chk("VRAM ≥6 GB", vram_gb >= 6, f"{vram_gb:.1f} GB",
            fatal=False, warn_only=vram_gb < 6)

# nvcc
nvcc = subprocess.run(["nvcc", "--version"], capture_output=True, text=True)
chk("nvcc (CUDA toolkit)", nvcc.returncode == 0,
    "install cuda-toolkit-12-x and add to PATH")

# System RAM
try:
    import psutil
    ram = psutil.virtual_memory().total / 1e9
    chk("System RAM ≥12 GB", ram >= 12, f"{ram:.0f} GB",
        fatal=False, warn_only=ram < 12)
except ImportError:
    chk("psutil (RAM check)", False, "pip install psutil", fatal=False)

# C++ compiler
cc = shutil.which("gcc") or shutil.which("g++") or shutil.which("cl")
chk("C++ compiler (gcc/g++/MSVC)", cc is not None,
    cc or "apt install build-essential / install Visual Studio Build Tools")

# Redis
redis_bin = shutil.which("redis-server") or (os.path.exists("redis/redis-server.exe") and "redis/redis-server.exe")
chk("redis-server available", redis_bin is not None,
    "run install.bat to auto-download Redis or install via winget",
    fatal=False, warn_only=True)

# Git
git = shutil.which("git")
chk("git", git is not None, "needed to clone nvdiffrast and TRELLIS")

print()
if errors:
    print(f"  {len(errors)} fatal issue(s). Fix before running install.sh.")
    sys.exit(1)
else:
    print("  All checks passed.")


if __name__ == "__main__":
    pass
