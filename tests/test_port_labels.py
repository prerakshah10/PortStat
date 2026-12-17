"""Tests for user-defined port names (``AppConfig.port_labels``)."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.config import MAX_PORT_LABEL_LENGTH, ConfigManager, PortProcessInfo
from src.scanner import filter_entries


class PortLabelConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "config.json"

    def _load(self, raw: object) -> ConfigManager:
        self.path.write_text(json.dumps({"port_labels": raw}), encoding="utf-8")
        return ConfigManager(self.path)

    def test_string_keys_become_ints(self) -> None:
        cfg = self._load({"3000": "shop frontend", "8000": "api"})
        self.assertEqual(cfg.config.port_labels, {3000: "shop frontend", 8000: "api"})

    def test_invalid_items_are_dropped_individually(self) -> None:
        cfg = self._load({"3000": "ok", "x": "bad", "70000": "bad", "8000": 5, "9000": "  "})
        self.assertEqual(cfg.config.port_labels, {3000: "ok"})

    def test_wrong_type_falls_back_to_no_labels(self) -> None:
        self.assertEqual(self._load(["3000"]).config.port_labels, {})

    def test_set_saves_and_round_trips(self) -> None:
        cfg = ConfigManager(self.path)
        self.assertEqual(cfg.set_port_label(3000, "  shop \n frontend "), "shop frontend")
        self.assertEqual(ConfigManager(self.path).config.port_labels, {3000: "shop frontend"})

    def test_blank_text_removes_the_label(self) -> None:
        cfg = ConfigManager(self.path)
        cfg.set_port_label(3000, "shop")
        self.assertEqual(cfg.set_port_label(3000, "   "), "")
        self.assertEqual(ConfigManager(self.path).config.port_labels, {})

    def test_long_labels_are_capped(self) -> None:
        cfg = ConfigManager(self.path)
        self.assertEqual(len(cfg.set_port_label(3000, "x" * 100)), MAX_PORT_LABEL_LENGTH)

    def test_out_of_range_port_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            ConfigManager(self.path).set_port_label(0, "nope")

    def test_set_replaces_the_dict_instead_of_mutating_it(self) -> None:
        cfg = ConfigManager(self.path)
        before = cfg.config.port_labels
        cfg.set_port_label(3000, "shop")
        self.assertIsNot(cfg.config.port_labels, before)
        self.assertEqual(before, {})


class PortLabelFilterTests(unittest.TestCase):
    def test_filter_matches_the_label(self) -> None:
        entry = PortProcessInfo(
            3000, 1, "node.exe", "vite", [], "", 1.0, "1m", True, label="Shop Frontend"
        )
        self.assertEqual(filter_entries([entry], "shop"), [entry])


if __name__ == "__main__":
    unittest.main()
