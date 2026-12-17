"""Turn scanned ports into JSON or CSV for saving or scripting (no UI code here)."""

from __future__ import annotations

import csv
import io
import json
from typing import Any, Final

from src.commands import full_command
from src.config import PortProcessInfo

# Column order for CSV, and key order for JSON.
EXPORT_FIELDS: Final[tuple[str, ...]] = (
    "port",
    "label",
    "pid",
    "name",
    "exposed",
    "bind_addresses",
    "docker_container",
    "cwd",
    "command",
    "memory_mb",
    "uptime",
    "is_dev_port",
    "is_pinned",
)

# A spreadsheet treats a cell starting with one of these as a formula.
_FORMULA_PREFIXES: Final[tuple[str, ...]] = ("=", "+", "-", "@", "\t", "\r")


def entry_to_record(entry: PortProcessInfo) -> dict[str, Any]:
    """Return one row as a plain dict with stable keys (``EXPORT_FIELDS``)."""
    return {
        "port": entry.port,
        "label": entry.label,
        "pid": entry.pid,
        "name": entry.name,
        "exposed": entry.is_exposed,
        "bind_addresses": list(entry.bind_addresses),
        "docker_container": entry.docker_container,
        "cwd": entry.cwd,
        "command": full_command(entry),
        "memory_mb": entry.memory_mb,
        "uptime": entry.uptime_str,
        "is_dev_port": entry.is_dev_port,
        "is_pinned": entry.is_pinned,
    }


def to_json(entries: list[PortProcessInfo]) -> str:
    """Serialize entries as a JSON array, one object per row.

    Non-ASCII characters are written as escapes, so printing to a Windows
    console that is not UTF-8 never fails.
    """
    return json.dumps([entry_to_record(entry) for entry in entries], indent=2)


def _csv_cell(value: Any) -> str:
    """Format a value for CSV, defusing text a spreadsheet would run as a formula."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        value = " ".join(str(item) for item in value)
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def to_csv(entries: list[PortProcessInfo]) -> str:
    """Serialize entries as CSV with a header row (``EXPORT_FIELDS``).

    Lists such as ``bind_addresses`` are joined with spaces. Text starting with
    ``=``, ``+``, ``-`` or ``@`` gets a leading ``'`` so Excel shows it as text.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(EXPORT_FIELDS)
    for entry in entries:
        record = entry_to_record(entry)
        writer.writerow(_csv_cell(record[name]) for name in EXPORT_FIELDS)
    return buffer.getvalue()
