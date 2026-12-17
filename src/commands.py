"""Shell commands PortStat offers to copy or run for a row (no side effects here)."""

from __future__ import annotations

import shutil
import subprocess
from typing import Final

from src.config import DOCKER_PROXY_EXES, PortProcessInfo
from src.killer import ps_quote

WINDOWS_TERMINAL_EXE: Final[str] = "wt.exe"


def full_command(entry: PortProcessInfo) -> str:
    """Return the process's command line, quoted so it can be pasted into cmd.exe.

    Falls back to the executable name when the command line is not readable
    (another user's or an elevated process) or argv[0] is empty.
    """
    if not entry.raw_cmdline:
        return entry.name
    tokens = list(entry.raw_cmdline)
    if not tokens[0]:
        # Some processes (e.g. wslrelay.exe) report an empty argv[0].
        tokens[0] = entry.name
    return subprocess.list2cmdline(tokens)


def stop_commands(entry: PortProcessInfo, target_pid: int) -> list[tuple[str, str]]:
    """Commands that stop the server behind ``entry``, as ``(label, command)`` pairs.

    Args:
        entry: The scanned row.
        target_pid: PID to stop. Pass the supervisor's PID (see
            ``killer.find_server_root``), otherwise a reloader such as
            ``nodemon`` restarts the server straight away.

    Returns:
        list[tuple[str, str]]: Empty for a Docker/WSL forwarder without a known
        container, because killing the forwarder takes down Docker or WSL.
    """
    if entry.docker_container:
        return [("docker", f"docker stop {entry.docker_container}")]
    if entry.name.lower() in DOCKER_PROXY_EXES:
        return []
    return [
        ("Command Prompt", f"taskkill /PID {target_pid} /T /F"),
        ("PowerShell", f"Stop-Process -Id {target_pid} -Force"),
    ]


def terminal_launch_args(cwd: str, windows_terminal: str | None = None) -> list[str]:
    """Arguments that open a terminal in ``cwd``.

    Uses Windows Terminal when installed, otherwise a PowerShell window.

    Args:
        cwd: Folder to open the terminal in.
        windows_terminal: Path of ``wt.exe``; looked up on ``PATH`` when omitted.
    """
    wt = windows_terminal if windows_terminal is not None else shutil.which(WINDOWS_TERMINAL_EXE)
    if wt:
        return [wt, "-d", cwd]
    return [
        "powershell.exe",
        "-NoExit",
        "-Command",
        f"Set-Location -LiteralPath {ps_quote(cwd)}",
    ]
