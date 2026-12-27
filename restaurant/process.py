"""Running other programs so that Stop and time limits always reach everything they started."""
from __future__ import annotations

import contextlib
import logging
import os
import re
import subprocess
import tempfile
import threading
import time
import weakref
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from . import system
from .errors import Postponed, Stopped
from .i18n import tr

Stop = Callable[[], bool]
_log = logging.getLogger(__name__)
_started: weakref.WeakSet[subprocess.Popen] = weakref.WeakSet()
# Variables that could send the work to an account billed per use. A calling Claude session's own settings, such as
# CLAUDE_EFFORT=max, must not reach the chef either and eat up the quota.
_FORBIDDEN = re.compile(r"(_API_KEY|_API_TOKEN)$|^ANTHROPIC_|^GOOGLE_APPLICATION_CREDENTIALS$|^AWS_|^MCP_"
                        r"|^CLAUDE(?!_CONFIG_DIR$|_CODE_OAUTH_TOKEN$)|^JUNIOR_", re.I)


def never() -> bool:
    return False


def check(stop: Stop) -> None:
    if stop():
        raise Stopped(tr("Stopped."))


def clean_environment() -> dict[str, str]:
    return {name: value for name, value in os.environ.items() if not _FORBIDDEN.search(name)}


def start(command: Sequence[str] | str, **settings: Any) -> subprocess.Popen:
    """Every program that works for the restaurant is started here, so that none of them outlives it."""
    program = subprocess.Popen(command, **settings, **system.QUIET)
    _started.add(program)
    return program


def end_all() -> None:
    """The restaurant closes."""
    for program in list(_started):
        if program.poll() is None:
            system.kill_tree(program)


@dataclass(frozen=True)
class Finished:
    code: int
    output: str
    errors: str


def run(command: Sequence[str], text: str = "", folder: Path | str | None = None, seconds: float = 60, stop: Stop = never,
        environment: dict[str, str] | None = None, too_late: str = "", heard: Callable[[str], None] | None = None) -> Finished:
    """Give the program its input, wait for its answer. When the time is up or Stop is pressed the program is closed.

    heard: gets every line of the output as soon as it is there.
    """
    process = start([str(part) for part in command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    env=clean_environment() if environment is None else environment, cwd=folder)
    source, process.stdin = process.stdin, None
    lines, listener = [], None
    if heard:
        spoken, process.stdout = process.stdout, None

        def listen() -> None:
            with contextlib.suppress(OSError, ValueError), spoken:
                for line in spoken:
                    lines.append(line)
                    try:
                        heard(line.decode("utf-8", "replace"))
                    except Exception:
                        _log.exception("A line of an answer could not be shown")
        listener = threading.Thread(target=listen, daemon=True)
        listener.start()

    def feed() -> None:  # Beside the waiting: a program that stops reading must not block Stop or the time limit.
        with contextlib.suppress(OSError), source:
            source.write(text.encode())
    threading.Thread(target=feed, daemon=True).start()
    deadline = time.monotonic() + seconds
    try:
        while True:
            try:
                output, errors = process.communicate(timeout=0.5)
                if listener:
                    listener.join(5)
                    output = b"".join(lines)
                return Finished(process.returncode, output.decode("utf-8", "replace"), errors.decode("utf-8", "replace"))
            except subprocess.TimeoutExpired:
                pass
            check(stop)
            if time.monotonic() > deadline:
                raise Postponed(too_late or tr(
                    "The program did not answer in time. For a big job lower the effort or split it into smaller parts; the first "
                    "start after an update also takes long."))
    except BaseException:
        system.kill_tree(process)
        with contextlib.suppress(Exception):
            process.communicate(timeout=5)
        raise


def _with_files(command: Sequence[str] | str, folder: Path | str, seconds: float, environment: dict[str, str], text: str = "",
                stop: Stop = never) -> tuple[bool, str, bool]:
    """(went well, output, ran out of time). The output goes to a file: reading a pipe could wait forever for a program that was left
    running in the background."""
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as source:
        source.write(text.encode())
        source.seek(0)
        process = start(command, shell=isinstance(command, str), cwd=folder, stdin=source, stdout=output, stderr=subprocess.STDOUT, env=environment)
        late, end = False, time.monotonic() + seconds
        try:
            while True:
                try:
                    process.wait(max(0.01, min(0.3, end - time.monotonic())))
                    break
                except subprocess.TimeoutExpired:
                    check(stop)
                    if time.monotonic() >= end:
                        system.kill_tree(process)
                        late = True
                        break
        except BaseException:
            system.kill_tree(process)
            raise
        output.seek(0)
        return process.returncode == 0 and not late, output.read().decode("utf-8", "replace"), late


def run_openly(command: Sequence[str], folder: Path | str, seconds: float, extra: dict[str, str], stop: Stop = never) -> tuple[bool, str, bool]:
    """Run a command the user has allowed, as if they had typed it themselves. What it opens stays open."""
    return _with_files(command, folder, seconds, clean_environment() | extra, stop=stop)


def run_written(command: Sequence[str] | str, folder: Path | str, seconds: int, text: str = "") -> tuple[bool, str, bool]:
    """Run a test or a program that the team wrote. (went well, output, ran out of time)"""
    environment = {**clean_environment(), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as private:
        well, output, late = _with_files(command, folder, seconds, system.test_environment(environment, private), text)
    return well, output[-3000:], late
