"""Optional GPU acceleration for the packaged app.

The NVIDIA runtime libraries Whisper needs on the GPU (cuBLAS, cuDNN) are ~1 GB,
too big to ship in the installer. When an NVIDIA GPU is present, the app offers
to download them from PyPI (the official nvidia-* wheels) and keeps only the DLLs.
"""
import json
import logging
import os
import shutil
import tempfile
import urllib.request
import zipfile

log = logging.getLogger(__name__)

CUDA_DIR = os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "HandsFree", "cuda")
# Versions tested with ctranslate2 4.9.x.
PACKAGES = [
    ("nvidia-cublas-cu12", "12.9.2.10"),
    ("nvidia-cudnn-cu12", "9.29.0.40"),
    ("nvidia-cuda-nvrtc-cu12", "12.9.86"),
]
SKIP = ("nvblas",)  # not used by Whisper
_MARKER = os.path.join(CUDA_DIR, "installed.json")


def gpu_present():
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def libraries_installed():
    return os.path.exists(_MARKER)


def dll_dirs():
    if not os.path.isdir(CUDA_DIR):
        return []
    return [os.path.join(CUDA_DIR, d) for d in os.listdir(CUDA_DIR) if os.path.isdir(os.path.join(CUDA_DIR, d))]


def _wheel_url(name, version):
    with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=30) as r:
        meta = json.load(r)
    for f in meta["urls"]:
        if f["filename"].endswith("win_amd64.whl"):
            return f["url"], f["size"]
    raise RuntimeError(f"No Windows build of {name} {version} on PyPI")


def install(progress=lambda fraction, message: None):
    """Download and unpack the GPU libraries. Blocking; run in a thread."""
    os.makedirs(CUDA_DIR, exist_ok=True)
    plan = [(name, version, *_wheel_url(name, version)) for name, version in PACKAGES]
    total = sum(size for *_, size in plan) or 1
    done = 0
    for name, version, url, size in plan:
        short = name.replace("nvidia-", "").replace("-cu12", "")
        with tempfile.TemporaryDirectory() as tmp:
            wheel = os.path.join(tmp, "pkg.whl")
            with urllib.request.urlopen(url, timeout=60) as r, open(wheel, "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    progress(done / total, f"Downloading {short}… {done / total:.0%}")
            progress(done / total, f"Unpacking {short}…")
            dest = os.path.join(CUDA_DIR, short)
            os.makedirs(dest, exist_ok=True)
            with zipfile.ZipFile(wheel) as z:
                for member in z.namelist():
                    base = os.path.basename(member)
                    if "/bin/" in member and base.lower().endswith(".dll") and not base.startswith(SKIP):
                        with z.open(member) as src, open(os.path.join(dest, base), "wb") as out:
                            shutil.copyfileobj(src, out)
        log.info("Installed %s %s", name, version)
    with open(_MARKER, "w") as f:
        json.dump(dict(PACKAGES), f)
    progress(1.0, "GPU acceleration installed")
