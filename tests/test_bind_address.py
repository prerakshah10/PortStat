"""Tests for bind-address collection and the LAN exposure flag."""

from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import psutil

from src.config import ConfigManager, PortProcessInfo, is_loopback_address
from src.scanner import PortScanner, filter_entries


def make_entry(bind_addresses: list[str]) -> PortProcessInfo:
    return PortProcessInfo(
        port=3000,
        pid=1234,
        name="node.exe",
        command_summary="vite",
        raw_cmdline=["node.exe", "vite"],
        cwd="",
        memory_mb=1.0,
        uptime_str="1m",
        is_dev_port=True,
        bind_addresses=bind_addresses,
    )


def listen(ip: str, port: int, pid: int) -> SimpleNamespace:
    return SimpleNamespace(
        status=psutil.CONN_LISTEN, laddr=SimpleNamespace(ip=ip, port=port), pid=pid
    )


class LoopbackTests(unittest.TestCase):
    def test_loopback_addresses(self) -> None:
        for address in ("127.0.0.1", "127.5.0.1", "::1", "::ffff:127.0.0.1"):
            with self.subTest(address=address):
                self.assertTrue(is_loopback_address(address))

    def test_network_reachable_addresses(self) -> None:
        for address in ("0.0.0.0", "::", "192.168.1.20", "fe80::1%12", "not-an-ip"):
            with self.subTest(address=address):
                self.assertFalse(is_loopback_address(address))


class ExposureTests(unittest.TestCase):
    def test_loopback_only_is_not_exposed(self) -> None:
        self.assertFalse(make_entry(["127.0.0.1", "::1"]).is_exposed)

    def test_any_wildcard_makes_it_exposed(self) -> None:
        self.assertTrue(make_entry(["127.0.0.1", "0.0.0.0"]).is_exposed)

    def test_unknown_addresses_are_not_exposed(self) -> None:
        self.assertFalse(make_entry([]).is_exposed)

    def test_filter_matches_lan(self) -> None:
        entries = [make_entry(["0.0.0.0"]), make_entry(["127.0.0.1"])]
        self.assertEqual(filter_entries(entries, "lan"), [entries[0]])


class ScannerBindAddressTests(unittest.TestCase):
    @staticmethod
    def _fake_process(_pid: int) -> mock.MagicMock:
        proc = mock.MagicMock()
        proc.name.return_value = "node.exe"
        proc.cmdline.return_value = ["node.exe", "server.js"]
        proc.cwd.return_value = ""
        proc.memory_info.return_value = SimpleNamespace(rss=1024 * 1024)
        proc.create_time.return_value = time.time() - 60
        return proc

    def _scan(self, connections: list[SimpleNamespace]) -> list[PortProcessInfo]:
        with tempfile.TemporaryDirectory() as tmp:
            scanner = PortScanner(ConfigManager(Path(tmp) / "config.json"))
            with mock.patch(
                "src.scanner.psutil.net_connections", return_value=connections
            ), mock.patch("src.scanner.psutil.Process", side_effect=self._fake_process):
                return scanner.scan(dev_only_override=False)

    def test_ipv4_and_ipv6_sockets_merge_into_one_row(self) -> None:
        entries = self._scan([listen("127.0.0.1", 3000, 10), listen("::1", 3000, 10)])
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].bind_addresses, ["127.0.0.1", "::1"])
        self.assertFalse(entries[0].is_exposed)

    def test_duplicate_addresses_are_kept_once(self) -> None:
        entries = self._scan([listen("0.0.0.0", 3000, 10), listen("0.0.0.0", 3000, 10)])
        self.assertEqual(entries[0].bind_addresses, ["0.0.0.0"])
        self.assertTrue(entries[0].is_exposed)

    def test_separate_processes_stay_separate(self) -> None:
        entries = self._scan([listen("0.0.0.0", 3000, 10), listen("127.0.0.1", 3000, 11)])
        self.assertEqual(len(entries), 2)


if __name__ == "__main__":
    unittest.main()
