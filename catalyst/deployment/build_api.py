"""Bundle the API for AppSail: source plus Linux builds of its packages.

AppSail runs what it is given and does not install packages. Building on Windows
or macOS would bundle the wrong binaries, so Linux wheels are requested by name.
"""
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BACKEND, BUILD = ROOT / "backend", ROOT / "backend" / "build"

if BUILD.exists():
    shutil.rmtree(BUILD)
BUILD.mkdir()
subprocess.run([
    sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--no-compile",
    "-r", str(BACKEND / "requirements.txt"), "-t", str(BUILD),
    "--platform", "manylinux2014_x86_64", "--platform", "manylinux_2_28_x86_64",
    "--python-version", "3.12", "--implementation", "cp", "--only-binary=:all:",
], check=True)
shutil.copytree(BACKEND / "app", BUILD / "app", ignore=shutil.ignore_patterns("__pycache__"))
shutil.copy(BACKEND / "main.py", BUILD / "main.py")
wrong = [p.name for p in BUILD.rglob("*.pyd")]
if wrong:
    sys.exit(f"Windows binaries in the bundle: {wrong[:3]}")
print("Built", BUILD, f"{sum(f.stat().st_size for f in BUILD.rglob('*') if f.is_file()) / 1e6:.0f} MB")
