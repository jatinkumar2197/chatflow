"""Local launcher. The Windows distribution includes the built web UI."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import venv
import webbrowser

ROOT = Path(__file__).resolve().parent
ENV = ROOT / ".venv"
PYTHON = ENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUIREMENTS = ROOT / "backend/requirements.txt"
URL = "http://localhost:8000"


def install():
    marker = ENV / "chatflow-installed.txt"
    if not PYTHON.exists():
        print("Creating a private Python environment...", flush=True)
        venv.create(ENV, with_pip=True)
        marker.unlink(missing_ok=True)
    if not marker.exists() or marker.read_bytes() != REQUIREMENTS.read_bytes():
        print("Installing ChatFlow packages. Internet is required for this step.", flush=True)
        subprocess.run([str(PYTHON), "-m", "pip", "install", "-r", str(REQUIREMENTS)], check=True)
        shutil.copyfile(REQUIREMENTS, marker)
    if "--build" in sys.argv or not (ROOT / "frontend/dist/index.html").exists():
        npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
        if not npm:
            sys.exit("Install Node.js with npm to build the UI, or use the prebuilt ZIP.")
        for args in (["ci"], ["run", "build"]):
            subprocess.run([npm, *args], cwd=ROOT / "frontend", check=True)


def open_browser():
    local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(60):
        try:
            with local.open(URL + "/health", timeout=1) as r:
                if r.status == 200:
                    webbrowser.open(URL)
                    return
        except OSError:
            time.sleep(0.5)


if __name__ == "__main__":
    if sys.version_info < (3, 11):
        sys.exit("Install Python 3.12 or newer and reopen ChatFlow.")
    install()
    print("ChatFlow is starting at " + URL + ". Keep this window open. Ctrl+C stops the server.", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_browser, daemon=True).start()
    try:
        sys.exit(subprocess.call([str(PYTHON), "-m", "uvicorn", "app.main:app",
                                  "--host", "127.0.0.1", "--port", "8000"], cwd=ROOT / "backend"))
    except KeyboardInterrupt:
        pass
