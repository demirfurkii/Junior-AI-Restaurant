"""The updater of versions 1 to 6 starts this file right after it has installed a new version, and watches whether that shows its page."""
import runpy
import sys
from pathlib import Path

sys.argv.append("--updated")
runpy.run_path(str(Path(__file__).with_name("salon.py")), run_name="__main__")
