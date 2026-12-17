"""Tests for the GitHub release check (no network: fetching is replaced)."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from src import updates
from src.config import ConfigManager
from src.updates import (
    CHECK_INTERVAL_SEC,
    RELEASES_PAGE_URL,
    ReleaseInfo,
    UpdateChecker,
    is_newer,
    parse_release,
    parse_version,
)

RELEASE_URL = "https://github.com/prerakshah10/PortStat/releases/tag/v1.2.0"


class VersionTests(unittest.TestCase):
    def test_parse(self) -> None:
        self.assertEqual(parse_version("v1.2.0"), (1, 2, 0))
        self.assertEqual(parse_version("1.10"), (1, 10))
        for bad in ("", "v", "1.2.0-beta", "1..2", "latest"):
            with self.subTest(bad=bad):
                self.assertIsNone(parse_version(bad))

    def test_compare(self) -> None:
        self.assertTrue(is_newer("1.1.0", "1.0.0"))
        self.assertTrue(is_newer("v1.10.0", "1.9.9"))
        self.assertTrue(is_newer("2", "1.9"))
        self.assertFalse(is_newer("1.0", "1.0.0"))
        self.assertFalse(is_newer("1.0.0", "1.1.0"))
        self.assertFalse(is_newer("garbage", "1.0.0"))


class ParseReleaseTests(unittest.TestCase):
    def test_valid_release(self) -> None:
        info = parse_release({"tag_name": "v1.2.0", "html_url": RELEASE_URL})
        self.assertEqual(info, ReleaseInfo("1.2.0", RELEASE_URL))

    def test_foreign_link_is_replaced_by_the_repo_page(self) -> None:
        info = parse_release({"tag_name": "v1.2.0", "html_url": "https://evil.example/x"})
        self.assertEqual(info, ReleaseInfo("1.2.0", RELEASES_PAGE_URL))

    def test_rejects_drafts_prereleases_and_junk(self) -> None:
        for data in (
            {"tag_name": "v1.2.0", "draft": True},
            {"tag_name": "v1.2.0", "prerelease": True},
            {"tag_name": "nightly"},
            {"message": "Not Found"},
            ["not", "a", "dict"],
        ):
            with self.subTest(data=data):
                self.assertIsNone(parse_release(data))


class FetchTests(unittest.TestCase):
    def test_network_error_returns_none(self) -> None:
        with mock.patch.object(updates.urllib.request, "urlopen", side_effect=OSError("offline")):
            self.assertIsNone(updates.fetch_latest_release("1.0.0"))

    def test_reads_the_api_response_and_sends_a_user_agent(self) -> None:
        body = json.dumps({"tag_name": "v1.2.0", "html_url": RELEASE_URL}).encode()
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = body
        with mock.patch.object(updates.urllib.request, "urlopen", return_value=response) as urlopen:
            info = updates.fetch_latest_release("1.0.0")
        self.assertEqual(info, ReleaseInfo("1.2.0", RELEASE_URL))
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), "PortStat/1.0.0")


class UpdateCheckerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.cfg = ConfigManager(Path(self._tmp.name) / "config.json")
        self.found: list[ReleaseInfo] = []

    def _checker(self, release: ReleaseInfo | None) -> UpdateChecker:
        return UpdateChecker(
            self.cfg, "1.0.0", on_update_found=self.found.append, fetch=lambda _v: release
        )

    def test_on_by_default_and_due_when_never_checked(self) -> None:
        self.assertTrue(self.cfg.config.check_for_updates)
        self.assertTrue(self._checker(None)._due(time.time()))

    def test_not_due_within_a_day_or_when_turned_off(self) -> None:
        checker = self._checker(None)
        now = time.time()
        self.cfg.config.last_update_check = now - CHECK_INTERVAL_SEC + 60
        self.assertFalse(checker._due(now))
        self.cfg.config.last_update_check = now - CHECK_INTERVAL_SEC - 60
        self.assertTrue(checker._due(now))
        self.cfg.config.check_for_updates = False
        self.assertFalse(checker._due(now))

    def test_clock_moved_back_counts_as_due(self) -> None:
        self.cfg.config.last_update_check = time.time() + 10 * CHECK_INTERVAL_SEC
        self.assertTrue(self._checker(None)._due(time.time()))

    def test_newer_release_is_reported_and_check_time_saved(self) -> None:
        checker = self._checker(ReleaseInfo("1.1.0", RELEASE_URL))
        self.assertTrue(checker._check())
        self.assertEqual(self.found, [ReleaseInfo("1.1.0", RELEASE_URL)])
        saved = ConfigManager(self.cfg.config_path).config.last_update_check
        self.assertGreater(saved, time.time() - 60)

    def test_same_version_is_not_reported(self) -> None:
        checker = self._checker(ReleaseInfo("1.0.0", RELEASE_URL))
        self.assertTrue(checker._check())
        self.assertEqual(self.found, [])
        self.assertIsNone(checker.latest)

    def test_failure_does_not_save_and_delays_the_retry(self) -> None:
        checker = self._checker(None)
        self.assertFalse(checker._check())
        self.assertEqual(self.cfg.config.last_update_check, 0.0)
        self.assertFalse(checker._due(time.time()))

    def test_check_now_reports_on_a_worker_thread(self) -> None:
        checker = self._checker(ReleaseInfo("1.1.0", RELEASE_URL))
        done = threading.Event()
        results: list[tuple[ReleaseInfo | None, bool]] = []

        def on_done(release: ReleaseInfo | None, reached: bool) -> None:
            results.append((release, reached))
            done.set()

        checker.check_now(on_done)
        self.assertTrue(done.wait(5))
        self.assertEqual(results, [(ReleaseInfo("1.1.0", RELEASE_URL), True)])


class ConfigUpdateSettingsTests(unittest.TestCase):
    def test_settings_load_and_bad_values_fall_back(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            path.write_text(
                json.dumps({"check_for_updates": "off", "last_update_check": "soon"}),
                encoding="utf-8",
            )
            cfg = ConfigManager(path).config
        self.assertFalse(cfg.check_for_updates)
        self.assertEqual(cfg.last_update_check, 0.0)


if __name__ == "__main__":
    unittest.main()
