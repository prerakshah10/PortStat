# Changelog

All notable changes to PortStat. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [Semantic Versioning](https://semver.org/).

## [1.1.1] - Unreleased

### Changed
- **Fewer antivirus false alarms.** The exe is now built with Nuitka 4.4.4 (was 2.5.0). In a test build, VirusTotal detections dropped from 16 to 4 engines, all generic machine-learning verdicts. Nothing in the app itself changed.

## [1.1.0] - 2026-12-17

### Added
- **Update notice.** Once a day PortStat checks GitHub for a newer release. When there is one, the Tools button gets a dot and the Tools and tray menus offer "Download PortStat x.y". Nothing is downloaded automatically. Turn it off under Tools → Check for Updates Daily, or run Tools → Check for Updates Now.
- **Right-click menu on every row** (also Shift+F10 or the Menu key). It can copy the URL, PID, full command, or a stop command (`taskkill`, `Stop-Process` or `docker stop`) that targets the reloader if there is one. It can also open the folder or a terminal there, and restart or kill.
- **Port names.** Name a port, e.g. "3000 = shop frontend", from the row menu. The name shows on the row, matches the filter and appears in `--list`.
- **`LAN` badge** on servers that other devices on your network can reach. Type `lan` in the filter to list only those. `--list` shows `LAN` or `local`.
- **Export.** Tools → Export List… saves the list as JSON or CSV; `PortStat.exe --list --json` prints it for scripts.

### Fixed
- The copied command for processes with an empty first argument (such as `wslrelay.exe`) no longer starts with `""`.

## [1.0.0] - 2026-12-02

First public release: tray icon with a live dev-port badge, port list with process, command, folder, memory and uptime. Kill stops reloaders too, and Docker containers are stopped with `docker stop`. Also: restart with the original command, Stop All Dev Servers, pinned ports, free-port finder, Ctrl+Alt+P hotkey, launch on login, and `--list` / `--kill` on the command line.

[1.1.1]: https://github.com/prerakshah10/PortStat/releases/tag/v1.1.1
[1.1.0]: https://github.com/prerakshah10/PortStat/releases/tag/v1.1.0
[1.0.0]: https://github.com/prerakshah10/PortStat/releases/tag/v1.0.0
