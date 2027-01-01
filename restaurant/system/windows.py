"""Windows: registry, signed programs, the Edge window and the data protection of the user account."""
from __future__ import annotations

import contextlib
import ctypes
import hashlib
import json
import msvcrt
import os
import re
import shutil
import string
import subprocess
import sys
import webbrowser
import winreg
from ctypes import wintypes
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from .. import paths

__all__ = ["QUIET", "kill_tree", "minimal_environment", "test_environment", "find_program", "is_genuine", "join_command", "lock",
           "protect", "unprotect", "restrict", "download", "root_certificate", "autostart", "register", "has_screen", "show_window",
           "window_open", "browser", "browser_profile", "start_piped", "tell", "choose_folder", "drive_folders", "shell_command", "open_command",
           "open_terminal", "show_file", "desktop_icon", "start_ollama"]

QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW}
LOCAL = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
PROGRAMS = Path(os.environ.get("ProgramFiles") or "C:/Program Files")
SYSTEM32 = Path(os.environ.get("SystemRoot") or "C:/Windows") / "System32"
# The programs update themselves. A new version runs only if it carries the valid signature of its publisher.
PUBLISHERS = {"claude": "Anthropic, PBC", "agy": "Google LLC", "codex": "OpenAI OpCo, LLC"}
PLACES = {
    "claude": (Path.home() / ".local/bin/claude.exe", LOCAL / "claude/bin/claude.exe"),
    "agy": (Path.home() / ".local/bin/agy.exe", LOCAL / "agy/bin/agy.exe"),
    "codex": (LOCAL / "Programs/OpenAI/Codex/bin/codex.exe",),
    "ollama": (LOCAL / "Programs/Ollama/ollama.exe",),
    "ssh": (SYSTEM32 / "OpenSSH/ssh.exe",),
    "ssh-keygen": (SYSTEM32 / "OpenSSH/ssh-keygen.exe",),
    "tailscale": (PROGRAMS / "Tailscale/tailscale.exe",),
}
RUN_KEY, RUN_NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "Junior AI Restaurant"
INSTALLED_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Junior-AI-Restaurant"  # Written by setup\windows.ps1.


def kill_tree(process: subprocess.Popen) -> None:
    subprocess.run([str(SYSTEM32 / "taskkill.exe"), "/F", "/T", "/PID", str(process.pid)], capture_output=True, **QUIET)
    process.wait()


def minimal_environment() -> dict[str, str]:
    names = ("SystemRoot", "USERPROFILE", "LOCALAPPDATA", "APPDATA", "TEMP", "TMP", "ProgramData", "ProgramFiles", "SystemDrive", "COMSPEC")
    return {name: os.environ[name] for name in names if name in os.environ} | {"PATH": str(SYSTEM32)}


def test_environment(environment: dict[str, str], folder: str) -> dict[str, str]:
    environment.setdefault("PYTHONUSERBASE", os.path.join(os.environ.get("APPDATA", ""), "Python"))
    return environment | {"APPDATA": folder, "LOCALAPPDATA": folder}


def find_program(name: str) -> Path | None:
    if name == "codex" and (path := _codex_from_store()):
        return path
    for path in (shutil.which(name), *PLACES.get(name, ())):
        if path and str(path).lower().endswith(".exe") and Path(path).exists():
            return Path(path)
    return None


def _codex_from_store() -> Path | None:
    """The Store moves the app to a new folder with every version; the package list of Windows knows the current one."""
    root = r"Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\Repository\Packages"
    found = []
    with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, root) as packages:
        for index in range(winreg.QueryInfoKey(packages)[0]):
            name = winreg.EnumKey(packages, index)
            if not name.startswith("OpenAI."):
                continue
            with contextlib.suppress(OSError), winreg.OpenKey(packages, name) as package:  # Half an entry can remain during an update.
                path = Path(winreg.QueryValueEx(package, "PackageRootFolder")[0]) / "app/resources/codex.exe"
                if path.exists():
                    found.append(([int(part) for part in re.findall(r"\d+", name.split("_")[1])], path))
    return max(found)[1] if found else None


def is_genuine(name: str, path: Path) -> bool:
    command = "$s=Get-AuthenticodeSignature -LiteralPath $env:PROGRAM;$s.Status;$s.SignerCertificate.GetNameInfo('SimpleName',$false)"
    try:
        answer = subprocess.run(
            [str(SYSTEM32 / "WindowsPowerShell/v1.0/powershell.exe"), "-NoProfile", "-NonInteractive", "-Command", command],
            env=minimal_environment() | {"PROGRAM": str(path)}, capture_output=True, text=True, errors="replace", timeout=60, **QUIET).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return answer.splitlines() == ["Valid", PUBLISHERS[name]]


join_command = subprocess.list2cmdline


def lock(file) -> bool:
    try:
        msvcrt.locking(file.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        return False
    return True


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _data_protection(function, data: bytes) -> bytes:
    """Encrypts or decrypts with a key that only this Windows account has."""
    source, result = _Blob(len(data), ctypes.create_string_buffer(data, len(data))), _Blob()
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):  # 1: never ask the user anything.
        raise ctypes.WinError()
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(result.data, ctypes.c_void_p))


def protect(data: bytes) -> bytes:
    return _data_protection(ctypes.windll.crypt32.CryptProtectData, data)


def unprotect(data: bytes) -> bytes:
    return _data_protection(ctypes.windll.crypt32.CryptUnprotectData, data)


def restrict(path: Path) -> None:
    """Files under the user's own folder are already closed to other accounts."""


def download(url: str, seconds: int, limit: int = 20_000_000) -> bytes:
    """With the curl of Windows: its time limit covers the name lookup too, and it fetches missing root certificates."""
    result = subprocess.run([str(SYSTEM32 / "curl.exe"), "-q", "-fsSL", "--max-time", str(seconds), "--max-filesize", str(limit), url],
                            capture_output=True, **QUIET)
    if result.returncode:
        raise ConnectionError(result.returncode, "" if result.returncode in (6, 7, 28) else f"curl {result.returncode}")
    return result.stdout


def root_certificate(origin: str) -> None:
    """Windows loads a root certificate only when one of its own programs asks for it; Python doesn't ask."""
    subprocess.run([str(SYSTEM32 / "curl.exe"), "-sI", "--max-time", "20", origin], stdout=subprocess.DEVNULL, **QUIET)


def autostart(on: bool | None = None) -> bool | None:
    rights = winreg.KEY_READ | (0 if on is None else winreg.KEY_WRITE)
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, rights) as key, contextlib.suppress(FileNotFoundError):
        if on:
            command = [str(Path(sys.executable).with_name("pythonw.exe")), str(paths.ROOT / "start.pyw"), "open", "--at-login"]
            winreg.SetValueEx(key, RUN_NAME, 0, winreg.REG_SZ, join_command(command))
        elif on is not None:
            winreg.DeleteValue(key, RUN_NAME)
        winreg.QueryValueEx(key, RUN_NAME)
        return True
    return False


def _desktop() -> Path:  # Often inside OneDrive.
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as key:
        return Path(os.path.expandvars(winreg.QueryValueEx(key, "Desktop")[0]))


def _renew_old_icon() -> None:
    """Before version 7 the setup made a desktop icon without a picture, so it shows the one of Python. It gets ours and starts the program of today."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        icon = _desktop() / "Junior AI Restaurant.lnk"
        old = icon.read_bytes().lower()
        if not all(text.encode("utf-16-le").lower() in old for text in ("salon.py", str(paths.ROOT / "restoran"))):  # Made anew already, or of another copy.
            return
        text = ("$l=(New-Object -ComObject Shell.Application).NameSpace($env:ICON_AT).ParseName($env:ICON_NAME).GetLink;"
                "$l.Arguments=$env:ICON_ARGUMENTS;$l.WorkingDirectory=$env:ICON_FOLDER;$l.SetIconLocation($env:ICON_PICTURE,0);$l.Save()")
        values = {"ICON_AT": str(icon.parent), "ICON_NAME": icon.name, "ICON_ARGUMENTS": f'"{paths.ROOT / "start.pyw"}" open', "ICON_FOLDER": str(paths.ROOT),
                  "ICON_PICTURE": str(paths.WEB / "icon.ico")}
        subprocess.run([_POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", text], env=os.environ | values, check=True, capture_output=True, timeout=30, **QUIET)


def register(number: int) -> None:
    with contextlib.suppress(OSError), winreg.OpenKey(winreg.HKEY_CURRENT_USER, INSTALLED_KEY, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
        if winreg.QueryValueEx(key, "InstallLocation")[0].lower() == str(paths.ROOT).lower():
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, str(number))
    _renew_old_icon()
    if (paths.ROOT / ".git").exists():  # Somebody develops here.
        return
    program = str(Path(sys.executable).with_name("python.exe")).replace("%", "%%")
    for name in ("LOCALAPPDATA", "USERPROFILE", "ProgramFiles"):  # cmd.exe may read the letters in the name of the user differently.
        folder = os.environ.get(name, "").replace("%", "%%")
        if folder and program.lower().startswith(folder.lower() + "\\"):
            program = f"%{name}%{program[len(folder):]}"
            break
    text = f'@echo off\r\nrem The commands of the restaurant in a terminal, such as: junior-restaurant status\r\n"{program}" -X utf8 "%~dp0start.pyw" %*\r\n'
    with contextlib.suppress(OSError, UnicodeError):
        command, content = paths.ROOT / "junior-restaurant.cmd", text.encode("oem")
        if not command.exists() or command.read_bytes() != content:
            command.write_bytes(content)


def has_screen() -> bool:
    return True


def _app_browser() -> Path | None:
    """A browser that can show a page as a window of its own. Edge is part of Windows, but it can be removed."""
    for program in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe", "BraveSoftware/Brave-Browser/Application/brave.exe"):
        for name in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            if (path := Path(os.environ.get(name, "")) / program).exists():
                return path
    return None


def browser() -> Path | None:
    return _app_browser()


def _profile() -> Path:
    """The window's own browser profile. The usual copy has kept it in the same place since version 1; any other copy gets one of its own."""
    usual = str(paths.DATA).lower() == str(Path.home() / "Junior-AI-Restaurant" / "data").lower()
    return LOCAL / "Junior-AI-Restaurant" / ("pencere" if usual else "window-" + hashlib.sha256(str(paths.DATA).lower().encode()).hexdigest()[:8])


def _unseen(url: str) -> str:
    """The title the page gives its window, see early.js: the port in signs that nobody sees, because the name is already below the title bar."""
    return "".join("\u200c" if bit == "1" else "\u200b" for bit in f"{urlsplit(url).port or 80:b}")


def _frame(color: str) -> list[str]:
    """Gives the title bar this colour. For a page of its own Edge doesn't look at theme-color, but it knows themes."""
    if not re.fullmatch("#[0-9a-fA-F]{6}", color):
        return []
    parts, folder = list(bytes.fromhex(color[1:])), paths.DATA / "window"
    text = [255] * 3 if sum(share * part for share, part in zip((0.299, 0.587, 0.114), parts)) < 150 else [20, 28, 49]
    colors = {"frame": parts, "frame_inactive": parts, "toolbar": parts, "tab_text": text, "toolbar_text": text, "tab_background_text": text}
    try:
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "manifest.json").write_text(json.dumps({"manifest_version": 3, "name": "Junior AI Restaurant", "version": "1", "theme": {"colors": colors}}))
    except OSError:
        return []
    return [f"--load-extension={folder}"]


def browser_profile() -> Path:
    """Of the window the team works in. Outside the data folder, so that its cookies are in no copy of it."""
    return _profile().parent / "browser-profile" / _profile().name


def start_piped(line: list[str]) -> tuple[int, int, Callable[[], object]]:
    """A browser that is controlled through a pipe: (what it says, what it is told, waits for its end)."""
    (its_in, tell), (hear, its_out) = os.pipe(), os.pipe()
    handles = [msvcrt.get_osfhandle(end) for end in (its_in, its_out)]
    try:
        for handle in handles:
            os.set_handle_inheritable(handle, True)
        begun = subprocess.Popen([line[0], f"--remote-debugging-io-pipes={handles[0]},{handles[1]}", *line[1:]],
                                 startupinfo=subprocess.STARTUPINFO(lpAttributeList={"handle_list": handles}))
    except OSError:
        os.close(tell), os.close(hear)
        raise
    finally:
        os.close(its_in), os.close(its_out)
    return hear, tell, begun.wait


def show_window(url: str, title: str, color: str = "", only_front: bool = False) -> None:
    """A window without an address bar. If it is already open it comes to the front instead."""
    user32 = ctypes.windll.user32
    if only_front and (window := user32.FindWindowW("Chrome_WidgetWin_1", _unseen(url)) or user32.FindWindowW("Chrome_WidgetWin_1", title)):
        # Windows doesn't let a program in the background take the front; minimizing and restoring does it.
        user32.ShowWindow(window, 6)
        user32.ShowWindow(window, 9)
    elif browser := _app_browser():
        subprocess.Popen([str(browser), f"--app={url}", "--no-first-run", f"--user-data-dir={_profile()}", "--disable-background-mode",
                          "--disable-sync", "--window-size=1240,820", *_frame(color)])
    else:
        webbrowser.open(url)


def window_open() -> bool | None:
    """The browser keeps this file while the profile is in use. Waiting for the process isn't enough: Edge can restart itself."""
    return (_profile() / "lockfile").exists() if _app_browser() else None


def tell(title: str, text: str) -> None:
    ctypes.windll.user32.MessageBoxW(None, text, title, 0x10 | 0x10000)  # The sign for an error, in front of the other windows.


def choose_folder(start: str, title: str) -> str | None:
    code = ("import sys,tkinter as t;from tkinter import filedialog as f;w=t.Tk();w.withdraw();w.attributes('-topmost',True);"
            "sys.stdout.reconfigure(encoding='utf-8');print(f.askdirectory(parent=w,title=sys.argv[2],initialdir=sys.argv[1]))")
    answer = subprocess.run([sys.executable, "-c", code, start, title], capture_output=True, encoding="utf-8", **QUIET)
    return None if answer.returncode else answer.stdout.strip()


def drive_folders() -> list[Path]:
    names = ("My Drive", "Drive'ım")
    found = [Path.home() / name for name in (*names, "Google Drive")]
    for letter in string.ascii_uppercase[3:]:
        root, label = letter + ":\\", ctypes.create_unicode_buffer(261)
        if os.path.exists(root) and ctypes.windll.kernel32.GetVolumeInformationW(root, label, 261, None, None, None, None, 0) \
                and label.value.startswith("Google Drive"):
            found += [Path(root) / name for name in names]
    return found


_POWERSHELL = str(SYSTEM32 / "WindowsPowerShell/v1.0/powershell.exe")
# The text comes in a variable of the environment: so nothing in it has to be escaped, and it can be longer than a command line.
# Out-String, because PowerShell can end before it has written a table.
_RUN = r"""
$env:PSModulePath = "$PSHOME\Modules;$([Environment]::GetEnvironmentVariable('PSModulePath', 'Machine'))"
[Console]::OutputEncoding=[Text.Encoding]::UTF8; $OutputEncoding=[Text.Encoding]::UTF8; $ProgressPreference='SilentlyContinue'
$text=$env:RESTAURANT_TEXT; Remove-Item Env:RESTAURANT_TEXT; $global:LASTEXITCODE=0; $global:RestaurantWell=$false
& ([scriptblock]::Create($text + "`n" + '$global:RestaurantWell=$?')) | Out-String -Stream -Width 200
if ($LASTEXITCODE) { exit $LASTEXITCODE }; if (-not $global:RestaurantWell) { exit 1 }; exit 0
"""
_OPEN = r"""
$env:PSModulePath = "$PSHOME\Modules;$([Environment]::GetEnvironmentVariable('PSModulePath', 'Machine'))"
[Console]::OutputEncoding=[Text.Encoding]::UTF8; $ErrorActionPreference='Stop'; $w=$env:RESTAURANT_TEXT; Remove-Item Env:RESTAURANT_TEXT
if ($w -match '^(www\.)?[a-z0-9-]+(\.[a-z0-9-]+)*\.(com|org|net|io|dev|ai|app|tv|gov|edu|[a-z]{2})(/\S*)?$' -and -not (Test-Path -LiteralPath $w)) { $w="https://$w" }
if ($w -match '^(https?|mailto|ms-settings):' -or (Test-Path -LiteralPath $w)) { Start-Process -FilePath $w; "Opened: $w"; exit 0 }
$all=@(Get-StartApps); $e=[Management.Automation.WildcardPattern]::Escape($w)
$hit=@($all | Where-Object { $_.Name -eq $w }) + @($all | Where-Object { $_.Name -like "$e*" }) + @($all | Where-Object { $_.Name -like "*$e*" })
if ($hit.Count) { Start-Process -FilePath explorer.exe -ArgumentList ('"shell:AppsFolder\' + $hit[0].AppID + '"'); "Opened: $($hit[0].Name)"; exit 0 }
if (Get-Command $w -CommandType Application -ErrorAction SilentlyContinue) { Start-Process -FilePath $w; "Opened: $w"; exit 0 }
"There is no program with this name. Installed programs: " + (($all.Name | Sort-Object -Unique | Select-Object -First 300) -join ', '); exit 1
"""


def shell_command(text: str) -> tuple[list[str], dict[str, str]]:
    return [_POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _RUN], {"RESTAURANT_TEXT": text}


def open_command(what: str) -> tuple[list[str], dict[str, str]]:
    return [_POWERSHELL, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", _OPEN], {"RESTAURANT_TEXT": what}


def show_file(path: Path) -> None:
    subprocess.Popen(f'"{os.environ["SystemRoot"]}\\explorer.exe" /select,"{path}"')


def open_terminal(line: list[str]) -> bool:
    subprocess.Popen(line, creationflags=subprocess.CREATE_NEW_CONSOLE)
    return True


def desktop_icon(name: str, arguments: str) -> None:
    """Starts this program with other arguments."""
    text = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) ($env:ICON_NAME+'.lnk')));"
            "$s.TargetPath=$env:ICON_PROGRAM;$s.Arguments=$env:ICON_ARGUMENTS;$s.WorkingDirectory=$env:ICON_FOLDER;$s.IconLocation=$env:ICON_PICTURE;$s.Save()")
    values = {"ICON_NAME": name, "ICON_PROGRAM": str(Path(sys.executable).with_name("pythonw.exe")), "ICON_ARGUMENTS": f'"{paths.ROOT / "start.pyw"}" {arguments}',
              "ICON_FOLDER": str(paths.ROOT), "ICON_PICTURE": str(paths.WEB / "icon.ico")}
    subprocess.run([_POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", text], env=os.environ | values, check=True, capture_output=True, **QUIET)


def start_ollama() -> bool:
    app = LOCAL / "Programs/Ollama/ollama app.exe"
    if not app.exists():
        return False
    os.startfile(app)
    return True
