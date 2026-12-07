"""Shared local configuration and portable file locking. Standard library only."""

import contextlib
import datetime as dt
import errno
import os
from pathlib import Path
import platform
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def configure_stdio():
    """JSON and report streams use UTF-8 even on legacy Windows code pages."""
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="strict")


def data_home():
    """One default directory for all local AI apps; CLI overrides remain explicit."""
    configured = os.environ.get("AI_RELAY_HOME", "").strip()
    return Path(configured).expanduser().resolve() if configured else Path.home() / ".ai-relay"


def inbox_path():
    return data_home() / "inbox"


def configured_timezone():
    name = os.environ.get("AI_RELAY_TZ", "").strip()
    if not name:
        return None
    if name in {"UTC", "Etc/UTC", "Etc/GMT", "GMT"}:
        return dt.timezone.utc
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(
            "AI_RELAY_TZ is not an available IANA timezone: " + name
            + ". Use the system-local default by unsetting it, or provide timezone data."
        ) from exc


def local_now():
    zone = configured_timezone()
    return dt.datetime.now(zone) if zone is not None else dt.datetime.now().astimezone()


def in_runtime_timezone(value):
    zone = configured_timezone()
    return value.astimezone(zone) if zone is not None else value.astimezone()


def local_timestamp(seconds):
    zone = configured_timezone()
    value = dt.datetime.fromtimestamp(seconds, zone) if zone is not None else dt.datetime.fromtimestamp(seconds).astimezone()
    return value.isoformat(timespec="microseconds")


def timezone_label():
    name = os.environ.get("AI_RELAY_TZ", "").strip()
    if name:
        configured_timezone()
        return name
    return "system-local (" + (local_now().tzname() or "unknown") + ")"


def runtime_config(board=None):
    home = Path(board).expanduser().resolve() if board is not None else data_home()
    return {
        "ok": True,
        "home": str(home),
        "inbox": str(home / "inbox"),
        "database": str(home / "relay.sqlite3"),
        "resume": str(home / "RESUME.md"),
        "timezone": timezone_label(),
        "timezone_source": "AI_RELAY_TZ" if os.environ.get("AI_RELAY_TZ", "").strip() else "system-local",
        "platform": platform.system(),
        "home_source": "--board" if board is not None else "AI_RELAY_HOME" if os.environ.get("AI_RELAY_HOME", "").strip() else "user-home",
    }


@contextlib.contextmanager
def exclusive_file_lock(path, timeout=30.0):
    """Hold a process-exclusive lock until exit, using the native OS primitive."""
    handle = Path(path).open("a+b")
    acquired = False
    try:
        if os.name == "nt":
            import msvcrt
            # msvcrt locks a byte range from the current position. Ensure byte 0 exists.
            handle.seek(0, os.SEEK_END)
            if handle.tell() == 0:
                handle.write(b"\0")
                handle.flush()
            def acquire():
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            def release():
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            def acquire():
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            def release():
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        deadline = time.monotonic() + timeout
        while True:
            try:
                acquire()
                acquired = True
                break
            except OSError as exc:
                if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError("Timed out waiting for the AI Relay ledger lock: " + str(path)) from exc
                time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))
        yield
    finally:
        try:
            if acquired:
                release()
        finally:
            handle.close()
