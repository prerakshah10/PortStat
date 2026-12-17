"""Check GitHub for a newer PortStat release, at most once a day, off the UI thread."""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from src.config import ConfigManager

log = logging.getLogger(__name__)

GITHUB_REPO: Final[str] = "prerakshah10/PortStat"
RELEASES_API_URL: Final[str] = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_PAGE_URL: Final[str] = f"https://github.com/{GITHUB_REPO}/releases/latest"
# Release links from the API are only opened if they point into this repo.
_TRUSTED_RELEASE_PREFIX: Final[str] = f"https://github.com/{GITHUB_REPO}/releases/"

CHECK_INTERVAL_SEC: Final[float] = 24 * 3600
# Retry soon after a failed check (offline at login), but not in a tight loop.
RETRY_INTERVAL_SEC: Final[float] = 3600
# Let the app finish starting before going online.
STARTUP_DELAY_SEC: Final[float] = 20
REQUEST_TIMEOUT_SEC: Final[float] = 10


@dataclass(frozen=True)
class ReleaseInfo:
    """A published release: its version (without ``v``) and its web page."""

    version: str
    url: str


def parse_version(text: str) -> tuple[int, ...] | None:
    """Parse ``"v1.2.0"`` or ``"1.2"`` into ``(1, 2, 0)`` / ``(1, 2)``.

    Returns ``None`` for anything else, including pre-release tags such as
    ``1.2.0-beta``, so those are never offered as updates.
    """
    parts = text.strip().removeprefix("v").split(".")
    if not parts or not all(part.isdigit() for part in parts):
        return None
    return tuple(int(part) for part in parts)


def is_newer(candidate: str, current: str) -> bool:
    """``True`` if version ``candidate`` is later than ``current`` (``1.10`` > ``1.9``)."""
    new, old = parse_version(candidate), parse_version(current)
    if new is None or old is None:
        return False
    width = max(len(new), len(old))
    return new + (0,) * (width - len(new)) > old + (0,) * (width - len(old))


def parse_release(data: Any) -> ReleaseInfo | None:
    """Extract a ``ReleaseInfo`` from GitHub's ``releases/latest`` JSON, or ``None``.

    Drafts and pre-releases are ignored. A release page outside this repository
    is replaced by the repository's own releases page.
    """
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    tag = data.get("tag_name")
    if not isinstance(tag, str) or parse_version(tag) is None:
        return None
    url = data.get("html_url")
    if not isinstance(url, str) or not url.startswith(_TRUSTED_RELEASE_PREFIX):
        url = RELEASES_PAGE_URL
    return ReleaseInfo(version=tag.strip().removeprefix("v"), url=url)


def fetch_latest_release(current_version: str) -> ReleaseInfo | None:
    """Ask GitHub for the latest release. Returns ``None`` on any network or data error.

    Sends no data about this PC beyond what any HTTPS request carries; the
    ``User-Agent`` names the app and version, as GitHub's API requires one.
    """
    request = urllib.request.Request(
        RELEASES_API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"PortStat/{current_version}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SEC) as response:
            data = json.loads(response.read(512 * 1024))
    except (OSError, ValueError) as exc:  # URLError and HTTPError are OSErrors
        log.info("update check failed: %s", exc)
        return None
    return parse_release(data)


class UpdateChecker:
    """Checks for updates on a daemon thread and reports a newer release once found.

    Automatic checks run only while ``AppConfig.check_for_updates`` is on, and
    at most once per ``CHECK_INTERVAL_SEC`` (the last successful check time is
    saved, so restarting the app does not check again). ``check_now`` runs a
    manual check regardless of the setting.
    """

    def __init__(
        self,
        config_manager: ConfigManager,
        current_version: str,
        on_update_found: Callable[[ReleaseInfo], None],
        fetch: Callable[[str], ReleaseInfo | None] = fetch_latest_release,
    ) -> None:
        """Set up the checker; nothing runs until ``start`` or ``check_now``.

        Args:
            config_manager: Holds the on/off setting and the last check time.
            current_version: The running version, e.g. ``"1.1.0"``.
            on_update_found: Called on the worker thread with a newer release.
                It must hand work to the UI thread itself.
            fetch: Fetches the latest release; replaced in tests.
        """
        self._config_manager = config_manager
        self._current_version = current_version
        self._on_update_found = on_update_found
        self._fetch = fetch
        self._stop_event = threading.Event()
        self._check_lock = threading.Lock()
        self._next_retry = 0.0
        self.latest: ReleaseInfo | None = None

    def start(self) -> None:
        """Start the background loop."""
        threading.Thread(target=self._run, name="UpdateChecker", daemon=True).start()

    def stop(self) -> None:
        """Ask the background loop to end."""
        self._stop_event.set()

    def _due(self, now: float) -> bool:
        cfg = self._config_manager.config
        if not cfg.check_for_updates or now < self._next_retry:
            return False
        # A last-check time in the future means the clock changed; check anyway.
        elapsed = now - cfg.last_update_check
        return elapsed < 0 or elapsed >= CHECK_INTERVAL_SEC

    def _run(self) -> None:
        if self._stop_event.wait(STARTUP_DELAY_SEC):
            return
        while not self._stop_event.is_set():
            if self._due(time.time()):
                self._check()
            # Re-evaluate hourly: cheap, and picks up the setting being turned on.
            self._stop_event.wait(RETRY_INTERVAL_SEC)

    def check_now(self, on_done: Callable[[ReleaseInfo | None, bool], None]) -> None:
        """Check immediately on a worker thread, ignoring the daily limit.

        Args:
            on_done: Called on the worker thread with ``(newer release or None,
                whether GitHub could be reached)``.
        """

        def work() -> None:
            ok = self._check()
            on_done(self.latest, ok)

        threading.Thread(target=work, name="UpdateCheckNow", daemon=True).start()

    def _check(self) -> bool:
        """Fetch once and record the result. Returns ``False`` if GitHub was unreachable."""
        with self._check_lock:
            release = self._fetch(self._current_version)
            now = time.time()
            if release is None:
                self._next_retry = now + RETRY_INTERVAL_SEC
                return False
            self._config_manager.config.last_update_check = now
            self._config_manager.save()
            if is_newer(release.version, self._current_version):
                log.info("update available: %s", release.version)
                self.latest = release
                self._on_update_found(release)
            else:
                self.latest = None
            return True
