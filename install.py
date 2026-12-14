"""Sets Jarvis up: wake word model, icon, and shortcuts (Desktop, Start menu, start at sign-in).

Run with the project's own Python:  .venv\\Scripts\\python install.py
Add --no-startup to leave out starting at sign-in.
"""
import os
import subprocess
import sys
from pathlib import Path

from openwakeword.utils import download_models

from overlay import COLOURS, draw_reactor

ROOT = Path(__file__).resolve().parent

SCRIPT = """
$ErrorActionPreference = 'Stop'
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in $env:JARVIS_FOLDERS.Split(',')) {
  $path = Join-Path ([Environment]::GetFolderPath($folder)) 'Jarvis.lnk'
  $link = $shell.CreateShortcut($path)
  $link.TargetPath = $env:JARVIS_PYTHON
  $link.Arguments = '"' + (Join-Path $env:JARVIS_ROOT 'app.py') + '"'
  $link.WorkingDirectory = $env:JARVIS_ROOT
  $link.IconLocation = Join-Path $env:JARVIS_ROOT 'jarvis.ico'
  $link.Description = 'Jarvis voice assistant'
  $link.Save()
  Write-Output $path
}
"""


def main():
    pythonw = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if not pythonw.exists():
        raise SystemExit("Run setup.bat first. See README.md.")
    download_models(["hey_jarvis_v0.1"])
    draw_reactor(256, 0, COLOURS["blue"]).save(ROOT / "jarvis.ico", sizes=[(n, n) for n in (16, 32, 48, 256)])
    folders = ["Desktop", "Programs"] + ([] if "--no-startup" in sys.argv else ["Startup"])
    env = dict(os.environ, JARVIS_PYTHON=str(pythonw), JARVIS_ROOT=str(ROOT), JARVIS_FOLDERS=",".join(folders))
    subprocess.run(["powershell.exe", "-NoProfile", "-Command", SCRIPT], env=env, check=True)


if __name__ == "__main__":
    main()
