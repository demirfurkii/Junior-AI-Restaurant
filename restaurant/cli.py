"""The commands: ``junior-restaurant``, or ``python -m restaurant`` in the folder of the program."""
from __future__ import annotations

import argparse
import contextlib
import getpass
import logging
import os
import subprocess
import sys
from typing import Any

from . import benchmark, i18n, launcher, ledger, logs, paths, remote, services, settings, system, team, updates
from .errors import KitchenError, Refused
from .i18n import tr, tr_core
from .server import qr
from .server.access import Access

_log = logging.getLogger(__name__)


def _rows(rows: list[tuple[str, Any]]) -> None:
    """Two columns, with the first one as wide as it has to be."""
    width = max(len(name) for name, _ in rows)
    for name, value in rows:
        print(f"  {name:<{width}}  {value}")


def _tunnel(port: int) -> int:
    """On a server, tell how a browser on another computer gets here. Returns the port to use there."""
    connection = os.environ.get("SSH_CONNECTION", "").split()
    if system.has_screen() and not connection:
        return port
    there = port + 10_000  # The usual one may belong to a restaurant on that computer.
    address = connection[2] if len(connection) == 4 else tr_core("ADDRESS-OF-THIS-SERVER")
    print(tr_core("On your own computer, open a second terminal and leave this running in it:"))
    print(f"\n  ssh -N -L {there}:127.0.0.1:{port} {os.environ.get('JUNIOR_SSH_USER') or getpass.getuser()}@{address}\n")
    return there


# --- The commands -----------------------------------------------------------------------------------------------------------------

def _open(given: argparse.Namespace) -> int:
    return launcher.open_window(given.at_login, given.updated, given.language)


def _serve(given: argparse.Namespace) -> int:
    def ready(restaurant: Any) -> None:
        if sys.stdout and sys.stdout.isatty():
            print(tr_core("The restaurant is open. Ctrl+C closes it.") + "\n")
            _show_link(restaurant.port, restaurant.access.link_code())
    return launcher.serve(given.port, given.language, not given.no_update, given.updated, ready)


def _show_link(port: int, code: str) -> None:
    there = _tunnel(port)
    print(tr_core("Open this address in your browser. It works once, within 10 minutes:"))
    print(f"\n  {launcher.link(there, code)}\n")


def _link(given: argparse.Namespace) -> int:
    way_in = launcher.ask("link")
    _show_link(way_in["port"], way_in["code"])
    return 0


def _phone(given: argparse.Namespace) -> int:
    answer = launcher.ask("qr_code")
    print(qr.for_terminal(answer["squares"], colours=sys.stdout.isatty()))
    print(tr_core("Point the camera of your phone at it. It works once, within 10 minutes."))
    return 0


def _status(given: argparse.Namespace) -> int:
    version = updates.current()
    rows: list[tuple[str, Any]] = [(tr_core("Version"), f"{version['number']} ({version['date']})")]
    try:
        phone = launcher.ask("phone")
        port = launcher.ask("link")["port"]
        off = tr_core("off")
        rows += [(tr_core("State"), tr_core("open")), (tr_core("This computer"), f"http://127.0.0.1:{port}"), (tr_core("Home network"), phone["address"] or off),
                 (tr_core("Internet"), phone["internet"] or off), (tr_core("Devices"), len(phone["devices"]))]
        if phone["problem"]:
            rows.append((tr_core("Problem"), phone["problem"]))
        running = True
    except launcher.NotRunning:
        rows.append((tr_core("State"), tr_core("closed")))
        running = False
    rows += [(tr_core("Data"), paths.DATA), (tr_core("Log"), logs.file())]
    if problem := updates.state()["problem"]:
        rows.append((tr_core("Update"), problem))
    _rows(rows)
    return 0 if running else 3  # What systemctl status returns for a service that isn't running.


def _check(given: argparse.Namespace) -> int:
    """Sends no question to anybody."""
    words = {"ready": tr_core("ready"), "missing": tr_core("not installed"), "closed": tr_core("closed"), "signed_out": tr_core("not signed in"),
             "billed": tr_core("billed per use"), "unusable": tr_core("can't be used")}
    found = services.overview(fresh=True)
    _rows([(one["name"], words[one["state"]] + (f": {one['text']}" if one["text"] else "")) for one in found]
          + [(member.name, words["ready"]) for member in team.installed().values() if member.service == "api"])
    ready = any(one["state"] == "ready" for one in found) or any(member.service == "api" for member in team.installed().values())
    if not ready:
        print("\n" + tr_core("No AI is ready yet. Open the restaurant and connect one in Settings > AI services."))
    return 0 if ready else 1


def _password(given: argparse.Namespace) -> int:
    password = getpass.getpass(tr_core("New password for phones and other devices: "))
    if password != getpass.getpass(tr_core("Once more: ")):
        raise Refused(tr_core("The two passwords are different."))
    try:
        launcher.ask("phone", password=password)
    except launcher.NotRunning:
        Access().set_password(password)
    print(tr_core("Saved. All devices have been signed out; a new one can come in during the next 10 minutes."))
    return 0


def _network(given: argparse.Namespace) -> int:
    if given.where == "home":
        state = launcher.ask("phone", home=given.what != "off")
        print(state["address"] or tr_core("off"))
    else:
        state = launcher.ask("phone", internet=given.what == "on") if given.what in ("on", "off") else launcher.ask("phone", own_name=given.what)
        print(state["internet"] or tr_core("off"))
        if state["own_name"]:
            print(tr_core("Let your web server pass this name on to http://127.0.0.1:{0}.", state["internet_port"]))
    return 0


def _server(given: argparse.Namespace) -> int:
    if given.what == "open":
        return remote.open_window()
    problem = ""
    try:
        remote.install(given.address)
        system.desktop_icon(tr("Restaurant on the server"), "server open")
        print("\n" + tr_core("The restaurant on the server is ready. It has an icon of its own on this computer. For your phone, open Phone and access "
                             "in its settings."))
        if system.has_screen():
            subprocess.Popen([sys.executable, str(paths.ROOT / "start.pyw"), "server", "open"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, **system.QUIET)
    except (KitchenError, OSError) as error:
        problem = str(error)
        print("\n" + problem, file=sys.stderr)
    if given.wait:
        input("\n" + tr_core("Press Enter to close this window."))
    return 1 if problem else 0


def _logs(given: argparse.Namespace) -> int:
    print(logs.last(given.lines) or tr_core("The log is empty."))
    return 0


def _race(given: argparse.Namespace) -> int:
    print("\n" + tr_core("The small tasks now go to {0}.", benchmark.race()))
    return 0


def _usage(given: argparse.Namespace) -> int:
    rows = ledger.summary(given.days)
    if not rows:
        print(tr_core("No requests in the last {0} days.", given.days))
        return 0
    names = {model: team.name_of(model) for model in rows}
    width = max(map(len, names.values()))
    print(f"  {'':<{width}}  {tr_core('Requests'):>10}  {tr_core('Tokens in'):>12}  {tr_core('Tokens out'):>12}")
    for model, row in sorted(rows.items(), key=lambda pair: -pair[1]["requests"]):
        print(f"  {names[model]:<{width}}  {row['requests']:>10,}  {row['tokens_in']:>12,}  {row['tokens_out']:>12,}")
    return 0


def _update(given: argparse.Namespace) -> int:
    new = updates.available()
    if not new:
        print(tr_core("Version {0} is the newest one.", updates.current()["number"]))
        return 0
    print(tr_core("Installing version {0}...", new["number"]))
    try:
        launcher.ask("update", seconds=300, install=True)
    except launcher.NotRunning:
        updates.prepare()
    if problem := updates.state()["problem"]:
        raise Refused(problem)
    print(tr_core("Done."))
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="junior-restaurant", description="Junior AI Restaurant")
    parser.add_argument("--version", action="version", version=f"Junior AI Restaurant {updates.current()['number']}")
    commands = parser.add_subparsers(dest="command", metavar="command")

    def add(name: str, run: Any, text: str | None) -> argparse.ArgumentParser:
        one = commands.add_parser(name, **({"help": text, "description": text} if text else {}))  # Without a text it isn't listed.
        one.set_defaults(run=run)
        return one
    one = add("open", _open, tr_core("open the restaurant in a window"))
    one.add_argument("--at-login", action="store_true", help=argparse.SUPPRESS)
    one.add_argument("--updated", action="store_true", help=argparse.SUPPRESS)
    one.add_argument("--language", choices=i18n.LANGUAGES, default="", help=argparse.SUPPRESS)  # What was chosen in the setup.
    one = add("serve", _serve, tr_core("run without a window, for servers"))
    one.add_argument("--language", choices=i18n.LANGUAGES, default="", help=argparse.SUPPRESS)
    one.add_argument("--updated", action="store_true", help=argparse.SUPPRESS)
    one.add_argument("--port", type=int, default=0, help=tr_core("remembered until you change it; normally {0}", launcher.PORT))
    one.add_argument("--no-update", action="store_true", help=tr_core("don't look for a new version"))
    add("status", _status, tr_core("is it open, and where"))
    add("link", _link, tr_core("a one-time address for a browser on this computer or over SSH"))
    add("phone", _phone, tr_core("a QR code that connects a phone"))
    add("check", _check, tr_core("which AI services are installed and signed in"))
    add("password", _password, tr_core("set the password for phones and other devices"))
    one = add("network", _network, tr_core("let phones in from the home network or the internet"))
    one.add_argument("where", choices=("home", "internet"))
    one.add_argument("what", help=tr_core("on, off or, for the internet, your own domain"))
    one = add("server", _server, tr_core("set up the restaurant on a server of yours over SSH, or open it from here"))
    one.add_argument("what", choices=("install", "open"))
    one.add_argument("address", nargs="?", default="", help="user@server[:port]")
    one.add_argument("--wait", action="store_true", help=argparse.SUPPRESS)
    one = add("logs", _logs, tr_core("the last lines of the log"))
    one.add_argument("-n", "--lines", type=int, default=50)
    one = add("usage", _usage, tr_core("how much each model was used"))
    one.add_argument("--days", type=int, default=30)
    add("race", _race, tr_core("test the local models and give the small tasks to the best one"))
    add("update", _update, tr_core("install the newest version now"))
    add("test-start", lambda given: launcher.test_start(), None)
    return parser


def main(arguments: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError):  # Without a terminal there are none.
            stream.reconfigure(encoding="utf-8", errors="replace")
    with contextlib.suppress(OSError, ValueError):
        i18n.choose(settings.load()["language"] or i18n.from_system())
    parser = _parser()
    given = parser.parse_args(arguments)
    if not given.command:
        parser.print_help()
        return 0
    if given.command != "test-start":
        logs.begin(console=given.command == "serve")
    try:
        return given.run(given) or 0
    except (KeyboardInterrupt, EOFError):  # Ctrl+C, or Ctrl+D at a question.
        return 130
    except KitchenError as error:
        problem = str(error)
    except Exception as error:
        _log.exception("%s failed", given.command)
        problem = tr("Something went wrong: {0}", f"{type(error).__name__}: {error}") + "\n" + tr_core("Details are in {0}", logs.file())
    if given.command == "open" or given.command == "server" and given.what == "open":
        _log.error("Not opened: %s", problem)
        if not getattr(given, "updated", False):  # Then the version before is waiting to come back.
            system.tell("Junior AI Restaurant", problem)
    else:
        print(problem, file=sys.stderr)
    return 1
