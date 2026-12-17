"""Tests for JSON/CSV export and the --list --json command line."""

from __future__ import annotations

import csv
import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from src.config import PortProcessInfo
from src.export import EXPORT_FIELDS, to_csv, to_json
from src.main import _run_cli_if_requested


def make_entry(**overrides: object) -> PortProcessInfo:
    values: dict[str, object] = {
        "port": 3000,
        "pid": 1234,
        "name": "node.exe",
        "command_summary": "vite",
        "raw_cmdline": ["node.exe", "vite"],
        "cwd": r"C:\work\café",
        "memory_mb": 12.5,
        "uptime_str": "5m",
        "is_dev_port": True,
        "bind_addresses": ["0.0.0.0", "::"],
        "label": "shop",
    }
    values.update(overrides)
    return PortProcessInfo(**values)  # type: ignore[arg-type]


class JsonExportTests(unittest.TestCase):
    def test_round_trips_with_stable_keys(self) -> None:
        records = json.loads(to_json([make_entry()]))
        self.assertEqual(list(records[0]), list(EXPORT_FIELDS))
        self.assertEqual(records[0]["port"], 3000)
        self.assertEqual(records[0]["command"], "node.exe vite")
        self.assertTrue(records[0]["exposed"])
        self.assertEqual(records[0]["cwd"], r"C:\work\café")

    def test_output_is_ascii_safe_for_any_console(self) -> None:
        self.assertTrue(to_json([make_entry()]).isascii())

    def test_empty_list(self) -> None:
        self.assertEqual(json.loads(to_json([])), [])


class CsvExportTests(unittest.TestCase):
    def _rows(self, text: str) -> list[dict[str, str]]:
        return list(csv.DictReader(io.StringIO(text)))

    def test_header_and_values(self) -> None:
        rows = self._rows(to_csv([make_entry()]))
        self.assertEqual(list(rows[0]), list(EXPORT_FIELDS))
        self.assertEqual(rows[0]["bind_addresses"], "0.0.0.0 ::")
        self.assertEqual(rows[0]["exposed"], "true")

    def test_formula_like_text_is_defused(self) -> None:
        rows = self._rows(to_csv([make_entry(label="=HYPERLINK(1)", name="@evil")]))
        self.assertEqual(rows[0]["label"], "'=HYPERLINK(1)")
        self.assertEqual(rows[0]["name"], "'@evil")

    def test_commas_and_quotes_are_escaped(self) -> None:
        entry = make_entry(raw_cmdline=["node.exe", 'say "hi", there'])
        self.assertEqual(self._rows(to_csv([entry]))[0]["command"], 'node.exe "say \\"hi\\", there"')


class ListJsonCliTests(unittest.TestCase):
    def test_list_json_prints_a_json_array(self) -> None:
        out = io.StringIO()
        with mock.patch("src.main.ConfigManager"), mock.patch("src.main.PortScanner") as scanner:
            scanner.return_value.scan.return_value = [make_entry()]
            with redirect_stdout(out):
                code = _run_cli_if_requested(["--list", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())[0]["port"], 3000)

    def test_json_without_list_is_an_error(self) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as ctx:
            _run_cli_if_requested(["--json"])
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
