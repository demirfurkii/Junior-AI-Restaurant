"""What the icon on the desktop starts. It has no terminal: a problem goes to the log and into a message on the screen."""
import subprocess
import sys
from pathlib import Path

program = Path(sys.executable)
if program.name.lower() == "pythonw.exe":  # The Windows firewall lets the phones at home in for python.exe, which ran all earlier versions.
    subprocess.Popen([str(program.with_name("python.exe")), *sys.argv], creationflags=subprocess.CREATE_NO_WINDOW)
else:
    from restaurant.cli import main

    sys.exit(main())
