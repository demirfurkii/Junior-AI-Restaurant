"""The icon on the desktop and the autostart entry of versions 1 to 6 start this file. It opens the version that is there now."""
import runpy
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path[0] = str(root)  # Not this folder: files of the old version may still be in it.
sys.argv = [str(root / "start.pyw"), "open"] + ["--at-login"] * ("acilis" in sys.argv) + ["--updated"] * ("--updated" in sys.argv)
runpy.run_path(sys.argv[0], run_name="__main__")
