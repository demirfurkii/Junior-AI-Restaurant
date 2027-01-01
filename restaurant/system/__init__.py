"""What differs between Windows and Linux. The rest of the program only talks to this package.

QUIET                     options for subprocess: no console window, and a group of its own so that it can be stopped as a whole
kill_tree(process)        stops a program with everything it started
minimal_environment()     only what an AI program needs to run: no API keys, no settings of a calling session
test_environment(e, dir)  the environment of a program under test: it can't reach the user's real application data
find_program(name)        path of claude, codex, agy, ollama or tailscale, or None; runs nothing
is_genuine(name, path)    the program really comes from its publisher and nobody else can change it
join_command(parts)       one line for the system's shell
lock(file)                takes an exclusive lock, False if another program has it
protect(b), unprotect(b)  encrypts secrets for this user where the system offers it
restrict(path)            only this user can read the file
download(url, seconds)    fetches a file with the certificates of the system
root_certificate(origin)  makes the system load a missing root certificate
autostart(on=None)        does the restaurant start with the computer? None: it can't be changed from here
register(number)          the system's list of programs shows this version, and "junior-restaurant" works as a command
has_screen()              somebody can see a window on this computer
show_window(url, title, color)  opens the restaurant's window; window_open() tells if it is still there, None: that can't be told
browser()                 a browser the team can work in; browser_profile() is the folder of its own profile
start_piped(line)         starts it: (what it says, what it is told, waits for its end)
tell(title, text)         shows a problem to somebody who has no terminal in front of them
choose_folder(start, t)   the system's own folder dialog; "" if cancelled, None if there is none
drive_folders()           folders that are synchronized with Google Drive
shell_command(text)       (command line, extra environment) that runs a text in the system's shell
open_command(what)        the same for opening a program by its name, a file, a folder or a web address
show_file(path)           shows a file in its folder, without opening it
open_terminal(line)       runs a program in a new terminal window, False if that can't be done here
desktop_icon(name, args)  an icon that starts this program with these arguments
start_ollama()            starts Ollama, False if it isn't installed
"""
import os

WINDOWS = os.name == "nt"

if WINDOWS:
    from .windows import *  # noqa: F401,F403
else:
    from .linux import *  # noqa: F401,F403
