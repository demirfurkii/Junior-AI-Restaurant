"""Tailscale: an encrypted line between the user's own devices, and its Funnel, which leads one door to the internet over HTTPS."""
from __future__ import annotations

import ipaddress
import json
import re
import socket
import subprocess

from .. import system
from ..errors import Refused
from ..i18n import tr

_NETWORK = ipaddress.ip_network("100.64.0.0/10")


def installed() -> bool:
    return system.find_program("tailscale") is not None


def _run(*arguments: str) -> str:
    program = system.find_program("tailscale")
    if not program:
        raise Refused(tr("Tailscale is not installed. Get it from tailscale.com, sign in and try again."))
    try:
        done = subprocess.run([str(program), *arguments], capture_output=True, encoding="utf-8", errors="replace", timeout=25, **system.QUIET)
    except subprocess.TimeoutExpired as error:  # If Funnel is switched off in the account, Tailscale prints an address and waits.
        address = re.search(r"https://login\.tailscale\.com/[\w/?=&.-]+", f"{error.stdout} {error.stderr}")
        raise Refused(tr("Tailscale is asking for permission. Open this address, approve, then try again: {0}", address[0]) if address
                      else tr("Tailscale did not answer.")) from None
    except OSError as error:
        raise Refused(f"Tailscale: {error}") from error
    if done.returncode:
        raise Refused("Tailscale: " + (done.stderr or done.stdout).strip()[:300])
    return done.stdout


def home_address() -> str:
    """The address on the Tailscale line if there is one, otherwise the one in the home network.

    100.100.100.100 belongs to Tailscale itself. Connecting a UDP socket sends nothing, it only picks the way.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        probe.connect(("100.100.100.100", 9))
        return probe.getsockname()[0]


def is_private_line(address: str) -> bool:
    return ipaddress.ip_address(address) in _NETWORK


def is_public(address: str) -> bool:
    """Reached from the whole internet, as on a rented server. Without encryption nobody should sign in there."""
    return ipaddress.ip_address(address).is_global and not is_private_line(address)


def open_funnel(port: int) -> str:
    """Returns the name under which the door is reached."""
    name = json.loads(_run("status", "--json"))["Self"]["DNSName"].rstrip(".")
    _run("funnel", "--bg", f"http://127.0.0.1:{port}")
    return name


def close_funnel() -> None:
    if installed():
        _run("funnel", "--https=443", "off")
