"""Builds a standalone desktop app with PyInstaller (run on each target OS).

    python scripts/build_desktop.py [--name RepoFerry]

Output: dist/RepoFerry/ (and dist/RepoFerry.app on macOS). The Qt binding that is installed (PySide6 or PySide2)
is bundled; the other one is excluded.
"""
import argparse
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from repoferry.qtcompat import QT_API  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--name", default="RepoFerry")
args = ap.parse_args()

sep = ";" if os.name == "nt" else ":"
cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", args.name,
       "--collect-submodules", "keyring.backends",
       "--exclude-module", "PySide2" if QT_API == "PySide6" else "PySide6"]
if os.name == "nt":
    cmd += ["--collect-submodules", "win32ctypes"]
for f in ("README.md", "LICENSE", "CONTRIBUTING.md"):
    cmd += ["--add-data", f"{os.path.join(ROOT, f)}{sep}."]
cmd.append(os.path.join(ROOT, "run_gui.py"))
print("Building with", QT_API)
subprocess.check_call(cmd, cwd=ROOT)
