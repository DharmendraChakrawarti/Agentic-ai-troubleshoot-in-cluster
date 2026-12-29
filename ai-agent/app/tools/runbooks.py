"""Exact alertname-keyed loader for dedicated runtime runbooks in ai-agent/runbooks/."""

from __future__ import annotations

import re
from pathlib import Path

_SECTION_RE = re.compile(r"^##\s+([A-Za-z0-9_-]+)\s*$", re.MULTILINE)


class AlertRunbookStore:
    """Loads per-alert sections (`## AlertName`) from markdown files in ai-agent/runbooks/."""

    def __init__(self, runbooks_dir: str | Path) -> None:
        self._dir = Path(runbooks_dir)
        self._entries: dict[str, dict[str, str]] = {}
        self._load()

    @property
    def alert_names(self) -> list[str]:
        return sorted(self._entries.keys())

    @property
    def entry_count(self) -> int:
        return len(self._entries)

    def _load(self) -> None:
        if not self._dir.exists() or not self._dir.is_dir():
            return
        for md_file in sorted(self._dir.glob("*.md")):
            content = md_file.read_text(encoding="utf-8", errors="replace")
            matches = list(_SECTION_RE.finditer(content))
            for idx, match in enumerate(matches):
                alertname = match.group(1).strip()
                start = match.end()
                end = matches[idx + 1].start() if idx + 1 < len(matches) else len(content)
                body = content[start:end].strip()
                self._entries[alertname.lower()] = {
                    "alertname": alertname,
                    "source": md_file.name,
                    "content": body,
                }

    def get(self, alertname: str) -> dict[str, str] | None:
        """Return the exact runtime runbook for an alertname, or None if no runbook exists."""
        key = (alertname or "").strip().lower()
        if not key:
            return None
        return self._entries.get(key)
