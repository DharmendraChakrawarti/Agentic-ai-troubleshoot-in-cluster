"""Read-only Loki HTTP API client."""

from __future__ import annotations

import time
from typing import Any


class LokiTool:
    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 15.0,
        default_lookback_minutes: int = 15,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout_seconds
        self._default_lookback_minutes = max(1, default_lookback_minutes)

    def query_logs(
        self,
        logql: str,
        minutes: int | None = None,
        limit: int = 40,
    ) -> dict[str, Any]:
        """Run a read-only LogQL range query against Loki /loki/api/v1/query_range."""
        if not logql or not logql.strip():
            return {"error": "LogQL query must not be empty."}

        lookback = max(1, min(int(minutes or self._default_lookback_minutes), 120))
        max_lines = max(1, min(int(limit), 100))

        end_ns = int(time.time() * 1e9)
        start_ns = end_ns - (lookback * 60 * 1_000_000_000)

        import httpx

        url = f"{self._base_url}/loki/api/v1/query_range"
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.get(
                    url,
                    params={
                        "query": logql.strip(),
                        "start": str(start_ns),
                        "end": str(end_ns),
                        "limit": str(max_lines),
                        "direction": "backward",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            return {"error": f"Loki query failed: {exc}"}

        if data.get("status") != "success":
            return {"error": f"Loki returned status={data.get('status')}"}

        lines: list[dict[str, str]] = []
        for stream in data.get("data", {}).get("result", []):
            labels = stream.get("stream", {})
            pod = labels.get("pod", "")
            container = labels.get("container", "")
            for _, line in stream.get("values", []):
                lines.append({"pod": pod, "container": container, "line": line})
                if len(lines) >= max_lines:
                    break
            if len(lines) >= max_lines:
                break

        return {
            "query": logql.strip(),
            "lookback_minutes": lookback,
            "line_count": len(lines),
            "lines": lines,
        }
