"""Tests for the commands PortStat copies or runs from a row's context menu."""

from __future__ import annotations

import unittest

from src.commands import full_command, stop_commands, terminal_launch_args
from src.config import PortProcessInfo


def make_entry(**overrides: object) -> PortProcessInfo:
    values: dict[str, object] = {
        "port": 3000,
        "pid": 1234,
        "name": "node.exe",
        "command_summary": "vite",
        "raw_cmdline": ["node.exe", "vite"],
        "cwd": r"C:\work\shop",
        "memory_mb": 1.0,
        "uptime_str": "1m",
        "is_dev_port": True,
    }
    values.update(overrides)
    return PortProcessInfo(**values)  # type: ignore[arg-type]


class FullCommandTests(unittest.TestCase):
    def test_quotes_arguments_with_spaces(self) -> None:
        entry = make_entry(raw_cmdline=[r"C:\Program Files\nodejs\node.exe", "server.js"])
        self.assertEqual(full_command(entry), r'"C:\Program Files\nodejs\node.exe" server.js')

    def test_falls_back_to_the_executable_name(self) -> None:
        self.assertEqual(full_command(make_entry(raw_cmdline=[])), "node.exe")

    def test_empty_argv0_is_replaced_by_the_executable_name(self) -> None:
        entry = make_entry(name="wslrelay.exe", raw_cmdline=["", "--mode", "1"])
        self.assertEqual(full_command(entry), "wslrelay.exe --mode 1")


class StopCommandTests(unittest.TestCase):
    def test_process_gets_taskkill_and_powershell_for_the_target_pid(self) -> None:
        commands = dict(stop_commands(make_entry(), target_pid=99))
        self.assertEqual(commands["Command Prompt"], "taskkill /PID 99 /T /F")
        self.assertEqual(commands["PowerShell"], "Stop-Process -Id 99 -Force")

    def test_docker_row_gets_docker_stop(self) -> None:
        entry = make_entry(name="com.docker.backend.exe", docker_container="pg")
        self.assertEqual(stop_commands(entry, entry.pid), [("docker", "docker stop pg")])

    def test_forwarder_without_container_gets_nothing(self) -> None:
        entry = make_entry(name="wslrelay.exe")
        self.assertEqual(stop_commands(entry, entry.pid), [])


class TerminalTests(unittest.TestCase):
    def test_prefers_windows_terminal(self) -> None:
        args = terminal_launch_args(r"C:\work", windows_terminal=r"C:\bin\wt.exe")
        self.assertEqual(args, [r"C:\bin\wt.exe", "-d", r"C:\work"])

    def test_falls_back_to_powershell_with_a_literal_path(self) -> None:
        args = terminal_launch_args(r"C:\it's $here", windows_terminal="")
        self.assertEqual(args[0], "powershell.exe")
        self.assertEqual(args[-1], r"Set-Location -LiteralPath 'C:\it''s $here'")


if __name__ == "__main__":
    unittest.main()
