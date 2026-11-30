"""Build script for EthioWidget - works locally and on GitHub Actions.

    python build.py            ->  dist/EthioWidget.exe   (single-file, no console)

The installer (dist/EthioWidget_Setup.exe) is then produced from setup.iss
by Inno Setup; the GitHub workflow in .github/workflows/build.yml does both.
"""
import os
import sys
import shutil
import subprocess
from pathlib import Path

# ============================================================================
# CONFIGURATION
# ============================================================================
APP_NAME    = "EthioWidget"
APP_VERSION = "1.3"
ROOT        = Path(__file__).resolve().parent
ICON_PATH   = ROOT / "app.ico"
MAIN_SCRIPT = ROOT / "EthioWidget.py"
EXTRA_MODULES = ["daynight.py"]          # imported by EthioWidget.py
ASSETS_DIR  = ROOT / "Assets"
OUTPUT_DIR  = ROOT / "dist"
BUILD_DIR   = ROOT / "build"

# Optional: UPX shrinks the exe. Used only if the folder exists
# (set the UPX_DIR environment variable, or keep it at C:\upx).
UPX_DIR = Path(os.environ.get("UPX_DIR", r"C:\upx"))

# Modules to exclude to keep the file size small
EXCLUDES = [
    "unittest", "pydoc", "email", "html", "http", "xml",
    "notebook", "numpy", "matplotlib", "IPython", "sqlite3", "test", "pdb",
]

# ============================================================================
# BUILD PROCESS
# ============================================================================
def clean_dirs():
    for folder in (OUTPUT_DIR, BUILD_DIR):
        if folder.exists():
            shutil.rmtree(folder)
    spec = ROOT / f"{APP_NAME}.spec"
    if spec.exists():
        spec.unlink()

def build():
    print(f"\nBuilding {APP_NAME} v{APP_VERSION}...")
    for p in (ICON_PATH, MAIN_SCRIPT, *(ROOT / m for m in EXTRA_MODULES), ASSETS_DIR / "Fonts", ASSETS_DIR / "Images"):
        if not p.exists():
            sys.exit(f"Missing required file/folder: {p}")
    clean_dirs()

    sep = os.pathsep
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--name", APP_NAME,
        "--icon", str(ICON_PATH),
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--clean",
        "--distpath", str(OUTPUT_DIR),
        "--workpath", str(BUILD_DIR),
        "--specpath", str(ROOT),
        # only the fonts + images (not stray archives in Assets\)
        "--add-data", f"{ASSETS_DIR / 'Fonts'}{sep}Assets/Fonts",
        "--add-data", f"{ASSETS_DIR / 'Images'}{sep}Assets/Images",
        "--add-data", f"{ICON_PATH}{sep}.",
        "--hidden-import", "pystray._win32",
        "--collect-data", "tzdata",
        "--hidden-import", "daynight",
    ]
    if UPX_DIR.exists():
        cmd += ["--upx-dir", str(UPX_DIR)]
    for mod in EXCLUDES:
        cmd += ["--exclude-module", mod]
    cmd.append(str(MAIN_SCRIPT))

    try:
        subprocess.run(cmd, check=True, cwd=ROOT)
    except subprocess.CalledProcessError as e:
        sys.exit(f"\nBuild failed: {e}")
    exe = OUTPUT_DIR / f"{APP_NAME}.exe"
    if not exe.exists():
        sys.exit(f"\nBuild finished but {exe} was not created")
    print(f"\nBuild successful: {exe}  ({exe.stat().st_size / 1_048_576:.1f} MB)")

if __name__ == "__main__":
    build()
