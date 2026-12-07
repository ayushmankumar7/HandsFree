# PyInstaller recipe: builds dist/HandsFree/HandsFree.exe (one folder, fast start).
# Run from the repo root:  pyinstaller packaging/HandsFree.spec --noconfirm
import os
from PyInstaller.utils.hooks import collect_all

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
datas, binaries, hidden = [], [], ["pystray._win32", "PIL._tkinter_finder"]
for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "_sounddevice_data", "tokenizers", "moderngl", "glcontext"):
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hidden += h

a = Analysis(
    [os.path.join(ROOT, "HandsFree.pyw")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["matplotlib", "scipy", "pandas", "IPython", "pytest", "torch", "nvidia"],
    noarchive=False,
)
# The ~2 GB NVIDIA libraries are never bundled: the app downloads them on demand.
a.binaries = [b for b in a.binaries if "nvidia" not in b[1].replace("\\", "/").lower()
              and not os.path.basename(b[0]).lower().startswith(("cublas", "cudnn", "nvrtc"))]

pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="HandsFree",
    icon=os.path.join(ROOT, "docs", "assets", "handsfree.ico"),
    version=os.path.join(SPECPATH, "version_info.txt"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="HandsFree", upx=False)
